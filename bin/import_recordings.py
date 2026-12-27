#!/usr/bin/env python3
"""Zero-CWD CLI to stage Recorder downloads and scaffold speaker context.md."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
from typing import Callable, Optional, Sequence, Tuple

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _cand in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _cand.is_dir() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

from mxy.audio import core  # AudioxWorkspacePaths, RecorderImportStager  # noqa: E402

REQUIRED_PROJECT_DIRS = ("bin", "data", "docs", "lib", "tests")


def _discoverFormalProjects(projects_root: Path) -> Tuple[str, ...]:
    root = Path(projects_root).expanduser().resolve()
    if not root.is_dir():
        return ()
    found = [
        child.name
        for child in sorted(root.iterdir())
        if child.is_dir()
        and not child.name.startswith((".", "_"))
        and all((child / req).is_dir() for req in REQUIRED_PROJECT_DIRS)
    ]
    return tuple(found)


def resolveTargetSlug(
    raw_target: Optional[str],
    paths: core.AudioxWorkspacePaths,
    default_project: str = core.RecorderImportStager.DEFAULT_PROJECT,
    default_collection: str = core.RecorderImportStager.DEFAULT_COLLECTION,
) -> Tuple[str, str]:
    """Resolve a Make import-% slug into (project_name, collection_name)."""
    slug = str(raw_target or "").strip().strip("/")
    if not slug:
        return default_project, default_collection
    for sep in (":", "/"):
        if sep in slug:
            left, right = slug.split(sep, 1)
            proj = left.strip() or default_project
            col = right.strip() or default_collection
            return proj, col
    known_projects = set(_discoverFormalProjects(paths.projects_root))
    known_projects.update(paths.discoverAudioxProjects())
    if slug in known_projects:
        return slug, default_collection
    for proj in sorted(known_projects, key=len, reverse=True):
        prefix = f"{proj}-"
        if slug.startswith(prefix) and len(slug) > len(prefix):
            return proj, slug[len(prefix) :]
    return default_project, slug


def resolve_target_slug(
    raw_target: Optional[str],
    paths: core.AudioxWorkspacePaths,
    default_project: str = core.RecorderImportStager.DEFAULT_PROJECT,
    default_collection: str = core.RecorderImportStager.DEFAULT_COLLECTION,
) -> Tuple[str, str]:
    """Compatibility wrapper for resolveTargetSlug."""
    return resolveTargetSlug(
        raw_target, paths, default_project, default_collection
    )


def buildParser() -> argparse.ArgumentParser:
    """Build Zero-CWD CLI parser for Recorder downloads import and staging."""
    parser = argparse.ArgumentParser(
        description=(
            "Stage novel Recorder downloads into data/audiox and seed "
            "context.md."
        )
    )
    parser.add_argument(
        "--projects-root",
        default=None,
        metavar="PATH",
        help="Optional workspace PROJECTS_ROOT override.",
    )
    parser.add_argument(
        "-s",
        "--source",
        default=None,
        metavar="PATH",
        help="Explicit audio file, .zip bundle, or dir (default: ~/Downloads).",
    )
    parser.add_argument(
        "-p",
        "--project",
        default=core.RecorderImportStager.DEFAULT_PROJECT,
        metavar="SLUG",
        help="Target sibling project slug (default: hcip).",
    )
    parser.add_argument(
        "-c",
        "--collection",
        default=core.RecorderImportStager.DEFAULT_COLLECTION,
        metavar="SLUG",
        help="Target audiox collection slug (default: meetings).",
    )
    parser.add_argument(
        "-t",
        "--target",
        default=None,
        metavar="SLUG",
        help="Pattern target resolving project, collection, or proj-collection.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview planned staging paths without writing files.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON import summary on stdout.",
    )
    return parser


def build_parser() -> argparse.ArgumentParser:
    """Compatibility wrapper for buildParser."""
    return buildParser()


def runCli(
    argv: Optional[Sequence[str]] = None,
    run_cmd: Optional[Callable[..., subprocess.CompletedProcess]] = None,
    downloads_dir: Optional[Path] = None,
) -> int:
    """Execute Recorder import CLI and print workspace Output receipts."""
    args = buildParser().parse_args(argv)
    proj_root = (
        Path(args.projects_root).expanduser().resolve()
        if args.projects_root
        else None
    )
    base_paths = core.AudioxWorkspacePaths(
        projects_root=proj_root, domain_project=args.project
    )
    project_name, collection = (
        resolveTargetSlug(
            args.target,
            base_paths,
            default_project=args.project,
            default_collection=args.collection,
        )
        if args.target
        else (args.project, args.collection)
    )
    paths = core.AudioxWorkspacePaths(
        projects_root=base_paths.projects_root, domain_project=project_name
    )
    src_path = Path(args.source).expanduser().resolve() if args.source else None
    stager = core.RecorderImportStager(
        paths=paths,
        run_cmd=run_cmd,
        downloads_dir=downloads_dir,
        emit_stdout=False,
    )
    result = stager.importSource(
        source=src_path,
        project_name=project_name,
        collection=collection,
        dry_run=bool(args.dry_run),
    )
    if args.as_json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    tag = "[AUDIOX-IMPORT DRY-RUN]" if args.dry_run else "[AUDIOX-IMPORT]"
    print(
        f"{tag} Project={project_name} | Collection={collection} | "
        f"Discovered={result['discovered_count']} | "
        f"Staged={result['staged_count']} | "
        f"Duplicates={result['duplicate_count']}"
    )
    for rel_out in result["outputs"]:
        print(f"Output: {rel_out}")
    return 0


def run_cli(
    argv: Optional[Sequence[str]] = None,
    run_cmd: Optional[Callable[..., subprocess.CompletedProcess]] = None,
    downloads_dir: Optional[Path] = None,
) -> int:
    """Compatibility wrapper for runCli."""
    return runCli(argv=argv, run_cmd=run_cmd, downloads_dir=downloads_dir)


def main(argv: Optional[Sequence[str]] = None) -> None:
    """CLI entrypoint exiting with runCli status code."""
    sys.exit(runCli(argv=argv))


if __name__ == "__main__":
    main()
