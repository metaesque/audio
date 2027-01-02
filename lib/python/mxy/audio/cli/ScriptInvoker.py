"""In-process loader and invoker for audio/bin/*.py compatibility scripts."""

import hashlib
import importlib.util
from pathlib import Path
import sys
import types
from typing import Callable, Dict, Optional, Sequence, TextIO

InvokerFn = Callable[[str, Sequence[str]], int]


class ScriptInvoker:
    """Resolve, cache, and execute audio/bin/*.py entrypoints in-process."""

    def __init__(
        self,
        bin_dir: Optional[Path] = None,
        invoker_fn: Optional[InvokerFn] = None,
        err: Optional[TextIO] = None,
    ) -> None:
        """Initialize invoker anchored to audio/bin/ with optional test seam."""
        default_bin = Path(__file__).resolve().parents[5] / "bin"
        self._bin_dir = (
            Path(bin_dir).expanduser().resolve()
            if bin_dir is not None
            else default_bin.resolve()
        )
        self._invoker_fn = invoker_fn
        self._err = err if err is not None else sys.stderr
        self._cache: Dict[Path, types.ModuleType] = {}

    @property
    def binDir(self) -> Path:
        """Return resolved audio/bin directory path."""
        return self._bin_dir

    def resolveScriptPath(self, script_name: str) -> Path:
        """Resolve a script filename safely inside audio/bin/."""
        raw = str(script_name or "").strip()
        if not raw or "/" in raw or "\\" in raw or ".." in raw:
            raise ValueError(f"Invalid script name: {script_name!r}")
        fname = raw if raw.endswith(".py") else f"{raw}.py"
        candidate = (self._bin_dir / fname).resolve()
        if not candidate.is_relative_to(self._bin_dir):
            raise ValueError(f"Script path escapes bin_dir: {script_name!r}")
        if not candidate.is_file():
            raise FileNotFoundError(f"Audio CLI script not found: {candidate}")
        return candidate

    def loadModule(self, script_name: str) -> types.ModuleType:
        """Load and cache a script module by filename via importlib."""
        script_path = self.resolveScriptPath(script_name)
        cached = self._cache.get(script_path)
        if cached is not None:
            return cached
        digest = hashlib.sha256(str(script_path).encode("utf-8")).hexdigest()[:8]
        mod_name = f"_mxy_audio_bin_{script_path.stem}_{digest}"
        spec = importlib.util.spec_from_file_location(mod_name, script_path)
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot build module spec for {script_path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = module
        spec.loader.exec_module(module)
        self._cache[script_path] = module
        return module

    def invoke(self, script_name: str, argv: Sequence[str] = ()) -> int:
        """Execute target script in-process and normalize SystemExit to int."""
        args_list = [str(tok) for tok in argv]
        if self._invoker_fn is not None:
            return int(self._invoker_fn(script_name, args_list))
        module = self.loadModule(script_name)
        entry = (
            getattr(module, "runCli", None)
            or getattr(module, "run_cli", None)
            or getattr(module, "main", None)
        )
        if entry is None:
            raise AttributeError(
                f"Script {script_name!r} defines neither runCli nor main"
            )
        try:
            rc = entry(args_list)
        except SystemExit as exc:
            return self._normalizeExit(exc.code)
        return 0 if rc is None else int(rc)

    def _normalizeExit(self, code: object) -> int:
        """Convert SystemExit.code into a standard POSIX integer exit status."""
        if code is None:
            return 0
        if isinstance(code, int):
            return int(code)
        text = str(code).strip()
        if text:
            print(text, file=self._err)
        return 1
