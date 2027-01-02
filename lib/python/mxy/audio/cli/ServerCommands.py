"""Category command handler for server|sv audio CLI workflows."""

import sys
from typing import Optional, Sequence, TextIO, Tuple

from .ScriptInvoker import ScriptInvoker


class ServerCommands:
    """Dispatch server|sv subcommands to in-process audio/bin scripts."""

    CATEGORY = "server"
    ALIAS = "sv"
    SUMMARY = "Local FFmpeg companion bridge and Metaudio Live portal."
    SUBCOMMANDS: Tuple[Tuple[str, str], ...] = (
        ("serve|br", "Launch local FFmpeg, context & symlink HTTP bridge"),
        ("live|lv", "Serve Metaudio Live portal or run live session actions"),
    )

    def __init__(
        self,
        invoker: Optional[ScriptInvoker] = None,
        err: Optional[TextIO] = None,
    ) -> None:
        """Initialize server handler with an injectable ScriptInvoker."""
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
        return ("serve", "br", "live", "lv")

    def dispatch(self, subcmd: str, argv: Sequence[str] = ()) -> int:
        """Route a server subcommand and arguments to its target script."""
        cmd = str(subcmd or "").strip().lower()
        args = [str(tok) for tok in argv]
        if cmd in ("serve", "br"):
            return self._runServe(args)
        if cmd in ("live", "lv"):
            return self._invoker.invoke("audio_live.py", args)
        print(
            f"[maudio server] Unknown subcommand: {subcmd!r}",
            file=self._err,
        )
        return 2

    def _runServe(self, args: Sequence[str]) -> int:
        """Dispatch serve|br to prep_interview_audio.py --serve."""
        for tok in args:
            if tok in ("-h", "--help", "--serve"):
                return self._invoker.invoke("prep_interview_audio.py", args)
        return self._invoker.invoke(
            "prep_interview_audio.py", ["--serve", *args]
        )
