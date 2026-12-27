import test from "node:test";
import assert from "node:assert/strict";
import { AudioxConfig, BATCH_MODE } from "../../../../lib/javascript/mxy/audio/AudioxConfig.js";
import { BatchAndRollupRunner } from "../../../../lib/javascript/mxy/audio/BatchAndRollupRunner.js";
import { ChunkMetadataParser } from "../../../../lib/javascript/mxy/audio/ChunkMetadataParser.js";
import { GeminiTurnCoordinator } from "../../../../lib/javascript/mxy/audio/GeminiTurnCoordinator.js";
import { LayerEpochStamper } from "../../../../lib/javascript/mxy/audio/LayerEpochStamper.js";

class MemDir {
  constructor(name, files = {}) {
    this.kind = "directory";
    this.name = name;
    this.dirs = new Map();
    this.files = new Map(Object.entries(files));
  }
  async getDirectoryHandle(name, opts = {}) {
    if (this.dirs.has(name)) return this.dirs.get(name);
    if (opts.create) {
      const d = new MemDir(name);
      this.dirs.set(name, d);
      return d;
    }
    throw new Error("NotFound");
  }
  async getFileHandle(name, opts = {}) {
    if (!this.files.has(name) && !opts.create) throw new Error("NotFound");
    const self = this;
    return {
      kind: "file",
      name,
      async getFile() {
        const txt = self.files.get(name) || "";
        return { size: txt.length, text: async () => txt };
      },
      async createWritable() {
        let buf = "";
        return {
          write: async (c) => {
            buf += String(c);
          },
          close: async () => {
            self.files.set(name, buf);
          },
        };
      },
    };
  }
  async removeEntry(name) {
    this.files.delete(name);
  }
  async *values() {
    for (const [k, v] of this.files.entries()) {
      yield { kind: "file", name: k, getFile: async () => ({ size: v.length }) };
    }
  }
}

test("test_runBatchQueue_pad", async () => {
  const itemName = "20261113-1426-Simson";
  const colHandle = new MemDir("meetings");
  const itemDir = new MemDir(itemName, {
    "context.md": "Started 10m in.",
    "summary.md": "# Existing Timeless Summary\n" + "S".repeat(250),
    "transcript.md": "# Verbatim Master Transcript\n" + ("[" + "00:10] Quote line.\n").repeat(30),
  });
  colHandle.dirs.set(itemName, itemDir);

  let lastPackSentinel = "";
  let sentTurns = 0;
  let navUpdates = 0;
  const stagedNamesPerTurn = [];

  const fakeDomRunner = {
    async sendToTab(_tabId, msg) {
      if (msg.type === "ENSURE_MODEL_SELECTED") return { ok: true, verified: true };
      if (msg.type === "STAGE_TURN_ATTACHMENT_AND_PROMPT") {
        stagedNamesPerTurn.push(msg.files.map((f) => f.name));
        const packFile = msg.files[0];
        const m = packFile.content.match(/AUDIOX_PACK_EOF_SENTINEL:\s*([0-9A-F]+)/i);
        lastPackSentinel = m ? m[1] : "";
        return { ok: true };
      }
      if (msg.type === "CHECK_UPLOAD_READY_AND_SEND") {
        sentTurns++;
        return { ok: true, sent: true, beforeFp: { count: 0, tail: "" } };
      }
      if (msg.type === "CHECK_GEMINI_TURN") {
        const activePadSlot = coord.batchChatSession.padSlots[0];
        const B5 = AudioxConfig.MARKERS.B5_FENCE;
        const padLine =
          sentTurns === 1
            ? "[Turn1Pad: 000000-000000]"
            : `[Turn1Pad: ${activePadSlot.headVal}-${activePadSlot.eofVal}]`;
        const out = [
          `${B5}text`,
          `[FILE:${itemName}/details.md]`,
          "# HCIP Strategic Deltas\n\n" + "Delta ".repeat(55),
          `[/FILE:${itemName}/details.md]`,
          padLine,
          `[PackEof: ${lastPackSentinel}]`,
          "[Canary: BATCH_SYNTHESIS_INTACT]",
          `${B5}`,
        ].join("\n");
        return {
          ok: true,
          isNewResponse: true,
          charLen: out.length,
          thoughtCharLen: 20,
          rawContainerChars: out.length + 50,
          stopVisible: false,
          hasActionBar: true,
          rawMarkdown: out,
        };
      }
      return { ok: true };
    },
  };

  const coord = new GeminiTurnCoordinator({
    domRunner: fakeDomRunner,
    chromeApi: {
      tabs: {
        get: async () => ({ id: 7, windowId: 1, url: "https://gemini.google.com/app" }),
        update: async () => {
          navUpdates++;
        },
      },
    },
    sleepFn: async () => {},
    initialTabId: 7,
  });

  const runner = new BatchAndRollupRunner({
    coordinator: coord,
    bridgeClient: { syncSymlinks: async () => {} },
    sleepFn: async () => {},
  });

  const runState = {
    status: "BATCH_RUNNING",
    batchQueueNames: [itemName],
    activePackItemNames: [],
    promptsUsedInBatch: 0,
    retryCount: 0,
    stepMeta: {},
  };

  const ok = await runner.runBatchQueue({
    colHandle,
    projectId: "hcip",
    projectLabel: "HCIP",
    ver: 12,
    prof: AudioxConfig.PROFILES.meeting,
    batchMode: BATCH_MODE.ACTIONS_FROM_TRANSCRIPTS,
    desiredModel: "Carbon High",
    maxPrompts: 5,
    itemsPerPrompt: 2,
    maxPackKb: 560,
    cooldownSecs: 2,
    attachContext: true,
    verifyOnly: false,
    autoClean: false,
    domainVocab: "HCIP",
    runState,
    getCollectionItemsFn: () => [
      { itemName, effectiveTranscriptBytes: 800, fileSizes: new Map([["context.md", 20]]) },
    ],
    resolveContextFilesFn: async () => [
      { name: "llm.md", relPath: "spec/compiled/llm.md", content: "# Spec v12\n" },
      { name: "hcip_primer.md", relPath: "audio/hcip_primer.md", content: "# Primer\n" },
      { name: "bom.json.txt", relPath: "finance/bom.json", content: '{"capex":1}\n' },
    ],
    relDirForItemFn: (n) => `meetings/${n}`,
    focusItemInUiFn: async () => {},
    reloadCollectionFn: async () => {},
    persistStateFn: async () => {},
    onModelHaltFn: () => {},
    onClearHaltFn: () => {},
    onBatchSummaryUpdateFn: () => {},
    isCancelled: () => false,
  });

  assert.equal(ok, true);
  assert.equal(sentTurns, 2);
  assert.equal(navUpdates, 2);
  assert.deepEqual(stagedNamesPerTurn[0], [
    "transcripts_pack_01.md",
    "hcip_v12_context_pack.txt",
  ]);
  assert.ok(itemDir.files.get("summary.md").startsWith("# Existing Timeless Summary"));
  const detTxt = itemDir.files.get("details.md") || itemDir.files.get("details_v12.md") || "";
  assert.ok(detTxt.startsWith("# HCIP Strategic Deltas"));
  assert.equal(LayerEpochStamper.parseLayerBHeader(detTxt).projectVersion, 12);
  const convTxt =
    itemDir.files.get("conversation.md") || itemDir.files.get("conversation_v12.md") || "";
  assert.ok(convTxt.includes("Started 10m in."));
});

test("test_runBatchQueue_primer", async () => {
  const itemName = "20261129-1842-Bros";
  const colHandle = new MemDir("meetings");
  const itemDir = new MemDir(itemName, {
    "transcript.md": "# Verbatim Master Transcript\n" + ("[" + "00:10] Line.\n").repeat(30),
  });
  colHandle.dirs.set(itemName, itemDir);

  let stagedFiles = [];
  let lastPackSentinel = "";
  let mode = "batch_sum";

  const fakeDomRunner = {
    async sendToTab(_tabId, msg) {
      if (msg.type === "ENSURE_MODEL_SELECTED") return { ok: true, verified: true };
      if (msg.type === "STAGE_TURN_ATTACHMENT_AND_PROMPT") {
        stagedFiles = msg.files;
        const m = msg.files[0].content.match(/AUDIOX_PACK_EOF_SENTINEL:\s*([0-9A-F]+)/i);
        lastPackSentinel = m ? m[1] : "";
        return { ok: true };
      }
      if (msg.type === "CHECK_UPLOAD_READY_AND_SEND") {
        return { ok: true, sent: true, beforeFp: { count: 0, tail: "" } };
      }
      if (msg.type === "CHECK_GEMINI_TURN") {
        const slot = coord.batchChatSession.padSlots[0];
        const B5 = AudioxConfig.MARKERS.B5_FENCE;
        const body =
          mode === "batch_sum"
            ? `[FILE:${itemName}/summary.md]\n# Forensic Summary\n- **One-Sentence Summary:** Bros.\n\n${"Fact ".repeat(55)}\n[/FILE:${itemName}/summary.md]`
            : `[FILE:details-moonshots-20261101-20261130.md]\n# Moonshots Rollup\n\n${"Rollup ".repeat(55)}\n[/FILE:details-moonshots-20261101-20261130.md]`;
        const out = [
          `${B5}text`,
          body,
          `[Turn1Pad: ${slot.headVal}-${slot.eofVal}]`,
          lastPackSentinel ? `[PackEof: ${lastPackSentinel}]` : "",
          "[Canary: BATCH_SYNTHESIS_INTACT]",
          `${B5}`,
        ].join("\n");
        return {
          ok: true,
          isNewResponse: true,
          charLen: out.length,
          thoughtCharLen: 10,
          rawContainerChars: out.length + 20,
          stopVisible: false,
          hasActionBar: true,
          rawMarkdown: out,
        };
      }
      if (msg.type === "HARVEST_LAST_TURN") {
        return {
          ok: true,
          rawMarkdown:
            "[FILE:details-meetings-20261101-20261130.md]\n# Harvested Rollup\n\n" +
            "Harvest ".repeat(50) +
            "\n[/FILE:details-meetings-20261101-20261130.md]",
        };
      }
      return { ok: true };
    },
  };

  const coord = new GeminiTurnCoordinator({
    domRunner: fakeDomRunner,
    chromeApi: {
      tabs: {
        get: async () => ({ id: 12, windowId: 1, url: "https://gemini.google.com/app" }),
        update: async () => {},
      },
    },
    sleepFn: async () => {},
    initialTabId: 12,
  });

  const runner = new BatchAndRollupRunner({
    coordinator: coord,
    bridgeClient: { syncSymlinks: async () => {} },
    sleepFn: async () => {},
  });

  const sumState = {
    status: "BATCH_RUNNING",
    batchQueueNames: [itemName],
    activePackItemNames: [],
    promptsUsedInBatch: 0,
    retryCount: 0,
    stepMeta: {},
  };

  await runner.runBatchQueue({
    colHandle,
    projectId: "hcip",
    projectLabel: "HCIP",
    ver: 12,
    prof: AudioxConfig.PROFILES.meeting,
    batchMode: BATCH_MODE.SUMMARIES_ONLY,
    desiredModel: "Carbon High",
    maxPrompts: 3,
    itemsPerPrompt: 2,
    maxPackKb: 560,
    cooldownSecs: 1,
    attachContext: true,
    verifyOnly: false,
    autoClean: false,
    domainVocab: "HCIP",
    runState: sumState,
    getCollectionItemsFn: () => [{ itemName, effectiveTranscriptBytes: 600, fileSizes: new Map() }],
    resolveContextFilesFn: async () => [
      { name: "llm.md", relPath: "spec/compiled/llm.md", content: "# Versioned Spec\n" },
      { name: "hcip_primer.md", relPath: "audio/hcip_primer.md", content: "# Entity Primer\n" },
    ],
    relDirForItemFn: (n) => `meetings/${n}`,
    focusItemInUiFn: async () => {},
    reloadCollectionFn: async () => {},
    persistStateFn: async () => {},
    onModelHaltFn: () => {},
    onClearHaltFn: () => {},
    onBatchSummaryUpdateFn: () => {},
    isCancelled: () => false,
  });

  assert.equal(stagedFiles.length, 2);
  assert.equal(stagedFiles[0].name, "transcripts_pack_01.md");
  assert.equal(stagedFiles[1].name, "hcip_v12_context_pack.txt");
  assert.ok(stagedFiles[1].content.includes("hcip_primer.md"));
  assert.equal(stagedFiles[1].content.includes("# Versioned Spec"), false);
  assert.equal(LayerEpochStamper.parseLayerAHeader(itemDir.files.get("summary.md")).layerAEpoch, 1);

  mode = "rollup";
  const audioxDir = new MemDir("audiox", {
    "rollup_summaries_moonshots_20261101_to_20261130.md":
      "# Rollup Bundle\n" + "R".repeat(300) + "\n<!-- AUDIOX_PACK_EOF_SENTINEL: A1B2C3D4 -->\n",
  });
  const rollupState = { status: "RUNNING", activeRollupRunning: true, retryCount: 0, stepMeta: {} };
  await runner.runRollupBundle({
    audioxDirHandle: audioxDir,
    rollupFilename: "rollup_summaries_moonshots_20261101_to_20261130.md",
    projectId: "hcip",
    projectLabel: "HCIP",
    ver: 12,
    desiredModel: "Carbon High",
    verifyOnly: false,
    runState: rollupState,
    resolveContextFilesFn: async () => [
      { name: "llm.md", relPath: "spec/compiled/llm.md", content: "# Spec v12\n" },
      { name: "hcip_primer.md", relPath: "audio/hcip_primer.md", content: "# Primer\n" },
    ],
    persistStateFn: async () => {},
    onModelHaltFn: () => {},
    onClearHaltFn: () => {},
    isCancelled: () => false,
  });

  assert.deepEqual(
    stagedFiles.map((f) => f.name),
    ["rollup_summaries_moonshots_20261101_to_20261130.md", "hcip_v12_context_pack.txt"]
  );
  const savedRollup = audioxDir.files.get("details-moonshots-20261101-20261130.md") || "";
  assert.equal(LayerEpochStamper.parseLayerBHeader(savedRollup).projectVersion, 12);

  const harvRes = await runner.harvestLastTurn({
    audioxDirHandle: audioxDir,
    projectId: "hcip",
    ver: 12,
    runState: rollupState,
    persistStateFn: async () => {},
  });
  assert.equal(harvRes.kind, "rollup");
  assert.ok(audioxDir.files.has("details-meetings-20261101-20261130.md"));
});

test("test_harvestLastTurn_chunk", async () => {
  const itemName = "20261124-1407-Stringam-Stephen";
  const chunks = [
    ChunkMetadataParser.parseChunkFilename("part01_of_03_00h00m00s_to_00h30m00s.m4a", itemName),
    ChunkMetadataParser.parseChunkFilename("part02_of_03_00h30m00s_to_01h00m00s.m4a", itemName),
    ChunkMetadataParser.parseChunkFilename("part03_of_03_01h00m00s_to_01h01m20s.m4a", itemName),
  ];

  const diskPart1 =
    "## Part 01 of 03 ([" + "00:00] to [" + "30:00])\n\n" +
    ("[" + "01:10] **Wade Holst:** Part 01 intact on disk.\n").repeat(6);
  const diskPart2 =
    "## Part 02 of 03 ([" + "30:00] to [" + "60:00])\n\n" +
    ("[" + "31:10] **Stephen:** Part 02 intact on disk.\n").repeat(6);

  const colHandle = new MemDir("meetings");
  const itemDir = new MemDir(itemName, {
    [chunks[0].mdFilename]: diskPart1,
    [chunks[1].mdFilename]: diskPart2,
  });
  colHandle.dirs.set(itemName, itemDir);

  let nextRaw = "[" + "00:05] **Stephen:** Bye for now!\n[Canary: PART_03_INTACT]";
  const coord = new GeminiTurnCoordinator({
    domRunner: { sendToTab: async () => ({ ok: true, rawMarkdown: nextRaw }) },
    chromeApi: {
      tabs: { get: async () => ({ id: 14, windowId: 1, url: "https://gemini.google.com/app" }) },
    },
    sleepFn: async () => {},
    initialTabId: 14,
  });
  const runner = new BatchAndRollupRunner({
    coordinator: coord,
    bridgeClient: { syncSymlinks: async () => {} },
    sleepFn: async () => {},
  });

  const runState = {
    status: "ERROR",
    activeStepIdx: 3,
    synthesisOnlyMode: false,
    partTranscripts: {},
    partPartialTranscripts: {},
    cachedVerbatimTranscript: "",
    batchQueueNames: [],
    activePackItemNames: [],
    stepMeta: {},
  };

  const chunkRes = await runner.harvestLastTurn({
    colHandle,
    audioxDirHandle: null,
    projectId: "hcip",
    itemName,
    ver: 12,
    batchMode: BATCH_MODE.FULL_SUMMARY_AND_ACTIONS,
    detectedChunks: chunks,
    speakerOpts: { primarySpeakers: "Wade Holst, Stephen" },
    isSynthesisStepSelected: false,
    selectedResumeStepValue: "1",
    targetChunkPartIndex: 1,
    collectionItemNames: [itemName],
    relDirForItemFn: (n) => `meetings/${n}`,
    runState,
    reloadCollectionFn: async () => {},
    persistStateFn: async () => {},
  });

  assert.equal(chunkRes.kind, "chunk");
  assert.equal(runState.activeStepIdx, 4);
  assert.equal(itemDir.files.get(chunks[0].mdFilename), diskPart1);
  assert.ok(itemDir.files.get(chunks[2].mdFilename).includes("[" + "60:05] **Stephen:**"));

  const sumBody = "# Forensic Fact & Quantitative Digest\n\n" + "Fact ".repeat(55);
  const detBody = "# HCIP Strategic Deltas\n\n" + "Delta ".repeat(55);
  nextRaw = `${sumBody}\n\n${AudioxConfig.MARKERS.DETAILS_SPLIT}\n\n${detBody}`;

  const synRes = await runner.harvestLastTurn({
    colHandle,
    audioxDirHandle: null,
    projectId: "hcip",
    itemName,
    ver: 12,
    batchMode: BATCH_MODE.FULL_SUMMARY_AND_ACTIONS,
    detectedChunks: chunks,
    speakerOpts: { primarySpeakers: "Wade Holst, Stephen" },
    isSynthesisStepSelected: false,
    selectedResumeStepValue: "4",
    collectionItemNames: [itemName],
    relDirForItemFn: (n) => `meetings/${n}`,
    runState,
    reloadCollectionFn: async () => {},
    persistStateFn: async () => {},
  });

  assert.equal(synRes.kind, "single_synthesis");
  assert.equal(itemDir.files.get(chunks[0].mdFilename), diskPart1);
  assert.ok(itemDir.files.get("summary.md").startsWith("# Forensic Fact"));
  assert.ok(
    itemDir.files.has("details.md") ||
      itemDir.files.has("details_v12.md") ||
      itemDir.files.has("actions_v12.md")
  );
});

test("test_runBatchQueue_analysis", async () => {
  const itemName = "20261130-0900-MNP";
  const colHandle = new MemDir("meetings");
  const itemDir = new MemDir(itemName, {
    "context.md": "MNP tax structure discussion.",
    "analysis.md":
      "# Forensic Analysis\n- **layer_a_epoch:** 1\n\n" +
      "AnaFact ".repeat(40) +
      "\n[RECORDS_JSONL]\n{\"kind\":\"FACT\"}\n[/RECORDS_JSONL]",
    "transcript.md": "# Verbatim Master Transcript\n" + ("[" + "00:10] Quote line.\n").repeat(30),
  });
  colHandle.dirs.set(itemName, itemDir);

  let stagedNames = [];
  let lastSentinel = "";
  const fakeDomRunner = {
    async sendToTab(_tabId, msg) {
      if (msg.type === "ENSURE_MODEL_SELECTED") return { ok: true, verified: true };
      if (msg.type === "STAGE_TURN_ATTACHMENT_AND_PROMPT") {
        stagedNames = msg.files.map((f) => f.name);
        const m = msg.files[0].content.match(/AUDIOX_PACK_EOF_SENTINEL:\s*([0-9A-F]+)/i);
        lastSentinel = m ? m[1] : "";
        return { ok: true };
      }
      if (msg.type === "CHECK_UPLOAD_READY_AND_SEND") {
        return { ok: true, sent: true, beforeFp: { count: 0, tail: "" } };
      }
      if (msg.type === "CHECK_GEMINI_TURN") {
        const slot = coord.batchChatSession.padSlots[0];
        const B5 = AudioxConfig.MARKERS.B5_FENCE;
        const out = [
          `${B5}text`,
          `[FILE:${itemName}/summary.md]`,
          "# HCIP Executive Human Brief\n- **One-Sentence Summary:** MNP v12 brief.\n" +
            "Brief ".repeat(35),
          `[/FILE:${itemName}/summary.md]`,
          `[FILE:${itemName}/details.md]`,
          "# HCIP v12 Contextual Dossier\n\n" + "Delta ".repeat(55),
          `[/FILE:${itemName}/details.md]`,
          `[Turn1Pad: ${slot.headVal}-${slot.eofVal}]`,
          `[PackEof: ${lastSentinel}]`,
          "[Canary: BATCH_SYNTHESIS_INTACT]",
          `${B5}`,
        ].join("\n");
        return {
          ok: true,
          isNewResponse: true,
          charLen: out.length,
          thoughtCharLen: 10,
          rawContainerChars: out.length + 20,
          stopVisible: false,
          hasActionBar: true,
          rawMarkdown: out,
        };
      }
      return { ok: true };
    },
  };

  const coord = new GeminiTurnCoordinator({
    domRunner: fakeDomRunner,
    chromeApi: {
      tabs: {
        get: async () => ({ id: 19, windowId: 1, url: "https://gemini.google.com/app" }),
        update: async () => {},
      },
    },
    sleepFn: async () => {},
    initialTabId: 19,
  });
  const runner = new BatchAndRollupRunner({
    coordinator: coord,
    bridgeClient: { syncSymlinks: async () => {} },
    sleepFn: async () => {},
  });
  const runState = {
    status: "BATCH_RUNNING",
    batchQueueNames: [itemName],
    activePackItemNames: [],
    promptsUsedInBatch: 0,
    retryCount: 0,
    stepMeta: {},
  };

  const ok = await runner.runBatchQueue({
    colHandle,
    projectId: "hcip",
    projectLabel: "HCIP",
    ver: 12,
    prof: AudioxConfig.PROFILES.meeting,
    batchMode: BATCH_MODE.ACTIONS_FROM_SUMMARIES,
    desiredModel: "Carbon High",
    maxPrompts: 3,
    itemsPerPrompt: 2,
    maxPackKb: 560,
    cooldownSecs: 1,
    attachContext: true,
    verifyOnly: false,
    autoClean: false,
    domainVocab: "HCIP",
    runState,
    getCollectionItemsFn: () => [
      { itemName, analysisBytes: 600, fileSizes: new Map([["context.md", 30], ["analysis.md", 600]]) },
    ],
    resolveContextFilesFn: async () => [
      { name: "llm.md", relPath: "spec/compiled/llm.md", content: "# Spec v12\n" },
      { name: "hcip_primer.md", relPath: "audio/hcip_primer.md", content: "# Primer\n" },
    ],
    relDirForItemFn: (n) => `meetings/${n}`,
    focusItemInUiFn: async () => {},
    reloadCollectionFn: async () => {},
    persistStateFn: async () => {},
    onModelHaltFn: () => {},
    onClearHaltFn: () => {},
    onBatchSummaryUpdateFn: () => {},
    isCancelled: () => false,
  });

  assert.equal(ok, true);
  assert.deepEqual(stagedNames, ["analysis_pack_01.md", "hcip_v12_context_pack.txt"]);
  assert.equal(itemDir.files.has("analysis.md"), true);
  assert.equal(LayerEpochStamper.parseLayerBHeader(itemDir.files.get("summary.md")).projectVersion, 12);
  assert.equal(LayerEpochStamper.parseLayerBHeader(itemDir.files.get("details.md")).projectVersion, 12);
});
