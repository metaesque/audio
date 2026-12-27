#!/usr/bin/env python3
"""Unit tests for mxy.audio.corpus.MeetingPipelineChainer."""

import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
from typing import Any, Dict, List, Mapping
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
AUDIOX_ROOT = Path(__file__).resolve().parents[5]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    AUDIOX_ROOT / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import chunk, core, corpus  # AudioxWorkspacePaths, ChunkTranscriptPostHook, CorpusLayerPostHook, MeetingPipelineChainer  # noqa: E402


class TestMeetingPipelineChainer(unittest.TestCase):
    """Verify multi-wave planning, preflight repair, partitioning, and rotation."""

    _CLI_CACHE: Any = None

    @classmethod
    def setUpClass(cls) -> None:
        """Create shared temp root and pre-load run_meetings_pipeline CLI once."""
        cls._tmp = tempfile.TemporaryDirectory()
        cls._cls_root = Path(cls._tmp.name).resolve()
        cls._loadPipelineCli()

    @classmethod
    def tearDownClass(cls) -> None:
        """Remove shared temporary root after all tests complete."""
        cls._tmp.cleanup()

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    @classmethod
    def _loadPipelineCli(cls) -> Any:
        """Load and cache audio/bin/run_meetings_pipeline.py via importlib."""
        if cls._CLI_CACHE is None:
            cli_path = AUDIOX_ROOT / "bin" / "run_meetings_pipeline.py"
            spec = importlib.util.spec_from_file_location("run_meetings_pipeline", cli_path)
            assert spec is not None and spec.loader is not None
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            cls._CLI_CACHE = mod
        return cls._CLI_CACHE

    @staticmethod
    def _seedWorkspace(
        root: Path, llm_bytes: int = 4000, bom_bytes: int = 1000
    ) -> core.AudioxWorkspacePaths:
        """Scaffold lightweight synthetic workspace with llm.md and bom.json."""
        prof_p = root / "config" / "prompts" / "profiles" / "gemini_web.md"
        prof_p.parent.mkdir(parents=True, exist_ok=True)
        prof_p.write_text("# Gemini Web Profile\n", encoding="utf-8")

        hcip_data = root / "hcip" / "data"
        (hcip_data / "spec" / "compiled").mkdir(parents=True, exist_ok=True)
        (hcip_data / "finance").mkdir(parents=True, exist_ok=True)
        (hcip_data / "spec" / "compiled" / "llm.md").write_text(
            "# HCIP v12 LLM Spec\n" + ("Spec line.\n" * (llm_bytes // 11)),
            encoding="utf-8",
        )
        (hcip_data / "finance" / "bom.json").write_text(
            '{"ver":12,"pad":"' + ("x" * max(10, bom_bytes - 25)) + '"}\n', encoding="utf-8"
        )
        ax_dir = hcip_data / "audio"
        (ax_dir / "meetings").mkdir(parents=True, exist_ok=True)
        (ax_dir / "hcip_primer.md").write_text(
            "# HCIP Primer\n- Founders: Wade Holst, Todd Holst\n", encoding="utf-8"
        )
        (ax_dir / "audiox_project.json").write_text(
            json.dumps( { "schemaVersion": 3, "projectId": "hcip", "defaultTargetVersion": 12,
            "primerAttachment": "audio/hcip_primer.md", } ), encoding="utf-8"
        )
        return core.AudioxWorkspacePaths(projects_root=root, domain_project="hcip")

    @staticmethod
    def _seedRawMeeting(root: Path, slug: str, mins: int = 10) -> Path:
        """Create a raw meeting folder with original.m4a and one chunk."""
        m_dir = root / "hcip" / "data" / "audio" / "meetings" / slug
        m_dir.mkdir(parents=True, exist_ok=True)
        (m_dir / "original.m4a").write_bytes(b"master")
        chunk_name = f"part01_of_01_00h00m00s_to_00h{mins:02d}m00s.m4a"
        (m_dir / chunk_name).write_bytes(b"c1")
        return m_dir

    def test_inspectMeetingItems_stages(self) -> None:
        """Classify raw audio, unsynthesized transcripts, and v12-ready items."""
        self.assertTrue("MeetingPipelineChainer" in corpus.__all__)
        root = self._cls_root / "stages"
        paths = self._seedWorkspace(root)
        mt = root / "hcip" / "data" / "audio" / "meetings"
        m_raw, m_tr = mt / "20261201-1000-Raw", mt / "20261202-1000-TrOnly"
        m_la, m_ok = mt / "20261203-1000-LaDone", mt / "20261204-1000-Done"
        for d in (m_raw, m_tr, m_la, m_ok):
            d.mkdir(parents=True, exist_ok=True)
        turn_txt = "[" + "00:05] Wade Holst: Hello.\n"
        an_txt = "# Forensic Analysis\n\n- layer_a_epoch: 1\n\n" + ("Body. " * 30)
        (m_raw / "original.m4a").write_bytes(b"m4a")
        for d in (m_tr, m_la, m_ok):
            (d / "transcript.md").write_text(turn_txt, encoding="utf-8")
        (m_la / "analysis.md").write_text(an_txt, encoding="utf-8")
        (m_ok / "analysis.md").write_text(an_txt, encoding="utf-8")
        (m_ok / "summary.md").write_text("# Brief\n\nClean brief.\n", encoding="utf-8")
        (m_ok / "details.md").write_text(
            "# Details\n\n- project_version: 12\n- layer_b_epoch: 1\n\n"
            + ("Dossier body. " * 20),
            encoding="utf-8",
        )
        scan = corpus.MeetingPipelineChainer(paths=paths).inspectMeetingItems()
        self.assertEqual(len(scan["pending_transcribe_dirs"]), 1)
        self.assertEqual(len(scan["pending_layer_a_dirs"]), 2)
        self.assertEqual(len(scan["pending_layer_b_dirs"]), 3)

    def test_buildPipelinePlan_gate(self) -> None:
        """Block when only unknown-speaker meetings exist unless overridden."""
        root = self._cls_root / "gate"
        paths = self._seedWorkspace(root)
        m1 = root / "hcip/data/audio/meetings/20261205-1100-Unk"
        m1.mkdir(parents=True, exist_ok=True)
        (m1 / "transcript.md").write_text(
            "[" + "00:10] Wade Holst: Checking numbers.\n"
            "[" + "00:25] Unknown Speaker #1: Confirming feeder.\n",
            encoding="utf-8",
        )
        chainer = corpus.MeetingPipelineChainer(paths=paths)
        blocked = chainer.buildPipelinePlan(allow_unknown_speakers=False)
        self.assertTrue(blocked["blocked"])
        self.assertEqual(blocked["wave_count"], 0)
        allowed = chainer.build_pipeline_plan(allow_unknown_speakers=True)
        self.assertFalse(allowed["blocked"])
        self.assertEqual(allowed["wave_count"], 2)

    def test_buildPipelinePlan_partition(self) -> None:
        """Partition clean meetings forward and respect strict_all_speakers."""
        root = self._cls_root / "partition"
        paths = self._seedWorkspace(root)
        mt = root / "hcip" / "data" / "audio" / "meetings"
        clean_d = mt / "20261205-1000-CleanMeet"
        dirty_d = mt / "20261205-1100-DirtyMeet"
        clean_d.mkdir(parents=True, exist_ok=True)
        dirty_d.mkdir(parents=True, exist_ok=True)
        (clean_d / "transcript.md").write_text(
            "[" + "00:10] Wade Holst: Clean discussion.\n", encoding="utf-8"
        )
        (dirty_d / "transcript.md").write_text(
            "[" + "00:10] Unknown Speaker #1: Needs sanitize.\n", encoding="utf-8"
        )
        chainer = corpus.MeetingPipelineChainer(paths=paths)
        part = chainer.buildPipelinePlan()
        self.assertTrue(part["ok"] and not part["blocked"])
        self.assertEqual(part["scan"]["pending_layer_a"], 1)
        self.assertEqual(part["scan"]["pending_layer_b"], 1)
        self.assertEqual(part["scan"]["deferred_sanitize"], 1)
        self.assertEqual([d["item_name"] for d in part["deferred_sanitize"]], [dirty_d.name])
        for w in part["waves"]:
            self.assertEqual(w["item_names"], [clean_d.name])
        strict = chainer.buildPipelinePlan(strict_all_speakers=True)
        self.assertTrue(strict["blocked"])
        self.assertEqual(strict["wave_count"], 0)

    def test_buildPipelinePlan_repair(self) -> None:
        """Auto-repair drifted chunk timestamps in preflight unless opted out."""
        root = self._cls_root / "repair"
        paths = self._seedWorkspace(root)
        m_dir = root / "hcip/data/audio/meetings/20261217-0900-SiteWalk"
        m_dir.mkdir(parents=True, exist_ok=True)
        (m_dir / "part01_of_02_00h00m00s_to_00h30m00s.md").write_text(
            "[" + "00:00] Wade Holst: Pad one.\n" "[" + "29:50] Todd Holst: Switching.\n",
            encoding="utf-8",
        )
        (m_dir / "part02_of_02_00h30m00s_to_01h00m00s.md").write_text(
            "[" + "00:00] Wade Holst: Pad two.\n" "[" + "32:28] Todd Holst: Drifted end.\n",
            encoding="utf-8",
        )
        (m_dir / "transcript.md").write_text(
            "[" + "00:00] Wade Holst: Stale.\n", encoding="utf-8"
        )
        chainer = corpus.MeetingPipelineChainer(paths=paths)
        skip = chainer.buildPipelinePlan(repair_timestamps=False, dry_run=True)
        self.assertTrue(skip["timestamp_repair"]["skipped"])
        live = chainer.buildPipelinePlan(repair_timestamps=True, dry_run=False)
        self.assertFalse(live["timestamp_repair"]["skipped"])
        self.assertEqual(live["timestamp_repair"]["parts_rescaled_count"], 1)
        tr_txt = (m_dir / "transcript.md").read_text(encoding="utf-8")
        self.assertTrue(
            ("[" + "01:00:00] Todd Holst: Drifted end.") in tr_txt,
            self._diag(tr_txt, "01:00:00"),
        )

    def test_buildPipelinePlan_layers(self) -> None:
        """Isolate Layer-A from v12 specs and cap all waves < 600KB & <= 6b."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._seedWorkspace(root, llm_bytes=500_000, bom_bytes=60_000)
            mt = root / "hcip" / "data" / "audio" / "meetings"
            for idx in range(1, 8):
                mdir = mt / f"2026120{idx}-0900-Meet{idx}"
                mdir.mkdir(parents=True, exist_ok=True)
                (mdir / "transcript.md").write_text(
                    ("[" + "00:10] Wade Holst: Technical discussion.\n") * 80, encoding="utf-8"
                )
            big_an_dir = mt / "20261201-0900-Meet1"
            (big_an_dir / "analysis.md").write_text(
                "# Forensic Analysis\n\n- layer_a_epoch: 1\n\n"
                + ("Detailed forensic paragraph across microgrid buses.\n" * 900)
                + "\n[RECORDS_JSONL]\n"
                + '{"kind":"ACTION","topic":"chp_and_fuel","summary":"Keep record"}\n'
                + "[/RECORDS_JSONL]\n", encoding="utf-8"
            )

            chainer = corpus.MeetingPipelineChainer(paths=paths)
            plan = chainer.buildPipelinePlan()
            self.assertTrue(plan["ok"])
            la_waves = [w for w in plan["waves"] if w["phase"] == "layer_a"]
            lb_waves = [w for w in plan["waves"] if w["phase"] == "layer_b"]
            self.assertGreaterEqual(len(la_waves), 1)
            self.assertEqual(len(lb_waves), 7)

            for w in la_waves:
                ctx = w["manifest"]["context_files"]
                self.assertFalse("hcip/data/spec/compiled/llm.md" in ctx)
                self.assertFalse("hcip/data/finance/bom.json" in ctx)
                self.assertLessEqual(w["batch_count"], 6)
                self.assertLess(w["induced_context_bytes"], 600_000)

            for w in lb_waves:
                ctx = w["manifest"]["context_files"]
                self.assertTrue("hcip/data/spec/compiled/llm.md" in ctx)
                self.assertTrue("hcip/data/finance/bom.json" in ctx)
                self.assertLessEqual(w["batch_count"], 6)
                self.assertLess(w["induced_context_bytes"], 600_000)

            w1_pack = (root / lb_waves[0]["wave_pack_rel"]).read_text(encoding="utf-8")
            self.assertTrue("Keep record" in w1_pack, self._diag(w1_pack, "Keep record"))

    def test_flow_autoRotate(self) -> None:
        """Auto-rotate fresh chats across transcribe -> Layer A -> Layer B."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._seedWorkspace(root, llm_bytes=8000, bom_bytes=2000)
            m_dir = self._seedRawMeeting(root, "20261210-1200-Joey", mins=15)
            (m_dir / "context.md").write_text(
                "# Context\n- **Verified Speakers:** Wade Holst, Mark Speaker\n", encoding="utf-8"
            )
            posted: List[Dict[str, Any]] = []
            indexed: List[str] = []

            def fake_post(
                url: str, body: Mapping[str, Any], _hdrs: Mapping[str, str]
            ) -> Dict[str, Any]:
                posted.append({"url": url, "body": dict(body)})
                return {"ok": True, "item": {"seq": len(posted)}}

            def fake_idx(proj_root: Path, proj_name: str) -> Dict[str, Any]:
                indexed.append(proj_name)
                ns_p = proj_root / "hcip" / "data" / "corpus" / "NEXT_STEPS.md"
                ns_p.parent.mkdir(parents=True, exist_ok=True)
                ns_p.write_text("# NEXT STEPS\n", encoding="utf-8")
                return {"executed": True, "ok": True}

            chainer = corpus.MeetingPipelineChainer(paths=paths)
            started = chainer.startPipeline(http_post_fn=fake_post, index_runner=fake_idx)
            self.assertTrue(started["ok"])
            self.assertEqual(started["wave_count"], 3)
            self.assertEqual(posted[0]["body"]["target"], "new")
            self.assertEqual(posted[0]["body"]["mode"], "send")

            w1, w2, w3 = started["waves"]
            for rel in w1["expected_files"]:
                (root / rel).write_text(
                    "[" + "00:10] Wade Holst: Discussed 800 VDC bus.\n", encoding="utf-8"
                )
            (m_dir / "transcript.md").write_text(
                "[" + "00:10] Wade Holst: Discussed 800 VDC bus.\n", encoding="utf-8"
            )
            adv1 = corpus.MeetingPipelineChainer.notifyHookCompleted(
                root, "transcribe_chunk", {"verified_files": w1["expected_files"]},
                http_post_fn=fake_post, index_runner=fake_idx,
            )
            self.assertTrue(adv1["chained"] and adv1["next_wave"] == 2)

            (m_dir / "analysis.md").write_text(
                "# Forensic Analysis\n\n- layer_a_epoch: 1\n\n"
                "Fresh Layer-A microgrid findings.\n\n[RECORDS_JSONL]\n"
                '{"kind":"ACTION","topic":"chp_and_fuel","summary":"Size CHP"}\n'
                "[/RECORDS_JSONL]\n", encoding="utf-8"
            )
            adv2 = corpus.MeetingPipelineChainer.notifyHookCompleted(
                root, "corpus_layer_a", {"verified_files": w2["expected_files"]},
                http_post_fn=fake_post, index_runner=fake_idx,
            )
            self.assertTrue(adv2["chained"] and adv2["next_wave"] == 3)
            lb_pack = (root / w3["wave_pack_rel"]).read_text(encoding="utf-8")
            self.assertTrue(
                "Fresh Layer-A microgrid findings." in lb_pack,
                self._diag(lb_pack, "Fresh Layer-A microgrid findings."),
            )

            (m_dir / "summary.md").write_text(
                "# Executive Brief\n\nConcise zero-JSONL summary.\n", encoding="utf-8"
            )
            (m_dir / "details.md").write_text(
                "# Details\n\n- project_version: 12\n- layer_b_epoch: 1\n\n"
                "Reconciled against v12.\n", encoding="utf-8"
            )
            adv3 = corpus.MeetingPipelineChainer.notifyHookCompleted(
                root, "corpus_layer_b", {"verified_files": w3["expected_files"]},
                http_post_fn=fake_post, index_runner=fake_idx,
            )
            self.assertEqual(adv3["action"], "pipeline_completed")
            self.assertEqual(indexed, ["hcip"])
            self.assertTrue((m_dir / "conversation.md").is_file())
            self.assertTrue((m_dir / "conversation.html").is_file())
            self.assertEqual(chainer.getPipelineStatus()["active_chain"]["status"], "COMPLETED")

    def test_advancePipeline_unknowns(self) -> None:
        """Halt auto-enqueue into Layer A if newly stitched transcript has unknowns."""
        root = self._cls_root / "adv_unk"
        paths = self._seedWorkspace(root)
        m_dir = self._seedRawMeeting(root, "20261211-1400-NewRaw")
        posted: List[Dict[str, Any]] = []
        chainer = corpus.MeetingPipelineChainer(paths=paths)
        started = chainer.startPipeline(
            allow_unknown_speakers=False,
            http_post_fn=lambda u, b, h: (posted.append(dict(b)) or {"ok": True}),
        )
        w1 = started["waves"][0]
        for rel in w1["expected_files"]:
            (root / rel).write_text(
                "[" + "00:10] Unknown Speaker #1: Unattributed turn.\n",
                encoding="utf-8",
            )
        (m_dir / "transcript.md").write_text(
            "[" + "00:10] Unknown Speaker #1: Unattributed turn.\n",
            encoding="utf-8",
        )
        adv = chainer.advancePipeline(hook_slug="transcribe_chunk")
        self.assertFalse(adv["chained"])
        self.assertEqual(adv["action"], "blocked_speakers")
        self.assertEqual(len(posted), 1)

    def test_flow_hooksDriveAutoRotation(self) -> None:
        """Drive chunk -> Layer A -> Layer B waves solely via post-batch hooks."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self._seedWorkspace(root, llm_bytes=6000, bom_bytes=1500)
            m_dir = self._seedRawMeeting(root, "20261212-1000-HookFlow")
            posted: List[Dict[str, Any]] = []
            indexed: List[str] = []

            def fake_post(
                url: str, body: Mapping[str, Any], _hdrs: Mapping[str, str]
            ) -> Dict[str, Any]:
                posted.append({"url": url, "body": dict(body)})
                return {"ok": True}

            def fake_idx(_r: Path, proj_name: str) -> Dict[str, Any]:
                indexed.append(proj_name)
                return {"executed": True, "ok": True}

            cli = self._loadPipelineCli()
            rc = cli.runCli(
                ["--projects-root", str(root)], http_post_fn=fake_post, index_runner=fake_idx,
                out_stream=io.StringIO()
            )
            self.assertEqual(rc, 0)
            self.assertEqual(len(posted), 1)

            base_rel = f"hcip/data/audio/meetings/{m_dir.name}"
            p1_rel = f"{base_rel}/part01_of_01_00h00m00s_to_00h10m00s.md"
            (root / p1_rel).write_text("[" + "00:10] Wade Holst: Opening.\n", encoding="utf-8")
            r_trunc = chunk.ChunkTranscriptPostHook.runHook(
                root, {"verified_files": [p1_rel], "http_post_fn": fake_post}
            )
            self.assertIsNotNone(r_trunc["sprint_update"])
            self.assertIsNone(r_trunc["pipeline_chain"])

            cont_rel = r_trunc["sprint_update"]["batches"][0]["expected_files"][0]
            (root / cont_rel).write_text(
                "[" + "09:40] Todd Holst: Closing chunk.\n", encoding="utf-8"
            )
            r_done = chunk.ChunkTranscriptPostHook.runHook(
                root, {"verified_files": [cont_rel], "http_post_fn": fake_post}
            )
            self.assertIsNone(r_done["sprint_update"])
            self.assertTrue(r_done["pipeline_chain"]["chained"])
            self.assertEqual(len(posted), 2)

            an_rel = f"{base_rel}/analysis.md"
            (root / an_rel).write_text(
                "# Forensic Analysis\n\n" + ("Timeless microgrid fact. " * 12), encoding="utf-8"
            )
            r_la = corpus.CorpusLayerPostHook.runLayerAHook(
                root, {"verified_files": [an_rel], "http_post_fn": fake_post}
            )
            self.assertTrue(r_la["pipeline_chain"]["chained"])
            self.assertEqual(len(posted), 3)

            sm_rel, dt_rel = f"{base_rel}/summary.md", f"{base_rel}/details.md"
            (root / sm_rel).write_text(
                "# Executive Brief\n\nClean zero-JSONL summary.\n", encoding="utf-8"
            )
            (root / dt_rel).write_text(
                "# Details\n\n" + ("Grounded v12 delta. " * 12), encoding="utf-8"
            )
            r_lb = corpus.CorpusLayerPostHook.runLayerBHook(
                root, { "verified_files": [sm_rel, dt_rel], "http_post_fn": fake_post,
                "index_runner": fake_idx, }
            )
            self.assertEqual(r_lb["pipeline_chain"]["action"], "pipeline_completed")
            self.assertEqual(indexed, ["hcip"])
            self.assertTrue((m_dir / "conversation.html").is_file())

    def test_flow_cliStatus(self) -> None:
        """Verify CLI --status, exit code 2 speaker gate, and --stage-only."""
        cli = self._loadPipelineCli()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self._seedWorkspace(root)
            m_dir = root / "hcip/data/audio/meetings/20261213-0900-UnkCli"
            m_dir.mkdir(parents=True, exist_ok=True)
            (m_dir / "transcript.md").write_text(
                "[" + "00:15] Unknown Speaker #1: Unresolved turn.\n", encoding="utf-8"
            )
            st_buf, blk_buf, ok_buf = io.StringIO(), io.StringIO(), io.StringIO()
            self.assertEqual(cli.runCli(["--projects-root", str(root), "--status"], out_stream=st_buf), 0)
            self.assertTrue("[MEETINGS-CHAIN STATUS]" in st_buf.getvalue(), self._diag(st_buf.getvalue(), "[MEETINGS-CHAIN STATUS]"))
            self.assertEqual(cli.runCli(["--projects-root", str(root)], out_stream=blk_buf), 2)
            self.assertTrue("Deferred Sanitize Items" in blk_buf.getvalue(), self._diag(blk_buf.getvalue(), "Deferred Sanitize Items"))
            posted: List[Dict[str, Any]] = []
            rc_ok = cli.run_cli(
                ["--projects-root", str(root), "--allow-unknown-speakers", "--stage-only", "--json"],
                http_post_fn=lambda u, b, h: (posted.append(dict(b)) or {"ok": True}),
                out_stream=ok_buf,
            )
            self.assertEqual(rc_ok, 0)
            self.assertEqual(posted[0]["mode"], "stage")
            self.assertEqual(json.loads(ok_buf.getvalue())["wave_count"], 2)

    def test_flow_cliPreflight(self) -> None:
        """Verify CLI deferred TextTable, --strict-all-speakers, and opt-out."""
        cli = self._loadPipelineCli()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self._seedWorkspace(root)
            mt = root / "hcip" / "data" / "audio" / "meetings"
            clean_d, dirty_d = mt / "20261214-0800-CleanCli", mt / "20261214-0900-DirtyCli"
            clean_d.mkdir(parents=True, exist_ok=True)
            dirty_d.mkdir(parents=True, exist_ok=True)
            (clean_d / "transcript.md").write_text("[" + "00:10] Wade Holst: Clean meeting.\n", encoding="utf-8")
            (dirty_d / "transcript.md").write_text("[" + "00:15] Unknown Speaker #1: Dirty meeting.\n", encoding="utf-8")
            dry_buf, strict_buf = io.StringIO(), io.StringIO()
            rc = cli.runCli(["--projects-root", str(root), "--dry-run", "--no-repair-timestamps"], out_stream=dry_buf)
            self.assertEqual(rc, 0)
            out_txt = dry_buf.getvalue()
            self.assertTrue("Deferred Sanitize Items (1)" in out_txt, self._diag(out_txt, "Deferred Sanitize Items (1)"))
            self.assertTrue("LayerA=1 | LayerB=1" in out_txt, self._diag(out_txt, "LayerA=1 | LayerB=1"))
            self.assertEqual(cli.runCli(["--projects-root", str(root), "--strict-all-speakers"], out_stream=strict_buf), 2)

    def test_buildPipelinePlan_transcribe(self) -> None:
        """Unblock raw M4A transcription waves despite existing unknown turns."""
        root = self._cls_root / "transcribe"
        paths = self._seedWorkspace(root)
        ax = root / "hcip" / "data" / "audio"
        cfg_p = ax / "audiox_project.json"
        cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
        cfg["exclude_items"] = ["20261205-1440-Baby-Shower"]
        cfg_p.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        excl_d, unk_d = ax / "meetings" / "20261205-1440-Baby-Shower", ax / "meetings" / "20261122-1449-Family"
        excl_d.mkdir(parents=True, exist_ok=True)
        unk_d.mkdir(parents=True, exist_ok=True)
        (excl_d / "original.m4a").write_bytes(b"excluded")
        (unk_d / "transcript.md").write_text("[" + "00:15] Unknown Speaker #1: Unresolved turn.\n", encoding="utf-8")
        raw_d = self._seedRawMeeting(root, "20261208-1338-Dell-Symposium1", mins=15)
        chainer = corpus.MeetingPipelineChainer(paths=paths)
        tr_plan = chainer.buildPipelinePlan(allow_unknown_speakers=False, transcribe_only=True)
        self.assertTrue(tr_plan["ok"] and not tr_plan["blocked"])
        self.assertEqual(tr_plan["scan"]["excluded_count"], 1)
        self.assertEqual(tr_plan["waves"][0]["item_names"], [raw_d.name])
        full_plan = chainer.buildPipelinePlan(allow_unknown_speakers=False)
        self.assertTrue(full_plan["speaker_gate"]["deferred_until_synthesis"])

    def test_flow_cliTranscribe(self) -> None:
        """Render <=80-col status tables and auto-complete --transcribe-only."""
        cli = self._loadPipelineCli()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self._seedWorkspace(root)
            ax = root / "hcip" / "data" / "audio"
            cfg_p = ax / "audiox_project.json"
            cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
            cfg["exclude_items"] = ["20261205-1440-Baby-Shower"]
            cfg_p.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
            (ax / "meetings" / "20261205-1440-Baby-Shower").mkdir()
            unk_d = ax / "meetings" / "20261122-1449-Family"
            unk_d.mkdir()
            (unk_d / "transcript.md").write_text("[" + "00:10] Unknown Speaker #1: Family chatter.\n", encoding="utf-8")
            raw_d = self._seedRawMeeting(root, "20261208-1338-Dell-Symposium1")
            st_buf = io.StringIO()
            self.assertEqual(cli.runCli(["--projects-root", str(root), "--status"], out_stream=st_buf), 0)
            st_txt = st_buf.getvalue()
            self.assertTrue("\x60" not in st_txt)
            self.assertFalse("20261205-1440-Baby-Shower" in st_txt)
            for line in st_txt.splitlines():
                self.assertLessEqual(len(line), 80, line)
            for needle in (
                "(Excl=1)", "=== Raw Audio Pending Transcription (1) ===",
                "Next: make -C hcip meetings-transcribe", "=== Needs Speaker Sanitization (1) ===",
            ):
                self.assertTrue(needle in st_txt, self._diag(st_txt, needle))
            posted: List[Dict[str, Any]] = []
            tr_buf = io.StringIO()
            rc_tr = cli.runCli(
                ["--projects-root", str(root), "--transcribe-only"],
                http_post_fn=lambda u, b, h: (posted.append(dict(b)) or {"ok": True}),
                out_stream=tr_buf,
            )
            self.assertEqual(rc_tr, 0)
            self.assertEqual(len(posted), 1)
            self.assertTrue("Mode=TRANSCRIBE" in tr_buf.getvalue())
            p1_rel = f"hcip/data/audio/meetings/{raw_d.name}/part01_of_01_00h00m00s_to_00h10m00s.md"
            (root / p1_rel).write_text("[" + "09:50] Wade Holst: Completed Dell chunk.\n", encoding="utf-8")
            hook_res = chunk.ChunkTranscriptPostHook.runHook(root, {"verified_files": [p1_rel]})
            self.assertTrue((raw_d / "transcript.md").is_file())
            self.assertEqual(hook_res["pipeline_chain"]["action"], "pipeline_completed")
            self.assertEqual(len(posted), 1)

    def test_flow_cliGear(self) -> None:
        """Verify --gear HIGH on pipeline and export_corpus_queue transcription."""
        import contextlib
        cli = self._loadPipelineCli()
        q_spec = importlib.util.spec_from_file_location("export_corpus_queue", AUDIOX_ROOT / "bin" / "export_corpus_queue.py")
        assert q_spec is not None and q_spec.loader is not None
        q_cli = importlib.util.module_from_spec(q_spec)
        q_spec.loader.exec_module(q_cli)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self._seedWorkspace(root)
            self._seedRawMeeting(root, "20261219-1000-GearCli")
            out_buf = io.StringIO()
            rc = cli.runCli(["--projects-root", str(root), "--transcribe-only", "--gear", "high", "--plan-only", "--json"], out_stream=out_buf)
            self.assertEqual(rc, 0)
            parsed = json.loads(out_buf.getvalue())
            self.assertEqual(parsed["transcribe_gear"], "HIGH")
            w0 = parsed["waves"][0]
            self.assertEqual(w0["gear"], "HIGH")
            b0 = w0["manifest"]["batches"][0]
            self.assertEqual(b0["gear"], "HIGH")
            self.assertTrue(b0["prompt"].startswith("/neon high\nTranscribe "), b0["prompt"][:120])
            self.assertTrue("[HIGH]" not in b0["prompt"], b0["prompt"][:120])
            q_buf = io.StringIO()
            with contextlib.redirect_stdout(q_buf):
                q_rc = q_cli.runCli(["--projects-root", str(root), "--collections", "meetings", "--transcribe", "--gear", "HIGH", "--preflight", "--json"])
            self.assertEqual(q_rc, 0)
            q_res = json.loads(q_buf.getvalue())
            self.assertEqual(q_res["gear"], "HIGH")
            qb0 = q_res["waves"][0]["manifest"]["batches"][0]
            self.assertEqual(qb0["gear"], "HIGH")
            self.assertTrue(qb0["prompt"].startswith("/neon high\nTranscribe "), qb0["prompt"][:120])

    def test_flow_cliFrontier(self) -> None:
        """Prefer workspace venv python3 and preserve --tier frontier."""
        cli = self._loadPipelineCli()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self._seedWorkspace(root)
            venv_bin = root / ".venv" / "bin"
            venv_bin.mkdir(parents=True, exist_ok=True)
            fake_py = venv_bin / "python3"
            fake_py.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            fake_py.chmod(0o755)
            resolved_py = corpus.MeetingPipelineChainer.resolveWorkspacePython(
                root, env={}, sys_executable="/usr/bin/python3"
            )
            self.assertEqual(resolved_py, str(fake_py))

            m_dir = root / "hcip/data/audio/meetings/20261214-1000-Tier"
            m_dir.mkdir(parents=True, exist_ok=True)
            (m_dir / "transcript.md").write_text(
                "[" + "00:10] Wade Holst: Frontier synthesis test.\n",
                encoding="utf-8",
            )
            posted: List[Dict[str, Any]] = []
            out_buf = io.StringIO()
            rc = cli.runCli(
                ["--projects-root", str(root), "--tier", "frontier", "--json"],
                http_post_fn=lambda u, b, h: (
                    posted.append(dict(b)) or {"ok": True}
                ),
                out_stream=out_buf,
            )
            self.assertEqual(rc, 0)
            parsed = json.loads(out_buf.getvalue())
            self.assertEqual(parsed["synthesis_tier"], "frontier")
            self.assertEqual(parsed["synthesis_model"], "4 Carbon")
            self.assertEqual(parsed["waves"][0]["model"], "4 Carbon")
            self.assertEqual(parsed["waves"][1]["model"], "4 Carbon")

            an_rel = f"hcip/data/audio/meetings/{m_dir.name}/analysis.md"
            (root / an_rel).write_text(
                "# Forensic Analysis\n\n- layer_a_epoch: 1\n\n" + ("Fact. " * 25),
                encoding="utf-8",
            )
            adv = corpus.MeetingPipelineChainer.notifyHookCompleted(
                root,
                "corpus_layer_a",
                {"verified_files": [an_rel]},
                http_post_fn=lambda u, b, h: (
                    posted.append(dict(b)) or {"ok": True}
                ),
            )
            self.assertTrue(adv["chained"])
            lb_sprint = (
                root / parsed["waves"][1]["sprint_file_rel"]
            ).read_text(encoding="utf-8")
            self.assertTrue(
                '"model": "4 Carbon"' in lb_sprint,
                self._diag(lb_sprint, '"model": "4 Carbon"'),
            )

    def test_flow_cliEffort(self) -> None:
        """Omit model fields across transcribe and rotated Layer-A waves."""
        cli = self._loadPipelineCli()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self._seedWorkspace(root)
            m_dir = self._seedRawMeeting(root, "20261215-1100-Effort")
            (m_dir / "context.md").write_text("# Context\n- **Verified Speakers:** Wade Holst\n", encoding="utf-8")
            posted: List[Dict[str, Any]] = []
            post_fn = lambda u, b, h: (posted.append(dict(b)) or {"ok": True})
            out_buf = io.StringIO()
            rc = cli.runCli(["--projects-root", str(root), "--model", "effort-only"], http_post_fn=post_fn, out_stream=out_buf)
            self.assertEqual(rc, 0)
            self.assertTrue("effort-only" in out_buf.getvalue())
            self.assertFalse("model" in posted[0])
            self.assertEqual(posted[0]["gear"], "MED")
            self.assertTrue(posted[0]["pack_name"].startswith("ax_ctx_"))
            p1_rel = f"hcip/data/audio/meetings/{m_dir.name}/part01_of_01_00h00m00s_to_00h10m00s.md"
            (root / p1_rel).write_text("[" + "09:50] Wade Holst: Done.\n", encoding="utf-8")
            chunk.ChunkTranscriptPostHook.runHook(root, {"verified_files": [p1_rel], "http_post_fn": post_fn})
            self.assertEqual(len(posted), 2)
            self.assertFalse("model" in posted[1])
            self.assertEqual(posted[1]["gear"], "HIGH")

    def test_startPipeline_recovery(self) -> None:
        """Auto-recover stale Chain=RUNNING lock on start and advance cleanly."""
        root = self._cls_root / "recovery"
        paths = self._seedWorkspace(root)
        self._seedRawMeeting(root, "20261217-0800-Stale")
        chainer = corpus.MeetingPipelineChainer(
            paths=paths,
            ledger_lookup=lambda _r, _s: {"found": True, "status": "PAUSED"},
        )
        q_path = chainer.queueStatePath("hcip")
        q_path.parent.mkdir(parents=True, exist_ok=True)
        q_path.write_text(
            json.dumps({
                "status": "RUNNING", "active_wave_index": 1, "wave_count": 1,
                "waves": [{"wave_index": 1, "sprint_id": "ax-mt-tr-w01", "status": "ENQUEUED", "expected_files": ["missing.md"]}],
            }),
            encoding="utf-8",
        )
        posted: List[Dict[str, Any]] = []
        res = chainer.startPipeline(
            transcribe_only=True,
            http_post_fn=lambda u, b, h: (posted.append(dict(b)) or {"ok": True}),
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["lock_recovery"]["reason"], "ledger_paused")
        self.assertEqual(len(posted), 1)

    def test_startPipeline_unsent(self) -> None:
        """Auto-recover unsent RUNNING wave and stamp staged_at plus composer_seq."""
        root = self._cls_root / "unsent_start"
        paths = self._seedWorkspace(root)
        self._seedRawMeeting(root, "20261218-0900-Unsent")
        chainer = corpus.MeetingPipelineChainer(
            paths=paths,
            clock_fn=lambda: 1700001234.0,
            ledger_lookup=lambda _r, _s: {"found": True, "status": "RUNNING"},
            queue_lookup=lambda _r, _w: {"found": True, "status": "PENDING", "advanced": False},
        )
        q_path = chainer.queueStatePath("hcip")
        q_path.parent.mkdir(parents=True, exist_ok=True)
        q_path.write_text(
            json.dumps({
                "status": "RUNNING", "active_wave_index": 1, "wave_count": 1,
                "waves": [{"wave_index": 1, "sprint_id": "ax-mt-tr-w01", "status": "ENQUEUED", "expected_files": ["missing.md"], "staged_at": 1700001200}],
            }),
            encoding="utf-8",
        )
        posted: List[Dict[str, Any]] = []
        res = chainer.startPipeline(
            transcribe_only=True,
            http_post_fn=lambda u, b, h: (posted.append(dict(b)) or {"ok": True, "item": {"seq": 42, "id": "cq-42"}}),
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["lock_recovery"]["reason"], "unsent_composer_queue")
        self.assertEqual(len(posted), 1)
        persisted = json.loads(q_path.read_text(encoding="utf-8"))
        self.assertEqual(persisted["waves"][0]["staged_at"], 1700001234)
        self.assertEqual(persisted["waves"][0]["composer_seq"], 42)
        self.assertEqual(persisted["waves"][0]["composer_item_id"], "cq-42")

    def test_getPipelineStatus_readOnly(self) -> None:
        """Keep --status strictly read-only when active queue is unsent on disk."""
        cli = self._loadPipelineCli()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._seedWorkspace(root)
            chainer = corpus.MeetingPipelineChainer(paths=paths)
            q_path = chainer.queueStatePath("hcip")
            q_path.parent.mkdir(parents=True, exist_ok=True)
            q_path.write_text(
                json.dumps({
                    "status": "RUNNING", "active_wave_index": 1, "wave_count": 1,
                    "waves": [{"wave_index": 1, "sprint_id": "ax-mt-tr-w01", "status": "ENQUEUED", "expected_files": ["missing.md"], "staged_at": 1000, "composer_seq": 9}],
                }),
                encoding="utf-8",
            )
            cq = root / "tasks" / "data" / "composer_queue.json"
            cq.parent.mkdir(parents=True, exist_ok=True)
            cq.write_text(json.dumps({"items": [{"seq": 9, "status": "PENDING", "sprint_id": "ax-mt-tr-w01"}]}), encoding="utf-8")
            st_buf = io.StringIO()
            self.assertEqual(cli.runCli(["--projects-root", str(root), "--status", "--json"], out_stream=st_buf), 0)
            chain = json.loads(st_buf.getvalue())["active_chain"]
            self.assertTrue(chain["stale_lock"])
            self.assertTrue(chain["read_only"])
            self.assertFalse(chain["persisted"])
            self.assertEqual(chain["recovery_reason"], "unsent_composer_queue")
            self.assertEqual(json.loads(q_path.read_text("utf-8"))["status"], "RUNNING")


if __name__ == "__main__":
    unittest.main()
