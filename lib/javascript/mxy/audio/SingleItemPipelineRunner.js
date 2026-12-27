/**
 * Stateful single-item pipeline runner handling disk-state hydration (including
 * `.partial` chunk and synthesis recovery), staged `transcript.partial.md`
 * assembly, unified single-chat transcription-through-synthesis (spawning a
 * second chat only when exceeding `MAX_SINGLE_ITEM_CHAT_TOKENS`), overlap-
 * deduplicated continuations, and summary-first synthesis for audiox (v2.6.2).
 */

import { FsHandleStore } from "../core/chromex/FsHandleStore.js";
import { WorkerTimer } from "../core/chromex/WorkerTimer.js";
import { MarkdownFenceCodec } from "../core/markdown/MarkdownFenceCodec.js";
import { AudioxConfig, RUN_STATUS } from "./AudioxConfig.js";
import { AudioxItemInspector } from "./AudioxItemInspector.js";
import { AudioxProjectCatalog } from "./AudioxProjectCatalog.js";
import { ChunkMetadataParser } from "./ChunkMetadataParser.js";
import { LayerEpochStamper } from "./LayerEpochStamper.js";
import { PromptBuilder } from "./PromptBuilder.js";
import { TranscriptionSessionTracker } from "./TranscriptionSessionTracker.js";

export const RESUME_SYNTHESIS_DIRECT = "SYNTHESIS_DIRECT";
const CANCEL_SLICE_MS = 250;
const SYNTHESIS_PROMPT_AND_OUTPUT_HEADROOM_CHARS = 36000;

export class SingleItemPipelineRunner {
  constructor(opts = {}) {
    this.coordinator = opts.coordinator;
    this.bridgeClient = opts.bridgeClient;
    this.sleepFn = opts.sleepFn || ((ms) => WorkerTimer.sleep(ms));
    this.onLog = typeof opts.onLog === "function" ? opts.onLog : () => {};
    this.synthesisChatOpenedForKey = "";
    this.transcriptionTracker = new TranscriptionSessionTracker({
      coordinator: this.coordinator,
      onLog: this.onLog,
    });
  }

  get transcriptionChatState() {
    return this.transcriptionTracker.state;
  }

  set transcriptionChatState(nextState) {
    this.transcriptionTracker.state = nextState;
  }

  get transcriptionChatOpenedForKey() {
    return this.transcriptionTracker.chatOpenedForKey;
  }

  set transcriptionChatOpenedForKey(nextKey) {
    this.transcriptionTracker.chatOpenedForKey = String(nextKey || "");
  }

  resetChatKeys() {
    this.synthesisChatOpenedForKey = "";
    this.transcriptionTracker.reset();
  }

  resetSynthesisChatKey() {
    this.resetChatKeys();
  }

  async _sleepCancellable(totalMs, isCancelled = () => false) {
    if (this.coordinator && typeof this.coordinator.sleepCancellable === "function") {
      await this.coordinator.sleepCancellable(totalMs, isCancelled);
      return;
    }
    const target = Math.max(0, Number(totalMs) || 0);
    let elapsed = 0;
    while (elapsed < target) {
      if (isCancelled()) {
        throw new Error("USER_PAUSED: Paused.");
      }
      const step = Math.min(CANCEL_SLICE_MS, target - elapsed);
      await this.sleepFn(step);
      elapsed += step;
    }
    if (isCancelled()) {
      throw new Error("USER_PAUSED: Paused.");
    }
  }

  /** Hydrates chunk, transcript, summary.md, and details.md disk state. */
  static async hydrateItemDiskState(colHandle, desc, ver, runState) {
    return await LayerEpochStamper.hydrateItemDiskState(
      colHandle,
      desc,
      ver,
      runState,
      (ch, name) => AudioxItemInspector.readItemTranscript(ch, name)
    );
  }

  /** Computes single-item resume dropdown options via LayerEpochStamper. */
  static computeResumeOptions(detectedChunks, activeItemDesc, runState, ver) {
    return LayerEpochStamper.computeResumeOptions(
      detectedChunks,
      activeItemDesc,
      runState,
      ver,
      RESUME_SYNTHESIS_DIRECT
    );
  }

  static areAllChunksTranscribed(detectedChunks, partTranscripts = {}) {
    const chunks = Array.isArray(detectedChunks) ? detectedChunks : [];
    if (chunks.length === 0) return true;
    const expectedTotal = chunks[0].totalParts || chunks.length;
    if (chunks.length !== expectedTotal) return false;
    return chunks.every(
      (c, idx) =>
        c.partIndex === idx + 1 &&
        String(partTranscripts[c.partIndex] || "").trim().length >=
          AudioxConfig.VALIDATION.MIN_EXTRACTED_MARKDOWN_CHARS
    );
  }

  /**
   * Persists completed `partXX_of_NN.md` chunk files (hydrating any missing
   * sibling chunks from disk and writing only `speakerOpts.onlyPartIndex` when
   * specified) and promotes `transcript.md` ONLY when 100% of chunks exist.
   */
  static async persistIncrementalTranscript(
    colHandle,
    itemName,
    detectedChunks,
    runState,
    speakerOpts = {}
  ) {
    const F = AudioxConfig.FILES;
    const chunks = Array.isArray(detectedChunks) ? detectedChunks : [];
    const itemHandle = await colHandle.getDirectoryHandle(itemName, { create: true });
    const onlyPartIdx =
      speakerOpts && Number.isFinite(Number(speakerOpts.onlyPartIndex))
        ? Number(speakerOpts.onlyPartIndex)
        : null;
    const chunkBodies = [];

    for (const c of chunks) {
      let txt = String(runState.partTranscripts[c.partIndex] || "").trim();
      if (!txt) {
        try {
          const diskPart = (await FsHandleStore.readTextFile(itemHandle, c.mdFilename)).trim();
          if (diskPart.length >= AudioxConfig.VALIDATION.MIN_DISK_SECTION_CHARS) {
            runState.partTranscripts[c.partIndex] = diskPart;
            txt = diskPart;
          }
        } catch (_) {}
      }
      if (!txt) continue;

      const formatted = txt.startsWith("## Part ")
        ? txt
        : `${ChunkMetadataParser.formatPartSectionHeader(c)}\n\n${txt}`;
      runState.partTranscripts[c.partIndex] = formatted;

      if (onlyPartIdx === null || c.partIndex === onlyPartIdx) {
        await FsHandleStore.writeTextFile(itemHandle, c.mdFilename, formatted + "\n");
        await FsHandleStore.removeEntryIfExists(itemHandle, `${c.mdFilename}.partial`);
        if (runState.partPartialTranscripts) {
          delete runState.partPartialTranscripts[c.partIndex];
        }
      }
      chunkBodies.push(formatted);
    }

    if (chunkBodies.length > 0) {
      const pSpeak = String(speakerOpts.primarySpeakers || "").trim();
      const sSpeak = String(speakerOpts.secondarySpeakers || "").trim();
      const header =
        `# Verbatim Master Transcript — \`${itemName}\`\n` +
        `* **Primary Speakers:** ${pSpeak}\n` +
        (sSpeak ? `* **Secondary Speakers:** ${sSpeak}\n` : "") +
        `* **Source Audio:** \`${itemName}/${F.SOURCE_AUDIO}\``;
      const assembled = [header, ...chunkBodies].join("\n\n---\n\n") + "\n";

      if (SingleItemPipelineRunner.areAllChunksTranscribed(chunks, runState.partTranscripts)) {
        runState.cachedVerbatimTranscript = assembled.trim();
        await FsHandleStore.writeTextFile(itemHandle, F.TRANSCRIPT_MD, assembled);
        await FsHandleStore.removeEntryIfExists(itemHandle, F.TRANSCRIPT_PARTIAL_MD);
      } else {
        runState.cachedVerbatimTranscript = "";
        await FsHandleStore.writeTextFile(itemHandle, F.TRANSCRIPT_PARTIAL_MD, assembled);
      }
      return assembled;
    }

    const diskTrans = await AudioxItemInspector.readItemTranscript(colHandle, itemName);
    runState.cachedVerbatimTranscript = diskTrans;
    return diskTrans + "\n";
  }

  static async cleanSingleItemIfEligible(colHandle, itemName, ver) {
    const desc = await AudioxItemInspector.inspectItemDir(colHandle, itemName, ver);
    const check = desc.cleanEligibility;
    if (!check.eligible || check.removableFiles.length === 0) {
      return { cleaned: false, removedCount: 0, reclaimedBytes: 0 };
    }
    let removed = 0;
    for (const fname of check.removableFiles) {
      if (await FsHandleStore.removeEntryIfExists(desc.itemHandle, fname)) {
        removed++;
      }
    }
    return { cleaned: removed > 0, removedCount: removed, reclaimedBytes: check.removableBytes };
  }

  async ensureAudioChunksOrTranscriptReady(ctx) {
    const {
      itemName,
      projectId,
      relDirForBridge,
      chunkMins,
      forceRechunk,
      runState,
      inspectItemFn,
      persistStateFn,
      updateChunkProgressFn,
      checkBridgeFn,
      isCancelled,
    } = ctx;

    if (!itemName) throw new Error("Select a target item directory first.");
    const inspected = await inspectItemFn();
    const { activeItemDesc, detectedChunks } = inspected;

    if (
      runState.synthesisOnlyMode &&
      !forceRechunk &&
      (!activeItemDesc || !activeItemDesc.hasIncompleteChunkTranscripts) &&
      runState.cachedVerbatimTranscript.length >=
        AudioxConfig.VALIDATION.MIN_TRANSCRIPT_CLEAN_BYTES
    ) {
      updateChunkProgressFn(false);
      return [];
    }

    if (activeItemDesc && activeItemDesc.isCompleteChunkSet && !forceRechunk) {
      updateChunkProgressFn(false);
      return detectedChunks;
    }

    if (!activeItemDesc || !activeItemDesc.hasSourceAudio) {
      if (
        (!activeItemDesc || !activeItemDesc.hasIncompleteChunkTranscripts) &&
        runState.cachedVerbatimTranscript.length >=
          AudioxConfig.VALIDATION.MIN_TRANSCRIPT_CLEAN_BYTES
      ) {
        runState.synthesisOnlyMode = true;
        updateChunkProgressFn(false);
        return [];
      }
      throw new Error(`Item ${itemName} has neither original.m4a nor a complete transcript.md.`);
    }

    runState.synthesisOnlyMode = false;
    runState.status = RUN_STATUS.CHUNKING;
    await persistStateFn();

    const relSourcePath = `${relDirForBridge}/${AudioxConfig.FILES.SOURCE_AUDIO}`;
    updateChunkProgressFn(
      true,
      "Step 1: Running FFmpeg Voice Leveling & Chunking...",
      AudioxConfig.CHUNKING.INITIAL_UI_PCT,
      relSourcePath
    );

    const prepStartedSec = Date.now() / 1000 - 1.0;
    let expectedJobId = "";
    const bridgeInfo = await checkBridgeFn();
    const bridgeOnline = Boolean(bridgeInfo && bridgeInfo.ok);
    if (bridgeOnline) {
      const prepData = await this.bridgeClient.prepareAudio({
        projectId,
        relSourcePath,
        chunkMins,
        overlapSecs: AudioxConfig.CHUNKING.DEFAULT_OVERLAP_SECS,
      });
      if (prepData && prepData.progress && prepData.progress.job_id) {
        expectedJobId = String(prepData.progress.job_id);
      }
    } else {
      this.onLog(
        `⚠️ Bridge offline. Run in terminal:\n` +
          `   python3 audio/bin/prep_interview_audio.py "${projectId}/data/audio/${relSourcePath}"`
      );
    }

    await this.bridgeClient.waitForFfmpegCompletion({
      projectId,
      relDirForBridge,
      itemHandle: activeItemDesc.itemHandle,
      bridgeOnline,
      minUpdatedAtSec: prepStartedSec,
      expectedJobId,
      isCancelled,
      onProgress: (prog, pct) => {
        updateChunkProgressFn(true, `FFmpeg ${prog.part_label || ""}`, pct, prog.message || "");
      },
    });

    if (typeof ctx.clearForceRechunkFn === "function") {
      ctx.clearForceRechunkFn();
    }
    const postInspect = await inspectItemFn();
    updateChunkProgressFn(false);
    return postInspect.detectedChunks;
  }

  static async _readDiskSynthesisPartial(itemHandle, ver) {
    const partVerFile = AudioxConfig.formatSynthesisPartialFilename(ver);
    for (const fname of [AudioxConfig.FILES.SYNTHESIS_PARTIAL_MD, partVerFile]) {
      try {
        const txt = (await FsHandleStore.readTextFile(itemHandle, fname)).trim();
        if (txt.length >= AudioxConfig.VALIDATION.MIN_SYNTHESIS_SECTION_CHARS) {
          return txt;
        }
      } catch (_) {}
    }
    return "";
  }

  static _estimateSynthesisIncomingTokens(preloadedContextFiles, runState, itemContext = "") {
    const specChars = (preloadedContextFiles || []).reduce(
      (sum, f) => sum + ((f && f.content ? f.content.length : 0) || 0),
      0
    );
    const cachedLen = (runState.cachedVerbatimTranscript || "").length;
    const partsLen = Object.values(runState.partTranscripts || {}).reduce(
      (sum, t) => sum + String(t || "").length,
      0
    );
    const transcriptChars = Math.max(cachedLen, partsLen);
    return Math.ceil(
      (specChars +
        transcriptChars +
        String(itemContext || "").length +
        SYNTHESIS_PROMPT_AND_OUTPUT_HEADROOM_CHARS) /
        4
    );
  }

  async _prepareStepTurnChat(params) {
    const {
      ctx,
      isSynthesisStep,
      packedContextFiles,
      itemContext,
      tab,
      desiredModel,
      currentChunk,
      stepId,
      skipModelCheck,
      subPartIdx,
    } = params;
    const { projectId, collectionId, itemName, ver, verifyOnly, runState } = ctx;
    if (!isSynthesisStep) {
      const chatPrep = await this.transcriptionTracker.prepareChunkTurn({
        tab,
        projectId,
        collectionId,
        itemName,
        currentChunk,
        stepId,
        desiredModel,
        verifyOnly,
        skipModelCheck,
        retryCount: runState.retryCount,
        subPartIdx,
      });
      return { chatPrep, reusingTranscriptionChat: false };
    }

    let chatPrep = { verified: true };
    let reusingTranscriptionChat = false;
    let openedFreshSynChat = false;
    const itemKey = `${projectId}/${collectionId}/${itemName}`;
    const synKey = `${itemKey}/v${ver}`;

    if (subPartIdx === 0) {
      const incomingTok = SingleItemPipelineRunner._estimateSynthesisIncomingTokens(
        packedContextFiles,
        runState,
        itemContext
      );
      reusingTranscriptionChat = this.transcriptionTracker.canReuseChatForSynthesis(
        itemKey,
        incomingTok
      );
      if (reusingTranscriptionChat) {
        const projTok = this.transcriptionTracker.state.estimatedTokens + incomingTok;
        this.onLog(
          `♻️ Reusing active Gemini chat for ${itemName} v${ver} synthesis (~${projTok.toLocaleString()} est. tok; gear ${desiredModel})...`
        );
        this.synthesisChatOpenedForKey = synKey;
      } else if (this.synthesisChatOpenedForKey !== synKey) {
        const hadOverflow =
          this.transcriptionTracker.state.chatOpened &&
          this.transcriptionTracker.state.itemKey === itemKey;
        this.onLog(
          hadOverflow
            ? `🧹 Single-chat estimate exceeds ${AudioxConfig.CHUNKING.MAX_SINGLE_ITEM_CHAT_TOKENS.toLocaleString()}-tok cap — opening fresh chat for ${itemName} v${ver} synthesis...`
            : `🧹 Opening fresh Gemini chat for ${itemName} summary.md + details.md synthesis...`
        );
        await this.coordinator.navigateFreshChat(tab.id, tab.url, "SYNTHESIS", "NEW CHAT...");
        this.synthesisChatOpenedForKey = synKey;
        openedFreshSynChat = true;
      }
    }
    if ((runState.retryCount === 0 || openedFreshSynChat) && !skipModelCheck) {
      chatPrep = await this.coordinator.verifyOrSelectModel({
        tabId: tab.id,
        desiredModel,
        verifyOnly,
        stepId,
      });
    }
    return { chatPrep, reusingTranscriptionChat };
  }

  async _buildChunkTurnPayload(ctx, itemHandle, currentChunk, desiredModel, itemContext, subPartIdx) {
    const { runState, speakerOpts } = ctx;
    const savedPartial =
      runState.retryCount === 0 && runState.partPartialTranscripts
        ? String(runState.partPartialTranscripts[currentChunk.partIndex] || "").trim()
        : "";
    const savedPartialTs = savedPartial
      ? ChunkMetadataParser.extractLastTimestampFromMarkdown(savedPartial)
      : null;

    if (subPartIdx === 0 && !savedPartialTs) {
      const { base64 } = await FsHandleStore.readBinaryBase64(
        itemHandle,
        currentChunk.filename,
        AudioxConfig.BINARY.BASE64_SLICE_BYTES
      );
      const prevLines =
        currentChunk.partIndex > 1
          ? ChunkMetadataParser.getLastLinesFromText(
              runState.partTranscripts[currentChunk.partIndex - 1] || ""
            )
          : "";
      return {
        filesToAttach: [
          { name: currentChunk.filename, content: base64, encoding: "base64", mimeType: "audio/mp4" },
        ],
        promptText: PromptBuilder.buildChunkTranscriptionPrompt(currentChunk, prevLines, {
          ...speakerOpts,
          chunkModel: desiredModel,
          itemContext,
        }),
        activeChunkBasePartial: "",
      };
    }

    const activeChunkBasePartial =
      subPartIdx === 0
        ? savedPartial
        : String(
            (runState.partPartialTranscripts &&
              runState.partPartialTranscripts[currentChunk.partIndex]) ||
              runState.partTranscripts[currentChunk.partIndex] ||
              ""
          ).trim();
    const lastTs = ChunkMetadataParser.extractLastTimestampFromMarkdown(activeChunkBasePartial);
    let filesToAttach = [];
    if (subPartIdx === 0) {
      const { base64 } = await FsHandleStore.readBinaryBase64(
        itemHandle,
        currentChunk.filename,
        AudioxConfig.BINARY.BASE64_SLICE_BYTES
      );
      filesToAttach = [
        { name: currentChunk.filename, content: base64, encoding: "base64", mimeType: "audio/mp4" },
      ];
    }
    return {
      filesToAttach,
      promptText: PromptBuilder.buildMidChunkContinuationPrompt(
        currentChunk,
        lastTs ? lastTs.raw : currentChunk.startMMSS,
        ChunkMetadataParser.getLastLinesFromText(activeChunkBasePartial),
        desiredModel
      ),
      activeChunkBasePartial,
    };
  }

  async _buildSynthesisTurnPayload(params) {
    const {
      ctx,
      itemHandle,
      chunks,
      packedContextFiles,
      itemContext,
      desiredModel,
      reusingTranscriptionChat,
      subPartIdx,
    } = params;
    const { colHandle, itemName, projectId, projectLabel, ver, prof, speakerOpts, runState } = ctx;
    const verbatimDoc = await SingleItemPipelineRunner.persistIncrementalTranscript(
      colHandle,
      itemName,
      chunks,
      runState,
      speakerOpts
    );
    const attachedTranscriptDoc = ChunkMetadataParser.prependItemContextToDocument(
      itemContext,
      verbatimDoc
    );
    const diskPartialSyn =
      subPartIdx === 0 && runState.retryCount === 0
        ? await SingleItemPipelineRunner._readDiskSynthesisPartial(itemHandle, ver)
        : "";

    if (subPartIdx === 0 && !diskPartialSyn) {
      runState.synthesisMarkdown = "";
      const transcriptSpec = {
        name: AudioxConfig.FILES.TRANSCRIPT_MD,
        content: attachedTranscriptDoc,
        encoding: "text",
        mimeType: "text/markdown",
      };
      return {
        filesToAttach: [transcriptSpec, ...packedContextFiles],
        promptText: PromptBuilder.buildFinalSynthesisPrompt(itemName, {
          profile: prof.id,
          targetModel: desiredModel,
          targetVersion: ver,
          projectId,
          projectLabel,
          ...speakerOpts,
          targetCharsMin: prof.targetCharsMin,
          targetCharsMax: prof.targetCharsMax,
          contextAttachmentNames: packedContextFiles.map((f) => f.name),
          hasItemContext: Boolean(itemContext),
          reusingTranscriptionChat,
        }),
      };
    }

    if (subPartIdx === 0 && diskPartialSyn) {
      runState.synthesisMarkdown = diskPartialSyn;
      this.onLog(
        `♻️ Resuming ${itemName} synthesis from saved partial (${diskPartialSyn.length.toLocaleString()} chars)...`
      );
    }
    const partialSyn = (runState.synthesisMarkdown || "").trim();
    const resumeFileName = AudioxConfig.formatResumeBundleFilename(ver);
    const resumeSpec = {
      name: resumeFileName,
      content:
        `# PART 1: PARTIAL SYNTHESIS (${partialSyn.length} CHARS)\n\n${partialSyn}\n\n` +
        `${"=".repeat(80)}\n\n# PART 2: COMPLETE TRANSCRIPT FOR ${itemName}\n\n${attachedTranscriptDoc}`,
      encoding: "text",
      mimeType: "text/markdown",
    };
    return {
      filesToAttach: subPartIdx === 0 ? [resumeSpec, ...packedContextFiles] : [resumeSpec],
      promptText: PromptBuilder.buildSynthesisContinuationPrompt(
        itemName,
        subPartIdx === 0 ? 1 : subPartIdx,
        partialSyn,
        {
          hasBundledContextFile: true,
          targetModel: desiredModel,
          targetVersion: ver,
          profile: prof.id,
          resumeBundleFilename: resumeFileName,
        }
      ),
    };
  }

  async _finalizeChunkTurn(params) {
    const {
      ctx,
      itemHandle,
      chunks,
      currentChunk,
      stepId,
      subPartIdx,
      activeChunkBasePartial,
      promptText,
      pollResult,
      rawOut,
      cleaned,
      requestedOverflow,
    } = params;
    const { colHandle, itemName, speakerOpts, runState, onRefreshResumeDropdownFn, persistStateFn } =
      ctx;
    const outcome = this.transcriptionTracker.evaluateChunkTurnOutput({
      currentChunk,
      stepId,
      subPartIdx,
      activeChunkBasePartial,
      rawOut,
      cleaned,
      stalledMidStream: pollResult.stalledMidStream,
      abortedByErrorBanner: pollResult.abortedByErrorBanner,
      requestedOverflow,
    });
    this.transcriptionTracker.recordTurnUsage(
      currentChunk,
      promptText.length + rawOut.length,
      subPartIdx === 0
    );

    if (outcome.action === "continue") {
      if (!runState.partPartialTranscripts) runState.partPartialTranscripts = {};
      runState.partPartialTranscripts[currentChunk.partIndex] = outcome.combinedPart;
      delete runState.partTranscripts[currentChunk.partIndex];
      await FsHandleStore.writeTextFile(
        itemHandle,
        `${currentChunk.mdFilename}.partial`,
        outcome.combinedPart + "\n"
      );
      if (subPartIdx < AudioxConfig.VALIDATION.MAX_CONTINUATION_SUBPARTS) {
        await this._sleepCancellable(AudioxConfig.POLLING.INTER_STEP_PAUSE_MS, ctx.isCancelled);
        return await this.executeStep(ctx, true, subPartIdx + 1);
      }
      const lastRaw = outcome.lastTs ? outcome.lastTs.raw : currentChunk.startMMSS;
      throw new Error(
        `CHUNK_INCOMPLETE: ${stepId} stopped at ${lastRaw} (${Math.round(outcome.remSecs)}s remaining); saved ${currentChunk.mdFilename}.partial.`
      );
    }

    runState.partTranscripts[currentChunk.partIndex] = outcome.combinedPart;
    if (runState.partPartialTranscripts) delete runState.partPartialTranscripts[currentChunk.partIndex];
    await SingleItemPipelineRunner.persistIncrementalTranscript(colHandle, itemName, chunks, runState, {
      ...speakerOpts,
      onlyPartIndex: currentChunk.partIndex,
    });
    runState.stepMeta[stepId] = {
      status: "DONE",
      chars: (runState.partTranscripts[currentChunk.partIndex] || outcome.combinedPart).length,
    };
    this.onLog(
      `✅ Saved ${itemName}/${currentChunk.mdFilename} (${outcome.combinedPart.length.toLocaleString()} chars).`
    );
    runState.retryCount = 0;
    runState.activeStepIdx++;
    onRefreshResumeDropdownFn();
    await persistStateFn();
    await this._sleepCancellable(AudioxConfig.POLLING.INTER_STEP_PAUSE_MS, ctx.isCancelled);
    return await this.executeStep(ctx, false, 0);
  }

  async _finalizeSynthesisTurn(params) {
    const {
      ctx,
      itemHandle,
      chunks,
      itemContext,
      promptText,
      pollResult,
      cleaned,
      requestedOverflow,
      subPartIdx,
    } = params;
    const { colHandle, itemName, projectId, ver, autoClean, speakerOpts, runState } = ctx;
    if (cleaned.length < AudioxConfig.VALIDATION.MIN_EXTRACTED_MARKDOWN_CHARS) {
      throw new Error(`SHORT_OUTPUT: Extracted only ${cleaned.length} chars on SYNTHESIS.`);
    }
    const existingSyn = (runState.synthesisMarkdown || "").trim();
    runState.synthesisMarkdown = existingSyn
      ? MarkdownFenceCodec.smartJoinChunks([existingSyn, cleaned], "\n\n", true)
      : cleaned;
    const split = ChunkMetadataParser.splitSynthesisIntoSections(runState.synthesisMarkdown);
    const partialFile = AudioxConfig.formatSynthesisPartialFilename(ver);

    if (
      pollResult.stalledMidStream ||
      pollResult.abortedByErrorBanner ||
      requestedOverflow ||
      !split.hasBothSections
    ) {
      await FsHandleStore.writeTextFile(itemHandle, partialFile, runState.synthesisMarkdown + "\n");
      if (subPartIdx < AudioxConfig.VALIDATION.MAX_CONTINUATION_SUBPARTS) {
        this.onLog(`⚠️ ${itemName} Synthesis v${ver} needs continuation turn #${subPartIdx + 1}...`);
        await this._sleepCancellable(AudioxConfig.POLLING.AUTO_RETRY_DELAY_MS, ctx.isCancelled);
        return await this.executeStep(ctx, true, subPartIdx + 1);
      }
      throw new Error(`SYNTHESIS_INCOMPLETE: Saved partial to ${itemName}/${partialFile}.`);
    }

    const layerBBody = split.details || split.actions;
    const promptSha12 = LayerEpochStamper.computePromptSha12(promptText);
    runState.execSummaryMarkdown = split.summary;
    runState.actionItemsMarkdown = layerBBody;
    const verbatimDoc = await SingleItemPipelineRunner.persistIncrementalTranscript(
      colHandle,
      itemName,
      chunks,
      runState,
      speakerOpts
    );
    const written = await AudioxItemInspector.writeVersionedSynthesis(
      colHandle,
      itemName,
      ver,
      split.summary,
      layerBBody,
      verbatimDoc,
      itemContext,
      { promptSha12 }
    );
    await this.bridgeClient.syncSymlinks(projectId, ctx.relDirForBridge);

    if (autoClean) {
      const cleanRes = await SingleItemPipelineRunner.cleanSingleItemIfEligible(colHandle, itemName, ver);
      if (cleanRes.cleaned) {
        this.onLog(`🧹 Cleaned ${cleanRes.removedCount} intermediate file(s) in ${itemName}/.`);
      }
    }
    runState.stepMeta["SYNTHESIS"] = { status: `DONE v${ver} ✓`, chars: written.combinedChars };
    const detFile = written.detailsFilename || written.actionsFilename;
    this.onLog(
      `🎉 Saved ${itemName}/${written.summaryFilename}, ${detFile}, & ${written.conversationFilename}!`
    );
    return true;
  }

  /** Executes one chunk transcription or <=2-chip synthesis turn. */
  async executeStep(ctx, skipModelCheck = false, subPartIdx = 0) {
    if (ctx.isCancelled()) return false;
    const {
      colHandle,
      itemName,
      projectId,
      ver,
      prof,
      chunkModelInput,
      synthesisModelInput,
      runState,
      resolveContextFilesFn,
      persistStateFn,
      onModelHaltFn,
      onClearHaltFn,
    } = ctx;

    const chunks = await this.ensureAudioChunksOrTranscriptReady(ctx);
    if (ctx.isCancelled()) return false;
    const synthesisIdx = chunks.length + 1;
    const isSynthesisStep = runState.synthesisOnlyMode || runState.activeStepIdx === synthesisIdx;
    if (!runState.synthesisOnlyMode && runState.activeStepIdx > synthesisIdx) return true;

    if (
      isSynthesisStep &&
      !runState.synthesisOnlyMode &&
      chunks.length > 0 &&
      !SingleItemPipelineRunner.areAllChunksTranscribed(chunks, runState.partTranscripts)
    ) {
      const doneCnt = chunks.filter((c) => Boolean((runState.partTranscripts[c.partIndex] || "").trim())).length;
      throw new Error(
        `TRANSCRIPT_INCOMPLETE: Cannot synthesize ${itemName}/ while only ${doneCnt}/${chunks.length} audio chunks are transcribed.`
      );
    }

    const itemContext = await AudioxItemInspector.readItemContext(colHandle, itemName);
    let packedContextFiles = [];
    if (isSynthesisStep && subPartIdx === 0) {
      const resolvedCtx = await resolveContextFilesFn(ver);
      packedContextFiles = AudioxProjectCatalog.ensureContextPack(resolvedCtx, {
        projectId,
        targetVersion: ver,
      });
      if (packedContextFiles.length > 0) {
        this.onLog(`📎 Packed v${ver} context chip: ${packedContextFiles[0].name}`);
      }
    }

    const tab = await this.coordinator.resolveLockedTab();
    const desiredModel = isSynthesisStep
      ? synthesisModelInput || prof.synthesisModel
      : chunkModelInput || prof.chunkModel;
    const currentChunk = !isSynthesisStep ? chunks[runState.activeStepIdx - 1] : null;
    const stepId = isSynthesisStep ? "SYNTHESIS" : currentChunk.stepId;
    const { chatPrep, reusingTranscriptionChat } = await this._prepareStepTurnChat({
      ctx,
      isSynthesisStep,
      packedContextFiles,
      itemContext,
      tab,
      desiredModel,
      currentChunk,
      stepId,
      skipModelCheck,
      subPartIdx,
    });
    if (!chatPrep.verified) {
      runState.status = RUN_STATUS.WAIT_MODEL;
      onModelHaltFn(chatPrep.haltMessage);
      await persistStateFn();
      return false;
    }
    onClearHaltFn();

    if (this.coordinator && typeof this.coordinator.onStepMeta === "function") {
      this.coordinator.onStepMeta(stepId, {
        status: subPartIdx > 0 ? `STAGING Cont.${subPartIdx}` : "STAGING...",
        chars: 0,
      });
    }

    const itemHandle = await colHandle.getDirectoryHandle(itemName, { create: true });
    const payload = !isSynthesisStep
      ? await this._buildChunkTurnPayload(ctx, itemHandle, currentChunk, desiredModel, itemContext, subPartIdx)
      : await this._buildSynthesisTurnPayload({
          ctx,
          itemHandle,
          chunks,
          packedContextFiles,
          itemContext,
          desiredModel,
          reusingTranscriptionChat,
          subPartIdx,
        });

    const beforeFp = await this.coordinator.stageUploadAndSend({
      tabId: tab.id,
      files: payload.filesToAttach,
      prompt: payload.promptText,
      stepId,
      subPartIdx,
      existingChars: 0,
      isCancelled: ctx.isCancelled,
    });
    if (ctx.isCancelled()) return false;

    const pollResult = await this.coordinator.pollForTurnCompletion({
      tabId: tab.id,
      beforeFp,
      stepId,
      subPartIdx,
      isCancelled: ctx.isCancelled,
    });
    if (ctx.isCancelled()) return false;

    const rawOut = pollResult.rawMarkdown || "";
    if (rawOut.includes(PromptBuilder.MISSING_CONTEXT_STOP_TOKEN)) {
      throw new Error(`MISSING_CONTEXT: Gemini halted with ${PromptBuilder.MISSING_CONTEXT_STOP_TOKEN}.`);
    }
    const requestedOverflow = rawOut.slice(-600).includes(AudioxConfig.MARKERS.CANARY_OVERFLOW);
    const cleaned = ChunkMetadataParser.trimBrokenTrailingLineIfAborted(
      ChunkMetadataParser.extractOuterMarkdownBlock(rawOut),
      pollResult.stalledMidStream || pollResult.abortedByErrorBanner
    );

    if (!isSynthesisStep) {
      return await this._finalizeChunkTurn({
        ctx,
        itemHandle,
        chunks,
        currentChunk,
        stepId,
        subPartIdx,
        activeChunkBasePartial: payload.activeChunkBasePartial || "",
        promptText: payload.promptText,
        pollResult,
        rawOut,
        cleaned,
        requestedOverflow,
      });
    }
    return await this._finalizeSynthesisTurn({
      ctx,
      itemHandle,
      chunks,
      itemContext,
      promptText: payload.promptText,
      pollResult,
      cleaned,
      requestedOverflow,
      subPartIdx,
    });
  }
}
