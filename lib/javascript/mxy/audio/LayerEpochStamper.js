/**
 * Deterministic SHA-256 / sha12 stamper, H1 epoch metadata parser, non-destructive
 * _legacy_archive rotator for unversioned details.md, and single-item disk state
 * hydration collaborator for audiox (v2.10.0).
 */

import { FsHandleStore } from "../core/chromex/FsHandleStore.js";
import { AudioxConfig } from "./AudioxConfig.js";

const HEADER_SCAN_LINES = 40;
const MIN_LAYER_B_STUB_CHARS = 80;
const HEX_RE = /^[0-9a-f]{6,64}$/i;
const LAYER_A_META_KEY_RE =
  /^\s*-\s*(?:\*\*|_)?(?:layer_a_epoch|prompt_sha12)(?:\*\*|_)?\s*[:=]/i;
const LAYER_B_META_KEY_RE =
  /^\s*-\s*(?:\*\*|_)?(?:project_version|layer_b_epoch|prompt_sha12)(?:\*\*|_)?\s*[:=]/i;

const SHA256_K = new Uint32Array([
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
]);

function rotr32(x, n) {
  return (x >>> n) | (x << (32 - n));
}

/** Stamps and parses Layer-A/Layer-B H1 metadata, rotates details.md, and hydrates disk state. */
export class LayerEpochStamper {
  /** Computes a synchronous 64-hex UTF-8 SHA-256 digest in both Node and Chrome MV3 contexts. */
  static sha256Hex(rawInput = "") {
    const bytes =
      rawInput instanceof Uint8Array
        ? rawInput
        : new TextEncoder().encode(String(rawInput ?? ""));
    const bitLen = bytes.length * 8;
    const totalLen = (((bytes.length + 9 + 63) >> 6) << 6);
    const padded = new Uint8Array(totalLen);
    padded.set(bytes);
    padded[bytes.length] = 0x80;
    const view = new DataView(padded.buffer);
    view.setUint32(totalLen - 8, Math.floor(bitLen / 0x100000000), false);
    view.setUint32(totalLen - 4, bitLen >>> 0, false);

    let h0 = 0x6a09e667;
    let h1 = 0xbb67ae85;
    let h2 = 0x3c6ef372;
    let h3 = 0xa54ff53a;
    let h4 = 0x510e527f;
    let h5 = 0x9b05688c;
    let h6 = 0x1f83d9ab;
    let h7 = 0x5be0cd19;
    const w = new Int32Array(64);

    for (let off = 0; off < totalLen; off += 64) {
      for (let i = 0; i < 16; i++) w[i] = view.getInt32(off + i * 4, false);
      for (let i = 16; i < 64; i++) {
        const s0 = rotr32(w[i - 15], 7) ^ rotr32(w[i - 15], 18) ^ (w[i - 15] >>> 3);
        const s1 = rotr32(w[i - 2], 17) ^ rotr32(w[i - 2], 19) ^ (w[i - 2] >>> 10);
        w[i] = (w[i - 16] + s0 + w[i - 7] + s1) | 0;
      }
      let a = h0, b = h1, c = h2, d = h3, e = h4, f = h5, g = h6, h = h7;
      for (let i = 0; i < 64; i++) {
        const S1 = rotr32(e, 6) ^ rotr32(e, 11) ^ rotr32(e, 25);
        const ch = (e & f) ^ (~e & g);
        const t1 = (h + S1 + ch + SHA256_K[i] + w[i]) | 0;
        const S0 = rotr32(a, 2) ^ rotr32(a, 13) ^ rotr32(a, 22);
        const maj = (a & b) ^ (a & c) ^ (b & c);
        const t2 = (S0 + maj) | 0;
        h = g; g = f; f = e; e = (d + t1) | 0;
        d = c; c = b; b = a; a = (t1 + t2) | 0;
      }
      h0 = (h0 + a) | 0; h1 = (h1 + b) | 0; h2 = (h2 + c) | 0; h3 = (h3 + d) | 0;
      h4 = (h4 + e) | 0; h5 = (h5 + f) | 0; h6 = (h6 + g) | 0; h7 = (h7 + h) | 0;
    }
    return [h0, h1, h2, h3, h4, h5, h6, h7]
      .map((v) => (v >>> 0).toString(16).padStart(8, "0"))
      .join("");
  }

  /** Computes the deterministic 12-hex SHA-256 prefix over LF-normalized prompt text. */
  static computePromptSha12(promptText = "") {
    const canonical = String(promptText ?? "").replace(/\r\n/g, "\n").trim();
    return LayerEpochStamper.sha256Hex(canonical).slice(0, 12);
  }

  static _extractTokenAfterKey(line, keyLower) {
    const cleaned = String(line || "").replace(/[*`]/g, " ");
    const idx = cleaned.toLowerCase().indexOf(keyLower);
    if (idx < 0) return "";
    const tail = cleaned.slice(idx + keyLower.length).replace(/^[ _\t]+/, "");
    if (!tail || (tail[0] !== ":" && tail[0] !== "=")) return "";
    const rest = tail.slice(1).replace(/^[ _\t]+/, "");
    const m = rest.match(/^[A-Za-z0-9]+/);
    return m ? m[0] : "";
  }

  /** Parses layer_a_epoch and prompt_sha12 from the top 40 lines of summary.md. */
  static parseLayerAHeader(markdownText = "") {
    const lines = String(markdownText || "").replace(/\r\n/g, "\n").split("\n").slice(0, HEADER_SCAN_LINES);
    let layerAEpoch = 0;
    let promptSha12 = "";
    for (const line of lines) {
      if (!line.trim()) continue;
      if (layerAEpoch === 0) {
        const ep = LayerEpochStamper._extractTokenAfterKey(line, "layer_a_epoch");
        if (/^\d+$/.test(ep)) layerAEpoch = parseInt(ep, 10);
      }
      if (!promptSha12) {
        const sh = LayerEpochStamper._extractTokenAfterKey(line, "prompt_sha12").toLowerCase();
        if (HEX_RE.test(sh)) promptSha12 = sh.slice(0, 12);
      }
      if (layerAEpoch > 0 && promptSha12) break;
    }
    return { layerAEpoch, promptSha12, hasEpochHeader: layerAEpoch > 0 };
  }

  /** Parses project_version, layer_b_epoch, and prompt_sha12 from the top 40 lines of details.md. */
  static parseLayerBHeader(markdownText = "") {
    const lines = String(markdownText || "").replace(/\r\n/g, "\n").split("\n").slice(0, HEADER_SCAN_LINES);
    let projectVersion = 0;
    let layerBEpoch = 0;
    let promptSha12 = "";
    for (const line of lines) {
      if (!line.trim()) continue;
      if (projectVersion === 0) {
        const pv = LayerEpochStamper._extractTokenAfterKey(line, "project_version");
        if (/^\d+$/.test(pv)) projectVersion = parseInt(pv, 10);
      }
      if (layerBEpoch === 0) {
        const ep = LayerEpochStamper._extractTokenAfterKey(line, "layer_b_epoch");
        if (/^\d+$/.test(ep)) layerBEpoch = parseInt(ep, 10);
      }
      if (!promptSha12) {
        const sh = LayerEpochStamper._extractTokenAfterKey(line, "prompt_sha12").toLowerCase();
        if (HEX_RE.test(sh)) promptSha12 = sh.slice(0, 12);
      }
      if (projectVersion > 0 && layerBEpoch > 0 && promptSha12) break;
    }
    return {
      projectVersion,
      layerBEpoch,
      promptSha12,
      hasHeader: projectVersion > 0 || layerBEpoch > 0,
    };
  }

  /** Returns true when markdownText is a legacy Layer-A summary carrying RECORDS_JSONL or layer_a_epoch. */
  static isLegacyLayerASummary(markdownText = "") {
    const raw = String(markdownText || "");
    if (!raw.trim()) return false;
    if (raw.includes("[RECORDS_JSONL]")) return true;
    const hdrB = LayerEpochStamper.parseLayerBHeader(raw);
    if (hdrB.hasHeader) return false;
    return LayerEpochStamper.parseLayerAHeader(raw).hasEpochHeader;
  }

  /** Atomically promotes legacy Layer-A summary.md to analysis.md when analysis.md is absent. */
  static async promoteLegacySummaryToAnalysis(itemHandle, opts = {}) {
    const F = AudioxConfig.FILES;
    let existingAnalysis = "";
    try {
      existingAnalysis = (await FsHandleStore.readTextFile(itemHandle, F.ANALYSIS_MD)).trim();
    } catch (_) {}
    if (existingAnalysis) {
      return { promoted: false, reason: "analysis_present", targetFilename: F.ANALYSIS_MD };
    }
    let sumText = "";
    try {
      sumText = (await FsHandleStore.readTextFile(itemHandle, F.SUMMARY_MD)).trim();
    } catch (_) {
      return { promoted: false, reason: "summary_absent", targetFilename: F.ANALYSIS_MD };
    }
    if (!LayerEpochStamper.isLegacyLayerASummary(sumText)) {
      return { promoted: false, reason: "not_legacy_layer_a", targetFilename: F.ANALYSIS_MD };
    }
    const hdrA = LayerEpochStamper.parseLayerAHeader(sumText);
    if (!opts.dryRun) {
      await FsHandleStore.writeTextFile(itemHandle, F.ANALYSIS_MD, sumText + "\n");
      if (opts.removeSource !== false) {
        await FsHandleStore.removeEntryIfExists(itemHandle, F.SUMMARY_MD);
      }
    }
    return {
      promoted: true,
      dryRun: Boolean(opts.dryRun),
      sourceFilename: F.SUMMARY_MD,
      targetFilename: F.ANALYSIS_MD,
      layerAEpoch: hdrA.layerAEpoch,
      promptSha12: hdrA.promptSha12,
    };
  }

  /** Formats zero-backtick Layer-A metadata bullets placed immediately below H1 in summary.md. */
  static formatLayerAHeaderLines(
    layerAEpoch = AudioxConfig.DEFAULTS.DEFAULT_LAYER_A_EPOCH,
    promptSha12 = ""
  ) {
    const ep = Math.max(1, parseInt(layerAEpoch, 10) || AudioxConfig.DEFAULTS.DEFAULT_LAYER_A_EPOCH);
    const sha = HEX_RE.test(String(promptSha12 || "").trim())
      ? String(promptSha12).trim().toLowerCase().slice(0, 12)
      : LayerEpochStamper.computePromptSha12("");
    return [`- **layer_a_epoch:** ${ep}`, `- **prompt_sha12:** ${sha}`];
  }

  /** Formats zero-backtick Layer-B metadata bullets placed immediately below H1 in details.md. */
  static formatLayerBHeaderLines(
    projectVersion,
    layerBEpoch = AudioxConfig.DEFAULTS.DEFAULT_LAYER_B_EPOCH,
    promptSha12 = ""
  ) {
    const ver = Math.max(1, parseInt(projectVersion, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    const ep = Math.max(1, parseInt(layerBEpoch, 10) || AudioxConfig.DEFAULTS.DEFAULT_LAYER_B_EPOCH);
    const sha = HEX_RE.test(String(promptSha12 || "").trim())
      ? String(promptSha12).trim().toLowerCase().slice(0, 12)
      : LayerEpochStamper.computePromptSha12("");
    return [
      `- **project_version:** ${ver}`,
      `- **layer_b_epoch:** ${ep}`,
      `- **prompt_sha12:** ${sha}`,
    ];
  }

  static _stampBelowH1(markdownText, metaLines, stripKeyRe, fallbackTitle) {
    const raw = String(markdownText || "").replace(/\r\n/g, "\n").trim();
    if (!raw) return "";
    const lines = raw.split("\n");
    const filtered = [];
    for (let i = 0; i < lines.length; i++) {
      if (i < HEADER_SCAN_LINES && stripKeyRe.test(lines[i])) continue;
      filtered.push(lines[i]);
    }
    let h1Idx = -1;
    for (let i = 0; i < Math.min(filtered.length, 10); i++) {
      if (/^#\s+\S/.test(filtered[i])) {
        h1Idx = i;
        break;
      }
    }
    if (h1Idx === -1) {
      return [fallbackTitle, ...metaLines, "", ...filtered].join("\n").trim();
    }
    const before = filtered.slice(0, h1Idx + 1);
    const after = filtered.slice(h1Idx + 1);
    while (after.length > 0 && !after[0].trim()) after.shift();
    return [...before, ...metaLines, ...(after.length > 0 ? ["", ...after] : [])].join("\n").trim();
  }

  /** Stamps summary.md idempotently below H1 with layer_a_epoch and prompt_sha12. */
  static stampLayerAMarkdown(markdownText, opts = {}) {
    const existing = LayerEpochStamper.parseLayerAHeader(markdownText);
    const effEpoch = opts.layerAEpoch || existing.layerAEpoch || AudioxConfig.DEFAULTS.DEFAULT_LAYER_A_EPOCH;
    const effSha =
      opts.promptSha12 ||
      existing.promptSha12 ||
      LayerEpochStamper.computePromptSha12(opts.promptText || markdownText);
    const metaLines = LayerEpochStamper.formatLayerAHeaderLines(effEpoch, effSha);
    return LayerEpochStamper._stampBelowH1(
      markdownText,
      metaLines,
      LAYER_A_META_KEY_RE,
      "# Forensic Fact & Quantitative Digest"
    );
  }

  /** Stamps details.md or details-{scope}.md idempotently below H1 with project_version and layer_b_epoch. */
  static stampLayerBMarkdown(markdownText, opts = {}) {
    const existing = LayerEpochStamper.parseLayerBHeader(markdownText);
    const effVer = opts.projectVersion || existing.projectVersion || AudioxConfig.DEFAULTS.TARGET_VERSION;
    const effEpoch = opts.layerBEpoch || existing.layerBEpoch || AudioxConfig.DEFAULTS.DEFAULT_LAYER_B_EPOCH;
    const effSha =
      opts.promptSha12 ||
      existing.promptSha12 ||
      LayerEpochStamper.computePromptSha12(opts.promptText || markdownText);
    const metaLines = LayerEpochStamper.formatLayerBHeaderLines(effVer, effEpoch, effSha);
    return LayerEpochStamper._stampBelowH1(
      markdownText,
      metaLines,
      LAYER_B_META_KEY_RE,
      `# Contextual Intelligence, Q&A & Action Dossier (v${effVer})`
    );
  }

  /** Formats canonical _legacy_archive/details_v{oldVer}_epoch{oldEpoch}_{sha12}.md archive leaf name. */
  static formatArchivedDetailsFilename(oldVer, oldEpoch, sha12, seq = 0) {
    const v = Math.max(0, parseInt(oldVer, 10) || 0);
    const e = Math.max(0, parseInt(oldEpoch, 10) || 0);
    const cleanSha = HEX_RE.test(String(sha12 || "").trim())
      ? String(sha12).trim().toLowerCase().slice(0, 12)
      : LayerEpochStamper.computePromptSha12("");
    const suffix = seq > 0 ? `_${seq}` : "";
    return `details_v${v}_epoch${e}_${cleanSha}${suffix}.md`;
  }

  static _formatArchivedArtifactLeaf(stem, oldVer, oldEpoch, sha12, seq = 0) {
    const e = Math.max(0, parseInt(oldEpoch, 10) || 0);
    const cleanSha = HEX_RE.test(String(sha12 || "").trim())
      ? String(sha12).trim().toLowerCase().slice(0, 12)
      : LayerEpochStamper.computePromptSha12("");
    const suffix = seq > 0 ? `_${seq}` : "";
    if (oldVer === null || oldVer === undefined) {
      return `${stem}_epoch${e}_${cleanSha}${suffix}.md`;
    }
    const v = Math.max(0, parseInt(oldVer, 10) || 0);
    return `${stem}_v${v}_epoch${e}_${cleanSha}${suffix}.md`;
  }

  static async _nextArchiveLeaf(archiveHandle, stem, oldVer, oldEpoch, sha12) {
    let seq = 0;
    let leaf = LayerEpochStamper._formatArchivedArtifactLeaf(stem, oldVer, oldEpoch, sha12, 0);
    while (true) {
      try {
        await archiveHandle.getFileHandle(leaf, { create: false });
        seq++;
        leaf = LayerEpochStamper._formatArchivedArtifactLeaf(stem, oldVer, oldEpoch, sha12, seq);
      } catch (_) {
        return leaf;
      }
    }
  }

  /** Non-destructively rotates superseded analysis.md into _legacy_archive/ on layer_a_epoch upgrade. */
  static async rotateSupersededAnalysis(
    itemHandle,
    targetEpoch = AudioxConfig.DEFAULTS.DEFAULT_LAYER_A_EPOCH,
    opts = {}
  ) {
    const F = AudioxConfig.FILES;
    if (opts.promoteLegacy !== false) {
      await LayerEpochStamper.promoteLegacySummaryToAnalysis(itemHandle, opts);
    }
    let existingText = "";
    try {
      existingText = (await FsHandleStore.readTextFile(itemHandle, F.ANALYSIS_MD)).trim();
    } catch (_) {
      return { rotated: false, reason: "absent" };
    }
    if (!existingText) return { rotated: false, reason: "empty" };

    const reqEpoch = Math.max(
      1,
      parseInt(targetEpoch, 10) || AudioxConfig.DEFAULTS.DEFAULT_LAYER_A_EPOCH
    );
    const hdr = LayerEpochStamper.parseLayerAHeader(existingText);
    const oldEpoch = hdr.layerAEpoch || 0;
    if (!opts.force && oldEpoch >= reqEpoch) {
      return { rotated: false, reason: "current", previousEpoch: oldEpoch };
    }

    const sha12 = hdr.promptSha12 || LayerEpochStamper.computePromptSha12(existingText);
    const archiveDirName = F.LEGACY_ARCHIVE_DIR || "_legacy_archive";
    const archiveHandle = await itemHandle.getDirectoryHandle(archiveDirName, { create: true });
    const archiveLeaf = await LayerEpochStamper._nextArchiveLeaf(
      archiveHandle,
      "analysis",
      null,
      oldEpoch,
      sha12
    );
    if (!opts.dryRun) {
      await FsHandleStore.writeTextFile(archiveHandle, archiveLeaf, existingText + "\n");
      if (opts.removeSource !== false) {
        await FsHandleStore.removeEntryIfExists(itemHandle, F.ANALYSIS_MD);
      }
    }
    return {
      rotated: true,
      archiveFilename: archiveLeaf,
      archiveRelPath: `${archiveDirName}/${archiveLeaf}`,
      previousEpoch: oldEpoch,
      promptSha12: sha12,
    };
  }

  static async _rotatePairedLayerBSummary(
    itemHandle,
    archiveHandle,
    targetVer,
    targetEp,
    oldVer,
    oldEpoch,
    sha12,
    opts
  ) {
    const F = AudioxConfig.FILES;
    let sumText = "";
    try {
      sumText = (await FsHandleStore.readTextFile(itemHandle, F.SUMMARY_MD)).trim();
    } catch (_) {
      return "";
    }
    if (!sumText || LayerEpochStamper.isLegacyLayerASummary(sumText)) return "";
    let hasAnalysis = false;
    try {
      hasAnalysis = Boolean((await FsHandleStore.readTextFile(itemHandle, F.ANALYSIS_MD)).trim());
    } catch (_) {}
    const sumHdr = LayerEpochStamper.parseLayerBHeader(sumText);
    if (!hasAnalysis && !sumHdr.hasHeader) return "";

    const sVer = sumHdr.projectVersion || oldVer;
    const sEp = sumHdr.layerBEpoch || oldEpoch;
    const isStale =
      Boolean(opts.force) || sVer < targetVer || (sVer === targetVer && sEp < targetEp);
    if (!isStale) return "";

    const sSha = sumHdr.promptSha12 || sha12;
    const sumLeaf = await LayerEpochStamper._nextArchiveLeaf(
      archiveHandle,
      "summary",
      sVer,
      sEp,
      sSha
    );
    if (!opts.dryRun) {
      await FsHandleStore.writeTextFile(archiveHandle, sumLeaf, sumText + "\n");
      if (opts.removeSource !== false) {
        await FsHandleStore.removeEntryIfExists(itemHandle, F.SUMMARY_MD);
      }
    }
    return sumLeaf;
  }

  /** Non-destructively rotates superseded details.md and paired summary.md into _legacy_archive/. */
  static async rotateSupersededDetails(
    itemHandle,
    targetVersion,
    targetEpoch = AudioxConfig.DEFAULTS.DEFAULT_LAYER_B_EPOCH,
    opts = {}
  ) {
    const F = AudioxConfig.FILES;
    let promotedLegacy = null;
    if (opts.promoteLegacy === true) {
      promotedLegacy = await LayerEpochStamper.promoteLegacySummaryToAnalysis(itemHandle, opts);
    }
    let existingText = "";
    try {
      existingText = (await FsHandleStore.readTextFile(itemHandle, F.DETAILS_MD)).trim();
    } catch (_) {
      return { rotated: false, reason: "absent", promotedLegacy };
    }
    if (!existingText) return { rotated: false, reason: "empty", promotedLegacy };

    const targetVer = Math.max(1, parseInt(targetVersion, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    const targetEp = Math.max(
      1,
      parseInt(targetEpoch, 10) || AudioxConfig.DEFAULTS.DEFAULT_LAYER_B_EPOCH
    );
    const hdr = LayerEpochStamper.parseLayerBHeader(existingText);
    const oldVer = hdr.projectVersion || 0;
    const oldEpoch = hdr.layerBEpoch || 0;
    const isSuperseded =
      Boolean(opts.force) || oldVer < targetVer || (oldVer === targetVer && oldEpoch < targetEp);
    if (!isSuperseded) {
      return {
        rotated: false,
        reason: "current",
        previousVersion: oldVer,
        previousEpoch: oldEpoch,
        promotedLegacy,
      };
    }

    const sha12 = hdr.promptSha12 || LayerEpochStamper.computePromptSha12(existingText);
    const archiveDirName = F.LEGACY_ARCHIVE_DIR || "_legacy_archive";
    const archiveHandle = await itemHandle.getDirectoryHandle(archiveDirName, { create: true });
    const archiveLeaf = await LayerEpochStamper._nextArchiveLeaf(
      archiveHandle,
      "details",
      oldVer,
      oldEpoch,
      sha12
    );
    if (!opts.dryRun) {
      await FsHandleStore.writeTextFile(archiveHandle, archiveLeaf, existingText + "\n");
      if (opts.removeSource !== false) {
        await FsHandleStore.removeEntryIfExists(itemHandle, F.DETAILS_MD);
      }
    }
    const archivedSummaryLeaf =
      opts.rotatePairedSummary === false
        ? ""
        : await LayerEpochStamper._rotatePairedLayerBSummary(
            itemHandle,
            archiveHandle,
            targetVer,
            targetEp,
            oldVer,
            oldEpoch,
            sha12,
            opts
          );
    return {
      rotated: true,
      archiveFilename: archiveLeaf,
      archiveRelPath: `${archiveDirName}/${archiveLeaf}`,
      archivedSummaryFilename: archivedSummaryLeaf || null,
      archivedSummaryRelPath: archivedSummaryLeaf ? `${archiveDirName}/${archivedSummaryLeaf}` : null,
      previousVersion: oldVer,
      previousEpoch: oldEpoch,
      promptSha12: sha12,
      promotedLegacy,
    };
  }

  static async _readFirstMatchingText(itemHandle, candidates, minChars = 1) {
    for (const fname of candidates) {
      if (!fname) continue;
      try {
        const txt = (await FsHandleStore.readTextFile(itemHandle, fname)).trim();
        if (txt.length >= minChars) return { filename: fname, text: txt };
      } catch (_) {}
    }
    return { filename: "", text: "" };
  }

  static async _hydrateItemChunks(itemHandle, chunks, runState) {
    const V = AudioxConfig.VALIDATION;
    if (!runState.partPartialTranscripts || typeof runState.partPartialTranscripts !== "object") {
      runState.partPartialTranscripts = {};
    }
    for (const c of chunks || []) {
      const fin = await LayerEpochStamper._readFirstMatchingText(
        itemHandle,
        [c.mdFilename],
        V.MIN_DISK_SECTION_CHARS
      );
      if (fin.text) {
        runState.partTranscripts[c.partIndex] = fin.text;
        delete runState.partPartialTranscripts[c.partIndex];
        runState.stepMeta[c.stepId] = { status: "DONE", chars: fin.text.length };
      } else {
        delete runState.partTranscripts[c.partIndex];
        const part = await LayerEpochStamper._readFirstMatchingText(
          itemHandle,
          [`${c.mdFilename}.partial`],
          V.MIN_EXTRACTED_MARKDOWN_CHARS
        );
        if (part.text) {
          runState.partPartialTranscripts[c.partIndex] = part.text;
          runState.stepMeta[c.stepId] = { status: "PARTIAL", chars: part.text.length };
        }
      }
    }
  }

  /** Hydrates single-item chunk, transcript, analysis.md, summary.md, and details.md disk state. */
  static async hydrateItemDiskState(colHandle, desc, ver, runState, readTranscriptFn) {
    const F = AudioxConfig.FILES;
    const V = AudioxConfig.VALIDATION;
    const itemHandle = desc.itemHandle;
    const verInt = Math.max(1, parseInt(ver, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    await LayerEpochStamper._hydrateItemChunks(itemHandle, desc.chunks, runState);

    runState.cachedVerbatimTranscript = "";
    if (desc.hasTranscript && typeof readTranscriptFn === "function") {
      try {
        const transTxt = await readTranscriptFn(colHandle, desc.itemName);
        runState.cachedVerbatimTranscript = transTxt;
        runState.stepMeta["TRANSCRIPT_MASTER"] = { status: "READY", chars: transTxt.length };
      } catch (_) {}
    }

    const anaRes = await LayerEpochStamper._readFirstMatchingText(itemHandle, [F.ANALYSIS_MD], 1);
    const sumRes = await LayerEpochStamper._readFirstMatchingText(itemHandle, [F.SUMMARY_MD], 1);
    const effLayerA =
      anaRes.text || (LayerEpochStamper.isLegacyLayerASummary(sumRes.text) ? sumRes.text : "");
    const effBrief = sumRes.text || effLayerA;
    runState.analysisMarkdown = effLayerA;

    const unverDet = await LayerEpochStamper._readFirstMatchingText(
      itemHandle,
      [F.DETAILS_MD],
      MIN_LAYER_B_STUB_CHARS
    );
    let layerBText = "";
    if (unverDet.text) {
      const hdr = LayerEpochStamper.parseLayerBHeader(unverDet.text);
      if (hdr.projectVersion === 0 || hdr.projectVersion >= verInt) layerBText = unverDet.text;
    }
    if (!layerBText) {
      const leg = await LayerEpochStamper._readFirstMatchingText(
        itemHandle,
        [
          AudioxConfig.formatDetailsFilename(verInt),
          AudioxConfig.formatVersionedFilename("actions", verInt),
        ],
        MIN_LAYER_B_STUB_CHARS
      );
      layerBText = leg.text;
    }
    const partSyn = await LayerEpochStamper._readFirstMatchingText(
      itemHandle,
      [F.SYNTHESIS_PARTIAL_MD, AudioxConfig.formatSynthesisPartialFilename(verInt)],
      V.MIN_SYNTHESIS_SECTION_CHARS
    );

    const hasBriefOrLa =
      effBrief.length >= MIN_LAYER_B_STUB_CHARS || effLayerA.length >= V.MIN_SYNTHESIS_SECTION_CHARS;
    if (hasBriefOrLa && layerBText.length >= MIN_LAYER_B_STUB_CHARS) {
      runState.execSummaryMarkdown = effBrief;
      runState.actionItemsMarkdown = layerBText;
      runState.synthesisMarkdown = `${effBrief}\n\n${AudioxConfig.MARKERS.DETAILS_SPLIT}\n\n${layerBText}`;
      runState.stepMeta["SYNTHESIS"] = {
        status: `DONE v${verInt}`,
        chars: effBrief.length + layerBText.length + (anaRes.text ? anaRes.text.length : 0),
      };
    } else if (partSyn.text) {
      runState.synthesisMarkdown = partSyn.text;
      runState.execSummaryMarkdown = effBrief;
      runState.actionItemsMarkdown = "";
      runState.stepMeta["SYNTHESIS"] = { status: `PARTIAL v${verInt}`, chars: partSyn.text.length };
    } else if (effLayerA.length >= V.MIN_SYNTHESIS_SECTION_CHARS || sumRes.text.length >= V.MIN_SYNTHESIS_SECTION_CHARS) {
      runState.execSummaryMarkdown = effBrief;
      runState.actionItemsMarkdown = "";
      runState.synthesisMarkdown = "";
      const tag = anaRes.text ? "ANA ONLY" : "SUM ONLY";
      runState.stepMeta["SYNTHESIS"] = {
        status: `${tag} → v${verInt}`,
        chars: (anaRes.text || sumRes.text).length,
      };
    } else {
      runState.synthesisMarkdown = "";
      runState.stepMeta["SYNTHESIS"] = { status: desc.statusLabel, chars: 0 };
    }
  }

  /** Builds single-item resume dropdown options labeling unversioned summary.md + details.md. */
  static computeResumeOptions(
    detectedChunks,
    activeItemDesc,
    runState,
    ver,
    resumeDirectToken = "SYNTHESIS_DIRECT"
  ) {
    const chunks = Array.isArray(detectedChunks) ? detectedChunks : [];
    const verInt = Math.max(1, parseInt(ver, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    const options = [];
    const synLabel = "Step 3: Synthesize summary.md + details.md";

    if (chunks.length === 0) {
      const hasTranscript =
        (runState.cachedVerbatimTranscript || "").length >=
        AudioxConfig.VALIDATION.MIN_TRANSCRIPT_CLEAN_BYTES;
      const hasAudio = Boolean(activeItemDesc && activeItemDesc.hasSourceAudio);
      if (hasTranscript) options.push({ value: resumeDirectToken, label: synLabel });
      if (hasAudio) {
        options.push({
          value: "1",
          label: hasTranscript
            ? "Part 1: Re-Chunk original.m4a & Re-Transcribe"
            : `Part 1: Chunk original.m4a → Transcribe → Synthesize v${verInt}`,
        });
      }
      return { options, defaultValue: options.length > 0 ? options[0].value : "1" };
    }

    let firstIncomplete = 1;
    for (const c of chunks) {
      if (!runState.partTranscripts[c.partIndex]) {
        firstIncomplete = c.partIndex;
        break;
      }
      firstIncomplete = chunks.length + 1;
    }

    const partialMap = runState.partPartialTranscripts || {};
    for (const c of chunks) {
      const doneMark = runState.partTranscripts[c.partIndex]
        ? " ✓"
        : partialMap[c.partIndex]
        ? " ◐"
        : "";
      const pTag = String(c.partIndex).padStart(2, "0");
      const tTag = String(c.totalParts).padStart(2, "0");
      options.push({
        value: String(c.partIndex),
        label: `Part ${pTag}/${tTag} ${c.startMMSS} → ${c.endMMSS}${doneMark}`,
      });
    }
    options.push({ value: String(chunks.length + 1), label: synLabel });
    return { options, defaultValue: String(firstIncomplete) };
  }
}
