import test from "node:test";
import assert from "node:assert/strict";
import { AudioxConfig } from "../../../../lib/javascript/mxy/audio/AudioxConfig.js";
import { BatchCaptureParser } from "../../../../lib/javascript/mxy/audio/BatchCaptureParser.js";
import { LayerEpochStamper } from "../../../../lib/javascript/mxy/audio/LayerEpochStamper.js";
import { SynthesisPromptCatalog } from "../../../../lib/javascript/mxy/audio/SynthesisPromptCatalog.js";

test("test_armTurn1OneTimePad_verify", () => {
  const spec = { name: "hcip_v12_context_pack.txt", content: "# HCIP Spec\nBody\n" };
  const { armedFile, slots } = BatchCaptureParser.armTurn1OneTimePad(spec, 6);
  assert.equal(slots.length, 6);
  assert.ok(armedFile.content.startsWith("<!-- AUDIOX_T1_HEAD_PAD:"));
  assert.ok(armedFile.content.trimEnd().endsWith("-->"));

  const turn1Reply = "Output\n[Turn1Pad: " + slots[0].headVal + "-" + slots[0].eofVal + "]";
  assert.equal(BatchCaptureParser.verifyTurn1PadEcho(turn1Reply, slots[0]).verified, true);
  assert.equal(BatchCaptureParser.verifyTurn1PadEcho(turn1Reply, slots[1]).compacted, true);

  const explicitCompact = "[HARD_STOP: " + AudioxConfig.MARKERS.CANARY_TURN1_COMPACTED + "]";
  assert.equal(BatchCaptureParser.verifyTurn1PadEcho(explicitCompact, slots[1]).compacted, true);
});

test("test_buildTranscriptPack_analysis", () => {
  const anaPack = BatchCaptureParser.buildTranscriptPack(
    [
      {
        itemName: "20261129-1842-Bros",
        contextText: "Walkthrough of SE 30 yard.",
        analysisText: "# Forensic Analysis\n- **layer_a_epoch:** 1\n\nBody.",
      },
    ],
    1,
    { isAnalysisPack: true }
  );
  assert.equal(anaPack.attachmentName, "analysis_pack_01.md");
  assert.ok(anaPack.content.includes("# MULTI-ANALYSIS BATCH PACK"));
  assert.ok(anaPack.content.includes("HAS_CONTEXT_MD: YES"));
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(anaPack.content), false);
  assert.equal(
    BatchCaptureParser.verifyPackEofEcho(
      `Done\n[PackEof: ${anaPack.packEofSentinel}]`,
      anaPack.packEofSentinel
    ).verified,
    true
  );
});

test("test_parseMultiFileOutput_fivefile", () => {
  const dir1 = "20261129-1842-Bros";
  const B5 = AudioxConfig.MARKERS.B5_FENCE;
  const promptText = "Synthesize 5-file analysis.md, summary.md, and details.md for v12";
  const expectedSha12 = LayerEpochStamper.computePromptSha12(promptText);

  assert.equal(BatchCaptureParser.classifyArtifactLeaf("analysis.md", 12), "analysis");
  assert.equal(BatchCaptureParser.classifyArtifactLeaf("summary.md", 12), "summary");
  assert.equal(BatchCaptureParser.classifyArtifactLeaf("details.md", 12), "details");
  assert.equal(BatchCaptureParser.classifyArtifactLeaf("details-meetings.md", 12), "details");

  const rawOut = [
    B5 + "text",
    `[FILE:${dir1}/analysis.md]`,
    "# Forensic Fact & Quantitative Digest - Bros",
    "- **One-Sentence Summary:** Unversioned Layer-A analysis.",
    "",
    "AnalysisFact ".repeat(30),
    `[/FILE:${dir1}/analysis.md]`,
    `[FILE:${dir1}/summary.md]`,
    "# HCIP Executive Brief - Bros",
    "- **One-Sentence Summary:** Fast <= 5-min brief.",
    "",
    "BriefFact ".repeat(25),
    `[/FILE:${dir1}/summary.md]`,
    `[FILE:${dir1}/details.md]`,
    "# HCIP Contextual Intelligence, Q&A & Action Dossier - Bros",
    "",
    "DetailsFact ".repeat(30),
    `[/FILE:${dir1}/details.md]`,
    "[Canary: BATCH_SYNTHESIS_INTACT]",
    B5,
  ].join("\n");

  const parsed = BatchCaptureParser.parseMultiFileOutput(rawOut, [dir1], 12, {
    layerAEpoch: 2,
    layerBEpoch: 3,
    promptText,
  });
  assert.equal(parsed.completedItems.length, 1);
  const item = parsed.completedItems[0];
  assert.equal(item.analysisFilename, "analysis.md");
  assert.equal(item.summaryFilename, "summary.md");
  assert.equal(item.detailsFilename, "details.md");

  const hdrA = LayerEpochStamper.parseLayerAHeader(item.analysisMd);
  assert.equal(hdrA.layerAEpoch, 2);
  assert.equal(hdrA.promptSha12, expectedSha12);

  const hdrSum = LayerEpochStamper.parseLayerBHeader(item.summaryMd);
  assert.equal(hdrSum.projectVersion, 12);
  assert.equal(hdrSum.layerBEpoch, 3);
  assert.equal(hdrSum.promptSha12, expectedSha12);

  const hdrB = LayerEpochStamper.parseLayerBHeader(item.detailsMd);
  assert.equal(hdrB.projectVersion, 12);
  assert.equal(hdrB.layerBEpoch, 3);
  assert.equal(hdrB.promptSha12, expectedSha12);

  // Standalone non-project Turn-1 item (analysis.md + zero-JSONL summary.md, no details.md)
  const standaloneRaw = [
    B5 + "text",
    `[FILE:${dir1}/analysis.md]`,
    "# Personal Analysis\n" + "AnalysisFact ".repeat(30),
    `[/FILE:${dir1}/analysis.md]`,
    `[FILE:${dir1}/summary.md]`,
    "# Personal Brief\n" + "BriefFact ".repeat(25),
    `[/FILE:${dir1}/summary.md]`,
    "[Canary: BATCH_SYNTHESIS_INTACT]",
    B5,
  ].join("\n");
  const standaloneParsed = BatchCaptureParser.parseMultiFileOutput(standaloneRaw, [dir1], 12, {
    requireDetails: false,
    layerAEpoch: 2,
    promptText,
  });
  assert.equal(standaloneParsed.completedItems.length, 1);
  const stItem = standaloneParsed.completedItems[0];
  assert.equal(LayerEpochStamper.parseLayerAHeader(stItem.analysisMd).layerAEpoch, 2);
  assert.equal(LayerEpochStamper.parseLayerAHeader(stItem.summaryMd).layerAEpoch, 2);
});

test("test_parseMultiFileOutput_legacy", () => {
  const dir1 = "20261111-ILQwMvCA2_o-jensen_s_spy_probe";
  const dir2 = "20261113-1426-SimsonMaxwell";
  const B5 = AudioxConfig.MARKERS.B5_FENCE;
  const B3 = "\x60\x60\x60";
  const curSym = String.fromCharCode(36);
  const tick = String.fromCharCode(96);

  const v28MultiOut = [
    B5 + "text",
    "[FILE:" + dir1 + "/summary.md]",
    "# Forensic Digest 1\n\n" + "FactOne ".repeat(40),
    "[FILE:meetings/" + dir2 + "/summary.md]",
    "# Forensic Digest 2\n\n" + "FactTwo ".repeat(40),
    "[/FILE:" + dir2 + "/summary.md]",
    "[FILE:" + dir2 + "/details_v11.md]",
    "# HCIP Contextual Intelligence, Q&A & Action Dossier (v11)\n\n" + "DetailTwo ".repeat(35),
    "[QA_INDEX]",
    B3 + "json",
    "[",
    "  {",
    '    "topic_id": "chp.altitude-derate",',
    '    "question": "Does ' + tick + "Simson-Maxwell" + tick + ' quote include HST?",',
    '    "self_contained_answer": "Wade ' +
      "Martin " +
      "Holst verified CA" +
      curSym +
      "609,000 Ontario HST is stripped and BOM 6.4A is " +
      curSym +
      '215,000.",',
    '    "sources": ["20261113-1426-SimsonMaxwell @ 12:10"],',
    '    "spec_targets": ["infra"],',
    '    "capture_status": "NEEDS_SPEC_CAPTURE",',
    "  }",
    "]",
    B3,
    "[/QA_INDEX]",
    "[/FILE:" + dir2 + "/details_v11.md]",
    "[FILE:" + dir2 + "/context.proposed.md]",
    "- Confirm whether paper sheet at 04:15 was Quote SO259387.",
    "[/FILE:" + dir2 + "/context.proposed.md]",
    "[FILE:" + dir2 + "/context.md]",
    "Illegal attempt to overwrite sacred human context.md",
    "[/FILE:" + dir2 + "/context.md]",
    "[Canary: BATCH_SYNTHESIS_INTACT]",
    B5,
  ].join("\n");

  const parsed = BatchCaptureParser.parseMultiFileOutput(v28MultiOut, [dir1, dir2], 11, {
    requireSummary: true,
    requireDetails: false,
  });
  assert.equal(parsed.completedItems.length, 2);
  assert.equal(parsed.hasUnclosedBlock, true);
  assert.deepEqual(parsed.rejectedPaths, [dir2 + "/context.md"]);

  const item2 = parsed.completedItems[1];
  assert.equal(item2.layerBStem, "details");
  assert.ok(item2.proposedContextMd.includes("Quote SO259387"));
  assert.equal(item2.detailsMd.includes(tick), false);
  assert.equal(item2.detailsMd.includes(curSym), false);
  assert.ok(item2.detailsMd.includes("609,000 CAD"));
  assert.ok(item2.detailsMd.includes("215,000 USD"));
  assert.ok(item2.detailsMd.includes("Wade Holst verified"));
});

test("test_parseRollupFileOutput_stamp", () => {
  const B5 = AudioxConfig.MARKERS.B5_FENCE;
  const rawRollup = [
    B5 + "text",
    "[FILE:details-moonshots-20261101-20261130.md]",
    "# Cross-Collection Rollup Synthesis",
    "",
    "RollupDelta ".repeat(30),
    "[/FILE:details-moonshots-20261101-20261130.md]",
    B5,
  ].join("\n");

  const stamped = BatchCaptureParser.parseRollupFileOutput(
    rawRollup,
    "details-moonshots-20261101-20261130.md",
    { projectVersion: 12, layerBEpoch: 2, promptSha12: "aabbcc112233" }
  );
  const hdr = LayerEpochStamper.parseLayerBHeader(stamped);
  assert.equal(hdr.projectVersion, 12);
  assert.equal(hdr.layerBEpoch, 2);
  assert.equal(hdr.promptSha12, "aabbcc112233");
});
