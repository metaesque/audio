"""Unit tests for mxy.audio.corpus.SpeakerInteractivePrompt."""

import io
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

from mxy.audio import core, corpus  # AudioxWorkspacePaths, SpeakerInteractivePrompt  # noqa: E402


class TestSpeakerInteractivePrompt(unittest.TestCase):
    """Verify interactive sample paging, skip/quit guards, and apply flows."""

    @staticmethod
    def _diag(buf: str, needle: str) -> str:
        """Format a bounded 120-char diagnostic message for assertTrue."""
        return f"Missing {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_formatItemHeader_hints(self) -> None:
        """Format item header with known speakers and fallback hints."""
        prompt_cls = corpus.SpeakerInteractivePrompt
        hdr = prompt_cls.formatItemHeader(
            {
                "collection": "meetings",
                "item_name": "20261201-1338-Bros",
                "known_speakers": ["Wade Holst"],
                "candidate_hints": {"all_hints": ["Sherry Holst"]},
            }
        )
        self.assertTrue("meetings/20261201-1338-Bros" in hdr, self._diag(hdr, "Bros"))
        self.assertTrue("Known Speakers : Wade Holst" in hdr, self._diag(hdr, "Wade Holst"))
        self.assertTrue("Candidate Hints: Sherry Holst" in hdr, self._diag(hdr, "Sherry Holst"))

    def test_formatSampleLines_markers(self) -> None:
        """Mark target turns with >> and surrounding context turns with spaces."""
        prompt_cls = corpus.SpeakerInteractivePrompt
        lines = prompt_cls.formatSampleLines(
            [
                {
                    "occurrence_number": 1,
                    "total_occurrences": 4,
                    "exchange": [
                        {
                            "timestamp": "[" + "00:10]",
                            "speaker": "Wade Holst",
                            "text": "Question?",
                            "is_target": False,
                        },
                        {
                            "timestamp": "[" + "00:15]",
                            "speaker": "Unknown Speaker #1",
                            "text": "Answer.",
                            "is_target": True,
                        },
                    ],
                }
            ]
        )
        joined = "\n".join(lines)
        self.assertTrue("[Turn 1/4]" in joined, self._diag(joined, "[Turn 1/4]"))
        self.assertTrue(">> [" + "00:15] Unknown Speaker #1: Answer." in joined, joined[:120])

    def test_promptSingleUnknown_paging(self) -> None:
        """Handle more-paging, invalid-name retry, skip, quit, and EOFError."""
        prompt_cls = corpus.SpeakerInteractivePrompt
        turns = [
            {
                "line_no": idx + 1,
                "timestamp": "[" + f"00:{idx:02d}]",
                "speaker": "Unknown Speaker #1",
                "text": f"Turn {idx}",
            }
            for idx in range(4)
        ]
        unk = {
            "label": "Unknown Speaker #1",
            "turn_count": 4,
            "word_count": 8,
            "first_timestamp": "[" + "00:00]",
            "last_timestamp": "[" + "00:03]",
            "turn_indices": [0, 1, 2, 3],
        }
        out = io.StringIO()
        answers = iter(["more", "more", "Unknown Speaker", "Sherry Holst"])
        resolved, quit_now = prompt_cls.promptSingleUnknown(
            turns, unk, lambda _p: next(answers), out
        )
        self.assertEqual(resolved, "Sherry Holst")
        self.assertFalse(quit_now)
        rendered = out.getvalue()
        self.assertTrue(
            "No additional sample turns remaining" in rendered,
            self._diag(rendered, "No additional"),
        )
        self.assertTrue(
            "Enter a real canonical speaker name" in rendered,
            self._diag(rendered, "Enter a real"),
        )

        skip_res = prompt_cls.promptSingleUnknown(
            turns, unk, lambda _p: "skip", io.StringIO()
        )
        self.assertEqual(skip_res, (None, False))

        def _raise_eof(_prompt: str) -> str:
            raise EOFError

        eof_res = prompt_cls.promptSingleUnknown(turns, unk, _raise_eof, io.StringIO())
        self.assertEqual(eof_res, (None, True))

    def test_runInteractive_apply(self) -> None:
        """Apply confirmed name interactively, skip second label, and halt on quit."""
        prompt_cls = corpus.SpeakerInteractivePrompt
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            m1 = root / "hcip" / "data" / "audio" / "meetings" / "20261218-1000-Call"
            m1.mkdir(parents=True)
            (m1 / "transcript.md").write_text(
                "[" + "00:05] **Wade Holst:** Hello.\n"
                "[" + "00:10] **Unknown Speaker #1:** Confirming schedule.\n"
                "[" + "00:15] **Speaker B:** Checking in.\n",
                encoding="utf-8",
            )
            paths = core.AudioxWorkspacePaths(projects_root=root, domain_project="hcip")
            patcher = corpus.SpeakerPatcher(paths=paths)
            answers = iter(["Sherry Holst", "quit"])
            out = io.StringIO()
            res = prompt_cls.runInteractive(
                patcher,
                project_name="hcip",
                input_fn=lambda _p: next(answers),
                out_stream=out,
                dry_run=False,
            )
            self.assertEqual(res["patched_item_count"], 1)
            self.assertEqual(res["total_turn_replacements"], 1)
            self.assertTrue(res["halted"])
            tr_txt = (m1 / "transcript.md").read_text(encoding="utf-8")
            self.assertTrue("**Sherry Holst:** Confirming schedule." in tr_txt, tr_txt[:120])
            self.assertTrue("**Speaker B:** Checking in." in tr_txt, tr_txt[:120])


if __name__ == "__main__":
    unittest.main()
