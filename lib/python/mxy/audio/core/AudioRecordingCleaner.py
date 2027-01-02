"""Two-tier invariant-gated cleaner and symlink syncer for audiox items."""

from pathlib import Path
import re
from typing import Any, Dict, List, Sequence, Tuple

from .LegacyArtifactRetirer import LegacyArtifactRetirer
from .SymlinkMaintainer import SymlinkMaintainer


class AudioRecordingCleaner:
    """Purges regenerable intermediates across audio and transcript folders."""

    SOURCE_AUDIO_FILENAME: str = "original.m4a"
    TRANSCRIPT_MD_FILENAME: str = "transcript.md"
    CONTEXT_MD_FILENAME: str = "context.md"
    CONTEXT_PROPOSED_MD_FILENAME: str = "context.proposed.md"
    ANALYSIS_MD_FILENAME: str = "analysis.md"
    DETAILS_MD_FILENAME: str = "details.md"
    SUMMARY_MD_FILENAME: str = "summary.md"
    ACTIONS_MD_FILENAME: str = "actions.md"
    CONVERSATION_MD_FILENAME: str = "conversation.md"
    CONVERSATION_HTML_FILENAME: str = "conversation.html"
    LEGACY_EXEC_SUMMARY_MD_FILENAME: str = "executive_summary.md"
    LEGACY_ACTION_ITEMS_MD_FILENAME: str = "action_items.md"
    META_MD_FILENAME: str = "meta.md"
    CONTEXT_JSON_FILENAME: str = "audiox_context.json"
    PROJECT_JSON_FILENAME: str = "audiox_project.json"
    CHANNELS_JSON_FILENAME: str = "channels.json"
    ITEM_META_JSON_FILENAME: str = "item_meta.json"
    CAPTION_BACKUP_MD_FILENAME: str = "transcript.caption_auto.md"

    MIN_CONVERSATION_BYTES: int = 400
    MIN_TRANSCRIPT_BYTES: int = 400
    MIN_SYNTHESIS_BYTES: int = 200
    MIN_ACTIONS_BYTES: int = 80
    MIN_PART_MD_BYTES: int = 40

    REC_DIR_RE = re.compile(r"^\d{8}(?:-\d{4})?-[A-Za-z0-9_-]+")
    PART_AUDIO_RE = re.compile(
        r"^part(\d+)_of_(\d+)_\d{2}h\d{2}m(?:\d{2}s)?_to_"
        r"\d{2}h\d{2}m(?:\d{2}s)?\.(?:m4a|mp3|wav)$",
        re.IGNORECASE,
    )
    PART_MD_RE = re.compile(
        r"^part(\d+)_of_(\d+)_\d{2}h\d{2}m(?:\d{2}s)?_to_"
        r"\d{2}h\d{2}m(?:\d{2}s)?\.md$",
        re.IGNORECASE,
    )
    RAW_SEG_RE = re.compile(r"^_raw_seg_\d+\.(?:m4a|mp3|wav)$", re.IGNORECASE)
    VERSIONED_PROTECTED_RE = re.compile(
        r"^(?:summary|details|actions|conversation|meta)_v(\d+)\.md$",
        re.IGNORECASE,
    )
    ROLLUP_PROTECTED_RE = re.compile(
        r"^(?:rollup_(?:summaries|analysis|context|context_summaries)_.+|"
        r"(?:details|actions)-[A-Za-z0-9_-]+(?:_v\d+)?)\.md$",
        re.IGNORECASE,
    )
    RESUME_BUNDLE_RE = re.compile(
        r"^(?:synthesis_resume_bundle(?:_v\d+)?|"
        r"(?:transcripts|summaries|analysis)_pack_\d+)\.md$",
        re.IGNORECASE,
    )

    REMOVABLE_EXACT_FILENAMES = frozenset(
        {
            "progress.json",
            "segments.csv",
            "normalized_master.m4a",
            "verbatim_transcript.md",
            "synthesis_resume_bundle.md",
            "yt_info.json",
        }
    )

    PROTECTED_FILENAMES = frozenset(
        {
            SOURCE_AUDIO_FILENAME,
            TRANSCRIPT_MD_FILENAME,
            CAPTION_BACKUP_MD_FILENAME,
            CONTEXT_MD_FILENAME,
            CONTEXT_PROPOSED_MD_FILENAME,
            ANALYSIS_MD_FILENAME,
            SUMMARY_MD_FILENAME,
            DETAILS_MD_FILENAME,
            ACTIONS_MD_FILENAME,
            CONVERSATION_MD_FILENAME,
            CONVERSATION_HTML_FILENAME,
            LEGACY_EXEC_SUMMARY_MD_FILENAME,
            LEGACY_ACTION_ITEMS_MD_FILENAME,
            META_MD_FILENAME,
            CONTEXT_JSON_FILENAME,
            PROJECT_JSON_FILENAME,
            CHANNELS_JSON_FILENAME,
            ITEM_META_JSON_FILENAME,
        }
    )

    SKIP_DIR_NAMES = frozenset(
        {"_legacy_archive", "legacy", "old", ".git", "__pycache__"}
    )
    RETIRED_EXT_REL_DIRS = ("ext", "lib/javascript/mxy/core")
    RETIRED_EXT_REL_FILES = (
        "manifest.json",
        "manifest.json.bak",
        "package.json",
        "package.json.bak",
    )

    @staticmethod
    def isPartialFilename(filename: str) -> bool:
        """Return True if filename is an incomplete .partial staging file."""
        low = filename.lower()
        return low.endswith(".partial") or ".partial." in low

    @classmethod
    def isProtectedFilename(cls, filename: str) -> bool:
        """Return True if filename is a permanent source or synthesis file."""
        if filename in cls.PROTECTED_FILENAMES:
            return True
        return bool(
            cls.VERSIONED_PROTECTED_RE.match(filename)
            or cls.ROLLUP_PROTECTED_RE.match(filename)
        )

    @classmethod
    def isRemovableIntermediate(cls, filename: str) -> bool:
        """Return True if filename is a regenerable chunk or scratch file."""
        if cls.isProtectedFilename(filename) or cls.isPartialFilename(filename):
            return False
        low = filename.lower()
        if (
            filename in cls.REMOVABLE_EXACT_FILENAMES
            or low.endswith(".info.json")
            or low.startswith("_yt_scratch")
            or cls.RESUME_BUNDLE_RE.match(filename)
        ):
            return True
        return bool(
            cls.PART_AUDIO_RE.match(filename)
            or cls.PART_MD_RE.match(filename)
            or cls.RAW_SEG_RE.match(filename)
        )

    @classmethod
    def _hasAudioFootprint(cls, filenames: Sequence[str]) -> bool:
        """Return True if folder has original.m4a or FFmpeg chunk files."""
        audio_scratch = (
            "progress.json",
            "segments.csv",
            "normalized_master.m4a",
        )
        for fname in filenames:
            if fname == cls.SOURCE_AUDIO_FILENAME or fname in audio_scratch:
                return True
            if cls.PART_AUDIO_RE.match(fname) or cls.RAW_SEG_RE.match(fname):
                return True
        return False

    @staticmethod
    def _isLegacyLayerASummaryFile(
        summary_path: Path, analysis_path: Path
    ) -> bool:
        """Return True if summary.md is an unpromoted Layer-A ledger file."""
        try:
            txt = summary_path.read_text(
                encoding="utf-8", errors="replace"
            ).strip()
        except OSError:
            return False
        if "[RECORDS_JSONL]" in txt:
            return True
        if analysis_path.is_file():
            try:
                ana = analysis_path.read_text(
                    encoding="utf-8", errors="replace"
                ).strip()
                return txt == ana
            except OSError:
                return False
        top = "\n".join(txt.splitlines()[:40]).lower()
        return "layer_a_epoch" in top and "project_version" not in top

    @classmethod
    def _collectDirInventory(cls, resolved: Path) -> Dict[str, Any]:
        """Scan one item directory into sizes, versions, and removable paths."""
        inv: Dict[str, Any] = {
            "sizes": {},
            "partial_files": [],
            "removable_paths": [],
            "removable_bytes": 0,
            "sum_by_ver": {},
            "det_by_ver": {},
            "act_by_ver": {},
            "conv_by_ver": {},
            "meta_by_ver": {},
            "audio_chunks": {},
            "part_md_sizes": {},
            "summary_is_legacy_layer_a": False,
        }
        ana_path = resolved / cls.ANALYSIS_MD_FILENAME
        for entry in sorted(resolved.iterdir(), key=lambda p: p.name):
            if not entry.is_file() and not entry.is_symlink():
                continue
            try:
                fsize = entry.stat().st_size
            except OSError:
                fsize = 0
            fname = entry.name
            inv["sizes"][fname] = fsize
            if (
                fname == cls.SUMMARY_MD_FILENAME
                and fsize >= cls.MIN_SYNTHESIS_BYTES
            ):
                inv["summary_is_legacy_layer_a"] = (
                    cls._isLegacyLayerASummaryFile(entry, ana_path)
                )
            m_aud = cls.PART_AUDIO_RE.match(fname)
            if m_aud:
                inv["audio_chunks"][int(m_aud.group(1))] = (
                    int(m_aud.group(2)),
                    fsize,
                )
            m_pmd = cls.PART_MD_RE.match(fname)
            if m_pmd:
                inv["part_md_sizes"][int(m_pmd.group(1))] = fsize
            m_ver = cls.VERSIONED_PROTECTED_RE.match(fname)
            if m_ver:
                ver_num = int(m_ver.group(1))
                prefix = fname.lower().split("_v", 1)[0]
                ver_key = {
                    "summary": "sum_by_ver",
                    "details": "det_by_ver",
                    "actions": "act_by_ver",
                    "conversation": "conv_by_ver",
                    "meta": "meta_by_ver",
                }.get(prefix)
                if ver_key:
                    inv[ver_key][ver_num] = fsize
            if cls.isPartialFilename(fname):
                inv["partial_files"].append(fname)
            elif cls.isRemovableIntermediate(fname):
                inv["removable_paths"].append(entry)
                inv["removable_bytes"] += fsize
        return inv

    @classmethod
    def _hasCompleteSynthesis(cls, inv: Dict[str, Any]) -> Tuple[bool, bool]:
        """Return (requires_transcript, has_any_synthesis) for an inventory."""
        sizes = inv["sizes"]
        unver_ana = sizes.get(cls.ANALYSIS_MD_FILENAME, 0)
        unver_sum = sizes.get(cls.SUMMARY_MD_FILENAME, 0)
        unver_base = max(unver_ana, unver_sum)
        unver_lb = max(
            sizes.get(cls.DETAILS_MD_FILENAME, 0),
            sizes.get(cls.ACTIONS_MD_FILENAME, 0),
        )
        det_by_ver = inv["det_by_ver"]
        act_by_ver = inv["act_by_ver"]
        sum_by_ver = inv["sum_by_ver"]

        has_five_or_unver = (
            unver_base >= cls.MIN_SYNTHESIS_BYTES
            and unver_lb >= cls.MIN_ACTIONS_BYTES
        )
        has_standalone_five = (
            unver_ana >= cls.MIN_SYNTHESIS_BYTES
            and unver_sum >= cls.MIN_SYNTHESIS_BYTES
            and not inv.get("summary_is_legacy_layer_a", False)
        )
        has_unver_ver_lb = unver_base >= cls.MIN_SYNTHESIS_BYTES and (
            any(sz >= cls.MIN_ACTIONS_BYTES for sz in det_by_ver.values())
            or any(sz >= cls.MIN_ACTIONS_BYTES for sz in act_by_ver.values())
        )
        all_lb_vers = set(det_by_ver.keys()) | set(act_by_ver.keys())
        has_ver_pair = any(
            sum_by_ver.get(v, 0) >= cls.MIN_SYNTHESIS_BYTES
            and max(det_by_ver.get(v, 0), act_by_ver.get(v, 0))
            >= cls.MIN_ACTIONS_BYTES
            for v in (set(sum_by_ver.keys()) & all_lb_vers)
        )
        has_legacy = (
            any(
                sz >= cls.MIN_SYNTHESIS_BYTES
                for sz in inv["meta_by_ver"].values()
            )
            or sizes.get(cls.META_MD_FILENAME, 0) >= cls.MIN_SYNTHESIS_BYTES
            or (
                sizes.get(cls.LEGACY_EXEC_SUMMARY_MD_FILENAME, 0)
                >= cls.MIN_SYNTHESIS_BYTES
                and sizes.get(cls.LEGACY_ACTION_ITEMS_MD_FILENAME, 0)
                >= cls.MIN_ACTIONS_BYTES
            )
        )
        modern = (
            has_five_or_unver
            or has_standalone_five
            or has_unver_ver_lb
            or has_ver_pair
        )
        return modern, (modern or has_legacy)

    @classmethod
    def _validateAudioChunks(
        cls,
        audio_chunks: Dict[int, Tuple[int, int]],
        part_md_sizes: Dict[int, int],
        reasons: List[str],
    ) -> None:
        """Append chunk-completeness failure reasons when chunk sets gap."""
        if not audio_chunks:
            return
        declared = {tot for tot, _sz in audio_chunks.values() if tot > 0}
        expected_total = max(declared) if declared else len(audio_chunks)
        expected_idx = set(range(1, expected_total + 1))
        valid_idx = {
            idx for idx, (_tot, sz) in audio_chunks.items() if sz > 0
        }
        if len(declared) > 1 or valid_idx != expected_idx:
            reasons.append(
                f"audio chunk set incomplete ({len(valid_idx)}/{expected_total})"
            )
            return
        ready_md = sum(
            1
            for idx in expected_idx
            if part_md_sizes.get(idx, 0) >= cls.MIN_PART_MD_BYTES
        )
        if ready_md < expected_total:
            reasons.append(
                f"chunk transcripts incomplete "
                f"({ready_md}/{expected_total} part .md files)"
            )

    @classmethod
    def inspectRecordingDir(cls, rec_dir: Path) -> Dict[str, Any]:
        """Evaluate two-tier completion invariants across 5-file and _vN dirs."""
        resolved = Path(rec_dir).expanduser().resolve()
        if not resolved.is_dir():
            return {
                "rec_dir": resolved,
                "name": resolved.name,
                "eligible": False,
                "already_cleaned": False,
                "reasons": ["not_a_directory"],
                "partial_files": [],
                "removable_files": [],
                "removable_bytes": 0,
            }

        inv = cls._collectDirInventory(resolved)
        sizes = inv["sizes"]
        reasons: List[str] = []

        is_audio_item = cls._hasAudioFootprint(list(sizes.keys()))
        if is_audio_item and sizes.get(cls.SOURCE_AUDIO_FILENAME, 0) <= 0:
            reasons.append(f"{cls.SOURCE_AUDIO_FILENAME} missing or 0 B")

        cls._validateAudioChunks(
            inv["audio_chunks"], inv["part_md_sizes"], reasons
        )

        eff_conv = max(
            sizes.get(cls.CONVERSATION_MD_FILENAME, 0),
            max(inv["conv_by_ver"].values(), default=0),
        )
        if eff_conv < cls.MIN_CONVERSATION_BYTES:
            reasons.append(
                f"conversation(_vN).md < {cls.MIN_CONVERSATION_BYTES} B "
                f"({eff_conv} B)"
            )

        modern_syn, any_syn = cls._hasCompleteSynthesis(inv)
        trans_bytes = sizes.get(cls.TRANSCRIPT_MD_FILENAME, 0)
        if (modern_syn or not is_audio_item) and (
            trans_bytes < cls.MIN_TRANSCRIPT_BYTES
        ):
            reasons.append(
                f"{cls.TRANSCRIPT_MD_FILENAME} < {cls.MIN_TRANSCRIPT_BYTES} B "
                f"({trans_bytes} B)"
            )
        if not any_syn:
            reasons.append(
                "missing synthesis (>=200 B summary.md + "
                "details.md/details_vN.md, or legacy equivalents)"
            )
        if inv["partial_files"]:
            reasons.append(
                f"{len(inv['partial_files'])} .partial file(s) present"
            )

        eligible = len(reasons) == 0
        return {
            "rec_dir": resolved,
            "name": resolved.name,
            "is_audio_item": is_audio_item,
            "eligible": eligible,
            "already_cleaned": eligible and len(inv["removable_paths"]) == 0,
            "reasons": reasons,
            "partial_files": inv["partial_files"],
            "removable_files": inv["removable_paths"],
            "removable_bytes": inv["removable_bytes"],
        }

    @classmethod
    def cleanRecordingDir(
        cls, rec_dir: Path, dry_run: bool = False
    ) -> Dict[str, Any]:
        """Clean removable intermediates in rec_dir and sync item symlink."""
        report = cls.inspectRecordingDir(rec_dir)
        removed_names: List[str] = []
        reclaimed_bytes = 0

        if report["eligible"] and report["removable_files"]:
            for fpath in report["removable_files"]:
                fsize = fpath.stat().st_size if fpath.exists() else 0
                if not dry_run:
                    fpath.unlink(missing_ok=True)
                removed_names.append(fpath.name)
                reclaimed_bytes += fsize

        target_dir = report["rec_dir"]
        has_modern_regular = (
            target_dir / cls.ANALYSIS_MD_FILENAME
        ).is_file() or (target_dir / cls.DETAILS_MD_FILENAME).is_file()
        symlink_res = SymlinkMaintainer.syncItemSymlink(
            target_dir,
            dry_run=dry_run,
            replace_regular_file=not has_modern_regular,
        )

        return {
            **report,
            "dry_run": dry_run,
            "removed_names": removed_names,
            "reclaimed_bytes": reclaimed_bytes,
            "symlink_updated": symlink_res["updated"],
            "symlink_target": symlink_res["target"],
        }

    @classmethod
    def _looksLikeRecordingDir(cls, directory: Path) -> bool:
        """Return True if directory is an item leaf rather than a root."""
        if (directory / cls.PROJECT_JSON_FILENAME).is_file():
            return False
        markers = (
            cls.SOURCE_AUDIO_FILENAME,
            cls.TRANSCRIPT_MD_FILENAME,
            cls.CONTEXT_MD_FILENAME,
            cls.ANALYSIS_MD_FILENAME,
            cls.SUMMARY_MD_FILENAME,
            cls.DETAILS_MD_FILENAME,
            cls.CONVERSATION_MD_FILENAME,
        )
        if any((directory / m).exists() for m in markers):
            return True
        return any(
            cls.VERSIONED_PROTECTED_RE.match(p.name)
            or cls.isPartialFilename(p.name)
            for p in directory.iterdir()
        )

    @classmethod
    def discoverRecordingDirs(cls, inputs: Sequence[str | Path]) -> List[Path]:
        """Discover unique candidate item directories across input roots."""
        discovered: Dict[str, Path] = {}
        for raw in inputs:
            target = Path(raw).expanduser().resolve()
            if not target.exists():
                continue
            if target.is_file():
                parent = target.parent
                if cls._looksLikeRecordingDir(parent):
                    discovered[str(parent)] = parent
                continue
            if cls._looksLikeRecordingDir(target):
                discovered[str(target)] = target
                continue
            for child in sorted(target.iterdir(), key=lambda p: p.name):
                if (
                    not child.is_dir()
                    or child.name.startswith(".")
                    or child.name in cls.SKIP_DIR_NAMES
                ):
                    continue
                if cls._looksLikeRecordingDir(child):
                    discovered[str(child)] = child
                else:
                    for sub in sorted(child.iterdir(), key=lambda p: p.name):
                        if (
                            sub.is_dir()
                            and not sub.name.startswith(".")
                            and sub.name not in cls.SKIP_DIR_NAMES
                            and cls._looksLikeRecordingDir(sub)
                        ):
                            discovered[str(sub)] = sub
        return [discovered[k] for k in sorted(discovered.keys())]

    @classmethod
    def cleanTargets(
        cls, inputs: Sequence[str | Path], dry_run: bool = False
    ) -> Dict[str, Any]:
        """Inspect and clean discovered item folders and sync rollup links."""
        rec_dirs = cls.discoverRecordingDirs(inputs)
        results: List[Dict[str, Any]] = []
        eligible_count = 0
        cleaned_dirs_count = 0
        already_clean_count = 0
        skipped_incomplete_count = 0
        removed_files_count = 0
        reclaimed_bytes = 0
        symlinks_updated_count = 0

        parent_dirs: set[Path] = set()
        for raw in inputs:
            p = Path(raw).expanduser().resolve()
            if p.is_dir():
                parent_dirs.add(p)

        for rec_dir in rec_dirs:
            parent_dirs.add(rec_dir.parent)
            res = cls.cleanRecordingDir(rec_dir, dry_run=dry_run)
            results.append(res)
            if res.get("symlink_updated"):
                symlinks_updated_count += 1
            if res["eligible"]:
                eligible_count += 1
                if res["removed_names"]:
                    cleaned_dirs_count += 1
                    removed_files_count += len(res["removed_names"])
                    reclaimed_bytes += res["reclaimed_bytes"]
                else:
                    already_clean_count += 1
            else:
                skipped_incomplete_count += 1

        for pdir in sorted(parent_dirs):
            for r_up in SymlinkMaintainer.syncRollupSymlinks(
                pdir, dry_run=dry_run
            ):
                if r_up["updated"]:
                    symlinks_updated_count += 1

        return {
            "dry_run": dry_run,
            "inspected_count": len(rec_dirs),
            "eligible_count": eligible_count,
            "cleaned_dirs_count": cleaned_dirs_count,
            "already_clean_count": already_clean_count,
            "skipped_incomplete_count": skipped_incomplete_count,
            "removed_files_count": removed_files_count,
            "reclaimed_bytes": reclaimed_bytes,
            "symlinks_updated_count": symlinks_updated_count,
            "results": results,
        }

    @classmethod
    def retireLegacyExtension(
        cls,
        audiox_project_root: Path,
        dry_run: bool = False,
        force: bool = False,
    ) -> Dict[str, Any]:
        """Remove retired MV3 ext/, manifests, and unreferenced common JS."""
        return LegacyArtifactRetirer.retireLegacyExtension(
            audiox_project_root, dry_run=dry_run, force=force
        )

    @classmethod
    def retireTopLevelShims(
        cls, audiox_project_root: Path, dry_run: bool = False
    ) -> Dict[str, Any]:
        """Remove retired top-level mxy.audio shims, shim tests, and *.bak."""
        return LegacyArtifactRetirer.retireTopLevelShims(
            audiox_project_root, dry_run=dry_run
        )

    # Compatibility alias for isPartialFilename until CLEAN-SHIMS.
    is_partial_filename = isPartialFilename
    # Compatibility alias for isProtectedFilename until CLEAN-SHIMS.
    is_protected_filename = isProtectedFilename
    # Compatibility alias for isRemovableIntermediate until CLEAN-SHIMS.
    is_removable_intermediate = isRemovableIntermediate
    # Compatibility alias for inspectRecordingDir until CLEAN-SHIMS.
    inspect_recording_dir = inspectRecordingDir
    # Compatibility alias for cleanRecordingDir until CLEAN-SHIMS.
    clean_recording_dir = cleanRecordingDir
    # Compatibility alias for discoverRecordingDirs until CLEAN-SHIMS.
    discover_recording_dirs = discoverRecordingDirs
    # Compatibility alias for cleanTargets until CLEAN-SHIMS.
    clean_targets = cleanTargets
    # Compatibility alias for retireLegacyExtension until CLEAN-SHIMS.
    retire_legacy_extension = retireLegacyExtension
