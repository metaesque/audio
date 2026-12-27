/**
 * Item folder inspector enforcing unversioned summary.md + versioned details_vN.md
 * (with legacy actions_vN.md read-fallback), non-promoting context.proposed.md,
 * and multi-version context.md + summary.md fusion for audiox (v2.8.0).
 */

import { FsHandleStore } from "../core/chromex/FsHandleStore.js";
import { AudioxConfig, BATCH_MODE, ITEM_STATUS } from "./AudioxConfig.js";
import { ChunkMetadataParser } from "./ChunkMetadataParser.js";
import { ItemSynthesisStore } from "./ItemSynthesisStore.js";
import { LayerEpochStamper } from "./LayerEpochStamper.js";

const MIN_LAYER_B_STUB_BYTES = 80;
const SKIP_SUBDIRS = new Set(["_legacy_archive", "legacy", "old", ".git", "__pycache__"]);
export const BATCH_SCOPE = Object.freeze({
  FROM_SELECTED_TO_NEWEST: "FROM_SELECTED_TO_NEWEST",
  ALL_NEWEST_FIRST: "ALL_NEWEST_FIRST",
  ALL_OLDEST_FIRST: "ALL_OLDEST_FIRST",
});

/** Inspects item folders, manages context.md vs context.proposed.md, and writes syntheses. */
export class AudioxItemInspector {
  static _scanRawFileSizes(itemName, fileSizesInput) {
    const F = AudioxConfig.FILES;
    const V = AudioxConfig.VALIDATION;
    const entries =
      fileSizesInput instanceof Map
        ? Array.from(fileSizesInput.entries())
        : Object.entries(fileSizesInput || {});
    const sizes = new Map();
    const chunks = [];
    const partMdIndices = new Set();
    const detVers = new Set();
    const actVers = new Set();
    const convVers = new Map();

    for (const [fname, rawBytes] of entries) {
      const sz = Math.max(0, Number(rawBytes) || 0);
      sizes.set(fname, sz);
      const parsedChunk = ChunkMetadataParser.parseChunkFilename(fname, itemName);
      if (parsedChunk && sz > 0) chunks.push(parsedChunk);
      const mPartMd = String(fname).match(F.PART_MD_REGEX);
      if (mPartMd && sz >= V.MIN_DISK_SECTION_CHARS) partMdIndices.add(parseInt(mPartMd[1], 10));
      const parsedVer = ChunkMetadataParser.parseVersionedArtifactFilename(fname);
      if (parsedVer) {
        if (parsedVer.kind === "details" && sz >= MIN_LAYER_B_STUB_BYTES) detVers.add(parsedVer.version);
        else if (parsedVer.kind === "actions" && sz >= MIN_LAYER_B_STUB_BYTES) actVers.add(parsedVer.version);
        else if (parsedVer.kind === "conversation" && sz >= V.MIN_CONVERSATION_CLEAN_BYTES) {
          convVers.set(parsedVer.version, sz);
        }
      }
    }
    chunks.sort((a, b) => a.partIndex - b.partIndex);
    return { sizes, chunks, partMdIndices, detVers, actVers, convVers };
  }

  static _resolveUnversionedLayerBVersion(sizes, targetVer, itemMeta) {
    const F = AudioxConfig.FILES;
    const hasUnverDet = (sizes.get(F.DETAILS_MD) || 0) >= MIN_LAYER_B_STUB_BYTES;
    const hasUnverAct = (sizes.get(F.ACTIONS_MD) || 0) >= MIN_LAYER_B_STUB_BYTES;
    if (!hasUnverDet && !hasUnverAct) return { version: null, isDetails: false };
    const meta = itemMeta && typeof itemMeta === "object" ? itemMeta : {};
    const parsedHdr =
      meta.detailsHeader && typeof meta.detailsHeader === "object"
        ? meta.detailsHeader
        : typeof meta.detailsMarkdown === "string"
        ? LayerEpochStamper.parseLayerBHeader(meta.detailsMarkdown)
        : null;
    const explicitVer = parseInt(
      (parsedHdr && parsedHdr.projectVersion) ||
        meta.detailsProjectVersion ||
        meta.projectVersion ||
        meta.project_version ||
        0,
      10
    );
    if (Number.isInteger(explicitVer) && explicitVer > 0) {
      return { version: explicitVer, isDetails: hasUnverDet };
    }
    if (typeof meta.detailsMarkdown === "string" && meta.detailsMarkdown.trim()) {
      const mH1 = meta.detailsMarkdown.match(/^#\s+[^\n]*\bv(\d+)\b/im);
      if (mH1) return { version: parseInt(mH1[1], 10), isDetails: hasUnverDet };
    }
    return { version: targetVer, isDetails: hasUnverDet };
  }

  static _computeStatusDisplay(st) {
    const mk = (status, statusLabel, optionBadge) => ({ status, statusLabel, optionBadge });
    const hVer = st.highestLayerBVersion;
    const hasLaOrSum = Boolean(st.hasLayerA || st.hasSummary);
    const hasCompleteSynthesis = st.hasAnalysis ? st.hasSummary : st.hasSummary;
    if (st.archived && (hasLaOrSum || hVer !== null)) {
      const vTag = hVer ? ` v${hVer}` : "";
      return mk(ITEM_STATUS.ARCHIVED, `Archived${vTag}`, `📌 [Archived${vTag}]`);
    }
    if (st.hasIncompleteChunkTranscripts) {
      const denom = st.expectedTotal || st.chunks.length;
      const lbl =
        st.chunks.length === denom
          ? `Chunks ${st.completedChunkMdCount}/${denom} Transcribed`
          : `Chunks Partial ${st.chunks.length}/${denom}`;
      const bdg =
        st.completedChunkMdCount > 0
          ? `⏳ [Transcribed ${st.completedChunkMdCount}/${denom}]`
          : `⏳ [Chunks ${st.chunks.length}]`;
      return mk(ITEM_STATUS.CHUNKS_PARTIAL, lbl, bdg);
    }
    if (st.skipLayerB && st.hasAnalysis && st.hasSummary) {
      return mk(ITEM_STATUS.CURRENT, "Current (Layer-A)", "✓ [Layer-A]");
    }
    if (hasCompleteSynthesis && st.layerBVers.has(st.targetVer)) {
      return mk(ITEM_STATUS.CURRENT, `Current v${st.targetVer}`, `✓ [v${st.targetVer}]`);
    }
    if (hasLaOrSum && hVer !== null && hVer < st.targetVer) {
      return mk(ITEM_STATUS.STALE, `Sum + v${hVer} → v${st.targetVer}`, `↻ [Sum + v${hVer} → v${st.targetVer}]`);
    }
    if (hasCompleteSynthesis && hVer !== null && hVer > st.targetVer) {
      return mk(ITEM_STATUS.CURRENT, `Ahead v${hVer}`, `✓ [v${hVer}]`);
    }
    if (st.hasAnalysis && !st.hasSummary && st.hasTargetLayerB && st.hasTranscript) {
      return mk(ITEM_STATUS.PENDING_SYNTHESIS, `Ana + v${hVer} → Needs Brief`, `◐ [v${hVer} → Brief]`);
    }
    if (st.hasAnalysis && !st.hasSummary && st.hasTranscript) {
      return mk(
        ITEM_STATUS.PENDING_SYNTHESIS,
        `Analysis Only → Needs v${st.targetVer}`,
        `◐ [Ana Only → v${st.targetVer}]`
      );
    }
    if (st.hasSummary && st.hasTranscript) {
      return mk(ITEM_STATUS.PENDING_SYNTHESIS, `Sum Only → Needs v${st.targetVer}`, `◐ [Sum Only → v${st.targetVer}]`);
    }
    if (!st.hasSummary && st.hasTargetLayerB && st.hasTranscript) {
      return mk(ITEM_STATUS.PENDING_SYNTHESIS, `Details v${hVer} Only → Needs Sum`, `◐ [v${hVer} → Sum]`);
    }
    if (st.hasTranscript) return mk(ITEM_STATUS.PENDING_SYNTHESIS, "Unanalyzed", "○ [Unanalyzed]");
    if (st.chunks.length > 0) {
      const lbl =
        st.chunks.length === st.expectedTotal
          ? `Chunks Ready ${st.chunks.length}`
          : `Chunks Partial ${st.chunks.length}/${st.expectedTotal}`;
      return mk(ITEM_STATUS.CHUNKS_PARTIAL, lbl, `⏳ [Chunks ${st.chunks.length}]`);
    }
    return mk(
      ITEM_STATUS.RAW_AUDIO,
      st.hasSourceAudio ? "Raw Audio" : "Empty",
      st.hasSourceAudio ? "🎙️ [Raw Audio]" : "∅ [Empty]"
    );
  }

  static _resolveTranscriptAndLayerAFlags(sizes, chunks, partMdIndices, isCompleteChunkSet, actionCount) {
    const F = AudioxConfig.FILES;
    const V = AudioxConfig.VALIDATION;
    const analysisBytes = sizes.get(F.ANALYSIS_MD) || 0;
    const summaryBytes = sizes.get(F.SUMMARY_MD) || 0;
    const hasAnalysis = analysisBytes >= V.MIN_SYNTHESIS_CLEAN_BYTES;
    const minSumBytes = hasAnalysis ? MIN_LAYER_B_STUB_BYTES : V.MIN_SYNTHESIS_CLEAN_BYTES;
    const hasSummary = summaryBytes >= minSumBytes;
    const hasLayerA = hasAnalysis || hasSummary;
    const completedChunkMdCount = chunks.filter((c) => partMdIndices.has(c.partIndex)).length;
    const standaloneTranscriptBytes = sizes.get(F.TRANSCRIPT_MD) || 0;
    const hasStandaloneTranscript = standaloneTranscriptBytes >= V.MIN_TRANSCRIPT_CLEAN_BYTES;
    const hasTranscriptPartial = (sizes.get(F.TRANSCRIPT_PARTIAL_MD) || 0) > 0;
    const hasUnfinishedActiveChunks =
      chunks.length > 0 &&
      (!isCompleteChunkSet || completedChunkMdCount < chunks.length) &&
      (!hasStandaloneTranscript ||
        (completedChunkMdCount > 0 && !hasLayerA && actionCount === 0));
    return {
      analysisBytes,
      summaryBytes,
      hasAnalysis,
      hasSummary,
      hasLayerA,
      completedChunkMdCount,
      standaloneTranscriptBytes,
      hasStandaloneTranscript,
      hasTranscriptPartial,
      hasIncompleteChunkTranscripts: hasTranscriptPartial || hasUnfinishedActiveChunks,
    };
  }

  /** Classifies item status across 5-file (analysis.md + summary.md + details.md) and legacy layouts. */
  static classifyItemFiles(itemName, fileSizesInput, targetVersion, itemMeta = null) {
    const F = AudioxConfig.FILES;
    const V = AudioxConfig.VALIDATION;
    const targetVer = Math.max(1, parseInt(targetVersion, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    const { sizes, chunks, partMdIndices, detVers, actVers, convVers } =
      AudioxItemInspector._scanRawFileSizes(itemName, fileSizesInput);
    const unverInfo = AudioxItemInspector._resolveUnversionedLayerBVersion(sizes, targetVer, itemMeta);
    if (unverInfo.version !== null) {
      if (unverInfo.isDetails) detVers.add(unverInfo.version);
      else actVers.add(unverInfo.version);
    }

    const expectedTotal = chunks.length > 0 ? chunks[0].totalParts : 0;
    const isCompleteChunkSet =
      expectedTotal > 0 &&
      chunks.length === expectedTotal &&
      chunks.every((c, idx) => c.partIndex === idx + 1);
    const layerBVers = new Set([...detVers, ...actVers]);
    const completedDetailsVersions = Array.from(detVers).sort((a, b) => a - b);
    const completedActionVersions = Array.from(layerBVers).sort((a, b) => a - b);
    const highestLayerBVersion =
      completedActionVersions.length > 0
        ? completedActionVersions[completedActionVersions.length - 1]
        : null;
    const hasTargetLayerB =
      layerBVers.has(targetVer) || (highestLayerBVersion !== null && highestLayerBVersion > targetVer);

    const flags = AudioxItemInspector._resolveTranscriptAndLayerAFlags(
      sizes,
      chunks,
      partMdIndices,
      isCompleteChunkSet,
      completedActionVersions.length
    );
    const contextBytes = sizes.get(F.CONTEXT_MD) || 0;
    const proposedContextBytes = sizes.get(F.CONTEXT_PROPOSED_MD) || 0;
    const hasSourceAudio = (sizes.get(F.SOURCE_AUDIO) || 0) > 0;
    const legacyConvBytes = Math.max(
      sizes.get(F.CONVERSATION_MD) || 0,
      convVers.size > 0 ? Math.max(...convVers.values()) : 0
    );
    const hasLegacyConversation = legacyConvBytes >= V.MIN_CONVERSATION_CLEAN_BYTES;
    const hasTranscript =
      !flags.hasIncompleteChunkTranscripts && (flags.hasStandaloneTranscript || hasLegacyConversation);
    const effectiveTranscriptBytes = flags.hasStandaloneTranscript
      ? flags.standaloneTranscriptBytes
      : hasLegacyConversation
      ? legacyConvBytes
      : 0;

    const archived = Boolean(itemMeta && itemMeta.archived === true);
    const skipLayerB = Boolean(itemMeta && itemMeta.skipLayerB === true);
    const disp = AudioxItemInspector._computeStatusDisplay({
      archived, skipLayerB, hasAnalysis: flags.hasAnalysis, hasSummary: flags.hasSummary,
      hasLayerA: flags.hasLayerA, highestLayerBVersion,
      hasIncompleteChunkTranscripts: flags.hasIncompleteChunkTranscripts, expectedTotal, chunks,
      completedChunkMdCount: flags.completedChunkMdCount, layerBVers, targetVer,
      hasTargetLayerB, hasTranscript, hasSourceAudio,
    });
    const ctxBadge = contextBytes > 0 ? " 📝" : proposedContextBytes > 0 ? " 💡" : "";
    const highestDet =
      completedDetailsVersions.length > 0
        ? completedDetailsVersions[completedDetailsVersions.length - 1]
        : null;

    return {
      itemName, targetVersion: targetVer, hasSourceAudio,
      hasStandaloneTranscript: flags.hasStandaloneTranscript, hasTranscript,
      hasTranscriptPartial: flags.hasTranscriptPartial,
      hasIncompleteChunkTranscripts: flags.hasIncompleteChunkTranscripts,
      completedChunkMdCount: flags.completedChunkMdCount, effectiveTranscriptBytes,
      hasContext: contextBytes > 0, contextBytes,
      hasProposedContext: proposedContextBytes > 0, proposedContextBytes,
      hasAnalysis: flags.hasAnalysis, analysisBytes: flags.analysisBytes,
      hasSummary: flags.hasSummary, summaryBytes: flags.summaryBytes, hasLayerA: flags.hasLayerA,
      hasTargetDetails: detVers.has(targetVer), hasTargetActions: hasTargetLayerB,
      chunks, isCompleteChunkSet,
      completedVersions: flags.hasSummary ? completedActionVersions : [],
      completedDetailsVersions, completedActionVersions,
      highestVersion: flags.hasSummary ? highestLayerBVersion : null,
      highestDetailsVersion: highestDet, highestActionVersion: highestLayerBVersion, archived,
      status: disp.status, statusLabel: disp.statusLabel, optionBadge: disp.optionBadge,
      optionLabel: `${disp.optionBadge}${ctxBadge} ${itemName}`,
      cleanEligibility: ChunkMetadataParser.evaluateCleanEligibility(sizes),
      needsTranscription:
        flags.hasIncompleteChunkTranscripts || (!hasTranscript && (hasSourceAudio || chunks.length > 0)),
      needsSummary: !archived && hasTranscript && !flags.hasLayerA,
      needsSynthesis:
        !archived &&
        hasTranscript &&
        (disp.status === ITEM_STATUS.PENDING_SYNTHESIS || disp.status === ITEM_STATUS.STALE),
    };
  }

  /** Inspects an item directory handle and parses Layer-A and Layer-B headers. */
  static async inspectItemDir(collectionDirHandle, itemName, targetVersion) {
    const F = AudioxConfig.FILES;
    const itemHandle = await collectionDirHandle.getDirectoryHandle(itemName, { create: false });
    const fileSizes = new Map();
    for await (const entry of itemHandle.values()) {
      if (entry.kind !== "file") continue;
      try {
        fileSizes.set(entry.name, (await entry.getFile()).size);
      } catch (_) {
        if (entry.name === F.SOURCE_AUDIO || ChunkMetadataParser.parseChunkFilename(entry.name, itemName)) {
          fileSizes.set(entry.name, 1);
        }
      }
    }
    let itemMeta = {};
    if (fileSizes.has(F.ITEM_META_JSON)) {
      try {
        itemMeta = JSON.parse(await FsHandleStore.readTextFile(itemHandle, F.ITEM_META_JSON)) || {};
      } catch (_) {}
    }
    let analysisHeader = null;
    if ((fileSizes.get(F.ANALYSIS_MD) || 0) >= MIN_LAYER_B_STUB_BYTES) {
      try {
        const anaMd = await FsHandleStore.readTextFile(itemHandle, F.ANALYSIS_MD);
        analysisHeader = LayerEpochStamper.parseLayerAHeader(anaMd);
      } catch (_) {}
    }
    let detailsMarkdown = "";
    if ((fileSizes.get(F.DETAILS_MD) || 0) >= MIN_LAYER_B_STUB_BYTES) {
      try {
        detailsMarkdown = await FsHandleStore.readTextFile(itemHandle, F.DETAILS_MD);
      } catch (_) {}
    }
    const detailsHeader = detailsMarkdown ? LayerEpochStamper.parseLayerBHeader(detailsMarkdown) : null;
    return {
      ...AudioxItemInspector.classifyItemFiles(itemName, fileSizes, targetVersion, {
        ...itemMeta,
        analysisHeader,
        detailsHeader,
        detailsMarkdown,
      }),
      itemHandle,
      fileSizes,
      analysisHeader,
      detailsHeader,
      itemMeta,
    };
  }

  /** Scans collection item subdirectories and aggregates status counts. */
  static async scanCollectionItems(collectionDirHandle, targetVersion) {
    const counts = { total: 0, current: 0, stale: 0, pending: 0, rawAudio: 0, archived: 0 };
    if (!collectionDirHandle) return { items: [], counts };
    const F = AudioxConfig.FILES;
    const candidateNames = [];
    for await (const entry of collectionDirHandle.values()) {
      if (entry.kind !== "directory" || entry.name.startsWith(".") || SKIP_SUBDIRS.has(entry.name)) continue;
      if (F.ITEM_DIR_REGEX.test(entry.name)) {
        candidateNames.push(entry.name);
        continue;
      }
      try {
        const sub = await collectionDirHandle.getDirectoryHandle(entry.name, { create: false });
        for await (const s of sub.values()) {
          if (s.kind === "file" && (s.name === F.TRANSCRIPT_MD || s.name === F.SOURCE_AUDIO || s.name === F.CONTEXT_MD)) {
            candidateNames.push(entry.name);
            break;
          }
        }
      } catch (_) {}
    }
    candidateNames.sort();
    const items = [];
    for (const name of candidateNames) {
      try {
        const desc = await AudioxItemInspector.inspectItemDir(collectionDirHandle, name, targetVersion);
        if (!desc.hasSourceAudio && !desc.hasTranscript && desc.chunks.length === 0) continue;
        items.push(desc);
        counts.total++;
        if (desc.status === ITEM_STATUS.CURRENT) counts.current++;
        else if (desc.status === ITEM_STATUS.STALE) counts.stale++;
        else if (desc.status === ITEM_STATUS.PENDING_SYNTHESIS) counts.pending++;
        else if (desc.status === ITEM_STATUS.ARCHIVED) counts.archived++;
        else counts.rawAudio++;
      } catch (_) {}
    }
    return { items, counts };
  }

  /** Filters and orders eligible item descriptors for the 4-mode batch queue. */
  static filterBatchQueue(itemDescriptors, opts = {}) {
    const list = Array.isArray(itemDescriptors) ? itemDescriptors : [];
    const includePending = opts.includePending !== false;
    const includeStale = opts.includeStale !== false;
    const scopeMode = opts.scopeMode || BATCH_SCOPE.ALL_OLDEST_FIRST;
    const batchMode = opts.batchMode || BATCH_MODE.FULL_SUMMARY_AND_ACTIONS;
    const selectedName = String(opts.selectedItemName || "").trim();

    let windowed = list;
    if (scopeMode === BATCH_SCOPE.FROM_SELECTED_TO_NEWEST && selectedName) {
      const selIdx = list.findIndex((i) => i && i.itemName === selectedName);
      if (selIdx >= 0) windowed = list.slice(selIdx);
    }

    const eligible = windowed.filter((item) => {
      if (!item || item.archived || !item.hasTranscript || item.hasIncompleteChunkTranscripts) return false;
      const hasLayerA = Boolean(item.hasLayerA || item.hasAnalysis || item.hasSummary);
      if (batchMode === BATCH_MODE.SUMMARIES_ONLY) return !hasLayerA;
      if (batchMode === BATCH_MODE.ACTIONS_FROM_SUMMARIES) {
        if (!hasLayerA) return false;
        return (
          (includePending && item.status === ITEM_STATUS.PENDING_SYNTHESIS) ||
          (includeStale && item.status === ITEM_STATUS.STALE)
        );
      }
      if (batchMode === BATCH_MODE.ACTIONS_FROM_TRANSCRIPTS) {
        const effTarget =
          parseInt(opts.targetVersion, 10) || item.targetVersion || AudioxConfig.DEFAULTS.TARGET_VERSION;
        const actVers = Array.isArray(item.completedActionVersions) ? item.completedActionVersions : [];
        const highestAct =
          item.highestActionVersion !== undefined && item.highestActionVersion !== null
            ? item.highestActionVersion
            : actVers.length > 0
            ? actVers[actVers.length - 1]
            : null;
        if (actVers.includes(effTarget) || (highestAct !== null && highestAct >= effTarget)) return false;
        return highestAct === null ? includePending : includeStale;
      }
      return (
        (includePending && item.status === ITEM_STATUS.PENDING_SYNTHESIS) ||
        (includeStale && item.status === ITEM_STATUS.STALE)
      );
    });
    return scopeMode === BATCH_SCOPE.ALL_NEWEST_FIRST ? eligible.slice().reverse() : eligible;
  }

  /** Updates item_meta.json archived status for itemName inside collectionDirHandle. */
  static async setItemArchived(collectionDirHandle, itemName, archived) {
    const itemHandle = await collectionDirHandle.getDirectoryHandle(itemName, { create: false });
    let meta = {};
    try {
      meta = JSON.parse(await FsHandleStore.readTextFile(itemHandle, AudioxConfig.FILES.ITEM_META_JSON)) || {};
    } catch (_) {}
    meta.archived = Boolean(archived);
    meta.updatedAt = new Date().toISOString();
    await FsHandleStore.writeTextFile(
      itemHandle,
      AudioxConfig.FILES.ITEM_META_JSON,
      JSON.stringify(meta, null, 2) + "\n"
    );
    return meta;
  }

  /** Reads strictly human-attested context.md (never reading unpromoted context.proposed.md). */
  static async readItemContext(collectionDirHandle, itemName) {
    if (!collectionDirHandle || !itemName) return "";
    try {
      const itemHandle = await collectionDirHandle.getDirectoryHandle(itemName, { create: false });
      return String(await FsHandleStore.readTextFile(itemHandle, AudioxConfig.FILES.CONTEXT_MD) || "").trim();
    } catch (_) {
      return "";
    }
  }

  /** Reads optional LLM-proposed context.proposed.md without treating it as attested context.md. */
  static async readItemProposedContext(collectionDirHandle, itemName) {
    if (!collectionDirHandle || !itemName) return "";
    try {
      const itemHandle = await collectionDirHandle.getDirectoryHandle(itemName, { create: false });
      return String(
        await FsHandleStore.readTextFile(itemHandle, AudioxConfig.FILES.CONTEXT_PROPOSED_MD) || ""
      ).trim();
    } catch (_) {
      return "";
    }
  }

  /** Persists context.proposed.md without auto-renaming or overwriting human context.md. */
  static async writeItemProposedContext(collectionDirHandle, itemName, proposedMd) {
    return ItemSynthesisStore.writeItemProposedContext(collectionDirHandle, itemName, proposedMd);
  }

  /** Writes human-attested context.md and refreshes regular conversation.md. */
  static async writeItemContext(collectionDirHandle, itemName, contextMd) {
    const F = AudioxConfig.FILES;
    const itemHandle = await collectionDirHandle.getDirectoryHandle(itemName, { create: true });
    const clean = String(contextMd || "").trim();
    const removed = clean ? false : await FsHandleStore.removeEntryIfExists(itemHandle, F.CONTEXT_MD);
    if (clean) await FsHandleStore.writeTextFile(itemHandle, F.CONTEXT_MD, clean + "\n");
    const updated = await ItemSynthesisStore.refreshExistingConversations(
      collectionDirHandle,
      itemName,
      itemHandle,
      AudioxItemInspector.readItemTranscript
    );
    return {
      saved: Boolean(clean),
      removed,
      chars: clean.length,
      updatedConversationFilenames: updated,
    };
  }

  /** Reads analysis.md (>=200 B) first, falling back to legacy Layer-A summary.md. */
  static async readItemAnalysis(collectionDirHandle, itemName) {
    return ItemSynthesisStore.readItemAnalysis(collectionDirHandle, itemName);
  }

  /** Reads human brief summary.md first, falling back to analysis.md when absent. */
  static async readItemSummary(collectionDirHandle, itemName) {
    return ItemSynthesisStore.readItemSummary(collectionDirHandle, itemName);
  }

  /** Reads and fuses human-attested context.md + analysis.md (or legacy summary.md) for Layer B. */
  static async readFusedSummaryPayload(collectionDirHandle, itemName) {
    return ItemSynthesisStore.readFusedAnalysisPayload(
      collectionDirHandle,
      itemName,
      AudioxItemInspector.readItemContext
    );
  }

  /** Reads unversioned details.md first, falling back to legacy _vN.md files. */
  static async readItemLayerB(collectionDirHandle, itemName, version = null) {
    const F = AudioxConfig.FILES;
    const hasExplicitVer = version !== null && version !== undefined && String(version).trim() !== "";
    const verInt = Math.max(1, parseInt(version, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    const itemHandle = await collectionDirHandle.getDirectoryHandle(itemName, { create: false });
    try {
      const unverTxt = (await FsHandleStore.readTextFile(itemHandle, F.DETAILS_MD)).trim();
      if (unverTxt.length >= MIN_LAYER_B_STUB_BYTES) {
        const hdr = LayerEpochStamper.parseLayerBHeader(unverTxt);
        if (!hasExplicitVer || !hdr.projectVersion || hdr.projectVersion === verInt) {
          return {
            filename: F.DETAILS_MD,
            version: hdr.projectVersion || verInt,
            layerBEpoch: hdr.layerBEpoch,
            promptSha12: hdr.promptSha12,
            content: unverTxt,
          };
        }
      }
    } catch (_) {}
    for (const fname of [
      AudioxConfig.formatVersionedFilename(F.LAYER_B_STEM, verInt),
      AudioxConfig.formatVersionedFilename(F.LEGACY_LAYER_B_STEM, verInt),
      F.ACTIONS_MD,
    ]) {
      try {
        const txt = (await FsHandleStore.readTextFile(itemHandle, fname)).trim();
        if (txt.length >= MIN_LAYER_B_STUB_BYTES) return { filename: fname, version: verInt, content: txt };
      } catch (_) {}
    }
    throw new Error(`No ${F.DETAILS_MD}, details_v${verInt}.md, or actions_v${verInt}.md in ${itemName}/.`);
  }

  /** Reads verbatim transcript.md with fallback extraction from conversation.md. */
  static async readItemTranscript(collectionDirHandle, itemName) {
    const F = AudioxConfig.FILES;
    const V = AudioxConfig.VALIDATION;
    const itemHandle = await collectionDirHandle.getDirectoryHandle(itemName, { create: false });
    try {
      const direct = (await FsHandleStore.readTextFile(itemHandle, F.TRANSCRIPT_MD)).trim();
      if (direct.length >= V.MIN_TRANSCRIPT_CLEAN_BYTES) return direct;
    } catch (_) {}
    let newestVer = 0;
    let newestConvName = "";
    for await (const entry of itemHandle.values()) {
      if (entry.kind !== "file") continue;
      const p = ChunkMetadataParser.parseVersionedArtifactFilename(entry.name);
      if (p && p.kind === "conversation" && p.version > newestVer) {
        newestVer = p.version;
        newestConvName = entry.name;
      }
    }
    for (const cand of [F.CONVERSATION_MD, newestConvName].filter(Boolean)) {
      try {
        const extracted = ChunkMetadataParser.extractVerbatimTranscriptFromConversation(
          await FsHandleStore.readTextFile(itemHandle, cand)
        );
        if (extracted.length >= V.MIN_CONVERSATION_CLEAN_BYTES) return extracted;
      } catch (_) {}
    }
    throw new Error(`No valid ${F.TRANSCRIPT_MD} found in ${itemName}/.`);
  }

  /** Writes stamped summary.md (or analysis.md via opts.targetAnalysis) and conversation.md. */
  static async writeSummaryOnly(collectionDirHandle, itemName, summaryMd, opts = {}) {
    return ItemSynthesisStore.writeSummaryOnly(collectionDirHandle, itemName, summaryMd, {
      readTranscriptFn: AudioxItemInspector.readItemTranscript,
      ...opts,
    });
  }

  /** Promotes legacy Layer-A summary, rotates stale details, and writes synthesis + conversation.md. */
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
    return ItemSynthesisStore.writeVersionedSynthesis(
      collectionDirHandle,
      itemName,
      version,
      summaryMd,
      layerBMd,
      transcriptMd,
      contextMd,
      opts
    );
  }
}
