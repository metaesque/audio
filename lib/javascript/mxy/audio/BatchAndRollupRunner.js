/**
 * Orchestrates 4-mode multi-item batch runs (`FULL_SUMMARY_AND_ACTIONS`,
 * `SUMMARIES_ONLY`, `ACTIONS_FROM_SUMMARIES`, `ACTIONS_FROM_TRANSCRIPTS`),
 * 3-kind cross-collection rollup runs, Turn-1 `Turn1Pad` verification,
 * and delegates manual turn harvesting to `TurnHarvestCoordinator` (v2.6.1).
 */

import { FsHandleStore } from "../core/chromex/FsHandleStore.js";
import { WorkerTimer } from "../core/chromex/WorkerTimer.js";
import { AudioxConfig, BATCH_MODE, RUN_STATUS } from "./AudioxConfig.js";
import { AudioxItemInspector } from "./AudioxItemInspector.js";
import { AudioxProjectCatalog } from "./AudioxProjectCatalog.js";
import { BatchCaptureParser } from "./BatchCaptureParser.js";
import { LayerEpochStamper } from "./LayerEpochStamper.js";
import { PromptBuilder } from "./PromptBuilder.js";
import { SingleItemPipelineRunner } from "./SingleItemPipelineRunner.js";
import { TurnHarvestCoordinator } from "./TurnHarvestCoordinator.js";

const CANCEL_SLICE_MS = 250;

export class BatchAndRollupRunner {
  constructor(opts = {}) {
    this.coordinator = opts.coordinator;
    this.bridgeClient = opts.bridgeClient;
    this.sleepFn = opts.sleepFn || ((ms) => WorkerTimer.sleep(ms));
    this.onLog = typeof opts.onLog === "function" ? opts.onLog : () => {};
    this.turnHarvester = new TurnHarvestCoordinator({
      coordinator: this.coordinator,
      bridgeClient: this.bridgeClient,
      onLog: this.onLog,
    });
  }

  async _sleepCancellable(totalMs, isCancelled = () => false) {
    if (this.coordinator && typeof this.coordinator.sleepCancellable === "function") {
      await this.coordinator.sleepCancellable(totalMs, isCancelled);
      return;
    }
    const target = Math.max(0, Number(totalMs) || 0);
    let elapsed = 0;
    while (elapsed < target) {
      if (isCancelled()) throw new Error("USER_PAUSED: Paused.");
      const step = Math.min(CANCEL_SLICE_MS, target - elapsed);
      await this.sleepFn(step);
      elapsed += step;
    }
    if (isCancelled()) throw new Error("USER_PAUSED: Paused.");
  }

  static resolveParseOptionsForMode(batchMode) {
    return TurnHarvestCoordinator.resolveParseOptionsForMode(batchMode);
  }

  async _resolvePackedContext(resolveContextFilesFn, projectId, ver, attachContext, batchMode = null) {
    if (!attachContext || typeof resolveContextFilesFn !== "function") {
      return {
        packedFiles: [],
        hasActiveContext: false,
        contextTotalChars: 0,
        isPrimerOnly: false,
      };
    }
    const isPrimerOnly = batchMode === BATCH_MODE.SUMMARIES_ONLY;
    const rawFiles =
      (await resolveContextFilesFn(ver, { batchMode, primerOnly: isPrimerOnly })) || [];
    const candidateFiles = isPrimerOnly
      ? rawFiles.filter(
          (f) =>
            f &&
            (/primer/i.test(String(f.name || f.relPath || "")) ||
              (f.isContextPack && /primer/i.test(String(f.content || ""))))
        )
      : rawFiles;
    const packedFiles = AudioxProjectCatalog.ensureContextPack(candidateFiles, {
      projectId,
      targetVersion: ver,
      primerOnly: isPrimerOnly,
    });
    const contextTotalChars = packedFiles.reduce(
      (acc, f) => acc + (f.content ? f.content.length : 0),
      0
    );
    return {
      packedFiles,
      hasActiveContext: packedFiles.length > 0,
      contextTotalChars,
      isPrimerOnly,
    };
  }

  async _selectAndLoadBatchPack(ctx, maxItemsPerPack, isLayerAPack) {
    const { colHandle, maxPackKb, runState, getCollectionItemsFn, focusItemInUiFn } = ctx;
    const F = AudioxConfig.FILES;
    const itemsList = getCollectionItemsFn();
    const sizeMap = new Map();
    for (const qName of runState.batchQueueNames) {
      const desc = itemsList.find((i) => i.itemName === qName);
      let primarySz = 0;
      if (desc) {
        if (isLayerAPack) {
          const anaSz = desc.analysisBytes || (desc.fileSizes ? desc.fileSizes.get(F.ANALYSIS_MD) || 0 : 0);
          const sumSz = desc.summaryBytes || (desc.fileSizes ? desc.fileSizes.get(F.SUMMARY_MD) || 0 : 0);
          primarySz = anaSz || sumSz;
        } else {
          primarySz =
            desc.effectiveTranscriptBytes ||
            (desc.fileSizes ? desc.fileSizes.get(F.TRANSCRIPT_MD) || 0 : 0);
        }
      }
      const ctxSz = desc && desc.fileSizes ? desc.fileSizes.get(F.CONTEXT_MD) || 0 : 0;
      sizeMap.set(qName, primarySz + ctxSz);
    }

    const packNames = BatchCaptureParser.selectNextPack(runState.batchQueueNames, sizeMap, {
      maxItems: maxItemsPerPack,
      maxPackKb,
    });
    runState.activePackItemNames = packNames.slice();
    if (typeof focusItemInUiFn === "function") await focusItemInUiFn(packNames[0]);

    const itemPayloads = [];
    const transcriptMap = new Map();
    const contextMap = new Map();
    for (const name of packNames) {
      const cText = await AudioxItemInspector.readItemContext(colHandle, name);
      contextMap.set(name, cText);
      if (isLayerAPack) {
        const aText = await AudioxItemInspector.readItemAnalysis(colHandle, name);
        itemPayloads.push({ itemName: name, analysisText: aText, contextText: cText });
      } else {
        const tText = await AudioxItemInspector.readItemTranscript(colHandle, name);
        itemPayloads.push({ itemName: name, transcriptText: tText, contextText: cText });
        transcriptMap.set(name, tText);
      }
    }
    const nextPackSeq = this.coordinator.batchChatSession.packSeq + 1;
    const pack = BatchCaptureParser.buildTranscriptPack(itemPayloads, nextPackSeq, {
      isAnalysisPack: isLayerAPack,
    });
    return { packNames, pack, nextPackSeq, transcriptMap, contextMap };
  }

  async _verifyTurnSentinels(params) {
    const {
      rawOut,
      hasActiveContext,
      activeSlot,
      reusingChatContext,
      expectedPackEof,
      sessionProjectKey,
      runState,
      persistStateFn,
      isCancelled,
      scopeLabel,
    } = params;
    if (rawOut.includes(PromptBuilder.MISSING_CONTEXT_STOP_TOKEN)) {
      this.coordinator.resetBatchSession();
      throw new Error(
        `MISSING_CONTEXT: Gemini reported ${PromptBuilder.MISSING_CONTEXT_STOP_TOKEN} during ${scopeLabel}.`
      );
    }
    if (hasActiveContext && activeSlot) {
      const padCheck = BatchCaptureParser.verifyTurn1PadEcho(rawOut, activeSlot);
      if (reusingChatContext && (padCheck.compacted || !padCheck.verified)) {
        this.onLog(
          `🔴🚨 COMPACTED! 🚨🔴 Turn-1 spec pad evicted at slot #${activeSlot.slotIndex} — opening fresh Gemini chat and re-running...`
        );
        this.coordinator.resetBatchSession(sessionProjectKey);
        await this._sleepCancellable(AudioxConfig.POLLING.INTER_STEP_PAUSE_MS, isCancelled);
        return "retry";
      }
      if (!reusingChatContext && (padCheck.compacted || !padCheck.verified)) {
        if (rawOut.includes(AudioxConfig.MARKERS.CANARY_TURN1_COMPACTED)) {
          this.coordinator.resetBatchSession();
          throw new Error(
            `MISSING_CONTEXT: Turn-1 spec attachment unreadable or truncated during ${scopeLabel}.`
          );
        }
        if (runState.retryCount === 0) {
          runState.retryCount = 1;
          this.coordinator.resetBatchSession(sessionProjectKey);
          this.onLog(
            `⚠️ Turn-1 spec pad echo missing or mismatched (echoed: ${padCheck.echoed || "none"}) — opening fresh chat and retrying in 5s...`
          );
          await persistStateFn();
          await this._sleepCancellable(AudioxConfig.POLLING.AUTO_RETRY_DELAY_MS, isCancelled);
          return "retry";
        }
        this.coordinator.resetBatchSession();
        throw new Error(
          `MISSING_CONTEXT: Turn-1 spec pad verification failed after retry (echoed: ${padCheck.echoed || "none"}).`
        );
      }
    }
    const truncCheck = BatchCaptureParser.verifyPackEofEcho(rawOut, expectedPackEof);
    if (truncCheck.truncated) {
      this.coordinator.resetBatchSession();
      throw new Error(
        `ATTACHMENT_TRUNCATED: Gemini did not echo final PackEof sentinel (${expectedPackEof}) — lower Max Pack KB or Items / Prompt.`
      );
    }
    return "ok";
  }

  async _persistBatchPackItems(ctx, parsed, transcriptMap, contextMap, promptSha12) {
    const { colHandle, projectId, ver, batchMode, autoClean, relDirForItemFn } = ctx;
    const completedSet = new Set();
    for (const done of parsed.completedItems) {
      const itemCtx = contextMap.has(done.itemName) ? contextMap.get(done.itemName) : null;
      const origTranscript = transcriptMap.get(done.itemName) || "";
      const written = await TurnHarvestCoordinator.persistParsedBatchItem(
        colHandle,
        done,
        ver,
        batchMode,
        origTranscript,
        itemCtx,
        { promptSha12 }
      );
      if (batchMode === BATCH_MODE.SUMMARIES_ONLY) {
        if (written.updatedConversationFilename) {
          await this.bridgeClient.syncSymlinks(projectId, relDirForItemFn(done.itemName));
        }
        const leaf = written.analysisFilename || written.summaryFilename;
        const chars = written.analysisChars || written.summaryChars || 0;
        this.onLog(`✅ Saved ${done.itemName}/${leaf} (${chars.toLocaleString()} chars)`);
      } else {
        await this.bridgeClient.syncSymlinks(projectId, relDirForItemFn(done.itemName));
        const detName = written.detailsFilename || written.actionsFilename;
        this.onLog(
          `✅ Saved ${done.itemName}/${detName} & ${written.conversationFilename} (${written.combinedChars.toLocaleString()} chars)`
        );
      }
      completedSet.add(done.itemName);
      if (autoClean && batchMode !== BATCH_MODE.SUMMARIES_ONLY) {
        await SingleItemPipelineRunner.cleanSingleItemIfEligible(colHandle, done.itemName, ver);
      }
    }
    return completedSet;
  }

  /** Executes 4-mode multi-item packed batch synthesis with <= 2 upload chips per turn. */
  async runBatchQueue(ctx, skipModelCheck = false) {
    const {
      projectId,
      projectLabel,
      ver,
      prof,
      batchMode,
      desiredModel,
      maxPrompts,
      itemsPerPrompt,
      cooldownSecs,
      attachContext,
      verifyOnly,
      domainVocab,
      runState,
      resolveContextFilesFn,
      reloadCollectionFn,
      persistStateFn,
      onModelHaltFn,
      onClearHaltFn,
      onBatchSummaryUpdateFn,
    } = ctx;

    let confirmedCurrentTurn = Boolean(ctx.confirmedCurrentTurn);
    const maxItemsPerPack = AudioxConfig.resolveMaxItemsForBatchMode(itemsPerPrompt, batchMode);
    const { packedFiles, hasActiveContext, contextTotalChars, isPrimerOnly } =
      await this._resolvePackedContext(resolveContextFilesFn, projectId, ver, attachContext, batchMode);
    const sessionProjectKey = hasActiveContext
      ? isPrimerOnly
        ? `${projectId}/primer/${desiredModel}`
        : `${projectId}/v${ver}/${desiredModel}`
      : `${projectId}/standalone/${desiredModel}`;

    while (runState.batchQueueNames.length > 0) {
      if (ctx.isCancelled()) return false;
      if (runState.promptsUsedInBatch >= maxPrompts) {
        runState.status = RUN_STATUS.QUOTA_PAUSED;
        this.onLog(`⏸ Batch Quota Cap Reached (${runState.promptsUsedInBatch}/${maxPrompts} prompts).`);
        await persistStateFn();
        return false;
      }

      const isSummaryPack = batchMode === BATCH_MODE.ACTIONS_FROM_SUMMARIES;
      const { packNames, pack, nextPackSeq, transcriptMap, contextMap } =
        await this._selectAndLoadBatchPack(ctx, maxItemsPerPack, isSummaryPack);
      const tab = await this.coordinator.resolveLockedTab();
      const prep = await this.coordinator.preparePadGuardedTurn({
        tab,
        desiredModel,
        needContext: hasActiveContext,
        preloadedContextFiles: packedFiles,
        incomingPackChars: pack.totalChars,
        sessionProjectKey,
        skipModelCheck,
        confirmedCurrentTurn,
        verifyOnly,
        stepId: "SYNTHESIS",
      });
      skipModelCheck = false;
      confirmedCurrentTurn = false;
      if (prep.haltedForModel) {
        runState.status = RUN_STATUS.WAIT_MODEL;
        onModelHaltFn(prep.haltMessage);
        await persistStateFn();
        return false;
      }
      onClearHaltFn();

      const { reusingChatContext, activeSlot, armedContextFiles } = prep;
      const packFileSpec = {
        name: pack.attachmentName,
        content: pack.content,
        encoding: "text",
        mimeType: "text/markdown",
      };
      const filesToAttach =
        reusingChatContext || !hasActiveContext
          ? [packFileSpec]
          : [packFileSpec, ...armedContextFiles];
      const promptText = PromptBuilder.buildBatchSynthesisPrompt(pack.itemNames, pack.attachmentName, {
        batchMode,
        profile: prof.id,
        targetModel: desiredModel,
        targetVersion: ver,
        projectId,
        projectLabel,
        domainVocab,
        targetCharsMin: prof.targetCharsMin,
        targetCharsMax: prof.targetCharsMax,
        contextAttachmentNames: packedFiles.map((f) => f.name),
        contextAlreadyInChat: reusingChatContext,
        padSlot: activeSlot,
        packEofSentinel: pack.packEofSentinel,
      });

      const s = this.coordinator.batchChatSession;
      const padTag = activeSlot
        ? `Pad #${activeSlot.slotIndex}/${s.padSlots.length}${reusingChatContext ? " KV-Reuse" : " +ContextPack"}`
        : `Turn ${s.nextSlotIdx + 1} Standalone`;
      this.onLog(
        `📦 Sending ${pack.attachmentName} (${packNames.length} item(s), ${(pack.totalChars / 1024).toFixed(1)} KB | ${padTag} | PackEof ${pack.packEofSentinel}): ${packNames.join(", ")}`
      );

      const beforeFp = await this.coordinator.stageUploadAndSend({
        tabId: tab.id,
        files: filesToAttach,
        prompt: promptText,
        stepId: "SYNTHESIS",
        subPartIdx: 0,
        existingChars: 0,
        isCancelled: ctx.isCancelled,
      });
      if (ctx.isCancelled()) return false;
      this.coordinator.batchChatSession.packSeq = nextPackSeq;
      runState.promptsUsedInBatch++;
      onBatchSummaryUpdateFn();

      const pollResult = await this.coordinator.pollForTurnCompletion({
        tabId: tab.id,
        beforeFp,
        stepId: "SYNTHESIS",
        subPartIdx: 0,
        isCancelled: ctx.isCancelled,
      });
      if (ctx.isCancelled()) return false;
      const rawOut = pollResult.rawMarkdown || "";

      const sentinelVerdict = await this._verifyTurnSentinels({
        rawOut,
        hasActiveContext,
        activeSlot,
        reusingChatContext,
        expectedPackEof: pack.packEofSentinel,
        sessionProjectKey,
        runState,
        persistStateFn,
        isCancelled: ctx.isCancelled,
        scopeLabel: "batch synthesis",
      });
      if (sentinelVerdict === "retry") continue;

      this.coordinator.recordCompletedBatchTurn({
        reusingChatContext,
        contextTotalChars,
        packChars: pack.totalChars,
        outputChars: rawOut.length,
      });

      const promptSha12 = LayerEpochStamper.computePromptSha12(promptText);
      const parseOpts = BatchAndRollupRunner.resolveParseOptionsForMode(batchMode);
      const parsed = BatchCaptureParser.parseMultiFileOutput(rawOut, packNames, ver, {
        ...parseOpts,
        promptSha12,
      });
      if (parsed.completedItems.length === 0) {
        if (runState.retryCount === 0) {
          runState.retryCount = 1;
          this.coordinator.resetBatchSession(sessionProjectKey);
          this.onLog(
            `⚠️ Packed turn returned 0 complete items (blocks: ${parsed.rawBlocksFound}) — resetting chat and retrying in 5s...`
          );
          await persistStateFn();
          await this._sleepCancellable(AudioxConfig.POLLING.AUTO_RETRY_DELAY_MS, ctx.isCancelled);
          continue;
        }
        this.coordinator.resetBatchSession();
        throw new Error(
          `SHORT_OUTPUT: Packed turn returned 0 complete items after retry (blocks: ${parsed.rawBlocksFound}).`
        );
      }

      const completedSet = await this._persistBatchPackItems(
        ctx,
        parsed,
        transcriptMap,
        contextMap,
        promptSha12
      );
      runState.batchQueueNames = runState.batchQueueNames.filter((n) => !completedSet.has(n));
      runState.activePackItemNames = [];
      runState.retryCount = 0;
      if (parsed.incompleteItemNames.length > 0) {
        this.onLog(
          `ℹ️ Partial pack salvaged ${parsed.completedItems.length}/${packNames.length} item(s); keeping [${parsed.incompleteItemNames.join(", ")}] queued.`
        );
        this.coordinator.resetBatchSession(sessionProjectKey);
      }
      await reloadCollectionFn();
      await persistStateFn();
      if (runState.batchQueueNames.length > 0) {
        this.onLog(`⏳ Cooldown ${cooldownSecs}s before next packed prompt...`);
        await this._sleepCancellable(cooldownSecs * 1000, ctx.isCancelled);
      }
    }

    runState.status = RUN_STATUS.DONE;
    this.onLog(`🎉 Batch Complete (${runState.promptsUsedInBatch} packed prompt(s) sent)!`);
    await reloadCollectionFn();
    await persistStateFn();
    return true;
  }

  /** Executes cross-collection rollup synthesis with <= 2 upload chips and epoch stamping. */
  async runRollupBundle(ctx, skipModelCheck = false) {
    const {
      audioxDirHandle,
      rollupFilename,
      projectId,
      projectLabel,
      ver,
      desiredModel,
      verifyOnly,
      runState,
      resolveContextFilesFn,
      persistStateFn,
      onModelHaltFn,
      onClearHaltFn,
    } = ctx;

    if (!audioxDirHandle || !rollupFilename) throw new Error("Select a rollup_*.md bundle first.");
    let confirmedCurrentTurn = Boolean(ctx.confirmedCurrentTurn);
    const rollupContent = await FsHandleStore.readTextFile(audioxDirHandle, rollupFilename);
    const expectedPackEof = BatchCaptureParser.extractPackEofSentinel(rollupContent);
    const rollupKind = AudioxProjectCatalog.classifyRollupFilename(rollupFilename);
    const outDetailsName = AudioxProjectCatalog.deriveRollupDetailsFilename(rollupFilename, ver);

    const { packedFiles, hasActiveContext, contextTotalChars } = await this._resolvePackedContext(
      resolveContextFilesFn,
      projectId,
      ver,
      ctx.attachContext !== false,
      null
    );
    const sessionProjectKey = hasActiveContext
      ? `${projectId}/v${ver}/${desiredModel}`
      : `${projectId}/standalone/${desiredModel}`;

    while (!ctx.isCancelled()) {
      const tab = await this.coordinator.resolveLockedTab();
      const prep = await this.coordinator.preparePadGuardedTurn({
        tab,
        desiredModel,
        needContext: hasActiveContext,
        preloadedContextFiles: packedFiles,
        incomingPackChars: rollupContent.length,
        sessionProjectKey,
        skipModelCheck,
        confirmedCurrentTurn,
        verifyOnly,
        stepId: "SYNTHESIS",
      });
      skipModelCheck = false;
      confirmedCurrentTurn = false;
      if (prep.haltedForModel) {
        runState.status = RUN_STATUS.WAIT_MODEL;
        onModelHaltFn(prep.haltMessage);
        await persistStateFn();
        return false;
      }
      onClearHaltFn();

      const { reusingChatContext, activeSlot, armedContextFiles } = prep;
      const rollupSpec = {
        name: rollupFilename,
        content: rollupContent,
        encoding: "text",
        mimeType: "text/markdown",
      };
      const filesToAttach =
        reusingChatContext || !hasActiveContext
          ? [rollupSpec]
          : [rollupSpec, ...armedContextFiles];
      const promptText = PromptBuilder.buildRollupSynthesisPrompt(rollupFilename, outDetailsName, {
        rollupKind,
        targetModel: desiredModel,
        targetVersion: ver,
        projectId,
        projectLabel,
        contextAttachmentNames: packedFiles.map((f) => f.name),
        contextAlreadyInChat: reusingChatContext,
        padSlot: activeSlot,
        packEofSentinel: expectedPackEof,
      });

      this.onLog(
        `📊 Analyzing ${rollupKind} rollup ${rollupFilename} (${(rollupContent.length / 1024).toFixed(1)} KB | PackEof ${expectedPackEof || "none"}) -> ${outDetailsName}...`
      );

      const beforeFp = await this.coordinator.stageUploadAndSend({
        tabId: tab.id,
        files: filesToAttach,
        prompt: promptText,
        stepId: "SYNTHESIS",
        subPartIdx: 0,
        existingChars: 0,
        isCancelled: ctx.isCancelled,
      });
      if (ctx.isCancelled()) return false;

      const pollResult = await this.coordinator.pollForTurnCompletion({
        tabId: tab.id,
        beforeFp,
        stepId: "SYNTHESIS",
        subPartIdx: 0,
        isCancelled: ctx.isCancelled,
      });
      if (ctx.isCancelled()) return false;
      const rawOut = pollResult.rawMarkdown || "";

      const sentinelVerdict = await this._verifyTurnSentinels({
        rawOut,
        hasActiveContext,
        activeSlot,
        reusingChatContext,
        expectedPackEof,
        sessionProjectKey,
        runState,
        persistStateFn,
        isCancelled: ctx.isCancelled,
        scopeLabel: "rollup analysis",
      });
      if (sentinelVerdict === "retry") continue;

      this.coordinator.recordCompletedBatchTurn({
        reusingChatContext,
        contextTotalChars,
        packChars: rollupContent.length,
        outputChars: rawOut.length,
      });

      const promptSha12 = LayerEpochStamper.computePromptSha12(promptText);
      const rollupBody = BatchCaptureParser.parseRollupFileOutput(rawOut, outDetailsName, {
        projectVersion: ver,
        promptSha12,
      });
      if (rollupBody.length < AudioxConfig.VALIDATION.MIN_SYNTHESIS_SECTION_CHARS) {
        if (runState.retryCount === 0) {
          runState.retryCount = 1;
          this.coordinator.resetBatchSession(sessionProjectKey);
          this.onLog(
            `⚠️ Rollup output too short (${rollupBody.length} chars) — resetting chat and retrying in 5s...`
          );
          await this._sleepCancellable(AudioxConfig.POLLING.AUTO_RETRY_DELAY_MS, ctx.isCancelled);
          continue;
        }
        throw new Error(`SHORT_OUTPUT: Rollup synthesis returned only ${rollupBody.length} chars.`);
      }

      await FsHandleStore.writeTextFile(audioxDirHandle, outDetailsName, rollupBody + "\n");
      await this.bridgeClient.syncSymlinks(projectId, "");
      runState.activeRollupRunning = false;
      runState.retryCount = 0;
      runState.status = RUN_STATUS.DONE;
      runState.stepMeta["SYNTHESIS"] = { status: `ROLLUP v${ver} ✓`, chars: rollupBody.length };
      this.onLog(
        `🎉 Saved cross-collection rollup ${outDetailsName} (${rollupBody.length.toLocaleString()} chars)!`
      );
      await persistStateFn();
      return true;
    }
    return false;
  }

  async harvestLastTurn(ctx) {
    return await this.turnHarvester.harvestLastTurn(ctx);
  }
}
