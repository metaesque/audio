"""Structured chunk transcription prompt renderer, pack namer, and model resolver."""

from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence

_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # PromptLoader  # noqa: E402

from .ChunkTimestampNormalizer import ChunkTimestampNormalizer  # noqa: E402


class ChunkPromptRenderer:
    """Renders multi-line [00:00] chunk prompts and ax_ctx_<slug8>.txt names."""

    TEMPLATE_REL_PATH: str = "audio/data/chunk_prompt_templates.md"
    LEGACY_PROMPT_NAME: str = "audiox_chunk_transcription"
    CONTEXT_PACK_PREFIX: str = "ax_ctx_"
    MAX_CONTEXT_PACK_CHARS: int = 20
    MAX_SLUG_CHARS: int = 8
    CARRY_LINE_COUNT: int = 4
    MAX_CARRY_UTTERANCES: int = 3
    MAX_PROPER_NOUN_HINTS: int = 28
    MAX_PROMPT_CHARS: int = 2400
    EFFORT_ONLY_TOKENS = frozenset({
        "",
        "effort-only",
        "effort_only",
        "effortonly",
        "none",
        "omit",
    })
    SLASH_MODEL_MAP: Dict[str, str] = {
        "4 neon": "neon",
        "neon": "neon",
        "4 carbon": "carbon",
        "carbon": "carbon",
        "4 hydrogen": "hydrogen",
        "hydrogen": "hydrogen",
        "4 argon": "argon",
        "argon": "argon",
        "auto": "auto",
    }
    SLASH_GEAR_MAP: Dict[str, str] = {
        "XHIGH": "xhigh",
        "HIGH": "high",
        "MED": "med",
        "MEDIUM": "med",
        "LOW": "low",
        "NONE": "none",
    }
    VALID_TRANSCRIBE_GEARS = ("LOW", "MED", "HIGH")

    _DATE_PREFIX_RE = re.compile(r"^\d{8}(?:[-_]\d{4,6})?[-_]*")
    _DIARIZED_TURN_RE = re.compile(
        r"^\s*(?:[-*+]\s+)?\[(\d{1,3}:\d{2}(?::\d{2})?)\]\s+"
        r"(?:\*\*([^*\n]{2,64}?)(?::\*\*|\*\*:)|([^:\[\]\n*]{2,64}?):)\s+(.+)$"
    )
    _PROPER_NOUN_RE = re.compile(
        r"\b([A-Z][A-Za-z0-9'.-]*(?:\s+[A-Z][A-Za-z0-9'.-]*){0,2})\b"
    )
    _COMMON_STOP_WORDS = frozenset({
        "The", "This", "That", "These", "Those", "There", "Their", "They",
        "When", "Where", "What", "Which", "While", "With", "From", "Into",
        "About", "After", "Before", "Because", "Could", "Would", "Should",
        "Yeah", "Okay", "Right", "Well", "Just", "Like", "Think", "Know",
        "Speaker", "Meeting", "Context", "Audio", "Part", "Monday", "Tuesday",
        "Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "January",
        "February", "March", "April", "May", "June", "July", "August",
        "September", "October", "November", "December",
    })

    @classmethod
    def formatContextPackName(
        cls, raw_label: str, wave_num: Optional[int] = None
    ) -> str:
        """Format a deterministic <=20-char ax_ctx_<slug8>.txt pack filename."""
        trimmed = cls._DATE_PREFIX_RE.sub("", str(raw_label or "").strip())
        alnum = re.sub(
            r"[^a-z0-9]+", "", (trimmed or str(raw_label or "")).lower()
        )
        if wave_num is not None and int(wave_num) > 0:
            sfx = f"{int(wave_num):02d}"[-2:]
            stem_cap = max(1, cls.MAX_SLUG_CHARS - len(sfx))
            slug8 = f"{alnum[:stem_cap] or 'ctx'}{sfx}"[: cls.MAX_SLUG_CHARS]
        else:
            slug8 = (alnum[: cls.MAX_SLUG_CHARS] or "context")
        pack_name = f"{cls.CONTEXT_PACK_PREFIX}{slug8}.txt"
        return pack_name[: cls.MAX_CONTEXT_PACK_CHARS]

    @classmethod
    def normalizeModelOption(
        cls, model: Optional[str], default_model: str = "4 Neon"
    ) -> str:
        """Return default when None, '' on effort-only, or explicit model label."""
        if model is None:
            return str(default_model or "").strip()
        cleaned = str(model).strip()
        if cleaned.lower() in cls.EFFORT_ONLY_TOKENS:
            return ""
        return cleaned

    @classmethod
    def normalizeGearOption(
        cls, gear: Optional[str], default_gear: str = "MED"
    ) -> str:
        """Normalize optional transcription gear to LOW, MED, or HIGH."""
        raw = default_gear if (gear is None or not str(gear).strip()) else gear
        cleaned = str(raw or "MED").strip().upper()
        if cleaned == "MEDIUM":
            cleaned = "MED"
        if cleaned not in cls.VALID_TRANSCRIBE_GEARS:
            raise ValueError(
                f"Unsupported transcription gear {gear!r}; "
                "expected LOW, MED, or HIGH."
            )
        return cleaned

    @classmethod
    def formatSlashHeader(
        cls, model: Optional[str], gear: str = "MED"
    ) -> str:
        """Format column-0 line-1 slash header like '/neon med' or ''."""
        eff_model = cls.normalizeModelOption(model, default_model="")
        if not eff_model:
            return ""
        slug = cls.SLASH_MODEL_MAP.get(eff_model.lower(), "")
        if not slug:
            return ""
        gear_tok = cls.SLASH_GEAR_MAP.get(str(gear or "").strip().upper(), "")
        return f"/{slug} {gear_tok}" if gear_tok else f"/{slug}"

    @classmethod
    def computeClipCheckpoints(
        cls,
        start_sec: float,
        end_sec: float,
        duration_sec: Optional[float] = None,
    ) -> List[str]:
        """Compute 5 natural 0-based clip playback checkpoints from [00:00]."""
        if duration_sec is not None and float(duration_sec) > 0.0:
            span = float(duration_sec)
        else:
            s0 = max(0.0, float(start_sec))
            span = max(0.0, max(s0, float(end_sec)) - s0)
        return [
            ChunkTimestampNormalizer.formatClipTimestamp(span * frac)
            for frac in (0.0, 0.25, 0.5, 0.75, 1.0)
        ]

    @classmethod
    def extractProperNounHints(
        cls, rough_text: str, max_terms: int = MAX_PROPER_NOUN_HINTS
    ) -> List[str]:
        """Extract deduplicated capitalized proper-noun hints from rough text."""
        cleaned = str(rough_text or "").replace("\x60", "")
        cleaned = re.sub(
            r"\bWade\s+Martin\s+Holst\b", "Wade Holst", cleaned, flags=re.IGNORECASE
        )
        cleaned = re.sub(
            r"\bPaige\s+Fletcher\b", "Paige Holst", cleaned, flags=re.IGNORECASE
        )
        hints: List[str] = []
        seen_low: set[str] = set()
        for match in cls._PROPER_NOUN_RE.finditer(cleaned):
            phrase = " ".join(match.group(1).split()).strip(" .,-")
            if len(phrase) < 3 or phrase in cls._COMMON_STOP_WORDS:
                continue
            words = phrase.split()
            if len(words) == 1 and words[0] in cls._COMMON_STOP_WORDS:
                continue
            low = phrase.lower()
            if low not in seen_low:
                seen_low.add(low)
                hints.append(phrase)
                if len(hints) >= max_terms:
                    break
        return hints

    @classmethod
    def cleanUtteranceLine(cls, raw_line: str) -> str:
        """Clean bold speaker markup and backticks from one utterance line."""
        text = " ".join(str(raw_line or "").replace("\x60", "").split()).strip()
        m_turn = cls._DIARIZED_TURN_RE.match(text)
        if m_turn:
            stamp = f"[{m_turn.group(1)}]"
            raw_spk = m_turn.group(2) if m_turn.group(2) is not None else m_turn.group(3)
            spk = " ".join(str(raw_spk or "").replace("*", "").split()).strip(" :")
            speech = m_turn.group(4).strip()
            return f"{stamp} {spk}: {speech}"
        return text.replace("**", "")

    @classmethod
    def extractPreviousCarry(
        cls,
        prev_md_path: Optional[Path],
        max_lines: int = CARRY_LINE_COUNT,
    ) -> Dict[str, Any]:
        """Extract established speaker roster and trailing lines from part k-1."""
        if prev_md_path is None or not Path(prev_md_path).is_file():
            return {"speakers": [], "tail_lines": []}
        raw_lines = (
            Path(prev_md_path)
            .read_text(encoding="utf-8", errors="replace")
            .splitlines()
        )
        speakers: List[str] = []
        diarized: List[str] = []
        for raw in raw_lines:
            clean = raw.replace("\x60", "").strip()
            if not clean or clean.startswith("#"):
                continue
            m = cls._DIARIZED_TURN_RE.match(clean)
            if m:
                raw_spk = m.group(2) if m.group(2) is not None else m.group(3)
                spk = " ".join(str(raw_spk or "").replace("*", "").split()).strip(" :")
                if spk and spk not in speakers:
                    speakers.append(spk)
                diarized.append(clean)
            elif clean.startswith("["):
                diarized.append(clean)
        cap = max(1, int(max_lines))
        return {"speakers": speakers, "tail_lines": diarized[-cap:]}

    @classmethod
    def selectCarryUtterances(
        cls,
        tail_lines: Sequence[str],
        max_utterances: int = MAX_CARRY_UTTERANCES,
        max_total_chars: int = 720,
    ) -> List[str]:
        """Select final 2-3 complete utterances without mid-word slicing."""
        cleaned = [
            cls.cleanUtteranceLine(ln)
            for ln in tail_lines
            if cls.cleanUtteranceLine(ln)
        ]
        if not cleaned:
            return []
        cap = max(1, min(3, int(max_utterances)))
        window = list(cleaned[-cap:])
        while len(window) > 2 and sum(len(x) for x in window) > max_total_chars:
            window.pop(0)
        if len(window) > 1 and sum(len(x) for x in window) > max_total_chars * 2:
            window = window[-1:]
        return window

    @classmethod
    def loadTemplateSection(
        cls, section_title: str, projects_root: Optional[Path] = None
    ) -> str:
        """Load one ATX section from audio/data/chunk_prompt_templates.md."""
        raw = ""
        if projects_root is not None:
            root_p = Path(projects_root).expanduser().resolve()
            cand_tpl = root_p / cls.TEMPLATE_REL_PATH
            cand_legacy = (
                root_p / "config" / "prompts" / f"{cls.LEGACY_PROMPT_NAME}.md"
            )
            if cand_tpl.is_file():
                raw = cand_tpl.read_text(encoding="utf-8", errors="replace")
            elif cand_legacy.is_file():
                raw = cand_legacy.read_text(encoding="utf-8", errors="replace")
        if not raw:
            pkg_tpl = (
                Path(__file__).resolve().parents[5]
                / "data"
                / "chunk_prompt_templates.md"
            )
            if pkg_tpl.is_file():
                raw = pkg_tpl.read_text(encoding="utf-8", errors="replace")
            else:
                raw = workspace.PromptLoader().readPromptTemplate(
                    cls.LEGACY_PROMPT_NAME
                )
        pattern = (
            rf"^##[ \t]+{re.escape(section_title)}[ \t]*\n"
            r"([\s\S]*?)(?=^##[ \t]+|\Z)"
        )
        match = re.search(pattern, raw, re.MULTILINE)
        return (match.group(1) if match else raw).strip()

    @classmethod
    def formatScheduleSection(
        cls,
        chunks: Sequence[Mapping[str, Any]],
        rest_flags: Mapping[int, bool],
        carries: Mapping[int, Mapping[str, Any]],
    ) -> List[str]:
        """Format per-chunk clip playback checkpoints and clean carry lines."""
        out: List[str] = [
            "",
            "## Chunk Schedule & Natural Clip Playback Checkpoints",
            "",
        ]
        for c_meta in chunks:
            p_idx = int(c_meta["part_index"])
            tot = int(c_meta["total_parts"])
            s_sec = float(c_meta["start_sec"])
            e_sec = float(c_meta["end_sec"])
            dur_val = c_meta.get("duration_sec")
            pts = " -> ".join(
                cls.computeClipCheckpoints(s_sec, e_sec, duration_sec=dur_val)
            )
            m_start = ChunkTimestampNormalizer.formatTimestamp(s_sec)
            m_end = ChunkTimestampNormalizer.formatTimestamp(e_sec)
            rest_tag = (
                " | restaurant_suppress=FOREGROUND_ONLY"
                if rest_flags.get(p_idx)
                else ""
            )
            out.append(
                f"- Part {p_idx:02d}/{tot:02d}: {c_meta['filename']} -> "
                f"{c_meta['md_filename']} | Master Window: {m_start}..{m_end} | "
                f"Clip Checkpoints: {pts}{rest_tag}"
            )
            carry = carries.get(p_idx) or {}
            speakers = list(carry.get("speakers") or ())
            if speakers:
                out.append(
                    f"  - Pre-verified Speakers from Part {p_idx - 1:02d}: "
                    f"{', '.join(speakers)}"
                )
            for utt in cls.selectCarryUtterances(carry.get("tail_lines") or ()):
                out.append(f"  - Tail Part {p_idx - 1:02d}: {utt}")
        return out

    @classmethod
    def renderWaveBrief(
        cls,
        item_name: str,
        context_text: str,
        vocab_list: Sequence[str],
        primer_text: str,
        noun_hints: Sequence[str],
        schedule_lines: Sequence[str],
        any_restaurant: bool = False,
        context_pack_name: str = "",
        projects_root: Optional[Path] = None,
    ) -> str:
        """Render zero-backtick wave brief referencing context_pack_name."""
        pack_lbl = context_pack_name or cls.formatContextPackName(item_name)
        extras: List[str] = []
        if any_restaurant:
            extras.append(
                "- **Foreground Restaurant Filtering Law:** restaurant_suppress "
                "is active; transcribe ONLY foreground table participants and "
                "ignore background dining-room chatter, clatter, music, and "
                "distant tables."
            )
        extras.extend(["", "## Item Context (context.md)", "", context_text])
        if vocab_list:
            extras.extend([
                "",
                "## Project Spelling & Vocabulary Primer",
                "",
                ", ".join(list(vocab_list)[:60]),
            ])
        if primer_text:
            extras.extend([
                "",
                "## Project Entity Primer",
                "",
                str(primer_text)[:12000],
            ])
        if noun_hints:
            extras.extend([
                "",
                "## Recorder Rough Proper-Noun Spelling Hints",
                "",
                ", ".join(noun_hints),
            ])
        extras.extend(schedule_lines)
        sec_tpl = cls.loadTemplateSection("Wave Brief", projects_root=projects_root)
        rendered = workspace.PromptLoader.hydrateTemplate(
            sec_tpl,
            variables={
                "ITEM_NAME": item_name,
                "CONTEXT_PACK_NAME": pack_lbl,
                "EXTRA_WAVE_SECTIONS": "\n".join(extras),
            },
        )
        return rendered.replace("\x60", "").rstrip() + "\n"

    @classmethod
    def _buildCarryBlock(
        cls, p_idx: int, prev_carry: Optional[Mapping[str, Any]]
    ) -> tuple[str, List[str], List[str]]:
        """Format previous-chunk speaker roster and trailing utterance block."""
        if p_idx <= 1:
            return "", [], []
        carry = prev_carry or {}
        spks = [
            str(s).replace("\x60", "").replace("*", "").strip(" :")
            for s in (carry.get("speakers") or ())
            if str(s).strip()
        ]
        utterances = cls.selectCarryUtterances(carry.get("tail_lines") or ())
        carry_lines: List[str] = []
        if spks:
            carry_lines.append(
                f"- **Established Speakers (Part {p_idx - 1}):** "
                f"{', '.join(spks[:8])}"
            )
        if utterances:
            joined_utt = "\n  ".join(utterances)
            carry_lines.append(
                f"- **Previous Chunk Final Utterances (Part {p_idx - 1}, "
                f"continue seamlessly without repeating):**\n  {joined_utt}"
            )
        else:
            carry_lines.append(
                "- **Continuity:** Carry forward the verified speaker "
                "roster and continue seamlessly after the final utterances "
                f"of part {p_idx - 1}."
            )
        return ("\n" + "\n".join(carry_lines)) if carry_lines else "", spks, utterances

    @classmethod
    def buildChunkPrompt(
        cls,
        chunk_meta: Mapping[str, Any],
        target_md_rel: str,
        restaurant_active: bool = False,
        prev_carry: Optional[Mapping[str, Any]] = None,
        context_pack_name: str = "ax_ctx_context.txt",
        gear: str = "MED",
        projects_root: Optional[Path] = None,
        model: Optional[str] = "4 Neon",
    ) -> str:
        """Render structured multi-line [00:00] chunk batch prompt."""
        p_idx, total = int(chunk_meta["part_index"]), int(chunk_meta["total_parts"])
        m4a_name = str(chunk_meta["filename"])
        pts = ", ".join(
            cls.computeClipCheckpoints(
                float(chunk_meta["start_sec"]),
                float(chunk_meta["end_sec"]),
                duration_sec=chunk_meta.get("duration_sec"),
            )
        )
        eff_model = cls.normalizeModelOption(model, default_model="4 Neon")
        slash_hdr = cls.formatSlashHeader(eff_model, gear=gear)
        gear_clean = str(gear or "").strip().upper()
        gear_prefix = (
            ""
            if slash_hdr
            else (f"[{gear_clean}] " if gear_clean and gear_clean != "NONE" else "")
        )
        pack_lbl = str(context_pack_name or "ax_ctx_context.txt").strip()
        rest_line = (
            "\n- **Acoustic Filter:** Restaurant suppress active; transcribe "
            "foreground table speakers only and ignore background dining-room "
            "chatter."
            if restaurant_active
            else ""
        )
        prev_block, spks, utterances = cls._buildCarryBlock(p_idx, prev_carry)
        sec_tpl = cls.loadTemplateSection(
            "Chunk Batch Prompt", projects_root=projects_root
        )
        rendered = workspace.PromptLoader.hydrateTemplate(
            sec_tpl,
            variables={
                "GEAR_PREFIX": gear_prefix,
                "PART_LABEL": f"{m4a_name} (part {p_idx}/{total})",
                "CONTEXT_PACK_NAME": pack_lbl,
                "TARGET_MD_REL": target_md_rel,
                "CHECKPOINTS_LINE": pts,
                "RESTAURANT_LINE": rest_line,
                "PREV_CARRY_BLOCK": prev_block,
                "RESTAURANT_CLAUSE": rest_line.replace("\n- ", " "),
                "SPEAKER_CONTEXT_CLAUSE": (
                    f" Keep roster ({', '.join(spks[:5])})." if spks else ""
                ),
                "PREV_CARRY_CLAUSE": (
                    "\n" + "\n".join(utterances) if utterances else ""
                ),
            },
        )
        clean_lines = [
            ln.rstrip().replace("\x60", "").replace('"', "'")
            for ln in rendered.splitlines()
            if ln.strip()
        ]
        if slash_hdr:
            clean_lines.insert(0, slash_hdr)
        return "\n".join(clean_lines)[: cls.MAX_PROMPT_CHARS]
