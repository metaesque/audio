"""Declarative engine defaults, version detector, and context resolver."""

import json
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_ENGINE_ROOT = Path(__file__).resolve().parents[5]
_COMMON_LIB = _ENGINE_ROOT.parent / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # BaseWorkspacePaths  # noqa: E402


from .ContextAttachmentResolver import ContextAttachmentResolver

class AudioxProjectConfig:
    """Loads audiox configs, detects versions, and resolves context files."""

    DEFAULTS_FILENAME: str = "audiox_defaults.json"
    VERSION_FILE_RE = re.compile(
        r"_v(\d+)\.(?:md|json|dot|html|xlsx)$", re.IGNORECASE
    )
    LEADING_VER_RE = re.compile(r"^v?(\d+)(?:\.\d+)*$", re.IGNORECASE)
    _DEFAULTS_CACHE: Dict[str, Tuple[int, Dict[str, Any]]] = {}

    FALLBACK_ENGINE_DEFAULTS: Dict[str, Any] = {
        "schemaVersion": 1,
        "defaultProject": "hcip",
        "defaultCollection": "meetings",
        "defaultTargetVersion": 11,
        "projectMetadataFiles": [
            "project.json",
            "{PROJECT}_manifest.json",
            "spec/spec_manifest.json",
        ],
        "versionScanSubdirs": ["", "spec", "finance", "site", "grants", "todo"],
        "legacyArchiveDirs": ["releases/_legacy/v{VER}", "v{VER}"],
        "collectionProbeSubdirs": ["meetings", "moonshots", "misc"],
        "paths": {
            "dataSubdir": "data",
            "audioxSubdir": "audio",
            "legacyAudioSubdir": "audio_legacy",
            "legacyYoutubeSubdir": "youtube",
            "liveSubdir": "live",
            "webSubdir": "web",
            "projectConfigFile": "audiox_project.json",
            "legacyContextFile": "audiox_context.json",
            "channelsFile": "channels.json",
        },
    }

    @staticmethod
    def _resolveDomainDataDir(paths: Any, proj: str) -> Path:
        """Call domainDataDir or legacy domain_data_dir on paths."""
        fn = getattr(paths, "domainDataDir", None) or getattr(
            paths, "domain_data_dir"
        )
        return fn(proj)

    @staticmethod
    def _resolveAudioxRoot(paths: Any, proj: str) -> Path:
        """Call defaultAudioxRoot or legacy default_audiox_root on paths."""
        fn = getattr(paths, "defaultAudioxRoot", None) or getattr(
            paths, "default_audiox_root"
        )
        return fn(proj)

    @classmethod
    def loadEngineDefaults(cls, paths: Optional[Any] = None) -> Dict[str, Any]:
        """Load audiox_defaults.json with in-place mtime cache and fallback."""
        candidates: List[Path] = []
        if paths is not None:
            eng_fn = getattr(paths, "engineDataDir", None) or getattr(
                paths, "engine_data_dir", None
            )
            if callable(eng_fn):
                candidates.append(eng_fn() / cls.DEFAULTS_FILENAME)
        candidates.append(_ENGINE_ROOT / "data" / cls.DEFAULTS_FILENAME)

        for cfg_path in candidates:
            if not cfg_path.is_file():
                continue
            try:
                st = cfg_path.stat()
                key = str(cfg_path.resolve())
                cached = cls._DEFAULTS_CACHE.get(key)
                if cached is not None and cached[0] == st.st_mtime_ns:
                    return dict(cached[1])
                parsed = json.loads(cfg_path.read_text(encoding="utf-8"))
                if isinstance(parsed, dict):
                    merged = {**cls.FALLBACK_ENGINE_DEFAULTS, **parsed}
                    merged["paths"] = {
                        **cls.FALLBACK_ENGINE_DEFAULTS["paths"],
                        **(parsed.get("paths") or {}),
                    }
                    cls._DEFAULTS_CACHE[key] = (st.st_mtime_ns, merged)
                    return dict(merged)
            except (OSError, ValueError):
                continue
        return dict(cls.FALLBACK_ENGINE_DEFAULTS)

    @classmethod
    def normalizeAttachmentSpec(
        cls, raw_entry: Any
    ) -> Optional[Dict[str, Any]]:
        """Normalize a string or mapping contextAttachment into candidates."""
        return ContextAttachmentResolver.normalizeAttachmentSpec(raw_entry)

    @staticmethod
    def _normalizeExcludeItems(raw_cfg: Mapping[str, Any]) -> List[str]:
        """Deduplicate exclude_items and excludeItems entries cleanly."""
        out: List[str] = []
        for key in ("exclude_items", "excludeItems"):
            raw_seq = raw_cfg.get(key)
            if isinstance(raw_seq, str):
                tokens = [raw_seq]
            elif isinstance(raw_seq, Sequence) and not isinstance(
                raw_seq, (str, bytes)
            ):
                tokens = [str(item or "") for item in raw_seq]
            else:
                continue
            for tok in tokens:
                norm = tok.replace("\\", "/").strip().strip("/")
                if norm and norm not in out:
                    out.append(norm)
        return out

    @classmethod
    def loadProjectConfig(
        cls,
        paths: Any,
        project_name: Optional[str] = None,
        audio_root: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Load and normalize audiox_project.json for project_name."""
        eng = cls.loadEngineDefaults(paths)
        proj = str(
            project_name
            or getattr(paths, "domain_project", "")
            or eng["defaultProject"]
        ).strip()
        ax_root = (
            Path(audio_root).expanduser().resolve()
            if audio_root is not None
            else cls._resolveAudioxRoot(paths, proj)
        )
        p_names = eng["paths"]
        raw_cfg: Dict[str, Any] = {}
        for fname in (p_names["projectConfigFile"], p_names["legacyContextFile"]):
            cand = ax_root / fname
            if cand.is_file():
                try:
                    loaded = json.loads(cand.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        raw_cfg = loaded
                        break
                except (OSError, ValueError):
                    pass

        primer_raw = raw_cfg.get("primerAttachment")
        primer = (
            str(primer_raw.get("pattern") or "").strip()
            if isinstance(primer_raw, Mapping)
            else str(primer_raw or "").strip()
        )
        specs = [
            norm
            for item in (raw_cfg.get("contextAttachments") or ())
            for norm in (cls.normalizeAttachmentSpec(item),)
            if norm is not None
        ]
        ver_sources = list(
            raw_cfg.get("versionSources") or eng["projectMetadataFiles"]
        )
        archive_dirs = list(
            raw_cfg.get("legacyArchiveDirs") or eng["legacyArchiveDirs"]
        )
        scan_subdirs = list(
            raw_cfg.get("versionScanSubdirs") or eng["versionScanSubdirs"]
        )
        excl_items = cls._normalizeExcludeItems(raw_cfg)
        raw_def = raw_cfg.get("defaultTargetVersion")
        def_ver = (
            int(raw_def)
            if isinstance(raw_def, int)
            and not isinstance(raw_def, bool)
            and raw_def > 0
            else None
        )
        return {
            "projectId": str(raw_cfg.get("projectId") or proj).strip(),
            "versionDetectPrefix": str(
                raw_cfg.get("versionDetectPrefix") or f"{proj}_"
            ).strip(),
            "defaultTargetVersion": def_ver,
            "primerAttachment": primer,
            "contextAttachments": specs,
            "exclude_items": list(excl_items),
            "excludeItems": list(excl_items),
            "versionSources": [
                str(s).strip() for s in ver_sources if str(s).strip()
            ],
            "legacyArchiveDirs": [
                str(s).strip() for s in archive_dirs if str(s).strip()
            ],
            "versionScanSubdirs": [str(s).strip() for s in scan_subdirs],
        }

    @classmethod
    def extractVersionInt(cls, metadata: Any) -> Optional[int]:
        """Extract positive integer major version from a manifest mapping."""
        if not isinstance(metadata, Mapping):
            return None
        for key in (
            "major_version",
            "active_major_version",
            "active_version",
            "promoted_major_version",
        ):
            val = metadata.get(key)
            if isinstance(val, int) and not isinstance(val, bool) and val > 0:
                return val
        ver_str = str(metadata.get("version") or "").strip()
        if ver_str:
            head_tok = ver_str.split(".", 1)[0].lstrip("vV")
            if head_tok.isdigit() and int(head_tok) > 0:
                return int(head_tok)
        site_cad = metadata.get("site_cad")
        if isinstance(site_cad, Mapping):
            sc_ver = site_cad.get("active_major_version")
            if (
                isinstance(sc_ver, int)
                and not isinstance(sc_ver, bool)
                and sc_ver > 0
            ):
                return sc_ver
        return None

    @classmethod
    def detectProjectVersion(
        cls,
        paths: Any,
        project_name: Optional[str] = None,
        default_ver: Optional[int] = None,
    ) -> int:
        """Detect active integer version from manifests or _v<N> files."""
        eng = cls.loadEngineDefaults(paths)
        proj = str(
            project_name
            or getattr(paths, "domain_project", "")
            or eng["defaultProject"]
        ).strip()
        cfg = cls.loadProjectConfig(paths, project_name=proj)
        fallback = (
            int(default_ver)
            if default_ver is not None
            else (cfg["defaultTargetVersion"] or int(eng["defaultTargetVersion"]))
        )
        data_d = cls._resolveDomainDataDir(paths, proj)
        if not data_d.is_dir():
            return fallback

        base_paths = workspace.BaseWorkspacePaths
        for src_pat in cfg["versionSources"]:
            rel = cls.hydratePattern(src_pat, fallback, proj)
            safe_p = base_paths.resolve_contained_path(data_d, rel)
            if safe_p is not None and safe_p.is_file():
                try:
                    parsed = json.loads(safe_p.read_text(encoding="utf-8"))
                    detected = cls.extractVersionInt(parsed)
                    if detected is not None:
                        return detected
                except (OSError, ValueError):
                    continue

        prefix_low = cfg["versionDetectPrefix"].lower()
        max_ver = 0
        for sub in cfg["versionScanSubdirs"]:
            scan_d = (
                data_d
                if not sub
                else base_paths.resolve_contained_path(data_d, sub)
            )
            if scan_d is None or not scan_d.is_dir():
                continue
            for entry in scan_d.iterdir():
                if not entry.is_file():
                    continue
                if prefix_low and not entry.name.lower().startswith(prefix_low):
                    continue
                m = cls.VERSION_FILE_RE.search(entry.name)
                if m:
                    max_ver = max(max_ver, int(m.group(1)))
        return max_ver if max_ver > 0 else fallback

    @staticmethod
    def hydratePattern(
        pattern: str, version: int, project_name: str = ""
    ) -> str:
        """Substitute {VER} and {PROJECT} placeholders inside pattern."""
        return ContextAttachmentResolver.hydratePattern(
            pattern, version, project_name=project_name
        )

    @staticmethod
    def toSafeUploadName(rel_path: str) -> str:
        """Convert a relative path into a Gemini-safe upload filename."""
        return ContextAttachmentResolver.toSafeUploadName(rel_path)

    @classmethod
    def resolveContextAttachments(
        cls,
        paths: Any,
        project_name: Optional[str] = None,
        target_version: Optional[int] = None,
        audio_root: Optional[Path] = None,
        primer_only: bool = False,
    ) -> Dict[str, Any]:
        """Resolve primer and versioned or living context files for project."""
        eng = cls.loadEngineDefaults(paths)
        proj = str(
            project_name
            or getattr(paths, "domain_project", "")
            or eng["defaultProject"]
        ).strip()
        data_dir = cls._resolveDomainDataDir(paths, proj)
        ax_dir = (
            Path(audio_root).expanduser().resolve()
            if audio_root is not None
            else cls._resolveAudioxRoot(paths, proj)
        )
        cfg = cls.loadProjectConfig(paths, project_name=proj, audio_root=ax_dir)
        active_ver = cls.detectProjectVersion(paths, project_name=proj)
        ver_int = (
            max(1, int(target_version))
            if target_version is not None
            else active_ver
        )
        return ContextAttachmentResolver.resolveContextAttachments(
            cfg=cfg,
            data_dir=data_dir,
            ax_dir=ax_dir,
            proj=proj,
            ver_int=ver_int,
            active_ver=active_ver,
            primer_only=primer_only,
        )

    @classmethod
    def loadExcludedItems(
        cls,
        paths: Any,
        project_name: Optional[str] = None,
        audio_root: Optional[Path] = None,
    ) -> Tuple[str, ...]:
        """Return normalized excluded item slugs from project configuration."""
        cfg = cls.loadProjectConfig(
            paths, project_name=project_name, audio_root=audio_root
        )
        return tuple(cfg.get("exclude_items") or ())

    @classmethod
    def isItemExcluded(
        cls,
        item_name: str,
        excluded_items: Sequence[str] = (),
        collection: str = "",
    ) -> bool:
        """Return True when item_name or collection/item_name is excluded."""
        clean_item = str(item_name or "").replace("\\", "/").strip().strip("/")
        if not clean_item or not excluded_items:
            return False
        clean_col = str(collection or "").replace("\\", "/").strip().strip("/")
        scoped = f"{clean_col}/{clean_item}" if clean_col else ""
        for raw_rule in excluded_items:
            rule = str(raw_rule or "").replace("\\", "/").strip().strip("/")
            if not rule:
                continue
            if rule == clean_item or (scoped and rule == scoped):
                return True
        return False

    # Compatibility alias for loadExcludedItems until CLEAN-SHIMS.
    load_excluded_items = loadExcludedItems
    # Compatibility alias for isItemExcluded until CLEAN-SHIMS.
    is_item_excluded = isItemExcluded

    # Compatibility alias for loadEngineDefaults until CLEAN-SHIMS.
    load_engine_defaults = loadEngineDefaults
    # Compatibility alias for normalizeAttachmentSpec until CLEAN-SHIMS.
    normalize_attachment_spec = normalizeAttachmentSpec
    # Compatibility alias for loadProjectConfig until CLEAN-SHIMS.
    load_project_config = loadProjectConfig
    # Compatibility alias for extractVersionInt until CLEAN-SHIMS.
    extract_version_int = extractVersionInt
    # Compatibility alias for detectProjectVersion until CLEAN-SHIMS.
    detect_project_version = detectProjectVersion
    # Compatibility alias for hydratePattern until CLEAN-SHIMS.
    hydrate_pattern = hydratePattern
    # Compatibility alias for toSafeUploadName until CLEAN-SHIMS.
    to_safe_upload_name = toSafeUploadName
    # Compatibility alias for resolveContextAttachments until CLEAN-SHIMS.
    resolve_context_attachments = resolveContextAttachments
