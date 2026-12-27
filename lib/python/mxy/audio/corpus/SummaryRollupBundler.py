"""Summary and 5-file brief rollup facade over AnalysisRollupBundler."""

from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from .AnalysisRollupBundler import AnalysisRollupBundler


class SummaryRollupBundler(AnalysisRollupBundler):
    """Bundles Layer-B1 summary.md briefs with analysis.md Sec-1 fallbacks."""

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
        """Discover item briefs reading Layer-B1 summary.md first."""
        return super().discoverCandidates(
            audiox_root=audiox_root,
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
        """Write sentinel-guarded brief rollup reading summary.md first."""
        return super().bundleToFile(
            audiox_root=audiox_root,
            output_path=output_path,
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

    # Compatibility alias for discoverCandidates until CLEAN-SHIMS.
    discover_candidates = discoverCandidates
    # Compatibility alias for bundleToFile until CLEAN-SHIMS.
    bundle_to_file = bundleToFile
