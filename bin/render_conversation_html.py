#!/usr/bin/env python3
"""Zero-CWD CLI compiling audiox conversation.md files into conversation.html."""

import argparse
from pathlib import Path
import sys
from typing import List, Optional, Sequence
import webbrowser

PROJECT_ROOT = Path(__file__).resolve().parents[1]
COMMON_LIB = PROJECT_ROOT.parent / "core" / "lib" / "python"
LIB_PYTHON = PROJECT_ROOT / "lib" / "python"
for _p in (COMMON_LIB, LIB_PYTHON):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core, render  # AudioxWorkspacePaths, ConversationHtmlRenderer  # noqa: E402


def buildParser(default_audiox_root: Path) -> argparse.ArgumentParser:
    """Build CLI argument parser for conversation.md to HTML5 rendering."""
    parser = argparse.ArgumentParser(
        description=(
            "Convert PROJECT/data/audio/KIND/DESC/conversation.md into a "
            "standalone collapsible conversation.html with backticks stripped."
        )
    )
    parser.add_argument(
        "targets",
        nargs="*",
        default=None,
        help="Path(s) to conversation.md, item folder(s), or collections",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Explicit output .html file path (single target only)",
    )
    parser.add_argument(
        "--project",
        type=str,
        default="hcip",
        help="Domain project for --all or relative audiox paths (default: hcip)",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help=f"Render conversation.html across all items in {default_audiox_root}",
    )
    parser.add_argument(
        "--collapse-transcript",
        action="store_true",
        help="Start Verbatim Master Transcript section collapsed by default",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="Open generated conversation.html file(s) in default browser",
    )
    return parser


def build_parser(default_audiox_root: Path) -> argparse.ArgumentParser:
    """Compatibility wrapper for buildParser."""
    return buildParser(default_audiox_root)


def _expandCliTargets(
    raw_targets: Sequence[str],
    paths: core.AudioxWorkspacePaths,
    project_name: str,
) -> List[Path | str]:
    expanded: List[Path | str] = []
    for raw in raw_targets:
        cand_list = [
            paths.projects_root / raw.lstrip("/"),
            Path(raw).expanduser(),
            paths.defaultAudioxRoot(project_name) / raw.lstrip("/"),
        ]
        matched_dir: Optional[Path] = None
        for cand in cand_list:
            if cand.is_dir():
                matched_dir = cand.resolve()
                break
        if matched_dir is not None:
            discovered = (
                render.ConversationHtmlRenderer.discoverConversationDirs(
                    matched_dir
                )
            )
            if discovered:
                expanded.extend(discovered)
                continue
        expanded.append(raw)
    return expanded


def runCli(argv: Optional[Sequence[str]] = None) -> int:
    """Parse CLI arguments and compile target conversation.html files."""
    boot_paths = core.AudioxWorkspacePaths()
    parser = buildParser(boot_paths.defaultAudioxRoot())
    args = parser.parse_args(argv)

    paths = core.AudioxWorkspacePaths(domain_project=args.project)
    work_list: List[Path | str] = []

    if args.all:
        audiox_root = paths.defaultAudioRoot(args.project)
        work_list.extend(
            render.ConversationHtmlRenderer.discoverConversationDirs(
                audiox_root
            )
        )
        if not work_list:
            print(
                f"[ERROR] 0 conversation items found under {audiox_root}",
                file=sys.stderr,
            )
            return 1
    elif args.targets:
        work_list.extend(_expandCliTargets(args.targets, paths, args.project))
    else:
        parser.error(
            "Provide at least one conversation.md or item path, or pass --all."
        )

    if args.output is not None and len(work_list) != 1:
        parser.error(
            "--output (-o) can only be used when rendering a single target."
        )

    rendered_count = 0
    for target in work_list:
        try:
            res = render.ConversationHtmlRenderer.renderFile(
                input_target=target,
                output_path=args.output,
                paths=paths,
                project_name=args.project,
                collapse_transcript=bool(args.collapse_transcript),
            )
        except FileNotFoundError as exc:
            print(f"[ERROR] {exc}", file=sys.stderr)
            return 1

        rendered_count += 1
        kb = res["bytes"] / 1024.0
        rel_out = paths.format_rel(res["output_path"])
        print(f"[OK] Rendered {rel_out} ({kb:.1f} KB)")
        if args.open:
            webbrowser.open(res["output_path"].as_uri())

    if len(work_list) > 1:
        print(f"[DONE] Compiled {rendered_count} conversation.html file(s).")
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
