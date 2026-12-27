import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { fileURLToPath } from "node:url";
import { PromptCatalog } from "../../../../lib/javascript/mxy/core/prompts/PromptCatalog.js";
import { BATCH_MODE } from "../../../../lib/javascript/mxy/audio/AudioxConfig.js";
import { PromptBuilder } from "../../../../lib/javascript/mxy/audio/PromptBuilder.js";
import { RecordsJsonlSanitizer } from "../../../../lib/javascript/mxy/audio/RecordsJsonlSanitizer.js";
import { SynthesisPromptCatalog } from "../../../../lib/javascript/mxy/audio/SynthesisPromptCatalog.js";

function readModuleText(relFromTests) {
  return fs.readFileSync(fileURLToPath(new URL(relFromTests, import.meta.url)), "utf8");
}

test("test_buildThinkingAndHygieneRules_charter", () => {
  const rules = SynthesisPromptCatalog.buildThinkingAndHygieneRules(60);
  assert.ok(rules.includes("<=45 Lines"));
  assert.ok(rules.includes("Wade Holst"));
  assert.ok(rules.includes("Paige Holst"));
  assert.ok(rules.includes("zero inline backticks, and zero em-dashes"));
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(rules), false);
  assert.equal(rules.includes("\u2014"), false);

  const charter = SynthesisPromptCatalog.buildSymmetricFactCheckCharter({
    includeSpecReconciliation: true,
    projectLabel: "HCIP",
    verInt: 12,
  });
  assert.ok(charter.includes("Speaker-Blind Epistemic Charter"));
  assert.ok(charter.includes(SynthesisPromptCatalog.DISCREPANCY_CLASSES.SPEC_FLAW));
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(charter), false);
  assert.equal(charter.includes("\u2014"), false);

  const pbSrc = readModuleText("../../../../lib/javascript/mxy/audio/PromptBuilder.js");
  const catSrc = readModuleText("../../../../lib/javascript/mxy/audio/SynthesisPromptCatalog.js");
  assert.ok(pbSrc.includes("@deprecated Remove with legacy rename shims"));
  assert.ok(catSrc.includes("@deprecated Remove with legacy rename shims"));
  assert.equal(
    PromptBuilder.buildActionsSpecBullets("HCIP", 12, "meeting"),
    SynthesisPromptCatalog.buildActionsSpecBullets("HCIP", 12, "meeting")
  );
});

test("test_buildForensicSummarySpecBullets_layerA", () => {
  const analysisSpec = SynthesisPromptCatalog.buildForensicSummarySpecBullets({
    primerAttachmentName: "hcip_primer.md",
    layerAEpoch: 2,
    promptSha12: "abcdef123456",
  });
  const flatSpec = analysisSpec.replace(/\s+/g, " ");
  assert.ok(analysisSpec.includes("analysis.md"));
  assert.ok(analysisSpec.includes("hcip_primer.md"));
  assert.ok(analysisSpec.includes("layer_a_epoch: 2"));
  assert.ok(analysisSpec.includes("abcdef123456"));
  assert.ok(flatSpec.includes("Zero Future-Relevance Filtering"));
  assert.ok(analysisSpec.includes("MEM"));
  assert.ok(analysisSpec.includes("STORY"));
  assert.ok(flatSpec.includes("Exact Qualifier Binding"));
  assert.ok(analysisSpec.includes("RAW-CHECK @ MM:SS"));
  assert.ok(flatSpec.includes("One-Sentence Summary:"));
  assert.ok(flatSpec.includes("Dead-Mic Tail"));
  assert.ok(flatSpec.includes("Terminology Talk-Past & Vernacular Decoder"));
  assert.ok(analysisSpec.includes("[TIER-1-PROJECT-OPSEC]"));
  assert.ok(analysisSpec.includes("[PRIVATE-DOSSIER-ONLY]"));
  assert.ok(analysisSpec.includes("[DO-NOT-INGEST-PERSONAL-OR-THIRD-PARTY]"));
  assert.ok(analysisSpec.includes("public | trusted | private"));
  assert.ok(analysisSpec.includes(RecordsJsonlSanitizer.BLOCK_OPEN));
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(analysisSpec), false);
  assert.equal(analysisSpec.includes("\u2014"), false);
});

test("test_buildExecutiveBriefSpecBullets_modes", () => {
  const layerBBrief = SynthesisPromptCatalog.buildExecutiveBriefSpecBullets(12, {
    projectLabel: "HCIP",
    layerBEpoch: 2,
    promptSha12: "112233445566",
  });
  assert.ok(layerBBrief.includes("summary.md"));
  assert.ok(layerBBrief.includes("1,500-3,500"));
  assert.ok(/project_version:\s+12/.test(layerBBrief));
  assert.ok(layerBBrief.includes("layer_b_epoch: 1"));
  assert.ok(layerBBrief.includes("never emit layer_a_epoch in Layer-B1 summary.md"));
  assert.ok(layerBBrief.includes("ZERO [RECORDS_JSONL]"));
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(layerBBrief), false);
  assert.equal(layerBBrief.includes("\u2014"), false);

  const standaloneBrief = SynthesisPromptCatalog.buildExecutiveBriefSpecBullets(12, {
    standaloneLayerA: true,
    layerAEpoch: 1,
    promptSha12: "aabbccddeeff",
  });
  assert.ok(standaloneBrief.includes("layer_a_epoch: 1"));
  assert.ok(standaloneBrief.includes("skipping Layer B details.md"));
  assert.equal(standaloneBrief.includes("project_version"), false);
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(standaloneBrief), false);
});

test("test_buildBatchModePayload_modes", () => {
  const item = "20261129-1842-Bros";
  const mtgDetails = SynthesisPromptCatalog.buildDetailsSpecBullets("HCIP", 12, "meeting", {
    layerBEpoch: 3,
    promptSha12: "112233445566",
  });
  assert.ok(mtgDetails.includes("details.md"));
  assert.ok(mtgDetails.includes("Grounded in analysis.md"));
  assert.ok(mtgDetails.includes("project_version: 12"));
  assert.ok(mtgDetails.includes("layer_b_epoch: 3"));
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(mtgDetails), false);
  assert.equal(mtgDetails.includes("\u2014"), false);

  const turn1Only = SynthesisPromptCatalog.buildBatchModePayload({
    items: [item],
    batchMode: BATCH_MODE.SUMMARIES_ONLY,
    projectLabel: "HCIP",
    verInt: 12,
    promptSha12: "abcdef012345",
  });
  assert.ok(turn1Only.fileTemplates.includes(`[FILE:${item}/analysis.md]`));
  assert.equal(turn1Only.fileTemplates.includes(`[FILE:${item}/details.md]`), false);
  assert.equal(turn1Only.perItemInstructions.includes("\u2014"), false);

  const turn1NonProject = SynthesisPromptCatalog.buildBatchModePayload({
    items: [item],
    batchMode: BATCH_MODE.SUMMARIES_ONLY,
    noProjectBaseline: true,
    promptSha12: "abcdef012345",
  });
  assert.ok(turn1NonProject.fileTemplates.includes(`[FILE:${item}/analysis.md]`));
  assert.ok(turn1NonProject.fileTemplates.includes(`[FILE:${item}/summary.md]`));
  assert.equal(turn1NonProject.fileTemplates.includes("project_version"), false);

  const turn2FromAna = SynthesisPromptCatalog.buildBatchModePayload({
    items: [item],
    batchMode: BATCH_MODE.ACTIONS_FROM_SUMMARIES,
    projectLabel: "HCIP",
    verInt: 12,
    profileKey: "meeting",
    packAttachmentName: "analysis_pack_01.md",
    layerBEpoch: 4,
    promptSha12: "aabbccddeeff",
  });
  assert.ok(turn2FromAna.perItemInstructions.includes("FAST DETAILS-FROM-SUMMARIES MODE"));
  assert.ok(turn2FromAna.fileTemplates.includes(`[FILE:${item}/summary.md]`));
  assert.ok(turn2FromAna.fileTemplates.includes(`[FILE:${item}/details.md]`));
  assert.equal(turn2FromAna.fileTemplates.split("project_version:** 12").length - 1, 2);
  assert.ok(turn2FromAna.fileTemplates.includes("- **layer_b_epoch:** 1"));

  const legacySumPack = SynthesisPromptCatalog.buildBatchModePayload({
    items: [item],
    batchMode: BATCH_MODE.ACTIONS_FROM_SUMMARIES,
    projectLabel: "HCIP",
    verInt: 12,
    profileKey: "meeting",
    packAttachmentName: "summaries_pack_01.md",
    promptSha12: "aabbccddeeff",
  });
  assert.ok(legacySumPack.fileTemplates.includes(`[FILE:${item}/details.md]`));
  assert.equal(legacySumPack.fileTemplates.includes(`[FILE:${item}/summary.md]`), false);

  const fullFive = SynthesisPromptCatalog.buildBatchModePayload({
    items: [item],
    batchMode: BATCH_MODE.FULL_SUMMARY_AND_ACTIONS,
    projectLabel: "HCIP",
    verInt: 12,
    profileKey: "meeting",
    packAttachmentName: "transcripts_pack_01.md",
  });
  assert.ok(fullFive.fileTemplates.includes(`[FILE:${item}/analysis.md]`));
  assert.ok(fullFive.fileTemplates.includes(`[FILE:${item}/summary.md]`));
  assert.ok(fullFive.fileTemplates.includes(`[FILE:${item}/details.md]`));
  assert.ok(fullFive.perItemInstructions.includes("context.proposed.md"));

  const rollupSpec = SynthesisPromptCatalog.buildRollupSectionsBullets("HCIP", 12, true, {
    outputDetailsFilename: "details-moonshots-202611.md",
  });
  assert.ok(rollupSpec.includes("details-moonshots-202611.md"));
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(rollupSpec), false);
});

test("test_flow_promptTemplates", () => {
  PromptCatalog.resetCache();
  const catalogUrl = fileURLToPath(
    new URL("../../../../data/prompts_catalog.json", import.meta.url)
  );
  PromptCatalog.loadFromFile(catalogUrl);

  const contract = PromptCatalog.getTemplate("corpus_5file_contract", { bucket: "snippets" });
  const briefRule = PromptCatalog.getTemplate("corpus_layer_b_brief_rule", { bucket: "snippets" });
  const recPrompt = PromptCatalog.getTemplate("corpus_recording_synthesis_v28");
  const chatT1 = PromptCatalog.getTemplate("corpus_chat_summary_turn1_v11");
  const chatT2 = PromptCatalog.getTemplate("corpus_chat_details_turn2_v11");

  for (const [name, txt] of [
    ["corpus_5file_contract", contract],
    ["corpus_layer_b_brief_rule", briefRule],
    ["corpus_recording_synthesis_v28", recPrompt],
    ["corpus_chat_summary_turn1_v11", chatT1],
    ["corpus_chat_details_turn2_v11", chatT2],
  ]) {
    assert.equal(txt.includes("\x60"), false, `${name} must contain zero backticks`);
    assert.equal(txt.includes("\u2014"), false, `${name} must contain zero em-dashes`);
  }
  assert.ok(contract.includes("reader-priority order"));
  assert.ok(briefRule.includes("project_version:"));
  assert.ok(briefRule.includes("layer_b_epoch: 1"));
  assert.equal(chatT2.includes("layer_a_epoch: 1"), false);
  PromptCatalog.resetCache();
});
