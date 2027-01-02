"""Collection-scoped 5-file readiness and chunk status auditor for audiox."""

from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_LIB_PYTHON = Path(__file__).resolve().parents[3]
_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
for _cand in (_COMMON_LIB, _LIB_PYTHON):
    if _cand.is_dir() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

from mxy.audio import core  # AudioxProjectConfig, AudioxWorkspacePaths, SymlinkMaintainer  # noqa: E402

from .ConversationAssembler import ConversationAssembler  # noqa: E402
from .ReadinessTableFormatter import ReadinessTableFormatter  # noqa: E402


class ReadinessAuditor:
    """Audits chunk transcription, 5-file synthesis, and HTML readiness."""

    DEFAULT_COLLECTIONS: Tuple[str, ...] = ("meetings", "moonshots", "misc")
    STAGE_FIVE_FILE: str = "five_file_complete"
    STAGE_LEGACY_SYNTH: str = "legacy_synthesized"
    STAGE_TRANSCRIPT_PENDING: str = "transcript_pending_synthesis"
    STAGE_RAW_AUDIO: str = "raw_audio_pending_transcription"
    STAGE_CONTEXT_OR_EMPTY: str = "context_or_empty"
    STAGE_ORDER: Tuple[str, ...] = (
        STAGE_FIVE_FILE,
        STAGE_LEGACY_SYNTH,
        STAGE_TRANSCRIPT_PENDING,
        STAGE_RAW_AUDIO,
        STAGE_CONTEXT_OR_EMPTY,
    )
    SKIP_DIRS = frozenset(
        {
            "_legacy_archive",
            "legacy",
            "old",
            ".git",
            "__pycache__",
            "sprint_waves",
        }
    )
    PART_M4A_RE = re.compile(
        r"^(part\d+_of_\d+_\d{2}h\d{2}m\d{2}s_to_\d{2}h\d{2}m\d{2}s)\.m4a$",
        re.IGNORECASE,
    )
    PART_MD_RE = re.compile(
        r"^(part\d+_of_\d+_\d{2}h\d{2}m\d{2}s_to_\d{2}h\d{2}m\d{2}s)\.md$",
        re.IGNORECASE,
    )

    def __init__(
        self, paths: Optional[core.AudioxWorkspacePaths] = None
    ) -> None:
        """Bind AudioxWorkspacePaths without relying on Path.cwd()."""
        self.paths = paths or core.AudioxWorkspacePaths()

    @classmethod
    def normalizeCollections(
        cls, collections: Optional[Sequence[str]] = None
    ) -> Tuple[str, ...]:
        """Normalize comma-split or sequence collection names deterministically."""
        if not collections:
            return cls.DEFAULT_COLLECTIONS
        cleaned: List[str] = []
        for raw in collections:
            for token in str(raw or "").split(","):
                slug = token.strip()
                if not slug:
                    continue
                if (
                    slug.startswith(".")
                    or "/" in slug
                    or "\\" in slug
                    or slug in cls.SKIP_DIRS
                ):
                    raise ValueError(f"Invalid audiox collection slug: {slug!r}")
                if slug not in cleaned:
                    cleaned.append(slug)
        return tuple(cleaned) if cleaned else cls.DEFAULT_COLLECTIONS

    @classmethod
    def resolveCollectionDirs(
        cls,
        audiox_root: Path,
        collections: Optional[Sequence[str]] = None,
    ) -> List[Path]:
        """Return existing collection directories under audiox_root in order."""
        root = Path(audiox_root).expanduser().resolve()
        if not root.is_dir():
            return []
        found: List[Path] = []
        for slug in cls.normalizeCollections(collections):
            col_dir = root / slug
            if col_dir.is_dir():
                found.append(col_dir)
        return found

    @staticmethod
    def _isNonemptyRegular(path: Path) -> bool:
        """Return True when path is a non-symlink regular file with >0 bytes."""
        return path.is_file() and not path.is_symlink() and path.stat().st_size > 0

    @staticmethod
    def _formatRel(projects_root: Optional[Path], target: Path) -> str:
        """Format target relative to projects_root when contained inside it."""
        resolved = Path(target).expanduser().resolve()
        if projects_root is None:
            return resolved.as_posix()
        root = Path(projects_root).expanduser().resolve()
        try:
            return resolved.relative_to(root).as_posix()
        except ValueError:
            return resolved.as_posix()

    @classmethod
    def _countItemChunks(
        cls, resolved: Path, has_transcript: bool
    ) -> Tuple[int, int, int]:
        """Return (part_m4a_count, part_md_count, pending_chunk_count)."""
        m4a_stems: List[str] = []
        md_stems: set[str] = set()
        for entry in sorted(resolved.iterdir(), key=lambda p: p.name):
            if not cls._isNonemptyRegular(entry):
                continue
            m_audio = cls.PART_M4A_RE.match(entry.name)
            if m_audio:
                m4a_stems.append(m_audio.group(1).lower())
                continue
            m_text = cls.PART_MD_RE.match(entry.name)
            if m_text:
                md_stems.add(m_text.group(1).lower())
        pending = (
            0
            if has_transcript
            else sum(1 for stem in m4a_stems if stem not in md_stems)
        )
        return len(m4a_stems), len(md_stems), pending

    @classmethod
    def _classifyStage(
        cls,
        has_orig: bool,
        part_m4a_count: int,
        has_tr: bool,
        has_ana: bool,
        has_sum: bool,
        is_legacy_sum: bool,
        has_details: bool,
    ) -> str:
        """Classify an item directory into one of the five canonical stages."""
        if (
            has_tr
            and has_ana
            and has_sum
            and not is_legacy_sum
            and has_details
        ):
            return cls.STAGE_FIVE_FILE
        if has_ana or has_sum or has_details:
            return cls.STAGE_LEGACY_SYNTH
        if has_tr:
            return cls.STAGE_TRANSCRIPT_PENDING
        if has_orig or part_m4a_count > 0:
            return cls.STAGE_RAW_AUDIO
        return cls.STAGE_CONTEXT_OR_EMPTY

    @staticmethod
    def _scanTranscriptSpeakers(
        tr_path: Path, has_transcript: bool
    ) -> Tuple[int, int]:
        """Return (unknown_speaker_count, unknown_turn_count) for tr_path."""
        if not has_transcript:
            return 0, 0
        from .SpeakerAuditor import SpeakerAuditor

        raw_md = tr_path.read_text(encoding="utf-8", errors="replace")
        turns = SpeakerAuditor.parseTranscriptTurns(raw_md)
        unk_labels: set[str] = set()
        unk_turns = 0
        for turn in turns:
            if turn.get("is_unknown"):
                unk_labels.add(str(turn.get("speaker") or ""))
                unk_turns += 1
        return len(unk_labels), unk_turns

    @classmethod
    def _inspectSynthesisFiles(
        cls, resolved: Path
    ) -> Tuple[bool, bool, bool, bool, Optional[str]]:
        """Return Layer-A, summary, legacy flag, Layer-B flag, and leaf name."""
        has_ana = cls._isNonemptyRegular(resolved / "analysis.md")
        sum_p = resolved / "summary.md"
        sum_txt = (
            sum_p.read_text(encoding="utf-8", errors="replace").strip()
            if cls._isNonemptyRegular(sum_p)
            else ""
        )
        has_sum = bool(sum_txt)
        is_legacy_sum = (
            ConversationAssembler.isLegacyLayerASummary(sum_txt)
            if has_sum
            else False
        )
        unver_det = resolved / "details.md"
        layer_b = (
            unver_det
            if cls._isNonemptyRegular(unver_det)
            else core.SymlinkMaintainer.resolveActiveLayerBPath(resolved)
        )
        if layer_b is not None and not cls._isNonemptyRegular(layer_b):
            layer_b = None
        return (
            has_ana,
            has_sum,
            is_legacy_sum,
            layer_b is not None,
            layer_b.name if layer_b is not None else None,
        )

    @classmethod
    def inspectItem(
        cls,
        item_dir: Path,
        collection: str = "",
        projects_root: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Inspect one item folder across raw chunks, 5-file DAG, and HTML."""
        resolved = Path(item_dir).expanduser().resolve()
        eff_col = str(collection or resolved.parent.name).strip()
        has_orig = cls._isNonemptyRegular(resolved / "original.m4a")
        has_ctx = cls._isNonemptyRegular(resolved / "context.md")
        tr_p = resolved / "transcript.md"
        has_tr = cls._isNonemptyRegular(tr_p)
        has_ana, has_sum, is_legacy_sum, has_details, layer_b_name = (
            cls._inspectSynthesisFiles(resolved)
        )

        conv_p = resolved / "conversation.md"
        has_conv_symlink = conv_p.is_symlink()
        has_conv_md = cls._isNonemptyRegular(conv_p)
        has_conv_html = cls._isNonemptyRegular(resolved / "conversation.html")

        m4a_cnt, md_cnt, pend_cnt = cls._countItemChunks(resolved, has_tr)
        stage = cls._classifyStage(
            has_orig,
            m4a_cnt,
            has_tr,
            has_ana,
            has_sum,
            is_legacy_sum,
            has_details,
        )
        unk_spks, unk_turns = cls._scanTranscriptSpeakers(tr_p, has_tr)
        display_stage = ReadinessTableFormatter.classifyDisplayStage(
            {"stage": stage, "unknown_turn_count": unk_turns}
        )
        prov = core.ItemProvenanceStore.resolveProvenance(resolved)
        needs_diarize = (
            prov == core.ItemProvenanceStore.PROVENANCE_CAPTION_AUTO
        )
        return {
            "collection": eff_col,
            "item_name": resolved.name,
            "item_dir_rel": cls._formatRel(projects_root, resolved),
            "stage": stage,
            "display_stage": display_stage,
            "transcript_provenance": prov,
            "has_original_m4a": has_orig,
            "has_context_md": has_ctx,
            "has_transcript_md": has_tr,
            "has_analysis_md": has_ana,
            "has_summary_md": has_sum,
            "is_legacy_layer_a_summary": is_legacy_sum,
            "has_details_md": has_details,
            "layer_b_filename": layer_b_name,
            "has_conversation_md": has_conv_md,
            "has_conversation_symlink": has_conv_symlink,
            "has_conversation_html": has_conv_html,
            "part_m4a_count": m4a_cnt,
            "part_md_count": md_cnt,
            "pending_chunk_count": pend_cnt,
            "unknown_speaker_count": unk_spks,
            "unknown_turn_count": unk_turns,
            "needs_chunking": bool(has_orig and not has_tr and m4a_cnt == 0),
            "needs_transcription": stage == cls.STAGE_RAW_AUDIO,
            "needs_diarize_upgrade": needs_diarize,
            "needs_speaker_sanitization": (
                display_stage == ReadinessTableFormatter.DISPLAY_NEEDS_SPEAKERS
            ),
            "needs_v210_synthesis": stage
            in (cls.STAGE_TRANSCRIPT_PENDING, cls.STAGE_LEGACY_SYNTH),
        }

    def auditCollections(
        self,
        project_name: str = "hcip",
        collections: Optional[Sequence[str]] = None,
        audiox_root: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Audit item stages, chunk counts, and view readiness across collections."""
        norm_cols = self.normalizeCollections(collections)
        ax_root = (
            Path(audiox_root).expanduser().resolve()
            if audiox_root is not None
            else self.paths.defaultAudioxRoot(project_name)
        )
        excl_rules = core.AudioxProjectConfig.loadExcludedItems(
            self.paths, project_name=project_name, audio_root=ax_root
        )
        stage_counts: Dict[str, int] = {st: 0 for st in self.STAGE_ORDER}
        display_counts: Dict[str, int] = {
            st: 0 for st in ReadinessTableFormatter.DISPLAY_STAGE_ORDER
        }
        by_collection: Dict[str, int] = {slug: 0 for slug in norm_cols}
        excluded_found: List[str] = []
        items: List[Dict[str, Any]] = []

        for col_dir in self.resolveCollectionDirs(ax_root, norm_cols):
            col_name = col_dir.name
            for child in sorted(col_dir.iterdir(), key=lambda p: p.name):
                if (
                    not child.is_dir()
                    or child.name.startswith((".", "_"))
                    or child.name in self.SKIP_DIRS
                ):
                    continue
                if core.AudioxProjectConfig.isItemExcluded(
                    child.name, excl_rules, collection=col_name
                ):
                    excluded_found.append(child.name)
                    continue
                rec = self.inspectItem(
                    child,
                    collection=col_name,
                    projects_root=self.paths.projects_root,
                )
                items.append(rec)
                stage_counts[rec["stage"]] += 1
                d_st = rec["display_stage"]
                display_counts[d_st] = display_counts.get(d_st, 0) + 1
                by_collection[col_name] = by_collection.get(col_name, 0) + 1

        return {
            "schema_version": 1,
            "project": project_name,
            "audiox_root_rel": self._formatRel(
                self.paths.projects_root, ax_root
            ),
            "collections": list(norm_cols),
            "total_items": len(items),
            "excluded_count": len(excluded_found),
            "excluded_items": excluded_found,
            "collection_counts": by_collection,
            "stage_counts": stage_counts,
            "display_stage_counts": display_counts,
            **self._buildAuditTotals(items),
            "items": items,
        }

    @staticmethod
    def _buildAuditTotals(
        items: Sequence[Mapping[str, Any]]
    ) -> Dict[str, int]:
        """Aggregate chunk, view, provenance, and stage-need item counters."""
        store = core.ItemProvenanceStore
        return {
            "part_m4a_total": sum(int(r["part_m4a_count"]) for r in items),
            "part_md_total": sum(int(r["part_md_count"]) for r in items),
            "pending_chunk_total": sum(
                int(r["pending_chunk_count"]) for r in items
            ),
            "unchunked_raw_count": sum(
                1 for r in items if r["needs_chunking"]
            ),
            "conversation_md_count": sum(
                1 for r in items if r["has_conversation_md"]
            ),
            "conversation_html_count": sum(
                1 for r in items if r["has_conversation_html"]
            ),
            "needs_transcription_count": sum(
                1 for r in items if r["needs_transcription"]
            ),
            "caption_auto_count": sum(
                1
                for r in items
                if r.get("transcript_provenance")
                == store.PROVENANCE_CAPTION_AUTO
            ),
            "audio_diarized_count": sum(
                1
                for r in items
                if r.get("transcript_provenance")
                == store.PROVENANCE_AUDIO_DIARIZED
            ),
            "needs_diarize_upgrade_count": sum(
                1 for r in items if r.get("needs_diarize_upgrade")
            ),
            "needs_speaker_sanitization_count": sum(
                1 for r in items if r["needs_speaker_sanitization"]
            ),
            "unknown_turn_total": sum(
                int(r["unknown_turn_count"]) for r in items
            ),
            "needs_v210_synthesis_count": sum(
                1 for r in items if r["needs_v210_synthesis"]
            ),
        }

    @classmethod
    def renderStatusTable(
        cls, report: Mapping[str, Any], include_items: bool = True
    ) -> str:
        """Render a deterministic zero-backtick <=80-col readiness table."""
        return ReadinessTableFormatter.renderReadinessReport(
            report, include_items=include_items
        )

    # Compatibility alias for normalizeCollections until CLEAN-SHIMS.
    normalize_collections = normalizeCollections
    # Compatibility alias for resolveCollectionDirs until CLEAN-SHIMS.
    resolve_collection_dirs = resolveCollectionDirs
    # Compatibility alias for inspectItem until CLEAN-SHIMS.
    inspect_item = inspectItem
    # Compatibility alias for auditCollections until CLEAN-SHIMS.
    audit_collections = auditCollections
    # Compatibility alias for renderStatusTable until CLEAN-SHIMS.
    render_status_table = renderStatusTable
