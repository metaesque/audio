"""Unit tests for mxy.audio.render.ConversationMarkdownParser."""

from pathlib import Path
import sys
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    Path(__file__).resolve().parents[5] / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import render  # ConversationMarkdownParser  # noqa: E402


class TestConversationMarkdownParser(unittest.TestCase):
    """Verify timestamp resolution, backtick stripping, and block lexing."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_parseTimestampSeconds_nearest(self) -> None:
        """Parse MM:SS and HH:MM:SS timestamps and locate nearest turns."""
        parser = render.ConversationMarkdownParser
        self.assertEqual(parser.parseTimestampSeconds("15:11"), 911)
        self.assertEqual(parser.parse_timestamp_seconds("01:02:05"), 3725)
        self.assertIsNone(parser.resolveNearestTurnSecond(911, ()))
        self.assertEqual(
            parser.resolveNearestTurnSecond(911, [0, 894, 919]), 894
        )
        self.assertEqual(
            parser.resolve_nearest_turn_second(10, [30, 60]), 30
        )

    def test_stripSingleMatchedBackticks(self) -> None:
        """Strip matched single backticks while preserving double backticks."""
        parser = render.ConversationMarkdownParser
        raw = "Keep \x60\x60double_code\x60\x60 and strip \x60single_tick\x60."
        out = parser.stripSingleMatchedBackticks(raw)
        self.assertTrue(
            "\x60\x60double_code\x60\x60" in out,
            self._diag(out, "\x60\x60double_code\x60\x60"),
        )
        self.assertTrue("single_tick" in out, self._diag(out, "single_tick"))
        self.assertTrue(
            "\x60single_tick\x60" not in out,
            self._diag(out, "\x60single_tick\x60", False),
        )

    def test_splitTableRow_pipes(self) -> None:
        """Keep pipes inside backticks and escaped pipes inside cells."""
        parser = render.ConversationMarkdownParser
        cells = parser.splitTableRow(
            "| \x60BESS\x60 | \x60[2026-11-21 | Garth | 15:11]\x60 | A \\| B |"
        )
        self.assertEqual(len(cells), 3)
        self.assertEqual(cells[0], "\x60BESS\x60")
        self.assertTrue(
            "Garth | 15:11" in cells[1], self._diag(cells[1], "Garth | 15:11")
        )
        self.assertEqual(cells[2], "A | B")

    def test_parseMarkdownBlocks_blocks(self) -> None:
        """Parse frontmatter, lists, tables, fences, dividers, and turns."""
        parser = render.ConversationMarkdownParser
        t0 = "[" + "00:00] [Ambient footsteps]"
        t1 = "[" + "14:54] **Wade Holst:** Battery is \x6020 MWh\x60."
        t2 = "[" + "15:19] **Garth Bluekens:** Confirmed."
        fenced_tx = (
            "\x60\x60\x60text\n"
            + "["
            + "00:05] **Todd Holst:** Fenced turn.\n"
            + "\x60\x60\x60"
        )
        md = "\n".join([
            "---",
            'video_id: "LeSIe50WfLI"',
            "version: 12",
            "---",
            "",
            "\x3c!-- hidden comment --\x3e",
            "# Section One",
            "",
            "* Bullet A",
            "  1. Nested Ordered",
            "",
            "> Quoted highlight",
            "",
            "---",
            "",
            "Paragraph after kept divider.",
            "",
            "| ColL | ColC | ColR |",
            "| :--- | :---: | ---: |",
            "| a | b | 42 |",
            "",
            "\x60\x60\x60python",
            "x = 1",
            "\x60\x60\x60",
            "",
            fenced_tx,
            "",
            "---",
            "",
            "# Verbatim Transcript",
            "",
            t0,
            t1,
            t2,
            "",
            "---",
        ])

        blocks = parser.parseMarkdownBlocks(md)
        kinds = [b["type"] for b in blocks]
        self.assertEqual(
            kinds,
            [
                "frontmatter", "heading", "list", "blockquote", "hr",
                "paragraph", "table", "code", "transcript", "heading",
                "transcript",
            ],
        )
        self.assertEqual(blocks[0]["pairs"][0], ("video_id", "LeSIe50WfLI"))
        self.assertTrue(blocks[2]["items"][0]["items"][0]["sublists"][0]["ordered"])
        self.assertEqual(blocks[6]["alignments"], ["left", "center", "right"])
        self.assertEqual(blocks[7]["lang"], "python")
        self.assertEqual(blocks[8]["turns"][0]["speaker"], "Todd Holst")
        stream_turns = blocks[10]["turns"]
        self.assertEqual(len(stream_turns), 3)
        self.assertTrue(stream_turns[0]["is_stage"])
        self.assertEqual(stream_turns[1]["seconds"], 894)
        self.assertEqual(stream_turns[1]["speaker"], "Wade Holst")


if __name__ == "__main__":
    unittest.main()
