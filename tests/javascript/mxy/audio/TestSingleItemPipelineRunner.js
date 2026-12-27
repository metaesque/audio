import test from "node:test";
import assert from "node:assert/strict";
import { AudioxConfig } from "../../../../lib/javascript/mxy/audio/AudioxConfig.js";
import { ChunkMetadataParser } from "../../../../lib/javascript/mxy/audio/ChunkMetadataParser.js";
import {
  RESUME_SYNTHESIS_DIRECT,
  SingleItemPipelineRunner,
} from "../../../../lib/javascript/mxy/audio/SingleItemPipelineRunner.js";

function makeMemItemHandle(filesMap) {
  return {
    kind: "directory",
    async getDirectoryHandle() {
      throw new Error("NotFound");
    },
    async getFileHandle(name, opts = {}) {
      if (!filesMap.has(name) && !opts.create) throw new Error("NotFound");
      return {
        async getFile() {
          const val = filesMap.get(name) || "";
          const encoded = new TextEncoder().encode(val);
          return {
            size: encoded.byteLength,
            text: async () => val,
            arrayBuffer: async () =>
              encoded.buffer.slice(encoded.byteOffset, encoded.byteOffset + encoded.byteLength),
          };
        },
        async createWritable() {
          let buf = "";
          return {
            write: async (c) => {
              buf += String(c);
            },
            close: async () => {
              filesMap.set(name, buf);
            },
          };
        },
      };
    },
    async removeEntry(name) {
      filesMap.delete(name);
    },
    async *values() {
      for (const [k, v] of filesMap.entries()) {
        yield { kind: "file", name: k, getFile: async () => ({ size: v.length }) };
      }
    },
  };
}

test("test_computeResumeOptions_chunks", () => {
  const noChunksState = { cachedVerbatimTranscript: "T".repeat(500), partTranscripts: {} };
  const directRes = SingleItemPipelineRunner.computeResumeOptions(
    [],
    { hasSourceAudio: true },
    noChunksState,
    12
  );
  assert.equal(directRes.defaultValue, RESUME_SYNTHESIS_DIRECT);
  assert.equal(directRes.options.length, 2);

  const chunks = [
    { partIndex: 1, totalParts: 2, startMMSS: "[" + "00:00]", endMMSS: "[" + "30:00]" },
    { partIndex: 2, totalParts: 2, startMMSS: "[" + "30:00]", endMMSS: "[" + "55:00]" },
  ];
  const partialState = {
    cachedVerbatimTranscript: "",
    partTranscripts: { 1: "Done part 1" },
    partPartialTranscripts: { 2: "Half of part 2" },
  };
  const chunkRes = SingleItemPipelineRunner.computeResumeOptions(chunks, null, partialState, 12);
  assert.equal(chunkRes.defaultValue, "2");
  assert.equal(chunkRes.options.length, 3);
  assert.ok(chunkRes.options[1].label.includes("◐"));
  assert.ok(chunkRes.options[2].label.includes("details.md"));
});

test("test_executeStep_resume", async () => {
  const c1Name = "part01_of_02_00h00m00s_to_00h30m00s.m4a";
  const c2Name = "part02_of_02_00h30m00s_to_01h00m00s.m4a";
  const chunks = [
    ChunkMetadataParser.parseChunkFilename(c1Name, "20261122-1449-Family"),
    ChunkMetadataParser.parseChunkFilename(c2Name, "20261122-1449-Family"),
  ];

  const filesMap = new Map([
    ["original.m4a", "audio-master"],
    [c1Name, "audio-c1"],
    [c2Name, "audio-c2"],
  ]);
  const itemHandle = makeMemItemHandle(filesMap);
  const colHandle = { async getDirectoryHandle() { return itemHandle; } };

  const partialRunState = {
    partTranscripts: {
      1: ("[" + "00:15] **Wade Holst:** Part one line.\n").repeat(20) + "[" + "29:50] End part 1.",
    },
    partPartialTranscripts: {},
    cachedVerbatimTranscript: "",
  };
  await SingleItemPipelineRunner.persistIncrementalTranscript(
    colHandle,
    "20261122-1449-Family",
    chunks,
    partialRunState,
    { primarySpeakers: "Wade Holst" }
  );
  assert.equal(filesMap.has("transcript.md"), false);
  assert.equal(filesMap.has("transcript.partial.md"), true);

  partialRunState.partTranscripts[2] =
    ("[" + "30:10] **Todd Holst:** Part two line.\n").repeat(20) + "[" + "59:45] End part 2.";
  await SingleItemPipelineRunner.persistIncrementalTranscript(
    colHandle,
    "20261122-1449-Family",
    chunks,
    partialRunState,
    { primarySpeakers: "Wade Holst, Todd Holst" }
  );
  assert.equal(filesMap.has("transcript.md"), true);
  assert.equal(filesMap.has("transcript.partial.md"), false);

  const overlapTail =
    "Shared overlap tail sentence exceeding sixty characters in total length here.\nSecond shared overlap line matching verbatim across continuation.";
  const savedPartialSummary =
    "# Forensic Fact & Quantitative Digest\n\n" + "Fact ".repeat(55) + "\n" + overlapTail;
  filesMap.set("synthesis_v11.partial.md", savedPartialSummary);

  const stagedFilesLog = [];
  const fakeCoord = {
    async resolveLockedTab() {
      return { id: 91, url: "https://gemini.google.com/app" };
    },
    async navigateFreshChat() {},
    async verifyOrSelectModel() {
      return { verified: true };
    },
    async stageUploadAndSend(opts) {
      stagedFilesLog.push(opts.files.map((f) => f.name));
      return { count: 0, tail: "" };
    },
    async pollForTurnCompletion() {
      const actBody = "# HCIP Deltas (v11)\n\n" + "Delta ".repeat(55);
      return {
        rawMarkdown: `${overlapTail}\n\n${AudioxConfig.MARKERS.ACTIONS_SPLIT}\n\n${actBody}\n[Canary: SYNTHESIS_INTACT]`,
        stalledMidStream: false,
        abortedByErrorBanner: false,
      };
    },
  };

  const runner = new SingleItemPipelineRunner({
    coordinator: fakeCoord,
    bridgeClient: { syncSymlinks: async () => {} },
    sleepFn: async () => {},
  });

  const synState = {
    status: "RUNNING",
    synthesisOnlyMode: false,
    activeStepIdx: 3,
    retryCount: 0,
    cachedVerbatimTranscript: filesMap.get("transcript.md"),
    synthesisMarkdown: "",
    partTranscripts: partialRunState.partTranscripts,
    partPartialTranscripts: {},
    stepMeta: {},
  };

  const ok = await runner.executeStep(
    {
      colHandle,
      itemName: "20261122-1449-Family",
      projectId: "hcip",
      collectionId: "meetings",
      projectLabel: "HCIP",
      relDirForBridge: "meetings/20261122-1449-Family",
      ver: 11,
      prof: AudioxConfig.PROFILES.meeting,
      chunkMins: 30,
      forceRechunk: false,
      chunkModelInput: "Carbon Low",
      synthesisModelInput: "Carbon High",
      verifyOnly: false,
      autoClean: false,
      speakerOpts: { primarySpeakers: "Wade Holst, Todd Holst" },
      runState: synState,
      inspectItemFn: async () => ({
        activeItemDesc: { isCompleteChunkSet: true, hasSourceAudio: true },
        detectedChunks: chunks,
      }),
      resolveContextFilesFn: async () => [
        { name: "hcip_llm_v11.md", content: "# Spec v11\n" },
        { name: "hcip_primer.md", content: "# Primer\n" },
      ],
      persistStateFn: async () => {},
      updateChunkProgressFn: () => {},
      checkBridgeFn: async () => null,
      onModelHaltFn: () => {},
      onClearHaltFn: () => {},
      onRefreshResumeDropdownFn: () => {},
      isCancelled: () => false,
    },
    false,
    0
  );

  assert.equal(ok, true);
  assert.deepEqual(stagedFilesLog[0], [
    "synthesis_resume_bundle_v11.md",
    "hcip_v11_context_pack.txt",
  ]);
  assert.equal(filesMap.get("summary.md").split("Shared overlap tail sentence").length - 1, 1);
  assert.equal(filesMap.has("synthesis_v11.partial.md"), false);
});

test("test_executeStep_reuse", async () => {
  const itemName = "20261124-1407-Stringam-Stephen";
  const c1Name = "part01_of_03_00h00m00s_to_00h30m00s.m4a";
  const c2Name = "part02_of_03_00h30m00s_to_01h00m00s.m4a";
  const c3Name = "part03_of_03_01h00m00s_to_01h01m25s.m4a";
  const chunks = [
    ChunkMetadataParser.parseChunkFilename(c1Name, itemName),
    ChunkMetadataParser.parseChunkFilename(c2Name, itemName),
    ChunkMetadataParser.parseChunkFilename(c3Name, itemName),
  ];

  const filesMap = new Map([
    ["original.m4a", "audio-master"],
    [c1Name, "audio-c1"],
    [c2Name, "audio-c2"],
    [c3Name, "audio-c3"],
  ]);
  const itemHandle = makeMemItemHandle(filesMap);
  const colHandle = { async getDirectoryHandle() { return itemHandle; } };

  const navSteps = [];
  const modelChecks = [];
  const sentStepIds = [];
  let synthesisFiles = [];

  const fakeCoord = {
    async resolveLockedTab() {
      return { id: 42, url: "https://gemini.google.com/app/chat1" };
    },
    async navigateFreshChat(_tabId, _url, stepId) {
      navSteps.push(stepId);
    },
    async verifyOrSelectModel(opts) {
      modelChecks.push(`${opts.stepId}:${opts.desiredModel}`);
      return { verified: true };
    },
    async stageUploadAndSend(opts) {
      sentStepIds.push(`${opts.stepId}:${opts.subPartIdx}`);
      if (opts.stepId === "SYNTHESIS") synthesisFiles = opts.files;
      return { count: sentStepIds.length - 1, tail: "" };
    },
    async pollForTurnCompletion(opts) {
      if (opts.stepId === "PART_01") {
        const body =
          ("[" + "00:12] **Wade Holst:** Part 1 discussion.\n").repeat(8) +
          "[" +
          "29:48] **Stephen:** Wrapping part 1.";
        return {
          rawMarkdown: `${body}\n[Canary: PART_01_INTACT]`,
          stalledMidStream: false,
          abortedByErrorBanner: false,
        };
      }
      if (opts.stepId === "PART_02") {
        const body =
          ("[" + "30:05] **Wade Holst:** Part 2 discussion.\n").repeat(8) +
          "[" +
          "57:40] **Stephen:** Quiet pack-up tail for two minutes.";
        return {
          rawMarkdown: `${body}\n[Canary: PART_02_INTACT]`,
          stalledMidStream: false,
          abortedByErrorBanner: false,
        };
      }
      if (opts.stepId === "PART_03") {
        const briefRelative = "[" + "00:06] **Stephen:** Bye for now!";
        return {
          rawMarkdown: `${briefRelative}\n[Canary: PART_03_INTACT]`,
          stalledMidStream: false,
          abortedByErrorBanner: false,
        };
      }
      const sum = "# Forensic Fact & Quantitative Digest\n\n" + "Fact ".repeat(55);
      const act = "# HCIP Strategic Deltas (v11)\n\n" + "Delta ".repeat(55);
      return {
        rawMarkdown: `${sum}\n\n${AudioxConfig.MARKERS.ACTIONS_SPLIT}\n\n${act}\n[Canary: SYNTHESIS_INTACT]`,
        stalledMidStream: false,
        abortedByErrorBanner: false,
      };
    },
  };

  const runner = new SingleItemPipelineRunner({
    coordinator: fakeCoord,
    bridgeClient: { syncSymlinks: async () => {} },
    sleepFn: async () => {},
  });

  const runState = {
    status: "RUNNING",
    synthesisOnlyMode: false,
    activeStepIdx: 1,
    retryCount: 0,
    cachedVerbatimTranscript: "",
    synthesisMarkdown: "",
    partTranscripts: {},
    partPartialTranscripts: {},
    stepMeta: {},
  };

  const ok = await runner.executeStep(
    {
      colHandle,
      itemName,
      projectId: "hcip",
      collectionId: "meetings",
      projectLabel: "HCIP",
      relDirForBridge: `meetings/${itemName}`,
      ver: 11,
      prof: AudioxConfig.PROFILES.meeting,
      chunkMins: 30,
      forceRechunk: false,
      chunkModelInput: "Carbon Low",
      synthesisModelInput: "Carbon High",
      verifyOnly: false,
      autoClean: false,
      speakerOpts: { primarySpeakers: "Wade Holst, Stephen" },
      runState,
      inspectItemFn: async () => ({
        activeItemDesc: { isCompleteChunkSet: true, hasSourceAudio: true },
        detectedChunks: chunks,
      }),
      resolveContextFilesFn: async () => [
        { name: "hcip_llm_v11.md", content: "# Spec v11\n" },
        { name: "hcip_primer.md", content: "# Primer\n" },
        { name: "bom.json.txt", content: '{"capex":1}\n' },
      ],
      persistStateFn: async () => {},
      updateChunkProgressFn: () => {},
      checkBridgeFn: async () => null,
      onModelHaltFn: () => {},
      onClearHaltFn: () => {},
      onRefreshResumeDropdownFn: () => {},
      isCancelled: () => false,
    },
    false,
    0
  );

  assert.equal(ok, true);
  assert.deepEqual(navSteps, ["PART_01"]);
  assert.deepEqual(modelChecks, ["PART_01:Carbon Low", "SYNTHESIS:Carbon High"]);
  assert.deepEqual(sentStepIds, ["PART_01:0", "PART_02:0", "PART_03:0", "SYNTHESIS:0"]);
  assert.deepEqual(
    synthesisFiles.map((f) => f.name),
    ["transcript.md", "hcip_v11_context_pack.txt"]
  );
  assert.ok(filesMap.get(chunks[2].mdFilename).includes("[" + "60:06] **Stephen:** Bye for now!"));
  assert.ok(filesMap.has("summary.md"));
  assert.ok(
    filesMap.has("details.md") || filesMap.has("details_v11.md") || filesMap.has("actions_v11.md")
  );
});

test("test_executeStep_spillover", async () => {
  const itemName = "20261124-1600-LongCall";
  const c1Name = "part01_of_02_00h00m00s_to_00h30m00s.m4a";
  const c2Name = "part02_of_02_00h30m00s_to_01h00m00s.m4a";
  const chunks = [
    ChunkMetadataParser.parseChunkFilename(c1Name, itemName),
    ChunkMetadataParser.parseChunkFilename(c2Name, itemName),
  ];

  const filesMap = new Map([
    ["original.m4a", "audio-master"],
    [c1Name, "audio-c1"],
    [c2Name, "audio-c2"],
  ]);
  const itemHandle = makeMemItemHandle(filesMap);
  const colHandle = { async getDirectoryHandle() { return itemHandle; } };

  const navSteps = [];
  let runnerRef = null;
  let bumpTokensOnNextSleep = false;

  const fakeCoord = {
    async resolveLockedTab() {
      return { id: 51, url: "https://gemini.google.com/app/chat2" };
    },
    async navigateFreshChat(_tabId, _url, stepId) {
      navSteps.push(stepId);
    },
    async verifyOrSelectModel() {
      return { verified: true };
    },
    async stageUploadAndSend() {
      return { count: 0, tail: "" };
    },
    async pollForTurnCompletion(opts) {
      if (opts.stepId === "PART_01" && opts.subPartIdx === 0) {
        const earlyStop =
          ("[" + "00:15] **Wade Holst:** Early speech.\n").repeat(6) +
          "[" +
          "10:00] **Wade Holst:** Pausing recording.";
        return {
          rawMarkdown: `${earlyStop}\n[Canary: PART_01_INTACT]`,
          stalledMidStream: false,
          abortedByErrorBanner: false,
        };
      }
      if (opts.stepId === "PART_01" && opts.subPartIdx === 1) {
        runnerRef.transcriptionChatState.estimatedTokens =
          AudioxConfig.CHUNKING.MAX_TRANSCRIPTION_CHAT_TOKENS;
        return {
          rawMarkdown: "There is no further audible speech in the recording.\n[Canary: PART_01_INTACT]",
          stalledMidStream: false,
          abortedByErrorBanner: false,
        };
      }
      if (opts.stepId === "PART_02") {
        bumpTokensOnNextSleep = true;
        return {
          rawMarkdown:
            ("[" + "30:10] **Wade Holst:** Resumed in rotated chat.\n").repeat(6) +
            "[" +
            "59:50] **Wade Holst:** Done.\n[Canary: PART_02_INTACT]",
          stalledMidStream: false,
          abortedByErrorBanner: false,
        };
      }
      const sum = "# Forensic Fact & Quantitative Digest\n\n" + "Fact ".repeat(55);
      const act = "# HCIP Strategic Deltas (v11)\n\n" + "Delta ".repeat(55);
      return {
        rawMarkdown: `${sum}\n\n${AudioxConfig.MARKERS.ACTIONS_SPLIT}\n\n${act}\n[Canary: SYNTHESIS_INTACT]`,
        stalledMidStream: false,
        abortedByErrorBanner: false,
      };
    },
  };

  runnerRef = new SingleItemPipelineRunner({
    coordinator: fakeCoord,
    bridgeClient: { syncSymlinks: async () => {} },
    sleepFn: async () => {
      if (bumpTokensOnNextSleep) {
        runnerRef.transcriptionChatState.estimatedTokens = 545000;
        bumpTokensOnNextSleep = false;
      }
      await Promise.resolve();
    },
  });

  const runState = {
    status: "RUNNING",
    synthesisOnlyMode: false,
    activeStepIdx: 1,
    retryCount: 0,
    cachedVerbatimTranscript: "",
    synthesisMarkdown: "",
    partTranscripts: {},
    partPartialTranscripts: {},
    stepMeta: {},
  };

  const ok = await runnerRef.executeStep(
    {
      colHandle,
      itemName,
      projectId: "hcip",
      collectionId: "meetings",
      projectLabel: "HCIP",
      relDirForBridge: `meetings/${itemName}`,
      ver: 11,
      prof: AudioxConfig.PROFILES.meeting,
      chunkMins: 30,
      forceRechunk: false,
      chunkModelInput: "Carbon Low",
      synthesisModelInput: "Carbon High",
      verifyOnly: false,
      autoClean: false,
      speakerOpts: { primarySpeakers: "Wade Holst" },
      runState,
      inspectItemFn: async () => ({
        activeItemDesc: { isCompleteChunkSet: true, hasSourceAudio: true },
        detectedChunks: chunks,
      }),
      resolveContextFilesFn: async () => [
        { name: "hcip_llm_v11.md", content: "# Spec v11\n" + "S".repeat(40000) },
      ],
      persistStateFn: async () => {},
      updateChunkProgressFn: () => {},
      checkBridgeFn: async () => null,
      onModelHaltFn: () => {},
      onClearHaltFn: () => {},
      onRefreshResumeDropdownFn: () => {},
      isCancelled: () => false,
    },
    false,
    0
  );

  assert.equal(ok, true);
  assert.deepEqual(
    navSteps,
    ["PART_01", "PART_02", "SYNTHESIS"],
    "Exceeding 550k projected tokens before synthesis must spill over into a fresh chat"
  );
  assert.equal(filesMap.has(`${chunks[0].mdFilename}.partial`), false);
});

test("test_executeStep_retry", async () => {
  const navCalls = [];
  const modelCalls = [];
  let attempt = 0;
  let stagedChips = [];

  const filesMap = new Map([
    ["context.md", "Human context: started 5 minutes into MNP call."],
    ["transcript.md", "# Verbatim Master Transcript\n" + ("[" + "00:05] Quote.\n").repeat(35)],
  ]);
  const itemHandle = makeMemItemHandle(filesMap);
  const colHandle = { async getDirectoryHandle() { return itemHandle; } };

  const fakeCoordinator = {
    async resolveLockedTab() {
      return { id: 88, url: "https://gemini.google.com/app/abc" };
    },
    async navigateFreshChat(tabId) {
      navCalls.push(tabId);
    },
    async verifyOrSelectModel(opts) {
      modelCalls.push(opts.desiredModel);
      return { verified: true };
    },
    async stageUploadAndSend(opts) {
      stagedChips = opts.files;
      return { count: 0, tail: "" };
    },
    async pollForTurnCompletion() {
      attempt++;
      if (attempt === 1) {
        throw new Error("STREAM_ABORT_EARLY: Server rolled back synthesis stream.");
      }
      const sum = "# Forensic Digest\n\n" + "Fact ".repeat(55);
      const act = "# HCIP Deltas (v12)\n\n" + "Delta ".repeat(55);
      return {
        rawMarkdown: `${sum}\n\n${AudioxConfig.MARKERS.DETAILS_SPLIT}\n\n${act}\n[Canary: SYNTHESIS_INTACT]`,
        stalledMidStream: false,
        abortedByErrorBanner: false,
      };
    },
  };

  const runner = new SingleItemPipelineRunner({
    coordinator: fakeCoordinator,
    bridgeClient: { syncSymlinks: async () => {} },
    sleepFn: async () => {},
  });

  const runState = {
    status: "RUNNING",
    synthesisOnlyMode: true,
    activeStepIdx: 1,
    retryCount: 0,
    cachedVerbatimTranscript: filesMap.get("transcript.md"),
    synthesisMarkdown: "stale fragment",
    partTranscripts: {},
    stepMeta: {},
  };

  const baseCtx = {
    colHandle,
    itemName: "20261117-1000-MNP",
    projectId: "hcip",
    collectionId: "meetings",
    projectLabel: "HCIP",
    relDirForBridge: "meetings/20261117-1000-MNP",
    ver: 12,
    prof: AudioxConfig.PROFILES.meeting,
    chunkMins: 30,
    forceRechunk: false,
    chunkModelInput: "Carbon Low",
    synthesisModelInput: "Carbon High",
    verifyOnly: false,
    autoClean: false,
    speakerOpts: { primarySpeakers: "Wade Holst" },
    runState,
    inspectItemFn: async () => ({ activeItemDesc: { hasTranscript: true }, detectedChunks: [] }),
    resolveContextFilesFn: async () => [
      { name: "llm.md", relPath: "spec/compiled/llm.md", content: "# Spec v12\n" },
      { name: "hcip_primer.md", relPath: "audio/hcip_primer.md", content: "# Primer\n" },
    ],
    persistStateFn: async () => {},
    updateChunkProgressFn: () => {},
    checkBridgeFn: async () => null,
    onModelHaltFn: () => {},
    onClearHaltFn: () => {},
    onRefreshResumeDropdownFn: () => {},
    isCancelled: () => false,
  };

  await assert.rejects(() => runner.executeStep(baseCtx, false, 0), /STREAM_ABORT_EARLY/);
  assert.equal(runState.synthesisMarkdown, "");

  runState.retryCount = 1;
  runner.resetSynthesisChatKey();
  const done = await runner.executeStep(baseCtx, false, 0);

  assert.equal(done, true);
  assert.equal(navCalls.length, 2);
  assert.equal(modelCalls.length, 2);
  assert.equal(stagedChips.length, 2);
  assert.equal(stagedChips[0].name, "transcript.md");
  assert.ok(stagedChips[0].content.includes("started 5 minutes into MNP call"));
  assert.equal(stagedChips[1].name, "hcip_v12_context_pack.txt");
  assert.ok(filesMap.has("summary.md"));
  assert.ok(
    filesMap.has("details.md") || filesMap.has("details_v12.md") || filesMap.has("actions_v12.md")
  );
});
