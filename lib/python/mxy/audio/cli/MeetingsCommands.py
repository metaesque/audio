"""Category command handler for meetings|mt audio CLI workflows."""

import sys
from typing import List, Optional, Sequence, TextIO, Tuple

from .ScriptInvoker import ScriptInvoker


class MeetingsCommands:
    """Dispatch meetings|mt subcommands to in-process audio/bin scripts."""

    CATEGORY = "meetings"
    ALIAS = "mt"
    SUMMARY = "Meeting pipeline, transcription, synthesis, and speakers."
    SUBCOMMANDS: Tuple[Tuple[str, str], ...] = (
        ("status|st", "Stage-grouped 5-file readiness and chain status"),
        ("run|rn", "Run autonomous multi-wave meeting pipeline"),
        ("transcribe|tr", "Run raw .m4a chunk transcription waves"),
        ("synthesize|sy", "Export 5-file synthesis waves and compile HTML"),
        ("align|al", "Calibrate meeting timestamps via ffprobe and speech onset"),
        ("fix|sp", "Audit, sanitize, or launch speaker fix UI"),
    )
    _SPEAKER_MODE_FLAGS = frozenset(
        {
            "--audit",
            "--ui",
            "--export-triage",
            "--apply-triage",
            "--auto-context",
            "--map",
            "-h",
            "--help",
        }
    )

    def __init__(
        self,
        invoker: Optional[ScriptInvoker] = None,
        err: Optional[TextIO] = None,
    ) -> None:
        """Initialize meetings handler with an injectable ScriptInvoker."""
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
            "status",
            "st",
            "run",
            "rn",
            "pipeline",
            "transcribe",
            "tr",
            "synthesize",
            "sy",
            "align",
            "al",
            "fix",
            "sp",
            "speakers",
        )

    def dispatch(self, subcmd: str, argv: Sequence[str] = ()) -> int:
        """Route a meetings subcommand and arguments to its target script."""
        cmd = str(subcmd or "").strip().lower()
        args = [str(tok) for tok in argv]
        if cmd in ("status", "st"):
            return self._runStatus(args)
        if cmd in ("run", "rn", "pipeline"):
            return self._invoker.invoke("run_meetings_pipeline.py", args)
        if cmd in ("transcribe", "tr"):
            return self._runTranscribe(args)
        if cmd in ("synthesize", "sy"):
            return self._runSynthesize(args)
        if cmd in ("align", "al"):
            return self._runAlign(args)
        if cmd in ("fix", "sp", "speakers"):
            return self._runSpeakers(cmd, args)
        print(
            f"[maudio meetings] Unknown subcommand: {subcmd!r}",
            file=self._err,
        )
        return 2

    def _runStatus(self, args: List[str]) -> int:
        """Dispatch status|st to run_meetings_pipeline.py --status."""
        if self._hasFlag(args, ("-h", "--help", "--status")):
            return self._invoker.invoke("run_meetings_pipeline.py", args)
        return self._invoker.invoke(
            "run_meetings_pipeline.py", ["--status", *args]
        )

    def _runTranscribe(self, args: List[str]) -> int:
        """Dispatch transcribe|tr to run_meetings_pipeline.py --transcribe-only."""
        if self._hasFlag(
            args, ("-h", "--help", "--transcribe-only", "--transcribe")
        ):
            return self._invoker.invoke("run_meetings_pipeline.py", args)
        return self._invoker.invoke(
            "run_meetings_pipeline.py", ["--transcribe-only", *args]
        )

    def _runSynthesize(self, args: List[str]) -> int:
        """Dispatch synthesize|sy to export_corpus_queue.py with meetings scope."""
        if self._hasFlag(args, ("-h", "--help")):
            return self._invoker.invoke("export_corpus_queue.py", args)
        prefix: List[str] = []
        if not self._hasFlag(args, ("--collections",)):
            prefix.extend(["--collections", "meetings"])
        if not self._hasFlag(args, ("--synthesize",)):
            prefix.append("--synthesize")
        return self._invoker.invoke(
            "export_corpus_queue.py", [*prefix, *args]
        )

    def _runAlign(self, args: List[str]) -> int:
        """Dispatch align|al to clean_interview_audio.py --repair-timestamps."""
        if self._hasFlag(args, ("-h", "--help")):
            return self._invoker.invoke("clean_interview_audio.py", args)
        prefix: List[str] = []
        if not self._hasFlag(args, ("--project",)):
            prefix.extend(["--project", "hcip"])
        if not self._hasFlag(args, ("--collections",)):
            prefix.extend(["--collections", "meetings"])
        if not self._hasFlag(args, ("--repair-timestamps",)):
            prefix.append("--repair-timestamps")
        return self._invoker.invoke(
            "clean_interview_audio.py", [*prefix, *args]
        )

    def _runSpeakers(self, cmd: str, args: List[str]) -> int:
        """Dispatch fix|sp|speakers to resolve_speakers.py, defaulting fix to --ui."""
        if cmd == "fix" and not self._hasFlag(args, self._SPEAKER_MODE_FLAGS):
            return self._invoker.invoke("resolve_speakers.py", ["--ui", *args])
        return self._invoker.invoke("resolve_speakers.py", args)

    @staticmethod
    def _hasFlag(args: Sequence[str], flags: Sequence[str] | frozenset) -> bool:
        """Check whether any flag token appears in args (supporting --flag=val)."""
        flag_set = set(flags)
        for tok in args:
            head = tok.split("=", 1)[0]
            if head in flag_set:
                return True
        return False
