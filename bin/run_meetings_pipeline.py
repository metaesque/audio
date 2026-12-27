#!/usr/bin/env python3
"""Zero-CWD CLI orchestrating chained multi-wave HCIP meeting sprints."""

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any, Callable, Dict, Mapping, Optional, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _cand in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _cand.is_dir() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

from mxy.audio import core, corpus  # AudioxWorkspacePaths, MeetingPipelineChainer, MeetingWavePacker, PipelinePreflight, ReadinessAuditor, ReadinessTableFormatter, SpeakerPatcher  # noqa: E402

HttpPostFn = Callable[[str, Mapping[str, Any], Mapping[str, str]], Dict[str, Any]]
IndexRunnerFn = Callable[[Path, str], Dict[str, Any]]


def resolveWorkspacePython(projects_root: Optional[Path] = None) -> str:
    """Resolve active workspace virtualenv python3 ahead of /usr/bin/python3."""
    eff_root = projects_root if projects_root is not None else PROJECTS_ROOT
    return corpus.MeetingPipelineChainer.resolveWorkspacePython(eff_root)


def resolve_workspace_python(projects_root: Optional[Path] = None) -> str:
    """Compatibility wrapper for resolveWorkspacePython."""
    return resolveWorkspacePython(projects_root=projects_root)


def buildParser() -> argparse.ArgumentParser:
    """Build Zero-CWD CLI parser for autonomous multi-wave meeting chaining."""
    parser = argparse.ArgumentParser(
        description=(
            "Audit HCIP meeting readiness, repair chunk timestamps, partition "
            "clean synthesis waves, and auto-rotate waves onto /composer-queue."
        )
    )
    parser.add_argument("--projects-root", default=None, metavar="PATH")
    parser.add_argument("-p", "--project", default="hcip", metavar="SLUG")
    parser.add_argument(
        "--collections",
        nargs="*",
        default=None,
        help="Optional collection slugs (default: meetings).",
    )
    parser.add_argument(
        "--target-version", type=int, default=None, metavar="VER"
    )
    parser.add_argument(
        "--tier",
        choices=("frontier", "standard", "mechanical", "fast"),
        default=corpus.MeetingWavePacker.DEFAULT_SYNTHESIS_TIER,
        help="Synthesis capability tier for Layer-A and Layer-B waves.",
    )
    parser.add_argument(
        "--model",
        default=None,
        metavar="MODEL",
        help=(
            "Optional picker model override or effort-only to omit model "
            "switching and rely on active browser model plus gear tags."
        ),
    )
    parser.add_argument(
        "--gear", type=str.upper, choices=("LOW", "MED", "HIGH"), default=None,
        help="Optional transcription wave gear override (LOW, MED, HIGH).",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Print <=80-col stage-grouped readiness tables and chain status.",
    )
    parser.add_argument(
        "--transcribe-only",
        "--transcribe",
        action="store_true",
        dest="transcribe_only",
        help="Run raw M4A chunk transcription waves without speaker blocking.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview multi-wave plan without writing files or enqueuing.",
    )
    parser.add_argument(
        "--plan-only",
        action="store_true",
        help="Write wave packs and SPRINT manifests without enqueuing Wave 1.",
    )
    parser.add_argument(
        "--stage-only",
        action="store_true",
        help="Stage Wave 1 onto /composer-queue without auto-sending.",
    )
    parser.add_argument(
        "--allow-unknown-speakers",
        action="store_true",
        help="Allow synthesis waves when unknown speaker labels remain.",
    )
    parser.add_argument(
        "--strict-all-speakers",
        action="store_true",
        help="Block all synthesis waves if any sibling has unknown speakers.",
    )
    parser.add_argument(
        "--no-repair-timestamps",
        action="store_true",
        help="Skip automatic preflight chunk timestamp repair.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force Layer-A and Layer-B re-synthesis on completed meetings.",
    )
    parser.add_argument(
        "--bridge-url",
        default=corpus.SpeakerPatcher.DEFAULT_BRIDGE_URL,
        metavar="URL",
        help="Companion bridge base URL hosting /composer-queue.",
    )
    parser.add_argument("--json", action="store_true", dest="as_json")
    return parser


def build_parser() -> argparse.ArgumentParser:
    """Compatibility wrapper for buildParser."""
    return buildParser()


def _printStatusReport(status_obj: Mapping[str, Any], out: Any) -> None:
    """Render <=80-col stage-grouped readiness tables and chain footer."""
    rendered = corpus.ReadinessTableFormatter.renderPipelineStatus(
        status_obj, include_items=True
    )
    print(rendered, file=out)
    chain = status_obj.get("active_chain")
    if isinstance(chain, Mapping) and chain.get("recovery_reason"):
        if chain.get("recovered") and chain.get("persisted") is False:
            tag = "STALE-LOCK READ-ONLY"
        elif chain.get("recovered"):
            tag = "LOCK-RECOVERED"
        else:
            tag = "LAST-LOCK-RECOVERY"
        msg = (
            f"  [{tag}] Reason={chain['recovery_reason']} | "
            f"Status={chain.get('status') or 'RECOVERED'}"
        )
        for line in corpus.ReadinessTableFormatter.wrapBannerLines(
            msg, corpus.ReadinessTableFormatter.MAX_WIDTH, "    "
        ):
            print(line, file=out)


def _printPreflightBanners(res: Mapping[str, Any], out: Any) -> None:
    """Print lock recovery, timestamp repair, speaker gate, and deferred table."""
    lock_rec = res.get("lock_recovery")
    if isinstance(lock_rec, Mapping) and lock_rec.get("recovered"):
        sid_part = (
            f" | Sprint={lock_rec['active_sprint_id']}"
            if lock_rec.get("active_sprint_id")
            else ""
        )
        rec_msg = (
            f"[MEETINGS-CHAIN RECOVERED] Cleared stale RUNNING lock "
            f"(reason={lock_rec.get('reason', 'stale_lock')}, "
            f"new_status={lock_rec.get('new_status', 'RECOVERED')}){sid_part}"
        )
        for line in corpus.ReadinessTableFormatter.wrapBannerLines(
            rec_msg, corpus.ReadinessTableFormatter.MAX_WIDTH, "  "
        ):
            print(line, file=out)
    rep_line = corpus.PipelinePreflight.formatRepairSummary(
        res.get("timestamp_repair") or {}
    )
    if rep_line:
        print(rep_line, file=out)
    spk = res.get("speaker_gate") or {}
    if (
        not res.get("transcribe_only")
        and spk.get("has_unknowns")
        and spk.get("message")
    ):
        for line in corpus.ReadinessTableFormatter.wrapBannerLines(
            str(spk["message"])
        ):
            print(line, file=out)
    deferred = res.get("deferred_sanitize") or ()
    if not res.get("transcribe_only") and deferred:
        tbl = corpus.PipelinePreflight.renderDeferredTable(
            deferred,
            project_name=str(res.get("project") or "hcip"),
            collections=list(res.get("collections") or ("meetings",)),
        )
        if tbl:
            print(tbl, file=out)


def _printRunReport(
    res: Mapping[str, Any], dry_run: bool, plan_only: bool, out: Any
) -> None:
    """Render multi-wave execution summary, wave schedule, and receipts."""
    _printPreflightBanners(res, out)
    tag = (
        "[MEETINGS-CHAIN DRY-RUN]"
        if dry_run
        else ("[MEETINGS-CHAIN PLAN]" if plan_only else "[MEETINGS-CHAIN]")
    )
    scan = res["scan"]
    mode_sfx = " | Mode=TRANSCRIBE" if res.get("transcribe_only") else ""
    tier_lbl = res.get("synthesis_tier", "standard")
    raw_syn_model = res.get("synthesis_model")
    model_lbl = (
        "effort-only"
        if raw_syn_model == ""
        else str(raw_syn_model or "4 Neon")
    )
    print(
        f"{tag} Project={res['project']} (v{res['target_version']}) | "
        f"Tier={tier_lbl} ({model_lbl}) | Waves={res['wave_count']} | "
        f"Transcribe={scan['pending_transcribe']} | "
        f"LayerA={scan['pending_layer_a']} | "
        f"LayerB={scan['pending_layer_b']}{mode_sfx}",
        file=out,
    )
    for w in res["waves"]:
        has_m = "model" in w or "model" in w["manifest"]
        raw_wm = w.get("model") if "model" in w else w["manifest"].get("model")
        w_model = (
            str(raw_wm)
            if raw_wm
            else ("effort-only" if has_m else "4 Neon")
        )
        w_gear = w.get("gear") or "HIGH"
        print(
            f"  [WAVE {w['wave_index']:02d} {w['phase'].upper()}] "
            f"{w['sprint_id']} | {w_model} {w_gear} | "
            f"{w['batch_count']} batch(es) | "
            f"context={w['induced_context_bytes']} B -> {w['sprint_file_rel']}",
            file=out,
        )
    enq = res.get("enqueued_wave")
    if isinstance(enq, Mapping):
        print(
            f"[MEETINGS-CHAIN ENQUEUED] {enq['sprint_id']} -> "
            f"{enq['endpoint']}",
            file=out,
        )
    fin = res.get("finalization")
    if isinstance(fin, Mapping):
        print(
            f"[MEETINGS-CHAIN FINALIZED] Assembled={fin['assembled_items']} | "
            f"HTML={fin['html_rendered_count']} | "
            f"Indexes={fin['corpus_indexes'].get('ok', False)}",
            file=out,
        )
    if not dry_run:
        rels = list(res.get("outputs") or ())
        if res.get("queue_rel"):
            rels.append(str(res["queue_rel"]))
        for rel in dict.fromkeys(rels):
            print(f"  Output: {rel}", file=out)


def runCli(
    argv: Optional[Sequence[str]] = None,
    http_post_fn: Optional[HttpPostFn] = None,
    index_runner: Optional[IndexRunnerFn] = None,
    out_stream: Any = None,
) -> int:
    """Execute status check or autonomous multi-wave HCIP meeting chainer."""
    out = out_stream if out_stream is not None else sys.stdout
    args = buildParser().parse_args(argv)
    proj_root = (
        Path(args.projects_root).expanduser().resolve()
        if args.projects_root
        else None
    )
    paths = core.AudioxWorkspacePaths(
        projects_root=proj_root, domain_project=args.project
    )
    cols = (
        tuple(corpus.ReadinessAuditor.normalizeCollections(args.collections))
        if args.collections
        else corpus.MeetingPipelineChainer.DEFAULT_COLLECTIONS
    )
    chainer = corpus.MeetingPipelineChainer(paths=paths)

    if args.status:
        st = chainer.getPipelineStatus(
            project_name=args.project,
            collections=cols,
            read_only=True,
        )
        if args.as_json:
            print(
                json.dumps(st, indent=2, default=str, ensure_ascii=False),
                file=out,
            )
        else:
            _printStatusReport(st, out)
        return 0

    mode = "stage" if args.stage_only else "send"
    res = chainer.startPipeline(
        project_name=args.project,
        collections=cols,
        target_version=args.target_version,
        allow_unknown_speakers=bool(args.allow_unknown_speakers),
        transcribe_only=bool(args.transcribe_only),
        force=bool(args.force),
        dry_run=bool(args.dry_run),
        plan_only=bool(args.plan_only),
        enqueue_mode=mode,
        bridge_url=args.bridge_url,
        http_post_fn=http_post_fn,
        index_runner=index_runner,
        tier=args.tier,
        model=args.model,
        repair_timestamps=not bool(args.no_repair_timestamps),
        strict_all_speakers=bool(args.strict_all_speakers),
        gear=args.gear,
    )
    if res["blocked"]:
        if args.as_json:
            print(
                json.dumps(res, indent=2, default=str, ensure_ascii=False),
                file=out,
            )
        else:
            _printPreflightBanners(res, out)
        return 2
    if args.as_json:
        print(
            json.dumps(res, indent=2, default=str, ensure_ascii=False),
            file=out,
        )
    else:
        _printRunReport(res, bool(args.dry_run), bool(args.plan_only), out)
    return 0


def run_cli(
    argv: Optional[Sequence[str]] = None,
    http_post_fn: Optional[HttpPostFn] = None,
    index_runner: Optional[IndexRunnerFn] = None,
    out_stream: Any = None,
) -> int:
    """Compatibility wrapper for runCli."""
    return runCli(
        argv=argv,
        http_post_fn=http_post_fn,
        index_runner=index_runner,
        out_stream=out_stream,
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entrypoint re-executing inside workspace venv when on system python3."""
    if (
        argv is None
        and sys.executable == "/usr/bin/python3"
        and os.environ.get("WMC_VENV_REEXECED") != "1"
    ):
        target_py = resolveWorkspacePython(PROJECTS_ROOT)
        if target_py != "/usr/bin/python3" and os.access(target_py, os.X_OK):
            env = dict(os.environ, WMC_VENV_REEXECED="1")
            os.execve(target_py, [target_py, *sys.argv], env)
    return runCli(argv=argv)


if __name__ == "__main__":
    sys.exit(main())
