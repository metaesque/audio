import test from "node:test";
import assert from "node:assert/strict";
import {
  AudioxConfig,
  BATCH_MODE,
  RUN_STATUS,
} from "../../../../lib/javascript/mxy/audio/AudioxConfig.js";

test("test_flow_configDefaults", () => {
  assert.equal(AudioxConfig.VERSION, "2.10.0");
  assert.equal(AudioxConfig.SCHEMA_VERSION, 17);
  assert.equal(AudioxConfig.STORAGE.STATE_KEY_PREFIX, "audioxRunState_");
  assert.equal(AudioxConfig.FILES.CONTEXT_MD, "context.md");
  assert.equal(AudioxConfig.FILES.CONTEXT_PROPOSED_MD, "context.proposed.md");
  assert.equal(AudioxConfig.FILES.ANALYSIS_MD, "analysis.md");
  assert.equal(AudioxConfig.FILES.SUMMARY_MD, "summary.md");
  assert.equal(AudioxConfig.FILES.DETAILS_MD, "details.md");
  assert.equal(AudioxConfig.FILES.LEGACY_ARCHIVE_DIR, "_legacy_archive");
  assert.equal(AudioxConfig.FILES.LAYER_B_STEM, "details");
  assert.equal(AudioxConfig.DEFAULTS.DEFAULT_LAYER_A_EPOCH, 1);
  assert.equal(AudioxConfig.DEFAULTS.DEFAULT_LAYER_B_EPOCH, 1);

  assert.equal(AudioxConfig.BATCH.BRIEF_SUMMARY_CHAR_TARGET_MIN, 1500);
  assert.equal(AudioxConfig.BATCH.BRIEF_SUMMARY_CHAR_TARGET_MAX, 3500);
  assert.equal(AudioxConfig.BATCH.ANALYSIS_CHAR_TARGET_MIN, 12000);
  assert.equal(AudioxConfig.BATCH.ANALYSIS_CHAR_TARGET_MAX, 20000);
  assert.equal(AudioxConfig.BATCH.DETAILS_CHAR_TARGET_MIN, 12000);
  assert.equal(AudioxConfig.BATCH.DETAILS_CHAR_TARGET_MAX, 20000);

  assert.equal(AudioxConfig.formatDetailsFilename(11), "details_v11.md");
  assert.equal(AudioxConfig.formatVersionedFilename("actions", 11), "actions_v11.md");
  assert.equal(AudioxConfig.MARKERS.ANALYSIS_SPLIT, "<!-- === AUDIOX_ANALYSIS_SPLIT === -->");
  assert.equal(AudioxConfig.MARKERS.DETAILS_SPLIT, "<!-- === AUDIOX_DETAILS_SPLIT === -->");
  assert.equal(AudioxConfig.MARKERS.ACTIONS_SPLIT, "<!-- === AUDIOX_ACTIONS_SPLIT === -->");
  assert.equal(AudioxConfig.MARKERS.ITEM_CONTEXT_HEADING.includes("\x60"), false);

  assert.ok(AudioxConfig.FILES.TRANSCRIPT_PACK_REGEX.test("analysis_pack_01.md"));
  assert.ok(AudioxConfig.FILES.VERSIONED_ARTIFACT_REGEX.test("details_v11.md"));
  assert.ok(AudioxConfig.FILES.VERSIONED_ARTIFACT_REGEX.test("actions_v10.md"));
  assert.ok(AudioxConfig.FILES.ROLLUP_DETAILS_REGEX.test("details-moonshots-202611.md"));
  assert.ok(AudioxConfig.FILES.ROLLUP_ACTIONS_REGEX.test("details-custom-window.md"));
  assert.ok(AudioxConfig.FILES.ROLLUP_ACTIONS_REGEX.test("details-custom-window_v11.md"));
  assert.ok(AudioxConfig.FILES.ROLLUP_ACTIONS_REGEX.test("actions-custom-window_v11.md"));

  assert.equal(AudioxConfig.DEFAULTS.CHUNK_MODEL, "Carbon Medium");
  assert.equal(AudioxConfig.PROFILES.meeting.chunkModel, "Carbon Medium");
  assert.equal(AudioxConfig.PROFILES.external_digest.chunkModel, "Carbon Low");
  assert.equal(AudioxConfig.CHUNKING.MAX_SINGLE_ITEM_CHAT_TOKENS, 550000);

  const normCfg = AudioxConfig.normalizeProjectConfig({
    projectId: "hcip",
    primerAttachment: "audio/hcip_primer.md",
    contextAttachments: [{ pattern: "hcip_llm_v{VER}.md", required: true }],
  });
  assert.equal(normCfg.primerAttachment, "audio/hcip_primer.md");
  assert.equal(normCfg.contextAttachments.length, 1);

  assert.equal(AudioxConfig.resolveMaxItemsForBatchMode(7, BATCH_MODE.SUMMARIES_ONLY), 4);
  assert.equal(AudioxConfig.resolveMaxItemsForBatchMode(7, BATCH_MODE.ACTIONS_FROM_TRANSCRIPTS), 4);
  assert.equal(AudioxConfig.resolveMaxItemsForBatchMode(7, BATCH_MODE.ACTIONS_FROM_SUMMARIES), 7);
  assert.equal(RUN_STATUS.QUOTA_PAUSED, "QUOTA_PAUSED");
  assert.ok(Object.isFrozen(BATCH_MODE));
});

test("test_normalizeProjectConfig_candidates", () => {
  const cfg = AudioxConfig.normalizeProjectConfig({
    projectId: "hcip",
    defaultTargetVersion: 12,
    versionSources: ["project.json", "hcip_manifest.json"],
    contextAttachments: [
      {
        id: "project_spec",
        candidates: ["spec/compiled/llm.md", "spec/deliverables/litepaper.md"],
        required: true,
      },
      {
        id: "addendum",
        candidates: ["spec/compiled/master_addendum.md", "hcip_master_v{VER}_addendum.md"],
        sameVersionOnly: true,
      },
    ],
  });
  assert.equal(cfg.defaultTargetVersion, 12);
  assert.deepEqual(cfg.versionSources, ["project.json", "hcip_manifest.json"]);
  assert.equal(cfg.contextAttachments[0].pattern, "spec/compiled/llm.md");
  assert.deepEqual(cfg.contextAttachments[0].candidates, [
    "spec/compiled/llm.md",
    "spec/deliverables/litepaper.md",
  ]);
  assert.equal(cfg.contextAttachments[1].sameVersionOnly, true);
});
