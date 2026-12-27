#!/usr/bin/env python3
"""Zero-CWD CLI wrapper around bundle_analysis defaulting to --summary."""

import argparse
from pathlib import Path
import sys
from typing import List, Optional, Sequence

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
COMMON_LIB = PROJECT_ROOT.parent / "core" / "lib" / "python"
LIB_PYTHON = PROJECT_ROOT / "lib" / "python"
for _p in (SCRIPT_DIR, COMMON_LIB, LIB_PYTHON):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import bundle_analysis  # noqa: E402


def buildParser(default_audiox_root: Path) -> argparse.ArgumentParser:
    """Build CLI argument parser delegating to bundle_analysis.buildParser."""
    return bundle_analysis.buildParser(default_audiox_root)


def build_parser(default_audiox_root: Path) -> argparse.ArgumentParser:
    """Compatibility wrapper for buildParser."""
    return buildParser(default_audiox_root)


def runCli(argv: Optional[Sequence[str]] = None) -> int:
    """Forward CLI args to bundle_analysis.runCli with --summary default."""
    raw_args: List[str] = list(sys.argv[1:] if argv is None else argv)
    has_mode_flag = any(
        tok in ("-s", "--summary", "-c", "--context") for tok in raw_args
    )
    if not has_mode_flag:
        raw_args = ["--summary", *raw_args]
    return bundle_analysis.runCli(raw_args)


def run_cli(argv: Optional[Sequence[str]] = None) -> int:
    """Compatibility wrapper for runCli."""
    return runCli(argv=argv)


def main(argv: Optional[Sequence[str]] = None) -> None:
    """CLI entrypoint exiting on non-zero runCli status."""
    rc = runCli(argv=argv)
    if rc != 0:
        sys.exit(rc)


if __name__ == "__main__":
    main()
