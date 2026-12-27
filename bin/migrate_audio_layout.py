#!/usr/bin/env python3
"""Zero-CWD CLI migrating data/audio and data/youtube into data/audiox."""

import argparse
from pathlib import Path
import sys
from typing import Optional, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
COMMON_LIB = PROJECT_ROOT.parent / "core" / "lib" / "python"
LIB_PYTHON = PROJECT_ROOT / "lib" / "python"
for _p in (COMMON_LIB, LIB_PYTHON):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core  # AudioxLayoutMigrator, AudioxWorkspacePaths  # noqa: E402


def buildParser() -> argparse.ArgumentParser:
    """Build CLI argument parser for AudioxLayoutMigrator."""
    parser = argparse.ArgumentParser(
        description=(
            "Migrate <project>/data/{audio,youtube} into unified "
            "<project>/data/audio/."
        )
    )
    parser.add_argument(
        "--project",
        type=str,
        default="hcip",
        help="Target domain project name (default: hcip)",
    )
    parser.add_argument(
        "--version",
        type=int,
        default=None,
        help="Explicit version N for migrated *_vN.md syntheses",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Execute live filesystem migration (defaults to dry-run)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview migration actions without mutating disk (default)",
    )
    parser.add_argument(
        "--keep-legacy-youtube",
        action="store_true",
        help="Copy rather than remove source data/youtube/<channel>/*.md",
    )
    return parser


def build_parser() -> argparse.ArgumentParser:
    """Compatibility wrapper for buildParser."""
    return buildParser()


def runCli(argv: Optional[Sequence[str]] = None) -> int:
    """Run dry-run or live layout migration and print item summary."""
    args = buildParser().parse_args(argv)
    is_dry_run = not args.apply
    paths = core.AudioxWorkspacePaths(domain_project=args.project)
    report = core.AudioxLayoutMigrator.migrateProject(
        paths=paths,
        project_name=args.project,
        version=args.version,
        dry_run=is_dry_run,
        keep_legacy_youtube=args.keep_legacy_youtube,
    )

    tag = "[DRY-RUN]" if is_dry_run else "[MIGRATED]"
    print(
        f"{tag} Project '{report['project']}' (v{report['version']}) -> "
        f"{report['audiox_root']}"
    )
    for m in report["meetings_migrated"]:
        acts = (
            ", ".join(m["actions"]) if m["actions"] else "already normalized"
        )
        print(f"  {tag} meetings/{m['dir']}/ ({acts})")
    for y in report["youtube_migrated"]:
        ver = report["version"]
        syn_lbl = (
            f"transcript.md + summary_v{ver}.md + actions_v{ver}.md"
            if y["split_synthesis"]
            else "transcript.md (pending synthesis)"
        )
        print(
            f"  {tag} {y['channel']}/{y['dest_folder']}/ <- "
            f"{y['source_file']} ({syn_lbl})"
        )
    if report["wrote_project_json"]:
        cfg_p = report["audiox_root"] / "audiox_project.json"
        print(f"  {tag} Initialized {cfg_p}")
    print(
        f"{tag} Summary: {len(report['meetings_migrated'])} meeting folder(s), "
        f"{len(report['youtube_migrated'])} YouTube episode(s)."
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
