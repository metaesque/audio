import { MarkdownFenceCodec } from "../core/markdown/MarkdownFenceCodec.js";
import { AudioxConfig } from "./AudioxConfig.js";
import { ChunkMetadataParser } from "./ChunkMetadataParser.js";

/** Manages single-chat multi-chunk transcription reuse, synthesis chat reuse, and chunk validation. */
export class TranscriptionSessionTracker {
  static DEFAULT_EXPECTED_CHUNK_TEXT_CHARS = 24000;

  /** Initializes transcription chat session state and logging hooks. */
  constructor(opts = {}) {
    this.coordinator = opts.coordinator || null;
    this.onLog = typeof opts.onLog === "function" ? opts.onLog : () => {};
    this.chatOpenedForKey = "";
    this.state = TranscriptionSessionTracker.createEmptyState();
  }

  /** Creates an initialized transcription chat state record for itemKey and chatSegment. */
  static createEmptyState(itemKey = "", chatSegment = 1) {
    return {
      itemKey: String(itemKey || ""),
      chatOpened: false,
      verifiedModel: "",
      estimatedTokens: 0,
      chunksSentInChat: 0,
      chatSegment: Math.max(1, parseInt(chatSegment, 10) || 1),
    };
  }

  /** Estimates audio plus prompt/transcript text token usage for a single chunk turn. */
  static estimateChunkTokens(
    chunk = null,
    textChars = TranscriptionSessionTracker.DEFAULT_EXPECTED_CHUNK_TEXT_CHARS
  ) {
    const audioSecs = chunk ? Math.max(0, Number(chunk.durationSecs) || 0) : 0;
    const audioToks = Math.round(audioSecs * AudioxConfig.CHUNKING.AUDIO_TOKENS_PER_SECOND);
    const textToks = Math.ceil(Math.max(0, Number(textChars) || 0) / 4);
    return audioToks + textToks;
  }

  /** Resets active transcription chat tracking so the next turn opens and verifies a fresh chat. */
  reset() {
    this.chatOpenedForKey = "";
    this.state = TranscriptionSessionTracker.createEmptyState();
  }

  /** Returns true when an active item chat can safely host synthesis within the token ceiling. */
  canReuseChatForSynthesis(itemKey, incomingSynthesisTokens = 0) {
    if (AudioxConfig.DEFAULTS.OPEN_FRESH_CHAT_FOR_SYNTHESIS) return false;
    if (!this.state.chatOpened || this.state.itemKey !== String(itemKey || "")) {
      return false;
    }
    const projected =
      this.state.estimatedTokens + Math.max(0, Math.round(Number(incomingSynthesisTokens) || 0));
    return projected <= AudioxConfig.CHUNKING.MAX_SINGLE_ITEM_CHAT_TOKENS;
  }

  /** Ensures an item-scoped Gemini chat is open (rotating only on capacity) and model-verified. */
  async prepareChunkTurn({
    tab,
    projectId,
    collectionId,
    itemName,
    currentChunk,
    stepId,
    desiredModel,
    verifyOnly = false,
    skipModelCheck = false,
    retryCount = 0,
    subPartIdx = 0,
  }) {
    const itemKey = `${projectId}/${collectionId}/${itemName}`;
    if (this.state.itemKey !== itemKey) {
      this.state = TranscriptionSessionTracker.createEmptyState(itemKey, 1);
    }

    let openedFreshChat = false;
    if (subPartIdx === 0) {
      const incomingEst = TranscriptionSessionTracker.estimateChunkTokens(currentChunk);
      const overCapacity =
        this.state.chunksSentInChat > 0 &&
        (this.state.chunksSentInChat >= AudioxConfig.CHUNKING.MAX_CHUNKS_PER_CHAT ||
          this.state.estimatedTokens + incomingEst >
            AudioxConfig.CHUNKING.MAX_TRANSCRIPTION_CHAT_TOKENS);

      if (overCapacity) {
        const nextSeg = this.state.chatSegment + 1;
        this.onLog(
          `🧹 Transcription chat capacity gate reached (~${this.state.estimatedTokens.toLocaleString()} tok, ${this.state.chunksSentInChat} chunks) — opening fresh chat #${nextSeg} for ${itemName} ${currentChunk.stepId}...`
        );
        await this.coordinator.navigateFreshChat(tab.id, tab.url, stepId, "NEW CHAT...");
        this.state = TranscriptionSessionTracker.createEmptyState(itemKey, nextSeg);
        this.state.chatOpened = true;
        this.chatOpenedForKey = `${itemKey}#${nextSeg}`;
        openedFreshChat = true;
      } else if (
        !this.state.chatOpened &&
        AudioxConfig.DEFAULTS.OPEN_FRESH_CHAT_PER_ITEM_TRANSCRIPTION
      ) {
        this.onLog(
          `🧹 Opening fresh Gemini chat for ${itemName} multi-chunk audio transcription...`
        );
        await this.coordinator.navigateFreshChat(tab.id, tab.url, stepId, "NEW CHAT...");
        this.state.chatOpened = true;
        this.chatOpenedForKey = `${itemKey}#${this.state.chatSegment}`;
        openedFreshChat = true;
      } else if (this.state.chunksSentInChat > 0) {
        this.onLog(
          `♻️ Reusing active Gemini chat for ${itemName} ${currentChunk.stepId} (~${this.state.estimatedTokens.toLocaleString()} est. tok across ${this.state.chunksSentInChat} prior chunk${
            this.state.chunksSentInChat === 1 ? "" : "s"
          })...`
        );
      }
    }

    if (skipModelCheck && !this.state.verifiedModel) {
      this.state.verifiedModel = desiredModel;
    }

    const alreadyVerifiedInChat =
      !openedFreshChat && this.state.chatOpened && this.state.verifiedModel === desiredModel;

    if (!alreadyVerifiedInChat && (retryCount === 0 || openedFreshChat) && !skipModelCheck) {
      const mCheck = await this.coordinator.verifyOrSelectModel({
        tabId: tab.id,
        desiredModel,
        verifyOnly,
        stepId,
      });
      if (!mCheck.verified) return mCheck;
      this.state.verifiedModel = desiredModel;
    }

    return { verified: true, openedFreshChat };
  }

  /** Records completed or partial turn audio/text token usage against the active chat window. */
  recordTurnUsage(chunkForAudio, textChars, countChunk = true) {
    if (countChunk) {
      this.state.chunksSentInChat += 1;
    }
    this.state.estimatedTokens += TranscriptionSessionTracker.estimateChunkTokens(
      countChunk ? chunkForAudio : null,
      textChars
    );
  }

  /** Resolves timestamp-free silence notices on continuations or short intact clips. */
  _resolveSilentOrCandidateMarkdown({
    currentChunk,
    stepId,
    subPartIdx,
    activeChunkBasePartial,
    rawOut,
    cleaned,
    streamInterrupted,
  }) {
    const hasIntactCanary = rawOut.includes(currentChunk.canaryToken);
    const isSilenceNotice = ChunkMetadataParser.isNoFurtherSpeechNotice(cleaned, rawOut);
    const hasAnyTimestamp = Boolean(ChunkMetadataParser.extractLastTimestampFromMarkdown(cleaned));

    if (
      activeChunkBasePartial &&
      !streamInterrupted &&
      !hasAnyTimestamp &&
      (isSilenceNotice || (hasIntactCanary && cleaned.length === 0))
    ) {
      this.onLog(
        `ℹ️ ${stepId} continuation reported zero remaining speech — finalizing saved chunk transcript.`
      );
      return { finalizedEarly: true, candidateMd: activeChunkBasePartial };
    }

    if (
      subPartIdx === 0 &&
      !activeChunkBasePartial &&
      !streamInterrupted &&
      !hasAnyTimestamp &&
      currentChunk.durationSecs <= AudioxConfig.VALIDATION.SHORT_CHUNK_INTACT_MAX_DURATION_SECS &&
      hasIntactCanary &&
      (cleaned.length === 0 || isSilenceNotice)
    ) {
      return {
        finalizedEarly: false,
        candidateMd: `${currentChunk.startMMSS} [No further audible speech]`,
      };
    }

    return { finalizedEarly: false, candidateMd: cleaned };
  }

  /** Normalizes timestamps, salvages silent tails, and classifies chunk output as complete or needing continuation. */
  evaluateChunkTurnOutput({
    currentChunk,
    stepId,
    subPartIdx = 0,
    activeChunkBasePartial = "",
    rawOut = "",
    cleaned = "",
    stalledMidStream = false,
    abortedByErrorBanner = false,
    requestedOverflow = false,
  }) {
    const streamInterrupted = Boolean(
      stalledMidStream || abortedByErrorBanner || requestedOverflow
    );
    const precheck = this._resolveSilentOrCandidateMarkdown({
      currentChunk,
      stepId,
      subPartIdx,
      activeChunkBasePartial,
      rawOut,
      cleaned,
      streamInterrupted,
    });
    if (precheck.finalizedEarly) {
      return { action: "complete", combinedPart: precheck.candidateMd, remSecs: 0, lastTs: null };
    }

    const { candidateMd } = precheck;
    if (candidateMd.length < AudioxConfig.VALIDATION.MIN_EXTRACTED_MARKDOWN_CHARS) {
      throw new Error(`SHORT_OUTPUT: Extracted only ${candidateMd.length} chars on ${stepId}.`);
    }

    const normTs = ChunkMetadataParser.normalizeChunkTranscriptTimestamps(
      candidateMd,
      currentChunk
    );
    if (normTs.shifted) {
      this.onLog(
        `🕒 Shifted relative timestamps in ${stepId} by +${normTs.offsetSecs}s to match ${currentChunk.offsetRangeLabel}.`
      );
    }
    if (normTs.scaled) {
      this.onLog(
        `🕒 Rescaled drifted timestamps in ${stepId} (peak ${normTs.originalMaxMMSS} → ${currentChunk.endMMSS}).`
      );
    }

    const chunkCheck = ChunkMetadataParser.validateChunkTranscriptOutput(
      normTs.text,
      rawOut,
      currentChunk
    );
    if (!chunkCheck.valid) {
      throw new Error(
        `INVALID_CHUNK_TRANSCRIPT: Rejected ${stepId} output (${chunkCheck.reason}, ${normTs.text.length} chars).`
      );
    }

    const combinedPart = activeChunkBasePartial
      ? MarkdownFenceCodec.smartJoinChunks([activeChunkBasePartial, normTs.text], "\n\n", true)
      : normTs.text;
    const lastTs =
      ChunkMetadataParser.extractLastTimestampFromMarkdown(combinedPart) ||
      chunkCheck.lastTimestamp;
    const remSecs = lastTs ? currentChunk.endTotalSecs - lastTs.totalSecs : 0;

    const intactCoversChunk =
      chunkCheck.hasIntactCanary &&
      !streamInterrupted &&
      (currentChunk.durationSecs <=
        AudioxConfig.VALIDATION.SHORT_CHUNK_INTACT_MAX_DURATION_SECS ||
        remSecs <= AudioxConfig.VALIDATION.INTACT_TRAILING_SILENCE_TOLERANCE_SECS);

    const needsMore =
      !intactCoversChunk &&
      (streamInterrupted || remSecs > AudioxConfig.VALIDATION.INCOMPLETE_CHUNK_TRIGGER_SECS) &&
      Boolean(lastTs) &&
      remSecs > AudioxConfig.VALIDATION.MIN_REMAINING_AUDIO_FOR_CONT_SECS;

    return { action: needsMore ? "continue" : "complete", combinedPart, remSecs, lastTs };
  }
}
