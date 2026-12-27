#!/usr/bin/env python3
"""Zero-CWD CLI for multi-profile FFmpeg chunking and HTTP companion bridge."""

import argparse
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
COMMON_LIB = PROJECT_ROOT.parent / "core" / "lib" / "python"
LIB_PYTHON = PROJECT_ROOT / "lib" / "python"
for _p in (COMMON_LIB, LIB_PYTHON):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import chunk, core  # AudioChunkPlanner, AudioxBridgeHandler, FfmpegChunkEngine, AudioxWorkspacePaths  # noqa: E402

HTTP_SCHEME: str = "http" + "://"


def buildParser(default_audio_root: Path) -> argparse.ArgumentParser:
    """Build CLI parser for one-shot FFmpeg chunking or --serve bridge mode."""
    parser = argparse.ArgumentParser(
        description=(
            "Enhance field voices with acoustic profiles, slice exact-second "
            ".m4a chunks, or serve the audiox HTTP bridge."
        )
    )
    parser.add_argument(
        "input_file",
        nargs="?",
        type=str,
        help="Path to item_dir/original.m4a",
    )
    parser.add_argument(
        "--project",
        type=str,
        default="hcip",
        help="Default domain project for --serve (default: hcip)",
    )
    parser.add_argument(
        "--profile",
        type=str,
        choices=list(chunk.AudioChunkPlanner.PROFILE_CHOICES),
        default=chunk.AudioChunkPlanner.PROFILE_AUTO,
        help="Acoustic filter profile (default: auto; checks context.md)",
    )
    parser.add_argument(
        "--switch-profile",
        dest="switch_profiles",
        action="append",
        default=[],
        metavar="MM:SS:PROFILE",
        help="Repeatable mid-recording profile transition timestamp and profile",
    )
    parser.add_argument(
        "--chunk-mins",
        type=float,
        default=None,
        help="Chunk duration in minutes (20.0 restaurant, 30.0 otherwise)",
    )
    parser.add_argument(
        "--overlap-secs",
        type=float,
        default=chunk.AudioChunkPlanner.DEFAULT_OVERLAP_DURATION_SECS,
        help="Overlap seconds between consecutive chunks (default: 0.0)",
    )
    parser.add_argument(
        "--serve",
        action="store_true",
        help="Run local HTTP companion bridge",
    )
    parser.add_argument(
        "--audio-root",
        type=str,
        default=None,
        help=f"Explicit audiox dir override (default: {default_audio_root})",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=chunk.AudioxBridgeHandler.DEFAULT_PORT,
    )
    return parser


def build_parser(default_audio_root: Path) -> argparse.ArgumentParser:
    """Compatibility wrapper for buildParser."""
    return buildParser(default_audio_root)


def formatWorkspaceReceiptPath(target: Path, projects_root: Path) -> str:
    """Format target as a workspace-relative POSIX path under projects_root."""
    abs_target = Path(target).expanduser().absolute()
    abs_root = Path(projects_root).expanduser().resolve()
    for cand in (abs_target, abs_target.resolve()):
        try:
            return cand.relative_to(abs_root).as_posix()
        except ValueError:
            continue
    return abs_target.as_posix()


def format_workspace_receipt_path(target: Path, projects_root: Path) -> str:
    """Compatibility wrapper for formatWorkspaceReceiptPath."""
    return formatWorkspaceReceiptPath(target, projects_root)


def emitOutputReceipts(
    in_path: Path, res: Dict[str, Any], projects_root: Path
) -> List[str]:
    """Print workspace-relative Output path receipts for progress and chunks."""
    out_dir = Path(in_path).expanduser().absolute().parent
    prog_rel = formatWorkspaceReceiptPath(
        out_dir / chunk.FfmpegChunkEngine.PROGRESS_FILENAME, projects_root
    )
    lines: List[str] = [f"Output: {prog_rel}"]
    for item in res.get("chunks") or []:
        fname = str(item.get("filename") or "").strip()
        if fname:
            chunk_rel = formatWorkspaceReceiptPath(
                out_dir / fname, projects_root
            )
            lines.append(f"Output: {chunk_rel}")
    for line in lines:
        print(line, flush=True)
    return lines


def emit_output_receipts(
    in_path: Path, res: Dict[str, Any], projects_root: Path
) -> List[str]:
    """Compatibility wrapper for emitOutputReceipts."""
    return emitOutputReceipts(in_path, res, projects_root)


def runCli(
    argv: Optional[Sequence[str]] = None,
    engine: Optional[chunk.FfmpegChunkEngine] = None,
    projects_root: Optional[Path] = None,
) -> int:
    """Execute one-shot chunking or --serve bridge; return POSIX exit code."""
    boot_paths = core.AudioxWorkspacePaths(projects_root=projects_root)
    parser = buildParser(boot_paths.defaultAudioRoot())
    args = parser.parse_args(list(argv) if argv is not None else None)

    paths = core.AudioxWorkspacePaths(
        projects_root=projects_root,
        domain_project=args.project,
        explicit_audio_root=args.audio_root,
    )
    eff_engine = engine or chunk.FfmpegChunkEngine()
    audio_root = paths.defaultAudioRoot()

    if args.serve:
        host = chunk.AudioxBridgeHandler.DEFAULT_HOST
        server = chunk.AudioxBridgeHandler.createServer(
            audio_root=audio_root,
            engine=eff_engine,
            host=host,
            port=args.port,
            projects_root=paths.projects_root,
        )
        endpoint = f"{HTTP_SCHEME}{host}:{args.port}"
        print(
            f"[audiox bridge v2.0] Listening on {endpoint} "
            f"(projects_root: {paths.projects_root} | "
            f"default audio_root: {audio_root})",
            flush=True,
        )
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\n[audiox bridge] Shut down.")
            return 0
        return 0

    if not args.input_file:
        parser.error(
            "Provide input_file (e.g. item_dir/original.m4a) or pass --serve."
        )

    in_path = Path(args.input_file)
    res = eff_engine.processAudioFile(
        in_path=in_path,
        chunk_mins=args.chunk_mins,
        overlap_secs=args.overlap_secs,
        profile=args.profile,
        switch_profiles=args.switch_profiles,
    )
    if res.get("phase") == "error":
        return 1
    emitOutputReceipts(in_path, res, paths.projects_root)
    return 0


def run_cli(
    argv: Optional[Sequence[str]] = None,
    engine: Optional[chunk.FfmpegChunkEngine] = None,
    projects_root: Optional[Path] = None,
) -> int:
    """Compatibility wrapper for runCli."""
    return runCli(argv=argv, engine=engine, projects_root=projects_root)


def main() -> None:
    """CLI entrypoint exiting with runCli status code."""
    sys.exit(runCli())


if __name__ == "__main__":
    main()
