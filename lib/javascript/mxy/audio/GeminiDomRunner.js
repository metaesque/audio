/**
 * Chrome MV3 MAIN-world Gemini DOM runner for audiox (v2.6.2), reusing mounted
 * window.__WMC_GEMINI_RUNTIME__ (>= 1.3.0) and escalating unfocused .m4a uploads via CDP.
 */

import { CdpTabKeepAwake } from "../core/chromex/CdpTabKeepAwake.js";
import { GeminiPageRuntime } from "../core/chromex/GeminiPageRuntime.js";

const _geminiPageRunner = async function geminiPageRunner(msg) {
  const rt = window.__WMC_GEMINI_RUNTIME__;
  if (
    !rt ||
    typeof rt.extractStructuredTurnMarkdown !== "function" ||
    typeof rt.setReplaySendFlag !== "function"
  ) {
    return {
      ok: false,
      verified: false,
      needsRuntimeMount: true,
      error: "window.__WMC_GEMINI_RUNTIME__ is not mounted in MAIN world.",
    };
  }

  const B5_FENCE = "\x60\x60\x60\x60\x60";
  const MIN_HARVEST_CHARS = 12;
  const MIN_NEW_TURN_CHARS = 10;
  const DEFAULT_VERIFY_SEND_MS = 5500;
  const KNOWN_FAMILIES = ["carbon", "argon", "hydrogen", "neon", "flash", "lite"];
  const CHIP_EXCL_SEL = ".ql-editor, model-response, user-query, message-content";
  const CHIP_REMOVE_SEL = [
    'uploader-file-preview button\x5baria-label*="Remove" i\x5d',
    'uploader-file-preview button\x5baria-label*="Delete" i\x5d',
    'uploader-file-preview button\x5baria-label*="Cancel" i\x5d',
    'uploader-file-preview button\x5baria-label*="Close" i\x5d',
    'xap-file-upload-preview button\x5baria-label*="Remove" i\x5d',
    'xap-file-upload-preview button\x5baria-label*="Cancel" i\x5d',
    'xap-file-upload-preview button\x5baria-label*="Close" i\x5d',
    '.file-preview-chip button\x5baria-label*="Remove" i\x5d',
    '.file-preview-chip button\x5baria-label*="Close" i\x5d',
    '.attachment-preview button\x5baria-label*="Remove" i\x5d',
    '\x5bdata-test-id*="file-preview" i\x5d button',
    'button\x5baria-label*="Remove file" i\x5d',
    'button\x5baria-label*="Remove attachment" i\x5d',
    'button\x5baria-label*="Cancel upload" i\x5d',
  ].join(", ");
  const CHIP_CONTAINER_SEL =
    'uploader-file-preview, xap-file-upload-preview, .file-preview-chip, .file-preview, .attachment-preview, .attachment-chip, \x5bdata-test-id*="file-preview" i\x5d, \x5bdata-test-id*="attachment" i\x5d';

  function extractAudioxTurnMarkdown(turnEl) {
    return rt.extractStructuredTurnMarkdown(turnEl, {
      openFence: B5_FENCE + "text",
      closeFence: B5_FENCE,
      trailersInsideFence: true,
      isCodeStep: false,
      maxOutsideProseChars: 280,
      dominanceRatio: 0.6,
    });
  }

  function getComposerInputRoot() {
    return (
      document?.querySelector?.("input-container, .input-area-container, .input-area, rich-textarea") ||
      document?.body ||
      null
    );
  }

  function readRichNodeLabel(node) {
    if (!node) return "";
    const baseTxt = typeof rt.getCleanElementLabel === "function" ? rt.getCleanElementLabel(node) : String(node.textContent || "");
    const readAttrs = (el) =>
      ["aria-label", "title", "mattooltip", "data-file-name"]
        .map((a) => (typeof el?.getAttribute === "function" ? el.getAttribute(a) || "" : ""))
        .join(" ");
    const subNodes =
      typeof node.querySelectorAll === "function"
        ? Array.from(node.querySelectorAll("\x5baria-label\x5d, \x5btitle\x5d, \x5bmattooltip\x5d, \x5bdata-file-name\x5d"))
        : [];
    return [baseTxt, readAttrs(node), ...subNodes.map(readAttrs)].join(" ");
  }

  function collectAudioxChipLabels() {
    const seen = new Set(), entries = [];
    const addLabel = (raw) => {
      const clean = String(raw || "").replace(/\s+/g, " ").trim().toLowerCase();
      if (clean && !seen.has(clean)) { seen.add(clean); entries.push(clean); }
    };
    if (typeof rt.collectAttachmentChipEntries === "function") {
      try { for (const item of rt.collectAttachmentChipEntries()?.entries || []) addLabel(item); } catch (_) {}
    }
    const inputRoot = getComposerInputRoot();
    if (!inputRoot || typeof inputRoot.querySelectorAll !== "function") {
      return { chipCount: entries.length, entries };
    }
    const isChipNode = (el) => (!el.closest || !el.closest(CHIP_EXCL_SEL)) && rt.isVisibleRect(el);
    const rawConts = Array.from(inputRoot.querySelectorAll(CHIP_CONTAINER_SEL)).filter(isChipNode);
    const topConts = rawConts.filter((el) => !rawConts.some((o) => o !== el && o.contains?.(el)));
    for (const chip of topConts) addLabel(readRichNodeLabel(chip));
    const rmBtns = Array.from(inputRoot.querySelectorAll(CHIP_REMOVE_SEL)).filter(isChipNode);
    for (const btn of rmBtns) addLabel(readRichNodeLabel(btn));
    return { chipCount: Math.max(topConts.length, rmBtns.length, entries.length), entries };
  }

  function findUnmatchedFileNames(fileNames, chipLabels) {
    const wanted = (Array.isArray(fileNames) ? fileNames : [])
      .map((f) => String(typeof f === "string" ? f : f?.name || "").trim())
      .filter(Boolean);
    const labels = Array.isArray(chipLabels) ? chipLabels : [];
    if (!wanted.length || !labels.length) return wanted;
    if (typeof rt.findMissingSpecsAgainstChips === "function") {
      return rt.findMissingSpecsAgainstChips(wanted, labels).map((m) => m.safeName || m.name || String(m));
    }
    return wanted.filter((rawName) => {
      const safe = typeof rt.toSafeUploadName === "function" ? rt.toSafeUploadName(rawName).toLowerCase() : rawName.toLowerCase();
      const stem = safe.replace(/\.[a-z0-9]{1,8}$/i, ""), pre = stem.slice(0, Math.min(12, stem.length));
      return !labels.some(
        (lbl) => lbl.includes(safe) || (stem.length >= 4 && lbl.includes(stem)) || (pre.length >= 8 && (lbl.includes(pre + "...") || lbl.includes(pre + "\u2026")))
      );
    });
  }

  async function clearEditorWhenStopHidden(maxWaitMs, skipTextClear = false, allowUploadActive = false) {
    const start = Date.now();
    while (Date.now() - start < maxWaitMs) {
      if (!rt.isStopButtonVisible() && (allowUploadActive || !rt.isFileUploadInProgress())) break;
      await rt.sleep(400);
    }
    if (rt.isStopButtonVisible()) {
      throw new Error("Gemini is still streaming a previous response (Stop button visible).");
    }
    if (!allowUploadActive && typeof document?.querySelectorAll === "function") {
      for (const inp of Array.from(document.querySelectorAll('input\x5btype="file"\x5d'))) {
        try { inp.value = ""; } catch (_) {}
      }
    }
    if (skipTextClear) return;
    const editor = rt.getPromptEditor();
    if (!editor || rt.getEditorPlainText(editor).length === 0) return;
    const quill =
      (editor.__quill && typeof editor.__quill.setText === "function" && editor.__quill) ||
      (typeof window.Quill !== "undefined" && typeof window.Quill.find === "function" && window.Quill.find(editor));
    if (quill && typeof quill.setText === "function") {
      quill.setText("", "user");
      await rt.sleep(100);
      if (rt.getEditorPlainText(editor).length === 0) return;
    }
    if (typeof document.createRange === "function") {
      const range = document.createRange();
      range.selectNodeContents(editor);
      range.deleteContents();
    }
    if (typeof InputEvent === "function") {
      editor.dispatchEvent(new InputEvent("input", { bubbles: true, cancelable: true, composed: true, inputType: "deleteContentBackward" }));
    }
    await rt.sleep(100);
  }

  async function clearStagedAttachmentChips() {
    const inputRoot = getComposerInputRoot();
    if (!inputRoot || typeof inputRoot.querySelectorAll !== "function") return 0;
    let removedTotal = 0;
    for (let pass = 0; pass < 4; pass++) {
      const candidates = Array.from(inputRoot.querySelectorAll(CHIP_REMOVE_SEL)).filter(
        (btn) => (!btn.closest || !btn.closest(CHIP_EXCL_SEL)) && rt.isVisibleRect(btn)
      );
      if (candidates.length === 0) break;
      for (const btn of candidates) { rt.dispatchRealCoordinateClick(btn); removedTotal++; }
      await rt.sleep(200);
    }
    return removedTotal;
  }

  try {
    if (msg.type === "ENSURE_MODEL_SELECTED") {
      const tokens = String(msg.targetModel || "").trim().split(/\s+/).filter(Boolean);
      const isMidChat =
        tokens.length >= 2 &&
        typeof rt.getModelResponses === "function" &&
        rt.getModelResponses().length > 0 &&
        typeof rt.ensureThinkingLevelOnly === "function";

      if (isMidChat) {
        const famLower = tokens[0].toLowerCase();
        const famEsc = typeof rt.escapeRegExp === "function" ? rt.escapeRegExp(famLower) : famLower;
        const famRe = new RegExp("\\b" + famEsc + "\\b", "i");
        const wrongFams = KNOWN_FAMILIES.filter((f) => f !== famLower);
        const wrongFamRe = wrongFams.length > 0 ? new RegExp("\\b(" + wrongFams.join("|") + ")\\b", "i") : null;
        const lvlRes = await rt.ensureThinkingLevelOnly(tokens[tokens.length - 1], {
          allowWhenBusy: true,
          verifyOnly: Boolean(msg.verifyOnly),
        });
        const switcherEl = document?.querySelector?.("bard-mode-switcher") || null;
        const switcherTxt = switcherEl
          ? (typeof rt.getCleanElementLabel === "function" ? rt.getCleanElementLabel(switcherEl) : switcherEl.textContent || "")
          : "";
        const summaryProbe = [lvlRes?.activeSummary || "", lvlRes?.logMsg || "", switcherTxt].join(" ");
        if (lvlRes?.verified && famRe.test(summaryProbe) && (!wrongFamRe || !wrongFamRe.test(lvlRes.activeSummary || ""))) {
          return { ok: true, verified: true, logMsg: lvlRes.logMsg };
        }
        if (lvlRes?.quotaDowngraded) return { ok: true, verified: false, logMsg: lvlRes.logMsg || "" };
      }

      const res = await rt.ensureModelSelected(msg.targetModel, msg.verifyOnly);
      if (res && res.verified) return { ok: true, verified: true, logMsg: res.logMsg };

      if (isMidChat) {
        const famEsc = typeof rt.escapeRegExp === "function" ? rt.escapeRegExp(tokens[0]) : tokens[0];
        const mdlSelectedRe = new RegExp("mdl:[^|]*\\b" + famEsc + "\\b[^|]*\\(selected\\)", "i");
        if (mdlSelectedRe.test(String(res?.logMsg || ""))) {
          const lvlFallback = await rt.ensureThinkingLevelOnly(tokens[tokens.length - 1], {
            allowWhenBusy: true,
            verifyOnly: Boolean(msg.verifyOnly),
          });
          if (lvlFallback?.verified) return { ok: true, verified: true, logMsg: lvlFallback.logMsg };
        }
      }
      return { ok: true, verified: Boolean(res && res.verified), logMsg: res ? res.logMsg : "" };
    }

    if (msg.type === "STOP_GEMINI_STREAM") {
      const stopBtn = rt.getVisibleStopButton();
      if (stopBtn) { rt.dispatchRealCoordinateClick(stopBtn); await rt.sleep(1200); }
      const responses = rt.getModelResponses();
      const latestEl = responses.length > 0 ? responses[responses.length - 1] : null;
      return {
        ok: true,
        stopped: !!stopBtn,
        rawMarkdown: latestEl ? extractAudioxTurnMarkdown(latestEl) : "",
        charLen: latestEl ? rt.extractCleanFullTurnText(latestEl).length : 0,
      };
    }

    if (msg.type === "HARVEST_LAST_TURN") {
      const responses = rt.getModelResponses();
      if (responses.length === 0) return { ok: false, error: "No model-response elements found on page." };
      let targetEl = null, skippedStubs = 0;
      for (let i = responses.length - 1; i >= 0; i--) {
        const txt = rt.extractCleanFullTurnText(responses[i]);
        if (txt.length >= MIN_HARVEST_CHARS && !rt.isInlineErrorResponse(txt)) { targetEl = responses[i]; break; }
        skippedStubs++;
      }
      if (!targetEl) targetEl = responses[responses.length - 1];
      return { ok: true, rawMarkdown: extractAudioxTurnMarkdown(targetEl), skippedStubs, turnCount: responses.length };
    }

    if (msg.type === "STAGE_TURN_ATTACHMENT_AND_PROMPT") {
      const preserveExisting = Boolean(msg.preserveExistingAttachments);
      const requestedFiles = Array.isArray(msg.files) ? msg.files : [];
      const preTray = collectAudioxChipLabels();
      const alreadyMatchingTray =
        requestedFiles.length > 0 &&
        preTray.chipCount >= requestedFiles.length &&
        findUnmatchedFileNames(requestedFiles, preTray.entries).length === 0;

      await clearEditorWhenStopHidden(30000, preserveExisting || alreadyMatchingTray, preserveExisting || alreadyMatchingTray);

      let clearedChips = 0;
      if (!preserveExisting && !alreadyMatchingTray && msg.clearExistingAttachments !== false) {
        clearedChips = await clearStagedAttachmentChips();
      }

      const editor = rt.getPromptEditor();
      if (!editor) throw new Error("Gemini prompt editor not found.");
      const wantPrompt = String(msg.prompt || "");
      if (wantPrompt && rt.getEditorPlainText(editor).trim() !== wantPrompt.trim()) {
        await rt.populatePromptEditor(editor, wantPrompt);
      }

      if (alreadyMatchingTray || (preserveExisting && (preTray.chipCount > 0 || rt.isFileUploadInProgress()))) {
        await rt.sleep(250);
        return { ok: true, clearedChips: 0, reusedExistingChips: true };
      }

      let deferredUploadVerify = false;
      if (requestedFiles.length > 0) {
        try {
          await rt.attachOrStageFiles(requestedFiles, { waitForUploadComplete: false, preservePromptText: wantPrompt });
        } catch (attachErr) {
          const errStr = String(attachErr?.message || attachErr);
          const postTray = collectAudioxChipLabels();
          const missingNow = findUnmatchedFileNames(requestedFiles, postTray.entries);
          if (
            /ATTACHMENT_FAILED/i.test(errStr) &&
            (rt.isFileUploadInProgress() || (postTray.chipCount >= requestedFiles.length && missingNow.length === 0))
          ) {
            deferredUploadVerify = Boolean(rt.isFileUploadInProgress());
          } else {
            throw attachErr;
          }
        }
      }

      const postEditor = rt.getPromptEditor() || editor;
      if (wantPrompt && rt.getEditorPlainText(postEditor).trim().length === 0) {
        await rt.populatePromptEditor(postEditor, wantPrompt);
      }
      await rt.sleep(450);
      return { ok: true, clearedChips, deferredUploadVerify };
    }

    if (msg.type === "CHECK_UPLOAD_READY_AND_SEND") {
      const uploading = rt.isFileUploadInProgress();
      let btn = rt.getSendButton();
      let btnEnabled = rt.isSendButtonEnabled(btn);

      if (!uploading && !btnEnabled) {
        const ed = rt.getPromptEditor();
        if (ed && rt.getEditorPlainText(ed).length > 0 && typeof InputEvent === "function") {
          ed.dispatchEvent(new InputEvent("input", { bubbles: true, cancelable: true, composed: true, inputType: "insertText", data: " " }));
          await rt.sleep(150);
          btn = rt.getSendButton();
          btnEnabled = rt.isSendButtonEnabled(btn);
        }
      }
      if (uploading || !btnEnabled) return { ok: true, sent: false, uploading, btnEnabled };
      if (msg.readySettleMs && msg.readySettleMs > 0) await rt.sleep(msg.readySettleMs);

      const postSettleUploading = rt.isFileUploadInProgress();
      const finalBtn = rt.getSendButton();
      const postSettleEnabled = rt.isSendButtonEnabled(finalBtn);
      if (postSettleUploading || !postSettleEnabled) {
        return { ok: true, sent: false, uploading: postSettleUploading, btnEnabled: postSettleEnabled };
      }

      if (
        !msg.skipChipVerify &&
        Array.isArray(msg.expectedFileNames) &&
        msg.expectedFileNames.length > 0 &&
        typeof rt.collectAttachmentChipEntries === "function"
      ) {
        let trayCheck = collectAudioxChipLabels();
        let missingNames = findUnmatchedFileNames(msg.expectedFileNames, trayCheck.entries);
        if (missingNames.length > 0 && trayCheck.chipCount < msg.expectedFileNames.length) {
          await rt.sleep(600);
          trayCheck = collectAudioxChipLabels();
          missingNames = findUnmatchedFileNames(msg.expectedFileNames, trayCheck.entries);
        }
        if (missingNames.length > 0 && trayCheck.chipCount < msg.expectedFileNames.length) {
          return {
            ok: false,
            sent: false,
            error: `ATTACHMENT_FAILED: Could not verify (${missingNames.join(", ")}) in the Gemini prompt tray (saw ${trayCheck.chipCount}/${msg.expectedFileNames.length} chips). Focus the Gemini tab and click Continue.`,
          };
        }
      }

      const existingResponses = rt.getModelResponses();
      existingResponses.forEach((el) => { if (typeof el.setAttribute === "function") el.setAttribute("data-audiox-seen", "1"); });
      rt.getActiveErrorElements().forEach((el) => { if (typeof el.setAttribute === "function") el.setAttribute("data-audiox-err-seen", "1"); });

      const prevUserCount = typeof rt.getUserQueryElements === "function" ? rt.getUserQueryElements().length : 0;
      const prevModelCount = existingResponses.length;
      const edBefore = rt.getPromptEditor();
      const edBeforeLen = edBefore ? rt.getEditorPlainText(edBefore).length : 0;
      const beforeFp = rt.getLastTurnFingerprint();
      const verifyMs = msg.verifySubmissionMs !== undefined ? Math.max(0, Number(msg.verifySubmissionMs) || 0) : DEFAULT_VERIFY_SEND_MS;

      rt.setReplaySendFlag(true);
      try {
        rt.dispatchRealCoordinateClick(finalBtn);
        if (verifyMs === 0) return { ok: true, sent: true, beforeFp };

        const clickTs = Date.now();
        let retriedNudgeClick = false;
        while (Date.now() - clickTs < verifyMs) {
          await rt.sleep(250);
          const nowUserCount = typeof rt.getUserQueryElements === "function" ? rt.getUserQueryElements().length : prevUserCount;
          const nowModelCount = rt.getModelResponses().length;
          const stopVis = rt.isStopButtonVisible();
          const edNow = rt.getPromptEditor();
          const edLenNow = edNow ? rt.getEditorPlainText(edNow).length : 0;

          if (nowUserCount > prevUserCount || stopVis || nowModelCount > prevModelCount || (edBeforeLen > 0 && edLenNow === 0)) {
            return { ok: true, sent: true, beforeFp };
          }
          if (!retriedNudgeClick && Date.now() - clickTs >= 1800) {
            retriedNudgeClick = true;
            const retryBtn = rt.getSendButton();
            if (rt.isSendButtonEnabled(retryBtn)) {
              rt.dispatchRealCoordinateClick(retryBtn);
            } else if (edNow && typeof KeyboardEvent === "function") {
              edNow.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true, cancelable: true, composed: true }));
            }
          }
        }
      } finally {
        rt.setReplaySendFlag(false);
      }
      return { ok: false, sent: false, error: "SEND_NOT_ACCEPTED: Send click did not start a new Gemini turn." };
    }

    if (msg.type === "CHECK_GEMINI_TURN") {
      if (document.hidden && typeof window.dispatchEvent === "function") {
        window.dispatchEvent(new Event("resize"));
      }
      const beforeFp = msg.beforeFp || { count: 0, tail: "" };
      const responses = rt.getModelResponses();
      const stopVisible = rt.isStopButtonVisible();
      const restoredEditorChars = rt.getEditorPlainText(rt.getPromptEditor()).length;

      const unseenErrorEls = rt.getActiveErrorElements().filter((el) => !el.getAttribute || el.getAttribute("data-audiox-err-seen") !== "1");
      let hasErrorBanner = unseenErrorEls.length > 0;
      const errorBannerText = unseenErrorEls.map((el) => (el.textContent || "").replace(/\s+/g, " ").trim()).join(" | ").slice(0, 160);
      let isQuotaLimit = rt.isQuotaErrorText(errorBannerText);

      if (responses.length === 0) {
        const pageThoughts = stopVisible ? rt.getThoughtCharsForTurn(null) : 0;
        return {
          ok: true, isNewResponse: stopVisible && pageThoughts > 0, charLen: 0, thoughtCharLen: pageThoughts,
          rawContainerChars: 0, restoredEditorChars, stopVisible, hasErrorBanner, isQuotaLimit, errorBannerText,
        };
      }

      const latestEl = responses[responses.length - 1];
      const isAlreadySeenTurn = typeof latestEl.getAttribute === "function" && latestEl.getAttribute("data-audiox-seen") === "1";
      const hasUnseenTurn = typeof latestEl.getAttribute === "function" && !isAlreadySeenTurn;
      const currentText = rt.extractCleanFullTurnText(latestEl);
      const currentTail = currentText.slice(-160);

      if (isAlreadySeenTurn && responses.length <= (beforeFp.count || 0) && currentTail === (beforeFp.tail || "")) {
        return {
          ok: true, isNewResponse: stopVisible, charLen: 0, thoughtCharLen: 0, rawContainerChars: 0,
          restoredEditorChars, stopVisible, hasActionBar: false, hasErrorBanner, isQuotaLimit, errorBannerText, rawMarkdown: "",
        };
      }

      const thoughtCharLen = rt.getThoughtCharsForTurn(latestEl);
      const rawContainerChars = (latestEl.innerHTML || latestEl.textContent || "").length;
      const isNewResponse =
        hasUnseenTurn || responses.length > beforeFp.count || stopVisible ||
        (currentTail !== beforeFp.tail && (currentText.length >= MIN_NEW_TURN_CHARS || thoughtCharLen > 0));

      if (isNewResponse && !stopVisible && rt.isInlineErrorResponse(currentText)) {
        hasErrorBanner = true;
        if (rt.isQuotaErrorText(currentText)) isQuotaLimit = true;
      }
      if (isNewResponse && !stopVisible && !hasErrorBanner && typeof latestEl.cloneNode === "function") {
        const turnClone = latestEl.cloneNode(true);
        if (typeof turnClone.querySelectorAll === "function") {
          turnClone.querySelectorAll("pre, code, code-block").forEach((c) => c.remove());
        }
        const nonCodeText = (turnClone.textContent || "").replace(/\s+/g, " ").trim();
        if (/an error occurred|something went wrong|try again/i.test(nonCodeText)) hasErrorBanner = true;
        if (rt.isQuotaErrorText(nonCodeText)) { hasErrorBanner = true; isQuotaLimit = true; }
      }

      if (!isNewResponse) {
        return {
          ok: true, isNewResponse: false, charLen: 0, thoughtCharLen: stopVisible ? thoughtCharLen : 0,
          rawContainerChars, restoredEditorChars, stopVisible, hasErrorBanner, isQuotaLimit, errorBannerText,
        };
      }

      const hasActionBar = rt.hasBottomActionBar(latestEl);
      const rawMarkdown = !stopVisible && currentText.length >= MIN_HARVEST_CHARS ? extractAudioxTurnMarkdown(latestEl) : "";
      return {
        ok: true, isNewResponse: true, charLen: currentText.length, thoughtCharLen, rawContainerChars,
        restoredEditorChars, stopVisible, hasActionBar, hasErrorBanner, isQuotaLimit, errorBannerText, rawMarkdown,
      };
    }

    return { ok: false, error: `Unknown message type: ${msg.type}` };
  } catch (err) {
    return { ok: false, verified: false, logMsg: err.message, error: err.message };
  }
};

/** Executes MAIN-world Gemini DOM commands and escalates unfocused .m4a uploads via CdpTabKeepAwake. */
export class GeminiDomRunner {
  /** Returns the self-contained MAIN-world unthrottler and runtime bootstrap function. */
  static getMainWorldUnthrottler() {
    return GeminiPageRuntime.getMainWorldBootstrap();
  }

  /** Returns the self-contained MAIN-world AudioX pageRunner function. */
  static getInPageRunner() {
    return _geminiPageRunner;
  }

  /** Runs _geminiPageRunner directly inside the current JavaScript context for unit tests. */
  static async pageRunner(msg) {
    if (
      typeof globalThis.window !== "undefined" &&
      (!globalThis.window.__WMC_GEMINI_RUNTIME__ ||
        typeof globalThis.window.__WMC_GEMINI_RUNTIME__.setReplaySendFlag !== "function" ||
        typeof globalThis.window.__WMC_GEMINI_RUNTIME__.extractStructuredTurnMarkdown !== "function")
    ) {
      GeminiPageRuntime.installInCurrentContext();
    }
    return await _geminiPageRunner(msg);
  }

  /** Executes _geminiPageRunner in MAIN world with single-shot CDP .m4a upload escalation on unfocused tabs. */
  static async sendToTab(tabId, payload, scriptingApi = globalThis.chrome?.scripting, opts = {}) {
    if (!scriptingApi || typeof scriptingApi.executeScript !== "function") {
      throw new Error("chrome.scripting.executeScript is unavailable in this context.");
    }
    const runOnce = async (msgPayload) => {
      const directResults = await scriptingApi.executeScript({
        target: { tabId }, world: "MAIN", func: _geminiPageRunner, args: [msgPayload],
      });
      const firstRes = directResults && directResults[0] ? directResults[0].result : null;
      if (firstRes && !firstRes.needsRuntimeMount) return firstRes;
      return await GeminiPageRuntime.executeInMainWorld(tabId, _geminiPageRunner, msgPayload, scriptingApi);
    };

    const res = await runOnce(payload);
    const isFailedStage =
      payload?.type === "STAGE_TURN_ATTACHMENT_AND_PROMPT" &&
      Array.isArray(payload.files) &&
      payload.files.length > 0 &&
      res &&
      !res.ok &&
      /ATTACHMENT_FAILED/i.test(String(res.error || ""));
    if (!isFailedStage) return res;

    const chromeApi = opts?.chromeApi || globalThis.chrome || null;
    const extKeepAwake = opts?.keepAwake || null;
    if (extKeepAwake || chromeApi?.debugger) {
      const ka = extKeepAwake || new CdpTabKeepAwake({ chromeApi });
      try {
        const cdpRes = await ka.uploadFilesViaDebugger(tabId, payload.files, {
          chromeApi, prompt: String(payload.prompt || ""), explicitStart: true,
          waitForUploadComplete: false, allowDeferredUploadVerify: true, reason: "audiox_stage_upload",
        });
        if (cdpRes?.ok) {
          const postRes = await runOnce({ ...payload, preserveExistingAttachments: true, clearExistingAttachments: false });
          return postRes && typeof postRes === "object" ? { ...postRes, cdpEscalationAttempted: true } : postRes;
        }
      } finally {
        if (!extKeepAwake && opts?.keepDebuggerAttached !== true) {
          await ka.release(tabId, "audiox_stage_done", { chromeApi }).catch(() => {});
        }
      }
    }
    if (typeof chromeApi?.runtime?.sendMessage === "function") {
      try {
        const bgRes = await chromeApi.runtime.sendMessage({
          type: "WMC_CDP_UPLOAD_FILES", tabId, fileSpecs: payload.files, prompt: String(payload.prompt || ""),
          explicitStart: true, waitForUploadComplete: false, allowDeferredUploadVerify: true,
        });
        if (bgRes?.ok) {
          const postRes = await runOnce({ ...payload, preserveExistingAttachments: true, clearExistingAttachments: false });
          return postRes && typeof postRes === "object" ? { ...postRes, cdpEscalationAttempted: true } : postRes;
        }
      } catch (_) {}
    }
    return { ...res, cdpEscalationAttempted: true };
  }
}
