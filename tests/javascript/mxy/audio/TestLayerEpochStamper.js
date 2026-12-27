import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import { AudioxConfig } from "../../../../lib/javascript/mxy/audio/AudioxConfig.js";
import { LayerEpochStamper } from "../../../../lib/javascript/mxy/audio/LayerEpochStamper.js";

function makeMemDir(name = "item", initialFiles = {}) {
  const dirs = new Map();
  const files = new Map(Object.entries(initialFiles));
  return {
    kind: "directory",
    name,
    dirs,
    files,
    async getDirectoryHandle(childName, opts = {}) {
      if (dirs.has(childName)) return dirs.get(childName);
      if (opts.create) {
        const sub = makeMemDir(childName);
        dirs.set(childName, sub);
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
  };
}

test("test_sha256Hex_digest", () => {
  for (const sample of ["", "abc", "Wade Holst — HCIP v12.0\n".repeat(45)]) {
    const expected = crypto.createHash("sha256").update(sample, "utf8").digest("hex");
    assert.equal(LayerEpochStamper.sha256Hex(sample), expected);
  }
  const lfSha = LayerEpochStamper.computePromptSha12("Line 1\nLine 2\n");
  const crlfSha = LayerEpochStamper.computePromptSha12("Line 1\r\nLine 2");
  assert.equal(lfSha, crlfSha);
  assert.equal(lfSha.length, 12);
});

test("test_stampLayerAMarkdown_idempotent", () => {
  const rawSum = "# Forensic Summary — Bros\n\n## 1. Digest\nBody text.";
  const stampedA = LayerEpochStamper.stampLayerAMarkdown(rawSum, {
    layerAEpoch: 2,
    promptSha12: "abcdef012345",
  });
  const parsedA = LayerEpochStamper.parseLayerAHeader(stampedA);
  assert.equal(parsedA.layerAEpoch, 2);
  assert.equal(parsedA.promptSha12, "abcdef012345");
  assert.equal(stampedA.split("layer_a_epoch").length - 1, 1);

  const restampedA = LayerEpochStamper.stampLayerAMarkdown(stampedA, {
    layerAEpoch: 3,
    promptSha12: "112233445566",
  });
  assert.equal(LayerEpochStamper.parseLayerAHeader(restampedA).layerAEpoch, 3);
  assert.equal(restampedA.split("layer_a_epoch").length - 1, 1);

  const rawDet = "# HCIP Contextual Dossier\n\n## 1. Q&A\nAnswer.";
  const stampedB = LayerEpochStamper.stampLayerBMarkdown(rawDet, {
    projectVersion: 12,
    layerBEpoch: 2,
    promptSha12: "deadbeefcafe",
  });
  const parsedB = LayerEpochStamper.parseLayerBHeader(stampedB);
  assert.equal(parsedB.projectVersion, 12);
  assert.equal(parsedB.layerBEpoch, 2);
  assert.equal(parsedB.promptSha12, "deadbeefcafe");
  assert.equal(stampedB.split("project_version").length - 1, 1);
});

test("test_promoteLegacySummaryToAnalysis", async () => {
  const legSum =
    "# Forensic Digest\n- **layer_a_epoch:** 1\n- **prompt_sha12:** abcdef012345\n\n" +
    "[RECORDS_JSONL]\n{\"kind\":\"FACT\"}\n[/RECORDS_JSONL]";
  assert.equal(LayerEpochStamper.isLegacyLayerASummary(legSum), true);
  assert.equal(
    LayerEpochStamper.isLegacyLayerASummary(
      "# 5-Min Brief\n- **project_version:** 12\n- **layer_b_epoch:** 1\n\nZero JSONL brief."
    ),
    false
  );

  // Without explicit promoteLegacy: true, rotateSupersededDetails preserves summary.md in-place.
  const preWriteDir = makeMemDir("20261129-1842-PostWrite", { "summary.md": legSum });
  const absentDet = await LayerEpochStamper.rotateSupersededDetails(preWriteDir, 12, 1);
  assert.equal(absentDet.rotated, false);
  assert.equal(preWriteDir.files.has("summary.md"), true);
  assert.equal(preWriteDir.files.has("analysis.md"), false);

  const optInDet = await LayerEpochStamper.rotateSupersededDetails(preWriteDir, 12, 1, {
    promoteLegacy: true,
  });
  assert.equal(optInDet.promotedLegacy.promoted, true);
  assert.equal(preWriteDir.files.has("analysis.md"), true);
  assert.equal(preWriteDir.files.has("summary.md"), false);

  const itemDir = makeMemDir("20261129-1842-Bros", { "summary.md": legSum });
  const prom = await LayerEpochStamper.promoteLegacySummaryToAnalysis(itemDir);
  assert.equal(prom.promoted, true);
  assert.equal(itemDir.files.has("analysis.md"), true);
  assert.equal(itemDir.files.has("summary.md"), false);

  const noop = await LayerEpochStamper.promoteLegacySummaryToAnalysis(itemDir);
  assert.equal(noop.promoted, false);
  assert.equal(noop.reason, "analysis_present");

  const sameEp = await LayerEpochStamper.rotateSupersededAnalysis(itemDir, 1);
  assert.equal(sameEp.rotated, false);

  const rotAna = await LayerEpochStamper.rotateSupersededAnalysis(itemDir, 2);
  assert.equal(rotAna.rotated, true);
  assert.equal(rotAna.archiveFilename, "analysis_epoch1_abcdef012345.md");
  assert.equal(itemDir.files.has("analysis.md"), false);
  assert.equal(
    itemDir.dirs.get("_legacy_archive").files.has("analysis_epoch1_abcdef012345.md"),
    true
  );
});

test("test_rotateSupersededDetails_paired", async () => {
  const oldAnalysis = "# Analysis\n- **layer_a_epoch:** 1\n\n[RECORDS_JSONL]\n{}\n[/RECORDS_JSONL]";
  const oldSummary = LayerEpochStamper.stampLayerBMarkdown(
    "# Executive Brief v11\n\n" + "Brief ".repeat(30),
    { projectVersion: 11, layerBEpoch: 1, promptSha12: "aabbccddeeff" }
  );
  const oldDetails = LayerEpochStamper.stampLayerBMarkdown(
    "# Old v11 Dossier\n\n" + "Detail ".repeat(40),
    { projectVersion: 11, layerBEpoch: 1, promptSha12: "aabbccddeeff" }
  );
  const itemDir = makeMemDir("20261129-1842-Bros", {
    "analysis.md": oldAnalysis,
    "summary.md": oldSummary,
    "details.md": oldDetails,
  });

  const sameRes = await LayerEpochStamper.rotateSupersededDetails(itemDir, 11, 1);
  assert.equal(sameRes.rotated, false);
  assert.equal(itemDir.files.has("details.md"), true);
  assert.equal(itemDir.files.has("summary.md"), true);

  const rot1 = await LayerEpochStamper.rotateSupersededDetails(itemDir, 12, 1);
  assert.equal(rot1.rotated, true);
  assert.equal(rot1.archiveFilename, "details_v11_epoch1_aabbccddeeff.md");
  assert.equal(rot1.archivedSummaryFilename, "summary_v11_epoch1_aabbccddeeff.md");
  assert.equal(itemDir.files.has("details.md"), false);
  assert.equal(itemDir.files.has("summary.md"), false);
  assert.equal(itemDir.files.has("analysis.md"), true);
  const archDir = itemDir.dirs.get("_legacy_archive");
  assert.ok(archDir.files.has("details_v11_epoch1_aabbccddeeff.md"));
  assert.ok(archDir.files.has("summary_v11_epoch1_aabbccddeeff.md"));

  // Already-updated v12 summary.md is NOT archived when rotating stale v11 details.md
  const freshV12Brief = LayerEpochStamper.stampLayerBMarkdown("# Fresh v12 Brief\nBody", {
    projectVersion: 12,
    layerBEpoch: 1,
    promptSha12: "999988887777",
  });
  itemDir.files.set("summary.md", freshV12Brief);
  itemDir.files.set("details.md", oldDetails);
  const rot2 = await LayerEpochStamper.rotateSupersededDetails(itemDir, 12, 1);
  assert.equal(rot2.rotated, true);
  assert.equal(rot2.archiveFilename, "details_v11_epoch1_aabbccddeeff_1.md");
  assert.equal(rot2.archivedSummaryFilename, null);
  assert.equal(itemDir.files.get("summary.md"), freshV12Brief);
});

test("test_hydrateItemDiskState_resume", async () => {
  const anaMd = "# Forensic Analysis\n- **layer_a_epoch:** 1\n\n" + "A".repeat(260);
  const briefMd = LayerEpochStamper.stampLayerBMarkdown("# 5-Min Brief\n\n" + "B".repeat(160), {
    projectVersion: 12,
    layerBEpoch: 1,
    promptSha12: "123456abcdef",
  });
  const detMd = LayerEpochStamper.stampLayerBMarkdown("# Details\n\n" + "D".repeat(220), {
    projectVersion: 12,
    layerBEpoch: 1,
    promptSha12: "123456abcdef",
  });
  const itemDir = makeMemDir("20261129-1842-Bros", {
    "analysis.md": anaMd,
    "summary.md": briefMd,
    "details.md": detMd,
    "transcript.md": "T".repeat(450),
  });
  const runState = { partTranscripts: {}, partPartialTranscripts: {}, stepMeta: {} };
  await LayerEpochStamper.hydrateItemDiskState(
    {},
    { itemName: "20261129-1842-Bros", itemHandle: itemDir, chunks: [], hasTranscript: true },
    12,
    runState,
    async () => "T".repeat(450)
  );
  assert.equal(runState.analysisMarkdown, anaMd);
  assert.equal(runState.execSummaryMarkdown, briefMd);
  assert.ok(runState.synthesisMarkdown.includes(AudioxConfig.MARKERS.DETAILS_SPLIT));
  assert.equal(runState.stepMeta["SYNTHESIS"].status, "DONE v12");

  const opts = LayerEpochStamper.computeResumeOptions([], { hasSourceAudio: true }, runState, 12);
  assert.equal(opts.options[0].label, "Step 3: Synthesize summary.md + details.md");
});
