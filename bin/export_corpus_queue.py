#!/usr/bin/env python3
"""Zero-CWD CLI preparing chunks, exporting waves, and compiling HTML."""

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _cand in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "qs" / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _cand.is_dir() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

from mxy.audio import chunk, core, corpus, render  # AudioxWorkspacePaths, ChunkWaveManifestBuilder, ConversationAssembler, ConversationHtmlRenderer, ReadinessAuditor, SpeakerPatcher  # noqa: E402
from mxy.core import log, workspace  # AtomicFileWriter, ProgressColumn, ProgressTable  # noqa: E402
try:
    from mxy.qs.takeout import gemini  # CorpusBatchManifestBuilder, CorpusSprintPacker, CorpusWavePreflight  # noqa: E402
except ImportError:
    gemini = None  # type: ignore[assignment]


def _formatWorkspaceRel(projects_root: Path, target_path: Path) -> str:
    """Format target_path relative to projects_root when contained."""
    root = Path(projects_root).expanduser().resolve()
    resolved = Path(target_path).expanduser().resolve()
    try:
        return resolved.relative_to(root).as_posix()
    except ValueError:
        return resolved.as_posix()


def _format_workspace_rel(projects_root: Path, target_path: Path) -> str:
    """Compatibility wrapper for _formatWorkspaceRel."""
    return _formatWorkspaceRel(projects_root, target_path)


def _resolveCollectionsScope(
    collections: Optional[Sequence[str]] = None,
) -> Tuple[Optional[List[str]], str]:
    """Normalize explicit collections and derive non-default filename slug."""
    if not collections:
        return None, ""
    norm = list(corpus.ReadinessAuditor.normalizeCollections(collections))
    if tuple(norm) == corpus.ReadinessAuditor.DEFAULT_COLLECTIONS:
        return norm, ""
    return norm, "_".join(norm)

def _defaultQueueFilename(
    wave_mode: str, ver_int: int, collections: Optional[Sequence[str]] = None
) -> str:
    """Return canonical mode- and collection-scoped AudioX queue JSON filename."""
    _, scope_slug = _resolveCollectionsScope(collections)
    stem = (
        f"corpus_{scope_slug}_transcript"
        if scope_slug
        else "corpus_transcript"
    )
    builder_cls = gemini.CorpusBatchManifestBuilder
    if wave_mode == builder_cls.WAVE_MODE_SUMMARIES:
        return f"{stem}_summaries_queue_v{ver_int}.json"
    if wave_mode == builder_cls.WAVE_MODE_DETAILS:
        return f"{stem}_details_queue_v{ver_int}.json"
    return f"{stem}_queue_v{ver_int}.json"


def _default_queue_filename(
    wave_mode: str, ver_int: int, collections: Optional[Sequence[str]] = None
) -> str:
    """Compatibility wrapper for _defaultQueueFilename."""
    return _defaultQueueFilename(wave_mode, ver_int, collections=collections)


def buildParser() -> argparse.ArgumentParser:
    """Build Zero-CWD CLI argument parser for chunk and synthesis waves."""
    parser = argparse.ArgumentParser(
        description=(
            "Prepare auto-profile chunks, export transcription and 5-file "
            "waves, audit readiness, and render HTML."
        )
    )
    parser.add_argument("--projects-root", default=None, metavar="PATH")
    parser.add_argument("-p", "--project", default="hcip", metavar="SLUG")
    parser.add_argument(
        "--target-version", type=int, default=None, metavar="VER"
    )
    parser.add_argument(
        "--collections",
        nargs="*",
        default=None,
        help="Optional collection slugs (default: meetings moonshots misc).",
    )
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--prep", action="store_true")
    parser.add_argument("--transcribe", action="store_true")
    parser.add_argument(
        "--gear", type=str.upper, choices=("LOW", "MED", "HIGH"), default=None,
        help="Optional transcription wave gear override (LOW, MED, HIGH).",
    )
    parser.add_argument("--synthesize", action="store_true")
    parser.add_argument("--html", action="store_true")
    parser.add_argument("--archive-pre-v29", action="store_true")
    parser.add_argument("--assemble", action="store_true")
    parser.add_argument("--export-sprints", action="store_true")
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument(
        "--allow-unknown-speakers",
        action="store_true",
        help="Allow synthesis wave export when unknown speaker labels remain.",
    )
    parser.add_argument(
        "--stage-next",
        action="store_true",
        help="Stage the next exported SPRINT wave onto /composer-queue.",
    )
    parser.add_argument(
        "--bridge-url",
        default=corpus.SpeakerPatcher.DEFAULT_BRIDGE_URL,
        metavar="URL",
    )
    layer_grp = parser.add_mutually_exclusive_group()
    layer_grp.add_argument("--summaries-only", action="store_true")
    layer_grp.add_argument("--details-only", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("-o", "--output", default=None, metavar="PATH")
    parser.add_argument("--json", action="store_true", dest="as_json")
    return parser


def build_parser() -> argparse.ArgumentParser:
    """Compatibility wrapper for buildParser."""
    return buildParser()


def _renderHtmlTree(
    projects_root: Path,
    audiox_roots: Path | Sequence[Path],
    dry_run: bool,
    json_mode: bool = False,
) -> List[str]:
    """Compile collapsible conversation.html with live ProgressTable rows."""
    if dry_run:
        return []
    roots = [audiox_roots] if isinstance(audiox_roots, Path) else list(audiox_roots)
    renderer = render.ConversationHtmlRenderer
    targets: List[Tuple[Path, Path, Path]] = []
    seen: set[Path] = set()
    for base in roots:
        if not Path(base).is_dir():
            continue
        for item_dir in renderer.discoverConversationDirs(Path(base)):
            resolved = item_dir.resolve()
            conv_md = item_dir / "conversation.md"
            if resolved in seen or not conv_md.is_file():
                continue
            seen.add(resolved)
            targets.append((item_dir, conv_md, item_dir / "conversation.html"))
    prog = log.ProgressTable(
        title="AudioX HTML Render",
        total=len(targets),
        columns=[
            log.ProgressColumn.indexColumn(len(targets)),
            log.ProgressColumn("item", label="item", width=36, align="left"),
            log.ProgressColumn.elapsedColumn(),
        ],
        every=1, json_mode=json_mode, quiet=json_mode, eager_header=True,
    ) if (targets and not json_mode) else None
    if prog is not None:
        prog.start()
    rendered: List[str] = []
    for item_dir, conv_md, html_out in targets:
        renderer.renderFile(conv_md, output_path=html_out, collapse_transcript=True)
        if html_out.is_file():
            rendered.append(_formatWorkspaceRel(projects_root, html_out))
        if prog is not None:
            prog.step(item=item_dir.name)
    return rendered


def _render_html_tree(
    projects_root: Path, audiox_root: Path, dry_run: bool, json_mode: bool = False
) -> List[str]:
    """Compatibility wrapper for _renderHtmlTree."""
    return _renderHtmlTree(projects_root, audiox_root, dry_run, json_mode=json_mode)


def _runChunkStage(
    paths: core.AudioxWorkspacePaths,
    project: str,
    collections: Optional[Sequence[str]],
    prep_only: bool,
    force: bool,
    dry_run: bool,
    as_json: bool,
    gear: Optional[str] = None,
) -> int:
    """Execute --prep or --transcribe via ChunkWaveManifestBuilder."""
    builder = chunk.ChunkWaveManifestBuilder(paths=paths)
    res = builder.buildSprintWaves(
        project_name=project,
        collections=collections,
        prep_only=prep_only,
        force_rechunk=force,
        dry_run=dry_run,
        progress_stream=None if as_json else sys.stderr,
        json_mode=as_json,
        gear=gear,
    )
    if as_json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    mode_lbl = "AUDIOX-PREP" if prep_only else "AUDIOX-TRANSCRIBE"
    suffix = " DRY-RUN" if dry_run else ""
    print(
        f"[{mode_lbl}{suffix}] Project={project} | "
        f"PendingItems={res['pending_item_count']} | Waves={res['wave_count']}"
    )
    for rel in dict.fromkeys(res["outputs"]):
        print(f"  Output: {rel}")
    return 0


def _run_chunk_stage(
    paths: core.AudioxWorkspacePaths,
    project: str,
    collections: Optional[Sequence[str]],
    prep_only: bool,
    force: bool,
    dry_run: bool,
    as_json: bool,
    gear: Optional[str] = None,
) -> int:
    """Compatibility wrapper for _runChunkStage."""
    return _runChunkStage(
        paths, project, collections, prep_only, force, dry_run, as_json, gear=gear
    )


def _printAudioxReport(
    project: str,
    ver_int: int,
    wave_mode: str,
    out_rel: str,
    arch_res: Optional[Mapping[str, Any]],
    asm_res: Optional[Mapping[str, Any]],
    html_rels: Sequence[str],
    manifest: Mapping[str, Any],
    waves: Sequence[Mapping[str, Any]],
    preflight_report: Optional[Mapping[str, Any]],
    is_dry: bool,
) -> None:
    """Print AudioX synthesis queue summary, preflight table, and receipts."""
    if arch_res is not None:
        print(
            f"[ARCHIVE-PRE-V29] Archived={arch_res['archived_count']} "
            f"folder(s) | AlreadyV29={arch_res['preserved_v29_count']}"
        )
    if asm_res is not None:
        print(
            f"[ASSEMBLE] Inspected={asm_res['inspected_dirs']} | "
            f"AssembledItems={asm_res['assembled_items']} | "
            f"HTML={len(html_rels)}"
        )
    tag = "[AUDIOX-QUEUE DRY-RUN]" if is_dry else "[AUDIOX-QUEUE]"
    raw_cnt = len(manifest["raw_audio_untranscribed"])
    print(
        f"{tag} Project={project} (v{ver_int}) | Mode={wave_mode} | "
        f"Queued={manifest['queued_item_count']} | "
        f"RawAudioPending={raw_cnt} -> {out_rel}"
    )
    if preflight_report is not None:
        print(gemini.CorpusWavePreflight.render_preflight_table(preflight_report))
    if is_dry:
        print(f"  Output pattern: {out_rel} (0 files written)")
        return
    written_rels: List[str] = [out_rel, *html_rels]
    for w in waves:
        print(
            f"  [SPRINT-WAVE {w['wave_index']:02d}] {w['batch_count']} "
            f"batch(es) ({w['wave_bytes']} B) -> {w['sprint_file_rel']}"
        )
        if w.get("wave_pack_rel"):
            written_rels.append(str(w["wave_pack_rel"]))
        if w.get("sprint_file_rel"):
            written_rels.append(str(w["sprint_file_rel"]))
    for rel in dict.fromkeys(written_rels):
        print(f"  Output: {rel}")


def _print_audiox_report(
    project: str,
    ver_int: int,
    wave_mode: str,
    out_rel: str,
    arch_res: Optional[Mapping[str, Any]],
    asm_res: Optional[Mapping[str, Any]],
    html_rels: Sequence[str],
    manifest: Mapping[str, Any],
    waves: Sequence[Mapping[str, Any]],
    preflight_report: Optional[Mapping[str, Any]],
    is_dry: bool,
) -> None:
    """Compatibility wrapper for _printAudioxReport."""
    _printAudioxReport(
        project,
        ver_int,
        wave_mode,
        out_rel,
        arch_res,
        asm_res,
        html_rels,
        manifest,
        waves,
        preflight_report,
        is_dry,
    )


def _scopeWaveRelPath(rel_path: str, scope_slug: str) -> str:
    """Insert scope_slug into a wave artifact path stem if not present."""
    p = Path(rel_path)
    if not rel_path or f"_{scope_slug}" in p.stem or p.stem.startswith(scope_slug):
        return rel_path
    return p.with_name(f"{p.stem}_{scope_slug}{p.suffix}").as_posix()


def _scopeSynthesisWaves(
    projects_root: Path,
    waves: Sequence[Mapping[str, Any]],
    scope_slug: str,
    is_dry: bool,
    json_mode: bool = False,
) -> List[Dict[str, Any]]:
    """Disambiguate synthesis wave sprint IDs and emit export ProgressTable."""
    prog = log.ProgressTable(
        title="AudioX Wave Export",
        total=len(waves),
        columns=[
            log.ProgressColumn.indexColumn(len(waves)),
            log.ProgressColumn("sprint", label="sprint_id", width=18, align="left"),
            log.ProgressColumn("batches", label="batches", width=7, align="right", fmt=",d"),
            log.ProgressColumn.elapsedColumn(),
        ],
        every=1, json_mode=json_mode, quiet=json_mode, eager_header=True,
    ) if (waves and not json_mode) else None
    if prog is not None:
        prog.start()
    short = "mt" if scope_slug == "meetings" else scope_slug[:4]
    out: List[Dict[str, Any]] = []
    for raw_w in waves:
        wc = dict(raw_w)
        if scope_slug:
            idx = int(wc.get("wave_index") or (len(out) + 1))
            scoped_id = f"ax-{short}-sy-w{idx:02d}"[:16]
            old_id = str(wc.get("sprint_id") or "")
            wc["sprint_id"] = scoped_id
            if isinstance(wc.get("manifest"), dict):
                wc["manifest"] = {**wc["manifest"], "sprint_id": scoped_id}
            for key in ("sprint_file_rel", "wave_pack_rel"):
                old_rel = str(wc.get(key) or "")
                if not old_rel:
                    continue
                new_rel = _scopeWaveRelPath(old_rel, scope_slug)
                wc[key] = new_rel
                if is_dry or new_rel == old_rel:
                    continue
                old_p, new_p = projects_root / old_rel, projects_root / new_rel
                if old_p.is_file():
                    txt = old_p.read_text(encoding="utf-8", errors="replace")
                    if key == "sprint_file_rel" and old_id:
                        txt = txt.replace(f'"{old_id}"', f'"{scoped_id}"', 1)
                    workspace.AtomicFileWriter.write_text_atomic(new_p, txt)
                    old_p.unlink()
        out.append(wc)
        if prog is not None:
            prog.step(
                sprint=str(wc.get("sprint_id") or ""),
                batches=int(wc.get("batch_count") or 0),
            )
    return out

def _packScopedWaves(
    paths: core.AudioxWorkspacePaths,
    ax_root: Path,
    manifest: Dict[str, Any],
    ver_int: int,
    wave_mode: str,
    scope_slug: str,
    want_waves: bool,
    preflight: bool,
    is_dry: bool,
    json_mode: bool = False,
) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """Build, collection-scope, and preflight-summarize synthesis waves."""
    raw_waves = (
        gemini.CorpusSprintPacker.build_audiox_sprint_waves(
            paths.projects_root, ax_root, manifest,
            version=ver_int, wave_mode=wave_mode, dry_run=is_dry,
        )
        if want_waves
        else []
    )
    waves = _scopeSynthesisWaves(
        paths.projects_root, raw_waves, scope_slug, is_dry, json_mode=json_mode
    )
    if waves:
        manifest["sprint_waves"] = waves
    pf_report = (
        gemini.CorpusWavePreflight.summarize_waves(
            paths.projects_root, waves, stream="audiox", wave_mode=wave_mode
        )
        if preflight
        else None
    )
    if pf_report is not None:
        manifest["preflight"] = pf_report
    return waves, pf_report

def _runStatusOrHtmlStage(
    args: argparse.Namespace,
    paths: core.AudioxWorkspacePaths,
    scoped_cols: Optional[List[str]],
    is_dry: bool,
) -> Optional[int]:
    """Handle standalone --status or --html invocations without queue writes."""
    queue_flags = (
        args.prep, args.transcribe, args.synthesize, args.assemble,
        args.export_sprints, args.summaries_only, args.details_only,
        args.archive_pre_v29, args.preflight, args.stage_next,
    )
    if any(queue_flags) or not (args.status or args.html):
        return None
    auditor = corpus.ReadinessAuditor(paths=paths)
    spk_cols = scoped_cols or list(auditor.DEFAULT_COLLECTIONS)
    if args.status and not args.html:
        rep = auditor.auditCollections(args.project, collections=scoped_cols)
        spk_gate = corpus.SpeakerPatcher(paths=paths).evaluateWaveGate(
            args.project, collections=spk_cols, allow_unknown=True, dry_run=True
        )
        rep["speaker_gate"] = spk_gate
        if args.as_json:
            print(json.dumps(rep, indent=2, ensure_ascii=False))
        else:
            print(auditor.renderStatusTable(rep, include_items=True))
            if spk_gate["has_unknowns"]:
                print(spk_gate["message"])
        return 0
    ax_root = paths.defaultAudioxRoot(args.project)
    roots = (
        auditor.resolveCollectionDirs(ax_root, scoped_cols)
        if scoped_cols is not None
        else [ax_root]
    )
    asm_res = corpus.ConversationAssembler.assembleTree(roots, dry_run=is_dry)
    html_rels = _renderHtmlTree(
        paths.projects_root, roots, is_dry, json_mode=bool(args.as_json)
    )
    if args.as_json:
        out_obj = {"assembled": asm_res, "html": html_rels}
        print(json.dumps(out_obj, indent=2, default=str, ensure_ascii=False))
        return 0
    if args.status:
        rep = auditor.auditCollections(args.project, collections=scoped_cols)
        print(auditor.renderStatusTable(rep, include_items=False))
    cols_lbl = ",".join(scoped_cols) if scoped_cols else "all"
    print(
        f"[AUDIOX-HTML] Project={args.project} | Collections={cols_lbl} | "
        f"AssembledItems={asm_res['assembled_items']} | HTML={len(html_rels)}"
    )
    for rel in html_rels:
        print(f"  Output: {rel}")
    return 0

def _extractQueuedItemNames(manifest: Mapping[str, Any]) -> Optional[List[str]]:
    """Extract queued item folder names from a built transcript manifest."""
    names: List[str] = []
    for key in ("items", "queued_items", "batches", "queue"):
        for entry in manifest.get(key) or ():
            if isinstance(entry, str) and entry.strip():
                cand = Path(entry).name
                if cand and cand not in names:
                    names.append(cand)
            elif isinstance(entry, Mapping):
                raw = (
                    entry.get("item_name")
                    or entry.get("dir_name")
                    or entry.get("item_dir")
                    or entry.get("transcript_rel")
                )
                if raw:
                    p = Path(str(raw))
                    cand = p.parent.name if p.suffix == ".md" else p.name
                    if cand and cand not in names:
                        names.append(cand)
                outs = (
                    entry.get("expected_outputs")
                    or entry.get("expected_files")
                    or ()
                )
                for rel in outs:
                    cand = Path(str(rel)).parent.name
                    if cand and cand not in names:
                        names.append(cand)
    return names or None

def _executeSynthesisPipeline(
    args: argparse.Namespace,
    paths: core.AudioxWorkspacePaths,
    is_dry: bool,
    export_sprints: bool,
    preflight: bool,
) -> Dict[str, Any]:
    """Assemble scoped conversations, check speaker gate, and pack waves."""
    ver_int = args.target_version or paths.detectProjectVersion(
        args.project, default_ver=11
    )
    ax_root = paths.defaultAudioxRoot(args.project)
    scoped_cols, scope_slug = _resolveCollectionsScope(args.collections)
    spk_cols = scoped_cols or list(corpus.ReadinessAuditor.DEFAULT_COLLECTIONS)
    target_roots = (
        corpus.ReadinessAuditor.resolveCollectionDirs(ax_root, scoped_cols)
        if scoped_cols is not None
        else [ax_root]
    )
    sum_only, det_only = bool(args.summaries_only), bool(args.details_only)
    builder_cls = gemini.CorpusBatchManifestBuilder
    wave_mode = builder_cls.normalize_wave_mode(
        summaries_only=sum_only, details_only=det_only
    )
    default_out = ax_root / _defaultQueueFilename(
        wave_mode, ver_int, collections=scoped_cols
    )
    out_path = Path(args.output).expanduser().resolve() if args.output else default_out
    build_kw: Dict[str, Any] = {
        "projects_root": paths.projects_root, "audiox_root": ax_root,
        "version": ver_int, "collections": scoped_cols,
        "force_reanalyze": args.force, "out_path": out_path,
        "wave_mode": wave_mode,
    }
    dry_manifest = builder_cls.build_audiox_transcript_manifest(**build_kw, dry_run=True)
    q_cnt = int(dry_manifest.get("queued_item_count") or 0)
    q_names = (
        _extractQueuedItemNames(dry_manifest)
        if q_cnt > 0
        else ([] if not is_dry else None)
    )
    spk_gate = corpus.SpeakerPatcher(paths=paths).evaluateWaveGate(
        args.project, collections=spk_cols, queued_items=q_names,
        allow_unknown=bool(args.allow_unknown_speakers), dry_run=is_dry,
    )
    if spk_gate["blocked"]:
        return {"blocked_gate": spk_gate, "ver_int": ver_int, "out_path": out_path}
    arch_res = (
        gemini.CorpusSprintPacker.archive_pre_v29_audiox_artifacts(
            audiox_root=ax_root, version=ver_int, collections=scoped_cols
        )
        if args.archive_pre_v29 and not is_dry
        else None
    )
    asm_res = (
        corpus.ConversationAssembler.assembleTree(target_roots, dry_run=is_dry)
        if (args.assemble or args.synthesize or args.html)
        else None
    )
    html_rels = (
        _renderHtmlTree(
            paths.projects_root, target_roots, is_dry, json_mode=bool(args.as_json)
        )
        if (args.synthesize or args.html)
        else []
    )
    manifest = (
        dry_manifest
        if is_dry
        else builder_cls.build_audiox_transcript_manifest(**build_kw, dry_run=False)
    )
    want_waves = export_sprints or sum_only or det_only or preflight
    waves, pf_report = _packScopedWaves(
        paths, ax_root, manifest, ver_int, wave_mode,
        scope_slug, want_waves, preflight, is_dry, json_mode=bool(args.as_json),
    )
    return {
        "ver_int": ver_int, "wave_mode": wave_mode, "out_path": out_path,
        "arch_res": arch_res, "asm_res": asm_res, "html_rels": html_rels,
        "manifest": manifest, "waves": waves, "preflight_report": pf_report,
        "speaker_gate": spk_gate,
    }

def runCli(
    argv: Optional[Sequence[str]] = None,
    http_post_fn: Optional[
        Callable[[str, Mapping[str, Any], Mapping[str, str]], Dict[str, Any]]
    ] = None,
) -> int:
    """Execute readiness audit, chunk waves, speaker gate, or wave staging."""
    args = buildParser().parse_args(argv)
    proj_root = (
        Path(args.projects_root).expanduser().resolve()
        if args.projects_root
        else None
    )
    paths = core.AudioxWorkspacePaths(
        projects_root=proj_root, domain_project=args.project
    )
    preflight = bool(args.preflight)
    export_sprints = bool(
        args.export_sprints or args.synthesize or args.stage_next
    )
    is_dry = preflight
    scoped_cols, _ = _resolveCollectionsScope(args.collections)

    early_rc = _runStatusOrHtmlStage(args, paths, scoped_cols, is_dry)
    if early_rc is not None:
        return early_rc

    auditor = corpus.ReadinessAuditor(paths=paths)
    readiness = (
        auditor.auditCollections(args.project, collections=scoped_cols)
        if (args.status or preflight)
        else None
    )
    if readiness is not None and not args.as_json:
        inc_items = bool(args.status and not preflight)
        print(auditor.renderStatusTable(readiness, include_items=inc_items))

    if args.prep or (args.transcribe and not args.synthesize):
        return _runChunkStage(
            paths, args.project, scoped_cols,
            bool(args.prep and not args.transcribe),
            bool(args.force), is_dry, bool(args.as_json), gear=args.gear,
        )
    if args.transcribe and args.synthesize:
        _runChunkStage(
            paths, args.project, scoped_cols,
            False, bool(args.force), is_dry, False, gear=args.gear,
        )

    ctx = _executeSynthesisPipeline(
        args, paths, is_dry, export_sprints, preflight
    )
    return _emitSynthesisOutput(
        args, paths, readiness, ctx, is_dry, http_post_fn
    )

def _emitSynthesisOutput(
    args: argparse.Namespace,
    paths: core.AudioxWorkspacePaths,
    readiness: Optional[Dict[str, Any]],
    ctx: Mapping[str, Any],
    is_dry: bool,
    http_post_fn: Optional[
        Callable[[str, Mapping[str, Any], Mapping[str, str]], Dict[str, Any]]
    ],
) -> int:
    """Stage next wave when requested and emit JSON or human queue report."""
    blocked_gate = ctx.get("blocked_gate")
    if blocked_gate is not None:
        if args.as_json:
            err_obj = {"ok": False, "speaker_gate": blocked_gate}
            print(json.dumps(err_obj, indent=2, ensure_ascii=False))
        else:
            print(blocked_gate["message"])
        return 2
    staged_wave = (
        corpus.SpeakerPatcher.stageWaveToBridge(
            paths.projects_root,
            ctx["waves"][0],
            bridge_url=args.bridge_url,
            http_post_fn=http_post_fn,
        )
        if (args.stage_next and not is_dry and ctx["waves"])
        else None
    )
    spk_gate = ctx["speaker_gate"]
    if args.as_json:
        payload = {
            "readiness": readiness,
            "speaker_gate": spk_gate,
            "archived": ctx["arch_res"],
            "assembled": ctx["asm_res"],
            "html": ctx["html_rels"],
            "manifest": ctx["manifest"],
            "staged_wave": staged_wave,
        }
        print(json.dumps(payload, indent=2, default=str, ensure_ascii=False))
        return 0
    if spk_gate["has_unknowns"]:
        print(spk_gate["message"])
    out_rel = _formatWorkspaceRel(paths.projects_root, ctx["out_path"])
    _printAudioxReport(
        args.project, ctx["ver_int"], ctx["wave_mode"], out_rel,
        ctx["arch_res"], ctx["asm_res"], ctx["html_rels"],
        ctx["manifest"], ctx["waves"], ctx["preflight_report"], is_dry,
    )
    if args.stage_next and not is_dry:
        if staged_wave is not None:
            print(
                f"[AUDIOX-STAGE-NEXT] Staged {staged_wave['sprint_id']} -> "
                f"{staged_wave['endpoint']}"
            )
        else:
            print("[AUDIOX-STAGE-NEXT] 0 pending waves to stage.")
    return 0

def run_cli(
    argv: Optional[Sequence[str]] = None,
    http_post_fn: Optional[
        Callable[[str, Mapping[str, Any], Mapping[str, str]], Dict[str, Any]]
    ] = None,
) -> int:
    """Compatibility wrapper for runCli."""
    return runCli(argv=argv, http_post_fn=http_post_fn)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entrypoint delegating to runCli."""
    return runCli(argv=argv)


if __name__ == "__main__":
    sys.exit(main())
