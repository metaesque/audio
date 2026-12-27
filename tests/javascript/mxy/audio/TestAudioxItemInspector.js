import test from "node:test";
import assert from "node:assert/strict";
import { AudioxConfig, BATCH_MODE, ITEM_STATUS } from "../../../../lib/javascript/mxy/audio/AudioxConfig.js";
import {
  AudioxItemInspector,
  BATCH_SCOPE,
} from "../../../../lib/javascript/mxy/audio/AudioxItemInspector.js";
import { ChunkMetadataParser } from "../../../../lib/javascript/mxy/audio/ChunkMetadataParser.js";
import { LayerEpochStamper } from "../../../../lib/javascript/mxy/audio/LayerEpochStamper.js";

function makeMemHandle(name, initialEntries = []) {
  const files = new Map(initialEntries);
  const dirs = new Map();
  const handle = {
    kind: "directory",
    name,
    files,
    dirs,
    async getDirectoryHandle(subName, opts = {}) {
      if (dirs.has(subName)) return dirs.get(subName);
      if (opts.create) {
        const sub = makeMemHandle(subName);
        dirs.set(subName, sub);
        return sub;
      }
      throw new Error("NotFound");
    },
    async getFileHandle(fname, opts = {}) {
      if (!files.has(fname) && !opts.create) throw new Error("NotFound");
      return {
        kind: "file",
        name: fname,
        async getFile() {
          const txt = files.get(fname) || "";
          return { size: txt.length, text: async () => txt };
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
      dirs.delete(fname);
    },
    async *values() {
      for (const [k, d] of dirs.entries()) {
        yield { kind: "directory", name: k, getDirectoryHandle: async () => d };
      }
      for (const [k, v] of files.entries()) {
        yield { kind: "file", name: k, getFile: async () => ({ size: v.length }) };
      }
    },
  };
  return handle;
}

function makeMemItemDir(name, initialEntries = []) {
  const itemHandle = makeMemHandle(name, initialEntries);
  const colHandle = makeMemHandle("meetings");
  colHandle.dirs.set(name, itemHandle);
  return { files: itemHandle.files, dirs: itemHandle.dirs, itemHandle, colHandle };
}

test("test_flow_splitFallbacks", () => {
  const sum = "# Forensic Summary\n\n" + "SummaryFact ".repeat(25);
  const det = "# HCIP Details\n\n" + "DetailFact ".repeat(25);

  const byDetailsMarker = ChunkMetadataParser.splitSynthesisIntoSections(
    `${sum}\n\n${AudioxConfig.MARKERS.DETAILS_SPLIT}\n\n${det}`
  );
  assert.equal(byDetailsMarker.hasBothSections, true);
  assert.ok(byDetailsMarker.details.startsWith("# HCIP Details"));

  const byFileTags = ChunkMetadataParser.splitSynthesisIntoSections(
    `[FILE:20261129-1842-Bros/summary.md]\n${sum}\n[/FILE:20261129-1842-Bros/summary.md]\n\n[FILE:20261129-1842-Bros/details.md]\n${det}\n[/FILE:20261129-1842-Bros/details.md]`
  );
  assert.equal(byFileTags.hasBothSections, true);
  assert.ok(byFileTags.summary.startsWith("# Forensic Summary"));
  assert.ok(byFileTags.details.startsWith("# HCIP Details"));

  assert.equal(ChunkMetadataParser.isProtectedFilename("details.md"), true);
  assert.equal(ChunkMetadataParser.isProtectedFilename("context.proposed.md"), true);
  assert.equal(ChunkMetadataParser.isProtectedFilename("details-moonshots-202611.md"), true);
});

test("test_writeSummaryOnly_proposed", async () => {
  const { files, colHandle } = makeMemItemDir("20261115-1000-SummaryOnlyProp", [
    ["transcript.md", "# Verbatim Master Transcript\n" + ("[" + "00:10] Line.\n").repeat(35)],
  ]);
  const sumMd =
    "# Forensic Fact & Quantitative Digest\n- **One-Sentence Summary:** Test.\n" + "S".repeat(220);
  const res = await AudioxItemInspector.writeSummaryOnly(
    colHandle,
    "20261115-1000-SummaryOnlyProp",
    sumMd,
    {
      proposedContextMd: "- Verify which blueprint tab was open at 04:12.",
      layerAEpoch: 2,
      promptSha12: "a1b2c3d4e5f6",
    }
  );
  assert.equal(res.proposedContextFilename, "context.proposed.md");
  assert.equal(files.has("summary.md"), true);
  assert.equal(files.has("context.proposed.md"), true);
  assert.equal(files.has("context.md"), false);

  const hdr = LayerEpochStamper.parseLayerAHeader(files.get("summary.md"));
  assert.equal(hdr.layerAEpoch, 2);
  assert.equal(hdr.promptSha12, "a1b2c3d4e5f6");
});

test("test_classifyItemFiles_fivefile", async () => {
  const rawWithProposedOnly = AudioxItemInspector.classifyItemFiles(
    "20261102-1911-MarkEvanSpeaker",
    { "original.m4a": 24231102, "context.proposed.md": 320 },
    12
  );
  assert.equal(rawWithProposedOnly.hasContext, false);
  assert.equal(rawWithProposedOnly.hasProposedContext, true);
  assert.equal(rawWithProposedOnly.status, ITEM_STATUS.RAW_AUDIO);

  const analysisOnlyTurn1 = AudioxItemInspector.classifyItemFiles(
    "20261128-1400-Turn1Only",
    { "transcript.md": 110000, "analysis.md": 16200 },
    12
  );
  assert.equal(analysisOnlyTurn1.hasAnalysis, true);
  assert.equal(analysisOnlyTurn1.hasLayerA, true);
  assert.equal(analysisOnlyTurn1.hasSummary, false);
  assert.equal(analysisOnlyTurn1.status, ITEM_STATUS.PENDING_SYNTHESIS);

  const fiveFileCurrentV12 = AudioxItemInspector.classifyItemFiles(
    "20261130-1100-FiveFile",
    { "transcript.md": 120000, "analysis.md": 15800, "summary.md": 2200, "details.md": 15500 },
    12,
    {
      detailsMarkdown:
        "# HCIP Details\n- **project_version:** 12\n- **layer_b_epoch:** 1\n- **prompt_sha12:** aabbccddeeff\n",
    }
  );
  assert.equal(fiveFileCurrentV12.status, ITEM_STATUS.CURRENT);
  assert.equal(fiveFileCurrentV12.hasAnalysis, true);

  const staleUnversionedV11 = AudioxItemInspector.classifyItemFiles(
    "20261129-1842-Bros",
    { "transcript.md": 120000, "summary.md": 14000, "details.md": 15000 },
    12,
    {
      detailsMarkdown:
        "# HCIP Details\n- **project_version:** 11\n- **layer_b_epoch:** 1\n- **prompt_sha12:** 112233445566\n",
    }
  );
  assert.equal(staleUnversionedV11.highestDetailsVersion, 11);
  assert.equal(staleUnversionedV11.status, ITEM_STATUS.STALE);

  const sumOnlyQueue = AudioxItemInspector.filterBatchQueue(
    [rawWithProposedOnly, analysisOnlyTurn1, staleUnversionedV11, fiveFileCurrentV12],
    { batchMode: BATCH_MODE.SUMMARIES_ONLY }
  );
  assert.equal(sumOnlyQueue.length, 0);

  const fastDetailsQueue = AudioxItemInspector.filterBatchQueue(
    [rawWithProposedOnly, analysisOnlyTurn1, staleUnversionedV11, fiveFileCurrentV12],
    { batchMode: BATCH_MODE.ACTIONS_FROM_SUMMARIES, scopeMode: BATCH_SCOPE.ALL_OLDEST_FIRST }
  );
  assert.deepEqual(
    fastDetailsQueue.map((i) => i.itemName),
    ["20261128-1400-Turn1Only", "20261129-1842-Bros"]
  );
});

test("test_writeVersionedSynthesis_rotate", async () => {
  const itemName = "20261129-1842-Bros";
  const { files, dirs, colHandle } = makeMemItemDir(itemName, [
    ["transcript.md", "# Verbatim Master Transcript\n" + ("[" + "00:10] Line.\n").repeat(35)],
    ["actions_v10.md", "# Legacy Actions v10\n" + "A".repeat(200)],
  ]);

  const sumMd =
    "# Forensic Fact & Quantitative Digest\n- **One-Sentence Summary:** Bros walkthrough.\n" +
    "S".repeat(240);
  const detV11 = [
    "# HCIP Contextual Intelligence, Q&A & Action Dossier — Bros",
    "## 1. Self-Contained Answers",
    "Answer v11 ".repeat(25),
    "[QA_INDEX]",
    '[{"topic_id": "site.xfmr-shield", "question": "Why roadside only?", "self_contained_answer": "Snow blows through.", "sources": ["20261129-1842-Bros @ 11:20"], "spec_targets": ["infra"], "capture_status": "NEEDS_SPEC_CAPTURE",}]',
    "[/QA_INDEX]",
    "[CONTEXT_PROPOSED]",
    "- Confirm whether screen at 08:15 showed NW corner of SE 30.",
    "[/CONTEXT_PROPOSED]",
  ].join("\n");

  const writtenV11 = await AudioxItemInspector.writeVersionedSynthesis(
    colHandle,
    itemName,
    11,
    sumMd,
    detV11,
    files.get("transcript.md"),
    null,
    { promptSha12: "111122223333" }
  );
  assert.equal(writtenV11.detailsFilename, "details.md");
  assert.equal(writtenV11.conversationFilename, "conversation.md");
  assert.equal(files.has("details.md"), true);
  assert.equal(files.has("conversation.md"), true);
  assert.equal(files.has("context.proposed.md"), true);
  assert.equal(files.has("context.md"), false);

  const inspAsV12 = await AudioxItemInspector.inspectItemDir(colHandle, itemName, 12);
  assert.equal(inspAsV12.status, ITEM_STATUS.STALE);
  assert.equal(inspAsV12.highestDetailsVersion, 11);

  const detV12 = "# HCIP Contextual Intelligence — Bros v12\n\n" + "Answer v12 ".repeat(25);
  const writtenV12 = await AudioxItemInspector.writeVersionedSynthesis(
    colHandle,
    itemName,
    12,
    "",
    detV12,
    files.get("transcript.md"),
    null,
    { promptSha12: "444455556666" }
  );
  assert.equal(writtenV12.detailsFilename, "details.md");
  assert.ok(dirs.has("_legacy_archive"), "Expected superseded details.md rotated into _legacy_archive");
  const archFiles = Array.from(dirs.get("_legacy_archive").files.keys());
  assert.equal(archFiles.includes("details_v11_epoch1_111122223333.md"), true);

  const inspNowV12 = await AudioxItemInspector.inspectItemDir(colHandle, itemName, 12);
  assert.equal(inspNowV12.status, ITEM_STATUS.CURRENT);
  assert.equal(inspNowV12.cleanEligibility.eligible, true);

  const ctxRes = await AudioxItemInspector.writeItemContext(
    colHandle,
    itemName,
    "Screen at 08:15 was 3d.html NW corner of SE 30."
  );
  assert.ok(ctxRes.updatedConversationFilenames.includes("conversation.md"));
  assert.ok(ctxRes.updatedConversationFilenames.includes("conversation_v10.md"));
  assert.ok(files.get("conversation.md").includes("3d.html NW corner of SE 30."));

  const fused = await AudioxItemInspector.readFusedSummaryPayload(colHandle, itemName);
  assert.ok(fused.fusedMd.includes("3d.html NW corner of SE 30."));
  assert.equal(
    await AudioxItemInspector.readItemAnalysis(colHandle, itemName),
    files.get("summary.md").trim()
  );

  const lbLatest = await AudioxItemInspector.readItemLayerB(colHandle, itemName);
  assert.equal(lbLatest.filename, "details.md");
  assert.equal(lbLatest.version, 12);

  const lb10 = await AudioxItemInspector.readItemLayerB(colHandle, itemName, 10);
  assert.equal(lb10.filename, "actions_v10.md");
});
