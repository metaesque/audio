"""Unit tests for mxy.audio.corpus.MeetingStageScanner."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
AUDIOX_ROOT = Path(__file__).resolve().parents[5]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    AUDIOX_ROOT / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core, corpus  # AudioxWorkspacePaths, MeetingStageScanner  # noqa: E402


class TestMeetingStageScanner(unittest.TestCase):
    """Verify Layer-A/B validity checks, stage scanning, and context bytes."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create shared temporary root for stage scanner unit tests."""
        cls._tmp = tempfile.TemporaryDirectory()
        cls._root = Path(cls._tmp.name).resolve()

    @classmethod
    def tearDownClass(cls) -> None:
        """Remove shared temporary root after all tests complete."""
        cls._tmp.cleanup()

    def test_hasValidLayerA_epochs(self) -> None:
        """Validate analysis.md epoch threshold and legacy summary fallback."""
        scanner = corpus.MeetingStageScanner
        d_ok = self._root / "la_ok"
        d_old = self._root / "la_old"
        d_leg = self._root / "la_leg"
        for d in (d_ok, d_old, d_leg):
            d.mkdir(parents=True, exist_ok=True)
        body = "Detailed forensic observation line. " * 6
        (d_ok / "analysis.md").write_text(
            f"# Analysis\n- layer_a_epoch: 2\n\n{body}\n", encoding="utf-8"
        )
        (d_old / "analysis.md").write_text(
            f"# Analysis\n- layer_a_epoch: 1\n\n{body}\n", encoding="utf-8"
        )
        (d_leg / "summary.md").write_text(
            f"# Legacy Summary\n- layer_a_epoch: 1\n\n{body}\n"
            '[RECORDS_JSONL]\n{"kind":"FACT"}\n[/RECORDS_JSONL]\n',
            encoding="utf-8",
        )
        self.assertTrue(scanner.hasValidLayerA(d_ok, target_epoch=2))
        self.assertFalse(scanner.hasValidLayerA(d_old, target_epoch=2))
        self.assertTrue(scanner.hasValidLayerA(d_leg, target_epoch=1))

    def test_hasValidLayerB_versions(self) -> None:
        """Require zero-JSONL summary.md and target-version details.md."""
        scanner = corpus.MeetingStageScanner
        d_ok = self._root / "lb_ok"
        d_bad = self._root / "lb_bad"
        d_stale = self._root / "lb_stale"
        for d in (d_ok, d_bad, d_stale):
            d.mkdir(parents=True, exist_ok=True)
        brief = "# Executive Brief\n\n" + ("Concise summary line. " * 10) + "\n"
        det_v12 = (
            "# Details\n- project_version: 12\n- layer_b_epoch: 1\n\n"
            + ("Reconciliation detail line. " * 8)
            + "\n"
        )
        det_v11 = (
            "# Details\n- project_version: 11\n- layer_b_epoch: 1\n\n"
            + ("Older reconciliation line. " * 8)
            + "\n"
        )
        (d_ok / "summary.md").write_text(brief, encoding="utf-8")
        (d_ok / "details.md").write_text(det_v12, encoding="utf-8")

        (d_bad / "summary.md").write_text(
            brief + '[RECORDS_JSONL]\n{"kind":"FACT"}\n[/RECORDS_JSONL]\n',
            encoding="utf-8",
        )
        (d_bad / "details.md").write_text(det_v12, encoding="utf-8")

        (d_stale / "summary.md").write_text(brief, encoding="utf-8")
        (d_stale / "details.md").write_text(det_v11, encoding="utf-8")

        self.assertTrue(scanner.hasValidLayerB(d_ok, target_version=12))
        self.assertFalse(scanner.hasValidLayerB(d_bad, target_version=12))
        self.assertFalse(scanner.hasValidLayerB(d_stale, target_version=12))

    def test_inspectMeetingItems_stages(self) -> None:
        """Classify raw, Layer-A, complete, and excluded folders accurately."""
        root = self._root / "scan_ws"
        ax = root / "hcip" / "data" / "audio"
        mt = ax / "meetings"
        raw_d = mt / "20261218-0900-RawAudio"
        tr_d = mt / "20261218-1000-TranscriptOnly"
        done_d = mt / "20261218-1100-DoneFiveFile"
        skip_d = mt / "20261218-1200-Baby-Shower"
        for d in (raw_d, tr_d, done_d, skip_d):
            d.mkdir(parents=True, exist_ok=True)
        (ax / "audiox_project.json").write_text(
            json.dumps({"exclude_items": ["20261218-1200-Baby-Shower"]}),
            encoding="utf-8",
        )
        (raw_d / "original.m4a").write_bytes(b"raw-m4a")
        (tr_d / "transcript.md").write_text(
            "[" + "00:05] Wade Holst: Hi.\n", encoding="utf-8"
        )
        (skip_d / "original.m4a").write_bytes(b"excluded-m4a")

        body = "Complete forensic and reconciliation text. " * 6
        (done_d / "transcript.md").write_text(
            "[" + "00:05] Wade Holst: Done.\n", encoding="utf-8"
        )
        (done_d / "analysis.md").write_text(
            f"# Analysis\n- layer_a_epoch: 1\n\n{body}\n", encoding="utf-8"
        )
        (done_d / "summary.md").write_text(
            f"# Brief\n\n{body}\n", encoding="utf-8"
        )
        (done_d / "details.md").write_text(
            f"# Details\n- project_version: 12\n- layer_b_epoch: 1\n\n{body}\n",
            encoding="utf-8",
        )

        paths = core.AudioxWorkspacePaths(projects_root=root, domain_project="hcip")
        scanner = corpus.MeetingStageScanner(paths=paths)
        rep = scanner.inspectMeetingItems("hcip", ("meetings",), target_version=12)
        self.assertEqual(rep["excluded_count"], 1)
        self.assertEqual([p.name for p in rep["pending_transcribe_dirs"]], [raw_d.name])
        self.assertEqual(
            [p.name for p in rep["pending_layer_a_dirs"]], [raw_d.name, tr_d.name]
        )
        self.assertEqual(
            [p.name for p in rep["pending_layer_b_dirs"]], [raw_d.name, tr_d.name]
        )

        forced = scanner.inspectMeetingItems(
            "hcip", ("meetings",), target_version=12, force=True
        )
        self.assertEqual(len(forced["pending_layer_a_dirs"]), 3)
        self.assertEqual(len(forced["pending_layer_b_dirs"]), 3)

    def test_measureInducedContext_bytes(self) -> None:
        """Sum text files, audio floor/cap estimates, overrides, and batch output."""
        root = self._root / "ctx_ws"
        root.mkdir(parents=True, exist_ok=True)
        txt_p = root / "brief.md"
        aud_p = root / "clip.m4a"
        txt_p.write_text("A" * 500, encoding="utf-8")
        aud_p.write_bytes(b"0" * 1024)

        paths = core.AudioxWorkspacePaths(projects_root=root, domain_project="hcip")
        scanner = corpus.MeetingStageScanner(paths=paths)
        total = scanner.measureInducedContext(
            ["brief.md", "clip.m4a", "virtual_pack.md"],
            [{"prompt": "1234567890"}],
            pack_bytes_override={"virtual_pack.md": 4000},
            per_batch_out_bytes=1000,
        )
        self.assertEqual(total, 500 + 24_000 + 4000 + 10 + 1000)


if __name__ == "__main__":
    unittest.main()
