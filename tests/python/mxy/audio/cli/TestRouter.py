"""Unit tests for mxy.audio.cli.Router."""

import io
from pathlib import Path
import sys
import tempfile
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[5]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _cand in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _cand.is_dir() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

from mxy.audio import cli  # Router, ScriptInvoker  # noqa: E402


class TestRouter(unittest.TestCase):
    """Single-SUT tests for Router dnd help formatting and command dispatch."""

    def _makeRouter(self, exe_path=None, input_fn=None):
        calls = []
        out_buf = io.StringIO()
        err_buf = io.StringIO()
        invoker = cli.ScriptInvoker(
            invoker_fn=lambda name, argv: (calls.append((name, list(argv))), 0)[1]
        )
        router = cli.Router(
            invoker=invoker,
            exe_path=exe_path,
            out=out_buf,
            err=err_buf,
            input_fn=input_fn,
        )
        return router, calls, out_buf, err_buf

    def test_renderHelpsh(self) -> None:
        """Render exact dnd layout with col-28 alignment and zero tree glyphs."""
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp).resolve() / "maudio"
            router, _, _, _ = self._makeRouter(exe_path=exe)
            text = router.renderHelpsh()
            lines = text.splitlines()
            expected_head = (
                f"{exe} The CLI for Metaxy Audio & Spoken Corpus."
            )
            self.assertEqual(lines[0], expected_head)
            self.assertTrue(lines[1].startswith("  shell|sh"))
            self.assertEqual(lines[1][27:], "Interactive maudio command shell (REPL)")
            for idx, line in enumerate(lines[1:], start=2):
                self.assertEqual(
                    line[26],
                    " ",
                    f"Line {idx} missing gap before col 28: {line!r}",
                )
                self.assertNotEqual(
                    line[27],
                    " ",
                    f"Line {idx} description misaligned at col 28: {line!r}",
                )
            for forbidden in ("|-", "+-", "Flat aliases:", "\u251c", "\u2514"):
                self.assertFalse(
                    forbidden in text,
                    f"Forbidden token {forbidden!r} found in help text",
                )
            for token in (
                "  meetings|mt",
                "    status|st",
                "  corpus|co",
                "    queue|qu",
                "  media|md",
                "    import|im",
                "  server|sv",
                "    live|lv",
            ):
                self.assertTrue(
                    token in text,
                    f"Missing help row {token!r} in {len(text)}B",
                )

    def test_dispatch_help(self) -> None:
        """Print identical dnd help for empty args, --help, -h, and helpsh."""
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp).resolve() / "maudio"
            expected = self._makeRouter(exe_path=exe)[0].renderHelpsh() + "\n"
            for argv in ([], ["--help"], ["-h"], ["helpsh"]):
                router, calls, out_buf, _ = self._makeRouter(exe_path=exe)
                self.assertEqual(router.dispatch(argv), 0)
                self.assertEqual(calls, [])
                self.assertEqual(out_buf.getvalue(), expected)

    def test_dispatch_categorized(self) -> None:
        """Route categorized commands and short pipe aliases across all groups."""
        router, calls, _, _ = self._makeRouter()
        self.assertEqual(router.dispatch(["mt", "st", "--json"]), 0)
        self.assertEqual(router.dispatch(["co", "ht", "--all"]), 0)
        self.assertEqual(router.dispatch(["md", "im", "--dry-run"]), 0)
        self.assertEqual(router.dispatch(["sv", "lv", "--status"]), 0)
        self.assertEqual(
            calls,
            [
                ("run_meetings_pipeline.py", ["--status", "--json"]),
                ("render_conversation_html.py", ["--all"]),
                ("import_recordings.py", ["--dry-run"]),
                ("audio_live.py", ["--status"]),
            ],
        )

    def test_dispatch_flat(self) -> None:
        """Preserve backward-compatible flat verb and meetings flag dispatch."""
        router, calls, _, _ = self._makeRouter()
        self.assertEqual(router.dispatch(["meetings", "--status"]), 0)
        self.assertEqual(router.dispatch(["speakers", "--audit"]), 0)
        self.assertEqual(router.dispatch(["fix", "--port", "7706"]), 0)
        self.assertEqual(router.dispatch(["chunk", "item/original.m4a"]), 0)
        self.assertEqual(router.dispatch(["serve", "--port", "8765"]), 0)
        self.assertEqual(
            calls,
            [
                ("run_meetings_pipeline.py", ["--status"]),
                ("resolve_speakers.py", ["--audit"]),
                ("resolve_speakers.py", ["--ui", "--port", "7706"]),
                ("prep_interview_audio.py", ["item/original.m4a"]),
                ("prep_interview_audio.py", ["--serve", "--port", "8765"]),
            ],
        )

    def test_dispatch_shell(self) -> None:
        """Launch interactive ShellRepl via shell or sh and execute commands."""
        events = iter(["mt st", "exit"])
        router, calls, _, _ = self._makeRouter(
            input_fn=lambda _prompt: next(events)
        )
        self.assertEqual(router.dispatch(["sh"]), 0)
        self.assertEqual(calls, [("run_meetings_pipeline.py", ["--status"])])

    def test_dispatch_unknown(self) -> None:
        """Return exit status 2 and emit diagnostic for unknown top-level verb."""
        router, calls, _, err_buf = self._makeRouter()
        self.assertEqual(router.dispatch(["unknowncmd"]), 2)
        self.assertEqual(calls, [])
        self.assertTrue("Unknown command" in err_buf.getvalue())

    def test_renderCategoryHelp(self) -> None:
        """Print focused category help when invoking bare category or --help."""
        router, calls, out_buf, _ = self._makeRouter()
        self.assertEqual(router.dispatch(["corpus", "--help"]), 0)
        self.assertEqual(calls, [])
        out = out_buf.getvalue()
        self.assertTrue("  corpus|co" in out)
        self.assertTrue("    queue|qu" in out)
        self.assertFalse("  media|md" in out)


if __name__ == "__main__":
    unittest.main()
