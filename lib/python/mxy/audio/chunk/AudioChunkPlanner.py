"""Deterministic audio chunk planner and multi-zone FFmpeg filter builder."""

import math
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple


class AudioChunkPlanner:
    """Computes chunk plans, profile timelines, and FFmpeg filter graphs."""

    PROFILE_AUTO: str = "auto"
    PROFILE_DEFAULT_INTERVIEW: str = "default_interview"
    PROFILE_RESTAURANT_SUPPRESS: str = "restaurant_suppress"
    PROFILE_POCKET_ENHANCE: str = "pocket_enhance"

    VALID_PROFILES: Tuple[str, ...] = (
        PROFILE_DEFAULT_INTERVIEW,
        PROFILE_RESTAURANT_SUPPRESS,
        PROFILE_POCKET_ENHANCE,
    )
    PROFILE_CHOICES: Tuple[str, ...] = (PROFILE_AUTO,) + VALID_PROFILES

    DEFAULT_CHUNK_DURATION_MINS: float = 30.0
    RESTAURANT_CHUNK_DURATION_MINS: float = 20.0
    DEFAULT_OVERLAP_DURATION_SECS: float = 0.0
    MIN_CHUNK_DURATION_SECS: float = 60.0
    SECONDS_PER_MINUTE: int = 60
    MINUTES_PER_HOUR: int = 60
    FINAL_CHUNK_END_TOLERANCE_SECS: float = 2.0
    SPLIT_EDGE_EPSILON_SECS: float = 0.05

    FILTER_INTERNAL_SAMPLE_RATE_HZ: int = 24000
    HIGHPASS_CUTOFF_HZ: int = 85
    LOWPASS_CUTOFF_HZ: int = 7600
    FFT_DENOISE_FLOOR_DB: int = -25
    DYNAUDNORM_FRAME_MS: int = 150
    DYNAUDNORM_GAUSS_SIZE: int = 11
    DYNAUDNORM_PEAK: float = 0.95
    DYNAUDNORM_MAX_GAIN: float = 12.0
    DYNAUDNORM_COMPRESS: float = 10.0
    COMP_THRESHOLD_DB: int = -20
    COMP_RATIO: int = 3
    COMP_ATTACK_MS: int = 15
    COMP_RELEASE_MS: int = 250
    COMP_MAKEUP_DB: int = 4
    LOUDNORM_TARGET_LUFS: int = -16
    LOUDNORM_TRUE_PEAK_DB: float = -1.5
    LOUDNORM_LRA_LU: int = 9

    RESTAURANT_HIGHPASS_HZ: int = 130
    RESTAURANT_LOWPASS_HZ: int = 7200
    RESTAURANT_GATE_THRESHOLD: float = 0.0316
    RESTAURANT_GATE_RATIO: float = 2.5
    RESTAURANT_GATE_KNEE: float = 4.5
    RESTAURANT_GATE_RANGE: float = 0.1585
    RESTAURANT_GATE_ATTACK_MS: int = 15
    RESTAURANT_GATE_RELEASE_MS: int = 300
    RESTAURANT_LIMITER_CEILING: float = 0.891
    RESTAURANT_LIMITER_ATTACK_MS: int = 5
    RESTAURANT_LIMITER_RELEASE_MS: int = 50

    POCKET_HIGHPASS_HZ: int = 160
    POCKET_TREBLE_GAIN_DB: int = 5
    POCKET_TREBLE_FREQ_HZ: int = 2800

    AUDIO_CHANNELS_MONO: str = "1"
    AUDIO_SAMPLE_RATE_HZ: str = "16000"
    AUDIO_CODEC_AAC: str = "aac"
    AUDIO_BITRATE_KBPS: str = "32k"

    _SWITCH_SPEC_RE = re.compile(
        r"^\s*\[?(\d[\d:hms.]*?)\]?\s*(?::|->|=|\s+)\s*([A-Za-z_][A-Za-z0-9_]*)\s*$"
    )
    _HMS_RE = re.compile(
        r"^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+(?:\.\d+)?)s)?$", re.IGNORECASE
    )
    _CTX_PROFILE_RE = re.compile(
        r"^acoustic\s+profile\s*:\s*(.+)$", re.IGNORECASE
    )
    _CTX_SWITCH_RE = re.compile(
        r"^profile\s+switch(?:es)?\s*:\s*(.+)$", re.IGNORECASE
    )
    _TRAILING_NOTE_RE = re.compile(r"\s+\([^)]*\)\s*$")

    @classmethod
    def _validateConcreteProfile(cls, profile: str) -> str:
        """Validate and return a concrete lowercase acoustic profile slug."""
        cleaned = str(profile or "").strip().lower()
        if cleaned not in cls.VALID_PROFILES:
            allowed = ", ".join(cls.VALID_PROFILES)
            raise ValueError(
                f"Unknown acoustic profile {profile!r} (expected: {allowed})"
            )
        return cleaned

    @classmethod
    def _inputFormatStage(cls) -> str:
        """Return internal 24 kHz float-planar mono FFmpeg input filter stage."""
        return (
            f"aresample={cls.FILTER_INTERNAL_SAMPLE_RATE_HZ},"
            "aformat=sample_fmts=fltp:channel_layouts=mono"
        )

    @classmethod
    def _outputFormatStage(cls) -> str:
        """Return 16 kHz float-planar mono FFmpeg output filter stage."""
        return (
            f"aresample={cls.AUDIO_SAMPLE_RATE_HZ},"
            "aformat=sample_fmts=fltp:channel_layouts=mono"
        )

    @classmethod
    def _buildProfileCoreChain(cls, profile: str) -> str:
        """Build profile-specific core FFmpeg audio filter chain."""
        prof = cls._validateConcreteProfile(profile)
        if prof == cls.PROFILE_RESTAURANT_SUPPRESS:
            return (
                f"highpass=f={cls.RESTAURANT_HIGHPASS_HZ},"
                f"lowpass=f={cls.RESTAURANT_LOWPASS_HZ},"
                f"afftdn=nf={cls.FFT_DENOISE_FLOOR_DB},"
                "agate=mode=downward:"
                f"threshold={cls.RESTAURANT_GATE_THRESHOLD}:"
                f"ratio={cls.RESTAURANT_GATE_RATIO}:"
                f"knee={cls.RESTAURANT_GATE_KNEE}:"
                f"range={cls.RESTAURANT_GATE_RANGE}:"
                f"attack={cls.RESTAURANT_GATE_ATTACK_MS}:"
                f"release={cls.RESTAURANT_GATE_RELEASE_MS},"
                f"alimiter=limit={cls.RESTAURANT_LIMITER_CEILING}:"
                f"attack={cls.RESTAURANT_LIMITER_ATTACK_MS}:"
                f"release={cls.RESTAURANT_LIMITER_RELEASE_MS}:level=0"
            )
        if prof == cls.PROFILE_POCKET_ENHANCE:
            return (
                f"highpass=f={cls.POCKET_HIGHPASS_HZ},"
                f"lowpass=f={cls.LOWPASS_CUTOFF_HZ},"
                f"treble=g={cls.POCKET_TREBLE_GAIN_DB}:"
                f"f={cls.POCKET_TREBLE_FREQ_HZ},"
                f"afftdn=nf={cls.FFT_DENOISE_FLOOR_DB},"
                f"dynaudnorm=f={cls.DYNAUDNORM_FRAME_MS}:"
                f"g={cls.DYNAUDNORM_GAUSS_SIZE}:p={cls.DYNAUDNORM_PEAK}:"
                f"m={cls.DYNAUDNORM_MAX_GAIN}:s={cls.DYNAUDNORM_COMPRESS}"
            )
        return (
            f"highpass=f={cls.HIGHPASS_CUTOFF_HZ},"
            f"lowpass=f={cls.LOWPASS_CUTOFF_HZ},"
            f"afftdn=nf={cls.FFT_DENOISE_FLOOR_DB},"
            f"dynaudnorm=f={cls.DYNAUDNORM_FRAME_MS}:"
            f"g={cls.DYNAUDNORM_GAUSS_SIZE}:p={cls.DYNAUDNORM_PEAK}:"
            f"m={cls.DYNAUDNORM_MAX_GAIN}:s={cls.DYNAUDNORM_COMPRESS},"
            f"acompressor=threshold={cls.COMP_THRESHOLD_DB}dB:"
            f"ratio={cls.COMP_RATIO}:attack={cls.COMP_ATTACK_MS}:"
            f"release={cls.COMP_RELEASE_MS}:makeup={cls.COMP_MAKEUP_DB}dB,"
            f"loudnorm=I={cls.LOUDNORM_TARGET_LUFS}:"
            f"TP={cls.LOUDNORM_TRUE_PEAK_DB}:LRA={cls.LOUDNORM_LRA_LU}"
        )

    @classmethod
    def buildAfChain(cls, profile: str = PROFILE_DEFAULT_INTERVIEW) -> str:
        """Build complete single-zone FFmpeg -af chain for profile."""
        core_chain = cls._buildProfileCoreChain(profile)
        return f"{cls._inputFormatStage()},{core_chain},{cls._outputFormatStage()}"

    @classmethod
    def _parseTimestampSeconds(cls, raw_ts: str) -> float:
        """Parse HMS, MM:SS, or HH:MM:SS switch timestamps into seconds."""
        cleaned = str(raw_ts or "").strip().strip("[]")
        if not cleaned or cleaned.startswith("-"):
            raise ValueError(f"Invalid switch timestamp: {raw_ts!r}")
        lowered = cleaned.lower()
        if any(ch in lowered for ch in ("h", "m", "s")):
            hms_match = cls._HMS_RE.match(lowered)
            if not hms_match or not any(hms_match.groups()):
                raise ValueError(f"Invalid HMS timestamp: {raw_ts!r}")
            hh = int(hms_match.group(1) or 0)
            mm = int(hms_match.group(2) or 0)
            ss = float(hms_match.group(3) or 0.0)
            return float(hh * 3600 + mm * 60) + ss
        parts = cleaned.split(":")
        try:
            if len(parts) == 2:
                mm, ss = int(parts[0]), float(parts[1])
                if mm < 0 or ss < 0.0 or ss >= 60.0:
                    raise ValueError
                return float(mm * cls.SECONDS_PER_MINUTE) + ss
            if len(parts) == 3:
                hh, mm, ss = int(parts[0]), int(parts[1]), float(parts[2])
                if hh < 0 or mm < 0 or mm >= 60 or ss < 0.0 or ss >= 60.0:
                    raise ValueError
                return float(hh * 3600 + mm * 60) + ss
        except ValueError as exc:
            raise ValueError(f"Invalid switch timestamp: {raw_ts!r}") from exc
        raise ValueError(f"Invalid switch timestamp: {raw_ts!r}")

    @classmethod
    def _parseSwitchEntries(
        cls, raw_specs: Optional[Sequence[str]]
    ) -> List[Tuple[float, str]]:
        """Parse repeatable or comma-separated MM:SS:profile switch specs."""
        if not raw_specs:
            return []
        items: Sequence[str] = (
            [raw_specs] if isinstance(raw_specs, str) else list(raw_specs)
        )
        parsed: List[Tuple[float, str]] = []
        for entry in items:
            for token in str(entry or "").split(","):
                piece = token.strip()
                if not piece:
                    continue
                match = cls._SWITCH_SPEC_RE.match(piece)
                if not match:
                    raise ValueError(
                        f"Invalid profile switch {piece!r} "
                        "(expected MM:SS:profile)"
                    )
                sec = cls._parseTimestampSeconds(match.group(1))
                prof = cls._validateConcreteProfile(match.group(2))
                parsed.append((sec, prof))
        return parsed

    @classmethod
    def _parseContextProfileDirectives(
        cls, context_text: str
    ) -> Tuple[Optional[str], List[str]]:
        """Extract Acoustic Profile and Profile Switch lines from context.md."""
        ctx_profile: Optional[str] = None
        ctx_switches: List[str] = []
        for raw_line in str(context_text or "").splitlines():
            stripped = raw_line.strip().lstrip("-*+").strip()
            normalized = stripped.replace("**", "").replace("__", "").strip()
            prof_match = cls._CTX_PROFILE_RE.match(normalized)
            if prof_match:
                val = cls._TRAILING_NOTE_RE.sub("", prof_match.group(1)).strip()
                val = val.strip("\x60'\"")
                if "," in val or cls._SWITCH_SPEC_RE.match(val):
                    ctx_switches.append(val)
                elif val and val.lower() != cls.PROFILE_AUTO:
                    ctx_profile = cls._validateConcreteProfile(val)
                continue
            sw_match = cls._CTX_SWITCH_RE.match(normalized)
            if sw_match:
                val = cls._TRAILING_NOTE_RE.sub("", sw_match.group(1)).strip()
                val = val.strip("\x60'\"")
                if val:
                    ctx_switches.append(val)
        return ctx_profile, ctx_switches

    @classmethod
    def _collapseTimeline(
        cls, base_prof: str, eff_switches: Sequence[Tuple[float, str]]
    ) -> List[Tuple[float, str]]:
        """Collapse ordered switch points by deduplicating adjacent profiles."""
        by_sec: Dict[float, str] = {0.0: base_prof}
        for sec, prof in eff_switches:
            by_sec[round(max(0.0, sec), 3)] = prof
        collapsed: List[Tuple[float, str]] = []
        for sec in sorted(by_sec.keys()):
            prof = by_sec[sec]
            if not collapsed or collapsed[-1][1] != prof:
                collapsed.append((sec, prof))
        return collapsed

    @classmethod
    def resolveProfileTimeline(
        cls,
        profile: Optional[str] = PROFILE_AUTO,
        switch_profiles: Optional[Sequence[str]] = None,
        context_text: str = "",
        context_path: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Resolve base profile, context.md hints, and timeline switches."""
        req = str(profile or cls.PROFILE_AUTO).strip().lower()
        if req not in cls.PROFILE_CHOICES:
            allowed = ", ".join(cls.PROFILE_CHOICES)
            raise ValueError(
                f"Unknown profile {profile!r} (expected: {allowed})"
            )
        eff_ctx = context_text
        if not eff_ctx and context_path is not None:
            cand = Path(context_path)
            if cand.is_file():
                eff_ctx = cand.read_text(encoding="utf-8", errors="replace")

        ctx_prof, ctx_sw = (
            cls._parseContextProfileDirectives(eff_ctx)
            if eff_ctx
            else (None, [])
        )
        cli_switches = cls._parseSwitchEntries(switch_profiles)
        eff_switches = (
            cli_switches if cli_switches else cls._parseSwitchEntries(ctx_sw)
        )
        if req != cls.PROFILE_AUTO:
            base_prof = cls._validateConcreteProfile(req)
        elif ctx_prof is not None:
            base_prof = ctx_prof
        else:
            zero_sw = [p for sec, p in eff_switches if sec <= 0.0]
            base_prof = zero_sw[-1] if zero_sw else cls.PROFILE_DEFAULT_INTERVIEW

        collapsed = cls._collapseTimeline(base_prof, eff_switches)
        initial_prof = collapsed[0][1]
        default_mins = (
            cls.RESTAURANT_CHUNK_DURATION_MINS
            if initial_prof == cls.PROFILE_RESTAURANT_SUPPRESS
            else cls.DEFAULT_CHUNK_DURATION_MINS
        )
        ordered_unique = list(dict.fromkeys(prof for _, prof in collapsed))
        return {
            "requested_profile": req,
            "base_profile": initial_prof,
            "active_profiles": ordered_unique,
            "is_multi_zone": len(collapsed) > 1,
            "default_chunk_mins": default_mins,
            "timeline_tuples": collapsed,
            "timeline": [
                {
                    "start_sec": sec,
                    "start_mmss": cls.formatCumulativeMmss(sec),
                    "profile": prof,
                }
                for sec, prof in collapsed
            ],
        }

    @classmethod
    def _sliceChunkSegments(
        cls,
        start_s: float,
        end_s: float,
        timeline: Sequence[Tuple[float, str]],
    ) -> List[Tuple[float, float, str]]:
        """Partition [start_s, end_s] across timeline profile boundaries."""
        norm = (
            sorted(timeline, key=lambda item: item[0])
            if timeline
            else [(0.0, cls.PROFILE_DEFAULT_INTERVIEW)]
        )
        cur_prof = norm[0][1]
        for sw_sec, sw_prof in norm:
            if sw_sec <= start_s + cls.SPLIT_EDGE_EPSILON_SECS:
                cur_prof = cls._validateConcreteProfile(sw_prof)
            else:
                break
        if end_s <= start_s + cls.SPLIT_EDGE_EPSILON_SECS:
            return [(start_s, max(start_s, end_s), cur_prof)]

        segments: List[Tuple[float, float, str]] = []
        cursor = start_s
        for sw_sec, sw_prof in norm:
            if sw_sec <= cursor + cls.SPLIT_EDGE_EPSILON_SECS:
                continue
            if sw_sec >= end_s - cls.SPLIT_EDGE_EPSILON_SECS:
                break
            next_prof = cls._validateConcreteProfile(sw_prof)
            if next_prof != cur_prof:
                segments.append((cursor, sw_sec, cur_prof))
                cursor = sw_sec
                cur_prof = next_prof
        segments.append((cursor, end_s, cur_prof))
        return segments

    @classmethod
    def resolveChunkFilterSpec(
        cls,
        start_s: float,
        end_s: float,
        timeline: Optional[Sequence[Tuple[float, str]]] = None,
        relative_trim: bool = True,
    ) -> Dict[str, Any]:
        """Build single-zone -af or multi-zone -filter_complex for chunk."""
        segments = cls._sliceChunkSegments(start_s, end_s, timeline or [])
        distinct_profs = list(dict.fromkeys(prof for _, _, prof in segments))
        seg_dicts = [
            {"start_sec": s0, "end_sec": s1, "profile": p}
            for s0, s1, p in segments
        ]
        if len(segments) == 1:
            only_prof = segments[0][2]
            af_chain = cls.buildAfChain(only_prof)
            return {
                "mode": "af",
                "filter_arg": "-af",
                "filter_spec": af_chain,
                "ffmpeg_args": ["-af", af_chain],
                "primary_profile": only_prof,
                "profiles": [only_prof],
                "segments": seg_dicts,
            }

        offset = start_s if relative_trim else 0.0
        branches: List[str] = []
        labels: List[str] = []
        in_stage = cls._inputFormatStage()
        for idx, (seg_start, seg_end, prof) in enumerate(segments):
            rel_start = max(0.0, seg_start - offset)
            rel_end = max(rel_start, seg_end - offset)
            lbl = f"[seg{idx}]"
            labels.append(lbl)
            core_chain = cls._buildProfileCoreChain(prof)
            branches.append(
                f"[0:a]atrim=start={rel_start:.3f}:end={rel_end:.3f},"
                f"asetpts=PTS-STARTPTS,{in_stage},{core_chain}{lbl}"
            )
        concat_stage = (
            f"{''.join(labels)}concat=n={len(segments)}:v=0:a=1,"
            f"{cls._outputFormatStage()}"
        )
        fc_graph = ";".join(branches + [concat_stage])
        return {
            "mode": "filter_complex",
            "filter_arg": "-filter_complex",
            "filter_spec": fc_graph,
            "ffmpeg_args": ["-filter_complex", fc_graph],
            "primary_profile": segments[0][2],
            "profiles": distinct_profs,
            "segments": seg_dicts,
        }

    @classmethod
    def chunkSecondsFromMinutes(
        cls,
        chunk_mins: Optional[float] = None,
        profile: str = PROFILE_DEFAULT_INTERVIEW,
    ) -> float:
        """Convert chunk_mins (or profile default) to bounded seconds."""
        if chunk_mins is None:
            eff_mins = (
                cls.RESTAURANT_CHUNK_DURATION_MINS
                if profile == cls.PROFILE_RESTAURANT_SUPPRESS
                else cls.DEFAULT_CHUNK_DURATION_MINS
            )
        else:
            eff_mins = float(chunk_mins)
        return max(
            cls.MIN_CHUNK_DURATION_SECS, eff_mins * cls.SECONDS_PER_MINUTE
        )

    @classmethod
    def formatHhmmss(cls, seconds: float) -> str:
        """Format seconds as zero-padded 00h00m00s."""
        total_sec = max(0, int(round(seconds)))
        mm, ss = divmod(total_sec, cls.SECONDS_PER_MINUTE)
        hh, mm = divmod(mm, cls.MINUTES_PER_HOUR)
        return f"{hh:02d}h{mm:02d}m{ss:02d}s"

    @classmethod
    def formatCumulativeMmss(cls, seconds: float) -> str:
        """Format seconds as cumulative [MM:SS] from master start."""
        total_sec = max(0, int(round(seconds)))
        mm, ss = divmod(total_sec, cls.SECONDS_PER_MINUTE)
        return f"[{mm:02d}:{ss:02d}]"

    @staticmethod
    def formatPartChunkFilename(
        part_num: int, total_parts: int, start_hhmmss: str, end_hhmmss: str
    ) -> str:
        """Return canonical partXX_of_NN_00h00m00s_to_00h30m00s.m4a name."""
        return (
            f"part{part_num:02d}_of_{total_parts:02d}_"
            f"{start_hhmmss}_to_{end_hhmmss}.m4a"
        )

    @staticmethod
    def _formatPartChunkFilename(
        part_num: int, total_parts: int, start_hhmmss: str, end_hhmmss: str
    ) -> str:
        """Delegate internal part filename formatting to formatPartChunkFilename."""
        return AudioChunkPlanner.formatPartChunkFilename(
            part_num, total_parts, start_hhmmss, end_hhmmss
        )

    @classmethod
    def buildChunkMetadata(
        cls,
        part_num: int,
        total_parts: int,
        start_s: float,
        end_s: float,
        size_bytes: int = 0,
        timeline: Optional[Sequence[Tuple[float, str]]] = None,
    ) -> Dict[str, Any]:
        """Build chunk metadata dict for progress.json and wave manifests."""
        shhmmss = cls.formatHhmmss(start_s)
        ehhmmss = cls.formatHhmmss(end_s)
        fname = cls.formatPartChunkFilename(
            part_num, total_parts, shhmmss, ehhmmss
        )
        meta: Dict[str, Any] = {
            "filename": fname,
            "md_filename": Path(fname).with_suffix(".md").name,
            "part_index": part_num,
            "total_parts": total_parts,
            "start_sec": int(round(start_s)),
            "end_sec": int(round(end_s)),
            "start_hhmmss": shhmmss,
            "end_hhmmss": ehhmmss,
            "start_mmss": cls.formatCumulativeMmss(start_s),
            "end_mmss": cls.formatCumulativeMmss(end_s),
            "size_bytes": size_bytes,
        }
        if timeline is not None:
            spec = cls.resolveChunkFilterSpec(start_s, end_s, timeline)
            meta["acoustic_profile"] = spec["primary_profile"]
            meta["acoustic_profiles"] = spec["profiles"]
        return meta

    @classmethod
    def buildPlannedChunks(
        cls,
        total_sec: float,
        chunk_sec: float,
        overlap: float = 0.0,
        timeline: Optional[Sequence[Tuple[float, str]]] = None,
    ) -> List[Dict[str, Any]]:
        """Build planned chunk metadata list across total_sec."""
        safe_chunk_sec = max(1.0, float(chunk_sec))
        safe_overlap = max(0.0, float(overlap))
        num_chunks = max(
            1, math.ceil(max(0.0, float(total_sec)) / safe_chunk_sec)
        )
        planned: List[Dict[str, Any]] = []
        for idx in range(num_chunks):
            start_s = max(
                0.0,
                idx * safe_chunk_sec - (safe_overlap if idx > 0 else 0.0),
            )
            end_s = min(float(total_sec), (idx + 1) * safe_chunk_sec)
            planned.append(
                cls.buildChunkMetadata(
                    idx + 1,
                    num_chunks,
                    start_s,
                    end_s,
                    size_bytes=0,
                    timeline=timeline,
                )
            )
        return planned

    # Compatibility alias for buildAfChain until CLEAN-SHIMS.
    build_af_chain = buildAfChain
    # Compatibility alias for resolveProfileTimeline until CLEAN-SHIMS.
    resolve_profile_timeline = resolveProfileTimeline
    # Compatibility alias for resolveChunkFilterSpec until CLEAN-SHIMS.
    resolve_chunk_filter_spec = resolveChunkFilterSpec
    # Compatibility alias for chunkSecondsFromMinutes until CLEAN-SHIMS.
    chunk_seconds_from_minutes = chunkSecondsFromMinutes
    # Compatibility alias for formatHhmmss until CLEAN-SHIMS.
    format_hhmmss = formatHhmmss
    # Compatibility alias for formatCumulativeMmss until CLEAN-SHIMS.
    format_cumulative_mmss = formatCumulativeMmss
    # Compatibility alias for formatPartChunkFilename until CLEAN-SHIMS.
    format_part_chunk_filename = formatPartChunkFilename
    # Compatibility alias for buildChunkMetadata until CLEAN-SHIMS.
    build_chunk_metadata = buildChunkMetadata
    # Compatibility alias for buildPlannedChunks until CLEAN-SHIMS.
    build_planned_chunks = buildPlannedChunks
