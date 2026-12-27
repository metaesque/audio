"""Unit tests for mxy.audio.chunk.FfmpegChunkEngine."""

import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, List, Optional
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    Path(__file__).resolve().parents[5] / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import chunk  # FfmpegChunkEngine  # noqa: E402


class _FakePopen:
    """Popen stub simulating single-pass segment or per-chunk direct outputs."""

    def __init__(
        self,
        out_dir: Path,
        cmd: Optional[List[str]] = None,
        returncode: int = 0,
        stderr_payload: str = "",
        gate_event: Optional[threading.Event] = None,
        seg_csv_rows: Optional[str] = None,
    ) -> None:
        """Stage synthetic ffmpeg stdout progress and segment or file artifacts."""
        self.stdout = io.StringIO("out_time_us=600000000\nout_time_us=1200000000\n")
        eff_err = stderr_payload or ("simulated error" if returncode != 0 else "")
        self.stderr = io.StringIO(eff_err)
        self.returncode = returncode
        self._gate_event = gate_event
        if returncode == 0:
            is_segment = cmd is None or "-segment_list" in cmd
            if is_segment:
                rows = seg_csv_rows or (
                    "_raw_seg_000.m4a,0.0,1800.0\n_raw_seg_001.m4a,1800.0,1859.4\n"
                )
                for idx, _ in enumerate(rows.strip().splitlines()):
                    (out_dir / f"_raw_seg_{idx:03d}.m4a").write_bytes(b"segdata")
                (out_dir / "segments.csv").write_text(rows, encoding="utf-8")
            elif cmd:
                Path(cmd[-1]).write_bytes(b"directchunk")

    def poll(self) -> int:
        """Wait on optional gate_event and return simulated exit code."""
        if self._gate_event is not None:
            self._gate_event.wait(timeout=2.0)
        return self.returncode

    def communicate(self) -> tuple[str, str]:
        """Wait on optional gate_event and return empty pipe buffers."""
        if self._gate_event is not None:
            self._gate_event.wait(timeout=2.0)
        return ("", "")


class TestFfmpegChunkEngine(unittest.TestCase):
    """Verify single-pass, multi-zone, auto profile, stderr drain, and dedup."""

    def test_processAudioFile_single(self) -> None:
        """Rename single-pass segments into canonical partXX_of_NN files."""
        with tempfile.TemporaryDirectory() as tmp:
            rec_dir = Path(tmp).resolve() / "20261113-1330-Vendor"
            rec_dir.mkdir()
            src = rec_dir / "original.m4a"
            src.write_bytes(b"master")

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                return subprocess.CompletedProcess(
                    cmd, 0, stdout=json.dumps({"format": {"duration": "1860.0"}}), stderr=""
                )

            def fake_popen(cmd: List[str], **kw: Any) -> _FakePopen:
                return _FakePopen(rec_dir, cmd=cmd, returncode=0)

            engine = chunk.FfmpegChunkEngine(
                run_cmd=fake_run, popen_cmd=fake_popen, emit_stdout=False
            )
            res = engine.processAudioFile(src, chunk_mins=30.0, overlap_secs=0.0)

            self.assertEqual(res["phase"], "completed")
            self.assertEqual(res["total_chunks"], 2)
            self.assertEqual(res["acoustic_profile"], "default_interview")
            self.assertFalse(res["is_multi_zone"])
            self.assertTrue(bool(res.get("job_id")))
            self.assertGreater(res.get("started_at", 0.0), 0.0)
            self.assertTrue(
                (rec_dir / "part01_of_02_00h00m00s_to_00h30m00s.m4a").is_file()
            )
            self.assertTrue(
                (rec_dir / "part02_of_02_00h30m00s_to_00h31m00s.m4a").is_file()
            )
            prog_disk = json.loads(
                (rec_dir / "progress.json").read_text(encoding="utf-8")
            )
            self.assertEqual(prog_disk["percent"], 100.0)
            self.assertIsNotNone(engine.getJobStatus("20261113-1330-Vendor"))
            self.assertIsNotNone(engine.get_job_status("x", resolved_dir=rec_dir))

    def test_processAudioFile_restaurant(self) -> None:
        """Read context.md restaurant_suppress and apply 20m default window."""
        with tempfile.TemporaryDirectory() as tmp:
            rec_dir = Path(tmp).resolve() / "20261210-1200-JoeyLunch"
            rec_dir.mkdir()
            src = rec_dir / "original.m4a"
            src.write_bytes(b"master")
            (rec_dir / "context.md").write_text(
                "# Context\n- **Acoustic Profile:** restaurant_suppress\n",
                encoding="utf-8",
            )
            captured_cmds: List[List[str]] = []

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                return subprocess.CompletedProcess(
                    cmd, 0, stdout=json.dumps({"format": {"duration": "2400.0"}}), stderr=""
                )

            def fake_popen(cmd: List[str], **kw: Any) -> _FakePopen:
                captured_cmds.append(cmd)
                rows = (
                    "_raw_seg_000.m4a,0.0,1200.0\n"
                    "_raw_seg_001.m4a,1200.0,2400.0\n"
                )
                return _FakePopen(rec_dir, cmd=cmd, seg_csv_rows=rows)

            engine = chunk.FfmpegChunkEngine(
                run_cmd=fake_run, popen_cmd=fake_popen, emit_stdout=False
            )
            res = engine.processAudioFile(src)
            self.assertEqual(res["phase"], "completed")
            self.assertEqual(res["acoustic_profile"], "restaurant_suppress")
            self.assertEqual(res["total_chunks"], 2)
            cmd_joined = " ".join(captured_cmds[0])
            self.assertTrue("-segment_time 1200.0" in cmd_joined, cmd_joined[:120])
            self.assertTrue("agate=mode=downward" in cmd_joined, cmd_joined[:120])
            self.assertTrue("loudnorm" not in cmd_joined, cmd_joined[:120])

    def test_processAudioFile_multizone(self) -> None:
        """Emit per-chunk -af and -filter_complex graphs across zone switches."""
        with tempfile.TemporaryDirectory() as tmp:
            rec_dir = Path(tmp).resolve() / "20261210-1215-JoeyToAer"
            rec_dir.mkdir()
            src = rec_dir / "original.m4a"
            src.write_bytes(b"master")
            captured_cmds: List[List[str]] = []

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                return subprocess.CompletedProcess(
                    cmd, 0, stdout=json.dumps({"format": {"duration": "4200.0"}}), stderr=""
                )

            def fake_popen(cmd: List[str], **kw: Any) -> _FakePopen:
                captured_cmds.append(cmd)
                return _FakePopen(rec_dir, cmd=cmd, returncode=0)

            engine = chunk.FfmpegChunkEngine(
                run_cmd=fake_run, popen_cmd=fake_popen, emit_stdout=False
            )
            res = engine.processAudioFile(
                src,
                profile="restaurant_suppress",
                switch_profiles=["54:30:pocket_enhance"],
            )
            self.assertEqual(res["phase"], "completed")
            self.assertTrue(res["is_multi_zone"])
            self.assertEqual(len(captured_cmds), 4)
            self.assertTrue("-filter_complex" in captured_cmds[2])
            fc_arg = captured_cmds[2][captured_cmds[2].index("-filter_complex") + 1]
            self.assertTrue("atrim=start=0.000:end=870.000" in fc_arg, fc_arg[:120])
            self.assertTrue("concat=n=2:v=0:a=1" in fc_arg, fc_arg[:120])

    def test_processAudioFile_symlink(self) -> None:
        """Write chunk outputs strictly inside item dir when input is symlinked."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            voice_memos_dir = base / "VoiceMemos"
            voice_memos_dir.mkdir()
            raw_memo = voice_memos_dir / "20261115_SimsonMaxwell.m4a"
            raw_memo.write_bytes(b"voice-memo-bytes")

            rec_dir = base / "audio" / "20261115-1000-Simson"
            rec_dir.mkdir(parents=True)
            symlink_audio = rec_dir / "original.m4a"
            symlink_audio.symlink_to(raw_memo)

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                return subprocess.CompletedProcess(
                    cmd, 0, stdout=json.dumps({"format": {"duration": "1860.0"}}), stderr=""
                )

            def fake_popen(cmd: List[str], **kw: Any) -> _FakePopen:
                return _FakePopen(rec_dir, cmd=cmd, returncode=0)

            engine = chunk.FfmpegChunkEngine(
                run_cmd=fake_run, popen_cmd=fake_popen, emit_stdout=False
            )
            res = engine.process_audio_file(symlink_audio, chunk_mins=30.0)
            self.assertEqual(res["phase"], "completed")
            self.assertEqual(list(voice_memos_dir.iterdir()), [raw_memo])

    def test_runFfmpegWithProgress_stderr(self) -> None:
        """Drain large stderr streams on non-zero exit and record bounded tail."""
        with tempfile.TemporaryDirectory() as tmp:
            rec_dir = Path(tmp).resolve() / "20261113-1400-Fail"
            rec_dir.mkdir()
            src = rec_dir / "original.m4a"
            src.write_bytes(b"master")
            huge_stderr = ("aac warning line\n" * 6000) + "FINAL_FATAL_AAC_MARKER"

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                return subprocess.CompletedProcess(
                    cmd, 0, stdout=json.dumps({"format": {"duration": "600.0"}}), stderr=""
                )

            def fake_popen(cmd: List[str], **kw: Any) -> _FakePopen:
                return _FakePopen(
                    rec_dir, cmd=cmd, returncode=1, stderr_payload=huge_stderr
                )

            engine = chunk.FfmpegChunkEngine(
                run_cmd=fake_run, popen_cmd=fake_popen, emit_stdout=False
            )
            res = engine.processAudioFile(src, chunk_mins=30.0)
            self.assertEqual(res["phase"], "error")
            err_txt = str(res.get("error", ""))
            self.assertTrue("FINAL_FATAL_AAC_MARKER" in err_txt, err_txt[:120])

    def test_queueAsyncPrepare_dedup(self) -> None:
        """Deduplicate concurrent directory jobs and wait via waitForJob."""
        with tempfile.TemporaryDirectory() as tmp:
            rec_dir = Path(tmp).resolve() / "20261118-0900-Concurrent"
            rec_dir.mkdir()
            src = rec_dir / "original.m4a"
            src.write_bytes(b"master")

            popen_calls = 0
            gate = threading.Event()
            entered = threading.Event()

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                return subprocess.CompletedProcess(
                    cmd, 0, stdout=json.dumps({"format": {"duration": "1200.0"}}), stderr=""
                )

            def fake_popen(cmd: List[str], **kw: Any) -> _FakePopen:
                nonlocal popen_calls
                popen_calls += 1
                entered.set()
                rows = "_raw_seg_000.m4a,0.0,1200.0\n"
                return _FakePopen(
                    rec_dir, cmd=cmd, gate_event=gate, seg_csv_rows=rows
                )

            engine = chunk.FfmpegChunkEngine(
                run_cmd=fake_run, popen_cmd=fake_popen, emit_stdout=False
            )
            first = engine.queueAsyncPrepare(src, profile="pocket_enhance")
            self.assertEqual(first["acoustic_profile"], "pocket_enhance")
            entered.wait(timeout=2.0)

            second = engine.queue_async_prepare(src, profile="pocket_enhance")
            self.assertEqual(first["job_id"], second["job_id"])
            self.assertEqual(popen_calls, 1)

            gate.set()
            final_st = engine.waitForJob(
                "20261118-0900-Concurrent", timeout=2.0, resolved_dir=rec_dir
            )
            self.assertIsNotNone(final_st)
            assert final_st is not None
            self.assertEqual(final_st["phase"], "completed")
            self.assertEqual(final_st["acoustic_profile"], "pocket_enhance")

    def test_probeChunkDuration_fallback(self) -> None:
        """Probe chunk .m4a duration via ffprobe and fall back safely on error."""
        with tempfile.TemporaryDirectory() as tmp:
            rec_dir = Path(tmp).resolve()
            clip = rec_dir / "part01_of_02_00h00m00s_to_00h30m00s.m4a"
            clip.write_bytes(b"m4a-data")

            def ok_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                return subprocess.CompletedProcess(
                    cmd, 0, stdout='{"format":{"duration":"1798.42"}}', stderr=""
                )

            eng_ok = chunk.FfmpegChunkEngine(run_cmd=ok_run, emit_stdout=False)
            self.assertEqual(
                eng_ok.probeChunkDuration(clip, fallback_sec=1800.0),
                (1798.42, "ffprobe"),
            )

            def bad_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                raise subprocess.CalledProcessError(1, cmd)

            eng_bad = chunk.FfmpegChunkEngine(run_cmd=bad_run, emit_stdout=False)
            self.assertEqual(
                eng_bad.probeChunkDuration(clip, fallback_sec=1800.0),
                (1800.0, "filename_span"),
            )
            self.assertEqual(
                eng_ok.probeChunkDuration(rec_dir / "missing.m4a", fallback_sec=600.0),
                (600.0, "filename_span"),
            )

    def test_ensureChunkDurations_cache(self) -> None:
        """Hydrate missing duration_sec, skip cached rows, and persist progress."""
        with tempfile.TemporaryDirectory() as tmp:
            rec_dir = Path(tmp).resolve()
            f1 = "part01_of_02_00h00m00s_to_00h30m00s.m4a"
            f2 = "part02_of_02_00h30m00s_to_00h45m00s.m4a"
            (rec_dir / f1).write_bytes(b"c1")
            (rec_dir / f2).write_bytes(b"c2")
            probed_targets: List[str] = []

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                probed_targets.append(Path(cmd[-1]).name)
                return subprocess.CompletedProcess(
                    cmd, 0, stdout='{"format":{"duration":"892.5"}}', stderr=""
                )

            prog_p = rec_dir / "progress.json"
            chunks_in = [
                {
                    "part_index": 1, "total_parts": 2, "filename": f1,
                    "start_sec": 0.0, "end_sec": 1800.0,
                    "duration_sec": 1800.0, "duration_source": "ffprobe",
                },
                {
                    "part_index": 2, "total_parts": 2, "filename": f2,
                    "start_sec": 1800.0, "end_sec": 2700.0,
                },
            ]
            prog_p.write_text(
                json.dumps({"phase": "completed", "chunks": chunks_in}),
                encoding="utf-8",
            )
            eng = chunk.FfmpegChunkEngine(run_cmd=fake_run, emit_stdout=False)
            dry_out = eng.ensureChunkDurations(rec_dir, chunks_in, persist=False)
            self.assertEqual(probed_targets, [f2])
            self.assertEqual(dry_out[1]["duration_sec"], 892.5)
            self.assertEqual(dry_out[1]["duration_source"], "ffprobe")
            self.assertFalse("duration_sec" in json.loads(prog_p.read_text("utf-8"))["chunks"][1])

            live_out = eng.ensureChunkDurations(rec_dir, chunks_in, persist=True)
            self.assertEqual(live_out[1]["duration_sec"], 892.5)
            saved = json.loads(prog_p.read_text(encoding="utf-8"))
            self.assertEqual(saved["chunks"][1]["duration_sec"], 892.5)
            self.assertEqual(saved["chunks"][1]["duration_source"], "ffprobe")


if __name__ == "__main__":
    unittest.main()
