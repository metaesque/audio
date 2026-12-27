#!/usr/bin/env python3
"""Version-aware Zero-CWD CLI bundler for audiox meeting and channel items."""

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

from mxy.audio import core, corpus  # AudioxWorkspacePaths, SymlinkMaintainer, MeetingMetaBundler  # noqa: E402

_META_VER_RE = re.compile(r"^meta_v\d+\.md$", re.IGNORECASE)
_SYNTHESIS_LEAVES = (
    "analysis.md",
    "summary.md",
    "details.md",
    "actions.md",
    "executive_summary.md",
    "action_items.md",
    "meta.md",
)


def _looksLikeSynthesisItemDir(directory: Path) -> bool:
    if not directory.is_dir():
        return False
    sm = core.SymlinkMaintainer
    if sm.resolveActiveLayerBPath(directory) is not None:
        return True
    if sm.findHighestCompleteVersion(directory) is not None:
        return True
    if any((directory / fname).is_file() for fname in _SYNTHESIS_LEAVES):
        return True
    return any(
        entry.is_file() and _META_VER_RE.match(entry.name)
        for entry in directory.iterdir()
    )


def inferCollectionFromPaths(
    raw_paths: Sequence[str | Path],
    paths: core.AudioxWorkspacePaths,
    project_name: Optional[str] = None,
) -> str:
    """Infer collection slug from positional paths without clobbering."""
    ax_root = paths.defaultAudioRoot(project_name).resolve()
    slugs: List[str] = []

    for raw in raw_paths:
        p = Path(raw).expanduser().resolve()
        if p == ax_root:
            slugs.append("meetings")
            continue
        if ax_root in p.parents:
            rel_parts = p.relative_to(ax_root).parts
            if rel_parts:
                slugs.append(rel_parts[0])
                continue
        if p.is_file():
            slugs.append(p.parent.parent.name or "meetings")
        elif _looksLikeSynthesisItemDir(p):
            slugs.append(p.parent.name or "meetings")
        else:
            slugs.append(p.name or "meetings")

    unique = sorted({s.strip() for s in slugs if s and s.strip()})
    if len(unique) == 1:
        return unique[0]
    if len(unique) > 1:
        return "multi"
    return "meetings"


def infer_collection_from_paths(
    raw_paths: Sequence[str | Path],
    paths: core.AudioxWorkspacePaths,
    project_name: Optional[str] = None,
) -> str:
    """Compatibility wrapper for inferCollectionFromPaths."""
    return inferCollectionFromPaths(raw_paths, paths, project_name=project_name)


def buildParser(paths: core.AudioxWorkspacePaths) -> argparse.ArgumentParser:
    """Build CLI argument parser anchored via AudioxWorkspacePaths."""
    default_meetings = paths.meetingsCollectionDir()
    parser = argparse.ArgumentParser(
        description=(
            "Bundle unversioned summary.md, details.md, or versioned "
            "actions_vN.md audiox syntheses."
        )
    )
    parser.add_argument(
        "paths",
        nargs="*",
        default=None,
        help=f"Collection or item folders to bundle (default: {default_meetings})",
    )
    parser.add_argument(
        "--project",
        type=str,
        default="hcip",
        help="Domain project (default: hcip)",
    )
    parser.add_argument(
        "--collection",
        type=str,
        default=None,
        help="Collection folder under data/audiox/ (inferred or meetings)",
    )
    parser.add_argument(
        "--max-version",
        type=int,
        default=None,
        help="Optional upper version bound N when selecting _vK syntheses",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output bundled Markdown path",
    )
    return parser


def build_parser(paths: core.AudioxWorkspacePaths) -> argparse.ArgumentParser:
    """Compatibility wrapper for buildParser."""
    return buildParser(paths)


def runCli(argv: Optional[Sequence[str]] = None) -> int:
    """Bundle discovered synthesis files and print output summary."""
    boot_paths = core.AudioxWorkspacePaths()
    args = buildParser(boot_paths).parse_args(argv)
    paths = core.AudioxWorkspacePaths(domain_project=args.project)

    if args.collection:
        eff_col = args.collection.strip().strip("/")
    elif args.paths:
        eff_col = inferCollectionFromPaths(args.paths, paths, args.project)
    else:
        eff_col = "meetings"

    if args.paths:
        target_inputs = list(args.paths)
    elif eff_col == "meetings":
        target_inputs = [str(paths.meetingsCollectionDir())]
    else:
        target_inputs = [str(paths.collectionDir(eff_col))]

    if args.output:
        out_file = Path(args.output)
    elif eff_col == "meetings":
        out_file = paths.defaultMeetingsBundlePath()
    else:
        out_file = (
            paths.defaultAudioRoot()
            / f"{args.project}_{eff_col}_bundle.md"
        )

    is_meetings = eff_col == "meetings"
    heading = (
        "RECORDED MEETINGS & TRANSCRIPT SYNTHESIS BUNDLE"
        if is_meetings
        else f"EXTERNAL CHANNEL SYNTHESIS BUNDLE ({eff_col.upper()})"
    )
    label = "Meeting" if is_meetings else "Episode"

    try:
        count, total_bytes, out_path = corpus.MeetingMetaBundler.bundleToFile(
            inputs=target_inputs,
            output_path=out_file,
            max_version=args.max_version,
            heading_title=heading,
            item_label=label,
        )
    except FileNotFoundError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    print(
        f"[OK] Bundled {count} item(s) ({total_bytes:,} bytes) -> {out_path}"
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
