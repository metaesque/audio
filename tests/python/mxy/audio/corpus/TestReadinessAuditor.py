#!/usr/bin/env python3
"""Unit tests for ReadinessAuditor and meetings-scoped export_corpus_queue CLI."""

import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
AUDIOX_ROOT = Path(__file__).resolve().parents[5]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    PROJECTS_ROOT / "qs" / "lib" / "python",
    AUDIOX_ROOT / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core, corpus  # AudioxWorkspacePaths, ReadinessAuditor  # noqa: E402


_EXPORT_CLI_CACHE: object | None = None
_PROMPT_FILES_CACHE: list[tuple[Path, str]] | None = None


def _loadExportCli() -> object:
    """Load and cache audio/bin/export_corpus_queue.py via importlib."""
    global _EXPORT_CLI_CACHE
    if _EXPORT_CLI_CACHE is None:
        cli_path = AUDIOX_ROOT / "bin" / "export_corpus_queue.py"
        spec = importlib.util.spec_from_file_location(
            "export_corpus_queue", cli_path
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _EXPORT_CLI_CACHE = mod
    return _EXPORT_CLI_CACHE


class TestReadinessAuditor(unittest.TestCase):
    """Verify 5-stage item readiness, chunk counts, and CLI meetings scoping."""

    @classmethod
    def setUpClass(cls) -> None:
        """Pre-load export CLI and cache prompt template contents once."""
        _loadExportCli()
        cached: list[tuple[Path, str]] = []
        src_prompts = PROJECTS_ROOT / "config" / "prompts"
        if src_prompts.is_dir():
            for md_p in src_prompts.rglob("*.md"):
                if md_p.is_file():
                    cached.append(
                        (
                            md_p.relative_to(src_prompts),
                            md_p.read_text(encoding="utf-8"),
                        )
                    )
        cls._cached_prompts = cached

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    @classmethod
    def _seedScopedWorkspace(cls, root: Path) -> Path:
        """Scaffold synthetic hcip meetings, real prompt files, and specs."""
        (root / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
        dst_prompts = root / "config" / "prompts"
        (dst_prompts / "profiles").mkdir(parents=True, exist_ok=True)
        (dst_prompts / "profiles" / "gemini_web.md").write_text(
            "# Web\n", encoding="utf-8"
        )
        for rel, content in cls._cached_prompts:
            target = dst_prompts / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

        hcip_data = root / "hcip" / "data"
        comp = hcip_data / "spec" / "compiled"
        comp.mkdir(parents=True, exist_ok=True)
        (hcip_data / "project.json").write_text(
            json.dumps(
                {"project_id": "hcip", "version": "12.0", "major_version": 12}
            ),
            encoding="utf-8",
        )
        (comp / "llm.md").write_text("# HCIP v12 LLM Digest\n", encoding="utf-8")
        (comp / "master.md").write_text("# HCIP v12 Master\n", encoding="utf-8")

        ax = hcip_data / "audio"
        m_raw = ax / "meetings" / "20261208-1338-RawChunked"
        m_tr = ax / "meetings" / "20261128-1926-PendingSynth"
        m_syn = ax / "meetings" / "20261212-1326-Synthesized"
        y_pod = ax / "moonshots" / "20261110-0900-MoonshotsPod"
        for d in (m_raw, m_tr, m_syn, y_pod):
            d.mkdir(parents=True, exist_ok=True)
        (ax / "hcip_primer.md").write_text("# HCIP Primer\n", encoding="utf-8")

        (m_raw / "original.m4a").write_bytes(b"raw-m4a")
        (m_raw / "part01_of_01_00h00m00s_to_00h20m00s.m4a").write_bytes(b"c1")
        t_meet = "\n".join(
            [
                "# Verbatim Master Transcript",
                "",
                "[" + "00:10] **Wade Holst:** Review 800 VDC microgrid and Venlo heat loop scope.",
                "[" + "01:25] **Todd Holst:** Confirm irrigation pivot clearance and winter pond storage.",
                "[" + "02:40] **Wade Holst:** Align Day-1 MVP CHP derating at 780m MASL before January.",
                "[" + "04:15] **Todd Holst:** Sounds good, let us lock the civil pad coordinates.",
                "",
            ]
        )
        (m_tr / "transcript.md").write_text(t_meet, encoding="utf-8")
        (m_syn / "transcript.md").write_text(t_meet, encoding="utf-8")
        rec_line = json.dumps(
            {
                "kind": "FACT",
                "topic": "solar_and_bess",
                "status": "LOCKED_DECISION",
                "fact": "800 VDC bus cuts conversion stages across the microgrid.",
            }
        )
        (m_syn / "analysis.md").write_text(
            "# Forensic Digest\n- **layer_a_epoch:** 1\n\n"
            "Forensic meeting digest body covering 800 VDC busbars.\n\n"
            f"[RECORDS_JSONL]\n{rec_line}\n[/RECORDS_JSONL]\n",
            encoding="utf-8",
        )
        (m_syn / "summary.md").write_text(
            "# Executive Human Brief\n- **project_version:** 12\n\n"
            "Concise five-minute executive summary of locked microgrid and civil pad scope.\n",
            encoding="utf-8",
        )
        (m_syn / "details.md").write_text(
            "# HCIP v12 Contextual Intelligence Dossier\n- **project_version:** 12\n\n"
            "Reconciled Layer-B2 specification deltas.\n\n"
            f"[RECORDS_JSONL]\n{rec_line}\n[/RECORDS_JSONL]\n",
            encoding="utf-8",
        )
        (y_pod / "transcript.md").write_text(
            t_meet.replace("Wade Holst", "Podcast Host"), encoding="utf-8"
        )
        (y_pod / "summary.md").write_text(
            "# Pod Brief\n- **project_version:** 12\n\n"
            "Podcast summary covering frontier compute supply chains and power.\n",
            encoding="utf-8",
        )
        (y_pod / "details.md").write_text(
            "# Pod Details\n- **project_version:** 12\n\n"
            "Podcast reconciliation notes kept isolated from HCIP meetings runs.\n",
            encoding="utf-8",
        )
        return ax

    def test_normalizeCollections_dirs(self) -> None:
        """Normalize collection slugs, reject unsafe paths, and check exports."""
        aud_cls = corpus.ReadinessAuditor
        self.assertTrue("ReadinessAuditor" in corpus.__all__)
        self.assertEqual(
            aud_cls.normalizeCollections(None),
            ("meetings", "moonshots", "misc"),
        )
        self.assertEqual(
            aud_cls.normalize_collections(["meetings, moonshots", "meetings"]),
            ("meetings", "moonshots"),
        )
        with self.assertRaises(ValueError):
            aud_cls.normalizeCollections(["../outside"])
        with self.assertRaises(ValueError):
            aud_cls.normalizeCollections(["sprint_waves"])

        with tempfile.TemporaryDirectory() as tmp:
            ax = Path(tmp).resolve() / "hcip" / "data" / "audio"
            (ax / "meetings").mkdir(parents=True)
            (ax / "moonshots").mkdir(parents=True)
            dirs = aud_cls.resolve_collection_dirs(ax, ["meetings", "misc"])
            self.assertEqual(dirs, [ax / "meetings"])

    def test_inspectItem_stages(self) -> None:
        """Classify items across all five readiness stages and chunk tallies."""
        aud_cls = corpus.ReadinessAuditor
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            col = root / "hcip" / "data" / "audio" / "meetings"

            d_five = col / "20261212-FiveFile"
            d_five.mkdir(parents=True)
            (d_five / "original.m4a").write_bytes(b"m4a")
            (d_five / "context.md").write_text("Context.", encoding="utf-8")
            (d_five / "transcript.md").write_text("Turns.", encoding="utf-8")
            (d_five / "analysis.md").write_text(
                "# Digest\n- **layer_a_epoch:** 1\n", encoding="utf-8"
            )
            (d_five / "summary.md").write_text(
                "# Brief\n- **project_version:** 12\n", encoding="utf-8"
            )
            (d_five / "details.md").write_text(
                "# Details\n- **project_version:** 12\n", encoding="utf-8"
            )
            (d_five / "conversation.md").write_text("Conv.", encoding="utf-8")
            (d_five / "conversation.html").write_text("<p>ok</p>", encoding="utf-8")
            (d_five / "part01_of_01_00h00m00s_to_00h20m00s.m4a").write_bytes(b"c")

            r_five = aud_cls.inspectItem(d_five, projects_root=root)
            self.assertEqual(r_five["stage"], aud_cls.STAGE_FIVE_FILE)
            self.assertEqual(r_five["pending_chunk_count"], 0)
            self.assertTrue(r_five["has_conversation_md"])
            self.assertTrue(r_five["has_conversation_html"])
            self.assertFalse(r_five["needs_v210_synthesis"])

            d_leg = col / "20261210-Legacy"
            d_leg.mkdir(parents=True)
            (d_leg / "transcript.md").write_text("Turns.", encoding="utf-8")
            (d_leg / "summary.md").write_text(
                "# Legacy\n[RECORDS_JSONL]\n{}\n[/RECORDS_JSONL]\n",
                encoding="utf-8",
            )
            (d_leg / "details_v11.md").write_text("# v11\n", encoding="utf-8")
            (d_leg / "conversation_v11.md").write_text("v11\n", encoding="utf-8")
            os.symlink("conversation_v11.md", d_leg / "conversation.md")

            r_leg = aud_cls.inspect_item(d_leg, projects_root=root)
            self.assertEqual(r_leg["stage"], aud_cls.STAGE_LEGACY_SYNTH)
            self.assertTrue(r_leg["is_legacy_layer_a_summary"])
            self.assertEqual(r_leg["layer_b_filename"], "details_v11.md")
            self.assertFalse(r_leg["has_conversation_md"])
            self.assertTrue(r_leg["has_conversation_symlink"])
            self.assertTrue(r_leg["needs_v210_synthesis"])

            d_tr = col / "20261128-TranscriptOnly"
            d_tr.mkdir(parents=True)
            (d_tr / "transcript.md").write_text("Verbatim.", encoding="utf-8")
            r_tr = aud_cls.inspectItem(d_tr, projects_root=root)
            self.assertEqual(r_tr["stage"], aud_cls.STAGE_TRANSCRIPT_PENDING)
            self.assertTrue(r_tr["needs_v210_synthesis"])

            d_raw = col / "20261208-RawChunks"
            d_raw.mkdir(parents=True)
            (d_raw / "original.m4a").write_bytes(b"orig")
            (d_raw / "part01_of_02_00h00m00s_to_00h30m00s.m4a").write_bytes(b"p1")
            (d_raw / "part02_of_02_00h30m00s_to_00h45m00s.m4a").write_bytes(b"p2")
            (d_raw / "part01_of_02_00h00m00s_to_00h30m00s.md").write_text(
                "Part 1", encoding="utf-8"
            )
            (d_raw / "part02_of_02_00h30m00s_to_00h45m00s.partial.md").write_text(
                "Partial", encoding="utf-8"
            )
            r_raw = aud_cls.inspectItem(d_raw, projects_root=root)
            self.assertEqual(r_raw["stage"], aud_cls.STAGE_RAW_AUDIO)
            self.assertEqual(r_raw["part_m4a_count"], 2)
            self.assertEqual(r_raw["part_md_count"], 1)
            self.assertEqual(r_raw["pending_chunk_count"], 1)
            self.assertTrue(r_raw["needs_transcription"])

            d_ctx = col / "20261205-ContextStub"
            d_ctx.mkdir(parents=True)
            (d_ctx / "context.md").write_text("Notes only.", encoding="utf-8")
            r_ctx = aud_cls.inspectItem(d_ctx, projects_root=root)
            self.assertEqual(r_ctx["stage"], aud_cls.STAGE_CONTEXT_OR_EMPTY)

    def test_inspectItem_provenance(self) -> None:
        """Report caption_auto vs audio_diarized provenance and upgrade need."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            ms = root / "hcip" / "data" / "audio" / "moonshots"
            d_cap = ms / "20261005-FO8VXvS8aw4-astro_caption"
            d_dia = ms / "20261023-LeSIe50WfLI-spacex_diarized"
            d_cap.mkdir(parents=True)
            d_dia.mkdir(parents=True)

            (d_cap / "transcript.md").write_text(
                '---\nvideo_id: "FO8VXvS8aw4"\n---\n'
                "[" + "00:00:05] >> Speaker-blind auto caption.\n",
                encoding="utf-8",
            )
            (d_dia / "transcript.md").write_text(
                "# Verbatim Master Transcript\n\n"
                "[" + "00:05] Peter Diamandis: Welcome back.\n"
                "[" + "00:19] Salim Ismail: Good to be here.\n",
                encoding="utf-8",
            )
            r_cap = corpus.ReadinessAuditor.inspectItem(d_cap, projects_root=root)
            r_dia = corpus.ReadinessAuditor.inspectItem(d_dia, projects_root=root)
            self.assertEqual(r_cap["transcript_provenance"], "caption_auto")
            self.assertTrue(r_cap["needs_diarize_upgrade"])
            self.assertEqual(r_dia["transcript_provenance"], "audio_diarized")
            self.assertFalse(r_dia["needs_diarize_upgrade"])

            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            rep = corpus.ReadinessAuditor(paths=paths).auditCollections(
                "hcip", collections=["moonshots"]
            )
            self.assertEqual(rep["caption_auto_count"], 1)
            self.assertEqual(rep["audio_diarized_count"], 1)
            self.assertEqual(rep["needs_diarize_upgrade_count"], 1)

    def test_auditCollections_meetings(self) -> None:
        """Scope audit strictly to meetings without counting moonshots or misc."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            ax = root / "hcip" / "data" / "audio"
            m_raw = ax / "meetings" / "20261204-RawUnchunked"
            m_tr = ax / "meetings" / "20261201-Transcribed"
            m_skip = ax / "meetings" / "_legacy_archive"
            y_ms = ax / "moonshots" / "20261110-Podcast"
            for d in (m_raw, m_tr, m_skip, y_ms):
                d.mkdir(parents=True)

            (m_raw / "original.m4a").write_bytes(b"raw")
            (m_tr / "transcript.md").write_text("Speech.", encoding="utf-8")
            (y_ms / "transcript.md").write_text("Podcast.", encoding="utf-8")

            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            auditor = corpus.ReadinessAuditor(paths=paths)
            rep = auditor.audit_collections(
                project_name="hcip", collections=["meetings"]
            )
            self.assertEqual(rep["collections"], ["meetings"])
            self.assertEqual(rep["total_items"], 2)
            self.assertEqual(rep["unchunked_raw_count"], 1)
            self.assertEqual(rep["needs_transcription_count"], 1)
            self.assertEqual(rep["needs_v210_synthesis_count"], 1)

    def test_renderStatusTable_clean(self) -> None:
        """Render <=80-col stage-grouped table with view ratios and zero backticks."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            item = (
                root
                / "hcip"
                / "data"
/ "audio"
                / "meetings"
                / "20261202-1301-Dell-DSX"
            )
            item.mkdir(parents=True)
            (item / "transcript.md").write_text("Turns.", encoding="utf-8")
            (item / "summary.md").write_text("Brief.", encoding="utf-8")
            (item / "details.md").write_text("Details.", encoding="utf-8")
            (item / "conversation.md").write_text("Conv.", encoding="utf-8")

            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            auditor = corpus.ReadinessAuditor(paths=paths)
            rep = auditor.auditCollections("hcip", collections=["meetings"])
            tbl = auditor.render_status_table(rep, include_items=True)

            self.assertTrue("\x60" not in tbl, self._diag(tbl, "\x60", False))
            for line in tbl.splitlines():
                self.assertLessEqual(len(line), 80, line)
            for needle in (
                "[AUDIOX-READINESS] Project=hcip | Collections=meetings | TotalItems=1",
                "Legacy=1",
                "ConvMD=1/1",
                "ConvHTML=0/1",
                "=== Legacy Synthesized (1) ===",
                "Next: make -C hcip meetings-analyze-all",
                "20261202-1301-Dell-DSX",
            ):
                self.assertTrue(needle in tbl, self._diag(tbl, needle))

    def test_auditCollections_excluded(self) -> None:
        """Skip exclude_items and classify unknown-speaker items cleanly."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            ax = root / "hcip" / "data" / "audio"
            (ax / "meetings").mkdir(parents=True)
            (ax / "audiox_project.json").write_text(
                json.dumps(
                    {
                        "projectId": "hcip",
                        "exclude_items": ["20261205-1440-Baby-Shower"],
                    }
                ),
                encoding="utf-8",
            )
            excl_d = ax / "meetings" / "20261205-1440-Baby-Shower"
            excl_d.mkdir()
            (excl_d / "context.md").write_text("Non-HCIP.", encoding="utf-8")

            spk_d = ax / "meetings" / "20261122-1449-Family"
            spk_d.mkdir()
            (spk_d / "transcript.md").write_text(
                "[" + "00:10] Wade Holst: Welcome.\n"
                "[" + "00:15] Unknown Speaker #1: Thanks.\n"
                "[" + "00:22] Unknown Speaker #1: Second turn.\n",
                encoding="utf-8",
            )
            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            rep = corpus.ReadinessAuditor(paths=paths).auditCollections(
                "hcip", collections=["meetings"]
            )
            self.assertEqual(rep["total_items"], 1)
            self.assertEqual(rep["excluded_count"], 1)
            self.assertEqual(
                rep["excluded_items"], ["20261205-1440-Baby-Shower"]
            )
            self.assertEqual(rep["needs_speaker_sanitization_count"], 1)
            self.assertEqual(rep["unknown_turn_total"], 2)
            row = rep["items"][0]
            self.assertEqual(
                row["display_stage"], "needs_speaker_sanitization"
            )
            self.assertEqual(row["unknown_speaker_count"], 1)
            self.assertEqual(row["unknown_turn_count"], 2)

    def test_flow_exportCliStatus(self) -> None:
        """Verify --status and --html isolate meetings without touching moonshots."""
        cli = _loadExportCli()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            ax = self._seedScopedWorkspace(root)

            buf_st = io.StringIO()
            with patch("sys.stdout", buf_st):
                rc_st = cli.runCli(
                    [
                        "--projects-root",
                        str(root),
                        "--project",
                        "hcip",
                        "--collections",
                        "meetings",
                        "--status",
                        "--json",
                    ]
                )
            self.assertEqual(rc_st, 0)
            st_obj = json.loads(buf_st.getvalue())
            self.assertEqual(st_obj["collections"], ["meetings"])
            self.assertEqual(st_obj["total_items"], 3)

            buf_ht = io.StringIO()
            with patch("sys.stdout", buf_ht):
                rc_ht = cli.runCli(
                    [
                        "--projects-root",
                        str(root),
                        "--project",
                        "hcip",
                        "--collections",
                        "meetings",
                        "--html",
                    ]
                )
            self.assertEqual(rc_ht, 0)
            m_syn = ax / "meetings" / "20261212-1326-Synthesized"
            y_pod = ax / "moonshots" / "20261110-0900-MoonshotsPod"
            self.assertTrue((m_syn / "conversation.md").is_file())
            self.assertTrue((m_syn / "conversation.html").is_file())
            self.assertFalse((y_pod / "conversation.md").exists())
            self.assertFalse((y_pod / "conversation.html").exists())

    def test_flow_exportCliWaves(self) -> None:
        """Verify --preflight stays read-only and --synthesize isolates meetings."""
        cli = _loadExportCli()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            ax = self._seedScopedWorkspace(root)

            buf_pf = io.StringIO()
            with patch("sys.stdout", buf_pf):
                rc_pf = cli.runCli(
                    [
                        "--projects-root",
                        str(root),
                        "--project",
                        "hcip",
                        "--target-version",
                        "12",
                        "--collections",
                        "meetings",
                        "--transcribe",
                        "--synthesize",
                        "--preflight",
                    ]
                )
            self.assertEqual(rc_pf, 0)
            pf_out = buf_pf.getvalue()
            for needle in (
                "[AUDIOX-READINESS] Project=hcip | Collections=meetings",
                "[AUDIOX-TRANSCRIBE DRY-RUN]",
                "[AUDIOX-QUEUE DRY-RUN]",
                "corpus_meetings_transcript_queue_v12.json",
            ):
                self.assertTrue(needle in pf_out, self._diag(pf_out, needle))
            self.assertFalse((ax / "sprint_waves").exists())
            self.assertFalse(
                (ax / "corpus_meetings_transcript_queue_v12.json").exists()
            )

            buf_sy = io.StringIO()
            with patch("sys.stdout", buf_sy):
                rc_sy = cli.runCli(
                    [
                        "--projects-root",
                        str(root),
                        "--project",
                        "hcip",
                        "--target-version",
                        "12",
                        "--collections",
                        "meetings",
                        "--synthesize",
                        "--summaries-only",
                        "--json",
                    ]
                )
            self.assertEqual(rc_sy, 0)
            sy_obj = json.loads(buf_sy.getvalue())
            self.assertTrue(
                (ax / "corpus_meetings_transcript_summaries_queue_v12.json").is_file()
            )
            self.assertFalse(
                (ax / "corpus_transcript_summaries_queue_v12.json").exists()
            )
            waves = sy_obj["manifest"].get("sprint_waves") or []
            self.assertEqual(len(waves), 1)
            self.assertEqual(waves[0]["sprint_id"], "ax-mt-sy-w01")

    def test_flow_exportCliGate(self) -> None:
        """Warn on --status/--preflight and block waves unless overridden."""
        cli = _loadExportCli()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            ax = self._seedScopedWorkspace(root)
            pending_tr = (
                ax / "meetings" / "20261128-1926-PendingSynth" / "transcript.md"
            )
            pending_tr.write_text(
                "# Verbatim Master Transcript\n\n"
                + "[" + "00:10] **Wade Holst:** Review 800 VDC microgrid busbars and Venlo heat loop.\n"
                + "[" + "01:25] **Unknown Speaker #1:** Confirm irrigation pivot clearance and winter pond storage.\n"
                + "[" + "02:40] **Wade Holst:** Align Day-1 MVP CHP derating at 780m MASL before January.\n"
                + "[" + "04:15] **Unknown Speaker #1:** Sounds good, let us lock the civil pad coordinates.\n",
                encoding="utf-8",
            )
            base = [
                "--projects-root", str(root),
                "--project", "hcip",
                "--collections", "meetings",
            ]

            buf_st = io.StringIO()
            with patch("sys.stdout", buf_st):
                rc_st = cli.runCli([*base, "--status"])
            self.assertEqual(rc_st, 0)
            self.assertTrue(
                "[AUDIOX-SPEAKERS WARNING]" in buf_st.getvalue(),
                self._diag(buf_st.getvalue(), "[AUDIOX-SPEAKERS WARNING]"),
            )

            buf_pf = io.StringIO()
            with patch("sys.stdout", buf_pf):
                rc_pf = cli.runCli(
                    [*base, "--target-version", "12", "--synthesize", "--preflight"]
                )
            self.assertEqual(rc_pf, 0)
            self.assertTrue(
                "[AUDIOX-SPEAKERS WARNING]" in buf_pf.getvalue(),
                self._diag(buf_pf.getvalue(), "[AUDIOX-SPEAKERS WARNING]"),
            )

            buf_blk = io.StringIO()
            with patch("sys.stdout", buf_blk):
                rc_blk = cli.runCli(
                    [*base, "--target-version", "12", "--synthesize", "--summaries-only"]
                )
            self.assertEqual(rc_blk, 2)
            self.assertTrue(
                "[AUDIOX-SPEAKERS GATE BLOCKED]" in buf_blk.getvalue(),
                self._diag(buf_blk.getvalue(), "[AUDIOX-SPEAKERS GATE BLOCKED]"),
            )
            self.assertFalse((ax / "sprint_waves").exists())

            buf_ok = io.StringIO()
            with patch("sys.stdout", buf_ok):
                rc_ok = cli.runCli(
                    [
                        *base, "--target-version", "12", "--synthesize",
                        "--summaries-only", "--allow-unknown-speakers",
                    ]
                )
            self.assertEqual(rc_ok, 0)
            self.assertTrue(
                (ax / "corpus_meetings_transcript_summaries_queue_v12.json").is_file()
            )
            self.assertTrue((ax / "sprint_waves").is_dir())

    def test_flow_exportCliStage(self) -> None:
        """Verify --stage-next posts the exported wave to /composer-queue."""
        cli = _loadExportCli()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self._seedScopedWorkspace(root)
            calls = []

            def fake_post(url: str, body: dict, hdrs: dict) -> dict:
                calls.append({"url": url, "body": dict(body), "hdrs": dict(hdrs)})
                return {"ok": True, "item": {"seq": 3, "mode": "stage"}}

            buf = io.StringIO()
            with patch("sys.stdout", buf):
                rc = cli.runCli(
                    [
                        "--projects-root",
                        str(root),
                        "--project",
                        "hcip",
                        "--target-version",
                        "12",
                        "--collections",
                        "meetings",
                        "--synthesize",
                        "--summaries-only",
                        "--stage-next",
                        "--bridge-url",
                        "http://127.0.0.1:8766",
                    ],
                    http_post_fn=fake_post,
                )
            self.assertEqual(rc, 0)
            self.assertEqual(len(calls), 1)
            self.assertEqual(
                calls[0]["url"], "http://127.0.0.1:8766/composer-queue"
            )
            self.assertEqual(calls[0]["hdrs"]["X-Hodo-Client"], "1")
            self.assertEqual(calls[0]["body"]["action"], "enqueue")
            self.assertTrue(
                "[AUDIOX-STAGE-NEXT] Staged ax-mt-sy-w01" in buf.getvalue(),
                self._diag(buf.getvalue(), "[AUDIOX-STAGE-NEXT]"),
            )


if __name__ == "__main__":
    unittest.main()
