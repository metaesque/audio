"""Unit tests for mxy.audio.chunk.ChunkWaveManifestBuilder."""

import io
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

from mxy.audio import chunk, core  # ChunkWaveManifestBuilder, FfmpegChunkEngine  # noqa: E402


class _StubPopen:
    """Offline Popen stub writing single-pass or multi-zone .m4a chunks."""

    def __init__(self, out_dir: Path, cmd: List[str], seg_rows: str = "") -> None:
        """Stage synthetic ffmpeg progress output and chunk files."""
        self.stdout = io.StringIO("out_time_us=600000000\n")
        self.stderr = io.StringIO("")
        self.returncode = 0
        if "-segment_list" in cmd:
            for idx, _ in enumerate(seg_rows.strip().splitlines()):
                (out_dir / f"_raw_seg_{idx:03d}.m4a").write_bytes(
                    b"ftypM4A-seg"
                )
            (out_dir / "segments.csv").write_text(seg_rows, encoding="utf-8")
        else:
            Path(cmd[-1]).write_bytes(b"ftypM4A-zoned")

    def poll(self) -> int:
        """Return simulated zero exit status."""
        return 0

    def communicate(self) -> tuple[str, str]:
        """Return empty stdout and stderr buffers."""
        return ("", "")


class TestChunkWaveManifestBuilder(unittest.TestCase):
    """Verify auto-profile chunking, raw-file specs, and speaker-carry waves."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create shared temporary root and cache Makefile text once."""
        cls._tmp = tempfile.TemporaryDirectory()
        cls._cls_root = Path(cls._tmp.name).resolve()
        cls._makefile_text = (PROJECTS_ROOT / "audio" / "Makefile").read_text(
            encoding="utf-8"
        )

    @classmethod
    def tearDownClass(cls) -> None:
        """Clean up shared temporary directory after all test methods."""
        cls._tmp.cleanup()

    @staticmethod
    def _makeOfflineEngine(duration: str = "1200.0") -> chunk.FfmpegChunkEngine:
        """Build an offline FfmpegChunkEngine that never invokes live ffprobe."""

        def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
            return subprocess.CompletedProcess(
                cmd, 0, stdout=f'{{"format":{{"duration":"{duration}"}}}}', stderr=""
            )

        return chunk.FfmpegChunkEngine(run_cmd=fake_run, emit_stdout=False)

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    @staticmethod
    def _makeWorkspace(root: Path) -> core.AudioxWorkspacePaths:
        """Scaffold synthetic audiox and hcip directories with primer/vocab."""
        for proj in ("audio", "hcip"):
            for sub in ("bin", "data", "docs", "lib", "tests"):
                (root / proj / sub).mkdir(parents=True, exist_ok=True)
        ax_dir = root / "hcip" / "data" / "audio"
        (ax_dir / "meetings").mkdir(parents=True, exist_ok=True)
        (ax_dir / "hcip_primer.md").write_text(
            "# HCIP Primer\n\n"
            "- Wade Holst and Mark Speaker reviewed AER interconnection.\n",
            encoding="utf-8",
        )
        cfg = {
            "schemaVersion": 3,
            "projectId": "hcip",
            "primerAttachment": "audio/hcip_primer.md",
            "defaults": {
                "primarySpeakers": "Wade Holst",
                "domainVocab": [
                    "Metaxy Research Inc.",
                    "Mark Speaker",
                    "Venlo",
                ],
            },
        }
        (ax_dir / "audiox_project.json").write_text(
            json.dumps(cfg, indent=2), encoding="utf-8"
        )
        return core.AudioxWorkspacePaths(
            projects_root=root, domain_project="hcip"
        )

    def test_computeCheckpoints_zero(self) -> None:
        """Compute 5-point 0-based clip playback checkpoints without [60:00]."""
        builder_cls = chunk.ChunkWaveManifestBuilder
        pts = builder_cls.computeCheckpoints(1800.0, 3600.0)
        self.assertEqual(
            pts,
            [
                "[" + "00:00]",
                "[" + "07:30]",
                "[" + "15:00]",
                "[" + "22:30]",
                "[" + "30:00]",
            ],
        )

    def test_extractProperNounHints(self) -> None:
        """Extract canonicalized proper-noun hints excluding common stop words."""
        builder_cls = chunk.ChunkWaveManifestBuilder
        hints = builder_cls.extractProperNounHints(
            "The Monday meeting with Wade Martin Holst, Paige Fletcher, "
            "and Travers Dam."
        )
        diag = str(hints)[:120]
        self.assertTrue("Wade Holst" in hints, diag)
        self.assertTrue("Paige Holst" in hints, diag)
        self.assertTrue("Travers Dam" in hints, diag)
        self.assertFalse("Monday" in hints, diag)

    def test_extractPreviousChunkCarry_roster(self) -> None:
        """Extract bold and plain speaker roster plus 4 trailing lines."""
        builder_cls = chunk.ChunkWaveManifestBuilder
        with tempfile.TemporaryDirectory() as tmp:
            p1 = Path(tmp).resolve() / "part01_of_02_00h00m00s_to_00h20m00s.md"
            t1 = "[" + "00:05] **Wade Holst:** First line."
            t2 = "[" + "05:10] **Mark Speaker**: Second line."
            t3 = "[" + "10:20] Wade Holst: Third line."
            t4 = "[" + "15:30] Mark Speaker: Fourth line."
            t5 = "[" + "19:55] **Wade Holst:** Fifth line at boundary."
            p1.write_text(
                "\n".join([t1, t2, t3, t4, t5]) + "\n", encoding="utf-8"
            )

            carry = builder_cls.extractPreviousChunkCarry(p1)
            self.assertEqual(carry["speakers"], ["Wade Holst", "Mark Speaker"])
            self.assertEqual(len(carry["tail_lines"]), 4)
            self.assertEqual(carry["tail_lines"][0], t2)
            self.assertEqual(carry["tail_lines"][-1], t5)

    def test_buildSprintWaves_restaurant(self) -> None:
        """Chunk restaurant audio and emit structured ax_ctx SPRINT manifests."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._makeWorkspace(root)
            mt = root / "hcip" / "data" / "audio" / "meetings"
            item_dir = mt / "20261210-1215-Joey-Lunch"
            done_dir = mt / "20261209-0900-Done"
            item_dir.mkdir(parents=True, exist_ok=True)
            done_dir.mkdir(parents=True, exist_ok=True)
            (item_dir / "original.m4a").write_bytes(b"master-m4a")
            (item_dir / "context.md").write_text(
                "# Meeting Context\n"
                "- **Acoustic Profile:** restaurant_suppress\n"
                "- **Candidate Participants:** Wade Holst, Mark Speaker\n",
                encoding="utf-8",
            )
            (item_dir / "recorder_rough.txt").write_text(
                "Rough transcript mentioning Eau Claire and R8dius.\n",
                encoding="utf-8",
            )
            (done_dir / "original.m4a").write_bytes(b"done-m4a")
            (done_dir / "transcript.md").write_text("Done.\n", encoding="utf-8")

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                return subprocess.CompletedProcess(
                    cmd, 0, stdout='{"format":{"duration":"2400.0"}}', stderr=""
                )

            def fake_popen(cmd: List[str], **kw: Any) -> _StubPopen:
                rows = (
                    "_raw_seg_000.m4a,0.0,1200.0\n"
                    "_raw_seg_001.m4a,1200.0,2400.0\n"
                )
                return _StubPopen(item_dir, cmd, seg_rows=rows)

            engine = chunk.FfmpegChunkEngine(
                run_cmd=fake_run, popen_cmd=fake_popen, emit_stdout=False
            )
            res = chunk.ChunkWaveManifestBuilder(
                paths=paths, engine=engine
            ).buildSprintWaves(project_name="hcip")

            self.assertEqual(res["pending_item_count"], 1)
            self.assertEqual(res["wave_count"], 1)
            self.assertEqual(
                res["items"][0]["acoustic_profile"], "restaurant_suppress"
            )
            self.assertTrue(res["items"][0]["chunked_now"])

            wave = res["waves"][0]
            manifest = wave["manifest"]
            self.assertEqual(wave["pack_name"], "ax_ctx_joeylu01.txt")
            self.assertLessEqual(len(wave["pack_name"]), 20)
            self.assertEqual(manifest["kind"], "corpus")
            self.assertEqual(manifest["post_batch_hook"], "transcribe_chunk")
            self.assertEqual(manifest["max_discovery_turns"], 0)
            self.assertTrue(manifest["data_only"])
            self.assertEqual(len(manifest["batches"]), 2)
            raw0, raw1 = wave["raw_file_specs"][0], wave["raw_file_specs"][1]
            self.assertTrue(
                raw0["raw_url"].startswith(
                    "/raw-file?rel_path=hcip/data/audio/meetings/"
                ),
                raw0["raw_url"][:120],
            )
            self.assertEqual(raw0["mime_type"], "audio/mp4")
            self.assertEqual(
                manifest["context_files"],
                [
                    "AGENTS.md",
                    "config/prompts/profiles/gemini_web.md",
                    wave["brief_rel"],
                ],
            )
            b1, b2 = manifest["batches"][0], manifest["batches"][1]
            self.assertEqual(b1["input_files"], [raw0["rel_path"]])
            self.assertEqual(b2["input_files"], [raw1["rel_path"]])
            self.assertFalse(b1["run_tests"])
            self.assertTrue("\x60" not in b1["prompt"] and "\x60" not in b2["prompt"])
            for needle in (
                "ax_ctx_joeylu01.txt",
                "foreground table speakers only",
                "starting at [" + "00:00]",
                f"[FILE:{b1['expected_files'][0]}]",
            ):
                self.assertTrue(
                    needle in b1["prompt"], self._diag(b1["prompt"], needle)
                )
            self.assertTrue("final utterances of part 1" in b2["prompt"])
            brief_txt = (root / wave["brief_rel"]).read_text(encoding="utf-8")
            self.assertTrue("\x60" not in brief_txt)
            for needle in (
                "ax_ctx_joeylu01.txt",
                "Foreground Restaurant Filtering Law",
                "Eau Claire",
                "Venlo",
                "AER interconnection",
            ):
                self.assertTrue(needle in brief_txt, self._diag(brief_txt, needle))
            sprint_txt = (root / wave["sprint_file_rel"]).read_text(encoding="utf-8")
            parsed_sprint = json.loads(
                sprint_txt.split("[SPRINT]\n", 1)[1].rsplit("\n[/SPRINT]", 1)[0]
            )
            self.assertEqual(parsed_sprint["sprint_id"], manifest["sprint_id"])
            self.assertEqual(
                parsed_sprint["context_files"], manifest["context_files"]
            )

    def test_buildSprintWaves_carry(self) -> None:
        """Skip validated part 1, stamp 4 Neon MED, and carry clean tail lines."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._makeWorkspace(root)
            item_dir = (
                root
                / "hcip"
                / "data"
/ "audio"
                / "meetings"
                / "20261102-1911-MarkEvanSpeaker"
            )
            item_dir.mkdir(parents=True, exist_ok=True)
            (item_dir / "original.m4a").write_bytes(b"master")
            (item_dir / "part01_of_03_00h00m00s_to_00h30m00s.m4a").write_bytes(b"c1")
            (item_dir / "part02_of_03_00h30m00s_to_01h00m00s.m4a").write_bytes(b"c2")
            (item_dir / "part03_of_03_01h00m00s_to_01h04m04s.m4a").write_bytes(b"c3")
            l1 = (
                "[" + "29:50] **Wade Holst:** Let us inspect the behind-the-meter "
                "intake manifold pressure."
            )
            l2 = "[" + "29:58] **Mark Speaker:** Sounds good."
            (item_dir / "part01_of_03_00h00m00s_to_00h30m00s.md").write_text(
                f"{l1}\n{l2}\n", encoding="utf-8"
            )

            builder = chunk.ChunkWaveManifestBuilder(paths=paths)
            res = builder.build_sprint_waves(
                project_name="hcip", collections=["meetings"]
            )
            self.assertEqual(res["wave_count"], 1)
            self.assertFalse(res["items"][0]["chunked_now"])
            self.assertEqual(res["items"][0]["completed_chunks"], 1)
            self.assertEqual(res["items"][0]["pending_chunks"], 2)

            wave = res["waves"][0]
            self.assertEqual(wave["pack_name"], "ax_ctx_markev01.txt")
            self.assertEqual(wave["tier"], "mechanical")
            self.assertEqual(wave["model"], "4 Neon")
            self.assertEqual(wave["gear"], "MED")
            manifest = wave["manifest"]
            self.assertEqual(manifest["tier"], "mechanical")
            self.assertEqual(manifest["model"], "4 Neon")
            batches = manifest["batches"]
            self.assertEqual([b["id"] for b in batches], ["p02-of-03", "p03-of-03"])
            for b_spec in batches:
                self.assertEqual(b_spec["tier"], "mechanical")
                self.assertEqual(b_spec["model"], "4 Neon")
                self.assertEqual(b_spec["gear"], "MED")
            p2_prompt = batches[0]["prompt"]
            self.assertTrue(
                " / " not in p2_prompt, self._diag(p2_prompt, " / ", False)
            )
            self.assertTrue(
                ("[" + "60:00]") not in p2_prompt,
                self._diag(p2_prompt, "[" + "60:00]", False),
            )
            for needle in (
                "Wade Holst, Mark Speaker",
                "intake manifold pressure.",
                "Sounds good.",
                "[" + "00:00], [" + "07:30], [" + "15:00], [" + "22:30], [" + "30:00]",
            ):
                self.assertTrue(
                    needle in p2_prompt, self._diag(p2_prompt, needle)
                )
            brief_txt = (root / wave["brief_rel"]).read_text(encoding="utf-8")
            self.assertTrue(
                "Pre-verified Speakers from Part 01: Wade Holst, Mark Speaker"
                in brief_txt,
                self._diag(brief_txt, "Pre-verified Speakers from Part 01"),
            )

    def test_buildSprintWaves_effort(self) -> None:
        """Omit model key when effort-only is passed while keeping [MED] gear."""
        root = self._cls_root / "effort"
        paths = self._makeWorkspace(root)
        item_dir = (
            root / "hcip" / "data" / "audio" / "meetings" / "20261216-1400-EffortOnly"
        )
        item_dir.mkdir(parents=True, exist_ok=True)
        (item_dir / "original.m4a").write_bytes(b"master")
        (item_dir / "part01_of_01_00h00m00s_to_00h15m00s.m4a").write_bytes(b"c1")

        builder = chunk.ChunkWaveManifestBuilder(
            paths=paths, engine=self._makeOfflineEngine()
        )
        eff_res = builder.buildSprintWaves(
            project_name="hcip", collections=["meetings"], model="effort-only"
        )
        wave = eff_res["waves"][0]
        self.assertEqual(wave["model"], "")
        self.assertEqual(wave["gear"], "MED")
        self.assertFalse("model" in wave["manifest"])
        b0 = wave["manifest"]["batches"][0]
        self.assertFalse("model" in b0)
        self.assertEqual(b0["gear"], "MED")
        self.assertTrue(b0["prompt"].startswith("[MED] "))

        carb_res = builder.buildSprintWaves(
            project_name="hcip", collections=["meetings"], model="4 Carbon"
        )
        c_wave = carb_res["waves"][0]
        self.assertEqual(c_wave["model"], "4 Carbon")
        self.assertEqual(c_wave["manifest"]["model"], "4 Carbon")
        self.assertEqual(c_wave["manifest"]["batches"][0]["model"], "4 Carbon")
        c_prompt = c_wave["manifest"]["batches"][0]["prompt"]
        self.assertTrue(
            c_prompt.startswith("/carbon med\nTranscribe "),
            self._diag(c_prompt, "/carbon med\nTranscribe "),
        )
        self.assertTrue(
            "[MED]" not in c_prompt, self._diag(c_prompt, "[MED]", False)
        )

    def test_buildSprintWaves_gear(self) -> None:
        """Propagate optional HIGH/LOW gear across summary, waves, and prompts."""
        root = self._cls_root / "wave_gear"
        paths = self._makeWorkspace(root)
        item_dir = root / "hcip" / "data" / "audio" / "meetings" / "20261216-1500-Gear"
        item_dir.mkdir(parents=True, exist_ok=True)
        (item_dir / "original.m4a").write_bytes(b"master")
        (item_dir / "part01_of_01_00h00m00s_to_00h10m00s.m4a").write_bytes(b"c1")
        builder = chunk.ChunkWaveManifestBuilder(paths=paths, engine=self._makeOfflineEngine())
        hi = builder.buildSprintWaves(project_name="hcip", collections=["meetings"], gear="HIGH")
        self.assertEqual(hi["gear"], "HIGH")
        self.assertEqual(hi["waves"][0]["gear"], "HIGH")
        b_hi = hi["waves"][0]["manifest"]["batches"][0]
        self.assertEqual(b_hi["gear"], "HIGH")
        self.assertTrue(b_hi["prompt"].startswith("/neon high\nTranscribe "), b_hi["prompt"][:120])
        self.assertTrue("[HIGH]" not in b_hi["prompt"], b_hi["prompt"][:120])
        lo = builder.buildSprintWaves(project_name="hcip", collections=["meetings"], gear="LOW")
        self.assertEqual(lo["gear"], "LOW")
        self.assertTrue(lo["waves"][0]["manifest"]["batches"][0]["prompt"].startswith("/neon low\nTranscribe "))

    def test_buildSprintWaves_scoped(self) -> None:
        """Isolate meetings chunk queue, sprint IDs, and dry_run from moonshots."""
        root = self._cls_root / "scoped"
        paths = self._makeWorkspace(root)
        ax = root / "hcip" / "data" / "audio"
        m_dir = ax / "meetings" / "20261211-1000-Meet"
        y_dir = ax / "moonshots" / "20261211-1100-Podcast"
        for d in (m_dir, y_dir):
            d.mkdir(parents=True, exist_ok=True)
            (d / "original.m4a").write_bytes(b"stub-m4a")

        dry_builder = chunk.ChunkWaveManifestBuilder(
            paths=paths, engine=self._makeOfflineEngine("1200.0")
        )
        dry = dry_builder.buildSprintWaves(
            project_name="hcip", collections=["meetings"], dry_run=True
        )
        self.assertEqual(dry["collections"], ["meetings"])
        self.assertEqual(dry["pending_item_count"], 1)
        self.assertEqual(dry["wave_count"], 1)
        self.assertFalse((ax / "corpus_meetings_chunk_transcribe_queue.json").exists())

        def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
            return subprocess.CompletedProcess(
                cmd, 0, stdout='{"format":{"duration":"1200.0"}}', stderr=""
            )

        def fake_popen(cmd: List[str], **kw: Any) -> _StubPopen:
            return _StubPopen(m_dir, cmd, seg_rows="_raw_seg_000.m4a,0.0,1200.0\n")

        engine = chunk.FfmpegChunkEngine(
            run_cmd=fake_run, popen_cmd=fake_popen, emit_stdout=False
        )
        builder = chunk.ChunkWaveManifestBuilder(paths=paths, engine=engine)
        res = builder.buildSprintWaves(project_name="hcip", collections=["meetings"])
        self.assertEqual(res["pending_item_count"], 1)
        self.assertEqual(res["waves"][0]["sprint_id"], "ax-mt-tr-w01")
        self.assertTrue(
            "sprint_transcribe_meetings_w01_" in res["waves"][0]["sprint_file_rel"]
        )
        self.assertTrue((ax / "corpus_meetings_chunk_transcribe_queue.json").is_file())
        self.assertFalse((ax / "corpus_chunk_transcribe_queue.json").exists())
        self.assertEqual(list(y_dir.glob("part*.m4a")), [])

    def test_discoverPendingItems_excluded(self) -> None:
        """Skip excluded items configured in audiox_project.json."""
        root = self._cls_root / "excluded"
        paths = self._makeWorkspace(root)
        ax = root / "hcip" / "data" / "audio"
        cfg_p = ax / "audiox_project.json"
        cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
        cfg["exclude_items"] = [
            "20261205-1440-Baby-Shower",
            "meetings/20261206-0900-Personal",
        ]
        cfg_p.write_text(json.dumps(cfg, indent=2), encoding="utf-8")

        keep_d = ax / "meetings" / "20261208-1338-Dell-Symposium1"
        skip_a = ax / "meetings" / "20261205-1440-Baby-Shower"
        skip_b = ax / "meetings" / "20261206-0900-Personal"
        for item_d in (keep_d, skip_a, skip_b):
            item_d.mkdir(parents=True, exist_ok=True)
            (item_d / "original.m4a").write_bytes(b"stub-m4a")

        builder = chunk.ChunkWaveManifestBuilder(
            paths=paths, engine=self._makeOfflineEngine("1200.0")
        )
        found = builder.discoverPendingItems(
            project_name="hcip", collections=["meetings"]
        )
        self.assertEqual([p.name for p in found], [keep_d.name])
        dry = builder.buildSprintWaves(
            project_name="hcip", collections=["meetings"], dry_run=True
        )
        self.assertEqual(dry["pending_item_count"], 1)
        self.assertEqual(
            dry["items"][0]["item_dir_rel"],
            f"hcip/data/audio/meetings/{keep_d.name}",
        )

    def test_buildSprintWaves_multiwave(self) -> None:
        """Split 60-min clips at 380k tokens and isolate per-batch input_files."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._makeWorkspace(root)
            item_dir = (
                root
                / "hcip"
                / "data"
/ "audio"
                / "meetings"
                / "20261214-1400-Five-Chunks"
            )
            item_dir.mkdir(parents=True, exist_ok=True)
            (item_dir / "original.m4a").write_bytes(b"master")
            chunk_rels: List[str] = []
            for idx in range(1, 6):
                sh = f"0{idx - 1}h00m00s"
                eh = f"0{idx}h00m00s"
                fname = f"part{idx:02d}_of_05_{sh}_to_{eh}.m4a"
                p = item_dir / fname
                p.write_bytes(f"chunk-{idx}".encode("utf-8"))
                chunk_rels.append(f"hcip/data/audio/meetings/{item_dir.name}/{fname}")

            builder = chunk.ChunkWaveManifestBuilder(paths=paths)
            res = builder.buildSprintWaves(
                project_name="hcip", collections=["meetings"], json_mode=True
            )
            self.assertEqual(res["wave_count"], 2)

            w1, w2 = res["waves"][0], res["waves"][1]
            self.assertEqual(w1["audio_duration_sec"], 10800.0)
            self.assertEqual(w2["audio_duration_sec"], 7200.0)
            self.assertLessEqual(w1["est_wave_tokens"], 380000)
            self.assertLessEqual(w2["est_wave_tokens"], 380000)
            self.assertEqual(
                w1["manifest"]["context_files"],
                ["AGENTS.md", "config/prompts/profiles/gemini_web.md", w1["brief_rel"]],
            )
            self.assertEqual(
                w2["manifest"]["context_files"],
                ["AGENTS.md", "config/prompts/profiles/gemini_web.md", w2["brief_rel"]],
            )
            self.assertEqual(
                [b["input_files"] for b in w1["manifest"]["batches"]],
                [[rel] for rel in chunk_rels[:3]],
            )
            self.assertEqual(
                [b["input_files"] for b in w2["manifest"]["batches"]],
                [[rel] for rel in chunk_rels[3:]],
            )
            self.assertEqual(
                [s["rel_path"] for s in w1["raw_file_specs"]],
                chunk_rels[:3],
            )
            self.assertEqual(
                [s["rel_path"] for s in w2["raw_file_specs"]],
                chunk_rels[3:],
            )

    def test_buildSprintWaves_sixchunks(self) -> None:
        """Pack 6 sequential 30-min clips into one wave <= 380k tokens."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._makeWorkspace(root)
            item_dir = (
                root
                / "hcip"
                / "data"
/ "audio"
                / "meetings"
                / "20261217-0900-Six-HalfHour"
            )
            item_dir.mkdir(parents=True, exist_ok=True)
            (item_dir / "original.m4a").write_bytes(b"master")
            for idx in range(1, 7):
                s_min, e_min = (idx - 1) * 30, idx * 30
                sh = f"{s_min // 60:02d}h{s_min % 60:02d}m00s"
                eh = f"{e_min // 60:02d}h{e_min % 60:02d}m00s"
                fname = f"part{idx:02d}_of_06_{sh}_to_{eh}.m4a"
                (item_dir / fname).write_bytes(f"c{idx}".encode("utf-8"))

            builder = chunk.ChunkWaveManifestBuilder(paths=paths)
            res = builder.buildSprintWaves(
                project_name="hcip", collections=["meetings"], json_mode=True
            )
            self.assertEqual(res["wave_count"], 1)
            wave = res["waves"][0]
            self.assertEqual(wave["batch_count"], 6)
            self.assertEqual(wave["audio_duration_sec"], 10800.0)
            self.assertEqual(wave["est_wave_tokens"], 379600)
            self.assertLessEqual(wave["est_wave_tokens"], 380000)

    def test_buildSprintWaves_progress(self) -> None:
        """Emit eager-header ProgressTable rows and suppress in json_mode."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._makeWorkspace(root)
            item_dir = (
                root
                / "hcip"
                / "data"
/ "audio"
                / "meetings"
                / "20261217-1000-Progress-Check"
            )
            item_dir.mkdir(parents=True, exist_ok=True)
            (item_dir / "original.m4a").write_bytes(b"master")
            (item_dir / "part01_of_01_00h00m00s_to_00h30m00s.m4a").write_bytes(b"c1")

            builder = chunk.ChunkWaveManifestBuilder(paths=paths)
            buf = io.StringIO()
            builder.buildSprintWaves(
                project_name="hcip",
                collections=["meetings"],
                dry_run=True,
                progress_stream=buf,
                json_mode=False,
            )
            out = buf.getvalue()
            for needle in (
                "AudioX Chunk Wave Prep (1 total)",
                "est_tok",
                "20261217-1000-Progress-Check",
            ):
                self.assertTrue(needle in out, self._diag(out, needle))

            quiet_buf = io.StringIO()
            builder.buildSprintWaves(
                project_name="hcip",
                collections=["meetings"],
                dry_run=True,
                progress_stream=quiet_buf,
                json_mode=True,
            )
            self.assertEqual(quiet_buf.getvalue(), "")

    def test_renderWaveBrief_override(self) -> None:
        """Hydrate wave brief and chunk prompt from audiox_chunk_transcription."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._makeWorkspace(root)
            prompts_dir = root / "config" / "prompts"
            prompts_dir.mkdir(parents=True, exist_ok=True)
            (prompts_dir / "audiox_chunk_transcription.md").write_text(
                "# Custom Chunk Templates\n\n## Wave Brief\n\n"
                "# Custom Brief Header: {{ITEM_NAME}}\n{{EXTRA_WAVE_SECTIONS}}\n\n"
                "## Chunk Batch Prompt\n\n"
                "{{GEAR_PREFIX}}CustomChunk {{PART_LABEL}} -> [FILE:{{TARGET_MD_REL}}] "
                "pts={{CHECKPOINTS_LINE}}"
                "{{RESTAURANT_CLAUSE}}{{SPEAKER_CONTEXT_CLAUSE}}{{PREV_CARRY_CLAUSE}}\n",
                encoding="utf-8",
            )
            item_dir = root / "hcip" / "data" / "audio" / "meetings" / "20261215-0900-Override"
            item_dir.mkdir(parents=True, exist_ok=True)
            (item_dir / "original.m4a").write_bytes(b"master")
            (item_dir / "part01_of_01_00h00m00s_to_00h10m00s.m4a").write_bytes(b"c1")
            builder = chunk.ChunkWaveManifestBuilder(paths=paths)
            res = builder.buildSprintWaves(project_name="hcip", collections=["meetings"])
            wave = res["waves"][0]
            brief_txt = (root / wave["brief_rel"]).read_text(encoding="utf-8")
            hdr = "# Custom Brief Header: 20261215-0900-Override"
            self.assertTrue(hdr in brief_txt, self._diag(brief_txt, hdr))
            self.assertTrue("\x60" not in brief_txt, self._diag(brief_txt, "\x60", False))
            b_prompt = wave["manifest"]["batches"][0]["prompt"]
            self.assertTrue(
                b_prompt.startswith("/neon med\nCustomChunk "),
                self._diag(b_prompt, "/neon med\nCustomChunk "),
            )
            self.assertTrue("[MED]" not in b_prompt, self._diag(b_prompt, "[MED]", False))
            self.assertTrue("\x60" not in b_prompt, self._diag(b_prompt, "\x60", False))

    def test_resolveTranscribedChunk_guards(self) -> None:
        """Reject invalid or unmerged chunk md files and pin venv in Makefile."""
        builder_cls = chunk.ChunkWaveManifestBuilder
        item_dir = self._cls_root / "guards"
        item_dir.mkdir(parents=True, exist_ok=True)
        meta = {
            "part_index": 1,
            "total_parts": 2,
            "md_filename": "part01_of_02_00h00m00s_to_00h30m00s.md",
        }
        md_p = item_dir / meta["md_filename"]
        md_p.write_text("   \n", encoding="utf-8")
        self.assertIsNone(builder_cls.resolveTranscribedChunk(item_dir, meta))

        md_p.write_text("COMPACTED\n[KV-ACK: COMPACTED]\n", encoding="utf-8")
        self.assertIsNone(builder_cls.resolve_transcribed_chunk(item_dir, meta))

        md_p.write_text("[" + "00:04] Wade Holst: Valid speech.\n", encoding="utf-8")
        self.assertEqual(builder_cls.resolveTranscribedChunk(item_dir, meta), md_p)

        cont_p = item_dir / "part01_of_02_00h00m00s_to_00h30m00s_cont01.md"
        cont_p.write_text("[" + "15:00] Wade Holst: Unmerged.\n", encoding="utf-8")
        self.assertIsNone(builder_cls.resolveTranscribedChunk(item_dir, meta))
        cont_p.unlink()

        mk_txt = self._makefile_text
        venv_tok = "$(wildcard $(VIRTUAL_ENV)/bin/python3)"
        sys_tok = "/usr/bin/python3"
        self.assertTrue(venv_tok in mk_txt, self._diag(mk_txt, venv_tok))
        self.assertLess(mk_txt.index(venv_tok), mk_txt.rindex(sys_tok))

    def test_buildChunkBatchPrompt_slash(self) -> None:
        """Stamp clean /neon med on default batch prompts and honor overrides."""
        builder_cls = chunk.ChunkWaveManifestBuilder
        meta = {
            "part_index": 1,
            "total_parts": 1,
            "start_sec": 0.0,
            "end_sec": 600.0,
            "filename": "part01_of_01_00h00m00s_to_00h10m00s.m4a",
        }
        rel = "hcip/data/audio/meetings/m1/part01_of_01_00h00m00s_to_00h10m00s.md"
        p_def = builder_cls.buildChunkBatchPrompt(meta, rel)
        self.assertTrue(p_def.startswith("/neon med\nTranscribe "), p_def[:120])
        self.assertTrue("[MED]" not in p_def, p_def[:120])
        p_ov = builder_cls.buildChunkBatchPrompt(meta, rel, model="4 Carbon")
        self.assertTrue(p_ov.startswith("/carbon med\nTranscribe "), p_ov[:120])
        self.assertTrue("[MED]" not in p_ov, p_ov[:120])

    def test_ensureItemChunks_probe(self) -> None:
        """Backfill missing duration_sec into progress.json unless dry_run."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._makeWorkspace(root)
            item_dir = root / "hcip/data/audio/meetings/20261220-1000-Probe"
            item_dir.mkdir(parents=True, exist_ok=True)
            (item_dir / "original.m4a").write_bytes(b"master")
            fname = "part01_of_01_00h00m00s_to_00h30m00s.m4a"
            (item_dir / fname).write_bytes(b"chunk-bytes")
            prog_p = item_dir / "progress.json"
            prog_p.write_text(
                json.dumps({
                    "phase": "completed",
                    "chunks": [{
                        "part_index": 1, "total_parts": 1, "filename": fname,
                        "md_filename": fname.replace(".m4a", ".md"),
                        "start_sec": 0.0, "end_sec": 1800.0,
                    }],
                }),
                encoding="utf-8",
            )
            builder = chunk.ChunkWaveManifestBuilder(
                paths=paths, engine=self._makeOfflineEngine("1742.5")
            )
            dry_res = builder.ensureItemChunks(item_dir, dry_run=True)
            self.assertEqual(dry_res["chunks"][0]["duration_sec"], 1742.5)
            self.assertFalse("duration_sec" in json.loads(prog_p.read_text("utf-8"))["chunks"][0])

            live_res = builder.ensureItemChunks(item_dir, dry_run=False)
            self.assertEqual(live_res["chunks"][0]["duration_sec"], 1742.5)
            saved = json.loads(prog_p.read_text(encoding="utf-8"))
            self.assertEqual(saved["chunks"][0]["duration_sec"], 1742.5)
            self.assertEqual(saved["chunks"][0]["duration_source"], "ffprobe")


if __name__ == "__main__":
    unittest.main()
