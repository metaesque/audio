"""Unit tests for mxy.audio.render.ConversationDomBuilder."""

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

from mxy.audio import render  # ConversationDomBuilder, ConversationMarkdownParser  # noqa: E402


class TestConversationDomBuilder(unittest.TestCase):
    """Verify inline Markdown, section trees, blocks, TOC, and header metadata."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_renderInline_links(self) -> None:
        """Strip single backticks, wrap double ticks, and link timestamps."""
        dom = render.ConversationDomBuilder
        ts_tok = "[" + "15:11]"
        raw = (
            f"Check \x60OAS\x60 and \x60\x60code_id\x60\x60 at \x60{ts_tok}\x60 "
            "plus ***vital*** [Portal](https://hip.hq.example.com?a=1&b=2) [Laughs]."
        )
        out = dom.renderInline(
            raw,
            turn_seconds=[0, 894, 919],
            link_timestamps=True,
            style_stage_cues=True,
        )
        self.assertTrue("\x60" not in out, self._diag(out, "\x60", False))
        for needle in (
            "Check OAS and",
            '\x3ccode class="inline-code"\x3ecode_id\x3c/code\x3e',
            'href="#ts-894"',
            'data-target-sec="911"',
            "\x3cstrong\x3e\x3cem\x3evital\x3c/em\x3e\x3c/strong\x3e",
            'href="https://hip.hq.example.com?a=1&amp;b=2"',
            'class="stage-cue"',
        ):
            self.assertTrue(needle in out, self._diag(out, needle))

    def test_buildSectionTree_metrics(self) -> None:
        """Group flat Markdown blocks into nested section nodes with metrics."""
        parser = render.ConversationMarkdownParser
        dom = render.ConversationDomBuilder
        t1 = "[" + "00:10] **Wade Holst:** First turn."
        md = "\n".join([
            "Intro preamble paragraph.",
            "",
            "# HCIP Executive Human Brief",
            "",
            "## 1. Key Table",
            "",
            "| K | V |",
            "| :--- | ---: |",
            "| Cap | 10 |",
            "",
            "# Verbatim Master Transcript",
            "",
            t1,
        ])
        blocks = parser.parseMarkdownBlocks(md)
        preamble, roots = dom.buildSectionTree(blocks)
        self.assertEqual(len(preamble), 1)
        self.assertEqual([r["pillar"] for r in roots], ["summary", "transcript"])
        m0 = dom.computeSectionMetrics(roots[0])
        m1 = dom.computeSectionMetrics(roots[1])
        self.assertEqual(m0, {"subsecs": 1, "turns": 0, "rows": 1})
        self.assertEqual(m1, {"subsecs": 0, "turns": 1, "rows": 0})

    def test_renderLeafBlock_blocks(self) -> None:
        """Render task lists, tables, frontmatter, and duplicate-ts turns."""
        parser = render.ConversationMarkdownParser
        dom = render.ConversationDomBuilder
        t_a = "[" + "01:00] **Wade Holst:** Opening."
        t_b = "[" + "01:00] **Garth Bluekens:** Same second."
        md = "\n".join([
            "---",
            "project_version: 12",
            "---",
            "",
            "- [x] Completed action",
            "- [ ] Pending follow-up",
            "",
            "| Item | Qty |",
            "| :--- | ---: |",
            "| Pod | 2 |",
            "",
            t_a,
            t_b,
        ])
        blocks = parser.parseMarkdownBlocks(md)
        seen: dict[int, int] = {}
        spk_map: dict[str, str] = {}
        rendered = "".join(
            dom.renderLeafBlock(blk, [60], seen, spk_map) for blk in blocks
        )
        for needle in (
            'class="fm-grid"',
            'class="task-box task-done"',
            'class="md-table"',
            'id="ts-60"',
            'id="ts-60-1"',
            "spk-wade",
        ):
            self.assertTrue(needle in rendered, self._diag(rendered, needle))

    def test_renderSectionNode_cards(self) -> None:
        """Render collapsible section cards, TOC list, and header metadata."""
        parser = render.ConversationMarkdownParser
        dom = render.ConversationDomBuilder
        blocks = parser.parseMarkdownBlocks(
            "# HCIP Strategic Deltas (v12)\n\n## 1. Overview\n\nBody line.\n"
        )
        _, roots = dom.buildSectionTree(blocks)
        dom.computeSectionMetrics(roots[0])
        card = dom.renderSectionNode(roots[0], (), {}, {}, collapse_transcript=True)
        toc = dom.renderTocNodes(roots, max_depth=3)
        src = Path(
            "/workspace/hcip/data/audio/meetings/"
            "20261121-1059-Garth-Bluekens/conversation.md"
        )
        meta = dom.extractHeaderMetadata(roots, src, "conversation_v11.md")

        self.assertTrue('data-level="1"' in card, self._diag(card, 'data-level="1"'))
        self.assertTrue("1 section" in card, self._diag(card, "1 section"))
        self.assertTrue('class="toc-list"' in toc, self._diag(toc, 'class="toc-list"'))
        self.assertEqual(meta["collection"], "meetings")
        self.assertEqual(meta["version"], "v11")
        self.assertEqual(meta["display_title"], "Garth Bluekens")
        self.assertTrue("2026-11-21" in meta["date_display"])


if __name__ == "__main__":
    unittest.main()
