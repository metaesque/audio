"""Unit tests for mxy.audio.core.AudioRecordingCleaner."""

import importlib.util
import io
import os
from pathlib import Path
import sys
import tempfile
from typing import Any
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    Path(__file__).resolve().parents[5] / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core  # AudioRecordingCleaner  # noqa: E402

CLEAN_CLI_PATH = (
    Path(__file__).resolve().parents[5] / "bin" / "clean_interview_audio.py"
)


class TestAudioRecordingCleaner(unittest.TestCase):
    """Verify 5-file protection, chunk parity, and legacy ext retirement."""

    @staticmethod
    def _loadCleanCli() -> Any:
        """Dynamically load clean_interview_audio CLI module for testing."""
        spec = importlib.util.spec_from_file_location(
            "clean_audio_cli", CLEAN_CLI_PATH
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_isProtectedFilename_files(self) -> None:
        """Protect 5-file artifacts and rollups while flagging scratch packs."""
        cleaner = core.AudioRecordingCleaner
        for fname in (
            "analysis.md",
            "summary.md",
            "details.md",
            "context.md",
            "context.proposed.md",
            "transcript.caption_auto.md",
            "item_meta.json",
            "conversation.md",
            "conversation.html",
            "rollup_context_meetings_20261101_to_20261115.md",
            "rollup_analysis_meetings_20261101_to_20261115.md",
            "actions-custom-window_v11.md",
            "details-custom-window.md",
        ):
            self.assertTrue(cleaner.isProtectedFilename(fname), fname)
            self.assertFalse(cleaner.isRemovableIntermediate(fname), fname)

        for scratch in (
            "transcripts_pack_01.md",
            "summaries_pack_02.md",
            "analysis_pack_03.md",
            "synthesis_resume_bundle_v12.md",
            "progress.json",
            "yt_info.json",
            "FO8VXvS8aw4.info.json",
            "_yt_scratch_tmp",
        ):
            self.assertTrue(cleaner.isRemovableIntermediate(scratch), scratch)
        self.assertTrue(cleaner.isPartialFilename("transcript.partial.md"))

    def test_inspectRecordingDir_fivefile(self) -> None:
        """Accept 5-file and standalone Turn-1 while rejecting half/dup sets."""
        cleaner = core.AudioRecordingCleaner
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            five_dir = root / "20261201-1000-FiveFileCall"
            solo_dir = root / "20261202-abc123xyz-StandaloneClip"
            half_dir = root / "20261203-1100-Turn1OnlyProject"
            dup_dir = root / "20261204-1200-LegacyDupSummary"
            for d in (five_dir, solo_dir, half_dir, dup_dir):
                d.mkdir(parents=True)

            verbatim = "# Transcript\n\n" + ("Speaker turn line.\n" * 35)
            ana_body = (
                "# Forensic Analysis\n- **layer_a_epoch:** 1\n\n"
                + ("A" * 240)
                + '\n[RECORDS_JSONL]\n{"kind":"FACT"}\n[/RECORDS_JSONL]\n'
            )
            brief_v12 = (
                "# Executive Brief\n- **project_version:** 12\n\n"
                + ("B" * 240)
            )
            brief_solo = (
                "# Executive Brief\n- **layer_a_epoch:** 1\n\n" + ("S" * 240)
            )
            det_v12 = (
                "# Baseline Details\n- **project_version:** 12\n\n"
                + ("D" * 180)
            )

            (five_dir / "original.m4a").write_bytes(b"M4A" * 100)
            (five_dir / "analysis_pack_01.md").write_text(
                "pack", encoding="utf-8"
            )
            (five_dir / "transcript.md").write_text(verbatim, encoding="utf-8")
            (five_dir / "analysis.md").write_text(ana_body, encoding="utf-8")
            (five_dir / "summary.md").write_text(brief_v12, encoding="utf-8")
            (five_dir / "details.md").write_text(det_v12, encoding="utf-8")
            (five_dir / "conversation.md").write_text(
                verbatim, encoding="utf-8"
            )

            res_five = cleaner.cleanRecordingDir(five_dir, dry_run=False)
            self.assertTrue(res_five["eligible"])
            self.assertTrue((five_dir / "analysis.md").is_file())
            self.assertTrue((five_dir / "summary.md").is_file())
            self.assertTrue((five_dir / "details.md").is_file())
            self.assertFalse((five_dir / "analysis_pack_01.md").exists())

            (solo_dir / "transcript.md").write_text(verbatim, encoding="utf-8")
            (solo_dir / "analysis.md").write_text(ana_body, encoding="utf-8")
            (solo_dir / "summary.md").write_text(brief_solo, encoding="utf-8")
            (solo_dir / "conversation.md").write_text(
                verbatim, encoding="utf-8"
            )
            (solo_dir / "summaries_pack_01.md").write_text(
                "pack", encoding="utf-8"
            )

            res_solo = cleaner.cleanRecordingDir(solo_dir, dry_run=False)
            self.assertTrue(res_solo["eligible"], f"{res_solo['reasons']}")
            self.assertFalse((solo_dir / "summaries_pack_01.md").exists())

            (half_dir / "transcript.md").write_text(verbatim, encoding="utf-8")
            (half_dir / "analysis.md").write_text(ana_body, encoding="utf-8")
            (half_dir / "conversation.md").write_text(
                verbatim, encoding="utf-8"
            )
            self.assertFalse(cleaner.inspectRecordingDir(half_dir)["eligible"])

            (dup_dir / "transcript.md").write_text(verbatim, encoding="utf-8")
            (dup_dir / "analysis.md").write_text(ana_body, encoding="utf-8")
            (dup_dir / "summary.md").write_text(ana_body, encoding="utf-8")
            (dup_dir / "conversation.md").write_text(
                verbatim, encoding="utf-8"
            )
            self.assertFalse(cleaner.inspectRecordingDir(dup_dir)["eligible"])

    def test_cleanRecordingDir_incomplete(self) -> None:
        """Hold chunk deletion until every chunk has part .md and 0 partials."""
        cleaner = core.AudioRecordingCleaner
        with tempfile.TemporaryDirectory() as tmp:
            rec = Path(tmp).resolve() / "20261122-1449-Family"
            rec.mkdir(parents=True)

            verbatim = "# Master Transcript\n" + ("Line of speech.\n" * 40)
            (rec / "original.m4a").write_bytes(b"master-audio")
            (rec / "part01_of_02_00h00m00s_to_00h30m00s.m4a").write_bytes(b"c1")
            (rec / "part02_of_02_00h30m00s_to_01h00m00s.m4a").write_bytes(b"c2")
            (rec / "part01_of_02_00h00m00s_to_00h30m00s.md").write_text(
                "## Part 01\n" + ("Speech line.\n" * 10), encoding="utf-8"
            )
            (rec / "transcript.md").write_text(verbatim, encoding="utf-8")
            (rec / "analysis.md").write_text(
                "# Analysis\n" + ("A" * 240), encoding="utf-8"
            )
            (rec / "actions_v11.md").write_text(
                "# Actions\n" + ("D" * 160), encoding="utf-8"
            )
            (rec / "conversation_v11.md").write_text(verbatim, encoding="utf-8")

            held = cleaner.cleanRecordingDir(rec, dry_run=False)
            self.assertFalse(held["eligible"])
            self.assertTrue(
                any("chunk transcripts incomplete" in r for r in held["reasons"])
            )
            self.assertTrue(
                (rec / "part02_of_02_00h30m00s_to_01h00m00s.m4a").is_file()
            )

            (rec / "part02_of_02_00h30m00s_to_01h00m00s.md").write_text(
                "## Part 02\n" + ("Speech line.\n" * 10), encoding="utf-8"
            )
            (rec / "transcript.partial.md").write_text("st", encoding="utf-8")
            self.assertFalse(
                cleaner.cleanRecordingDir(rec, dry_run=False)["eligible"]
            )

            (rec / "transcript.partial.md").unlink()
            cleaned = cleaner.cleanRecordingDir(rec, dry_run=False)
            self.assertTrue(cleaned["eligible"])
            self.assertEqual(len(cleaned["removed_names"]), 4)
            self.assertTrue((rec / "original.m4a").is_file())

    def test_cleanTargets_rollups(self) -> None:
        """Sync legacy conversation symlinks while keeping 5-file regular md."""
        cleaner = core.AudioRecordingCleaner
        with tempfile.TemporaryDirectory() as tmp:
            ax = Path(tmp).resolve() / "audio"
            yt_dir = ax / "moonshots" / "20261113-GZrDapFXk0I-jensen_departure"
            mod_dir = ax / "meetings" / "20261205-0930-UpgradedFiveFile"
            yt_dir.mkdir(parents=True)
            mod_dir.mkdir(parents=True)

            verbatim = "# Episode\n\n" + ("Caption line.\n" * 45)
            html_doc = "<" + "html></" + "html>\n"
            (yt_dir / "context.md").write_text("Note.\n", encoding="utf-8")
            (yt_dir / "transcript.md").write_text(verbatim, encoding="utf-8")
            (yt_dir / "summary.md").write_text(
                "# Digest\n" + ("S" * 260), encoding="utf-8"
            )
            (yt_dir / "actions_v11.md").write_text(
                "# Deltas\n" + ("D" * 260), encoding="utf-8"
            )
            (yt_dir / "conversation_v11.md").write_text(
                verbatim, encoding="utf-8"
            )
            (yt_dir / "conversation.html").write_text(
                html_doc, encoding="utf-8"
            )
            (yt_dir / "transcripts_pack_01.md").write_text(
                "scratch", encoding="utf-8"
            )

            (mod_dir / "transcript.md").write_text(verbatim, encoding="utf-8")
            (mod_dir / "analysis.md").write_text(
                "# Analysis\n" + ("A" * 260), encoding="utf-8"
            )
            (mod_dir / "summary.md").write_text(
                "# Brief\n" + ("B" * 260), encoding="utf-8"
            )
            (mod_dir / "details.md").write_text(
                "# Details\n" + ("D" * 260), encoding="utf-8"
            )
            (mod_dir / "conversation_v11.md").write_text(
                "# Old v11\n" + ("O" * 420), encoding="utf-8"
            )
            (mod_dir / "conversation.md").write_text(
                "# Modern 5-File\n" + ("M" * 420), encoding="utf-8"
            )

            live = cleaner.cleanTargets([ax], dry_run=False)
            self.assertEqual(live["cleaned_dirs_count"], 1)
            self.assertTrue((yt_dir / "context.md").is_file())
            self.assertTrue((yt_dir / "conversation.html").is_file())
            self.assertFalse((yt_dir / "transcripts_pack_01.md").exists())
            self.assertEqual(
                os.readlink(yt_dir / "conversation.md"), "conversation_v11.md"
            )
            self.assertFalse((mod_dir / "conversation.md").is_symlink())
            mod_conv = (mod_dir / "conversation.md").read_text(encoding="utf-8")
            self.assertTrue("Modern 5-File" in mod_conv, mod_conv[:120])

    def test_retireLegacyExtension_cli(self) -> None:
        """Retire audio/ext and MV3 files while keeping web/, bin/, data/."""
        cli_mod = self._loadCleanCli()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            ax_proj = root / "audio"
            for sub in ("bin", "data", "docs", "lib", "tests", "web", "ext"):
                (ax_proj / sub).mkdir(parents=True, exist_ok=True)
            (ax_proj / "ext" / "sidepanel.js").write_text(
                "// legacy ext\n", encoding="utf-8"
            )
            (ax_proj / "manifest.json").write_text(
                '{"manifest_version": 3}\n', encoding="utf-8"
            )
            (ax_proj / "package.json").write_text(
                '{"type": "module"}\n', encoding="utf-8"
            )
            vend = ax_proj / "lib" / "javascript" / "mxy" / "core" / "chromex"
            vend.mkdir(parents=True, exist_ok=True)
            (vend / "WorkerTimer.js").write_text("// vend\n", encoding="utf-8")

            (ax_proj / "web" / "manifest.json").write_text(
                '{"name": "Metaudio"}\n', encoding="utf-8"
            )
            (ax_proj / "bin" / "prep_interview_audio.py").write_text(
                "# serve\n", encoding="utf-8"
            )
            (ax_proj / "data" / "audiox_defaults.json").write_text(
                "{}\n", encoding="utf-8"
            )

            dry = core.AudioRecordingCleaner.retireLegacyExtension(
                ax_proj, dry_run=True
            )
            self.assertEqual(dry["removed_files_count"], 4)
            self.assertTrue((ax_proj / "ext" / "sidepanel.js").is_file())

            buf = io.StringIO()
            old_out = sys.stdout
            try:
                sys.stdout = buf
                rc = cli_mod.runCli(
                    ["--projects-root", str(root), "--retire-ext"]
                )
            finally:
                sys.stdout = old_out
            self.assertEqual(rc, 0)
            self.assertFalse((ax_proj / "ext").exists())
            self.assertFalse((ax_proj / "manifest.json").exists())
            self.assertTrue((ax_proj / "web" / "manifest.json").is_file())
            out_txt = buf.getvalue()
            self.assertTrue("Output: audio/ext" in out_txt, out_txt[:120])

    def test_retireTopLevelShims_cli(self) -> None:
        """Retire top-level mxy.audio shims, shim tests, and *.bak safely."""
        cli_mod = self._loadCleanCli()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            ax_proj = root / "audio"
            lib_top = ax_proj / "lib" / "python" / "mxy" / "audio"
            lib_sub = lib_top / "core"
            tst_top = ax_proj / "tests" / "python" / "mxy" / "audio"
            tst_sub = tst_top / "core"
            for d in (lib_sub, tst_sub):
                d.mkdir(parents=True, exist_ok=True)
            (lib_top / "__init__.py").write_text("# pkg\n", encoding="utf-8")
            (lib_top / "AudioRecordingCleaner.py").write_text(
                "# shim\n", encoding="utf-8"
            )
            (lib_sub / "AudioRecordingCleaner.py").write_text(
                "# real\n", encoding="utf-8"
            )
            (tst_top / "__init__.py").write_text("# bad\n", encoding="utf-8")
            (tst_top / "TestAudioRecordingCleaner.py").write_text(
                "# shim test\n", encoding="utf-8"
            )
            (tst_sub / "TestAudioRecordingCleaner.py").write_text(
                "# real test\n", encoding="utf-8"
            )
            (ax_proj / "Makefile.bak").write_text("# bak\n", encoding="utf-8")

            dry = core.AudioRecordingCleaner.retireTopLevelShims(
                ax_proj, dry_run=True
            )
            self.assertEqual(dry["removed_files_count"], 4)
            self.assertTrue((lib_top / "AudioRecordingCleaner.py").is_file())

            buf = io.StringIO()
            old_out = sys.stdout
            try:
                sys.stdout = buf
                rc = cli_mod.runCli(
                    ["--projects-root", str(root), "--retire-shims"]
                )
            finally:
                sys.stdout = old_out
            self.assertEqual(rc, 0)
            self.assertTrue((lib_top / "__init__.py").is_file())
            self.assertTrue((lib_sub / "AudioRecordingCleaner.py").is_file())
            self.assertTrue((tst_sub / "TestAudioRecordingCleaner.py").is_file())
            self.assertFalse((lib_top / "AudioRecordingCleaner.py").exists())
            self.assertFalse((tst_top / "__init__.py").exists())
            self.assertFalse((tst_top / "TestAudioRecordingCleaner.py").exists())
            self.assertFalse((ax_proj / "Makefile.bak").exists())
            out_txt = buf.getvalue()
            self.assertTrue("[RETIRE-SHIMS]" in out_txt, out_txt[:120])


if __name__ == "__main__":
    unittest.main()
