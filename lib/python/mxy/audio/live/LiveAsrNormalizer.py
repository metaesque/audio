"""ASR payload normalizer, chunked-stream decoder, and multipart builder."""

import json
from pathlib import Path
import re
from typing import Any, Dict, List, Mapping, Sequence, Tuple
import uuid

from .LiveTranscriptAppender import LiveTranscriptAppender


class LiveAsrNormalizer:
    """Decodes chunked audio frames, builds ASR forms, and normalizes turns."""

    MIME_EXT_MAP: Mapping[str, str] = {
        "audio/ogg": ".opus",
        "audio/opus": ".opus",
        "application/ogg": ".opus",
        "audio/webm": ".webm",
        "audio/wav": ".wav",
        "audio/x-wav": ".wav",
        "audio/pcm": ".pcm",
        "audio/l16": ".pcm",
        "audio/mp4": ".m4a",
        "audio/m4a": ".m4a",
        "audio/mpeg": ".mp3",
    }
    ALLOWED_EXTS = frozenset(
        {".opus", ".ogg", ".webm", ".wav", ".pcm", ".m4a", ".mp3"}
    )
    SPEAKER_INDEX_RE = re.compile(
        r"^(?:speaker[_\s-]*)?(\d+)$", re.IGNORECASE
    )

    @classmethod
    def mockAsrAdapter(
        cls,
        audio_bytes: bytes,
        filename: str,
        content_type: str,
        speaker_hints: Sequence[str] = (),
    ) -> List[Dict[str, Any]]:
        """Produce deterministic offline diarized segments for dry runs."""
        if not audio_bytes:
            return []
        if audio_bytes.startswith(b"MOCK_JSON:"):
            raw = json.loads(audio_bytes[len(b"MOCK_JSON:") :].decode("utf-8"))
            return cls.normalizeAsrSegments(raw, speaker_hints)
        spk = str(speaker_hints[0]).strip() if speaker_hints else "Speaker 1"
        if audio_bytes.startswith(b"MOCK_TEXT:"):
            txt = (
                audio_bytes[len(b"MOCK_TEXT:") :]
                .decode("utf-8", errors="replace")
                .strip()
            )
            if not txt:
                return []
            return [{"start": 0.0, "end": 2.0, "speaker": spk, "text": txt}]
        est_dur = round(max(1.0, min(30.0, len(audio_bytes) / 2000.0)), 2)
        label = Path(filename or "chunk.opus").stem
        mime = (content_type or "audio/opus").split(";", 1)[0].strip()
        return [
            {
                "start": 0.0,
                "end": est_dur,
                "speaker": spk,
                "text": f"Captured {label} ({len(audio_bytes)} B, {mime}).",
            }
        ]

    @classmethod
    def inferChunkExtension(
        cls, content_type: str = "", filename: str = ""
    ) -> str:
        """Resolve a safe audio file extension from MIME type or filename."""
        mime = str(content_type or "").split(";", 1)[0].strip().lower()
        if mime in cls.MIME_EXT_MAP:
            return cls.MIME_EXT_MAP[mime]
        ext = Path(str(filename or "")).suffix.lower()
        if ext in cls.ALLOWED_EXTS:
            return ext
        return ".opus"

    @staticmethod
    def decodeChunkedStream(raw_stream: bytes) -> List[bytes]:
        """Decode RFC 7230 HTTP chunked-transfer bytes into frame payloads."""
        frames: List[bytes] = []
        pos = 0
        total = len(raw_stream)
        while pos < total:
            line_end = raw_stream.find(b"\r\n", pos)
            if line_end < 0:
                raise ValueError("Malformed chunked stream: missing size CRLF.")
            size_hdr = raw_stream[pos:line_end].split(b";", 1)[0].strip()
            if not size_hdr:
                raise ValueError("Malformed chunked stream: empty chunk size.")
            try:
                chunk_len = int(size_hdr.decode("ascii"), 16)
            except ValueError as exc:
                raise ValueError(
                    "Malformed chunked stream: invalid hex size."
                ) from exc
            pos = line_end + 2
            if chunk_len == 0:
                return frames
            end_pos = pos + chunk_len
            if (
                end_pos + 2 > total
                or raw_stream[end_pos : end_pos + 2] != b"\r\n"
            ):
                raise ValueError(
                    "Malformed chunked stream: truncated frame body."
                )
            frames.append(raw_stream[pos:end_pos])
            pos = end_pos + 2
        raise ValueError(
            "Malformed chunked stream: missing terminal zero chunk."
        )

    @classmethod
    def _resolveSpeakerName(
        cls,
        raw_seg: Mapping[str, Any],
        speaker_hints: Sequence[str],
    ) -> str:
        if raw_seg.get("is_user") is True and speaker_hints:
            return str(speaker_hints[0]).strip()
        raw_spk = raw_seg.get("speaker")
        if raw_spk is None:
            raw_spk = raw_seg.get("speaker_id")
        if raw_spk is None:
            return (
                str(speaker_hints[0]).strip() if speaker_hints else "Speaker 1"
            )
        raw_str = str(raw_spk).replace(":", "").strip()
        match = cls.SPEAKER_INDEX_RE.match(raw_str)
        if match:
            idx = int(match.group(1))
            if 0 <= idx < len(speaker_hints):
                return str(speaker_hints[idx]).strip()
            return f"Speaker {idx + 1}"
        return LiveTranscriptAppender.scrubText(raw_str) or "Speaker 1"

    @classmethod
    def normalizeAsrSegments(
        cls,
        raw_payload: Any,
        speaker_hints: Sequence[str] = (),
    ) -> List[Dict[str, Any]]:
        """Normalize Whisper, Parakeet, or Omi outputs into turn dicts."""
        rows: Sequence[Any] = ()
        if isinstance(raw_payload, list):
            rows = raw_payload
        elif isinstance(raw_payload, Mapping):
            segs = raw_payload.get(
                "segments", raw_payload.get("transcript_segments")
            )
            if isinstance(segs, list):
                rows = segs
            elif raw_payload.get("text"):
                dur = float(raw_payload.get("duration", 0.0) or 0.0)
                rows = [{"start": 0.0, "end": dur, "text": raw_payload["text"]}]

        normalized: List[Dict[str, Any]] = []
        for item in rows:
            if not isinstance(item, Mapping):
                continue
            txt = LiveTranscriptAppender.scrubText(str(item.get("text") or ""))
            if not txt:
                continue
            start_s = max(
                0.0, float(item.get("start", item.get("sec", 0.0)) or 0.0)
            )
            end_s = max(start_s, float(item.get("end", start_s) or start_s))
            normalized.append(
                {
                    "start": round(start_s, 3),
                    "end": round(end_s, 3),
                    "speaker": cls._resolveSpeakerName(item, speaker_hints),
                    "text": txt,
                }
            )
        return normalized

    @staticmethod
    def buildMultipartRequest(
        fields: Mapping[str, str],
        file_field: str,
        filename: str,
        content_type: str,
        file_bytes: bytes,
    ) -> Tuple[bytes, str]:
        """Encode multipart/form-data body and Content-Type header tuple."""
        boundary = f"wmcmetaudio{uuid.uuid4().hex}"
        parts: List[bytes] = []
        for key, val in fields.items():
            parts.append(
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{key}"\r\n\r\n'
                f"{val}\r\n".encode("utf-8")
            )
        clean_mime = (content_type or "application/octet-stream").split(
            "\r", 1
        )[0]
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{file_field}";'
            f' filename="{filename}"\r\n'
            f"Content-Type: {clean_mime}\r\n\r\n".encode("utf-8")
            + file_bytes
            + b"\r\n"
            + f"--{boundary}--\r\n".encode("utf-8")
        )
        return b"".join(parts), f"multipart/form-data; boundary={boundary}"

    # Compatibility alias for mockAsrAdapter until CLEAN-SHIMS.
    mock_asr_adapter = mockAsrAdapter
    # Compatibility alias for inferChunkExtension until CLEAN-SHIMS.
    infer_chunk_extension = inferChunkExtension
    # Compatibility alias for decodeChunkedStream until CLEAN-SHIMS.
    decode_chunked_stream = decodeChunkedStream
    # Compatibility alias for normalizeAsrSegments until CLEAN-SHIMS.
    normalize_asr_segments = normalizeAsrSegments
    # Compatibility alias for buildMultipartRequest until CLEAN-SHIMS.
    build_multipart_request = buildMultipartRequest
