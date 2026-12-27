"""Deterministic chunk timestamp shifter, HH:MM:SS formatter, and overlap deduper."""

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple


class ChunkTimestampNormalizer:
    """Shifts 0-based clip timestamps to master time and deduplicates overlaps."""

    CARRY_LINE_COUNT: int = 4
    RELATIVE_SLACK_SECS: int = 15
    MAX_DRIFT_RATIO: float = 1.40
    DRIFT_SLACK_SECS: int = 90
    OVERLAP_WINDOW_LINES: int = 8
    OVERLAP_TIME_SLACK_SECS: int = 45
    MIN_FINGERPRINT_CHARS: int = 12

    _TURN_LINE_RE = re.compile(
        r"^\s*(?:[-*+]\s+)?\[(\d{1,3}:\d{2}(?::\d{2})?)\]\s*"
        r"(?:\*\*([^*:\n]{1,64}):?\*\*|([^:\n]{1,64})):?\s*(.*)$"
    )
    _BARE_TS_LINE_RE = re.compile(
        r"^\s*(?:[-*+]\s+)?\[(\d{1,3}:\d{2}(?::\d{2})?)\]\s+(.+)$"
    )
    _LEADING_TS_RE = re.compile(r"^\[(\d{1,3}:\d{2}(?::\d{2})?)\]\s*(.*)$")
    _END_SENTINEL_RE = re.compile(
        r"\[(?:NO\s+FURTHER\s+SPEECH|END\s+OF\s+(?:CHUNK|AUDIO|CLIP)|"
        r"SILENCE(?:\s+TO\s+END)?)\]",
        re.IGNORECASE,
    )
    _OUTER_FENCE_RE = re.compile(
        r"^\s*(\x60{3,5}|~{3,5})[^\n]*\n(.*?)\n\1\s*$", re.DOTALL
    )

    @classmethod
    def parseSeconds(cls, raw_ts: str) -> Optional[int]:
        """Parse MM:SS, MMM:SS, or HH:MM:SS into non-negative integer seconds."""
        cleaned = str(raw_ts or "").strip().strip("[]")
        parts = cleaned.split(":")
        try:
            if len(parts) == 2:
                mm, ss = int(parts[0]), int(parts[1])
                return (mm * 60 + ss) if (mm >= 0 and 0 <= ss < 60) else None
            if len(parts) == 3:
                hh, mm, ss = int(parts[0]), int(parts[1]), int(parts[2])
                if hh >= 0 and 0 <= mm < 60 and 0 <= ss < 60:
                    return hh * 3600 + mm * 60 + ss
        except ValueError:
            return None
        return None

    @classmethod
    def formatTimestamp(cls, seconds: float) -> str:
        """Format seconds into canonical [MM:SS] (<3600s) or [HH:MM:SS] (>=3600s)."""
        total = max(0, int(round(float(seconds))))
        if total >= 3600:
            hh = total // 3600
            rem = total % 3600
            return f"[{hh:02d}:{rem // 60:02d}:{rem % 60:02d}]"
        return f"[{total // 60:02d}:{total % 60:02d}]"

    @classmethod
    def formatClipTimestamp(cls, seconds: float) -> str:
        """Format 0-based clip-local playback seconds as [MM:SS] or [HH:MM:SS]."""
        return cls.formatTimestamp(max(0.0, float(seconds)))

    @classmethod
    def canonicalizeSpeaker(
        cls, raw_speaker: str, roster: Sequence[str] = ()
    ) -> str:
        """Canonicalize speaker label against nomenclature rules and roster."""
        clean = " ".join(
            str(raw_speaker or "").replace("\x60", "").replace("*", "").split()
        ).strip(" :-\t")
        clean = re.sub(
            r"\bWade\s+Martin\s+Holst\b", "Wade Holst", clean, flags=re.IGNORECASE
        )
        clean = re.sub(
            r"\bPaige\s+Fletcher\b", "Paige Holst", clean, flags=re.IGNORECASE
        )
        if not clean or not roster:
            return clean
        low = clean.lower()
        for full_name in roster:
            if full_name.lower() == low:
                return full_name
        if " " not in clean:
            matches = [n for n in roster if n.split()[0].lower() == low]
            if len(matches) == 1:
                return matches[0]
        return clean

    @classmethod
    def cleanPayload(cls, raw_text: str) -> str:
        """Strip outer Markdown fences, telemetry lines, and inline backticks."""
        text = str(raw_text or "").replace("\r\n", "\n").strip()
        fenced = cls._OUTER_FENCE_RE.match(text)
        if fenced:
            text = fenced.group(2).strip()
        kept: List[str] = []
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith(("[KV-ACK:", "📊 Context Telemetry")):
                continue
            kept.append(line.replace("\x60", ""))
        return "\n".join(kept).strip()

    @classmethod
    def _extractRawSeconds(cls, cleaned_text: str) -> List[int]:
        """Extract ordered integer timestamps from all timestamped lines."""
        raw_secs: List[int] = []
        for line in cleaned_text.splitlines():
            m_any = cls._BARE_TS_LINE_RE.match(line)
            if m_any:
                parsed = cls.parseSeconds(m_any.group(1))
                if parsed is not None:
                    raw_secs.append(parsed)
        return raw_secs

    @classmethod
    def resolveBounds(
        cls, chunk_desc: Optional[Mapping[str, Any]]
    ) -> Tuple[int, Optional[int]]:
        """Resolve (start_sec, end_sec) preferring verified duration_sec."""
        desc = chunk_desc or {}
        start_sec = max(0, int(round(float(desc.get("start_sec") or 0))))
        raw_dur = desc.get("duration_sec")
        if raw_dur is not None:
            try:
                dur_val = float(raw_dur)
                if dur_val > 0.0:
                    return start_sec, start_sec + int(round(dur_val))
            except (TypeError, ValueError):
                pass
        raw_end = desc.get("end_sec")
        if raw_end is None:
            return start_sec, None
        return start_sec, int(round(float(raw_end)))

    @classmethod
    def _computeDriftScale(
        cls,
        raw_secs: Sequence[int],
        start_sec: int,
        end_sec: Optional[Any],
        shift_offset: int,
    ) -> float:
        """Compute proportional scale <= 1.0 when drifted clip exceeds duration."""
        if end_sec is None or not raw_secs:
            return 1.0
        duration_sec = int(end_sec) - int(start_sec)
        if duration_sec <= 0:
            return 1.0
        max_raw = max(raw_secs)
        if shift_offset > 0 or start_sec <= 0:
            local_max = max_raw
        elif min(raw_secs) >= start_sec - cls.RELATIVE_SLACK_SECS:
            local_max = max_raw - int(start_sec)
        else:
            local_max = max_raw
        max_allowed = int(round(duration_sec * cls.MAX_DRIFT_RATIO))
        if duration_sec < local_max <= max_allowed:
            return float(duration_sec) / float(local_max)
        return 1.0

    @classmethod
    def _mapTimestampSeconds(
        cls,
        ts_val: int,
        start_sec: int,
        end_sec: Optional[int],
        shift_offset: int,
        drift_scale: float,
    ) -> int:
        """Rescale clip-local drift onto [0, duration_sec] and add +start_sec."""
        if shift_offset > 0:
            local_sec = (
                int(round(ts_val * drift_scale)) if drift_scale < 1.0 else ts_val
            )
            adj = local_sec + shift_offset
        elif start_sec > 0 and ts_val < start_sec - cls.RELATIVE_SLACK_SECS:
            local_sec = (
                int(round(ts_val * drift_scale)) if drift_scale < 1.0 else ts_val
            )
            adj = local_sec + start_sec
        elif drift_scale < 1.0:
            local_sec = max(0, ts_val - start_sec)
            adj = start_sec + int(round(local_sec * drift_scale))
        else:
            adj = ts_val
        if drift_scale < 1.0:
            adj = max(start_sec, adj)
            if end_sec is not None:
                adj = min(adj, int(end_sec))
        return adj

    @classmethod
    def computeShiftOffset(
        cls,
        cleaned_text: str,
        start_sec: int,
        end_sec: Optional[Any] = None,
        min_floor_sec: int = 0,
    ) -> int:
        """Return +start_sec for 0-based clip timestamps or 0 when already master."""
        if start_sec <= 0:
            return 0
        raw_secs = cls._extractRawSeconds(cleaned_text)
        if not raw_secs:
            return 0
        anchor_sec = max(int(start_sec), int(min_floor_sec))
        max_dur: Optional[int] = None
        if end_sec is not None:
            dur = max(60, int(end_sec) - int(start_sec))
            max_dur = max(
                int(round(dur * cls.MAX_DRIFT_RATIO)), dur + cls.DRIFT_SLACK_SECS
            )
        is_rel = raw_secs[0] < max(0, anchor_sec - cls.RELATIVE_SLACK_SECS)
        if is_rel and (max_dur is None or max(raw_secs) <= max_dur):
            return int(start_sec)
        return 0

    @classmethod
    def _formatSingleLine(
        cls,
        stripped: str,
        start_sec: int,
        shift_offset: int,
        running_sec: int,
        speakers_seen: List[str],
        drift_scale: float = 1.0,
        end_sec: Optional[int] = None,
    ) -> Tuple[str, int, bool]:
        """Format one transcript line and return (line, next_sec, is_diarized)."""
        text = re.sub(
            r"\bWade\s+Martin\s+Holst\b", "Wade Holst", stripped, flags=re.IGNORECASE
        )
        text = re.sub(
            r"\bPaige\s+Fletcher\b", "Paige Holst", text, flags=re.IGNORECASE
        )
        m_turn = cls._TURN_LINE_RE.match(text)
        if m_turn and m_turn.group(4).strip():
            ts_val = cls.parseSeconds(m_turn.group(1))
            if ts_val is not None:
                adj = cls._mapTimestampSeconds(
                    ts_val, start_sec, end_sec, shift_offset, drift_scale
                )
                next_sec = max(running_sec, adj)
                if drift_scale < 1.0 and end_sec is not None:
                    next_sec = min(next_sec, int(end_sec))
                stamp = cls.formatTimestamp(next_sec)
                raw_spk = m_turn.group(2) or m_turn.group(3) or "Speaker"
                spk = cls.canonicalizeSpeaker(raw_spk, speakers_seen)
                if (
                    spk
                    and not spk.lower().startswith("speaker ")
                    and spk not in speakers_seen
                ):
                    speakers_seen.append(spk)
                return f"{stamp} {spk}: {m_turn.group(4).strip()}", next_sec, True
        m_bare = cls._BARE_TS_LINE_RE.match(text)
        if m_bare:
            ts_val = cls.parseSeconds(m_bare.group(1))
            if ts_val is not None:
                adj = cls._mapTimestampSeconds(
                    ts_val, start_sec, end_sec, shift_offset, drift_scale
                )
                next_sec = max(running_sec, adj)
                if drift_scale < 1.0 and end_sec is not None:
                    next_sec = min(next_sec, int(end_sec))
                stamp = cls.formatTimestamp(next_sec)
                return f"{stamp} {m_bare.group(2).strip()}", next_sec, True
        return text, running_sec, False

    @classmethod
    def normalizeMarkdown(
        cls,
        markdown_text: str,
        chunk_desc: Optional[Mapping[str, Any]] = None,
        roster: Optional[Sequence[str]] = None,
        min_floor_sec: int = 0,
    ) -> Dict[str, Any]:
        """Shift clip timestamps to master [MM:SS]/[HH:MM:SS] and normalize turns."""
        cleaned = cls.cleanPayload(markdown_text)
        has_end_marker = bool(cls._END_SENTINEL_RE.search(cleaned))
        start_sec, end_sec = cls.resolveBounds(chunk_desc)
        raw_secs = cls._extractRawSeconds(cleaned)
        shift_offset = cls.computeShiftOffset(
            cleaned, start_sec, end_sec=end_sec, min_floor_sec=min_floor_sec
        )
        drift_scale = cls._computeDriftScale(raw_secs, start_sec, end_sec, shift_offset)
        running_sec = max(start_sec, int(min_floor_sec))
        if drift_scale < 1.0 and end_sec is not None:
            running_sec = min(running_sec, int(end_sec))
        first_sec: Optional[int] = None
        last_sec: Optional[int] = None
        out_lines: List[str] = []
        diarized_lines: List[str] = []
        speakers_seen: List[str] = list(roster or ())

        for raw_line in cleaned.splitlines():
            stripped = raw_line.strip()
            if not stripped:
                if out_lines and out_lines[-1] != "":
                    out_lines.append("")
                continue
            fmt, running_sec, is_diar = cls._formatSingleLine(
                stripped,
                start_sec,
                shift_offset,
                running_sec,
                speakers_seen,
                drift_scale=drift_scale,
                end_sec=end_sec,
            )
            out_lines.append(fmt)
            if is_diar:
                first_sec = running_sec if first_sec is None else first_sec
                last_sec = running_sec
                diarized_lines.append(fmt)

        norm_md = ("\n".join(out_lines).strip() + "\n") if out_lines else ""
        last_mmss = cls.formatTimestamp(last_sec) if last_sec is not None else None
        return {
            "markdown": norm_md,
            "first_sec": first_sec,
            "last_sec": last_sec,
            "last_mmss": last_mmss,
            "has_end_marker": has_end_marker,
            "speakers": speakers_seen,
            "tail_lines": diarized_lines[-cls.CARRY_LINE_COUNT :],
            "turn_count": len(diarized_lines),
            "rescaled": drift_scale < 1.0,
            "drift_scale": round(drift_scale, 6),
        }

    @classmethod
    def dialogueFingerprint(cls, line: str) -> str:
        """Compute lowercase alphanumeric utterance fingerprint without timestamp."""
        without_ts = re.sub(
            r"^\[\d{1,3}:\d{2}(?::\d{2})?\]\s*", "", str(line or "").strip()
        )
        if ":" in without_ts:
            without_ts = without_ts.split(":", 1)[1]
        return re.sub(r"[^a-z0-9]+", "", without_ts.lower())

    @classmethod
    def relocalizeTailLines(
        cls,
        tail_lines: Sequence[str],
        start_sec: int,
        max_lines: int = 3,
        max_chars: int = 240,
    ) -> List[str]:
        """Convert master tail utterances back to whole clip-local [MM:SS] lines."""
        candidates: List[str] = []
        offset = max(0, int(start_sec))
        for raw in tail_lines:
            clean = " ".join(str(raw or "").strip().split())
            if not clean:
                continue
            m_ts = cls._LEADING_TS_RE.match(clean)
            if m_ts:
                sec = cls.parseSeconds(m_ts.group(1))
                if sec is not None:
                    rel_sec = max(0, sec - offset) if sec >= offset else sec
                    clean = f"{cls.formatClipTimestamp(rel_sec)} {m_ts.group(2)}"
            candidates.append(clean)
        selected: List[str] = []
        used = 0
        for line in reversed(candidates[-max(1, int(max_lines)) :]):
            cost = len(line) + (3 if selected else 0)
            if selected and (used + cost) > max_chars:
                break
            if not selected and len(line) > max_chars:
                words = line[: max(32, max_chars - 3)].rsplit(" ", 1)[0]
                line = f"{words}..."
            selected.append(line)
            used += len(line) + 3
        selected.reverse()
        return selected

    @classmethod
    def mergeContinuation(
        cls,
        base_text: str,
        cont_text: str,
        chunk_desc: Optional[Mapping[str, Any]] = None,
        roster: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """Normalize and merge a continuation transcript onto base_text cleanly."""
        base_info = cls.normalizeMarkdown(base_text, chunk_desc, roster=roster)
        floor_sec = int(
            base_info["last_sec"] or (chunk_desc or {}).get("start_sec") or 0
        )
        merged_roster = base_info["speakers"]
        cont_info = cls.normalizeMarkdown(
            cont_text, chunk_desc, roster=merged_roster, min_floor_sec=floor_sec
        )
        base_lines = [ln for ln in base_info["markdown"].splitlines() if ln.strip()]
        deduped = cls.dedupeSegments(
            ["\n".join(base_lines), cont_info["markdown"]],
            window_lines=cls.OVERLAP_WINDOW_LINES,
        )
        combined = "\n".join(seg for seg in deduped if seg.strip())
        return cls.normalizeMarkdown(combined, chunk_desc, roster=merged_roster)

    @classmethod
    def _matchesOverlapFingerprint(
        cls, fp: str, prev_fps: Sequence[str]
    ) -> bool:
        """Return True when fp matches or cleanly nests a trailing turn."""
        if len(fp) < cls.MIN_FINGERPRINT_CHARS:
            return False
        for p_fp in prev_fps:
            if fp == p_fp:
                return True
            if len(fp) >= 24 and len(p_fp) >= 24 and (fp in p_fp or p_fp in fp):
                return True
        return False

    @classmethod
    def _trimLeadingOverlap(
        cls, prev_lines: Sequence[str], cur_lines: Sequence[str], window: int
    ) -> List[str]:
        """Trim leading overlap lines from cur_lines matching prev_lines tail."""
        tail_slice = [ln for ln in prev_lines if ln.strip()][-window:]
        prev_fps = [
            fp
            for fp in (cls.dialogueFingerprint(ln) for ln in tail_slice)
            if len(fp) >= cls.MIN_FINGERPRINT_CHARS
        ]
        if not prev_fps or not cur_lines:
            return list(cur_lines)
        prev_last_sec: Optional[int] = None
        for ln in reversed(tail_slice):
            m_ts = cls._LEADING_TS_RE.match(ln.strip())
            if m_ts:
                prev_last_sec = cls.parseSeconds(m_ts.group(1))
                if prev_last_sec is not None:
                    break
        last_dup_idx = -1
        scan_cap = min(len(cur_lines), window)
        for idx in range(scan_cap):
            line = cur_lines[idx].strip()
            if not line:
                continue
            m_ts = cls._LEADING_TS_RE.match(line)
            line_sec = cls.parseSeconds(m_ts.group(1)) if m_ts else None
            if (
                prev_last_sec is not None
                and line_sec is not None
                and line_sec > prev_last_sec + cls.OVERLAP_TIME_SLACK_SECS
            ):
                break
            fp = cls.dialogueFingerprint(line)
            if cls._matchesOverlapFingerprint(fp, prev_fps):
                last_dup_idx = idx
        return list(cur_lines[last_dup_idx + 1 :]) if last_dup_idx >= 0 else list(cur_lines)

    @classmethod
    def dedupeSegments(
        cls, segments: Sequence[str], window_lines: int = OVERLAP_WINDOW_LINES
    ) -> List[str]:
        """Deduplicate overlapping boundary turns across adjacent chunk segments."""
        cleaned_out: List[str] = []
        prev_non_empty: List[str] = []
        win = max(2, int(window_lines))
        for raw_seg in segments:
            lines = [ln.rstrip() for ln in str(raw_seg or "").splitlines() if ln.strip()]
            if not lines:
                continue
            trimmed = (
                cls._trimLeadingOverlap(prev_non_empty, lines, win)
                if prev_non_empty
                else lines
            )
            if trimmed:
                cleaned_out.append("\n".join(trimmed))
                prev_non_empty.extend(trimmed)
        return cleaned_out
