"""Unit tests for mxy.audio.cli.ShellRepl."""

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

from mxy.audio import cli  # ShellRepl  # noqa: E402


class TestShellRepl(unittest.TestCase):
    """Single-SUT tests for ShellRepl parsing, execution, and loop control."""

    def test_parseLine(self) -> None:
        """Tokenize quoted arguments while ignoring blanks and # comments."""
        repl = cli.ShellRepl(dispatch_fn=lambda argv: 0)
        self.assertEqual(repl.parseLine(""), [])
        self.assertEqual(repl.parseLine("   # comment only"), [])
        self.assertEqual(
            repl.parseLine("meetings status --project 'hcip' # trailing"),
            ["meetings", "status", "--project", "hcip"],
        )

    def test_executeLine_help(self) -> None:
        """Route ? and help to helpsh and reject nested shell or sh calls."""
        calls = []
        err_buf = io.StringIO()
        repl = cli.ShellRepl(
            dispatch_fn=lambda argv: (calls.append(list(argv)), 0)[1],
            err=err_buf,
        )
        self.assertEqual(repl.executeLine("?"), (True, 0))
        self.assertEqual(repl.executeLine("help"), (True, 0))
        self.assertEqual(calls, [["helpsh"], ["helpsh"]])
        self.assertEqual(repl.executeLine("shell"), (True, 2))
        self.assertEqual(repl.executeLine("sh"), (True, 2))
        self.assertTrue("Nested shell" in err_buf.getvalue())

    def test_executeLine_errors(self) -> None:
        """Catch ValueError on unclosed quotes and KeyboardInterrupt in dispatch."""
        err_buf = io.StringIO()

        def _interrupt(_argv):
            raise KeyboardInterrupt()

        repl = cli.ShellRepl(dispatch_fn=_interrupt, err=err_buf)
        self.assertEqual(repl.executeLine("meetings 'unclosed"), (True, 2))
        self.assertTrue("Parse error" in err_buf.getvalue())
        self.assertEqual(repl.executeLine("meetings status"), (True, 130))
        self.assertTrue("Interrupted" in err_buf.getvalue())

    def test_executeLine_exit(self) -> None:
        """Stop loop with status 0 on exit or quit commands."""
        repl = cli.ShellRepl(dispatch_fn=lambda argv: 0)
        self.assertEqual(repl.executeLine("exit"), (False, 0))
        self.assertEqual(repl.executeLine("quit"), (False, 0))

    def test_run_eof(self) -> None:
        """Handle KeyboardInterrupt during prompt and exit cleanly with 0 on EOF."""
        events = iter(["meetings status", KeyboardInterrupt(), EOFError()])
        calls = []
        out_buf = io.StringIO()

        def _prompt(_text):
            ev = next(events)
            if isinstance(ev, BaseException):
                raise ev
            return ev

        repl = cli.ShellRepl(
            dispatch_fn=lambda argv: (calls.append(list(argv)), 0)[1],
            out=out_buf,
            input_fn=_prompt,
        )
        self.assertEqual(repl.run(), 0)
        self.assertEqual(calls, [["meetings", "status"]])

    def test_run_scripted(self) -> None:
        """Execute scripted line iterable and halt at quit."""
        calls = []
        repl = cli.ShellRepl(
            dispatch_fn=lambda argv: (calls.append(list(argv)), 0)[1]
        )
        rc = repl.run(["# skip", "corpus html --all", "quit", "server live"])
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [["corpus", "html", "--all"]])


if __name__ == "__main__":
    unittest.main()
