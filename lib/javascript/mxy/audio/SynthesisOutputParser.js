/**
 * Collaborator classifying, sanitizing, splitting, and epoch-stamping 5-file
 * synthesis outputs (analysis.md, zero-JSONL summary.md, details.md, rollups).
 */

import { AudioxConfig } from "./AudioxConfig.js";
import { ChunkMetadataParser } from "./ChunkMetadataParser.js";
import { LayerEpochStamper } from "./LayerEpochStamper.js";
import { RecordsJsonlSanitizer } from "./RecordsJsonlSanitizer.js";

const FILE_OPEN_RE = /^\[FILE:([^\]]+)\]\s*$/i;
const FILE_CLOSE_RE = /^\[\/FILE(?::([^\]]+))?\]\s*$/i;
const PROPOSED_CTX_BLOCK_RE = /\[CONTEXT_PROPOSED\]([\s\S]*?)\[\/CONTEXT_PROPOSED\]/gi;
const INDEX_JSON_BLOCK_RE = /\[(QA_INDEX|CHAT_GEMS_INDEX)\]([\s\S]*?)\[\/\1\]/gi;
const STRIP_ALL_BLOCKS_RE =
  /\[(?:RECORDS_JSONL|QA_INDEX|CHAT_GEMS_INDEX)\][\s\S]*?\[\/(?:RECORDS_JSONL|QA_INDEX|CHAT_GEMS_INDEX)\]/gi;
const RAW_JSONL_KIND_LINE_RE = /^\s*\{\s*"kind"\s*:\s*"[A-Z_]+"[\s\S]*\}\s*$/gm;
const INNER_FENCE_STRIP_RE = /^\s*\x60{3,}[A-Za-z0-9_-]*\s*\n([\s\S]*?)\n\s*\x60{3,}\s*$/;
const MIN_BRIEF_CHARS = 80;

/** Parses, scrubs, and stamps 5-file synthesis and rollup Markdown blocks. */
export class SynthesisOutputParser {
  /** Classifies a FILE leaf into analysis, summary, details, actions, or context. */
  static classifyArtifactLeaf(leafFilename, targetVersion) {
    const leaf = String(leafFilename || "").trim().toLowerCase();
    const verInt = Math.max(
      1,
      parseInt(targetVersion, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION
    );
    if (leaf === "analysis.md") return "analysis";
    if (leaf === "summary.md") return "summary";
    if (
      leaf === "details.md" ||
      leaf === `details_v${verInt}.md` ||
      new RegExp(`^details-[a-z0-9_-]+(?:_v${verInt})?\\.md$`, "i").test(leaf)
    ) {
      return "details";
    }
    if (
      leaf === "actions.md" ||
      leaf === `actions_v${verInt}.md` ||
      new RegExp(`^actions-[a-z0-9_-]+(?:_v${verInt})?\\.md$`, "i").test(leaf)
    ) {
      return "actions";
    }
    if (leaf === "context.proposed.md") return "context_proposed";
    return null;
  }

  /** Scrubs backticks, middle name, and currency symbols into ISO text codes. */
  static scrubFounderAndCurrencyText(rawStr = "") {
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

  static _sanitizeJsonValueRecursive(val) {
    if (typeof val === "string") {
      return SynthesisOutputParser.scrubFounderAndCurrencyText(val).replace(/\s+/g, " ").trim();
    }
    if (Array.isArray(val)) {
      return val.map((item) => SynthesisOutputParser._sanitizeJsonValueRecursive(item));
    }
    if (val && typeof val === "object") {
      const cleanedObj = {};
      for (const [k, v] of Object.entries(val)) {
        const cleanKey = String(k).replace(/\x60/g, "").trim();
        if (cleanKey) cleanedObj[cleanKey] = SynthesisOutputParser._sanitizeJsonValueRecursive(v);
      }
      return cleanedObj;
    }
    return val;
  }

  /** Strips accidental JSONL/index blocks and backticks from zero-JSONL briefs. */
  static sanitizeZeroJsonlBrief(markdownText = "") {
    const middleNameRe = new RegExp("Wade " + "Martin " + "Holst", "g");
    const stripped = String(markdownText || "")
      .replace(STRIP_ALL_BLOCKS_RE, "")
      .replace(RAW_JSONL_KIND_LINE_RE, "")
      .replace(/\x60/g, "")
      .replace(middleNameRe, "Wade Holst");
    return RecordsJsonlSanitizer.scrubText(stripped)
      .replace(/\n{3,}/g, "\n\n")
      .trim();
  }

  /** Extracts and removes optional CONTEXT_PROPOSED blocks from Markdown text. */
  static extractProposedContextBlock(markdownText = "") {
    const proposals = [];
    const middleNameRe = new RegExp("Wade " + "Martin " + "Holst", "g");
    const cleanedMarkdown = String(markdownText || "")
      .replace(PROPOSED_CTX_BLOCK_RE, (_full, inner) => {
        const cleanInner = String(inner || "")
          .replace(INNER_FENCE_STRIP_RE, (_fm, body) => body)
          .replace(/\x60/g, "")
          .replace(middleNameRe, "Wade Holst")
          .trim();
        if (cleanInner) proposals.push(cleanInner);
        return "";
      })
      .replace(/\n{3,}/g, "\n\n")
      .trim();
    return {
      cleanedMarkdown,
      proposedContextMd: proposals.join("\n\n").trim(),
    };
  }

  /** Sanitizes RECORDS_JSONL, QA_INDEX, and CHAT_GEMS_INDEX into clean JSON. */
  static sanitizeQaIndexBlocks(markdownText = "") {
    const withRecords = RecordsJsonlSanitizer.sanitizeRecordsJsonlBlocks(String(markdownText || ""));
    return withRecords.replace(INDEX_JSON_BLOCK_RE, (_full, tagUpper, rawInner) => {
      const tag = String(tagUpper).toUpperCase();
      let candidate = String(rawInner || "").trim();
      const mFence = candidate.match(INNER_FENCE_STRIP_RE);
      if (mFence) candidate = mFence[1].trim();

      let preCleaned = SynthesisOutputParser.scrubFounderAndCurrencyText(candidate).replace(
        /,\s*([\]}])/g,
        (_cm, closer) => closer
      );
      const firstBracket = preCleaned.indexOf("[");
      const lastBracket = preCleaned.lastIndexOf("]");
      if (firstBracket !== -1 && lastBracket > firstBracket) {
        preCleaned = preCleaned.slice(firstBracket, lastBracket + 1);
      }

      try {
        const parsed = JSON.parse(preCleaned);
        const arr = Array.isArray(parsed) ? parsed : [parsed];
        const sanitizedArr = arr
          .filter((entry) => entry && typeof entry === "object")
          .map((entry) => SynthesisOutputParser._sanitizeJsonValueRecursive(entry));
        return "[" + tag + "]\n" + JSON.stringify(sanitizedArr, null, 2) + "\n[/" + tag + "]";
      } catch (_) {
        return "[" + tag + "]\n" + preCleaned.trim() + "\n[/" + tag + "]";
      }
    });
  }

  /** Resolves Layer-A and Layer-B epoch numbers and 12-hex prompt SHA digests. */
  static resolveStampConfig(targetVersion, opts = {}) {
    const rawSha = String(opts.promptSha12 || opts.prompt_sha12 || "").trim();
    const derivedSha =
      rawSha ||
      (opts.promptText ? LayerEpochStamper.computePromptSha12(String(opts.promptText)) : "");
    const sumSha = String(opts.layerAPromptSha12 || derivedSha).trim();
    const detSha = String(opts.layerBPromptSha12 || derivedSha).trim();
    const rawLa = opts.layerAEpoch ?? opts.layer_a_epoch;
    const rawLb = opts.layerBEpoch ?? opts.layer_b_epoch;
    const rawVer = opts.projectVersion ?? opts.project_version;
    const stampA = Boolean(opts.stampEpochs || rawLa !== undefined || sumSha);
    const stampB = Boolean(
      opts.stampEpochs || rawLb !== undefined || rawVer !== undefined || detSha
    );
    const verInt = Math.max(
      1,
      parseInt(rawVer ?? targetVersion, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION
    );
    return {
      stampA,
      stampB,
      verInt,
      layerAEpoch: Math.max(1, parseInt(rawLa, 10) || AudioxConfig.DEFAULTS.DEFAULT_LAYER_A_EPOCH),
      layerBEpoch: Math.max(1, parseInt(rawLb, 10) || AudioxConfig.DEFAULTS.DEFAULT_LAYER_B_EPOCH),
      sumSha,
      detSha,
    };
  }

  static _resolveFileTagPath(rawTagArg, expected, targetVersion, resolveDirFn, fallbackItem = null) {
    const rawPath = String(rawTagArg || "").trim().replace(/^\/+/, "");
    const segments = rawPath.split("/").filter(Boolean);
    let dirCandidate = "";
    let leafCandidate = "";
    if (segments.length === 2) {
      [dirCandidate, leafCandidate] = segments;
    } else if (segments.length >= 3) {
      dirCandidate = segments[segments.length - 2];
      leafCandidate = segments[segments.length - 1];
    } else if (segments.length === 1) {
      leafCandidate = segments[0];
      if (Array.isArray(expected) && expected.length === 1) dirCandidate = expected[0];
      else if (fallbackItem) dirCandidate = fallbackItem;
    }
    return {
      rawPath,
      matchedItem: resolveDirFn(dirCandidate, expected),
      kind: SynthesisOutputParser.classifyArtifactLeaf(leafCandidate, targetVersion),
    };
  }

  static _commitBlock(byItem, itemName, kind, activeLines, rawPath = "") {
    if (!itemName || !kind || !byItem.has(itemName)) return;
    const middleNameRe = new RegExp("Wade " + "Martin " + "Holst", "g");
    const rawBody = activeLines
      .join("\n")
      .replace(/\[(?:Canary|Turn1Pad|PackEof):[^\]]*\]/gi, "")
      .replace(middleNameRe, "Wade Holst")
      .trim();

    const bucket = byItem.get(itemName);
    const leaf = String(rawPath || "").split("/").pop().trim();
    if (kind === "context_proposed") {
      const cleanProp = rawBody.replace(/\x60/g, "").trim();
      if (cleanProp.length >= bucket.proposedContextMd.length) bucket.proposedContextMd = cleanProp;
      return;
    }
    const { cleanedMarkdown, proposedContextMd } =
      SynthesisOutputParser.extractProposedContextBlock(rawBody);
    if (proposedContextMd && !bucket.proposedContextMd) {
      bucket.proposedContextMd = proposedContextMd;
    }
    if (kind === "analysis") {
      const cleanAna = SynthesisOutputParser.sanitizeQaIndexBlocks(
        RecordsJsonlSanitizer.sanitizeSummaryMarkdown(cleanedMarkdown)
      ).trim();
      if (cleanAna.length >= bucket.analysisMd.length) bucket.analysisMd = cleanAna;
      return;
    }
    if (kind === "summary") {
      if (cleanedMarkdown.length >= bucket.rawSummaryMd.length) bucket.rawSummaryMd = cleanedMarkdown;
      return;
    }
    const sanitizedBody = SynthesisOutputParser.sanitizeQaIndexBlocks(cleanedMarkdown).trim();
    if (kind === "details" && sanitizedBody.length >= bucket.detailsMd.length) {
      bucket.detailsMd = sanitizedBody;
      if (leaf) bucket.leafName = leaf;
    } else if (kind === "actions" && sanitizedBody.length >= bucket.actionsMd.length) {
      bucket.actionsMd = sanitizedBody;
      if (leaf) bucket.leafName = leaf;
    }
  }

  static _finalizeItemBucket(itemName, bucket, st, reqs, opts) {
    const minChars = AudioxConfig.VALIDATION.MIN_SYNTHESIS_SECTION_CHARS;
    let analysisMd = bucket.analysisMd;
    let effLayerB = bucket.detailsMd || bucket.actionsMd;
    if (analysisMd && st.stampA) {
      analysisMd = LayerEpochStamper.stampLayerAMarkdown(analysisMd, {
        layerAEpoch: st.layerAEpoch,
        promptSha12: st.sumSha,
      });
    }
    if (effLayerB && st.stampB) {
      effLayerB = LayerEpochStamper.stampLayerBMarkdown(effLayerB, {
        projectVersion: st.verInt,
        layerBEpoch: st.layerBEpoch,
        promptSha12: st.detSha,
      });
    }

    let summaryMd = "";
    if (bucket.rawSummaryMd) {
      const isLegacyLayerA =
        opts.legacyLayerASummary === true ||
        (!analysisMd &&
          !effLayerB &&
          opts.zeroJsonlSummary !== true &&
          bucket.rawSummaryMd.includes("[RECORDS_JSONL]"));
      const treatAsLayerBBrief =
        !isLegacyLayerA &&
        Boolean(effLayerB) &&
        (Boolean(analysisMd) ||
          opts.layerBSummary === true ||
          LayerEpochStamper.parseLayerBHeader(bucket.rawSummaryMd).hasHeader ||
          (opts.layerBSummary !== false && !opts.legacyLayerASummary));

      summaryMd = isLegacyLayerA
        ? RecordsJsonlSanitizer.sanitizeSummaryMarkdown(bucket.rawSummaryMd)
        : SynthesisOutputParser.sanitizeZeroJsonlBrief(bucket.rawSummaryMd);
      if (treatAsLayerBBrief && st.stampB) {
        summaryMd = LayerEpochStamper.stampLayerBMarkdown(summaryMd, {
          projectVersion: st.verInt,
          layerBEpoch: st.layerBEpoch,
          promptSha12: st.detSha,
        });
      } else if (!treatAsLayerBBrief && st.stampA) {
        summaryMd = LayerEpochStamper.stampLayerAMarkdown(summaryMd, {
          layerAEpoch: st.layerAEpoch,
          promptSha12: st.sumSha,
        });
      }
    }

    const anaOk = !reqs.requireAnalysis || analysisMd.length >= minChars;
    const minSum = analysisMd ? MIN_BRIEF_CHARS : minChars;
    const sumOk =
      !reqs.requireSummary ||
      summaryMd.length >= minSum ||
      (!reqs.requireBriefSummary && !reqs.requireLayerB && analysisMd.length >= minChars);
    const detOk = !reqs.requireLayerB || effLayerB.length >= minChars;
    if (!anaOk || !sumOk || !detOk) return null;

    return {
      itemName,
      analysisMd,
      summaryMd,
      detailsMd: effLayerB,
      actionsMd: effLayerB,
      proposedContextMd: bucket.proposedContextMd,
      layerBStem: bucket.detailsMd ? "details" : bucket.actionsMd ? "actions" : "details",
      analysisFilename: analysisMd ? AudioxConfig.FILES.ANALYSIS_MD : null,
      summaryFilename: summaryMd ? AudioxConfig.FILES.SUMMARY_MD : null,
      detailsFilename: bucket.leafName || AudioxConfig.FILES.DETAILS_MD,
    };
  }

  /** Parses multi-item 5-file analysis.md, summary.md, details.md, and context. */
  static parseMultiFileOutput(rawResponse, expectedItemNames, targetVersion, opts = {}) {
    const reqs = {
      requireAnalysis: Boolean(opts.requireAnalysis),
      requireBriefSummary: Boolean(opts.requireBriefSummary),
      requireSummary: opts.requireSummary !== false,
      requireLayerB:
        opts.requireDetails !== undefined
          ? Boolean(opts.requireDetails)
          : opts.requireActions !== false,
    };
    const resolveDirFn =
      typeof opts.resolveItemDirMatchFn === "function"
        ? opts.resolveItemDirMatchFn
        : (seg, exp) => (Array.isArray(exp) && exp.includes(seg) ? seg : null);

    const rawStr = String(rawResponse || "");
    const hasBatchCanary = rawStr.includes(AudioxConfig.MARKERS.CANARY_BATCH_INTACT);
    const hasOverflowCanary = rawStr.includes(AudioxConfig.MARKERS.CANARY_OVERFLOW);
    const lines = ChunkMetadataParser.extractOuterMarkdownBlock(rawStr)
      .replace(/\r\n/g, "\n")
      .split("\n");
    const expected = Array.isArray(expectedItemNames) ? expectedItemNames : [];
    const byItem = new Map(
      expected.map((name) => [
        name,
        { analysisMd: "", rawSummaryMd: "", detailsMd: "", actionsMd: "", proposedContextMd: "", leafName: "" },
      ])
    );

    const rejectedPaths = [];
    let rawBlocksFound = 0;
    let sawUnclosedBlock = false;
    let activeSpec = null;
    let activeLines = [];
    const flush = () => {
      if (!activeSpec) return;
      rawBlocksFound++;
      SynthesisOutputParser._commitBlock(
        byItem, activeSpec.matchedItem, activeSpec.kind, activeLines, activeSpec.rawPath
      );
      activeSpec = null;
      activeLines = [];
    };

    for (const line of lines) {
      const trimmed = line.trim();
      const openMatch = trimmed.match(FILE_OPEN_RE);
      if (openMatch) {
        if (activeSpec) {
          sawUnclosedBlock = true;
          flush();
        }
        activeSpec = SynthesisOutputParser._resolveFileTagPath(
          openMatch[1], expected, targetVersion, resolveDirFn, null
        );
        activeLines = [];
        if (!activeSpec.matchedItem || !activeSpec.kind) rejectedPaths.push(activeSpec.rawPath);
        continue;
      }
      if (!activeSpec) continue;
      const closeMatch = trimmed.match(FILE_CLOSE_RE);
      if (closeMatch) {
        const closeArg = closeMatch[1] ? closeMatch[1].trim().replace(/^\/+/, "") : "";
        let matches = !closeArg || closeArg.toLowerCase() === activeSpec.rawPath.toLowerCase();
        if (!matches) {
          if (!activeSpec.matchedItem || !activeSpec.kind) {
            matches = true;
          } else {
            const closeSpec = SynthesisOutputParser._resolveFileTagPath(
              closeArg, expected, targetVersion, resolveDirFn, activeSpec.matchedItem
            );
            matches =
              closeSpec.matchedItem === activeSpec.matchedItem && closeSpec.kind === activeSpec.kind;
          }
        }
        if (matches) {
          flush();
          continue;
        }
      }
      activeLines.push(line);
    }
    if (activeSpec) {
      sawUnclosedBlock = true;
      if (hasBatchCanary && !hasOverflowCanary) flush();
    }

    const st = SynthesisOutputParser.resolveStampConfig(targetVersion, opts);
    const completedItems = [];
    const incompleteItemNames = [];
    for (const itemName of expected) {
      const done = SynthesisOutputParser._finalizeItemBucket(
        itemName, byItem.get(itemName), st, reqs, opts
      );
      if (done) completedItems.push(done);
      else incompleteItemNames.push(itemName);
    }
    return {
      completedItems, incompleteItemNames, rejectedPaths, rawBlocksFound,
      hasUnclosedBlock: sawUnclosedBlock, hasBatchCanary, hasOverflowCanary,
    };
  }

  /** Extracts, sanitizes, and stamps a details-{scope}.md rollup output block. */
  static parseRollupFileOutput(rawResponse, expectedFilename, opts = {}) {
    const unwrapped = ChunkMetadataParser.extractOuterMarkdownBlock(String(rawResponse || ""));
    const lines = unwrapped.replace(/\r\n/g, "\n").split("\n");
    const targetLower = String(expectedFilename || "").trim().toLowerCase();
    let capturing = false;
    const capturedLines = [];
    for (const line of lines) {
      const trimmed = line.trim();
      if (!capturing) {
        const mOpen = trimmed.match(FILE_OPEN_RE);
        if (mOpen) {
          const leaf = mOpen[1].trim().split("/").pop().toLowerCase();
          if (
            !targetLower ||
            leaf === targetLower ||
            leaf === "details.md" ||
            leaf.startsWith("details-") ||
            leaf.startsWith("actions-")
          ) {
            capturing = true;
          }
        }
        continue;
      }
      if (FILE_CLOSE_RE.test(trimmed)) break;
      capturedLines.push(line);
    }

    const middleNameRe = new RegExp("Wade " + "Martin " + "Holst", "g");
    const rawBody = (capturing ? capturedLines.join("\n") : unwrapped)
      .replace(/\[(?:Canary|Turn1Pad|PackEof):[^\]]*\]/gi, "")
      .replace(middleNameRe, "Wade Holst")
      .trim();
    let sanitized = SynthesisOutputParser.sanitizeQaIndexBlocks(rawBody).trim();
    const st = SynthesisOutputParser.resolveStampConfig(
      opts.projectVersion || opts.targetVersion || AudioxConfig.DEFAULTS.TARGET_VERSION,
      opts
    );
    if (sanitized && st.stampB) {
      sanitized = LayerEpochStamper.stampLayerBMarkdown(sanitized, {
        projectVersion: st.verInt,
        layerBEpoch: st.layerBEpoch,
        promptSha12: st.detSha,
      });
    }
    return sanitized;
  }

  /** Splits single-item synthesis output across 5-file FILE blocks or markers. */
  static splitSynthesisIntoSections(rawSynthesisMd = "", targetVersion = null) {
    const cleaned = ChunkMetadataParser.extractOuterMarkdownBlock(String(rawSynthesisMd || ""))
      .replace(/\[(?:Canary|Turn1Pad|PackEof):[^\]]*\]/gi, "")
      .trim();
    if (FILE_OPEN_RE.test(cleaned) || /\n\[FILE:[^\]]+\]/i.test(cleaned)) {
      const sentinel = "__single_item__";
      const parsed = SynthesisOutputParser.parseMultiFileOutput(
        cleaned,
        [sentinel],
        targetVersion || AudioxConfig.DEFAULTS.TARGET_VERSION,
        {
          requireSummary: false,
          requireDetails: false,
          resolveItemDirMatchFn: () => sentinel,
        }
      );
      const hit = parsed.completedItems[0];
      if (hit && (hit.analysisMd || hit.summaryMd || hit.detailsMd)) {
        const effSum = hit.summaryMd || hit.analysisMd;
        return {
          analysis: hit.analysisMd,
          summary: effSum,
          briefSummary: hit.summaryMd,
          details: hit.detailsMd,
          actions: hit.detailsMd,
          proposedContextMd: hit.proposedContextMd,
          hasAnalysis: Boolean(hit.analysisMd),
          hasSummary: Boolean(effSum),
          hasDetails: Boolean(hit.detailsMd),
          hasBothSections: Boolean(effSum && hit.detailsMd),
        };
      }
    }

    const M = AudioxConfig.MARKERS;
    const ext = SynthesisOutputParser.extractProposedContextBlock(cleaned);
    let rest = ext.cleanedMarkdown;
    let analysis = "";
    if (M.ANALYSIS_SPLIT && rest.includes(M.ANALYSIS_SPLIT)) {
      const parts = rest.split(M.ANALYSIS_SPLIT);
      analysis = parts[0].trim();
      rest = parts.slice(1).join("\n\n").trim();
    }
    for (const marker of [M.DETAILS_SPLIT, M.ACTIONS_SPLIT, M.EXEC_SPLIT].filter(Boolean)) {
      if (rest.includes(marker)) {
        const idx = rest.indexOf(marker);
        const summary = rest.slice(0, idx).trim();
        const details = rest.slice(idx + marker.length).trim();
        return {
          analysis,
          summary: summary || analysis,
          briefSummary: summary,
          details,
          actions: details,
          proposedContextMd: ext.proposedContextMd,
          hasAnalysis: Boolean(analysis),
          hasSummary: Boolean(summary || analysis),
          hasDetails: Boolean(details),
          hasBothSections: Boolean((summary || analysis) && details),
        };
      }
    }
    return {
      analysis,
      summary: rest,
      briefSummary: analysis ? rest : "",
      details: "",
      actions: "",
      proposedContextMd: ext.proposedContextMd,
      hasAnalysis: Boolean(analysis),
      hasSummary: Boolean(rest),
      hasDetails: false,
      hasBothSections: false,
    };
  }
}
