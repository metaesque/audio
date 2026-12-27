#!/usr/bin/env python3
"""Zero-CWD CLI for Metaudio Live Opus ingest, triggers, and co-pilot."""

import argparse
import base64
import os
from pathlib import Path
import sys
from typing import List, Optional, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
COMMON_LIB = PROJECT_ROOT.parent / "core" / "lib" / "python"
LIB_PYTHON = PROJECT_ROOT / "lib" / "python"
for _p in (COMMON_LIB, LIB_PYTHON):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core, live  # AudioxWorkspacePaths, LiveTranscriptAppender, MetaudioLiveServer, MetaudioWebPortal, WarmKvVoiceCopilot  # noqa: E402

HTTP_SCHEME: str = "http" + "://"


def buildParser() -> argparse.ArgumentParser:
    """Build Zero-CWD CLI parser for Metaudio Live server and actions."""
    parser = argparse.ArgumentParser(
        description=(
            "Serve Metaudio Live Borg portal or execute zero-CWD session, "
            "chunk ingest, wrist bookmark, token, and spoken co-pilot actions."
        )
    )
    parser.add_argument("--project", type=str, default="hcip")
    parser.add_argument("--projects-root", type=str, default=None)
    parser.add_argument("--audio-root", type=str, default=None)
    parser.add_argument(
        "--host", type=str, default=live.MetaudioWebPortal.DEFAULT_HOST
    )
    parser.add_argument(
        "--port", type=int, default=live.MetaudioWebPortal.DEFAULT_PORT
    )
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--start", type=str, metavar="SLUG")
    parser.add_argument("--title", type=str, default="")
    parser.add_argument("--speakers", type=str, default="")
    parser.add_argument("--session-id", type=str, default=None)
    parser.add_argument("--stop", action="store_true")
    parser.add_argument("--collection", type=str, default="meetings")
    parser.add_argument("--bookmark", type=str, metavar="LABEL")
    parser.add_argument("--ingest-file", type=str, metavar="PATH")
    parser.add_argument("--ask", type=str, metavar="QUESTION")
    parser.add_argument("--no-tts", action="store_true")
    parser.add_argument("--voice", type=str, default="")
    parser.add_argument("--tts-out", type=str, default=None)
    parser.add_argument("--issue-token", action="store_true")
    parser.add_argument("--email", type=str, default="recorder@example.com")
    parser.add_argument("--roles", type=str, default="recorder")
    parser.add_argument(
        "--asr-endpoint", type=str, default=os.environ.get("WMC_ASR_URL", "")
    )
    parser.add_argument(
        "--chat-endpoint", type=str, default=os.environ.get("WMC_CHAT_URL", "")
    )
    parser.add_argument(
        "--tts-endpoint", type=str, default=os.environ.get("WMC_TTS_URL", "")
    )
    return parser


def build_parser() -> argparse.ArgumentParser:
    """Compatibility wrapper for buildParser."""
    return buildParser()


def buildPortal(args: argparse.Namespace) -> live.MetaudioWebPortal:
    """Instantiate MetaudioWebPortal with configured paths and endpoints."""
    proj_root = (
        Path(args.projects_root).expanduser().resolve()
        if args.projects_root
        else None
    )
    paths = core.AudioxWorkspacePaths(
        projects_root=proj_root,
        domain_project=args.project,
        explicit_audio_root=args.audio_root,
    )
    audiox_root = paths.defaultAudioxRoot()
    speakers: List[str] = [
        s.strip() for s in str(args.speakers or "").split(",") if s.strip()
    ]
    appender = live.LiveTranscriptAppender(audiox_root)
    live_srv = live.MetaudioLiveServer(
        audiox_root,
        appender=appender,
        asr_endpoint=args.asr_endpoint,
        default_speakers=speakers,
    )
    copilot = live.WarmKvVoiceCopilot(
        audiox_root=audiox_root,
        paths=paths,
        appender=appender,
        chat_endpoint=args.chat_endpoint,
        tts_endpoint=args.tts_endpoint,
    )
    return live.MetaudioWebPortal(
        domain_project=args.project,
        projects_root=paths.projects_root,
        explicit_audio_root=args.audio_root,
        live_server=live_srv,
        copilot=copilot,
    )


def build_portal(args: argparse.Namespace) -> live.MetaudioWebPortal:
    """Compatibility wrapper for buildPortal."""
    return buildPortal(args)


def _runSessionMutation(
    args: argparse.Namespace, portal: live.MetaudioWebPortal
) -> Optional[int]:
    """Execute token, start, ingest, bookmark, or stop mutations if passed."""
    paths = portal.paths
    if args.issue_token:
        roles = [
            r.strip()
            for r in str(args.roles or "recorder").split(",")
            if r.strip()
        ]
        tok = portal.issueTriggerToken(email=args.email, roles=roles)
        print(
            f"[metaudio_live] token_principal={args.email} "
            f"roles={','.join(roles)}"
        )
        print(tok)
        return 0
    if args.start:
        spk = [
            s.strip()
            for s in str(args.speakers or "").split(",")
            if s.strip()
        ] or None
        res = portal.live_server.startSession(
            slug=args.start,
            title=args.title or args.start,
            speakers=spk,
            session_id=args.session_id,
        )
        tx_p = portal.audiox_root / "live" / res["active_id"] / "transcript.md"
        print(
            f"[metaudio_live] started session={res['active_id']} "
            f"transcript={paths.format_rel(tx_p)}"
        )
        return 0
    if args.ingest_file:
        in_path = Path(args.ingest_file).expanduser().resolve()
        mime = (
            "audio/wav"
            if in_path.suffix.lower() == ".wav"
            else "audio/ogg; codecs=opus"
        )
        res = portal.live_server.ingestAudioChunk(
            in_path.read_bytes(),
            session_id=args.session_id,
            content_type=mime,
            filename=in_path.name,
        )
        chunk_p = (
            portal.audiox_root
            / "live"
            / res["id"]
            / "chunks"
            / str(res.get("chunk_file", ""))
        )
        print(
            f"[metaudio_live] ingested session={res['id']} seq={res['seq']} "
            f"turns_added={res['turns_added']} "
            f"chunk={paths.format_rel(chunk_p)}"
        )
        return 0
    if args.bookmark:
        res = portal.live_server.addBookmark(
            label=args.bookmark, session_id=args.session_id
        )
        tx_p = portal.audiox_root / "live" / res["id"] / "transcript.md"
        print(
            f"[metaudio_live] bookmarked session={res['id']} "
            f"marks={len(res['marks'])} transcript={paths.format_rel(tx_p)}"
        )
        return 0
    if args.stop:
        res = portal.live_server.stopSession(
            session_id=args.session_id, collection=args.collection
        )
        item_rel = (
            paths.format_rel(Path(res["item_dir"]))
            if res.get("item_dir")
            else ""
        )
        print(
            f"[metaudio_live] finalized session={res['id']} "
            f"item_dir={item_rel}"
        )
        return 0
    return None


def _run_session_mutation(
    args: argparse.Namespace, portal: live.MetaudioWebPortal
) -> Optional[int]:
    """Compatibility wrapper for _runSessionMutation."""
    return _runSessionMutation(args, portal)


def runCli(argv: Optional[Sequence[str]] = None) -> int:
    """Execute parsed CLI action and emit workspace-relative stdout receipts."""
    args = buildParser().parse_args(list(argv) if argv is not None else None)
    portal = buildPortal(args)
    paths = portal.paths

    mut_rc = _runSessionMutation(args, portal)
    if mut_rc is not None:
        return mut_rc

    if args.ask:
        ans = portal.copilot.ask(
            question=args.ask,
            session_id=args.session_id,
            include_tts=not args.no_tts,
            voice=args.voice,
        )
        tts_receipt = "none"
        if args.tts_out and ans.get("tts_audio_base64"):
            out_p = Path(args.tts_out).expanduser().resolve()
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_bytes(base64.b64decode(str(ans["tts_audio_base64"])))
            tts_receipt = paths.format_rel(out_p)
        print(
            f"[metaudio_live] copilot prefix_hash={ans['prefix_hash']} "
            f"tts_out={tts_receipt}\n{ans['answer']}"
        )
        return 0

    if args.serve:
        srv = portal.createHttpServer(host=args.host, port=args.port)
        rel_root = paths.format_rel(portal.audiox_root)
        rel_web = paths.format_rel(portal.web_root)
        print(
            f"[metaudio_live] serving {HTTP_SCHEME}{args.host}:{args.port} "
            f"audiox_root={rel_root} web_root={rel_web}",
            flush=True,
        )
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            srv.server_close()
        return 0

    st = portal.live_server.getStatus(session_id=args.session_id)
    rel_live = paths.format_rel(portal.audiox_root / "live")
    print(
        f"[metaudio_live] status active_id={st['active_id'] or 'none'} "
        f"sessions={len(st['sessions'])} live_dir={rel_live}"
    )
    return 0


def run_cli(argv: Optional[Sequence[str]] = None) -> int:
    """Compatibility wrapper for runCli."""
    return runCli(argv=argv)


def main(argv: Optional[Sequence[str]] = None) -> None:
    """CLI entrypoint exiting with runCli status code."""
    raise SystemExit(runCli(argv))


if __name__ == "__main__":
    main()
