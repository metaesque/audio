import test from "node:test";
import assert from "node:assert/strict";
import { BATCH_MODE } from "../../../../lib/javascript/mxy/audio/AudioxConfig.js";
import { AudioxProjectCatalog } from "../../../../lib/javascript/mxy/audio/AudioxProjectCatalog.js";
import { LayerEpochStamper } from "../../../../lib/javascript/mxy/audio/LayerEpochStamper.js";

function makeMemTree(treeObj) {
  return {
    async getDirectoryHandle(name) {
      const child = treeObj[name];
      if (!child || typeof child !== "object") throw new Error("NotFound");
      return makeMemTree(child);
    },
    async getFileHandle(name) {
      if (typeof treeObj[name] !== "string") throw new Error("NotFound");
      return {
        async getFile() {
          const bytes = new TextEncoder().encode(treeObj[name]).byteLength;
          return { text: async () => treeObj[name], size: bytes };
        },
      };
    },
    async *values() {
      for (const [k, v] of Object.entries(treeObj)) {
        yield { name: k, kind: typeof v === "string" ? "file" : "directory" };
      }
    },
  };
}

test("test_deriveRollupDetailsFilename_defaults", () => {
  assert.equal(
    AudioxProjectCatalog.deriveRollupDetailsFilename(
      "rollup_summaries_moonshots_20261001_to_20261115.md",
      12
    ),
    "details-moonshots-20261001-20261115.md"
  );
  assert.equal(
    AudioxProjectCatalog.deriveRollupActionsFilename(
      "rollup_context_meetings_20261101_to_20261115.md",
      12
    ),
    "details-context-meetings-20261101-20261115.md"
  );
  assert.equal(
    AudioxProjectCatalog.deriveRollupActionsFilename(
      "rollup_context_summaries_multi_20260901_to_20261115.md",
      12
    ),
    "details-context-summaries-multi-20260901-20261115.md"
  );
  assert.equal(
    AudioxProjectCatalog.deriveRollupDetailsFilename(
      "rollup_summaries_moonshots_20261001_to_20261115.md",
      11,
      { versioned: true }
    ),
    "details-moonshots-20261001-20261115_v11.md"
  );
  assert.equal(
    AudioxProjectCatalog.deriveRollupActionsFilename(
      "rollup_summaries_moonshots_20261001_to_20261115.md",
      10,
      { legacyActionsPrefix: true }
    ),
    "actions-moonshots-20261001-20261115_v10.md"
  );
});

test("test_buildContextPack_digest", () => {
  assert.equal(
    AudioxProjectCatalog.formatContextPackFilename("HCIP", 12),
    "hcip_v12_context_pack.txt"
  );

  const rawFiles = [
    { name: "llm.md", relPath: "spec/compiled/llm.md", content: "# Spec — 800 VDC\r\nLine 2" },
    { name: "bom.json.txt", relPath: "finance/bom.json", content: '{"capex":1250000}\n' },
  ];
  const builtA = AudioxProjectCatalog.buildContextPack(rawFiles, {
    projectId: "hcip",
    targetVersion: 12,
  });
  const builtB = AudioxProjectCatalog.buildContextPack(rawFiles, {
    projectId: "hcip",
    targetVersion: 12,
  });

  assert.equal(builtA.packName, "hcip_v12_context_pack.txt");
  assert.equal(builtA.packSha256, builtB.packSha256);
  assert.equal(builtA.receipts.length, 2);

  const expectedSpecBody = "# Spec — 800 VDC\nLine 2\n";
  const expectedSpecBytes = new TextEncoder().encode(expectedSpecBody).byteLength;
  assert.equal(builtA.receipts[0].bytes, expectedSpecBytes);
  assert.equal(builtA.receipts[0].sha256, LayerEpochStamper.sha256Hex(expectedSpecBody));
  assert.ok(
    builtA.packFile.content.includes("FILE [1/2]: spec/compiled/llm.md"),
    `Missing FILE [1/2] banner in ${builtA.totalBytes}B`
  );
  assert.ok(
    builtA.packFile.content.includes(`sha256:${builtA.receipts[1].sha256}`),
    "Missing constituent SHA-256 receipt in manifest"
  );

  const ensured = AudioxProjectCatalog.ensureContextPack(rawFiles, {
    projectId: "hcip",
    targetVersion: 12,
  });
  assert.equal(ensured.length, 1);
  assert.equal(ensured[0].name, "hcip_v12_context_pack.txt");

  const reEnsured = AudioxProjectCatalog.ensureContextPack(ensured, {
    projectId: "hcip",
    targetVersion: 12,
  });
  assert.equal(reEnsured.length, 1);
  assert.equal(reEnsured[0].sha256, ensured[0].sha256);
  assert.deepEqual(AudioxProjectCatalog.ensureContextPack([]), []);
});

test("test_loadContextAttachments_primer", async () => {
  const dataTree = {
    "hcip_llm_v11.md": "# Spec v11\n",
    "hcip_master_v10_addendum.md": "# Stale v10 Addendum\n",
    "todo_v10.md": "- [ ] Task\n",
    audio: { "hcip_primer.md": "# HCIP Version-Free Entity Primer\n" },
  };
  const projectCfg = {
    projectId: "hcip",
    primerAttachment: "audio/hcip_primer.md",
    contextAttachments: [
      { pattern: "hcip_llm_v{VER}.md", required: true },
      { pattern: "audio/hcip_primer.md", required: false },
      { pattern: "hcip_master_v{VER}_addendum.md", required: false },
      { pattern: "todo_v{VER}.md", required: false },
    ],
  };

  const entry = {
    dataDirHandle: makeMemTree(dataTree),
    audioxDirHandle: makeMemTree(dataTree.audio),
  };
  const resFull = await AudioxProjectCatalog.loadContextAttachments(entry, projectCfg, 11);
  assert.deepEqual(resFull.resolvedPaths, [
    "hcip_llm_v11.md",
    "audio/hcip_primer.md",
    "todo_v10.md",
  ]);
  assert.equal(resFull.primerAttachmentName, "hcip_primer.md");
  assert.equal(resFull.files.length, 1);
  assert.equal(resFull.files[0].name, "hcip_v11_context_pack.txt");
  assert.equal(resFull.rawFiles.length, 3);
  assert.equal(resFull.receipts.length, 3);

  const resUnpacked = await AudioxProjectCatalog.loadContextAttachments(
    entry,
    projectCfg,
    11,
    { pack: false }
  );
  assert.equal(resUnpacked.files.length, 3);
  assert.equal(resUnpacked.packFile.name, "hcip_v11_context_pack.txt");

  const resPrimerOnly = await AudioxProjectCatalog.loadContextAttachments(
    { dataDirHandle: null, audioxDirHandle: makeMemTree(dataTree.audio) },
    projectCfg,
    11,
    { batchMode: BATCH_MODE.SUMMARIES_ONLY }
  );
  assert.deepEqual(resPrimerOnly.resolvedPaths, ["audio/hcip_primer.md"]);
  assert.equal(resPrimerOnly.files.length, 1);
  assert.equal(resPrimerOnly.files[0].name, "hcip_v11_context_pack.txt");
  assert.equal(resPrimerOnly.primerAttachmentName, "hcip_primer.md");
  assert.ok(resPrimerOnly.files[0].content.includes("# Mode    : primer_only"));

  dataTree["hcip_master_v11_addendum.md"] = "# Active v11 Addendum\n";
  const resWithAdd = await AudioxProjectCatalog.loadContextAttachments(
    { dataDirHandle: makeMemTree(dataTree), audioxDirHandle: makeMemTree(dataTree.audio) },
    projectCfg,
    11
  );
  assert.ok(resWithAdd.resolvedPaths.includes("hcip_master_v11_addendum.md"));
  assert.equal(resWithAdd.files.length, 1);
  assert.equal(resWithAdd.receipts.length, 4);
});

test("test_detectProjectVersion_manifests", async () => {
  const dataHandle = makeMemTree({
    "project.json": JSON.stringify({
      schema_version: "1.0",
      version: "12.0",
      major_version: 12,
    }),
    spec: { deliverables: { "litepaper.md": "# v12 Litepaper\n" } },
  });
  const detected = await AudioxProjectCatalog.detectProjectVersion(dataHandle, "hcip_", 11);
  assert.equal(detected, 12);
});

test("test_loadContextAttachments_bridge", async () => {
  const tree = {
    "project.json": JSON.stringify({ schema_version: "1.0", major_version: 12 }),
    spec: { deliverables: { "litepaper.md": "# Living v12 Litepaper\n" } },
    finance: { "bom.json": '{"model_version":"12.0"}\n' },
    releases: { _legacy: { v11: { "hcip_llm_v11.md": "# Historical v11 LLM Digest\n" } } },
    audio: {
      "hcip_primer.md": "# Primer\n",
      "audiox_project.json": JSON.stringify({
        schemaVersion: 3,
        projectId: "hcip",
        defaultTargetVersion: 12,
        primerAttachment: "audio/hcip_primer.md",
        contextAttachments: [
          {
            id: "project_spec",
            candidates: ["spec/compiled/llm.md", "spec/deliverables/litepaper.md", "hcip_llm_v{VER}.md"],
            required: true,
          },
          {
            id: "bom",
            candidates: ["finance/bom.json", "hcip_bom_v{VER}.json"],
            required: false,
          },
        ],
      }),
      meetings: {},
    },
  };

  const entry = {
    projectId: "hcip",
    dataDirHandle: makeMemTree(tree),
    audioxDirHandle: makeMemTree(tree.audio),
  };
  const desc = await AudioxProjectCatalog.loadProjectDescriptor(entry);
  assert.equal(desc.detectedVersion, 12);

  const resV12 = await AudioxProjectCatalog.loadContextAttachments(entry, desc.config, 12);
  assert.deepEqual(resV12.missingRequired, []);
  assert.deepEqual(resV12.resolvedPaths, [
    "spec/deliverables/litepaper.md",
    "audio/hcip_primer.md",
    "finance/bom.json",
  ]);
  assert.equal(resV12.files.length, 1);
  assert.equal(resV12.files[0].name, "hcip_v12_context_pack.txt");
  assert.equal(resV12.rawFiles[2].name, "bom.json.txt");

  const resV11 = await AudioxProjectCatalog.loadContextAttachments(entry, desc.config, 11);
  assert.deepEqual(resV11.resolvedPaths, [
    "releases/_legacy/v11/hcip_llm_v11.md",
    "audio/hcip_primer.md",
    "finance/bom.json",
  ]);
  assert.equal(resV11.files[0].name, "hcip_v11_context_pack.txt");

  const bridgeRes = await AudioxProjectCatalog.loadContextAttachments(
    { projectId: "hcip", dataDirHandle: null, audioxDirHandle: makeMemTree(tree.audio) },
    desc.config,
    12,
    {
      bridgeBaseUrl: "http://127.0.0.1:8765",
      fetchFn: async () => ({
        ok: true,
        json: async () => ({
          ok: true,
          files: [{ name: "llm.md", content: "# Bridge Spec\n" }],
          resolvedPaths: ["spec/compiled/llm.md"],
          missingRequired: [],
        }),
      }),
    }
  );
  assert.equal(bridgeRes.source, "bridge");
  assert.equal(bridgeRes.files.length, 1);
  assert.equal(bridgeRes.files[0].name, "hcip_v12_context_pack.txt");
  assert.deepEqual(bridgeRes.resolvedPaths, ["spec/compiled/llm.md", "audio/hcip_primer.md"]);
});
