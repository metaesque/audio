"""Media probing, timestamp derivation, and safe archive discovery for Recorder."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple
import zipfile
from zoneinfo import ZoneInfo


class RecorderMediaProber:
    """Probes Recorder audio digests, Edmonton timestamps, and safe zip sources."""

    EDMONTON_TZ_NAME: str = "America/Edmonton"
    EDMONTON_TZ = ZoneInfo("America/Edmonton")
    AUDIO_EXTENSIONS: Tuple[str, ...] = (".m4a", ".wav", ".mp3")
    ARCHIVE_EXTENSION: str = ".zip"
    HASH_CHUNK_BYTES: int = 65536
    MAX_ZIP_ENTRIES: int = 128
    MAX_ZIP_UNCOMPRESSED_BYTES: int = 1_500_000_000
    MAX_TITLE_SLUG_CHARS: int = 40
    GENERIC_STEMS = frozenset(
        {"audio", "recording", "original", "voice", "clip", "track"}
    )

    _PXL_UTC_RE = re.compile(
        r"(?:^|[^0-9])PXL[_-]?(20\d{2})(\d{2})(\d{2})[_-](\d{2})(\d{2})(\d{2})",
        re.IGNORECASE,
    )
    _ISO_FILENAME_RE = re.compile(
        r"(?:^|[^0-9])(20\d{2})[-_]?(\d{2})[-_]?(\d{2})"
        r"(?:[T _-]+(\d{2})[:._-]?(\d{2})(?:[:._-]?(\d{2}))?(Z)?)?",
    )
    _PREFIX_STRIP_RE = re.compile(
        r"^(?:recorder|pxl|voice|memo|audio)?[_ -]*"
        r"(?:20\d{2}[-_]?\d{2}[-_]?\d{2}"
        r"(?:[T _-]+\d{2}[:._-]?\d{2}(?:[:._-]?\d{2}\d*)?Z?)?)?[_ -]*",
        re.IGNORECASE,
    )
    _NON_SLUG_RE = re.compile(r"[^A-Za-z0-9]+")

    @classmethod
    def computeFileSha256(cls, file_path: Path) -> str:
        """Compute streaming 64-hex SHA-256 digest of file_path."""
        hasher = hashlib.sha256()
        with Path(file_path).open("rb") as handle:
            while True:
                buf = handle.read(cls.HASH_CHUNK_BYTES)
                if not buf:
                    break
                hasher.update(buf)
        return hasher.hexdigest()

    @classmethod
    def slugifyTitle(
        cls, raw_stem: str, fallback: str = "Recording"
    ) -> Tuple[str, str]:
        """Derive (TitleSlug, HumanTitle) stripped of Recorder date prefixes."""
        cleaned = cls._PREFIX_STRIP_RE.sub("", str(raw_stem or "").strip())
        tokens = [tok for tok in cls._NON_SLUG_RE.split(cleaned) if tok]
        if not tokens:
            tokens = [
                tok for tok in cls._NON_SLUG_RE.split(fallback) if tok
            ] or ["Recording"]
        human_words = [
            tok if (tok.isupper() and len(tok) >= 2) else tok.capitalize()
            for tok in tokens
        ]
        human_title = " ".join(human_words)
        slug_parts: List[str] = []
        used = 0
        for word in human_words:
            add_len = len(word) + (1 if slug_parts else 0)
            if slug_parts and used + add_len > cls.MAX_TITLE_SLUG_CHARS:
                break
            slug_parts.append(word[: cls.MAX_TITLE_SLUG_CHARS])
            used += add_len
        return "-".join(slug_parts) or "Recording", human_title

    @classmethod
    def probeMediaMeta(
        cls,
        media_path: Path,
        run_cmd: Optional[Callable[..., subprocess.CompletedProcess]] = None,
    ) -> Dict[str, Any]:
        """Probe creation_time and duration_sec via injectable ffprobe seam."""
        runner = run_cmd or subprocess.run
        entries = (
            "format=duration:format_tags=creation_time:stream_tags=creation_time"
        )
        cmd = [
            "ffprobe", "-v", "error", "-show_entries", entries,
            "-of", "json", str(media_path),
        ]
        try:
            res = runner(cmd, capture_output=True, text=True, check=True)
            payload = json.loads(res.stdout or "{}")
        except Exception:
            return {"duration_sec": None, "creation_time": ""}
        fmt = payload.get("format") or {}
        tags = fmt.get("tags") or {}
        ctime = str(tags.get("creation_time") or "").strip()
        if not ctime:
            for stream in payload.get("streams") or ():
                st_tags = (stream or {}).get("tags") or {}
                if st_tags.get("creation_time"):
                    ctime = str(st_tags["creation_time"]).strip()
                    break
        dur_val: Optional[float] = None
        if fmt.get("duration") not in (None, ""):
            try:
                dur_val = max(0.0, float(fmt["duration"]))
            except (TypeError, ValueError):
                dur_val = None
        return {"duration_sec": dur_val, "creation_time": ctime}

    @classmethod
    def _parseIsoCreationTime(cls, raw_iso: str) -> Optional[datetime]:
        """Parse an ISO-8601 creation_time tag into America/Edmonton tz."""
        text = str(raw_iso or "").strip()
        if not text:
            return None
        norm = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
        try:
            dt = datetime.fromisoformat(norm)
        except ValueError:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(cls.EDMONTON_TZ)

    @classmethod
    def deriveEdmontonTimestamp(
        cls,
        filename_hint: str,
        creation_time: str = "",
        mtime_sec: Optional[float] = None,
    ) -> Tuple[datetime, str]:
        """Derive local America/Edmonton datetime and provenance label."""
        pxl_hit = cls._PXL_UTC_RE.search(filename_hint or "")
        if pxl_hit:
            yr, mo, dy, hh, mm, ss = (int(g) for g in pxl_hit.groups())
            try:
                utc_dt = datetime(yr, mo, dy, hh, mm, ss, tzinfo=timezone.utc)
                return utc_dt.astimezone(cls.EDMONTON_TZ), "filename_utc"
            except ValueError:
                pass
        iso_hit = cls._ISO_FILENAME_RE.search(filename_hint or "")
        if iso_hit and iso_hit.group(4) is not None:
            yr, mo, dy = (
                int(iso_hit.group(1)),
                int(iso_hit.group(2)),
                int(iso_hit.group(3)),
            )
            hh, mm = int(iso_hit.group(4)), int(iso_hit.group(5))
            ss = int(iso_hit.group(6) or 0)
            tz = timezone.utc if bool(iso_hit.group(7)) else cls.EDMONTON_TZ
            try:
                dt = datetime(yr, mo, dy, hh, mm, ss, tzinfo=tz)
                return dt.astimezone(cls.EDMONTON_TZ), "filename"
            except ValueError:
                pass
        probed_dt = cls._parseIsoCreationTime(creation_time)
        if probed_dt is not None:
            return probed_dt, "ffprobe_creation_time"
        if iso_hit:
            yr, mo, dy = (
                int(iso_hit.group(1)),
                int(iso_hit.group(2)),
                int(iso_hit.group(3)),
            )
            try:
                noon = datetime(yr, mo, dy, 12, 0, 0, tzinfo=cls.EDMONTON_TZ)
                return noon, "filename_date"
            except ValueError:
                pass
        eff_mtime = float(
            mtime_sec
            if mtime_sec is not None
            else datetime.now(timezone.utc).timestamp()
        )
        return datetime.fromtimestamp(eff_mtime, tz=cls.EDMONTON_TZ), "mtime"

    @classmethod
    def _validateZipEntryPath(cls, member_name: str) -> Optional[Path]:
        """Validate a zip archive member path and reject traversal or dotfiles."""
        norm = str(member_name or "").strip()
        if not norm or "\x00" in norm or "\\" in norm or norm.startswith(("/", "~")):
            return None
        if ":" in norm.split("/")[0]:
            return None
        parts = [seg for seg in norm.split("/") if seg and seg != "."]
        if not parts or ".." in parts or parts[0] == "__MACOSX":
            return None
        return None if parts[-1].startswith(".") else Path(*parts)

    @classmethod
    def _extractZipEntry(
        cls,
        zf: zipfile.ZipFile,
        zinfo: zipfile.ZipInfo,
        dest_base: Path,
        zip_path: Path,
    ) -> Optional[Tuple[Path, str, float]]:
        """Validate and stream one zip member safely under dest_base."""
        if zinfo.is_dir():
            return None
        mode_bits = (zinfo.external_attr >> 16) & 0o170000
        if mode_bits == 0o120000 or (zinfo.flag_bits & 0x1):
            raise ValueError(
                f"Unsafe symlink or encrypted entry in {zip_path.name}: {zinfo.filename}"
            )
        rel_member = cls._validateZipEntryPath(zinfo.filename)
        if rel_member is None:
            if ".." in zinfo.filename or zinfo.filename.startswith(("/", "\\")):
                raise ValueError(
                    f"Zip path traversal blocked in {zip_path.name}: {zinfo.filename}"
                )
            return None
        ext = rel_member.suffix.lower()
        if ext not in cls.AUDIO_EXTENSIONS and ext != ".txt":
            return None
        out_file = (dest_base / rel_member).resolve()
        out_file.relative_to(dest_base)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        written = 0
        with zf.open(zinfo, "r") as src_h, out_file.open("wb") as dst_h:
            while True:
                chunk = src_h.read(cls.HASH_CHUNK_BYTES)
                if not chunk:
                    break
                written += len(chunk)
                if written > cls.MAX_ZIP_UNCOMPRESSED_BYTES:
                    raise ValueError(f"Zip stream exceeded cap: {zinfo.filename}")
                dst_h.write(chunk)
        try:
            z_mtime = datetime(*zinfo.date_time, tzinfo=cls.EDMONTON_TZ).timestamp()
        except ValueError:
            z_mtime = zip_path.stat().st_mtime
        return out_file, ext, z_mtime

    @classmethod
    def _extractSafeZipBundle(
        cls, zip_path: Path, scratch_root: Path
    ) -> List[Dict[str, Any]]:
        """Extract bounded audio and rough-text entries from zip_path."""
        dest_base = (scratch_root / zip_path.stem).resolve()
        dest_base.mkdir(parents=True, exist_ok=True)
        extracted_audio: List[Tuple[Path, float]] = []
        extracted_txt: Dict[str, Path] = {}
        total_bytes = 0
        with zipfile.ZipFile(zip_path, "r") as zf:
            infos = zf.infolist()
            if len(infos) > cls.MAX_ZIP_ENTRIES:
                raise ValueError(
                    f"Zip archive exceeds {cls.MAX_ZIP_ENTRIES} entries: {zip_path.name}"
                )
            for zinfo in infos:
                total_bytes += max(0, int(zinfo.file_size))
                if total_bytes > cls.MAX_ZIP_UNCOMPRESSED_BYTES:
                    raise ValueError(
                        f"Zip uncompressed size exceeds safety cap: {zip_path.name}"
                    )
                item = cls._extractZipEntry(zf, zinfo, dest_base, zip_path)
                if item is None:
                    continue
                out_file, ext, z_mtime = item
                if ext in cls.AUDIO_EXTENSIONS:
                    extracted_audio.append((out_file, z_mtime))
                else:
                    extracted_txt[out_file.stem.lower()] = out_file
        return cls._pairExtractedAudio(zip_path, extracted_audio, extracted_txt)

    @classmethod
    def _pairExtractedAudio(
        cls,
        origin_zip: Path,
        audio_entries: Sequence[Tuple[Path, float]],
        txt_by_stem: Mapping[str, Path],
    ) -> List[Dict[str, Any]]:
        """Pair extracted zip audio tracks with matching companion .txt files."""
        single_txt = (
            next(iter(txt_by_stem.values()))
            if len(audio_entries) == 1 and len(txt_by_stem) == 1
            else None
        )
        items: List[Dict[str, Any]] = []
        ordered = sorted(audio_entries, key=lambda pair: pair[0].as_posix())
        for audio_p, z_mtime in ordered:
            low_stem = audio_p.stem.lower()
            comp = (
                txt_by_stem.get(low_stem)
                or txt_by_stem.get(f"{low_stem}_transcript")
                or txt_by_stem.get(f"{low_stem}-transcript")
                or txt_by_stem.get(audio_p.name.lower())
                or single_txt
            )
            title_hint = (
                origin_zip.stem
                if low_stem in cls.GENERIC_STEMS
                else audio_p.stem
            )
            items.append(
                {
                    "audio_path": audio_p,
                    "companion_txt": comp,
                    "title_hint": title_hint,
                    "timestamp_hint": f"{origin_zip.stem} {audio_p.name}",
                    "mtime_sec": z_mtime,
                    "origin_label": f"{origin_zip.name}:{audio_p.name}",
                }
            )
        return items

    @classmethod
    def _findDirectoryCompanionTxt(cls, audio_path: Path) -> Optional[Path]:
        """Locate an adjacent non-symlink companion .txt file for audio_path."""
        parent = audio_path.parent
        stem = audio_path.stem
        for cand_name in (
            f"{stem}.txt",
            f"{stem}_transcript.txt",
            f"{stem}-transcript.txt",
            f"{audio_path.name}.txt",
        ):
            cand = parent / cand_name
            if cand.is_file() and not cand.is_symlink():
                return cand
        return None

    @classmethod
    def discoverSources(
        cls, source: Path, scratch_root: Path
    ) -> List[Dict[str, Any]]:
        """Discover direct audio files and safe zip bundles under source."""
        target = Path(source).expanduser().resolve()
        if not target.exists():
            raise FileNotFoundError(f"Recorder import source not found: {target}")
        files = (
            [target]
            if target.is_file()
            else sorted(p for p in target.iterdir() if p.is_file())
        )
        discovered: List[Dict[str, Any]] = []
        for entry in files:
            ext = entry.suffix.lower()
            if ext in cls.AUDIO_EXTENSIONS:
                discovered.append(
                    {
                        "audio_path": entry,
                        "companion_txt": cls._findDirectoryCompanionTxt(entry),
                        "title_hint": entry.stem,
                        "timestamp_hint": entry.name,
                        "mtime_sec": entry.stat().st_mtime,
                        "origin_label": entry.name,
                    }
                )
            elif ext == cls.ARCHIVE_EXTENSION:
                discovered.extend(cls._extractSafeZipBundle(entry, scratch_root))
        return discovered

    # Compatibility alias for computeFileSha256 until CLEAN-SHIMS.
    compute_file_sha256 = computeFileSha256
    # Compatibility alias for slugifyTitle until CLEAN-SHIMS.
    slugify_title = slugifyTitle
    # Compatibility alias for probeMediaMeta until CLEAN-SHIMS.
    probe_media_meta = probeMediaMeta
    # Compatibility alias for deriveEdmontonTimestamp until CLEAN-SHIMS.
    derive_edmonton_timestamp = deriveEdmontonTimestamp
    # Compatibility alias for discoverSources until CLEAN-SHIMS.
    discover_sources = discoverSources
