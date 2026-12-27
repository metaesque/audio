/**
 * Persistence collaborator for 5-file audiox syntheses (analysis.md, zero-JSONL
 * summary.md, details.md, context.proposed.md, and reader-priority conversation.md).
 */

import { FsHandleStore } from "../core/chromex/FsHandleStore.js";
import { AudioxConfig } from "./AudioxConfig.js";
import { BatchCaptureParser } from "./BatchCaptureParser.js";
import { ChunkMetadataParser } from "./ChunkMetadataParser.js";
import { LayerEpochStamper } from "./LayerEpochStamper.js";
import { RecordsJsonlSanitizer } from "./RecordsJsonlSanitizer.js";

const MIN_BRIEF_BYTES = 80;
const STRIP_BLOCKS_RE =
  /\[(?:RECORDS_JSONL|QA_INDEX|CHAT_GEMS_INDEX)\][\s\S]*?\[\/(?:RECORDS_JSONL|QA_INDEX|CHAT_GEMS_INDEX)\]/gi;

/** Manages 5-file synthesis reads, legacy promotion, epoch rotation, and conversation stitching. */
export class ItemSynthesisStore {
  static async _readTrimmed(itemHandle, filename) {
    try {
      return String((await FsHandleStore.readTextFile(itemHandle, filename)) || "").trim();
    } catch (_) {
      return "";
    }
  }

  static async _listLayerBByVersion(itemHandle) {
    const byVer = new Map();
    try {
      for await (const entry of itemHandle.values()) {
        if (entry.kind !== "file") continue;
        const parsed = ChunkMetadataParser.parseVersionedArtifactFilename(entry.name);
        if (!parsed || (parsed.kind !== "details" && parsed.kind !== "actions")) continue;
        const prev = byVer.get(parsed.version);
        if (!prev || parsed.kind === "details") {
          byVer.set(parsed.version, { filename: entry.name, kind: parsed.kind });
        }
      }
    } catch (_) {}
    return byVer;
  }

  static async _writeRegularConversation(itemHandle, filename, sections) {
    const combined = sections.filter(Boolean).join("\n\n---\n\n") + "\n";
    if (filename === AudioxConfig.FILES.CONVERSATION_MD) {
      await FsHandleStore.removeEntryIfExists(itemHandle, filename);
    }
    await FsHandleStore.writeTextFile(itemHandle, filename, combined);
    return combined;
  }

  static _buildOrderedSections(fmtCtx, summaryMd, detailsMd, analysisMd, transcriptMd) {
    const cleanSum = String(summaryMd || "").trim();
    const cleanAna = String(analysisMd || "").trim();
    const dedupAna = cleanAna && cleanAna !== cleanSum ? cleanAna : "";
    return [fmtCtx, cleanSum, String(detailsMd || "").trim(), dedupAna, String(transcriptMd || "").trim()];
  }

  /** Scrubs JSONL/index blocks, backticks, and middle name from zero-JSONL Layer-B1 briefs. */
  static stripJsonlAndIndexBlocks(markdownText = "") {
    const withoutBlocks = String(markdownText || "").replace(STRIP_BLOCKS_RE, "");
    return RecordsJsonlSanitizer.scrubText(withoutBlocks)
      .replace(/\n{3,}/g, "\n\n")
      .trim();
  }

  /** Atomically promotes legacy Layer-A summary.md to analysis.md when analysis.md is absent. */
  static async promoteLegacySummaryToAnalysis(itemHandle, opts = {}) {
    return LayerEpochStamper.promoteLegacySummaryToAnalysis(itemHandle, opts);
  }

  /** Persists context.proposed.md without auto-renaming or overwriting human context.md. */
  static async writeItemProposedContext(collectionDirHandle, itemName, proposedMd) {
    const F = AudioxConfig.FILES;
    const itemHandle = await collectionDirHandle.getDirectoryHandle(itemName, { create: true });
    const clean = String(proposedMd || "").replace(/\x60/g, "").trim();
    if (!clean) {
      const removed = await FsHandleStore.removeEntryIfExists(itemHandle, F.CONTEXT_PROPOSED_MD);
      return { saved: false, removed, chars: 0, filename: F.CONTEXT_PROPOSED_MD };
    }
    await FsHandleStore.writeTextFile(itemHandle, F.CONTEXT_PROPOSED_MD, clean + "\n");
    return { saved: true, removed: false, chars: clean.length, filename: F.CONTEXT_PROPOSED_MD };
  }

  /** Reads analysis.md (>=200 B) first, falling back to legacy Layer-A summary.md. */
  static async readItemAnalysis(collectionDirHandle, itemName) {
    const F = AudioxConfig.FILES;
    const minBytes = AudioxConfig.VALIDATION.MIN_SYNTHESIS_CLEAN_BYTES;
    const itemHandle = await collectionDirHandle.getDirectoryHandle(itemName, { create: false });
    const anaText = await ItemSynthesisStore._readTrimmed(itemHandle, F.ANALYSIS_MD);
    if (anaText.length >= minBytes) return anaText;
    const sumText = await ItemSynthesisStore._readTrimmed(itemHandle, F.SUMMARY_MD);
    if (sumText.length >= minBytes) return sumText;
    throw new Error(`Unversioned ${F.ANALYSIS_MD} (or ${F.SUMMARY_MD}) missing or <200 B in ${itemName}/.`);
  }

  /** Reads human brief summary.md first, falling back to analysis.md when absent. */
  static async readItemSummary(collectionDirHandle, itemName) {
    const F = AudioxConfig.FILES;
    const minClean = AudioxConfig.VALIDATION.MIN_SYNTHESIS_CLEAN_BYTES;
    const itemHandle = await collectionDirHandle.getDirectoryHandle(itemName, { create: false });
    const anaText = await ItemSynthesisStore._readTrimmed(itemHandle, F.ANALYSIS_MD);
    const sumText = await ItemSynthesisStore._readTrimmed(itemHandle, F.SUMMARY_MD);
    const minSum = anaText.length >= minClean ? MIN_BRIEF_BYTES : minClean;
    if (sumText.length >= minSum) return sumText;
    if (anaText.length >= minClean) return anaText;
    throw new Error("Unversioned " + F.SUMMARY_MD + " missing or <200 B in " + itemName + "/.");
  }

  /** Fuses human-attested context.md with analysis.md (or legacy summary.md) for Layer-B runs. */
  static async readFusedAnalysisPayload(collectionDirHandle, itemName, readContextFn = null) {
    const analysisMd = await ItemSynthesisStore.readItemAnalysis(collectionDirHandle, itemName);
    let contextMd = "";
    if (typeof readContextFn === "function") {
      contextMd = await readContextFn(collectionDirHandle, itemName);
    } else if (collectionDirHandle && itemName) {
      try {
        const h = await collectionDirHandle.getDirectoryHandle(itemName, { create: false });
        contextMd = await ItemSynthesisStore._readTrimmed(h, AudioxConfig.FILES.CONTEXT_MD);
      } catch (_) {}
    }
    return {
      analysisMd,
      summaryMd: analysisMd,
      contextMd,
      fusedMd: BatchCaptureParser.fuseContextAndSummary(contextMd, analysisMd),
    };
  }

  /** Rebuilds regular conversation.md (and legacy conversation_vN.md) in reader-priority order. */
  static async refreshExistingConversations(
    collectionDirHandle,
    itemName,
    itemHandle,
    readTranscriptFn = null
  ) {
    const F = AudioxConfig.FILES;
    const cleanSummary = await ItemSynthesisStore._readTrimmed(itemHandle, F.SUMMARY_MD);
    const cleanAnalysis = await ItemSynthesisStore._readTrimmed(itemHandle, F.ANALYSIS_MD);
    if (!cleanSummary && !cleanAnalysis) return [];

    let cleanTranscript = "";
    if (typeof readTranscriptFn === "function") {
      try {
        cleanTranscript = await readTranscriptFn(collectionDirHandle, itemName);
      } catch (_) {
        return [];
      }
    } else {
      cleanTranscript = await ItemSynthesisStore._readTrimmed(itemHandle, F.TRANSCRIPT_MD);
      if (!cleanTranscript) return [];
    }

    const rawCtx = await ItemSynthesisStore._readTrimmed(itemHandle, F.CONTEXT_MD);
    const fmtCtx = ChunkMetadataParser.formatItemContextSection(rawCtx);
    const updated = [];
    let unverLayerB = "";
    for (const cand of [F.DETAILS_MD, F.ACTIONS_MD]) {
      const txt = await ItemSynthesisStore._readTrimmed(itemHandle, cand);
      if (txt.length >= MIN_BRIEF_BYTES) {
        unverLayerB = txt;
        break;
      }
    }
    if (unverLayerB) {
      await ItemSynthesisStore._writeRegularConversation(
        itemHandle,
        F.CONVERSATION_MD,
        ItemSynthesisStore._buildOrderedSections(
          fmtCtx,
          cleanSummary,
          unverLayerB,
          cleanAnalysis,
          cleanTranscript
        )
      );
      updated.push(F.CONVERSATION_MD);
    }

    const byVer = await ItemSynthesisStore._listLayerBByVersion(itemHandle);
    let newestVerBody = "";
    for (const ver of Array.from(byVer.keys()).sort((a, b) => a - b)) {
      const lbTxt = await ItemSynthesisStore._readTrimmed(itemHandle, byVer.get(ver).filename);
      if (lbTxt.length < MIN_BRIEF_BYTES) continue;
      newestVerBody = lbTxt;
      const convName = AudioxConfig.formatVersionedFilename("conversation", ver);
      await ItemSynthesisStore._writeRegularConversation(
        itemHandle,
        convName,
        ItemSynthesisStore._buildOrderedSections(
          fmtCtx,
          cleanSummary,
          lbTxt,
          cleanAnalysis,
          cleanTranscript
        )
      );
      updated.push(convName);
    }
    if (!unverLayerB && newestVerBody) {
      await ItemSynthesisStore._writeRegularConversation(
        itemHandle,
        F.CONVERSATION_MD,
        ItemSynthesisStore._buildOrderedSections(
          fmtCtx,
          cleanSummary,
          newestVerBody,
          cleanAnalysis,
          cleanTranscript
        )
      );
      updated.push(F.CONVERSATION_MD);
    }
    return updated;
  }

  /** Writes Turn-1 stamped analysis.md, optional standalone brief/proposed context, and conversations. */
  static async writeAnalysisOnly(collectionDirHandle, itemName, analysisMd, opts = {}) {
    const F = AudioxConfig.FILES;
    const itemHandle = await collectionDirHandle.getDirectoryHandle(itemName, { create: true });
    const promotedLegacy = await LayerEpochStamper.promoteLegacySummaryToAnalysis(itemHandle, opts);
    const layerAEpoch = Math.max(
      1,
      parseInt(opts.layerAEpoch, 10) || AudioxConfig.DEFAULTS.DEFAULT_LAYER_A_EPOCH
    );
    const promptSha12 = String(opts.promptSha12 || "").trim();
    if (opts.rotateAnalysis !== false) {
      await LayerEpochStamper.rotateSupersededAnalysis(itemHandle, layerAEpoch, {
        ...opts,
        promoteLegacy: false,
      });
    }

    const extracted = BatchCaptureParser.extractProposedContextBlock(String(analysisMd || ""));
    const cleanAnalysis = LayerEpochStamper.stampLayerAMarkdown(
      RecordsJsonlSanitizer.sanitizeSummaryMarkdown(extracted.cleanedMarkdown),
      { layerAEpoch, promptSha12 }
    );
    const effProposed = String(opts.proposedContextMd || extracted.proposedContextMd || "").trim();
    if (effProposed) {
      await ItemSynthesisStore.writeItemProposedContext(collectionDirHandle, itemName, effProposed);
    }
    await FsHandleStore.writeTextFile(itemHandle, F.ANALYSIS_MD, cleanAnalysis + "\n");

    let cleanBrief = "";
    if (opts.summaryMd) {
      cleanBrief = LayerEpochStamper.stampLayerAMarkdown(
        ItemSynthesisStore.stripJsonlAndIndexBlocks(opts.summaryMd),
        { layerAEpoch, promptSha12 }
      );
      await FsHandleStore.writeTextFile(itemHandle, F.SUMMARY_MD, cleanBrief + "\n");
    }
    const updatedList = await ItemSynthesisStore.refreshExistingConversations(
      collectionDirHandle,
      itemName,
      itemHandle,
      opts.readTranscriptFn
    );
    return {
      analysisFilename: F.ANALYSIS_MD,
      analysisChars: cleanAnalysis.length,
      summaryFilename: cleanBrief ? F.SUMMARY_MD : null,
      summaryChars: cleanBrief.length,
      promotedLegacy,
      proposedContextFilename: effProposed ? F.CONTEXT_PROPOSED_MD : null,
      updatedConversationFilename: updatedList.length > 0 ? updatedList[0] : null,
      updatedConversationFilenames: updatedList,
    };
  }

  /** Writes stamped summary.md (or analysis.md when opts.targetAnalysis is set) and refreshes conversations. */
  static async writeSummaryOnly(collectionDirHandle, itemName, summaryMd, opts = {}) {
    if (opts.targetAnalysis === true) {
      return ItemSynthesisStore.writeAnalysisOnly(collectionDirHandle, itemName, summaryMd, opts);
    }
    const F = AudioxConfig.FILES;
    const itemHandle = await collectionDirHandle.getDirectoryHandle(itemName, { create: true });
    const extracted = BatchCaptureParser.extractProposedContextBlock(String(summaryMd || ""));
    const layerAEpoch = Math.max(
      1,
      parseInt(opts.layerAEpoch, 10) || AudioxConfig.DEFAULTS.DEFAULT_LAYER_A_EPOCH
    );
    const cleanSummary = LayerEpochStamper.stampLayerAMarkdown(
      RecordsJsonlSanitizer.sanitizeSummaryMarkdown(extracted.cleanedMarkdown),
      { layerAEpoch, promptSha12: String(opts.promptSha12 || "") }
    );
    const effProposed = String(opts.proposedContextMd || extracted.proposedContextMd || "").trim();
    if (effProposed) {
      await ItemSynthesisStore.writeItemProposedContext(collectionDirHandle, itemName, effProposed);
    }
    await FsHandleStore.writeTextFile(itemHandle, F.SUMMARY_MD, cleanSummary + "\n");
    const updatedList = await ItemSynthesisStore.refreshExistingConversations(
      collectionDirHandle,
      itemName,
      itemHandle,
      opts.readTranscriptFn
    );
    return {
      summaryFilename: F.SUMMARY_MD,
      summaryChars: cleanSummary.length,
      proposedContextFilename: effProposed ? F.CONTEXT_PROPOSED_MD : null,
      updatedConversationFilename: updatedList.length > 0 ? updatedList[0] : null,
      updatedConversationFilenames: updatedList,
    };
  }

  static _prepareFiveFileBodies(payload, verInt, layerAEpoch, layerBEpoch, shaA, shaB, hasAna) {
    const rawAna = String(payload.analysisMd || "").trim();
    const rawSum = String(payload.summaryMd || "").trim();
    const rawDet = String(payload.layerBMd || "").trim();
    const extAna = BatchCaptureParser.extractProposedContextBlock(rawAna);
    const extSum = BatchCaptureParser.extractProposedContextBlock(rawSum);
    const extDet = BatchCaptureParser.extractProposedContextBlock(rawDet);

    const cleanAnalysis = extAna.cleanedMarkdown
      ? LayerEpochStamper.stampLayerAMarkdown(
          RecordsJsonlSanitizer.sanitizeSummaryMarkdown(extAna.cleanedMarkdown),
          { layerAEpoch, promptSha12: shaA }
        )
      : "";
    let cleanSummary = "";
    if (extSum.cleanedMarkdown) {
      cleanSummary = hasAna
        ? LayerEpochStamper.stampLayerBMarkdown(
            ItemSynthesisStore.stripJsonlAndIndexBlocks(extSum.cleanedMarkdown),
            { projectVersion: verInt, layerBEpoch, promptSha12: shaB }
          )
        : LayerEpochStamper.stampLayerAMarkdown(
            RecordsJsonlSanitizer.sanitizeSummaryMarkdown(extSum.cleanedMarkdown),
            { layerAEpoch, promptSha12: shaA }
          );
    }
    const sanDet = BatchCaptureParser.sanitizeQaIndexBlocks(extDet.cleanedMarkdown).trim();
    const cleanLayerB = sanDet
      ? LayerEpochStamper.stampLayerBMarkdown(sanDet, {
          projectVersion: verInt,
          layerBEpoch,
          promptSha12: shaB,
        })
      : "";
    const proposed = [
      payload.proposedContextMd,
      extDet.proposedContextMd,
      extSum.proposedContextMd,
      extAna.proposedContextMd,
    ]
      .map((s) => String(s || "").trim())
      .find(Boolean);
    return { cleanAnalysis, cleanSummary, cleanLayerB, proposed: proposed || "" };
  }

  /** Promotes legacy Layer-A summary, rotates stale artifacts, and writes 5-file synthesis + conversation.md. */
  static async writeFiveFileSynthesis(
      collectionDirHandle, itemName, version, payload = {}, opts = {}
  ) {
    const F = AudioxConfig.FILES;
    const verInt = Math.max(1, parseInt(version, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    const layerAEpoch = Math.max(
        1, parseInt(opts.layerAEpoch, 10) || AudioxConfig.DEFAULTS.DEFAULT_LAYER_A_EPOCH
    );
    const layerBEpoch = Math.max(
        1, parseInt(opts.layerBEpoch, 10) || AudioxConfig.DEFAULTS.DEFAULT_LAYER_B_EPOCH
    );
    const baseSha = String(opts.promptSha12 || "").trim();
    const shaA = String(opts.layerAPromptSha12 || baseSha).trim();
    const shaB = String(opts.layerBPromptSha12 || baseSha).trim();
    const itemHandle = await collectionDirHandle.getDirectoryHandle(itemName, { create: true });

    const rawAna = String(payload.analysisMd || "").trim();
    const rawSum = String(payload.summaryMd || "").trim();
    const incomingBrief =
      Boolean(rawSum) &&
      (Boolean(rawAna) ||
        opts.isLayerBSummary === true ||
        !LayerEpochStamper.isLegacyLayerASummary(rawSum));
    let promotedLegacy = null;
    if (rawAna || incomingBrief) {
      promotedLegacy = await LayerEpochStamper.promoteLegacySummaryToAnalysis(itemHandle, opts);
    }
    if (rawAna && opts.rotateAnalysis !== false) {
      await LayerEpochStamper.rotateSupersededAnalysis(itemHandle, layerAEpoch, {
        ...opts,
        promoteLegacy: false,
      });
    }

    let diskAnalysis = await ItemSynthesisStore._readTrimmed(itemHandle, F.ANALYSIS_MD);
    const hasAna = Boolean(rawAna || diskAnalysis || opts.isLayerBSummary === true);
    const prep = ItemSynthesisStore._prepareFiveFileBodies(
        { ...payload, proposedContextMd: opts.proposedContextMd || payload.proposedContextMd },
        verInt, layerAEpoch, layerBEpoch, shaA, shaB, hasAna
    );

    let rotatedDetails = null;
    try {
      rotatedDetails = await LayerEpochStamper.rotateSupersededDetails(
        itemHandle,
        verInt,
        layerBEpoch,
        { ...opts, promoteLegacy: false }
      );
    } catch (_) {}

    if (prep.proposed) {
      await ItemSynthesisStore.writeItemProposedContext(collectionDirHandle, itemName, prep.proposed);
    }
    const cleanTranscript = String(payload.transcriptMd || "").trim();
    if (cleanTranscript) {
      await FsHandleStore.writeTextFile(itemHandle, F.TRANSCRIPT_MD, cleanTranscript + "\n");
      await FsHandleStore.removeEntryIfExists(itemHandle, F.TRANSCRIPT_PARTIAL_MD);
    }
    if (prep.cleanAnalysis) {
      await FsHandleStore.writeTextFile(itemHandle, F.ANALYSIS_MD, prep.cleanAnalysis + "\n");
      diskAnalysis = prep.cleanAnalysis;
    }
    let effSummary = prep.cleanSummary;
    if (effSummary) {
      await FsHandleStore.writeTextFile(itemHandle, F.SUMMARY_MD, effSummary + "\n");
    } else {
      effSummary = await ItemSynthesisStore._readTrimmed(itemHandle, F.SUMMARY_MD);
    }
    await FsHandleStore.writeTextFile(itemHandle, F.DETAILS_MD, prep.cleanLayerB + "\n");

    const cleanContext =
      payload.contextMd !== null && payload.contextMd !== undefined
        ? String(payload.contextMd || "").trim()
        : await ItemSynthesisStore._readTrimmed(itemHandle, F.CONTEXT_MD);
    const combined = await ItemSynthesisStore._writeRegularConversation(
      itemHandle,
      F.CONVERSATION_MD,
      ItemSynthesisStore._buildOrderedSections(
        ChunkMetadataParser.formatItemContextSection(cleanContext),
        effSummary,
        prep.cleanLayerB,
        diskAnalysis,
        cleanTranscript
      )
    );
    for (const stale of [
      AudioxConfig.formatSynthesisPartialFilename(verInt),
      F.SYNTHESIS_PARTIAL_MD,
      AudioxConfig.formatResumeBundleFilename(verInt),
      F.SYNTHESIS_RESUME_BUNDLE_MD,
    ]) {
      await FsHandleStore.removeEntryIfExists(itemHandle, stale);
    }
    return {
      version: verInt,
      analysisFilename: diskAnalysis ? F.ANALYSIS_MD : null,
      summaryFilename: F.SUMMARY_MD,
      detailsFilename: F.DETAILS_MD,
      actionsFilename: F.DETAILS_MD,
      proposedContextFilename: prep.proposed ? F.CONTEXT_PROPOSED_MD : null,
      conversationFilename: F.CONVERSATION_MD,
      promotedLegacy,
      rotatedDetails,
      combinedChars: combined.length,
    };
  }

  /** Backward-compatible adapter writing versioned/unversioned synthesis artifacts via writeFiveFileSynthesis. */
  static async writeVersionedSynthesis(
    collectionDirHandle,
    itemName,
    version,
    summaryMd,
    layerBMd,
    transcriptMd,
    contextMd = null,
    opts = {}
  ) {
    return ItemSynthesisStore.writeFiveFileSynthesis(
      collectionDirHandle,
      itemName,
      version,
      {
        analysisMd: opts.analysisMd || "",
        summaryMd,
        layerBMd,
        transcriptMd,
        contextMd,
        proposedContextMd: opts.proposedContextMd || "",
      },
      opts
    );
  }
}
