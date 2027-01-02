#!/usr/bin/env python3
"""Zero-CWD single-entrypoint categorized CLI for Metaxy Audio (maudio)."""

import os
from pathlib import Path
import sys
from typing import Optional, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _cand in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _cand.is_dir() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

from mxy.audio import cli  # Router  # noqa: E402


def resolveExePath(exe_path: Optional[Path | str] = None) -> Path:
    """Resolve canonical executable path for the dnd-style CLI header."""
    if exe_path is not None:
        return Path(exe_path).expanduser().resolve()
    env_exe = str(os.environ.get("MAUDIO_EXE") or "").strip()
    if env_exe:
        return Path(env_exe).expanduser().resolve()
    return Path(__file__).resolve()


def runCli(
    argv: Optional[Sequence[str]] = None,
    exe_path: Optional[Path | str] = None,
) -> int:
    """Dispatch maudio CLI arguments via mxy.audio.cli.Router."""
    args = list(sys.argv[1:] if argv is None else argv)
    router = cli.Router(exe_path=resolveExePath(exe_path))
    return router.dispatch(args)


def run_cli(
    argv: Optional[Sequence[str]] = None,
    exe_path: Optional[Path | str] = None,
) -> int:
    """Compatibility wrapper for runCli."""
    return runCli(argv=argv, exe_path=exe_path)


def main(argv: Optional[Sequence[str]] = None) -> None:
    """CLI entrypoint exiting with runCli status code."""
    sys.exit(runCli(argv=argv))


if __name__ == "__main__":
    main()
