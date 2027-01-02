"""Top-level categorized CLI router and dnd-style help formatter for maudio."""

from pathlib import Path
import sys
from typing import Any, Callable, Dict, List, Optional, Sequence, TextIO, Tuple

from .CorpusCommands import CorpusCommands
from .MediaCommands import MediaCommands
from .MeetingsCommands import MeetingsCommands
from .ScriptInvoker import ScriptInvoker
from .ServerCommands import ServerCommands
from .ShellRepl import ShellRepl

InputFn = Callable[[str], str]


class Router:
    """Route maudio CLI arguments and render dnd-style help output."""

    TAGLINE = "The CLI for Metaxy Audio & Spoken Corpus."
    DESC_COL = 27
    HELP_TOKENS = frozenset({"-h", "--help", "helpsh"})
    SHELL_TOKENS = frozenset({"shell", "sh"})
    SHELL_ROW = ("shell|sh", "Interactive maudio command shell (REPL)")
    _CATEGORY_SUMMARIES: Dict[str, str] = {
        "meetings": "Meeting pipeline, transcription, and speakers",
        "corpus": "Corpus waves, HTML, assembly, and rollups",
        "media": "Import, chunking, cleanup, and migration",
        "server": "FFmpeg companion bridge and Metaudio Live",
    }

    def __init__(
        self,
        invoker: Optional[ScriptInvoker] = None,
        exe_path: Optional[Path | str] = None,
        out: Optional[TextIO] = None,
        err: Optional[TextIO] = None,
        input_fn: Optional[InputFn] = None,
    ) -> None:
        """Initialize router with category handlers and injectable I/O seams."""
        self._invoker = invoker if invoker is not None else ScriptInvoker()
        self._out = out if out is not None else sys.stdout
        self._err = err if err is not None else sys.stderr
        self._input_fn = input_fn
        default_exe = Path(__file__).resolve().parents[5] / "bin" / "audio.py"
        self._exe_path = (
            Path(exe_path).expanduser().resolve()
            if exe_path is not None
            else default_exe.resolve()
        )
        self._handlers: Tuple[Any, ...] = (
            MeetingsCommands(invoker=self._invoker, err=self._err),
            CorpusCommands(invoker=self._invoker, err=self._err),
            MediaCommands(invoker=self._invoker, err=self._err),
            ServerCommands(invoker=self._invoker, err=self._err),
        )
        self._category_map: Dict[str, Any] = {}
        self._flat_map: Dict[str, Tuple[Any, str]] = {}
        for handler in self._handlers:
            for alias in handler.aliases():
                self._category_map[alias] = handler
            for verb in handler.flatVerbs():
                self._flat_map.setdefault(verb, (handler, verb))

    @classmethod
    def formatRow(cls, indent: int, label: str, desc: str) -> str:
        """Format a single dnd-style help row with description at column 28."""
        prefix = f"{' ' * indent}{label}"
        pad = max(2, cls.DESC_COL - len(prefix))
        return f"{prefix}{' ' * pad}{desc}"

    def renderHelpsh(self, exe_path: Optional[Path | str] = None) -> str:
        """Render full dnd-style help text with column-28 aligned descriptions."""
        resolved = (
            Path(exe_path).expanduser().resolve()
            if exe_path is not None
            else self._exe_path
        )
        lines: List[str] = [
            f"{resolved} {self.TAGLINE}",
            self.formatRow(2, self.SHELL_ROW[0], self.SHELL_ROW[1]),
        ]
        for handler in self._handlers:
            cat_label = f"{handler.CATEGORY}|{handler.ALIAS}"
            cat_desc = self._CATEGORY_SUMMARIES.get(
                handler.CATEGORY, handler.SUMMARY
            )
            lines.append(self.formatRow(2, cat_label, cat_desc))
            for sub_label, sub_desc in handler.subcommands():
                lines.append(self.formatRow(4, sub_label, sub_desc))
        return "\n".join(lines)

    def renderCategoryHelp(self, category: str) -> str:
        """Render dnd-style help for a single category and its subcommands."""
        handler = self._category_map.get(str(category or "").strip().lower())
        if handler is None:
            return self.renderHelpsh()
        cat_label = f"{handler.CATEGORY}|{handler.ALIAS}"
        cat_desc = self._CATEGORY_SUMMARIES.get(
            handler.CATEGORY, handler.SUMMARY
        )
        lines: List[str] = [
            f"{self._exe_path} {self.TAGLINE}",
            self.formatRow(2, cat_label, cat_desc),
        ]
        for sub_label, sub_desc in handler.subcommands():
            lines.append(self.formatRow(4, sub_label, sub_desc))
        return "\n".join(lines)

    def dispatch(self, argv: Sequence[str]) -> int:
        """Dispatch CLI arguments to help, REPL, category, or flat command."""
        tokens = [str(tok) for tok in argv]
        if not tokens or tokens[0].lower() in self.HELP_TOKENS:
            print(self.renderHelpsh(), file=self._out)
            return 0
        head = tokens[0].lower()
        rest = tokens[1:]
        if head in self.SHELL_TOKENS:
            return self._runShell(rest)
        handler = self._category_map.get(head)
        if handler is not None:
            return self._dispatchCategory(handler, rest)
        flat_entry = self._flat_map.get(head)
        if flat_entry is not None:
            flat_handler, verb = flat_entry
            return flat_handler.dispatch(verb, rest)
        print(
            f"[maudio] Unknown command: {tokens[0]!r}. Run 'maudio --help'.",
            file=self._err,
        )
        return 2

    def _dispatchCategory(self, handler: Any, rest: List[str]) -> int:
        """Dispatch category subcommand, help, or legacy flag passthrough."""
        if not rest or rest[0].lower() in self.HELP_TOKENS:
            print(self.renderCategoryHelp(handler.CATEGORY), file=self._out)
            return 0
        sub_head = rest[0].lower()
        if sub_head.startswith("-") and handler.CATEGORY == "meetings":
            return handler.dispatch("run", rest)
        return handler.dispatch(sub_head, rest[1:])

    def _runShell(self, rest: List[str]) -> int:
        """Launch interactive ShellRepl or print help when asked."""
        if rest and rest[0].lower() in self.HELP_TOKENS:
            print(self.renderHelpsh(), file=self._out)
            return 0
        repl = ShellRepl(
            dispatch_fn=self.dispatch,
            prompt="maudio> ",
            out=self._out,
            err=self._err,
            input_fn=self._input_fn,
        )
        return repl.run()
