"""Crash-safe monotonic diarized transcript appender for live sessions."""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # AtomicFileWriter, BaseWorkspacePaths  # noqa: E402


class LiveTranscriptAppender:
    """Manages live session state, monotonic turns, recovery, and promotion."""

    LIVE_SUBDIR: str = "live"
    CHUNKS_SUBDIR: str = "chunks"
    STATE_FILENAME: str = "session_state.json"
    TRANSCRIPT_FILENAME: str = "transcript.md"
    ITEM_META_FILENAME: str = "item_meta.json"
    BOOKMARK_TAG: str = "[BOOKMARK]"
    SLUG_CLEAN_RE = re.compile(r"[^A-Za-z0-9_-]+")
    DASH_RUN_RE = re.compile(r"-{2,}")
    LEADING_TS_RE = re.compile(
        r"^\[(?:(\d{1,2}):)?(\d{2,3}):(\d{2})\]\s*(.*)$"
    )

    def __init__(
        self,
        audiox_root: str | Path,
        clock_fn: Callable[[], float] = time.time,
    ) -> None:
        """Bind target audiox root directory and injectable wall-clock seam."""
        self.audiox_root: Path = Path(audiox_root).expanduser().resolve()
        self.live_root: Path = self.audiox_root / self.LIVE_SUBDIR
        self._clock_fn: Callable[[], float] = clock_fn

    @classmethod
    def sanitizeSlug(
        cls,
        raw_slug: str,
        fallback: str = "session",
        max_len: int = 48,
    ) -> str:
        """Normalize raw title or slug into a safe ASCII folder suffix."""
        cleaned = cls.SLUG_CLEAN_RE.sub("-", str(raw_slug or "").strip())
        cleaned = cls.DASH_RUN_RE.sub("-", cleaned).strip("-_")
        if max_len > 0:
            cleaned = cleaned[:max_len].rstrip("-_")
        return cleaned or fallback

    @staticmethod
    def formatTimestamp(seconds: float) -> str:
        """Format non-negative seconds as bracketed MM:SS or HH:MM:SS."""
        total = max(0, int(round(float(seconds or 0.0))))
        lb, rb = "[", "]"
        if total < 3600:
            mm, ss = divmod(total, 60)
            return f"{lb}{mm:02d}:{ss:02d}{rb}"
        hh, rem = divmod(total, 3600)
        mm, ss = divmod(rem, 60)
        return f"{lb}{hh:02d}:{mm:02d}:{ss:02d}{rb}"

    @staticmethod
    def parseTimestamp(raw_ts: str) -> Optional[int]:
        """Parse MM:SS or HH:MM:SS (with or without brackets) into seconds."""
        cleaned = str(raw_ts or "").strip()
        if cleaned.startswith("[") and cleaned.endswith("]"):
            cleaned = cleaned[1:-1].strip()
        parts = cleaned.split(":")
        if len(parts) == 2 and all(p.isdigit() for p in parts):
            mm, ss = int(parts[0]), int(parts[1])
            return (mm * 60 + ss) if 0 <= ss < 60 else None
        if len(parts) == 3 and all(p.isdigit() for p in parts):
            hh, mm, ss = int(parts[0]), int(parts[1]), int(parts[2])
            return (
                (hh * 3600 + mm * 60 + ss)
                if (0 <= mm < 60 and 0 <= ss < 60)
                else None
            )
        return None

    @staticmethod
    def scrubText(raw_text: str) -> str:
        """Strip inline backticks, em-dashes, and control newlines from text."""
        text = str(raw_text or "").replace(chr(96), "'").replace("\u2014", ", ")
        return " ".join(text.split())

    def _resolveSessionDir(self, session_id: str) -> Path:
        clean_id = str(session_id or "").strip()
        if not clean_id or Path(clean_id).parts != (clean_id,):
            raise ValueError(f"Invalid live session identifier: {session_id!r}")
        resolved = workspace.BaseWorkspacePaths.resolve_contained_path(
            self.live_root, clean_id
        )
        if resolved is None:
            raise ValueError(f"Unsafe live session identifier: {session_id!r}")
        return resolved

    def _allocateSessionId(self, clean_slug: str, now_ts: float) -> str:
        stamp = datetime.fromtimestamp(now_ts, tz=timezone.utc).strftime(
            "%Y%m%d-%H%M"
        )
        base_id = f"{stamp}-{clean_slug}"
        if not (self.live_root / base_id).exists():
            return base_id
        idx = 2
        while (self.live_root / f"{base_id}-{idx:02d}").exists():
            idx += 1
        return f"{base_id}-{idx:02d}"

    @classmethod
    def _defaultHeader(cls, title: str, session_id: str) -> str:
        label = cls.scrubText(title) or session_id
        return f"# Live Transcript: {label}\n\n"

    @classmethod
    def _purgeStagingFiles(cls, directory: Path) -> int:
        removed = 0
        if not directory.is_dir():
            return 0
        for entry in list(directory.iterdir()):
            low = entry.name.lower()
            is_staging = (
                low.endswith(".tmp")
                or low.endswith(".partial")
                or ".partial." in low
            )
            if entry.is_file() and is_staging:
                entry.unlink(missing_ok=True)
                removed += 1
        return removed

    @classmethod
    def _scanTranscript(
        cls,
        markdown_text: str,
    ) -> Tuple[int, int, List[str], List[Dict[str, Any]]]:
        max_sec = 0
        turn_count = 0
        speakers: List[str] = []
        inline_marks: List[Dict[str, Any]] = []
        for raw_line in markdown_text.splitlines():
            match = cls.LEADING_TS_RE.match(raw_line.strip())
            if not match:
                continue
            hh = int(match.group(1)) if match.group(1) is not None else 0
            sec = hh * 3600 + int(match.group(2)) * 60 + int(match.group(3))
            max_sec = max(max_sec, sec)
            rest = match.group(4).strip()
            if rest.startswith(cls.BOOKMARK_TAG):
                lbl = rest[len(cls.BOOKMARK_TAG) :].strip() or "Bookmark"
                inline_marks.append(
                    {"sec": sec, "ts": cls.formatTimestamp(sec), "label": lbl}
                )
                continue
            turn_count += 1
            if ":" in rest:
                spk = rest.split(":", 1)[0].strip()
                if spk and spk not in speakers:
                    speakers.append(spk)
        return max_sec, turn_count, speakers, inline_marks

    def _resolveTurnOnset(
        self,
        raw_turn: Mapping[str, Any],
        chunk_offset_sec: float,
        last_sec: int,
    ) -> Tuple[int, float]:
        raw_ts = raw_turn.get("ts", raw_turn.get("timestamp"))
        parsed_ts = (
            self.parseTimestamp(str(raw_ts)) if raw_ts is not None else None
        )
        if parsed_ts is not None:
            onset = float(parsed_ts) + float(chunk_offset_sec)
        else:
            start_val = raw_turn.get("start", raw_turn.get("sec", 0.0))
            onset = float(start_val or 0.0) + float(chunk_offset_sec)
        monotonic = max(last_sec, int(round(max(0.0, onset))))
        end_raw = float(raw_turn.get("end", 0.0) or 0.0)
        end_cursor = max(float(monotonic), float(chunk_offset_sec) + end_raw)
        return monotonic, end_cursor

    def startSession(
        self,
        slug: str = "session",
        title: str = "",
        speakers: Optional[Sequence[str]] = None,
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Initialize a new live session directory or resume an active ID."""
        now_ts = float(self._clock_fn())
        clean_slug = self.sanitizeSlug(slug or title or "session")
        if session_id is not None:
            s_dir = self._resolveSessionDir(session_id)
            if (s_dir / self.STATE_FILENAME).is_file() or (
                s_dir / self.TRANSCRIPT_FILENAME
            ).is_file():
                return self.recoverSession(s_dir.name)
            sid = s_dir.name
        else:
            self.live_root.mkdir(parents=True, exist_ok=True)
            sid = self._allocateSessionId(clean_slug, now_ts)
            s_dir = self._resolveSessionDir(sid)

        (s_dir / self.CHUNKS_SUBDIR).mkdir(parents=True, exist_ok=True)
        clean_title = self.scrubText(title) or clean_slug
        clean_speakers: List[str] = []
        for raw_s in speakers or ():
            spk = self.scrubText(str(raw_s)).replace(":", "").strip()
            if spk and spk not in clean_speakers:
                clean_speakers.append(spk)

        tx_path = s_dir / self.TRANSCRIPT_FILENAME
        if not tx_path.is_file():
            workspace.AtomicFileWriter.write_text_atomic(
                tx_path, self._defaultHeader(clean_title, sid)
            )

        state: Dict[str, Any] = {
            "id": sid,
            "slug": clean_slug,
            "title": clean_title,
            "status": "active",
            "started": round(now_ts, 3),
            "updated": round(now_ts, 3),
            "offset": 0,
            "cursor": 0.0,
            "seq": 0,
            "turns": 0,
            "marks": [],
            "speakers": clean_speakers,
            "final": "",
        }
        workspace.AtomicFileWriter.write_json_atomic(
            s_dir / self.STATE_FILENAME, state
        )
        return state

    def readState(self, session_id: str) -> Dict[str, Any]:
        """Read current session_state.json for session_id or recover state."""
        s_dir = self._resolveSessionDir(session_id)
        if not s_dir.is_dir():
            raise FileNotFoundError(f"Live session not found: {session_id}")
        state_path = s_dir / self.STATE_FILENAME
        if state_path.is_file():
            try:
                loaded = json.loads(state_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and loaded.get("id") == s_dir.name:
                    return loaded
            except (OSError, ValueError):
                pass
        return self.recoverSession(session_id)

    def listSessions(
        self, status: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Return chronologically sorted live session state dictionaries."""
        if not self.live_root.is_dir():
            return []
        results: List[Dict[str, Any]] = []
        wanted = str(status).strip().lower() if status else None
        for entry in sorted(self.live_root.iterdir(), key=lambda p: p.name):
            if not entry.is_dir() or entry.name.startswith("."):
                continue
            st = self.readState(entry.name)
            if wanted and str(st.get("status") or "").lower() != wanted:
                continue
            results.append(st)
        return results

    def appendTurns(
        self,
        session_id: str,
        turns: Sequence[Mapping[str, Any]],
        chunk_offset_sec: float = 0.0,
        seq: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Atomically append monotonic diarized speaker turns to transcript."""
        s_dir = self._resolveSessionDir(session_id)
        state = self.readState(session_id)
        if state.get("status") == "finalized":
            raise ValueError(
                f"Cannot append turns to finalized session: {session_id}"
            )
        if seq is not None and int(seq) <= int(state.get("seq", 0)):
            return state

        tx_path = s_dir / self.TRANSCRIPT_FILENAME
        existing = (
            tx_path.read_text(encoding="utf-8")
            if tx_path.is_file()
            else self._defaultHeader(
                str(state.get("title") or session_id), session_id
            )
        )
        if existing and not existing.endswith("\n"):
            existing += "\n"

        last_sec = int(state.get("offset", 0))
        cursor = float(state.get("cursor", 0.0))
        speakers = list(state.get("speakers") or [])
        appended_lines: List[str] = []

        for raw_turn in turns:
            clean_txt = self.scrubText(str(raw_turn.get("text") or ""))
            if not clean_txt:
                continue
            turn_sec, end_cur = self._resolveTurnOnset(
                raw_turn, chunk_offset_sec, last_sec
            )
            last_sec = turn_sec
            cursor = max(cursor, end_cur)
            spk = (
                self.scrubText(str(raw_turn.get("speaker") or "Speaker 1"))
                .replace(":", "")
                .strip()
                or "Speaker 1"
            )
            if spk not in speakers:
                speakers.append(spk)
            appended_lines.append(
                f"{self.formatTimestamp(turn_sec)} {spk}: {clean_txt}"
            )

        if appended_lines:
            updated_md = existing + "\n".join(appended_lines) + "\n"
            workspace.AtomicFileWriter.write_text_atomic(tx_path, updated_md)

        state["offset"] = last_sec
        state["cursor"] = round(cursor, 3)
        state["turns"] = int(state.get("turns", 0)) + len(appended_lines)
        if seq is not None:
            state["seq"] = int(seq)
        state["speakers"] = speakers
        state["updated"] = round(float(self._clock_fn()), 3)
        workspace.AtomicFileWriter.write_json_atomic(
            s_dir / self.STATE_FILENAME, state
        )
        return state

    def addBookmark(
        self,
        session_id: str,
        label: str = "Bookmark",
        offset_sec: Optional[float] = None,
        inline: bool = True,
    ) -> Dict[str, Any]:
        """Record a 1-tap timestamped bookmark in state and transcript.md."""
        s_dir = self._resolveSessionDir(session_id)
        state = self.readState(session_id)
        if state.get("status") == "finalized":
            raise ValueError(
                f"Cannot bookmark finalized session: {session_id}"
            )

        now_ts = float(self._clock_fn())
        last_sec = int(state.get("offset", 0))
        if offset_sec is not None:
            raw_sec = float(offset_sec)
        else:
            elapsed = max(0.0, now_ts - float(state.get("started", now_ts)))
            raw_sec = max(float(state.get("cursor", 0.0)), elapsed)
        mark_sec = max(last_sec, int(round(max(0.0, raw_sec))))
        clean_label = self.scrubText(label) or "Bookmark"
        ts_str = self.formatTimestamp(mark_sec)

        marks = list(state.get("marks") or [])
        marks.append(
            {
                "sec": mark_sec,
                "ts": ts_str,
                "label": clean_label,
                "created": round(now_ts, 3),
            }
        )

        if inline:
            tx_path = s_dir / self.TRANSCRIPT_FILENAME
            existing = (
                tx_path.read_text(encoding="utf-8")
                if tx_path.is_file()
                else self._defaultHeader(
                    str(state.get("title") or session_id), session_id
                )
            )
            if existing and not existing.endswith("\n"):
                existing += "\n"
            workspace.AtomicFileWriter.write_text_atomic(
                tx_path,
                existing + f"{ts_str} {self.BOOKMARK_TAG} {clean_label}\n",
            )
            state["offset"] = mark_sec
            state["cursor"] = round(
                max(float(state.get("cursor", 0.0)), float(mark_sec)), 3
            )

        state["marks"] = marks
        state["updated"] = round(now_ts, 3)
        workspace.AtomicFileWriter.write_json_atomic(
            s_dir / self.STATE_FILENAME, state
        )
        return state

    def readTail(
        self, session_id: str, max_chars: int = 12000
    ) -> Dict[str, Any]:
        """Return session state and line-aligned trailing transcript.md text."""
        s_dir = self._resolveSessionDir(session_id)
        state = self.readState(session_id)
        tx_path = s_dir / self.TRANSCRIPT_FILENAME
        raw_md = (
            tx_path.read_text(encoding="utf-8") if tx_path.is_file() else ""
        )
        cap = max(256, int(max_chars))
        if len(raw_md) <= cap:
            tail_md = raw_md
            truncated = False
        else:
            sliced = raw_md[-cap:]
            nl_idx = sliced.find("\n")
            tail_md = sliced[nl_idx + 1 :] if nl_idx >= 0 else sliced
            truncated = True
        return {
            "id": state["id"],
            "state": state,
            "tail": tail_md,
            "truncated": truncated,
            "marks": list(state.get("marks") or []),
        }

    def _buildHealedState(
        self,
        s_dir: Path,
        loaded: Mapping[str, Any],
        md_text: str,
        chunk_count: int,
        now_ts: float,
    ) -> Dict[str, Any]:
        max_sec, turn_count, tx_speakers, inline_marks = self._scanTranscript(
            md_text
        )
        merged_speakers = list(loaded.get("speakers") or [])
        for spk in tx_speakers:
            if spk not in merged_speakers:
                merged_speakers.append(spk)
        healed_offset = max(int(loaded.get("offset", 0)), max_sec)
        slug_parts = s_dir.name.split("-", 2)
        default_slug = slug_parts[2] if len(slug_parts) >= 3 else s_dir.name
        return {
            "id": s_dir.name,
            "slug": str(loaded.get("slug") or default_slug),
            "title": str(loaded.get("title") or default_slug),
            "status": str(loaded.get("status") or "active"),
            "started": round(float(loaded.get("started") or now_ts), 3),
            "updated": round(now_ts, 3),
            "offset": healed_offset,
            "cursor": round(
                max(float(loaded.get("cursor", 0.0)), float(healed_offset)), 3
            ),
            "seq": max(int(loaded.get("seq", 0)), chunk_count),
            "turns": turn_count,
            "marks": list(loaded.get("marks") or inline_marks),
            "speakers": merged_speakers,
            "final": str(loaded.get("final") or ""),
        }

    def recoverSession(self, session_id: str) -> Dict[str, Any]:
        """Purge partial staging files and heal state from transcript.md."""
        s_dir = self._resolveSessionDir(session_id)
        if not s_dir.is_dir():
            raise FileNotFoundError(f"Live session not found: {session_id}")

        self._purgeStagingFiles(s_dir)
        chunks_dir = s_dir / self.CHUNKS_SUBDIR
        self._purgeStagingFiles(chunks_dir)

        now_ts = float(self._clock_fn())
        state_path = s_dir / self.STATE_FILENAME
        loaded: Dict[str, Any] = {}
        if state_path.is_file():
            try:
                raw_json = json.loads(state_path.read_text(encoding="utf-8"))
                if isinstance(raw_json, dict):
                    loaded = raw_json
            except (OSError, ValueError):
                loaded = {}

        tx_path = s_dir / self.TRANSCRIPT_FILENAME
        if not tx_path.is_file():
            hdr_title = str(loaded.get("title") or s_dir.name)
            workspace.AtomicFileWriter.write_text_atomic(
                tx_path, self._defaultHeader(hdr_title, s_dir.name)
            )
        md_text = tx_path.read_text(encoding="utf-8")
        chunk_files = (
            [
                p
                for p in chunks_dir.iterdir()
                if p.is_file() and not p.name.startswith(".")
            ]
            if chunks_dir.is_dir()
            else []
        )
        healed = self._buildHealedState(
            s_dir, loaded, md_text, len(chunk_files), now_ts
        )
        workspace.AtomicFileWriter.write_json_atomic(state_path, healed)
        return healed

    def finalizeSession(
        self,
        session_id: str,
        collection: str = "meetings",
        purge_raw_chunks: bool = False,
    ) -> Dict[str, Any]:
        """Promote a live session into a standard audiox collection folder."""
        s_dir = self._resolveSessionDir(session_id)
        state = self.recoverSession(session_id)

        clean_col = str(collection or "meetings").strip().strip("/")
        if not clean_col or Path(clean_col).parts != (clean_col,):
            raise ValueError(f"Invalid target collection name: {collection!r}")
        col_dir = workspace.BaseWorkspacePaths.resolve_contained_path(
            self.audiox_root, clean_col
        )
        if col_dir is None:
            raise ValueError(f"Unsafe target collection name: {collection!r}")

        dest_dir = col_dir / s_dir.name
        dest_dir.mkdir(parents=True, exist_ok=True)
        self._purgeStagingFiles(dest_dir)

        tx_text = (s_dir / self.TRANSCRIPT_FILENAME).read_text(encoding="utf-8")
        workspace.AtomicFileWriter.write_text_atomic(
            dest_dir / self.TRANSCRIPT_FILENAME, tx_text
        )

        now_ts = round(float(self._clock_fn()), 3)
        item_meta: Dict[str, Any] = {
            "id": s_dir.name,
            "slug": state["slug"],
            "title": state["title"],
            "source": "metaudio_live",
            "started": state["started"],
            "finalized": now_ts,
            "duration_sec": state["cursor"],
            "turns": state["turns"],
            "marks": state["marks"],
            "speakers": state["speakers"],
        }
        workspace.AtomicFileWriter.write_json_atomic(
            dest_dir / self.ITEM_META_FILENAME, item_meta
        )

        if purge_raw_chunks and (s_dir / self.CHUNKS_SUBDIR).is_dir():
            for chunk_file in list((s_dir / self.CHUNKS_SUBDIR).iterdir()):
                if chunk_file.is_file():
                    chunk_file.unlink(missing_ok=True)

        state["status"] = "finalized"
        state["final"] = f"{clean_col}/{s_dir.name}"
        state["updated"] = now_ts
        workspace.AtomicFileWriter.write_json_atomic(
            s_dir / self.STATE_FILENAME, state
        )
        return {
            "id": s_dir.name,
            "collection": clean_col,
            "item_dir": str(dest_dir),
            "state": state,
        }

    # Compatibility alias for sanitizeSlug until CLEAN-SHIMS.
    sanitize_slug = sanitizeSlug
    # Compatibility alias for formatTimestamp until CLEAN-SHIMS.
    format_timestamp = formatTimestamp
    # Compatibility alias for parseTimestamp until CLEAN-SHIMS.
    parse_timestamp = parseTimestamp
    # Compatibility alias for scrubText until CLEAN-SHIMS.
    scrub_text = scrubText
    # Compatibility alias for startSession until CLEAN-SHIMS.
    start_session = startSession
    # Compatibility alias for readState until CLEAN-SHIMS.
    read_state = readState
    # Compatibility alias for listSessions until CLEAN-SHIMS.
    list_sessions = listSessions
    # Compatibility alias for appendTurns until CLEAN-SHIMS.
    append_turns = appendTurns
    # Compatibility alias for addBookmark until CLEAN-SHIMS.
    add_bookmark = addBookmark
    # Compatibility alias for readTail until CLEAN-SHIMS.
    read_tail = readTail
    # Compatibility alias for recoverSession until CLEAN-SHIMS.
    recover_session = recoverSession
    # Compatibility alias for finalizeSession until CLEAN-SHIMS.
    finalize_session = finalizeSession
