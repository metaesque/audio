#!/usr/bin/env python3
"""Unit tests for mxy.audio.corpus.SummaryRollupBundler."""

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

from mxy.audio import corpus  # AnalysisRollupBundler, SummaryRollupBundler  # noqa: E402


class TestSummaryRollupBundler(unittest.TestCase):
    """Verify Layer-B1 summary.md priority, Sec-1 fallbacks, and sentinels."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_discoverCandidates_subclass(self) -> None:
        """Subclass AnalysisRollupBundler and expose discoverCandidates."""
        bundler = corpus.SummaryRollupBundler
        self.assertTrue(issubclass(bundler, corpus.AnalysisRollupBundler))
        with tempfile.TemporaryDirectory() as tmp:
            ax = Path(tmp).resolve() / "audio"
            item = ax / "meetings" / "20261113-1426-Simson"
            item.mkdir(parents=True)
            (item / "summary.md").write_text(
                "# Brief\n" + ("S" * 240), encoding="utf-8"
            )
            disc = bundler.discoverCandidates(ax)
            self.assertEqual(len(disc["selected"]), 1)
            disc_alias = bundler.discover_candidates(ax)
            self.assertEqual(len(disc_alias["selected"]), 1)

    def test_bundleToFile_ordered(self) -> None:
        """Filter _v9-only dirs, order chronologically or reversed, stamp EOF."""
        bundler = corpus.SummaryRollupBundler
        with tempfile.TemporaryDirectory() as tmp:
            ax = Path(tmp).resolve() / "audio"
            ep1 = ax / "moonshots" / "20261015-vid1-older_ep"
            ep2 = ax / "moonshots" / "20261111-vid2-newer_ep"
            mtg = ax / "meetings" / "20261113-1426-SimsonMaxwell"
            leg = ax / "moonshots" / "20261028-vid3-legacy_v9_only"
            for d in (ep1, ep2, mtg, leg):
                d.mkdir(parents=True)

            (ep1 / "summary.md").write_text(
                "# Summary 1\n" + ("A" * 240), encoding="utf-8"
            )
            (ep2 / "summary.md").write_text(
                "# Summary 2\n" + ("B" * 240), encoding="utf-8"
            )
            (mtg / "summary.md").write_text(
                "# Meeting Sum\n" + ("M" * 240), encoding="utf-8"
            )
            (leg / "summary_v9.md").write_text(
                "# Legacy v9\n" + ("L" * 240), encoding="utf-8"
            )

            res = bundler.bundleToFile(
                audiox_root=ax,
                start_ymd="20261001",
                end_ymd="20261115",
                limit=2,
                reverse=False,
            )
            self.assertEqual(res["count"], 2)
            skipped = " ".join(res["skipped_missing_summary"])
            self.assertTrue(
                "moonshots/20261028-vid3-legacy_v9_only" in skipped,
                self._diag(skipped, "moonshots/20261028-vid3-legacy_v9_only"),
            )
            out_txt = res["output_path"].read_text(encoding="utf-8")
            self.assertTrue(
                "\x60" not in out_txt, self._diag(out_txt, "\x60", False)
            )
            self.assertLess(
                out_txt.index("20261111-vid2-newer_ep"),
                out_txt.index("20261113-1426-SimsonMaxwell"),
            )
            eof_tag = f"AUDIOX_PACK_EOF_SENTINEL: {res['eof_sentinel']}"
            self.assertTrue(eof_tag in out_txt, self._diag(out_txt, eof_tag))
            self.assertTrue(
                "Legacy v9" not in out_txt,
                self._diag(out_txt, "Legacy v9", False),
            )

            rev_res = bundler.bundle_to_file(
                audiox_root=ax,
                collections=["moonshots", "meetings"],
                limit=2,
                reverse=True,
                output_path=ax / "custom_rev.md",
            )
            rev_txt = rev_res["output_path"].read_text(encoding="utf-8")
            self.assertLess(
                rev_txt.index("20261113-1426-SimsonMaxwell"),
                rev_txt.index("20261111-vid2-newer_ep"),
            )

    def test_bundleToFile_fallbacks(self) -> None:
        """Prefer Layer-B1 summary.md, then analysis.md Sec 1, then legacy."""
        bundler = corpus.SummaryRollupBundler
        with tempfile.TemporaryDirectory() as tmp:
            ax = Path(tmp).resolve() / "audio"
            d_five = ax / "meetings" / "20261201-0900-FiveFileProject"
            d_solo = ax / "misc" / "20261202-1000-StandaloneBrief"
            d_t1 = ax / "meetings" / "20261203-1100-Turn1AnalysisOnly"
            d_leg = ax / "moonshots" / "20261204-1200-LegacySummaryOnly"
            for d in (d_five, d_solo, d_t1, d_leg):
                d.mkdir(parents=True)

            (d_five / "summary.md").write_text(
                "# Executive Brief v12\n- **project_version:** 12\n"
                "- **layer_b_epoch:** 1\n\nLayer-B1 human brief text. "
                + ("B" * 90),
                encoding="utf-8",
            )
            (d_five / "analysis.md").write_text(
                "# Full Analysis Five\n## 1. Overview\nFive sec1.\n"
                "## 2. Ledger\nFive deep ledger omitted. " + ("A" * 200),
                encoding="utf-8",
            )
            (d_solo / "summary.md").write_text(
                "# Standalone Brief\n- **layer_a_epoch:** 1\n\n"
                "Standalone 5-min human brief. " + ("S" * 90),
                encoding="utf-8",
            )
            (d_solo / "analysis.md").write_text(
                "# Standalone Ledger\n## 1. Overview\nSolo sec1.\n"
                "## 2. Ledger\nSolo deep ledger omitted. "
                + ("X" * 200)
                + "\n[RECORDS_JSONL]\n{}\n[/RECORDS_JSONL]\n",
                encoding="utf-8",
            )
            (d_t1 / "analysis.md").write_text(
                "# Turn-1 Forensic Analysis\n- **layer_a_epoch:** 1\n\n"
                "## 1. Source Metadata & Overview\n"
                "Turn-1 Section-1 fallback summary line. " + ("T" * 120) + "\n\n"
                "## 2. Quantitative Ledger\n"
                "Turn-1 Section-2 heavy table excluded. " + ("Q" * 160) + "\n"
                '[RECORDS_JSONL]\n{"kind":"FACT"}\n[/RECORDS_JSONL]\n',
                encoding="utf-8",
            )
            (d_leg / "summary.md").write_text(
                "# Legacy Layer-A Digest\n- **layer_a_epoch:** 1\n\n"
                "Legacy Layer-A fallback body. " + ("L" * 200),
                encoding="utf-8",
            )

            res = bundler.bundleToFile(
                audiox_root=ax, include_summary=True, include_context=False
            )
            self.assertEqual(res["count"], 4)
            self.assertEqual(res["summary_count"], 4)
            txt = res["output_path"].read_text(encoding="utf-8")
            self.assertTrue("\x60" not in txt, self._diag(txt, "\x60", False))
            for expected in (
                "Layer-B1 human brief text.",
                "Standalone 5-min human brief.",
                "Turn-1 Section-1 fallback summary line.",
                "Legacy Layer-A fallback body.",
                "analysis.md (Section 1)",
            ):
                self.assertTrue(expected in txt, self._diag(txt, expected))
            for excluded in (
                "Five deep ledger omitted.",
                "Solo deep ledger omitted.",
                "Turn-1 Section-2 heavy table excluded.",
                "[RECORDS_JSONL]",
            ):
                self.assertTrue(
                    excluded not in txt, self._diag(txt, excluded, False)
                )


if __name__ == "__main__":
    unittest.main()
