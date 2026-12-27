#!/usr/bin/env python3
"""Unit tests for mxy.audio.render.ConversationHtmlRenderer."""

import os
from pathlib import Path
import re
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

from mxy.audio import core, corpus, render  # AudioxWorkspacePaths, ConversationAssembler, ConversationHtmlRenderer  # noqa: E402


class TestConversationHtmlRenderer(unittest.TestCase):
    """Verify Option 1B ConversationHtmlRenderer methods, layout, and I/O."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_parseTimestampSeconds_helpers(self) -> None:
        """Delegate timestamp, backtick, inline, table, and tree helpers."""
        renderer = render.ConversationHtmlRenderer
        self.assertEqual(renderer.parseTimestampSeconds("15:11"), 911)
        self.assertEqual(renderer.parse_timestamp_seconds("01:00:05"), 3605)
        self.assertEqual(
            renderer.resolveNearestTurnSecond(911, [120, 894, 919]), 894
        )
        self.assertEqual(
            renderer.resolve_nearest_turn_second(50, [120, 240]), 120
        )
        self.assertIsNone(renderer.resolve_nearest_turn_second(50, []))
        self.assertEqual(
            renderer.stripSingleMatchedBackticks("Keep ``two`` strip `one`"),
            "Keep ``two`` strip one",
        )
        inline_html = renderer.renderInline(
            "Check **bold** at [" + "15:11]", turn_seconds=[894]
        )
        self.assertTrue(
            'href="#ts-894"' in inline_html,
            self._diag(inline_html, 'href="#ts-894"'),
        )
        cells = renderer.splitTableRow("| `BESS` | 20 MWh |")
        self.assertEqual(cells, ["`BESS`", "20 MWh"])
        blocks = renderer.parseMarkdownBlocks("# Title\n\nBody text.")
        preamble, roots = renderer.buildSectionTree(blocks)
        self.assertEqual(len(preamble), 0)
        self.assertEqual(len(roots), 1)

    def test_renderMarkdownToHtml_backticks(self) -> None:
        """Strip single backticks while preserving double backticks and tables."""
        ts_cite = "[" + "15:11]"
        ts_turn_1 = "[" + "14:54]"
        ts_turn_2 = "[" + "15:19]"
        ts_amb = "[" + "00:00]"

        sample_md = "\n".join(
            [
                "# Forensic Fact & Quantitative Digest - `20261121-1059-Garth-Bluekens`",
                "",
                "## 1. Source Metadata & `OAS` Calibration",
                "",
                "* **Parental Carry (`13%` vs. `4%`):** Coordinates `hcip_people_v11.md`"
                " and `FAMILY_46_4_24_13_13` under `<25k USD` cap at `"
                + ts_cite
                + "`.",
                "  * *Nested Note:* Preserves ``double_backtick_code`` while stripping.",
                "",
                "Paragraph with ***critical bold-italic*** emphasis before divider.",
                "",
                "---",
                "",
                "Paragraph after the standalone horizontal rule.",
                "",
                "### A. Quantitative Table (`v11`)",
                "",
                "| Metric | Value | Provenance |",
                "| :--- | ---: | :--- |",
                "| `BESS` Capacity | `20 MWh` | `[2026-11-21 | Garth | 15:11]` |",
                "",
                "---",
                "",
                "# Campus Innovation Park Strategic Deltas (v11)",
                "",
                "## 1. Candidate `[D_NEXT_1]` Updates",
                "",
                "1. **`[OUTREACH-DELOITTE-LAING]`**: Coordinate with **Mark Speaker**.",
                "",
                "---",
                "",
                "# Verbatim Master Transcript - `20261121-1059-Garth-Bluekens`",
                "",
                "## Part 01 of 01 ([" + "00:00] to [" + "30:00])",
                "",
                ts_amb + " [Ambient footsteps]",
                ts_turn_1 + " **Wade Holst:** Battery is `20 MWh` [Laughs].",
                ts_turn_2 + " **Garth Bluekens:** Interesting.",
                "",
            ]
        )

        rendered = render.ConversationHtmlRenderer.renderMarkdownToHtml(
            sample_md
        )
        close_main = "<" + "/main>"
        body_slice = rendered.split('id="content-root"')[1].split(close_main)[0]
        self.assertTrue(
            "\x60" not in body_slice, self._diag(body_slice, "\x60", False)
        )
        self.assertEqual(body_slice.count('class="sec-divider"'), 1)

        strong_open = "<" + "strong>"
        strong_close = "<" + "/strong>"
        em_open = "<" + "em>"
        em_close = "<" + "/em>"
        for expected in (
            f"{strong_open}Parental Carry (13% vs. 4%):{strong_close}",
            f"{strong_open}{em_open}critical bold-italic{em_close}{strong_close}",
            "hcip_people_v11.md",
            "FAMILY_46_4_24_13_13",
            "[D_NEXT_1]",
            "&lt;25k USD",
            f"{strong_open}[OUTREACH-DELOITTE-LAING]{strong_close}",
            'class="inline-code"',
            "double_backtick_code",
            "[2026-11-21 | Garth | 15:11]",
            'data-level="1"',
            'data-level="2"',
            'data-level="3"',
            'id="ts-894"',
            'href="#ts-894"',
            'data-target-sec="911"',
        ):
            self.assertTrue(
                expected in body_slice, self._diag(body_slice, expected)
            )

    def test_renderMarkdownToHtml_fivefile(self) -> None:
        """Expand summary/context at top and collapse details/analysis/transcript."""
        with tempfile.TemporaryDirectory() as tmp:
            item_dir = Path(tmp).resolve() / "20261130-0900-MNP"
            item_dir.mkdir(parents=True)
            (item_dir / "context.md").write_text(
                "Human-attested MNP tax context.", encoding="utf-8"
            )
            (item_dir / "summary.md").write_text(
                "# HCIP Executive Human Brief - MNP\n"
                "- **project_version:** 12\n\n"
                "## Key Takeaways\nFast 5-min brief.",
                encoding="utf-8",
            )
            (item_dir / "details.md").write_text(
                "# HCIP v12 Contextual Intelligence & Action Dossier\n"
                "- **project_version:** 12\n\n"
                "## 1. Stress-Test\nDeep v12 check.",
                encoding="utf-8",
            )
            (item_dir / "analysis.md").write_text(
                "# Forensic Fact & Quantitative Digest - MNP\n"
                "- **layer_a_epoch:** 1\n\n"
                "## 1. Ledger\nForensic rows.",
                encoding="utf-8",
            )
            (item_dir / "transcript.md").write_text(
                "# Verbatim Master Transcript - MNP\n\n"
                + "["
                + "00:12] **Wade Holst:** Opening tax review.",
                encoding="utf-8",
            )

            assembled = corpus.ConversationAssembler.assembleItemVersion(
                item_dir
            )
            self.assertTrue(assembled["assembled"])
            conv_md = (item_dir / "conversation.md").read_text(encoding="utf-8")
            rendered = render.ConversationHtmlRenderer.renderMarkdownToHtml(
                conv_md
            )

            det_tag_rx = re.compile(
                r"<" + r'details\b([^>]*\bdata-level="1"[^>]*)>'
            )
            l1_pillars = []
            l1_open_by_pillar = {}
            for match in det_tag_rx.finditer(rendered):
                attrs = match.group(1)
                m_pil = re.search(r'data-pillar="([^"]+)"', attrs)
                self.assertIsNotNone(m_pil)
                assert m_pil is not None
                pil = m_pil.group(1)
                l1_pillars.append(pil)
                l1_open_by_pillar[pil] = bool(re.search(r"\bopen\b", attrs))

            self.assertEqual(
                l1_pillars,
                ["context", "summary", "details", "analysis", "transcript"],
            )
            self.assertTrue(l1_open_by_pillar["context"])
            self.assertTrue(l1_open_by_pillar["summary"])
            self.assertFalse(l1_open_by_pillar["details"])
            self.assertFalse(l1_open_by_pillar["analysis"])
            self.assertFalse(l1_open_by_pillar["transcript"])

    def test_resolveConversationInput_edges(self) -> None:
        """Fallback to highest conversation_vN.md and reject missing targets."""
        renderer = render.ConversationHtmlRenderer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            item_dir = root / "hcip" / "data" / "audio" / "meetings" / "itemA"
            item_dir.mkdir(parents=True)
            (item_dir / "conversation_v9.md").write_text("# v9", encoding="utf-8")
            (item_dir / "conversation_v12.md").write_text(
                "# v12", encoding="utf-8"
            )

            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            lex_p, read_p, ver = renderer.resolveConversationInput(
                "meetings/itemA", paths=paths, project_name="hcip"
            )
            self.assertEqual(lex_p, item_dir / "conversation.md")
            self.assertEqual(read_p, item_dir / "conversation_v12.md")
            self.assertEqual(ver, "conversation_v12.md")

            lex_f, read_f, ver_f = renderer.resolveConversationInput(
                item_dir / "conversation.md"
            )
            self.assertEqual(lex_f, item_dir / "conversation.md")
            self.assertEqual(read_f, item_dir / "conversation_v12.md")
            self.assertEqual(ver_f, "conversation_v12.md")

            empty_dir = root / "empty_item"
            empty_dir.mkdir()
            with self.assertRaises(FileNotFoundError):
                renderer.resolveConversationInput(empty_dir)
            with self.assertRaises(FileNotFoundError):
                renderer.resolveConversationInput(root / "does_not_exist")

    def test_discoverConversationDirs_tree(self) -> None:
        """Discover item dirs across collections while skipping archive folders."""
        renderer = render.ConversationHtmlRenderer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            audiox_dir = root / "hcip" / "data" / "audio"
            m1 = audiox_dir / "meetings" / "20261121-A"
            y1 = audiox_dir / "youtube" / "20261122-B"
            skip1 = audiox_dir / "_legacy_archive" / "20260101-Old"
            for d in (m1, y1, skip1):
                d.mkdir(parents=True)
                (d / "conversation.md").write_text("# Doc", encoding="utf-8")

            found = renderer.discoverConversationDirs(audiox_dir)
            self.assertEqual(found, [m1, y1])
            self.assertEqual(renderer.discoverConversationDirs(m1), [m1])
            self.assertEqual(
                renderer.discoverConversationDirs(root / "missing"), []
            )

    def test_renderFile_symlink(self) -> None:
        """Resolve symlinked conversation.md and write regular conversation.html."""
        renderer = render.ConversationHtmlRenderer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            item_dir = (
                root
                / "hcip"
                / "data"
/ "audio"
                / "meetings"
                / "20261121-1059-Garth-Bluekens"
            )
            item_dir.mkdir(parents=True)

            conv_v11 = item_dir / "conversation_v11.md"
            conv_v11.write_text(
                "# Forensic Fact & Quantitative Digest\n\n"
                "## 1. Overview\n\n"
                "Reviewed `Class B-1` structure.\n\n---\n\n"
                "# Verbatim Master Transcript\n\n"
                "## Part 01 of 01\n\n"
                + "["
                + "01:58] **Garth Bluekens:** Welcome.\n",
                encoding="utf-8",
            )
            os.symlink("conversation_v11.md", item_dir / "conversation.md")

            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            res = renderer.renderFile(
                "hcip/data/audio/meetings/20261121-1059-Garth-Bluekens/conversation.md",
                paths=paths,
                project_name="hcip",
                collapse_transcript=True,
            )

            expected_out = item_dir / "conversation.html"
            self.assertEqual(res["output_path"], expected_out)
            self.assertTrue(expected_out.is_file())
            self.assertFalse(expected_out.is_symlink())
            self.assertEqual(len(res["sha12"]), 12)

            html_txt = expected_out.read_text(encoding="utf-8")
            for needle in ("v11", "Class B-1", "Garth Bluekens"):
                self.assertTrue(
                    needle in html_txt, self._diag(html_txt, needle)
                )

            custom_md = item_dir / "notes.md"
            custom_md.write_text("# Custom Notes\n\nHello.", encoding="utf-8")
            custom_res = renderer.render_file(custom_md)
            self.assertEqual(
                custom_res["output_path"], item_dir / "notes.html"
            )


if __name__ == "__main__":
    unittest.main()
