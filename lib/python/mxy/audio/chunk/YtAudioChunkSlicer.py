"""Auto-cleaned yt-dlp scratch audio downloader and ffprobe PTS chunk slicer."""

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

_LIB_PYTHON = Path(__file__).resolve().parents[3]
_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
for _p in (_COMMON_LIB, _LIB_PYTHON):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.core import workspace  # AtomicFileWriter  # noqa: E402

from .AudioChunkPlanner import AudioChunkPlanner  # noqa: E402

LocalSourceResult = Tuple[Path, Mapping[str, Any]]
LocalSourceResolver = Callable[[str, Path], Optional[LocalSourceResult]]


class YtAudioChunkSlicer:
    """Downloads YouTube audio to temp scratch and slices PTS-probed chunks."""

    PROGRESS_FILENAME: str = "progress.json"
    SCRATCH_PREFIX: str = "_yt_scratch_"
    DEFAULT_AUDIO_BITRATE: str = "96k"
    AUDIO_EXTENSIONS = (".m4a", ".mp4", ".webm", ".opus", ".ogg", ".mp3", ".wav")

    _VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
    _WATCH_V_RE = re.compile(r"[?&]v=([A-Za-z0-9_-]{11})")
    _SHORT_URL_RE = re.compile(r"youtu\.be/([A-Za-z0-9_-]{11})")
    _PART_M4A_RE = re.compile(
        r"^part\d+_of_\d+_\d{2}h\d{2}m\d{2}s_to_\d{2}h\d{2}m\d{2}s\.m4a$",
        re.IGNORECASE,
    )

    def __init__(
        self,
        run_cmd: Optional[Callable[..., subprocess.CompletedProcess]] = None,
        which_fn: Optional[Callable[[str], Optional[str]]] = None,
        local_source_resolver: Optional[LocalSourceResolver] = None,
        scratch_parent: Optional[Path] = None,
        python_exe: Optional[str] = None,
    ) -> None:
        """Initialize slicer with injectable subprocess and scratch seams."""
        self._run_cmd = run_cmd or subprocess.run
        self._which_fn = which_fn or shutil.which
        self._local_resolver = local_source_resolver
        self._scratch_parent = (
            Path(scratch_parent).expanduser().resolve()
            if scratch_parent is not None
            else None
        )
        self._python_exe = str(python_exe or sys.executable or "python3")

    @staticmethod
    def _safeFloat(raw: Any, default: float = 0.0) -> float:
        """Convert scalar to a finite float or fall back to default."""
        try:
            val = float(raw)
            return val if val == val else default
        except (TypeError, ValueError):
            return default

    @classmethod
    def extractVideoId(cls, video_id_or_url: str) -> str:
        """Extract 11-character YouTube video ID from a bare ID or URL."""
        raw = str(video_id_or_url or "").strip()
        if cls._VIDEO_ID_RE.match(raw):
            return raw
        m_watch = cls._WATCH_V_RE.search(raw)
        if m_watch:
            return m_watch.group(1)
        m_short = cls._SHORT_URL_RE.search(raw)
        if m_short:
            return m_short.group(1)
        return ""

    @classmethod
    def buildYoutubeUrl(cls, video_id_or_url: str) -> str:
        """Normalize a bare 11-char video_id or watch URL safely."""
        raw = str(video_id_or_url or "").strip()
        if not raw or raw.startswith("-"):
            raise ValueError(f"Invalid YouTube video ID or URL: {video_id_or_url!r}")
        vid = cls.extractVideoId(raw)
        if vid:
            return f"https://www.youtube.com/watch?v={vid}"
        if raw.startswith(("https://", "http://")):
            return raw
        raise ValueError(f"Unrecognized YouTube identifier: {video_id_or_url!r}")

    def resolveYtDlpCommand(self) -> List[str]:
        """Resolve yt-dlp binary path or fall back to python -m yt_dlp."""
        found = self._which_fn("yt-dlp")
        if found:
            return [str(found)]
        return [self._python_exe, "-m", "yt_dlp"]

    def probePtsMeta(
        self,
        media_path: Path,
        fallback_duration_sec: float = 0.0,
        fallback_pts_sec: float = 0.0,
    ) -> Dict[str, Any]:
        """Probe audio stream duration and start_time PTS offset via ffprobe."""
        target = Path(media_path)
        if target.is_file():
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
                str(target),
            ]
            try:
                res = self._run_cmd(
                    cmd, capture_output=True, text=True, check=True
                )
                payload = json.loads(res.stdout or "{}")
                fmt = payload.get("format") or {}
                streams = payload.get("streams") or []
                st0 = (
                    streams[0]
                    if streams and isinstance(streams[0], Mapping)
                    else {}
                )
                dur = self._safeFloat(st0.get("duration"), 0.0)
                if dur <= 0.0:
                    dur = self._safeFloat(fmt.get("duration"), 0.0)
                raw_st_pts = st0.get("start_time")
                pts = (
                    self._safeFloat(raw_st_pts, fallback_pts_sec)
                    if raw_st_pts is not None
                    else self._safeFloat(fmt.get("start_time"), fallback_pts_sec)
                )
                if dur > 0.0:
                    return {
                        "duration_sec": round(dur, 6),
                        "pts_offset_sec": round(pts, 6),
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
        return {
            "duration_sec": round(max(0.0, float(fallback_duration_sec)), 6),
            "pts_offset_sec": round(float(fallback_pts_sec), 6),
            "source": "fallback",
        }

    @classmethod
    def _findDownloadedArtifacts(
        cls, scratch_dir: Path
    ) -> Tuple[Optional[Path], Dict[str, Any]]:
        """Locate downloaded audio stream and parsed .info.json in scratch_dir."""
        audio_path: Optional[Path] = None
        info_meta: Dict[str, Any] = {}
        for entry in sorted(scratch_dir.iterdir(), key=lambda p: p.name):
            if not entry.is_file():
                continue
            low = entry.name.lower()
            if low.endswith(".info.json"):
                try:
                    parsed = json.loads(entry.read_text(encoding="utf-8"))
                    if isinstance(parsed, dict):
                        info_meta = parsed
                except (OSError, ValueError):
                    pass
                continue
            if audio_path is None and low.endswith(cls.AUDIO_EXTENSIONS):
                audio_path = entry
        return audio_path, info_meta

    def downloadToScratch(
        self, video_id_or_url: str, scratch_dir: Path
    ) -> Dict[str, Any]:
        """Download audio-only stream and metadata JSON into scratch_dir."""
        url = self.buildYoutubeUrl(video_id_or_url)
        vid = self.extractVideoId(url)
        resolved_scratch = Path(scratch_dir).expanduser().resolve()
        resolved_scratch.mkdir(parents=True, exist_ok=True)

        if self._local_resolver is not None:
            resolved_local = self._local_resolver(vid or url, resolved_scratch)
            if resolved_local is not None:
                src_audio, raw_info = resolved_local
                staged = resolved_scratch / f"{vid or 'local_audio'}{Path(src_audio).suffix or '.m4a'}"
                if Path(src_audio).resolve() != staged.resolve():
                    shutil.copyfile(src_audio, staged)
                return {
                    "video_id": vid or str(raw_info.get("id") or ""),
                    "url": url,
                    "audio_path": staged,
                    "info_meta": dict(raw_info),
                }

        out_tmpl = str(resolved_scratch / "%(id)s.%(ext)s")
        cmd = [
            *self.resolveYtDlpCommand(),
            "--no-playlist",
            "--extract-audio",
            "--audio-format",
            "m4a",
            "--write-info-json",
            "--no-progress",
            "-o",
            out_tmpl,
            url,
        ]
        self._run_cmd(cmd, capture_output=True, text=True, check=True)
        audio_path, info_meta = self._findDownloadedArtifacts(resolved_scratch)
        if audio_path is None or not audio_path.is_file():
            raise RuntimeError(
                f"yt-dlp produced no audio stream in scratch for {url}"
            )
        eff_vid = str(info_meta.get("id") or vid or "")
        return {
            "video_id": eff_vid,
            "url": url,
            "audio_path": audio_path,
            "info_meta": info_meta,
        }

    @classmethod
    def _purgeStalePartAudio(cls, item_dir: Path) -> None:
        """Remove prior partXX_of_NN_*.m4a chunks before writing a fresh set."""
        if not item_dir.is_dir():
            return
        for entry in item_dir.iterdir():
            if entry.is_file() and cls._PART_M4A_RE.match(entry.name):
                entry.unlink(missing_ok=True)

    def _buildSliceCommand(
        self,
        source_audio: Path,
        dest_chunk: Path,
        start_sec: float,
        window_sec: float,
        af_args: Sequence[str],
    ) -> List[str]:
        """Build deterministic ffmpeg audio-only chunk slice command."""
        return [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{start_sec:.3f}",
            "-t",
            f"{window_sec:.3f}",
            "-i",
            str(source_audio),
            "-vn",
            *list(af_args),
            "-c:a",
            "aac",
            "-b:a",
            self.DEFAULT_AUDIO_BITRATE,
            "-movflags",
            "+faststart",
            str(dest_chunk),
        ]

    def sliceScratchAudio(
        self,
        source_audio: Path,
        item_dir: Path,
        chunk_mins: Optional[float] = None,
        fallback_duration_sec: float = 0.0,
    ) -> Dict[str, Any]:
        """Slice source_audio into item_dir chunks with exact ffprobe PTS."""
        resolved_item = Path(item_dir).expanduser().resolve()
        resolved_item.mkdir(parents=True, exist_ok=True)
        plan = AudioChunkPlanner.resolveProfileTimeline(
            profile=AudioChunkPlanner.PROFILE_AUTO,
            context_path=resolved_item / "context.md",
        )
        timeline = plan["timeline_tuples"]
        base_prof = plan["base_profile"]
        master_probe = self.probePtsMeta(
            source_audio, fallback_duration_sec=fallback_duration_sec
        )
        chunk_sec = AudioChunkPlanner.chunkSecondsFromMinutes(
            chunk_mins, profile=base_prof
        )
        total_sec = (
            master_probe["duration_sec"]
            if master_probe["duration_sec"] > 0.0
            else chunk_sec
        )
        planned = AudioChunkPlanner.buildPlannedChunks(
            total_sec, chunk_sec, overlap=0.0, timeline=timeline
        )
        self._purgeStalePartAudio(resolved_item)

        pts_cursor = max(0.0, master_probe["pts_offset_sec"])
        final_chunks: List[Dict[str, Any]] = []
        total_parts = len(planned)
        for idx, row in enumerate(planned):
            part_num = idx + 1
            s_sec = float(row["start_sec"])
            e_sec = float(row["end_sec"])
            win_sec = max(0.001, e_sec - s_sec)
            spec = AudioChunkPlanner.resolveChunkFilterSpec(
                s_sec, e_sec, timeline, relative_trim=True
            )
            meta = AudioChunkPlanner.buildChunkMetadata(
                part_num, total_parts, s_sec, e_sec, timeline=timeline
            )
            dest_p = resolved_item / str(meta["filename"])
            cmd = self._buildSliceCommand(
                source_audio, dest_p, s_sec, win_sec, spec["ffmpeg_args"]
            )
            self._run_cmd(cmd, capture_output=True, text=True, check=True)
            c_probe = self.probePtsMeta(dest_p, fallback_duration_sec=win_sec)
            actual_dur = (
                c_probe["duration_sec"]
                if c_probe["duration_sec"] > 0.0
                else win_sec
            )
            rel_pts = max(0.0, c_probe["pts_offset_sec"]) if idx == 0 else 0.0
            pts_start = round(pts_cursor + rel_pts, 3)
            pts_end = round(pts_start + actual_dur, 3)
            meta["size_bytes"] = dest_p.stat().st_size if dest_p.is_file() else 0
            meta["duration_sec"] = round(actual_dur, 3)
            meta["duration_source"] = c_probe["source"]
            meta["pts_offset_sec"] = round(c_probe["pts_offset_sec"], 6)
            meta["pts_start_sec"] = pts_start
            meta["pts_end_sec"] = pts_end
            final_chunks.append(meta)
            pts_cursor = pts_end

        return {
            "profile_plan": plan,
            "master_duration_sec": round(total_sec, 3),
            "master_pts_offset_sec": round(master_probe["pts_offset_sec"], 6),
            "chunks": final_chunks,
        }

    @classmethod
    def writeProgressManifest(
        cls,
        item_dir: Path,
        chunks: Sequence[Mapping[str, Any]],
        video_id: str = "",
        master_duration_sec: float = 0.0,
        master_pts_offset_sec: float = 0.0,
        acoustic_profile: str = "default_interview",
    ) -> Path:
        """Persist progress.json with PTS offsets for downstream wave builders."""
        resolved_item = Path(item_dir).expanduser().resolve()
        resolved_item.mkdir(parents=True, exist_ok=True)
        prog_path = resolved_item / cls.PROGRESS_FILENAME
        chunk_rows = [dict(c) for c in chunks]
        payload: Dict[str, Any] = {
            "job_key": resolved_item.name,
            "video_id": str(video_id or ""),
            "phase": "completed",
            "percent": 100.0,
            "current_chunk": len(chunk_rows),
            "total_chunks": len(chunk_rows),
            "acoustic_profile": acoustic_profile,
            "master_duration_sec": round(float(master_duration_sec), 3),
            "master_pts_offset_sec": round(float(master_pts_offset_sec), 6),
            "chunks": chunk_rows,
        }
        workspace.AtomicFileWriter.write_text_atomic(
            prog_path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
        )
        return prog_path

    def extractAndSlice(
        self,
        video_id_or_url: str,
        item_dir: Path,
        chunk_mins: Optional[float] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Download YouTube audio into auto-cleaned scratch and slice chunks."""
        url = self.buildYoutubeUrl(video_id_or_url)
        vid = self.extractVideoId(url)
        resolved_item = Path(item_dir).expanduser().resolve()
        if dry_run:
            plan = AudioChunkPlanner.resolveProfileTimeline(
                profile=AudioChunkPlanner.PROFILE_AUTO,
                context_path=resolved_item / "context.md",
            )
            chunk_sec = AudioChunkPlanner.chunkSecondsFromMinutes(
                chunk_mins, profile=plan["base_profile"]
            )
            planned = AudioChunkPlanner.buildPlannedChunks(
                chunk_sec, chunk_sec, overlap=0.0, timeline=plan["timeline_tuples"]
            )
            return {
                "dry_run": True,
                "video_id": vid,
                "url": url,
                "info_meta": {},
                "chunks": planned,
                "master_duration_sec": 0.0,
                "master_pts_offset_sec": 0.0,
                "scratch_cleaned": True,
            }

        if self._scratch_parent is not None:
            self._scratch_parent.mkdir(parents=True, exist_ok=True)
        scratch_dir_str = str(self._scratch_parent) if self._scratch_parent else None
        scratch_seen: Optional[Path] = None
        with tempfile.TemporaryDirectory(
            prefix=self.SCRATCH_PREFIX, dir=scratch_dir_str
        ) as tmp_scratch:
            scratch_seen = Path(tmp_scratch).resolve()
            dl = self.downloadToScratch(url, scratch_seen)
            eff_vid = str(dl.get("video_id") or vid)
            info_dur = self._safeFloat(dl["info_meta"].get("duration"), 0.0)
            sliced = self.sliceScratchAudio(
                dl["audio_path"],
                resolved_item,
                chunk_mins=chunk_mins,
                fallback_duration_sec=info_dur,
            )
            self.writeProgressManifest(
                resolved_item,
                sliced["chunks"],
                video_id=eff_vid,
                master_duration_sec=sliced["master_duration_sec"],
                master_pts_offset_sec=sliced["master_pts_offset_sec"],
                acoustic_profile=sliced["profile_plan"]["base_profile"],
            )

        cleaned = scratch_seen is not None and not scratch_seen.exists()
        return {
            "dry_run": False,
            "video_id": eff_vid,
            "url": url,
            "info_meta": dl["info_meta"],
            "chunks": sliced["chunks"],
            "master_duration_sec": sliced["master_duration_sec"],
            "master_pts_offset_sec": sliced["master_pts_offset_sec"],
            "scratch_cleaned": cleaned,
        }
