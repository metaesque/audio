"""Unit tests for mxy.audio.cli.MediaCommands."""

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

from mxy.audio import cli  # MediaCommands, ScriptInvoker  # noqa: E402


class TestMediaCommands(unittest.TestCase):
    """Single-SUT tests for MediaCommands subcommand routing."""

    def _makeHandler(self):
        calls = []
        err_buf = io.StringIO()
        invoker = cli.ScriptInvoker(
            invoker_fn=lambda name, argv: (calls.append((name, list(argv))), 0)[1]
        )
        handler = cli.MediaCommands(invoker=invoker, err=err_buf)
        return handler, calls, err_buf

    def test_dispatch_import(self) -> None:
        """Route import and im directly to import_recordings.py."""
        handler, calls, _ = self._makeHandler()
        self.assertEqual(handler.dispatch("import", ["--dry-run"]), 0)
        self.assertEqual(handler.dispatch("im", ["--target", "hcip-misc"]), 0)
        self.assertEqual(
            calls,
            [
                ("import_recordings.py", ["--dry-run"]),
                ("import_recordings.py", ["--target", "hcip-misc"]),
            ],
        )

    def test_dispatch_prep(self) -> None:
        """Route batch prep to export_corpus_queue and file/FFmpeg prep to chunker."""
        handler, calls, _ = self._makeHandler()
        self.assertEqual(handler.dispatch("prep", ["--project", "hcip"]), 0)
        self.assertEqual(handler.dispatch("pr", ["--collections", "meetings"]), 0)
        self.assertEqual(handler.dispatch("prep", ["--help"]), 0)
        self.assertEqual(handler.dispatch("prep", ["item/original.m4a"]), 0)
        self.assertEqual(
            handler.dispatch("pr", ["--profile", "restaurant", "a.m4a"]), 0
        )
        self.assertEqual(
            calls,
            [
                ("export_corpus_queue.py", ["--prep", "--project", "hcip"]),
                (
                    "export_corpus_queue.py",
                    ["--prep", "--collections", "meetings"],
                ),
                ("export_corpus_queue.py", ["--help"]),
                ("prep_interview_audio.py", ["item/original.m4a"]),
                ("prep_interview_audio.py", ["--profile", "restaurant", "a.m4a"]),
            ],
        )

    def test_dispatch_chunk(self) -> None:
        """Route chunk directly to prep_interview_audio.py."""
        handler, calls, _ = self._makeHandler()
        self.assertEqual(handler.dispatch("chunk", ["item/original.m4a"]), 0)
        self.assertEqual(
            calls,
            [("prep_interview_audio.py", ["item/original.m4a"])],
        )

    def test_dispatch_maintenance(self) -> None:
        """Route clean/cl, migrate/mg, and reversion/rv to maintenance scripts."""
        handler, calls, _ = self._makeHandler()
        self.assertEqual(handler.dispatch("clean", ["--dry-run"]), 0)
        self.assertEqual(handler.dispatch("cl", ["--retire-shims"]), 0)
        self.assertEqual(handler.dispatch("migrate", ["--apply"]), 0)
        self.assertEqual(handler.dispatch("mg", ["--dry-run"]), 0)
        self.assertEqual(handler.dispatch("reversion", ["--from-version", "10"]), 0)
        self.assertEqual(handler.dispatch("rv", ["--dry-run"]), 0)
        self.assertEqual(
            calls,
            [
                ("clean_interview_audio.py", ["--dry-run"]),
                ("clean_interview_audio.py", ["--retire-shims"]),
                ("migrate_audio_layout.py", ["--apply"]),
                ("migrate_audio_layout.py", ["--dry-run"]),
                ("reversion_audio.py", ["--from-version", "10"]),
                ("reversion_audio.py", ["--dry-run"]),
            ],
        )

    def test_dispatch_unknown(self) -> None:
        """Return status 2 and emit diagnostic for unknown media subcommand."""
        handler, calls, err_buf = self._makeHandler()
        self.assertEqual(handler.dispatch("nope", []), 2)
        self.assertEqual(calls, [])
        self.assertTrue("Unknown subcommand" in err_buf.getvalue())

    def test_subcommands(self) -> None:
        """Expose dnd-style subcommand labels, aliases, and flat verbs."""
        labels = [row[0] for row in cli.MediaCommands.subcommands()]
        self.assertEqual(
            labels,
            ["import|im", "prep|pr", "clean|cl", "migrate|mg", "reversion|rv"],
        )
        self.assertEqual(cli.MediaCommands.aliases(), ("media", "md"))
        self.assertTrue("chunk" in cli.MediaCommands.flatVerbs())


if __name__ == "__main__":
    unittest.main()
