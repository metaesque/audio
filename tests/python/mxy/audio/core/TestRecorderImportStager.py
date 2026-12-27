"""Unit tests for mxy.audio.core.RecorderImportStager."""

from datetime import datetime, timezone
import importlib.util
import io
import json
import os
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

from mxy.audio import core  # AudioxWorkspacePaths, RecorderImportStager  # noqa: E402

EDMONTON_TZ = ZoneInfo("America/Edmonton")
IMPORT_CLI_PATH = (
    Path(__file__).resolve().parents[5] / "bin" / "import_recordings.py"
)


class TestRecorderImportStager(unittest.TestCase):
    """Verify speaker matching, context scaffolding, staging, and CLI flows."""

    @staticmethod
    def _buildWorkspace(root: Path) -> core.AudioxWorkspacePaths:
        """Scaffold synthetic audiox and hcip projects with primer and config."""
        for proj in ("audio", "hcip"):
            for sub in ("bin", "data", "docs", "lib", "tests"):
                (root / proj / sub).mkdir(parents=True, exist_ok=True)
        ax_dir = root / "hcip" / "data" / "audio"
        (ax_dir / "meetings").mkdir(parents=True, exist_ok=True)
        (ax_dir / "hcip_primer.md").write_text(
            "# HCIP Entity Primer\n\n"
            "- Wade Holst leads Metaxy Research Inc.\n"
            "- Mark Speaker advises from the Alberta Energy Regulator.\n"
            "- Paige Holst co-operates PH Farms Ltd. with Ryan Fletcher.\n",
            encoding="utf-8",
        )
        cfg = {
            "schemaVersion": 3,
            "projectId": "hcip",
            "primerAttachment": "audio/hcip_primer.md",
            "defaults": {
                "primarySpeakers": "Wade Holst, Todd Holst",
                "secondarySpeakers": "Trevor Oliveira",
                "domainVocab": [
                    "Metaxy Research Inc.",
                    "Mark Speaker",
                    "Dr. Paul Parks",
                ],
            },
        }
        (ax_dir / "audiox_project.json").write_text(
            json.dumps(cfg, indent=2), encoding="utf-8"
        )
        return core.AudioxWorkspacePaths(
            projects_root=root, domain_project="hcip"
        )

    @staticmethod
    def _loadImportCliModule() -> Any:
        """Dynamically load import_recordings.py CLI module for testing."""
        spec = importlib.util.spec_from_file_location(
            "import_recordings_cli", IMPORT_CLI_PATH
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_matchSpeakers_primer(self) -> None:
        """Match participants from primer and vocab with alias canonicalization."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._buildWorkspace(root)
            stager = core.RecorderImportStager(paths=paths, emit_stdout=False)
            ax_root = paths.defaultAudioxRoot("hcip")
            matched = stager.matchSpeakers(
                "hcip",
                ax_root,
                "JOEY Lunch With Mark",
                rough_text=(
                    "Mark Speaker and Paige Fletcher joined Wade Martin Holst."
                ),
            )
            diag = str(matched)[:120]
            self.assertTrue("Wade Holst" in matched, diag)
            self.assertTrue("Mark Speaker" in matched, diag)
            self.assertTrue("Paige Holst" in matched, diag)
            self.assertFalse("Ryan Fletcher" in matched, diag)
            self.assertFalse("Metaxy Research Inc." in matched, diag)

    def test_renderContextMd_preserve(self) -> None:
        """Ensure context.md scaffolding never clobbers non-empty context.md."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._buildWorkspace(root)
            dl_dir = root / "Downloads"
            dl_dir.mkdir()
            (dl_dir / "2026-12-10_12-15-00_Joey_Lunch.m4a").write_bytes(
                b"m4a-audio-bytes"
            )
            existing_dir = (
                root
                / "hcip"
                / "data"
/ "audio"
                / "meetings"
                / "20261210-1215-Joey-Lunch"
            )
            existing_dir.mkdir(parents=True, exist_ok=True)
            custom_ctx = (
                "# Custom Human Context\n"
                "- **Acoustic Profile:** restaurant_suppress\n"
            )
            (existing_dir / "context.md").write_text(
                custom_ctx, encoding="utf-8"
            )

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    stdout=json.dumps({"format": {"duration": "3270.0"}}),
                    stderr="",
                )

            stager = core.RecorderImportStager(
                paths=paths,
                run_cmd=fake_run,
                downloads_dir=dl_dir,
                emit_stdout=False,
            )
            res = stager.importSource()
            self.assertEqual(res["staged_count"], 1)
            self.assertTrue(res["staged"][0]["context_preserved"])
            self.assertEqual(
                (existing_dir / "context.md").read_text(encoding="utf-8"),
                custom_ctx,
            )

    def test_stageCandidate_dedup(self) -> None:
        """Transcode .wav, quarantine recorder_rough.txt, and deduplicate SHA."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._buildWorkspace(root)
            dl_dir = root / "Downloads"
            dl_dir.mkdir()
            (dl_dir / "Aer_Tour_Speaker.wav").write_bytes(b"RIFF-fake-wav")
            (dl_dir / "Aer_Tour_Speaker.txt").write_text(
                "Rough recorder text with Mark Speaker at AER.\n",
                encoding="utf-8",
            )

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                if cmd[0] == "ffprobe":
                    payload = {
                        "format": {
                            "duration": "1845.0",
                            "tags": {"creation_time": "2026-12-10T21:00:00Z"},
                        }
                    }
                    return subprocess.CompletedProcess(
                        cmd, 0, stdout=json.dumps(payload), stderr=""
                    )
                Path(cmd[-1]).write_bytes(b"transcoded-aac-m4a-bytes")
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            buf = io.StringIO()
            old_stdout = sys.stdout
            try:
                sys.stdout = buf
                stager = core.RecorderImportStager(
                    paths=paths,
                    run_cmd=fake_run,
                    downloads_dir=dl_dir,
                    emit_stdout=True,
                )
                first = stager.importSource()
                second = stager.importSource()
            finally:
                sys.stdout = old_stdout

            self.assertEqual(first["staged_count"], 1)
            self.assertEqual(second["staged_count"], 0)
            self.assertEqual(second["duplicate_count"], 1)
            item_rel = first["staged"][0]["item_dir_rel"]
            item_dir = root / item_rel
            exp_prefix = (
                datetime(2026, 12, 10, 21, 0, 0, tzinfo=timezone.utc)
                .astimezone(EDMONTON_TZ)
                .strftime("%Y%m%d-%H%M")
            )
            self.assertEqual(item_dir.name, f"{exp_prefix}-Aer-Tour-Speaker")
            self.assertTrue((item_dir / "original.m4a").is_file())
            self.assertTrue((item_dir / "recorder_rough.txt").is_file())
            self.assertFalse((item_dir / "transcript.md").exists())
            ctx_txt = (item_dir / "context.md").read_text(encoding="utf-8")
            self.assertTrue("30:45" in ctx_txt, ctx_txt[:120])
            self.assertTrue("Wade Holst" in ctx_txt, ctx_txt[:120])
            self.assertTrue("Mark Speaker" in ctx_txt, ctx_txt[:120])
            self.assertTrue("\x60" not in ctx_txt, ctx_txt[:120])
            printed = buf.getvalue()
            self.assertTrue(
                f"Output: {item_rel}/original.m4a" in printed, printed[:120]
            )

    def test_importSource_zip(self) -> None:
        """Stage Recorder .zip bundles and verify CLI target routing/receipts."""
        cli_mod = self._loadImportCliModule()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._buildWorkspace(root)
            dl_dir = root / "Downloads"
            dl_dir.mkdir()
            bundle_zip = dl_dir / "Travers_Dam_Trevor.zip"
            with zipfile.ZipFile(bundle_zip, "w") as zf:
                zf.writestr("recording.m4a", b"zip-m4a-bytes")
                zf.writestr(
                    "transcript.txt",
                    "Trevor Oliveira and Wade Holst at Travers Dam.\n",
                )
            fixed_ts = datetime(
                2026, 12, 12, 20, 0, 0, tzinfo=timezone.utc
            ).timestamp()
            os.utime(bundle_zip, (fixed_ts, fixed_ts))

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                payload = {
                    "format": {
                        "duration": "900.0",
                        "tags": {"creation_time": "2026-12-12T20:00:00Z"},
                    }
                }
                return subprocess.CompletedProcess(
                    cmd, 0, stdout=json.dumps(payload), stderr=""
                )

            stager = core.RecorderImportStager(
                paths=paths,
                run_cmd=fake_run,
                downloads_dir=dl_dir,
                emit_stdout=False,
            )
            dry = stager.importSource(dry_run=True)
            self.assertEqual(dry["staged_count"], 1)
            item_rel = dry["staged"][0]["item_dir_rel"]
            self.assertFalse((root / item_rel).exists())

            out_buf = io.StringIO()
            old_stdout = sys.stdout
            try:
                sys.stdout = out_buf
                rc = cli_mod.runCli(
                    [
                        "--projects-root", str(root),
                        "--source", str(bundle_zip),
                        "--target", "hcip-meetings",
                    ],
                    run_cmd=fake_run,
                )
            finally:
                sys.stdout = old_stdout
            self.assertEqual(rc, 0)
            self.assertTrue((root / item_rel / "original.m4a").is_file())
            ctx_txt = (root / item_rel / "context.md").read_text(encoding="utf-8")
            self.assertTrue("Trevor Oliveira" in ctx_txt, ctx_txt[:120])


if __name__ == "__main__":
    unittest.main()
