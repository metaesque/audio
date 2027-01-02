#!/usr/bin/env python3
"""Zero-CWD CLI for audiox chunk cleanup, timestamp alignment, and retirement."""

import argparse
import json
from pathlib import Path
import sys
from typing import Optional, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
COMMON_LIB = PROJECT_ROOT.parent / "core" / "lib" / "python"
LIB_PYTHON = PROJECT_ROOT / "lib" / "python"
for _p in (COMMON_LIB, LIB_PYTHON):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import chunk  # ChunkTimestampNormalizer, ChunkTranscriptRepairer  # noqa: E402
from mxy.audio import core  # AudioRecordingCleaner, AudioxWorkspacePaths  # noqa: E402

BYTES_PER_MIB: float = 1024.0 * 1024.0


def buildParser(paths: core.AudioxWorkspacePaths) -> argparse.ArgumentParser:
    """Build CLI argument parser anchored via AudioxWorkspacePaths."""
    default_audio_dir = paths.defaultAudioRoot()
    parser = argparse.ArgumentParser(
        description=(
            "Purge regenerable audiox intermediates, calibrate chunk/meeting "
            "timestamps, sync symlinks, or retire ext/ and top-level shims."
        )
    )
    parser.add_argument(
        "paths",
        nargs="*",
        default=None,
        help=f"Item or collection dirs to process (default: {default_audio_dir})",
    )
    parser.add_argument(
        "--projects-root",
        default=None,
        metavar="PATH",
        help="Optional PROJECTS_ROOT override.",
    )
    parser.add_argument(
        "--project",
        type=str,
        default="hcip",
        help="Domain project when paths are omitted (default: hcip)",
    )
    parser.add_argument(
        "--collections",
        nargs="*",
        default=None,
        help="Optional collection slugs to scope timestamp calibration.",
    )
    parser.add_argument(
        "--repair-timestamps",
        action="store_true",
        help="Calibrate part and transcript.md timestamps against ffprobe durations.",
    )
    parser.add_argument(
        "--acoustic",
        dest="use_acoustic",
        action="store_true",
        default=True,
        help="Enable ffmpeg silencedetect speech-onset anchoring (default).",
    )
    parser.add_argument(
        "--no-acoustic",
        dest="use_acoustic",
        action="store_false",
        help="Disable ffmpeg silencedetect speech-onset anchoring.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit machine-readable JSON summary for timestamp calibration.",
    )
    parser.add_argument(
        "--retire-ext",
        action="store_true",
        help="Remove retired audio/ext/, MV3 manifests, and vendored JS.",
    )
    parser.add_argument(
        "--retire-shims",
        action="store_true",
        help="Remove retired top-level mxy.audio shims, shim tests, and *.bak.",
    )
    parser.add_argument(
        "-n",
        "--dry-run",
        action="store_true",
        help="Preview removable files, repairs, and symlink updates without writes",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Print only aggregate summary lines",
    )
    return parser


def build_parser(paths: core.AudioxWorkspacePaths) -> argparse.ArgumentParser:
    """Compatibility wrapper for buildParser."""
    return buildParser(paths)


def _formatDriftNote(res: dict) -> str:
    """Format before->after max timestamp drift note when available."""
    before = res.get("last_ts_before")
    after = res.get("last_ts_after")
    drift = int(res.get("max_drift_sec") or 0)
    if before is None or after is None or (before == after and drift == 0):
        return ""
    fmt = chunk.ChunkTimestampNormalizer.formatTimestamp
    return f" ({fmt(before)} -> {fmt(after)}, max drift {drift}s)"


def _printRepairSummary(summary: dict, dry_run: bool, quiet: bool) -> None:
    """Print per-item and aggregate timestamp repair summary lines."""
    tag = "[REPAIR DRY-RUN]" if dry_run else "[REPAIR]"
    if not quiet:
        for res in summary["results"]:
            p_cnt = len(res["parts_updated"])
            r_cnt = len(res["parts_rescaled"])
            tr_note = " + transcript.md" if res["transcript_updated"] else ""
            drift_note = _formatDriftNote(res)
            if p_cnt > 0 or res["transcript_updated"]:
                print(
                    f"  {tag} {res['item']}/ -> {p_cnt} part(s) updated"
                    f" ({r_cnt} rescaled){tr_note}{drift_note}"
                )
            else:
                print(f"  [SKIP:OK] {res['item']}/ (timestamps already canonical)")
    print(
        f"{tag} Inspected {summary['items_inspected']} item(s): "
        f"{summary['parts_updated_count']} part(s) updated "
        f"({summary['parts_rescaled_count']} rescaled), "
        f"{summary['transcripts_updated_count']} transcript.md re-stitched"
    )


def _printCleanSummary(summary: dict, dry_run: bool, quiet: bool) -> None:
    """Print per-item and aggregate chunk cleanup summary lines."""
    mode_tag = "[DRY-RUN]" if dry_run else "[CLEAN]"
    if not quiet:
        for res in summary["results"]:
            name = res["name"]
            sym_note = (
                f" [symlink -> {res['symlink_target']}]"
                if res.get("symlink_updated")
                else ""
            )
            if res["eligible"] and res["removed_names"]:
                mb = res["reclaimed_bytes"] / BYTES_PER_MIB
                cnt = len(res["removed_names"])
                print(
                    f"  {mode_tag} {name}/ -> {cnt} file(s)"
                    f" ({mb:.2f} MiB){sym_note}"
                )
            elif res["already_cleaned"]:
                print(
                    f"  [SKIP:CLEAN] {name}/ (0 intermediates"
                    f" remaining){sym_note}"
                )
            else:
                why = "; ".join(res["reasons"])
                print(f"  [SKIP:HOLD]  {name}/ ({why}){sym_note}")

    total_mb = summary["reclaimed_bytes"] / BYTES_PER_MIB
    print(
        f"{mode_tag} Inspected {summary['inspected_count']} dir(s): "
        f"{summary['cleaned_dirs_count']} cleaned, "
        f"{summary['already_clean_count']} already clean, "
        f"{summary['skipped_incomplete_count']} held | "
        f"{summary['removed_files_count']} file(s) ({total_mb:.2f} MiB) | "
        f"{summary['symlinks_updated_count']} symlink(s) synced"
    )


def runCli(argv: Optional[Sequence[str]] = None) -> int:
    """Execute timestamp calibration, chunk cleanup, or shim/ext retirement."""
    boot_paths = core.AudioxWorkspacePaths()
    args = buildParser(boot_paths).parse_args(argv)
    proj_root = (
        Path(args.projects_root).expanduser().resolve()
        if args.projects_root
        else None
    )
    paths = core.AudioxWorkspacePaths(
        projects_root=proj_root, domain_project=args.project
    )

    if args.repair_timestamps:
        rep = chunk.ChunkTranscriptRepairer.repairProjectTimestamps(
            paths.projects_root,
            project_name=args.project,
            collections=args.collections,
            item_paths=args.paths or None,
            dry_run=bool(args.dry_run),
            use_acoustic=bool(args.use_acoustic),
        )
        if args.as_json:
            print(json.dumps(rep, indent=2, ensure_ascii=False))
        else:
            _printRepairSummary(rep, bool(args.dry_run), bool(args.quiet))
        return 0

    if args.retire_ext:
        ret = core.AudioRecordingCleaner.retireLegacyExtension(
            paths.project_root, dry_run=bool(args.dry_run)
        )
        r_tag = "[RETIRE-EXT DRY-RUN]" if args.dry_run else "[RETIRE-EXT]"
        mb = ret["reclaimed_bytes"] / BYTES_PER_MIB
        print(
            f"{r_tag} Removed {ret['removed_files_count']} file(s) and "
            f"{ret['removed_dirs_count']} dir(s) ({mb:.2f} MiB)"
        )
        for rel in ret["removed_rel_paths"]:
            print(f"Output: {rel}")
        if not args.paths:
            return 0

    if args.retire_shims:
        ret = core.AudioRecordingCleaner.retireTopLevelShims(
            paths.project_root, dry_run=bool(args.dry_run)
        )
        s_tag = "[RETIRE-SHIMS DRY-RUN]" if args.dry_run else "[RETIRE-SHIMS]"
        mb = ret["reclaimed_bytes"] / BYTES_PER_MIB
        print(
            f"{s_tag} Removed {ret['removed_files_count']} file(s) "
            f"({mb:.2f} MiB)"
        )
        if not args.quiet:
            for rel in ret["removed_rel_paths"]:
                print(f"Output: {rel}")
        if not args.paths:
            return 0

    targets = args.paths if args.paths else [str(paths.defaultAudioRoot())]
    summary = core.AudioRecordingCleaner.cleanTargets(
        targets, dry_run=bool(args.dry_run)
    )
    _printCleanSummary(summary, bool(args.dry_run), bool(args.quiet))
    return 0


def run_cli(argv: Optional[Sequence[str]] = None) -> int:
    """Compatibility wrapper for runCli."""
    return runCli(argv=argv)


def main(argv: Optional[Sequence[str]] = None) -> None:
    """CLI entrypoint exiting with runCli status code."""
    sys.exit(runCli(argv=argv))


if __name__ == "__main__":
    main()
