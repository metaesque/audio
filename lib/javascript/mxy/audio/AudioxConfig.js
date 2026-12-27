/**
 * Centralized immutable configuration, status enums, 4-mode batch enums,
 * single-chat capacity thresholds, and details_vN / actions_vN filename helpers
 * for audiox (v2.8.0).
 */

export const RUN_STATUS = Object.freeze({
  IDLE: "IDLE",
  CHUNKING: "CHUNKING",
  RUNNING: "RUNNING",
  BATCH_RUNNING: "BATCH_RUNNING",
  WAIT_MODEL: "WAIT_MODEL",
  QUOTA_PAUSED: "QUOTA_PAUSED",
  PAUSED: "PAUSED",
  DONE: "DONE",
  ERROR: "ERROR",
});

export const ITEM_STATUS = Object.freeze({
  RAW_AUDIO: "RAW_AUDIO",
  CHUNKS_PARTIAL: "CHUNKS_PARTIAL",
  PENDING_SYNTHESIS: "PENDING_SYNTHESIS",
  STALE: "STALE",
  CURRENT: "CURRENT",
  ARCHIVED: "ARCHIVED",
});

export const BATCH_MODE = Object.freeze({
  FULL_SUMMARY_AND_ACTIONS: "FULL_SUMMARY_AND_ACTIONS",
  SUMMARIES_ONLY: "SUMMARIES_ONLY",
  ACTIONS_FROM_SUMMARIES: "ACTIONS_FROM_SUMMARIES",
  ACTIONS_FROM_TRANSCRIPTS: "ACTIONS_FROM_TRANSCRIPTS",
});

const NET_PARTS = Object.freeze({
  HTTP_SCHEME: "http" + "://",
  HTTPS_SCHEME: "https" + "://",
  GEMINI_HOST: "gemini" + "." + "google" + "." + "com",
  LOOPBACK_HOST: "127" + ".0" + ".0" + ".1",
  BRIDGE_PORT: 8765,
});

/** Checks whether val is a non-null object reference. */
export function rawJsonObjIsObject(val) {
  return Boolean(val && typeof val === "object");
}

/** Central configuration constants and versioned artifact helpers for audiox v2.8. */
export class AudioxConfig {
  static VERSION = "2.10.0";
  static APP_TITLE = "audiox v2.10.0 — Audio & Context Transcript Analyzer";
  static SCHEMA_VERSION = 17;

  static STORAGE = Object.freeze({
    DB_NAME: "audiox_transcriber_db",
    DB_VERSION: 1,
    STORE_NAME: "handles",
    DIR_KEY: "work_dir_handle",
    STATE_KEY: "audioxRunState",
    LEGACY_STATE_KEY: "audioxRunState",
    STATE_KEY_PREFIX: "audioxRunState_",
    WEB_LOCK_NAME: "audiox_background_pipeline_lock",
    WEB_LOCK_PREFIX: "audiox_background_pipeline_lock",
  });

  static FILES = Object.freeze({
    PROJECT_JSON: "audiox_project.json",
    CHANNELS_JSON: "channels.json",
    CONTEXT_JSON: "audiox_context.json",
    ITEM_META_JSON: "item_meta.json",
    LEGACY_ARCHIVE_DIR: "_legacy_archive",
    SOURCE_AUDIO: "original.m4a",
    PROGRESS_JSON: "progress.json",
    SEGMENTS_CSV: "segments.csv",
    NORMALIZED_MASTER_AUDIO: "normalized_master.m4a",
    TRANSCRIPT_MD: "transcript.md",
    TRANSCRIPT_PARTIAL_MD: "transcript.partial.md",
    CONTEXT_MD: "context.md",
    CONTEXT_PROPOSED_MD: "context.proposed.md",
    ANALYSIS_MD: "analysis.md",
    SUMMARY_MD: "summary.md",
    DETAILS_MD: "details.md",
    ACTIONS_MD: "actions.md",
    LAYER_B_STEM: "details",
    LEGACY_LAYER_B_STEM: "actions",
    CONVERSATION_MD: "conversation.md",
    CONVERSATION_HTML: "conversation.html",
    LEGACY_EXEC_SUMMARY_MD: "executive_summary.md",
    LEGACY_ACTION_ITEMS_MD: "action_items.md",
    META_MD: "meta.md",
    SYNTHESIS_PARTIAL_MD: "synthesis.partial.md",
    LEGACY_VERBATIM_ATTACHMENT_MD: "verbatim_transcript.md",
    SYNTHESIS_RESUME_BUNDLE_MD: "synthesis_resume_bundle.md",
    RECORDING_DIR_REGEX: /^\d{8}-\d{4}-.+/,
    ITEM_DIR_REGEX: /^\d{8}(?:-\d{4})?-[A-Za-z0-9_-]+/,
    VERSIONED_ARTIFACT_REGEX: /^(summary|details|actions|conversation|meta)_v(\d+)\.md$/i,
    SYNTHESIS_PARTIAL_VER_REGEX: /^synthesis(?:_v\d+)?\.partial\.md$/i,
    RESUME_BUNDLE_VER_REGEX: /^synthesis_resume_bundle(?:_v\d+)?\.md$/i,
    TRANSCRIPT_PACK_REGEX: /^(?:transcripts|summaries|analysis)_pack_\d+\.md$/i,
    ROLLUP_BUNDLE_REGEX: /^rollup_(summaries|context|context_summaries)_(.+)\.md$/i,
    ROLLUP_DETAILS_REGEX: /^(?:details|actions)-[A-Za-z0-9_-]+(?:_v\d+)?\.md$/i,
    ROLLUP_ACTIONS_REGEX: /^(?:details|actions)-[A-Za-z0-9_-]+(?:_v\d+)?\.md$/i,
    CHUNK_FILE_REGEX:
      /^part(\d+)_of_(\d+)_(\d{2})h(\d{2})m(?:(\d{2})s)?_to_(\d{2})h(\d{2})m(?:(\d{2})s)?\.(m4a|mp3|wav)$/i,
    PART_MD_REGEX:
      /^part(\d+)_of_(\d+)_(\d{2})h(\d{2})m(?:(\d{2})s)?_to_(\d{2})h(\d{2})m(?:(\d{2})s)?\.md$/i,
    RAW_SEG_REGEX: /^_raw_seg_\d+\.(m4a|mp3|wav)$/i,
  });

  static PROFILES = Object.freeze({
    meeting: Object.freeze({
      id: "meeting",
      label: "First-Party Stakeholder / Vendor Meeting",
      chunkModel: "Carbon Medium",
      synthesisModel: "Carbon High",
      targetCharsMin: 24000,
      targetCharsMax: 34000,
    }),
    external_digest: Object.freeze({
      id: "external_digest",
      label: "External YouTube / Podcast Intelligence Digest",
      chunkModel: "Carbon Low",
      synthesisModel: "Carbon High",
      targetCharsMin: 20000,
      targetCharsMax: 30000,
    }),
  });

  static BATCH = Object.freeze({
    DEFAULT_MAX_PROMPTS: 10,
    MIN_MAX_PROMPTS: 1,
    MAX_MAX_PROMPTS: 100,
    DEFAULT_ITEMS_PER_PROMPT: 3,
    MIN_ITEMS_PER_PROMPT: 1,
    MAX_ITEMS_PER_PROMPT: 8,
    SUMMARY_ONLY_MAX_ITEMS: 4,
    ACTIONS_FROM_SUMMARIES_MAX_ITEMS: 8,
    ACTIONS_FROM_TRANSCRIPTS_MAX_ITEMS: 4,
    DEFAULT_MAX_PACK_KB: 560,
    MIN_MAX_PACK_KB: 80,
    MAX_MAX_PACK_KB: 2048,
    PAD_SLOT_COUNT: 24,
    MAX_CHAT_CUMULATIVE_CHARS: 3400000,
    BRIEF_SUMMARY_CHAR_TARGET_MIN: 1500,
    BRIEF_SUMMARY_CHAR_TARGET_MAX: 3500,
    ANALYSIS_CHAR_TARGET_MIN: 12000,
    ANALYSIS_CHAR_TARGET_MAX: 20000,
    DETAILS_CHAR_TARGET_MIN: 12000,
    DETAILS_CHAR_TARGET_MAX: 20000,
    SUMMARY_CHAR_TARGET_MIN: 12000,
    SUMMARY_CHAR_TARGET_MAX: 20000,
    ACTIONS_CHAR_TARGET_MIN: 12000,
    ACTIONS_CHAR_TARGET_MAX: 20000,
    ROLLUP_CHAR_TARGET_MIN: 22000,
    ROLLUP_CHAR_TARGET_MAX: 34000,
    DEFAULT_COOLDOWN_SECS: 8,
    MIN_COOLDOWN_SECS: 2,
    MAX_COOLDOWN_SECS: 120,
  });

  static CHUNKING = Object.freeze({
    DEFAULT_DURATION_MINS: 30,
    MIN_DURATION_MINS: 5,
    MAX_DURATION_MINS: 60,
    DEFAULT_OVERLAP_SECS: 0.0,
    INITIAL_UI_PCT: 0.5,
    COMPLETE_UI_PCT: 99.9,
    LOG_PROGRESS_BUCKET_PCT: 20,
    AUDIO_TOKENS_PER_SECOND: 32,
    MAX_TRANSCRIPTION_CHAT_TOKENS: 600000,
    MAX_SINGLE_ITEM_CHAT_TOKENS: 550000,
    MAX_CHUNKS_PER_CHAT: 8,
    TIMESTAMP_OVERRUN_TOLERANCE_SECS: 15,
    MAX_TIMESTAMP_DRIFT_RATIO: 1.6,
  });

  static TIME = Object.freeze({
    SECONDS_PER_MINUTE: 60,
    SECONDS_PER_HOUR: 3600,
    MS_PER_SECOND: 1000,
  });

  static BINARY = Object.freeze({
    BYTES_PER_KIBIBYTE: 1024,
    BYTES_PER_MEBIBYTE: 1024 * 1024,
    BASE64_SLICE_BYTES: 0x8000,
  });

  static NETWORK = Object.freeze({
    GEMINI_HOST_LABEL: NET_PARTS.GEMINI_HOST,
    GEMINI_ORIGIN: NET_PARTS.HTTPS_SCHEME + NET_PARTS.GEMINI_HOST,
    GEMINI_DEFAULT_NEW_CHAT_URL: NET_PARTS.HTTPS_SCHEME + NET_PARTS.GEMINI_HOST + "/app",
    GEMINI_TAB_QUERY_PATTERN: NET_PARTS.HTTPS_SCHEME + NET_PARTS.GEMINI_HOST + "/*",
    BRIDGE_HOST_PORT_LABEL: NET_PARTS.LOOPBACK_HOST + ":" + NET_PARTS.BRIDGE_PORT,
    BRIDGE_BASE_URL: NET_PARTS.HTTP_SCHEME + NET_PARTS.LOOPBACK_HOST + ":" + NET_PARTS.BRIDGE_PORT,
    BRIDGE_PING_TIMEOUT_MS: 1200,
  });

  static DEFAULTS = Object.freeze({
    PROJECT_ID: "hcip",
    COLLECTION_ID: "meetings",
    TARGET_VERSION: 11,
    DEFAULT_LAYER_A_EPOCH: 1,
    DEFAULT_LAYER_B_EPOCH: 1,
    CHUNK_MODEL: "Carbon Medium",
    TARGET_MODEL: "Carbon High",
    VERIFY_ONLY_MODE: false,
    AUTO_CLEAN_CHUNKS: true,
    ATTACH_PROJECT_CONTEXT: true,
    OPEN_FRESH_CHAT_PER_ITEM_TRANSCRIPTION: true,
    OPEN_FRESH_CHAT_FOR_SYNTHESIS: false,
    PRIMARY_SPEAKERS: "Wade Holst",
    SECONDARY_SPEAKERS: "",
    DOMAIN_VOCAB: "",
    VERSION_SOURCES: Object.freeze([
      "project.json",
      "{PROJECT}_manifest.json",
      "spec/spec_manifest.json",
    ]),
    VERSION_SCAN_SUBDIRS: Object.freeze(["", "spec", "finance", "site", "grants", "tasks"]),
    LEGACY_ARCHIVE_DIRS: Object.freeze(["releases/_legacy/v{VER}", "v{VER}"]),
    COLLECTION_PROBE_SUBDIRS: Object.freeze(["meetings", "moonshots", "misc"]),
  });

  static POLLING = Object.freeze({
    NEW_CHAT_HYDRATION_WAIT_MS: 5500,
    UPLOAD_MAX_WAIT_MS: 600 * 1000,
    UPLOAD_POLL_INTERVAL_MS: 1000,
    POST_UPLOAD_READY_SETTLE_MS: 1500,
    TURN_HARD_TIMEOUT_MS: 900 * 1000,
    STREAM_STALL_TIMEOUT_MS: 300 * 1000,
    THINKING_HANG_TIMEOUT_MS: 420 * 1000,
    TURN_POLL_INTERVAL_MS: 1800,
    FFMPEG_POLL_INTERVAL_MS: 650,
    FFMPEG_MAX_WAIT_MS: 1800 * 1000,
    INTER_STEP_PAUSE_MS: 1500,
    AUTO_RETRY_DELAY_MS: 5000,
    STALL_WARNING_DISPLAY_SECS: 60,
    IDLE_TICKS_WITH_ACTION_BAR: 3,
    IDLE_TICKS_WITHOUT_ACTION_BAR: 7,
    VANISHED_STREAM_CONFIRM_TICKS: 2,
    ROLLBACK_CONFIRM_TICKS: 2,
  });

  static VALIDATION = Object.freeze({
    MIN_STREAMING_BODY_CHARS: 350,
    MIN_EXTRACTED_MARKDOWN_CHARS: 16,
    MIN_DISK_SECTION_CHARS: 40,
    MIN_SYNTHESIS_SECTION_CHARS: 200,
    MIN_TRANSCRIPT_CLEAN_BYTES: 400,
    MIN_CONVERSATION_CLEAN_BYTES: 400,
    MIN_SYNTHESIS_CLEAN_BYTES: 200,
    MIN_COMPLETE_RESPONSE_CHARS: 32,
    MIN_STALL_SALVAGE_CHARS: 600,
    MIN_RESTORED_EDITOR_ROLLBACK_CHARS: 20,
    MAX_CHUNK_CONTEXT_CHARS: 4000,
    VANISHED_STREAM_MIN_PEAK_CHARS: 1500,
    VANISHED_STREAM_DROP_FLOOR_CHARS: 200,
    CODE_BLOCK_DOMINANCE_RATIO: 0.55,
    BOUNDARY_STITCH_LINE_COUNT: 4,
    SYNTHESIS_CONT_CONTEXT_LINE_COUNT: 8,
    MAX_CONTINUATION_SUBPARTS: 4,
    INCOMPLETE_CHUNK_TRIGGER_SECS: 95,
    MIN_REMAINING_AUDIO_FOR_CONT_SECS: 75,
    SHORT_CHUNK_INTACT_MAX_DURATION_SECS: 300,
    INTACT_TRAILING_SILENCE_TOLERANCE_SECS: 240,
    SYNTHESIS_TURN_CHAR_TARGET_MIN: 24000,
    SYNTHESIS_TURN_CHAR_TARGET_MAX: 36000,
  });

  static MARKERS = Object.freeze({
    B4_FENCE: "\x60\x60\x60\x60",
    B5_FENCE: "\x60\x60\x60\x60\x60",
    ANALYSIS_SPLIT: "<!-- === AUDIOX_ANALYSIS_SPLIT === -->",
    DETAILS_SPLIT: "<!-- === AUDIOX_DETAILS_SPLIT === -->",
    ACTIONS_SPLIT: "<!-- === AUDIOX_ACTIONS_SPLIT === -->",
    EXEC_SPLIT: "<!-- === AUDIOX_EXEC_SUMMARY_SPLIT === -->",
    CONTEXT_PROPOSED_OPEN: "[CONTEXT_PROPOSED]",
    CONTEXT_PROPOSED_CLOSE: "[/CONTEXT_PROPOSED]",
    ITEM_CONTEXT_START: "<!-- === AUDIOX_ITEM_CONTEXT_START === -->",
    ITEM_CONTEXT_END: "<!-- === AUDIOX_ITEM_CONTEXT_END === -->",
    ITEM_CONTEXT_HEADING: "# Authoritative User-Provided Context (context.md)",
    VERBATIM_MASTER_HEADING: "# Verbatim Master Transcript",
    CANARY_OVERFLOW: "OVERFLOW_CONTINUE",
    CANARY_SYNTHESIS_INTACT: "SYNTHESIS_INTACT",
    CANARY_BATCH_INTACT: "BATCH_SYNTHESIS_INTACT",
    CANARY_ROLLUP_INTACT: "ROLLUP_SYNTHESIS_INTACT",
    CANARY_TURN1_COMPACTED: "TURN1_COMPACTED",
    CANARY_ATTACHMENT_TRUNCATED: "ATTACHMENT_TRUNCATED",
  });

  /** Formats a generic versioned Markdown filename such as details_v11.md or actions_v11.md. */
  static formatVersionedFilename(stem, version) {
    const cleanStem = String(stem || AudioxConfig.FILES.LAYER_B_STEM).trim();
    const verInt = Math.max(1, parseInt(version, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    return cleanStem + "_v" + verInt + ".md";
  }

  /** Formats details_v{VER}.md when version is given, or unversioned details.md. */
  static formatDetailsFilename(version = null, opts = {}) {
    if (version === null || version === undefined || (opts && opts.unversioned)) {
      return AudioxConfig.FILES.DETAILS_MD;
    }
    return AudioxConfig.formatVersionedFilename(AudioxConfig.FILES.LAYER_B_STEM, version);
  }

  /** Formats unversioned details.md or scoped details-{scope}.md filename. */
  static formatUnversionedDetailsFilename(scope = "") {
    const clean = String(scope || "")
      .trim()
      .replace(/^details-+/i, "")
      .replace(/\.md$/i, "")
      .replace(/[^A-Za-z0-9_-]+/g, "-")
      .replace(/^-+|-+$/g, "");
    return clean ? `${AudioxConfig.FILES.LAYER_B_STEM}-${clean}.md` : AudioxConfig.FILES.DETAILS_MD;
  }

  /** Formats unversioned details-{scope}.md (or versioned _v{VER}.md when requested). */
  static formatRollupDetailsFilename(scope = "rollup", version = null, opts = {}) {
    const base = AudioxConfig.formatUnversionedDetailsFilename(scope || "rollup").replace(
      /\.md$/i,
      ""
    );
    if (opts && opts.versioned) {
      const verInt = Math.max(1, parseInt(version, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
      return `${base}_v${verInt}.md`;
    }
    return `${base}.md`;
  }

  /** Formats synthesis.partial.md (unversioned) or synthesis_v{VER}.partial.md. */
  static formatSynthesisPartialFilename(version = null, opts = {}) {
    if (version === null || version === undefined || (opts && opts.unversioned)) {
      return AudioxConfig.FILES.SYNTHESIS_PARTIAL_MD;
    }
    const verInt = Math.max(1, parseInt(version, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    return `synthesis_v${verInt}.partial.md`;
  }

  /** Formats synthesis_resume_bundle.md or synthesis_resume_bundle_v{VER}.md. */
  static formatResumeBundleFilename(version = null, opts = {}) {
    if (version === null || version === undefined || (opts && opts.unversioned)) {
      return AudioxConfig.FILES.SYNTHESIS_RESUME_BUNDLE_MD;
    }
    const verInt = Math.max(1, parseInt(version, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    return `synthesis_resume_bundle_v${verInt}.md`;
  }

  /** Clamps itemsPerPrompt against the per-mode batch packing ceiling. */
  static resolveMaxItemsForBatchMode(
    itemsPerPrompt,
    batchMode = BATCH_MODE.FULL_SUMMARY_AND_ACTIONS
  ) {
    const clamped = Math.max(
      AudioxConfig.BATCH.MIN_ITEMS_PER_PROMPT,
      Math.min(
        AudioxConfig.BATCH.MAX_ITEMS_PER_PROMPT,
        parseInt(itemsPerPrompt, 10) || AudioxConfig.BATCH.DEFAULT_ITEMS_PER_PROMPT
      )
    );
    if (batchMode === BATCH_MODE.SUMMARIES_ONLY) {
      return Math.min(clamped, AudioxConfig.BATCH.SUMMARY_ONLY_MAX_ITEMS);
    }
    if (batchMode === BATCH_MODE.ACTIONS_FROM_TRANSCRIPTS) {
      return Math.min(clamped, AudioxConfig.BATCH.ACTIONS_FROM_TRANSCRIPTS_MAX_ITEMS);
    }
    if (batchMode === BATCH_MODE.ACTIONS_FROM_SUMMARIES) {
      return Math.min(clamped, AudioxConfig.BATCH.ACTIONS_FROM_SUMMARIES_MAX_ITEMS);
    }
    return clamped;
  }

  /** Merges speaker and domain vocabulary defaults from raw audiox JSON configuration. */
  static mergeDirectoryContext(rawJsonObj) {
    if (!rawJsonObj || typeof rawJsonObj !== "object") {
      return {
        primarySpeakers: AudioxConfig.DEFAULTS.PRIMARY_SPEAKERS,
        secondarySpeakers: AudioxConfig.DEFAULTS.SECONDARY_SPEAKERS,
        domainVocab: AudioxConfig.DEFAULTS.DOMAIN_VOCAB,
        targetModel: AudioxConfig.DEFAULTS.TARGET_MODEL,
        chunkModel: AudioxConfig.DEFAULTS.CHUNK_MODEL,
      };
    }
    const defaultsNode =
      rawJsonObj.defaults && typeof rawJsonObj.defaults === "object"
        ? rawJsonObj.defaults
        : rawJsonObj;
    const rawVocab = defaultsNode.domainVocab ?? rawJsonObj.domainVocab;
    const vocab = Array.isArray(rawVocab)
      ? rawVocab.join(", ")
      : String(rawVocab || AudioxConfig.DEFAULTS.DOMAIN_VOCAB);
    return {
      primarySpeakers: String(
        defaultsNode.primarySpeakers ||
          rawJsonObj.primarySpeakers ||
          AudioxConfig.DEFAULTS.PRIMARY_SPEAKERS
      ),
      secondarySpeakers: String(
        defaultsNode.secondarySpeakers ??
          rawJsonObj.secondarySpeakers ??
          AudioxConfig.DEFAULTS.SECONDARY_SPEAKERS
      ),
      domainVocab: vocab,
      targetModel: String(rawJsonObj.targetModel || AudioxConfig.DEFAULTS.TARGET_MODEL),
      chunkModel: String(
        rawJsonObj.defaultChunkModel || rawJsonObj.chunkModel || AudioxConfig.DEFAULTS.CHUNK_MODEL
      ),
    };
  }

  /** Normalizes a string or object contextAttachment entry into multi-candidate form. */
  static normalizeContextAttachmentSpec(rawEntry) {
    if (typeof rawEntry === "string") {
      const clean = rawEntry.trim();
      return clean
        ? { id: "", pattern: clean, candidates: [clean], required: false, sameVersionOnly: false }
        : null;
    }
    if (!rawJsonObjIsObject(rawEntry)) return null;
    const rawList = Array.isArray(rawEntry.candidates)
      ? rawEntry.candidates
      : Array.isArray(rawEntry.patterns)
      ? rawEntry.patterns
      : [];
    const candidates = [];
    for (const item of rawList) {
      const s = String(item || "").trim();
      if (s && !candidates.includes(s)) candidates.push(s);
    }
    const single = String(rawEntry.pattern || "").trim();
    if (single && !candidates.includes(single)) candidates.unshift(single);
    if (candidates.length === 0) return null;
    return {
      id: String(rawEntry.id || "").trim(),
      pattern: candidates[0],
      candidates,
      required: Boolean(rawEntry.required),
      sameVersionOnly: Boolean(rawEntry.sameVersionOnly),
    };
  }

  /** Normalizes audiox_project.json including versionSources, candidates, and profiles. */
  static normalizeProjectConfig(rawObj, fallbackProjectId = AudioxConfig.DEFAULTS.PROJECT_ID) {
    const src = rawJsonObjIsObject(rawObj) ? rawObj : {};
    const projId = String(src.projectId || fallbackProjectId || AudioxConfig.DEFAULTS.PROJECT_ID).trim();
    const ctxMerged = AudioxConfig.mergeDirectoryContext(src);

    const profiles = {
      meeting: { ...AudioxConfig.PROFILES.meeting },
      external_digest: { ...AudioxConfig.PROFILES.external_digest },
    };
    if (src.profiles && typeof src.profiles === "object") {
      for (const [pKey, pVal] of Object.entries(src.profiles)) {
        if (!pVal || typeof pVal !== "object") continue;
        const base = profiles[pKey] || AudioxConfig.PROFILES.external_digest;
        profiles[pKey] = {
          id: pKey,
          label: String(pVal.label || base.label),
          chunkModel: String(pVal.chunkModel || base.chunkModel),
          synthesisModel: String(pVal.synthesisModel || base.synthesisModel),
          targetCharsMin: Number(pVal.targetCharsMin) || base.targetCharsMin,
          targetCharsMax: Number(pVal.targetCharsMax) || base.targetCharsMax,
        };
      }
    }

    const collections = {};
    const rawCols = src.collections && typeof src.collections === "object" ? src.collections : {};
    for (const [cSlug, cVal] of Object.entries(rawCols)) {
      if (!cVal || typeof cVal !== "object") continue;
      const profKey = String(
        cVal.profile || (cSlug === "meetings" ? "meeting" : "external_digest")
      );
      collections[cSlug] = {
        slug: cSlug,
        label: String(cVal.label || cSlug),
        profile: profiles[profKey] ? profKey : "external_digest",
        includeInMeetingsBundle:
          cVal.includeInMeetingsBundle !== undefined
            ? Boolean(cVal.includeInMeetingsBundle)
            : cSlug === "meetings",
      };
    }
    const defaultCol = AudioxConfig.DEFAULTS.COLLECTION_ID;
    if (!collections[defaultCol]) {
      collections[defaultCol] = {
        slug: defaultCol,
        label: "Recorded Meetings & Vendor Calls",
        profile: "meeting",
        includeInMeetingsBundle: true,
      };
    }

    const rawAtts = Array.isArray(src.contextAttachments) ? src.contextAttachments : [];
    const contextAttachments = rawAtts
      .map((a) => AudioxConfig.normalizeContextAttachmentSpec(a))
      .filter(Boolean);

    const normList = (arr, fallbackArr) => {
      const list = Array.isArray(arr) ? arr.map((x) => String(x ?? "").trim()) : [];
      return list.length > 0 ? list : Array.from(fallbackArr);
    };
    const rawDefVer = parseInt(src.defaultTargetVersion, 10);
    const defaultTargetVersion =
      Number.isFinite(rawDefVer) && rawDefVer > 0
        ? rawDefVer
        : AudioxConfig.DEFAULTS.TARGET_VERSION;

    return {
      schemaVersion: Number(src.schemaVersion) || 3,
      projectId: projId,
      projectLabel: String(src.projectLabel || projId.toUpperCase()),
      versionDetectPrefix: String(src.versionDetectPrefix || projId + "_"),
      defaultTargetVersion,
      defaultChunkModel: ctxMerged.chunkModel,
      primerAttachment: String(src.primerAttachment || "").trim(),
      versionSources: normList(src.versionSources, AudioxConfig.DEFAULTS.VERSION_SOURCES),
      versionScanSubdirs: normList(
        src.versionScanSubdirs,
        AudioxConfig.DEFAULTS.VERSION_SCAN_SUBDIRS
      ),
      legacyArchiveDirs: normList(
        src.legacyArchiveDirs,
        AudioxConfig.DEFAULTS.LEGACY_ARCHIVE_DIRS
      ),
      defaults: {
        primarySpeakers: ctxMerged.primarySpeakers,
        secondarySpeakers: ctxMerged.secondarySpeakers,
        domainVocab: ctxMerged.domainVocab,
      },
      contextAttachments,
      profiles,
      collections,
    };
  }
}
