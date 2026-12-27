import test from "node:test";
import assert from "node:assert/strict";
import { AudioxConfig } from "../../../../lib/javascript/mxy/audio/AudioxConfig.js";
import { LayerEpochStamper } from "../../../../lib/javascript/mxy/audio/LayerEpochStamper.js";
import { SynthesisOutputParser } from "../../../../lib/javascript/mxy/audio/SynthesisOutputParser.js";

test("test_classifyArtifactLeaf_brief", () => {
  assert.equal(SynthesisOutputParser.classifyArtifactLeaf("analysis.md", 12), "analysis");
  assert.equal(SynthesisOutputParser.classifyArtifactLeaf("summary.md", 12), "summary");
  assert.equal(SynthesisOutputParser.classifyArtifactLeaf("details.md", 12), "details");
  assert.equal(SynthesisOutputParser.classifyArtifactLeaf("details_v12.md", 12), "details");
  assert.equal(SynthesisOutputParser.classifyArtifactLeaf("actions_v12.md", 12), "actions");
  assert.equal(
    SynthesisOutputParser.classifyArtifactLeaf("context.proposed.md", 12),
    "context_proposed"
  );
  assert.equal(SynthesisOutputParser.classifyArtifactLeaf("context.md", 12), null);

  const cur = String.fromCharCode(36);
  const tick = String.fromCharCode(96);
  const dirtyBrief = [
    "# HCIP Executive Human Brief",
    "- **One-Sentence Summary:** Wade " +
      "Martin " +
      "Holst locked CA" +
      cur +
      "609,000 CHP quote on " +
      tick +
      "800 VDC" +
      tick +
      " bus.",
    "[RECORDS_JSONL]",
    '{"kind":"FACT","topic":"chp_and_fuel","fact":"Should be stripped"}',
    "[/RECORDS_JSONL]",
    '{"kind":"MEM","slug":"stray_raw_jsonl_line"}',
    "[QA_INDEX]",
    '[{"topic_id":"chp.quote"}]',
    "[/QA_INDEX]",
    "[CHAT_GEMS_INDEX]",
    '[{"gem_id":"g1"}]',
    "[/CHAT_GEMS_INDEX]",
    "Next step: issue formal PO.",
  ].join("\n");

  const clean = SynthesisOutputParser.sanitizeZeroJsonlBrief(dirtyBrief);
  assert.equal(clean.includes("[RECORDS_JSONL]"), false);
  assert.equal(clean.includes("[QA_INDEX]"), false);
  assert.equal(clean.includes("[CHAT_GEMS_INDEX]"), false);
  assert.equal(clean.includes("stray_raw_jsonl_line"), false);
  assert.equal(clean.includes(tick), false);
  assert.ok(clean.includes("Wade Holst locked"));
  assert.ok(clean.includes("Next step: issue formal PO."));
});

test("test_parseMultiFileOutput_stamping", () => {
  const dir = "20261129-1842-Bros";
  const B5 = AudioxConfig.MARKERS.B5_FENCE;
  const promptText = "5-file synthesis for Bros v12";
  const sha12 = LayerEpochStamper.computePromptSha12(promptText);

  const rawOut = [
    B5 + "text",
    `[FILE:${dir}/analysis.md]`,
    "# Forensic Fact & Quantitative Digest - Bros",
    "- **One-Sentence Summary:** Timeless forensic ledger.",
    "AnalysisFact ".repeat(30),
    "[RECORDS_JSONL]",
    '{"kind":"MEM","scope":"user","category":"architecture","slug":"five_file_dag","summary":"5-file corpus DAG.","details":"Separates analysis and brief.","privacy_tier":"public","recorded_at":"2026-11-29","source_ref":"Bros @ 02:10"}',
    "[/RECORDS_JSONL]",
    `[/FILE:${dir}/analysis.md]`,
    `[FILE:${dir}/summary.md]`,
    "# HCIP Executive Human Brief - Bros",
    "- **One-Sentence Summary:** 5-min human brief.",
    "BriefImpact ".repeat(25),
    "[RECORDS_JSONL]",
    '{"kind":"FACT","topic":"chp_and_fuel","fact":"Accidental block in brief"}',
    "[/RECORDS_JSONL]",
    `[/FILE:${dir}/summary.md]`,
    `[FILE:${dir}/details.md]`,
    "# HCIP v12 Contextual Dossier - Bros",
    "DetailsFact ".repeat(30),
    "[CHAT_GEMS_INDEX]",
    '[{"gem_id":"g1","title":"Shield","summary":"Roadside only.","sources":["Bros @ 11:20"],"spec_targets":["infra"],"disposition":"NEEDS_SPEC_CAPTURE",}]',
    "[/CHAT_GEMS_INDEX]",
    `[/FILE:${dir}/details.md]`,
    "[Canary: BATCH_SYNTHESIS_INTACT]",
    B5,
  ].join("\n");

  const parsed = SynthesisOutputParser.parseMultiFileOutput(rawOut, [dir], 12, {
    requireAnalysis: true,
    requireBriefSummary: true,
    requireDetails: true,
    layerAEpoch: 2,
    layerBEpoch: 3,
    promptText,
  });
  assert.equal(parsed.completedItems.length, 1);
  const item = parsed.completedItems[0];

  const hdrA = LayerEpochStamper.parseLayerAHeader(item.analysisMd);
  assert.equal(hdrA.layerAEpoch, 2);
  assert.equal(hdrA.promptSha12, sha12);
  assert.ok(item.analysisMd.includes("[RECORDS_JSONL]"));

  const hdrSumB = LayerEpochStamper.parseLayerBHeader(item.summaryMd);
  assert.equal(hdrSumB.projectVersion, 12);
  assert.equal(hdrSumB.layerBEpoch, 3);
  assert.equal(hdrSumB.promptSha12, sha12);
  assert.equal(item.summaryMd.includes("[RECORDS_JSONL]"), false);

  const hdrDetB = LayerEpochStamper.parseLayerBHeader(item.detailsMd);
  assert.equal(hdrDetB.projectVersion, 12);
  assert.equal(hdrDetB.layerBEpoch, 3);
  assert.ok(item.detailsMd.includes("[CHAT_GEMS_INDEX]"));
});

test("test_splitSynthesisIntoSections_tags", () => {
  const ana = "# Forensic Analysis\n" + "Ana ".repeat(60);
  const sum = "# 5-Min Brief\n" + "Brief ".repeat(40);
  const det = "# HCIP v12 Details\n" + "Detail ".repeat(60);
  const raw = [
    "[FILE:20261129-1842-Bros/analysis.md]",
    ana,
    "[/FILE:20261129-1842-Bros/analysis.md]",
    "[FILE:20261129-1842-Bros/summary.md]",
    sum,
    "[/FILE:20261129-1842-Bros/summary.md]",
    "[FILE:20261129-1842-Bros/details.md]",
    det,
    "[/FILE:20261129-1842-Bros/details.md]",
  ].join("\n");

  const split = SynthesisOutputParser.splitSynthesisIntoSections(raw, 12);
  assert.equal(split.hasAnalysis, true);
  assert.equal(split.hasSummary, true);
  assert.equal(split.hasDetails, true);
  assert.equal(split.hasBothSections, true);
  assert.ok(split.analysis.startsWith("# Forensic Analysis"));
  assert.ok(split.summary.startsWith("# 5-Min Brief"));
  assert.ok(split.details.startsWith("# HCIP v12 Details"));
});
