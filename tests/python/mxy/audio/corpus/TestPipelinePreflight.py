#!/usr/bin/env python3
"""Unit tests for mxy.audio.corpus.PipelinePreflight."""

from pathlib import Path
import sys
import tempfile
from typing import Any, Dict, List
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
AUDIOX_ROOT = Path(__file__).resolve().parents[5]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    AUDIOX_ROOT / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core, corpus  # AudioxWorkspacePaths, MeetingWavePacker, PipelinePreflight, SpeakerPatcher  # noqa: E402


class TestPipelinePreflight(unittest.TestCase):
    """Verify preflight timestamp repair, clean partitioning, and TextTable."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    @staticmethod
    def _seedWorkspace(root: Path) -> core.AudioxWorkspacePaths:
        """Create synthetic hcip meetings workspace for preflight tests."""
        for proj in ("audio", "hcip"):
            for sub in ("bin", "data", "docs", "lib", "tests"):
                (root / proj / sub).mkdir(parents=True, exist_ok=True)
        (root / "hcip" / "data" / "audio" / "meetings").mkdir(
            parents=True, exist_ok=True
        )
        return core.AudioxWorkspacePaths(
            projects_root=root, domain_project="hcip"
        )

    @staticmethod
    def _writeMeeting(
        root: Path, slug: str, transcript: str, raw_only: bool = False
    ) -> Path:
        """Write one synthetic meeting folder with transcript or raw m4a."""
        item_dir = root / "hcip" / "data" / "audio" / "meetings" / slug
        item_dir.mkdir(parents=True, exist_ok=True)
        if raw_only:
            (item_dir / "original.m4a").write_bytes(b"raw-m4a")
        else:
            (item_dir / "transcript.md").write_text(
                transcript, encoding="utf-8"
            )
        return item_dir

    def test_runTimestampRepair_disabled(self) -> None:
        """Skip repair without invoking callback when enabled is False."""
        called: List[bool] = []

        def fake_repair(*_args: Any, **_kwargs: Any) -> Dict[str, Any]:
            called.append(True)
            return {"ok": True}

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            res = corpus.PipelinePreflight.runTimestampRepair(
                root,
                project_name="hcip",
                collections=["meetings"],
                dry_run=False,
                enabled=False,
                repair_fn=fake_repair,
            )
            self.assertTrue("PipelinePreflight" in corpus.__all__)
            self.assertFalse(called)
            self.assertTrue(res["ok"])
            self.assertTrue(res["skipped"])
            self.assertFalse(res["enabled"])
            self.assertEqual(res["parts_updated_count"], 0)

    def test_runTimestampRepair_apply(self) -> None:
        """Run idempotent proportional chunk timestamp repair in preflight."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self._seedWorkspace(root)
            item_dir = (
                root / "hcip/data/audio/meetings/20261217-0900-SiteWalk"
            )
            item_dir.mkdir(parents=True, exist_ok=True)
            (item_dir / "part01_of_02_00h00m00s_to_00h30m00s.md").write_text(
                "[" + "00:00] Wade Holst: Opening.\n"
                "[" + "29:50] Todd Holst: Switching pads.\n",
                encoding="utf-8",
            )
            (item_dir / "part02_of_02_00h30m00s_to_01h00m00s.md").write_text(
                "[" + "00:00] Wade Holst: Pad two.\n"
                "[" + "32:28] Todd Holst: Drifted end.\n",
                encoding="utf-8",
            )
            (item_dir / "transcript.md").write_text(
                "stale\n", encoding="utf-8"
            )

            dry = corpus.PipelinePreflight.runTimestampRepair(
                root, project_name="hcip", collections=["meetings"], dry_run=True
            )
            self.assertTrue(dry["enabled"])
            self.assertFalse(dry["skipped"])
            self.assertEqual(dry["parts_rescaled_count"], 1)

            live = corpus.PipelinePreflight.runTimestampRepair(
                root,
                project_name="hcip",
                collections=["meetings"],
                dry_run=False,
            )
            self.assertEqual(live["parts_updated_count"], 1)
            self.assertEqual(live["transcripts_updated_count"], 1)
            tr_txt = (item_dir / "transcript.md").read_text(encoding="utf-8")
            self.assertTrue(
                ("[" + "01:00:00] Todd Holst: Drifted end.") in tr_txt,
                self._diag(tr_txt, "01:00:00"),
            )

            idem = corpus.PipelinePreflight.runTimestampRepair(
                root,
                project_name="hcip",
                collections=["meetings"],
                dry_run=False,
            )
            self.assertEqual(idem["parts_updated_count"], 0)
            self.assertEqual(idem["transcripts_updated_count"], 0)

    def test_partitionSynthesisItems_clean(self) -> None:
        """Advance 0-unknown-speaker meetings while deferring Sanitize items."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._seedWorkspace(root)
            self._writeMeeting(
                root,
                "20261201-1000-CleanA",
                "[" + "00:10] Wade Holst: Clean meeting A.\n",
            )
            self._writeMeeting(
                root,
                "20261202-1000-CleanB",
                "[" + "00:15] Todd Holst: Clean meeting B.\n",
            )
            self._writeMeeting(
                root,
                "20261203-1000-DirtyC",
                "[" + "01:00] Unknown Speaker #1: Unresolved voice.\n",
            )
            packer = corpus.MeetingWavePacker(paths=paths)
            patcher = corpus.SpeakerPatcher(paths=paths)
            scan = packer.inspectMeetingItems("hcip", ["meetings"])

            part = corpus.PipelinePreflight.partitionSynthesisItems(
                patcher, "hcip", ["meetings"], scan
            )
            self.assertFalse(part["blocked"])
            self.assertTrue(part["partitioned"])
            self.assertEqual(
                [p.name for p in part["clean_layer_a_dirs"]],
                ["20261201-1000-CleanA", "20261202-1000-CleanB"],
            )
            self.assertEqual(
                [p.name for p in part["clean_layer_b_dirs"]],
                ["20261201-1000-CleanA", "20261202-1000-CleanB"],
            )
            self.assertEqual(
                [it["item_name"] for it in part["deferred_items"]],
                ["20261203-1000-DirtyC"],
            )
            msg = part["speaker_gate"]["message"]
            self.assertTrue(
                "[AUDIOX-SPEAKERS DEFERRED]" in msg,
                self._diag(msg, "[AUDIOX-SPEAKERS DEFERRED]"),
            )

    def test_partitionSynthesisItems_strict(self) -> None:
        """Block entire wave under strict_all and allow all under allow_unknown."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._seedWorkspace(root)
            self._writeMeeting(
                root,
                "20261201-1000-CleanA",
                "[" + "00:10] Wade Holst: Clean meeting.\n",
            )
            self._writeMeeting(
                root,
                "20261203-1000-DirtyC",
                "[" + "01:00] Unknown Speaker #1: Unresolved voice.\n",
            )
            packer = corpus.MeetingWavePacker(paths=paths)
            patcher = corpus.SpeakerPatcher(paths=paths)
            scan = packer.inspectMeetingItems("hcip", ["meetings"])

            strict_res = corpus.PipelinePreflight.partitionSynthesisItems(
                patcher, "hcip", ["meetings"], scan, strict_all=True
            )
            self.assertTrue(strict_res["blocked"])
            self.assertFalse(strict_res["partitioned"])
            self.assertEqual(strict_res["clean_layer_a_dirs"], [])
            self.assertEqual(len(strict_res["deferred_items"]), 1)

            allow_res = corpus.PipelinePreflight.partitionSynthesisItems(
                patcher,
                "hcip",
                ["meetings"],
                scan,
                allow_unknown=True,
                strict_all=True,
            )
            self.assertFalse(allow_res["blocked"])
            self.assertEqual(len(allow_res["clean_layer_a_dirs"]), 2)
            self.assertEqual(allow_res["deferred_items"], [])

    def test_partitionSynthesisItems_empty(self) -> None:
        """Block live run when 0 transcribe and 0 clean synthesis items remain."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._seedWorkspace(root)
            self._writeMeeting(
                root,
                "20261203-1000-DirtyOnly",
                "[" + "01:00] Unknown Speaker #1: Only dirty meeting.\n",
            )
            packer = corpus.MeetingWavePacker(paths=paths)
            patcher = corpus.SpeakerPatcher(paths=paths)
            scan = packer.inspectMeetingItems("hcip", ["meetings"])

            live = corpus.PipelinePreflight.partitionSynthesisItems(
                patcher, "hcip", ["meetings"], scan, dry_run=False
            )
            self.assertTrue(live["blocked"])
            self.assertEqual(live["clean_layer_a_dirs"], [])
            self.assertEqual(len(live["deferred_items"]), 1)

            dry = corpus.PipelinePreflight.partitionSynthesisItems(
                patcher, "hcip", ["meetings"], scan, dry_run=True
            )
            self.assertFalse(dry["blocked"])
            self.assertEqual(len(dry["deferred_items"]), 1)

    def test_renderDeferredTable_width(self) -> None:
        """Render <=80-col zero-backtick TextTable with '$' truncation."""
        pre = corpus.PipelinePreflight
        self.assertEqual(pre.renderDeferredTable([]), "")
        deferred = [
            {
                "item_name": "20261215-1000-Very-Long-Meeting-Slug-For-Truncation-Check",
                "unknown_speaker_count": 3,
                "unknown_turn_count": 69,
                "unknown_speakers": [
                    {
                        "label": "Unknown Speaker #1",
                        "first_timestamp": "[" + "01:23]",
                        "last_timestamp": "[" + "59:40]",
                    }
                ],
            }
        ]
        rendered = pre.renderDeferredTable(deferred, "hcip", ["meetings"])
        self.assertTrue("\x60" not in rendered, self._diag(rendered, "\x60", False))
        for line in rendered.splitlines():
            self.assertLessEqual(len(line), 80, f"Over 80 cols: {line}")
        for needle in (
            "Deferred Sanitize Items (1)",
            "20261215-1000-Very-Long-Meeting-Slu$",
            "69",
            "[" + "01:23]..[" + "59:40]",
            "Next: make -C audiox meetings-export-triage",
        ):
            self.assertTrue(needle in rendered, self._diag(rendered, needle))

    def test_formatRepairSummary_states(self) -> None:
        """Format skipped, noop, dry-run, and live repair summary banners."""
        pre = corpus.PipelinePreflight
        self.assertEqual(pre.formatRepairSummary({"skipped": True}), "")
        noop = {
            "skipped": False,
            "dry_run": False,
            "items_inspected": 5,
            "parts_updated_count": 0,
            "parts_rescaled_count": 0,
            "transcripts_updated_count": 0,
        }
        self.assertEqual(pre.formatRepairSummary(noop, show_noop=False), "")
        self.assertTrue(
            "Inspected=5" in pre.formatRepairSummary(noop, show_noop=True)
        )
        live = {
            **noop,
            "dry_run": True,
            "parts_updated_count": 2,
            "parts_rescaled_count": 1,
            "transcripts_updated_count": 1,
        }
        banner = pre.formatRepairSummary(live)
        self.assertEqual(
            banner,
            "[PREFLIGHT-REPAIR DRY-RUN] Inspected=5 | Parts=2 (1 rescaled) | "
            "Transcripts=1",
        )


if __name__ == "__main__":
    unittest.main()
