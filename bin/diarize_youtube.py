#!/usr/bin/env python3
"""Zero-CWD CLI for YouTube and Moonshots speaker-attributed diarization."""

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _cand in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _cand.is_dir() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

from mxy.audio import chunk, core, corpus  # AudioxWorkspacePaths, BridgeWaveClient, ReadinessAuditor, YtAudioChunkSlicer, YtDiarizePipeline  # noqa: E402


def buildParser() -> argparse.ArgumentParser:
    """Build Zero-CWD CLI parser for YouTube audio diarization waves."""
    parser = argparse.ArgumentParser(
        description=(
            "Download YouTube audio to auto-cleaned scratch, extract speaker "
            "hints, slice PTS chunks, and export diarized transcription waves."
        )
    )
    parser.add_argument("--projects-root", default=None, metavar="PATH")
    parser.add_argument("-p", "--project", default="hcip", metavar="SLUG")
    parser.add_argument(
        "-c",
        "--collection",
        "--collections",
        dest="collections",
        nargs="+",
        default=None,
        metavar="SLUG",
        help="Target collection slug(s) (default: moonshots).",
    )
    parser.add_argument(
        "--since",
        default=None,
        metavar="YYYY-MM-DD",
        help="Inclusive publish_date lower bound (YYYY-MM-DD or YYYYMMDD).",
    )
    parser.add_argument(
        "--until",
        default=None,
        metavar="YYYY-MM-DD",
        help="Inclusive publish_date upper bound (YYYY-MM-DD or YYYYMMDD).",
    )
    parser.add_argument(
        "--item",
        default=None,
        metavar="SLUG",
        help="Filter to one episode folder slug, 11-char video ID, or URL.",
    )
    parser.add_argument(
        "-n",
        "--limit",
        type=int,
        default=None,
        metavar="N",
        help="Upgrade at most N eligible items in this invocation.",
    )
    parser.add_argument(
        "--chunk-mins",
        type=float,
        default=None,
        metavar="MINS",
        help="Optional chunk window length in minutes (default: profile auto).",
    )
    parser.add_argument(
        "--gear",
        type=str.upper,
        choices=("LOW", "MED", "HIGH"),
        default=None,
        help="Optional transcription wave gear override (LOW, MED, HIGH).",
    )
    parser.add_argument(
        "--model",
        default=None,
        metavar="MODEL",
        help="Optional picker model label or effort-only.",
    )
    parser.add_argument(
        "--stage-next",
        action="store_true",
        help="Stage wave 1 onto Hodo /composer-queue after export.",
    )
    parser.add_argument(
        "--bridge-url",
        default=corpus.BridgeWaveClient.DEFAULT_BRIDGE_URL,
        metavar="URL",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Print collection readiness and transcript provenance audit.",
    )
    parser.add_argument(
        "--stamp-provenance",
        action="store_true",
        help="Backfill item_meta.json caption_auto vs audio_diarized records.",
    )
    parser.add_argument(
        "-n-dry",
        "--dry-run",
        action="store_true",
        help="Preview planned upgrades and waves without mutating disk.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-slice and re-export waves even for audio_diarized items.",
    )
    parser.add_argument("--json", action="store_true", dest="as_json")
    return parser


def build_parser() -> argparse.ArgumentParser:
    """Compatibility alias for buildParser."""
    return buildParser()


def _resolveCollections(raw_cols: Optional[Sequence[str]]) -> List[str]:
    """Normalize CLI --collection/--collections tokens defaulting to moonshots."""
    if not raw_cols:
        return ["moonshots"]
    return list(corpus.ReadinessAuditor.normalizeCollections(raw_cols))


def _runStatusMode(
    paths: core.AudioxWorkspacePaths,
    project: str,
    collections: Sequence[str],
    as_json: bool,
) -> int:
    """Audit collection readiness and provenance counts."""
    auditor = corpus.ReadinessAuditor(paths=paths)
    report = auditor.auditCollections(
        project_name=project, collections=collections
    )
    if as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    print(auditor.renderStatusTable(report, include_items=True))
    print(
        f"[YT-PROVENANCE-SUMMARY] caption_auto={report['caption_auto_count']} | "
        f"audio_diarized={report['audio_diarized_count']} | "
        f"needs_upgrade={report['needs_diarize_upgrade_count']}"
    )
    return 0


def runCli(
    argv: Optional[Sequence[str]] = None,
    slicer: Optional[chunk.YtAudioChunkSlicer] = None,
    http_post_fn: Optional[
        Callable[[str, Mapping[str, Any], Mapping[str, str]], Dict[str, Any]]
    ] = None,
) -> int:
    """Execute diarize_youtube CLI workflow and return POSIX exit status."""
    args = buildParser().parse_args(
        list(argv) if argv is not None else sys.argv[1:]
    )
    proj_root = (
        Path(args.projects_root).expanduser().resolve()
        if args.projects_root
        else None
    )
    paths = core.AudioxWorkspacePaths(
        projects_root=proj_root, domain_project=args.project
    )
    try:
        cols = _resolveCollections(args.collections)
        if args.status:
            return _runStatusMode(paths, args.project, cols, args.as_json)
        pipeline = corpus.YtDiarizePipeline(
            paths=paths, slicer=slicer, http_post_fn=http_post_fn
        )
        if args.stamp_provenance:
            res = pipeline.stampCollectionProvenance(
                project_name=args.project,
                collections=cols,
                since=args.since,
                until=args.until,
                item_query=args.item,
                dry_run=args.dry_run,
            )
        else:
            res = pipeline.runPipeline(
                project_name=args.project,
                collections=cols,
                since=args.since,
                until=args.until,
                item_query=args.item,
                limit=args.limit,
                chunk_mins=args.chunk_mins,
                model=args.model,
                gear=args.gear,
                stage_next=args.stage_next,
                bridge_url=args.bridge_url,
                force=args.force,
                dry_run=args.dry_run,
            )
    except ValueError as exc:
        print(f"[yt-diarize] Error: {exc}", file=sys.stderr)
        return 2

    if args.as_json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print(corpus.YtDiarizePipeline.renderSummaryReport(res))
    return 0


def run_cli(argv: Optional[Sequence[str]] = None) -> int:
    """Compatibility alias for runCli."""
    return runCli(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Standard script entrypoint forwarding to runCli."""
    return runCli(argv)


if __name__ == "__main__":
    raise SystemExit(runCli())
