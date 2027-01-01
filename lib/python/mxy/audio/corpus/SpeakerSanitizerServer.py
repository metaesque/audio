"""Loopback HTTP server and Range audio streamer for speaker sanitization."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple
from urllib.parse import parse_qs, urlsplit

from mxy.audio import core, render  # AudioxWorkspacePaths, SpeakerSanitizerHtml
from mxy.core import web  # BlobStoreAdapter

from .SpeakerAuditor import SpeakerAuditor
from .SpeakerContextInferrer import SpeakerContextInferrer
from .SpeakerPatcher import SpeakerPatcher

_CHUNK_RE = re.compile(
    r"^part(\d+)_of_(\d+)_(\d{2})h(\d{2})m(\d{2})s_to_(\d{2})h(\d{2})m(\d{2})s\.m4a$",
    re.IGNORECASE,
)
_TS_RE = re.compile(r"(\d+):(\d{2})(?::(\d{2}))?")
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class SpeakerSanitizerServer:
    """Serves the loopback speaker sanitizer UI, Range audio, and patch APIs."""

    DEFAULT_HOST: str = "127.0.0.1"
    DEFAULT_PORT: int = 7706
    DEFAULT_PROJECT: str = "hcip"
    DEFAULT_COLLECTIONS: Tuple[str, ...] = ("meetings",)
    STREAM_CHUNK_BYTES: int = 65536
    MAX_POST_BYTES: int = 262144

    def __init__(
        self,
        paths: Optional[core.AudioxWorkspacePaths] = None,
        project_name: str = DEFAULT_PROJECT,
        collections: Optional[Sequence[str]] = None,
        audiox_root: Optional[Path] = None,
        auditor: Optional[SpeakerAuditor] = None,
        inferrer: Optional[SpeakerContextInferrer] = None,
        patcher: Optional[SpeakerPatcher] = None,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        out_stream: Any = None,
    ) -> None:
        """Bind workspace paths, speaker collaborators, and loopback endpoint."""
        self.project_name: str = str(project_name or self.DEFAULT_PROJECT).strip()
        self.paths: core.AudioxWorkspacePaths = paths or core.AudioxWorkspacePaths(
            domain_project=self.project_name
        )
        raw_cols = tuple(
            str(c).strip() for c in (collections or self.DEFAULT_COLLECTIONS) if str(c).strip()
        )
        self.collections: Tuple[str, ...] = raw_cols or self.DEFAULT_COLLECTIONS
        self.audiox_root: Path = (
            Path(audiox_root).expanduser().resolve()
            if audiox_root is not None
            else self.paths.defaultAudioxRoot(self.project_name).resolve()
        )
        self.auditor: SpeakerAuditor = auditor or SpeakerAuditor(paths=self.paths)
        self.inferrer: SpeakerContextInferrer = inferrer or SpeakerContextInferrer(
            paths=self.paths, auditor=self.auditor
        )
        self.patcher: SpeakerPatcher = patcher or SpeakerPatcher(
            paths=self.paths, auditor=self.auditor
        )
        self.host: str = str(host or self.DEFAULT_HOST)
        self.port: int = int(port or self.DEFAULT_PORT)
        self.out_stream: Any = out_stream

    @classmethod
    def isLoopbackOrigin(cls, origin: Optional[str]) -> bool:
        """Return True when Origin is absent or targets a loopback host."""
        raw = str(origin or "").strip()
        if not raw:
            return True
        parsed = urlsplit(raw)
        if parsed.scheme not in ("http", "https"):
            return False
        hostname = (parsed.hostname or "").lower()
        return hostname in _LOOPBACK_HOSTS

    @classmethod
    def parseTimestampSec(cls, raw_ts: str) -> int:
        """Parse [MM:SS] or [HH:MM:SS] text into non-negative integer seconds."""
        match = _TS_RE.search(str(raw_ts or ""))
        if not match:
            return 0
        first, second, third = match.group(1), match.group(2), match.group(3)
        if third is not None:
            return max(0, int(first) * 3600 + int(second) * 60 + int(third))
        return max(0, int(first) * 60 + int(second))

    @classmethod
    def discoverAudioSources(cls, item_dir: Path) -> Dict[str, Any]:
        """Inspect item_dir for original.m4a or canonical chunk .m4a fallbacks."""
        master = item_dir / "original.m4a"
        if master.is_file():
            return {
                "mode": "master",
                "default": "original.m4a",
                "files": ["original.m4a"],
                "chunks": [],
            }
        chunks: List[Dict[str, Any]] = []
        if item_dir.is_dir():
            for child in sorted(item_dir.iterdir(), key=lambda p: p.name):
                if not child.is_file():
                    continue
                m = _CHUNK_RE.match(child.name)
                if not m:
                    continue
                start_s = int(m.group(3)) * 3600 + int(m.group(4)) * 60 + int(m.group(5))
                end_s = int(m.group(6)) * 3600 + int(m.group(7)) * 60 + int(m.group(8))
                chunks.append(
                    {
                        "part": int(m.group(1)),
                        "total": int(m.group(2)),
                        "filename": child.name,
                        "start_sec": start_s,
                        "end_sec": end_s,
                    }
                )
        chunks.sort(key=lambda c: (c["start_sec"], c["part"], c["filename"]))
        if chunks:
            return {
                "mode": "chunks",
                "default": chunks[0]["filename"],
                "files": [c["filename"] for c in chunks],
                "chunks": chunks,
            }
        return {"mode": "none", "default": "", "files": [], "chunks": []}

    @classmethod
    def mapTurnAudio(
        cls, timestamp_str: str, audio_info: Mapping[str, Any]
    ) -> Tuple[str, int]:
        """Map a transcript timestamp to (audio_filename, offset_seconds)."""
        sec = cls.parseTimestampSec(timestamp_str)
        mode = str(audio_info.get("mode") or "none")
        if mode == "master":
            return str(audio_info.get("default") or "original.m4a"), sec
        if mode == "chunks":
            chunks = list(audio_info.get("chunks") or ())
            if not chunks:
                return "", sec
            chosen = chunks[0]
            for chunk_meta in chunks:
                start_s = int(chunk_meta.get("start_sec") or 0)
                end_s = int(chunk_meta.get("end_sec") or 0)
                if start_s <= sec < end_s:
                    chosen = chunk_meta
                    break
                if sec >= start_s:
                    chosen = chunk_meta
            offset = max(0, sec - int(chosen.get("start_sec") or 0))
            return str(chosen.get("filename") or ""), offset
        return "", sec

    @staticmethod
    def _isSafeSegment(raw: str) -> bool:
        """Return True when raw is a single safe path segment without traversal."""
        seg = str(raw or "").strip()
        if not seg or seg in (".", ".."):
            return False
        return "/" not in seg and "\\" not in seg and "\x00" not in seg

    def resolveItemDir(self, collection: str, item_name: str) -> Optional[Path]:
        """Resolve a contained meeting directory under audiox_root, or None."""
        col = str(collection or "").strip()
        item = str(item_name or "").strip()
        if not (self._isSafeSegment(col) and self._isSafeSegment(item)):
            return None
        cand = core.AudioxWorkspacePaths.resolveLexicalContainedPath(
            self.audiox_root, f"{col}/{item}"
        )
        if cand is None or not cand.is_dir():
            return None
        resolved = cand.resolve()
        if not resolved.is_relative_to(self.audiox_root):
            return None
        return resolved

    @classmethod
    def _annotateTurn(
        cls,
        raw_turn: Mapping[str, Any],
        audio_info: Mapping[str, Any],
        target_label: str = "",
    ) -> Dict[str, Any]:
        """Normalize one dialogue turn dict and attach audio source and offset."""
        ts = str(raw_turn.get("timestamp") or raw_turn.get("ts") or "")
        spk = str(raw_turn.get("speaker") or "")
        txt = str(raw_turn.get("text") or "")
        is_tgt = bool(raw_turn.get("is_target"))
        if not is_tgt and target_label:
            is_tgt = spk.strip().lower() == target_label.strip().lower()
        src_file, offset_sec = cls.mapTurnAudio(ts, audio_info)
        return {
            "timestamp": ts,
            "speaker": spk,
            "text": txt,
            "is_target": is_tgt,
            "audio_source": src_file,
            "audio_offset_sec": offset_sec,
        }

    @classmethod
    def _normalizeExchanges(
        cls,
        exchanges: Sequence[Mapping[str, Any]],
        audio_info: Mapping[str, Any],
        target_label: str = "",
    ) -> List[Dict[str, Any]]:
        """Normalize SpeakerAuditor sample exchanges with audio seek offsets."""
        out: List[Dict[str, Any]] = []
        for ex in exchanges or ():
            raw_turns = ex.get("turns")
            if isinstance(raw_turns, list):
                turns = [
                    cls._annotateTurn(t, audio_info, target_label=target_label)
                    for t in raw_turns
                ]
            else:
                seq: List[Mapping[str, Any]] = []
                seq.extend(ex.get("before") or ex.get("context_before") or ())
                tgt = ex.get("target")
                if isinstance(tgt, Mapping):
                    seq.append({**dict(tgt), "is_target": True})
                elif ex.get("speaker") or ex.get("text"):
                    seq.append({**dict(ex), "is_target": True})
                seq.extend(ex.get("after") or ex.get("context_after") or ())
                turns = [
                    cls._annotateTurn(t, audio_info, target_label=target_label)
                    for t in seq
                ]
            out.append({"turns": turns})
        return out

    def _collectCandidates(
        self, item_dir: Path, known_speakers: Sequence[str]
    ) -> List[str]:
        """Collect deduplicated candidate speaker names for item_dir."""
        hints = self.inferrer.extractCandidateHints(
            item_dir,
            project_name=self.project_name,
            audiox_root=self.audiox_root,
            known_speakers=known_speakers,
        )
        ordered: List[str] = []
        seen: set[str] = set()
        for key in (
            "candidates",
            "all_candidates",
            "context_candidates",
            "slug_candidates",
            "proposed_candidates",
        ):
            vals = hints.get(key) if isinstance(hints, Mapping) else None
            for raw in vals or ():
                name = str(raw or "").strip()
                low = name.lower()
                if name and low not in seen:
                    seen.add(low)
                    ordered.append(name)
        for raw in known_speakers or ():
            name = str(raw or "").strip()
            low = name.lower()
            if name and low not in seen:
                seen.add(low)
                ordered.append(name)
        return ordered

    def _extractAutoProposal(
        self, item_dir: Path, collection: str, inspected: Mapping[str, Any]
    ) -> Dict[str, str]:
        """Return unambiguous 2-person auto-context old->new mapping if any."""
        auto = self.inferrer.inferAutoContextItem(
            item_dir,
            collection=collection,
            project_name=self.project_name,
            audiox_root=self.audiox_root,
            inspected=inspected,
        )
        if not isinstance(auto, Mapping):
            return {}
        for key in ("speaker_map", "proposed_map", "mappings"):
            raw_map = auto.get(key)
            if isinstance(raw_map, Mapping) and raw_map:
                return {str(k): str(v) for k, v in raw_map.items() if k and v}
        specs = auto.get("map_specs")
        if specs:
            try:
                parsed = self.patcher.parseMapSpecs(list(specs))
                return self.patcher.resolveItemMappings(item_dir.name, parsed)
            except ValueError:
                return {}
        return {}

    def _serializeMeeting(
        self, raw_item: Mapping[str, Any], sample_limit: int = 3
    ) -> Optional[Dict[str, Any]]:
        """Build enriched JSON view for one flagged meeting item."""
        col = str(raw_item.get("collection") or self.collections[0])
        item_name = str(raw_item.get("item_name") or "")
        item_dir = self.resolveItemDir(col, item_name)
        if item_dir is None:
            raw_dir = raw_item.get("item_dir")
            item_dir = Path(str(raw_dir)).resolve() if raw_dir else None
        if item_dir is None or not item_dir.is_dir():
            return None
        audio_info = self.discoverAudioSources(item_dir)
        known = [str(s) for s in (raw_item.get("known_speakers") or ())]
        candidates = self._collectCandidates(item_dir, known)
        proposal = self._extractAutoProposal(item_dir, col, raw_item)
        unknowns: List[Dict[str, Any]] = []
        for unk in raw_item.get("unknown_speakers") or ():
            label = str(unk.get("label") or "")
            samples = self._normalizeExchanges(
                unk.get("samples") or (), audio_info, target_label=label
            )
            if not samples:
                samples = self.getSamples(
                    col, item_name, label, offset=0, limit=sample_limit
                ).get("samples", [])
            unknowns.append(
                {
                    "label": label,
                    "turn_count": int(
                        unk.get("turn_count") or unk.get("count") or 0
                    ),
                    "samples": samples,
                }
            )
        return {
            "collection": col,
            "item_name": item_name,
            "known_speakers": known,
            "candidates": candidates,
            "auto_proposal": proposal,
            "audio_mode": audio_info["mode"],
            "audio_default": audio_info["default"],
            "audio_chunks": audio_info["chunks"],
            "unknown_speakers": unknowns,
        }

    def buildState(self) -> Dict[str, Any]:
        """Audit scoped collections and build the browser UI state payload."""
        report = self.auditor.auditCollections(
            project_name=self.project_name,
            collections=self.collections,
            audiox_root=self.audiox_root,
        )
        roster = self.inferrer.loadProjectRoster(
            self.project_name, self.audiox_root
        )
        raw_flagged = report.get("flagged_items")
        if raw_flagged is None:
            raw_flagged = [
                it
                for it in (report.get("items") or ())
                if it.get("unknown_speakers")
            ]
        meetings: List[Dict[str, Any]] = []
        for raw_item in raw_flagged:
            serialized = self._serializeMeeting(raw_item)
            if serialized is not None and serialized["unknown_speakers"]:
                meetings.append(serialized)
        return {
            "schema_version": 1,
            "project": self.project_name,
            "collections": list(self.collections),
            "project_roster": list(roster),
            "flagged_item_count": len(meetings),
            "meetings": meetings,
        }

    def getSamples(
        self,
        collection: str,
        item_name: str,
        speaker: str,
        offset: int = 0,
        limit: int = 3,
    ) -> Dict[str, Any]:
        """Return paginated dialogue exchanges with audio seek offsets."""
        item_dir = self.resolveItemDir(collection, item_name)
        if item_dir is None:
            raise FileNotFoundError(f"Meeting not found: {collection}/{item_name}")
        tx_path = item_dir / "transcript.md"
        if not tx_path.is_file():
            raise FileNotFoundError(f"transcript.md missing for {item_name}")
        turns = self.auditor.parseTranscriptTurns(
            tx_path.read_text(encoding="utf-8", errors="replace")
        )
        want = str(speaker or "").strip().lower()
        target_indices = [
            idx
            for idx, trn in enumerate(turns)
            if str(trn.get("speaker") or "").strip().lower() == want
        ]
        safe_off = max(0, int(offset))
        safe_lim = max(1, min(20, int(limit)))
        raw_exchanges = self.auditor.selectSampleExchanges(
            turns, target_indices, limit=safe_lim, offset=safe_off
        )
        audio_info = self.discoverAudioSources(item_dir)
        samples = self._normalizeExchanges(
            raw_exchanges, audio_info, target_label=speaker
        )
        return {
            "collection": collection,
            "item_name": item_name,
            "speaker": speaker,
            "offset": safe_off,
            "limit": safe_lim,
            "total_turns": len(target_indices),
            "samples": samples,
        }

    def applySpeakers(
        self,
        collection: str,
        item_name: str,
        mappings: Mapping[str, str],
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Atomically apply confirmed speaker names to transcript and context."""
        item_dir = self.resolveItemDir(collection, item_name)
        if item_dir is None:
            raise FileNotFoundError(f"Meeting not found: {collection}/{item_name}")
        clean_map = {
            str(k).strip(): str(v).strip()
            for k, v in (mappings or {}).items()
            if str(k).strip() and str(v).strip()
        }
        if not clean_map:
            raise ValueError("mappings must contain at least one old->new entry")
        patch_res = self.patcher.patchItem(item_dir, clean_map, dry_run=dry_run)
        refreshed = self.auditor.inspectItem(
            item_dir,
            collection=collection,
            project_name=self.project_name,
            audiox_root=self.audiox_root,
        )
        replacements = int(
            patch_res.get("turn_replacements")
            or patch_res.get("replacements")
            or 0
        )
        outputs = list(patch_res.get("outputs") or ())
        remaining = len(refreshed.get("unknown_speakers") or ())
        if self.out_stream is not None:
            tag = "AUDIOX-SPEAKERS-UI APPLY DRY-RUN" if dry_run else "AUDIOX-SPEAKERS-UI APPLY"
            out_str = ", ".join(str(p) for p in outputs) if outputs else "none"
            print(
                f"[{tag}] Item={item_name} | Replacements={replacements} | "
                f"Remaining={remaining} | Outputs={out_str}",
                file=self.out_stream,
                flush=True,
            )
        return {
            "ok": True,
            "collection": collection,
            "item_name": item_name,
            "dry_run": bool(dry_run),
            "turn_replacements": replacements,
            "outputs": outputs,
            "remaining_unknown_count": remaining,
            "patch": patch_res,
        }

    @staticmethod
    def _corsHeaders(origin: Optional[str]) -> Dict[str, str]:
        """Build loopback CORS headers for HTTP responses."""
        hdrs = {
            "Access-Control-Allow-Methods": "GET, HEAD, POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, Range",
        }
        if origin:
            hdrs["Access-Control-Allow-Origin"] = origin
        return hdrs

    @classmethod
    def _jsonResponse(
        cls,
        status: int,
        payload: Mapping[str, Any],
        origin: Optional[str] = None,
    ) -> Tuple[int, Dict[str, str], Iterator[bytes]]:
        """Encode payload as a UTF-8 JSON HTTP response tuple."""
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        hdrs = {
            "Content-Type": "application/json; charset=utf-8",
            "Content-Length": str(len(raw)),
            "Cache-Control": "no-store",
            **cls._corsHeaders(origin),
        }
        return status, hdrs, iter((raw,))

    @classmethod
    def _iterFileSlice(
        cls, file_path: Path, start: int, end: int
    ) -> Iterator[bytes]:
        """Yield inclusive [start, end] bytes from file_path in 64 KB chunks."""
        remaining = end - start + 1
        with file_path.open("rb") as fh:
            fh.seek(start)
            while remaining > 0:
                buf = fh.read(min(cls.STREAM_CHUNK_BYTES, remaining))
                if not buf:
                    break
                remaining -= len(buf)
                yield buf

    def _handleAudio(
        self,
        verb: str,
        qmap: Mapping[str, List[str]],
        norm_hdrs: Mapping[str, str],
        origin: Optional[str],
    ) -> Tuple[int, Dict[str, str], Iterator[bytes]]:
        """Serve GET or HEAD /api/audio with strict containment and Range 206."""
        col = (qmap.get("collection") or [""])[0]
        item = (qmap.get("item") or [""])[0]
        fname = (qmap.get("file") or [""])[0]
        item_dir = self.resolveItemDir(col, item)
        if item_dir is None or not self._isSafeSegment(fname):
            return self._jsonResponse(400, {"error": "Invalid audio target"}, origin)
        if not fname.lower().endswith(".m4a"):
            return self._jsonResponse(400, {"error": "Only .m4a files allowed"}, origin)
        target = core.AudioxWorkspacePaths.resolveLexicalContainedPath(item_dir, fname)
        if target is None or not target.is_file():
            return self._jsonResponse(404, {"error": "Audio file not found"}, origin)
        resolved = target.resolve()
        if not resolved.is_relative_to(item_dir):
            return self._jsonResponse(400, {"error": "Audio path escapes item dir"}, origin)
        total = resolved.stat().st_size
        range_hdr = norm_hdrs.get("range", "").strip()
        base_hdrs = {
            "Content-Type": "audio/mp4",
            "Accept-Ranges": "bytes",
            "Cache-Control": "no-store",
            **self._corsHeaders(origin),
        }
        if not range_hdr:
            base_hdrs["Content-Length"] = str(total)
            body_it = iter(()) if verb == "HEAD" or total == 0 else self._iterFileSlice(
                resolved, 0, total - 1
            )
            return 200, base_hdrs, body_it
        if total == 0:
            base_hdrs["Content-Range"] = "bytes */0"
            base_hdrs["Content-Length"] = "0"
            return 416, base_hdrs, iter(())
        try:
            parsed = web.BlobStoreAdapter.parseByteRange(range_hdr, total)
        except ValueError:
            parsed = None
        if not parsed:
            base_hdrs["Content-Range"] = f"bytes */{total}"
            base_hdrs["Content-Length"] = "0"
            return 416, base_hdrs, iter(())
        start, end = int(parsed[0]), int(parsed[1])
        if start < 0 or end < start or end >= total:
            base_hdrs["Content-Range"] = f"bytes */{total}"
            base_hdrs["Content-Length"] = "0"
            return 416, base_hdrs, iter(())
        length = end - start + 1
        base_hdrs["Content-Range"] = f"bytes {start}-{end}/{total}"
        base_hdrs["Content-Length"] = str(length)
        body_it = iter(()) if verb == "HEAD" else self._iterFileSlice(resolved, start, end)
        return 206, base_hdrs, body_it

    def _handleApplyPost(
        self, body: bytes, origin: Optional[str]
    ) -> Tuple[int, Dict[str, str], Iterator[bytes]]:
        """Parse and execute POST /api/apply JSON payload atomically."""
        if len(body) > self.MAX_POST_BYTES:
            return self._jsonResponse(413, {"error": "Payload too large"}, origin)
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._jsonResponse(400, {"error": "Invalid JSON body"}, origin)
        if not isinstance(payload, Mapping):
            return self._jsonResponse(400, {"error": "JSON object required"}, origin)
        try:
            res = self.applySpeakers(
                collection=str(payload.get("collection") or ""),
                item_name=str(payload.get("item") or ""),
                mappings=payload.get("mappings") or {},
                dry_run=bool(payload.get("dry_run", False)),
            )
            return self._jsonResponse(200, res, origin)
        except FileNotFoundError as exc:
            return self._jsonResponse(404, {"error": str(exc)}, origin)
        except ValueError as exc:
            return self._jsonResponse(400, {"error": str(exc)}, origin)

    def dispatchRequest(
        self,
        method: str,
        raw_target: str,
        headers: Optional[Mapping[str, str]] = None,
        body: bytes = b"",
    ) -> Tuple[int, Dict[str, str], Iterator[bytes]]:
        """Dispatch an HTTP request across UI, state, samples, audio, and apply."""
        norm_hdrs = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
        origin = norm_hdrs.get("origin", "").strip() or None
        if not self.isLoopbackOrigin(origin):
            return self._jsonResponse(403, {"error": "Forbidden non-loopback origin"})
        verb = str(method or "GET").upper()
        if verb == "OPTIONS":
            hdrs = {"Content-Length": "0", **self._corsHeaders(origin)}
            return 204, hdrs, iter(())
        parsed = urlsplit(str(raw_target or "/"))
        path = parsed.path or "/"
        qmap = parse_qs(parsed.query, keep_blank_values=False)
        if path == "/" and verb in ("GET", "HEAD"):
            page = render.SpeakerSanitizerHtml.renderPage(
                project=self.project_name
            ).encode("utf-8")
            hdrs = {
                "Content-Type": "text/html; charset=utf-8",
                "Content-Length": str(len(page)),
                "Cache-Control": "no-store",
                **self._corsHeaders(origin),
            }
            return 200, hdrs, (iter(()) if verb == "HEAD" else iter((page,)))
        if path == "/ping" and verb == "GET":
            return self._jsonResponse(
                200,
                {
                    "ok": True,
                    "service": "speaker_sanitizer",
                    "project": self.project_name,
                    "collections": list(self.collections),
                },
                origin,
            )
        if path == "/api/state" and verb == "GET":
            return self._jsonResponse(200, self.buildState(), origin)
        if path == "/api/samples" and verb == "GET":
            col = (qmap.get("collection") or [""])[0]
            item = (qmap.get("item") or [""])[0]
            spk = (qmap.get("speaker") or [""])[0]
            try:
                off = int((qmap.get("offset") or ["0"])[0])
                lim = int((qmap.get("limit") or ["3"])[0])
                res = self.getSamples(col, item, spk, offset=off, limit=lim)
                return self._jsonResponse(200, res, origin)
            except FileNotFoundError as exc:
                return self._jsonResponse(404, {"error": str(exc)}, origin)
            except ValueError as exc:
                return self._jsonResponse(400, {"error": str(exc)}, origin)
        if path == "/api/audio" and verb in ("GET", "HEAD"):
            return self._handleAudio(verb, qmap, norm_hdrs, origin)
        if path == "/api/apply" and verb == "POST":
            return self._handleApplyPost(body, origin)
        return self._jsonResponse(404, {"error": f"Unknown route: {path}"}, origin)

    @staticmethod
    def writeChunks(wfile: Any, chunks: Iterator[bytes]) -> bool:
        """Stream response chunks to wfile, ignoring normal client disconnects."""
        try:
            for chunk in chunks:
                if chunk:
                    wfile.write(chunk)
            return True
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return False
        finally:
            close_fn = getattr(chunks, "close", None)
            if callable(close_fn):
                close_fn()

    def createHttpServer(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        bind_and_activate: bool = True,
    ) -> ThreadingHTTPServer:
        """Create a loopback ThreadingHTTPServer bound to dispatchRequest."""
        eff_host = str(host or self.host or self.DEFAULT_HOST)
        eff_port = int(self.port if port is None else port)
        app = self

        class _SanitizerHandler(BaseHTTPRequestHandler):
            """HTTP handler delegating requests to SpeakerSanitizerServer."""

            def log_message(self, format: str, *args: Any) -> None:
                """Suppress noisy loopback HTTP access logs on stderr."""
                return

            def _sendDispatched(self, verb: str, body: bytes = b"") -> None:
                """Write status, headers, and streamed body chunks safely."""
                hdrs_in = {k: v for k, v in self.headers.items()}
                status, hdrs_out, chunks = app.dispatchRequest(
                    verb, self.path, headers=hdrs_in, body=body
                )
                try:
                    self.send_response(status)
                    for key, val in hdrs_out.items():
                        self.send_header(key, val)
                    self.end_headers()
                except (
                    BrokenPipeError,
                    ConnectionResetError,
                    ConnectionAbortedError,
                ):
                    close_fn = getattr(chunks, "close", None)
                    if callable(close_fn):
                        close_fn()
                    return
                app.writeChunks(self.wfile, chunks)

            def do_OPTIONS(self) -> None:
                """Handle CORS preflight OPTIONS requests."""
                self._sendDispatched("OPTIONS")

            def do_GET(self) -> None:
                """Handle GET requests for HTML UI, JSON APIs, and audio."""
                self._sendDispatched("GET")

            def do_HEAD(self) -> None:
                """Handle HEAD requests for HTML UI and Range audio probes."""
                self._sendDispatched("HEAD")

            def do_POST(self) -> None:
                """Handle POST requests for atomic speaker patching."""
                raw_len = int(self.headers.get("Content-Length") or "0")
                bounded = max(0, min(raw_len, app.MAX_POST_BYTES + 1))
                body = self.rfile.read(bounded) if bounded > 0 else b""
                self._sendDispatched("POST", body=body)

        return ThreadingHTTPServer(
            (eff_host, eff_port),
            _SanitizerHandler,
            bind_and_activate=bind_and_activate,
        )
