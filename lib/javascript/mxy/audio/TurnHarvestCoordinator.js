import { FsHandleStore } from "../core/chromex/FsHandleStore.js";
import { AudioxConfig, BATCH_MODE, RUN_STATUS } from "./AudioxConfig.js";
import { AudioxItemInspector } from "./AudioxItemInspector.js";
import { BatchCaptureParser } from "./BatchCaptureParser.js";
import { ChunkMetadataParser } from "./ChunkMetadataParser.js";
import { ItemSynthesisStore } from "./ItemSynthesisStore.js";
import { SingleItemPipelineRunner } from "./SingleItemPipelineRunner.js";

const ROLLUP_FILE_TAG_RE =
  /\[FILE:(?:[^\]/]*\/)?((?:details|actions)-[A-Za-z0-9_-]+(?:_v\d+)?\.md)\]/i;
const SYNTHESIS_HEADING_RE =
  /^\s*#\s+(?:Forensic\s+(?:Fact|Analysis|Ledger)|(?:[A-Za-z0-9_-]+\s+)?Executive\s+(?:Human\s+Brief|Brief|Summary))\b/im;

/** Harvests visible rollup, batch, chunk transcript, and single-synthesis turns. */
export class TurnHarvestCoordinator {
  /** Binds turn coordinator, symlink bridge client, and diagnostic logger. */
  constructor(opts = {}) {
    this.coordinator = opts.coordinator;
    this.bridgeClient = opts.bridgeClient;
    this.onLog = typeof opts.onLog === "function" ? opts.onLog : () => {};
  }

  /** Maps a 4-mode batch enum to summary/actions parser requirement flags. */
  static resolveParseOptionsForMode(batchMode) {
    if (batchMode === BATCH_MODE.SUMMARIES_ONLY) {
      return { requireSummary: true, requireActions: false };
    }
    if (
      batchMode === BATCH_MODE.ACTIONS_FROM_SUMMARIES ||
      batchMode === BATCH_MODE.ACTIONS_FROM_TRANSCRIPTS
    ) {
      return { requireSummary: false, requireActions: true };
    }
    return { requireSummary: true, requireActions: true };
  }

  /** Persists one parsed 5-file or legacy item block from a batch/harvest turn. */
  static async persistParsedBatchItem(colHandle, done, ver, batchMode, transcriptMd = "", contextMd = null, opts = {}) {
    const shaOpts = opts.promptSha12 ? { promptSha12: opts.promptSha12 } : {};
    if (batchMode === BATCH_MODE.SUMMARIES_ONLY) {
      if (done.analysisMd) {
        return ItemSynthesisStore.writeAnalysisOnly(colHandle, done.itemName, done.analysisMd, {
          summaryMd: done.summaryMd || "",
          proposedContextMd: done.proposedContextMd,
          readTranscriptFn: AudioxItemInspector.readItemTranscript,
          ...shaOpts,
        });
      }
      return AudioxItemInspector.writeSummaryOnly(colHandle, done.itemName, done.summaryMd, {
        proposedContextMd: done.proposedContextMd,
        ...shaOpts,
      });
    }

    let origTrans = transcriptMd;
    if (!origTrans) {
      try {
        origTrans = await AudioxItemInspector.readItemTranscript(colHandle, done.itemName);
      } catch (_) {}
    }
    const analysisMd =
      batchMode === BATCH_MODE.FULL_SUMMARY_AND_ACTIONS ? done.analysisMd || "" : "";
    const summaryMd = done.summaryMd || "";
    const isLayerBSummary = Boolean(
      summaryMd &&
        (analysisMd ||
          batchMode === BATCH_MODE.ACTIONS_FROM_SUMMARIES ||
          batchMode === BATCH_MODE.ACTIONS_FROM_TRANSCRIPTS)
    );
    return AudioxItemInspector.writeVersionedSynthesis(
      colHandle,
      done.itemName,
      ver,
      summaryMd,
      done.detailsMd || done.actionsMd,
      origTrans,
      contextMd,
      {
        analysisMd,
        isLayerBSummary,
        proposedContextMd: done.proposedContextMd,
        layerBStem: done.layerBStem,
        ...shaOpts,
      }
    );
  }

  async _harvestRollupTurn(rawMarkdown, outDetailsName, ctx) {
    const { audioxDirHandle, projectId, ver, runState, persistStateFn } = ctx;
    const stampOpts = ver ? { projectVersion: ver, stampEpochs: true } : {};
    const rollupBody = BatchCaptureParser.parseRollupFileOutput(
      rawMarkdown,
      outDetailsName,
      stampOpts
    );
    if (rollupBody.length < AudioxConfig.VALIDATION.MIN_SYNTHESIS_SECTION_CHARS) {
      throw new Error(`Harvested rollup ${outDetailsName} is too short (${rollupBody.length} chars).`);
    }
    await FsHandleStore.writeTextFile(audioxDirHandle, outDetailsName, rollupBody + "\n");
    await this.bridgeClient.syncSymlinks(projectId, "");
    runState.activeRollupRunning = false;
    runState.status = RUN_STATUS.DONE;
    this.onLog(
      `✅ Harvested & saved rollup ${outDetailsName} (${rollupBody.length.toLocaleString()} chars)!`
    );
    await persistStateFn();
    return { kind: "rollup", continueBatch: false, continueSingle: false };
  }

  async _harvestBatchMultiFileTurn(rawMarkdown, ctx) {
    const {
      colHandle,
      projectId,
      ver,
      batchMode,
      collectionItemNames,
      relDirForItemFn,
      runState,
      reloadCollectionFn,
      persistStateFn,
    } = ctx;

    const candidates =
      runState.activePackItemNames && runState.activePackItemNames.length > 0
        ? runState.activePackItemNames
        : runState.batchQueueNames && runState.batchQueueNames.length > 0
        ? runState.batchQueueNames
        : collectionItemNames;

    const parseOpts = TurnHarvestCoordinator.resolveParseOptionsForMode(batchMode);
    const multiParsed = BatchCaptureParser.parseMultiFileOutput(rawMarkdown, candidates, ver, {
      ...parseOpts,
      stampEpochs: true,
    });
    if (multiParsed.completedItems.length === 0) {
      throw new Error("Found [FILE:...] markers, but 0 complete items matched the active Batch Mode.");
    }

    const doneSet = new Set();
    for (const done of multiParsed.completedItems) {
      const written = await TurnHarvestCoordinator.persistParsedBatchItem(
        colHandle,
        done,
        ver,
        batchMode
      );
      if (batchMode !== BATCH_MODE.SUMMARIES_ONLY || written.updatedConversationFilename) {
        await this.bridgeClient.syncSymlinks(projectId, relDirForItemFn(done.itemName));
      }
      const primaryLeaf =
        batchMode === BATCH_MODE.SUMMARIES_ONLY
          ? written.analysisFilename || written.summaryFilename
          : written.detailsFilename || written.actionsFilename;
      this.onLog(`✅ Harvested ${done.itemName}/${primaryLeaf}!`);
      doneSet.add(done.itemName);
    }

    runState.batchQueueNames = (runState.batchQueueNames || []).filter((n) => !doneSet.has(n));
    runState.activePackItemNames = [];
    await reloadCollectionFn();

    const hasMoreBatch = runState.batchQueueNames.length > 0;
    runState.status = hasMoreBatch ? RUN_STATUS.BATCH_RUNNING : RUN_STATUS.DONE;
    await persistStateFn();
    return { kind: "batch", continueBatch: hasMoreBatch, continueSingle: false };
  }

  async _harvestSingleChunkTurn(cleaned, rawMarkdown, chunks, parsedResumeStep, ctx) {
    const { colHandle, itemName, speakerOpts, targetChunkPartIndex, runState, persistStateFn } =
      ctx;

    const inferredIdx = ChunkMetadataParser.inferChunkPartIndexFromTranscript(
      cleaned,
      chunks,
      rawMarkdown
    );
    const fallbackIdx =
      Number(targetChunkPartIndex) ||
      Number(runState.activeStepIdx) ||
      (Number.isFinite(parsedResumeStep) && parsedResumeStep >= 1 ? parsedResumeStep : 1);
    const targetPartIdx = Math.max(1, Math.min(chunks.length, inferredIdx || fallbackIdx));
    const targetChunk = chunks[targetPartIdx - 1] || null;

    let candidateMd = cleaned;
    if (
      targetChunk &&
      !ChunkMetadataParser.extractLastTimestampFromMarkdown(candidateMd) &&
      rawMarkdown.includes(targetChunk.canaryToken) &&
      (candidateMd.length === 0 ||
        ChunkMetadataParser.isNoFurtherSpeechNotice(candidateMd, rawMarkdown))
    ) {
      candidateMd = `${targetChunk.startMMSS} [No further audible speech]`;
    }

    const normTs = ChunkMetadataParser.normalizeChunkTranscriptTimestamps(candidateMd, targetChunk);
    if (normTs.shifted && targetChunk) {
      this.onLog(
        `🕒 Shifted relative timestamps in harvested ${targetChunk.stepId} by +${normTs.offsetSecs}s.`
      );
    }
    if (normTs.scaled && targetChunk) {
      this.onLog(
        `🕒 Rescaled drifted timestamps in harvested ${targetChunk.stepId} (peak ${normTs.originalMaxMMSS} -> ${targetChunk.endMMSS}).`
      );
    }

    const chunkCheck = ChunkMetadataParser.validateChunkTranscriptOutput(
      normTs.text,
      rawMarkdown,
      targetChunk
    );
    if (!chunkCheck.valid) {
      throw new Error(
        `Harvested turn is not a valid timestamped chunk transcript (${chunkCheck.reason}); refusing to overwrite ${itemName}/.`
      );
    }

    runState.partTranscripts[targetPartIdx] = normTs.text;
    await SingleItemPipelineRunner.persistIncrementalTranscript(
      colHandle,
      itemName,
      chunks,
      runState,
      { ...speakerOpts, onlyPartIndex: targetPartIdx }
    );
    if (targetChunk) {
      runState.stepMeta[targetChunk.stepId] = {
        status: "DONE",
        chars: (runState.partTranscripts[targetPartIdx] || normTs.text).length,
      };
      this.onLog(`✅ Harvested & saved ${itemName}/${targetChunk.mdFilename}!`);
    }

    let nextStepIdx = chunks.length + 1;
    for (const c of chunks) {
      if (!runState.partTranscripts[c.partIndex]) {
        nextStepIdx = c.partIndex;
        break;
      }
    }
    runState.activeStepIdx = nextStepIdx;
    runState.status = RUN_STATUS.RUNNING;
    await persistStateFn();
    return { kind: "chunk", continueBatch: false, continueSingle: true };
  }

  async _harvestSingleSynthesisTurn(split, chunks, ctx) {
    const {
      colHandle,
      projectId,
      itemName,
      ver,
      speakerOpts,
      relDirForItemFn,
      runState,
      reloadCollectionFn,
      persistStateFn,
    } = ctx;

    if (!split.hasBothSections) {
      throw new Error("Harvested synthesis is missing the split marker or second section.");
    }
    const verbatimDoc = await SingleItemPipelineRunner.persistIncrementalTranscript(
      colHandle,
      itemName,
      chunks,
      runState,
      speakerOpts
    );
    const itemContext = await AudioxItemInspector.readItemContext(colHandle, itemName);
    await AudioxItemInspector.writeVersionedSynthesis(
      colHandle,
      itemName,
      ver,
      split.hasAnalysis ? split.briefSummary || split.summary : split.summary,
      split.details || split.actions,
      verbatimDoc,
      itemContext,
      {
        analysisMd: split.analysis || "",
        isLayerBSummary: Boolean(split.hasAnalysis && split.briefSummary),
        proposedContextMd: split.proposedContextMd || "",
      }
    );
    await this.bridgeClient.syncSymlinks(projectId, relDirForItemFn(itemName));
    runState.status = RUN_STATUS.DONE;
    this.onLog(`✅ Harvested & saved 5-file synthesis for ${itemName}/!`);
    await reloadCollectionFn();
    await persistStateFn();
    return { kind: "single_synthesis", continueBatch: false, continueSingle: false };
  }

  /** Extracts the latest completed response from the locked tab and saves it. */
  async harvestLastTurn(ctx) {
    const tab = await this.coordinator.resolveLockedTab();
    const resp = await this.coordinator.domRunner.sendToTab(tab.id, {
      type: "HARVEST_LAST_TURN",
    });
    if (!resp || !resp.ok || !resp.rawMarkdown) {
      throw new Error(resp ? resp.error : "No response on page.");
    }

    const rollupMatch = resp.rawMarkdown.match(ROLLUP_FILE_TAG_RE);
    if (rollupMatch && ctx.audioxDirHandle) {
      return await this._harvestRollupTurn(resp.rawMarkdown, rollupMatch[1], ctx);
    }

    const isBatchActive =
      Boolean(ctx.runState && ctx.runState.status === RUN_STATUS.BATCH_RUNNING) ||
      Boolean(ctx.runState && (ctx.runState.activePackItemNames || []).length > 0) ||
      Boolean(ctx.runState && (ctx.runState.batchQueueNames || []).length > 0);
    if (/\[FILE:[^\]]+\]/i.test(resp.rawMarkdown) && isBatchActive) {
      return await this._harvestBatchMultiFileTurn(resp.rawMarkdown, ctx);
    }

    const chunks = Array.isArray(ctx.detectedChunks) ? ctx.detectedChunks : [];
    const cleaned = ChunkMetadataParser.extractOuterMarkdownBlock(resp.rawMarkdown);
    const split = ChunkMetadataParser.splitSynthesisIntoSections(cleaned);
    const parsedResumeStep = parseInt(ctx.selectedResumeStepValue, 10);
    const effectiveIsSynthesis = Boolean(
      ctx.isSynthesisStepSelected ||
        split.hasBothSections ||
        SYNTHESIS_HEADING_RE.test(cleaned) ||
        chunks.length === 0 ||
        (chunks.length > 0 && parsedResumeStep === chunks.length + 1)
    );

    if (!effectiveIsSynthesis && /\[FILE:[^\]]+\]/i.test(resp.rawMarkdown) && ctx.collectionItemNames) {
      return await this._harvestBatchMultiFileTurn(resp.rawMarkdown, ctx);
    }
    if (!effectiveIsSynthesis) {
      return await this._harvestSingleChunkTurn(
        cleaned,
        resp.rawMarkdown,
        chunks,
        parsedResumeStep,
        ctx
      );
    }
    return await this._harvestSingleSynthesisTurn(split, chunks, ctx);
  }
}
