#!/usr/bin/env python3
"""Unit tests for mxy.audio.corpus.CorpusJsonlSanitizer."""

import json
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

from mxy.audio import corpus  # CorpusJsonlSanitizer  # noqa: E402


class TestCorpusJsonlSanitizer(unittest.TestCase):
    """Verify 9-Kind JSONL sanitization, QA_INDEX JSON, and zero-JSONL guards."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_computeSha12_scrub(self) -> None:
        """Normalize CRLF SHA-12 digests and scrub names and backticks."""
        san = corpus.CorpusJsonlSanitizer
        self.assertEqual(
            san.computeSha12("line1\r\nline2\n"),
            san.compute_sha12("line1\nline2\n"),
        )
        scrubbed = san.scrubScalarText(
            "Met `Wade Martin Holst` and `Paige Fletcher`."
        )
        self.assertEqual(scrubbed, "Met Wade Holst and Paige Holst.")

    def test_sanitizeRecordsJsonl_kinds(self) -> None:
        """Sanitize all 9 record kinds and quarantine invalid or bare other."""
        san = corpus.CorpusJsonlSanitizer
        raw = (
            "# Forensic Analysis\n\n"
            "Discussed `800V` busway with Wade Martin Holst and Paige Fletcher.\n\n"
            "[RECORDS_JSONL]\n"
            '{"kind":"FACT","topic":"switchgear_800v","fact":"`800 VDC` bus"}\n'
            '{"kind":"DECISION","topic":"chp_fuel","decision":"Dual fuel"}\n'
            '{"kind":"ACTION","topic":"aer_filing","owner":"Wade Martin Holst"}\n'
            '{"kind":"QUESTION","topic":"grid_tie","question":"Lead time?"}\n'
            '{"kind":"RISK","topic":"transformer","risk":"40-week queue"}\n'
            '{"kind":"QUOTE","topic":"community","speaker":"Paige Fletcher","quote":"Bees"}\n'
            '{"kind":"PERSON","name":"Mark Speaker","vis":"TEAM_ONLY"}\n'
            '{"kind":"MEM","title":"Travers Dam Walk","summary":"Reviewed intake"}\n'
            '{"kind":"STORY","title":"Hays 75 Heritage","summary":"Irrigation history"}\n'
            '{"kind":"FACT","topic":"other","fact":"Banned bare other"}\n'
            '{"kind":"UNKNOWN_KIND","foo":"bar"}\n'
            "malformed-json-line\n"
            "[/RECORDS_JSONL]\n"
        )
        out = san.sanitizeRecordsJsonl(raw)
        self.assertTrue("\x60" not in out, self._diag(out, "\x60", False))
        self.assertTrue(
            "Wade Martin Holst" not in out,
            self._diag(out, "Wade Martin Holst", False),
        )
        body = out.split("[RECORDS_JSONL]\n", 1)[1].split(
            "\n[/RECORDS_JSONL]", 1
        )[0]
        rows = [json.loads(ln) for ln in body.splitlines() if ln.strip()]
        self.assertEqual(len(rows), 9)
        by_kind = {r["kind"]: r for r in rows}
        self.assertEqual(by_kind["ACTION"]["owner"], "Wade Holst")
        self.assertEqual(by_kind["QUOTE"]["speaker"], "Paige Holst")
        self.assertEqual(by_kind["PERSON"]["vis"], "private")
        self.assertEqual(by_kind["PERSON"]["slug"], "mark_speaker")
        self.assertEqual(by_kind["MEM"]["slug"], "travers-dam-walk")
        self.assertEqual(by_kind["STORY"]["slug"], "hays-75-heritage")

    def test_sanitizeQaAndGemsBlocks_json(self) -> None:
        """Convert line-delimited QA_INDEX blocks into RFC 8259 JSON arrays."""
        san = corpus.CorpusJsonlSanitizer
        raw = (
            "# Details\n\n"
            "[QA_INDEX]\n"
            '{"question":"Who leads `HCIP`?","answer":"Wade Martin Holst"},\n'
            '{"question":"Who runs pollination?","answer":"Paige Fletcher"}\n'
            "[/QA_INDEX]\n"
        )
        out = san.sanitizeQaAndGemsBlocks(raw)
        qa_body = out.split("[QA_INDEX]\n", 1)[1].split("\n[/QA_INDEX]", 1)[0]
        parsed = json.loads(qa_body)
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0]["answer"], "Wade Holst")
        self.assertEqual(parsed[1]["answer"], "Paige Holst")
        self.assertTrue("\x60" not in out, self._diag(out, "\x60", False))

    def test_verifyZeroJsonlSummary_brief(self) -> None:
        """Flag leaked JSONL records and build <=3500-char standalone briefs."""
        san = corpus.CorpusJsonlSanitizer
        self.assertIsNotNone(san.verifyZeroJsonlSummary("   "))
        self.assertIsNotNone(
            san.verifyZeroJsonlSummary("# Brief\n[RECORDS_JSONL]\n[/RECORDS_JSONL]")
        )
        self.assertIsNotNone(
            san.verifyZeroJsonlSummary('# Brief\n{"kind":"FACT","fact":"x"}\n')
        )
        long_prose = "Off-grid 24V DC microgrid architecture finding. " * 95
        raw_an = (
            f"# Forensic Analysis: Off-Grid Study\n- layer_a_epoch: 1\n\n"
            f"## 1. Overview\n{long_prose}\n\n"
            '[RECORDS_JSONL]\n{"kind":"MEM","title":"DC","summary":"24V"}\n'
            "[/RECORDS_JSONL]\n"
        )
        brief = san.buildStandaloneSummary(raw_an)
        self.assertLessEqual(len(brief), 3500)
        self.assertTrue(
            brief.startswith("# Executive Summary: Off-Grid Study"),
            self._diag(brief, "# Executive Summary: Off-Grid Study"),
        )
        self.assertIsNone(san.verifyZeroJsonlSummary(brief))


if __name__ == "__main__":
    unittest.main()
