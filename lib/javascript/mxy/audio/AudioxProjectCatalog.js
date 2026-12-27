/**
 * Multi-project workspace, context-attachment (with primerAttachment auto-loader
 * and same-version addendum guard), and rollup-bundle catalog for audiox (v2.8.0).
 */

import { FsHandleStore } from "../core/chromex/FsHandleStore.js";
import { AudioxConfig, BATCH_MODE } from "./AudioxConfig.js";
import { LayerEpochStamper } from "./LayerEpochStamper.js";

const SKIP_DIRS = new Set(["_legacy_archive", "legacy", "old", ".git", "__pycache__"]);
const VERSION_SUFFIX_RE = /_v(\d+)\.(?:md|json|dot|html)$/i;

/** Resolves audiox project descriptors, primer/spec attachments, and rollup bundles. */
export class AudioxProjectCatalog {
  /** Safely opens a child directory handle without creating missing directories. */
  static async tryGetDirectory(parentHandle, name) {
    if (!parentHandle || !name) return null;
    try {
      return await parentHandle.getDirectoryHandle(name, { create: false });
    } catch (_) {
      return null;
    }
  }

  /** Returns true when dirHandle contains a regular file named filename. */
  static async hasFile(dirHandle, filename) {
    if (!dirHandle || !filename) return false;
    try {
      await dirHandle.getFileHandle(filename, { create: false });
      return true;
    } catch (_) {
      return false;
    }
  }

  static async _readProjectIdFromHandle(axHandle, fallbackId = "hcip") {
    try {
      const raw = await FsHandleStore.readTextFile(axHandle, AudioxConfig.FILES.PROJECT_JSON);
      const parsed = JSON.parse(raw);
      if (parsed && parsed.projectId) return String(parsed.projectId);
    } catch (_) {}
    return fallbackId;
  }

  static _singleProjectResult(mode, rootHandle, projectId, rootH, dataH, axH, isSingle) {
    return {
      mode,
      rootHandle,
      projects: {
        [projectId]: {
          projectId,
          projectRootHandle: rootH,
          dataDirHandle: dataH,
          audioxDirHandle: axH,
          isSingleCollectionRoot: Boolean(isSingle),
        },
      },
    };
  }

  static async _inspectDirectAudioxHandle(pickedHandle) {
    const F = AudioxConfig.FILES;
    let rawCfg = null;
    try {
      rawCfg = JSON.parse(await FsHandleStore.readTextFile(pickedHandle, F.PROJECT_JSON));
    } catch (_) {}
    const inferredId = String((rawCfg && rawCfg.projectId) || AudioxConfig.DEFAULTS.PROJECT_ID).trim();
    const probeDirs = new Set([
      ...AudioxConfig.DEFAULTS.COLLECTION_PROBE_SUBDIRS,
      ...Object.keys((rawCfg && rawCfg.collections) || {}),
    ]);
    let foundSubDir = false;
    for (const sub of probeDirs) {
      if (await AudioxProjectCatalog.tryGetDirectory(pickedHandle, sub)) {
        foundSubDir = true;
        break;
      }
    }
    const hasSub = Boolean(foundSubDir || (await AudioxProjectCatalog.hasFile(pickedHandle, F.PROJECT_JSON)));
    return AudioxProjectCatalog._singleProjectResult(
        hasSub ? "project_audiox" : "single_collection", pickedHandle, inferredId, null, null,
        pickedHandle, !hasSub
    );
  }

  /** Inspects a picked directory across workspace, project, or audiox roots. */
  static async inspectPickedHandle(pickedHandle) {
    if (!pickedHandle) return { mode: "unlinked", rootHandle: null, projects: {} };
    const F = AudioxConfig.FILES;
    if (
      (await AudioxProjectCatalog.hasFile(pickedHandle, F.PROJECT_JSON)) ||
      (await AudioxProjectCatalog.hasFile(pickedHandle, F.CONTEXT_JSON)) ||
      pickedHandle.name === "audiox" ||
      pickedHandle.name === "audio"
    ) {
      return await AudioxProjectCatalog._inspectDirectAudioxHandle(pickedHandle);
    }
    const directData = await AudioxProjectCatalog.tryGetDirectory(pickedHandle, "data");
    if (directData) {
      const ax =
        (await AudioxProjectCatalog.tryGetDirectory(directData, "audiox")) ||
        (await AudioxProjectCatalog.tryGetDirectory(directData, "audio"));
      if (ax) {
        return AudioxProjectCatalog._singleProjectResult(
            "single_project", pickedHandle, pickedHandle.name || "hcip", pickedHandle, directData,
            ax, ax.name === "audio"
        );
      }
    }
    if (pickedHandle.name === "data") {
      const ax =
        (await AudioxProjectCatalog.tryGetDirectory(pickedHandle, "audiox")) ||
        (await AudioxProjectCatalog.tryGetDirectory(pickedHandle, "audio"));
      if (ax) {
        const projId = await AudioxProjectCatalog._readProjectIdFromHandle(ax, "hcip");
        return AudioxProjectCatalog._singleProjectResult(
            "project_data", pickedHandle, projId, null, pickedHandle, ax, ax.name === "audio"
        );
      }
    }
    const projects = {};
    for await (const entry of pickedHandle.values()) {
      if (entry.kind !== "directory" || entry.name.startsWith(".") || SKIP_DIRS.has(entry.name)) continue;
      const pData = await AudioxProjectCatalog.tryGetDirectory(entry, "data");
      const pAx = pData
        ? (await AudioxProjectCatalog.tryGetDirectory(pData, "audiox")) ||
          (await AudioxProjectCatalog.tryGetDirectory(pData, "audio"))
        : null;
      if (pAx) {
        const hasMtg = await AudioxProjectCatalog.tryGetDirectory(pAx, "meetings");
        projects[entry.name] = {
          projectId: entry.name,
          projectRootHandle: entry,
          dataDirHandle: pData,
          audioxDirHandle: pAx,
          isSingleCollectionRoot: pAx.name === "audio" && !hasMtg,
        };
      }
    }
    if (Object.keys(projects).length > 0) return { mode: "projects_root", rootHandle: pickedHandle, projects };
    return AudioxProjectCatalog._singleProjectResult(
        "single_collection", pickedHandle, pickedHandle.name || "default", null, null, pickedHandle,
        true
    );
  }

  static _extractVersionFromMetadata(rawObj) {
    if (!rawObj || typeof rawObj !== "object") return null;
    for (const k of ["major_version", "active_major_version", "active_version", "promoted_major_version"]) {
      if (Number.isInteger(rawObj[k]) && rawObj[k] > 0) return rawObj[k];
    }
    if (typeof rawObj.version === "string" && rawObj.version.trim()) {
      const head = rawObj.version.trim().replace(/^[vV]/, "").split(".")[0];
      if (/^\d+$/.test(head) && parseInt(head, 10) > 0) return parseInt(head, 10);
    }
    const sc = rawObj.site_cad;
    return sc && Number.isInteger(sc.active_major_version) && sc.active_major_version > 0
      ? sc.active_major_version
      : null;
  }

  /** Detects active project version from manifests or _v<N> files. */
  static async detectProjectVersion(
      dataDirHandle, prefix = "hcip_", defaultVer = AudioxConfig.DEFAULTS.TARGET_VERSION, opts = {}
  ) {
    if (!dataDirHandle) return defaultVer;
    const normPrefix = String(prefix || "").toLowerCase();
    const projId = String(opts.projectId || normPrefix.replace(/_+$/, "") || AudioxConfig.DEFAULTS.PROJECT_ID);
    const verSources = Array.isArray(opts.versionSources)
      ? opts.versionSources
      : AudioxConfig.DEFAULTS.VERSION_SOURCES;
    for (const pattern of verSources) {
      const rel = AudioxProjectCatalog.hydrateAttachmentPattern(pattern, defaultVer, projId);
      try {
        const parsed = JSON.parse(await FsHandleStore.readTextFile(dataDirHandle, rel));
        const extracted = AudioxProjectCatalog._extractVersionFromMetadata(parsed);
        if (extracted !== null) return extracted;
      } catch (_) {}
    }
    const scanSubdirs = Array.isArray(opts.versionScanSubdirs)
      ? opts.versionScanSubdirs
      : AudioxConfig.DEFAULTS.VERSION_SCAN_SUBDIRS;
    let maxVer = 0;
    for (const sub of scanSubdirs) {
      let dirToScan = dataDirHandle;
      if (sub) {
        const { dirs, baseName } = FsHandleStore.splitRelPath(sub);
        try {
          dirToScan = await FsHandleStore.resolveDirChain(
            dataDirHandle,
            baseName ? [...dirs, baseName] : dirs,
            false
          );
        } catch (_) {
          dirToScan = null;
        }
      }
      if (!dirToScan || typeof dirToScan.values !== "function") continue;
      try {
        for await (const entry of dirToScan.values()) {
          if (entry.kind !== "file") continue;
          if (normPrefix && !entry.name.toLowerCase().startsWith(normPrefix)) continue;
          const m = entry.name.match(VERSION_SUFFIX_RE);
          if (m && parseInt(m[1], 10) > maxVer) maxVer = parseInt(m[1], 10);
        }
      } catch (_) {}
    }
    return maxVer > 0 ? maxVer : defaultVer;
  }

  static async _discoverCollectionHandles(projectEntry, config) {
    const axHandle = projectEntry.audioxDirHandle;
    const collectionHandles = {};
    if (projectEntry.isSingleCollectionRoot) {
      const s = axHandle.name || "meetings";
      collectionHandles[s] = axHandle;
      if (!config.collections[s]) {
        config.collections[s] = { slug: s, label: s, profile: "meeting", includeInMeetingsBundle: true };
      }
      return collectionHandles;
    }
    for await (const entry of axHandle.values()) {
      if (entry.kind !== "directory" || entry.name.startsWith(".") || SKIP_DIRS.has(entry.name)) continue;
      if (AudioxConfig.FILES.ITEM_DIR_REGEX.test(entry.name)) continue;
      collectionHandles[entry.name] = entry;
      if (!config.collections[entry.name]) {
        const isMtg = entry.name === "meetings";
        config.collections[entry.name] = {
          slug: entry.name,
          label: entry.name,
          profile: isMtg ? "meeting" : "external_digest",
          includeInMeetingsBundle: isMtg,
        };
      }
    }
    for (const slug of Object.keys(config.collections)) {
      if (!collectionHandles[slug]) {
        const maybeDir = await AudioxProjectCatalog.tryGetDirectory(axHandle, slug);
        if (maybeDir) collectionHandles[slug] = maybeDir;
      }
    }
    return collectionHandles;
  }

  /** Loads project config, detected version, and collection handles. */
  static async loadProjectDescriptor(projectEntry) {
    if (!projectEntry || !projectEntry.audioxDirHandle) {
      throw new Error("Invalid project entry: missing audioxDirHandle.");
    }
    const F = AudioxConfig.FILES;
    const axHandle = projectEntry.audioxDirHandle;
    let rawCfg = null;
    let configSource = "defaults";
    for (const cand of [F.PROJECT_JSON, F.CONTEXT_JSON]) {
      try {
        rawCfg = JSON.parse(await FsHandleStore.readTextFile(axHandle, cand));
        configSource = cand;
        break;
      } catch (_) {}
    }
    const config = AudioxConfig.normalizeProjectConfig(rawCfg, projectEntry.projectId);
    const detectedVersion = await AudioxProjectCatalog.detectProjectVersion(
      projectEntry.dataDirHandle,
      config.versionDetectPrefix,
      config.defaultTargetVersion || AudioxConfig.DEFAULTS.TARGET_VERSION,
      {
        projectId: config.projectId,
        versionSources: config.versionSources,
        versionScanSubdirs: config.versionScanSubdirs,
      }
    );
    config.detectedVersion = detectedVersion;
    try {
      const chParsed = JSON.parse(await FsHandleStore.readTextFile(axHandle, F.CHANNELS_JSON));
      for (const [slug, chCfg] of Object.entries((chParsed && chParsed.channels) || {})) {
        if (!config.collections[slug]) {
          config.collections[slug] = {
            slug,
            label: String((chCfg && chCfg.label) || slug),
            profile: "external_digest",
            includeInMeetingsBundle: false,
          };
        }
      }
    } catch (_) {}
    const collectionHandles = await AudioxProjectCatalog._discoverCollectionHandles(projectEntry, config);
    return { projectId: config.projectId, config, configSource, detectedVersion, collectionHandles };
  }

  /** Classifies a rollup_*.md filename into summaries, context, or context_summaries. */
  static classifyRollupFilename(rollupFilename) {
    const lower = String(rollupFilename || "").trim().toLowerCase();
    if (lower.startsWith("rollup_context_summaries_")) return "context_summaries";
    if (lower.startsWith("rollup_context_")) return "context";
    return "summaries";
  }

  /** Derives canonical unversioned details-{scope}.md rollup filename. */
  static deriveRollupDetailsFilename(
    rollupFilename,
    targetVersion,
    basePrefixOrOpts = AudioxConfig.FILES.LAYER_B_STEM,
    opts = {}
  ) {
    const isObj = Boolean(basePrefixOrOpts && typeof basePrefixOrOpts === "object");
    const effOpts = isObj ? basePrefixOrOpts : opts || {};
    const basePrefix = isObj
      ? effOpts.legacyActionsPrefix
        ? AudioxConfig.FILES.LEGACY_LAYER_B_STEM
        : effOpts.basePrefix || AudioxConfig.FILES.LAYER_B_STEM
      : basePrefixOrOpts || AudioxConfig.FILES.LAYER_B_STEM;
    const verInt = Math.max(1, parseInt(targetVersion, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    const rootStem = String(basePrefix).trim().toLowerCase();
    const kind = AudioxProjectCatalog.classifyRollupFilename(rollupFilename);
    const kindPrefix =
      kind === "context_summaries"
        ? `${rootStem}-context-summaries`
        : kind === "context"
        ? `${rootStem}-context`
        : rootStem;
    const stem = String(rollupFilename || "")
      .replace(/^rollup_(?:context_summaries|context|summaries)_/i, "")
      .replace(/\.md$/i, "");
    const m = stem.match(/^([A-Za-z0-9_-]+)_(\d{8})_to_(\d{8})$/i);
    const scope = m
      ? `${m[1]}-${m[2]}-${m[3]}`
      : stem.replace(/[^A-Za-z0-9_-]+/g, "-").replace(/^-|-$/g, "") || "rollup";
    const useVer =
      Boolean(effOpts.versioned) || (Boolean(effOpts.legacyActionsPrefix) && effOpts.versioned !== false);
    return useVer ? `${kindPrefix}-${scope}_v${verInt}.md` : `${kindPrefix}-${scope}.md`;
  }

  /** Derives rollup output filename, defaulting to details-{scope}.md. */
  static deriveRollupActionsFilename(rollupFilename, targetVersion, opts = {}) {
    const effOpts = opts && typeof opts === "object" ? opts : {};
    const prefix = effOpts.legacyActionsPrefix
      ? AudioxConfig.FILES.LEGACY_LAYER_B_STEM
      : AudioxConfig.FILES.LAYER_B_STEM;
    return AudioxProjectCatalog.deriveRollupDetailsFilename(rollupFilename, targetVersion, prefix, effOpts);
  }

  /** Scans audioxDirHandle for sorted rollup_*.md bundles. */
  static async scanRollupBundles(audioxDirHandle) {
    if (!audioxDirHandle) return [];
    const found = [];
    try {
      for await (const entry of audioxDirHandle.values()) {
        if (entry.kind !== "file" || !AudioxConfig.FILES.ROLLUP_BUNDLE_REGEX.test(entry.name)) continue;
        const fObj = await entry.getFile();
        found.push({
          filename: entry.name,
          bundleKind: AudioxProjectCatalog.classifyRollupFilename(entry.name),
          sizeBytes: fObj.size,
        });
      }
    } catch (_) {}
    return found.sort((a, b) => a.filename.localeCompare(b.filename));
  }

  /** Replaces {VER} and {PROJECT} placeholders in an attachment pattern. */
  static hydrateAttachmentPattern(pattern, version, projectId = "") {
    const verStr = String(Math.max(1, parseInt(version, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION));
    const out = String(pattern || "").replace(/\{VER\}/g, verStr);
    return projectId ? out.replace(/\{PROJECT\}/g, String(projectId)) : out;
  }

  /** Converts a relative workspace path into a Gemini-safe upload attachment filename. */
  static toUploadSafeAttachmentName(relPath) {
    const base = String(relPath || "").split("/").pop().trim() || "context.txt";
    const lower = base.toLowerCase();
    if ((lower.endsWith(".json") || lower.endsWith(".dot")) && !lower.endsWith(".txt")) {
      return base + ".txt";
    }
    return base;
  }

  static async _readAttachmentFromHandles(projectEntry, relPath) {
    const dataH = projectEntry ? projectEntry.dataDirHandle : null;
    const axH = projectEntry ? projectEntry.audioxDirHandle : null;
    if (dataH) {
      try {
        const txt = await FsHandleStore.readTextFile(dataH, relPath);
        if (txt && txt.trim().length > 0) return txt;
      } catch (_) {}
    }
    if (axH) {
      const stripped = relPath.replace(/^audio(?:x)?\/+/i, "");
      for (const cand of stripped !== relPath ? [stripped, relPath] : [relPath]) {
        try {
          const txt = await FsHandleStore.readTextFile(axH, cand);
          if (txt && txt.trim().length > 0) return txt;
        } catch (_) {}
      }
    }
    return null;
  }

  static _buildAttachmentFileObj(relPath, content) {
    const safeName = AudioxProjectCatalog.toUploadSafeAttachmentName(relPath);
    return {
      name: safeName,
      relPath,
      content,
      encoding: "text",
      mimeType: safeName.endsWith(".md") ? "text/markdown" : "text/plain",
    };
  }

  /** Auto-loads the version-free entity primerAttachment configured for the project. */
  static async loadPrimerAttachment(projectEntry, projectConfig) {
    const explicitPrimer = String((projectConfig && projectConfig.primerAttachment) || "").trim();
    const listSpecs = (projectConfig && projectConfig.contextAttachments) || [];
    const fallbackSpec = listSpecs.find((s) => s && /primer\.md$/i.test(String(s.pattern || "")));
    const primerRel = explicitPrimer || (fallbackSpec ? String(fallbackSpec.pattern).trim() : "");
    if (!primerRel) return null;

    const text = await AudioxProjectCatalog._readAttachmentFromHandles(projectEntry, primerRel);
    if (!text) return null;
    const file = AudioxProjectCatalog._buildAttachmentFileObj(primerRel, text);
    return { file, relPath: primerRel, safeName: file.name };
  }

  static async _fetchContextViaBridge(projId, verInt, opts = {}) {
    const bridgeUrl = opts.bridgeBaseUrl || "";
    const fetchFn = opts.fetchFn || globalThis.fetch;
    if (!bridgeUrl || typeof fetchFn !== "function") return null;
    try {
      const url = `${bridgeUrl}/project-context?project=${encodeURIComponent(projId)}&version=${verInt}`;
      const resp = await fetchFn(url, { cache: "no-store" });
      if (resp && resp.ok) {
        const payload = await resp.json();
        if (payload && payload.ok) return payload;
      }
    } catch (_) {}
    return null;
  }

  /** Formats deterministic '{project}_v{VER}_context_pack.txt' filename. */
  static formatContextPackFilename(
    projectId = AudioxConfig.DEFAULTS.PROJECT_ID,
    targetVersion = AudioxConfig.DEFAULTS.TARGET_VERSION
  ) {
    const cleanProj =
      String(projectId || AudioxConfig.DEFAULTS.PROJECT_ID)
        .trim()
        .toLowerCase()
        .replace(/[^a-z0-9_-]+/g, "_") || "hcip";
    const verInt = Math.max(1, parseInt(targetVersion, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    return `${cleanProj}_v${verInt}_context_pack.txt`;
  }

  /** Bundles context files into 1 deterministic pack with SHA receipts. */
  static buildContextPack(rawFiles, opts = {}) {
    const projId = String(opts.projectId || AudioxConfig.DEFAULTS.PROJECT_ID).trim();
    const verInt = Math.max(1, parseInt(opts.targetVersion, 10) || AudioxConfig.DEFAULTS.TARGET_VERSION);
    const packName =
      String(opts.packFilename || "").trim() ||
      AudioxProjectCatalog.formatContextPackFilename(projId, verInt);
    const valid = Array.isArray(rawFiles)
      ? rawFiles.filter((f) => f && typeof f.content === "string" && f.content.trim().length > 0)
      : [];
    if (valid.length === 0) {
      return { packFile: null, packName, receipts: [], totalBytes: 0, constituentBytes: 0, packSha256: "" };
    }
    const enc = new TextEncoder();
    if (
      valid.length === 1 &&
      !opts.repack &&
      (valid[0].isContextPack || /_context_pack\.txt$/i.test(String(valid[0].name || "")))
    ) {
      const existing = valid[0];
      const norm = String(existing.content).replace(/\r\n/g, "\n");
      const totalBytes = enc.encode(norm).byteLength;
      const packSha256 = LayerEpochStamper.sha256Hex(norm);
      const receipts = Array.isArray(existing.receipts) ? existing.receipts : [];
      return { packFile: existing, packName: existing.name, receipts, totalBytes, constituentBytes: totalBytes, packSha256 };
    }
    const receipts = [];
    const sections = [];
    let constituentBytes = 0;
    const sep = "=".repeat(80);
    for (let i = 0; i < valid.length; i++) {
      const entry = valid[i];
      const relPath = String(entry.relPath || entry.name || `context_${i + 1}.txt`).trim();
      const safeName = String(entry.name || AudioxProjectCatalog.toUploadSafeAttachmentName(relPath)).trim();
      const body = String(entry.content).replace(/\r\n/g, "\n").trimEnd() + "\n";
      const bytes = enc.encode(body).byteLength;
      const sha256 = LayerEpochStamper.sha256Hex(body);
      constituentBytes += bytes;
      receipts.push({ index: i + 1, name: safeName, relPath, bytes, sha256, sha12: sha256.slice(0, 12) });
      sections.push(
        `${sep}\nFILE [${i + 1}/${valid.length}]: ${relPath} (name: ${safeName} | bytes: ${bytes} | sha256: ${sha256})\n${sep}\n${body}`
      );
    }
    const modeTag = opts.primerOnly ? "primer_only" : "full";
    const manifestLines = receipts.map(
      (r) => `#   ${r.index}. ${r.relPath} (${r.name}) | ${r.bytes} B | sha256:${r.sha256}`
    );
    const treeSha = LayerEpochStamper.sha256Hex(receipts.map((r) => `${r.relPath}:${r.sha256}`).join("\n"));
    const packContent = [
      "# AUDIOX CONSOLIDATED CONTEXT PACK",
      `# Project : ${projId} (v${verInt})`,
      `# Mode    : ${modeTag} (${receipts.length} files, ${constituentBytes} constituent bytes)`,
      "# Manifest:",
      ...manifestLines,
      "",
      ...sections,
      `# AUDIOX_CONTEXT_PACK_EOF: files=${receipts.length} constituent_bytes=${constituentBytes} tree_sha256=${treeSha}\n`,
    ].join("\n");
    const totalBytes = enc.encode(packContent).byteLength;
    const packSha256 = LayerEpochStamper.sha256Hex(packContent);
    const packFile = {
      name: packName,
      relPath: packName,
      content: packContent,
      encoding: "text",
      mimeType: "text/plain",
      isContextPack: true,
      fileCount: receipts.length,
      byteLength: totalBytes,
      sha256: packSha256,
      receipts,
    };
    return { packFile, packName, receipts, totalBytes, constituentBytes, packSha256 };
  }

  /** Consolidates attachments into <= 1 context pack upload chip. */
  static ensureContextPack(filesInput, opts = {}) {
    if (!Array.isArray(filesInput) || filesInput.length === 0) return [];
    const built = AudioxProjectCatalog.buildContextPack(filesInput, opts);
    return built.packFile ? [built.packFile] : [];
  }

  static _finalizeContextResult(p) {
    const built = AudioxProjectCatalog.buildContextPack(p.rawFiles, {
      projectId: p.projId,
      targetVersion: p.verInt,
      primerOnly: p.primerOnly,
    });
    return {
      files: p.pack ? (built.packFile ? [built.packFile] : []) : p.rawFiles,
      rawFiles: p.rawFiles,
      packFile: built.packFile,
      packFilename: built.packName,
      packSha256: built.packSha256,
      receipts: built.receipts,
      missingRequired: p.missingRequired,
      resolvedPaths: p.resolvedPaths,
      needsParentLink: p.needsParentLink,
      source: p.source,
      primerFile: p.primerFile || null,
      primerAttachmentName: p.primerFile ? p.primerFile.name : "",
    };
  }

  static async _resolveSpecsFromHandles(entry, specs, verInt, activeVer, projId, archiveDirs, primerLoaded) {
    const rawFiles = [];
    const missingRequired = [];
    const resolvedPaths = [];
    const seenSafeNames = new Set();
    let primaryVer = null;
    for (const item of specs) {
      const probes = AudioxProjectCatalog._buildCandidateProbes(
        item,
        verInt,
        activeVer,
        projId,
        archiveDirs,
        primaryVer
      );
      let loadedText = null;
      let chosenRel = "";
      let chosenVer = null;
      for (const probe of probes) {
        const txt = await AudioxProjectCatalog._readAttachmentFromHandles(entry, probe.relPath);
        if (txt !== null) {
          loadedText = txt;
          chosenRel = probe.relPath;
          chosenVer = probe.version;
          break;
        }
      }
      if (loadedText !== null) {
        if (primaryVer === null && item.required) primaryVer = chosenVer;
        const fObj = AudioxProjectCatalog._buildAttachmentFileObj(chosenRel, loadedText);
        if (!seenSafeNames.has(fObj.name)) {
          seenSafeNames.add(fObj.name);
          rawFiles.push(fObj);
          resolvedPaths.push(chosenRel);
        }
      } else if (item.required) {
        missingRequired.push(AudioxProjectCatalog.hydrateAttachmentPattern(item.pattern, verInt, projId));
      }
    }
    if (primerLoaded && !seenSafeNames.has(primerLoaded.safeName)) {
      const idx = rawFiles.length > 0 ? 1 : 0;
      rawFiles.splice(idx, 0, primerLoaded.file);
      resolvedPaths.splice(idx, 0, primerLoaded.relPath);
    }
    return { rawFiles, missingRequired, resolvedPaths };
  }

  static _buildCandidateProbes(spec, verInt, activeVer, projId, archiveDirs, resolvedPrimaryVer) {
    const cands =
      Array.isArray(spec.candidates) && spec.candidates.length > 0
        ? spec.candidates
        : [spec.pattern].filter(Boolean);
    const unver = cands.filter((c) => !c.includes("{VER}"));
    const verPats = cands.filter((c) => c.includes("{VER}"));
    const isAdd = Boolean(spec.sameVersionOnly) || cands.some((c) => c.toLowerCase().includes("addendum"));
    const allowPrev =
      verPats.length > 0 && verInt > 1 && (!isAdd || (!spec.sameVersionOnly && resolvedPrimaryVer === verInt - 1));
    const expandVer = (v) => {
      const out = [];
      for (const pat of verPats) {
        const hyd = AudioxProjectCatalog.hydrateAttachmentPattern(pat, v, projId);
        out.push({ relPath: hyd, version: v });
        if (!hyd.includes("/")) {
          for (const arch of archiveDirs) {
            const base = AudioxProjectCatalog.hydrateAttachmentPattern(arch, v, projId).replace(/^\/+|\/+$/g, "");
            if (base) out.push({ relPath: `${base}/${hyd}`, version: v });
          }
        }
      }
      return out;
    };
    const expandUnver = () =>
      unver.map((p) => ({
        relPath: AudioxProjectCatalog.hydrateAttachmentPattern(p, verInt, projId),
        version: activeVer,
      }));
    const rawProbes =
      verInt >= activeVer
        ? [...expandUnver(), ...expandVer(verInt), ...(allowPrev ? expandVer(verInt - 1) : [])]
        : [...expandVer(verInt), ...(allowPrev ? expandVer(verInt - 1) : []), ...(!isAdd ? expandUnver() : [])];
    const seen = new Set();
    return rawProbes.filter((item) => item.relPath && !seen.has(item.relPath) && seen.add(item.relPath));
  }

  /** Loads context specs and packs them into <= 1 deterministic chip. */
  static async loadContextAttachments(projectEntry, projectConfig, targetVersion, opts = {}) {
    const pack = opts.pack !== false;
    const primerOnly = Boolean(opts.primerOnly) || opts.batchMode === BATCH_MODE.SUMMARIES_ONLY;
    const projId = (projectConfig && projectConfig.projectId) || AudioxConfig.DEFAULTS.PROJECT_ID;
    const verInt = Math.max(
      1,
      parseInt(targetVersion, 10) ||
        (projectConfig && projectConfig.defaultTargetVersion) ||
        AudioxConfig.DEFAULTS.TARGET_VERSION
    );
    const primerLoaded = await AudioxProjectCatalog.loadPrimerAttachment(projectEntry, projectConfig);
    if (primerOnly) {
      return AudioxProjectCatalog._finalizeContextResult({
        rawFiles: primerLoaded ? [primerLoaded.file] : [],
        missingRequired: [],
        resolvedPaths: primerLoaded ? [primerLoaded.relPath] : [],
        needsParentLink: false,
        source: primerLoaded ? "fs_handle" : "none",
        primerFile: primerLoaded ? primerLoaded.file : null,
        projId,
        verInt,
        primerOnly: true,
        pack,
      });
    }
    const specs = ((projectConfig && projectConfig.contextAttachments) || [])
      .map((s) => AudioxConfig.normalizeContextAttachmentSpec(s))
      .filter(Boolean);
    if (specs.length === 0 && !primerLoaded) {
      return AudioxProjectCatalog._finalizeContextResult({
        rawFiles: [],
        missingRequired: [],
        resolvedPaths: [],
        needsParentLink: false,
        source: "none",
        primerFile: null,
        projId,
        verInt,
        primerOnly: false,
        pack,
      });
    }
    if (!(projectEntry && projectEntry.dataDirHandle) && specs.length > 0) {
      const payload = await AudioxProjectCatalog._fetchContextViaBridge(projId, verInt, opts);
      if (payload) {
        const bPaths = Array.isArray(payload.resolvedPaths) ? payload.resolvedPaths.slice() : [];
        const bFiles = (Array.isArray(payload.files) ? payload.files : []).map((f, idx) => ({
          ...f,
          relPath: f.relPath || bPaths[idx] || f.name,
        }));
        if (primerLoaded && !bFiles.some((f) => f.name === primerLoaded.safeName)) {
          const ins = Math.min(1, bFiles.length);
          bFiles.splice(ins, 0, primerLoaded.file);
          bPaths.splice(ins, 0, primerLoaded.relPath);
        }
        return AudioxProjectCatalog._finalizeContextResult({
          rawFiles: bFiles,
          missingRequired: Array.isArray(payload.missingRequired) ? payload.missingRequired : [],
          resolvedPaths: bPaths,
          needsParentLink: false,
          source: "bridge",
          primerFile: bFiles.find((f) => /primer\.md$/i.test(f.name)) || null,
          projId,
          verInt,
          primerOnly: false,
          pack,
        });
      }
      return AudioxProjectCatalog._finalizeContextResult({
        rawFiles: primerLoaded ? [primerLoaded.file] : [],
        missingRequired: specs
          .filter((s) => s.required)
          .map((s) => AudioxProjectCatalog.hydrateAttachmentPattern(s.pattern, verInt, projId)),
        resolvedPaths: primerLoaded ? [primerLoaded.relPath] : [],
        needsParentLink: true,
        source: "unlinked_parent",
        primerFile: primerLoaded ? primerLoaded.file : null,
        projId,
        verInt,
        primerOnly: false,
        pack,
      });
    }
    const activeVer = Math.max(
      1,
      parseInt(opts.activeVersion || (projectConfig && projectConfig.detectedVersion), 10) || verInt
    );
    const archiveDirs =
      (projectConfig && projectConfig.legacyArchiveDirs) || AudioxConfig.DEFAULTS.LEGACY_ARCHIVE_DIRS;
    const resolved = await AudioxProjectCatalog._resolveSpecsFromHandles(
      projectEntry,
      specs,
      verInt,
      activeVer,
      projId,
      archiveDirs,
      primerLoaded
    );
    return AudioxProjectCatalog._finalizeContextResult({
      ...resolved,
      needsParentLink: false,
      source: "fs_handle",
      primerFile: resolved.rawFiles.find((f) => /primer\.md$/i.test(f.name)) || null,
      projId,
      verInt,
      primerOnly: false,
      pack,
    });
  }
}
