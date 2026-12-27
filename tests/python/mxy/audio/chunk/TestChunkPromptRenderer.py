"""Unit tests for mxy.audio.chunk.ChunkPromptRenderer."""

from pathlib import Path
import re
import sys
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    Path(__file__).resolve().parents[5] / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import chunk  # ChunkPromptRenderer  # noqa: E402


class TestChunkPromptRenderer(unittest.TestCase):
    """Verify ax_ctx_<slug8>.txt names, [00:00] checkpoints, and prompts."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_formatContextPackName_bounds(self) -> None:
        """Emit deterministic <=20-char ax_ctx_<slug8>.txt pack filenames."""
        ren = chunk.ChunkPromptRenderer
        p1 = ren.formatContextPackName("20261210-1215-Joey-Lunch", wave_num=1)
        self.assertEqual(p1, "ax_ctx_joeylu01.txt")
        self.assertLessEqual(len(p1), 20)
        self.assertIsNotNone(re.match(r"^ax_ctx_[a-z0-9]{1,8}\.txt$", p1))

        p2 = ren.formatContextPackName("20261102-1911-MarkEvanSpeaker")
        self.assertEqual(p2, "ax_ctx_markevan.txt")
        self.assertLessEqual(len(p2), 20)

        fallback = ren.formatContextPackName("20261217-0200---")
        self.assertLessEqual(len(fallback), 20)
        self.assertTrue(fallback.startswith("ax_ctx_"))

    def test_normalizeModelOption_modes(self) -> None:
        """Keep default on None, return empty on effort-only, or keep label."""
        ren = chunk.ChunkPromptRenderer
        self.assertEqual(ren.normalizeModelOption(None, "4 Neon"), "4 Neon")
        self.assertEqual(ren.normalizeModelOption("effort-only", "4 Neon"), "")
        self.assertEqual(ren.normalizeModelOption("EFFORT_ONLY", "4 Neon"), "")
        self.assertEqual(ren.normalizeModelOption("   ", "4 Neon"), "")
        self.assertEqual(
            ren.normalizeModelOption("4 Carbon", "4 Neon"), "4 Carbon"
        )

    def test_normalizeGearOption_modes(self) -> None:
        """Normalize LOW/MED/HIGH transcription gears and reject invalid values."""
        ren = chunk.ChunkPromptRenderer
        self.assertEqual(ren.normalizeGearOption(None), "MED")
        self.assertEqual(ren.normalizeGearOption("", default_gear="HIGH"), "HIGH")
        self.assertEqual(ren.normalizeGearOption("low"), "LOW")
        self.assertEqual(ren.normalizeGearOption("medium"), "MED")
        self.assertEqual(ren.normalizeGearOption(" high "), "HIGH")
        with self.assertRaises(ValueError):
            ren.normalizeGearOption("XHIGH")

    def test_formatSlashHeader_models(self) -> None:
        """Map closed models and gears to line-1 slash headers or empty."""
        ren = chunk.ChunkPromptRenderer
        self.assertEqual(ren.formatSlashHeader("4 Neon", "MED"), "/neon med")
        self.assertEqual(ren.formatSlashHeader("4 Carbon", "HIGH"), "/carbon high")
        self.assertEqual(ren.formatSlashHeader("4 Hydrogen", "LOW"), "/hydrogen low")
        self.assertEqual(ren.formatSlashHeader("4 Argon", "XHIGH"), "/argon xhigh")
        self.assertEqual(ren.formatSlashHeader("Auto", "NONE"), "/auto none")
        self.assertEqual(ren.formatSlashHeader("neon", "MEDIUM"), "/neon med")
        self.assertEqual(ren.formatSlashHeader("effort-only", "MED"), "")
        self.assertEqual(ren.formatSlashHeader("", "MED"), "")
        self.assertEqual(ren.formatSlashHeader(None, "MED"), "")

    def test_computeClipCheckpoints_duration(self) -> None:
        """Prefer verified duration_sec over nominal start/end window span."""
        ren = chunk.ChunkPromptRenderer
        pts = ren.computeClipCheckpoints(1800.0, 3600.0, duration_sec=600.0)
        self.assertEqual(pts[-1], "[" + "10:00]")
        self.assertEqual(pts[2], "[" + "05:00]")

    def test_computeClipCheckpoints_partTwo(self) -> None:
        """Start part 2 checkpoints at [00:00] and roll >60m clips to HH:MM:SS."""
        ren = chunk.ChunkPromptRenderer
        pts = ren.computeClipCheckpoints(1800.0, 3600.0)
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
        long_pts = ren.computeClipCheckpoints(0.0, 4200.0)
        self.assertEqual(long_pts[-1], "[" + "01:10:00]")

    def test_selectCarryUtterances_intact(self) -> None:
        """Keep final 3 complete utterances without mid-word slicing or slashes."""
        ren = chunk.ChunkPromptRenderer
        raw_tails = [
            "[" + "28:10] **Wade Holst:** First turn dropped from 3-turn tail.",
            "[" + "29:15] **Mark Speaker:** Second turn stays completely intact "
            "beyond fifty five characters without slicing.",
            "[" + "29:40] Wade Holst: Third complete utterance at boundary.",
            "[" + "29:58] **Mark Speaker**: Fourth final complete utterance.",
        ]
        selected = ren.selectCarryUtterances(raw_tails)
        self.assertEqual(len(selected), 3)
        self.assertTrue(
            selected[0].endswith("without slicing."), selected[0][:120]
        )
        self.assertTrue("**" not in selected[0], selected[0][:120])
        self.assertEqual(
            selected[-1],
            "[" + "29:58] Mark Speaker: Fourth final complete utterance.",
        )

    def test_buildChunkPrompt_structured(self) -> None:
        """Render multi-line prompt with clean slash header, [00:00], and tail."""
        ren = chunk.ChunkPromptRenderer
        meta = {
            "part_index": 2,
            "total_parts": 3,
            "start_sec": 1800.0,
            "end_sec": 3600.0,
            "filename": "part02_of_03_00h30m00s_to_01h00m00s.m4a",
        }
        carry = {
            "speakers": ["Wade Holst", "Mark Speaker"],
            "tail_lines": [
                "[" + "29:42] **Wade Holst:** Let us verify the behind-the-meter "
                "interconnect tariff schedule before filing.",
                "[" + "29:56] **Mark Speaker:** Agreed, we can walk through the "
                "AER timeline right now.",
            ],
        }
        target_rel = (
            "hcip/data/audio/meetings/20261210-1215-Joey/"
            "part02_of_03_00h30m00s_to_01h00m00s.md"
        )
        prompt = ren.buildChunkPrompt(
            chunk_meta=meta,
            target_md_rel=target_rel,
            restaurant_active=True,
            prev_carry=carry,
            context_pack_name="ax_ctx_joey01.txt",
        )
        self.assertGreaterEqual(len(prompt.splitlines()), 5)
        self.assertTrue("\x60" not in prompt, self._diag(prompt, "\x60", False))
        self.assertTrue(" / " not in prompt, self._diag(prompt, " / ", False))
        self.assertTrue(
            "[MED]" not in prompt, self._diag(prompt, "[MED]", False)
        )
        self.assertTrue(
            ("[" + "60:00]") not in prompt,
            self._diag(prompt, "[" + "60:00]", False),
        )
        for needle in (
            "/neon med\nTranscribe attached audio",
            "ax_ctx_joey01.txt",
            "starting at [" + "00:00]",
            "before filing.",
            "AER timeline right now.",
            f"[FILE:{target_rel}]",
            f"[/FILE:{target_rel}]",
        ):
            self.assertTrue(needle in prompt, self._diag(prompt, needle))

    def test_buildChunkPrompt_slash(self) -> None:
        """Omit redundant bracket gear when slash header emits; keep effort-only."""
        ren = chunk.ChunkPromptRenderer
        meta = {
            "part_index": 1,
            "total_parts": 2,
            "start_sec": 0.0,
            "end_sec": 1800.0,
            "duration_sec": 900.0,
            "filename": "part01_of_02_00h00m00s_to_00h30m00s.m4a",
        }
        rel = "hcip/data/audio/meetings/m1/part01_of_02_00h00m00s_to_00h30m00s.md"
        p_def = ren.buildChunkPrompt(chunk_meta=meta, target_md_rel=rel)
        self.assertTrue(
            p_def.startswith("/neon med\nTranscribe "),
            self._diag(p_def, "/neon med\nTranscribe "),
        )
        self.assertTrue("[MED]" not in p_def, self._diag(p_def, "[MED]", False))
        self.assertTrue(("[" + "15:00]") in p_def, self._diag(p_def, "[" + "15:00]"))

        p_high = ren.buildChunkPrompt(
            chunk_meta=meta, target_md_rel=rel, gear="HIGH"
        )
        self.assertTrue(
            p_high.startswith("/neon high\nTranscribe "),
            self._diag(p_high, "/neon high\nTranscribe "),
        )
        self.assertTrue("[HIGH]" not in p_high, self._diag(p_high, "[HIGH]", False))

        p_carb = ren.buildChunkPrompt(
            chunk_meta=meta, target_md_rel=rel, gear="HIGH", model="4 Carbon"
        )
        self.assertTrue(
            p_carb.startswith("/carbon high\nTranscribe "),
            self._diag(p_carb, "/carbon high\nTranscribe "),
        )
        self.assertTrue("[HIGH]" not in p_carb, self._diag(p_carb, "[HIGH]", False))

        p_eff = ren.buildChunkPrompt(
            chunk_meta=meta, target_md_rel=rel, model="effort-only"
        )
        self.assertTrue(p_eff.startswith("[MED] "), self._diag(p_eff, "[MED] "))
        self.assertFalse(p_eff.startswith("/"))

    def test_renderWaveBrief_sections(self) -> None:
        """Render zero-backtick wave brief referencing ax_ctx_<slug8>.txt."""
        ren = chunk.ChunkPromptRenderer
        brief = ren.renderWaveBrief(
            item_name="20261210-1215-Joey",
            context_text="Participants: Wade Holst, Mark Speaker",
            vocab_list=["Venlo", "Metaxy Research Inc."],
            primer_text="HCIP behind-the-meter microgrid.",
            noun_hints=["Travers Dam"],
            schedule_lines=["", "## Schedule", "- Part 01/02"],
            any_restaurant=True,
            context_pack_name="ax_ctx_joey01.txt",
        )
        self.assertTrue("\x60" not in brief, self._diag(brief, "\x60", False))
        for needle in (
            "ax_ctx_joey01.txt",
            "Foreground Restaurant Filtering Law",
            "Venlo",
            "Travers Dam",
        ):
            self.assertTrue(needle in brief, self._diag(brief, needle))


if __name__ == "__main__":
    unittest.main()
