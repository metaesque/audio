import { PromptCatalog } from "../core/prompts/PromptCatalog.js";

/**
 * Schema constants, zero-backtick prompt builder, and fault-tolerant line-by-line
 * sanitizer for v2.9 / v1.3 7-kind MECE [RECORDS_JSONL] streams.
 */

const BLOCK_RE = /\[RECORDS_JSONL\]([\s\S]*?)\[\/RECORDS_JSONL\]/gi;
const INNER_FENCE_RE = /^\s*\x60{3,}[A-Za-z0-9_-]*\s*\n([\s\S]*?)\n\s*\x60{3,}\s*$/;
const DO_NOT_INGEST_RE = /DO[\s_-]*NOT[\s_-]*INGEST/i;
const VALID_SLUG_CHARS_RE = /^[a-z0-9_]+$/;

/** Validates and sanitizes 7-kind [RECORDS_JSONL] streams against the 24-slug HCIP taxonomy. */
export class RecordsJsonlSanitizer {
  static BLOCK_OPEN = "[RECORDS_JSONL]";
  static BLOCK_CLOSE = "[/RECORDS_JSONL]";

  static CANONICAL_TOPIC_SLUGS = Object.freeze([
    "compute_pod_and_gpus",
    "tenant_sla_and_offtake",
    "chp_and_fuel",
    "solar_and_bess",
    "switchgear_800v_and_grid",
    "wan_fiber_and_cyber",
    "greenhouse_and_thermal",
    "water_ro_and_pond",
    "site_cad_and_civil",
    "buildings_headhouse_and_septic",
    "wind_and_expansion",
    "minute_books_and_abca",
    "family_governance_and_estate",
    "tax_cca_and_itc",
    "capital_stack_and_securities",
    "banking_debt_and_insurance",
    "grants_era_aafc_and_tier",
    "municipal_md_brid_and_permits",
    "community_hsga_and_pr",
    "sister_sites_and_consortium",
    "staffing_and_yard_ops",
    "ops_playbook_and_traps",
    "hays75_and_local_ecosystem",
    "metaclaw_tooling",
  ]);

  static RECORD_KINDS = Object.freeze([
    "FACT",
    "QUOTE",
    "PERSON",
    "DEPENDENCY",
    "QA",
    "ISSUE",
    "TICKLER",
    "MEM",
    "STORY",
  ]);

  static PRIVACY_TIERS = Object.freeze(["public", "trusted", "private"]);

  static MEM_SCOPES = Object.freeze(["user", "workspace", "project"]);

  static MEM_CATEGORIES = Object.freeze([
    "notation",
    "preference",
    "mental_model",
    "biography",
    "relationship",
    "architecture",
  ]);

  static STORY_CATEGORIES = Object.freeze([
    "biography",
    "relationship",
    "mental_model",
    "architecture",
  ]);

  static FACT_STATUSES = Object.freeze([
    "VERIFIED_FACT",
    "LOCKED_DECISION",
    "PRACTITIONER_TRUTH",
    "OPEN_HYPOTHESIS",
    "REJECTED_OFF_RAILS",
  ]);

  static ISSUE_SUBKINDS = Object.freeze(["BUG", "FEATURE", "SPEC_GAP", "ACTION_TASK"]);

  static ISSUE_DISPOSITIONS = Object.freeze([
    "FIXED_ON_DISK",
    "FIXED_IN_PROSE_ONLY",
    "BACKLOGGED",
    "OPEN_UNADDRESSED",
    "REJECTED_BY_USER",
  ]);

  static QA_STATUSES = Object.freeze([
    "ANSWERED_AND_PERSISTED",
    "ANSWERED_IN_PROSE",
    "PARTIAL",
    "UNANSWERED",
  ]);

  /** Builds zero-backtick 9-kind [RECORDS_JSONL] schema rules via catalog. */
  static buildPromptSchemaInstructions(opts = {}) {
    const isLayerB = String(opts.layer || "A").toUpperCase() === "B";
    const verInt = Math.max(1, parseInt(opts.verInt, 10) || 12);
    const proj = String(opts.projectLabel || "HCIP").trim() || "HCIP";
    const visTiers = RecordsJsonlSanitizer.PRIVACY_TIERS.join(" | ");
    const lead = isLayerB
      ? `     - **${proj} v${verInt}-reconciled 9-Kind MECE Stream (${visTiers}):**`
      : `     - **Layer-A 9-Kind MECE Stream (${visTiers}):**`;
    const s9 = PromptCatalog.getTemplate("schema_records_jsonl_9kind", { bucket: "snippets" }).trim();
    const sPms = PromptCatalog.getTemplate("schema_person_mem_story", { bucket: "snippets" }).trim();
    const topKey = String(opts.topicsSnippet || "schema_topics_default_24").trim();
    const rawTop = PromptCatalog.getTemplate(topKey, { bucket: "snippets", strict: false });
    const sTop = (
      rawTop || `Topics (unclassified.X, unclassified_reason; 0 other):\n${RecordsJsonlSanitizer.CANONICAL_TOPIC_SLUGS.join("|")}`
    ).trim();
    return [lead, s9, sPms, sTop].join("\n").replace(/\u2014/g, "-");
  }

  /** Normalizes a privacy tier label into 'public', 'trusted', or 'private'. */
  static normalizePrivacyTier(rawTier) {
    const clean = String(rawTier ?? "").toLowerCase().trim();
    if (!clean) return "";
    if (clean === "public" || clean === "pub" || clean === "shared" || clean === "open") {
      return "public";
    }
    if (
      clean === "trusted" ||
      clean.startsWith("trust") ||
      clean === "cofounder" ||
      clean === "family" ||
      clean === "team" ||
      clean === "advisor"
    ) {
      return "trusted";
    }
    return "private";
  }

  static _toSnakeSlug(rawVal, fallback = "") {
    return (
      String(rawVal || "")
        .toLowerCase()
        .replace(/[^a-z0-9_]+/g, "_")
        .replace(/^_+|_+$/g, "")
        .slice(0, 64) || fallback
    );
  }

  /** Normalizes PERSON slug, 3-tier vis, basis/by, and 1-token acquaintance fields. */
  static normalizePersonRecord(out) {
    out.person = RecordsJsonlSanitizer._toSnakeSlug(out.person || out.name, "unknown_person");
    delete out.name;

    const keyAliases = [
      ["privacy_tier", "vis"],
      ["visibility", "vis"],
      ["reported_by", "by"],
      ["skills_and_domain", "skills"],
      ["mental_model_and_framing", "frame"],
      ["communication_and_style", "style"],
      ["motivators_and_sensitivities", "triggers"],
    ];
    for (const [oldK, newK] of keyAliases) {
      if (out[oldK] !== undefined) {
        if (!out[newK]) out[newK] = out[oldK];
        delete out[oldK];
      }
    }

    if (out.vis !== undefined) {
      const tier = RecordsJsonlSanitizer.normalizePrivacyTier(out.vis);
      if (tier) out.vis = tier;
      else delete out.vis;
    }

    if (out.basis !== undefined) {
      const b = String(out.basis || "").toLowerCase().trim();
      if (!b) delete out.basis;
      else if (b.startsWith("self")) out.basis = "self";
      else if (b === "reported" || b === "hearsay" || b.includes("third") || b === "3party") {
        out.basis = "reported";
      } else {
        out.basis = "direct";
      }
    }

    if (out.by !== undefined) {
      const cleanBy = RecordsJsonlSanitizer._toSnakeSlug(out.by);
      if (cleanBy) out.by = cleanBy;
      else delete out.by;
    }
    if (out.basis === "reported" && !out.by) {
      out.by = "unspecified_speaker";
    }

    for (const optKey of ["skills", "frame", "style", "triggers", "role_context", "detail"]) {
      if (out[optKey] !== undefined && !String(out[optKey]).trim()) {
        delete out[optKey];
      }
    }

    if (out.open_asks !== undefined) {
      const rawAsks = Array.isArray(out.open_asks)
        ? out.open_asks
        : out.open_asks
        ? [String(out.open_asks)]
        : [];
      out.open_asks = rawAsks.map((a) => String(a || "").trim()).filter(Boolean);
    }
    return out;
  }

  /** Normalizes a MEM or STORY record for durable MemoryStore and Story Weaver ingestion. */
  static normalizeMemOrStoryRecord(out, kindUpper = "MEM") {
    const isStory = kindUpper === "STORY";
    const rawScope = String(out.scope || "user").toLowerCase().trim();
    out.scope = RecordsJsonlSanitizer.MEM_SCOPES.includes(rawScope) ? rawScope : "user";

    const allowedCats = isStory
      ? RecordsJsonlSanitizer.STORY_CATEGORIES
      : RecordsJsonlSanitizer.MEM_CATEGORIES;
    const defaultCat = isStory ? "biography" : "mental_model";
    const rawCat = String(out.category || defaultCat)
      .toLowerCase()
      .replace(/[^a-z0-9_]+/g, "_")
      .replace(/^_+|_+$/g, "");
    out.category = allowedCats.includes(rawCat) ? rawCat : defaultCat;

    const summaryStr = String(out.summary || out.fact || "").trim();
    const detailsStr = String(out.details || out.detail || summaryStr).trim();
    delete out.fact;
    delete out.detail;
    out.summary = summaryStr || detailsStr;
    out.details = detailsStr || out.summary;
    if (!out.summary) return null;

    const rawSlug = isStory
      ? out.story_slug || out.slug || out.mem_id || out.summary
      : out.slug || out.story_slug || out.mem_id || out.summary;
    const cleanSlug = RecordsJsonlSanitizer._toSnakeSlug(rawSlug);
    if (!cleanSlug) return null;
    delete out.mem_id;

    if (isStory) {
      out.story_slug = cleanSlug;
      delete out.slug;
    } else {
      out.slug = cleanSlug;
      delete out.story_slug;
      out.supersedes = out.supersedes ? RecordsJsonlSanitizer._toSnakeSlug(out.supersedes) : "";
    }

    const srcRef = String(out.source_ref || out.source || "").trim();
    delete out.source;
    if (srcRef) out.source_ref = srcRef;

    const recAt = String(out.recorded_at || out.date || "").trim();
    delete out.date;
    if (recAt) out.recorded_at = recAt;

    const rawTier = out.privacy_tier !== undefined ? out.privacy_tier : out.vis;
    delete out.vis;
    if (rawTier !== undefined) {
      const tier = RecordsJsonlSanitizer.normalizePrivacyTier(rawTier);
      if (tier) out.privacy_tier = tier;
      else delete out.privacy_tier;
    }

    if (out.topic !== undefined) {
      if (String(out.topic).trim()) {
        const normTop = RecordsJsonlSanitizer.normalizeTopicField(
          out.topic,
          out.unclassified_reason
        );
        out.topic = normTop.topic;
        if (normTop.topic.startsWith("unclassified.")) {
          out.unclassified_reason = normTop.unclassifiedReason;
        } else {
          delete out.unclassified_reason;
        }
      } else {
        delete out.topic;
        delete out.unclassified_reason;
      }
    }
    return out;
  }

  /** Scrubs founder middle name, inline backticks, and raw currency symbols from scalar text. */
  static scrubText(rawStr = "") {
    const middleNameRe = new RegExp("Wade " + "Martin " + "Holst", "g");
    const amtPat = "(\\d(?:[\\d,]*\\d)?(?:\\.\\d+)?(?:\\s*[kKmMbB])?)";
    const caRe = new RegExp("\\b(?:CA|C)\\x24\\s*" + amtPat, "g");
    const usRe = new RegExp("\\bUS\\x24\\s*" + amtPat, "g");
    const codeSuffixRe = new RegExp("\\x24\\s*" + amtPat + "\\s*(USD|CAD)\\b", "gi");
    const bareUsdRe = new RegExp("\\x24\\s*" + amtPat, "g");
    const eurAmtRe = new RegExp("\\u20ac\\s*" + amtPat, "g");
    const gbpAmtRe = new RegExp("\\u00a3\\s*" + amtPat, "g");

    return String(rawStr || "")
      .replace(/\x60/g, "")
      .replace(middleNameRe, "Wade Holst")
      .replace(caRe, (_m, amt) => amt + " CAD")
      .replace(usRe, (_m, amt) => amt + " USD")
      .replace(codeSuffixRe, (_m, amt, code) => amt + " " + String(code).toUpperCase())
      .replace(bareUsdRe, (_m, amt) => amt + " USD")
      .replace(/\x24/g, "USD ")
      .replace(eurAmtRe, (_m, amt) => amt + " EUR")
      .replace(gbpAmtRe, (_m, amt) => amt + " GBP")
      .replace(/\u20ac/g, "EUR ")
      .replace(/\u00a3/g, "GBP ");
  }

  /** Normalizes a topic slug against the 24 canonical slugs and bans bare 'other'. */
  static normalizeTopicField(rawTopic, rawReason = "") {
    const canonicalSet = new Set(RecordsJsonlSanitizer.CANONICAL_TOPIC_SLUGS);
    const cleaned = String(rawTopic || "")
      .toLowerCase()
      .replace(/[^a-z0-9_.]+/g, "_")
      .replace(/^_+|_+$/g, "");

    if (canonicalSet.has(cleaned)) {
      return { topic: cleaned, unclassifiedReason: "" };
    }
    if (cleaned.startsWith("unclassified.")) {
      const sub = cleaned
        .slice("unclassified.".length)
        .replace(/[^a-z0-9_]+/g, "_")
        .replace(/^_+|_+$/g, "");
      const safeSub = sub && sub !== "other" && VALID_SLUG_CHARS_RE.test(sub) ? sub : "unspecified";
      const reason =
        RecordsJsonlSanitizer.scrubText(rawReason).trim() ||
        "Coerced unclassified topic missing explicit unclassified_reason.";
      return { topic: "unclassified." + safeSub, unclassifiedReason: reason };
    }
    const fallbackSub =
      !cleaned || cleaned === "other" ? "unspecified" : cleaned.replace(/\./g, "_");
    const reason =
      RecordsJsonlSanitizer.scrubText(rawReason).trim() ||
      "Auto-coerced non-canonical topic '" + (cleaned || "other") + "' into unclassified namespace.";
    return { topic: "unclassified." + fallbackSub, unclassifiedReason: reason };
  }

  /** Sanitizes one parsed JSONL record object, returning null if quarantined or invalid. */
  static sanitizeSingleRecord(rawObj) {
    if (!rawObj || typeof rawObj !== "object" || Array.isArray(rawObj)) return null;
    if (DO_NOT_INGEST_RE.test(JSON.stringify(rawObj))) return null;

    const cleanVal = (v) => {
      if (typeof v === "string") return RecordsJsonlSanitizer.scrubText(v).replace(/\s+/g, " ").trim();
      if (Array.isArray(v)) return v.map((x) => cleanVal(x)).filter((x) => x !== "" && x !== null);
      if (v && typeof v === "object") {
        const sub = {};
        for (const [k, sv] of Object.entries(v)) {
          const ck = String(k).replace(/\x60/g, "").trim();
          if (ck) sub[ck] = cleanVal(sv);
        }
        return sub;
      }
      return v;
    };

    const out = cleanVal(rawObj);
    const kindUpper = String(out.kind || "FACT").toUpperCase().trim();
    if (!RecordsJsonlSanitizer.RECORD_KINDS.includes(kindUpper)) return null;
    out.kind = kindUpper;

    if (kindUpper === "PERSON") {
      return RecordsJsonlSanitizer.normalizePersonRecord(out);
    }
    if (kindUpper === "MEM" || kindUpper === "STORY") {
      return RecordsJsonlSanitizer.normalizeMemOrStoryRecord(out, kindUpper);
    }

    if (out.vis !== undefined) {
      const tier = RecordsJsonlSanitizer.normalizePrivacyTier(out.vis);
      if (tier) out.vis = tier;
      else delete out.vis;
    }

    const defaultTopic = kindUpper === "ISSUE" ? "metaclaw_tooling" : out.topic;
    const { topic, unclassifiedReason } = RecordsJsonlSanitizer.normalizeTopicField(
      defaultTopic,
      out.unclassified_reason
    );
    out.topic = topic;
    if (topic.startsWith("unclassified.")) out.unclassified_reason = unclassifiedReason;
    else delete out.unclassified_reason;

    const canonicalSet = new Set(RecordsJsonlSanitizer.CANONICAL_TOPIC_SLUGS);
    if (Array.isArray(out.secondary_topics)) {
      out.secondary_topics = out.secondary_topics
        .map((s) => String(s || "").toLowerCase().trim())
        .filter((s) => canonicalSet.has(s) && s !== out.topic)
        .slice(0, 2);
    }
    if (Array.isArray(out.impacted_topics)) {
      out.impacted_topics = out.impacted_topics
        .map((s) => String(s || "").toLowerCase().trim())
        .filter((s) => canonicalSet.has(s));
    }
    if (kindUpper === "ISSUE") {
      const sk = String(out.subkind || "BUG").toUpperCase().trim();
      out.subkind = RecordsJsonlSanitizer.ISSUE_SUBKINDS.includes(sk) ? sk : "FEATURE";
      out.project = String(out.project || "hcip").toLowerCase().replace(/[^a-z0-9_-]+/g, "") || "hcip";
    } else if (kindUpper === "QA") {
      const qs = String(out.resolution_status || "ANSWERED_IN_PROSE").toUpperCase().trim();
      out.resolution_status = RecordsJsonlSanitizer.QA_STATUSES.includes(qs) ? qs : "ANSWERED_IN_PROSE";
    }
    return out;
  }

  /** Fault-tolerantly sanitizes all [RECORDS_JSONL] blocks into canonical 1-object-per-line JSONL. */
  static sanitizeRecordsJsonlBlocks(markdownText = "") {
    return String(markdownText || "").replace(BLOCK_RE, (_full, rawInner) => {
      let body = String(rawInner || "").trim();
      const mFence = body.match(INNER_FENCE_RE);
      if (mFence) body = mFence[1].trim();

      const validLines = [];
      const pushCandidate = (obj) => {
        const sanitized = RecordsJsonlSanitizer.sanitizeSingleRecord(obj);
        if (sanitized) validLines.push(JSON.stringify(sanitized));
      };

      if (body.startsWith("[") && body.endsWith("]")) {
        try {
          const arr = JSON.parse(RecordsJsonlSanitizer.scrubText(body).replace(/,\s*([\]}])/g, "$1"));
          if (Array.isArray(arr)) {
            arr.forEach(pushCandidate);
            return (
              RecordsJsonlSanitizer.BLOCK_OPEN +
              "\n" +
              validLines.join("\n") +
              (validLines.length ? "\n" : "") +
              RecordsJsonlSanitizer.BLOCK_CLOSE
            );
          }
        } catch (_) {}
      }

      for (const rawLine of body.split(/\r?\n/)) {
        let ln = rawLine.trim().replace(/,+$/, "");
        if (!ln || ln === "[" || ln === "]") continue;
        const firstBrace = ln.indexOf("{");
        const lastBrace = ln.lastIndexOf("}");
        if (firstBrace === -1 || lastBrace <= firstBrace) continue;
        ln = RecordsJsonlSanitizer.scrubText(ln.slice(firstBrace, lastBrace + 1)).replace(
          /,\s*([\]}])/g,
          "$1"
        );
        try {
          pushCandidate(JSON.parse(ln));
        } catch (_) {}
      }

      return (
        RecordsJsonlSanitizer.BLOCK_OPEN +
        "\n" +
        validLines.join("\n") +
        (validLines.length ? "\n" : "") +
        RecordsJsonlSanitizer.BLOCK_CLOSE
      );
    });
  }

  /** Scrubs inline backticks, middle name, and [RECORDS_JSONL] inside Layer A summary.md text. */
  static sanitizeSummaryMarkdown(markdownText = "") {
    const middleNameRe = new RegExp("Wade " + "Martin " + "Holst", "g");
    const withJsonl = RecordsJsonlSanitizer.sanitizeRecordsJsonlBlocks(String(markdownText || ""));
    return withJsonl
      .replace(middleNameRe, "Wade Holst")
      .replace(/(?<!\x60)\x60(?!\x60)([^\x60\n]+)(?<!\x60)\x60(?!\x60)/g, "$1")
      .trim();
  }
}
