"""Sandboxed localhost HTTP companion bridge for FFmpeg, symlinks, and rollups."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Optional, Tuple
import urllib.parse

_LIB_PYTHON = Path(__file__).resolve().parents[3]
_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
for _p in (_COMMON_LIB, _LIB_PYTHON):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core  # AudioxProjectConfig, AudioxWorkspacePaths, SymlinkMaintainer  # noqa: E402

from .AudioChunkPlanner import AudioChunkPlanner  # noqa: E402
from .FfmpegChunkEngine import FfmpegChunkEngine  # noqa: E402


class AudioxBridgeHandler(BaseHTTPRequestHandler):
    """Serves /ping, /status, /project-context, /list-rollups, and /prepare."""

    DEFAULT_HOST: str = "127" + ".0" + ".0" + ".1"
    DEFAULT_PORT: int = 8765
    BRIDGE_VERSION: str = "2.6.0"
    MAX_POST_BODY_BYTES: int = 1_048_576
    ALLOWED_AUDIO_EXTS = frozenset(
        {
            ".m4a", ".mp3", ".wav", ".aac", ".flac", ".ogg",
            ".opus", ".mp4", ".m4b", ".mov", ".webm",
        }
    )
    ROLLUP_FILE_RE = re.compile(
        r"^rollup_(?:summaries|context|context_summaries)_(.+)\.md$",
        re.IGNORECASE,
    )
    ALLOWED_ORIGIN_RE = re.compile(
        r"^(?:chrome-extension://[a-z0-9_-]+"
        r"|https://gemini\.google\.com"
        r"|http://(?:127\.0\.0\.1|localhost)(?::\d+)?)$",
        re.IGNORECASE,
    )

    @classmethod
    def createServer(
        cls,
        audio_root: Path,
        engine: FfmpegChunkEngine,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        projects_root: Optional[Path] = None,
    ) -> ThreadingHTTPServer:
        """Instantiate a ThreadingHTTPServer bound to audio_root and engine."""
        resolved_audio_root = Path(audio_root).expanduser().resolve()
        resolved_audio_root.mkdir(parents=True, exist_ok=True)
        resolved_projects_root = (
            Path(projects_root).expanduser().resolve()
            if projects_root is not None
            else resolved_audio_root
        )
        server = ThreadingHTTPServer((host, port), cls)
        setattr(server, "audio_root", resolved_audio_root)
        setattr(server, "projects_root", resolved_projects_root)
        setattr(server, "engine", engine)
        return server

    def log_message(self, format: str, *args: Any) -> None:
        """Suppress noisy per-poll HTTP access logs on stderr."""
        return

    @classmethod
    def isAllowedOrigin(cls, origin: Optional[str]) -> bool:
        """Return True if Origin header is absent or matches allowed origins."""
        if origin is None:
            return True
        cleaned = str(origin).strip()
        return True if not cleaned else bool(cls.ALLOWED_ORIGIN_RE.match(cleaned))

    def _getAudioRoot(self) -> Path:
        """Return bound audio_root Path from the enclosing HTTP server."""
        return getattr(self.server, "audio_root")

    def _getProjectsRoot(self) -> Path:
        """Return bound projects_root Path from the enclosing HTTP server."""
        return getattr(self.server, "projects_root", self._getAudioRoot())

    def _getEngine(self) -> FfmpegChunkEngine:
        """Return bound FfmpegChunkEngine from the enclosing HTTP server."""
        return getattr(self.server, "engine")

    def _resolveProjectAudioxRoot(
        self, project_name: Optional[str] = None
    ) -> Optional[Path]:
        """Resolve <project>/data/audio when project_name is given."""
        if project_name:
            proj_clean = str(project_name).strip().strip("/")
            cand = core.AudioxWorkspacePaths.resolve_contained_path(
                self._getProjectsRoot(), f"{proj_clean}/data/audio"
            )
            if cand is not None and cand.is_dir():
                return cand
        return self._getAudioRoot()

    def _resolveSandboxedTarget(
        self,
        rel_str: str,
        project_name: Optional[str] = None,
        lexical_leaf: bool = False,
    ) -> Optional[Path]:
        """Resolve rel_str safely inside project audiox, audio_root, or root."""
        cleaned = str(rel_str or "").strip().lstrip("/")
        if not cleaned:
            return None
        paths_cls = core.AudioxWorkspacePaths
        resolver = (
            paths_cls.resolveLexicalContainedPath
            if lexical_leaf
            else paths_cls.resolve_contained_path
        )
        projects_root = self._getProjectsRoot()
        audio_root = self._getAudioRoot()

        if project_name:
            proj_clean = str(project_name).strip().strip("/")
            proj_audiox = paths_cls.resolve_contained_path(
                projects_root, f"{proj_clean}/data/audio"
            )
            if proj_audiox is not None:
                cand = resolver(proj_audiox, cleaned)
                if cand is not None:
                    return cand

        cand_audio = resolver(audio_root, cleaned)
        if cand_audio is not None and (
            cand_audio.exists() or cand_audio.is_symlink() or not project_name
        ):
            return cand_audio
        return resolver(projects_root, cleaned)

    @staticmethod
    def _toSafeUploadName(rel_path: str) -> str:
        """Convert relative file path to Gemini-safe upload filename."""
        return core.AudioxProjectConfig.toSafeUploadName(rel_path)

    def _loadProjectContextPayload(
        self, project_name: Optional[str], target_version: Optional[int]
    ) -> Dict[str, Any]:
        """Load declared contextAttachments across living and versioned paths."""
        paths = core.AudioxWorkspacePaths(projects_root=self._getProjectsRoot())
        proj_clean = str(project_name or paths.domain_project).strip().strip("/")
        res = core.AudioxProjectConfig.resolveContextAttachments(
            paths,
            project_name=proj_clean,
            target_version=target_version,
        )
        if not res.get("ok"):
            return {
                "ok": False,
                "error": res.get("error") or "Context load failed.",
            }
        return {
            "ok": True,
            "project": res["project"],
            "version": res["version"],
            "detectedVersion": res["detectedVersion"],
            "files": res["files"],
            "missingRequired": res["missingRequired"],
            "resolvedPaths": res["resolvedPaths"],
        }

    def _sendJson(
        self,
        status_code: int,
        payload: Dict[str, Any],
        allow_cors_origin: Optional[str] = None,
    ) -> None:
        """Serialize payload as UTF-8 JSON with restricted CORS headers."""
        body = json.dumps(payload).encode("utf-8")
        try:
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header(
                "Cache-Control", "no-store, no-cache, must-revalidate, max-age=0"
            )
            self.send_header("Vary", "Origin")
            if allow_cors_origin:
                self.send_header("Access-Control-Allow-Origin", allow_cors_origin)
                self.send_header(
                    "Access-Control-Allow-Methods", "GET, POST, OPTIONS"
                )
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            return

    def _checkRequestOrigin(self) -> Tuple[bool, Optional[str]]:
        """Validate Origin header and emit 403 if untrusted."""
        raw_origin = self.headers.get("Origin")
        if not self.isAllowedOrigin(raw_origin):
            self._sendJson(
                403,
                {"ok": False, "error": "Forbidden cross-origin request."},
                allow_cors_origin=None,
            )
            return False, None
        clean_origin = raw_origin.strip() if raw_origin else None
        return True, clean_origin

    def do_OPTIONS(self) -> None:
        """Handle CORS preflight OPTIONS requests from trusted origins."""
        ok_origin, cors_origin = self._checkRequestOrigin()
        if not ok_origin:
            return
        self._sendJson(200, {"ok": True}, allow_cors_origin=cors_origin)

    def _handleStatusGet(
        self, qs: Dict[str, List[str]], cors_origin: Optional[str]
    ) -> None:
        """Serve GET /status job progress from memory or progress.json."""
        dir_key = (qs.get("dir") or qs.get("stem") or [""])[0]
        project_name: Optional[str] = (qs.get("project") or [None])[0]
        safe_dir = (
            self._resolveSandboxedTarget(dir_key, project_name=project_name)
            if dir_key
            else None
        )
        leaf_key = Path(dir_key).name if dir_key else ""
        engine = self._getEngine()
        job = (
            engine.getJobStatus(dir_key, resolved_dir=safe_dir)
            or (engine.getJobStatus(leaf_key) if safe_dir is None else None)
            if dir_key
            else None
        )
        if job is not None:
            self._sendJson(
                200, {"ok": True, "progress": job}, allow_cors_origin=cors_origin
            )
            return
        prog_file = (
            safe_dir / FfmpegChunkEngine.PROGRESS_FILENAME if safe_dir else None
        )
        if prog_file is not None and prog_file.is_file():
            try:
                data = json.loads(prog_file.read_text(encoding="utf-8"))
                self._sendJson(
                    200,
                    {"ok": True, "progress": data},
                    allow_cors_origin=cors_origin,
                )
                return
            except Exception:
                pass
        self._sendJson(
            200,
            {"ok": False, "error": "No status found for directory."},
            allow_cors_origin=cors_origin,
        )

    def do_GET(self) -> None:
        """Serve /ping, /status, /project-context, and /list-rollups endpoints."""
        ok_origin, cors_origin = self._checkRequestOrigin()
        if not ok_origin:
            return

        parsed_url = urllib.parse.urlsplit(self.path)
        route = parsed_url.path.rstrip("/") or "/"
        qs = urllib.parse.parse_qs(parsed_url.query)

        if route == "/ping":
            self._sendJson(
                200,
                {
                    "ok": True,
                    "version": self.BRIDGE_VERSION,
                    "audio_root": str(self._getAudioRoot()),
                    "projects_root": str(self._getProjectsRoot()),
                },
                allow_cors_origin=cors_origin,
            )
            return

        if route == "/project-context":
            proj = (qs.get("project") or [None])[0]
            raw_ver = qs.get("version")
            ver_num: Optional[int] = None
            if raw_ver and str(raw_ver[0]).strip():
                try:
                    ver_num = int(raw_ver[0])
                except ValueError:
                    ver_num = None
            payload = self._loadProjectContextPayload(proj, ver_num)
            self._sendJson(
                200 if payload.get("ok") else 400,
                payload,
                allow_cors_origin=cors_origin,
            )
            return

        if route == "/list-rollups":
            proj = (qs.get("project") or [None])[0]
            ax_root = self._resolveProjectAudioxRoot(proj)
            rollups: List[Dict[str, Any]] = []
            if ax_root is not None and ax_root.is_dir():
                for entry in sorted(ax_root.iterdir(), key=lambda p: p.name):
                    if entry.is_file() and self.ROLLUP_FILE_RE.match(entry.name):
                        rollups.append(
                            {
                                "filename": entry.name,
                                "sizeBytes": entry.stat().st_size,
                            }
                        )
            self._sendJson(
                200, {"ok": True, "rollups": rollups}, allow_cors_origin=cors_origin
            )
            return

        if route == "/status":
            self._handleStatusGet(qs, cors_origin)
            return

        self._sendJson(
            404,
            {"ok": False, "error": "Unknown endpoint"},
            allow_cors_origin=cors_origin,
        )

    def _handleSyncSymlinksPost(
        self, req: Dict[str, Any], cors_origin: Optional[str]
    ) -> None:
        """Execute POST /sync-symlinks for a single item or full audiox tree."""
        proj = req.get("project")
        item_rel = str(req.get("item_rel_dir") or req.get("dir") or "").strip()
        ax_root = self._resolveProjectAudioxRoot(proj)
        if item_rel:
            target_dir = self._resolveSandboxedTarget(item_rel, project_name=proj)
            if target_dir is None or not target_dir.is_dir():
                self._sendJson(
                    400,
                    {"ok": False, "error": f"Invalid item directory: {item_rel}"},
                    allow_cors_origin=cors_origin,
                )
                return
            res = core.SymlinkMaintainer.syncItemSymlink(
                target_dir, dry_run=False, replace_regular_file=True
            )
            if ax_root is not None and ax_root.is_dir():
                core.SymlinkMaintainer.syncRollupSymlinks(ax_root, dry_run=False)
            self._sendJson(
                200,
                {
                    "ok": True,
                    "updated": res["updated"],
                    "target": res["target"],
                    "reason": res["reason"],
                },
                allow_cors_origin=cors_origin,
            )
            return

        if ax_root is None or not ax_root.is_dir():
            self._sendJson(
                400,
                {"ok": False, "error": "Target root not found."},
                allow_cors_origin=cors_origin,
            )
            return
        tree_res = core.SymlinkMaintainer.syncTree([ax_root], dry_run=False)
        self._sendJson(
            200,
            {
                "ok": True,
                "inspected_count": tree_res["inspected_count"],
                "updated_count": tree_res["updated_count"],
                "rollup_links_updated": tree_res["rollup_links_updated"],
            },
            allow_cors_origin=cors_origin,
        )

    @staticmethod
    def _parsePrepareOptions(
        req: Dict[str, Any],
    ) -> Tuple[Optional[float], float, str, List[str]]:
        """Extract and validate chunk_mins, overlap_secs, profile, and switches."""
        raw_mins = req.get("chunk_mins")
        chunk_mins: Optional[float] = None
        if raw_mins is not None and str(raw_mins).strip() != "":
            chunk_mins = float(raw_mins)
            if chunk_mins <= 0.0:
                raise ValueError("chunk_mins must be positive.")
        raw_ov = req.get(
            "overlap_secs", AudioChunkPlanner.DEFAULT_OVERLAP_DURATION_SECS
        )
        overlap_secs = float(raw_ov)
        if overlap_secs < 0.0:
            raise ValueError("overlap_secs cannot be negative.")
        profile = (
            str(req.get("profile") or AudioChunkPlanner.PROFILE_AUTO)
            .strip()
            .lower()
        )
        raw_sw = req.get("switch_profiles")
        if raw_sw is None:
            raw_sw = req.get("switch_profile")
        if raw_sw is None:
            switches: List[str] = []
        elif isinstance(raw_sw, str):
            switches = [raw_sw] if raw_sw.strip() else []
        elif isinstance(raw_sw, list) and all(
            isinstance(item, str) for item in raw_sw
        ):
            switches = [item.strip() for item in raw_sw if item.strip()]
        else:
            raise ValueError(
                "switch_profiles must be a string or list of strings."
            )
        return chunk_mins, overlap_secs, profile, switches

    def _resolvePrepareTarget(
        self, req: Dict[str, Any], filepath: str
    ) -> Tuple[Optional[Path], Optional[str]]:
        """Resolve and validate sandboxed target audio path or return error msg."""
        target_path: Optional[Path] = None
        paths_cls = core.AudioxWorkspacePaths
        if req.get("work_dir"):
            explicit_base = paths_cls.resolve_contained_path(
                self._getProjectsRoot(), str(req["work_dir"])
            )
            if explicit_base is not None:
                target_path = paths_cls.resolveLexicalContainedPath(
                    explicit_base, filepath
                )
        if target_path is None:
            target_path = self._resolveSandboxedTarget(
                filepath, project_name=req.get("project"), lexical_leaf=True
            )
        if target_path is None:
            return None, f"Audio file not found in workspace: {filepath}"

        try:
            resolved_media = target_path.resolve()
        except OSError:
            resolved_media = None
        if (
            resolved_media is None
            or not resolved_media.exists()
            or not resolved_media.is_file()
        ):
            return None, f"Audio file not found in workspace: {filepath}"
        if (
            target_path.suffix.lower() not in self.ALLOWED_AUDIO_EXTS
            and resolved_media.suffix.lower() not in self.ALLOWED_AUDIO_EXTS
        ):
            return None, f"Unsupported audio file extension: {target_path.name}"
        return target_path, None

    def _handlePreparePost(
        self, req: Dict[str, Any], cors_origin: Optional[str]
    ) -> None:
        """Validate target audio file and queue async FFmpeg chunk preparation."""
        filepath = str(req.get("filepath") or req.get("filename") or "")
        try:
            chunk_mins, overlap_secs, profile, switches = (
                self._parsePrepareOptions(req)
            )
        except (TypeError, ValueError) as exc:
            self._sendJson(
                400, {"ok": False, "error": str(exc)}, allow_cors_origin=cors_origin
            )
            return

        target_path, err_msg = self._resolvePrepareTarget(req, filepath)
        if target_path is None:
            self._sendJson(
                400, {"ok": False, "error": err_msg}, allow_cors_origin=cors_origin
            )
            return

        try:
            AudioChunkPlanner.resolveProfileTimeline(
                profile=profile,
                switch_profiles=switches,
                context_path=target_path.parent / "context.md",
            )
        except ValueError as exc:
            self._sendJson(
                400, {"ok": False, "error": str(exc)}, allow_cors_origin=cors_origin
            )
            return

        try:
            init_state = self._getEngine().queueAsyncPrepare(
                target_path=target_path,
                chunk_mins=chunk_mins,
                overlap_secs=overlap_secs,
                profile=profile,
                switch_profiles=switches,
            )
            self._sendJson(
                200,
                {"ok": True, "progress": init_state},
                allow_cors_origin=cors_origin,
            )
        except Exception as exc:
            self._sendJson(
                500, {"ok": False, "error": str(exc)}, allow_cors_origin=cors_origin
            )

    def do_POST(self) -> None:
        """Serve /prepare (async FFmpeg chunking) and /sync-symlinks."""
        ok_origin, cors_origin = self._checkRequestOrigin()
        if not ok_origin:
            return

        route = urllib.parse.urlsplit(self.path).path.rstrip("/") or "/"
        try:
            length = max(0, int(self.headers.get("Content-Length", "0")))
        except ValueError:
            self._sendJson(
                400,
                {"ok": False, "error": "Invalid Content-Length header."},
                allow_cors_origin=cors_origin,
            )
            return
        if length > self.MAX_POST_BODY_BYTES:
            self._sendJson(
                413,
                {"ok": False, "error": "Request body exceeds maximum allowed size."},
                allow_cors_origin=cors_origin,
            )
            return

        raw = (
            self.rfile.read(length).decode("utf-8", errors="replace")
            if length > 0
            else "{}"
        )
        try:
            req = json.loads(raw)
        except json.JSONDecodeError as exc:
            self._sendJson(
                400,
                {"ok": False, "error": f"Invalid JSON body: {exc}"},
                allow_cors_origin=cors_origin,
            )
            return
        if not isinstance(req, dict):
            self._sendJson(
                400,
                {"ok": False, "error": "JSON body must be an object."},
                allow_cors_origin=cors_origin,
            )
            return

        if route == "/sync-symlinks":
            self._handleSyncSymlinksPost(req, cors_origin)
            return
        if route == "/prepare":
            self._handlePreparePost(req, cors_origin)
            return
        self._sendJson(
            404,
            {"ok": False, "error": "Unknown POST endpoint"},
            allow_cors_origin=cors_origin,
        )

    # Compatibility alias for createServer until CLEAN-SHIMS.
    create_server = createServer
    # Compatibility alias for isAllowedOrigin until CLEAN-SHIMS.
    is_allowed_origin = isAllowedOrigin
