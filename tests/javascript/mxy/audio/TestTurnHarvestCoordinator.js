import test from "node:test";
import assert from "node:assert/strict";
import { BATCH_MODE } from "../../../../lib/javascript/mxy/audio/AudioxConfig.js";
import { ChunkMetadataParser } from "../../../../lib/javascript/mxy/audio/ChunkMetadataParser.js";
import { LayerEpochStamper } from "../../../../lib/javascript/mxy/audio/LayerEpochStamper.js";
import { TurnHarvestCoordinator } from "../../../../lib/javascript/mxy/audio/TurnHarvestCoordinator.js";

function makeMemDir(name = "item", initial = {}) {
  const dirs = new Map();
  const files = new Map(Object.entries(initial));
  return {
    kind: "directory",
    name,
    dirs,
    files,
    async getDirectoryHandle(sub, opts = {}) {
      if (dirs.has(sub)) return dirs.get(sub);
      if (opts.create) {
        const d = makeMemDir(sub);
        dirs.set(sub, d);
        return d;
      }
      throw new Error("NotFound");
    },
    async getFileHandle(fname, opts = {}) {
      if (!files.has(fname) && !opts.create) throw new Error("NotFound");
      return {
        kind: "file",
        name: fname,
        async getFile() {
          const val = files.get(fname) || "";
          return { size: val.length, text: async () => val };
        },
        async createWritable() {
          let buf = "";
          return {
            write: async (c) => {
              buf += String(c);
            },
            close: async () => {
              files.set(fname, buf);
            },
          };
        },
      };
    },
    async removeEntry(fname) {
      files.delete(fname);
    },
    async *values() {
      for (const [k, v] of files.entries()) {
        yield { kind: "file", name: k, getFile: async () => ({ size: v.length }) };
      }
    },
  };
}

test("test_harvestLastTurn_rollup", async () => {
  assert.deepEqual(TurnHarvestCoordinator.resolveParseOptionsForMode(BATCH_MODE.SUMMARIES_ONLY), {
    requireSummary: true,
    requireActions: false,
  });
  assert.deepEqual(
    TurnHarvestCoordinator.resolveParseOptionsForMode(BATCH_MODE.ACTIONS_FROM_TRANSCRIPTS),
    {
      requireSummary: false,
      requireActions: true,
    }
  );

  const audioxDirHandle = makeMemDir("audiox");
  const harvester = new TurnHarvestCoordinator({
    coordinator: {
      resolveLockedTab: async () => ({ id: 21 }),
      domRunner: {
        sendToTab: async () => ({
          ok: true,
          rawMarkdown:
            "[FILE:actions-meetings-20261101-20261124_v11.md]\n# Cross-Collection Rollup\n\n" +
            "Delta ".repeat(55) +
            "\n[/FILE:actions-meetings-20261101-20261124_v11.md]",
        }),
      },
    },
    bridgeClient: { syncSymlinks: async () => {} },
  });

  const runState = { status: "BATCH_RUNNING", activeRollupRunning: true };
  const res = await harvester.harvestLastTurn({
    audioxDirHandle,
    projectId: "hcip",
    runState,
    persistStateFn: async () => {},
  });

  assert.equal(res.kind, "rollup");
  assert.equal(runState.status, "DONE");
  assert.ok(
    audioxDirHandle.files.get("actions-meetings-20261101-20261124_v11.md").includes("Cross-Collection")
  );
});

test("test_harvestLastTurn_fivefile", async () => {
  const itemName = "20261129-1842-Bros";
  const colHandle = makeMemDir("meetings");
  const itemDir = makeMemDir(itemName, {
    "transcript.md": "# Verbatim Master Transcript\n" + ("[" + "00:10] Line.\n").repeat(35),
  });
  colHandle.dirs.set(itemName, itemDir);

  const rawFive = [
    `[FILE:${itemName}/analysis.md]`,
    "# Forensic Analysis\n" + "AnaFact ".repeat(40),
    `[/FILE:${itemName}/analysis.md]`,
    `[FILE:${itemName}/summary.md]`,
    "# 5-Min Executive Brief\n" + "BriefFact ".repeat(30),
    `[/FILE:${itemName}/summary.md]`,
    `[FILE:${itemName}/details.md]`,
    "# HCIP v12 Contextual Dossier\n" + "DetailFact ".repeat(40),
    `[/FILE:${itemName}/details.md]`,
  ].join("\n");

  const harvester = new TurnHarvestCoordinator({
    coordinator: {
      resolveLockedTab: async () => ({ id: 25 }),
      domRunner: { sendToTab: async () => ({ ok: true, rawMarkdown: rawFive }) },
    },
    bridgeClient: { syncSymlinks: async () => {} },
  });

  const batchState = {
    status: "BATCH_RUNNING",
    batchQueueNames: [itemName],
    activePackItemNames: [itemName],
    stepMeta: {},
  };
  const batchRes = await harvester.harvestLastTurn({
    colHandle,
    projectId: "hcip",
    ver: 12,
    batchMode: BATCH_MODE.FULL_SUMMARY_AND_ACTIONS,
    collectionItemNames: [itemName],
    relDirForItemFn: (n) => `meetings/${n}`,
    runState: batchState,
    reloadCollectionFn: async () => {},
    persistStateFn: async () => {},
  });
  assert.equal(batchRes.kind, "batch");
  assert.equal(itemDir.files.has("analysis.md"), true);
  assert.equal(itemDir.files.has("summary.md"), true);
  assert.equal(itemDir.files.has("details.md"), true);
  assert.equal(LayerEpochStamper.parseLayerAHeader(itemDir.files.get("analysis.md")).layerAEpoch, 1);
  assert.equal(LayerEpochStamper.parseLayerBHeader(itemDir.files.get("summary.md")).projectVersion, 12);

  // Single-item harvest with [FILE:...] tags when batchQueueNames is empty
  itemDir.files.delete("analysis.md");
  itemDir.files.delete("summary.md");
  itemDir.files.delete("details.md");
  const singleState = {
    status: "PAUSED",
    activeStepIdx: 1,
    partTranscripts: {},
    partPartialTranscripts: {},
    batchQueueNames: [],
    activePackItemNames: [],
    stepMeta: {},
  };
  const singleRes = await harvester.harvestLastTurn({
    colHandle,
    itemName,
    projectId: "hcip",
    ver: 12,
    detectedChunks: [],
    isSynthesisStepSelected: true,
    collectionItemNames: [itemName],
    relDirForItemFn: (n) => `meetings/${n}`,
    runState: singleState,
    reloadCollectionFn: async () => {},
    persistStateFn: async () => {},
  });
  assert.equal(singleRes.kind, "single_synthesis");
  assert.equal(itemDir.files.has("analysis.md"), true);
  assert.equal(itemDir.files.has("summary.md"), true);
  assert.equal(itemDir.files.has("details.md"), true);
});

test("test_harvestLastTurn_rescale", async () => {
  const itemName = "20261124-1407-Stringam-Stephen";
  const c1 = ChunkMetadataParser.parseChunkFilename(
    "part01_of_03_00h00m00s_to_00h30m00s.m4a",
    itemName
  );
  const c2 = ChunkMetadataParser.parseChunkFilename(
    "part02_of_03_00h30m00s_to_01h00m00s.m4a",
    itemName
  );
  const itemHandle = makeMemDir(itemName);
  const logs = [];
  const driftedRaw = [
    "[" + "00:00] **Wade Holst:** Opening Stringam call.",
    "[" + "17:06] **Stephen:** Midpoint corporate check.",
    "[" + "34:12] **Wade Holst:** End of part 1.",
    "[Canary: PART_01_INTACT]",
  ].join("\n");

  const harvester = new TurnHarvestCoordinator({
    coordinator: {
      resolveLockedTab: async () => ({ id: 31 }),
      domRunner: { sendToTab: async () => ({ ok: true, rawMarkdown: driftedRaw }) },
    },
    bridgeClient: { syncSymlinks: async () => {} },
    onLog: (msg) => logs.push(msg),
  });

  const runState = {
    status: "PAUSED",
    activeStepIdx: 1,
    partTranscripts: {},
    partPartialTranscripts: {},
    stepMeta: {},
  };
  const res = await harvester.harvestLastTurn({
    colHandle: { getDirectoryHandle: async () => itemHandle },
    projectId: "hcip",
    itemName,
    ver: 11,
    batchMode: BATCH_MODE.FULL_SUMMARY_AND_ACTIONS,
    detectedChunks: [c1, c2],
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

  assert.equal(res.kind, "chunk");
  assert.ok(logs.some((l) => l.includes("Rescaled drifted timestamps in harvested PART_01")));
  assert.ok(itemHandle.files.get(c1.mdFilename).includes("[" + "15:00] **Stephen:**"));
});
