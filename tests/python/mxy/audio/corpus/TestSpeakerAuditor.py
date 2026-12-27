#!/usr/bin/env python3
"""Unit tests for mxy.audio.corpus.SpeakerAuditor."""

import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
from typing import Any
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
AUDIOX_ROOT = Path(__file__).resolve().parents[5]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    AUDIOX_ROOT / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core, corpus  # AudioxWorkspacePaths, SpeakerAuditor  # noqa: E402


class TestSpeakerAuditor(unittest.TestCase):
    """Verify placeholder detection, exchange sampling, hints, and audit tables."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create shared temp root and pre-load resolve_speakers CLI once."""
        cls._tmp = tempfile.TemporaryDirectory()
        cls._cls_root = Path(cls._tmp.name).resolve()
        cls._loadResolveCli()

    @classmethod
    def tearDownClass(cls) -> None:
        """Clean up shared temporary root after all tests complete."""
        cls._tmp.cleanup()

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    @staticmethod
    def _seedWorkspace(root: Path) -> core.AudioxWorkspacePaths:
        """Create lightweight synthetic hcip audiox meetings and moonshots dirs."""
        ax = root / "hcip" / "data" / "audio"
        (ax / "meetings").mkdir(parents=True, exist_ok=True)
        (ax / "moonshots").mkdir(parents=True, exist_ok=True)
        (ax / "audiox_project.json").write_text(
            json.dumps(
                {
                    "schemaVersion": 3,
                    "projectId": "hcip",
                    "defaults": {
                        "primarySpeakers": "Wade Holst, Todd Holst",
                        "secondarySpeakers": "Mark Speaker, Sherry Holst",
                        "domainVocab": ["Dr. Paul Parks", "Metaxy Research Inc."],
                    },
                }
            ),
            encoding="utf-8",
        )
        return core.AudioxWorkspacePaths(
            projects_root=root, domain_project="hcip"
        )

    def test_isUnknownSpeaker_surnames(self) -> None:
        """Flag placeholders while keeping surname Mark Speaker attributed."""
        aud_cls = corpus.SpeakerAuditor
        self.assertTrue("SpeakerAuditor" in corpus.__all__)
        for unk in (
            "Unknown Speaker",
            "Unknown",
            "Unknown Speaker #1",
            "Unknown Speaker #2 (Phone AI)",
            "Speaker 1",
            "Speaker 12",
            "Speaker A",
            "Speaker Z",
            "Male Speaker",
            "Female Speaker #2",
            "Unidentified Speaker",
        ):
            self.assertTrue(aud_cls.isUnknownSpeaker(unk), unk)

        for real_name in (
            "Mark Speaker",
            "Mark Evan Speaker",
            "Wade Holst",
            "Todd Holst",
            "Dr. Paul Parks",
            "Rejean Carrier",
        ):
            self.assertFalse(aud_cls.is_unknown_speaker(real_name), real_name)

    def test_canonicalizeName_family(self) -> None:
        """Normalize founder middle name and Paige Holst married surname."""
        aud_cls = corpus.SpeakerAuditor
        self.assertEqual(
            aud_cls.canonicalizeName(" **Wade Martin Holst:** "), "Wade Holst"
        )
        self.assertEqual(
            aud_cls.canonicalize_name("\x60Paige Fletcher\x60"), "Paige Holst"
        )

    def test_parseTranscriptTurns_fences(self) -> None:
        """Parse bold and plain turns while skipping stage cues and fences."""
        aud_cls = corpus.SpeakerAuditor
        md = "\n".join(
            [
                "# Verbatim Master Transcript",
                "* **Primary Speakers:** Wade Holst, Mark Speaker",
                "",
                "[" + "00:00] [Ambient restaurant din]",
                "[" + "00:12] Mark Speaker: Digital twin rules in Lean.",
                "[" + "00:18] **Wade Holst:** Nice, does that cover solar?",
                "[" + "14:06] Unknown Speaker #1: Ready to order steak or sushi?",
                "\x60\x60\x60text",
                "[" + "15:00] **Speaker 9:** Ignored fenced example.",
                "\x60\x60\x60",
                "[" + "01:18:10] **Speaker B**: Good to meet you at AER.",
            ]
        )
        turns = aud_cls.parseTranscriptTurns(md)
        self.assertEqual(len(turns), 4)
        self.assertEqual(turns[0]["speaker"], "Mark Speaker")
        self.assertFalse(turns[0]["is_unknown"])
        self.assertFalse(turns[0]["is_bold"])
        self.assertTrue(turns[1]["is_bold"])
        self.assertEqual(turns[2]["speaker"], "Unknown Speaker #1")
        self.assertTrue(turns[2]["is_unknown"])
        self.assertEqual(turns[2]["word_count"], 6)
        self.assertEqual(turns[3]["speaker"], "Speaker B")
        self.assertTrue(turns[3]["is_unknown"])

    def test_selectSampleExchanges_paging(self) -> None:
        """Select 3 spaced exchanges first and remaining turns on offset paging."""
        aud_cls = corpus.SpeakerAuditor
        lines = []
        for idx in range(7):
            mm = f"{idx:02d}"
            lines.append("[" + f"{mm}:00] **Wade Holst:** Question {idx}.")
            lines.append(
                "[" + f"{mm}:15] **Unknown Speaker #1:** Answer {idx} words."
            )
            lines.append("[" + f"{mm}:30] **Todd Holst:** Followup {idx}.")
        turns = aud_cls.parse_transcript_turns("\n".join(lines))
        unk_indices = [i for i, t in enumerate(turns) if t["is_unknown"]]
        self.assertEqual(len(unk_indices), 7)

        first_page = aud_cls.selectSampleExchanges(
            turns, unk_indices, limit=3, offset=0
        )
        self.assertEqual(
            [s["occurrence_number"] for s in first_page], [1, 4, 7]
        )
        self.assertEqual(len(first_page[0]["exchange"]), 3)
        self.assertEqual(first_page[0]["exchange"][0]["speaker"], "Wade Holst")
        self.assertTrue(first_page[0]["exchange"][1]["is_target"])
        self.assertEqual(first_page[0]["exchange"][2]["speaker"], "Todd Holst")

        more_page = aud_cls.select_sample_exchanges(
            turns, unk_indices, limit=4, offset=3
        )
        self.assertEqual(
            [s["occurrence_number"] for s in more_page], [2, 3, 5, 6]
        )

    def test_extractCandidateHints_hints(self) -> None:
        """Surface roster hints from slug/context while filtering noise."""
        root = self._cls_root / "hints"
        paths = self._seedWorkspace(root)
        auditor = corpus.SpeakerAuditor(paths=paths)
        ax = paths.defaultAudioxRoot("hcip")

        m_dir = ax / "meetings" / "20261201-1338-Bros"
        m_dir.mkdir(parents=True)
        (m_dir / "context.md").write_text(
            "# Context\n"
            "- **Acoustic Profile:** restaurant_suppress\n"
            "- **Transcription Rule:** Keep timestamps\n"
            "- **Attended:** Confirmed\n"
            "- **Candidate Participants:** Wade Holst, Todd Holst\n"
            "- Notes: Discussing microgrid with **Brad Leeson**.\n",
            encoding="utf-8",
        )
        (m_dir / "context.proposed.md").write_text(
            "- Confirm whether **Unknown Speaker #1** is **Sherry Holst**.\n",
            encoding="utf-8",
        )
        hints = auditor.extractCandidateHints(
            m_dir,
            project_name="hcip",
            known_speakers=["Wade Holst", "Todd Holst"],
        )
        all_str = ", ".join(hints["all_hints"])
        self.assertTrue(
            "Sherry Holst" in hints["unmatched_hints"],
            self._diag(all_str, "Sherry Holst"),
        )
        self.assertTrue(
            "Brad Leeson" in hints["unmatched_hints"],
            self._diag(all_str, "Brad Leeson"),
        )
        for noise in ("Acoustic Profile", "Transcription Rule", "Confirmed"):
            self.assertFalse(noise in hints["all_hints"], noise)
        self.assertFalse("Wade Holst" in hints["unmatched_hints"])

        slug_dir = ax / "meetings" / "20261107-1853-ErniePeters-ChrisSeimens"
        slug_dir.mkdir(parents=True)
        slug_hints = auditor.extract_candidate_hints(slug_dir)
        joined = ", ".join(slug_hints["slug_hints"])
        self.assertTrue(
            "Ernie Peters" in slug_hints["slug_hints"],
            self._diag(joined, "Ernie Peters"),
        )
        self.assertTrue(
            "Chris Seimens" in slug_hints["slug_hints"],
            self._diag(joined, "Chris Seimens"),
        )

    def test_auditCollections_meetings(self) -> None:
        """Default to hcip meetings, isolate moonshots, and render TextTable."""
        root = self._cls_root / "meetings"
        paths = self._seedWorkspace(root)
        ax = paths.defaultAudioxRoot("hcip")

        clean_dir = ax / "meetings" / "20261210-1259-Mark-Speaker"
        flag_dir = ax / "meetings" / "20261201-1338-Bros"
        pod_dir = ax / "moonshots" / "20261110-0900-Podcast"
        for d in (clean_dir, flag_dir, pod_dir):
            d.mkdir(parents=True)

        (clean_dir / "transcript.md").write_text(
            "[" + "00:10] Mark Speaker: Hello Wade.\n"
            "[" + "00:14] Wade Holst: Great to see you.\n",
            encoding="utf-8",
        )
        (flag_dir / "context.proposed.md").write_text(
            "- Confirm if **Unknown Speaker #1** is **Sherry Holst**.\n",
            encoding="utf-8",
        )
        (flag_dir / "transcript.md").write_text(
            "[" + "18:10] **Wade Holst:** Checking timezone labels.\n"
            "[" + "18:15] **Unknown Speaker #1:** I work tonight.\n"
            "[" + "18:20] **Todd Holst:** Make it before lunch.\n",
            encoding="utf-8",
        )
        (pod_dir / "transcript.md").write_text(
            "[" + "00:05] **Speaker 1:** Moonshots intro.\n",
            encoding="utf-8",
        )

        auditor = corpus.SpeakerAuditor(paths=paths)
        rep = auditor.audit_collections()
        self.assertEqual(rep["collections"], ["meetings"])
        self.assertEqual(rep["transcribed_item_count"], 2)
        self.assertEqual(rep["flagged_item_count"], 1)
        self.assertEqual(rep["total_unknown_labels"], 1)
        self.assertEqual(rep["total_unknown_turns"], 1)
        self.assertEqual(rep["total_unknown_words"], 3)

        tbl = auditor.render_audit_table(rep, include_samples=True)
        self.assertTrue("\x60" not in tbl, self._diag(tbl, "\x60", False))
        for needle in (
            "[AUDIOX-SPEAKERS] Project=hcip | Collections=meetings",
            "Unknown Label",
            "20261201-1338-Bros",
            "Unknown Speaker #1",
            "Sherry Holst",
            "I work tonight.",
        ):
            self.assertTrue(needle in tbl, self._diag(tbl, needle))

    def test_renderAuditTable_dollar(self) -> None:
        """Truncate overlong item names with trailing '$' in TextTable."""
        long_name = "20261217-1000-Very-Long-Meeting-Folder-Name-Exceeding-Width"
        rep = {
            "project": "hcip",
            "collections": ["meetings"],
            "transcribed_item_count": 1,
            "flagged_item_count": 1,
            "total_unknown_labels": 1,
            "total_unknown_turns": 2,
            "total_unknown_words": 10,
            "flagged_items": [
                {
                    "collection": "meetings",
                    "item_name": long_name,
                    "candidate_hints": {"unmatched_hints": ["Sherry Holst"]},
                    "unknown_speakers": [
                        {
                            "label": "Unknown Speaker #1",
                            "turn_count": 2,
                            "word_count": 10,
                            "first_timestamp": "[" + "00:05]",
                            "last_timestamp": "[" + "01:10]",
                        }
                    ],
                }
            ],
        }
        out = corpus.SpeakerAuditor.renderAuditTable(rep, include_samples=False)
        self.assertTrue("20261217-1000-Very-Long-Mee$" in out, self._diag(out, "$"))
        self.assertFalse("..." in out, self._diag(out, "...", False))

    def test_auditCollections_progress(self) -> None:
        """Emit eager-header ProgressTable rows and suppress in json_mode."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._seedWorkspace(root)
            ax = paths.defaultAudioxRoot("hcip")
            m_dir = ax / "meetings" / "20261217-1100-ProgressAudit"
            m_dir.mkdir(parents=True)
            (m_dir / "transcript.md").write_text(
                "[" + "00:10] Unknown Speaker #1: Test turn.\n",
                encoding="utf-8",
            )
            auditor = corpus.SpeakerAuditor(paths=paths)
            buf = io.StringIO()
            auditor.auditCollections(
                "hcip", progress_stream=buf, json_mode=False
            )
            out = buf.getvalue()
            for needle in ("AudioX Speaker Audit (1 total)", "unk_turns", "20261217-1100-ProgressAudit"):
                self.assertTrue(needle in out, self._diag(out, needle))

            quiet_buf = io.StringIO()
            auditor.auditCollections(
                "hcip", progress_stream=quiet_buf, json_mode=True
            )
            self.assertEqual(quiet_buf.getvalue(), "")

    def test_auditCollections_excluded(self) -> None:
        """Skip excluded items in SpeakerAuditor even if unknown turns exist."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._seedWorkspace(root)
            ax = paths.defaultAudioxRoot("hcip")
            cfg_p = ax / "audiox_project.json"
            cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
            cfg["exclude_items"] = ["20261205-1440-Baby-Shower"]
            cfg_p.write_text(json.dumps(cfg, indent=2), encoding="utf-8")

            skip_d = ax / "meetings" / "20261205-1440-Baby-Shower"
            keep_d = ax / "meetings" / "20261210-1259-Mark-Speaker"
            for d in (skip_d, keep_d):
                d.mkdir(parents=True)
            (skip_d / "transcript.md").write_text(
                "[" + "00:10] Unknown Speaker #1: Excluded chatter.\n",
                encoding="utf-8",
            )
            (keep_d / "transcript.md").write_text(
                "[" + "00:10] Wade Holst: Clean meeting.\n",
                encoding="utf-8",
            )
            rep = corpus.SpeakerAuditor(paths=paths).auditCollections("hcip")
            self.assertEqual(rep["transcribed_item_count"], 1)
            self.assertEqual(rep["flagged_item_count"], 0)
            self.assertEqual(rep["excluded_count"], 1)
            self.assertEqual(
                rep["excluded_items"], ["20261205-1440-Baby-Shower"]
            )

    _CLI_CACHE: Any = None

    @classmethod
    def _loadResolveCli(cls) -> Any:
        """Load and cache audio/bin/resolve_speakers.py via importlib."""
        if cls._CLI_CACHE is None:
            cli_path = AUDIOX_ROOT / "bin" / "resolve_speakers.py"
            spec = importlib.util.spec_from_file_location(
                "resolve_speakers", cli_path
            )
            assert spec is not None and spec.loader is not None
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            cls._CLI_CACHE = mod
        return cls._CLI_CACHE

    def test_inferAutoContextItem_context(self) -> None:
        """Infer 2-person mapping from context.md participants and guest slugs."""
        root = self._cls_root / "infer_ctx"
        paths = self._seedWorkspace(root)
        ax = paths.defaultAudioxRoot("hcip")
        auditor = corpus.SpeakerAuditor(paths=paths)

        slug_d = ax / "meetings" / "20261102-1911-MarkEvanSpeaker"
        slug_d.mkdir(parents=True)
        (slug_d / "transcript.md").write_text(
            "[" + "00:10] **Wade Holst:** Welcome to Calgary.\n"
            "[" + "00:16] **Unknown Speaker #1:** Great to review AER rules.\n",
            encoding="utf-8",
        )
        r_slug = auditor.inferAutoContextItem(slug_d)
        self.assertEqual(r_slug["status"], "proposed")
        self.assertEqual(r_slug["source"], "slug_guest")
        self.assertEqual(
            r_slug["speaker_map"], {"Unknown Speaker #1": "Mark Speaker"}
        )
        self.assertEqual(
            r_slug["map_specs"],
            ["20261102-1911-MarkEvanSpeaker:Unknown Speaker #1=Mark Speaker"],
        )

        ctx_d = ax / "meetings" / "20261202-1746-Dinner"
        ctx_d.mkdir(parents=True)
        (ctx_d / "context.md").write_text(
            "# Context\n- **Verified Speakers:** Wade Holst, Trevor Oliveira\n",
            encoding="utf-8",
        )
        (ctx_d / "transcript.md").write_text(
            "[" + "01:00] Trevor Oliveira: Long View handles enterprise hardware.\n"
            "[" + "01:12] Speaker 1: That aligns with our modular pods.\n",
            encoding="utf-8",
        )
        r_ctx = auditor.infer_auto_context_item(ctx_d)
        self.assertEqual(r_ctx["status"], "proposed")
        self.assertEqual(r_ctx["source"], "context_participants")
        self.assertEqual(r_ctx["speaker_map"], {"Speaker 1": "Wade Holst"})

    def test_inferAutoContextItem_cues(self) -> None:
        """Disambiguate 2 unknown speakers via vocative cues and skip ambiguity."""
        root = self._cls_root / "infer_cues"
        paths = self._seedWorkspace(root)
        ax = paths.defaultAudioxRoot("hcip")
        auditor = corpus.SpeakerAuditor(paths=paths)

        cue_d = ax / "meetings" / "20261212-1326-Trevor-Oliveira"
        cue_d.mkdir(parents=True)
        (cue_d / "transcript.md").write_text(
            "[" + "00:05] Speaker 1: Thanks Trevor, glad you made it.\n"
            "[" + "00:10] Speaker 2: Happy to be here, Wade.\n",
            encoding="utf-8",
        )
        r_cue = auditor.inferAutoContextItem(cue_d)
        self.assertEqual(r_cue["status"], "proposed")
        self.assertEqual(
            r_cue["speaker_map"],
            {"Speaker 1": "Wade Holst", "Speaker 2": "Trevor Oliveira"},
        )

        amb_d = ax / "meetings" / "20261106-0950-Paul-Parks"
        amb_d.mkdir(parents=True)
        (amb_d / "transcript.md").write_text(
            "[" + "00:05] Speaker 1: Let us review emergency triage latency.\n"
            "[" + "00:12] Speaker 2: Sounds good, let us dive in.\n",
            encoding="utf-8",
        )
        r_amb = auditor.inferAutoContextItem(amb_d)
        self.assertEqual(r_amb["status"], "skipped")
        self.assertEqual(r_amb["reason"], "ambiguous_two_unknown_order")

    def test_proposeAutoContextMappings_closed(self) -> None:
        """Skip >2 active speakers, multi-guest slugs, and group/org slugs."""
        root = self._cls_root / "propose_closed"
        paths = self._seedWorkspace(root)
        ax = paths.defaultAudioxRoot("hcip")

        three_d = ax / "meetings" / "20261201-1338-Bros"
        multi_d = ax / "meetings" / "20261107-1853-ErniePeters-ChrisSeimens"
        org_d = ax / "meetings" / "20261103-1322-BrooklinePR"
        ok_d = ax / "meetings" / "20261210-1259-Mark-Speaker"
        for d in (three_d, multi_d, org_d, ok_d):
            d.mkdir(parents=True)

        (three_d / "transcript.md").write_text(
            "[" + "00:10] Wade Holst: Checking.\n"
            "[" + "00:15] Todd Holst: Agreed.\n"
            "[" + "00:20] Unknown Speaker #1: Dinner is ready.\n",
            encoding="utf-8",
        )
        (multi_d / "transcript.md").write_text(
            "[" + "00:10] Wade Holst: Welcome.\n"
            "[" + "00:15] Unknown Speaker #1: Thanks.\n",
            encoding="utf-8",
        )
        (org_d / "transcript.md").write_text(
            "[" + "00:10] Wade Holst: PR kickoff.\n"
            "[" + "00:15] Unknown Speaker #1: Media timeline.\n",
            encoding="utf-8",
        )
        (ok_d / "transcript.md").write_text(
            "[" + "00:10] Wade Holst: Regulatory sequence.\n"
            "[" + "00:15] Unknown Speaker #1: Stage 1 filing.\n",
            encoding="utf-8",
        )

        auditor = corpus.SpeakerAuditor(paths=paths)
        prop = auditor.propose_auto_context_mappings("hcip")
        self.assertEqual(prop["proposed_item_count"], 1)
        self.assertEqual(prop["skipped_item_count"], 3)
        self.assertEqual(
            prop["map_specs"],
            ["20261210-1259-Mark-Speaker:Unknown Speaker #1=Mark Speaker"],
        )
        reasons = {s["item_name"]: s["reason"] for s in prop["skipped_items"]}
        self.assertEqual(
            reasons["20261201-1338-Bros"], "more_than_two_active_speakers"
        )
        self.assertEqual(
            reasons["20261107-1853-ErniePeters-ChrisSeimens"], "multi_guest_slug"
        )
        self.assertEqual(
            reasons["20261103-1322-BrooklinePR"], "group_or_org_slug"
        )

    def test_flow_autoContextCli(self) -> None:
        """Preview and apply --auto-context non-interactively via resolve_speakers."""
        cli = self._loadResolveCli()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._seedWorkspace(root)
            ax = paths.defaultAudioxRoot("hcip")
            m_dir = ax / "meetings" / "20261102-1911-MarkEvanSpeaker"
            m_dir.mkdir(parents=True)
            tr_p = m_dir / "transcript.md"
            tr_p.write_text(
                "[" + "00:08] **Wade Holst:** Starting grid review.\n"
                "[" + "00:14] **Unknown Speaker #1:** Reviewing behind-the-meter cap.\n",
                encoding="utf-8",
            )

            dry_buf = io.StringIO()
            rc_dry = cli.runCli(
                ["--projects-root", str(root), "--auto-context", "--dry-run"],
                out_stream=dry_buf,
                is_tty=False,
            )
            self.assertEqual(rc_dry, 0)
            dry_txt = dry_buf.getvalue()
            self.assertTrue("\x60" not in dry_txt, self._diag(dry_txt, "\x60", False))
            self.assertTrue(
                "Unknown Speaker #1=Mark Speaker" in dry_txt,
                self._diag(dry_txt, "Unknown Speaker #1=Mark Speaker"),
            )
            self.assertTrue(
                "Unknown Speaker #1" in tr_p.read_text(encoding="utf-8")
            )

            run_buf = io.StringIO()
            rc_apply = cli.runCli(
                ["--projects-root", str(root), "--auto-context", "--json"],
                out_stream=run_buf,
                is_tty=False,
            )
            self.assertEqual(rc_apply, 0)
            payload = json.loads(run_buf.getvalue())
            self.assertEqual(payload["patched_item_count"], 1)
            self.assertEqual(payload["total_turn_replacements"], 1)
            patched_md = tr_p.read_text(encoding="utf-8")
            self.assertTrue(
                "**Mark Speaker:** Reviewing behind-the-meter cap." in patched_md,
                self._diag(patched_md, "**Mark Speaker:**"),
            )
            ctx_txt = (m_dir / "context.md").read_text(encoding="utf-8")
            self.assertTrue(
                "Wade Holst, Mark Speaker" in ctx_txt,
                self._diag(ctx_txt, "Wade Holst, Mark Speaker"),
            )

    def test_exportTriage_facade(self) -> None:
        """Delegate SpeakerAuditor.exportTriage and CLI --export-triage."""
        cli = self._loadResolveCli()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._seedWorkspace(root)
            ax = paths.defaultAudioxRoot("hcip")
            m_dir = ax / "meetings" / "20261201-1338-Bros"
            m_dir.mkdir(parents=True)
            (m_dir / "transcript.md").write_text(
                "[" + "00:10] Wade Holst: Checking.\n"
                "[" + "00:20] Unknown Speaker #1: Confirming shift.\n",
                encoding="utf-8",
            )
            auditor = corpus.SpeakerAuditor(paths=paths)
            exp = auditor.exportTriage(project_name="hcip")
            self.assertTrue(exp["ok"])
            self.assertEqual(exp["flagged_item_count"], 1)
            self.assertTrue((ax / "meetings" / "SPEAKER_TRIAGE.md").is_file())
            self.assertTrue(
                (ax / "meetings" / "speaker_resolutions.json").is_file()
            )

            cli_buf = io.StringIO()
            rc = cli.runCli(
                ["--projects-root", str(root), "--export-triage"],
                out_stream=cli_buf,
            )
            self.assertEqual(rc, 0)
            out_txt = cli_buf.getvalue()
            for needle in (
                "[AUDIOX-SPEAKERS-TRIAGE-EXPORT]",
                "Output: hcip/data/audio/meetings/SPEAKER_TRIAGE.md",
                "Output: hcip/data/audio/meetings/speaker_resolutions.json",
            ):
                self.assertTrue(needle in out_txt, self._diag(out_txt, needle))


if __name__ == "__main__":
    unittest.main()
