#!/usr/bin/env python3
"""Zero-CWD CLI bundling summary.md and/or context.md rollups with sentinels."""

import argparse
from pathlib import Path
import sys
from typing import List, Optional, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
COMMON_LIB = PROJECT_ROOT.parent / "core" / "lib" / "python"
LIB_PYTHON = PROJECT_ROOT / "lib" / "python"
for _p in (COMMON_LIB, LIB_PYTHON):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core, corpus  # AudioxWorkspacePaths, AnalysisRollupBundler  # noqa: E402


def buildParser(default_audiox_root: Path) -> argparse.ArgumentParser:
    """Build CLI argument parser for cross-collection rollup bundling."""
    parser = argparse.ArgumentParser(
        description=(
            "Bundle unversioned summary.md and/or context.md files across "
            "collections into a sentinel-guarded rollup Markdown file."
        )
    )
    parser.add_argument(
        "items",
        nargs="*",
        default=None,
        help="Optional explicit item folder paths (audiox-relative or disk)",
    )
    parser.add_argument(
        "-s",
        "--summary",
        action="store_true",
        help="Include unversioned summary.md files in the bundle",
    )
    parser.add_argument(
        "-c",
        "--context",
        action="store_true",
        help="Include user-authored context.md files in the bundle",
    )
    parser.add_argument(
        "--require-context",
        action="store_true",
        help="With --summary --context, restrict to items with context.md",
    )
    parser.add_argument(
        "--project",
        type=str,
        default="hcip",
        help="Target domain project (default: hcip)",
    )
    parser.add_argument(
        "--audiox-root",
        type=Path,
        default=None,
        help=f"Optional explicit data/audiox dir (default: {default_audiox_root})",
    )
    parser.add_argument(
        "--collections",
        type=str,
        default=None,
        help="Comma-separated collection names (default: all subdirs)",
    )
    parser.add_argument(
        "--start",
        type=str,
        default=None,
        help="Inclusive start date prefix YYYYmmdd (or YYYY-MM-DD)",
    )
    parser.add_argument(
        "--end",
        type=str,
        default=None,
        help="Inclusive end date prefix YYYYmmdd (or YYYY-MM-DD)",
    )
    parser.add_argument(
        "-n",
        "--limit",
        type=int,
        default=30,
        help="Select at most the N most recent matching items (0 = unlimited)",
    )
    parser.add_argument(
        "--reverse",
        action="store_true",
        help="Order Newest-to-Oldest instead of chronological Oldest-to-Newest",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Optional explicit output Markdown file path",
    )
    return parser


def build_parser(default_audiox_root: Path) -> argparse.ArgumentParser:
    """Compatibility wrapper for buildParser."""
    return buildParser(default_audiox_root)


def runCli(argv: Optional[Sequence[str]] = None) -> int:
    """Execute cross-collection analysis rollup bundling and print receipts."""
    boot_paths = core.AudioxWorkspacePaths()
    parser = buildParser(boot_paths.defaultAudioxRoot())
    args = parser.parse_args(argv)

    if not args.summary and not args.context:
        parser.error(
            "Specify at least one of --summary (-s) and/or --context (-c)."
        )

    paths = core.AudioxWorkspacePaths(
        domain_project=args.project, explicit_audio_root=args.audiox_root
    )
    audiox_root = paths.defaultAudioxRoot()
    cols: Optional[List[str]] = (
        [c.strip() for c in args.collections.split(",") if c.strip()]
        if args.collections
        else None
    )
    eff_limit = args.limit if (args.limit and args.limit > 0) else None

    try:
        res = corpus.AnalysisRollupBundler.bundleToFile(
            audiox_root=audiox_root,
            output_path=args.output,
            collections=cols,
            explicit_items=args.items if args.items else None,
            start_ymd=args.start,
            end_ymd=args.end,
            limit=eff_limit,
            reverse=args.reverse,
            include_summary=bool(args.summary),
            include_context=bool(args.context),
            require_context=bool(args.require_context),
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    skipped_sum = res["skipped_missing_summary"]
    skipped_ctx = res["skipped_missing_context"]
    if args.summary and not args.context and skipped_sum:
        preview = ", ".join(skipped_sum[:5])
        print(
            f"[INFO] Skipped {len(skipped_sum)} item(s) without unversioned "
            f"summary.md (first 5: {preview})"
        )
    elif args.context and not args.summary and skipped_ctx:
        print(
            f"[INFO] Skipped {len(skipped_ctx)} item(s) without non-empty "
            "context.md."
        )

    kb = res["bundle_bytes"] / 1024.0
    print(
        f"[OK] Bundled {res['count']} item(s) [{res['bundle_kind']}: "
        f"{res['context_count']} context.md, {res['summary_count']} summary.md] "
        f"({kb:.1f} KB | EOF Sentinel: {res['eof_sentinel']}) -> "
        f"{res['output_path']}"
    )
    return 0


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
