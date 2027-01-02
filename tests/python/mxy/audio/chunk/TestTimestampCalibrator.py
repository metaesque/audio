"""Unit tests for mxy.audio.chunk.TimestampCalibrator."""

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

from mxy.audio import chunk  # TimestampCalibrator  # noqa: E402


class TestTimestampCalibrator(unittest.TestCase):
    """Offline Seatbelt tests for ffprobe and acoustic timestamp calibration."""

    @staticmethod
    def _diag(buf: str, needle: str) -> str:
        """Format bounded assertion diagnostic string."""
        return f"Missing {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_probeMediaMeta_ffprobe(self) -> None:
        """Parse ffprobe duration and PTS start_time with filename fallback."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            clip = root / "original.m4a"
            clip.write_bytes(b"m4a-stub")

            def ok_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                payload = {
                    "format": {"duration": "5103.25", "start_time": "0.023"},
                    "streams": [{"duration": "5103.25", "start_time": "0.023"}],
                }
                return subprocess.CompletedProcess(
                    cmd, 0, stdout=json.dumps(payload), stderr=""
                )

            cal = chunk.TimestampCalibrator(run_cmd=ok_run)
            meta = cal.probeMediaMeta(clip, fallback_sec=5200.0)
            self.assertEqual(meta["duration_sec"], 5103.25)
            self.assertEqual(meta["pts_start_sec"], 0.023)
            self.assertEqual(meta["source"], "ffprobe")

            def fail_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                raise subprocess.CalledProcessError(1, cmd)

            cal_fb = chunk.TimestampCalibrator(run_cmd=fail_run)
            fb = cal_fb.probeMediaMeta(clip, fallback_sec=1800.0)
            self.assertEqual(fb["duration_sec"], 1800.0)
            self.assertEqual(fb["source"], "filename_span")

    def test_detectSpeechWindows_invert(self) -> None:
        """Invert silencedetect stderr markers into active speech windows."""
        with tempfile.TemporaryDirectory() as tmp:
            clip = Path(tmp).resolve() / "clip.m4a"
            clip.write_bytes(b"m4a-stub")
            stderr = "\n".join(
                [
                    "[silencedetect @ 0x1] silence_start: 0.0",
                    "[silencedetect @ 0x1] silence_end: 8.5 | silence_duration: 8.5",
                    "[silencedetect @ 0x1] silence_start: 95.0",
                    "[silencedetect @ 0x1] silence_end: 100.0 | silence_duration: 5.0",
                ]
            )

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr=stderr)

            cal = chunk.TimestampCalibrator(run_cmd=fake_run)
            wins = cal.detectSpeechWindows(clip, duration_sec=100.0)
            self.assertEqual(wins, [(8.5, 95.0)])

    def test_buildChunkTimeline_anchored(self) -> None:
        """Anchor part starts to true ffprobe durations and clamp to master."""
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp).resolve() / "20261212-1326-Trevor"
            item.mkdir()
            (item / "original.m4a").write_bytes(b"master")
            p1 = "part01_of_03_00h00m00s_to_00h30m00s.m4a"
            p2 = "part02_of_03_00h30m00s_to_01h00m00s.m4a"
            p3 = "part03_of_03_01h00m00s_to_01h30m00s.m4a"
            for name in (p1, p2, p3):
                (item / name).write_bytes(b"part")

            durations = {
                "original.m4a": "5103.0",
                p1: "1770.0",
                p2: "1765.0",
                p3: "1600.0",
            }

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                name = Path(cmd[-1]).name
                out = json.dumps({"format": {"duration": durations[name]}})
                return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")

            cal = chunk.TimestampCalibrator(run_cmd=fake_run)
            tl = cal.buildChunkTimeline(item)
            self.assertEqual(tl["master_duration_sec"], 5103.0)
            self.assertEqual(tl["chunks"][0]["start_sec"], 0)
            self.assertEqual(tl["chunks"][0]["end_sec"], 1770)
            self.assertEqual(tl["chunks"][1]["start_sec"], 1770)
            self.assertEqual(tl["chunks"][1]["end_sec"], 3535)
            self.assertEqual(tl["chunks"][2]["start_sec"], 3535)
            self.assertEqual(tl["chunks"][2]["end_sec"], 5103)

    def test_calibratePartMarkdown_drift(self) -> None:
        """Scale drifted part turns onto speech-anchored bounds idempotently."""
        cal = chunk.TimestampCalibrator(use_acoustic=False)
        bounds = {
            "nominal_start_sec": 1800,
            "start_sec": 1770,
            "end_sec": 3535,
            "duration_sec": 1765.0,
        }
        raw = (
            "[" + "00:00] **Wade Holst:** Opening part two check.\n"
            "[" + "16:30] **Speaker 2:** Midpoint voltage note.\n"
            "[" + "33:00] **Wade Holst:** Overshot part two end.\n"
        )
        res = cal.calibratePartMarkdown(
            raw, bounds, speech_windows=[(10.0, 1750.0)]
        )
        self.assertTrue(res["changed"])
        self.assertTrue(res["rescaled"])
        self.assertEqual(res["first_sec_after"], 1780)
        self.assertEqual(res["last_sec_after"], 3520)
        self.assertTrue(
            "**Wade Holst:** Opening part two check." in res["markdown"],
            self._diag(res["markdown"], "**Wade Holst:** Opening part two check."),
        )
        idem = cal.calibratePartMarkdown(
            res["markdown"], bounds, speech_windows=[(10.0, 1750.0)]
        )
        self.assertFalse(idem["changed"])
        self.assertEqual(idem["markdown"], res["markdown"])

    def test_calibrateTranscriptMarkdown_master(self) -> None:
        """Fix 1:27:15 vs 1:25:03 multi-minute drift non-destructively."""
        cal = chunk.TimestampCalibrator(use_acoustic=False)
        raw = (
            "# Transcript\n"
            "[" + "00:00] **Wade Holst:** Start of meeting.\n"
            "[" + "43:37] **Trevor Oliveira:** Midpoint check.\n"
            "[" + "01:27:15] **Wade Holst:** Closing remark.\n"
        )
        res = cal.calibrateTranscriptMarkdown(raw, master_duration_sec=5103.0)
        self.assertTrue(res["changed"])
        self.assertTrue(res["rescaled"])
        self.assertEqual(res["last_sec_before"], 5235)
        self.assertEqual(res["last_sec_after"], 5103)
        self.assertTrue(
            ("[" + "01:25:03] **Wade Holst:** Closing remark.") in res["markdown"],
            self._diag(res["markdown"], "01:25:03"),
        )
        self.assertTrue("# Transcript" in res["markdown"])
        idem = cal.calibrateTranscriptMarkdown(
            res["markdown"], master_duration_sec=5103.0
        )
        self.assertFalse(idem["changed"])

    def test_alignItemDir_standalone(self) -> None:
        """Align standalone transcript.md in dry-run and apply modes safely."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            item = root / "hcip" / "data" / "audio" / "meetings" / "20261212-Align"
            item.mkdir(parents=True)
            (item / "original.m4a").write_bytes(b"master")
            tr_p = item / "transcript.md"
            orig_tx = (
                "[" + "00:00] Wade Holst: Intro.\n"
                "[" + "01:27:15] Mark Speaker: Closing.\n"
            )
            tr_p.write_text(orig_tx, encoding="utf-8")

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                if cmd[0] == "ffprobe":
                    out = json.dumps({"format": {"duration": "5103.0"}})
                    return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            cal = chunk.TimestampCalibrator(run_cmd=fake_run, use_acoustic=True)
            dry = cal.alignItemDir(root, item, dry_run=True)
            self.assertTrue(dry["transcript_updated"])
            self.assertEqual(dry["last_ts_before"], 5235)
            self.assertEqual(dry["last_ts_after"], 5103)
            self.assertEqual(tr_p.read_text(encoding="utf-8"), orig_tx)

            live = cal.alignItemDir(root, item, dry_run=False)
            self.assertTrue(live["transcript_updated"])
            after = tr_p.read_text(encoding="utf-8")
            self.assertTrue(
                ("[" + "01:25:03] Mark Speaker: Closing.") in after,
                self._diag(after, "01:25:03"),
            )

    def test_discoverAudioSources_cache(self) -> None:
        """Hydrate cached chunk duration_sec from progress.json when available."""
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp).resolve() / "20261212-Chunks"
            item.mkdir()
            c1 = "part01_of_02_00h00m00s_to_00h30m00s.m4a"
            c2 = "part02_of_02_00h30m00s_to_01h00m00s.m4a"
            (item / c1).write_bytes(b"a")
            (item / c2).write_bytes(b"b")
            (item / "progress.json").write_text(
                json.dumps(
                    {
                        "phase": "completed",
                        "chunks": [
                            {"filename": c1, "duration_sec": 1791.5},
                            {"filename": c2, "duration_sec": 1755.25},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            info = chunk.TimestampCalibrator.discoverAudioSources(item)
            self.assertEqual(info["mode"], "chunks")
            self.assertEqual(info["chunks"][0]["duration_sec"], 1791.5)
            self.assertEqual(info["chunks"][1]["duration_sec"], 1755.25)


if __name__ == "__main__":
    unittest.main()
