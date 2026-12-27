"""Thread-safe live Opus chunk receiver, ASR adapter, and Omi webhook server."""

import base64
import json
import os
from pathlib import Path
import threading
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple
import urllib.error
import urllib.request
import uuid

from .LiveAsrNormalizer import LiveAsrNormalizer
from .LiveTranscriptAppender import LiveTranscriptAppender

AsrCallable = Callable[[bytes, str, str, Sequence[str]], List[Dict[str, Any]]]
HttpPostCallable = Callable[
    [str, bytes, Mapping[str, str], float], Tuple[int, bytes]
]


class MetaudioLiveServer:
    """Receives live Opus/WebM/PCM chunks and Omi webhooks into transcript.md."""

    MIME_EXT_MAP = LiveAsrNormalizer.MIME_EXT_MAP
    ALLOWED_EXTS = LiveAsrNormalizer.ALLOWED_EXTS
    SPEAKER_INDEX_RE = LiveAsrNormalizer.SPEAKER_INDEX_RE
    DEFAULT_ASR_MODEL: str = "whisper-large-v3-turbo"
    DEFAULT_ASR_TIMEOUT_SEC: float = 30.0

    def __init__(
        self,
        audiox_root: str | Path,
        appender: Optional[LiveTranscriptAppender] = None,
        asr_adapter: Optional[AsrCallable] = None,
        asr_endpoint: str = "",
        asr_model: str = DEFAULT_ASR_MODEL,
        asr_api_key: str = "",
        asr_timeout_sec: float = DEFAULT_ASR_TIMEOUT_SEC,
        http_post_fn: Optional[HttpPostCallable] = None,
        clock_fn: Callable[[], float] = time.time,
        default_speakers: Sequence[str] = (),
    ) -> None:
        """Initialize live receiver, session lock, appender, and ASR seams."""
        self.audiox_root: Path = Path(audiox_root).expanduser().resolve()
        self.appender: LiveTranscriptAppender = (
            appender
            or LiveTranscriptAppender(self.audiox_root, clock_fn=clock_fn)
        )
        self.asr_endpoint: str = str(asr_endpoint or "").strip()
        self.asr_model: str = str(asr_model or self.DEFAULT_ASR_MODEL).strip()
        self.asr_api_key: str = str(asr_api_key or "").strip()
        self.asr_timeout_sec: float = max(1.0, float(asr_timeout_sec))
        self._http_post_fn: HttpPostCallable = (
            http_post_fn or self._defaultHttpPost
        )
        self._asr_adapter: Optional[AsrCallable] = asr_adapter
        self._clock_fn: Callable[[], float] = clock_fn
        self.default_speakers: Tuple[str, ...] = tuple(
            s.strip() for s in default_speakers if str(s).strip()
        )
        self._lock = threading.RLock()
        self._active_id: Optional[str] = None

    @staticmethod
    def mockAsrAdapter(
        audio_bytes: bytes,
        filename: str,
        content_type: str,
        speaker_hints: Sequence[str] = (),
    ) -> List[Dict[str, Any]]:
        """Produce deterministic offline diarized segments for dry runs."""
        return LiveAsrNormalizer.mockAsrAdapter(
            audio_bytes, filename, content_type, speaker_hints
        )

    @staticmethod
    def inferChunkExtension(content_type: str = "", filename: str = "") -> str:
        """Resolve a safe audio file extension from MIME type or filename."""
        return LiveAsrNormalizer.inferChunkExtension(content_type, filename)

    @staticmethod
    def decodeChunkedStream(raw_stream: bytes) -> List[bytes]:
        """Decode RFC 7230 HTTP chunked-transfer bytes into frame payloads."""
        return LiveAsrNormalizer.decodeChunkedStream(raw_stream)

    @classmethod
    def normalizeAsrSegments(
        cls,
        raw_payload: Any,
        speaker_hints: Sequence[str] = (),
    ) -> List[Dict[str, Any]]:
        """Normalize Whisper, Parakeet, or Omi outputs into turn dicts."""
        return LiveAsrNormalizer.normalizeAsrSegments(
            raw_payload, speaker_hints
        )

    @staticmethod
    def _writeBytesAtomic(target_path: Path, data: bytes) -> None:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target_path.with_name(
            f".{target_path.name}.{uuid.uuid4().hex[:8]}.tmp"
        )
        try:
            tmp_path.write_bytes(data)
            os.replace(tmp_path, target_path)
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)

    @staticmethod
    def _defaultHttpPost(
        url: str,
        body: bytes,
        headers: Mapping[str, str],
        timeout_sec: float,
    ) -> Tuple[int, bytes]:
        req = urllib.request.Request(
            url, data=body, headers=dict(headers), method="POST"
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=timeout_sec) as resp:
                status = int(getattr(resp, "status", 200) or 200)
                return status, resp.read()
        except urllib.error.HTTPError as exc:
            err_bytes = exc.read() if exc.fp else b""
            return int(exc.code), err_bytes

    def _transcribeChunk(
        self,
        audio_bytes: bytes,
        filename: str,
        content_type: str,
        speaker_hints: Sequence[str],
    ) -> List[Dict[str, Any]]:
        if self._asr_adapter is not None:
            raw_turns = self._asr_adapter(
                audio_bytes, filename, content_type, speaker_hints
            )
            return self.normalizeAsrSegments(raw_turns, speaker_hints)
        if not self.asr_endpoint:
            return self.mockAsrAdapter(
                audio_bytes, filename, content_type, speaker_hints
            )

        body, mp_type = LiveAsrNormalizer.buildMultipartRequest(
            fields={
                "model": self.asr_model,
                "response_format": "verbose_json",
            },
            file_field="file",
            filename=filename,
            content_type=content_type,
            file_bytes=audio_bytes,
        )
        hdrs: Dict[str, str] = {"Content-Type": mp_type}
        if self.asr_api_key:
            hdrs["Authorization"] = f"Bearer {self.asr_api_key}"
        status, resp_bytes = self._http_post_fn(
            self.asr_endpoint, body, hdrs, self.asr_timeout_sec
        )
        if status < 200 or status >= 300:
            detail = resp_bytes.decode("utf-8", errors="replace")[:200]
            raise RuntimeError(f"ASR endpoint HTTP {status}: {detail}")
        parsed = json.loads(resp_bytes.decode("utf-8"))
        return self.normalizeAsrSegments(parsed, speaker_hints)

    def _resolveSession(
        self,
        session_id: Optional[str] = None,
        auto_slug: str = "",
    ) -> Tuple[str, Dict[str, Any]]:
        if session_id:
            st = self.appender.readState(session_id)
            return st["id"], st
        if self._active_id:
            st = self.appender.readState(self._active_id)
            if st.get("status") == "active":
                return st["id"], st
            self._active_id = None
        active_list = self.appender.listSessions(status="active")
        if active_list:
            latest = active_list[-1]
            self._active_id = str(latest["id"])
            return self._active_id, latest
        if auto_slug:
            started = self.appender.startSession(
                slug=auto_slug,
                title=auto_slug,
                speakers=self.default_speakers,
            )
            self._active_id = str(started["id"])
            return self._active_id, started
        raise ValueError("No active live session; call startSession first.")

    def startSession(
        self,
        slug: str = "session",
        title: str = "",
        speakers: Optional[Sequence[str]] = None,
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Start or resume a live session and bind it as active."""
        with self._lock:
            spk_list = (
                list(speakers)
                if speakers is not None
                else list(self.default_speakers)
            )
            state = self.appender.startSession(
                slug=slug,
                title=title,
                speakers=spk_list,
                session_id=session_id,
            )
            self._active_id = str(state["id"])
            return {"ok": True, "active_id": self._active_id, "state": state}

    def stopSession(
        self,
        session_id: Optional[str] = None,
        collection: str = "meetings",
        finalize: bool = True,
        purge_raw_chunks: bool = False,
    ) -> Dict[str, Any]:
        """Stop an active live session and optionally finalize to collection."""
        with self._lock:
            sid, state = self._resolveSession(session_id)
            if finalize:
                fin = self.appender.finalizeSession(
                    sid,
                    collection=collection,
                    purge_raw_chunks=purge_raw_chunks,
                )
                if self._active_id == sid:
                    self._active_id = None
                return {"ok": True, "finalized": True, **fin}
            if self._active_id == sid:
                self._active_id = None
            return {"ok": True, "finalized": False, "id": sid, "state": state}

    def getStatus(
        self,
        session_id: Optional[str] = None,
        max_tail_chars: int = 6000,
    ) -> Dict[str, Any]:
        """Return live server status, active session tail, and catalog."""
        with self._lock:
            sessions = self.appender.listSessions()
            target_id = session_id or self._active_id
            if not target_id:
                active = [s for s in sessions if s.get("status") == "active"]
                if active:
                    target_id = str(active[-1]["id"])
                    self._active_id = target_id
            tail_payload = (
                self.appender.readTail(target_id, max_chars=max_tail_chars)
                if target_id
                else None
            )
            return {
                "ok": True,
                "active_id": self._active_id,
                "session": tail_payload,
                "sessions": sessions,
                "asr_mode": (
                    "custom"
                    if self._asr_adapter is not None
                    else ("openai_http" if self.asr_endpoint else "mock")
                ),
            }

    def addBookmark(
        self,
        label: str = "Bookmark",
        session_id: Optional[str] = None,
        offset_sec: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Append a 1-tap wrist or mobile bookmark to the active session."""
        with self._lock:
            sid, _state = self._resolveSession(session_id)
            updated = self.appender.addBookmark(
                sid, label=label, offset_sec=offset_sec
            )
            return {
                "ok": True,
                "id": sid,
                "marks": updated["marks"],
                "state": updated,
            }

    def ingestAudioChunk(
        self,
        audio_bytes: bytes,
        session_id: Optional[str] = None,
        content_type: str = "audio/ogg; codecs=opus",
        filename: str = "",
        seq: Optional[int] = None,
        chunk_offset_sec: Optional[float] = None,
        duration_sec: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Persist one raw audio frame, run ASR diarization, and append turns."""
        if not audio_bytes:
            raise ValueError("Audio chunk payload cannot be empty.")
        with self._lock:
            sid, state = self._resolveSession(session_id)
            if state.get("status") == "finalized":
                raise ValueError(
                    f"Cannot ingest into finalized session: {sid}"
                )
            if seq is not None and int(seq) <= int(state.get("seq", 0)):
                return {
                    "ok": True,
                    "id": sid,
                    "seq": int(state.get("seq", 0)),
                    "deduplicated": True,
                    "turns_added": 0,
                    "state": state,
                }

            next_seq = (
                int(seq) if seq is not None else int(state.get("seq", 0)) + 1
            )
            ext = self.inferChunkExtension(
                content_type=content_type, filename=filename
            )
            chunk_name = f"chunk_{next_seq:04d}{ext}"
            chunk_path = (
                self.appender.live_root
                / sid
                / self.appender.CHUNKS_SUBDIR
                / chunk_name
            )
            self._writeBytesAtomic(chunk_path, bytes(audio_bytes))

            hints = list(state.get("speakers") or self.default_speakers)
            turns = self._transcribeChunk(
                bytes(audio_bytes), chunk_name, content_type, hints
            )
            if turns and duration_sec is not None:
                turns[-1]["end"] = max(
                    float(turns[-1].get("end", 0.0)), float(duration_sec)
                )

            base_off = (
                float(chunk_offset_sec)
                if chunk_offset_sec is not None
                else float(state.get("cursor", 0.0))
            )
            prev_turns = int(state.get("turns", 0))
            updated = self.appender.appendTurns(
                sid, turns, chunk_offset_sec=base_off, seq=next_seq
            )
            return {
                "ok": True,
                "id": sid,
                "seq": next_seq,
                "deduplicated": False,
                "chunk_file": chunk_name,
                "turns_added": int(updated.get("turns", 0)) - prev_turns,
                "state": updated,
            }

    def ingestChunkedStream(
        self,
        raw_stream: bytes,
        session_id: Optional[str] = None,
        content_type: str = "audio/ogg; codecs=opus",
        start_seq: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Decode an HTTP chunked-transfer stream and ingest each frame."""
        frames = [f for f in self.decodeChunkedStream(raw_stream) if f]
        if not frames:
            raise ValueError(
                "Chunked stream contained zero non-empty audio frames."
            )
        with self._lock:
            sid, state = self._resolveSession(session_id)
            total_turns = 0
            chunk_files: List[str] = []
            for idx, frame in enumerate(frames):
                seq_val = (
                    (int(start_seq) + idx) if start_seq is not None else None
                )
                res = self.ingestAudioChunk(
                    frame,
                    session_id=sid,
                    content_type=content_type,
                    seq=seq_val,
                )
                total_turns += int(res["turns_added"])
                if res.get("chunk_file"):
                    chunk_files.append(str(res["chunk_file"]))
                state = res["state"]
            return {
                "ok": True,
                "id": sid,
                "frames_ingested": len(frames),
                "chunk_files": chunk_files,
                "turns_added": total_turns,
                "state": state,
            }

    def ingestOmiWebhook(
        self,
        payload: Mapping[str, Any] | Sequence[Any] | bytes,
        session_id: Optional[str] = None,
        content_type: str = "application/json",
    ) -> Dict[str, Any]:
        """Ingest Omi BLE pendant JSON segments or raw audio packets."""
        mime = str(content_type or "").split(";", 1)[0].strip().lower()
        if isinstance(payload, (bytes, bytearray)) and mime != "application/json":
            with self._lock:
                sid, _st = self._resolveSession(
                    session_id, auto_slug="omi-pendant"
                )
                return self.ingestAudioChunk(
                    bytes(payload),
                    session_id=sid,
                    content_type=content_type or "audio/opus",
                )

        parsed: Any = (
            json.loads(bytes(payload).decode("utf-8"))
            if isinstance(payload, (bytes, bytearray))
            else payload
        )
        if isinstance(parsed, Sequence) and not isinstance(
            parsed, (str, bytes, bytearray)
        ):
            parsed = {"segments": list(parsed)}
        if not isinstance(parsed, Mapping):
            raise ValueError(
                "Omi webhook payload must be a JSON object, array, or bytes."
            )

        req_sid = session_id or (
            str(parsed["session_id"]).strip()
            if parsed.get("session_id")
            else None
        )
        auto_slug = LiveTranscriptAppender.sanitizeSlug(
            str(parsed.get("uid") or parsed.get("device") or "omi-pendant")
        )
        with self._lock:
            if req_sid and not (self.appender.live_root / req_sid).exists():
                self.startSession(slug=auto_slug, session_id=req_sid)
            sid, state = self._resolveSession(req_sid, auto_slug=auto_slug)

            b64_audio = parsed.get("audio_base64") or parsed.get("opus_base64")
            if b64_audio:
                raw_audio = base64.b64decode(str(b64_audio))
                pkt_mime = str(parsed.get("mime_type") or "audio/opus")
                seq_num = (
                    int(parsed["seq"])
                    if parsed.get("seq") is not None
                    else None
                )
                return self.ingestAudioChunk(
                    raw_audio,
                    session_id=sid,
                    content_type=pkt_mime,
                    seq=seq_num,
                )

            hints = list(state.get("speakers") or self.default_speakers)
            turns = self.normalizeAsrSegments(parsed, hints)
            seq_val = (
                int(parsed["seq"])
                if parsed.get("seq") is not None
                else int(state.get("seq", 0)) + 1
            )
            base_off = (
                float(parsed["offset_sec"])
                if parsed.get("offset_sec") is not None
                else float(state.get("cursor", 0.0))
            )
            prev_turns = int(state.get("turns", 0))
            updated = self.appender.appendTurns(
                sid, turns, chunk_offset_sec=base_off, seq=seq_val
            )
            return {
                "ok": True,
                "id": sid,
                "seq": seq_val,
                "turns_added": int(updated.get("turns", 0)) - prev_turns,
                "state": updated,
            }

    # Compatibility alias for mockAsrAdapter until CLEAN-SHIMS.
    mock_asr_adapter = mockAsrAdapter
    # Compatibility alias for inferChunkExtension until CLEAN-SHIMS.
    infer_chunk_extension = inferChunkExtension
    # Compatibility alias for decodeChunkedStream until CLEAN-SHIMS.
    decode_chunked_stream = decodeChunkedStream
    # Compatibility alias for normalizeAsrSegments until CLEAN-SHIMS.
    normalize_asr_segments = normalizeAsrSegments
    # Compatibility alias for startSession until CLEAN-SHIMS.
    start_session = startSession
    # Compatibility alias for stopSession until CLEAN-SHIMS.
    stop_session = stopSession
    # Compatibility alias for getStatus until CLEAN-SHIMS.
    get_status = getStatus
    # Compatibility alias for addBookmark until CLEAN-SHIMS.
    add_bookmark = addBookmark
    # Compatibility alias for ingestAudioChunk until CLEAN-SHIMS.
    ingest_audio_chunk = ingestAudioChunk
    # Compatibility alias for ingestChunkedStream until CLEAN-SHIMS.
    ingest_chunked_stream = ingestChunkedStream
    # Compatibility alias for ingestOmiWebhook until CLEAN-SHIMS.
    ingest_omi_webhook = ingestOmiWebhook
