"""Unit tests for mxy.audio.core.RecorderMediaProber."""

from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any, List
import unittest
import zipfile
from zoneinfo import ZoneInfo

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    Path(__file__).resolve().parents[5] / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core  # RecorderMediaProber  # noqa: E402

EDMONTON_TZ = ZoneInfo("America/Edmonton")


class TestRecorderMediaProber(unittest.TestCase):
    """Verify SHA-256 digests, title slugs, Edmonton timestamps, and zip safety."""

    def test_computeFileSha256_slug(self) -> None:
        """Verify streaming SHA-256 digest and Recorder prefix stripping."""
        prober = core.RecorderMediaProber
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp).resolve() / "clip.m4a"
            sample.write_bytes(b"ftypM4A-payload")
            digest = prober.computeFileSha256(sample)
            self.assertEqual(len(digest), 64)
            self.assertEqual(digest, prober.compute_file_sha256(sample))

        slug, human = prober.slugifyTitle(
            "Recorder_2026-12-10_12-15-00_JOEY_Eau_Claire_Mark_Speaker"
        )
        self.assertEqual(slug, "JOEY-Eau-Claire-Mark-Speaker")
        self.assertEqual(human, "JOEY Eau Claire Mark Speaker")
        fb_slug, fb_human = prober.slugifyTitle("PXL_20261210_191500")
        self.assertEqual(fb_slug, "Recording")
        self.assertEqual(fb_human, "Recording")

    def test_probeMediaMeta_edmonton(self) -> None:
        """Verify ffprobe seam and UTC/local/ffprobe/mtime timestamp precedence."""
        prober = core.RecorderMediaProber

        def fake_ffprobe(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
            payload = {
                "format": {
                    "duration": "315.5",
                    "tags": {"creation_time": "2026-12-10T20:30:00.000000Z"},
                }
            }
            return subprocess.CompletedProcess(
                cmd, 0, stdout=json.dumps(payload), stderr=""
            )

        meta = prober.probeMediaMeta(Path("/tmp/fake.m4a"), run_cmd=fake_ffprobe)
        self.assertEqual(meta["duration_sec"], 315.5)
        self.assertEqual(meta["creation_time"], "2026-12-10T20:30:00.000000Z")

        exp_pxl = (
            datetime(2026, 12, 10, 19, 15, 0, tzinfo=timezone.utc)
            .astimezone(EDMONTON_TZ)
            .strftime("%Y%m%d-%H%M")
        )
        dt_pxl, src_pxl = prober.deriveEdmontonTimestamp(
            "PXL_20261210_191500_Aer.m4a"
        )
        self.assertEqual(src_pxl, "filename_utc")
        self.assertEqual(dt_pxl.strftime("%Y%m%d-%H%M"), exp_pxl)

        dt_loc, src_loc = prober.deriveEdmontonTimestamp(
            "Recorder_2026-12-10_12-15-00_Joey.m4a"
        )
        self.assertEqual(src_loc, "filename")
        self.assertEqual(dt_loc.strftime("%Y%m%d-%H%M"), "20261210-1215")

        exp_ff = (
            datetime(2026, 12, 10, 20, 30, 0, tzinfo=timezone.utc)
            .astimezone(EDMONTON_TZ)
            .strftime("%Y%m%d-%H%M")
        )
        dt_ff, src_ff = prober.deriveEdmontonTimestamp(
            "JoeyLunch.m4a", creation_time="2026-12-10T20:30:00.000000Z"
        )
        self.assertEqual(src_ff, "ffprobe_creation_time")
        self.assertEqual(dt_ff.strftime("%Y%m%d-%H%M"), exp_ff)

        fixed_utc = datetime(
            2026, 7, 15, 18, 45, 0, tzinfo=timezone.utc
        ).timestamp()
        exp_mt = datetime.fromtimestamp(fixed_utc, tz=EDMONTON_TZ).strftime(
            "%Y%m%d-%H%M"
        )
        dt_mt, src_mt = prober.deriveEdmontonTimestamp(
            "Untagged.m4a", mtime_sec=fixed_utc
        )
        self.assertEqual(src_mt, "mtime")
        self.assertEqual(dt_mt.strftime("%Y%m%d-%H%M"), exp_mt)

    def test_discoverSources_zip(self) -> None:
        """Extract safe Recorder zip bundles and reject parent path traversal."""
        prober = core.RecorderMediaProber
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            good_zip = root / "Travers_Dam.zip"
            with zipfile.ZipFile(good_zip, "w") as zf:
                zf.writestr("recording.m4a", b"audio-payload")
                zf.writestr("transcript.txt", "Rough text")
            evil_zip = root / "evil.zip"
            with zipfile.ZipFile(evil_zip, "w") as zf:
                zf.writestr("../../escape.m4a", b"bad")

            with tempfile.TemporaryDirectory() as scratch_a:
                found = prober.discoverSources(
                    good_zip, Path(scratch_a).resolve()
                )
                self.assertEqual(len(found), 1)
                self.assertEqual(found[0]["title_hint"], "Travers_Dam")
                self.assertIsNotNone(found[0]["companion_txt"])

            with tempfile.TemporaryDirectory() as scratch_b:
                with self.assertRaises(ValueError):
                    prober.discoverSources(evil_zip, Path(scratch_b).resolve())


if __name__ == "__main__":
    unittest.main()
