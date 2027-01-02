"""YouTube and Moonshots title/description speaker hint extractor."""

from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_LIB_PYTHON = Path(__file__).resolve().parents[3]
_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
for _p in (_COMMON_LIB, _LIB_PYTHON):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core  # ItemProvenanceStore  # noqa: E402
from mxy.core import workspace  # AtomicFileWriter  # noqa: E402

from .SpeakerContextInferrer import SpeakerContextInferrer  # noqa: E402


class YtSpeakerHintExtractor:
    """Extracts host, panelist, and guest speaker hints into context.md."""

    MOONSHOTS_PANELISTS: Tuple[str, ...] = (
        "Peter Diamandis",
        "Salim Ismail",
        "Dave Blundin",
        "Astro Teller",
    )
    COLLECTION_PRESETS: Mapping[str, Tuple[str, ...]] = {
        "moonshots": MOONSHOTS_PANELISTS,
    }
    DEFAULT_ACOUSTIC_PROFILE: str = "default_interview"
    MAX_CHAPTER_HINTS: int = 24

    _NON_PERSON_PHRASES = frozenset(
        {
            "abundance",
            "ai",
            "alibaba",
            "amazon",
            "anthropic",
            "apple",
            "archer aviation",
            "artificial intelligence",
            "artificial wombs",
            "autonomous weapons",
            "big tech",
            "bitcoin",
            "china",
            "claude",
            "cursor",
            "deepmind",
            "episode",
            "fable",
            "flying tesla",
            "fountain life",
            "frontier labs",
            "google",
            "grok",
            "hugging face",
            "humanity",
            "kimi",
            "manhattan project",
            "meta",
            "microsoft",
            "moonshot",
            "moonshot ai",
            "moonshots",
            "moonshots live",
            "moonshots mates",
            "nasa",
            "nvidia",
            "openai",
            "openexo",
            "orbital ai",
            "quantum",
            "recursive",
            "robinhood",
            "singularity",
            "sodium batteries",
            "sonnet",
            "spacex",
            "sputnik moment",
            "starship",
            "tesla",
            "threads",
            "tiktok",
            "unitree",
            "urgent update",
            "wall street",
            "wet lab",
            "white house",
            "xprize",
            "youtube",
        }
    )
    _STOP_WORDS = frozenset(
        {
            "about",
            "agency",
            "agents",
            "ama",
            "and",
            "annual",
            "apply",
            "ask",
            "aviation",
            "base",
            "bet",
            "bots",
            "breach",
            "business",
            "capital",
            "car",
            "cash",
            "ceo",
            "chapter",
            "chapters",
            "chief",
            "china",
            "claude",
            "coming",
            "company",
            "compute",
            "daily",
            "day",
            "deal",
            "delays",
            "departure",
            "drops",
            "empire",
            "endgame",
            "episode",
            "exits",
            "fallout",
            "fight",
            "final",
            "first",
            "flying",
            "founder",
            "fountain",
            "frontier",
            "fusion",
            "future",
            "global",
            "google",
            "govt",
            "grid",
            "growing",
            "health",
            "hits",
            "how",
            "humanity",
            "idea",
            "inaugural",
            "industry",
            "inside",
            "instagram",
            "interview",
            "ipo",
            "join",
            "lab",
            "labs",
            "leaders",
            "life",
            "limited",
            "live",
            "machine",
            "market",
            "mates",
            "math",
            "meet",
            "memory",
            "merger",
            "midterms",
            "mission",
            "model",
            "moment",
            "moon",
            "moonshot",
            "moonshots",
            "network",
            "news",
            "open",
            "openai",
            "orbit",
            "organs",
            "outlook",
            "panel",
            "plan",
            "plans",
            "podcast",
            "power",
            "prices",
            "probe",
            "problems",
            "profit",
            "project",
            "quarter",
            "question",
            "race",
            "researcher",
            "robot",
            "round",
            "satellite",
            "scientific",
            "seats",
            "section",
            "semiconductor",
            "shift",
            "show",
            "singularity",
            "slow",
            "sodium",
            "solves",
            "sonnet",
            "space",
            "spacex",
            "spike",
            "sputnik",
            "startup",
            "state",
            "stock",
            "story",
            "subscribe",
            "succession",
            "sues",
            "tesla",
            "the",
            "three",
            "tickets",
            "timelines",
            "tiktok",
            "today",
            "tokenizing",
            "tomorrow",
            "turns",
            "unlimited",
            "update",
            "urgent",
            "valued",
            "video",
            "vision",
            "wall",
            "warnings",
            "weapons",
            "web",
            "website",
            "week",
            "weights",
            "welcome",
            "wet",
            "what",
            "white",
            "who",
            "why",
            "world",
        }
    )

    _YAML_FM_RE = re.compile(r"\A---\s*\n([\s\S]*?)\n---\s*\n")
    _KV_LINE_RE = re.compile(r'^([a-zA-Z0-9_]+):\s*["\']?(.*?)["\']?\s*$')
    _TITLE_LEAD_NAME_RE = re.compile(
        r"(?:^|[|/\-]\s*|['\u2019]s\s+)"
        r"((?:Dr\.\s+)?[A-Z][a-z]{1,18}(?:\s+[A-Z][a-z]{1,18}){1,2})"
        r"\s*(?::|\bon\b|\bjoins\b|\bexplains\b|\bbreaks\b|\bpredicts\b)"
    )
    _CUE_NAME_RE = re.compile(
        r"\b(?:with|feat\.?|featuring|guest|guests|joined\s+by|"
        r"welcomes?|interview(?:s|ing)?|sit(?:s)?\s+down\s+with)\s+"
        r"((?:Dr\.\s+)?[A-Z][a-z]{1,18}(?:\s+[A-Z][a-z]{1,18}){1,2})\b"
    )
    _ROSTER_LINE_RE = re.compile(
        r"^\s*(?:[-*+]\s+)?(?:\*\*)?"
        r"(?:guests?|panelists?|hosts?|speakers?|featuring|mates)"
        r"(?:\*\*)?\s*[:\-]\s*(.+)$",
        re.IGNORECASE,
    )
    _BIO_ROLE_RE = re.compile(
        r"\b((?:Dr\.\s+)?[A-Z][a-z]{1,18}(?:\s+[A-Z][a-z]{1,18}){1,2})\s*"
        r"(?:,\s*|\(\s*)(?:CEO|CTO|CFO|COO|Founder|Co-Founder|President|"
        r"Chairman|Professor|Partner|Author|Director)\b"
    )
    _DESC_TS_CHAPTER_RE = re.compile(
        r"^\s*(?:[-*+]\s+)?(?:\[)?(\d{1,2}:\d{2}(?::\d{2})?)(?:\])?"
        r"\s*[-–—:]?\s+([A-Za-z0-9][^\n]{2,90})$"
    )
    _OP_NOTES_RE = re.compile(
        r"(^##\s+Operator Notes\b[\s\S]*)$", re.IGNORECASE | re.MULTILINE
    )

    @classmethod
    def collectionPresetSpeakers(cls, collection: str) -> List[str]:
        """Return canonical preset host and panelist roster for collection."""
        key = str(collection or "").strip().lower()
        return list(cls.COLLECTION_PRESETS.get(key, ()))

    @classmethod
    def isPlausiblePersonName(cls, candidate: str) -> bool:
        """Return True when candidate is a 2-to-3-word human proper name."""
        clean = " ".join(str(candidate or "").strip(" \t\r\n,.;:|()-").split())
        if not clean:
            return False
        low = clean.lower()
        if low in cls._NON_PERSON_PHRASES:
            return False
        words = [w.rstrip(".") for w in clean.split() if w.rstrip(".")]
        non_title_words = [w for w in words if w.lower() != "dr"]
        if not (2 <= len(non_title_words) <= 3):
            return False
        for word in non_title_words:
            if word.lower() in cls._STOP_WORDS:
                return False
        return SpeakerContextInferrer.isCandidatePerson(clean)

    @classmethod
    def _appendUniqueNames(
        cls, target: List[str], candidates: Sequence[str]
    ) -> None:
        """Append validated person names preserving first-seen order."""
        seen = {name.lower() for name in target}
        for raw in candidates:
            clean = " ".join(str(raw or "").strip(" \t\r\n,.;:|()-").split())
            if cls.isPlausiblePersonName(clean) and clean.lower() not in seen:
                seen.add(clean.lower())
                target.append(clean)

    @classmethod
    def parseLegacyFrontmatter(cls, markdown_text: str) -> Dict[str, str]:
        """Extract YAML frontmatter keys and pre-transcript description text."""
        text = str(markdown_text or "").replace("\r\n", "\n")
        out: Dict[str, str] = {}
        body = text
        m_fm = cls._YAML_FM_RE.match(text)
        if m_fm:
            for line in m_fm.group(1).splitlines():
                m_kv = cls._KV_LINE_RE.match(line.strip())
                if m_kv:
                    out[m_kv.group(1).lower()] = m_kv.group(2).strip()
            body = text[m_fm.end() :]
        split_m = re.search(
            r"^##\s+Verbatim Time-Coded Transcript\b",
            body,
            flags=re.IGNORECASE | re.MULTILINE,
        )
        desc = body[: split_m.start()].strip() if split_m else ""
        desc = re.sub(r"^#\s+[^\n]+\n+", "", desc).strip()
        if desc:
            out["description"] = desc
        return out

    @classmethod
    def extractTitleGuests(cls, title: str) -> List[str]:
        """Extract named guest candidates from a YouTube episode title."""
        raw = str(title or "").strip()
        if not raw:
            return []
        found: List[str] = []
        for match in cls._TITLE_LEAD_NAME_RE.finditer(raw):
            cls._appendUniqueNames(found, [match.group(1)])
        for match in cls._CUE_NAME_RE.finditer(raw):
            cls._appendUniqueNames(found, [match.group(1)])
        return found

    @classmethod
    def extractDescriptionGuests(cls, description: str) -> List[str]:
        """Extract named guest and panelist candidates from video description."""
        raw = str(description or "").strip()
        if not raw:
            return []
        found: List[str] = []
        for line in raw.splitlines():
            m_roster = cls._ROSTER_LINE_RE.match(line)
            if m_roster:
                parts = re.split(r"[,;/|&]|\band\b", m_roster.group(1))
                cls._appendUniqueNames(found, parts)
            for m_cue in cls._CUE_NAME_RE.finditer(line):
                cls._appendUniqueNames(found, [m_cue.group(1)])
            for m_bio in cls._BIO_ROLE_RE.finditer(line):
                cls._appendUniqueNames(found, [m_bio.group(1)])
        for preset_name in cls.MOONSHOTS_PANELISTS:
            if preset_name.lower() in raw.lower():
                cls._appendUniqueNames(found, [preset_name])
        return found

    @classmethod
    def extractChapters(
        cls,
        info_meta: Optional[Mapping[str, Any]] = None,
        description: str = "",
    ) -> List[str]:
        """Extract bounded chapter timestamp and title cues for context.md."""
        chapters: List[str] = []
        raw_list = (info_meta or {}).get("chapters")
        if isinstance(raw_list, Sequence) and not isinstance(raw_list, str):
            for entry in raw_list:
                if not isinstance(entry, Mapping):
                    continue
                title = str(entry.get("title") or "").strip()
                start = float(entry.get("start_time") or 0.0)
                if not title:
                    continue
                mins, secs = divmod(max(0, int(round(start))), 60)
                hrs, mins = divmod(mins, 60)
                ts = (
                    f"{hrs:02d}:{mins:02d}:{secs:02d}"
                    if hrs > 0
                    else f"{mins:02d}:{secs:02d}"
                )
                chapters.append(f"{ts} - {title}")
                if len(chapters) >= cls.MAX_CHAPTER_HINTS:
                    return chapters
        for line in str(description or "").splitlines():
            m_ch = cls._DESC_TS_CHAPTER_RE.match(line)
            if m_ch:
                chapters.append(f"{m_ch.group(1)} - {m_ch.group(2).strip()}")
                if len(chapters) >= cls.MAX_CHAPTER_HINTS:
                    break
        return chapters

    @classmethod
    def buildSpeakerHints(
        cls,
        collection: str = "moonshots",
        title: str = "",
        description: str = "",
        folder_name: str = "",
    ) -> Dict[str, List[str]]:
        """Combine collection preset panelists with episode title/desc guests."""
        preset = cls.collectionPresetSpeakers(collection)
        discovered: List[str] = []
        cls._appendUniqueNames(discovered, cls.extractTitleGuests(title))
        cls._appendUniqueNames(
            discovered, cls.extractDescriptionGuests(description)
        )
        if folder_name:
            slug_text = folder_name.replace("_", " ").replace("-", " ")
            for name in cls.MOONSHOTS_PANELISTS:
                if name.lower() in slug_text.lower():
                    cls._appendUniqueNames(discovered, [name])
        preset_low = {p.lower() for p in preset}
        guests = [name for name in discovered if name.lower() not in preset_low]
        combined: List[str] = list(preset)
        cls._appendUniqueNames(combined, guests)
        return {
            "hosts_and_panelists": preset,
            "episode_guests": guests,
            "candidate_speakers": combined,
        }

    @classmethod
    def renderContextMarkdown(
        cls,
        collection: str,
        video_meta: Mapping[str, Any],
        hints: Mapping[str, Sequence[str]],
        chapters: Sequence[str] = (),
        existing_context: str = "",
    ) -> str:
        """Render canonical context.md with speaker hints and chapter outline."""
        title = str(video_meta.get("title") or video_meta.get("folder_name") or "Episode").strip()
        vid = str(video_meta.get("video_id") or "").strip()
        pub = str(video_meta.get("publish_date") or "").strip()
        channel = str(
            video_meta.get("channel")
            or ("Moonshots with Peter Diamandis" if collection == "moonshots" else collection)
        ).strip()
        panelists = list(hints.get("hosts_and_panelists") or ())
        guests = list(hints.get("episode_guests") or ())
        candidates = list(hints.get("candidate_speakers") or ())

        lines: List[str] = [
            f"# Episode Context: {title}",
            "",
            f"- **Collection:** {collection}",
            f"- **Channel:** {channel}",
        ]
        if vid:
            lines.append(f"- **Video ID:** {vid}")
            lines.append(
                f"- **Source URL:** https://www.youtube.com/watch?v={vid}"
            )
        if pub:
            lines.append(f"- **Publish Date:** {pub}")
        lines.append(f"- **Acoustic Profile:** {cls.DEFAULT_ACOUSTIC_PROFILE}")
        if panelists:
            lines.append(
                f"- **Primary Speakers:** {', '.join(panelists)}"
            )
        if guests:
            lines.append(
                f"- **Secondary Speakers:** {', '.join(guests)}"
            )
            lines.append(f"- **Episode Guests:** {', '.join(guests)}")
        if candidates:
            lines.append(
                f"- **Candidate Speakers:** {', '.join(candidates)}"
            )
        lines.extend(
            [
                "",
                "## Diarization Guidance",
                "",
                "- Attribute every spoken turn as [MM:SS] Speaker Name: speech "
                "using full canonical names from Candidate Speakers when "
                "acoustically or contextually identified, falling back to "
                "numbered Guest N labels only for unidentified voices.",
            ]
        )
        if chapters:
            lines.extend(["", "## Episode Chapters", ""])
            for ch_line in chapters[: cls.MAX_CHAPTER_HINTS]:
                lines.append(f"- {ch_line}")
        m_notes = cls._OP_NOTES_RE.search(str(existing_context or ""))
        if m_notes:
            lines.extend(["", m_notes.group(1).strip()])
        return "\n".join(lines).rstrip() + "\n"

    @classmethod
    def syncItemContext(
        cls,
        item_dir: Path,
        collection: str = "moonshots",
        info_meta: Optional[Mapping[str, Any]] = None,
        dry_run: bool = False,
        force: bool = False,
    ) -> Dict[str, Any]:
        """Extract hints from metadata or caption files and write context.md."""
        resolved = Path(item_dir).expanduser().resolve()
        folder_info = core.ItemProvenanceStore.parseFolderMetadata(resolved.name)
        item_meta = core.ItemProvenanceStore.loadMeta(resolved)

        legacy_md = ""
        for cand_name in (
            core.ItemProvenanceStore.CAPTION_BACKUP_FILENAME,
            core.ItemProvenanceStore.TRANSCRIPT_FILENAME,
        ):
            cand_p = resolved / cand_name
            if cand_p.is_file() and cand_p.stat().st_size > 0:
                legacy_md = cand_p.read_text(encoding="utf-8", errors="replace")
                break
        fm_meta = cls.parseLegacyFrontmatter(legacy_md) if legacy_md else {}
        info = dict(info_meta or {})

        raw_upload = str(info.get("upload_date") or "").strip()
        yt_pub = (
            f"{raw_upload[:4]}-{raw_upload[4:6]}-{raw_upload[6:8]}"
            if len(raw_upload) == 8 and raw_upload.isdigit()
            else ""
        )
        video_id = str(
            info.get("id")
            or item_meta.get("video_id")
            or fm_meta.get("video_id")
            or folder_info["video_id"]
        ).strip()
        publish_date = str(
            yt_pub
            or item_meta.get("publish_date")
            or fm_meta.get("publish_date")
            or folder_info["publish_date"]
        ).strip()
        title = str(
            info.get("title")
            or item_meta.get("title")
            or fm_meta.get("title")
            or folder_info["title_slug"].replace("_", " ").title()
        ).strip()
        channel = str(
            info.get("channel")
            or info.get("uploader")
            or item_meta.get("channel")
            or fm_meta.get("channel")
            or ""
        ).strip()
        description = str(
            info.get("description") or fm_meta.get("description") or ""
        ).strip()

        hints = cls.buildSpeakerHints(
            collection=collection,
            title=title,
            description=description,
            folder_name=resolved.name,
        )
        chapters = cls.extractChapters(info, description=description)
        ctx_path = resolved / "context.md"
        existing = (
            ctx_path.read_text(encoding="utf-8", errors="replace")
            if ctx_path.is_file()
            else ""
        )
        rendered = cls.renderContextMarkdown(
            collection=collection,
            video_meta={
                "title": title,
                "video_id": video_id,
                "publish_date": publish_date,
                "channel": channel,
                "folder_name": resolved.name,
            },
            hints=hints,
            chapters=chapters,
            existing_context=existing,
        )
        missing_speaker = any(
            sp not in existing for sp in hints["candidate_speakers"]
        )
        should_write = force or not existing.strip() or missing_speaker
        updated = bool(should_write and rendered != existing)
        if updated and not dry_run:
            resolved.mkdir(parents=True, exist_ok=True)
            workspace.AtomicFileWriter.write_text_atomic(ctx_path, rendered)
        return {
            "context_path": ctx_path,
            "updated": updated,
            "video_id": video_id,
            "publish_date": publish_date,
            "title": title,
            "hosts_and_panelists": hints["hosts_and_panelists"],
            "episode_guests": hints["episode_guests"],
            "candidate_speakers": hints["candidate_speakers"],
            "chapter_count": len(chapters),
        }
