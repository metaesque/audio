#!/usr/bin/env python3
"""Unit tests for mxy.audio.corpus.CorpusLayerPostHook."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    Path(__file__).resolve().parents[5] / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core, corpus  # AudioxWorkspacePaths, CorpusLayerPostHook, MeetingPipelineChainer  # noqa: E402


class TestCorpusLayerPostHook(unittest.TestCase):
    """Verify H1 stamping, Layer-A/Layer-B rotation, and HTML compilation."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create shared temporary directory root for hook unit tests."""
        cls._tmp = tempfile.TemporaryDirectory()
        cls._cls_root = Path(cls._tmp.name).resolve()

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
    def _initWorkspace(root: Path) -> None:
        """Scaffold lightweight hcip audiox_project.json fixture."""
        ax_cfg = {
            "schemaVersion": 3,
            "projectId": "hcip",
            "contextAttachments": [
                {"id": "spec", "candidates": ["spec/llm.md"]}
            ],
        }
        ax_dir = root / "hcip" / "data" / "audio"
        ax_dir.mkdir(parents=True, exist_ok=True)
        (ax_dir / "audiox_project.json").write_text(
            json.dumps(ax_cfg), encoding="utf-8"
        )

    def test_stampLayerAMarkdown_epochs(self) -> None:
        """Stamp H1 metadata idempotently and delegate sanitizer helpers."""
        hook = corpus.CorpusLayerPostHook
        self.assertEqual(
            hook.scrubScalarText("`Wade Martin Holst`"), "Wade Holst"
        )
        a1 = hook.stampLayerAMarkdown(
            "# Analysis\n\nBody.\n", epoch=1, prompt_sha12="111122223333"
        )
        a2 = hook.stampLayerAMarkdown(
            a1, epoch=2, prompt_sha12="aaaabbbbcccc"
        )
        self.assertEqual(a2.count("layer_a_epoch:"), 1)
        self.assertTrue(
            "- layer_a_epoch: 2\n- prompt_sha12: aaaabbbbcccc" in a2,
            self._diag(a2, "layer_a_epoch: 2"),
        )

        b1 = hook.stampLayerBMarkdown(
            "# Details\n\nBody.\n",
            project_version=11,
            epoch=1,
            prompt_sha12="123456123456",
        )
        b2 = hook.stampLayerBMarkdown(
            b1, project_version=12, epoch=2, prompt_sha12="abcdefabcdef"
        )
        self.assertEqual(b2.count("project_version:"), 1)
        self.assertEqual(b2.count("layer_b_epoch:"), 1)
        self.assertTrue(
            "- project_version: 12\n- layer_b_epoch: 2" in b2,
            self._diag(b2, "project_version: 12"),
        )

    def test_runLayerAHook_legacy(self) -> None:
        """Promote legacy summary.md, rotate epochs, and emit qs summary.md."""
        hook = corpus.CorpusLayerPostHook
        root = self._cls_root / "layer_a_legacy"
        self._initWorkspace(root)

        m_dir = root / "hcip" / "data" / "audio" / "meetings" / "20261210_legacy"
        m_dir.mkdir(parents=True, exist_ok=True)
        sm_leg_rel = "hcip/data/audio/meetings/20261210_legacy/summary.md"
        (root / sm_leg_rel).write_text(
            "# Forensic Analysis: Legacy Call\n\n- layer_a_epoch: 1\n\n"
            "Summary body.\n\n[RECORDS_JSONL]\n"
            '{"kind":"FACT","topic":"chp","fact":"2 MW"}\n[/RECORDS_JSONL]\n',
            encoding="utf-8",
        )
        r_leg = hook.runLayerAHook(
            root, {"verified_files": [sm_leg_rel], "layer_a_epoch": 2}
        )
        self.assertTrue(r_leg["ok"])
        self.assertTrue((m_dir / "analysis.md").is_file())
        self.assertFalse((m_dir / "summary.md").exists())
        self.assertTrue((m_dir / "_legacy_archive").is_dir())
        an_txt = (m_dir / "analysis.md").read_text(encoding="utf-8")
        self.assertTrue(
            "- layer_a_epoch: 2" in an_txt,
            self._diag(an_txt, "- layer_a_epoch: 2"),
        )

        q_dir = root / "qs" / "data" / "analysis" / "chat_001"
        q_dir.mkdir(parents=True, exist_ok=True)
        an_q_rel = "qs/data/analysis/chat_001/analysis.md"
        long_prose = (
            "Key architectural finding across off-grid DC microgrids. " * 90
        ).strip()
        (root / an_q_rel).write_text(
            f"# Forensic Analysis: Chat 001\n\n## Overview\n\n{long_prose}\n\n"
            "[RECORDS_JSONL]\n"
            '{"kind":"MEM","title":"DC Bus","summary":"24V architecture"}\n'
            "[/RECORDS_JSONL]\n",
            encoding="utf-8",
        )
        r_pf = hook.runLayerAHook(root, {"verified_files": [an_q_rel]})
        self.assertTrue(r_pf["ok"])
        sm_q = q_dir / "summary.md"
        self.assertTrue(sm_q.is_file())
        sm_txt = sm_q.read_text(encoding="utf-8")
        self.assertLessEqual(len(sm_txt), 3500)
        self.assertIsNone(hook.verifyZeroJsonlSummary(sm_txt))

    def test_runLayerBHook_rotation(self) -> None:
        """Rotate _v11 details, stamp v12, and build conversation.md + HTML."""
        hook = corpus.CorpusLayerPostHook
        root = self._cls_root / "layer_b_rot"
        self._initWorkspace(root)
        item_dir = (
            root / "hcip" / "data" / "audio" / "meetings" / "20261211_adfarm"
        )
        item_dir.mkdir(parents=True, exist_ok=True)
        (item_dir / "transcript.md").write_text(
            "[" + "00:10] Wade Holst: Reviewing outreach collateral.\n",
            encoding="utf-8",
        )
        (item_dir / "analysis.md").write_text(
            "# Forensic Analysis\n\n- layer_a_epoch: 1\n\nTimeless ledger.\n",
            encoding="utf-8",
        )
        (item_dir / "details_v11.md").write_text(
            "# Old v11 Details\n\nSuperseded v11 file.\n", encoding="utf-8"
        )
        sm_rel = "hcip/data/audio/meetings/20261211_adfarm/summary.md"
        dt_rel = "hcip/data/audio/meetings/20261211_adfarm/details.md"
        (root / sm_rel).write_text(
            "# Executive Brief: AdFarm Review\n\nConcise `zero` JSONL.\n",
            encoding="utf-8",
        )
        (root / dt_rel).write_text(
            "# Baseline Reconciliation\n\nDetailed v12 delta.\n\n"
            "[RECORDS_JSONL]\n"
            '{"kind":"ACTION","topic":"outreach","owner":"Wade Martin Holst"}\n'
            "[/RECORDS_JSONL]\n\n"
            "[QA_INDEX]\n"
            '[{"question":"Milestone date?","answer":"January 16, 2027"}]\n'
            "[/QA_INDEX]\n",
            encoding="utf-8",
        )

        res = hook.runLayerBHook(
            root,
            {
                "verified_files": [sm_rel, dt_rel],
                "project_version": 12,
                "layer_b_epoch": 1,
                "prompt": "Synthesize Layer B v12.",
            },
        )
        self.assertTrue(res["ok"])
        self.assertFalse((item_dir / "details_v11.md").exists())
        self.assertTrue(
            (item_dir / "_legacy_archive" / "details_v11.md").is_file()
        )
        dt_after = (root / dt_rel).read_text(encoding="utf-8")
        self.assertTrue(
            "- project_version: 12" in dt_after,
            self._diag(dt_after, "- project_version: 12"),
        )
        self.assertTrue(
            "Wade Martin Holst" not in dt_after,
            self._diag(dt_after, "Wade Martin Holst", False),
        )
        conv_md = item_dir / "conversation.md"
        conv_html = item_dir / "conversation.html"
        self.assertTrue(conv_md.is_file() and not conv_md.is_symlink())
        self.assertTrue(conv_html.is_file())
        html_buf = conv_html.read_text(encoding="utf-8")
        det_tag = "\x3c" + "details"
        self.assertTrue(det_tag in html_buf, self._diag(html_buf, det_tag))

    def test_runLayerBHook_jsonl(self) -> None:
        """Return 422 when Layer-B summary.md contains leaked JSONL blocks."""
        hook = corpus.CorpusLayerPostHook
        root = self._cls_root / "layer_b_jsonl"
        self._initWorkspace(root)
        item_dir = root / "hcip" / "data" / "audio" / "meetings" / "20261211_bad"
        item_dir.mkdir(parents=True, exist_ok=True)
        sm_rel = "hcip/data/audio/meetings/20261211_bad/summary.md"
        dt_rel = "hcip/data/audio/meetings/20261211_bad/details.md"
        (root / sm_rel).write_text(
            "# Summary\n\n[RECORDS_JSONL]\n[/RECORDS_JSONL]\n",
            encoding="utf-8",
        )
        (root / dt_rel).write_text("# Details\n\nBody.\n", encoding="utf-8")
        res = hook.runLayerBHook(root, {"verified_files": [sm_rel, dt_rel]})
        self.assertFalse(res["ok"])
        self.assertEqual(res["status_code"], 422)

    def test_runLayerAHook_chain(self) -> None:
        """Auto-enqueue Layer-B wave after Layer-A hook completes."""
        hook = corpus.CorpusLayerPostHook
        root = self._cls_root / "layer_a_chain"
        self._initWorkspace(root)
        hd = root / "hcip" / "data"
        (hd / "spec" / "compiled").mkdir(parents=True, exist_ok=True)
        (hd / "finance").mkdir(parents=True, exist_ok=True)
        (hd / "spec" / "compiled" / "llm.md").write_text("# Spec\n", encoding="utf-8")
        (hd / "finance" / "bom.json").write_text('{"v":12}\n', encoding="utf-8")
        m_dir = hd / "audio" / "meetings" / "20261214_chain"
        m_dir.mkdir(parents=True, exist_ok=True)
        (m_dir / "transcript.md").write_text(
            "[" + "00:10] Wade Holst: Microgrid review.\n", encoding="utf-8"
        )

        posted = []
        paths = core.AudioxWorkspacePaths(
            projects_root=root, domain_project="hcip"
        )
        chainer = corpus.MeetingPipelineChainer(paths=paths)
        chainer.startPipeline(
            http_post_fn=lambda u, b, h: (posted.append(dict(b)) or {"ok": True})
        )
        self.assertEqual(len(posted), 1)

        an_rel = "hcip/data/audio/meetings/20261214_chain/analysis.md"
        (root / an_rel).write_text(
            "# Forensic Analysis\n\n" + ("Verified Layer-A prose. " * 12),
            encoding="utf-8",
        )
        r_a = hook.runLayerAHook(
            root,
            {
                "verified_files": [an_rel],
                "http_post_fn": lambda u, b, h: (
                    posted.append(dict(b)) or {"ok": True}
                ),
            },
        )
        self.assertTrue(r_a["ok"])
        self.assertTrue(r_a["pipeline_chain"]["chained"])
        self.assertEqual(len(posted), 2)


if __name__ == "__main__":
    unittest.main()
