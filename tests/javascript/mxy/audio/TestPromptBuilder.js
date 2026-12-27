import test from "node:test";
import assert from "node:assert/strict";
import { AudioxConfig, BATCH_MODE } from "../../../../lib/javascript/mxy/audio/AudioxConfig.js";
import { ChunkMetadataParser } from "../../../../lib/javascript/mxy/audio/ChunkMetadataParser.js";
import { PromptBuilder } from "../../../../lib/javascript/mxy/audio/PromptBuilder.js";
import { SynthesisPromptCatalog } from "../../../../lib/javascript/mxy/audio/SynthesisPromptCatalog.js";

test("test_resolvePromptGearPrefix_chunks", () => {
  assert.equal(PromptBuilder.resolvePromptGearPrefix("Carbon High"), "[HIGH]\n\n");
  assert.equal(PromptBuilder.resolvePromptGearPrefix("Carbon Medium"), "[MED]\n\n");
  assert.equal(PromptBuilder.resolvePromptGearPrefix("Carbon Low"), "");

  const chunk = ChunkMetadataParser.parseChunkFilename(
    "part01_of_02_00h00m00s_to_00h30m00s.m4a",
    "20261129-1842-Bros"
  );
  const chunkPrompt1 = PromptBuilder.buildChunkTranscriptionPrompt(chunk, "", {
    primarySpeakers: "Wade Holst, Todd Holst",
    targetModel: "Carbon Medium",
  });
  assert.ok(chunkPrompt1.startsWith("[MED]"));
  assert.equal(chunkPrompt1.includes("Foreground-Speaker Isolation"), false);
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(chunkPrompt1), false);

  const contChunkPrompt = PromptBuilder.buildMidChunkContinuationPrompt(
    chunk,
    "14:20",
    "[" + "14:20] **Wade Holst:** Previous line.",
    "Carbon Medium"
  );
  assert.ok(contChunkPrompt.includes("14:20"));
  assert.equal(contChunkPrompt.includes("Foreground-Speaker Isolation"), false);
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(contChunkPrompt), false);
});

test("test_isRestaurantSuppressActive_hints", () => {
  const part1 = ChunkMetadataParser.parseChunkFilename(
    "part01_of_04_00h00m00s_to_00h20m00s.m4a",
    "20261210-1200-JoeyToAer"
  );
  const part3 = ChunkMetadataParser.parseChunkFilename(
    "part03_of_04_00h40m00s_to_01h00m00s.m4a",
    "20261210-1200-JoeyToAer"
  );
  const part4 = ChunkMetadataParser.parseChunkFilename(
    "part04_of_04_01h00m00s_to_01h10m00s.m4a",
    "20261210-1200-JoeyToAer"
  );

  const ctxMd = [
    "# JOEY Eau Claire Lunch + AER Walk",
    "- **Acoustic Profile:** restaurant_suppress (lunch table)",
    "- **Profile Switch:** 54:30:pocket_enhance (walk to AER)",
  ].join("\n");

  const p1Prompt = PromptBuilder.buildChunkTranscriptionPrompt(part1, "", {
    primarySpeakers: "Wade Holst, Mark Speaker",
    itemContext: ctxMd,
    targetModel: "Carbon Medium",
  });
  assert.ok(p1Prompt.includes("Foreground-Speaker Isolation"));
  assert.ok(p1Prompt.includes("ignore background table chatter"));
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(p1Prompt), false);

  const p3Prompt = PromptBuilder.buildChunkTranscriptionPrompt(part3, "", {
    primarySpeakers: "Wade Holst, Mark Speaker",
    itemContext: ctxMd,
    targetModel: "Carbon Medium",
  });
  assert.ok(p3Prompt.includes("Foreground-Speaker Isolation"));
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(p3Prompt), false);

  const p4Prompt = PromptBuilder.buildChunkTranscriptionPrompt(part4, "", {
    primarySpeakers: "Wade Holst, Mark Speaker",
    itemContext: ctxMd,
    targetModel: "Carbon Medium",
  });
  assert.equal(p4Prompt.includes("Foreground-Speaker Isolation"), false);
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(p4Prompt), false);

  const metaChunk = {
    ...part3,
    acoustic_profile: "restaurant_suppress",
    acoustic_profiles: ["restaurant_suppress", "pocket_enhance"],
  };
  assert.equal(PromptBuilder.isRestaurantSuppressActive(metaChunk), true);
  const contPrompt = PromptBuilder.buildMidChunkContinuationPrompt(
    metaChunk,
    "48:10",
    "[" + "48:10] **Mark Speaker:** Prior sentence.",
    "Carbon Medium"
  );
  assert.ok(contPrompt.includes("Foreground-Speaker Isolation"));
  assert.ok(contPrompt.includes("ignore background table chatter"));
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(contPrompt), false);

  const pocketOnly = {
    ...part4,
    acoustic_profile: "pocket_enhance",
    acoustic_profiles: ["pocket_enhance"],
  };
  assert.equal(PromptBuilder.isRestaurantSuppressActive(pocketOnly), false);
  assert.equal(
    PromptBuilder.isRestaurantSuppressActive(part1, {
      switchProfiles: ["00:00:restaurant_suppress,20:00:pocket_enhance"],
    }),
    true
  );
  assert.equal(
    PromptBuilder.isRestaurantSuppressActive(part4, {
      switchProfiles: ["00:00:restaurant_suppress,20:00:pocket_enhance"],
    }),
    false
  );
});

test("test_buildFinalSynthesisPrompt_fivefile", () => {
  const item = "20261129-1842-Bros";
  const prompt = PromptBuilder.buildFinalSynthesisPrompt(item, {
    targetModel: "Carbon High",
    targetVersion: 12,
    projectLabel: "HCIP",
    profile: "meeting",
    contextAttachmentNames: ["hcip_v12_context_pack.txt"],
    padSlot: { slotIndex: 1, headKey: "H01", eofKey: "E01" },
    layerAEpoch: 1,
    layerBEpoch: 1,
    promptSha12: "abcdef012345",
  });

  const anaIdx = prompt.indexOf(`[FILE:${item}/analysis.md]`);
  const sumIdx = prompt.indexOf(`[FILE:${item}/summary.md]`);
  const detIdx = prompt.indexOf(`[FILE:${item}/details.md]`);
  assert.ok(anaIdx > 0 && sumIdx > anaIdx && detIdx > sumIdx);
  assert.ok(prompt.includes("- **layer_a_epoch:** 1"));
  assert.ok(prompt.includes("- **project_version:** 12"));
  assert.ok(prompt.includes("- **layer_b_epoch:** 1"));
  assert.ok(prompt.includes("[Turn1Pad: <H01>-<E01>]"));
  assert.ok(prompt.includes("ZERO [RECORDS_JSONL]"));
  assert.ok(prompt.includes("consolidated context pack (**hcip_v12_context_pack.txt**)"));
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(prompt), false);
  assert.equal(prompt.includes("\u2014"), false);

  const standalone = PromptBuilder.buildFinalSynthesisPrompt(item, {
    targetModel: "Carbon High",
    attachProjectContext: false,
    promptSha12: "112233445566",
  });
  assert.ok(standalone.includes(`[FILE:${item}/analysis.md]`));
  assert.ok(standalone.includes(`[FILE:${item}/summary.md]`));
  assert.equal(standalone.includes(`[FILE:${item}/details.md]`), false);
  assert.equal(standalone.includes(PromptBuilder.MISSING_CONTEXT_STOP_TOKEN), false);
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(standalone), false);

  const missingStop = PromptBuilder.buildFinalSynthesisPrompt(item, {
    targetModel: "Carbon High",
    targetVersion: 12,
    contextAttachmentNames: [],
  });
  assert.ok(missingStop.includes(PromptBuilder.MISSING_CONTEXT_STOP_TOKEN));
});

test("test_buildBatchSynthesisPrompt_modes", () => {
  const items = ["20261111-vid1-ep1", "20261113-vid2-ep2"];
  const fullPrompt = PromptBuilder.buildBatchSynthesisPrompt(items, "transcripts_pack_01.md", {
    batchMode: BATCH_MODE.FULL_SUMMARY_AND_ACTIONS,
    profile: "external_digest",
    targetModel: "Carbon High",
    targetVersion: 12,
    projectLabel: "HCIP",
    contextAttachmentNames: ["hcip_v12_context_pack.txt"],
    padSlot: { slotIndex: 2, headKey: "H02", eofKey: "E02" },
    packEofSentinel: "ABCD1234",
    contextAlreadyInChat: true,
  });

  const anaIdx = fullPrompt.indexOf(`[FILE:${items[0]}/analysis.md]`);
  const sumIdx = fullPrompt.indexOf(`[FILE:${items[0]}/summary.md]`);
  const detIdx = fullPrompt.indexOf(`[FILE:${items[0]}/details.md]`);
  assert.ok(anaIdx > 0 && sumIdx > anaIdx && detIdx > sumIdx);
  assert.ok(fullPrompt.includes("[Turn1Pad: <H02>-<E02>]"));
  assert.ok(fullPrompt.includes("[PackEof: <TOKEN>]"));
  assert.ok(fullPrompt.includes("- **project_version:** 12"));
  assert.ok(fullPrompt.includes("consolidated context pack (**hcip_v12_context_pack.txt**)"));
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(fullPrompt), false);
  assert.equal(fullPrompt.includes("\u2014"), false);

  const sumOnlyStandalone = PromptBuilder.buildBatchSynthesisPrompt(items, "transcripts_pack_01.md", {
    batchMode: BATCH_MODE.SUMMARIES_ONLY,
    profile: "meeting",
    targetModel: "Carbon High",
    targetVersion: 12,
    contextAttachmentNames: ["hcip_primer.md"],
  });
  assert.ok(sumOnlyStandalone.includes("hcip_primer.md"));
  assert.ok(sumOnlyStandalone.includes(`[FILE:${items[0]}/analysis.md]`));
  assert.equal(sumOnlyStandalone.includes(PromptBuilder.MISSING_CONTEXT_STOP_TOKEN), false);
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(sumOnlyStandalone), false);

  const sumOnlyPackedPad = PromptBuilder.buildBatchSynthesisPrompt(items, "transcripts_pack_01.md", {
    batchMode: BATCH_MODE.SUMMARIES_ONLY,
    profile: "meeting",
    targetModel: "Carbon High",
    targetVersion: 12,
    contextAttachmentNames: ["hcip_v12_context_pack.txt"],
    padSlot: { slotIndex: 1, headKey: "H01", eofKey: "E01" },
  });
  assert.ok(sumOnlyPackedPad.includes("[Turn1Pad: <H01>-<E01>]"));
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(sumOnlyPackedPad), false);

  const detFromAnaPrompt = PromptBuilder.buildBatchSynthesisPrompt(items, "analysis_pack_01.md", {
    batchMode: BATCH_MODE.ACTIONS_FROM_SUMMARIES,
    profile: "meeting",
    targetModel: "Carbon High",
    targetVersion: 12,
    projectLabel: "HCIP",
    contextAttachmentNames: ["hcip_v12_context_pack.txt"],
    padSlot: { slotIndex: 1, headKey: "H01", eofKey: "E01" },
    packEofSentinel: "FFEE1122",
  });
  assert.ok(detFromAnaPrompt.includes("FAST DETAILS-FROM-SUMMARIES MODE"));
  assert.ok(detFromAnaPrompt.includes("[Turn1Pad: <H01>-<E01>]"));
  assert.ok(detFromAnaPrompt.includes("[PackEof: <TOKEN>]"));
  assert.ok(detFromAnaPrompt.includes(`[FILE:${items[0]}/summary.md]`));
  assert.ok(detFromAnaPrompt.includes(`[FILE:${items[0]}/details.md]`));
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(detFromAnaPrompt), false);
});

test("test_buildRollupSynthesisPrompt_cont", () => {
  const rollupPrompt = PromptBuilder.buildRollupSynthesisPrompt(
    "rollup_summaries_moonshots_20261101_to_20261130.md",
    "details-moonshots-202611.md",
    {
      targetModel: "Carbon High",
      targetVersion: 12,
      projectLabel: "HCIP",
      contextAttachmentNames: ["hcip_v12_context_pack.txt"],
    }
  );
  assert.ok(rollupPrompt.includes("details-moonshots-202611.md"));
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(rollupPrompt), false);

  const contPrompt = PromptBuilder.buildSynthesisContinuationPrompt(
    "20261129-1842-Bros",
    1,
    "# Forensic Analysis\nPartial body line 1\nPartial body line 2",
    {
      targetModel: "Carbon High",
      targetVersion: 12,
      projectLabel: "HCIP",
      resumeBundleFilename: "synthesis_resume_bundle.md",
    }
  );
  assert.ok(contPrompt.includes("PART 2"));
  assert.ok(contPrompt.includes("synthesis_resume_bundle.md"));
  assert.ok(contPrompt.includes(AudioxConfig.MARKERS.CANARY_SYNTHESIS_INTACT));
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(contPrompt), false);
  assert.equal(contPrompt.includes("\u2014"), false);
});
