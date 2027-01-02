"""Unit tests for mxy.audio.chunk.ChunkTranscriptRepairer."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any, List
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    Path(__file__).resolve().parents[5] / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import chunk  # ChunkTranscriptRepairer  # noqa: E402


class TestChunkTranscriptRepairer(unittest.TestCase):
    """Verify chunk stitching, overlap deduping, and ffprobe timestamp repair."""

    @staticmethod
    def _writeFiveFileSyntheses(item_dir: Path) -> None:
        """Write valid Layer-A and Layer-B synthesis files for assembly."""
        (item_dir / "analysis.md").write_text(
            "# Forensic Analysis\n- **layer_a_epoch:** 1\n\n"
            + ("Forensic technical observation line. " * 10)
            + "\n",
            encoding="utf-8",
        )
        (item_dir / "summary.md").write_text(
            "# Executive Brief\n- **project_version:** 12\n- **layer_b_epoch:** 1\n\n"
            + ("Executive summary narrative line. " * 10)
            + "\n",
            encoding="utf-8",
        )
        (item_dir / "details.md").write_text(
            "# Reconciled Details\n- **project_version:** 12\n- **layer_b_epoch:** 1\n\n"
            + ("Detailed baseline reconciliation line. " * 10)
            + "\n",
            encoding="utf-8",
        )

    def test_stitchCompleteTranscript_dedup(self) -> None:
        """Stitch complete parts, strip end sentinels, and dedupe overlaps."""
        repairer = chunk.ChunkTranscriptRepairer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            item = root / "hcip" / "data" / "audio" / "meetings" / "20261210-1000-Call"
            item.mkdir(parents=True)
            p1 = item / "part01_of_02_00h00m00s_to_00h30m00s.md"
            p2 = item / "part02_of_02_00h30m00s_to_01h00m00s.md"
            p1.write_text(
                "[" + "00:05] Wade Holst: Opening update on site power.\n"
                "[" + "29:50] Todd Holst: Let us confirm the pipeline sizing.\n"
                "[END OF CHUNK]\n",
                encoding="utf-8",
            )

            partial_rel, partial_cnt = repairer.stitchCompleteTranscript(root, item, 2)
            self.assertIsNone(partial_rel)
            self.assertEqual(partial_cnt, 1)

            p2.write_text(
                "[" + "00:00] Todd Holst: Let us confirm the pipeline sizing.\n"
                "[" + "29:45] Wade Holst: Confirmed and closing out the call.\n",
                encoding="utf-8",
            )
            rel, count = repairer.stitchCompleteTranscript(root, item, 2)
            self.assertEqual(count, 2)
            assert rel is not None
            self.assertTrue(rel.endswith("transcript.md"), rel)
            tr_txt = (item / "transcript.md").read_text(encoding="utf-8")
            self.assertEqual(tr_txt.count("confirm the pipeline sizing"), 1)
            self.assertTrue(("[" + "59:45]") in tr_txt, tr_txt[:160])
            self.assertFalse("[END OF CHUNK]" in tr_txt)

    def test_assembleConversationIfEligible_sync(self) -> None:
        """Refresh conversation.md only when transcript and syntheses exist."""
        repairer = chunk.ChunkTranscriptRepairer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            no_syn = root / "hcip" / "data" / "audio" / "meetings" / "20261211-0900-Raw"
            ready = root / "hcip" / "data" / "audio" / "meetings" / "20261211-1000-Ready"
            no_syn.mkdir(parents=True)
            ready.mkdir(parents=True)
            transcript_body = (
                "[" + "00:01] Wade Holst: Ready transcript line for assembly.\n"
            ) * 12
            (no_syn / "transcript.md").write_text(transcript_body, encoding="utf-8")
            (ready / "transcript.md").write_text(transcript_body, encoding="utf-8")
            self._writeFiveFileSyntheses(ready)

            written = repairer.assembleConversationIfEligible(root, [no_syn, ready])
            self.assertEqual(len(written), 1)
            self.assertTrue(written[0].endswith("20261211-1000-Ready/conversation.md"))
            self.assertFalse((no_syn / "conversation.md").exists())
            self.assertTrue((ready / "conversation.md").is_file())

    def test_discoverRepairItemDirs_scoped(self) -> None:
        """Discover part and standalone original.m4a dirs by scope."""
        repairer = chunk.ChunkTranscriptRepairer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            m_dir = root / "hcip" / "data" / "audio" / "meetings" / "20261212-1000-M"
            s_dir = root / "hcip" / "data" / "audio" / "meetings" / "20261212-1100-S"
            y_dir = root / "hcip" / "data" / "audio" / "moonshots" / "20261212-vid-Y"
            m_dir.mkdir(parents=True)
            s_dir.mkdir(parents=True)
            y_dir.mkdir(parents=True)
            (m_dir / "part01_of_01_00h00m00s_to_00h10m00s.md").write_text(
                "[" + "00:05] Wade Holst: Hello.\n", encoding="utf-8"
            )
            (s_dir / "transcript.md").write_text(
                "[" + "00:05] Wade Holst: Standalone.\n", encoding="utf-8"
            )
            (s_dir / "original.m4a").write_bytes(b"master")
            (y_dir / "part01_of_01_00h00m00s_to_00h10m00s.md").write_text(
                "[" + "00:05] Host: Episode.\n", encoding="utf-8"
            )

            col_hits = repairer.discoverRepairItemDirs(
                root, "hcip", collections=("meetings",)
            )
            self.assertEqual(col_hits, [m_dir, s_dir])

            exp_hits = repairer.discoverRepairItemDirs(
                root, "hcip", item_paths=[y_dir]
            )
            self.assertEqual(exp_hits, [y_dir])

    def test_repairProjectTimestamps_dryrun(self) -> None:
        """Preview drifted 0-based part timestamps without modifying disk."""
        repairer = chunk.ChunkTranscriptRepairer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            item = root / "hcip" / "data" / "audio" / "meetings" / "20261213-1000-Dry"
            item.mkdir(parents=True)
            p1 = item / "part01_of_02_00h00m00s_to_00h30m00s.md"
            p2 = item / "part02_of_02_00h30m00s_to_01h00m00s.md"
            p1.write_text(
                "[" + "00:10] Wade Holst: Start.\n[" + "29:40] Todd Holst: Middle.\n",
                encoding="utf-8",
            )
            raw_p2 = (
                "[" + "00:10] Todd Holst: Resuming.\n"
                "[" + "32:28] Wade Holst: Drifted clip end.\n"
            )
            p2.write_text(raw_p2, encoding="utf-8")

            rep = repairer.repairProjectTimestamps(
                root, project_name="hcip", collections=("meetings",), dry_run=True
            )
            self.assertTrue(rep["ok"])
            self.assertTrue(rep["dry_run"])
            self.assertEqual(rep["items_inspected"], 1)
            self.assertEqual(rep["parts_updated_count"], 1)
            self.assertEqual(rep["parts_rescaled_count"], 1)
            self.assertEqual(rep["transcripts_updated_count"], 1)
            self.assertEqual(p2.read_text(encoding="utf-8"), raw_p2)
            self.assertFalse((item / "transcript.md").exists())

    def test_repairProjectTimestamps_apply(self) -> None:
        """Apply drift rescale, re-stitch transcript, and stay idempotent."""
        repairer = chunk.ChunkTranscriptRepairer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            item = root / "hcip" / "data" / "audio" / "meetings" / "20261214-1000-Live"
            item.mkdir(parents=True)
            p1 = item / "part01_of_02_00h00m00s_to_00h30m00s.md"
            p2 = item / "part02_of_02_00h30m00s_to_01h00m00s.md"
            p1.write_text(
                ("[" + "00:10] Wade Holst: Opening discussion on site readiness.\n") * 6
                + "[" + "29:40] Todd Holst: Middle checkpoint before part two.\n",
                encoding="utf-8",
            )
            p2.write_text(
                ("[" + "00:10] Todd Holst: Resuming discussion on power allocation.\n") * 6
                + "[" + "32:28] Wade Holst: Drifted clip end confirmation.\n",
                encoding="utf-8",
            )
            self._writeFiveFileSyntheses(item)

            live = repairer.repairProjectTimestamps(
                root, project_name="hcip", collections=("meetings",), dry_run=False
            )
            self.assertEqual(live["parts_updated_count"], 1)
            self.assertEqual(live["parts_rescaled_count"], 1)
            self.assertEqual(live["transcripts_updated_count"], 1)
            self.assertTrue((item / "transcript.md").is_file())
            self.assertTrue((item / "conversation.md").is_file())
            p2_after = p2.read_text(encoding="utf-8")
            self.assertTrue(("[" + "01:00:00]") in p2_after, p2_after[:160])

            again = repairer.repairProjectTimestamps(
                root, project_name="hcip", collections=("meetings",), dry_run=False
            )
            self.assertEqual(again["parts_updated_count"], 0)
            self.assertEqual(again["transcripts_updated_count"], 0)

    def test_repairItemDir_standalone(self) -> None:
        """Calibrate standalone transcript.md against original.m4a duration."""
        repairer = chunk.ChunkTranscriptRepairer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            item = root / "hcip" / "data" / "audio" / "meetings" / "20261215-Drift"
            item.mkdir(parents=True)
            (item / "original.m4a").write_bytes(b"master")
            tr_p = item / "transcript.md"
            tr_p.write_text(
                "[" + "00:00] Wade Holst: Opening.\n"
                "[" + "01:27:15] Mark Speaker: Closing remark.\n",
                encoding="utf-8",
            )

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                if cmd[0] == "ffprobe":
                    out = json.dumps({"format": {"duration": "5103.0"}})
                    return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            res = repairer.repairItemDir(
                root, item, dry_run=False, run_cmd=fake_run, use_acoustic=False
            )
            self.assertTrue(res["transcript_updated"])
            self.assertEqual(res["last_ts_before"], 5235)
            self.assertEqual(res["last_ts_after"], 5103)
            after = tr_p.read_text(encoding="utf-8")
            self.assertTrue(("[" + "01:25:03] Mark Speaker: Closing remark.") in after, after[:160])


if __name__ == "__main__":
    unittest.main()
