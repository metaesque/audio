"""FFprobe chunk-boundary and acoustic speech-onset timestamp calibrator."""

import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # AtomicFileWriter  # noqa: E402

from .ChunkTimestampNormalizer import ChunkTimestampNormalizer  # noqa: E402


class TimestampCalibrator:
    """Anchors transcript timestamps to ffprobe durations and speech windows."""

    MAX_DRIFT_RATIO: float = 1.60
    DRIFT_SLACK_SECS: int = 120
    RELATIVE_SLACK_SECS: int = 15
    SPEECH_ONSET_TOL_SECS: float = 2.0
    DEFAULT_NOISE_DB: float = -35.0
    DEFAULT_MIN_SILENCE_SECS: float = 0.5
    MIN_SPEECH_WINDOW_SECS: float = 0.25

    _PART_FILE_RE = re.compile(
        r"^part(\d+)_of_(\d+)_(\d{2})h(\d{2})m(\d{2})s"
        r"_to_(\d{2})h(\d{2})m(\d{2})s\.(m4a|md)$",
        re.IGNORECASE,
    )
    _TS_PREFIX_RE = re.compile(
        r"^(\s*(?:[-*+]\s+)?)\[(\d{1,3}:\d{2}(?::\d{2})?)\](\s*.*)$"
    )
    _SILENCE_START_RE = re.compile(r"silence_start:\s*(-?\d+(?:\.\d+)?)")
    _SILENCE_END_RE = re.compile(r"silence_end:\s*(-?\d+(?:\.\d+)?)")
    _END_SENTINEL_RE = re.compile(
        r"\[(?:NO\s+FURTHER\s+SPEECH|END\s+OF\s+(?:CHUNK|AUDIO|CLIP)|"
        r"SILENCE(?:\s+TO\s+END)?)\]",
        re.IGNORECASE,
    )

    def __init__(
        self,
        run_cmd: Optional[Callable[..., subprocess.CompletedProcess]] = None,
        use_acoustic: bool = True,
    ) -> None:
        """Initialize calibrator with injectable subprocess runner."""
        self._run_cmd = run_cmd or subprocess.run
        self.use_acoustic: bool = bool(use_acoustic)

    @classmethod
    def _parsePartFilename(cls, filename: str) -> Optional[Dict[str, Any]]:
        """Parse canonical partXX_of_NN_HHhMMmSSs_to_HHhMMmSSs.{m4a,md}."""
        m = cls._PART_FILE_RE.match(str(filename or "").strip())
        if not m:
            return None
        s_sec = int(m.group(3)) * 3600 + int(m.group(4)) * 60 + int(m.group(5))
        e_sec = int(m.group(6)) * 3600 + int(m.group(7)) * 60 + int(m.group(8))
        stem = Path(filename).stem
        return {
            "part_index": int(m.group(1)),
            "total_parts": int(m.group(2)),
            "nominal_start_sec": float(s_sec),
            "nominal_end_sec": float(e_sec),
            "filename": f"{stem}.m4a",
            "md_filename": f"{stem}.md",
        }

    @staticmethod
    def _safeFloat(raw: Any, default: float = 0.0) -> float:
        """Convert raw scalar into finite float or return default."""
        try:
            val = float(raw)
            return val if val == val else default
        except (TypeError, ValueError):
            return default

    def probeMediaMeta(
        self, media_path: Path, fallback_sec: Optional[float] = None
    ) -> Dict[str, Any]:
        """Probe media duration and PTS start offset via ffprobe with fallback."""
        path = Path(media_path)
        if path.is_file():
            cmd = [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "a:0",
                "-show_entries",
                "format=duration,start_time:stream=duration,start_time",
                "-of",
                "json",
                str(path),
            ]
            try:
                res = self._run_cmd(
                    cmd, capture_output=True, text=True, check=True
                )
                data = json.loads(res.stdout or "{}")
                fmt = data.get("format") or {}
                streams = data.get("streams") or []
                st0 = streams[0] if streams and isinstance(streams[0], dict) else {}
                dur = self._safeFloat(fmt.get("duration"), 0.0)
                if dur <= 0.0:
                    dur = self._safeFloat(st0.get("duration"), 0.0)
                pts = self._safeFloat(
                    fmt.get("start_time"),
                    self._safeFloat(st0.get("start_time"), 0.0),
                )
                if dur > 0.0:
                    return {
                        "duration_sec": round(dur, 3),
                        "pts_start_sec": round(pts, 3),
                        "source": "ffprobe",
                    }
            except (
                OSError,
                RuntimeError,
                ValueError,
                KeyError,
                TypeError,
                subprocess.SubprocessError,
            ):
                pass
        fb = max(0.0, self._safeFloat(fallback_sec, 0.0))
        return {
            "duration_sec": round(fb, 3),
            "pts_start_sec": 0.0,
            "source": "filename_span",
        }

    def detectSpeechWindows(
        self,
        media_path: Path,
        duration_sec: Optional[float] = None,
        noise_db: float = DEFAULT_NOISE_DB,
        min_silence_sec: float = DEFAULT_MIN_SILENCE_SECS,
    ) -> List[Tuple[float, float]]:
        """Detect active speech intervals by inverting ffmpeg silencedetect."""
        path = Path(media_path)
        if not path.is_file():
            return []
        eff_dur = self._safeFloat(duration_sec, 0.0)
        if eff_dur <= 0.0:
            eff_dur = self.probeMediaMeta(path)["duration_sec"]
        if eff_dur <= 0.0:
            return []
        af = f"silencedetect=noise={float(noise_db):.1f}dB:d={float(min_silence_sec):.2f}"
        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(path),
            "-af",
            af,
            "-f",
            "null",
            "-",
        ]
        try:
            res = self._run_cmd(cmd, capture_output=True, text=True, check=False)
            stderr = str(res.stderr or "")
        except (OSError, RuntimeError, subprocess.SubprocessError):
            return []
        return self._invertSilenceStderr(stderr, eff_dur)

    @classmethod
    def _invertSilenceStderr(
        cls, stderr_text: str, duration_sec: float
    ) -> List[Tuple[float, float]]:
        """Invert silencedetect stderr markers into active speech windows."""
        silences: List[Tuple[float, float]] = []
        open_start: Optional[float] = None
        for line in str(stderr_text or "").splitlines():
            m_start = cls._SILENCE_START_RE.search(line)
            if m_start:
                open_start = max(0.0, min(duration_sec, float(m_start.group(1))))
                continue
            m_end = cls._SILENCE_END_RE.search(line)
            if m_end:
                end_v = max(0.0, min(duration_sec, float(m_end.group(1))))
                s_v = open_start if open_start is not None else 0.0
                if end_v > s_v:
                    silences.append((s_v, end_v))
                open_start = None
        if open_start is not None and duration_sec > open_start:
            silences.append((open_start, duration_sec))
        if not silences:
            return [(0.0, round(duration_sec, 3))]
        silences.sort()
        windows: List[Tuple[float, float]] = []
        cursor = 0.0
        for s_start, s_end in silences:
            if s_start - cursor >= cls.MIN_SPEECH_WINDOW_SECS:
                windows.append((round(cursor, 3), round(s_start, 3)))
            cursor = max(cursor, s_end)
        if duration_sec - cursor >= cls.MIN_SPEECH_WINDOW_SECS:
            windows.append((round(cursor, 3), round(duration_sec, 3)))
        return windows

    @staticmethod
    def _loadProgressCache(item_dir: Path) -> Dict[str, Dict[str, Any]]:
        """Load cached chunk metadata indexed by filename from progress.json."""
        prog_p = Path(item_dir) / "progress.json"
        if not prog_p.is_file():
            return {}
        try:
            data = json.loads(prog_p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        out: Dict[str, Dict[str, Any]] = {}
        for row in data.get("chunks") or ():
            if isinstance(row, dict) and row.get("filename"):
                out[str(row["filename"])] = row
        return out

    def buildChunkTimeline(
        self,
        item_dir: Path,
        descriptors: Optional[Sequence[Mapping[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Anchor chunk bounds to probed durations, overlaps, and original.m4a."""
        base_dir = Path(item_dir)
        master_p = base_dir / "original.m4a"
        master_meta = (
            self.probeMediaMeta(master_p)
            if master_p.is_file()
            else {"duration_sec": 0.0, "pts_start_sec": 0.0, "source": "none"}
        )
        master_dur = float(master_meta["duration_sec"])
        cache = self._loadProgressCache(base_dir)
        raw_parts = self._collectRawParts(base_dir, descriptors)

        anchored: List[Dict[str, Any]] = []
        prev_nom_end = 0.0
        prev_true_end = 0.0
        for idx, part in enumerate(raw_parts):
            nom_s = float(part["nominal_start_sec"])
            nom_e = float(part["nominal_end_sec"])
            nom_dur = max(0.0, nom_e - nom_s)
            m4a_name = str(part["filename"])
            cached_row = cache.get(m4a_name) or {}
            cached_dur = self._safeFloat(cached_row.get("duration_sec"), 0.0)
            fb_dur = cached_dur if cached_dur > 0.0 else nom_dur
            meta = self.probeMediaMeta(base_dir / m4a_name, fallback_sec=fb_dur)
            dur_src = (
                "progress_cache"
                if meta["source"] != "ffprobe" and cached_dur > 0.0
                else meta["source"]
            )
            dur_s = float(meta["duration_sec"])
            if idx == 0:
                true_s = 0.0
            else:
                nom_ov = max(0.0, prev_nom_end - nom_s)
                true_s = max(0.0, prev_true_end - nom_ov)
            true_e = true_s + dur_s
            if master_dur > 0.0 and true_e > master_dur:
                true_e = master_dur
                dur_s = max(0.0, true_e - true_s)
            anchored.append(
                {
                    "part_index": int(part["part_index"]),
                    "total_parts": int(part["total_parts"]),
                    "filename": m4a_name,
                    "md_filename": str(part["md_filename"]),
                    "nominal_start_sec": int(round(nom_s)),
                    "nominal_end_sec": int(round(nom_e)),
                    "start_sec": int(round(true_s)),
                    "end_sec": int(round(true_e)),
                    "duration_sec": round(dur_s, 3),
                    "pts_start_sec": float(meta["pts_start_sec"]),
                    "duration_source": dur_src,
                }
            )
            prev_nom_end = nom_e
            prev_true_end = true_e

        return {
            "master_duration_sec": round(master_dur, 3),
            "master_pts_start_sec": float(master_meta["pts_start_sec"]),
            "master_source": str(master_meta["source"]),
            "chunks": anchored,
        }

    @classmethod
    def _collectRawParts(
        cls,
        item_dir: Path,
        descriptors: Optional[Sequence[Mapping[str, Any]]],
    ) -> List[Dict[str, Any]]:
        """Collect unique sorted part descriptors from input or item_dir."""
        by_idx: Dict[int, Dict[str, Any]] = {}
        if descriptors:
            for row in descriptors:
                idx = int(row.get("part_index") or row.get("part") or 0)
                if idx < 1 or idx in by_idx:
                    continue
                fname = str(row.get("filename") or "")
                md_name = str(
                    row.get("md_filename")
                    or (Path(fname).with_suffix(".md").name if fname else "")
                )
                by_idx[idx] = {
                    "part_index": idx,
                    "total_parts": int(
                        row.get("total_parts") or row.get("total") or len(descriptors)
                    ),
                    "nominal_start_sec": float(
                        row.get("nominal_start_sec", row.get("start_sec") or 0.0)
                    ),
                    "nominal_end_sec": float(
                        row.get("nominal_end_sec", row.get("end_sec") or 0.0)
                    ),
                    "filename": fname,
                    "md_filename": md_name,
                }
        elif item_dir.is_dir():
            for child in sorted(item_dir.iterdir(), key=lambda p: p.name):
                if not child.is_file():
                    continue
                parsed = cls._parsePartFilename(child.name)
                if parsed is not None and parsed["part_index"] not in by_idx:
                    by_idx[parsed["part_index"]] = parsed
        return [by_idx[k] for k in sorted(by_idx.keys())]

    @classmethod
    def _resolveLocalSeries(
        cls,
        raw_secs: Sequence[int],
        start_s: int,
        end_s: int,
        nom_start_s: int,
    ) -> List[int]:
        """Convert raw turn timestamps into 0-based clip-local seconds."""
        dur_s = max(1, end_s - start_s)
        max_raw = max(raw_secs)
        min_raw = min(raw_secs)
        max_local = max(
            int(round(dur_s * cls.MAX_DRIFT_RATIO)), dur_s + cls.DRIFT_SLACK_SECS
        )
        if start_s > 0 and raw_secs[0] < max(0, start_s - cls.RELATIVE_SLACK_SECS):
            if max_raw <= max_local:
                return [max(0, s) for s in raw_secs]
        use_nom = (
            nom_start_s != start_s
            and min_raw >= max(0, nom_start_s - 5)
            and max_raw > end_s + 2
        )
        base_ref = nom_start_s if use_nom else start_s
        return [max(0, s - base_ref) for s in raw_secs]

    @classmethod
    def _calibrateWindow(
        cls,
        markdown_text: str,
        start_s: int,
        end_s: int,
        nom_start_s: int,
        speech_windows: Optional[Sequence[Tuple[float, float]]] = None,
    ) -> Dict[str, Any]:
        """Rewrite [MM:SS]/[HH:MM:SS] markers non-destructively within bounds."""
        lines = str(markdown_text or "").replace("\r\n", "\n").splitlines()
        parsed_rows: List[Tuple[int, str, int, str]] = []
        for idx, line in enumerate(lines):
            m = cls._TS_PREFIX_RE.match(line)
            if not m:
                continue
            sec = ChunkTimestampNormalizer.parseSeconds(m.group(2))
            if sec is not None:
                parsed_rows.append((idx, m.group(1), sec, m.group(3)))
        if not parsed_rows:
            return {
                "markdown": str(markdown_text or ""),
                "changed": False,
                "rescaled": False,
                "drift_scale": 1.0,
                "first_sec_before": None,
                "last_sec_before": None,
                "first_sec_after": None,
                "last_sec_after": None,
                "max_drift_sec": 0,
                "turn_count": 0,
            }

        raw_secs = [r[2] for r in parsed_rows]
        dur_s = max(1, int(end_s) - int(start_s))
        local_secs = cls._resolveLocalSeries(raw_secs, start_s, end_s, nom_start_s)
        local_min = min(local_secs)
        local_max = max(local_secs)
        target_start = local_min
        target_end = local_max
        if speech_windows:
            first_sp = max(0.0, min(float(dur_s), float(speech_windows[0][0])))
            last_sp = max(0.0, min(float(dur_s), float(speech_windows[-1][1])))
            if first_sp > cls.SPEECH_ONSET_TOL_SECS and (
                local_min + cls.SPEECH_ONSET_TOL_SECS < first_sp
            ):
                target_start = int(round(first_sp))
            if last_sp > 0.0 and local_max > last_sp + cls.SPEECH_ONSET_TOL_SECS:
                target_end = int(round(last_sp))
        if target_end > dur_s:
            target_end = dur_s
        if target_start >= target_end:
            target_start = max(0, min(local_min, dur_s))

        in_span = local_max - local_min
        out_span = target_end - target_start
        max_rescale = max(
            int(round(dur_s * cls.MAX_DRIFT_RATIO)), dur_s + cls.DRIFT_SLACK_SECS
        )
        scale = 1.0
        can_scale = (
            in_span > 0
            and out_span > 0
            and local_max <= max_rescale
            and (target_end != local_max or target_start != local_min)
        )
        if can_scale:
            scale = float(out_span) / float(in_span)

        running = start_s
        after_secs: List[int] = []
        max_drift = 0
        for (line_idx, lead, raw_s, tail), loc_s in zip(parsed_rows, local_secs):
            if can_scale:
                mapped_loc = target_start + int(round((loc_s - local_min) * scale))
            else:
                mapped_loc = loc_s
            clamped = max(start_s, min(end_s, start_s + mapped_loc))
            adj = max(running, clamped)
            adj = min(adj, end_s)
            running = adj
            after_secs.append(adj)
            max_drift = max(max_drift, abs(adj - raw_s))
            stamp = ChunkTimestampNormalizer.formatTimestamp(adj)
            lines[line_idx] = f"{lead}{stamp}{tail}"

        had_trail = str(markdown_text or "").endswith("\n")
        out_md = "\n".join(lines) + ("\n" if had_trail or lines else "")
        return {
            "markdown": out_md,
            "changed": out_md != str(markdown_text or "").replace("\r\n", "\n"),
            "rescaled": bool(can_scale and abs(scale - 1.0) > 1e-6),
            "drift_scale": round(scale, 6),
            "first_sec_before": raw_secs[0],
            "last_sec_before": raw_secs[-1],
            "first_sec_after": after_secs[0],
            "last_sec_after": after_secs[-1],
            "max_drift_sec": max_drift,
            "turn_count": len(after_secs),
        }

    def calibratePartMarkdown(
        self,
        markdown_text: str,
        chunk_bounds: Mapping[str, Any],
        speech_windows: Optional[Sequence[Tuple[float, float]]] = None,
    ) -> Dict[str, Any]:
        """Calibrate one chunk part markdown against true chunk boundaries."""
        start_s = max(0, int(round(float(chunk_bounds.get("start_sec") or 0))))
        raw_dur = chunk_bounds.get("duration_sec")
        if raw_dur is not None and self._safeFloat(raw_dur, 0.0) > 0.0:
            end_s = start_s + int(round(float(raw_dur)))
        else:
            end_s = int(round(float(chunk_bounds.get("end_sec") or start_s)))
        if end_s <= start_s:
            end_s = start_s + 1
        nom_s = int(
            round(float(chunk_bounds.get("nominal_start_sec", start_s)))
        )
        return self._calibrateWindow(
            markdown_text, start_s, end_s, nom_s, speech_windows=speech_windows
        )

    def calibrateTranscriptMarkdown(
        self,
        markdown_text: str,
        master_duration_sec: float,
        speech_windows: Optional[Sequence[Tuple[float, float]]] = None,
    ) -> Dict[str, Any]:
        """Calibrate standalone transcript.md against original.m4a duration."""
        end_s = max(1, int(round(float(master_duration_sec))))
        return self._calibrateWindow(
            markdown_text, 0, end_s, 0, speech_windows=speech_windows
        )

    def alignItemDir(
        self,
        projects_root: Path,
        item_dir: Path,
        dry_run: bool = False,
        use_acoustic: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Calibrate part files or standalone transcript.md inside item_dir."""
        root = Path(projects_root).expanduser().resolve()
        target_dir = Path(item_dir).expanduser().resolve()
        eff_acoustic = self.use_acoustic if use_acoustic is None else bool(use_acoustic)
        timeline = self.buildChunkTimeline(target_dir)
        master_dur = float(timeline["master_duration_sec"])
        chunks = list(timeline["chunks"])
        part_files = [
            c for c in chunks if (target_dir / str(c["md_filename"])).is_file()
        ]
        if part_files:
            return self._alignParts(
                root, target_dir, part_files, master_dur, dry_run, eff_acoustic
            )
        return self._alignStandaloneTranscript(
            root, target_dir, master_dur, dry_run, eff_acoustic
        )

    def _alignParts(
        self,
        root: Path,
        item_dir: Path,
        part_chunks: Sequence[Mapping[str, Any]],
        master_dur: float,
        dry_run: bool,
        use_acoustic: bool,
    ) -> Dict[str, Any]:
        """Calibrate all part*.md files and re-stitch transcript.md."""
        updated_parts: List[str] = []
        rescaled_parts: List[str] = []
        segments: List[str] = []
        last_before: Optional[int] = None
        last_after: Optional[int] = None
        max_drift = 0
        total_parts = max(int(c["total_parts"]) for c in part_chunks)

        for bounds in part_chunks:
            md_p = item_dir / str(bounds["md_filename"])
            raw_txt = md_p.read_text(encoding="utf-8", errors="replace")
            if not raw_txt.strip():
                continue
            windows: List[Tuple[float, float]] = []
            m4a_p = item_dir / str(bounds["filename"])
            if use_acoustic and m4a_p.is_file():
                windows = self.detectSpeechWindows(
                    m4a_p, duration_sec=float(bounds["duration_sec"])
                )
            cal = self.calibratePartMarkdown(
                raw_txt, bounds, speech_windows=windows or None
            )
            if cal["last_sec_before"] is not None:
                last_before = cal["last_sec_before"]
            if cal["last_sec_after"] is not None:
                last_after = cal["last_sec_after"]
            max_drift = max(max_drift, int(cal["max_drift_sec"]))
            rel = md_p.resolve().relative_to(root).as_posix()
            if cal["changed"]:
                updated_parts.append(rel)
                if cal["rescaled"]:
                    rescaled_parts.append(rel)
                if not dry_run:
                    workspace.AtomicFileWriter.write_text_atomic(
                        md_p, cal["markdown"]
                    )
            kept = [
                ln
                for ln in cal["markdown"].splitlines()
                if not self._END_SENTINEL_RE.search(ln)
            ]
            seg = "\n".join(kept).strip()
            if seg:
                segments.append(seg)

        tr_updated = False
        tr_rel: Optional[str] = None
        if len(segments) >= total_parts and total_parts > 0:
            tr_p = item_dir / "transcript.md"
            prev_tr = (
                tr_p.read_text(encoding="utf-8", errors="replace")
                if tr_p.is_file()
                else None
            )
            deduped = ChunkTimestampNormalizer.dedupeSegments(segments)
            stitched = ("\n\n".join(deduped).strip() or "[NO SPEECH DETECTED]") + "\n"
            if stitched != prev_tr:
                tr_updated = True
                tr_rel = tr_p.resolve().relative_to(root).as_posix()
                if not dry_run:
                    workspace.AtomicFileWriter.write_text_atomic(tr_p, stitched)

        return {
            "item": item_dir.name,
            "item_rel": item_dir.resolve().relative_to(root).as_posix(),
            "mode": "parts",
            "master_duration_sec": master_dur,
            "parts_checked": len(part_chunks),
            "parts_updated": updated_parts,
            "parts_rescaled": rescaled_parts,
            "transcript_updated": tr_updated,
            "transcript_rel": tr_rel,
            "last_ts_before": last_before,
            "last_ts_after": last_after,
            "max_drift_sec": max_drift,
        }

    def _alignStandaloneTranscript(
        self,
        root: Path,
        item_dir: Path,
        master_dur: float,
        dry_run: bool,
        use_acoustic: bool,
    ) -> Dict[str, Any]:
        """Calibrate standalone transcript.md against original.m4a duration."""
        tr_p = item_dir / "transcript.md"
        master_p = item_dir / "original.m4a"
        base = {
            "item": item_dir.name,
            "item_rel": item_dir.resolve().relative_to(root).as_posix(),
            "mode": "standalone",
            "master_duration_sec": master_dur,
            "parts_checked": 0,
            "parts_updated": [],
            "parts_rescaled": [],
            "transcript_updated": False,
            "transcript_rel": None,
            "last_ts_before": None,
            "last_ts_after": None,
            "max_drift_sec": 0,
        }
        if not tr_p.is_file() or master_dur <= 0.0:
            return base
        raw_txt = tr_p.read_text(encoding="utf-8", errors="replace")
        windows: List[Tuple[float, float]] = []
        if use_acoustic and master_p.is_file():
            windows = self.detectSpeechWindows(master_p, duration_sec=master_dur)
        cal = self.calibrateTranscriptMarkdown(
            raw_txt, master_dur, speech_windows=windows or None
        )
        tr_rel = tr_p.resolve().relative_to(root).as_posix()
        if cal["changed"] and not dry_run:
            workspace.AtomicFileWriter.write_text_atomic(tr_p, cal["markdown"])
        return {
            **base,
            "transcript_updated": bool(cal["changed"]),
            "transcript_rel": tr_rel if cal["changed"] else None,
            "last_ts_before": cal["last_sec_before"],
            "last_ts_after": cal["last_sec_after"],
            "max_drift_sec": int(cal["max_drift_sec"]),
        }

    @classmethod
    def discoverAudioSources(cls, item_dir: Path) -> Dict[str, Any]:
        """Discover original.m4a or canonical chunk .m4a files with cached spans."""
        base_dir = Path(item_dir)
        master = base_dir / "original.m4a"
        if master.is_file():
            return {
                "mode": "master",
                "default": "original.m4a",
                "files": ["original.m4a"],
                "chunks": [],
            }
        cache = cls._loadProgressCache(base_dir)
        chunks: List[Dict[str, Any]] = []
        if base_dir.is_dir():
            for child in sorted(base_dir.iterdir(), key=lambda p: p.name):
                if not child.is_file() or child.suffix.lower() != ".m4a":
                    continue
                parsed = cls._parsePartFilename(child.name)
                if parsed is None:
                    continue
                row: Dict[str, Any] = {
                    "part": parsed["part_index"],
                    "total": parsed["total_parts"],
                    "filename": child.name,
                    "start_sec": int(parsed["nominal_start_sec"]),
                    "end_sec": int(parsed["nominal_end_sec"]),
                }
                cached = cache.get(child.name) or {}
                dur = cls._safeFloat(cached.get("duration_sec"), 0.0)
                if dur > 0.0:
                    row["duration_sec"] = round(dur, 3)
                chunks.append(row)
        chunks.sort(key=lambda c: (c["start_sec"], c["part"], c["filename"]))
        if chunks:
            return {
                "mode": "chunks",
                "default": chunks[0]["filename"],
                "files": [c["filename"] for c in chunks],
                "chunks": chunks,
            }
        return {"mode": "none", "default": "", "files": [], "chunks": []}
