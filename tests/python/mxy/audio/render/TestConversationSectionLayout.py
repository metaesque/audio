"""Unit tests for mxy.audio.render.ConversationSectionLayout."""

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

from mxy.audio import render  # ConversationSectionLayout  # noqa: E402


class TestConversationSectionLayout(unittest.TestCase):
    """Verify 5-file pillar classification, disclosure defaults, and metrics."""

    def test_classifyPillar_kinds(self) -> None:
        """Classify context, summary, details, analysis, and transcript titles."""
        csl = render.ConversationSectionLayout
        self.assertEqual(
            csl.classifyPillar("Authoritative User-Provided Context (context.md)")[0],
            csl.PILLAR_CONTEXT,
        )
        self.assertEqual(
            csl.classifyPillar("HCIP Executive Human Brief - 20261129-1842-Bros")[0],
            csl.PILLAR_SUMMARY,
        )
        self.assertEqual(
            csl.classifyPillar("HCIP v12 Contextual Intelligence & Action Dossier")[0],
            csl.PILLAR_DETAILS,
        )
        self.assertEqual(
            csl.classifyPillar("Forensic Fact & Quantitative Digest - Bros")[0],
            csl.PILLAR_ANALYSIS,
        )
        self.assertEqual(
            csl.classifyPillar("Verbatim Master Transcript - Bros")[0],
            csl.PILLAR_TRANSCRIPT,
        )
        self.assertEqual(
            csl.classifyPillar(
                "Chat Summary - 0306a93d",
                "- layer_a_epoch: 1\n[RECORDS_JSONL]\n{}\n[/RECORDS_JSONL]",
            )[0],
            csl.PILLAR_ANALYSIS,
        )

    def test_shouldExpandSection_rules(self) -> None:
        """Expand context/summary L1 and all L2+, collapsing deep pillars."""
        csl = render.ConversationSectionLayout
        self.assertTrue(csl.shouldExpandSection("context", 1))
        self.assertTrue(csl.shouldExpandSection("summary", 1))
        self.assertFalse(csl.shouldExpandSection("details", 1))
        self.assertFalse(csl.shouldExpandSection("analysis", 1))
        self.assertFalse(csl.shouldExpandSection("transcript", 1))
        self.assertTrue(csl.shouldExpandSection("details", 2))
        self.assertTrue(
            csl.shouldExpandSection("section", 1, root_index=0, has_summary_pillar=False)
        )

    def test_annotateSectionRoots_metrics(self) -> None:
        """Expand summary/context at top and compute total tree metrics."""
        csl = render.ConversationSectionLayout
        roots = [
            {
                "level": 1,
                "title": "Authoritative User-Provided Context (context.md)",
                "blocks": [{"type": "paragraph", "text": "Yard note."}],
                "children": [],
            },
            {
                "level": 1,
                "title": "HCIP Executive Human Brief",
                "blocks": [{"type": "paragraph", "text": "5-min human brief."}],
                "children": [
                    {"level": 2, "title": "Key Outcomes", "blocks": [], "children": []}
                ],
            },
            {
                "level": 1,
                "title": "HCIP v12 Contextual Intelligence & Action Dossier",
                "blocks": [{"type": "paragraph", "text": "[QA_INDEX]"}],
                "children": [
                    {"level": 2, "title": "1. Answers", "blocks": [], "children": []}
                ],
            },
            {
                "level": 1,
                "title": "Forensic Fact & Quantitative Digest",
                "blocks": [{"type": "paragraph", "text": "[RECORDS_JSONL]"}],
                "children": [],
            },
            {
                "level": 1,
                "title": "Verbatim Master Transcript",
                "blocks": [
                    {
                        "type": "transcript",
                        "turns": [{"seconds": 5}, {"seconds": 19}],
                    }
                ],
                "children": [],
            },
        ]

        annotated = csl.annotateSectionRoots(roots)
        self.assertEqual(
            [n["pillar_kind"] for n in annotated],
            ["context", "summary", "details", "analysis", "transcript"],
        )
        self.assertEqual(
            [n["default_open"] for n in annotated],
            [True, True, False, False, False],
        )
        self.assertTrue(annotated[1]["children"][0]["default_open"])
        self.assertTrue(annotated[2]["children"][0]["default_open"])
        self.assertEqual(
            csl.computeTreeMetrics(annotated),
            {"pillars": 5, "subsecs": 2, "turns": 2},
        )


if __name__ == "__main__":
    unittest.main()
