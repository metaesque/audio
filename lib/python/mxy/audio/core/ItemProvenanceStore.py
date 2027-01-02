"""Provenance state store and non-destructive caption upgrade manager."""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from typing import Any, Callable, Dict, Mapping, Optional, Sequence

_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # AtomicFileWriter  # noqa: E402


class ItemProvenanceStore:
    """Tracks caption_auto vs audio_diarized provenance in item_meta.json."""

    ITEM_META_FILENAME: str = "item_meta.json"
    TRANSCRIPT_FILENAME: str = "transcript.md"
    CAPTION_BACKUP_FILENAME: str = "transcript.caption_auto.md"
    PROVENANCE_CAPTION_AUTO: str = "caption_auto"
    PROVENANCE_AUDIO_DIARIZED: str = "audio_diarized"
    PROVENANCE_NONE: str = "none"
    VALID_PROVENANCES = (PROVENANCE_CAPTION_AUTO, PROVENANCE_AUDIO_DIARIZED)
    STATUS_PENDING_WAVES: str = "pending_waves"
    STATUS_COMPLETE: str = "complete"

    _YT_FOLDER_RE = re.compile(
        r"^(\d{4})(\d{2})(\d{2})-([A-Za-z0-9_-]{11})-(.+)$"
    )
    _DATED_FOLDER_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})(?:-\d{4})?-(.+)$")
    _DIARIZED_LINE_RE = re.compile(
        r"^\s*(?:[-*+]\s+)?\[\d{1,3}:\d{2}(?::\d{2})?\]\s+"
        r"(?:\*\*([^*\n]{2,64}?)(?::\*\*|\*\*:)|"
        r"([A-Z][^:\[\]\n*]{1,62}?):)\s+\S+"
    )
    _BARE_CAPTION_TS_RE = re.compile(
        r"^\s*\[\d{1,3}:\d{2}(?::\d{2})?\]\s+(?![A-Z][^:\n]{1,48}:\s)\S+"
    )
    _FRONTMATTER_VID_RE = re.compile(
        r'^video_id:\s*["\']?([A-Za-z0-9_-]{11})["\']?', re.MULTILINE
    )
    _VERBATIM_FENCE_RE = re.compile(
        r"^##\s+Verbatim Time-Coded Transcript\b", re.IGNORECASE | re.MULTILINE
    )

    @staticmethod
    def _utcIsoNow() -> str:
        """Return compact UTC ISO-8601 timestamp string."""
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    @classmethod
    def parseFolderMetadata(cls, folder_name: str) -> Dict[str, str]:
        """Extract publish_date, video_id, and title_slug from folder name."""
        raw = str(folder_name or "").strip()
        m_yt = cls._YT_FOLDER_RE.match(raw)
        if m_yt:
            y, mo, d, vid, slug = m_yt.groups()
            iso = f"{y}-{mo}-{d}" if y != "0000" else ""
            return {
                "yyyymmdd": f"{y}{mo}{d}",
                "publish_date": iso,
                "video_id": vid,
                "title_slug": slug,
            }
        m_dt = cls._DATED_FOLDER_RE.match(raw)
        if m_dt:
            y, mo, d, slug = m_dt.groups()
            iso = f"{y}-{mo}-{d}" if y != "0000" else ""
            return {
                "yyyymmdd": f"{y}{mo}{d}",
                "publish_date": iso,
                "video_id": "",
                "title_slug": slug,
            }
        return {
            "yyyymmdd": "",
            "publish_date": "",
            "video_id": "",
            "title_slug": raw,
        }

    @classmethod
    def loadMeta(cls, item_dir: Path) -> Dict[str, Any]:
        """Load item_meta.json dictionary or return empty dict when absent."""
        meta_path = Path(item_dir) / cls.ITEM_META_FILENAME
        if not meta_path.is_file():
            return {}
        try:
            parsed = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return dict(parsed) if isinstance(parsed, dict) else {}

    @classmethod
    def saveMeta(
        cls,
        item_dir: Path,
        updates: Mapping[str, Any],
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Merge updates into item_meta.json atomically and return dict."""
        resolved_dir = Path(item_dir).expanduser().resolve()
        merged = cls.loadMeta(resolved_dir)
        folder_info = cls.parseFolderMetadata(resolved_dir.name)
        if folder_info["video_id"] and not merged.get("video_id"):
            merged["video_id"] = folder_info["video_id"]
        if folder_info["publish_date"] and not merged.get("publish_date"):
            merged["publish_date"] = folder_info["publish_date"]
        for key, val in updates.items():
            if val is not None:
                merged[str(key)] = val
        if not dry_run:
            resolved_dir.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(merged, indent=2, ensure_ascii=False) + "\n"
            workspace.AtomicFileWriter.write_text_atomic(
                resolved_dir / cls.ITEM_META_FILENAME, payload
            )
        return merged

    @classmethod
    def inferTranscriptProvenance(cls, markdown_text: str) -> str:
        """Classify raw transcript text as caption_auto, audio_diarized, or none."""
        text = str(markdown_text or "").strip()
        if not text:
            return cls.PROVENANCE_NONE
        if cls._VERBATIM_FENCE_RE.search(text):
            return cls.PROVENANCE_CAPTION_AUTO
        has_frontmatter_vid = bool(
            text.startswith("---") and cls._FRONTMATTER_VID_RE.search(text[:600])
        )
        diarized_hits = 0
        bare_hits = 0
        chevron_hits = 0
        for line in text.splitlines():
            if ">>" in line:
                chevron_hits += 1
            if cls._DIARIZED_LINE_RE.match(line):
                diarized_hits += 1
            elif cls._BARE_CAPTION_TS_RE.match(line):
                bare_hits += 1
        if diarized_hits >= 2 and diarized_hits > bare_hits and not has_frontmatter_vid:
            return cls.PROVENANCE_AUDIO_DIARIZED
        if diarized_hits >= 1 and bare_hits == 0 and chevron_hits == 0 and not has_frontmatter_vid:
            return cls.PROVENANCE_AUDIO_DIARIZED
        return cls.PROVENANCE_CAPTION_AUTO

    @classmethod
    def resolveProvenance(cls, item_dir: Path) -> str:
        """Resolve canonical transcript provenance from meta or disk files."""
        resolved = Path(item_dir).expanduser().resolve()
        meta = cls.loadMeta(resolved)
        explicit = str(meta.get("transcript_provenance") or "").strip()
        tr_path = resolved / cls.TRANSCRIPT_FILENAME
        bak_path = resolved / cls.CAPTION_BACKUP_FILENAME
        if explicit in cls.VALID_PROVENANCES:
            if explicit == cls.PROVENANCE_AUDIO_DIARIZED and not tr_path.is_file():
                if bak_path.is_file():
                    return cls.PROVENANCE_CAPTION_AUTO
                return cls.PROVENANCE_NONE
            return explicit
        if tr_path.is_file() and tr_path.stat().st_size > 0:
            raw = tr_path.read_text(encoding="utf-8", errors="replace")
            return cls.inferTranscriptProvenance(raw)
        if bak_path.is_file() and bak_path.stat().st_size > 0:
            return cls.PROVENANCE_CAPTION_AUTO
        return cls.PROVENANCE_NONE

    @classmethod
    def stampProvenance(
        cls,
        item_dir: Path,
        provenance: Optional[str] = None,
        extra: Optional[Mapping[str, Any]] = None,
        dry_run: bool = False,
        clock_fn: Optional[Callable[[], str]] = None,
    ) -> Dict[str, Any]:
        """Validate or infer provenance and record it inside item_meta.json."""
        eff_prov = str(provenance or "").strip() or cls.resolveProvenance(item_dir)
        if eff_prov not in (
            cls.PROVENANCE_CAPTION_AUTO,
            cls.PROVENANCE_AUDIO_DIARIZED,
            cls.PROVENANCE_NONE,
        ):
            raise ValueError(f"Unsupported transcript_provenance: {eff_prov!r}")
        now_str = clock_fn() if clock_fn is not None else cls._utcIsoNow()
        updates: Dict[str, Any] = {
            "transcript_provenance": eff_prov,
            "provenance_updated_at": now_str,
        }
        if extra:
            updates.update(dict(extra))
        return cls.saveMeta(item_dir, updates, dry_run=dry_run)

    @classmethod
    def needsDiarizeUpgrade(cls, item_dir: Path, force: bool = False) -> bool:
        """Return True when item lacks an audio_diarized transcript or forced."""
        resolved = Path(item_dir).expanduser().resolve()
        if not resolved.is_dir():
            return False
        if force:
            return True
        prov = cls.resolveProvenance(resolved)
        if prov == cls.PROVENANCE_AUDIO_DIARIZED:
            tr_p = resolved / cls.TRANSCRIPT_FILENAME
            return not (tr_p.is_file() and tr_p.stat().st_size > 0)
        return prov in (cls.PROVENANCE_CAPTION_AUTO, cls.PROVENANCE_NONE)

    @classmethod
    def prepareUpgradeSlot(
        cls,
        item_dir: Path,
        dry_run: bool = False,
        force: bool = False,
        clock_fn: Optional[Callable[[], str]] = None,
    ) -> Dict[str, Any]:
        """Back up caption_auto transcript.md and open slot for diarized waves."""
        resolved = Path(item_dir).expanduser().resolve()
        prov = cls.resolveProvenance(resolved)
        tr_path = resolved / cls.TRANSCRIPT_FILENAME
        bak_path = resolved / cls.CAPTION_BACKUP_FILENAME
        if (
            prov == cls.PROVENANCE_AUDIO_DIARIZED
            and not force
            and tr_path.is_file()
            and tr_path.stat().st_size > 0
        ):
            return {
                "prepared": False,
                "backed_up": False,
                "reason": "already_audio_diarized",
                "provenance": prov,
                "meta": cls.loadMeta(resolved),
            }
        backed_up = False
        if tr_path.is_file() and tr_path.stat().st_size > 0:
            raw_txt = tr_path.read_text(encoding="utf-8", errors="replace")
            inferred = cls.inferTranscriptProvenance(raw_txt)
            should_backup = (
                inferred == cls.PROVENANCE_CAPTION_AUTO or not bak_path.is_file()
            )
            if not dry_run:
                if should_backup and not bak_path.is_file():
                    workspace.AtomicFileWriter.write_text_atomic(bak_path, raw_txt)
                tr_path.unlink(missing_ok=True)
            backed_up = should_backup or bak_path.is_file()
        extra: Dict[str, Any] = {"diarize_status": cls.STATUS_PENDING_WAVES}
        if backed_up or bak_path.is_file():
            extra["caption_backup_filename"] = cls.CAPTION_BACKUP_FILENAME
        eff_prov = (
            cls.PROVENANCE_CAPTION_AUTO
            if (backed_up or bak_path.is_file() or prov == cls.PROVENANCE_CAPTION_AUTO)
            else cls.PROVENANCE_NONE
        )
        meta = cls.stampProvenance(
            resolved,
            provenance=eff_prov,
            extra=extra,
            dry_run=dry_run,
            clock_fn=clock_fn,
        )
        return {
            "prepared": True,
            "backed_up": backed_up,
            "reason": "ready_for_diarization",
            "provenance": eff_prov,
            "meta": meta,
        }

    @classmethod
    def promoteToAudioDiarized(
        cls,
        item_dir: Path,
        speaker_roster: Sequence[str] = (),
        dry_run: bool = False,
        clock_fn: Optional[Callable[[], str]] = None,
    ) -> Dict[str, Any]:
        """Promote item_meta.json provenance to audio_diarized after stitch."""
        extra: Dict[str, Any] = {"diarize_status": cls.STATUS_COMPLETE}
        if speaker_roster:
            extra["diarized_speakers"] = [
                str(s).strip() for s in speaker_roster if str(s).strip()
            ]
        return cls.stampProvenance(
            item_dir,
            provenance=cls.PROVENANCE_AUDIO_DIARIZED,
            extra=extra,
            dry_run=dry_run,
            clock_fn=clock_fn,
        )
