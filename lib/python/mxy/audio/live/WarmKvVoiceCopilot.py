"""Warm-KV prefix-pinned spoken co-pilot and injectable TTS synthesizer."""

import base64
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple
import urllib.error
import urllib.request

_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.audio import core  # AudioxProjectConfig, AudioxWorkspacePaths  # noqa: E402
from mxy.core import workspace  # PromptLoader  # noqa: E402

from .LiveTranscriptAppender import LiveTranscriptAppender  # noqa: E402

ChatCallable = Callable[[Sequence[Mapping[str, str]]], str]
TtsCallable = Callable[[str, str], Tuple[bytes, str]]
HttpPostCallable = Callable[
    [str, bytes, Mapping[str, str], float], Tuple[int, bytes]
]


class WarmKvVoiceCopilot:
    """Combines byte-stable domain prefixes with live transcripts for Q&A."""

    DEFAULT_SYSTEM_CHARTER: str = workspace.PromptLoader().readPromptTemplate(
        "audiox_voice_copilot"
    )
    DEFAULT_CHAT_MODEL: str = "qwen2.5-32b-instruct"
    DEFAULT_TTS_MODEL: str = "kokoro-v1"
    DEFAULT_TTS_VOICE: str = "af_heart"
    DEFAULT_TIMEOUT_SEC: float = 25.0
    FENCE_BLOCK_RE = re.compile(r"\x60{3,}[\s\S]*?\x60{3,}")
    MD_HEADING_RE = re.compile(r"(?m)^\s*#{1,6}\s+")
    MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")

    def __init__(
        self,
        audiox_root: Optional[str | Path] = None,
        paths: Optional[core.AudioxWorkspacePaths] = None,
        appender: Optional[LiveTranscriptAppender] = None,
        system_charter: Optional[str] = None,
        chat_adapter: Optional[ChatCallable] = None,
        chat_endpoint: str = "",
        chat_model: str = DEFAULT_CHAT_MODEL,
        chat_api_key: str = "",
        tts_adapter: Optional[TtsCallable] = None,
        tts_endpoint: str = "",
        tts_model: str = DEFAULT_TTS_MODEL,
        tts_voice: str = DEFAULT_TTS_VOICE,
        tts_api_key: str = "",
        tts_response_format: str = "opus",
        http_post_fn: Optional[HttpPostCallable] = None,
        timeout_sec: float = DEFAULT_TIMEOUT_SEC,
        clock_fn: Callable[[], float] = time.time,
    ) -> None:
        """Initialize Warm-KV prefix cache, live appender, chat, and TTS."""
        self.paths: core.AudioxWorkspacePaths = (
            paths
            or core.AudioxWorkspacePaths(explicit_audio_root=audiox_root)
        )
        resolved_root = (
            Path(audiox_root).expanduser().resolve()
            if audiox_root is not None
            else self.paths.defaultAudioxRoot()
        )
        self.audiox_root: Path = resolved_root
        self.appender: LiveTranscriptAppender = (
            appender
            or LiveTranscriptAppender(self.audiox_root, clock_fn=clock_fn)
        )
        if system_charter is not None and str(system_charter).strip():
            eff_charter = str(system_charter).strip()
        else:
            eff_charter = (
                workspace.PromptLoader(
                    projects_root=self.paths.projects_root
                ).readPromptTemplate("audiox_voice_copilot")
                or self.DEFAULT_SYSTEM_CHARTER
            )
        self.system_charter: str = eff_charter.strip()
        self._chat_adapter: Optional[ChatCallable] = chat_adapter
        self.chat_endpoint: str = str(chat_endpoint or "").strip()
        self.chat_model: str = str(chat_model or self.DEFAULT_CHAT_MODEL).strip()
        self.chat_api_key: str = str(chat_api_key or "").strip()
        self._tts_adapter: Optional[TtsCallable] = tts_adapter
        self.tts_endpoint: str = str(tts_endpoint or "").strip()
        self.tts_model: str = str(tts_model or self.DEFAULT_TTS_MODEL).strip()
        self.tts_voice: str = str(tts_voice or self.DEFAULT_TTS_VOICE).strip()
        self.tts_api_key: str = str(tts_api_key or "").strip()
        self.tts_response_format: str = (
            str(tts_response_format or "opus").strip().lower()
        )
        self._http_post_fn: HttpPostCallable = (
            http_post_fn or self._defaultHttpPost
        )
        self.timeout_sec: float = max(1.0, float(timeout_sec))
        self._clock_fn: Callable[[], float] = clock_fn
        self._cached_prefix_key: Optional[Tuple[str, ...]] = None
        self._cached_prefix_payload: Optional[Dict[str, Any]] = None

    @staticmethod
    def computePrefixHash(prefix_text: str) -> str:
        """Compute deterministic 16-hex SHA-256 digest of a pinned prefix."""
        digest = hashlib.sha256(str(prefix_text or "").encode("utf-8"))
        return digest.hexdigest()[:16]

    @classmethod
    def scrubSpokenText(cls, raw_text: str) -> str:
        """Clean raw LLM Markdown output into smooth zero-backtick speech."""
        text = cls.FENCE_BLOCK_RE.sub(" ", str(raw_text or ""))
        text = cls.MD_LINK_RE.sub(r"\1", text)
        text = cls.MD_HEADING_RE.sub("", text)
        text = (
            text.replace(chr(96), "")
            .replace("\u2014", ", ")
            .replace("\u2013", ", ")
        )
        text = text.replace("**", "").replace("__", "").replace("* ", "")
        return " ".join(text.split())

    @staticmethod
    def mockTtsWav(
        spoken_text: str,
        sample_rate: int = 16000,
    ) -> Tuple[bytes, str]:
        """Synthesize a deterministic offline 16-bit mono RIFF WAV buffer."""
        sr = max(8000, int(sample_rate))
        dur_ms = min(250, max(40, len(str(spoken_text or "")) * 2))
        num_samples = max(160, (sr * dur_ms) // 1000)
        pcm_frames = bytearray()
        for idx in range(num_samples):
            amp = int(2800.0 * math.sin(2.0 * math.pi * 440.0 * idx / sr))
            pcm_frames.extend(struct.pack("<h", amp))
        data_size = len(pcm_frames)
        header = struct.pack(
            "<4sI4s4sIHHIIHH4sI",
            b"RIFF",
            36 + data_size,
            b"WAVE",
            b"fmt ",
            16,
            1,
            1,
            sr,
            sr * 2,
            2,
            16,
            b"data",
            data_size,
        )
        return bytes(header + pcm_frames), "audio/wav"

    @classmethod
    def mockChatAdapter(cls, messages: Sequence[Mapping[str, str]]) -> str:
        """Return a deterministic offline spoken answer from trailing prompt."""
        user_content = ""
        for msg in reversed(messages):
            if str(msg.get("role") or "") == "user":
                user_content = str(msg.get("content") or "")
                break
        q_marker = "OPERATOR QUESTION:"
        question = (
            user_content.split(q_marker, 1)[-1].strip()
            if q_marker in user_content
            else user_content.strip()
        )
        tx_lines = [
            ln.strip()
            for ln in user_content.splitlines()
            if ln.strip().startswith("[") and ":" in ln
        ]
        latest = (
            tx_lines[-1] if tx_lines else "No live speaker turns recorded yet."
        )
        return cls.scrubSpokenText(
            f"Offline co-pilot ready. Latest context {latest} Regarding:"
            f" {question}"
        )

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

    @staticmethod
    def _resolveContextCandidate(
        raw_entry: str | Path,
        data_dir: Path,
        projects_root: Path,
    ) -> Optional[Path]:
        if isinstance(raw_entry, Path) and raw_entry.is_file():
            return raw_entry.resolve()
        raw_str = str(raw_entry or "").strip()
        if not raw_str or "\x00" in raw_str:
            return None
        direct = Path(raw_str).expanduser()
        if direct.is_absolute() and direct.is_file():
            return direct.resolve()
        for base in (data_dir, projects_root):
            if not base.is_dir():
                continue
            cand = core.AudioxWorkspacePaths.resolve_contained_path(
                base, raw_str
            )
            if cand is not None and cand.is_file():
                return cand
        return None

    @classmethod
    def discoverProjectContextFiles(
        cls,
        paths: core.AudioxWorkspacePaths,
        project_name: Optional[str] = None,
        audio_root: Optional[Path] = None,
        extra_files: Sequence[str | Path] = (),
    ) -> List[Path]:
        """Resolve ordered primer, context specs, and extra dossier files."""
        proj = (project_name or paths.domain_project).strip()
        data_dir = paths.domainDataDir(proj)
        ctx = core.AudioxProjectConfig.resolveContextAttachments(
            paths, project_name=proj, audio_root=audio_root
        )
        resolved: List[Path] = []
        seen: set[Path] = set()
        for abs_p in ctx.get("absPaths") or ():
            if isinstance(abs_p, Path) and abs_p not in seen:
                seen.add(abs_p)
                resolved.append(abs_p)
        if resolved and not resolved[0].name.lower().endswith("primer.md"):
            primer_idx = next(
                (
                    i
                    for i, p in enumerate(resolved)
                    if p.name.lower().endswith("primer.md")
                ),
                -1,
            )
            if primer_idx > 0:
                resolved.insert(0, resolved.pop(primer_idx))
        for entry in extra_files:
            hit = cls._resolveContextCandidate(
                entry, data_dir, paths.projects_root
            )
            if hit is not None and hit not in seen:
                seen.add(hit)
                resolved.append(hit)
        return resolved

    def loadPinnedPrefix(
        self,
        extra_files: Sequence[str | Path] = (),
        force_reload: bool = False,
    ) -> Dict[str, Any]:
        """Build or return cached byte-stable prefix context and SHA-256 hash."""
        files = self.discoverProjectContextFiles(
            self.paths,
            audio_root=self.audiox_root,
            extra_files=extra_files,
        )
        cache_key = tuple(str(p) for p in files)
        if (
            not force_reload
            and self._cached_prefix_key == cache_key
            and self._cached_prefix_payload is not None
        ):
            return dict(self._cached_prefix_payload)

        sections: List[str] = [self.system_charter]
        rel_labels: List[str] = []
        for fpath in files:
            rel = self.paths.format_rel(fpath)
            rel_labels.append(rel)
            body = fpath.read_text(encoding="utf-8", errors="replace").strip()
            sections.append(f"=== PINNED DOSSIER: {rel} ===\n{body}")

        prefix_text = "\n\n".join(sections).strip()
        payload: Dict[str, Any] = {
            "prefix_text": prefix_text,
            "prefix_hash": self.computePrefixHash(prefix_text),
            "prefix_chars": len(prefix_text),
            "files": rel_labels,
        }
        self._cached_prefix_key = cache_key
        self._cached_prefix_payload = payload
        return dict(payload)

    def _resolveLiveTail(
        self,
        session_id: Optional[str],
        max_tail_chars: int,
    ) -> Dict[str, Any]:
        target_id = str(session_id or "").strip()
        if not target_id:
            active = self.appender.listSessions(status="active")
            if active:
                target_id = str(active[-1]["id"])
        if not target_id:
            return {"session_id": None, "tail": "", "marks": []}
        tail_info = self.appender.readTail(target_id, max_chars=max_tail_chars)
        return {
            "session_id": tail_info["id"],
            "tail": tail_info["tail"],
            "marks": tail_info["marks"],
        }

    def buildMessages(
        self,
        question: str,
        session_id: Optional[str] = None,
        max_tail_chars: int = 8000,
        extra_files: Sequence[str | Path] = (),
    ) -> Dict[str, Any]:
        """Compose prefix-pinned system message and dynamic user prompt."""
        clean_q = LiveTranscriptAppender.scrubText(question)
        if not clean_q:
            raise ValueError("Co-pilot question cannot be empty.")

        pinned = self.loadPinnedPrefix(extra_files=extra_files)
        live_ctx = self._resolveLiveTail(
            session_id=session_id, max_tail_chars=max_tail_chars
        )

        user_parts: List[str] = []
        if live_ctx["marks"]:
            formatted_marks = ", ".join(
                f"{m['ts']} {m['label']}" for m in live_ctx["marks"][-8:]
            )
            user_parts.append(f"RECENT BOOKMARKS: {formatted_marks}")
        if live_ctx["tail"].strip():
            user_parts.append(
                f"LIVE TRANSCRIPT TAIL:\n{live_ctx['tail'].strip()}"
            )
        user_parts.append(f"OPERATOR QUESTION: {clean_q}")

        messages = [
            {"role": "system", "content": pinned["prefix_text"]},
            {"role": "user", "content": "\n\n".join(user_parts)},
        ]
        return {
            "session_id": live_ctx["session_id"],
            "prefix_hash": pinned["prefix_hash"],
            "prefix_chars": pinned["prefix_chars"],
            "files": pinned["files"],
            "messages": messages,
        }

    def _dispatchChatHttp(
        self, messages: Sequence[Mapping[str, str]]
    ) -> str:
        is_gemini = ":generatecontent" in self.chat_endpoint.lower()
        hdrs: Dict[str, str] = {"Content-Type": "application/json"}
        if is_gemini:
            sys_txt = "\n\n".join(
                str(m["content"]) for m in messages if m.get("role") == "system"
            )
            usr_txt = "\n\n".join(
                str(m["content"]) for m in messages if m.get("role") != "system"
            )
            body_obj: Dict[str, Any] = {
                "systemInstruction": {"parts": [{"text": sys_txt}]},
                "contents": [{"role": "user", "parts": [{"text": usr_txt}]}],
            }
            if self.chat_api_key:
                hdrs["x-goog-api-key"] = self.chat_api_key
        else:
            body_obj = {
                "model": self.chat_model,
                "messages": [dict(m) for m in messages],
                "temperature": 0.2,
            }
            if self.chat_api_key:
                hdrs["Authorization"] = f"Bearer {self.chat_api_key}"

        status, resp_bytes = self._http_post_fn(
            self.chat_endpoint,
            json.dumps(body_obj).encode("utf-8"),
            hdrs,
            self.timeout_sec,
        )
        if status < 200 or status >= 300:
            detail = resp_bytes.decode("utf-8", errors="replace")[:200]
            raise RuntimeError(f"Co-pilot chat HTTP {status}: {detail}")
        parsed = json.loads(resp_bytes.decode("utf-8"))
        if is_gemini:
            cands = parsed.get("candidates") or []
            parts = (
                ((cands[0].get("content") or {}).get("parts") or [])
                if cands
                else []
            )
            return "".join(str(p.get("text") or "") for p in parts)
        choices = parsed.get("choices") or []
        msg = (choices[0].get("message") or {}) if choices else {}
        return str(msg.get("content") or "")

    def synthesizeSpeech(
        self, spoken_text: str, voice: str = ""
    ) -> Dict[str, Any]:
        """Generate TTS audio bytes and base64 payload via adapter or HTTP."""
        clean_spoken = self.scrubSpokenText(spoken_text)
        chosen_voice = str(voice or self.tts_voice).strip()
        if self._tts_adapter is not None:
            audio_bytes, mime = self._tts_adapter(clean_spoken, chosen_voice)
        elif self.tts_endpoint:
            hdrs: Dict[str, str] = {"Content-Type": "application/json"}
            if self.tts_api_key:
                hdrs["Authorization"] = f"Bearer {self.tts_api_key}"
            req_obj = {
                "model": self.tts_model,
                "input": clean_spoken,
                "voice": chosen_voice,
                "response_format": self.tts_response_format,
            }
            status, resp_bytes = self._http_post_fn(
                self.tts_endpoint,
                json.dumps(req_obj).encode("utf-8"),
                hdrs,
                self.timeout_sec,
            )
            if status < 200 or status >= 300:
                detail = resp_bytes.decode("utf-8", errors="replace")[:200]
                raise RuntimeError(f"Co-pilot TTS HTTP {status}: {detail}")
            audio_bytes = resp_bytes
            fmt = self.tts_response_format
            mime = (
                "audio/wav"
                if fmt == "wav"
                else ("audio/mpeg" if fmt == "mp3" else "audio/opus")
            )
        else:
            audio_bytes, mime = self.mockTtsWav(clean_spoken)

        raw_buf = bytes(audio_bytes)
        return {
            "mime_type": mime,
            "audio_bytes": raw_buf,
            "audio_base64": base64.b64encode(raw_buf).decode("ascii"),
            "size_bytes": len(raw_buf),
        }

    def ask(
        self,
        question: str,
        session_id: Optional[str] = None,
        include_tts: bool = True,
        voice: str = "",
        max_tail_chars: int = 8000,
        extra_files: Sequence[str | Path] = (),
    ) -> Dict[str, Any]:
        """Query the prefix-pinned co-pilot and optionally synthesize speech."""
        t0 = float(self._clock_fn())
        envelope = self.buildMessages(
            question=question,
            session_id=session_id,
            max_tail_chars=max_tail_chars,
            extra_files=extra_files,
        )
        if self._chat_adapter is not None:
            raw_answer = self._chat_adapter(envelope["messages"])
            chat_mode = "custom"
        elif self.chat_endpoint:
            raw_answer = self._dispatchChatHttp(envelope["messages"])
            chat_mode = "http"
        else:
            raw_answer = self.mockChatAdapter(envelope["messages"])
            chat_mode = "mock"

        spoken_answer = self.scrubSpokenText(raw_answer)
        elapsed = round(max(0.0, (float(self._clock_fn()) - t0) * 1000.0), 2)
        result: Dict[str, Any] = {
            "ok": True,
            "session_id": envelope["session_id"],
            "question": LiveTranscriptAppender.scrubText(question),
            "answer": spoken_answer,
            "prefix_hash": envelope["prefix_hash"],
            "prefix_chars": envelope["prefix_chars"],
            "pinned_files": envelope["files"],
            "chat_mode": chat_mode,
            "elapsed_ms": elapsed,
        }
        if include_tts:
            tts_out = self.synthesizeSpeech(spoken_answer, voice=voice)
            result["tts_mime_type"] = tts_out["mime_type"]
            result["tts_audio_base64"] = tts_out["audio_base64"]
            result["tts_size_bytes"] = tts_out["size_bytes"]
        return result

    # Compatibility alias for computePrefixHash until CLEAN-SHIMS.
    compute_prefix_hash = computePrefixHash
    # Compatibility alias for scrubSpokenText until CLEAN-SHIMS.
    scrub_spoken_text = scrubSpokenText
    # Compatibility alias for mockTtsWav until CLEAN-SHIMS.
    mock_tts_wav = mockTtsWav
    # Compatibility alias for mockChatAdapter until CLEAN-SHIMS.
    mock_chat_adapter = mockChatAdapter
    # Compatibility alias for discoverProjectContextFiles until CLEAN-SHIMS.
    discover_project_context_files = discoverProjectContextFiles
    # Compatibility alias for loadPinnedPrefix until CLEAN-SHIMS.
    load_pinned_prefix = loadPinnedPrefix
    # Compatibility alias for buildMessages until CLEAN-SHIMS.
    build_messages = buildMessages
    # Compatibility alias for synthesizeSpeech until CLEAN-SHIMS.
    synthesize_speech = synthesizeSpeech
