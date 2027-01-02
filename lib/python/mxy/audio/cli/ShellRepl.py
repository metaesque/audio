"""Interactive REPL loop for the categorized maudio CLI."""

import shlex
import sys
from typing import Callable, Iterable, List, Optional, Sequence, TextIO, Tuple

DispatchFn = Callable[[Sequence[str]], int]
InputFn = Callable[[str], str]


class ShellRepl:
    """Read-eval-print loop dispatching maudio commands in-process."""

    EXIT_COMMANDS = frozenset({"exit", "quit"})
    HELP_COMMANDS = frozenset({"?", "help"})
    SHELL_COMMANDS = frozenset({"shell", "sh"})

    def __init__(
        self,
        dispatch_fn: DispatchFn,
        prompt: str = "maudio> ",
        out: Optional[TextIO] = None,
        err: Optional[TextIO] = None,
        input_fn: Optional[InputFn] = None,
    ) -> None:
        """Initialize REPL with dispatch callback and injectable I/O seams."""
        self._dispatch_fn = dispatch_fn
        self._prompt = prompt
        self._out = out if out is not None else sys.stdout
        self._err = err if err is not None else sys.stderr
        self._input_fn = input_fn if input_fn is not None else input

    def parseLine(self, raw_line: str) -> List[str]:
        """Tokenize a single REPL line, ignoring blanks and # comments."""
        stripped = str(raw_line or "").strip()
        if not stripped or stripped.startswith("#"):
            return []
        return shlex.split(stripped, comments=True)

    def executeLine(self, raw_line: str) -> Tuple[bool, int]:
        """Execute one REPL line; return (keep_running, exit_code)."""
        try:
            tokens = self.parseLine(raw_line)
        except ValueError as exc:
            print(f"[maudio shell] Parse error: {exc}", file=self._err)
            return True, 2
        if not tokens:
            return True, 0
        head = tokens[0].lower()
        if head in self.EXIT_COMMANDS:
            return False, 0
        if head in self.HELP_COMMANDS:
            return True, self._callDispatch(["helpsh"])
        if head in self.SHELL_COMMANDS:
            print(
                "[maudio shell] Nested shell invocation is not supported.",
                file=self._err,
            )
            return True, 2
        return True, self._callDispatch(tokens)

    def run(self, lines: Optional[Iterable[str]] = None) -> int:
        """Run interactive or scripted REPL loop, returning 0 on exit/EOF."""
        if lines is not None:
            for line in lines:
                keep_running, _ = self.executeLine(line)
                if not keep_running:
                    return 0
            return 0
        while True:
            try:
                raw_line = self._input_fn(self._prompt)
            except EOFError:
                return 0
            except KeyboardInterrupt:
                print("", file=self._out)
                continue
            keep_running, _ = self.executeLine(raw_line)
            if not keep_running:
                return 0

    def _callDispatch(self, tokens: Sequence[str]) -> int:
        """Invoke dispatch_fn while catching SystemExit and KeyboardInterrupt."""
        try:
            rc = self._dispatch_fn(tokens)
        except SystemExit as exc:
            if exc.code is None:
                return 0
            if isinstance(exc.code, int):
                return int(exc.code)
            print(str(exc.code), file=self._err)
            return 1
        except KeyboardInterrupt:
            print("\n[maudio shell] Interrupted.", file=self._err)
            return 130
        return 0 if rc is None else int(rc)
