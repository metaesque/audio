/**
 * Builds chunk transcription prompts and composes zero-backtick v2.8 Layer A
 * (summary.md), Layer B (details_v{VER}.md), optional context.proposed.md, and
 * cross-collection rollup synthesis prompts via SynthesisPromptCatalog (v2.8.0).
 */

import { PromptCatalog } from "../core/prompts/PromptCatalog.js";
import { AudioxConfig, BATCH_MODE } from "./AudioxConfig.js";
import { AudioxProjectCatalog } from "./AudioxProjectCatalog.js";
import { ChunkMetadataParser } from "./ChunkMetadataParser.js";
import { SynthesisPromptCatalog } from "./SynthesisPromptCatalog.js";

/** Builds prompts for chunk transcription, single-item v2.8 synthesis, 4-mode batches, and rollups. */
export class PromptBuilder {
  static MISSING_CONTEXT_STOP_TOKEN = "MISSING_CONTEXT_ATTACHMENT";

  static DISCREPANCY_CLASSES = SynthesisPromptCatalog.DISCREPANCY_CLASSES;

  /** Maps a target model and thinking level label to its leading prompt gear tag. */
  static resolvePromptGearPrefix(targetModel = "") {
    const lower = String(targetModel || AudioxConfig.DEFAULTS.TARGET_MODEL).trim().toLowerCase();
    if (/\b(low|minimal)\b/.test(lower)) return "";
    if (/\b(medium|med)\b/.test(lower)) return "[MED]\n\n";
    return "[HIGH]\n\n";
  }

  /** Builds pre-flight Turn1Pad compaction and PackEof integrity checks. */
  static buildSecurityGuardClause(opts = {}) {
    const lines = [];
    const primaryName = opts.primaryContextName || "";
    const padSlot = opts.padSlot || null;
    const packName = opts.packAttachmentName || "";
    const packSentinel = opts.packEofSentinel || "";
    if (primaryName) {
      const loc = opts.contextAlreadyInChat ? "Turn 1" : "this turn";
      lines.push(`- **Context (${primaryName}, ${loc}):** Halt [HARD_STOP: ${PromptBuilder.MISSING_CONTEXT_STOP_TOKEN} - ${primaryName}] if missing.`);
      if (padSlot) {
        lines.push(`- **Turn1Pad (#${padSlot.slotIndex}):** Emit [Turn1Pad: <${padSlot.headKey}>-<${padSlot.eofKey}>] or [HARD_STOP: ${AudioxConfig.MARKERS.CANARY_TURN1_COMPACTED}].`);
      }
    }
    if (packName && packSentinel) {
      lines.push(`- **PackEof (${packName}):** Emit [PackEof: <TOKEN>] or [HARD_STOP: ${AudioxConfig.MARKERS.CANARY_ATTACHMENT_TRUNCATED}].`);
    }
    return lines.length === 0 ? "" : lines.join("\n") + "\n\n";
  }

  static _describeContextPackPhrase(contextFiles, projectLabel, verInt, alreadyInChat = false) {
    if (!Array.isArray(contextFiles) || contextFiles.length === 0) return "";
    const isSinglePack =
      contextFiles.length === 1 && /_context_pack\.txt$/i.test(String(contextFiles[0] || ""));
    const noun = isSinglePack
      ? `consolidated context pack (**${contextFiles[0]}**)`
      : `context files (${contextFiles.join(", ")})`;
    return alreadyInChat
      ? `. Reconcile strictly against the **${projectLabel} v${verInt}** ${noun} attached in Turn 1 of this chat`
      : ` alongside **${projectLabel} v${verInt}** ${noun}`;
  }

  /** @deprecated Remove with legacy rename shims. */
  static buildSymmetricFactCheckCharter(opts = {}) {
    return SynthesisPromptCatalog.buildSymmetricFactCheckCharter(opts);
  }

  /** @deprecated Remove with legacy rename shims. */
  static buildForensicSummarySpecBullets(opts = {}) {
    return SynthesisPromptCatalog.buildForensicSummarySpecBullets(opts);
  }

  /** @deprecated Remove with legacy rename shims. */
  static buildExecutiveBriefSpecBullets(verInt = AudioxConfig.DEFAULTS.TARGET_VERSION, opts = {}) {
    return SynthesisPromptCatalog.buildExecutiveBriefSpecBullets(verInt, opts);
  }

  /** @deprecated Remove with legacy rename shims. */
  static buildDetailsSpecBullets(projectLabel, verInt, profileKey, opts = {}) {
    return SynthesisPromptCatalog.buildDetailsSpecBullets(projectLabel, verInt, profileKey, opts);
  }

  /** @deprecated Remove with legacy rename shims. */
  static buildActionsSpecBullets(projectLabel, verInt, profileKey, opts = {}) {
    return SynthesisPromptCatalog.buildDetailsSpecBullets(projectLabel, verInt, profileKey, opts);
  }

  static _parseSwitchTimestampSecs(rawTs) {
    const cleaned = String(rawTs || "").trim().replace(/^\[|\]$/g, "");
    if (!cleaned || cleaned.startsWith("-")) return null;
    if (/[hms]/i.test(cleaned)) {
      const hms = cleaned.match(/^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+(?:\.\d+)?)s)?$/i);
      if (!hms || (!hms[1] && !hms[2] && !hms[3])) return null;
      return Number(hms[1] || 0) * 3600 + Number(hms[2] || 0) * 60 + Number(hms[3] || 0);
    }
    const parts = cleaned.split(":");
    if (parts.length === 2) {
      const mm = Number(parts[0]);
      const ss = Number(parts[1]);
      return Number.isInteger(mm) && mm >= 0 && Number.isFinite(ss) && ss >= 0 && ss < 60
        ? mm * 60 + ss
        : null;
    }
    if (parts.length === 3) {
      const hh = Number(parts[0]);
      const mm = Number(parts[1]);
      const ss = Number(parts[2]);
      return Number.isInteger(hh) && hh >= 0 && Number.isInteger(mm) && mm >= 0 && mm < 60 && Number.isFinite(ss) && ss >= 0 && ss < 60
        ? hh * 3600 + mm * 60 + ss
        : null;
    }
    return null;
  }

  static _extractProfileTimeline(chunk, speakerCtx = {}) {
    let baseProf = "";
    const switches = [];
    const pushSwitchToken = (rawSpec) => {
      for (const piece of String(rawSpec || "").split(",")) {
        const token = piece.trim();
        if (!token) continue;
        const m = token.match(/^\[?(\d[\d:hms.]*?)\]?\s*(?::|->|=|\s+)\s*([A-Za-z_][A-Za-z0-9_]*)$/);
        if (!m) continue;
        const sec = PromptBuilder._parseSwitchTimestampSecs(m[1]);
        if (sec !== null) switches.push({ startSec: sec, profile: m[2].toLowerCase() });
      }
    };

    for (const rawLine of String(speakerCtx.itemContext || "").split(/\r?\n/)) {
      const norm = rawLine.trim().replace(/^[-*+]\s*/, "").replace(/\*\*|__/g, "").trim();
      const profMatch = norm.match(/^acoustic\s+profile\s*:\s*(.+)$/i);
      if (profMatch) {
        const val = profMatch[1].replace(/\s+\([^)]*\)\s*$/, "").replace(/[\x60'"]/g, "").trim();
        if (val.includes(",") || /^\[?\d[\d:hms.]*?\]?\s*(?::|->|=)/.test(val)) {
          pushSwitchToken(val);
        } else if (val && val.toLowerCase() !== "auto") {
          baseProf = val.toLowerCase();
        }
        continue;
      }
      const swMatch = norm.match(/^profile\s+switch(?:es)?\s*:\s*(.+)$/i);
      if (swMatch) {
        const val = swMatch[1].replace(/\s+\([^)]*\)\s*$/, "").replace(/[\x60'"]/g, "").trim();
        pushSwitchToken(val);
      }
    }

    const optProf = String(
      speakerCtx.acousticProfile || speakerCtx.acoustic_profile || speakerCtx.profile ||
      chunk?.acousticProfile || chunk?.acoustic_profile || ""
    ).trim().toLowerCase();
    if (optProf && optProf !== "auto") baseProf = optProf;

    const rawSw = speakerCtx.switchProfiles ?? speakerCtx.switch_profiles;
    if (Array.isArray(rawSw)) rawSw.forEach(pushSwitchToken);
    else if (typeof rawSw === "string") pushSwitchToken(rawSw);

    const rawTl = speakerCtx.profileTimeline || speakerCtx.profile_timeline;
    if (Array.isArray(rawTl)) {
      for (const item of rawTl) {
        const sec = Number(item?.start_sec ?? item?.startSec);
        const prof = String(item?.profile || "").trim().toLowerCase();
        if (Number.isFinite(sec) && prof) switches.push({ startSec: Math.max(0, sec), profile: prof });
      }
    }

    if (!baseProf && switches.length === 0) return [];
    const bySec = new Map();
    bySec.set(0, baseProf || "default_interview");
    for (const sw of switches) bySec.set(Math.max(0, sw.startSec), sw.profile);
    return Array.from(bySec.entries())
      .sort((a, b) => a[0] - b[0])
      .map(([startSec, profile]) => ({ startSec, profile }));
  }

  /** Returns true when restaurant_suppress is active within the chunk time window. */
  static isRestaurantSuppressActive(chunk, speakerCtx = {}) {
    const chunkProfs = chunk?.acoustic_profiles || chunk?.acousticProfiles;
    if (Array.isArray(chunkProfs) && chunkProfs.length > 0) {
      return chunkProfs.some((p) => String(p || "").trim().toLowerCase() === "restaurant_suppress");
    }
    const ctxProfs = speakerCtx?.acoustic_profiles || speakerCtx?.acousticProfiles;
    if (Array.isArray(ctxProfs) && ctxProfs.length > 0) {
      return ctxProfs.some((p) => String(p || "").trim().toLowerCase() === "restaurant_suppress");
    }
    const timeline = PromptBuilder._extractProfileTimeline(chunk, speakerCtx || {});
    if (timeline.length === 0) return false;

    const startSec = Number.isFinite(chunk?.startTotalSecs)
      ? chunk.startTotalSecs
      : Number.isFinite(chunk?.start_sec)
      ? chunk.start_sec
      : 0;
    const rawEnd = Number.isFinite(chunk?.endTotalSecs)
      ? chunk.endTotalSecs
      : Number.isFinite(chunk?.end_sec)
      ? chunk.end_sec
      : Infinity;
    const endSec = rawEnd > startSec ? rawEnd : startSec + 1;

    for (let i = 0; i < timeline.length; i += 1) {
      const segStart = timeline[i].startSec;
      const segEnd = i + 1 < timeline.length ? timeline[i + 1].startSec : Infinity;
      if (timeline[i].profile === "restaurant_suppress") {
        if (Math.max(startSec, segStart) < Math.min(endSec, segEnd)) return true;
      }
    }
    return false;
  }

  /** Builds verbatim chunk transcription prompt via PromptCatalog. */
  static buildChunkTranscriptionPrompt(chunk, prevFourLines, speakerCtx = {}) {
    const B4 = AudioxConfig.MARKERS.B4_FENCE, B5 = AudioxConfig.MARKERS.B5_FENCE;
    const gearPrefix = PromptBuilder.resolvePromptGearPrefix(
      speakerCtx.chunkModel || speakerCtx.targetModel || AudioxConfig.DEFAULTS.CHUNK_MODEL
    );
    const pSpeakers = (speakerCtx.primarySpeakers || "").trim() || "Primary Participants";
    const sSpeakers = (speakerCtx.secondarySpeakers || "").trim();
    const vocab = (speakerCtx.domainVocab || "").trim();
    const rawCtx = (speakerCtx.itemContext || "").trim();
    const maxCtx = AudioxConfig.VALIDATION.MAX_CHUNK_CONTEXT_CHARS;
    const clippedCtx = rawCtx.length > maxCtx ? rawCtx.slice(0, maxCtx).trim() + "..." : rawCtx;
    const pNo = String(chunk.partIndex).padStart(2, "0"), tNo = String(chunk.totalParts).padStart(2, "0");
    const partLabel = `${chunk.filename} (Part ${pNo} of ${tNo}, ${chunk.recordingDir}, ${chunk.durationLabel})`;
    const durSecs = Math.max(0, Number(chunk.durationSecs) || 0);
    const q1 = ChunkMetadataParser.formatCumulativeMMSS(chunk.startTotalSecs + Math.round(durSecs * 0.25));
    const q2 = ChunkMetadataParser.formatCumulativeMMSS(chunk.startTotalSecs + Math.round(durSecs * 0.5));
    const q3 = ChunkMetadataParser.formatCumulativeMMSS(chunk.startTotalSecs + Math.round(durSecs * 0.75));
    const checkpoints = `${chunk.startMMSS} -> ${q1} -> ${q2} -> ${q3} -> ${chunk.endMMSS} (${durSecs}s)`;
    const restClause = PromptBuilder.isRestaurantSuppressActive(chunk, speakerCtx)
      ? " Foreground-Speaker Isolation: ignore background table chatter."
      : "";
    const targetRel = chunk.targetMdRel || `${chunk.recordingDir || "rec"}/${String(chunk.filename || "part.m4a").replace(/\.[^.]+$/, ".md")}`;
    const spk = [`\n- **Speakers:** ${pSpeakers}${sSpeakers ? ` | ${sSpeakers}` : ""}`];
    if (vocab) spk.push(`- **Vocab:** ${vocab}`);
    if (clippedCtx) spk.push(`${B4}text\n${clippedCtx}\n${B4}`);
    const carry = [];
    if (chunk.partIndex > 1 && prevFourLines) carry.push(`\n${B4}text\n${prevFourLines}\n${B4}`);
    carry.push(`\n- End ${B5}text with [Canary: ${chunk.canaryToken}] (or [Canary: ${AudioxConfig.MARKERS.CANARY_OVERFLOW}]).`);
    return PromptCatalog.renderSection("audiox_chunk_transcription", "Chunk Batch Prompt", {
      GEAR_PREFIX: gearPrefix, PART_LABEL: partLabel, TARGET_MD_REL: targetRel, CHECKPOINTS_LINE: checkpoints,
      RESTAURANT_CLAUSE: restClause, SPEAKER_CONTEXT_CLAUSE: spk.join("\n"), PREV_CARRY_CLAUSE: carry.join(""),
    }).replace(/\u2014/g, "-");
  }

  /** Builds mid-chunk continuation prompt via synced PromptCatalog. */
  static buildMidChunkContinuationPrompt(chunk, lastSeenMMSS, lastFourLines, targetModel = "", speakerCtx = {}) {
    const B4 = AudioxConfig.MARKERS.B4_FENCE, B5 = AudioxConfig.MARKERS.B5_FENCE;
    const gearPrefix = PromptBuilder.resolvePromptGearPrefix(targetModel || AudioxConfig.DEFAULTS.CHUNK_MODEL);
    const pNo = String(chunk.partIndex).padStart(2, "0"), tNo = String(chunk.totalParts).padStart(2, "0");
    const parsedLast = ChunkMetadataParser.extractLastTimestampFromMarkdown(lastSeenMMSS);
    const remSecs = parsedLast && Number.isFinite(chunk.endTotalSecs)
      ? Math.max(0, chunk.endTotalSecs - parsedLast.totalSecs)
      : Math.max(0, Number(chunk.durationSecs) || 0);
    const restClause = PromptBuilder.isRestaurantSuppressActive(chunk, speakerCtx)
      ? " Foreground-Speaker Isolation: ignore background table chatter."
      : "";
    const targetRel = chunk.targetMdRel || `${chunk.recordingDir || "rec"}/${String(chunk.filename || "part.m4a").replace(/\.[^.]+$/, ".md")}`;
    return PromptCatalog.renderSection("audiox_chunk_transcription", "Mid-Chunk Continuation", {
      GEAR_PREFIX: gearPrefix, PART_LABEL: `Part ${pNo} of ${tNo} (${chunk.filename})`,
      LAST_SEEN_MMSS: lastSeenMMSS, END_MMSS: chunk.endMMSS, REMAINING_SECS: remSecs,
      TARGET_MD_REL: targetRel, RESTAURANT_CLAUSE: restClause,
      LAST_FOUR_LINES: `${B4}text\n${lastFourLines}\n${B4}\nEnd ${B5}text with [Canary: ${chunk.canaryToken}].`,
    }).replace(/\u2014/g, "-");
  }

  /** Builds single-item 5-file synthesis prompt via PromptCatalog. */
  static buildFinalSynthesisPrompt(recDir, opts = {}) {
    const cleanDir = String(recDir || "recording_item").replace(/\x60/g, "").trim();
    const verInt = Math.max(1, parseInt(opts.targetVersion ?? opts.version, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    const projectLabel = String(opts.projectLabel || "HCIP").replace(/\x60/g, "").trim();
    const profileKey = String(opts.profile || opts.profileKey || "meeting").trim();
    const gear = PromptBuilder.resolvePromptGearPrefix(opts.targetModel || "");
    const noBaseline = Boolean(opts.noProjectBaseline || opts.attachProjectContext === false);
    const ctxNames = (opts.contextAttachmentNames || []).map((n) => String(n || "").replace(/\x60/g, "").trim()).filter(Boolean);
    const alreadyInChat = Boolean(opts.contextAlreadyInChat);
    if (!noBaseline && !alreadyInChat && ctxNames.length === 0) {
      return `${gear}HARD STOP - ${PromptBuilder.MISSING_CONTEXT_STOP_TOKEN} (${projectLabel} v${verInt}: ${cleanDir})`;
    }
    const primerName = String(opts.primerAttachmentName || "").trim() || ctxNames.find((n) => /primer/i.test(n)) || "";
    const primaryContextName = !noBaseline ? ctxNames.filter((n) => !/primer/i.test(n))[0] || "" : "";
    const secGuard = PromptBuilder.buildSecurityGuardClause({
      primaryContextName, padSlot: primaryContextName ? opts.padSlot || null : null,
      packAttachmentName: opts.packEofSentinel ? AudioxConfig.FILES.TRANSCRIPT_MD : "",
      packEofSentinel: opts.packEofSentinel || "", contextAlreadyInChat: alreadyInChat,
    });
    const payload = SynthesisPromptCatalog.buildBatchModePayload({
      items: [cleanDir], batchMode: noBaseline ? BATCH_MODE.SUMMARIES_ONLY : BATCH_MODE.FULL_SUMMARY_AND_ACTIONS,
      projectLabel, verInt, profileKey, primerName, layerAEpoch: opts.layerAEpoch,
      layerBEpoch: opts.layerBEpoch, promptSha12: opts.promptSha12, noProjectBaseline: noBaseline,
    });
    const ctxPhrase = noBaseline
      ? "project-blind mode"
      : ctxNames.length === 1 && /context_pack/i.test(ctxNames[0])
      ? `consolidated context pack (**${ctxNames[0]}**)`
      : ctxNames.map((n) => `**${n}**`).join(", ") || `${projectLabel} v${verInt}`;
    const padLine = primaryContextName && opts.padSlot ? `[Turn1Pad: <${opts.padSlot.headKey}>-<${opts.padSlot.eofKey}>]\n` : "";
    const packEofLine = opts.packEofSentinel ? "[PackEof: <TOKEN>]\n" : "";
    const body = noBaseline
      ? payload.perItemInstructions
      : PromptCatalog.render("corpus_recording_synthesis_v28", {
          ITEM_NAME: cleanDir, PROJECT_LABEL: projectLabel, VERSION: verInt, CONTEXT_ATTACHMENT_LIST: ctxPhrase,
        }).replace(/^[\s\S]*?\n\[HIGH\]\s*\n/, "");
    const B5 = AudioxConfig.MARKERS.B5_FENCE;
    return [gear.trim(), secGuard.trim(), body.trim(), `${B5}text\n${payload.fileTemplates}\n${padLine}${packEofLine}[Canary: ${AudioxConfig.MARKERS.CANARY_SYNTHESIS_INTACT}]\n${B5}`]
      .filter(Boolean).join("\n\n").replace(/\u2014/g, "-");
  }

  /** Builds multi-item 5-file batch synthesis prompt via PromptCatalog. */
  static buildBatchSynthesisPrompt(itemNames, packAttachmentName, opts = {}) {
    const items = (itemNames || []).map((n) => String(n || "").replace(/\x60/g, "").trim()).filter(Boolean);
    const cleanPack = String(packAttachmentName || "transcripts_pack_01.md").replace(/\x60/g, "").trim();
    const batchMode = opts.batchMode || BATCH_MODE.FULL_SUMMARY_AND_ACTIONS;
    const verInt = Math.max(1, parseInt(opts.targetVersion ?? opts.version, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    const projectLabel = String(opts.projectLabel || "HCIP").replace(/\x60/g, "").trim();
    const profileKey = String(opts.profile || opts.profileKey || "meeting").trim();
    const gear = PromptBuilder.resolvePromptGearPrefix(opts.targetModel || "");
    const noBaseline = Boolean(opts.noProjectBaseline || opts.attachProjectContext === false);
    const needBaseline = batchMode !== BATCH_MODE.SUMMARIES_ONLY && !noBaseline;
    const ctxNames = (opts.contextAttachmentNames || []).map((n) => String(n || "").replace(/\x60/g, "").trim()).filter(Boolean);
    const alreadyInChat = Boolean(opts.contextAlreadyInChat);
    if (needBaseline && !alreadyInChat && ctxNames.length === 0) {
      return `${gear}HARD STOP - ${PromptBuilder.MISSING_CONTEXT_STOP_TOKEN} (${cleanPack})`;
    }
    const primerName = String(opts.primerAttachmentName || "").trim() || ctxNames.find((n) => /primer/i.test(n)) || "";
    const primaryContextName = ctxNames.filter((n) => !/primer/i.test(n))[0] || "";
    const secGuard = PromptBuilder.buildSecurityGuardClause({
      primaryContextName, padSlot: primaryContextName ? opts.padSlot || null : null,
      packAttachmentName: cleanPack, packEofSentinel: opts.packEofSentinel || "", contextAlreadyInChat: alreadyInChat,
    });
    const payload = SynthesisPromptCatalog.buildBatchModePayload({
      items, batchMode, projectLabel, verInt, profileKey, packAttachmentName: cleanPack, primerName,
      layerAEpoch: opts.layerAEpoch, layerBEpoch: opts.layerBEpoch, promptSha12: opts.promptSha12,
      detailsFile: opts.detailsFile, noProjectBaseline: noBaseline, includeBriefSummary: opts.includeBriefSummary,
    });
    const ctxPhrase = !needBaseline
      ? (primerName ? `**${primerName}**` : "Layer-A")
      : ctxNames.length === 1 && /context_pack/i.test(ctxNames[0])
      ? `consolidated context pack (**${ctxNames[0]}**)`
      : ctxNames.map((n) => `**${n}**`).join(", ") || `${projectLabel} v${verInt}`;
    const padLine = primaryContextName && opts.padSlot ? `[Turn1Pad: <${opts.padSlot.headKey}>-<${opts.padSlot.eofKey}>]\n` : "";
    const packEofLine = opts.packEofSentinel ? "[PackEof: <TOKEN>]\n" : "";
    const charter = SynthesisPromptCatalog.buildSymmetricFactCheckCharter({ includeSpecReconciliation: needBaseline, projectLabel, verInt }).trim();
    const B5 = AudioxConfig.MARKERS.B5_FENCE;
    return [`${gear}${cleanPack} (${items.join(", ")}) against ${ctxPhrase}.`.trim(), secGuard.trim(), charter, payload.perItemInstructions, `${B5}text\n${payload.fileTemplates}\n${padLine}${packEofLine}[Canary: ${AudioxConfig.MARKERS.CANARY_BATCH_INTACT}]\n${B5}`]
      .filter(Boolean).join("\n\n").replace(/\u2014/g, "-");
  }

  /** Builds cross-collection rollup prompt via synced PromptCatalog. */
  static buildRollupSynthesisPrompt(rollupFilename, outputDetailsFilename, opts = {}) {
    const B5 = AudioxConfig.MARKERS.B5_FENCE;
    const gear = PromptBuilder.resolvePromptGearPrefix(opts.targetModel || "Carbon High");
    const verInt = Math.max(1, parseInt(opts.targetVersion, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    const layerBEpoch = Math.max(1, parseInt(opts.layerBEpoch, 10) || AudioxConfig.DEFAULTS.DEFAULT_LAYER_B_EPOCH);
    const promptSha12 = String(opts.promptSha12 || "").trim().toLowerCase();
    const outFile = String(outputDetailsFilename || "").trim() || AudioxProjectCatalog.deriveRollupDetailsFilename(rollupFilename, verInt);
    const contextFiles = Array.isArray(opts.contextAttachmentNames) ? opts.contextAttachmentNames.filter(Boolean) : [];
    const primerName = opts.primerAttachmentName || contextFiles.find((n) => /primer\.md$/i.test(n)) || "";
    const specContextFiles = contextFiles.filter((n) => n !== primerName);
    const hasCtx = specContextFiles.length > 0;
    const projectLabel = String(opts.projectLabel || opts.projectId || "HCIP").trim();
    const ctxPhrase = PromptBuilder._describeContextPackPhrase(contextFiles, projectLabel, verInt, Boolean(opts.contextAlreadyInChat));
    const waveLead = PromptCatalog.render("corpus_wave_layer_b", {
      TARGET_LABEL: `${outFile}${ctxPhrase} ([RECENT-ANCHOR])`, WAVE_PACK_REL: rollupFilename,
      MASTER_PROMPT_LABEL: `${projectLabel} Cross-Collection Rollup`, VERSION: verInt, TARGET_DIR: ".", EXTRA_INDEX_NOTE: " and [QA_INDEX]",
    });
    const secGuard = PromptBuilder.buildSecurityGuardClause({
      primaryContextName: specContextFiles[0] || "", padSlot: hasCtx ? opts.padSlot || null : null,
      packAttachmentName: rollupFilename, packEofSentinel: opts.packEofSentinel || "", contextAlreadyInChat: opts.contextAlreadyInChat,
    });
    const sections = SynthesisPromptCatalog.buildRollupSectionsBullets(projectLabel, verInt, hasCtx, { outputDetailsFilename: outFile, layerBEpoch, promptSha12 });
    const padLine = hasCtx && opts.padSlot ? `[Turn1Pad: <${opts.padSlot.headKey}>-<${opts.padSlot.eofKey}>]\n` : "";
    const packEofLine = opts.packEofSentinel ? "[PackEof: <PACK_EOF_TOKEN>]\n" : "";
    const shaLine = promptSha12 ? `\n- **prompt_sha12:** ${promptSha12}` : "";
    const stub = `${B5}text\n[FILE:${outFile}]\n# ${projectLabel} Rollup - ${outFile}\n- **project_version:** ${verInt}\n- **layer_b_epoch:** ${layerBEpoch}${shaLine}\n[/FILE:${outFile}]\n${padLine}${packEofLine}[Canary: ${AudioxConfig.MARKERS.CANARY_ROLLUP_INTACT}]\n${B5}`;
    return [gear.trim(), secGuard.trim(), waveLead, sections.trim(), stub].filter(Boolean).join("\n\n").replace(/\u2014/g, "-");
  }

  /** Builds single-item 5-file synthesis continuation via PromptCatalog. */
  static buildSynthesisContinuationPrompt(recDir, subPartIdx, partialSynthesisSoFar, opts = {}) {
    const cleanDir = String(recDir || "recording_item").replace(/\x60/g, "").trim();
    const partNum = Math.max(1, parseInt(subPartIdx, 10) || 1) + 1;
    const verInt = Math.max(1, parseInt(opts.targetVersion ?? opts.version, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    const projectLabel = String(opts.projectLabel || "HCIP").replace(/\x60/g, "").trim();
    const gear = PromptBuilder.resolvePromptGearPrefix(opts.targetModel || "").trim();
    const tailLines = ChunkMetadataParser.getLastLinesFromText(
      String(partialSynthesisSoFar || "").replace(/\x60/g, ""),
      AudioxConfig.VALIDATION.SYNTHESIS_CONT_CONTEXT_LINE_COUNT
    );
    const resumeFile = String(opts.resumeBundleFilename || "").replace(/\x60/g, "").trim();
    const B4 = AudioxConfig.MARKERS.B4_FENCE;
    const rendered = PromptCatalog.render("compactorx_overflow_continue", {
      PART_NUMBER: partNum, STEP_ID: cleanDir,
      STEP_LABEL: `PART ${partNum} - ${projectLabel} v${verInt}${resumeFile ? ` (${resumeFile})` : ""}`,
      ACTIVE_FENCE: AudioxConfig.MARKERS.B5_FENCE, FENCE_LANG: "text",
      TAIL_CONTEXT: `\n${B4}text\n${tailLines || "(empty)"}\n${B4}\n`,
      CAP_HINT: "15,000-25,000 chars (0 JSONL in summary.md)",
      STEP_CANARY: AudioxConfig.MARKERS.CANARY_SYNTHESIS_INTACT,
    }).replace(/^\[HIGH\]\s*/, gear ? `${gear}\n\n` : "");
    return rendered.replace(/[\u2013\u2014]/g, "-");
  }
}
