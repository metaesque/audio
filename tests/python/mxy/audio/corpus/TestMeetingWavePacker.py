#!/usr/bin/env python3
"""Unit tests for mxy.audio.corpus.MeetingWavePacker."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
AUDIOX_ROOT = Path(__file__).resolve().parents[5]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    AUDIOX_ROOT / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core, corpus  # AudioxWorkspacePaths, MeetingWavePacker  # noqa: E402


class TestMeetingWavePacker(unittest.TestCase):
    """Verify Layer-A/B wave packing, schema context, and <=650-char prompts."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    @staticmethod
    def _makePaths(root: Path) -> core.AudioxWorkspacePaths:
        """Create synthetic audiox, governance, rubric, and hcip fixtures."""
        for proj in ("audio", "hcip", "config"):
            for sub in ("bin", "data", "docs", "lib", "tests"):
                (root / proj / sub).mkdir(parents=True, exist_ok=True)
        for rel, text in (
            ("AGENTS.md", "# Root Agents\n"),
            ("audio/docs/AGENTS.md", "# Audio Agents\n"),
            ("config/prompts/profiles/gemini_web.md", "# Profile\n"),
            ("config/prompts/corpus_recording_synthesis_v28.md", "# Rubric\n"),
            ("config/prompts/snippets/schema_records_jsonl_9kind.md", "# 9K\n"),
            ("config/prompts/snippets/schema_person_mem_story.md", "# PMS\n"),
            ("config/prompts/snippets/schema_topics_default_24.md", "# 24T\n"),
            ("config/prompts/snippets/schema_qa_and_gems_index.md", "# QA\n"),
        ):
            dest = root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text, encoding="utf-8")
        hd = root / "hcip" / "data"
        (hd / "spec" / "compiled").mkdir(parents=True, exist_ok=True)
        (hd / "finance").mkdir(parents=True, exist_ok=True)
        (hd / "audio" / "meetings").mkdir(parents=True, exist_ok=True)
        (hd / "audio" / "hcip_primer.md").write_text("# Primer\n", encoding="utf-8")
        (hd / "spec" / "compiled" / "llm.md").write_text("# Spec\n", encoding="utf-8")
        (hd / "finance" / "bom.json").write_text('{"v":12}\n', encoding="utf-8")
        return core.AudioxWorkspacePaths(projects_root=root, domain_project="hcip")

    def test_resolvePhaseContextFiles_isolation(self) -> None:
        """Attach governance/rubrics on both phases while isolating Layer A."""
        with tempfile.TemporaryDirectory() as tmp:
            paths = self._makePaths(Path(tmp).resolve())
            packer = corpus.MeetingWavePacker(paths=paths)
            la_ctx = packer.resolvePhaseContextFiles("hcip", "layer_a")
            lb_ctx = packer.resolve_phase_context_files("hcip", "layer_b")
            shared = (
                "AGENTS.md",
                "config/prompts/profiles/gemini_web.md",
                "audio/docs/AGENTS.md",
                "config/prompts/corpus_recording_synthesis_v28.md",
                "config/prompts/snippets/schema_records_jsonl_9kind.md",
                "config/prompts/snippets/schema_person_mem_story.md",
                "config/prompts/snippets/schema_topics_default_24.md",
            )
            for rel in shared:
                self.assertTrue(rel in la_ctx, f"Missing {rel!r} in Layer-A")
                self.assertTrue(rel in lb_ctx, f"Missing {rel!r} in Layer-B")
            self.assertTrue("hcip/data/audio/hcip_primer.md" in la_ctx)
            self.assertFalse("hcip/data/audio/hcip_primer.md" in lb_ctx)
            self.assertFalse("hcip/data/spec/compiled/llm.md" in la_ctx)
            self.assertFalse("hcip/data/finance/bom.json" in la_ctx)
            self.assertFalse(
                "config/prompts/snippets/schema_qa_and_gems_index.md" in la_ctx
            )
            self.assertTrue(
                "config/prompts/snippets/schema_qa_and_gems_index.md" in lb_ctx
            )
            self.assertTrue("hcip/data/spec/compiled/llm.md" in lb_ctx)
            self.assertTrue("hcip/data/finance/bom.json" in lb_ctx)

    def test_buildSynthesisPrompt_bounds(self) -> None:
        """Keep Layer-A/B prompts <=650 chars with verbatim targets and no slicing."""
        packer_cls = corpus.MeetingWavePacker
        item = "20261102-1911-MarkEvanSpeaker-ExtendedTitleForLengthCheck"
        item_rel = f"hcip/data/audio/meetings/{item}"
        la_pack = "hcip/data/audio/sprint_waves/meetings_layer_a_pack_w01.md"
        lb_pack = "hcip/data/audio/sprint_waves/meetings_layer_b_pack_w01.md"

        la_files, la_prompt = packer_cls.buildSynthesisPrompt(
            "layer_a", item, item_rel, la_pack, 12, projects_root=PROJECTS_ROOT
        )
        self.assertEqual(la_files, [f"{item_rel}/analysis.md"])
        self.assertLessEqual(len(la_prompt), packer_cls.MAX_BATCH_PROMPT_CHARS)
        self.assertTrue(
            f"[FILE:{la_files[0]}]" in la_prompt,
            self._diag(la_prompt, f"[FILE:{la_files[0]}]"),
        )
        self.assertTrue("\x60" not in la_prompt, self._diag(la_prompt, "\x60", False))
        self.assertTrue(
            "\u2014" not in la_prompt, self._diag(la_prompt, "\u2014", False)
        )
        self.assertTrue(
            "context.prop" not in la_prompt,
            self._diag(la_prompt, "context.prop", False),
        )

        lb_files, lb_prompt = packer_cls.buildSynthesisPrompt(
            "layer_b", item, item_rel, lb_pack, 12, projects_root=PROJECTS_ROOT
        )
        self.assertEqual(
            lb_files, [f"{item_rel}/summary.md", f"{item_rel}/details.md"]
        )
        self.assertLessEqual(len(lb_prompt), packer_cls.MAX_BATCH_PROMPT_CHARS)
        for rel in lb_files:
            self.assertTrue(
                f"[FILE:{rel}]" in lb_prompt,
                self._diag(lb_prompt, f"[FILE:{rel}]"),
            )
        self.assertTrue("\x60" not in lb_prompt, self._diag(lb_prompt, "\x60", False))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            pdir = root / "config" / "prompts"
            pdir.mkdir(parents=True, exist_ok=True)
            (pdir / "corpus_wave_layer_a.md").write_text(
                ("Verbose rubric instruction sentence. " * 25)
                + "Emit [FILE:{{TARGET_DIR}}/analysis.md].\n",
                encoding="utf-8",
            )
            fb_files, fb_prompt = packer_cls.buildSynthesisPrompt(
                "layer_a", item, item_rel, la_pack, 12, projects_root=root
            )
            self.assertEqual(fb_files, [f"{item_rel}/analysis.md"])
            self.assertLessEqual(len(fb_prompt), packer_cls.MAX_BATCH_PROMPT_CHARS)
            self.assertTrue(
                f"[FILE:{fb_files[0]}]" in fb_prompt,
                self._diag(fb_prompt, f"[FILE:{fb_files[0]}]"),
            )

    def test_compactSourceForBudget_jsonl(self) -> None:
        """Preserve trailing RECORDS_JSONL verbatim when prose is compacted."""
        raw = (
            "# Forensic Analysis\n\n"
            + ("Long narrative sentence for microgrid testing.\n" * 120)
            + "\n[RECORDS_JSONL]\n"
            + '{"kind":"DECISION","topic":"chp_and_fuel","summary":"2 MW"}\n'
            + "[/RECORDS_JSONL]\n"
        )
        out = corpus.MeetingWavePacker.compactSourceForBudget(raw, 2000)
        self.assertLessEqual(len(out.encode("utf-8")), 2200)
        self.assertTrue(
            '"summary":"2 MW"' in out, self._diag(out, '"summary":"2 MW"')
        )

    def test_packPhaseWaves_batchCap(self) -> None:
        """Split 8 meetings into <=6-batch 4-Neon waves with ax_ctx pack_name."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._makePaths(root)
            ax = root / "hcip" / "data" / "audio"
            dirs = []
            for idx in range(1, 9):
                d = ax / "meetings" / f"2026120{idx}-1000-Call{idx}"
                d.mkdir(parents=True, exist_ok=True)
                (d / "transcript.md").write_text(
                    "[" + "00:10] Wade Holst: Call transcript.\n",
                    encoding="utf-8",
                )
                dirs.append(d)
            packer = corpus.MeetingWavePacker(paths=paths)
            outs = []
            waves = packer.packPhaseWaves(
                "hcip", ax, "layer_a", dirs, 0, 12, False, outs
            )
            self.assertEqual(len(waves), 2)
            self.assertEqual(waves[0]["batch_count"], 6)
            self.assertEqual(waves[1]["batch_count"], 2)
            self.assertEqual(waves[0]["pack_name"], "ax_ctx_hcipla01.txt")
            for w in waves:
                self.assertLessEqual(len(w["pack_name"]), 20)
                self.assertLess(w["induced_context_bytes"], 600_000)
                self.assertEqual(w["tier"], "standard")
                self.assertEqual(w["model"], "4 Neon")
                self.assertEqual(w["gear"], "HIGH")
                self.assertEqual(w["manifest"]["model"], "4 Neon")
                self.assertTrue("AGENTS.md" in w["manifest"]["context_files"])

    def test_resolveSynthesisTierSpec_override(self) -> None:
        """Resolve tier defaults, frontier, custom model, and effort-only."""
        packer_cls = corpus.MeetingWavePacker
        std = packer_cls.resolveSynthesisTierSpec()
        self.assertEqual(
            std, {"tier": "standard", "model": "4 Neon", "gear": "HIGH"}
        )
        fr = packer_cls.resolve_synthesis_tier_spec("frontier")
        self.assertEqual(
            fr, {"tier": "frontier", "model": "4 Carbon", "gear": "HIGH"}
        )
        eff = packer_cls.resolveSynthesisTierSpec("standard", model="effort-only")
        self.assertEqual(
            eff, {"tier": "standard", "model": "", "gear": "HIGH"}
        )
        with self.assertRaises(ValueError):
            packer_cls.resolveSynthesisTierSpec("invalid-tier")

    def test_writeSynthesisWave_effortOnly(self) -> None:
        """Omit model on synthesis manifest and batches in effort-only mode."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._makePaths(root)
            ax = root / "hcip" / "data" / "audio"
            d = ax / "meetings" / "20261209-1000-EffortCall"
            d.mkdir(parents=True, exist_ok=True)
            (d / "transcript.md").write_text(
                "[" + "00:10] Wade Holst: Effort check.\n", encoding="utf-8"
            )
            (d / "analysis.md").write_text(
                "# Forensic Analysis\n\n- layer_a_epoch: 1\n\n" + ("Body. " * 25),
                encoding="utf-8",
            )
            packer = corpus.MeetingWavePacker(paths=paths)
            outs = []
            waves = packer.packPhaseWaves(
                "hcip",
                ax,
                "layer_b",
                [d],
                0,
                12,
                False,
                outs,
                tier="frontier",
                model="effort-only",
            )
            self.assertEqual(len(waves), 1)
            w = waves[0]
            self.assertEqual(w["tier"], "frontier")
            self.assertEqual(w["model"], "")
            self.assertEqual(w["gear"], "HIGH")
            self.assertEqual(w["pack_name"], "ax_ctx_hciplb01.txt")
            sprint_txt = (root / w["sprint_file_rel"]).read_text(encoding="utf-8")
            parsed = json.loads(
                sprint_txt.split("[SPRINT]\n", 1)[1].rsplit("\n[/SPRINT]", 1)[0]
            )
            self.assertFalse("model" in parsed)
            self.assertFalse("model" in parsed["batches"][0])
            self.assertEqual(parsed["batches"][0]["gear"], "HIGH")

    def test_wrapTranscribeWaves_effortOnly(self) -> None:
        """Preserve empty effort-only model without clobbering to 4 Neon."""
        with tempfile.TemporaryDirectory() as tmp:
            paths = self._makePaths(Path(tmp).resolve())
            packer = corpus.MeetingWavePacker(paths=paths)
            cw = {
                "sprint_id": "ax-mt-tr-w01",
                "pack_name": "ax_po_legacy.txt",
                "tier": "mechanical",
                "model": "",
                "gear": "MED",
                "item_dir_rel": "hcip/data/audio/meetings/20261210-1215-Joey",
                "sprint_file_rel": "hcip/data/audio/sprint_waves/w01.txt",
                "manifest": {
                    "sprint_id": "ax-mt-tr-w01",
                    "tier": "mechanical",
                    "context_files": [],
                    "batches": [
                        {
                            "id": "p01-of-01",
                            "gear": "MED",
                            "expected_files": ["hcip/data/audio/meetings/p1.md"],
                            "prompt": "[MED] Transcribe.",
                        }
                    ],
                },
            }
            wrapped = packer.wrapTranscribeWaves([cw])
            self.assertEqual(len(wrapped), 1)
            self.assertEqual(wrapped[0]["model"], "")
            self.assertEqual(wrapped[0]["pack_name"], "ax_ctx_joey01.txt")
            self.assertFalse("model" in wrapped[0]["manifest"])
            self.assertFalse("model" in wrapped[0]["manifest"]["batches"][0])

    def test_wrapTranscribeWaves_gear(self) -> None:
        """Propagate HIGH/LOW gear overrides onto wrapped wave and batches."""
        with tempfile.TemporaryDirectory() as tmp:
            paths = self._makePaths(Path(tmp).resolve())
            packer = corpus.MeetingWavePacker(paths=paths)
            cw = {
                "sprint_id": "ax-mt-tr-w01",
                "pack_name": "ax_ctx_joey01.txt",
                "tier": "mechanical",
                "model": "4 Neon",
                "gear": "MED",
                "item_dir_rel": "hcip/data/audio/meetings/20261210-1215-Joey",
                "sprint_file_rel": "hcip/data/audio/sprint_waves/w01.txt",
                "manifest": {
                    "sprint_id": "ax-mt-tr-w01",
                    "tier": "mechanical",
                    "context_files": [],
                    "batches": [
                        {
                            "id": "p01-of-01",
                            "gear": "MED",
                            "expected_files": ["hcip/data/audio/meetings/p1.md"],
                            "prompt": "/neon high\nTranscribe.",
                        }
                    ],
                },
            }
            hi = packer.wrapTranscribeWaves([cw], gear="HIGH")
            self.assertEqual(hi[0]["gear"], "HIGH")
            self.assertEqual(hi[0]["manifest"]["gear"], "HIGH")
            self.assertEqual(hi[0]["manifest"]["batches"][0]["gear"], "HIGH")
            lo = packer.wrapTranscribeWaves([cw], gear="low")
            self.assertEqual(lo[0]["gear"], "LOW")
            with self.assertRaises(ValueError):
                packer.wrapTranscribeWaves([cw], gear="XHIGH")

    def test_inspectMeetingItems_excluded(self) -> None:
        """Filter exclude_items from meeting stage scan and wave queues."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._makePaths(root)
            ax = root / "hcip" / "data" / "audio"
            (ax / "audiox_project.json").write_text(
                '{"projectId":"hcip","exclude_items":["20261205-1440-Baby-Shower"]}\n',
                encoding="utf-8",
            )
            skip_d = ax / "meetings" / "20261205-1440-Baby-Shower"
            keep_d = ax / "meetings" / "20261208-1338-Dell-Symposium1"
            for item_d in (skip_d, keep_d):
                item_d.mkdir(parents=True, exist_ok=True)
                (item_d / "original.m4a").write_bytes(b"raw-m4a")

            packer = corpus.MeetingWavePacker(paths=paths)
            scan = packer.inspectMeetingItems("hcip", ["meetings"])
            self.assertEqual(scan["excluded_count"], 1)
            self.assertEqual([it["item_name"] for it in scan["items"]], [keep_d.name])


if __name__ == "__main__":
    unittest.main()
