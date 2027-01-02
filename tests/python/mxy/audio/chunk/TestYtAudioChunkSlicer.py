"""Unit tests for mxy.audio.chunk.YtAudioChunkSlicer."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any, List, Optional, Tuple
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
AUDIOX_ROOT = Path(__file__).resolve().parents[5]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    AUDIOX_ROOT / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import chunk  # YtAudioChunkSlicer  # noqa: E402


class TestYtAudioChunkSlicer(unittest.TestCase):
    """Offline Seatbelt tests for auto-cleaned yt-dlp slicing and PTS offsets."""

    def test_buildYoutubeUrl_formats(self) -> None:
        """Normalize bare 11-char IDs and URLs while rejecting flag injection."""
        slicer = chunk.YtAudioChunkSlicer
        self.assertEqual(
            slicer.buildYoutubeUrl("FO8VXvS8aw4"),
            "https://www.youtube.com/watch?v=FO8VXvS8aw4",
        )
        self.assertEqual(
            slicer.buildYoutubeUrl("https://youtu.be/LeSIe50WfLI?t=10"),
            "https://www.youtube.com/watch?v=LeSIe50WfLI",
        )
        with self.assertRaises(ValueError):
            slicer.buildYoutubeUrl("--exec=evil")
        with self.assertRaises(ValueError):
            slicer.buildYoutubeUrl("not_a_valid_id")

    def test_resolveYtDlpCommand_fallback(self) -> None:
        """Prefer yt-dlp binary when present and fall back to python -m yt_dlp."""
        s_bin = chunk.YtAudioChunkSlicer(
            which_fn=lambda name: "/opt/homebrew/bin/yt-dlp"
        )
        self.assertEqual(
            s_bin.resolveYtDlpCommand(), ["/opt/homebrew/bin/yt-dlp"]
        )
        s_mod = chunk.YtAudioChunkSlicer(
            which_fn=lambda name: None, python_exe="/usr/bin/python3"
        )
        self.assertEqual(
            s_mod.resolveYtDlpCommand(), ["/usr/bin/python3", "-m", "yt_dlp"]
        )

    def test_probePtsMeta_ffprobe(self) -> None:
        """Extract stream start_time PTS offset and duration with fallback."""
        with tempfile.TemporaryDirectory() as tmp:
            clip = Path(tmp).resolve() / "part01.m4a"
            clip.write_bytes(b"aac-bytes")

            def ok_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                out = json.dumps(
                    {
                        "format": {"duration": "1798.400", "start_time": "0.000"},
                        "streams": [
                            {"duration": "1798.425", "start_time": "0.023125"}
                        ],
                    }
                )
                return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")

            slicer = chunk.YtAudioChunkSlicer(run_cmd=ok_run)
            meta = slicer.probePtsMeta(clip)
            self.assertEqual(meta["duration_sec"], 1798.425)
            self.assertEqual(meta["pts_offset_sec"], 0.023125)
            self.assertEqual(meta["source"], "ffprobe")

            def bad_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                raise subprocess.CalledProcessError(1, cmd)

            fb_slicer = chunk.YtAudioChunkSlicer(run_cmd=bad_run)
            fb = fb_slicer.probePtsMeta(
                clip, fallback_duration_sec=900.0, fallback_pts_sec=0.05
            )
            self.assertEqual(fb["duration_sec"], 900.0)
            self.assertEqual(fb["pts_offset_sec"], 0.05)
            self.assertEqual(fb["source"], "fallback")

    def test_downloadToScratch_ytdlp(self) -> None:
        """Invoke yt-dlp into scratch_dir and parse emitted .info.json sidecar."""
        with tempfile.TemporaryDirectory() as tmp:
            scratch = Path(tmp).resolve() / "scratch"
            seen_cmds: List[List[str]] = []

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                seen_cmds.append(list(cmd))
                (scratch / "FO8VXvS8aw4.m4a").write_bytes(b"audio-stream")
                (scratch / "FO8VXvS8aw4.info.json").write_text(
                    json.dumps(
                        {
                            "id": "FO8VXvS8aw4",
                            "title": "Astro Teller Inside X",
                            "duration": 2400,
                        }
                    ),
                    encoding="utf-8",
                )
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            slicer = chunk.YtAudioChunkSlicer(
                run_cmd=fake_run, which_fn=lambda _: "/usr/local/bin/yt-dlp"
            )
            dl = slicer.downloadToScratch("FO8VXvS8aw4", scratch)
            self.assertEqual(dl["video_id"], "FO8VXvS8aw4")
            self.assertTrue(dl["audio_path"].is_file())
            self.assertEqual(dl["info_meta"]["title"], "Astro Teller Inside X")
            self.assertTrue("--extract-audio" in seen_cmds[0])

    def test_sliceScratchAudio_pts(self) -> None:
        """Anchor cumulative pts_start_sec and pts_end_sec to ffprobe chunks."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            src = root / "master.m4a"
            src.write_bytes(b"master-stream")
            item = root / "20261005-FO8VXvS8aw4-astro"
            item.mkdir()
            (item / "part01_of_09_00h00m00s_to_00h10m00s.m4a").write_bytes(b"old")

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                exe = Path(cmd[0]).name
                if exe == "ffmpeg":
                    Path(cmd[-1]).write_bytes(b"sliced-aac")
                    return subprocess.CompletedProcess(cmd, 0, "", "")
                target_name = Path(cmd[-1]).name
                if target_name == "master.m4a":
                    payload = {
                        "streams": [{"duration": "2400.0", "start_time": "0.040"}]
                    }
                elif target_name.startswith("part01_"):
                    payload = {
                        "streams": [{"duration": "1798.5", "start_time": "0.010"}]
                    }
                else:
                    payload = {
                        "streams": [{"duration": "601.2", "start_time": "0.000"}]
                    }
                return subprocess.CompletedProcess(
                    cmd, 0, stdout=json.dumps(payload), stderr=""
                )

            slicer = chunk.YtAudioChunkSlicer(run_cmd=fake_run)
            res = slicer.sliceScratchAudio(src, item, chunk_mins=30.0)
            self.assertFalse(
                (item / "part01_of_09_00h00m00s_to_00h10m00s.m4a").exists()
            )
            chunks_out = res["chunks"]
            self.assertEqual(len(chunks_out), 2)
            self.assertEqual(chunks_out[0]["pts_start_sec"], 0.05)
            self.assertEqual(chunks_out[0]["pts_end_sec"], 1798.55)
            self.assertEqual(chunks_out[0]["pts_offset_sec"], 0.01)
            self.assertEqual(chunks_out[1]["pts_start_sec"], 1798.55)
            self.assertEqual(chunks_out[1]["pts_end_sec"], 2399.75)

    def test_extractAndSlice_cleanup(self) -> None:
        """Auto-clean scratch folder, omit original.m4a, and write progress.json."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            scratch_root = root / "scratch_host"
            item = root / "20261005-FO8VXvS8aw4-astro"
            fixture = root / "fixture.m4a"
            fixture.write_bytes(b"offline-m4a")
            seen_scratch: List[Path] = []

            def local_resolver(
                vid: str, scratch_dir: Path
            ) -> Optional[Tuple[Path, dict]]:
                seen_scratch.append(scratch_dir)
                return (
                    fixture,
                    {"id": vid, "title": "Astro Teller", "duration": 1200.0},
                )

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                if Path(cmd[0]).name == "ffmpeg":
                    Path(cmd[-1]).write_bytes(b"chunk-m4a")
                    return subprocess.CompletedProcess(cmd, 0, "", "")
                payload = {
                    "streams": [{"duration": "1200.0", "start_time": "0.022"}]
                }
                return subprocess.CompletedProcess(
                    cmd, 0, stdout=json.dumps(payload), stderr=""
                )

            slicer = chunk.YtAudioChunkSlicer(
                run_cmd=fake_run,
                local_source_resolver=local_resolver,
                scratch_parent=scratch_root,
            )
            out = slicer.extractAndSlice("FO8VXvS8aw4", item, chunk_mins=30.0)
            self.assertTrue(out["scratch_cleaned"])
            self.assertEqual(len(seen_scratch), 1)
            self.assertFalse(seen_scratch[0].exists())
            self.assertFalse((item / "original.m4a").exists())
            prog = json.loads((item / "progress.json").read_text(encoding="utf-8"))
            self.assertEqual(prog["phase"], "completed")
            self.assertEqual(prog["video_id"], "FO8VXvS8aw4")
            self.assertEqual(prog["chunks"][0]["pts_offset_sec"], 0.022)

    def test_extractAndSlice_errorCleanup(self) -> None:
        """Guarantee scratch folder removal even when ffmpeg exits non-zero."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            scratch_root = root / "scratch_err"
            item = root / "20261005-FO8VXvS8aw4-fail"
            seen_scratch: List[Path] = []

            def fail_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                exe = Path(cmd[0]).name
                if "yt-dlp" in exe or "python" in exe:
                    out_arg = cmd[cmd.index("-o") + 1]
                    s_dir = Path(out_arg).parent
                    seen_scratch.append(s_dir)
                    (s_dir / "FO8VXvS8aw4.m4a").write_bytes(b"dl")
                    return subprocess.CompletedProcess(cmd, 0, "", "")
                if exe == "ffprobe":
                    return subprocess.CompletedProcess(
                        cmd,
                        0,
                        stdout='{"streams":[{"duration":"600.0","start_time":"0.0"}]}',
                        stderr="",
                    )
                raise subprocess.CalledProcessError(1, cmd, stderr="codec fail")

            slicer = chunk.YtAudioChunkSlicer(
                run_cmd=fail_run,
                which_fn=lambda _: "/usr/local/bin/yt-dlp",
                scratch_parent=scratch_root,
            )
            with self.assertRaises(subprocess.CalledProcessError):
                slicer.extractAndSlice("FO8VXvS8aw4", item)
            self.assertEqual(len(seen_scratch), 1)
            self.assertFalse(seen_scratch[0].exists())

    def test_extractAndSlice_dryRun(self) -> None:
        """Return planned chunk metadata without creating files during dry_run."""
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp).resolve() / "20261005-FO8VXvS8aw4-dry"
            slicer = chunk.YtAudioChunkSlicer()
            dry = slicer.extractAndSlice("FO8VXvS8aw4", item, dry_run=True)
            self.assertTrue(dry["dry_run"])
            self.assertEqual(dry["video_id"], "FO8VXvS8aw4")
            self.assertEqual(len(dry["chunks"]), 1)
            self.assertFalse(item.exists())


if __name__ == "__main__":
    unittest.main()
