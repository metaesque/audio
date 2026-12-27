import test from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { GeminiPageRuntime } from "../../../../lib/javascript/mxy/core/chromex/GeminiPageRuntime.js";
import { GeminiDomRunner } from "../../../../lib/javascript/mxy/audio/GeminiDomRunner.js";
import { ChunkMetadataParser } from "../../../../lib/javascript/mxy/audio/ChunkMetadataParser.js";

test("test_getInPageRunner_poll", async () => {
  const bootSrc = `(${GeminiPageRuntime.getMainWorldBootstrap().toString()})`;
  const runnerSrc = `(${GeminiDomRunner.getInPageRunner().toString()})`;
  const codeBody = "[FILE:ep1/summary.md]\n" + "Fact ".repeat(40) + "\n[/FILE:ep1/summary.md]";
  const miniCanaryBlock =
    "[Turn1Pad: AABBCC-DDEEFF]\n[PackEof: 1234ABCD]\n[Canary: BATCH_SYNTHESIS_INTACT]";

  const codeEl1 = {
    tagName: "CODE",
    textContent: codeBody,
    closest: () => null,
    contains: () => false,
  };
  const preEl1 = {
    tagName: "PRE",
    textContent: codeBody,
    closest: () => null,
    contains: (other) => other === codeEl1,
  };
  const codeEl2 = {
    tagName: "CODE",
    textContent: miniCanaryBlock,
    closest: () => null,
    contains: () => false,
  };
  const preEl2 = {
    tagName: "PRE",
    textContent: miniCanaryBlock,
    closest: () => null,
    contains: (other) => other === codeEl2,
  };

  const makeBodyClone = () => {
    let strippedCode = false;
    return {
      get textContent() {
        return strippedCode ? "" : codeBody + "\n" + miniCanaryBlock;
      },
      querySelectorAll: (sel) => {
        if (sel === "code-block, pre") {
          return [
            {
              remove: () => {
                strippedCode = true;
              },
            },
          ];
        }
        return [];
      },
    };
  };

  const turnEl = {
    innerHTML: `<div>${codeBody}\n${miniCanaryBlock}</div>`,
    textContent: codeBody + "\n" + miniCanaryBlock,
    getAttribute: () => null,
    querySelector: () => ({ cloneNode: makeBodyClone }),
    querySelectorAll: (sel) =>
      sel === "pre code, code-block pre" ? [preEl1, codeEl1, preEl2, codeEl2] : [],
    cloneNode: () => ({ textContent: "", querySelectorAll: () => [] }),
  };

  const editorEl = {
    innerText: "Restored prompt after server rollback",
    textContent: "Restored prompt after server rollback",
  };

  const sandbox = {
    window: {
      getComputedStyle: () => ({ display: "block", visibility: "visible", opacity: "1" }),
      dispatchEvent: () => {},
    },
    document: {
      hidden: false,
      querySelector: (sel) => (sel.includes("ql-editor") ? editorEl : null),
      querySelectorAll: (sel) => (sel === "model-response" ? [turnEl] : []),
    },
    setTimeout,
    clearTimeout,
  };
  sandbox.window.document = sandbox.document;

  vm.runInNewContext(bootSrc, sandbox)();
  const runner = vm.runInNewContext(runnerSrc, sandbox);
  const poll = await runner({ type: "CHECK_GEMINI_TURN", beforeFp: { count: 0, tail: "" } });

  assert.equal(poll.ok, true);
  assert.equal(poll.restoredEditorChars, "Restored prompt after server rollback".length);
  assert.ok(poll.rawContainerChars > 100);
  assert.ok(poll.rawMarkdown.includes("[Turn1Pad: AABBCC-DDEEFF]"));
  assert.ok(poll.rawMarkdown.includes("[PackEof: 1234ABCD]"));

  const unwrapped = ChunkMetadataParser.extractOuterMarkdownBlock(poll.rawMarkdown);
  assert.ok(unwrapped.startsWith("[FILE:ep1/summary.md]"));
});

test("test_getInPageRunner_model", async () => {
  const runnerSrc = `(${GeminiDomRunner.getInPageRunner().toString()})`;
  let fullModelSelectCalls = 0;
  const thinkingCalls = [];

  const sandbox = {
    window: {
      __WMC_GEMINI_RUNTIME__: {
        version: "1.5.0",
        escapeRegExp: (s) => s,
        extractStructuredTurnMarkdown: () => "",
        setReplaySendFlag: () => {},
        getModelResponses: () => [{ textContent: "Part 01 transcript" }],
        ensureThinkingLevelOnly: async (level, opts) => {
          thinkingCalls.push({ level, opts });
          return {
            verified: true,
            quotaDowngraded: false,
            activeSummary: "Code & complex work 4 Carbon / High",
            logMsg: "✓ Auto-selected & verified thinking level 'High' (4 Carbon / High).",
          };
        },
        ensureModelSelected: async () => {
          fullModelSelectCalls++;
          return {
            verified: false,
            logMsg: "MDL:4 Carbon(SELECTED)(DISABLED) | LVL:Medium(SELECTED)",
          };
        },
      },
    },
    document: {
      querySelector: () => null,
      querySelectorAll: () => [],
    },
  };

  const runner = vm.runInNewContext(runnerSrc, sandbox);
  const res = await runner({
    type: "ENSURE_MODEL_SELECTED",
    targetModel: "Carbon High",
    verifyOnly: false,
  });

  assert.equal(res.ok, true);
  assert.equal(res.verified, true);
  assert.equal(thinkingCalls.length, 1);
  assert.equal(thinkingCalls[0].level, "High");
  assert.equal(
    fullModelSelectCalls,
    0,
    "Mid-chat thinking upgrade on active Carbon chat must not cycle disabled model-family radios"
  );
});

test("test_getInPageRunner_multiturn", async () => {
  const runnerSrc = `(${GeminiDomRunner.getInPageRunner().toString()})`;
  const turn1Body =
    ("[" + "00:15] **Wade Holst:** Part 01 speech.\n").repeat(80) + "[Canary: PART_01_INTACT]";
  const part2ShortBody = "[" + "60:04] **Stephen:** Bye!\n[Canary: PART_03_INTACT]";

  const makeTurn = (txt, seen = "1") => ({
    innerHTML: txt,
    textContent: txt,
    getAttribute: (k) => (k === "data-audiox-seen" ? seen : null),
    cloneNode: () => ({ textContent: "", querySelectorAll: () => [] }),
  });

  let stopVis = true;
  let editorText = "leftover";
  const fileInp = { value: "part01.m4a" };
  const turns = [makeTurn(turn1Body, "1")];

  const sandbox = {
    window: {
      __WMC_GEMINI_RUNTIME__: {
        version: "1.5.0",
        sleep: async () => {},
        isVisibleRect: () => true,
        dispatchRealCoordinateClick: () => {},
        extractStructuredTurnMarkdown: (el) => el.textContent,
        extractCleanFullTurnText: (el) => el.textContent,
        setReplaySendFlag: () => {},
        clearPromptEditor: async () => {
          throw new Error("Gemini is still busy (STREAMING) on a previous response.");
        },
        attachOrStageFiles: async () => 1,
        populatePromptEditor: async (_ed, txt) => {
          editorText = txt;
        },
        getModelResponses: () => turns,
        isStopButtonVisible: () => stopVis,
        isFileUploadInProgress: () => false,
        getPromptEditor: () => ({
          __quill: {
            setText: (txt) => {
              editorText = txt;
            },
          },
        }),
        getEditorPlainText: () => editorText,
        getActiveErrorElements: () => [],
        isQuotaErrorText: () => false,
        getThoughtCharsForTurn: () => 50,
        isInlineErrorResponse: () => false,
        hasBottomActionBar: () => true,
      },
    },
    document: {
      hidden: false,
      querySelector: () => null,
      querySelectorAll: (sel) => (sel.includes('type="file"') ? [fileInp] : []),
    },
  };

  const runner = vm.runInNewContext(runnerSrc, sandbox);

  const preMountPoll = await runner({
    type: "CHECK_GEMINI_TURN",
    beforeFp: { count: 1, tail: turn1Body.slice(-160) },
  });
  assert.equal(preMountPoll.ok, true);
  assert.equal(preMountPoll.isNewResponse, true);
  assert.equal(
    preMountPoll.charLen,
    0,
    "Must never bleed Turn 1's 20k chars into Turn 2 maxSeenChars"
  );
  assert.equal(preMountPoll.rawMarkdown, "");

  stopVis = false;
  const stageTurn2 = await runner({
    type: "STAGE_TURN_ATTACHMENT_AND_PROMPT",
    files: [
      {
        name: "part02_of_03_00h30m00s_to_01h00m00s.m4a",
        content: "AA==",
        encoding: "base64",
      },
    ],
    prompt: "Transcribe Part 02",
  });
  assert.equal(stageTurn2.ok, true);
  assert.equal(fileInp.value, "", "Must reset cached file input value before attaching Part 02");
  assert.equal(editorText, "Transcribe Part 02");

  turns.push(makeTurn(part2ShortBody, "0"));
  const postMountPoll = await runner({
    type: "CHECK_GEMINI_TURN",
    beforeFp: { count: 1, tail: turn1Body.slice(-160) },
  });
  assert.equal(postMountPoll.isNewResponse, true);
  assert.ok(postMountPoll.rawMarkdown.includes("PART_03_INTACT"));
});

test("test_getInPageRunner_stage", async () => {
  const runnerSrc = `(${GeminiDomRunner.getInPageRunner().toString()})`;
  let chipAlive = true;
  let replayFlagDuringSend = false;
  let acceptClick = false;
  let editorText = "[HIGH]\nAnalyze pack";

  const chipRemoveBtn = {
    closest: () => null,
    click: () => {
      chipAlive = false;
    },
  };
  const inputContainer = {
    querySelectorAll: () => (chipAlive ? [chipRemoveBtn] : []),
  };
  const sendBtn = {
    click: () => {
      replayFlagDuringSend = sandbox.window.__WMC_GEMX_REPLAYING_SEND__;
      if (acceptClick) {
        editorText = "";
      }
    },
  };
  const editorEl = {
    __quill: {
      setText: (txt) => {
        editorText = txt;
      },
    },
  };

  const fullRuntimeMock = {
    version: "1.4.0",
    sleep: async () => {},
    isVisibleRect: () => true,
    dispatchRealCoordinateClick: (el) => el.click && el.click(),
    extractStructuredTurnMarkdown: () => "",
    setReplaySendFlag: (v) => {
      sandbox.window.__WMC_GEMX_REPLAYING_SEND__ = v;
    },
    attachOrStageFiles: async () => 1,
    getPromptEditor: () => editorEl,
    getEditorPlainText: () => editorText,
    populatePromptEditor: async (_ed, txt) => {
      editorText = txt;
    },
    isFileUploadInProgress: () => false,
    getSendButton: () => sendBtn,
    isSendButtonEnabled: () => true,
    getModelResponses: () => [],
    getUserQueryElements: () => [],
    getActiveErrorElements: () => [],
    getLastTurnFingerprint: () => ({ count: 0, tail: "" }),
    isStopButtonVisible: () => false,
  };

  const sandbox = {
    window: {
      __WMC_GEMX_REPLAYING_SEND__: false,
      __WMC_GEMINI_RUNTIME__: null,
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
          t += 1200;
          return t;
        };
      })(),
    },
  };

  const runner = vm.runInNewContext(runnerSrc, sandbox);

  const unmounted = await runner({
    type: "STAGE_TURN_ATTACHMENT_AND_PROMPT",
    files: [],
    prompt: "x",
  });
  assert.equal(unmounted.ok, false);
  assert.equal(unmounted.needsRuntimeMount, true);

  sandbox.window.__WMC_GEMINI_RUNTIME__ = fullRuntimeMock;

  const stageRes = await runner({
    type: "STAGE_TURN_ATTACHMENT_AND_PROMPT",
    files: [{ name: "transcripts_pack_01.md", content: "body", encoding: "text" }],
    prompt: "[HIGH]\nAnalyze pack",
  });
  assert.equal(stageRes.ok, true);
  assert.equal(stageRes.clearedChips, 1);
  assert.equal(chipAlive, false);

  const swallowed = await runner({
    type: "CHECK_UPLOAD_READY_AND_SEND",
    readySettleMs: 0,
    verifySubmissionMs: 2500,
  });
  assert.equal(swallowed.ok, false);
  assert.match(swallowed.error, /SEND_NOT_ACCEPTED/);
  assert.equal(replayFlagDuringSend, true);
  assert.equal(sandbox.window.__WMC_GEMX_REPLAYING_SEND__, false);

  acceptClick = true;
  const accepted = await runner({
    type: "CHECK_UPLOAD_READY_AND_SEND",
    readySettleMs: 0,
    verifySubmissionMs: 2500,
  });
  assert.equal(accepted.ok, true);
  assert.equal(accepted.sent, true);
  assert.equal(sandbox.window.__WMC_GEMX_REPLAYING_SEND__, false);
});

test("test_sendToTab_mount", async () => {
  const mountedCalls = [];
  const mountedScripting = {
    async executeScript(opts) {
      mountedCalls.push(opts);
      return [{ result: { ok: true, verified: true } }];
    },
  };
  const fastRes = await GeminiDomRunner.sendToTab(
    33,
    { type: "ENSURE_MODEL_SELECTED", targetModel: "Carbon High" },
    mountedScripting
  );
  assert.equal(fastRes.ok, true);
  assert.equal(mountedCalls.length, 1);
  assert.equal(mountedCalls[0].world, "MAIN");

  const unmountedCalls = [];
  let mountedNow = false;
  const unmountedScripting = {
    async executeScript(opts) {
      unmountedCalls.push(opts);
      const fnStr = String(opts.func);
      if (opts.func === GeminiDomRunner.getMainWorldUnthrottler()) {
        mountedNow = true;
        return [{ result: GeminiPageRuntime.VERSION }];
      }
      if (
        fnStr.includes("installMainWorldWellnessAndIdlePatch") ||
        fnStr.includes("installMainWorldPickerAndIdentity")
      ) {
        return [{ result: GeminiPageRuntime.VERSION }];
      }
      if (!mountedNow) {
        return [{ result: { ok: false, needsRuntimeMount: true } }];
      }
      return [{ result: { ok: true, sent: true, beforeFp: { count: 1, tail: "ok" } } }];
    },
  };
  const bootRes = await GeminiDomRunner.sendToTab(
    33,
    { type: "STAGE_TURN_ATTACHMENT_AND_PROMPT", files: [], prompt: "[HIGH]\nTest" },
    unmountedScripting
  );
  assert.equal(bootRes.ok, true);
  assert.equal(unmountedCalls.length, 5);
  assert.ok(unmountedCalls.every((c) => c.world === "MAIN"));
  assert.equal(
    String(unmountedCalls[2].func).includes("installMainWorldWellnessAndIdlePatch"),
    true
  );
  assert.equal(
    String(unmountedCalls[3].func).includes("installMainWorldPickerAndIdentity"),
    true
  );
});
