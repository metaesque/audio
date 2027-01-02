"""Unit tests for mxy.audio.cli.MeetingsCommands."""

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

from mxy.audio import cli  # MeetingsCommands, ScriptInvoker  # noqa: E402


class TestMeetingsCommands(unittest.TestCase):
    """Single-SUT tests for MeetingsCommands subcommand routing."""

    def _makeHandler(self):
        calls = []
        err_buf = io.StringIO()
        invoker = cli.ScriptInvoker(
            invoker_fn=lambda name, argv: (calls.append((name, list(argv))), 0)[1]
        )
        handler = cli.MeetingsCommands(invoker=invoker, err=err_buf)
        return handler, calls, err_buf

    def test_dispatch_status(self) -> None:
        """Route status and st to run_meetings_pipeline.py with --status."""
        handler, calls, _ = self._makeHandler()
        self.assertEqual(handler.dispatch("status", ["--json"]), 0)
        self.assertEqual(handler.dispatch("st", ["--status"]), 0)
        self.assertEqual(handler.dispatch("status", ["--help"]), 0)
        self.assertEqual(
            calls,
            [
                ("run_meetings_pipeline.py", ["--status", "--json"]),
                ("run_meetings_pipeline.py", ["--status"]),
                ("run_meetings_pipeline.py", ["--help"]),
            ],
        )

    def test_dispatch_run(self) -> None:
        """Route run, rn, and pipeline directly to run_meetings_pipeline.py."""
        handler, calls, _ = self._makeHandler()
        self.assertEqual(handler.dispatch("run", ["--dry-run"]), 0)
        self.assertEqual(handler.dispatch("rn", []), 0)
        self.assertEqual(handler.dispatch("pipeline", ["--plan-only"]), 0)
        self.assertEqual(
            calls,
            [
                ("run_meetings_pipeline.py", ["--dry-run"]),
                ("run_meetings_pipeline.py", []),
                ("run_meetings_pipeline.py", ["--plan-only"]),
            ],
        )

    def test_dispatch_transcribe(self) -> None:
        """Route transcribe and tr with --transcribe-only unless already set."""
        handler, calls, _ = self._makeHandler()
        self.assertEqual(handler.dispatch("transcribe", ["--gear", "MED"]), 0)
        self.assertEqual(handler.dispatch("tr", ["--transcribe"]), 0)
        self.assertEqual(
            calls,
            [
                ("run_meetings_pipeline.py", ["--transcribe-only", "--gear", "MED"]),
                ("run_meetings_pipeline.py", ["--transcribe"]),
            ],
        )

    def test_dispatch_synthesize(self) -> None:
        """Route synthesize and sy to export_corpus_queue.py with meetings default."""
        handler, calls, _ = self._makeHandler()
        self.assertEqual(handler.dispatch("synthesize", ["--preflight"]), 0)
        self.assertEqual(
            handler.dispatch("sy", ["--collections", "misc", "--synthesize"]), 0
        )
        self.assertEqual(
            calls,
            [
                (
                    "export_corpus_queue.py",
                    ["--collections", "meetings", "--synthesize", "--preflight"],
                ),
                (
                    "export_corpus_queue.py",
                    ["--collections", "misc", "--synthesize"],
                ),
            ],
        )

    def test_dispatch_align(self) -> None:
        """Route align and al to clean_interview_audio.py with default scope."""
        handler, calls, _ = self._makeHandler()
        self.assertEqual(handler.dispatch("align", []), 0)
        self.assertEqual(handler.dispatch("al", ["--dry-run", "--no-acoustic"]), 0)
        self.assertEqual(
            handler.dispatch(
                "align",
                ["--project", "demo", "--collections", "calls", "--repair-timestamps"],
            ),
            0,
        )
        self.assertEqual(handler.dispatch("align", ["--help"]), 0)
        self.assertEqual(
            calls,
            [
                (
                    "clean_interview_audio.py",
                    [
                        "--project",
                        "hcip",
                        "--collections",
                        "meetings",
                        "--repair-timestamps",
                    ],
                ),
                (
                    "clean_interview_audio.py",
                    [
                        "--project",
                        "hcip",
                        "--collections",
                        "meetings",
                        "--repair-timestamps",
                        "--dry-run",
                        "--no-acoustic",
                    ],
                ),
                (
                    "clean_interview_audio.py",
                    [
                        "--project",
                        "demo",
                        "--collections",
                        "calls",
                        "--repair-timestamps",
                    ],
                ),
                ("clean_interview_audio.py", ["--help"]),
            ],
        )

    def test_dispatch_speakers(self) -> None:
        """Prepend --ui for bare fix while forwarding explicit flags and sp/speakers."""
        handler, calls, _ = self._makeHandler()
        self.assertEqual(handler.dispatch("fix", ["--port", "7706"]), 0)
        self.assertEqual(handler.dispatch("fix", ["--audit"]), 0)
        self.assertEqual(handler.dispatch("sp", ["--export-triage"]), 0)
        self.assertEqual(handler.dispatch("speakers", []), 0)
        self.assertEqual(
            calls,
            [
                ("resolve_speakers.py", ["--ui", "--port", "7706"]),
                ("resolve_speakers.py", ["--audit"]),
                ("resolve_speakers.py", ["--export-triage"]),
                ("resolve_speakers.py", []),
            ],
        )

    def test_dispatch_unknown(self) -> None:
        """Return status 2 and emit diagnostic for unknown meetings subcommand."""
        handler, calls, err_buf = self._makeHandler()
        self.assertEqual(handler.dispatch("bogus", []), 2)
        self.assertEqual(calls, [])
        self.assertTrue("Unknown subcommand" in err_buf.getvalue())

    def test_subcommands(self) -> None:
        """Expose dnd-style subcommand labels, aliases, and flat verbs."""
        labels = [row[0] for row in cli.MeetingsCommands.subcommands()]
        self.assertEqual(
            labels,
            [
                "status|st",
                "run|rn",
                "transcribe|tr",
                "synthesize|sy",
                "align|al",
                "fix|sp",
            ],
        )
        self.assertEqual(cli.MeetingsCommands.aliases(), ("meetings", "mt"))
        self.assertTrue("align" in cli.MeetingsCommands.flatVerbs())
        self.assertTrue("al" in cli.MeetingsCommands.flatVerbs())
        self.assertTrue("speakers" in cli.MeetingsCommands.flatVerbs())


if __name__ == "__main__":
    unittest.main()
