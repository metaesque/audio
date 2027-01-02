"""Category command handler for corpus|co audio CLI workflows."""

import sys
from typing import Optional, Sequence, TextIO, Tuple

from .ScriptInvoker import ScriptInvoker


class CorpusCommands:
    """Dispatch corpus|co subcommands to in-process audio/bin scripts."""

    CATEGORY = "corpus"
    ALIAS = "co"
    SUMMARY = "Corpus waves, HTML rendering, assembly, and rollups."
    SUBCOMMANDS: Tuple[Tuple[str, str], ...] = (
        ("queue|qu", "Export transcript synthesis batch queue manifests"),
        ("yt-diarize|yd", "Slice YouTube audio and export diarized chunk waves"),
        ("html|ht", "Compile conversation.md into collapsible HTML"),
        ("assemble|as", "Stitch 5-file syntheses into conversation.md"),
        ("bundle|bu", "Bundle meeting syntheses into single Markdown"),
        ("summaries|su", "Bundle cross-collection summary/context rollups"),
    )

    def __init__(
        self,
        invoker: Optional[ScriptInvoker] = None,
        err: Optional[TextIO] = None,
    ) -> None:
        """Initialize corpus handler with an injectable ScriptInvoker."""
        self._invoker = invoker if invoker is not None else ScriptInvoker()
        self._err = err if err is not None else sys.stderr

    @classmethod
    def subcommands(cls) -> Tuple[Tuple[str, str], ...]:
        """Return (label, description) rows for dnd-style help rendering."""
        return cls.SUBCOMMANDS

    @classmethod
    def aliases(cls) -> Tuple[str, ...]:
        """Return category name and short alias tokens."""
        return (cls.CATEGORY, cls.ALIAS)

    @classmethod
    def flatVerbs(cls) -> Tuple[str, ...]:
        """Return supported flat subcommand and alias tokens."""
        return (
            "queue",
            "qu",
            "yt-diarize",
            "yd",
            "html",
            "ht",
            "assemble",
            "as",
            "bundle",
            "bu",
            "summaries",
            "su",
        )

    def dispatch(self, subcmd: str, argv: Sequence[str] = ()) -> int:
        """Route a corpus subcommand and arguments to its target script."""
        cmd = str(subcmd or "").strip().lower()
        args = [str(tok) for tok in argv]
        if cmd in ("queue", "qu"):
            return self._invoker.invoke("export_corpus_queue.py", args)
        if cmd in ("yt-diarize", "yd"):
            return self._invoker.invoke("diarize_youtube.py", args)
        if cmd in ("html", "ht"):
            return self._invoker.invoke("render_conversation_html.py", args)
        if cmd in ("assemble", "as"):
            return self._runAssemble(args)
        if cmd in ("bundle", "bu"):
            return self._invoker.invoke("bundle_meeting_metas.py", args)
        if cmd in ("summaries", "su"):
            return self._invoker.invoke("bundle_summaries.py", args)
        print(
            f"[maudio corpus] Unknown subcommand: {subcmd!r}",
            file=self._err,
        )
        return 2

    def _runAssemble(self, args: Sequence[str]) -> int:
        """Dispatch assemble|as to export_corpus_queue.py --assemble."""
        for tok in args:
            if tok in ("-h", "--help", "--assemble"):
                return self._invoker.invoke("export_corpus_queue.py", args)
        return self._invoker.invoke(
            "export_corpus_queue.py", ["--assemble", *args]
        )
