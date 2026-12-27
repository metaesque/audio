"""FFmpeg broadcast voice leveler, exact-second slicer, and progress tracker."""

import csv
import json
from pathlib import Path
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple
import uuid

_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # AtomicFileWriter  # noqa: E402

from .AudioChunkPlanner import AudioChunkPlanner  # noqa: E402


class FfmpegChunkEngine:
    """Executes ffprobe/ffmpeg chunking pipelines and tracks job progress."""

    MICROSECONDS_PER_SECOND: float = 1_000_000.0
    FFMPEG_STATS_PERIOD_SECS: str = "0.25"
    PROGRESS_MIN_EMIT_INTERVAL_SECS: float = 0.35
    POLL_IDLE_SLEEP_SECS: float = 0.02
    STDERR_READ_CHUNK_CHARS: int = 4096
    STDERR_TAIL_MAX_CHARS: int = 2500

    QUEUED_INITIAL_PCT: float = 0.2
    PHASE_INITIAL_PCT: float = 0.5
    SINGLE_PASS_ENCODE_SPAN_PCT: float = 97.5
    TWO_PASS_ENHANCE_SPAN_PCT: float = 84.5
    COMPLETE_PROGRESS_PCT: float = 100.0
    NEAR_COMPLETE_RATIO: float = 0.999

    PROGRESS_FILENAME: str = "progress.json"
    SEGMENTS_CSV_FILENAME: str = "segments.csv"
    NORMALIZED_MASTER_FILENAME: str = "normalized_master.m4a"
    RAW_SEGMENT_GLOB: str = "_raw_seg_*.m4a"
    RAW_SEGMENT_PATTERN: str = "_raw_seg_%03d.m4a"
    PART_CHUNK_GLOB: str = "part*_of_*.m4a"

    def __init__(
        self,
        planner: Optional[AudioChunkPlanner] = None,
        run_cmd: Optional[Callable[..., subprocess.CompletedProcess]] = None,
        popen_cmd: Optional[Callable[..., Any]] = None,
        emit_stdout: bool = True,
    ) -> None:
        """Initialize engine with optional injectable subprocess runners."""
        self.planner: AudioChunkPlanner = planner or AudioChunkPlanner()
        self._run_cmd = run_cmd or subprocess.run
        self._popen_cmd = popen_cmd or subprocess.Popen
        self.emit_stdout: bool = emit_stdout
        self._jobs_lock = threading.Lock()
        self._active_jobs: Dict[str, Dict[str, Any]] = {}
        self._in_flight_dirs: Set[str] = set()
        self._dir_locks: Dict[str, threading.Lock] = {}
        self._job_events: Dict[str, threading.Event] = {}

    def _getDirLock(self, dir_key: str) -> threading.Lock:
        """Return or create a per-directory execution lock."""
        with self._jobs_lock:
            lock = self._dir_locks.get(dir_key)
            if lock is None:
                lock = threading.Lock()
                self._dir_locks[dir_key] = lock
            return lock

    @staticmethod
    def _profileMeta(prof_plan: Dict[str, Any]) -> Dict[str, Any]:
        """Extract serializable profile metadata fields from prof_plan."""
        return {
            "requested_profile": prof_plan["requested_profile"],
            "acoustic_profile": prof_plan["base_profile"],
            "active_profiles": list(prof_plan["active_profiles"]),
            "is_multi_zone": bool(prof_plan["is_multi_zone"]),
            "profile_timeline": list(prof_plan["timeline"]),
        }

    def _ffmpegCmd(
        self,
        input_path: Path,
        filter_args: List[str],
        tail_args: List[str],
        pre_input: Optional[List[str]] = None,
    ) -> List[str]:
        """Compose an ffmpeg command list with standard mono 16 kHz AAC flags."""
        hdr = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-reinit_filter", "0", "-stats_period",
            self.FFMPEG_STATS_PERIOD_SECS, "-progress", "pipe:1", "-nostats",
        ]
        codec = [
            "-ac", self.planner.AUDIO_CHANNELS_MONO,
            "-ar", self.planner.AUDIO_SAMPLE_RATE_HZ,
            "-c:a", self.planner.AUDIO_CODEC_AAC,
            "-b:a", self.planner.AUDIO_BITRATE_KBPS,
        ]
        return (
            hdr
            + (pre_input or [])
            + ["-i", str(input_path), "-vn"]
            + filter_args
            + codec
            + tail_args
        )

    def _startStderrDrainer(
        self, proc: Any, tail_buf: List[str]
    ) -> Optional[threading.Thread]:
        """Spawn a daemon thread draining proc.stderr into a bounded tail."""
        stream = getattr(proc, "stderr", None)
        if stream is None or not hasattr(stream, "read"):
            return None
        cap = self.STDERR_TAIL_MAX_CHARS * 2

        def _drain() -> None:
            acc = ""
            try:
                while True:
                    piece = stream.read(self.STDERR_READ_CHUNK_CHARS)
                    if not piece:
                        break
                    acc = (acc + piece)[-cap:]
            except Exception:
                pass
            if acc:
                tail_buf.append(acc)

        thread = threading.Thread(target=_drain, daemon=True)
        thread.start()
        return thread

    def _cleanOutputs(
        self, out_dir: Path, logical_in: Path, resolved_in: Path
    ) -> None:
        """Purge prior part*_of_*.m4a and _raw_seg_*.m4a chunks in out_dir."""
        for old_f in out_dir.glob(self.PART_CHUNK_GLOB):
            if old_f.absolute() != logical_in and old_f.resolve() != resolved_in:
                old_f.unlink(missing_ok=True)
        for raw_f in out_dir.glob(self.RAW_SEGMENT_GLOB):
            raw_f.unlink(missing_ok=True)

    def getJobStatus(
        self, job_key: str, resolved_dir: Optional[Path] = None
    ) -> Optional[Dict[str, Any]]:
        """Return latest in-memory progress dict for resolved_dir or job_key."""
        with self._jobs_lock:
            if resolved_dir is not None:
                by_dir = self._active_jobs.get(str(resolved_dir.resolve()))
                if by_dir is not None:
                    return dict(by_dir)
            job = self._active_jobs.get(job_key)
            return dict(job) if job is not None else None

    def waitForJob(
        self,
        job_key: str,
        timeout: float = 5.0,
        resolved_dir: Optional[Path] = None,
    ) -> Optional[Dict[str, Any]]:
        """Wait for an in-flight async prepare job event and return status."""
        with self._jobs_lock:
            dir_ev = (
                self._job_events.get(str(resolved_dir.resolve()))
                if resolved_dir is not None
                else None
            )
            ev = dir_ev or self._job_events.get(job_key)
        if ev is not None:
            ev.wait(timeout=max(0.0, float(timeout)))
        return self.getJobStatus(job_key, resolved_dir=resolved_dir)

    def getDurationSeconds(self, input_path: Path) -> float:
        """Probe audio file duration in seconds via ffprobe."""
        cmd = [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "json", str(input_path),
        ]
        res = self._run_cmd(cmd, capture_output=True, text=True, check=True)
        return float(json.loads(res.stdout)["format"]["duration"])

    def probeChunkDuration(
        self, chunk_path: Path, fallback_sec: Optional[float] = None
    ) -> Tuple[float, str]:
        """Probe chunk .m4a duration via ffprobe with filename-span fallback."""
        if Path(chunk_path).is_file():
            try:
                probed = float(self.getDurationSeconds(Path(chunk_path)))
                if probed > 0.0:
                    return round(probed, 3), "ffprobe"
            except (
                OSError,
                RuntimeError,
                ValueError,
                KeyError,
                TypeError,
                subprocess.SubprocessError,
            ):
                pass
        fb = float(fallback_sec) if fallback_sec is not None else 0.0
        return (round(fb, 3), "filename_span") if fb > 0.0 else (0.0, "filename_span")

    def ensureChunkDurations(
        self,
        item_dir: Path,
        chunks: Sequence[Dict[str, Any]],
        persist: bool = True,
    ) -> List[Dict[str, Any]]:
        """Populate missing duration_sec on chunks and optionally update cache."""
        out: List[Dict[str, Any]] = []
        changed = False
        for raw_c in chunks:
            row = dict(raw_c)
            cur_dur = row.get("duration_sec")
            if cur_dur is None or float(cur_dur or 0.0) <= 0.0:
                s_sec = float(row.get("start_sec") or 0.0)
                e_sec = float(row.get("end_sec") or s_sec)
                fb = max(0.0, e_sec - s_sec)
                fname = str(row.get("filename") or "")
                dur, src = self.probeChunkDuration(item_dir / fname, fallback_sec=fb)
                if dur > 0.0:
                    row["duration_sec"] = dur
                    row["duration_source"] = src
                    changed = True
            out.append(row)
        if persist and changed:
            prog_p = Path(item_dir) / self.PROGRESS_FILENAME
            if prog_p.is_file():
                try:
                    prog = json.loads(prog_p.read_text(encoding="utf-8"))
                    if isinstance(prog, dict) and prog.get("phase") == "completed":
                        prog["chunks"] = out
                        workspace.AtomicFileWriter.write_text_atomic(
                            prog_p, json.dumps(prog, indent=2) + "\n"
                        )
                except (OSError, ValueError):
                    pass
        return out

    def writeProgress(
        self,
        out_dir: Path,
        job_key: str,
        phase: str,
        percent: float,
        current_chunk: int,
        total_chunks: int,
        chunks: Optional[List[Dict[str, Any]]] = None,
        message: str = "",
        error: Optional[str] = None,
        job_id: str = "",
        started_at: Optional[float] = None,
        profile_meta: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Update job state, write progress.json atomically, and emit JSON."""
        now_ts = time.time()
        clamped = round(max(0.0, min(self.COMPLETE_PROGRESS_PCT, percent)), 2)
        dir_key = str(Path(out_dir).expanduser().resolve())
        part_lbl = (
            f"part {current_chunk} of {total_chunks}" if total_chunks > 0 else ""
        )
        with self._jobs_lock:
            prev = self._active_jobs.get(dir_key) or self._active_jobs.get(job_key)
            prev_id = str(prev.get("job_id")) if prev and prev.get("job_id") else ""
            eff_id = job_id or prev_id or uuid.uuid4().hex[:12]
            prev_ts = (
                float(prev["started_at"]) if prev and prev.get("started_at") else now_ts
            )
            eff_ts = float(started_at) if started_at is not None else prev_ts
            payload: Dict[str, Any] = {
                "job_id": eff_id,
                "dir": job_key,
                "phase": phase,
                "percent": clamped,
                "current_chunk": current_chunk,
                "total_chunks": total_chunks,
                "part_label": part_lbl,
                "message": message,
                "started_at": eff_ts,
                "updated_at": now_ts,
                "chunks": chunks or [],
            }
            prof_keys = (
                "requested_profile", "acoustic_profile", "active_profiles",
                "is_multi_zone", "profile_timeline",
            )
            if profile_meta:
                payload.update(profile_meta)
            elif prev and "acoustic_profile" in prev:
                payload.update({k: prev[k] for k in prof_keys if k in prev})
            if error:
                payload["error"] = error
            self._active_jobs[dir_key] = payload
            self._active_jobs[job_key] = payload
            if out_dir.name:
                self._active_jobs[out_dir.name] = payload
        try:
            workspace.AtomicFileWriter.write_text_atomic(
                out_dir / self.PROGRESS_FILENAME, json.dumps(payload, indent=2) + "\n"
            )
        except OSError:
            pass
        if self.emit_stdout:
            print(json.dumps(payload), flush=True)
        return payload

    def _emitOutTimeProgress(
        self,
        line: str,
        last_emit: float,
        total_sec: float,
        chunk_sec: float,
        total_chunks: int,
        out_dir: Path,
        job_key: str,
        phase: str,
        planned_chunks: List[Dict[str, Any]],
        pct_start: float,
        pct_span: float,
        job_id: str,
        started_at: Optional[float],
        fixed_chunk_index: Optional[int],
    ) -> float:
        """Parse an out_time_us/ms progress line and throttle writeProgress."""
        val = line.split("=", 1)[1].strip()
        if not val.lstrip("-").isdigit():
            return last_emit
        out_s = max(0.0, int(val) / self.MICROSECONDS_PER_SECOND)
        ratio = min(1.0, out_s / max(1.0, total_sec))
        pct = pct_start + ratio * pct_span
        calc_idx = min(
            total_chunks, max(1, int(out_s // max(1.0, chunk_sec)) + 1)
        )
        cur = fixed_chunk_index if fixed_chunk_index is not None else calc_idx
        now = time.time()
        if (
            now - last_emit >= self.PROGRESS_MIN_EMIT_INTERVAL_SECS
            or ratio >= self.NEAR_COMPLETE_RATIO
        ):
            msg = (
                f"Encoding part {cur} of {total_chunks} "
                f"({out_s:.0f}s / {total_sec:.0f}s - {pct:.1f}%)"
            )
            self.writeProgress(
                out_dir, job_key, phase, pct, cur, total_chunks,
                planned_chunks, msg, job_id=job_id, started_at=started_at,
            )
            return now
        return last_emit

    def runFfmpegWithProgress(
        self,
        cmd: List[str],
        total_sec: float,
        chunk_sec: float,
        total_chunks: int,
        out_dir: Path,
        job_key: str,
        phase: str,
        planned_chunks: List[Dict[str, Any]],
        pct_start: float,
        pct_span: float,
        job_id: str = "",
        started_at: Optional[float] = None,
        fixed_chunk_index: Optional[int] = None,
    ) -> None:
        """Stream ffmpeg -progress pipe:1 while draining stderr concurrently."""
        proc = self._popen_cmd(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        tail_buf: List[str] = []
        drainer = self._startStderrDrainer(proc, tail_buf)
        last_emit = 0.0

        if proc.stdout:
            while True:
                raw = proc.stdout.readline()
                if not raw:
                    if proc.poll() is not None:
                        break
                    time.sleep(self.POLL_IDLE_SLEEP_SECS)
                    continue
                line = raw.strip()
                if line.startswith(("out_time_us=", "out_time_ms=")):
                    last_emit = self._emitOutTimeProgress(
                        line, last_emit, total_sec, chunk_sec, total_chunks,
                        out_dir, job_key, phase, planned_chunks, pct_start,
                        pct_span, job_id, started_at, fixed_chunk_index,
                    )

        comm_err = ""
        try:
            _, out_err = proc.communicate()
            comm_err = out_err or ""
        except ValueError:
            if hasattr(proc, "wait"):
                proc.wait()
        if drainer is not None:
            drainer.join(timeout=2.0)
        if proc.returncode != 0:
            tail = ("".join(tail_buf) + comm_err).strip()[
                -self.STDERR_TAIL_MAX_CHARS :
            ]
            raise RuntimeError(f"ffmpeg failed (exit {proc.returncode}): {tail}")

    def _encodeSinglePass(
        self,
        audio_path: Path,
        out_dir: Path,
        job_key: str,
        total_sec: float,
        chunk_sec: float,
        planned: List[Dict[str, Any]],
        af_chain: str,
        timeline: Sequence[Tuple[float, str]],
        prof_meta: Dict[str, Any],
        job_id: str,
        started_at: float,
    ) -> List[Dict[str, Any]]:
        """Encode and segment zero-overlap single-zone audio in one pass."""
        est = len(planned)
        mins = total_sec / self.planner.SECONDS_PER_MINUTE
        msg = (
            f"Starting single-pass {prof_meta['acoustic_profile']} chunking "
            f"({mins:.1f} mins, {est} chunks)..."
        )
        self.writeProgress(
            out_dir, job_key, "single_pass_chunking", self.PHASE_INITIAL_PCT,
            1, est, planned, msg, job_id=job_id, started_at=started_at,
            profile_meta=prof_meta,
        )
        seg_csv = out_dir / self.SEGMENTS_CSV_FILENAME
        seg_csv.unlink(missing_ok=True)
        tail = [
            "-f", "segment", "-segment_time", str(chunk_sec),
            "-segment_list", str(seg_csv), "-segment_list_type", "csv",
            "-reset_timestamps", "1", str(out_dir / self.RAW_SEGMENT_PATTERN),
        ]
        cmd = self._ffmpegCmd(audio_path, ["-af", af_chain], tail)
        self.runFfmpegWithProgress(
            cmd, total_sec, chunk_sec, est, out_dir, job_key,
            "single_pass_chunking", planned, self.PHASE_INITIAL_PCT,
            self.SINGLE_PASS_ENCODE_SPAN_PCT, job_id, started_at,
        )
        rows: List[Tuple[str, float, float]] = []
        with seg_csv.open("r", encoding="utf-8") as handle:
            for row in csv.reader(handle):
                if len(row) >= 3:
                    rows.append((row[0].strip(), float(row[1]), float(row[2])))
        seg_csv.unlink(missing_ok=True)

        final_meta: List[Dict[str, Any]] = []
        num = len(rows)
        tol = self.planner.FINAL_CHUNK_END_TOLERANCE_SECS
        for idx, (raw_name, s_sec, e_sec) in enumerate(rows):
            part = idx + 1
            if part == num and abs(e_sec - total_sec) < tol:
                e_sec = total_sec
            meta = self.planner.buildChunkMetadata(
                part, num, s_sec, e_sec, timeline=timeline
            )
            raw_p, fin_p = out_dir / raw_name, out_dir / meta["filename"]
            if raw_p.exists():
                raw_p.rename(fin_p)
            meta["size_bytes"] = fin_p.stat().st_size if fin_p.exists() else 0
            final_meta.append(meta)
        return self.ensureChunkDurations(out_dir, final_meta, persist=False)

    def _encodeTwoPass(
        self,
        audio_path: Path,
        out_dir: Path,
        job_key: str,
        total_sec: float,
        chunk_sec: float,
        overlap: float,
        planned: List[Dict[str, Any]],
        af_chain: str,
        timeline: Sequence[Tuple[float, str]],
        job_id: str,
        started_at: float,
    ) -> List[Dict[str, Any]]:
        """Normalize master audio first, then copy-slice overlapped windows."""
        est = len(planned)
        norm_p = out_dir / self.NORMALIZED_MASTER_FILENAME
        cmd = self._ffmpegCmd(audio_path, ["-af", af_chain], [str(norm_p)])
        self.runFfmpegWithProgress(
            cmd, total_sec, chunk_sec, est, out_dir, job_key, "enhancing",
            planned, self.PHASE_INITIAL_PCT, self.TWO_PASS_ENHANCE_SPAN_PCT,
            job_id, started_at,
        )
        final_meta: List[Dict[str, Any]] = []
        for idx in range(est):
            part = idx + 1
            ov = overlap if idx > 0 else 0.0
            s_sec = max(0.0, idx * chunk_sec - ov)
            e_sec = min(total_sec, s_sec + chunk_sec + ov)
            meta = self.planner.buildChunkMetadata(
                part, est, s_sec, e_sec, timeline=timeline
            )
            fin_p = out_dir / meta["filename"]
            self._run_cmd(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-ss", str(s_sec), "-t", str(e_sec - s_sec),
                    "-i", str(norm_p), "-c", "copy", str(fin_p),
                ],
                check=True,
            )
            meta["size_bytes"] = fin_p.stat().st_size if fin_p.exists() else 0
            final_meta.append(meta)
        norm_p.unlink(missing_ok=True)
        return self.ensureChunkDurations(out_dir, final_meta, persist=False)

    def _encodeMultiZone(
        self,
        audio_path: Path,
        out_dir: Path,
        job_key: str,
        total_sec: float,
        chunk_sec: float,
        overlap: float,
        planned: List[Dict[str, Any]],
        timeline: Sequence[Tuple[float, str]],
        prof_meta: Dict[str, Any],
        job_id: str,
        started_at: float,
    ) -> List[Dict[str, Any]]:
        """Encode multi-zone chunks using per-chunk -af or -filter_complex."""
        num = len(planned)
        profs = ", ".join(prof_meta["active_profiles"])
        self.writeProgress(
            out_dir, job_key, "multi_zone_chunking", self.PHASE_INITIAL_PCT,
            1, num, planned,
            f"Starting multi-zone chunking ({profs}, {num} chunks)...",
            job_id=job_id, started_at=started_at, profile_meta=prof_meta,
        )
        final_meta: List[Dict[str, Any]] = []
        span = self.SINGLE_PASS_ENCODE_SPAN_PCT / max(1, num)
        for idx in range(num):
            part = idx + 1
            s_sec = max(0.0, idx * chunk_sec - (overlap if idx > 0 else 0.0))
            e_sec = min(total_sec, (idx + 1) * chunk_sec)
            dur = max(0.001, e_sec - s_sec)
            spec = self.planner.resolveChunkFilterSpec(
                s_sec, e_sec, timeline, relative_trim=True
            )
            meta = self.planner.buildChunkMetadata(
                part, num, s_sec, e_sec, timeline=timeline
            )
            fin_p = out_dir / meta["filename"]
            cmd = self._ffmpegCmd(
                audio_path, list(spec["ffmpeg_args"]), [str(fin_p)],
                pre_input=["-ss", f"{s_sec:.3f}", "-t", f"{dur:.3f}"],
            )
            self.runFfmpegWithProgress(
                cmd, dur, dur, num, out_dir, job_key, "multi_zone_chunking",
                planned, self.PHASE_INITIAL_PCT + idx * span, span,
                job_id=job_id, started_at=started_at, fixed_chunk_index=part,
            )
            meta["size_bytes"] = fin_p.stat().st_size if fin_p.exists() else 0
            final_meta.append(meta)
        return self.ensureChunkDurations(out_dir, final_meta, persist=False)

    def processAudioFile(
        self,
        in_path: Path,
        chunk_mins: Optional[float] = None,
        overlap_secs: float = AudioChunkPlanner.DEFAULT_OVERLAP_DURATION_SECS,
        job_id: str = "",
        started_at: Optional[float] = None,
        profile: str = AudioChunkPlanner.PROFILE_AUTO,
        switch_profiles: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """Filter, level, and slice in_path into canonical partXX_of_NN chunks."""
        logical_in = Path(in_path).expanduser().absolute()
        out_dir = logical_in.parent
        dir_key, job_key = str(out_dir.resolve()), out_dir.name
        eff_id = job_id or uuid.uuid4().hex[:12]
        eff_ts = started_at if started_at is not None else time.time()
        resolved_in = logical_in.resolve()
        if not resolved_in.exists() or not resolved_in.is_file():
            raise FileNotFoundError(f"Input audio file not found: {in_path}")

        plan = self.planner.resolveProfileTimeline(
            profile, switch_profiles, context_path=out_dir / "context.md"
        )
        prof_meta = self._profileMeta(plan)
        timeline = plan["timeline_tuples"]
        base_prof = plan["base_profile"]

        with self._getDirLock(dir_key):
            self._cleanOutputs(out_dir, logical_in, resolved_in)
            total_sec = self.getDurationSeconds(resolved_in)
            chunk_sec = self.planner.chunkSecondsFromMinutes(
                chunk_mins, profile=base_prof
            )
            overlap = max(0.0, float(overlap_secs))
            planned = self.planner.buildPlannedChunks(
                total_sec, chunk_sec, overlap, timeline
            )
            try:
                if plan["is_multi_zone"]:
                    done = self._encodeMultiZone(
                        resolved_in, out_dir, job_key, total_sec, chunk_sec,
                        overlap, planned, timeline, prof_meta, eff_id, eff_ts,
                    )
                elif overlap <= 0.0:
                    done = self._encodeSinglePass(
                        resolved_in, out_dir, job_key, total_sec, chunk_sec,
                        planned, self.planner.buildAfChain(base_prof),
                        timeline, prof_meta, eff_id, eff_ts,
                    )
                else:
                    self.writeProgress(
                        out_dir, job_key, "enhancing", self.PHASE_INITIAL_PCT,
                        1, len(planned), planned,
                        f"Enhancing master audio ({base_prof})...",
                        job_id=eff_id, started_at=eff_ts, profile_meta=prof_meta,
                    )
                    done = self._encodeTwoPass(
                        resolved_in, out_dir, job_key, total_sec, chunk_sec,
                        overlap, planned, self.planner.buildAfChain(base_prof),
                        timeline, eff_id, eff_ts,
                    )
                return self.writeProgress(
                    out_dir, job_key, "completed", self.COMPLETE_PROGRESS_PCT,
                    len(done), len(done), done,
                    f"Completed {len(done)} chunks in {out_dir.name}/",
                    job_id=eff_id, started_at=eff_ts, profile_meta=prof_meta,
                )
            except Exception as exc:
                return self.writeProgress(
                    out_dir, job_key, "error", 0.0, 0, len(planned), planned,
                    f"Error: {exc}", error=str(exc), job_id=eff_id,
                    started_at=eff_ts, profile_meta=prof_meta,
                )

    def queueAsyncPrepare(
        self,
        target_path: Path,
        chunk_mins: Optional[float] = None,
        overlap_secs: float = AudioChunkPlanner.DEFAULT_OVERLAP_DURATION_SECS,
        profile: str = AudioChunkPlanner.PROFILE_AUTO,
        switch_profiles: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """Validate profile, deduplicate active dir jobs, and spawn worker."""
        logical_target = Path(target_path).expanduser().absolute()
        out_dir = logical_target.parent
        dir_key, job_key = str(out_dir.resolve()), out_dir.name
        plan = self.planner.resolveProfileTimeline(
            profile, switch_profiles, context_path=out_dir / "context.md"
        )
        prof_meta = self._profileMeta(plan)
        sw_copy = list(switch_profiles) if switch_profiles is not None else None
        done_ev = threading.Event()
        with self._jobs_lock:
            if dir_key in self._in_flight_dirs:
                existing = self._active_jobs.get(dir_key) or self._active_jobs.get(job_key)
                if existing is not None:
                    return dict(existing)
            self._in_flight_dirs.add(dir_key)
            self._job_events[dir_key] = done_ev
            self._job_events[job_key] = done_ev
        try:
            total_sec = self.getDurationSeconds(logical_target.resolve())
            chunk_sec = self.planner.chunkSecondsFromMinutes(
                chunk_mins, profile=plan["base_profile"]
            )
            planned = self.planner.buildPlannedChunks(
                total_sec, chunk_sec, overlap_secs, plan["timeline_tuples"]
            )
            job_id, started_at = uuid.uuid4().hex[:12], time.time()
            phase = (
                "multi_zone_chunking"
                if plan["is_multi_zone"]
                else ("single_pass_chunking" if overlap_secs <= 0 else "enhancing")
            )
            msg = (
                f"Queued {job_key}/{logical_target.name} "
                f"({len(planned)} chunks, {plan['base_profile']})..."
            )
            init_state = self.writeProgress(
                out_dir, job_key, phase, self.QUEUED_INITIAL_PCT, 1,
                len(planned), planned, msg, job_id=job_id,
                started_at=started_at, profile_meta=prof_meta,
            )
        except Exception:
            with self._jobs_lock:
                self._in_flight_dirs.discard(dir_key)
            done_ev.set()
            raise

        def _worker() -> None:
            try:
                self.processAudioFile(
                    logical_target, chunk_mins=chunk_mins, overlap_secs=overlap_secs,
                    job_id=job_id, started_at=started_at, profile=profile,
                    switch_profiles=sw_copy,
                )
            finally:
                with self._jobs_lock:
                    self._in_flight_dirs.discard(dir_key)
                done_ev.set()

        threading.Thread(target=_worker, daemon=True).start()
        return init_state

    # Compatibility alias for getJobStatus until CLEAN-SHIMS.
    get_job_status = getJobStatus
    # Compatibility alias for getDurationSeconds until CLEAN-SHIMS.
    get_duration_seconds = getDurationSeconds
    # Compatibility alias for writeProgress until CLEAN-SHIMS.
    write_progress = writeProgress
    # Compatibility alias for runFfmpegWithProgress until CLEAN-SHIMS.
    run_ffmpeg_with_progress = runFfmpegWithProgress
    # Compatibility alias for processAudioFile until CLEAN-SHIMS.
    process_audio_file = processAudioFile
    # Compatibility alias for queueAsyncPrepare until CLEAN-SHIMS.
    queue_async_prepare = queueAsyncPrepare
