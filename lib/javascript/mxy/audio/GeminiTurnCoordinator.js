/**
 * Manages window-scoped pinned Gemini tab resolution, 24-slot Turn-1 One-Time-Pad
 * chat rotation, single-shot CDP attachment upload staging, vanished-stream &
 * server-rollback detection, and cancellable turn polling for audiox (v2.6.2).
 */

import { TabSidePanelRouter } from "../core/chromex/TabSidePanelRouter.js";
import { WorkerTimer } from "../core/chromex/WorkerTimer.js";
import { AudioxConfig, RUN_STATUS } from "./AudioxConfig.js";
import { BatchCaptureParser } from "./BatchCaptureParser.js";
import { GeminiDomRunner } from "./GeminiDomRunner.js";
import { PromptBuilder } from "./PromptBuilder.js";

const CANCEL_POLL_SLICE_MS = 250;

export class GeminiTurnCoordinator {
  constructor(opts = {}) {
    this.domRunner = opts.domRunner || GeminiDomRunner;
    this.chromeApi = opts.chromeApi || globalThis.chrome;
    this.sleepFn = opts.sleepFn || ((ms) => WorkerTimer.sleep(ms));
    this.nowFn = opts.nowFn || (() => Date.now());
    this.onLog = typeof opts.onLog === "function" ? opts.onLog : () => {};
    this.onStepMeta = typeof opts.onStepMeta === "function" ? opts.onStepMeta : () => {};

    this.lockedTabId = opts.initialTabId || null;
    this.lockedWindowId = opts.initialWindowId || null;
    this.geminiBaseUrl =
      opts.initialBaseUrl || AudioxConfig.NETWORK.GEMINI_DEFAULT_NEW_CHAT_URL;
    this.batchChatSession = GeminiTurnCoordinator.createEmptyBatchSession();
    this._pendingAttachmentResume = false;
    this._preserveStagedTabOnce = false;
    this._preserveAttachmentsOnce = false;
  }

  static createEmptyBatchSession(projectKey = "") {
    return {
      projectKey: String(projectKey || ""),
      chatPrepared: false,
      padSlots: [],
      armedContextFiles: [],
      nextSlotIdx: 0,
      displaySlotNum: 0,
      cumChars: 0,
      packSeq: 0,
    };
  }

  resetBatchSession(projectKey = "") {
    this.batchChatSession = GeminiTurnCoordinator.createEmptyBatchSession(projectKey);
  }

  async sleepCancellable(totalMs, isCancelled = () => false) {
    const targetMs = Math.max(0, Number(totalMs) || 0);
    let elapsed = 0;
    while (elapsed < targetMs) {
      if (isCancelled()) {
        throw new Error("USER_PAUSED: Paused.");
      }
      const step = Math.min(CANCEL_POLL_SLICE_MS, targetMs - elapsed);
      await this.sleepFn(step);
      elapsed += step;
    }
    if (isCancelled()) {
      throw new Error("USER_PAUSED: Paused.");
    }
  }

  formatLockedTabLabel() {
    if (!this.lockedTabId) return "Auto-Pin";
    const s = this.batchChatSession;
    if (s.padSlots.length > 0 && s.displaySlotNum > 0) {
      return `Tab #${this.lockedTabId} • Pad ${s.displaySlotNum}/${s.padSlots.length}`;
    }
    return `Tab #${this.lockedTabId}`;
  }

  getNewChatUrl(currentTabUrl) {
    this.geminiBaseUrl = TabSidePanelRouter.deriveAccountScopedUrl(
      currentTabUrl,
      AudioxConfig.NETWORK.GEMINI_ORIGIN,
      this.geminiBaseUrl || AudioxConfig.NETWORK.GEMINI_DEFAULT_NEW_CHAT_URL
    );
    return this.geminiBaseUrl;
  }

  async resolveLockedTab() {
    if (!this.chromeApi || !this.chromeApi.tabs) {
      throw new Error("chrome.tabs API is unavailable in this environment.");
    }

    const origin = AudioxConfig.NETWORK.GEMINI_ORIGIN;
    const hostLabel = AudioxConfig.NETWORK.GEMINI_HOST_LABEL;
    const urlPattern = AudioxConfig.NETWORK.GEMINI_TAB_QUERY_PATTERN;

    if (this.lockedTabId && typeof this.chromeApi.tabs.get === "function") {
      try {
        const pinned = await this.chromeApi.tabs.get(Number(this.lockedTabId));
        if (pinned) {
          if (pinned.windowId !== undefined && pinned.windowId !== null) {
            this.lockedWindowId = pinned.windowId;
          }
          if (!pinned.url || String(pinned.url).startsWith(origin)) {
            this.lockedTabId = pinned.id;
            this.getNewChatUrl(pinned.url);
            return pinned;
          }
        }
      } catch (_) {}
    }

    if (typeof this.chromeApi.tabs.query === "function") {
      const winFilter =
        this.lockedWindowId !== null && this.lockedWindowId !== undefined
          ? { windowId: this.lockedWindowId }
          : { currentWindow: true };

      const activeInWin = await this.chromeApi.tabs.query({
        active: true,
        ...winFilter,
      });
      if (
        activeInWin &&
        activeInWin[0] &&
        activeInWin[0].url &&
        String(activeInWin[0].url).startsWith(origin)
      ) {
        this.lockedTabId = activeInWin[0].id;
        if (activeInWin[0].windowId !== undefined) {
          this.lockedWindowId = activeInWin[0].windowId;
        }
        this.getNewChatUrl(activeInWin[0].url);
        return activeInWin[0];
      }

      const geminiInWin = await this.chromeApi.tabs.query({
        url: urlPattern,
        ...winFilter,
      });
      if (geminiInWin && geminiInWin.length > 0) {
        this.lockedTabId = geminiInWin[0].id;
        if (geminiInWin[0].windowId !== undefined) {
          this.lockedWindowId = geminiInWin[0].windowId;
        }
        this.getNewChatUrl(geminiInWin[0].url);
        return geminiInWin[0];
      }
    }

    throw new Error(`Open a ${hostLabel} tab in this browser window first.`);
  }

  async navigateFreshChat(tabId, currentTabUrl, stepId = "SYNTHESIS", statusText = "NEW CHAT...") {
    if (this._preserveStagedTabOnce) {
      this._preserveStagedTabOnce = false;
      this.onLog("♻️ Preserving active Gemini tab with staged attachment on Continue...");
      return currentTabUrl || this.geminiBaseUrl;
    }
    const freshUrl = this.getNewChatUrl(currentTabUrl);
    this.onStepMeta(stepId, { status: statusText, chars: 0 });
    if (this.chromeApi && this.chromeApi.tabs && typeof this.chromeApi.tabs.update === "function") {
      await this.chromeApi.tabs.update(tabId, { url: freshUrl });
    }
    await this.sleepFn(AudioxConfig.POLLING.NEW_CHAT_HYDRATION_WAIT_MS);
    return freshUrl;
  }

  async verifyOrSelectModel({ tabId, desiredModel, verifyOnly = false, stepId = "SYNTHESIS" }) {
    const modelResp = await this.domRunner.sendToTab(tabId, {
      type: "ENSURE_MODEL_SELECTED",
      targetModel: desiredModel,
      verifyOnly: Boolean(verifyOnly),
    });
    if (modelResp && modelResp.logMsg) {
      this.onLog(modelResp.logMsg);
    }
    if (!modelResp || !modelResp.verified) {
      this.onStepMeta(stepId, { status: "WAIT MODEL", chars: 0 });
      return {
        verified: false,
        haltStatus: RUN_STATUS.WAIT_MODEL,
        haltMessage: `⚠️ Set ${desiredModel} in Gemini Tab #${tabId}, then click Continue:`,
      };
    }
    return { verified: true, haltStatus: null, haltMessage: "" };
  }

  async preparePadGuardedTurn({
    tab,
    desiredModel,
    needContext,
    preloadedContextFiles,
    incomingPackChars,
    sessionProjectKey,
    skipModelCheck = false,
    confirmedCurrentTurn = false,
    verifyOnly = false,
    stepId = "SYNTHESIS",
  }) {
    if (this.batchChatSession.projectKey !== sessionProjectKey) {
      this.resetBatchSession(sessionProjectKey);
    }

    const s = this.batchChatSession;
    const maxTurnCap =
      needContext && s.padSlots.length > 0
        ? s.padSlots.length
        : AudioxConfig.BATCH.PAD_SLOT_COUNT;

    const mustRotateForCapacityOrPad =
      (needContext && s.padSlots.length === 0) ||
      s.nextSlotIdx >= maxTurnCap ||
      s.cumChars + incomingPackChars > AudioxConfig.BATCH.MAX_CHAT_CUMULATIVE_CHARS;

    const preserveHaltedTurn0Chat =
      (confirmedCurrentTurn || skipModelCheck) && s.chatPrepared && !mustRotateForCapacityOrPad;

    const needFreshChat =
      mustRotateForCapacityOrPad || (!s.chatPrepared && !preserveHaltedTurn0Chat);

    let rotatedFreshChat = false;
    if (needFreshChat) {
      const padCount = AudioxConfig.BATCH.PAD_SLOT_COUNT;
      this.onLog(
        needContext
          ? `🧹 Opening fresh Gemini chat and arming ${padCount}-slot Turn-1 One-Time-Pad across ${preloadedContextFiles.length} spec file(s)...`
          : "🧹 Opening fresh standalone Gemini chat..."
      );
      s.padSlots = [];
      s.armedContextFiles = [];
      s.nextSlotIdx = 0;
      s.displaySlotNum = 0;
      s.cumChars = 0;
      await this.navigateFreshChat(tab.id, tab.url, stepId, "NEW BATCH CHAT");
      s.chatPrepared = true;
      rotatedFreshChat = true;
    }

    if (needContext && s.nextSlotIdx === 0 && s.padSlots.length === 0) {
      const armed = BatchCaptureParser.armTurn1OneTimePad(
        preloadedContextFiles[0],
        AudioxConfig.BATCH.PAD_SLOT_COUNT
      );
      s.padSlots = armed.slots;
      s.armedContextFiles = [armed.armedFile, ...preloadedContextFiles.slice(1)];
    }

    if (s.nextSlotIdx === 0 && (rotatedFreshChat || !skipModelCheck)) {
      const mCheck = await this.verifyOrSelectModel({
        tabId: tab.id,
        desiredModel,
        verifyOnly,
        stepId,
      });
      if (!mCheck.verified) {
        return {
          haltedForModel: true,
          haltMessage: mCheck.haltMessage,
        };
      }
    }

    const reusingChatContext = s.nextSlotIdx > 0;
    const activeSlot =
      needContext && s.padSlots.length > s.nextSlotIdx ? s.padSlots[s.nextSlotIdx] : null;
    s.displaySlotNum = activeSlot ? activeSlot.slotIndex : 0;

    return {
      haltedForModel: false,
      reusingChatContext,
      activeSlot,
      armedContextFiles: needContext ? s.armedContextFiles : [],
    };
  }

  recordCompletedBatchTurn({ reusingChatContext, contextTotalChars, packChars, outputChars }) {
    this.batchChatSession.nextSlotIdx++;
    this.batchChatSession.cumChars +=
      (reusingChatContext ? 0 : contextTotalChars) + packChars + outputChars;
  }

  /** Marks that the pipeline halted on ATTACHMENT_FAILED so Continue preserves staged chips. */
  armAttachmentContinueResume() {
    this._pendingAttachmentResume = true;
  }

  /** Clears any pending ATTACHMENT_FAILED resume state when starting a fresh run. */
  clearAttachmentContinueResume() {
    this._pendingAttachmentResume = false;
    this._preserveStagedTabOnce = false;
    this._preserveAttachmentsOnce = false;
  }

  /** Consumes pending ATTACHMENT_FAILED state on Continue so the next turn reuses staged tray chips. */
  activateAttachmentResumeIfPending(skipModelCheck = false) {
    if (!skipModelCheck || !this._pendingAttachmentResume) {
      this.clearAttachmentContinueResume();
      return false;
    }
    this._pendingAttachmentResume = false;
    this._preserveStagedTabOnce = true;
    this._preserveAttachmentsOnce = true;
    return true;
  }

  /** Synchronizes MV3 chrome.debugger focus/screencast keep-awake on tabId via background.js. */
  async syncTabKeepAwake(tabId, active = true, opts = {}) {
    if (!tabId || typeof this.chromeApi?.runtime?.sendMessage !== "function") {
      return { ok: false, skipped: true };
    }
    try {
      const res = await this.chromeApi.runtime.sendMessage({
        type: "WMC_SYNC_TAB_KEEP_AWAKE",
        tabId,
        active: Boolean(active),
        reason: opts.reason || "audiox",
        explicitStart: Boolean(opts.explicitStart),
      });
      return res || { ok: true };
    } catch (_) {
      return { ok: false, skipped: true };
    }
  }

  async _escalateUploadViaDebugger(tabId, files, prompt) {
    if (!tabId || !Array.isArray(files) || files.length === 0 || typeof this.chromeApi?.runtime?.sendMessage !== "function") {
      return { ok: false, skipped: true };
    }
    try {
      return await this.chromeApi.runtime.sendMessage({
        type: "WMC_CDP_UPLOAD_FILES",
        tabId,
        fileSpecs: files,
        prompt: String(prompt || ""),
        explicitStart: true,
        waitForUploadComplete: false,
        allowDeferredUploadVerify: true,
      });
    } catch (_) {
      return { ok: false, skipped: true };
    }
  }

  /** Stages attachments and prompt (escalating once via CDP when unfocused) and polls until Send starts. */
  async stageUploadAndSend({
    tabId,
    files,
    prompt,
    stepId = "SYNTHESIS",
    subPartIdx = 0,
    existingChars = 0,
    preserveExistingAttachments = false,
    isCancelled = () => false,
    uploadMaxWaitMs = AudioxConfig.POLLING.UPLOAD_MAX_WAIT_MS,
    uploadPollMs = AudioxConfig.POLLING.UPLOAD_POLL_INTERVAL_MS,
  }) {
    const preserveTray = Boolean(preserveExistingAttachments || this._preserveAttachmentsOnce);
    this._preserveAttachmentsOnce = false;
    this._preserveStagedTabOnce = false;

    await this.syncTabKeepAwake(tabId, true, {
      reason: `audiox_${stepId.toLowerCase()}`,
      explicitStart: true,
    });

    let stageResp = await this.domRunner.sendToTab(tabId, {
      type: "STAGE_TURN_ATTACHMENT_AND_PROMPT",
      files,
      prompt,
      preserveExistingAttachments: preserveTray,
      clearExistingAttachments: !preserveTray,
    });

    if (
      (!stageResp || !stageResp.ok) &&
      !stageResp?.cdpEscalationAttempted &&
      Array.isArray(files) &&
      files.length > 0 &&
      /ATTACHMENT_FAILED/i.test(String(stageResp?.error || ""))
    ) {
      this.onLog("⚡ Escalating unfocused attachment upload via MV3 CDP debugger...");
      const cdpRes = await this._escalateUploadViaDebugger(tabId, files, prompt);
      if (cdpRes && cdpRes.ok) {
        stageResp = await this.domRunner.sendToTab(tabId, {
          type: "STAGE_TURN_ATTACHMENT_AND_PROMPT",
          files,
          prompt,
          preserveExistingAttachments: true,
          clearExistingAttachments: false,
        });
      }
    }

    if (!stageResp || !stageResp.ok) {
      throw new Error(stageResp ? stageResp.error : "Failed staging prompt/attachments.");
    }

    const expectedFileNames = Array.isArray(files)
      ? files.map((f) => f && f.name).filter(Boolean)
      : [];
    const start = this.nowFn();
    const subLabel = subPartIdx > 0 ? ` Cont.${subPartIdx}` : "";
    while (this.nowFn() - start < uploadMaxWaitMs) {
      if (isCancelled()) throw new Error("USER_PAUSED: Paused.");
      const elapsedSec = Math.round((this.nowFn() - start) / 1000);
      this.onStepMeta(stepId, {
        status: `UPLOADING ${elapsedSec}s${subLabel}`,
        chars: existingChars,
      });

      const res = await this.domRunner.sendToTab(tabId, {
        type: "CHECK_UPLOAD_READY_AND_SEND",
        readySettleMs: AudioxConfig.POLLING.POST_UPLOAD_READY_SETTLE_MS,
        expectedFileNames,
        skipChipVerify: preserveTray,
      });
      if (!res || !res.ok) {
        throw new Error(res ? res.error : "Upload check failed.");
      }
      if (res.sent) {
        return res.beforeFp;
      }
      await this.sleepFn(uploadPollMs);
    }
    throw new Error("ATTACHMENT_FAILED: Timed out waiting for Send button.");
  }

  async pollForTurnCompletion({
    tabId,
    beforeFp,
    stepId = "SYNTHESIS",
    subPartIdx = 0,
    isCancelled = () => false,
    pollIntervalMs = AudioxConfig.POLLING.TURN_POLL_INTERVAL_MS,
    hardTimeoutMs = AudioxConfig.POLLING.TURN_HARD_TIMEOUT_MS,
    stallTimeoutMs = AudioxConfig.POLLING.STREAM_STALL_TIMEOUT_MS,
    thinkingHangTimeoutMs = AudioxConfig.POLLING.THINKING_HANG_TIMEOUT_MS,
  }) {
    const startTime = this.nowFn();
    let lastCharGrowthTime = startTime;
    let idleStableTicks = 0;
    let rollbackTicks = 0;
    let vanishedStreamTicks = 0;
    let sawEditorClearOrStream = false;
    let lastSawStreaming = false;
    let lastCharLen = 0;
    let maxSeenChars = 0;
    let maxSeenThoughtChars = 0;
    let maxSeenRawContainerChars = 0;
    let initializedContainerBaseline = false;
    const subLabel = subPartIdx > 0 ? ` Cont.${subPartIdx}` : "";

    const abortOnUserCancel = async () => {
      if (lastSawStreaming) {
        try {
          await this.domRunner.sendToTab(tabId, { type: "STOP_GEMINI_STREAM" });
        } catch (_) {}
      }
      throw new Error("USER_PAUSED: Paused.");
    };

    while (this.nowFn() - startTime < hardTimeoutMs) {
      if (isCancelled()) await abortOnUserCancel();
      await this.sleepFn(pollIntervalMs);
      if (isCancelled()) await abortOnUserCancel();

      let checkResp = null;
      try {
        checkResp = await this.domRunner.sendToTab(tabId, {
          type: "CHECK_GEMINI_TURN",
          beforeFp,
        });
      } catch (_) {
        continue;
      }
      if (!checkResp || !checkResp.ok) continue;

      if (checkResp.isQuotaLimit) {
        throw new Error(
          `QUOTA_LIMIT: Gemini reported a usage/rate limit: ${checkResp.errorBannerText || "quota cap"}.`
        );
      }

      const cLen = checkResp.charLen || 0;
      const tLen = checkResp.thoughtCharLen || 0;
      const rawContainerChars = checkResp.rawContainerChars || 0;
      const restoredEditorChars = checkResp.restoredEditorChars || 0;
      const isStreaming = Boolean(checkResp.stopVisible);
      lastSawStreaming = isStreaming;

      if (restoredEditorChars === 0 || isStreaming || checkResp.isNewResponse || tLen > 0) {
        sawEditorClearOrStream = true;
      }

      const rawTail = (checkResp.rawMarkdown || "").slice(-600);
      const hasCompletionSentinel =
        /\[(?:Canary|Turn1Pad|PackEof):/i.test(rawTail) ||
        rawTail.includes("HARD_STOP") ||
        rawTail.includes(PromptBuilder.MISSING_CONTEXT_STOP_TOKEN);

      if (
        !isStreaming &&
        !hasCompletionSentinel &&
        restoredEditorChars >= AudioxConfig.VALIDATION.MIN_RESTORED_EDITOR_ROLLBACK_CHARS
      ) {
        rollbackTicks++;
        const reqTicks = sawEditorClearOrStream
          ? AudioxConfig.POLLING.ROLLBACK_CONFIRM_TICKS
          : AudioxConfig.POLLING.ROLLBACK_CONFIRM_TICKS + 2;
        if (rollbackTicks >= reqTicks) {
          throw new Error(
            `STREAM_ABORT_EARLY: Gemini rolled back the response stream and restored ${restoredEditorChars} prompt chars to the editor.`
          );
        }
      } else {
        rollbackTicks = 0;
      }

      if (
        maxSeenChars >= AudioxConfig.VALIDATION.VANISHED_STREAM_MIN_PEAK_CHARS &&
        cLen <= AudioxConfig.VALIDATION.VANISHED_STREAM_DROP_FLOOR_CHARS &&
        !hasCompletionSentinel
      ) {
        vanishedStreamTicks++;
        if (vanishedStreamTicks >= AudioxConfig.POLLING.VANISHED_STREAM_CONFIRM_TICKS) {
          throw new Error(
            `STREAM_ABORT_EARLY: Response stream vanished from ${maxSeenChars} chars down to ${cLen} chars.`
          );
        }
      } else {
        vanishedStreamTicks = 0;
      }

      if (checkResp.hasErrorBanner) {
        if (
          cLen >= AudioxConfig.VALIDATION.MIN_STALL_SALVAGE_CHARS &&
          restoredEditorChars < AudioxConfig.VALIDATION.MIN_RESTORED_EDITOR_ROLLBACK_CHARS &&
          vanishedStreamTicks === 0
        ) {
          const stopRes = await this.domRunner.sendToTab(tabId, { type: "STOP_GEMINI_STREAM" });
          const salvaged = (stopRes && stopRes.rawMarkdown) || checkResp.rawMarkdown || "";
          if (salvaged.length >= AudioxConfig.VALIDATION.MIN_STALL_SALVAGE_CHARS) {
            return { rawMarkdown: salvaged, stalledMidStream: true, abortedByErrorBanner: true };
          }
        }
        throw new Error(
          `STREAM_ABORT_EARLY: Gemini error banner at ${cLen} chars: ${checkResp.errorBannerText || ""}.`
        );
      }

      if (checkResp.isNewResponse && !initializedContainerBaseline) {
        initializedContainerBaseline = true;
        maxSeenRawContainerChars = rawContainerChars;
      }

      let grew = false;
      if (cLen > maxSeenChars) {
        maxSeenChars = cLen;
        grew = true;
      }
      if (tLen > maxSeenThoughtChars) {
        maxSeenThoughtChars = tLen;
        grew = true;
      }
      if (checkResp.isNewResponse && rawContainerChars > maxSeenRawContainerChars) {
        maxSeenRawContainerChars = rawContainerChars;
        grew = true;
      }
      if (grew) {
        lastCharGrowthTime = this.nowFn();
      }

      const stagnantMs = this.nowFn() - lastCharGrowthTime;
      const hasBody = maxSeenChars >= AudioxConfig.VALIDATION.MIN_STREAMING_BODY_CHARS;

      if (!hasBody && stagnantMs >= thinkingHangTimeoutMs) {
        await this.domRunner.sendToTab(tabId, { type: "STOP_GEMINI_STREAM" });
        throw new Error("STREAM_ABORT_EARLY: Hung in Thinking without streaming body.");
      }

      if (hasBody && isStreaming && stagnantMs >= stallTimeoutMs) {
        const stopRes = await this.domRunner.sendToTab(tabId, { type: "STOP_GEMINI_STREAM" });
        if (stopRes && stopRes.charLen >= AudioxConfig.VALIDATION.MIN_STALL_SALVAGE_CHARS) {
          return {
            rawMarkdown: stopRes.rawMarkdown,
            stalledMidStream: true,
            abortedByErrorBanner: false,
          };
        }
        throw new Error("STREAM_ABORT_EARLY: Stream stalled.");
      }

      if (checkResp.isNewResponse) {
        const waitSec = Math.round((this.nowFn() - startTime) / 1000);
        this.onStepMeta(stepId, {
          status:
            (!hasBody ? `THINKING ${waitSec}s` : isStreaming ? "STREAMING" : "VERIFYING") +
            subLabel,
          chars: cLen,
        });

        if (isStreaming) {
          idleStableTicks = 0;
          lastCharLen = cLen;
          continue;
        }

        if (
          vanishedStreamTicks === 0 &&
          restoredEditorChars < AudioxConfig.VALIDATION.MIN_RESTORED_EDITOR_ROLLBACK_CHARS &&
          (cLen >= AudioxConfig.VALIDATION.MIN_COMPLETE_RESPONSE_CHARS ||
            (hasCompletionSentinel && cLen > 0))
        ) {
          if (cLen === lastCharLen) {
            idleStableTicks++;
            const needed =
              checkResp.hasActionBar || hasCompletionSentinel
                ? AudioxConfig.POLLING.IDLE_TICKS_WITH_ACTION_BAR
                : AudioxConfig.POLLING.IDLE_TICKS_WITHOUT_ACTION_BAR;
            if (idleStableTicks >= needed) {
              return {
                rawMarkdown: checkResp.rawMarkdown || "",
                stalledMidStream: false,
                abortedByErrorBanner: false,
              };
            }
          } else {
            idleStableTicks = 0;
            lastCharLen = cLen;
          }
        }
      }
    }
    throw new Error("TIMEOUT: Turn exceeded hard timeout.");
  }
}
