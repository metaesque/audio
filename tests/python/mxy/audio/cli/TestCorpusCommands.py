"""Unit tests for mxy.audio.cli.CorpusCommands."""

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

from mxy.audio import cli  # CorpusCommands, ScriptInvoker  # noqa: E402


class TestCorpusCommands(unittest.TestCase):
    """Single-SUT tests for CorpusCommands subcommand routing."""

    def _makeHandler(self):
        calls = []
        err_buf = io.StringIO()
        invoker = cli.ScriptInvoker(
            invoker_fn=lambda name, argv: (calls.append((name, list(argv))), 0)[1]
        )
        handler = cli.CorpusCommands(invoker=invoker, err=err_buf)
        return handler, calls, err_buf

    def test_dispatch_queue(self) -> None:
        """Route queue and qu directly to export_corpus_queue.py."""
        handler, calls, _ = self._makeHandler()
        self.assertEqual(handler.dispatch("queue", ["--preflight"]), 0)
        self.assertEqual(handler.dispatch("qu", ["--json"]), 0)
        self.assertEqual(
            calls,
            [
                ("export_corpus_queue.py", ["--preflight"]),
                ("export_corpus_queue.py", ["--json"]),
            ],
        )

    def test_dispatch_html(self) -> None:
        """Route html and ht directly to render_conversation_html.py."""
        handler, calls, _ = self._makeHandler()
        self.assertEqual(handler.dispatch("html", ["--all"]), 0)
        self.assertEqual(handler.dispatch("ht", ["item_dir"]), 0)
        self.assertEqual(
            calls,
            [
                ("render_conversation_html.py", ["--all"]),
                ("render_conversation_html.py", ["item_dir"]),
            ],
        )

    def test_dispatch_assemble(self) -> None:
        """Route assemble and as to export_corpus_queue.py with --assemble."""
        handler, calls, _ = self._makeHandler()
        self.assertEqual(handler.dispatch("assemble", ["--project", "hcip"]), 0)
        self.assertEqual(handler.dispatch("as", ["--help"]), 0)
        self.assertEqual(
            calls,
            [
                ("export_corpus_queue.py", ["--assemble", "--project", "hcip"]),
                ("export_corpus_queue.py", ["--help"]),
            ],
        )

    def test_dispatch_bundle(self) -> None:
        """Route bundle/bu and summaries/su to their respective bundlers."""
        handler, calls, _ = self._makeHandler()
        self.assertEqual(handler.dispatch("bundle", ["--project", "hcip"]), 0)
        self.assertEqual(handler.dispatch("bu", []), 0)
        self.assertEqual(handler.dispatch("summaries", ["--context"]), 0)
        self.assertEqual(handler.dispatch("su", ["-n", "10"]), 0)
        self.assertEqual(
            calls,
            [
                ("bundle_meeting_metas.py", ["--project", "hcip"]),
                ("bundle_meeting_metas.py", []),
                ("bundle_summaries.py", ["--context"]),
                ("bundle_summaries.py", ["-n", "10"]),
            ],
        )

    def test_dispatch_unknown(self) -> None:
        """Return status 2 and emit diagnostic for unknown corpus subcommand."""
        handler, calls, err_buf = self._makeHandler()
        self.assertEqual(handler.dispatch("nope", []), 2)
        self.assertEqual(calls, [])
        self.assertTrue("Unknown subcommand" in err_buf.getvalue())

    def test_subcommands(self) -> None:
        """Expose dnd-style subcommand labels, aliases, and flat verbs."""
        labels = [row[0] for row in cli.CorpusCommands.subcommands()]
        self.assertEqual(
            labels,
            ["queue|qu", "html|ht", "assemble|as", "bundle|bu", "summaries|su"],
        )
        self.assertEqual(cli.CorpusCommands.aliases(), ("corpus", "co"))
        self.assertTrue("summaries" in cli.CorpusCommands.flatVerbs())


if __name__ == "__main__":
    unittest.main()
