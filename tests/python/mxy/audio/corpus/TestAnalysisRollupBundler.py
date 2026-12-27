#!/usr/bin/env python3
"""Unit tests for mxy.audio.corpus.AnalysisRollupBundler."""

from pathlib import Path
import sys
import tempfile
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    Path(__file__).resolve().parents[5] / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import corpus  # AnalysisRollupBundler  # noqa: E402


class TestAnalysisRollupBundler(unittest.TestCase):
    """Verify Option 1B rollup discovery, 5-file fallbacks, and file writes."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_resolveExplicitItemPath_helpers(self) -> None:
        """Delegate mode/date helpers and resolve explicit item directories."""
        bundler = corpus.AnalysisRollupBundler
        self.assertEqual(bundler.resolveBundleKind(True, False), "summaries")
        self.assertEqual(bundler.normalizeYmdBound("2026-11-15"), "20261115")
        self.assertEqual(
            bundler.extractItemDateYmd("20261115-Call"), "20261115"
        )
        self.assertEqual(bundler.formatIsoDate("20261115"), "2026-11-15")

        with tempfile.TemporaryDirectory() as tmp:
            ax = Path(tmp).resolve() / "audio"
            item = ax / "meetings" / "20261115-1000-Explicit"
            item.mkdir(parents=True)
            (item / "summary.md").write_text("# Summary", encoding="utf-8")
            self.assertEqual(
                bundler.resolveExplicitItemPath(
                    ax, "meetings/20261115-1000-Explicit"
                ),
                item,
            )
            self.assertEqual(
                bundler.resolve_explicit_item_path(ax, item / "summary.md"),
                item,
            )
            with self.assertRaises(FileNotFoundError):
                bundler.resolveExplicitItemPath(ax, "meetings/missing")

    def test_bundleToFile_context(self) -> None:
        """Bundle summary-only, context-only, and merged modes cleanly."""
        bundler = corpus.AnalysisRollupBundler
        with tempfile.TemporaryDirectory() as tmp:
            ax = Path(tmp).resolve() / "audio"
            ep_sum = ax / "moonshots" / "20261101-vid1-sum_only"
            mtg_both = ax / "meetings" / "20261107-1354-ToddSite"
            mtg_ctx = ax / "meetings" / "20261113-1426-SimsonLateStart"
            for d in (ep_sum, mtg_both, mtg_ctx):
                d.mkdir(parents=True)

            (ep_sum / "summary.md").write_text(
                "# Ep1 Digest\n" + ("S" * 240), encoding="utf-8"
            )
            (mtg_both / "context.md").write_text(
                "Recording started 12 minutes into site walk.", encoding="utf-8"
            )
            (mtg_both / "summary.md").write_text(
                "# Site Digest\n" + ("M" * 240), encoding="utf-8"
            )
            (mtg_ctx / "context.md").write_text(
                "Quote clarification: 285,000 CAD per genset.", encoding="utf-8"
            )

            sum_res = bundler.bundleToFile(
                audiox_root=ax, include_summary=True, include_context=False
            )
            self.assertEqual(sum_res["bundle_kind"], "summaries")
            self.assertEqual(sum_res["count"], 2)
            sum_txt = sum_res["output_path"].read_text(encoding="utf-8")
            self.assertTrue(
                "\x60" not in sum_txt, self._diag(sum_txt, "\x60", False)
            )
            eof_tag = f"AUDIOX_PACK_EOF_SENTINEL: {sum_res['eof_sentinel']}"
            self.assertTrue(eof_tag in sum_txt, self._diag(sum_txt, eof_tag))

            ctx_res = bundler.bundleToFile(
                audiox_root=ax, include_summary=False, include_context=True
            )
            self.assertEqual(ctx_res["bundle_kind"], "context")
            self.assertEqual(ctx_res["count"], 2)

            both_res = bundler.bundleToFile(
                audiox_root=ax, include_summary=True, include_context=True
            )
            self.assertEqual(both_res["bundle_kind"], "context_summaries")
            self.assertEqual(both_res["count"], 3)
            both_txt = both_res["output_path"].read_text(encoding="utf-8")
            self.assertTrue(
                "SOURCES: context.md + summary.md" in both_txt,
                self._diag(both_txt, "SOURCES: context.md + summary.md"),
            )

            req_res = bundler.bundleToFile(
                audiox_root=ax,
                output_path=ax / "annotated_only.md",
                include_summary=True,
                include_context=True,
                require_context=True,
            )
            self.assertEqual(req_res["count"], 2)

    def test_bundleToFile_analysis(self) -> None:
        """Read analysis.md first in forensic mode with legacy fallback."""
        bundler = corpus.AnalysisRollupBundler
        with tempfile.TemporaryDirectory() as tmp:
            ax = Path(tmp).resolve() / "audio"
            d_5file = ax / "meetings" / "20261201-0900-FiveFileFull"
            d_legacy = ax / "meetings" / "20261202-1000-LegacyLayerA"
            d_b1_only = ax / "meetings" / "20261203-1100-OrphanBriefOnly"
            for d in (d_5file, d_legacy, d_b1_only):
                d.mkdir(parents=True)

            (d_5file / "analysis.md").write_text(
                "# Timeless Forensic Ledger\n- **layer_a_epoch:** 1\n\n"
                "## 1. Overview\nSection 1 overview line.\n\n"
                "## 2. Quantitative Ledger\nDeep forensic section 2 row. "
                + ("F" * 180)
                + '\n[RECORDS_JSONL]\n{"kind":"FACT"}\n[/RECORDS_JSONL]\n',
                encoding="utf-8",
            )
            (d_5file / "summary.md").write_text(
                "# 5-Min Executive Brief\n- **project_version:** 12\n"
                "- **layer_b_epoch:** 1\n\nConcise v12 executive brief. "
                + ("B" * 120),
                encoding="utf-8",
            )
            (d_legacy / "summary.md").write_text(
                "# Legacy Layer-A Summary\n- **layer_a_epoch:** 1\n\n"
                "Legacy forensic body text. "
                + ("L" * 200)
                + '\n[RECORDS_JSONL]\n{"kind":"MEM"}\n[/RECORDS_JSONL]\n',
                encoding="utf-8",
            )
            (d_b1_only / "summary.md").write_text(
                "# Orphan Layer-B1 Brief\n- **project_version:** 12\n\n"
                + ("O" * 220),
                encoding="utf-8",
            )

            ana_res = bundler.bundleToFile(audiox_root=ax, include_analysis=True)
            self.assertEqual(ana_res["bundle_kind"], "analysis")
            self.assertEqual(ana_res["count"], 2)
            self.assertEqual(ana_res["analysis_count"], 1)
            ana_txt = ana_res["output_path"].read_text(encoding="utf-8")
            self.assertTrue(
                "Deep forensic section 2 row." in ana_txt,
                self._diag(ana_txt, "Deep forensic section 2 row."),
            )
            self.assertTrue(
                "Concise v12 executive brief." not in ana_txt,
                self._diag(ana_txt, "Concise v12 executive brief.", False),
            )
            self.assertTrue(
                "Orphan Layer-B1 Brief" not in ana_txt,
                self._diag(ana_txt, "Orphan Layer-B1 Brief", False),
            )

    def test_discoverCandidates_bounds(self) -> None:
        """Enforce date window bounds, limit slicing, and reverse ordering."""
        bundler = corpus.AnalysisRollupBundler
        with tempfile.TemporaryDirectory() as tmp:
            ax = Path(tmp).resolve() / "audio"
            for day in ("01", "02", "03"):
                d = ax / "meetings" / f"202612{day}-0900-Item{day}"
                d.mkdir(parents=True)
                (d / "summary.md").write_text(
                    "# Summary\n" + ("S" * 240), encoding="utf-8"
                )
            with self.assertRaises(ValueError):
                bundler.discoverCandidates(
                    ax, start_ymd="20261203", end_ymd="20261201"
                )
            disc = bundler.discoverCandidates(
                ax, start_ymd="2026-12-01", limit=2, reverse=True
            )
            names = [e["name"] for e in disc["selected"]]
            self.assertEqual(
                names, ["20261203-0900-Item03", "20261202-0900-Item02"]
            )


if __name__ == "__main__":
    unittest.main()
