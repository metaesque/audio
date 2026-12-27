import test from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { GeminiDomRunner } from "../../../../lib/javascript/mxy/audio/GeminiDomRunner.js";
import { GeminiTurnCoordinator } from "../../../../lib/javascript/mxy/audio/GeminiTurnCoordinator.js";

test("test_pollForTurnCompletion_stall", async () => {
  let fakeNow = 1000;
  let pollCall = 0;

  const fakeDomRunner = {
    async sendToTab(_tabId, msg) {
      if (msg.type === "CHECK_GEMINI_TURN") {
        pollCall++;
        if (pollCall === 1) {
          return {
            ok: true,
            isNewResponse: true,
            charLen: 400,
            thoughtCharLen: 50,
            rawContainerChars: 800,
            restoredEditorChars: 0,
            stopVisible: true,
          };
        }
        if (pollCall === 2) {
          fakeNow += 250000;
          return {
            ok: true,
            isNewResponse: true,
            charLen: 400,
            thoughtCharLen: 50,
            rawContainerChars: 1450,
            restoredEditorChars: 0,
            stopVisible: true,
          };
        }
        fakeNow += 100000;
        return {
          ok: true,
          isNewResponse: true,
          charLen: 620,
          thoughtCharLen: 50,
          rawContainerChars: 1800,
          restoredEditorChars: 0,
          stopVisible: false,
          hasActionBar: false,
          rawMarkdown:
            "Output body\n[Turn1Pad: AABBCC-112233]\n[PackEof: DEADBEEF]\n[Canary: BATCH_SYNTHESIS_INTACT]",
        };
      }
      return { ok: true };
    },
  };

  const coord = new GeminiTurnCoordinator({
    domRunner: fakeDomRunner,
    sleepFn: async () => {},
    nowFn: () => fakeNow,
    initialTabId: 55,
  });

  const res = await coord.pollForTurnCompletion({
    tabId: 55,
    beforeFp: { count: 0, tail: "" },
    stallTimeoutMs: 300000,
  });

  assert.equal(res.stalledMidStream, false);
  assert.ok(res.rawMarkdown.includes("[PackEof: DEADBEEF]"));
});

test("test_pollForTurnCompletion_abort", async () => {
  let pollCall = 0;
  const rollbackRunner = {
    async sendToTab(_tabId, msg) {
      if (msg.type === "CHECK_GEMINI_TURN") {
        pollCall++;
        if (pollCall === 1) {
          return {
            ok: true,
            isNewResponse: true,
            charLen: 4200,
            thoughtCharLen: 120,
            rawContainerChars: 4500,
            restoredEditorChars: 0,
            stopVisible: true,
          };
        }
        return {
          ok: true,
          isNewResponse: false,
          charLen: 0,
          thoughtCharLen: 0,
          rawContainerChars: 0,
          restoredEditorChars: 840,
          stopVisible: false,
          rawMarkdown: "",
        };
      }
      return { ok: true };
    },
  };

  const coord = new GeminiTurnCoordinator({
    domRunner: rollbackRunner,
    sleepFn: async () => {},
    nowFn: () => 5000,
    initialTabId: 55,
  });

  await assert.rejects(
    () => coord.pollForTurnCompletion({ tabId: 55, beforeFp: { count: 0, tail: "" } }),
    /STREAM_ABORT_EARLY: Gemini rolled back/
  );

  let vanishCall = 0;
  const vanishRunner = {
    async sendToTab(_tabId, msg) {
      if (msg.type === "CHECK_GEMINI_TURN") {
        vanishCall++;
        if (vanishCall === 1) {
          return {
            ok: true,
            isNewResponse: true,
            charLen: 4200,
            thoughtCharLen: 90,
            rawContainerChars: 4400,
            restoredEditorChars: 0,
            stopVisible: true,
          };
        }
        return {
          ok: true,
          isNewResponse: true,
          charLen: 120,
          thoughtCharLen: 0,
          rawContainerChars: 140,
          restoredEditorChars: 0,
          stopVisible: false,
          hasActionBar: true,
          rawMarkdown: "Remnant stub without canary",
        };
      }
      return { ok: true };
    },
  };

  const vanishCoord = new GeminiTurnCoordinator({
    domRunner: vanishRunner,
    sleepFn: async () => {},
    nowFn: () => 5000,
    initialTabId: 55,
  });

  await assert.rejects(
    () => vanishCoord.pollForTurnCompletion({ tabId: 55, beforeFp: { count: 0, tail: "" } }),
    /STREAM_ABORT_EARLY: Response stream vanished/
  );
});

test("test_preparePadGuardedTurn_rotate", async () => {
  let navCount = 0;
  let modelVerified = false;
  const fakeChrome = {
    tabs: {
      get: async () => {
        throw new Error("Closed tab");
      },
      query: async (q) => {
        if (q.currentWindow || q.windowId === 1) return [];
        return [{ id: 999, windowId: 2, url: "https://gemini.google.com/app" }];
      },
      update: async () => {
        navCount++;
      },
    },
  };

  const coord = new GeminiTurnCoordinator({
    domRunner: {
      sendToTab: async () => ({ ok: true, verified: modelVerified }),
    },
    chromeApi: fakeChrome,
    sleepFn: async () => {},
    initialTabId: 44,
    initialWindowId: 1,
  });

  await assert.rejects(() => coord.resolveLockedTab(), /this browser window first/);

  const tab = { id: 77, windowId: 1, url: "https://gemini.google.com/app" };
  const ctxFiles = [{ name: "hcip_llm_v11.md", content: "# Spec v11\n" }];

  const haltPrep = await coord.preparePadGuardedTurn({
    tab,
    desiredModel: "Carbon High",
    needContext: true,
    preloadedContextFiles: ctxFiles,
    incomingPackChars: 2000,
    sessionProjectKey: "hcip/v11/Carbon High",
    skipModelCheck: false,
  });
  assert.equal(haltPrep.haltedForModel, true);
  assert.equal(navCount, 1);

  const resumeTurn0 = await coord.preparePadGuardedTurn({
    tab,
    desiredModel: "Carbon High",
    needContext: true,
    preloadedContextFiles: ctxFiles,
    incomingPackChars: 2000,
    sessionProjectKey: "hcip/v11/Carbon High",
    skipModelCheck: true,
    confirmedCurrentTurn: true,
  });
  assert.equal(resumeTurn0.haltedForModel, false);
  assert.equal(navCount, 1);
  assert.equal(resumeTurn0.activeSlot.slotIndex, 1);

  modelVerified = true;
  coord.batchChatSession.nextSlotIdx = 24;
  const rotated = await coord.preparePadGuardedTurn({
    tab,
    desiredModel: "Carbon High",
    needContext: true,
    preloadedContextFiles: ctxFiles,
    incomingPackChars: 2000,
    sessionProjectKey: "hcip/v11/Carbon High",
    skipModelCheck: true,
  });
  assert.equal(rotated.haltedForModel, false);
  assert.equal(navCount, 2);
  assert.equal(rotated.reusingChatContext, false);
  assert.equal(rotated.activeSlot.slotIndex, 1);
});

test("test_stageUploadAndSend_fallback", async () => {
  const runnerSrc = `(${GeminiDomRunner.getInPageRunner().toString()})`;
  let uploadingNow = true;
  let chipMounted = false;
  let clearRemoveClicks = 0;
  let editorText = "";

  const m4aName = "part01_of_06_00h00m00s_to_00h30m00s.m4a";
  const closeChipBtn = {
    getAttribute: (k) => (k === "aria-label" ? `Cancel upload ${m4aName}` : ""),
    textContent: "",
    closest: () => null,
    click: () => {
      clearRemoveClicks++;
    },
  };
  const inputContainer = {
    querySelectorAll: (sel) => {
      if (!chipMounted) return [];
      if (sel.includes("Cancel")) return [closeChipBtn];
      return [];
    },
  };

  const sandbox = {
    window: {
      __WMC_GEMX_REPLAYING_SEND__: false,
      __WMC_GEMINI_RUNTIME__: {
        version: "1.5.0",
        sleep: async () => {},
        isVisibleRect: () => true,
        dispatchRealCoordinateClick: (el) => el?.click?.(),
        extractStructuredTurnMarkdown: () => "",
        setReplaySendFlag: () => {},
        isStopButtonVisible: () => false,
        isFileUploadInProgress: () => uploadingNow,
        collectAttachmentChipEntries: () => ({ topChipCount: 0, entries: [] }),
        attachOrStageFiles: async () => {
          throw new Error(
            `ATTACHMENT_FAILED: Could not verify (${m4aName}) in the Gemini prompt tray (saw 0/1 chips).`
          );
        },
        getPromptEditor: () => ({}),
        getEditorPlainText: () => editorText,
        populatePromptEditor: async (_ed, txt) => {
          editorText = txt;
        },
        getSendButton: () => ({
          click: () => {
            editorText = "";
          },
        }),
        isSendButtonEnabled: () => !uploadingNow,
        getModelResponses: () => [],
        getUserQueryElements: () => [],
        getActiveErrorElements: () => [],
        getLastTurnFingerprint: () => ({ count: 0, tail: "" }),
      },
    },
    document: {
      hidden: false,
      querySelector: (sel) => (sel.includes("input-container") ? inputContainer : null),
      querySelectorAll: () => [],
    },
    Date: {
      now: (() => {
        let t = 1000;
        return () => {
          t += 300;
          return t;
        };
      })(),
    },
  };

  const pageRunner = vm.runInNewContext(runnerSrc, sandbox);

  const stageSpinner = await pageRunner({
    type: "STAGE_TURN_ATTACHMENT_AND_PROMPT",
    files: [{ name: m4aName, content: "AA==", encoding: "base64", mimeType: "audio/mp4" }],
    prompt: "[MED]\nTranscribe Part 01",
  });
  assert.equal(stageSpinner.ok, true);
  assert.equal(stageSpinner.deferredUploadVerify, true);
  assert.equal(editorText, "[MED]\nTranscribe Part 01");

  uploadingNow = false;
  chipMounted = true;
  const sendAfterSettle = await pageRunner({
    type: "CHECK_UPLOAD_READY_AND_SEND",
    readySettleMs: 0,
    verifySubmissionMs: 1000,
    expectedFileNames: [m4aName],
  });
  assert.equal(sendAfterSettle.ok, true);
  assert.equal(sendAfterSettle.sent, true);
  assert.equal(clearRemoveClicks, 0);

  let domSendCount = 0;
  const bgFallbackRes = await GeminiDomRunner.sendToTab(
    72,
    {
      type: "STAGE_TURN_ATTACHMENT_AND_PROMPT",
      files: [{ name: m4aName, content: "AA==", encoding: "base64" }],
      prompt: "[MED]\nPart 01",
    },
    {
      async executeScript({ args }) {
        domSendCount++;
        return domSendCount === 1
          ? [{ result: { ok: false, error: `ATTACHMENT_FAILED: saw 0/1 chips (${m4aName})` } }]
          : [{ result: { ok: true, reusedExistingChips: Boolean(args[0]?.preserveExistingAttachments) } }];
      },
    },
    {
      chromeApi: {
        runtime: {
          async sendMessage(msg) {
            return { ok: msg.type === "WMC_CDP_UPLOAD_FILES" };
          },
        },
      },
    }
  );
  assert.equal(bgFallbackRes.ok, true);
  assert.equal(bgFallbackRes.reusedExistingChips, true);

  const runtimeMsgs = [];
  const stageCalls = [];
  let stageAttempt = 0;
  let tabUpdates = 0;

  const coord = new GeminiTurnCoordinator({
    domRunner: {
      async sendToTab(_id, msg) {
        if (msg.type === "STAGE_TURN_ATTACHMENT_AND_PROMPT") {
          stageCalls.push(msg);
          stageAttempt++;
          if (stageAttempt === 1) {
            return { ok: false, error: `ATTACHMENT_FAILED: saw 0/1 chips (${m4aName})` };
          }
          return { ok: true };
        }
        if (msg.type === "CHECK_UPLOAD_READY_AND_SEND") {
          return { ok: true, sent: true, beforeFp: { count: 0, tail: "" } };
        }
        return { ok: true };
      },
    },
    chromeApi: {
      runtime: {
        async sendMessage(m) {
          runtimeMsgs.push(m);
          return { ok: true, uploadedCount: 1 };
        },
      },
      tabs: {
        async update() {
          tabUpdates++;
        },
      },
    },
    sleepFn: async () => {},
    initialTabId: 61,
  });

  await coord.stageUploadAndSend({
    tabId: 61,
    files: [{ name: m4aName, content: "AA==", encoding: "base64" }],
    prompt: "[MED]\nPart 01",
    stepId: "PART_01",
  });
  assert.equal(runtimeMsgs.some((m) => m.type === "WMC_SYNC_TAB_KEEP_AWAKE" && m.active === true), true);
  assert.equal(runtimeMsgs.some((m) => m.type === "WMC_CDP_UPLOAD_FILES"), true);
  assert.equal(stageCalls[1].preserveExistingAttachments, true);
  assert.equal(stageCalls[1].clearExistingAttachments, false);

  coord.armAttachmentContinueResume();
  assert.equal(coord.activateAttachmentResumeIfPending(true), true);
  await coord.navigateFreshChat(61, "https://gemini.google.com/app/c1", "PART_01");
  assert.equal(tabUpdates, 0, "Continue from ATTACHMENT_FAILED must not wipe the staged Gemini tab");
});
