#!/usr/bin/env python3
"""Zero-CWD CLI renaming *_vFROM.* to *_vTO.* or purging summary_v*.md."""

import argparse
from pathlib import Path
import re
import sys
from typing import List, Optional, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
COMMON_LIB = PROJECT_ROOT.parent / "core" / "lib" / "python"
LIB_PYTHON = PROJECT_ROOT / "lib" / "python"
for _p in (COMMON_LIB, LIB_PYTHON):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core  # AudioxLayoutMigrator, AudioxWorkspacePaths  # noqa: E402

SUMMARY_VER_RE = re.compile(r"^summary_v\d+\.md$", re.IGNORECASE)


def purgeVersionedSummaries(
    audiox_root: Path, dry_run: bool = True
) -> List[str]:
    """Remove legacy summary_vN.md files under audiox_root."""
    purged: List[str] = []
    for p in sorted(audiox_root.rglob("summary_v*.md")):
        if p.is_file() and SUMMARY_VER_RE.match(p.name):
            rel = str(p.relative_to(audiox_root))
            purged.append(rel)
            if not dry_run:
                p.unlink()
    return purged


def purge_versioned_summaries(
    audiox_root: Path, dry_run: bool = True
) -> List[str]:
    """Compatibility wrapper for purgeVersionedSummaries."""
    return purgeVersionedSummaries(audiox_root, dry_run=dry_run)


def buildParser() -> argparse.ArgumentParser:
    """Build CLI argument parser for reversioning or summary_v* purge."""
    parser = argparse.ArgumentParser(
        description=(
            "Rename *_vFROM.* to *_vTO.* or purge legacy summary_v*.md files."
        )
    )
    parser.add_argument(
        "--project",
        type=str,
        default="hcip",
        help="Target domain project (default: hcip)",
    )
    parser.add_argument(
        "--from-version",
        type=int,
        default=10,
        help="Source version integer to rename from (default: 10)",
    )
    parser.add_argument(
        "--to-version",
        type=int,
        default=9,
        help="Destination version integer to rename to (default: 9)",
    )
    parser.add_argument(
        "--purge-versioned-summaries",
        action="store_true",
        help="Delete legacy summary_v*.md files under data/audiox/",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Execute changes on disk (defaults to --dry-run preview)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview changes without modifying disk (default)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite destination *_vTO.* if it already exists",
    )
    return parser


def build_parser() -> argparse.ArgumentParser:
    """Compatibility wrapper for buildParser."""
    return buildParser()


def runCli(argv: Optional[Sequence[str]] = None) -> int:
    """Execute dry-run or live reversioning or legacy summary purge."""
    args = buildParser().parse_args(argv)
    is_dry = not args.apply
    tag = "[DRY-RUN]" if is_dry else "[APPLIED]"
    paths = core.AudioxWorkspacePaths(domain_project=args.project)
    audiox_root = paths.defaultAudioxRoot(args.project)

    if args.purge_versioned_summaries:
        removed = purgeVersionedSummaries(audiox_root, dry_run=is_dry)
        for rel in removed:
            print(f"  {tag} Purge legacy {rel}")
        print(f"{tag} {len(removed)} legacy summary_v*.md file(s) targeted.")
        return 0

    res = core.AudioxLayoutMigrator.reversionSyntheses(
        audiox_root=audiox_root,
        from_version=args.from_version,
        to_version=args.to_version,
        dry_run=is_dry,
        overwrite=args.overwrite,
        resplit_stubs=True,
    )

    for old_rel, new_rel in res["renamed_files"]:
        print(f"  {tag} {old_rel} -> {new_rel}")
    for split_rel in res["resplit_dirs"]:
        print(f"  {tag} Split ### 2. synthesis sections in {split_rel}/")
    print(
        f"{tag} {res['renamed_count']} file(s) renamed "
        f"(v{res['from_version']} -> v{res['to_version']}), "
        f"{res['resplit_count']} stub(s) split, "
        f"{res['symlinks_synced']} conversation.md symlink(s) synced."
    )
    return 0


def run_cli(argv: Optional[Sequence[str]] = None) -> int:
    """Compatibility wrapper for runCli."""
    return runCli(argv=argv)


def main(argv: Optional[Sequence[str]] = None) -> None:
    """CLI entrypoint running runCli."""
    rc = runCli(argv=argv)
    if rc != 0:
        sys.exit(rc)


if __name__ == "__main__":
    main()
