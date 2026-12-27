/**
 * Pure parser for audio chunk filenames, cumulative [MM:SS] offsets, 0-based
 * relative timestamp auto-shifting on Part 02+, monotonic overrun rescaling
 * across all parts, chunk output timestamp/refusal verification, self-healing
 * chunk part inference, outer 3..6-backtick fences, summary-first splits, and
 * two-tier cleanup parity (audiox v2.6.2).
 */

import { MarkdownFenceCodec } from "../core/markdown/MarkdownFenceCodec.js";
import { AudioxConfig } from "./AudioxConfig.js";
import { SynthesisOutputParser } from "./SynthesisOutputParser.js";

const MODEL_REFUSAL_RE =
  /^\s*(?:i(?:'m|\s+am)\s+sorry\b|sorry,\s+i\b|i\s+(?:cannot|can't|am\s+unable\s+to)\s+(?:access|listen|hear|transcribe|process|open)|please\s+(?:attach|upload|provide)\s+the\s+audio|(?:#+\s*)?(?:\*\*)?HARD[\s_-]+STOP\b)/i;

const NO_FURTHER_SPEECH_RE =
  /\b(?:(?:no|zero)\s+(?:(?:further|more|additional|remaining|new|audible|intelligible|spoken|clear|discernible)\s+){0,3}(?:speech|audio|dialogue|words|conversation|voices?)|end\s+of\s+(?:the\s+)?(?:audio|recording|clip)|only\s+(?:silence|ambient\s+noise|background\s+noise|room\s+tone)|silence\s+(?:until|through|for\s+the\s+remainder|to\s+the\s+end)|audio\s+ends\s+at)\b/i;

const NON_TRANSCRIPT_SECTION_HEAD_RE =
  /^(?:<!--\s*===\s*AUDIOX_ITEM_CONTEXT_START|#\s+Authoritative\s+User-Provided\s+Context\b|#\s+Forensic\s+(?:Fact|Analysis|Ledger)\b|#\s+(?:[A-Za-z0-9_-]+\s+)?Executive\s+(?:Human\s+Brief|Brief|Summary)\b|#\s+Extracted\s+Strategic\s+Synthesis\b|#\s+[^\n]*(?:Contextual\s+(?:Intelligence|Dossier)|Q&A\s*&\s*Action\s+Dossier|Strategic\s+(?:Deltas|Impact)|Action\s+(?:Plan|Items))\b)/i;

const BRACKET_TIMESTAMP_GLOBAL_RE = /\[(?:(\d{1,2}):)?(\d{1,3}):(\d{2})\]/g;

export class ChunkMetadataParser {
  static formatCumulativeMMSS(totalSecs) {
    const safeSecs = Math.max(0, Math.round(Number(totalSecs) || 0));
    const secPerMin = AudioxConfig.TIME.SECONDS_PER_MINUTE;
    const mm = Math.floor(safeSecs / secPerMin);
    const ss = safeSecs % secPerMin;
    return `[${String(mm).padStart(2, "0")}:${String(ss).padStart(2, "0")}]`;
  }

  static parseChunkFilename(filename, recordingDirName = "") {
    const m = String(filename || "").match(AudioxConfig.FILES.CHUNK_FILE_REGEX);
    if (!m) return null;

    const partIndex = parseInt(m[1], 10);
    const totalParts = parseInt(m[2], 10);
    const sh = parseInt(m[3], 10);
    const sm = parseInt(m[4], 10);
    const ss = m[5] !== undefined ? parseInt(m[5], 10) : 0;
    const eh = parseInt(m[6], 10);
    const em = parseInt(m[7], 10);
    const es = m[8] !== undefined ? parseInt(m[8], 10) : 0;

    const secPerMin = AudioxConfig.TIME.SECONDS_PER_MINUTE;
    const secPerHr = AudioxConfig.TIME.SECONDS_PER_HOUR;
    const startTotalSecs = sh * secPerHr + sm * secPerMin + ss;
    const endTotalSecs = eh * secPerHr + em * secPerMin + es;
    const durationSecs = Math.max(0, endTotalSecs - startTotalSecs);
    const durMin = Math.floor(durationSecs / secPerMin);
    const durSec = durationSecs % secPerMin;

    const startMMSS = ChunkMetadataParser.formatCumulativeMMSS(startTotalSecs);
    const endMMSS = ChunkMetadataParser.formatCumulativeMMSS(endTotalSecs);
    const mdFilename = filename.replace(/\.(m4a|mp3|wav)$/i, ".md");
    const stepId = `PART_${String(partIndex).padStart(2, "0")}`;

    return {
      filename,
      mdFilename,
      recordingDir: recordingDirName,
      partIndex,
      totalParts,
      stepId,
      canaryToken: `${stepId}_INTACT`,
      startTotalSecs,
      endTotalSecs,
      durationSecs,
      durationLabel: `${durMin}m${String(durSec).padStart(2, "0")}s`,
      startHHMMSS: `${String(sh).padStart(2, "0")}h${String(sm).padStart(2, "0")}m${String(ss).padStart(2, "0")}s`,
      endHHMMSS: `${String(eh).padStart(2, "0")}h${String(em).padStart(2, "0")}m${String(es).padStart(2, "0")}s`,
      startMMSS,
      endMMSS,
      offsetRangeLabel: `${startMMSS} → ${endMMSS}`,
    };
  }

  static parseVersionedArtifactFilename(filename) {
    const m = String(filename || "").match(AudioxConfig.FILES.VERSIONED_ARTIFACT_REGEX);
    return m ? { kind: m[1].toLowerCase(), version: parseInt(m[2], 10) } : null;
  }

  static extractTimestampRangeFromMarkdown(mdText) {
    if (!mdText) return null;
    const matches = Array.from(String(mdText).matchAll(BRACKET_TIMESTAMP_GLOBAL_RE));
    if (matches.length === 0) return null;

    const secPerHr = AudioxConfig.TIME.SECONDS_PER_HOUR;
    const secPerMin = AudioxConfig.TIME.SECONDS_PER_MINUTE;
    const parsed = matches.map((m) => {
      const hh = m[1] !== undefined ? parseInt(m[1], 10) : 0;
      const mm = parseInt(m[2], 10);
      const ss = parseInt(m[3], 10);
      return { raw: m[0], totalSecs: hh * secPerHr + mm * secPerMin + ss };
    });

    let minSecs = parsed[0].totalSecs;
    let maxSecs = parsed[0].totalSecs;
    for (const item of parsed) {
      if (item.totalSecs < minSecs) minSecs = item.totalSecs;
      if (item.totalSecs > maxSecs) maxSecs = item.totalSecs;
    }
    return {
      count: parsed.length,
      first: parsed[0],
      last: parsed[parsed.length - 1],
      minSecs,
      maxSecs,
    };
  }

  static extractLastTimestampFromMarkdown(mdText) {
    const range = ChunkMetadataParser.extractTimestampRangeFromMarkdown(mdText);
    return range ? range.last : null;
  }

  /**
   * Normalizes chunk transcript timestamps in two monotonic passes:
   * 1) Shifts 0-based clip-relative timestamps on Part 02+ by `+chunk.startTotalSecs`.
   * 2) Rescales drifted overrun timestamps (e.g., `34:12` on a `30:00` chunk)
   *    linearly back onto `[chunk.startTotalSecs, chunk.endTotalSecs]`.
   */
  static normalizeChunkTranscriptTimestamps(mdText, chunk = null) {
    const clean = String(mdText || "").trim();
    const baseResult = {
      text: clean,
      shifted: false,
      offsetSecs: 0,
      scaled: false,
      originalMaxMMSS: null,
    };
    if (!clean || !chunk || !(chunk.durationSecs > 0)) return baseResult;

    const secPerHr = AudioxConfig.TIME.SECONDS_PER_HOUR;
    const secPerMin = AudioxConfig.TIME.SECONDS_PER_MINUTE;
    const durSecs = Math.max(1, Number(chunk.durationSecs) || 0);
    const maxDriftRatio = AudioxConfig.CHUNKING.MAX_TIMESTAMP_DRIFT_RATIO || 1.6;
    const overrunTol = AudioxConfig.CHUNKING.TIMESTAMP_OVERRUN_TOLERANCE_SECS || 15;
    const maxDriftedSpan = Math.max(durSecs + 30, Math.round(durSecs * maxDriftRatio));

    let workingText = clean;
    let shifted = false;
    let offsetSecs = 0;

    if (chunk.partIndex > 1 && chunk.startTotalSecs >= 60) {
      const r1 = ChunkMetadataParser.extractTimestampRangeFromMarkdown(workingText);
      if (!r1) return baseResult;
      const firstWindowCap = Math.min(300, Math.max(60, durSecs * 0.5));
      const startsFromZero =
        r1.minSecs < chunk.startTotalSecs - 30 && r1.first.totalSecs < firstWindowCap;
      if (startsFromZero && r1.maxSecs <= maxDriftedSpan) {
        offsetSecs = chunk.startTotalSecs;
        shifted = true;
        workingText = workingText.replace(
          BRACKET_TIMESTAMP_GLOBAL_RE,
          (_full, hhRaw, mmRaw, ssRaw) => {
            const rel =
              (hhRaw !== undefined ? parseInt(hhRaw, 10) : 0) * secPerHr +
              parseInt(mmRaw, 10) * secPerMin +
              parseInt(ssRaw, 10);
            return ChunkMetadataParser.formatCumulativeMMSS(rel + offsetSecs);
          }
        );
      }
    }

    const r2 = ChunkMetadataParser.extractTimestampRangeFromMarkdown(workingText);
    let scaled = false;
    let originalMaxMMSS = null;

    if (
      r2 &&
      r2.minSecs >= chunk.startTotalSecs - 15 &&
      r2.last.totalSecs >= r2.maxSecs - 30 &&
      r2.maxSecs > chunk.endTotalSecs
    ) {
      const observedSpan = r2.maxSecs - chunk.startTotalSecs;
      if (r2.maxSecs > chunk.endTotalSecs + overrunTol && observedSpan <= maxDriftedSpan) {
        scaled = true;
        originalMaxMMSS = ChunkMetadataParser.formatCumulativeMMSS(r2.maxSecs);
        workingText = workingText.replace(
          BRACKET_TIMESTAMP_GLOBAL_RE,
          (full, hhRaw, mmRaw, ssRaw) => {
            const rawSec =
              (hhRaw !== undefined ? parseInt(hhRaw, 10) : 0) * secPerHr +
              parseInt(mmRaw, 10) * secPerMin +
              parseInt(ssRaw, 10);
            if (rawSec < chunk.startTotalSecs) return full;
            const rel = rawSec - chunk.startTotalSecs;
            const mapped =
              chunk.startTotalSecs + Math.min(durSecs, Math.round((rel * durSecs) / observedSpan));
            return ChunkMetadataParser.formatCumulativeMMSS(mapped);
          }
        );
      } else if (r2.maxSecs <= chunk.endTotalSecs + overrunTol) {
        workingText = workingText.replace(
          BRACKET_TIMESTAMP_GLOBAL_RE,
          (full, hhRaw, mmRaw, ssRaw) => {
            const rawSec =
              (hhRaw !== undefined ? parseInt(hhRaw, 10) : 0) * secPerHr +
              parseInt(mmRaw, 10) * secPerMin +
              parseInt(ssRaw, 10);
            return rawSec > chunk.endTotalSecs
              ? ChunkMetadataParser.formatCumulativeMMSS(chunk.endTotalSecs)
              : full;
          }
        );
      }
    }

    return { text: workingText, shifted, offsetSecs, scaled, originalMaxMMSS };
  }

  static isNoFurtherSpeechNotice(cleanedMd, rawResponse = "") {
    const probe = String(cleanedMd || "").trim() || String(rawResponse || "").trim();
    if (!probe || probe.length > 600 || MODEL_REFUSAL_RE.test(probe)) return false;
    return NO_FURTHER_SPEECH_RE.test(probe);
  }

  static inferChunkPartIndexFromTranscript(cleanedMd, chunks = [], rawResponse = "") {
    const list = Array.isArray(chunks) ? chunks : [];
    if (list.length === 0) return null;

    const rawStr = String(rawResponse || "");
    const cleanStr = String(cleanedMd || "");

    const canaryMatch = rawStr.match(/\[Canary:\s*PART_0*(\d+)_INTACT\]/i);
    if (canaryMatch) {
      const idx = parseInt(canaryMatch[1], 10);
      if (idx >= 1 && idx <= list.length) return idx;
    }

    const headerMatch = cleanStr.match(/^\s*##\s+Part\s+0*(\d+)\s+of\s+\d+\b/im);
    if (headerMatch) {
      const idx = parseInt(headerMatch[1], 10);
      if (idx >= 1 && idx <= list.length) return idx;
    }

    const range = ChunkMetadataParser.extractTimestampRangeFromMarkdown(cleanStr);
    if (!range) return null;

    const matching = list.filter(
      (c) => range.minSecs >= c.startTotalSecs - 15 && range.maxSecs <= c.endTotalSecs + 20
    );
    if (matching.length === 1) {
      const matched = matching[0];
      if (matched.partIndex >= 2 || list.length === 1) return matched.partIndex;
      const maxOtherDur = Math.max(0, ...list.slice(1).map((c) => Number(c.durationSecs) || 0));
      if (range.maxSecs > maxOtherDur + 20) return 1;
    }
    return null;
  }

  static validateChunkTranscriptOutput(cleanedMd, rawResponse = "", chunk = null) {
    const clean = String(cleanedMd || "").trim();
    const rawStr = String(rawResponse || "");
    const fail = (reason) => ({
      valid: false,
      reason,
      lastTimestamp: null,
      hasIntactCanary: false,
      hasOverflowCanary: false,
    });

    if (clean.length < AudioxConfig.VALIDATION.MIN_EXTRACTED_MARKDOWN_CHARS) {
      return fail("too_short");
    }
    if (clean.length < 800 && MODEL_REFUSAL_RE.test(clean)) {
      return fail("model_refusal");
    }
    const lastTimestamp = ChunkMetadataParser.extractLastTimestampFromMarkdown(clean);
    if (!lastTimestamp) {
      return fail("missing_timestamps");
    }

    const expectedCanary = chunk && chunk.canaryToken ? String(chunk.canaryToken) : "";
    const hasIntactCanary = expectedCanary
      ? rawStr.includes(expectedCanary)
      : /\[Canary:\s*PART_\d+_INTACT\]/i.test(rawStr);
    return {
      valid: true,
      reason: "ok",
      lastTimestamp,
      hasIntactCanary,
      hasOverflowCanary: rawStr.includes(AudioxConfig.MARKERS.CANARY_OVERFLOW),
    };
  }

  static formatPartSectionHeader(chunk) {
    const tag = String(chunk.partIndex).padStart(2, "0");
    const tot = String(chunk.totalParts).padStart(2, "0");
    return `## Part ${tag} of ${tot} (${chunk.startMMSS} to ${chunk.endMMSS})`;
  }

  static formatItemContextSection(contextMd) {
    const clean = String(contextMd || "").trim();
    if (!clean) return "";
    const M = AudioxConfig.MARKERS;
    return [M.ITEM_CONTEXT_START, M.ITEM_CONTEXT_HEADING, "", clean, M.ITEM_CONTEXT_END].join("\n");
  }

  static prependItemContextToDocument(contextMd, documentMd) {
    const docClean = String(documentMd || "").trim();
    const ctxSection = ChunkMetadataParser.formatItemContextSection(contextMd);
    if (!ctxSection) return docClean ? docClean + "\n" : "";
    if (!docClean) return ctxSection + "\n";
    return `${ctxSection}\n\n---\n\n${docClean}\n`;
  }

  static trimBrokenTrailingLineIfAborted(text, wasAbortedMidStream) {
    if (!text) return "";
    const cleaned = String(text).trim();
    if (!wasAbortedMidStream) return cleaned;
    const lastNewlineIdx = cleaned.lastIndexOf("\n");
    return lastNewlineIdx > cleaned.length * 0.7
      ? cleaned.slice(0, lastNewlineIdx).trim()
      : cleaned;
  }

  static getLastLinesFromText(
    rawText,
    lineCount = AudioxConfig.VALIDATION.BOUNDARY_STITCH_LINE_COUNT
  ) {
    const prevText = String(rawText || "").trim();
    if (!prevText) return "";
    const lines = prevText
      .split("\n")
      .map((l) => l.trim())
      .filter(
        (l) =>
          l &&
          !l.startsWith("<!--") &&
          !l.endsWith("-->") &&
          !/^\[(?:Canary|Turn1Pad|PackEof):/i.test(l) &&
          !/^---+$/.test(l)
      );
    return lines.slice(-lineCount).join("\n");
  }

  static extractOuterMarkdownBlock(rawResponse) {
    return MarkdownFenceCodec.unwrapOuterFence(rawResponse, {
      dominanceRatio: AudioxConfig.VALIDATION.CODE_BLOCK_DOMINANCE_RATIO,
      trailerTags: ["Canary", "Turn1Pad", "PackEof"],
    });
  }

  /** Splits single-turn synthesis output across 5-file FILE tags or split markers. */
  static splitSynthesisIntoSections(rawSynthesisMd) {
    if (!rawSynthesisMd) {
      return {
        analysis: "",
        briefSummary: "",
        details: "",
        actionItems: "",
        execSummary: "",
        actions: "",
        summary: "",
        proposedContextMd: "",
        hasAnalysis: false,
        hasBothSections: false,
      };
    }
    const minSec = AudioxConfig.VALIDATION.MIN_SYNTHESIS_SECTION_CHARS;
    const sp = SynthesisOutputParser.splitSynthesisIntoSections(rawSynthesisMd);
    const minSum = sp.hasAnalysis ? 80 : minSec;
    const summary = sp.summary || "";
    const details = sp.details || "";
    const hasBoth = summary.length >= minSum && details.length >= minSec;
    return {
      analysis: sp.analysis || "",
      briefSummary: sp.briefSummary || "",
      details,
      actionItems: details,
      execSummary: summary,
      actions: details,
      summary,
      proposedContextMd: sp.proposedContextMd || "",
      hasAnalysis: Boolean(sp.hasAnalysis),
      hasSummary: Boolean(sp.hasSummary),
      hasDetails: Boolean(sp.hasDetails),
      hasBothSections: hasBoth,
    };
  }

  static extractVerbatimTranscriptFromConversation(conversationMd) {
    const raw = String(conversationMd || "").replace(/\r\n/g, "\n").trim();
    if (!raw) return "";

    const m = raw.match(/(?:^|\n)(#\s+Verbatim Master Transcript\b[\s\S]*)$/i);
    if (m && m[1]) return m[1].trim();

    const ytFrontmatterIdx = raw.indexOf("\n---\n\n---\nvideo_id:");
    if (ytFrontmatterIdx !== -1) return raw.slice(ytFrontmatterIdx + 6).trim();

    const mYt = raw.match(/(?:^|\n)(##\s+Verbatim Time-Coded Transcript\b[\s\S]*)$/i);
    if (mYt && mYt[1]) return mYt[1].trim();

    const mPart1 = raw.match(/(?:^|\n)(##\s+Part\s+0*1\s+of\s+\d+\b[\s\S]*)$/i);
    if (mPart1 && mPart1[1]) return mPart1[1].trim();

    const sections = raw.split(/\n\s*---+\s*\n/).map((s) => s.trim()).filter(Boolean);
    if (sections.length >= 2) {
      let startIdx = 0;
      while (
        startIdx < sections.length - 1 &&
        NON_TRANSCRIPT_SECTION_HEAD_RE.test(sections[startIdx])
      ) {
        startIdx++;
      }
      if (startIdx > 0) return sections.slice(startIdx).join("\n\n---\n\n").trim();
    }
    return raw;
  }

  static isPartialArtifactFilename(filename) {
    const low = String(filename || "").toLowerCase();
    return low.endsWith(".partial") || low.includes(".partial.");
  }

  /** Returns true when filename is a permanent source or synthesis artifact. */
  static isProtectedFilename(filename) {
    const name = String(filename || "");
    const F = AudioxConfig.FILES;
    if (
      name === F.SOURCE_AUDIO ||
      name === F.TRANSCRIPT_MD ||
      name === F.CONTEXT_MD ||
      name === F.CONTEXT_PROPOSED_MD ||
      name === F.ANALYSIS_MD ||
      name === F.SUMMARY_MD ||
      name === F.DETAILS_MD ||
      name === F.ACTIONS_MD ||
      name === F.CONVERSATION_MD ||
      name === F.CONVERSATION_HTML ||
      name === F.LEGACY_EXEC_SUMMARY_MD ||
      name === F.LEGACY_ACTION_ITEMS_MD ||
      name === F.META_MD ||
      name === F.CONTEXT_JSON ||
      name === F.PROJECT_JSON ||
      name === F.CHANNELS_JSON ||
      name === F.ITEM_META_JSON ||
      F.ROLLUP_BUNDLE_REGEX.test(name) ||
      F.ROLLUP_DETAILS_REGEX.test(name) ||
      F.ROLLUP_ACTIONS_REGEX.test(name)
    ) {
      return true;
    }
    return F.VERSIONED_ARTIFACT_REGEX.test(name);
  }

  static isRemovableIntermediateFilename(filename) {
    const name = String(filename || "");
    if (
      !name ||
      ChunkMetadataParser.isPartialArtifactFilename(name) ||
      ChunkMetadataParser.isProtectedFilename(name)
    ) {
      return false;
    }
    const F = AudioxConfig.FILES;
    if (
      name === F.PROGRESS_JSON ||
      name === F.SEGMENTS_CSV ||
      name === F.NORMALIZED_MASTER_AUDIO ||
      name === F.LEGACY_VERBATIM_ATTACHMENT_MD ||
      name === F.SYNTHESIS_RESUME_BUNDLE_MD ||
      F.RESUME_BUNDLE_VER_REGEX.test(name) ||
      F.TRANSCRIPT_PACK_REGEX.test(name)
    ) {
      return true;
    }
    return (
      F.CHUNK_FILE_REGEX.test(name) || F.PART_MD_REGEX.test(name) || F.RAW_SEG_REGEX.test(name)
    );
  }

  static hasAudioFootprint(filenames) {
    const F = AudioxConfig.FILES;
    for (const fname of filenames || []) {
      if (
        fname === F.SOURCE_AUDIO ||
        F.CHUNK_FILE_REGEX.test(fname) ||
        F.RAW_SEG_REGEX.test(fname) ||
        fname === F.PROGRESS_JSON ||
        fname === F.SEGMENTS_CSV ||
        fname === F.NORMALIZED_MASTER_AUDIO
      ) {
        return true;
      }
    }
    return false;
  }

  static _collectCleanInventory(fileSizesInput) {
    const entries =
      fileSizesInput instanceof Map
        ? Array.from(fileSizesInput.entries())
        : Object.entries(fileSizesInput || {});
    const F = AudioxConfig.FILES;
    const inv = {
      sizes: new Map(),
      partialFiles: [],
      removableFiles: [],
      removableBytes: 0,
      sumByVer: new Map(),
      detByVer: new Map(),
      actByVer: new Map(),
      convByVer: new Map(),
      metaByVer: new Map(),
      audioChunks: new Map(),
      partMdSizes: new Map(),
    };
    for (const [fname, rawBytes] of entries) {
      const sz = Math.max(0, Number(rawBytes) || 0);
      inv.sizes.set(fname, sz);
      const mAud = String(fname).match(F.CHUNK_FILE_REGEX);
      if (mAud) {
        inv.audioChunks.set(parseInt(mAud[1], 10), {
          totalParts: parseInt(mAud[2], 10),
          size: sz,
        });
      }
      const mPmd = String(fname).match(F.PART_MD_REGEX);
      if (mPmd) inv.partMdSizes.set(parseInt(mPmd[1], 10), sz);
      const parsedVer = ChunkMetadataParser.parseVersionedArtifactFilename(fname);
      if (parsedVer) {
        if (parsedVer.kind === "summary") inv.sumByVer.set(parsedVer.version, sz);
        else if (parsedVer.kind === "details") inv.detByVer.set(parsedVer.version, sz);
        else if (parsedVer.kind === "actions") inv.actByVer.set(parsedVer.version, sz);
        else if (parsedVer.kind === "conversation") inv.convByVer.set(parsedVer.version, sz);
        else if (parsedVer.kind === "meta") inv.metaByVer.set(parsedVer.version, sz);
      }
      if (ChunkMetadataParser.isPartialArtifactFilename(fname)) {
        inv.partialFiles.push(fname);
      } else if (ChunkMetadataParser.isRemovableIntermediateFilename(fname)) {
        inv.removableFiles.push(fname);
        inv.removableBytes += sz;
      }
    }
    inv.removableFiles.sort();
    inv.partialFiles.sort();
    return inv;
  }

  static _checkAudioChunkParity(audioChunks, partMdSizes, reasons) {
    if (audioChunks.size === 0) return;
    const minDisk = AudioxConfig.VALIDATION.MIN_DISK_SECTION_CHARS;
    const totals = new Set();
    let validAudioCount = 0;
    for (const info of audioChunks.values()) {
      if (info.totalParts > 0) totals.add(info.totalParts);
      if (info.size > 0) validAudioCount++;
    }
    const expectedTotal = totals.size > 0 ? Math.max(...totals) : audioChunks.size;
    let completeIndexSet = totals.size <= 1 && validAudioCount === expectedTotal;
    for (let k = 1; completeIndexSet && k <= expectedTotal; k++) {
      const entry = audioChunks.get(k);
      if (!entry || entry.size <= 0) completeIndexSet = false;
    }
    if (!completeIndexSet) {
      reasons.push(`audio chunk set incomplete (${validAudioCount}/${expectedTotal})`);
      return;
    }
    let readyMd = 0;
    for (let k = 1; k <= expectedTotal; k++) {
      if ((partMdSizes.get(k) || 0) >= minDisk) readyMd++;
    }
    if (readyMd < expectedTotal) {
      reasons.push(`chunk transcripts incomplete (${readyMd}/${expectedTotal} part .md files)`);
    }
  }

  static _hasCompletedSynthesisPair(inv) {
    const F = AudioxConfig.FILES;
    const minSyn = AudioxConfig.VALIDATION.MIN_SYNTHESIS_CLEAN_BYTES;
    const unverAna = inv.sizes.get(F.ANALYSIS_MD) || 0;
    const unverSum = inv.sizes.get(F.SUMMARY_MD) || 0;
    const unverLayerB = Math.max(
      inv.sizes.get(F.DETAILS_MD) || 0,
      inv.sizes.get(F.ACTIONS_MD) || 0
    );
    const hasVerLayerB =
      Array.from(inv.detByVer.values()).some((sz) => sz >= 80) ||
      Array.from(inv.actByVer.values()).some((sz) => sz >= 80);
    const hasFiveFileSyn =
      unverAna >= minSyn && unverSum >= 80 && (unverLayerB >= 80 || hasVerLayerB);
    const hasLegacyModernSyn = unverSum >= minSyn && (unverLayerB >= 80 || hasVerLayerB);
    const hasModernSyn = hasFiveFileSyn || hasLegacyModernSyn;

    let hasVersionedSyn = false;
    for (const [ver, sBytes] of inv.sumByVer.entries()) {
      const lbBytes = Math.max(inv.detByVer.get(ver) || 0, inv.actByVer.get(ver) || 0);
      if (sBytes >= minSyn && lbBytes >= 80) {
        hasVersionedSyn = true;
        break;
      }
    }
    const hasMetaOrLegacy =
      Array.from(inv.metaByVer.values()).some((sz) => sz >= minSyn) ||
      (inv.sizes.get(F.META_MD) || 0) >= minSyn ||
      ((inv.sizes.get(F.LEGACY_EXEC_SUMMARY_MD) || 0) >= minSyn &&
        (inv.sizes.get(F.LEGACY_ACTION_ITEMS_MD) || 0) >= 80);
    return {
      hasModernSyn,
      hasVersionedSyn,
      hasAnySyn: hasModernSyn || hasVersionedSyn || hasMetaOrLegacy,
    };
  }

  /** Evaluates two-tier chunk cleanup invariants across unversioned details.md and legacy _vN artifacts. */
  static evaluateCleanEligibility(fileSizesInput) {
    const F = AudioxConfig.FILES;
    const V = AudioxConfig.VALIDATION;
    const inv = ChunkMetadataParser._collectCleanInventory(fileSizesInput);
    const isAudioItem = ChunkMetadataParser.hasAudioFootprint(Array.from(inv.sizes.keys()));
    const origBytes = inv.sizes.get(F.SOURCE_AUDIO) || 0;
    const transBytes = inv.sizes.get(F.TRANSCRIPT_MD) || 0;
    const maxVerConv = inv.convByVer.size > 0 ? Math.max(...inv.convByVer.values()) : 0;
    const effectiveConvBytes = Math.max(inv.sizes.get(F.CONVERSATION_MD) || 0, maxVerConv);

    const reasons = [];
    if (isAudioItem && origBytes <= 0) reasons.push(`${F.SOURCE_AUDIO} missing or 0 B`);
    ChunkMetadataParser._checkAudioChunkParity(inv.audioChunks, inv.partMdSizes, reasons);

    if (effectiveConvBytes < V.MIN_CONVERSATION_CLEAN_BYTES) {
      reasons.push(
        `conversation(_vN).md < ${V.MIN_CONVERSATION_CLEAN_BYTES} B (${effectiveConvBytes} B)`
      );
    }

    const syn = ChunkMetadataParser._hasCompletedSynthesisPair(inv);
    if (syn.hasModernSyn || syn.hasVersionedSyn || !isAudioItem) {
      if (transBytes < V.MIN_TRANSCRIPT_CLEAN_BYTES) {
        reasons.push(`${F.TRANSCRIPT_MD} < ${V.MIN_TRANSCRIPT_CLEAN_BYTES} B (${transBytes} B)`);
      }
    }
    if (!syn.hasAnySyn) reasons.push("synthesis incomplete");
    if (inv.partialFiles.length > 0) {
      reasons.push(`${inv.partialFiles.length} .partial file(s) present`);
    }

    const eligible = reasons.length === 0;
    return {
      eligible,
      isAudioItem,
      alreadyCleaned: eligible && inv.removableFiles.length === 0,
      reasons,
      partialFiles: inv.partialFiles,
      removableFiles: inv.removableFiles,
      removableBytes: inv.removableBytes,
    };
  }
}
