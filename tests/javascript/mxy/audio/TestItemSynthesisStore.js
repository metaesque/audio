import test from "node:test";
import assert from "node:assert/strict";
import { ItemSynthesisStore } from "../../../../lib/javascript/mxy/audio/ItemSynthesisStore.js";
import { LayerEpochStamper } from "../../../../lib/javascript/mxy/audio/LayerEpochStamper.js";

function makeMemHandle(name, initialEntries = []) {
  const files = new Map(initialEntries);
  const dirs = new Map();
  return {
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
}

function makeItemEnv(name, entries = []) {
  const itemHandle = makeMemHandle(name, entries);
  const colHandle = makeMemHandle("meetings");
  colHandle.dirs.set(name, itemHandle);
  return { colHandle, itemHandle, files: itemHandle.files, dirs: itemHandle.dirs };
}

test("test_stripJsonlAndIndexBlocks_clean", () => {
  const dirtyBrief = [
    "# 5-Minute Executive Brief",
    "- **One-Sentence Summary:** Wade " + "Martin " + "Holst verified `800 VDC` bus.",
    "[RECORDS_JSONL]",
    '{"kind":"FACT","topic":"switchgear_800v_and_grid"}',
    "[/RECORDS_JSONL]",
    "[QA_INDEX]",
    '[{"topic_id":"bus"}]',
    "[/QA_INDEX]",
    "Next steps confirmed.",
  ].join("\n");

  const clean = ItemSynthesisStore.stripJsonlAndIndexBlocks(dirtyBrief);
  assert.equal(clean.includes("[RECORDS_JSONL]"), false);
  assert.equal(clean.includes("[QA_INDEX]"), false);
  assert.equal(clean.includes("\x60"), false);
  assert.ok(clean.includes("Wade Holst verified 800 VDC bus."));
  assert.ok(clean.includes("Next steps confirmed."));
});

test("test_writeAnalysisOnly_fallback", async () => {
  const itemName = "20261129-1842-Bros";
  const { colHandle, files } = makeItemEnv(itemName, [
    ["transcript.md", "# Verbatim Master Transcript\n" + ("[" + "00:10] Line.\n").repeat(35)],
  ]);
  const rawAnalysis =
    "# Forensic Ledger\n- **One-Sentence Summary:** Bros.\n" +
    "Fact ".repeat(50) +
    "\n[RECORDS_JSONL]\n{\"kind\":\"MEM\"}\n[/RECORDS_JSONL]";

  const res = await ItemSynthesisStore.writeAnalysisOnly(colHandle, itemName, rawAnalysis, {
    layerAEpoch: 2,
    promptSha12: "abcdef123456",
    proposedContextMd: "- Check 04:12 drawing.",
  });
  assert.equal(res.analysisFilename, "analysis.md");
  assert.equal(files.has("analysis.md"), true);
  assert.equal(files.has("summary.md"), false);
  assert.equal(files.has("context.proposed.md"), true);

  const readAna = await ItemSynthesisStore.readItemAnalysis(colHandle, itemName);
  assert.equal(LayerEpochStamper.parseLayerAHeader(readAna).layerAEpoch, 2);
  const fallbackSum = await ItemSynthesisStore.readItemSummary(colHandle, itemName);
  assert.equal(fallbackSum, readAna);
});

test("test_writeFiveFileSynthesis_promote", async () => {
  const itemName = "20261130-0900-MNP";
  const legacyLayerA =
    "# Legacy Layer-A Summary\n- **layer_a_epoch:** 1\n- **prompt_sha12:** 111122223333\n\n" +
    "LegacyFact ".repeat(30) +
    "\n[RECORDS_JSONL]\n{\"kind\":\"FACT\"}\n[/RECORDS_JSONL]";
  const oldDetails = LayerEpochStamper.stampLayerBMarkdown("# Old v11 Dossier\n" + "Old ".repeat(40), {
    projectVersion: 11,
    layerBEpoch: 1,
    promptSha12: "111122223333",
  });
  const { colHandle, files, dirs } = makeItemEnv(itemName, [
    ["context.md", "Human context: MNP tax structure call."],
    ["summary.md", legacyLayerA],
    ["details.md", oldDetails],
    ["transcript.md", "# Verbatim Master Transcript\n" + ("[" + "00:15] Line.\n").repeat(35)],
  ]);

  const briefV12 = "# 5-Min Executive Brief\n- **One-Sentence Summary:** MNP v12 brief.\n" + "Brief ".repeat(35);
  const detV12 = "# HCIP v12 Contextual Dossier\n\n" + "Detail ".repeat(45);

  const res = await ItemSynthesisStore.writeFiveFileSynthesis(
    colHandle,
    itemName,
    12,
    {
      summaryMd: briefV12,
      layerBMd: detV12,
      transcriptMd: files.get("transcript.md"),
    },
    { layerBEpoch: 1, promptSha12: "444455556666" }
  );

  assert.equal(res.promotedLegacy.promoted, true);
  assert.equal(files.has("analysis.md"), true);
  assert.ok(files.get("analysis.md").includes("LegacyFact"));
  assert.equal(files.get("summary.md").includes("[RECORDS_JSONL]"), false);
  assert.equal(LayerEpochStamper.parseLayerBHeader(files.get("summary.md")).projectVersion, 12);
  assert.equal(LayerEpochStamper.parseLayerBHeader(files.get("details.md")).projectVersion, 12);
  assert.ok(dirs.get("_legacy_archive").files.has("details_v11_epoch1_111122223333.md"));

  // Verify reader-priority order: context.md -> summary.md -> details.md -> analysis.md -> transcript.md
  const conv = files.get("conversation.md");
  const idxCtx = conv.indexOf("MNP tax structure call.");
  const idxSum = conv.indexOf("MNP v12 brief.");
  const idxDet = conv.indexOf("# HCIP v12 Contextual Dossier");
  const idxAna = conv.indexOf("# Legacy Layer-A Summary");
  const idxTrn = conv.indexOf("# Verbatim Master Transcript");
  assert.ok(idxCtx >= 0 && idxCtx < idxSum);
  assert.ok(idxSum < idxDet);
  assert.ok(idxDet < idxAna);
  assert.ok(idxAna < idxTrn);

  // Subsequent v13 upgrade rotates paired v12 summary.md + details.md while preserving analysis.md
  await ItemSynthesisStore.writeFiveFileSynthesis(
    colHandle,
    itemName,
    13,
    {
      summaryMd: "# 5-Min Brief v13\n" + "Brief13 ".repeat(30),
      layerBMd: "# HCIP v13 Dossier\n" + "Detail13 ".repeat(40),
      transcriptMd: files.get("transcript.md"),
    },
    { layerBEpoch: 1, promptSha12: "777788889999" }
  );
  const arch = dirs.get("_legacy_archive").files;
  assert.equal(arch.has("details_v12_epoch1_444455556666.md"), true);
  assert.equal(arch.has("summary_v12_epoch1_444455556666.md"), true);
  assert.ok(files.get("analysis.md").includes("LegacyFact"));
});
