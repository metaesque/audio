/**
 * Multi-item pack builder (with context.md + summary.md fusion), 24-slot
 * One-Time-Pad Turn-1 guard, details_vN + actions_vN output parser, optional
 * context.proposed.md extractor, and RFC 8259 QA_INDEX sanitizer (v2.8.0).
 */

import { AudioxConfig } from "./AudioxConfig.js";
import { ChunkMetadataParser } from "./ChunkMetadataParser.js";
import { SynthesisOutputParser } from "./SynthesisOutputParser.js";

const FILE_OPEN_RE = /^\[FILE:([^\]]+)\]\s*$/i;
const FILE_CLOSE_RE = /^\[\/FILE(?::([^\]]+))?\]\s*$/i;
const YT_IMMUTABLE_PREFIX_RE = /^(\d{8}-[A-Za-z0-9_-]{11})(?:-|$)/;
const MEETING_IMMUTABLE_PREFIX_RE = /^(\d{8}-\d{4}-[A-Za-z0-9_-]{3,})/;
const PACK_EOF_COMMENT_RE = /AUDIOX_PACK_EOF_SENTINEL:\s*([0-9A-Fa-f]{6,16})/;
const PROPOSED_CTX_BLOCK_RE = /\[CONTEXT_PROPOSED\]([\s\S]*?)\[\/CONTEXT_PROPOSED\]/gi;
const INDEX_JSON_BLOCK_RE = /\[(QA_INDEX|CHAT_GEMS_INDEX)\]([\s\S]*?)\[\/\1\]/gi;
const INNER_FENCE_STRIP_RE = /^\s*\x60{3,}[A-Za-z0-9_-]*\s*\n([\s\S]*?)\n\s*\x60{3,}\s*$/;

/** Builds multi-item packs, parses details_vN/actions_vN blocks, and sanitizes QA_INDEX JSON. */
export class BatchCaptureParser {
  /** Generates a random uppercase hexadecimal nonce of length len. */
  static generateHexToken(len = 6) {
    const alphabet = "0123456789ABCDEF";
    let out = "";
    const cryptoObj = globalThis.crypto;
    if (cryptoObj && typeof cryptoObj.getRandomValues === "function") {
      const buf = new Uint8Array(len);
      cryptoObj.getRandomValues(buf);
      for (let i = 0; i < len; i++) {
        out += alphabet[buf[i] % 16];
      }
      return out;
    }
    for (let i = 0; i < len; i++) {
      out += alphabet[Math.floor(Math.random() * 16)];
    }
    return out;
  }

  /** Wraps primaryFileSpec with a 24-slot positional One-Time-Pad at head and EOF. */
  static armTurn1OneTimePad(primaryFileSpec, slotCount = AudioxConfig.BATCH.PAD_SLOT_COUNT) {
    if (!primaryFileSpec || !primaryFileSpec.content) {
      throw new Error("Primary context file is empty; cannot arm Turn-1 pad.");
    }
    const count = Math.max(1, Math.min(64, parseInt(slotCount, 10) || 24));
    const slots = [];
    const headPairs = [];
    const eofPairs = [];

    for (let idx = 1; idx <= count; idx++) {
      const tag = String(idx).padStart(2, "0");
      const headTok = BatchCaptureParser.generateHexToken(6);
      const eofTok = BatchCaptureParser.generateHexToken(6);
      slots.push({
        slotIndex: idx,
        headKey: "H" + tag,
        eofKey: "E" + tag,
        headVal: headTok,
        eofVal: eofTok,
      });
      headPairs.push("H" + tag + "=" + headTok);
      eofPairs.push("E" + tag + "=" + eofTok);
    }

    const headComment = "<!-- AUDIOX_T1_HEAD_PAD: " + headPairs.join(" ") + " -->";
    const eofComment = "<!-- AUDIOX_T1_EOF_PAD: " + eofPairs.join(" ") + " -->";
    const body = String(primaryFileSpec.content).replace(/\r\n/g, "\n").trimEnd();
    return {
      armedFile: { ...primaryFileSpec, content: headComment + "\n" + body + "\n" + eofComment + "\n" },
      slots,
    };
  }

  /** Verifies that rawResponse echoes the expected Turn-1 head and EOF pad tokens. */
  static verifyTurn1PadEcho(rawResponse, slotSpec) {
    const raw = String(rawResponse || "");
    if (raw.includes(AudioxConfig.MARKERS.CANARY_TURN1_COMPACTED)) {
      return { compacted: true, verified: false, echoed: null };
    }
    if (!slotSpec) {
      return { compacted: false, verified: true, echoed: null };
    }
    const m = raw.match(/\[Turn1Pad:\s*([0-9A-Fa-f]{4,12})\s*-\s*([0-9A-Fa-f]{4,12})\s*\]/i);
    if (!m) {
      return { compacted: true, verified: false, echoed: null };
    }
    const gotHead = m[1].toUpperCase();
    const gotEof = m[2].toUpperCase();
    const ok =
      gotHead === String(slotSpec.headVal || "").toUpperCase() &&
      gotEof === String(slotSpec.eofVal || "").toUpperCase();
    return { compacted: !ok, verified: ok, echoed: gotHead + "-" + gotEof };
  }

  /** Extracts the 6..16-hex AUDIOX_PACK_EOF_SENTINEL token from a packed Markdown file. */
  static extractPackEofSentinel(markdownContent) {
    const m = String(markdownContent || "").match(PACK_EOF_COMMENT_RE);
    return m ? m[1].toUpperCase() : "";
  }

  /** Verifies that rawResponse echoes the expected PackEof anti-truncation sentinel. */
  static verifyPackEofEcho(rawResponse, expectedPackSentinel) {
    const raw = String(rawResponse || "");
    if (raw.includes(AudioxConfig.MARKERS.CANARY_ATTACHMENT_TRUNCATED)) {
      return { truncated: true, verified: false, echoed: null };
    }
    const expected = String(expectedPackSentinel || "").trim().toUpperCase();
    if (!expected) {
      return { truncated: false, verified: true, echoed: null };
    }
    const m = raw.match(/\[PackEof:\s*([0-9A-Fa-f]{6,16})\s*\]/i);
    if (!m) {
      return { truncated: true, verified: false, echoed: null };
    }
    const echoed = m[1].toUpperCase();
    const ok = echoed === expected;
    return { truncated: !ok, verified: ok, echoed };
  }

  /** Formats a numbered batch pack filename such as transcripts_pack_01.md. */
  static formatPackFilename(packIndex = 1, prefix = "transcripts_pack") {
    const idx = Math.max(1, parseInt(packIndex, 10) || 1);
    return prefix + "_" + String(idx).padStart(2, "0") + ".md";
  }

  /** Selects the next bounded slice of queued items within maxItems and maxPackKb. */
  static selectNextPack(queuedItems, sizeMap = new Map(), opts = {}) {
    const list = Array.isArray(queuedItems) ? queuedItems : [];
    if (list.length === 0) return [];
    const maxItems = Math.max(
      AudioxConfig.BATCH.MIN_ITEMS_PER_PROMPT,
      Math.min(
        AudioxConfig.BATCH.MAX_ITEMS_PER_PROMPT,
        parseInt(opts.maxItems, 10) || AudioxConfig.BATCH.DEFAULT_ITEMS_PER_PROMPT
      )
    );
    const maxPackKb = Math.max(
      AudioxConfig.BATCH.MIN_MAX_PACK_KB,
      Math.min(
        AudioxConfig.BATCH.MAX_MAX_PACK_KB,
        Number(opts.maxPackKb) || AudioxConfig.BATCH.DEFAULT_MAX_PACK_KB
      )
    );
    const maxBytes = maxPackKb * AudioxConfig.BINARY.BYTES_PER_KIBIBYTE;
    const getSize = (key) => {
      if (sizeMap instanceof Map) return Number(sizeMap.get(key)) || 0;
      if (sizeMap && typeof sizeMap === "object") return Number(sizeMap[key]) || 0;
      return 0;
    };

    const selected = [];
    let accBytes = 0;
    for (const entry of list) {
      if (selected.length >= maxItems) break;
      const itemName = typeof entry === "string" ? entry : entry.itemName;
      const sz = Math.max(0, getSize(itemName));
      if (selected.length > 0 && accBytes + sz > maxBytes) break;
      selected.push(entry);
      accBytes += sz;
    }
    return selected;
  }

  /** Fuses human-attested context.md above summary.md or transcript.md for multi-version runs. */
  static fuseContextAndSummary(contextMd, summaryMd) {
    const cleanBody = String(summaryMd || "").trim();
    const cleanCtx = String(contextMd || "").trim();
    if (!cleanCtx) return cleanBody;
    const ctxSec = ChunkMetadataParser.formatItemContextSection(cleanCtx).replace(/\x60/g, "");
    return cleanBody ? ctxSec + "\n\n---\n\n" + cleanBody : ctxSec;
  }

  /** Builds a multi-transcript, multi-analysis, or multi-summary pack with PackEof. */
  static buildTranscriptPack(itemPayloads, packIndex = 1, opts = {}) {
    const isAnalysis = Boolean(opts.isAnalysisPack);
    const isSummaries = !isAnalysis && Boolean(opts.isSummaryPack);
    const prefix = isAnalysis
      ? "analysis_pack"
      : isSummaries
      ? "summaries_pack"
      : "transcripts_pack";
    const kindUpper = isAnalysis ? "ANALYSIS" : isSummaries ? "SUMMARY" : "TRANSCRIPT";

    const items = (itemPayloads || []).filter(
      (p) =>
        p &&
        p.itemName &&
        String(p.analysisText || p.transcriptText || p.summaryText || "").trim().length > 0
    );
    if (items.length === 0) {
      throw new Error("Cannot build an empty batch pack.");
    }

    const attachmentName = BatchCaptureParser.formatPackFilename(packIndex, prefix);
    const total = items.length;
    const itemNames = items.map((p) => String(p.itemName).trim());
    const packEofSentinel = BatchCaptureParser.generateHexToken(8);
    const itemSentinels = [];

    const indexLines = itemNames.map((name, i) => {
      const bodyStr = String(
        items[i].analysisText || items[i].transcriptText || items[i].summaryText
      ).trim();
      const ctxStr = String(items[i].contextText || "").trim();
      const ctxNote = ctxStr ? " + context.md (" + ctxStr.length.toLocaleString() + " chars)" : "";
      return (i + 1) + ". " + name + " (" + bodyStr.length.toLocaleString() + " chars" + ctxNote + ")";
    });

    const blocks = [
      "<!-- AUDIOX_PACK_HEAD: " + attachmentName + " | ITEMS: " + total + " | EXPECTED_EOF: " + packEofSentinel + " -->",
      "# MULTI-" + kindUpper + " BATCH PACK (" + attachmentName + " - " + total + " ITEM" + (total === 1 ? "" : "S") + ")",
      "",
      "## PACK MANIFEST",
      ...indexLines,
    ];

    items.forEach((item, idx) => {
      const k = idx + 1;
      const cleanName = String(item.itemName).trim();
      const cleanBody = String(
        item.analysisText || item.transcriptText || item.summaryText
      ).trim();
      const cleanCtx = String(item.contextText || "").trim();
      const fusedBody = BatchCaptureParser.fuseContextAndSummary(cleanCtx, cleanBody);
      const itemTok = BatchCaptureParser.generateHexToken(6);
      const hasCtxHeader = cleanCtx ? " | HAS_CONTEXT_MD: YES" : "";
      itemSentinels.push({ itemName: cleanName, itemEof: itemTok, hasContext: Boolean(cleanCtx) });

      blocks.push(
        "",
        "================================================================================",
        "===== [BEGIN " + kindUpper + " " + k + " OF " + total + " | ITEM_DIR: " + cleanName + hasCtxHeader + "] =====",
        "================================================================================",
        "",
        fusedBody,
        "",
        "===== [END " + kindUpper + " " + k + " OF " + total + " | ITEM_EOF: " + itemTok + " | ITEM_DIR: " + cleanName + "] ====="
      );
    });

    blocks.push("", "<!-- AUDIOX_PACK_EOF_SENTINEL: " + packEofSentinel + " | TOTAL_ITEMS: " + total + " -->");
    const content = blocks.join("\n") + "\n";
    return {
      attachmentName,
      content,
      itemNames,
      totalChars: content.length,
      packEofSentinel,
      itemSentinels,
    };
  }

  /** Extracts the immutable date+ID prefix of a YouTube or meeting item folder name. */
  static extractImmutablePrefix(itemName) {
    const clean = String(itemName || "").trim();
    const ytMatch = clean.match(YT_IMMUTABLE_PREFIX_RE);
    if (ytMatch) return ytMatch[1];
    const mtgMatch = clean.match(MEETING_IMMUTABLE_PREFIX_RE);
    if (mtgMatch) return mtgMatch[1];
    return "";
  }

  /** Matches a raw directory segment from [FILE:...] against expectedItemNames safely. */
  static resolveItemDirMatch(rawDirSegment, expectedItemNames) {
    const seg = String(rawDirSegment || "").trim();
    if (!seg || seg === "." || seg === ".." || seg.includes("..") || seg.includes("\\")) {
      return null;
    }
    const expected = Array.isArray(expectedItemNames) ? expectedItemNames : [];
    const exact = expected.find((name) => name === seg);
    if (exact) return exact;

    const lowerSeg = seg.toLowerCase();
    const ciMatch = expected.find((name) => name.toLowerCase() === lowerSeg);
    if (ciMatch) return ciMatch;

    const segPrefix = BatchCaptureParser.extractImmutablePrefix(seg);
    if (segPrefix) {
      const prefixMatches = expected.filter(
        (name) =>
          BatchCaptureParser.extractImmutablePrefix(name).toLowerCase() === segPrefix.toLowerCase()
      );
      if (prefixMatches.length === 1) return prefixMatches[0];
    }
    return null;
  }

  /** Classifies a FILE leaf into analysis, summary, details, actions, or context. */
  static classifyArtifactLeaf(leafFilename, targetVersion) {
    return SynthesisOutputParser.classifyArtifactLeaf(leafFilename, targetVersion);
  }

  /** Extracts and removes optional CONTEXT_PROPOSED blocks from Markdown text. */
  static extractProposedContextBlock(markdownText) {
    return SynthesisOutputParser.extractProposedContextBlock(markdownText);
  }

  /** Sanitizes RECORDS_JSONL, QA_INDEX, and CHAT_GEMS_INDEX into clean JSON. */
  static sanitizeQaIndexBlocks(markdownText) {
    return SynthesisOutputParser.sanitizeQaIndexBlocks(markdownText);
  }

  /** Parses multi-item 5-file analysis.md, summary.md, details.md, and context. */
  static parseMultiFileOutput(rawResponse, expectedItemNames, targetVersion, opts = {}) {
    return SynthesisOutputParser.parseMultiFileOutput(rawResponse, expectedItemNames, targetVersion, {
      ...opts,
      resolveItemDirMatchFn: BatchCaptureParser.resolveItemDirMatch,
    });
  }

  /** Extracts, sanitizes, and stamps a details-{scope}.md rollup output block. */
  static parseRollupFileOutput(rawResponse, expectedFilename, opts = {}) {
    return SynthesisOutputParser.parseRollupFileOutput(rawResponse, expectedFilename, opts);
  }
}
