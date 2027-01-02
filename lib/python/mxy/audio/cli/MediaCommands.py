"""Category command handler for media|md audio CLI workflows."""

import sys
from typing import Optional, Sequence, TextIO, Tuple

from .ScriptInvoker import ScriptInvoker


class MediaCommands:
    """Dispatch media|md subcommands to in-process audio/bin scripts."""

    CATEGORY = "media"
    ALIAS = "md"
    SUMMARY = "Import, FFmpeg chunk/prep, clean, migrate, and reversion."
    SUBCOMMANDS: Tuple[Tuple[str, str], ...] = (
        ("import|im", "Stage Recorder downloads and seed context.md"),
        ("prep|pr", "Auto-chunk recordings or run one-shot FFmpeg chunking"),
        ("clean|cl", "Purge intermediates, repair timestamps, or retire shims"),
        ("migrate|mg", "Migrate legacy data/{audio,youtube} layout"),
        ("reversion|rv", "Rename *_vFROM.* to *_vTO.* or purge summary_v*.md"),
    )
    _FFMPEG_FLAGS = frozenset(
        {
            "--profile",
            "--switch-profile",
            "--chunk-mins",
            "--overlap-secs",
            "--audio-root",
            "--port",
            "--serve",
        }
    )
    _QUEUE_VALUE_FLAGS = frozenset(
        {
            "--projects-root",
            "-p",
            "--project",
            "--target-version",
            "--gear",
            "--bridge-url",
            "-o",
            "--output",
        }
    )

    def __init__(
        self,
        invoker: Optional[ScriptInvoker] = None,
        err: Optional[TextIO] = None,
    ) -> None:
        """Initialize media handler with an injectable ScriptInvoker."""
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
            "import",
            "im",
            "prep",
            "pr",
            "chunk",
            "clean",
            "cl",
            "migrate",
            "mg",
            "reversion",
            "rv",
        )

    def dispatch(self, subcmd: str, argv: Sequence[str] = ()) -> int:
        """Route a media subcommand and arguments to its target script."""
        cmd = str(subcmd or "").strip().lower()
        args = [str(tok) for tok in argv]
        if cmd in ("import", "im"):
            return self._invoker.invoke("import_recordings.py", args)
        if cmd in ("prep", "pr", "chunk"):
            return self._runPrep(cmd, args)
        if cmd in ("clean", "cl"):
            return self._invoker.invoke("clean_interview_audio.py", args)
        if cmd in ("migrate", "mg"):
            return self._invoker.invoke("migrate_audio_layout.py", args)
        if cmd in ("reversion", "rv"):
            return self._invoker.invoke("reversion_audio.py", args)
        print(
            f"[maudio media] Unknown subcommand: {subcmd!r}",
            file=self._err,
        )
        return 2

    def _runPrep(self, cmd: str, args: Sequence[str]) -> int:
        """Route chunk or file/FFmpeg prep to prep_interview_audio, else queue."""
        if cmd == "chunk" or self._usesDirectChunker(args):
            return self._invoker.invoke("prep_interview_audio.py", args)
        for tok in args:
            if tok in ("-h", "--help", "--prep"):
                return self._invoker.invoke("export_corpus_queue.py", args)
        return self._invoker.invoke(
            "export_corpus_queue.py", ["--prep", *args]
        )

    def _usesDirectChunker(self, args: Sequence[str]) -> bool:
        """Detect explicit FFmpeg flags or positional input_file for prep."""
        idx = 0
        total = len(args)
        while idx < total:
            tok = args[idx]
            head = tok.split("=", 1)[0]
            if head in self._FFMPEG_FLAGS:
                return True
            if head == "--collections":
                idx += 1
                while idx < total and not args[idx].startswith("-"):
                    idx += 1
                continue
            if head in self._QUEUE_VALUE_FLAGS:
                idx += 1 if "=" in tok else 2
                continue
            if not tok.startswith("-"):
                return True
            idx += 1
        return False
