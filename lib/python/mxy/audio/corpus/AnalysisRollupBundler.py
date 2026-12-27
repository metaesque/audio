"""Cross-collection context.md, summary.md, and analysis.md rollup bundler."""

from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # AtomicFileWriter  # noqa: E402

from .RollupMarkdownRenderer import RollupMarkdownRenderer  # noqa: E402


class AnalysisRollupBundler:
    """Discovers and bundles item context.md, summary.md, or analysis.md."""

    ANALYSIS_MD_FILENAME: str = RollupMarkdownRenderer.ANALYSIS_MD_FILENAME
    SUMMARY_MD_FILENAME: str = RollupMarkdownRenderer.SUMMARY_MD_FILENAME
    DETAILS_MD_FILENAME: str = "details.md"
    CONTEXT_MD_FILENAME: str = RollupMarkdownRenderer.CONTEXT_MD_FILENAME
    MIN_BRIEF_BYTES: int = 80
    MIN_SUMMARY_BYTES: int = 200
    HEADER_SCAN_LINES: int = RollupMarkdownRenderer.HEADER_SCAN_LINES
    DEFAULT_RECENT_ANCHOR_COUNT: int = (
        RollupMarkdownRenderer.DEFAULT_RECENT_ANCHOR_COUNT
    )
    SKIP_DIR_NAMES = frozenset(
        {"_legacy_archive", "legacy", "old", ".git", "__pycache__"}
    )

    @staticmethod
    def resolveBundleKind(
        include_summary: bool,
        include_context: bool,
        include_analysis: bool = False,
    ) -> str:
        """Validate mode flags and return canonical rollup bundle_kind slug."""
        return RollupMarkdownRenderer.resolveBundleKind(
            include_summary,
            include_context,
            include_analysis=include_analysis,
        )

    @staticmethod
    def normalizeYmdBound(raw_ymd: Optional[str]) -> Optional[str]:
        """Normalize YYYY-MM-DD or YYYYmmdd into an 8-digit string, or None."""
        return RollupMarkdownRenderer.normalizeYmdBound(raw_ymd)

    @classmethod
    def extractItemDateYmd(cls, folder_name: str) -> str:
        """Extract 8-digit YYYYmmdd prefix from folder_name (or '00000000')."""
        return RollupMarkdownRenderer.extractItemDateYmd(folder_name)

    @staticmethod
    def formatIsoDate(ymd: str) -> str:
        """Format 8-digit YYYYmmdd as YYYY-MM-DD (or Unknown-Date)."""
        return RollupMarkdownRenderer.formatIsoDate(ymd)

    @classmethod
    def isLegacyLayerASummary(
        cls, markdown_text: str, analysis_text: str = ""
    ) -> bool:
        """Return True when summary text is a legacy Layer-A ledger or copy."""
        return RollupMarkdownRenderer.isLegacyLayerASummary(
            markdown_text, analysis_text=analysis_text
        )

    @classmethod
    def extractAnalysisSection1(cls, markdown_text: str) -> str:
        """Extract H1 header plus Section 1 from analysis.md without JSONL."""
        return RollupMarkdownRenderer.extractAnalysisSection1(markdown_text)

    @classmethod
    def resolveExplicitItemPath(
        cls, audiox_root: Path, raw_item: str | Path
    ) -> Path:
        """Resolve an explicit item path against audiox_root or filesystem."""
        known_leaves = (
            cls.ANALYSIS_MD_FILENAME,
            cls.SUMMARY_MD_FILENAME,
            cls.DETAILS_MD_FILENAME,
            cls.CONTEXT_MD_FILENAME,
        )
        raw_p = Path(raw_item).expanduser()
        if raw_p.is_file() and raw_p.name in known_leaves:
            return raw_p.parent.resolve()
        if raw_p.is_dir() and (
            any((raw_p / leaf).is_file() for leaf in known_leaves)
            or (raw_p / "transcript.md").is_file()
            or (raw_p / "original.m4a").exists()
        ):
            return raw_p.resolve()

        cand = (audiox_root / str(raw_item).lstrip("/")).resolve()
        if cand.is_file() and cand.name in known_leaves:
            return cand.parent
        if cand.is_dir():
            return cand
        raise FileNotFoundError(
            f"Item folder not found under {audiox_root} or disk: {raw_item}"
        )

    @staticmethod
    def _readRegularUtf8(path: Path, min_bytes: int = 1) -> str:
        if not path.is_file() or path.is_symlink():
            return ""
        try:
            if path.stat().st_size < min_bytes:
                return ""
            txt = path.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            return ""
        return txt if len(txt.encode("utf-8")) >= min_bytes else ""

    @classmethod
    def _readValidContext(cls, item_dir: Path) -> Tuple[Optional[Path], str]:
        ctx_path = item_dir / cls.CONTEXT_MD_FILENAME
        txt = cls._readRegularUtf8(ctx_path, min_bytes=1)
        return (ctx_path, txt) if txt else (None, "")

    @classmethod
    def _readBriefOrFallback(
        cls, item_dir: Path
    ) -> Tuple[Optional[Path], str, str]:
        ana_path = item_dir / cls.ANALYSIS_MD_FILENAME
        sum_path = item_dir / cls.SUMMARY_MD_FILENAME
        ana_txt = cls._readRegularUtf8(ana_path, min_bytes=cls.MIN_SUMMARY_BYTES)
        raw_sum = cls._readRegularUtf8(sum_path, min_bytes=cls.MIN_BRIEF_BYTES)

        if raw_sum:
            is_layer_b_brief = RollupMarkdownRenderer.hasHeaderKey(
                raw_sum, ("project_version", "layer_b_epoch")
            )
            min_req = (
                cls.MIN_BRIEF_BYTES
                if (ana_txt or is_layer_b_brief)
                else cls.MIN_SUMMARY_BYTES
            )
            if len(raw_sum.encode("utf-8")) >= min_req and not (
                ana_txt and cls.isLegacyLayerASummary(raw_sum, ana_txt)
            ):
                return sum_path, raw_sum, cls.SUMMARY_MD_FILENAME

        if ana_txt:
            sec1 = cls.extractAnalysisSection1(ana_txt)
            if len(sec1.encode("utf-8")) >= cls.MIN_BRIEF_BYTES:
                return ana_path, sec1, "analysis.md (Section 1)"

        leg_sum = cls._readRegularUtf8(sum_path, min_bytes=cls.MIN_SUMMARY_BYTES)
        if leg_sum:
            return sum_path, leg_sum, cls.SUMMARY_MD_FILENAME
        return None, "", ""

    @classmethod
    def _readAnalysisOrFallback(
        cls, item_dir: Path
    ) -> Tuple[Optional[Path], str, str]:
        ana_path = item_dir / cls.ANALYSIS_MD_FILENAME
        ana_txt = cls._readRegularUtf8(ana_path, min_bytes=cls.MIN_SUMMARY_BYTES)
        if ana_txt:
            return ana_path, ana_txt, cls.ANALYSIS_MD_FILENAME

        sum_path = item_dir / cls.SUMMARY_MD_FILENAME
        sum_txt = cls._readRegularUtf8(sum_path, min_bytes=cls.MIN_SUMMARY_BYTES)
        if sum_txt and cls.isLegacyLayerASummary(sum_txt):
            return sum_path, sum_txt, cls.SUMMARY_MD_FILENAME
        return None, "", ""

    @classmethod
    def _resolveCandidateDirs(
        cls,
        resolved_root: Path,
        collections: Optional[Sequence[str]],
        explicit_items: Optional[Sequence[str | Path]],
    ) -> List[Tuple[str, Path]]:
        raw_dirs: List[Tuple[str, Path]] = []
        if explicit_items:
            seen = set()
            for raw_it in explicit_items:
                item_dir = cls.resolveExplicitItemPath(resolved_root, raw_it)
                key = str(item_dir)
                if key in seen:
                    continue
                seen.add(key)
                col_name = (
                    item_dir.parent.name
                    if item_dir.parent != resolved_root
                    else "root"
                )
                raw_dirs.append((col_name, item_dir))
            return raw_dirs

        if not resolved_root.is_dir():
            raise FileNotFoundError(
                f"audiox directory not found: {resolved_root}"
            )
        if collections:
            col_names = [
                c.strip().strip("/") for c in collections if c.strip()
            ]
        else:
            col_names = [
                d.name
                for d in sorted(resolved_root.iterdir(), key=lambda p: p.name)
                if d.is_dir()
                and not d.name.startswith(".")
                and d.name not in cls.SKIP_DIR_NAMES
            ]
        for col in col_names:
            col_dir = resolved_root / col
            if not col_dir.is_dir():
                continue
            for child in sorted(col_dir.iterdir(), key=lambda p: p.name):
                if (
                    child.is_dir()
                    and not child.name.startswith(".")
                    and child.name not in cls.SKIP_DIR_NAMES
                ):
                    raw_dirs.append((col, child))
        return raw_dirs

    @classmethod
    def _evaluateItemDir(
        cls,
        col_name: str,
        item_dir: Path,
        ymd: str,
        bundle_kind: str,
        include_context: bool,
        require_context: bool,
    ) -> Tuple[Optional[Dict[str, Any]], Optional[str], Optional[str]]:
        want_primary = bundle_kind != "context"
        want_forensic = bundle_kind in ("analysis", "context_analysis")
        if want_primary:
            p_path, p_txt, p_src = (
                cls._readAnalysisOrFallback(item_dir)
                if want_forensic
                else cls._readBriefOrFallback(item_dir)
            )
        else:
            p_path, p_txt, p_src = None, "", ""

        ctx_path, ctx_txt = (
            cls._readValidContext(item_dir) if include_context else (None, "")
        )
        has_primary = bool(p_path and p_txt)
        has_ctx = bool(ctx_path and ctx_txt)
        rel_label = f"{col_name}/{item_dir.name}"

        if bundle_kind in ("summaries", "analysis") and not has_primary:
            return None, rel_label, None
        if bundle_kind == "context" and not has_ctx:
            return None, None, rel_label
        if bundle_kind not in ("summaries", "analysis", "context"):
            if require_context and not has_ctx:
                return None, None, rel_label
            if not has_primary and not has_ctx:
                return None, rel_label, None

        raw_size = len(ctx_txt.encode("utf-8")) + len(p_txt.encode("utf-8"))
        ana_p = p_path if p_src.startswith("analysis.md") else None
        return (
            {
                "collection": col_name,
                "item_dir": item_dir,
                "name": item_dir.name,
                "ymd": ymd,
                "summary_path": p_path,
                "analysis_path": ana_p,
                "context_path": ctx_path,
                "summary_text": p_txt,
                "summary_source": p_src,
                "context_text": ctx_txt,
                "has_summary": has_primary,
                "has_context": has_ctx,
                "size_bytes": raw_size,
            },
            None,
            None,
        )

    @classmethod
    def _finalizeSelection(
        cls,
        eligible: List[Dict[str, Any]],
        norm_start: Optional[str],
        norm_end: Optional[str],
        limit: Optional[int],
        reverse: bool,
    ) -> Tuple[List[Dict[str, Any]], str, str, str]:
        eligible.sort(key=lambda e: (e["ymd"], e["name"], e["collection"]))
        if limit is not None and int(limit) > 0 and len(eligible) > int(limit):
            eligible = eligible[-int(limit) :]
        if reverse:
            eligible = list(reversed(eligible))
        valid_ymds = [e["ymd"] for e in eligible if e["ymd"] != "00000000"]
        eff_start = min(valid_ymds) if valid_ymds else (norm_start or "00000000")
        eff_end = max(valid_ymds) if valid_ymds else (norm_end or "00000000")
        used_cols = sorted({e["collection"] for e in eligible})
        scope_slug = (
            used_cols[0]
            if len(used_cols) == 1
            else ("multi" if len(used_cols) > 1 else "empty")
        )
        return eligible, eff_start, eff_end, scope_slug

    @classmethod
    def discoverCandidates(
        cls,
        audiox_root: Path,
        collections: Optional[Sequence[str]] = None,
        explicit_items: Optional[Sequence[str | Path]] = None,
        start_ymd: Optional[str] = None,
        end_ymd: Optional[str] = None,
        limit: Optional[int] = None,
        reverse: bool = False,
        include_summary: bool = True,
        include_context: bool = False,
        require_context: bool = False,
        include_analysis: bool = False,
    ) -> Dict[str, Any]:
        """Discover, filter, and order item directories matching mode flags."""
        bundle_kind = cls.resolveBundleKind(
            include_summary, include_context, include_analysis=include_analysis
        )
        resolved_root = Path(audiox_root).expanduser().resolve()
        norm_start = cls.normalizeYmdBound(start_ymd)
        norm_end = cls.normalizeYmdBound(end_ymd)
        if norm_start and norm_end and norm_start > norm_end:
            raise ValueError(
                f"--start ({norm_start}) cannot exceed --end ({norm_end})."
            )

        raw_dirs = cls._resolveCandidateDirs(
            resolved_root, collections, explicit_items
        )
        eligible: List[Dict[str, Any]] = []
        skipped_sum: List[str] = []
        skipped_ctx: List[str] = []

        for col_name, item_dir in raw_dirs:
            ymd = cls.extractItemDateYmd(item_dir.name)
            if norm_start and ymd != "00000000" and ymd < norm_start:
                continue
            if norm_end and ymd != "00000000" and ymd > norm_end:
                continue
            if (
                (norm_start or norm_end)
                and ymd == "00000000"
                and not explicit_items
            ):
                continue
            entry, skip_p, skip_c = cls._evaluateItemDir(
                col_name,
                item_dir,
                ymd,
                bundle_kind,
                include_context,
                require_context,
            )
            if skip_p:
                skipped_sum.append(skip_p)
            elif skip_c:
                skipped_ctx.append(skip_c)
            elif entry is not None:
                eligible.append(entry)

        selected, eff_start, eff_end, scope_slug = cls._finalizeSelection(
            eligible, norm_start, norm_end, limit, reverse
        )
        return {
            "bundle_kind": bundle_kind,
            "selected": selected,
            "skipped_missing_summary": skipped_sum,
            "skipped_missing_context": skipped_ctx,
            "start_ymd": eff_start,
            "end_ymd": eff_end,
            "scope_slug": scope_slug,
            "reverse": reverse,
        }

    @classmethod
    def renderRollupMarkdown(
        cls,
        selected_entries: Sequence[Dict[str, Any]],
        scope_slug: str,
        start_ymd: str,
        end_ymd: str,
        reverse: bool = False,
        include_summary: bool = True,
        include_context: bool = False,
        include_analysis: bool = False,
    ) -> Tuple[str, Dict[str, Any]]:
        """Render zero-backtick rollup Markdown via RollupMarkdownRenderer."""
        return RollupMarkdownRenderer.renderRollupMarkdown(
            selected_entries=selected_entries,
            scope_slug=scope_slug,
            start_ymd=start_ymd,
            end_ymd=end_ymd,
            reverse=reverse,
            include_summary=include_summary,
            include_context=include_context,
            include_analysis=include_analysis,
        )

    @classmethod
    def defaultOutputFilename(
        cls,
        scope_slug: str,
        start_ymd: str,
        end_ymd: str,
        include_summary: bool = True,
        include_context: bool = False,
        include_analysis: bool = False,
    ) -> str:
        """Return canonical rollup_kind_scope_start_to_end.md filename."""
        return RollupMarkdownRenderer.defaultOutputFilename(
            scope_slug,
            start_ymd,
            end_ymd,
            include_summary=include_summary,
            include_context=include_context,
            include_analysis=include_analysis,
        )

    @classmethod
    def bundleToFile(
        cls,
        audiox_root: Path,
        output_path: Optional[Path] = None,
        collections: Optional[Sequence[str]] = None,
        explicit_items: Optional[Sequence[str | Path]] = None,
        start_ymd: Optional[str] = None,
        end_ymd: Optional[str] = None,
        limit: Optional[int] = None,
        reverse: bool = False,
        include_summary: bool = True,
        include_context: bool = False,
        require_context: bool = False,
        include_analysis: bool = False,
    ) -> Dict[str, Any]:
        """Discover, render, and atomically write a cross-collection rollup."""
        resolved_root = Path(audiox_root).expanduser().resolve()
        disc = cls.discoverCandidates(
            audiox_root=resolved_root,
            collections=collections,
            explicit_items=explicit_items,
            start_ymd=start_ymd,
            end_ymd=end_ymd,
            limit=limit,
            reverse=reverse,
            include_summary=include_summary,
            include_context=include_context,
            require_context=require_context,
            include_analysis=include_analysis,
        )
        md_text, meta = cls.renderRollupMarkdown(
            selected_entries=disc["selected"],
            scope_slug=disc["scope_slug"],
            start_ymd=disc["start_ymd"],
            end_ymd=disc["end_ymd"],
            reverse=reverse,
            include_summary=include_summary,
            include_context=include_context,
            include_analysis=include_analysis,
        )
        target_out = (
            Path(output_path).expanduser().resolve()
            if output_path is not None
            else (
                resolved_root
                / cls.defaultOutputFilename(
                    disc["scope_slug"],
                    disc["start_ymd"],
                    disc["end_ymd"],
                    include_summary=include_summary,
                    include_context=include_context,
                    include_analysis=include_analysis,
                )
            )
        )
        workspace.AtomicFileWriter.write_text_atomic(target_out, md_text)
        return {
            **meta,
            "output_path": target_out,
            "skipped_missing_summary": disc["skipped_missing_summary"],
            "skipped_missing_context": disc["skipped_missing_context"],
        }

    # Compatibility alias for resolveBundleKind until CLEAN-SHIMS.
    resolve_bundle_kind = resolveBundleKind
    # Compatibility alias for normalizeYmdBound until CLEAN-SHIMS.
    normalize_ymd_bound = normalizeYmdBound
    # Compatibility alias for extractItemDateYmd until CLEAN-SHIMS.
    extract_item_date_ymd = extractItemDateYmd
    # Compatibility alias for formatIsoDate until CLEAN-SHIMS.
    format_iso_date = formatIsoDate
    # Compatibility alias for isLegacyLayerASummary until CLEAN-SHIMS.
    is_legacy_layer_a_summary = isLegacyLayerASummary
    # Compatibility alias for extractAnalysisSection1 until CLEAN-SHIMS.
    extract_analysis_section1 = extractAnalysisSection1
    # Compatibility alias for resolveExplicitItemPath until CLEAN-SHIMS.
    resolve_explicit_item_path = resolveExplicitItemPath
    # Compatibility alias for discoverCandidates until CLEAN-SHIMS.
    discover_candidates = discoverCandidates
    # Compatibility alias for renderRollupMarkdown until CLEAN-SHIMS.
    render_rollup_markdown = renderRollupMarkdown
    # Compatibility alias for defaultOutputFilename until CLEAN-SHIMS.
    default_output_filename = defaultOutputFilename
    # Compatibility alias for bundleToFile until CLEAN-SHIMS.
    bundle_to_file = bundleToFile
