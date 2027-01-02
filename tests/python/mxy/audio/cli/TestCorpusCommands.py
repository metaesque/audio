"""Unit tests for mxy.audio.cli.CorpusCommands."""

import contextlib
import io
import json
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

    def test_dispatch_ytDiarize(self) -> None:
        """Route yt-diarize and yd directly to diarize_youtube.py."""
        handler, calls, _ = self._makeHandler()
        self.assertEqual(
            handler.dispatch(
                "yt-diarize",
                ["-p", "hcip", "--collection", "moonshots", "--since", "2026-10-01"],
            ),
            0,
        )
        self.assertEqual(
            handler.dispatch("yd", ["--item", "FO8VXvS8aw4", "--dry-run"]), 0
        )
        self.assertEqual(
            calls,
            [
                (
                    "diarize_youtube.py",
                    [
                        "-p",
                        "hcip",
                        "--collection",
                        "moonshots",
                        "--since",
                        "2026-10-01",
                    ],
                ),
                ("diarize_youtube.py", ["--item", "FO8VXvS8aw4", "--dry-run"]),
            ],
        )

    def test_flow_ytDiarizeCli(self) -> None:
        """Execute diarize_youtube.py in-process for stamp and dry-run modes."""
        handler = cli.CorpusCommands()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
            prof = root / "config" / "prompts" / "profiles"
            prof.mkdir(parents=True, exist_ok=True)
            (prof / "gemini_web.md").write_text("# Profile\n", encoding="utf-8")
            ep = (
                root
                / "hcip"
                / "data"
                / "audio"
                / "moonshots"
                / "20261005-FO8VXvS8aw4-astro_teller"
            )
            ep.mkdir(parents=True)
            (ep / "transcript.md").write_text(
                '---\nvideo_id: "FO8VXvS8aw4"\npublish_date: "2026-10-05"\n---\n'
                "[" + "00:00:05] >> Auto caption stream.\n",
                encoding="utf-8",
            )

            buf_stamp = io.StringIO()
            with contextlib.redirect_stdout(buf_stamp):
                rc_stamp = handler.dispatch(
                    "yt-diarize",
                    [
                        "--projects-root",
                        str(root),
                        "-p",
                        "hcip",
                        "--collection",
                        "moonshots",
                        "--stamp-provenance",
                        "--json",
                    ],
                )
            self.assertEqual(rc_stamp, 0)
            stamped = json.loads(buf_stamp.getvalue())
            self.assertEqual(stamped["caption_auto_count"], 1)

            buf_dry = io.StringIO()
            with contextlib.redirect_stdout(buf_dry):
                rc_dry = handler.dispatch(
                    "yt-diarize",
                    [
                        "--projects-root",
                        str(root),
                        "-p",
                        "hcip",
                        "--collection",
                        "moonshots",
                        "--since",
                        "2026-10-01",
                        "--item",
                        "astro_teller",
                        "--dry-run",
                        "--json",
                    ],
                )
            self.assertEqual(rc_dry, 0)
            planned = json.loads(buf_dry.getvalue())
            self.assertEqual(planned["upgraded_item_count"], 1)
            self.assertEqual(planned["wave_count"], 1)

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
            [
                "queue|qu",
                "yt-diarize|yd",
                "html|ht",
                "assemble|as",
                "bundle|bu",
                "summaries|su",
            ],
        )
        self.assertEqual(cli.CorpusCommands.aliases(), ("corpus", "co"))
        self.assertTrue("yt-diarize" in cli.CorpusCommands.flatVerbs())
        self.assertTrue("summaries" in cli.CorpusCommands.flatVerbs())


if __name__ == "__main__":
    unittest.main()
