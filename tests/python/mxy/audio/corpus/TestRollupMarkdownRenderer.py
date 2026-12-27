#!/usr/bin/env python3
"""Unit tests for mxy.audio.corpus.RollupMarkdownRenderer."""

from pathlib import Path
import sys
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    Path(__file__).resolve().parents[5] / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import corpus  # RollupMarkdownRenderer  # noqa: E402


class TestRollupMarkdownRenderer(unittest.TestCase):
    """Verify date bounds, Section-1 slicing, and sentinel rollup rendering."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_resolveBundleKind_dates(self) -> None:
        """Validate bundle kinds, date normalization, and default filenames."""
        rend = corpus.RollupMarkdownRenderer
        with self.assertRaises(ValueError):
            rend.resolveBundleKind(False, False)
        self.assertEqual(rend.resolveBundleKind(True, False), "summaries")
        self.assertEqual(rend.resolveBundleKind(False, True), "context")
        self.assertEqual(rend.resolveBundleKind(True, True), "context_summaries")
        self.assertEqual(rend.resolveBundleKind(False, False, True), "analysis")
        self.assertEqual(
            rend.resolve_bundle_kind(False, True, True), "context_analysis"
        )

        self.assertIsNone(rend.normalizeYmdBound(None))
        self.assertEqual(rend.normalizeYmdBound("2026-12-01"), "20261201")
        with self.assertRaises(ValueError):
            rend.normalizeYmdBound("2026-12")

        self.assertEqual(
            rend.extractItemDateYmd("20261130-0900-MNP"), "20261130"
        )
        self.assertEqual(rend.extractItemDateYmd("no_date"), "00000000")
        self.assertEqual(rend.formatIsoDate("20261130"), "2026-11-30")
        self.assertEqual(rend.format_iso_date("00000000"), "Unknown-Date")
        self.assertEqual(
            rend.defaultOutputFilename("meetings", "20261101", "20261130"),
            "rollup_summaries_meetings_20261101_to_20261130.md",
        )

    def test_isLegacyLayerASummary_sec1(self) -> None:
        """Detect Layer-A summaries and slice Section 1 without JSONL blocks."""
        rend = corpus.RollupMarkdownRenderer
        self.assertTrue(
            rend.isLegacyLayerASummary(
                "# Digest\n[RECORDS_JSONL]\n{}\n[/RECORDS_JSONL]"
            )
        )
        self.assertFalse(
            rend.isLegacyLayerASummary(
                "# Brief\n- **project_version:** 12\n\nBody."
            )
        )
        raw_ana = (
            "# Forensic Digest\n- **layer_a_epoch:** 2\n\n"
            "## 1. Source Metadata\nVerified 800 VDC busway.\n\n"
            "## 2. Quantitative Ledger\nOmit section 2.\n"
            '[RECORDS_JSONL]\n{"kind":"FACT"}\n[/RECORDS_JSONL]\n'
        )
        sec1 = rend.extractAnalysisSection1(raw_ana)
        self.assertTrue("800 VDC" in sec1, self._diag(sec1, "800 VDC"))
        self.assertTrue(
            "Quantitative Ledger" not in sec1,
            self._diag(sec1, "Quantitative Ledger", False),
        )

    def test_renderRollupMarkdown_sentinels(self) -> None:
        """Render zero-backtick rollup Markdown with head and EOF sentinels."""
        rend = corpus.RollupMarkdownRenderer
        with self.assertRaises(ValueError):
            rend.renderRollupMarkdown([], "meetings", "20261101", "20261130")

        entries = [
            {
                "collection": "meetings",
                "name": "20261130-0900-MNP",
                "ymd": "20261130",
                "context_text": "Tax review context.",
                "summary_text": "# Brief\nExecutive MNP summary.",
                "summary_source": "summary.md",
            }
        ]
        md, meta = rend.renderRollupMarkdown(
            entries,
            "meetings",
            "20261130",
            "20261130",
            include_summary=True,
            include_context=True,
        )
        self.assertEqual(meta["bundle_kind"], "context_summaries")
        self.assertEqual(meta["count"], 1)
        self.assertTrue("\x60" not in md, self._diag(md, "\x60", False))
        eof_tag = f"AUDIOX_PACK_EOF_SENTINEL: {meta['eof_sentinel']}"
        self.assertTrue(eof_tag in md, self._diag(md, eof_tag))


if __name__ == "__main__":
    unittest.main()
