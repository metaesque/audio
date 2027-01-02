"""Unit tests for mxy.audio.chunk.ChunkTranscriptPostHook."""

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any, List
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
AUDIOX_ROOT = Path(__file__).resolve().parents[5]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    AUDIOX_ROOT / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import chunk  # ChunkTranscriptPostHook  # noqa: E402


class TestChunkTranscriptPostHook(unittest.TestCase):
    """Verify master timestamp shifting, continuation, stitching, and repair."""

    _CLEAN_CLI: Any = None

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    @classmethod
    def _loadCleanCli(cls) -> Any:
        """Load and cache audio/bin/clean_interview_audio.py in-process."""
        if cls._CLEAN_CLI is None:
            cli_path = AUDIOX_ROOT / "bin" / "clean_interview_audio.py"
            spec = importlib.util.spec_from_file_location(
                "clean_interview_audio", cli_path
            )
            assert spec is not None and spec.loader is not None
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            cls._CLEAN_CLI = mod
        return cls._CLEAN_CLI

    @staticmethod
    def _setupItemDir(root: Path, name: str = "20261210-1215-Joey") -> Path:
        """Scaffold synthetic audiox and hcip item directory with context.md."""
        for proj in ("audio", "hcip"):
            for sub in ("bin", "data", "docs", "lib", "tests"):
                (root / proj / sub).mkdir(parents=True, exist_ok=True)
        item_dir = root / "hcip" / "data" / "audio" / "meetings" / name
        item_dir.mkdir(parents=True, exist_ok=True)
        (item_dir / "context.md").write_text(
            "# Meeting Context\n"
            "- **Acoustic Profile:** restaurant_suppress\n"
            "- **Candidate Participants:** Wade Holst, Mark Speaker\n",
            encoding="utf-8",
        )
        return item_dir

    def test_normalizeChunkMarkdown_shift(self) -> None:
        """Shift 0-based clip timestamps to master [MM:SS]/[HH:MM:SS] idempotently."""
        hook = chunk.ChunkTranscriptPostHook
        with tempfile.TemporaryDirectory() as tmp:
            item_dir = self._setupItemDir(Path(tmp).resolve())
            desc = hook.parseChunkDescriptor(
                item_dir, "part02_of_03_00h30m00s_to_01h00m00s.md"
            )
            self.assertIsNotNone(desc)
            raw = (
                "[" + "00:10] **Wade Martin Holst:** Let us check the feeder.\n"
                "[" + "05:45] Mark: Agreed on \x60800V\x60 busway.\n"
                "[" + "30:00] Paige Fletcher: Confirmed pollination setback.\n"
            )
            res = hook.normalizeChunkMarkdown(
                raw, desc, roster=["Wade Holst", "Mark Speaker", "Paige Holst"]
            )
            md = res["markdown"]
            for needle in (
                "[" + "30:10] Wade Holst: Let us check the feeder.",
                "[" + "35:45] Mark Speaker: Agreed on 800V busway.",
                "[" + "01:00:00] Paige Holst: Confirmed pollination setback.",
            ):
                self.assertTrue(needle in md, self._diag(md, needle))
            self.assertEqual(res["last_sec"], 3600)
            self.assertFalse(hook.isChunkTruncated(res, desc))
            idem = hook.normalizeChunkMarkdown(md, desc, roster=res["speakers"])
            self.assertEqual(idem["markdown"], md)

    def test_buildContinuationUpdate_local(self) -> None:
        """Emit clip-local playback timestamps and whole utterances on cutoff."""
        hook = chunk.ChunkTranscriptPostHook
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            item_dir = self._setupItemDir(root)
            base_md = item_dir / "part02_of_03_00h30m00s_to_01h00m00s.md"
            desc = hook.parseChunkDescriptor(item_dir, base_md.name)
            assert desc is not None
            norm_info = hook.normalizeChunkMarkdown(
                "[" + "00:15] Wade Holst: Starting second half hour.\n"
                "[" + "12:00] Mark Speaker: Stopped mid chunk at twelve minutes.\n",
                desc,
            )
            upd = hook.buildContinuationUpdate(
                root, item_dir, base_md, desc, norm_info, 1, batch_id="p02-of-03"
            )
            prompt = upd["batches"][0]["prompt"]
            self.assertTrue(
                ("[" + "12:00]") in prompt, self._diag(prompt, "[" + "12:00]")
            )
            self.assertTrue(
                ("[" + "30:00]") in prompt, self._diag(prompt, "[" + "30:00]")
            )
            self.assertTrue(
                "Stopped mid chunk at twelve minutes." in prompt,
                self._diag(prompt, "Stopped mid chunk at twelve minutes."),
            )
            self.assertTrue(
                "\x60" not in prompt, self._diag(prompt, "\x60", False)
            )

    def test_flow_truncation(self) -> None:
        """Queue insert_next on truncation, merge cont01, and dedupe stitch."""
        hook = chunk.ChunkTranscriptPostHook
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            item_dir = self._setupItemDir(root)
            p1_name = "part01_of_02_00h00m00s_to_00h30m00s.md"
            p2_name = "part02_of_02_00h30m00s_to_01h00m00s.md"
            p1_rel = f"hcip/data/audio/meetings/{item_dir.name}/{p1_name}"
            p2_rel = f"hcip/data/audio/meetings/{item_dir.name}/{p2_name}"

            (root / p1_rel).write_text(
                "[" + "00:15] Wade Holst: Opening the lunch discussion.\n"
                "[" + "08:30] Mark Speaker: Reviewing the regulatory timeline.\n",
                encoding="utf-8",
            )
            r1 = hook.runHook(
                root, {"verified_files": [p1_rel], "batch_id": "p01-of-02"}
            )
            self.assertTrue(r1["ok"])
            upd = r1["sprint_update"]
            self.assertIsNotNone(upd)
            assert upd is not None
            cont_batch = upd["batches"][0]
            cont_rel = cont_batch["expected_files"][0]

            (root / cont_rel).write_text(
                "[" + "08:30] Mark Speaker: Reviewing the regulatory timeline.\n"
                "[" + "29:50] Wade Holst: Overlapping boundary handoff sentence.\n",
                encoding="utf-8",
            )
            r1_cont = hook.runHook(
                root, {"verified_files": [cont_rel], "batch_id": "p01-of-02-c1"}
            )
            self.assertTrue(r1_cont["ok"])
            self.assertIsNone(r1_cont["sprint_update"])

            (root / p2_rel).write_text(
                "[" + "00:00] Wade: Overlapping boundary handoff sentence.\n"
                "[" + "15:00] Mark: Midpoint second chunk note.\n"
                "[" + "30:00] Wade: Closing right at one hour.\n"
                "[NO FURTHER SPEECH]\n",
                encoding="utf-8",
            )
            r2 = hook.runHook(
                root, {"verified_files": [p2_rel], "batch_id": "p02-of-02"}
            )
            self.assertTrue(r2["ok"])
            tr_rel = f"hcip/data/audio/meetings/{item_dir.name}/transcript.md"
            stitched = (root / tr_rel).read_text(encoding="utf-8")
            self.assertEqual(
                stitched.count("Overlapping boundary handoff sentence."), 1
            )
            self.assertTrue(
                ("[" + "45:00] Mark Speaker: Midpoint") in stitched,
                self._diag(stitched, "[" + "45:00] Mark Speaker: Midpoint"),
            )
            self.assertTrue(
                ("[" + "01:00:00] Wade Holst: Closing") in stitched,
                self._diag(stitched, "[" + "01:00:00] Wade Holst: Closing"),
            )

    def test_repairProjectTimestamps_apply(self) -> None:
        """Re-normalize drifted parts, re-stitch transcript.md, and stay idempotent."""
        hook = chunk.ChunkTranscriptPostHook
        cli_mod = self._loadCleanCli()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            item_dir = self._setupItemDir(root, "20261217-0900-SiteWalk")
            p1 = item_dir / "part01_of_02_00h00m00s_to_00h30m00s.md"
            p2 = item_dir / "part02_of_02_00h30m00s_to_01h00m00s.md"
            p1.write_text(
                "[" + "00:00] Wade Holst: Walking pad one.\n"
                "[" + "29:50] Mark Speaker: Heading to substation.\n",
                encoding="utf-8",
            )
            raw_p2 = (
                "[" + "00:00] Wade: Reviewing transformer pad.\n"
                "[" + "16:14] Mark: Halfway through drifted clip.\n"
                "[" + "32:28] Wade: Wrapping up site walk.\n"
            )
            p2.write_text(raw_p2, encoding="utf-8")
            (item_dir / "transcript.md").write_text(
                "stale raw stitch\n", encoding="utf-8"
            )

            dry = hook.repairProjectTimestamps(
                root, project_name="hcip", dry_run=True
            )
            self.assertTrue(dry["ok"])
            self.assertEqual(dry["parts_updated_count"], 1)
            self.assertEqual(dry["parts_rescaled_count"], 1)
            self.assertEqual(dry["transcripts_updated_count"], 1)
            self.assertEqual(p2.read_text(encoding="utf-8"), raw_p2)

            live = hook.repairProjectTimestamps(
                root, project_name="hcip", dry_run=False
            )
            self.assertEqual(live["parts_updated_count"], 1)
            self.assertEqual(live["parts_rescaled_count"], 1)
            self.assertEqual(live["transcripts_updated_count"], 1)
            stitched = (item_dir / "transcript.md").read_text(encoding="utf-8")
            for needle in (
                "[" + "30:00] Wade Holst: Reviewing transformer pad.",
                "[" + "45:00] Mark Speaker: Halfway through drifted clip.",
                "[" + "01:00:00] Wade Holst: Wrapping up site walk.",
            ):
                self.assertTrue(needle in stitched, self._diag(stitched, needle))

            idem = hook.repairProjectTimestamps(
                root, project_name="hcip", dry_run=False
            )
            self.assertEqual(idem["parts_updated_count"], 0)
            self.assertEqual(idem["transcripts_updated_count"], 0)

            out_buf = io.StringIO()
            with contextlib.redirect_stdout(out_buf):
                rc = cli_mod.runCli(
                    [
                        "--repair-timestamps",
                        "--project",
                        "hcip",
                        "--projects-root",
                        str(root),
                        "--dry-run",
                    ]
                )
            self.assertEqual(rc, 0)
            out_txt = out_buf.getvalue()
            self.assertTrue(
                "[REPAIR DRY-RUN]" in out_txt,
                self._diag(out_txt, "[REPAIR DRY-RUN]"),
            )

    def test_runHook_missing(self) -> None:
        """Return 422 when verified chunk file is missing or empty."""
        hook = chunk.ChunkTranscriptPostHook
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            item_dir = self._setupItemDir(root)
            miss_rel = (
                f"hcip/data/audio/meetings/{item_dir.name}/"
                "part01_of_01_00h00m00s_to_00h10m00s.md"
            )
            res = hook.runHook(root, {"verified_files": [miss_rel]})
            self.assertFalse(res["ok"])
            self.assertEqual(res["status_code"], 422)

    def test_parseChunkDescriptor_ffprobe(self) -> None:
        """Probe sibling .m4a duration, cache to progress.json, or fall back."""
        hook = chunk.ChunkTranscriptPostHook
        with tempfile.TemporaryDirectory() as tmp:
            item_dir = self._setupItemDir(Path(tmp).resolve(), "20261221-Probe")
            m4a_name = "part02_of_02_00h30m00s_to_01h00m00s.m4a"
            md_name = "part02_of_02_00h30m00s_to_01h00m00s.md"
            (item_dir / m4a_name).write_bytes(b"m4a-stub")
            prog_p = item_dir / "progress.json"
            prog_p.write_text(
                json.dumps({
                    "phase": "completed",
                    "chunks": [{
                        "part_index": 2, "total_parts": 2,
                        "filename": m4a_name, "start_sec": 1800.0, "end_sec": 3600.0,
                    }],
                }),
                encoding="utf-8",
            )
            calls: List[List[str]] = []

            def fake_ok(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                calls.append(cmd)
                return subprocess.CompletedProcess(
                    cmd, 0, stdout='{"format":{"duration":"612.4"}}', stderr=""
                )

            d1 = hook.parseChunkDescriptor(item_dir, md_name, run_cmd=fake_ok)
            assert d1 is not None
            self.assertEqual(len(calls), 1)
            self.assertEqual(d1["duration_sec"], 612.4)
            self.assertEqual(d1["duration_source"], "ffprobe")
            self.assertEqual(d1["end_sec"], 2412)

            d2 = hook.parseChunkDescriptor(item_dir, md_name, run_cmd=fake_ok)
            assert d2 is not None
            self.assertEqual(len(calls), 1)
            self.assertEqual(d2["duration_sec"], 612.4)

            prog_p.unlink()

            def fake_err(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                raise subprocess.CalledProcessError(1, cmd)

            d_fb = hook.parseChunkDescriptor(item_dir, md_name, run_cmd=fake_err)
            assert d_fb is not None
            self.assertEqual(d_fb["duration_sec"], 1800.0)
            self.assertEqual(d_fb["duration_source"], "filename_span")
            self.assertEqual(d_fb["end_sec"], 3600)

    def test_runHook_overshoot(self) -> None:
        """Rescale 33m55s overshoot onto verified bounds without continuation."""
        hook = chunk.ChunkTranscriptPostHook
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            item_dir = self._setupItemDir(root, "20261221-Overshoot")
            p1_m4a = "part01_of_01_00h00m00s_to_00h30m00s.m4a"
            p1_md = "part01_of_01_00h00m00s_to_00h30m00s.md"
            p1_rel = f"hcip/data/audio/meetings/{item_dir.name}/{p1_md}"
            (item_dir / p1_m4a).write_bytes(b"m4a-stub")
            (root / p1_rel).write_text(
                "[" + "00:00] Wade Holst: Opening thirty-minute clip.\n"
                "[" + "17:00] Mark Speaker: Midpoint exchange.\n"
                "[" + "33:55] Wade Holst: Overshot ending timestamp.\n",
                encoding="utf-8",
            )

            def fake_probe(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                return subprocess.CompletedProcess(
                    cmd, 0, stdout='{"format":{"duration":"1800.0"}}', stderr=""
                )

            res = hook.runHook(
                root,
                {"verified_files": [p1_rel], "batch_id": "p01-of-01", "run_cmd": fake_probe},
            )
            self.assertTrue(res["ok"])
            self.assertIsNone(res["sprint_update"])
            norm_txt = (root / p1_rel).read_text(encoding="utf-8")
            self.assertTrue(
                ("[" + "30:00] Wade Holst: Overshot ending timestamp.") in norm_txt,
                self._diag(norm_txt, "[" + "30:00] Wade Holst: Overshot"),
            )

    def test_buildContinuationUpdate_slash(self) -> None:
        """Omit redundant bracket gear when slash header emits; keep effort-only."""
        hook = chunk.ChunkTranscriptPostHook
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            item_dir = self._setupItemDir(root, "20261221-ContSlash")
            base_md = item_dir / "part01_of_02_00h00m00s_to_00h30m00s.md"
            desc = hook.parseChunkDescriptor(item_dir, base_md.name)
            assert desc is not None
            norm_info = hook.normalizeChunkMarkdown(
                "[" + "00:10] Wade Holst: Early cutoff.\n", desc
            )
            u_def = hook.buildContinuationUpdate(
                root, item_dir, base_md, desc, norm_info, 1, batch_id="p01-of-02"
            )
            p_def = u_def["batches"][0]["prompt"]
            self.assertTrue(
                p_def.startswith("/neon med\n"), self._diag(p_def, "/neon med\n")
            )
            self.assertTrue("[MED]" not in p_def, self._diag(p_def, "[MED]", False))
            self.assertEqual(u_def["batches"][0]["model"], "4 Neon")

            u_high = hook.buildContinuationUpdate(
                root, item_dir, base_md, desc, norm_info, 1,
                batch_id="p01-of-02", gear="HIGH",
            )
            p_high = u_high["batches"][0]["prompt"]
            self.assertTrue(
                p_high.startswith("/neon high\n"),
                self._diag(p_high, "/neon high\n"),
            )
            self.assertTrue("[HIGH]" not in p_high, self._diag(p_high, "[HIGH]", False))
            self.assertEqual(u_high["batches"][0]["gear"], "HIGH")

            u_carb = hook.buildContinuationUpdate(
                root, item_dir, base_md, desc, norm_info, 1,
                batch_id="p01-of-02", model="4 Carbon", gear="HIGH",
            )
            p_carb = u_carb["batches"][0]["prompt"]
            self.assertTrue(
                p_carb.startswith("/carbon high\n"),
                self._diag(p_carb, "/carbon high\n"),
            )
            self.assertTrue("[HIGH]" not in p_carb, self._diag(p_carb, "[HIGH]", False))

            u_eff = hook.buildContinuationUpdate(
                root, item_dir, base_md, desc, norm_info, 1,
                batch_id="p01-of-02", model="effort-only",
            )
            self.assertTrue(u_eff["batches"][0]["prompt"].startswith("[MED] "))
            self.assertFalse("model" in u_eff["batches"][0])

    def test_runHook_provenance(self) -> None:
        """Apply pts_start_sec offsets and promote item_meta to audio_diarized."""
        hook = chunk.ChunkTranscriptPostHook
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for proj in ("audio", "hcip"):
                for sub in ("bin", "data", "docs", "lib", "tests"):
                    (root / proj / sub).mkdir(parents=True, exist_ok=True)
            item = (
                root
                / "hcip"
                / "data"
                / "audio"
                / "moonshots"
                / "20261005-FO8VXvS8aw4-astro"
            )
            item.mkdir(parents=True, exist_ok=True)
            (item / "context.md").write_text(
                "# Episode Context\n"
                "- **Candidate Speakers:** Peter Diamandis, Astro Teller\n",
                encoding="utf-8",
            )
            (item / "item_meta.json").write_text(
                json.dumps(
                    {
                        "video_id": "FO8VXvS8aw4",
                        "transcript_provenance": "caption_auto",
                        "diarize_status": "pending_waves",
                    }
                ),
                encoding="utf-8",
            )
            p1_stem = "part01_of_02_00h00m00s_to_00h30m00s"
            p2_stem = "part02_of_02_00h30m00s_to_00h40m00s"
            (item / "progress.json").write_text(
                json.dumps(
                    {
                        "phase": "completed",
                        "chunks": [
                            {
                                "part_index": 1,
                                "total_parts": 2,
                                "filename": f"{p1_stem}.m4a",
                                "start_sec": 0.0,
                                "end_sec": 1800.0,
                                "pts_start_sec": 0.0,
                                "duration_sec": 1794.0,
                                "duration_source": "ffprobe",
                            },
                            {
                                "part_index": 2,
                                "total_parts": 2,
                                "filename": f"{p2_stem}.m4a",
                                "start_sec": 1800.0,
                                "end_sec": 2400.0,
                                "pts_start_sec": 1794.0,
                                "duration_sec": 600.0,
                                "duration_source": "ffprobe",
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            p1_rel = f"hcip/data/audio/moonshots/{item.name}/{p1_stem}.md"
            p2_rel = f"hcip/data/audio/moonshots/{item.name}/{p2_stem}.md"
            (root / p1_rel).write_text(
                "[" + "00:05] Peter Diamandis: Welcome to Moonshots.\n"
                "[" + "29:50] Astro Teller: Handing off into part two.\n",
                encoding="utf-8",
            )
            (root / p2_rel).write_text(
                "[" + "00:10] Astro Teller: Shifted by exact PTS start.\n"
                "[" + "10:00] Peter Diamandis: Episode wrap.\n",
                encoding="utf-8",
            )
            r1 = hook.runHook(
                root, {"verified_files": [p1_rel], "batch_id": "p01-of-02"}
            )
            self.assertTrue(r1["ok"])
            r2 = hook.runHook(
                root, {"verified_files": [p2_rel], "batch_id": "p02-of-02"}
            )
            self.assertTrue(r2["ok"])
            stitched = (item / "transcript.md").read_text(encoding="utf-8")
            self.assertTrue(
                ("[" + "30:04] Astro Teller: Shifted by exact PTS start.")
                in stitched,
                self._diag(stitched, "[" + "30:04] Astro Teller"),
            )
            meta = json.loads((item / "item_meta.json").read_text("utf-8"))
            self.assertEqual(meta["transcript_provenance"], "audio_diarized")
            self.assertEqual(meta["diarize_status"], "complete")
            self.assertTrue("Astro Teller" in meta["diarized_speakers"])


if __name__ == "__main__":
    unittest.main()
