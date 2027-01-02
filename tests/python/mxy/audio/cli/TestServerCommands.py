"""Unit tests for mxy.audio.cli.ServerCommands."""

import io
from pathlib import Path
import sys
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[5]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _cand in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _cand.is_dir() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

from mxy.audio import cli  # ServerCommands, ScriptInvoker  # noqa: E402


class TestServerCommands(unittest.TestCase):
    """Single-SUT tests for ServerCommands subcommand routing."""

    def _makeHandler(self):
        calls = []
        err_buf = io.StringIO()
        invoker = cli.ScriptInvoker(
            invoker_fn=lambda name, argv: (calls.append((name, list(argv))), 0)[1]
        )
        handler = cli.ServerCommands(invoker=invoker, err=err_buf)
        return handler, calls, err_buf

    def test_dispatch_serve(self) -> None:
        """Route serve and br to prep_interview_audio.py with --serve default."""
        handler, calls, _ = self._makeHandler()
        self.assertEqual(handler.dispatch("serve", ["--port", "8765"]), 0)
        self.assertEqual(handler.dispatch("br", ["--serve"]), 0)
        self.assertEqual(handler.dispatch("serve", ["--help"]), 0)
        self.assertEqual(
            calls,
            [
                ("prep_interview_audio.py", ["--serve", "--port", "8765"]),
                ("prep_interview_audio.py", ["--serve"]),
                ("prep_interview_audio.py", ["--help"]),
            ],
        )

    def test_dispatch_live(self) -> None:
        """Route live and lv directly to audio_live.py."""
        handler, calls, _ = self._makeHandler()
        self.assertEqual(handler.dispatch("live", ["--status"]), 0)
        self.assertEqual(handler.dispatch("lv", ["--serve", "--port", "8767"]), 0)
        self.assertEqual(
            calls,
            [
                ("audio_live.py", ["--status"]),
                ("audio_live.py", ["--serve", "--port", "8767"]),
            ],
        )

    def test_dispatch_unknown(self) -> None:
        """Return status 2 and emit diagnostic for unknown server subcommand."""
        handler, calls, err_buf = self._makeHandler()
        self.assertEqual(handler.dispatch("bad", []), 2)
        self.assertEqual(calls, [])
        self.assertTrue("Unknown subcommand" in err_buf.getvalue())

    def test_subcommands(self) -> None:
        """Expose dnd-style subcommand labels, aliases, and flat verbs."""
        labels = [row[0] for row in cli.ServerCommands.subcommands()]
        self.assertEqual(labels, ["serve|br", "live|lv"])
        self.assertEqual(cli.ServerCommands.aliases(), ("server", "sv"))
        self.assertEqual(cli.ServerCommands.flatVerbs(), ("serve", "br", "live", "lv"))


if __name__ == "__main__":
    unittest.main()
