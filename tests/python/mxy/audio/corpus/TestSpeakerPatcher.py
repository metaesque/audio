#!/usr/bin/env python3
"""Unit tests for SpeakerPatcher and Zero-CWD resolve_speakers.py CLI."""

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

from mxy.audio import core, corpus  # AudioxWorkspacePaths, SpeakerPatcher  # noqa: E402


_CLI_CACHE: Any = None


def _loadResolveCli() -> Any:
    """Load and cache audio/bin/resolve_speakers.py via importlib."""
    global _CLI_CACHE
    if _CLI_CACHE is None:
        cli_path = AUDIOX_ROOT / "bin" / "resolve_speakers.py"
        spec = importlib.util.spec_from_file_location(
            "resolve_speakers", cli_path
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _CLI_CACHE = mod
    return _CLI_CACHE


class TestSpeakerPatcher(unittest.TestCase):
    """Verify atomic transcript rewrites, context upserts, TTY, and CLI modes."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create shared temp root and pre-load resolve_speakers CLI once."""
        cls._tmp = tempfile.TemporaryDirectory()
        cls._cls_root = Path(cls._tmp.name).resolve()
        _loadResolveCli()

    @classmethod
    def tearDownClass(cls) -> None:
        """Remove shared temporary root after all tests complete."""
        cls._tmp.cleanup()

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    @staticmethod
    def _seedWorkspace(root: Path) -> core.AudioxWorkspacePaths:
        """Create synthetic hcip meetings tree for patcher and CLI testing."""
        ax = root / "hcip" / "data" / "audio"
        m1 = ax / "meetings" / "20261201-1338-Bros"
        m2 = ax / "meetings" / "20261210-1259-Mark-Speaker"
        m1.mkdir(parents=True, exist_ok=True)
        m2.mkdir(parents=True, exist_ok=True)

        (m1 / "context.md").write_text(
            "# Meeting Context: Bros\n\n"
            "- **Acoustic Profile:** auto\n"
            "- **Candidate Participants:** Wade Holst, Todd Holst\n\n"
            "## Notes\n\n- Keep original human notes intact.\n",
            encoding="utf-8",
        )
        (m1 / "context.proposed.md").write_text(
            "- Confirm whether **Unknown Speaker #1** is **Sherry Holst**.\n",
            encoding="utf-8",
        )
        (m1 / "transcript.md").write_text(
            "# Verbatim Master Transcript\n"
            "* **Primary Speakers:** Wade Holst, Unknown Speaker #1\n\n"
            "## Part 01 of 01 ([00:00] to [20:00])\n\n"
            "[" + "18:10] **Wade Holst:** What timezone are we in?\n"
            "[" + "18:15] **Unknown Speaker #1:** I work tonight.\n"
            "[" + "18:42] **Unknown Speaker #1:** Make it 11:30 or 1:00.\n"
            "[" + "19:01] **Unknown Speaker #1:** Is BC on Pacific Time?\n"
            "[" + "19:08] **Unknown Speaker #1:** What does UTC stand for?\n"
            "[" + "19:15] **Todd Holst:** Sounds good.\n",
            encoding="utf-8",
        )
        (m2 / "transcript.md").write_text(
            "# Verbatim Master Transcript\n"
            "* **Primary Speakers:** Wade Holst, Mark Speaker\n\n"
            "[" + "00:10] Mark Speaker: Digital twin rules in Lean.\n"
            "[" + "14:06] Unknown Speaker #1: Sirloin medium rare or sushi?\n"
            "[" + "77:44] **Speaker B**: Good to meet you, Wade.\n",
            encoding="utf-8",
        )
        return core.AudioxWorkspacePaths(
            projects_root=root, domain_project="hcip"
        )

    def test_parseMapSpecs_scoped(self) -> None:
        """Parse global and item-scoped Old=New rules with family names."""
        p_cls = corpus.SpeakerPatcher
        self.assertTrue("SpeakerPatcher" in corpus.__all__)
        parsed = p_cls.parseMapSpecs(
            [
                "Unknown Speaker #1=Paige Fletcher",
                "Mark-Speaker:Unknown Speaker #1=Joey Server",
            ]
        )
        m_bros = p_cls.resolveItemMappings(
            "20261201-1338-Bros", parsed, ["Unknown Speaker #1"]
        )
        m_mark = p_cls.resolve_item_mappings(
            "20261210-1259-Mark-Speaker", parsed, ["Unknown Speaker #1"]
        )
        self.assertEqual(m_bros, {"Unknown Speaker #1": "Paige Holst"})
        self.assertEqual(m_mark, {"Unknown Speaker #1": "Joey Server"})
        with self.assertRaises(ValueError):
            p_cls.parse_map_specs(["BrokenSpecWithoutEquals"])

    def test_rewriteTranscriptMarkdown_fidelity(self) -> None:
        """Preserve 100% of timestamps, spoken text, fences, and turn styles."""
        p_cls = corpus.SpeakerPatcher
        src = (
            "# Transcript\n"
            "* **Primary Speakers:** Wade Holst, Unknown Speaker #1\n\n"
            "[" + "00:00] [Door opening]\n"
            "[" + "01:23] **Unknown Speaker #1:** Exact text: 15.4 GJ/hr!\n"
            "[" + "02:45] **Speaker B**: Colon outside bold.\n"
            "[" + "14:06] Unknown: Plain colon — kept verbatim.\n"
            "\x60\x60\x60text\n"
            "[" + "15:00] **Unknown:** Inside fence untouched.\n"
            "\x60\x60\x60\n"
        )
        rewritten, stats = p_cls.rewriteTranscriptMarkdown(
            src,
            {
                "Unknown Speaker #1": "Sherry Holst",
                "Speaker B": "Janak Alford",
                "Unknown": "Joey Server",
            },
        )
        self.assertTrue(stats["changed"])
        self.assertEqual(stats["turn_replacements"], 3)
        self.assertEqual(stats["header_replacements"], 1)
        for needle in (
            "* **Primary Speakers:** Wade Holst, Sherry Holst",
            "[" + "00:00] [Door opening]",
            "[" + "01:23] **Sherry Holst:** Exact text: 15.4 GJ/hr!",
            "[" + "02:45] **Janak Alford**: Colon outside bold.",
            "[" + "14:06] Joey Server: Plain colon — kept verbatim.",
            "[" + "15:00] **Unknown:** Inside fence untouched.",
        ):
            self.assertTrue(needle in rewritten, self._diag(rewritten, needle))

    def test_upsertContextSpeakers_idempotent(self) -> None:
        """Upsert Verified Speakers across scaffold, prose, and repeat runs."""
        p_cls = corpus.SpeakerPatcher
        created = p_cls.upsertContextSpeakers(
            "", ["Wade Martin Holst", "Mark Speaker", "Unknown"], "Joey"
        )
        self.assertTrue(
            "- **Verified Speakers:** Wade Holst, Mark Speaker" in created,
            self._diag(created, "Verified Speakers"),
        )
        prose = "# Context\n\nTodd calling Bingo while everyone plays.\n"
        up1 = p_cls.upsert_context_speakers(
            prose, ["Todd Holst", "Wade Holst"]
        )
        up2 = p_cls.upsertContextSpeakers(
            up1, ["Todd Holst", "Sherry Holst", "Wade Holst"]
        )
        self.assertEqual(up2.count("Verified Speakers:"), 1)
        self.assertTrue(
            "Todd calling Bingo while everyone plays." in up2,
            self._diag(up2, "Todd calling Bingo"),
        )
        self.assertTrue(
            "- **Verified Speakers:** Todd Holst, Sherry Holst, Wade Holst"
            in up2,
            self._diag(up2, "Sherry Holst"),
        )

    def test_runInteractive_paging(self) -> None:
        """Page 'more' samples, apply canonical name, skip, and quit cleanly."""
        root = self._cls_root / "interactive"
        paths = self._seedWorkspace(root)
        patcher = corpus.SpeakerPatcher(paths=paths)
        answers = iter(["more", "Sherry Holst", "skip", "quit"])
        out_buf = io.StringIO()
        res = patcher.runInteractive(
            input_fn=lambda _prompt: next(answers),
            out_stream=out_buf,
        )
        self.assertEqual(res["patched_item_count"], 1)
        self.assertEqual(res["total_turn_replacements"], 4)
        self.assertTrue(res["halted"])
        rendered = out_buf.getvalue()
        self.assertTrue("Turn 2/4" in rendered, self._diag(rendered, "Turn 2/4"))
        m1 = root / "hcip" / "data" / "audio" / "meetings" / "20261201-1338-Bros"
        tr_txt = (m1 / "transcript.md").read_text(encoding="utf-8")
        ctx_txt = (m1 / "context.md").read_text(encoding="utf-8")
        self.assertTrue(
            "**Sherry Holst:** I work tonight." in tr_txt,
            self._diag(tr_txt, "**Sherry Holst:** I work tonight."),
        )
        self.assertTrue(
            "- **Verified Speakers:** Wade Holst, Sherry Holst, Todd Holst" in ctx_txt,
            self._diag(ctx_txt, "Verified Speakers"),
        )
        self.assertTrue(
            "Keep original human notes intact." in ctx_txt,
            self._diag(ctx_txt, "Keep original human notes intact."),
        )

    def test_evaluateWaveGate_blocked(self) -> None:
        """Gate synthesis waves on unknowns unless allow_unknown is set."""
        root = self._cls_root / "wave_gate"
        paths = self._seedWorkspace(root)
        patcher = corpus.SpeakerPatcher(paths=paths)
        blocked = patcher.evaluateWaveGate(
            queued_items=["20261201-1338-Bros"],
            allow_unknown=False,
            dry_run=False,
        )
        self.assertTrue(blocked["blocked"])
        self.assertEqual(blocked["unknown_turn_count"], 4)
        allowed = patcher.evaluate_wave_gate(
            queued_items=["20261201-1338-Bros"],
            allow_unknown=True,
            dry_run=False,
        )
        self.assertFalse(allowed["blocked"])
        self.assertTrue(allowed["has_unknowns"])

    def test_stageWaveToBridge_queue(self) -> None:
        """Stage a synthesis wave onto /composer-queue with Hodo headers."""
        root = self._cls_root / "stage_wave"
        paths = self._seedWorkspace(root)
        patcher = corpus.SpeakerPatcher(paths=paths)
        wave_rel = "hcip/data/audio/sprint_waves/wave01.json"
        pack_rel = "hcip/data/audio/sprint_waves/pack01.txt"
        (root / wave_rel).parent.mkdir(parents=True, exist_ok=True)
        (root / wave_rel).write_text(
            json.dumps({"sprint_id": "ax-mt-sy-w01", "batches": []}),
            encoding="utf-8",
        )
        (root / pack_rel).write_text("pack", encoding="utf-8")
        captured: List[Dict[str, Any]] = []

        def fake_post(
            url: str, body: Mapping[str, Any], hdrs: Mapping[str, str]
        ) -> Dict[str, Any]:
            captured.append({"url": url, "body": dict(body), "hdrs": dict(hdrs)})
            return {"ok": True, "item": {"seq": 7, "mode": "stage"}}

        staged = patcher.stage_wave_to_bridge(
            root,
            {
                "sprint_id": "ax-mt-sy-w01",
                "sprint_file_rel": wave_rel,
                "wave_pack_rel": pack_rel,
            },
            http_post_fn=fake_post,
        )
        self.assertTrue(staged["ok"])
        self.assertEqual(len(captured), 1)
        self.assertEqual(
            captured[0]["url"], "http://127.0.0.1:8766/composer-queue"
        )
        self.assertEqual(
            captured[0]["hdrs"]["X-WMC-Hodo-Client"], "gemclaw-audiox"
        )
        self.assertEqual(captured[0]["body"]["action"], "enqueue")
        self.assertEqual(captured[0]["body"]["files"], [pack_rel])
        self.assertTrue(
            "[SPRINT]" in captured[0]["body"]["prompt"],
            self._diag(captured[0]["body"]["prompt"], "[SPRINT]"),
        )

    def test_applyTriage_facade(self) -> None:
        """Apply confirmed triage JSON and --map-file via facade and CLI."""
        cli = _loadResolveCli()
        root = self._cls_root / "apply_triage"
        paths = self._seedWorkspace(root)
        patcher = corpus.SpeakerPatcher(paths=paths)
        patcher.auditor.exportTriage(project_name="hcip")
        js_p = root / "hcip/data/audio/meetings/speaker_resolutions.json"
        data = json.loads(js_p.read_text(encoding="utf-8"))
        data["items"][0]["unknowns"][0]["resolved_name"] = "Sherry Holst"
        js_p.write_text(json.dumps(data, indent=2), encoding="utf-8")

        cli_buf = io.StringIO()
        rc = cli.runCli(
            ["--projects-root", str(root), "--apply-triage"],
            out_stream=cli_buf,
        )
        self.assertEqual(rc, 0)
        out_txt = cli_buf.getvalue()
        for needle in (
            "[AUDIOX-SPEAKERS-TRIAGE-APPLY]",
            "Output: hcip/data/audio/meetings/20261201-1338-Bros/transcript.md",
        ):
            self.assertTrue(needle in out_txt, self._diag(out_txt, needle))

        ext_map = root / "override.map"
        ext_map.write_text(
            "Mark-Speaker:Unknown Speaker #1=Joey Server\n",
            encoding="utf-8",
        )
        ext_buf = io.StringIO()
        rc2 = cli.runCli(
            [
                "--projects-root",
                str(root),
                "--apply-triage",
                "--map-file",
                str(ext_map),
                "--json",
            ],
            out_stream=ext_buf,
        )
        self.assertEqual(rc2, 0)
        payload = json.loads(ext_buf.getvalue())
        self.assertEqual(payload["patched_item_count"], 1)
        self.assertEqual(payload["total_turn_replacements"], 1)

    def test_flow_resolveCli(self) -> None:
        """Exercise resolve_speakers.py across --audit, --dry-run, and --map."""
        cli = _loadResolveCli()
        root = self._cls_root / "resolve_cli"
        self._seedWorkspace(root)

        aud_buf = io.StringIO()
        rc_aud = cli.runCli(
            ["--projects-root", str(root), "--audit"], out_stream=aud_buf
        )
        self.assertEqual(rc_aud, 0)
        self.assertTrue(
            "[AUDIOX-SPEAKERS] Project=hcip" in aud_buf.getvalue(),
            self._diag(aud_buf.getvalue(), "[AUDIOX-SPEAKERS]"),
        )

        dry_buf = io.StringIO()
        rc_dry = cli.runCli(
            [
                "--projects-root",
                str(root),
                "--map",
                "Bros:Unknown Speaker #1=Sherry Holst",
                "--dry-run",
            ],
            out_stream=dry_buf,
        )
        self.assertEqual(rc_dry, 0)
        m1_tr = (
            root / "hcip/data/audio/meetings/20261201-1338-Bros/transcript.md"
        )
        self.assertTrue(
            "Unknown Speaker #1" in m1_tr.read_text(encoding="utf-8")
        )

        map_buf = io.StringIO()
        rc_map = cli.runCli(
            [
                "--projects-root",
                str(root),
                "--map",
                "Bros:Unknown Speaker #1=Sherry Holst",
            ],
            out_stream=map_buf,
        )
        self.assertEqual(rc_map, 0)
        out_txt = map_buf.getvalue()
        for needle in (
            "Output: hcip/data/audio/meetings/20261201-1338-Bros/transcript.md",
            "Output: hcip/data/audio/meetings/20261201-1338-Bros/context.md",
        ):
            self.assertTrue(needle in out_txt, self._diag(out_txt, needle))
        self.assertFalse(
            "Unknown Speaker #1" in m1_tr.read_text(encoding="utf-8")
        )


if __name__ == "__main__":
    unittest.main()
