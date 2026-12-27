/**
 * Provides zero-backtick v2.8 synthesis charters, 3 lossless-signal compression laws,
 * 7-section Layer A forensic summary specs, 8-section Layer B details_vN specs,
 * context.proposed.md rules, and QA_INDEX schemas for audiox (v2.8.0).
 */

import { PromptCatalog } from "../core/prompts/PromptCatalog.js";
import { AudioxConfig, BATCH_MODE } from "./AudioxConfig.js";
import { RecordsJsonlSanitizer } from "./RecordsJsonlSanitizer.js";

/** Catalog of v2.8 synthesis, lossless compression, primer, privacy, and QA_INDEX contracts. */
export class SynthesisPromptCatalog {
  static MAX_SYNTHESIS_THINKING_LINES = 45;

  static DISCREPANCY_CLASSES = Object.freeze({
    SPEC_FLAW: "(A) HCIP Spec / Model Flaw Requiring [D###] Update",
    FOUNDER_SLIP: "(B) Founder Live Misstatement Requiring Counterparty Clarification",
    COUNTERPARTY_BIAS: "(C) Counterparty Misunderstanding / Incentive Bias",
  });

  static FACT_CHECK_VERDICTS = Object.freeze({
    VERIFIED: "VERIFIED",
    INACCURATE_OR_SLIP: "INACCURATE / SLIP",
    PRACTITIONER_GROUND_TRUTH: "PRACTITIONER GROUND TRUTH",
    VERIFY_EXTERNALLY: "VERIFY EXTERNALLY",
  });

  static PRIVACY_TAGS = Object.freeze({
    TIER_1_OPSEC: "[TIER-1-PROJECT-OPSEC]",
    PRIVATE_DOSSIER: "[PRIVATE-DOSSIER-ONLY]",
    DO_NOT_INGEST: "[DO-NOT-INGEST-PERSONAL-OR-THIRD-PARTY]",
  });

  static QA_CAPTURE_STATUSES = Object.freeze([
    "ALREADY_IN_SPEC",
    "NEEDS_SPEC_CAPTURE",
    "NEEDS_ACTION_ITEM",
    "REFERENCE_ONLY",
  ]);

  static QA_BLOCK_OPEN = "[QA_INDEX]";
  static QA_BLOCK_CLOSE = "[/QA_INDEX]";

  /** Returns true when text contains any single inline backtick outside multi-backtick fences. */
  static hasInlineBackticks(text = "") {
    return String(text || "").replace(/\x60{3,}/g, "").includes("\x60");
  }

  /** @deprecated Remove with legacy rename shims. */
  static buildThinkingAndHygieneRules(
    maxLines = SynthesisPromptCatalog.MAX_SYNTHESIS_THINKING_LINES
  ) {
    const maxCap = SynthesisPromptCatalog.MAX_SYNTHESIS_THINKING_LINES;
    const cap = Math.max(8, Math.min(maxCap, parseInt(maxLines, 10) || maxCap));
    const dag = PromptCatalog.getTemplate("corpus_5file_contract", { bucket: "snippets" }).trim();
    const sec0 = PromptCatalog.renderSection(
      "corpus_recording_synthesis_v28",
      "0. Mandatory Pre-Flight Hygiene and Speaker-Blind Epistemic Charter"
    );
    const visIdx = sec0.indexOf("- **Visible Verification");
    const lawsIdx = sec0.indexOf("- **Three Universal Lossless-Signal");
    const vis = visIdx >= 0 ? sec0.slice(visIdx, lawsIdx > visIdx ? lawsIdx : undefined).trim() : sec0;
    return `- **Thinking Cap (<=${cap} Lines, Wade Holst / Paige Holst):**\n${dag}\n${vis}\n`;
  }

  /** @deprecated Remove with legacy rename shims. */
  static buildLosslessSignalLaws() {
    const sec0 = PromptCatalog.renderSection(
      "corpus_recording_synthesis_v28",
      "0. Mandatory Pre-Flight Hygiene and Speaker-Blind Epistemic Charter"
    );
    const idx = sec0.indexOf("- **Three Universal Lossless-Signal");
    return (idx >= 0 ? sec0.slice(idx) : sec0).trim();
  }

  /** Builds speaker-blind epistemic charter via synced PromptCatalog. */
  static buildSymmetricFactCheckCharter(opts = {}) {
    const includeSpec = opts.includeSpecReconciliation !== false;
    const projectLabel = String(opts.projectLabel || "HCIP").trim();
    const verInt = opts.verInt ? parseInt(opts.verInt, 10) : null;
    const charter = PromptCatalog.getTemplate("corpus_layer_a_charter", { bucket: "snippets" }).trim();
    const hygiene = SynthesisPromptCatalog.buildThinkingAndHygieneRules().trim();
    const parts = [charter, hygiene];
    if (includeSpec) {
      const C = SynthesisPromptCatalog.DISCREPANCY_CLASSES;
      const scope = verInt ? `${projectLabel} v${verInt}` : projectLabel;
      parts.push(`- **Discrepancies (${scope}):** ${C.SPEC_FLAW}; ${C.FOUNDER_SLIP}; ${C.COUNTERPARTY_BIAS}.`);
    }
    return parts.join("\n") + "\n\n";
  }

  /** @deprecated Remove with legacy rename shims. */
  static buildPrimerScopeClause(primerName = "") {
    const clean = String(primerName || "").trim();
    return clean ? `- **Primer (${clean}):** Cross-check speaker labels against ${clean}.\n` : "";
  }

  /** @deprecated Remove with legacy rename shims. */
  static buildLayerAMetadataRule(opts = {}) {
    const ep = Math.max(1, parseInt(opts.layerAEpoch, 10) || AudioxConfig.DEFAULTS.DEFAULT_LAYER_A_EPOCH);
    const sha = String(opts.promptSha12 || "").trim().toLowerCase();
    const targetFile = String(opts.layerAFilename || AudioxConfig.FILES.ANALYSIS_MD).trim();
    const base = PromptCatalog.getTemplate("corpus_layer_a_charter", { bucket: "snippets" })
      .trim()
      .replace("analysis.md", targetFile)
      .replace("layer_a_epoch: 1", `layer_a_epoch: ${ep}`);
    return sha ? `${base} (${sha})` : base;
  }

  /** @deprecated Remove with legacy rename shims. */
  static buildLayerBMetadataRule(verInt = AudioxConfig.DEFAULTS.TARGET_VERSION, opts = {}) {
    const ver = Math.max(1, parseInt(verInt, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    const ep = Math.max(1, parseInt(opts.layerBEpoch, 10) || AudioxConfig.DEFAULTS.DEFAULT_LAYER_B_EPOCH);
    const sha = String(opts.promptSha12 || "").trim().toLowerCase();
    const targetFile = String(opts.layerBFilename || AudioxConfig.FILES.DETAILS_MD).trim();
    const base = PromptCatalog.render("corpus_layer_b_h1_meta", { VERSION: ver }, { bucket: "snippets" })
      .trim()
      .replace("details.md", targetFile)
      .replace("layer_b_epoch: 1", `layer_b_epoch: ${ep}`);
    return sha ? `${base} (${sha})` : base;
  }

  /** @deprecated Remove with legacy rename shims. */
  static buildProposedContextInstructions(opts = {}) {
    return PromptCatalog.renderSection(
      "corpus_recording_synthesis_v28",
      "3. Optional Memory-Only context.proposed.md (<=5 Bullets, Only When Ambiguous)",
      { ITEM_NAME: String(opts.itemName || "{item_dir}").trim() }
    ).trim();
  }

  /** Builds 7-section Layer-A analysis.md rules via synced PromptCatalog. */
  static buildForensicSummarySpecBullets(opts = {}) {
    const layerAFile = String(opts.layerAFilename || AudioxConfig.FILES.ANALYSIS_MD).trim();
    const ep = Math.max(1, parseInt(opts.layerAEpoch, 10) || AudioxConfig.DEFAULTS.DEFAULT_LAYER_A_EPOCH);
    const primer = String(opts.primerAttachmentName || "").trim();
    const sha = String(opts.promptSha12 || "").trim().toLowerCase();
    let body = PromptCatalog.renderSection(
      "corpus_recording_synthesis_v28",
      "1. Layer A Specification - Timeless Unversioned analysis.md (12,000-20,000 Chars)",
      { ITEM_NAME: String(opts.itemName || "{item_dir}").trim() }
    ).trim();
    if (layerAFile !== "analysis.md") body = body.split("analysis.md").join(layerAFile);
    if (primer) body = body.split("hcip_primer.md").join(primer);
    body = body.replace("layer_a_epoch: 1", `layer_a_epoch: ${ep}`);
    if (sha) body = body.replace("prompt_sha12", `prompt_sha12: ${sha}`);
    const laws = SynthesisPromptCatalog.buildLosslessSignalLaws();
    const schema = RecordsJsonlSanitizer.buildPromptSchemaInstructions({ layer: "A" });
    return [body, laws, schema].join("\n").replace(/\u2014/g, "-");
  }

  /** Builds zero-JSONL summary.md rules with project_version + layer_b_epoch: 1. */
  static buildExecutiveBriefSpecBullets(verInt = AudioxConfig.DEFAULTS.TARGET_VERSION, opts = {}) {
    const ver = Math.max(1, parseInt(verInt, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    const sumFile = String(opts.summaryFilename || AudioxConfig.FILES.SUMMARY_MD).trim();
    const sha = String(opts.promptSha12 || "").trim().toLowerCase();
    if (opts.standaloneLayerA) {
      const epA = Math.max(1, parseInt(opts.layerAEpoch, 10) || 1);
      const waveA = PromptCatalog.render("corpus_wave_layer_a", {
        MASTER_PROMPT_LABEL: "Layer-A Standalone",
        SOURCE_NOTE: "transcript.md",
        TARGET_LABEL: sumFile,
        TARGET_DIR: String(opts.itemName || "{item_dir}"),
        SECTION_NOTE: "",
      });
      return `${waveA}\n- Standalone ${sumFile}: layer_a_epoch: ${epA}${sha ? `, prompt_sha12: ${sha}` : ""} (skipping Layer B details.md, ZERO [RECORDS_JSONL]).`;
    }
    let brief = PromptCatalog.render("corpus_layer_b_brief_rule", { VERSION: ver }, { bucket: "snippets" }).trim();
    if (sumFile !== "summary.md") brief = brief.split("summary.md").join(sumFile);
    if (sha) brief = brief.replace("prompt_sha12:", `prompt_sha12: ${sha} -`);
    return brief.replace(/\u2014/g, "-");
  }

  /** @deprecated Remove with legacy rename shims. */
  static buildQaIndexSchemaInstructions(verInt = 12, layerBFile = "") {
    const targetName = layerBFile || AudioxConfig.FILES.DETAILS_MD;
    const body = PromptCatalog.getTemplate("schema_qa_and_gems_index", { bucket: "snippets" }).trim();
    return `- **${targetName} (v${verInt}):**\n${body}`;
  }

  /** Builds 8-section Layer-B details.md dossier rules via PromptCatalog. */
  static buildDetailsSpecBullets(projectLabel, verInt, profileKey, opts = {}) {
    const effVer = Math.max(1, parseInt(verInt, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    const proj = String(projectLabel || "HCIP").trim() || "HCIP";
    const layerBFile = String(opts.layerBFilename || AudioxConfig.FILES.DETAILS_MD).trim();
    const epB = Math.max(1, parseInt(opts.layerBEpoch, 10) || AudioxConfig.DEFAULTS.DEFAULT_LAYER_B_EPOCH);
    const sha = String(opts.promptSha12 || "").trim().toLowerCase();
    const sec2 = PromptCatalog.renderSection(
      "corpus_recording_synthesis_v28",
      "2. Layer B Specification - Zero-JSONL summary.md Brief and Unversioned details.md",
      { ITEM_NAME: String(opts.itemName || "{item_dir}").trim(), PROJECT_LABEL: proj, VERSION: effVer }
    ).trim();
    const detIdx = sec2.indexOf("Emit [FILE:", 12);
    let body = (detIdx >= 0 ? sec2.slice(detIdx) : sec2).replace("layer_b_epoch: 1", `layer_b_epoch: ${epB}`);
    if (layerBFile !== "details.md") body = body.split("details.md").join(layerBFile);
    if (sha) body = body.replace("prompt_sha12:", `prompt_sha12: ${sha} -`);
    const ground = opts.fromTranscriptOnly ? "transcript.md" : "analysis.md + transcript.md";
    const schema = RecordsJsonlSanitizer.buildPromptSchemaInstructions({ layer: "B", verInt: effVer, projectLabel: proj });
    return [`- **Source (${profileKey || "meeting"}):** Grounded in ${ground}.`, body, schema].join("\n").replace(/\u2014/g, "-");
  }

  /** @deprecated Remove with legacy rename shims. */
  static buildActionsSpecBullets(projectLabel, verInt, profileKey, opts = {}) {
    return SynthesisPromptCatalog.buildDetailsSpecBullets(projectLabel, verInt, profileKey, opts);
  }

  static _formatBatchAnalysisTemplate(itemDir, layerAEpoch, shaLine) {
    return [`[FILE:${itemDir}/analysis.md]`, `# Analysis - ${itemDir}`, `- **layer_a_epoch:** ${layerAEpoch}${shaLine}`, `[/FILE:${itemDir}/analysis.md]`].join("\n");
  }

  static _formatBatchBriefTemplate(itemDir, projectLabel, effVer, epochInt, shaLine, standalone = false) {
    const hdr = standalone ? `- **layer_a_epoch:** ${epochInt}${shaLine}` : `- **project_version:** ${effVer}\n- **layer_b_epoch:** 1${shaLine}`;
    const title = standalone ? `Summary - ${itemDir}` : `${projectLabel} Summary - ${itemDir}`;
    return [`[FILE:${itemDir}/summary.md]`, `# ${title}`, hdr, `[/FILE:${itemDir}/summary.md]`].join("\n");
  }

  static _formatBatchDetailsTemplate(itemDir, layerBFile, projectLabel, effVer, layerBEpoch, shaLine) {
    return [`[FILE:${itemDir}/${layerBFile}]`, `# ${projectLabel} Details - ${itemDir}`, `- **project_version:** ${effVer}`, `- **layer_b_epoch:** ${layerBEpoch}${shaLine}`, `[/FILE:${itemDir}/${layerBFile}]`].join("\n");
  }

  static _buildFastDetailsBatchPayload(ctx) {
    const { items, projectLabel, effVer, profileKey, packAttachmentName, briefSpec, detOpts, renderBrief, renderDet, includeBriefSummary } = ctx;
    const detSpec = SynthesisPromptCatalog.buildDetailsSpecBullets(projectLabel, effVer, profileKey, detOpts);
    const emitBrief = includeBriefSummary === true || (includeBriefSummary !== false && !/^summaries_pack/i.test(String(packAttachmentName || "")));
    const waveLead = PromptCatalog.render("corpus_wave_layer_b", {
      TARGET_LABEL: items.join(", ") || "{item_dir}",
      WAVE_PACK_REL: packAttachmentName || "analysis_pack_01.md",
      MASTER_PROMPT_LABEL: "FAST DETAILS-FROM-SUMMARIES MODE",
      VERSION: effVer,
      TARGET_DIR: items[0] || "{item_dir}",
      EXTRA_INDEX_NOTE: " and [QA_INDEX]",
    });
    if (!emitBrief) return { perItemInstructions: `${waveLead}\n${detSpec}`, fileTemplates: items.map(renderDet).join("\n\n") };
    return { perItemInstructions: `${waveLead}\n${briefSpec}\n${detSpec}`, fileTemplates: items.map((d) => `${renderBrief(d)}\n\n${renderDet(d)}`).join("\n\n") };
  }

  /** Builds per-mode instructions and FILE templates via PromptCatalog. */
  static buildBatchModePayload(opts = {}) {
    const { items = [], batchMode, projectLabel, verInt, profileKey, packAttachmentName, primerName = "" } = opts;
    const effVer = Math.max(1, parseInt(verInt, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    const layerAEpoch = Math.max(1, parseInt(opts.layerAEpoch, 10) || AudioxConfig.DEFAULTS.DEFAULT_LAYER_A_EPOCH);
    const layerBEpoch = Math.max(1, parseInt(opts.layerBEpoch, 10) || AudioxConfig.DEFAULTS.DEFAULT_LAYER_B_EPOCH);
    const sha12 = String(opts.promptSha12 || "").trim().toLowerCase();
    const shaLine = sha12 ? `\n- **prompt_sha12:** ${sha12}` : "";
    const layerBFile = opts.detailsFile || opts.actionsFile || AudioxConfig.FILES.DETAILS_MD;
    const standalone = Boolean(opts.noProjectBaseline);
    const anaSpec = SynthesisPromptCatalog.buildForensicSummarySpecBullets({ primerAttachmentName: primerName, layerAEpoch, promptSha12: sha12 });
    const briefSpec = SynthesisPromptCatalog.buildExecutiveBriefSpecBullets(effVer, {
      projectLabel, layerAEpoch, layerBEpoch: 1, promptSha12: sha12, standaloneLayerA: standalone,
    });
    const detOpts = { layerBFilename: layerBFile, layerBEpoch, promptSha12: sha12 };
    const propNote = SynthesisPromptCatalog.buildProposedContextInstructions({ isBatch: true });
    const renderAna = (d) => SynthesisPromptCatalog._formatBatchAnalysisTemplate(d, layerAEpoch, shaLine);
    const renderBrief = (d) => SynthesisPromptCatalog._formatBatchBriefTemplate(d, projectLabel || "Corpus", effVer, standalone ? layerAEpoch : 1, shaLine, standalone);
    const renderDet = (d) => SynthesisPromptCatalog._formatBatchDetailsTemplate(d, layerBFile, projectLabel || "HCIP", effVer, layerBEpoch, shaLine);
    const targetLbl = items.join(", ") || "{item_dir}";
    const firstDir = items[0] || "{item_dir}";

    if (batchMode === BATCH_MODE.SUMMARIES_ONLY) {
      const waveA = PromptCatalog.render("corpus_wave_layer_a", {
        MASTER_PROMPT_LABEL: "Master Prompt A (corpus-layer-a)",
        SOURCE_NOTE: packAttachmentName || "transcript.md",
        TARGET_LABEL: targetLbl, TARGET_DIR: firstDir, SECTION_NOTE: "",
      });
      return {
        perItemInstructions: [waveA, ...(standalone ? [briefSpec] : []), anaSpec, propNote].join("\n"),
        fileTemplates: items.map((d) => (standalone ? `${renderAna(d)}\n\n${renderBrief(d)}` : renderAna(d))).join("\n\n"),
      };
    }
    if (batchMode === BATCH_MODE.ACTIONS_FROM_SUMMARIES) {
      return SynthesisPromptCatalog._buildFastDetailsBatchPayload({
        items, projectLabel, effVer, profileKey, packAttachmentName, layerBFile,
        briefSpec, detOpts, renderBrief, renderDet, includeBriefSummary: opts.includeBriefSummary,
      });
    }
    if (batchMode === BATCH_MODE.ACTIONS_FROM_TRANSCRIPTS) {
      const waveB = PromptCatalog.render("corpus_wave_layer_b", {
        TARGET_LABEL: targetLbl, WAVE_PACK_REL: packAttachmentName || "transcripts_pack_01.md",
        MASTER_PROMPT_LABEL: "DIRECT DETAILS-FROM-TRANSCRIPTS MODE",
        VERSION: effVer, TARGET_DIR: firstDir, EXTRA_INDEX_NOTE: " and [QA_INDEX]",
      });
      const detSpec = SynthesisPromptCatalog.buildDetailsSpecBullets(projectLabel, effVer, profileKey, { ...detOpts, fromTranscriptOnly: true });
      return { perItemInstructions: [waveB, briefSpec, detSpec, propNote].join("\n"), fileTemplates: items.map((d) => `${renderBrief(d)}\n\n${renderDet(d)}`).join("\n\n") };
    }
    const waveC = PromptCatalog.render("corpus_wave_combined", {
      MASTER_PROMPT_LABEL: "Master Prompt A (5-File)", SOURCE_NOTE: packAttachmentName || "transcript.md",
      TARGET_LABEL: targetLbl, TARGET_DIR: firstDir, SECTION_NOTE: "", VERSION: effVer, EXTRA_INDEX_NOTE: " and [QA_INDEX]",
    });
    const detSpec = SynthesisPromptCatalog.buildDetailsSpecBullets(projectLabel, effVer, profileKey, detOpts);
    return {
      perItemInstructions: [waveC, anaSpec, briefSpec, detSpec, propNote].join("\n"),
      fileTemplates: items.map((d) => `${renderAna(d)}\n\n${renderBrief(d)}\n\n${renderDet(d)}`).join("\n\n"),
    };
  }

  /** Builds cross-collection rollup rules via synced PromptCatalog. */
  static buildRollupSectionsBullets(projectLabel, verInt, hasProjectContext = true, opts = {}) {
    const effVer = Math.max(1, parseInt(verInt, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    const outFile = opts.outputDetailsFilename || "details-{scope}.md";
    const meta = SynthesisPromptCatalog.buildLayerBMetadataRule(effVer, { ...opts, layerBFilename: outFile });
    const charter = SynthesisPromptCatalog.buildSymmetricFactCheckCharter({
      includeSpecReconciliation: hasProjectContext, projectLabel, verInt: hasProjectContext ? effVer : null,
    }).trim();
    const recSchema = RecordsJsonlSanitizer.buildPromptSchemaInstructions({ layer: "B", verInt: effVer, projectLabel });
    const qaSchema = SynthesisPromptCatalog.buildQaIndexSchemaInstructions(effVer, outFile);
    return [meta, charter, recSchema, qaSchema, ""].join("\n").replace(/\u2014/g, "-");
  }
}
