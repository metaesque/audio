"""BorgWebServer portal mounting audio/web PWA and /api/live endpoints."""

import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import time
from typing import (
    Any,
    Callable,
    Dict,
    Iterator,
    List,
    Mapping,
    Optional,
    Sequence,
    Tuple,
)
import urllib.parse

from mxy.audio import core  # AudioxWorkspacePaths
from mxy.core import web  # BlobStoreAdapter, BorgWebServer, OidcAndMagicLinkAuth, RolePolicyEngine

from .LiveTranscriptAppender import LiveTranscriptAppender
from .MetaudioLiveServer import MetaudioLiveServer
from .WarmKvVoiceCopilot import WarmKvVoiceCopilot


class MetaudioWebPortal:
    """Composes BorgWebServer with authenticated live Opus and co-pilot APIs."""

    DEFAULT_HOST: str = "127.0.0.1"
    DEFAULT_PORT: int = 8767
    VERSION: str = "2.9.0"
    LIVE_READ_SCOPE: str = "live:read"
    LIVE_WRITE_SCOPE: str = "live:write"
    BORG_API_ALIASES: Mapping[str, str] = {
        "/api/healthz": "/healthz",
        "/api/health": "/healthz",
        "/api/statusz": "/statusz",
        "/api/status": "/statusz",
        "/api/artifactz": "/artifactz",
        "/api/artifacts": "/artifactz",
        "/api/actionz": "/actionz",
        "/api/actions": "/actionz",
    }

    def __init__(
        self,
        domain_project: str = "hcip",
        projects_root: Optional[str | Path] = None,
        explicit_audio_root: Optional[str | Path] = None,
        web_root: Optional[str | Path] = None,
        blob_store: Optional[web.BlobStoreAdapter] = None,
        auth: Optional[web.OidcAndMagicLinkAuth] = None,
        policy: Optional[web.RolePolicyEngine] = None,
        secret_key: str = "",
        trigger_token: str = "",
        live_server: Optional[MetaudioLiveServer] = None,
        copilot: Optional[WarmKvVoiceCopilot] = None,
        catalog_items: Optional[Sequence[Mapping[str, Any]]] = None,
        cli_runner: Optional[
            Callable[[List[str], float], Tuple[int, str, str]]
        ] = None,
        clock_fn: Callable[[], float] = time.time,
        cors_origin: str = "*",
    ) -> None:
        """Bind workspace paths, RBAC auth, BorgWebServer, and live services."""
        proj_root = (
            Path(projects_root).expanduser().resolve()
            if projects_root
            else None
        )
        self.paths = core.AudioxWorkspacePaths(
            projects_root=proj_root,
            domain_project=domain_project,
            explicit_audio_root=explicit_audio_root,
        )
        self.audiox_root: Path = self.paths.defaultAudioxRoot()
        self.web_root: Path = (
            Path(web_root).expanduser().resolve()
            if web_root is not None
            else self.paths.webDir().resolve()
        )
        self._clock_fn: Callable[[], float] = clock_fn
        self.cors_origin: str = str(cors_origin or "*")
        self.trigger_token: str = str(
            trigger_token or os.environ.get("WMC_METAUDIO_TRIGGER_TOKEN", "")
        ).strip()
        self._initAuthAndServices(
            auth=auth,
            policy=policy,
            secret_key=secret_key,
            blob_store=blob_store,
            live_server=live_server,
            copilot=copilot,
            catalog_items=catalog_items,
            cli_runner=cli_runner,
            clock_fn=clock_fn,
        )

    def _initAuthAndServices(
        self,
        auth: Optional[web.OidcAndMagicLinkAuth],
        policy: Optional[web.RolePolicyEngine],
        secret_key: str,
        blob_store: Optional[web.BlobStoreAdapter],
        live_server: Optional[MetaudioLiveServer],
        copilot: Optional[WarmKvVoiceCopilot],
        catalog_items: Optional[Sequence[Mapping[str, Any]]],
        cli_runner: Optional[
            Callable[[List[str], float], Tuple[int, str, str]]
        ],
        clock_fn: Callable[[], float],
    ) -> None:
        self.policy: web.RolePolicyEngine = policy or (
            auth.policy if auth is not None else self.buildDefaultPolicy()
        )
        resolved_secret = (
            str(secret_key).strip()
            or os.environ.get("WMC_AUTH_SECRET", "").strip()
            or "wmc-metaudio-local-dev-secret-change-in-prod"
        )
        self.auth: web.OidcAndMagicLinkAuth = auth or web.OidcAndMagicLinkAuth(
            secret_key=resolved_secret,
            policy=self.policy,
            profile_id="audiox",
            clock_fn=clock_fn,
            allow_anonymous_public=True,
        )
        self.blob_store: web.BlobStoreAdapter = (
            blob_store or web.BlobStoreAdapter(self.audiox_root)
        )
        shared_appender = (
            live_server.appender
            if live_server is not None
            else LiveTranscriptAppender(self.audiox_root, clock_fn=clock_fn)
        )
        self.live_server: MetaudioLiveServer = (
            live_server
            or MetaudioLiveServer(
                self.audiox_root, appender=shared_appender, clock_fn=clock_fn
            )
        )
        self.copilot: WarmKvVoiceCopilot = copilot or WarmKvVoiceCopilot(
            audiox_root=self.audiox_root,
            paths=self.paths,
            appender=shared_appender,
            clock_fn=clock_fn,
        )
        self.borg = web.BorgWebServer(
            project_name="audio",
            projects_root=self.paths.projects_root,
            web_root=self.web_root,
            blob_store=self.blob_store,
            auth=self.auth,
            policy=self.policy,
            version=self.VERSION,
            catalog_items=catalog_items,
            actions=self._defaultActions(),
            cli_runner=cli_runner,
            clock_fn=clock_fn,
            cors_origin=self.cors_origin,
        )

    @classmethod
    def buildDefaultPolicy(cls) -> web.RolePolicyEngine:
        """Create default RolePolicyEngine with advisor and recorder roles."""
        engine = web.RolePolicyEngine()
        engine.define_role(
            "advisor",
            read_scopes=("advisor", "advisor:*", cls.LIVE_READ_SCOPE),
            write_scopes=(),
            inherits=("public",),
        )
        engine.define_role(
            "recorder",
            read_scopes=("public", "public:*", cls.LIVE_READ_SCOPE),
            write_scopes=(cls.LIVE_WRITE_SCOPE,),
            inherits=("public",),
        )
        return engine

    @staticmethod
    def _defaultActions() -> List[Dict[str, Any]]:
        return [
            {
                "id": "meetings-bundle",
                "title": "Bundle Meeting Syntheses",
                "description": (
                    "Compile recorded meeting syntheses into project bundle."
                ),
                "kind": "cli",
                "bin_script": "bundle_meeting_metas.py",
                "write_scope": "audiox:bundle",
                "write_roles": ("root",),
                "params": [
                    {
                        "name": "project",
                        "flag": "--project",
                        "type": "str",
                        "default": "hcip",
                    }
                ],
            },
            {
                "id": "clean-chunks-dry",
                "title": "Preview Chunk Cleanup",
                "description": (
                    "Dry-run inspection of removable intermediate audio chunks."
                ),
                "kind": "cli",
                "bin_script": "clean_interview_audio.py",
                "write_scope": "audiox:clean",
                "write_roles": ("root",),
                "params": [
                    {
                        "name": "dry_run",
                        "flag": "--dry-run",
                        "type": "bool",
                        "default": True,
                    }
                ],
            },
        ]

    def issueTriggerToken(
        self,
        email: str = "operator@local",
        roles: Sequence[str] = ("recorder",),
        ttl_sec: int = 86400 * 30,
    ) -> str:
        """Mint an HS256 Bearer session token for Watch and Pixel clients."""
        clean_email = str(email or "operator@local").strip().lower()
        role_list = tuple(
            str(r).strip().lower() for r in roles if str(r).strip()
        ) or ("recorder",)
        return self.auth.issue_session_token(
            {
                "sub": clean_email,
                "display_name": clean_email,
                "roles": role_list,
            },
            ttl_sec=ttl_sec,
        )

    @classmethod
    def rewriteBorgAlias(cls, raw_target: str) -> Optional[str]:
        """Rewrite GFE-safe /api/* aliases into canonical BorgWebServer paths."""
        parsed = urllib.parse.urlsplit(str(raw_target or "/"))
        path = parsed.path or "/"
        rewritten: Optional[str] = None
        if path in cls.BORG_API_ALIASES:
            rewritten = cls.BORG_API_ALIASES[path]
        else:
            for alias_prefix, canonical in (
                ("/api/artifactz/", "/artifactz/"),
                ("/api/artifacts/", "/artifactz/"),
                ("/api/actionz/", "/actionz/"),
                ("/api/actions/", "/actionz/"),
            ):
                if path.startswith(alias_prefix):
                    rewritten = canonical + path[len(alias_prefix) :]
                    break
        if rewritten is None:
            return None
        return f"{rewritten}?{parsed.query}" if parsed.query else rewritten

    @staticmethod
    def _firstQuery(
        query_map: Mapping[str, List[str]], key: str, default: str = ""
    ) -> str:
        vals = query_map.get(key)
        if isinstance(vals, list) and vals:
            return str(vals[0]).strip()
        return default

    @staticmethod
    def _parseJsonObject(body: bytes) -> Dict[str, Any]:
        if not body or not body.strip():
            return {}
        parsed = json.loads(body.decode("utf-8"))
        if not isinstance(parsed, dict):
            raise ValueError("JSON request body must be an object.")
        return parsed

    def _jsonReply(
        self,
        status: int,
        payload: Any,
    ) -> Tuple[int, Dict[str, str], Iterator[bytes]]:
        raw = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        hdrs = {
            "Content-Type": "application/json; charset=utf-8",
            "Content-Length": str(len(raw)),
            "Access-Control-Allow-Origin": self.cors_origin,
        }
        return status, hdrs, iter((raw,))

    def authenticateLiveRequest(
        self,
        headers: Mapping[str, str],
        query_map: Mapping[str, List[str]],
    ) -> Dict[str, Any]:
        """Authenticate a live API call via trigger token or OIDC/magic link."""
        if self.trigger_token:
            auth_hdr = headers.get("authorization", "").strip()
            bearer_cand = (
                auth_hdr[7:].strip()
                if auth_hdr.lower().startswith("bearer ")
                else ""
            )
            cand = (
                headers.get("x-metaudio-token", "").strip()
                or self._firstQuery(query_map, "token")
                or bearer_cand
            )
            if cand and hmac.compare_digest(cand, self.trigger_token):
                read_s, write_s = self.policy.effective_scopes(("recorder",))
                return {
                    "authenticated": True,
                    "sub": "trigger-client",
                    "display_name": "Trigger Client",
                    "roles": ["public", "recorder"],
                    "read_scopes": sorted(read_s),
                    "write_scopes": sorted(write_s),
                    "auth_method": "trigger_token",
                    "preview_prefix": "",
                }
        return self.auth.authenticate_request(
            headers=headers, query_params=query_map
        )

    def _handleLiveAudioPost(
        self,
        subpath: str,
        q_sid: Optional[str],
        norm_hdrs: Mapping[str, str],
        query_map: Mapping[str, List[str]],
        body: bytes,
    ) -> Tuple[int, Dict[str, Any]]:
        if subpath == "omi-webhook":
            ctype = norm_hdrs.get("content-type", "application/json")
            return 200, self.live_server.ingestOmiWebhook(
                body, session_id=q_sid, content_type=ctype
            )
        ctype = norm_hdrs.get("content-type", "audio/ogg; codecs=opus")
        q_seq = self._firstQuery(query_map, "seq")
        seq_num = int(q_seq) if q_seq else None
        if "chunked" in norm_hdrs.get("transfer-encoding", "").lower():
            return 200, self.live_server.ingestChunkedStream(
                body, session_id=q_sid, content_type=ctype, start_seq=seq_num
            )
        q_off = self._firstQuery(query_map, "offset_sec")
        off_val = float(q_off) if q_off else None
        return 200, self.live_server.ingestAudioChunk(
            body,
            session_id=q_sid,
            content_type=ctype,
            filename=self._firstQuery(query_map, "filename"),
            seq=seq_num,
            chunk_offset_sec=off_val,
        )

    def _handleLiveWrite(
        self,
        subpath: str,
        norm_hdrs: Mapping[str, str],
        query_map: Mapping[str, List[str]],
        body: bytes,
    ) -> Tuple[int, Dict[str, Any]]:
        q_sid = self._firstQuery(query_map, "session_id") or None
        if subpath in ("chunk", "omi-webhook"):
            return self._handleLiveAudioPost(
                subpath, q_sid, norm_hdrs, query_map, body
            )

        data = self._parseJsonObject(body)
        sid = str(data.get("session_id") or q_sid or "").strip() or None
        if subpath == "start":
            slug = str(
                data.get("slug")
                or self._firstQuery(query_map, "slug", "field-sync")
            )
            title = str(
                data.get("title")
                or self._firstQuery(query_map, "title")
                or slug
            )
            raw_spk = data.get("speakers")
            spk = (
                [str(s) for s in raw_spk] if isinstance(raw_spk, list) else None
            )
            return 200, self.live_server.startSession(
                slug=slug, title=title, speakers=spk, session_id=sid
            )
        if subpath == "stop":
            col = str(
                data.get("collection")
                or self._firstQuery(query_map, "collection", "meetings")
            )
            fin = bool(data.get("finalize", True))
            purge = bool(data.get("purge_raw_chunks", False))
            return 200, self.live_server.stopSession(
                session_id=sid,
                collection=col,
                finalize=fin,
                purge_raw_chunks=purge,
            )
        if subpath == "bookmark":
            lbl = str(
                data.get("label")
                or self._firstQuery(query_map, "label", "Wrist Bookmark")
            )
            off = (
                float(data["offset_sec"])
                if data.get("offset_sec") is not None
                else None
            )
            return 200, self.live_server.addBookmark(
                label=lbl, session_id=sid, offset_sec=off
            )
        if subpath == "ask":
            question = str(
                data.get("question") or self._firstQuery(query_map, "q")
            )
            tts_flag = bool(data.get("include_tts", True))
            voice = str(data.get("voice") or "")
            return 200, self.copilot.ask(
                question=question,
                session_id=sid,
                include_tts=tts_flag,
                voice=voice,
            )
        return 404, {
            "ok": False,
            "error": f"Unknown live endpoint: /api/live/{subpath}",
        }

    def dispatchLiveApi(
        self,
        verb: str,
        path: str,
        norm_hdrs: Mapping[str, str],
        query_map: Mapping[str, List[str]],
        body: bytes,
    ) -> Tuple[int, Dict[str, str], Iterator[bytes]]:
        """Authorize and execute /api/live/* endpoints with JSON errors."""
        try:
            principal = self.authenticateLiveRequest(norm_hdrs, query_map)
        except PermissionError as exc:
            return self._jsonReply(401, {"ok": False, "error": str(exc)})

        if not principal.get("authenticated"):
            return self._jsonReply(
                401, {"ok": False, "error": "Authentication required."}
            )

        subpath = path[len("/api/live/") :].strip("/")
        if subpath == "status" and verb in ("GET", "HEAD"):
            read_scopes = principal.get("read_scopes") or ()
            roles = principal.get("roles") or ()
            if not (
                web.RolePolicyEngine.scope_matches(
                    read_scopes, self.LIVE_READ_SCOPE
                )
                or self.policy.can_read(roles, self.LIVE_READ_SCOPE)
            ):
                return self._jsonReply(
                    403, {"ok": False, "error": "Insufficient read scope."}
                )
            q_sid = self._firstQuery(query_map, "session_id") or None
            q_tail = self._firstQuery(query_map, "max_tail_chars")
            max_tail = int(q_tail) if q_tail.isdigit() else 6000
            status, hdrs, stream = self._jsonReply(
                200,
                self.live_server.getStatus(
                    session_id=q_sid, max_tail_chars=max_tail
                ),
            )
            return status, hdrs, (iter((b"",)) if verb == "HEAD" else stream)

        if verb != "POST":
            return self._jsonReply(
                405, {"ok": False, "error": "Method not allowed."}
            )

        write_scopes = principal.get("write_scopes") or ()
        if (
            principal.get("auth_method") == "preview_token"
            or not web.RolePolicyEngine.scope_matches(
                write_scopes, self.LIVE_WRITE_SCOPE
            )
        ):
            return self._jsonReply(
                403, {"ok": False, "error": "Insufficient write scope."}
            )

        try:
            st_code, payload = self._handleLiveWrite(
                subpath, norm_hdrs, query_map, body
            )
            return self._jsonReply(st_code, payload)
        except FileNotFoundError as exc:
            return self._jsonReply(404, {"ok": False, "error": str(exc)})
        except (ValueError, json.JSONDecodeError) as exc:
            return self._jsonReply(400, {"ok": False, "error": str(exc)})
        except RuntimeError as exc:
            return self._jsonReply(502, {"ok": False, "error": str(exc)})

    def dispatchRequest(
        self,
        method: str,
        raw_target: str,
        headers: Optional[Mapping[str, str]] = None,
        body: bytes = b"",
    ) -> Tuple[int, Dict[str, str], Iterator[bytes]]:
        """Dispatch HTTP requests across /api/live/*, aliases, and Borg."""
        verb = str(method or "GET").upper()
        parsed = urllib.parse.urlsplit(str(raw_target or "/"))
        path = parsed.path or "/"
        norm_hdrs = {
            str(k).lower(): str(v) for k, v in (headers or {}).items()
        }

        if verb == "OPTIONS":
            return (
                204,
                {
                    "Access-Control-Allow-Origin": self.cors_origin,
                    "Access-Control-Allow-Methods": "GET, HEAD, POST, OPTIONS",
                    "Access-Control-Allow-Headers": (
                        "Authorization, Content-Type, Range, X-Metaudio-Token"
                    ),
                    "Content-Length": "0",
                },
                iter((b"",)),
            )

        if path.startswith("/api/live/"):
            query_map = urllib.parse.parse_qs(
                parsed.query, keep_blank_values=False
            )
            return self.dispatchLiveApi(verb, path, norm_hdrs, query_map, body)

        rewritten = self.rewriteBorgAlias(raw_target)
        if rewritten is not None:
            return self.borg.dispatch_request(
                verb, rewritten, headers=headers, body=body
            )

        return self.borg.dispatch_request(
            verb, raw_target, headers=headers, body=body
        )

    @staticmethod
    def _readChunkedWire(
        rfile: Any, max_bytes: int = 32 * 1024 * 1024
    ) -> bytes:
        out = bytearray()
        while True:
            size_line = rfile.readline(4096)
            if not size_line:
                break
            out.extend(size_line)
            hdr = size_line.split(b";", 1)[0].strip()
            chunk_len = int(hdr.decode("ascii"), 16)
            if chunk_len == 0:
                trailer = rfile.readline(4096)
                out.extend(trailer or b"\r\n")
                break
            if len(out) + chunk_len > max_bytes:
                raise ValueError("Chunked stream exceeded max_bytes ceiling.")
            out.extend(rfile.read(chunk_len + 2))
        return bytes(out)

    def createHttpServer(
        self,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        bind_and_activate: bool = True,
    ) -> ThreadingHTTPServer:
        """Create a ThreadingHTTPServer bound to this MetaudioWebPortal."""
        portal = self

        class _PortalRequestHandler(BaseHTTPRequestHandler):
            def _handleAny(self) -> None:
                hdr_map = dict(self.headers.items())
                te_hdr = str(
                    self.headers.get("Transfer-Encoding") or ""
                ).lower()
                if "chunked" in te_hdr:
                    raw_body = portal._readChunkedWire(self.rfile)
                else:
                    length = int(self.headers.get("Content-Length") or 0)
                    raw_body = self.rfile.read(length) if length > 0 else b""
                status, resp_hdrs, chunks = portal.dispatchRequest(
                    self.command, self.path, hdr_map, raw_body
                )
                self.send_response(status)
                for h_key, h_val in resp_hdrs.items():
                    self.send_header(h_key, h_val)
                self.end_headers()
                for chunk in chunks:
                    if chunk:
                        self.wfile.write(chunk)

            def do_GET(self) -> None:
                self._handleAny()

            def do_HEAD(self) -> None:
                self._handleAny()

            def do_POST(self) -> None:
                self._handleAny()

            def do_OPTIONS(self) -> None:
                self._handleAny()

            def log_message(self, _format: str, *_args: Any) -> None:
                return

        return ThreadingHTTPServer(
            (host, int(port)),
            _PortalRequestHandler,
            bind_and_activate=bind_and_activate,
        )

    # Compatibility alias for buildDefaultPolicy until CLEAN-SHIMS.
    build_default_policy = buildDefaultPolicy
    # Compatibility alias for issueTriggerToken until CLEAN-SHIMS.
    issue_trigger_token = issueTriggerToken
    # Compatibility alias for rewriteBorgAlias until CLEAN-SHIMS.
    rewrite_borg_alias = rewriteBorgAlias
    # Compatibility alias for authenticateLiveRequest until CLEAN-SHIMS.
    authenticate_live_request = authenticateLiveRequest
    # Compatibility alias for dispatchLiveApi until CLEAN-SHIMS.
    dispatch_live_api = dispatchLiveApi
    # Compatibility alias for dispatchRequest until CLEAN-SHIMS.
    dispatch_request = dispatchRequest
    # Compatibility alias for createHttpServer until CLEAN-SHIMS.
    create_http_server = createHttpServer
