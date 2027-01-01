#!/usr/bin/env python3
"""Zero-CWD CLI auditing, triaging, and resolving unknown speakers."""

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any, Callable, Mapping, Optional, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _cand in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _cand.is_dir() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

from mxy.audio import core, corpus  # AudioxWorkspacePaths, MeetingPipelineChainer, SpeakerAuditor, SpeakerPatcher, SpeakerSanitizerServer  # noqa: E402
from mxy.core import platform  # DesktopLauncher  # noqa: E402

HTTP_SCHEME: str = "http" + "://"


def buildParser() -> argparse.ArgumentParser:
    """Build Zero-CWD CLI parser for speaker auditing, triage, and patching."""
    parser = argparse.ArgumentParser(
        description=(
            "Audit unknown speaker labels, export/apply 1-file speaker triage "
            "maps, infer 2-person context maps, launch browser UI, or prompt."
        )
    )
    parser.add_argument("--projects-root", default=None, metavar="PATH")
    parser.add_argument("-p", "--project", default="hcip", metavar="SLUG")
    parser.add_argument(
        "--collections",
        nargs="*",
        default=None,
        help="Collection slugs to scan (default: meetings).",
    )
    parser.add_argument(
        "--audit",
        action="store_true",
        help="Print read-only unknown-speaker audit table and sample turns.",
    )
    parser.add_argument(
        "--ui",
        action="store_true",
        help="Launch loopback browser speaker sanitizer UI with audio playback.",
    )
    parser.add_argument(
        "--host",
        default=corpus.SpeakerSanitizerServer.DEFAULT_HOST,
        help="Loopback bind host for --ui (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=corpus.SpeakerSanitizerServer.DEFAULT_PORT,
        help="Loopback bind port for --ui (default: 7706).",
    )
    parser.add_argument(
        "--no-open",
        action="store_true",
        help="Do not automatically open the browser when launching --ui.",
    )
    parser.add_argument(
        "--export-triage",
        action="store_true",
        help="Export consolidated SPEAKER_TRIAGE.md and speaker_resolutions.json.",
    )
    parser.add_argument(
        "--apply-triage",
        action="store_true",
        help="Apply confirmed speaker names from speaker_resolutions.json or --map-file.",
    )
    parser.add_argument(
        "--map-file",
        default=None,
        metavar="PATH",
        help="Explicit JSON or ItemSlug:Old=New map file for --apply-triage.",
    )
    parser.add_argument(
        "--auto-context",
        action="store_true",
        help="Infer unambiguous 2-person speaker maps from context.md and slugs.",
    )
    parser.add_argument(
        "--no-samples",
        action="store_true",
        help="Omit 3-exchange dialogue samples in --audit table output.",
    )
    parser.add_argument(
        "--map",
        action="append",
        default=None,
        dest="map_specs",
        metavar="OLD=NEW",
        help="Deterministic speaker mapping (Old=New or ItemSlug:Old=New).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview transcript and context updates without writing files.",
    )
    parser.add_argument("--json", action="store_true", dest="as_json")
    return parser


def build_parser() -> argparse.ArgumentParser:
    """Compatibility wrapper for buildParser."""
    return buildParser()


def _emitPatchReceipts(
    res: Mapping[str, Any], mode_tag: str, out: Any
) -> None:
    """Print deterministic patch summary line and workspace-relative outputs."""
    suffix = " DRY-RUN" if res.get("dry_run") else ""
    cols = ",".join(str(c) for c in (res.get("collections") or ()))
    print(
        f"[{mode_tag}{suffix}] Project={res['project']} | "
        f"Collections={cols} | PatchedItems={res['patched_item_count']} | "
        f"TurnReplacements={res['total_turn_replacements']}",
        file=out,
    )
    for rel in res.get("outputs") or ():
        print(f"  Output: {rel}", file=out)


def _emitTriageExportReceipts(res: Mapping[str, Any], out: Any) -> None:
    """Print 1-file triage export summary and workspace-relative outputs."""
    suffix = " DRY-RUN" if res.get("dry_run") else ""
    cols = ",".join(str(c) for c in (res.get("collections") or ()))
    print(
        f"[AUDIOX-SPEAKERS-TRIAGE-EXPORT{suffix}] Project={res['project']} | "
        f"Collections={cols} | FlaggedItems={res['flagged_item_count']} | "
        f"UnknownLabels={res['unknown_label_count']} | "
        f"UnknownTurns={res['unknown_turn_count']}",
        file=out,
    )
    for rel in res.get("outputs") or ():
        print(f"  Output: {rel}", file=out)


def _emitAutoContextSummary(auto_rep: Mapping[str, Any], out: Any) -> None:
    """Print zero-backtick proposed 2-person mappings and skipped reasons."""
    print(
        f"[AUDIOX-SPEAKERS-AUTO-CONTEXT] "
        f"Proposed={auto_rep['proposed_item_count']} | "
        f"Skipped={auto_rep['skipped_item_count']} | "
        f"Clean={auto_rep['clean_item_count']}",
        file=out,
    )
    for item in auto_rep.get("proposed_items") or ():
        for spec in item.get("map_specs") or ():
            print(f"  Proposed ({item['source']}): {spec}", file=out)
    for item in auto_rep.get("skipped_items") or ():
        print(f"  Skipped ({item['reason']}): {item['item_name']}", file=out)


def _runUiMode(
    args: argparse.Namespace,
    paths: core.AudioxWorkspacePaths,
    auditor: corpus.SpeakerAuditor,
    patcher: corpus.SpeakerPatcher,
    out: Any,
    server_factory: Optional[Callable[..., Any]] = None,
    open_browser_fn: Optional[Callable[[str], Any]] = None,
) -> int:
    """Launch loopback browser speaker sanitizer UI and serve until Ctrl-C."""
    factory = server_factory or corpus.SpeakerSanitizerServer
    srv = factory(
        paths=paths,
        project_name=args.project,
        collections=args.collections,
        auditor=auditor,
        patcher=patcher,
        host=args.host,
        port=args.port,
        out_stream=out,
    )
    httpd = srv.createHttpServer(host=args.host, port=args.port)
    url = f"{HTTP_SCHEME}{args.host}:{args.port}"
    cols = ",".join(str(c) for c in (args.collections or ("meetings",)))
    print(
        f"[AUDIOX-SPEAKERS-UI] Listening on {url} | "
        f"Project={args.project} | Collections={cols}",
        file=out,
        flush=True,
    )
    if not args.no_open:
        opener = open_browser_fn or platform.DesktopLauncher().openUrl
        opener(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[AUDIOX-SPEAKERS-UI] Shut down.", file=out)
    finally:
        httpd.server_close()
    return 0


def _runAutoContextMode(
    args: argparse.Namespace,
    auditor: corpus.SpeakerAuditor,
    patcher: corpus.SpeakerPatcher,
    out: Any,
) -> int:
    """Infer 2-person speaker maps and apply or preview deterministic patches."""
    auto_rep = auditor.proposeAutoContextMappings(
        project_name=args.project, collections=args.collections
    )
    combined_specs = [
        *list(auto_rep.get("map_specs") or ()),
        *list(args.map_specs or ()),
    ]
    if combined_specs:
        try:
            parsed = patcher.parseMapSpecs(combined_specs)
        except ValueError as exc:
            print(f"[AUDIOX-SPEAKERS ERROR] {exc}", file=sys.stderr)
            return 2
        res = patcher.applyMappings(
            parsed,
            project_name=args.project,
            collections=args.collections,
            dry_run=bool(args.dry_run),
        )
    else:
        res = {
            "schema_version": 1,
            "project": args.project,
            "collections": list(auto_rep["collections"]),
            "dry_run": bool(args.dry_run),
            "patched_item_count": 0,
            "total_turn_replacements": 0,
            "patched_items": [],
            "outputs": [],
        }
    payload = {**res, "auto_context": auto_rep}
    if args.as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False), file=out)
    else:
        _emitAutoContextSummary(auto_rep, out)
        _emitPatchReceipts(payload, "AUDIOX-SPEAKERS-AUTO-CONTEXT", out)
    return 0


def _runAuditMode(
    args: argparse.Namespace, auditor: corpus.SpeakerAuditor, out: Any
) -> int:
    """Execute read-only speaker audit mode with optional --auto-context."""
    rep = auditor.auditCollections(
        project_name=args.project, collections=args.collections
    )
    if args.auto_context:
        auto_rep = auditor.proposeAutoContextMappings(
            project_name=args.project, collections=args.collections
        )
        rep = {**rep, "auto_context": auto_rep}
    if args.as_json:
        print(json.dumps(rep, indent=2, ensure_ascii=False), file=out)
    else:
        print(
            auditor.renderAuditTable(rep, include_samples=not args.no_samples),
            file=out,
        )
        if args.auto_context:
            _emitAutoContextSummary(rep["auto_context"], out)
    return 0


def _runTriageMode(
    args: argparse.Namespace,
    auditor: corpus.SpeakerAuditor,
    patcher: corpus.SpeakerPatcher,
    out: Any,
) -> int:
    """Execute --export-triage or --apply-triage (with optional --map-file)."""
    if args.export_triage:
        res = auditor.exportTriage(
            project_name=args.project,
            collections=args.collections,
            dry_run=bool(args.dry_run),
        )
        if args.as_json:
            print(json.dumps(res, indent=2, ensure_ascii=False), file=out)
        else:
            _emitTriageExportReceipts(res, out)
        return 0
    try:
        res = patcher.applyTriage(
            project_name=args.project,
            collections=args.collections,
            map_file=args.map_file,
            dry_run=bool(args.dry_run),
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"[AUDIOX-SPEAKERS ERROR] {exc}", file=sys.stderr)
        return 2
    if args.as_json:
        print(json.dumps(res, indent=2, ensure_ascii=False), file=out)
    else:
        _emitPatchReceipts(res, "AUDIOX-SPEAKERS-TRIAGE-APPLY", out)
    return 0


def runCli(
    argv: Optional[Sequence[str]] = None,
    input_fn: Optional[Callable[[str], str]] = None,
    out_stream: Any = None,
    is_tty: Optional[bool] = None,
    server_factory: Optional[Callable[..., Any]] = None,
    open_browser_fn: Optional[Callable[[str], Any]] = None,
) -> int:
    """Execute --ui, --audit, triage, --auto-context, --map, or TTY mode."""
    args = buildParser().parse_args(argv)
    out = out_stream if out_stream is not None else sys.stdout
    proj_root = (
        Path(args.projects_root).expanduser().resolve()
        if args.projects_root
        else None
    )
    paths = core.AudioxWorkspacePaths(
        projects_root=proj_root, domain_project=args.project
    )
    auditor = corpus.SpeakerAuditor(paths=paths)
    patcher = corpus.SpeakerPatcher(paths=paths, auditor=auditor)

    if args.ui:
        return _runUiMode(
            args,
            paths,
            auditor,
            patcher,
            out,
            server_factory=server_factory,
            open_browser_fn=open_browser_fn,
        )
    if args.audit:
        return _runAuditMode(args, auditor, out)
    if args.export_triage or args.apply_triage or args.map_file:
        return _runTriageMode(args, auditor, patcher, out)
    if args.auto_context:
        return _runAutoContextMode(args, auditor, patcher, out)
    if args.map_specs:
        try:
            parsed = patcher.parseMapSpecs(args.map_specs)
        except ValueError as exc:
            print(f"[AUDIOX-SPEAKERS ERROR] {exc}", file=sys.stderr)
            return 2
        res = patcher.applyMappings(
            parsed,
            project_name=args.project,
            collections=args.collections,
            dry_run=bool(args.dry_run),
        )
        if args.as_json:
            print(json.dumps(res, indent=2, ensure_ascii=False), file=out)
        else:
            _emitPatchReceipts(res, "AUDIOX-SPEAKERS-MAP", out)
        return 0

    eff_tty = (
        bool(is_tty)
        if is_tty is not None
        else (input_fn is not None or sys.stdin.isatty())
    )
    if not eff_tty:
        rep = auditor.auditCollections(
            project_name=args.project, collections=args.collections
        )
        print(auditor.renderAuditTable(rep, include_samples=False), file=out)
        if rep["flagged_item_count"] == 0:
            return 0
        print(
            "Non-interactive stdin detected; pass --ui, --audit, "
            "--export-triage, --apply-triage, --auto-context, or --map Old=New.",
            file=sys.stderr,
        )
        return 2

    res = patcher.runInteractive(
        project_name=args.project,
        collections=args.collections,
        input_fn=input_fn or input,
        out_stream=out,
        dry_run=bool(args.dry_run),
    )
    if args.as_json:
        print(json.dumps(res, indent=2, ensure_ascii=False), file=out)
    else:
        _emitPatchReceipts(res, "AUDIOX-SPEAKERS-RESOLVE", out)
    return 0


def run_cli(argv: Optional[Sequence[str]] = None) -> int:
    """Compatibility wrapper for runCli."""
    return runCli(argv=argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entrypoint re-executing inside workspace venv when on system python3."""
    if (
        argv is None
        and sys.executable == "/usr/bin/python3"
        and os.environ.get("WMC_VENV_REEXECED") != "1"
    ):
        target_py = corpus.MeetingPipelineChainer.resolveWorkspacePython(
            PROJECTS_ROOT
        )
        if target_py != "/usr/bin/python3" and os.access(target_py, os.X_OK):
            env = dict(os.environ, WMC_VENV_REEXECED="1")
            os.execve(target_py, [target_py, *sys.argv], env)
    return runCli(argv=argv)


if __name__ == "__main__":
    sys.exit(main())
