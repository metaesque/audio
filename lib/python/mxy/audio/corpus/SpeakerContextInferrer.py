"""Candidate speaker hint extraction and 2-person auto-context inference."""

import json
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_LIB_PYTHON = Path(__file__).resolve().parents[3]
_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
for _cand in (_COMMON_LIB, _LIB_PYTHON):
    if _cand.is_dir() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

from mxy.audio import core  # AudioxProjectConfig, AudioxWorkspacePaths  # noqa: E402


class SpeakerContextInferrer:
    """Extracts candidate speaker hints and infers 2-person speaker mappings."""

    DEFAULT_PROJECT: str = "hcip"
    _DATE_PREFIX_RE = re.compile(r"^\d{8}(?:-\d{4})?[-_]*")
    _CAMEL_SPLIT_RE = re.compile(r"(?<=[a-z])(?=[A-Z])")
    _PARTICIPANT_LINE_RE = re.compile(
        r"^(?:candidate\s+|verified\s+|primary\s+|secondary\s+)?"
        r"(?:participants?|speakers?)\s*:\s*(.+)$",
        re.IGNORECASE,
    )
    _BOLD_SPAN_RE = re.compile(r"\*\*([A-Z][^*\n]{1,48}?)\*\*")
    _TWO_WORD_NAME_RE = re.compile(
        r"\b(?:Dr\.\s+)?([A-Z][a-z]{1,20}(?:\s+[A-Z][a-z]{1,20}){1,2})\b"
    )
    _SLUG_ALIASES: Mapping[str, Tuple[str, ...]] = {
        "bros": ("Wade Holst", "Todd Holst"),
        "holstdiscussion": ("Wade Holst", "Todd Holst"),
    }
    _NON_PERSON_TOKENS = frozenset(
        {
            "acoustic", "adfarm", "adfarmpr", "aer", "alberta", "attended", "audio",
            "baby", "bingo", "bmo", "brookline", "brooklinepr", "calgary", "candidate",
            "center", "compute", "confirm", "confirmed", "context", "corp", "country",
            "data", "december", "dell", "dinner", "discussion", "dsx", "eau", "energy",
            "estates", "exploration", "family", "follow", "generators", "grant",
            "hays", "hays75", "hcip", "hip", "inc", "initial", "innovation", "joey",
            "lake", "land", "lethbridge", "live", "long", "ltd", "lunch", "master",
            "maxwell", "md", "meeting", "meetings", "metaxy", "mnp", "mountain",
            "notes", "november", "pacific", "park", "part", "participant",
            "participants", "permissions", "phone", "pod", "power", "primary",
            "profile", "project", "recap", "recording", "regulator", "research",
            "river", "rule", "rules", "school", "secondary", "shower", "simmson",
            "site", "southern", "speaker", "speakers", "studio", "symposium",
            "systems", "taber", "team", "technologies", "time", "tour", "transcript",
            "transcription", "travers", "unknown", "verbatim", "view", "voice",
            "walk", "zone",
        }
    )
    _GROUP_SLUG_TOKENS = frozenset(
        {
            "adfarm", "adfarmpr", "aer", "baby", "bingo", "bmo", "brookline",
            "brooklinepr", "corp", "dell", "dinner", "dsx", "family", "generators",
            "group", "hays75", "inc", "ltd", "mnp", "panel", "party",
            "permissions", "pr", "school", "shower", "symposium", "team",
        }
    )

    def __init__(
        self,
        paths: Optional[core.AudioxWorkspacePaths] = None,
        auditor: Optional[Any] = None,
    ) -> None:
        """Bind AudioxWorkspacePaths and optional sibling SpeakerAuditor."""
        self.paths = paths or core.AudioxWorkspacePaths()
        self._auditor_inst = auditor

    @staticmethod
    def _auditorCls() -> Any:
        """Lazily resolve sibling SpeakerAuditor without top-level cycle."""
        from .SpeakerAuditor import SpeakerAuditor  # noqa: PLC0415

        return SpeakerAuditor

    def _getAuditor(self) -> Any:
        """Return bound SpeakerAuditor instance or lazily create one."""
        if self._auditor_inst is None:
            self._auditor_inst = self._auditorCls()(paths=self.paths)
        return self._auditor_inst

    @classmethod
    def isCandidatePerson(cls, candidate: str) -> bool:
        """Return True when candidate looks like a person name rather than noise."""
        aud = cls._auditorCls()
        clean = aud.canonicalizeName(candidate)
        if not clean or aud.isUnknownSpeaker(clean):
            return False
        if any(ch.isdigit() for ch in clean) or len(clean) > 44:
            return False
        words = [w.strip(".,()") for w in clean.split() if w.strip(".,()")]
        if not (1 <= len(words) <= 4):
            return False
        for word in words:
            bare = word.rstrip(".")
            if bare.lower() == "dr":
                continue
            if not bare[0].isupper() or (len(bare) >= 2 and bare.isupper()):
                return False
            if bare.lower() in cls._NON_PERSON_TOKENS and bare != "Speaker":
                return False
        return not (len(words) == 1 and words[0].lower() in cls._NON_PERSON_TOKENS)

    @classmethod
    def extractSlugCandidates(
        cls, folder_name: str, project_roster: Sequence[str]
    ) -> List[str]:
        """Extract candidate speaker names from an item folder slug."""
        aud = cls._auditorCls()
        tail = cls._DATE_PREFIX_RE.sub("", str(folder_name or "").strip())
        if not tail:
            return []
        low_compact = re.sub(r"[^a-z0-9]", "", tail.lower())
        if low_compact in cls._SLUG_ALIASES:
            return list(cls._SLUG_ALIASES[low_compact])
        out: List[str] = []
        singles: List[str] = []
        for seg in (p for p in re.split(r"[-_]+", tail) if p):
            if seg.lower() in cls._SLUG_ALIASES:
                out.extend(n for n in cls._SLUG_ALIASES[seg.lower()] if n not in out)
                continue
            if seg.startswith("w") and len(seg) > 2 and seg[1].isupper():
                seg = seg[1:]
            kept = [
                w
                for w in cls._CAMEL_SPLIT_RE.sub(" ", seg).split()
                if not any(c.isdigit() for c in w)
                and (w == "Speaker" or w.lower() not in cls._NON_PERSON_TOKENS)
            ]
            if len(kept) >= 2:
                cand = aud.canonicalizeName(" ".join(kept))
                if cls.isCandidatePerson(cand) and cand not in out:
                    out.append(cand)
            elif len(kept) == 1:
                singles.append(kept[0])
        if len(singles) >= 2:
            joined = aud.canonicalizeName(" ".join(singles[:3]))
            if cls.isCandidatePerson(joined) and joined not in out:
                out.append(joined)
        elif len(singles) == 1:
            low = singles[0].lower()
            hits = [r for r in project_roster if r.split()[0].lower() == low]
            cand = hits[0] if len(hits) == 1 else singles[0]
            if cls.isCandidatePerson(cand) and cand not in out:
                out.append(cand)
        return out

    @classmethod
    def extractMarkdownCandidates(
        cls, markdown_text: str, project_roster: Sequence[str]
    ) -> List[str]:
        """Extract candidate speaker names from context.md or proposed notes."""
        if not markdown_text.strip():
            return []
        aud = cls._auditorCls()
        found: List[str] = []

        def _add(raw_val: str) -> None:
            norm = aud.canonicalizeName(raw_val)
            if norm.upper() == "TBD" or not cls.isCandidatePerson(norm):
                return
            if " " not in norm:
                hits = [r for r in project_roster if r.split()[0].lower() == norm.lower()]
                if len(hits) == 1:
                    norm = hits[0]
            if norm not in found:
                found.append(norm)

        for raw_line in markdown_text.splitlines():
            clean_ln = raw_line.strip().lstrip("-*+").replace("**", "").strip()
            m_part = cls._PARTICIPANT_LINE_RE.match(clean_ln)
            if m_part:
                rhs = re.sub(r"\([^()\n]*\)", "", m_part.group(1))
                for piece in re.split(r"[,;&]|\band\b|\bfrom\b|\bincluding\b", rhs):
                    _add(piece)
            for m_bold in cls._BOLD_SPAN_RE.finditer(raw_line):
                span = m_bold.group(1).strip(" :-").split(":", 1)[0].strip()
                _add(span.split(" - ", 1)[-1].strip())
            for m_two in cls._TWO_WORD_NAME_RE.finditer(raw_line):
                _add(m_two.group(1))
        low_text = markdown_text.lower()
        for person in project_roster:
            if re.search(rf"\b{re.escape(person.lower())}\b", low_text):
                _add(person)
        return found

    def loadProjectRoster(self, project_name: str, audiox_root: Path) -> List[str]:
        """Load canonical participant names from audiox_project.json defaults."""
        aud = self._auditorCls()
        cfg = core.AudioxProjectConfig.loadProjectConfig(
            self.paths, project_name=project_name, audio_root=audiox_root
        )
        sources: List[Any] = [cfg, cfg.get("defaults")]
        raw_p = audiox_root / "audiox_project.json"
        if raw_p.is_file():
            try:
                raw_cfg = json.loads(raw_p.read_text(encoding="utf-8"))
                if isinstance(raw_cfg, Mapping):
                    sources.extend([raw_cfg, raw_cfg.get("defaults")])
            except (OSError, ValueError):
                pass
        roster: List[str] = []
        for src in sources:
            if not isinstance(src, Mapping):
                continue
            for key in ("primarySpeakers", "secondarySpeakers"):
                for tok in str(src.get(key) or "").split(","):
                    cand = aud.canonicalizeName(tok)
                    if self.isCandidatePerson(cand) and cand not in roster:
                        roster.append(cand)
            for vocab in src.get("domainVocab") or ():
                cand = aud.canonicalizeName(str(vocab))
                if " " in cand and self.isCandidatePerson(cand) and cand not in roster:
                    roster.append(cand)
        return roster

    def extractCandidateHints(
        self,
        item_dir: Path,
        project_name: str = DEFAULT_PROJECT,
        audiox_root: Optional[Path] = None,
        known_speakers: Sequence[str] = (),
    ) -> Dict[str, Any]:
        """Collect candidate speaker hints from slug, context, and proposed md."""
        resolved = Path(item_dir).expanduser().resolve()
        ax_root = (
            Path(audiox_root).expanduser().resolve()
            if audiox_root is not None
            else self.paths.defaultAudioxRoot(project_name)
        )
        roster = self.loadProjectRoster(project_name, ax_root)
        slug_hints = self.extractSlugCandidates(resolved.name, roster)
        ctx_p, prop_p = resolved / "context.md", resolved / "context.proposed.md"
        ctx_hints = self.extractMarkdownCandidates(
            ctx_p.read_text(encoding="utf-8", errors="replace") if ctx_p.is_file() else "",
            roster,
        )
        prop_hints = self.extractMarkdownCandidates(
            prop_p.read_text(encoding="utf-8", errors="replace") if prop_p.is_file() else "",
            roster,
        )
        combined = list(dict.fromkeys([*ctx_hints, *prop_hints, *slug_hints]))
        known_low = {s.lower() for s in known_speakers}
        unmatched = [
            n
            for n in combined
            if n.lower() not in known_low
            and not any(
                " " not in n and k.split()[0].lower() == n.lower()
                for k in known_speakers
            )
        ]
        return {
            "slug_hints": slug_hints,
            "context_hints": ctx_hints,
            "proposed_hints": prop_hints,
            "all_hints": combined,
            "unmatched_hints": unmatched,
        }

    @classmethod
    def samePerson(cls, left: str, right: str) -> bool:
        """Return True when two speaker labels refer to the same person."""
        aud = cls._auditorCls()
        wa = [w for w in aud.canonicalizeName(left).lower().split() if w not in ("dr", "dr.")]
        wb = [w for w in aud.canonicalizeName(right).lower().split() if w not in ("dr", "dr.")]
        if not wa or not wb:
            return False
        if wa == wb or (min(len(wa), len(wb)) == 1 and wa[0] == wb[0]):
            return True
        return len(wa) >= 2 and len(wb) >= 2 and wa[0] == wb[0] and wa[-1] == wb[-1]

    def _dedupRosterNames(
        self, names: Sequence[str], roster: Sequence[str]
    ) -> List[str]:
        """Canonicalize and deduplicate candidate names against roster."""
        aud = self._auditorCls()
        acc: List[str] = []
        for raw_n in names:
            nm = aud.canonicalizeName(raw_n)
            if nm.upper() == "TBD" or not self.isCandidatePerson(nm):
                continue
            hits = [r for r in roster if self.samePerson(nm, r)]
            cn = hits[0] if len(hits) == 1 else nm
            if not any(self.samePerson(cn, x) for x in acc):
                acc.append(cn)
        return acc

    def _resolveTwoPersonRoster(
        self, item_dir: Path, project_name: str, ax_root: Path
    ) -> Tuple[List[str], str]:
        """Infer an unambiguous 2-person roster from context.md or slug."""
        aud = self._auditorCls()
        cfg = core.AudioxProjectConfig.loadProjectConfig(
            self.paths, project_name=project_name, audio_root=ax_root
        )
        prim = str((cfg.get("defaults") or {}).get("primarySpeakers") or "")
        host = next(
            (aud.canonicalizeName(t) for t in prim.split(",") if self.isCandidatePerson(t)),
            "Wade Holst",
        )
        roster = self.loadProjectRoster(project_name, ax_root)
        ctx_p = item_dir / "context.md"
        if ctx_p.is_file() and not ctx_p.is_symlink():
            ctx_txt = ctx_p.read_text(encoding="utf-8", errors="replace")
            explicit: List[str] = []
            for ln in ctx_txt.splitlines():
                m_p = self._PARTICIPANT_LINE_RE.match(
                    ln.strip().lstrip("-*+").replace("**", "").strip()
                )
                if m_p:
                    rhs = re.sub(r"\([^()\n]*\)", "", m_p.group(1))
                    explicit.extend(re.split(r"[,;&]|\band\b|\bfrom\b|\bincluding\b", rhs))
            exp = self._dedupRosterNames(explicit, roster)
            if len(exp) >= 3:
                return [], "multi_party_context"
            if len(exp) == 2:
                return exp, "context_participants"
            if len(exp) == 1 and not self.samePerson(exp[0], host):
                return [host, exp[0]], "context_participants"
            prose = self._dedupRosterNames(
                self.extractMarkdownCandidates(ctx_txt, roster), roster
            )
            if len(prose) >= 3:
                return [], "multi_party_context"
            if len(prose) == 2:
                return prose, "context_prose"
        if not self._DATE_PREFIX_RE.match(item_dir.name):
            return [], "missing_date_slug"
        tail = self._DATE_PREFIX_RE.sub("", item_dir.name)
        raw_toks = {
            w.lower()
            for seg in re.split(r"[-_]+", tail)
            if seg
            for w in self._CAMEL_SPLIT_RE.sub(" ", seg).split()
        }
        if raw_toks & self._GROUP_SLUG_TOKENS:
            return [], "group_or_org_slug"
        slug_n = self._dedupRosterNames(
            self.extractSlugCandidates(item_dir.name, roster), roster
        )
        if len(slug_n) == 2:
            if any(self.samePerson(n, host) for n in slug_n):
                return slug_n, "slug_pair"
            return [], "multi_guest_slug"
        if len(slug_n) == 1 and not self.samePerson(slug_n[0], host):
            return [host, slug_n[0]], "slug_guest"
        return [], "multi_guest_slug" if len(slug_n) > 2 else "insufficient_hints"

    @classmethod
    def inferTwoUnknownOrder(
        cls,
        turns: Sequence[Mapping[str, Any]],
        unk_labels: Sequence[str],
        pair: Sequence[str],
    ) -> Dict[str, str]:
        """Disambiguate 2 unknown labels via intro or vocative turn cues."""
        w0 = [w for w in pair[0].lower().split() if w not in ("dr", "dr.")]
        w1 = [w for w in pair[1].lower().split() if w not in ("dr", "dr.")]
        if not w0 or not w1 or w0[0] == w1[0]:
            return {}
        u0, u1 = unk_labels[0], unk_labels[1]
        scores = [0, 0]
        for turn in turns:
            spk, txt = str(turn["speaker"]), str(turn["text"]).lower()
            if spk not in (u0, u1):
                continue
            is_u0 = spk == u0
            for idx, fn in enumerate((w0[0], w1[0])):
                esc = re.escape(fn)
                if re.search(rf"\b(?:i'm|i am|this is|my name is)\s+{esc}\b", txt):
                    scores[0 if (is_u0 == (idx == 0)) else 1] += 2
                elif re.search(
                    rf"(?:\b(?:hi|hey|hello|thanks|thank you|okay|so),?\s+{esc}\b"
                    rf"|,\s*{esc}[.?!])",
                    txt,
                ):
                    scores[1 if (is_u0 == (idx == 0)) else 0] += 1
        if scores[0] > 0 and scores[1] == 0:
            return {u0: pair[0], u1: pair[1]}
        if scores[1] > 0 and scores[0] == 0:
            return {u0: pair[1], u1: pair[0]}
        return {}

    def inferAutoContextItem(
        self,
        item_dir: Path,
        collection: str = "",
        project_name: str = DEFAULT_PROJECT,
        audiox_root: Optional[Path] = None,
        inspected: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Infer Old to New speaker map for an unambiguous 2-person item."""
        aud = self._getAuditor()
        resolved = Path(item_dir).expanduser().resolve()
        ax_root = (
            Path(audiox_root).expanduser().resolve()
            if audiox_root is not None
            else self.paths.defaultAudioxRoot(project_name)
        )
        rec = inspected or aud.inspectItem(
            resolved, collection, project_name, ax_root, sample_limit=0
        )
        known = list(rec["known_speakers"])
        unk = [str(u["label"]) for u in rec["unknown_speakers"]]
        base: Dict[str, Any] = {
            "collection": rec["collection"],
            "item_name": rec["item_name"],
            "item_dir_rel": rec["item_dir_rel"],
            "known_speakers": known,
            "unknown_labels": unk,
            "expected_pair": [],
            "source": "",
            "speaker_map": {},
            "map_specs": [],
        }
        if not rec["has_transcript_md"]:
            return {**base, "status": "skipped", "reason": "no_transcript"}
        if not unk:
            return {**base, "status": "clean", "reason": "no_unknown_speakers"}
        if len(known) + len(unk) > 2:
            return {**base, "status": "skipped", "reason": "more_than_two_active_speakers"}
        pair, source = self._resolveTwoPersonRoster(resolved, project_name, ax_root)
        base.update({"expected_pair": pair, "source": source})
        if len(pair) != 2:
            return {**base, "status": "skipped", "reason": source}
        if len(known) == 1 and len(unk) == 1:
            rem = [p for p in pair if not self.samePerson(p, known[0])]
            if len(rem) != 1:
                return {**base, "status": "skipped", "reason": "known_speaker_not_in_pair"}
            mapping = {unk[0]: rem[0]}
        elif len(known) == 0 and len(unk) == 2:
            raw_md = (resolved / "transcript.md").read_text(
                encoding="utf-8", errors="replace"
            )
            mapping = self.inferTwoUnknownOrder(
                aud.parseTranscriptTurns(raw_md), unk, pair
            )
            if not mapping:
                return {**base, "status": "skipped", "reason": "ambiguous_two_unknown_order"}
            source = f"{source}+turn_cues"
        else:
            return {**base, "status": "skipped", "reason": "single_unknown_without_anchor"}
        specs = [f"{resolved.name}:{old}={new}" for old, new in mapping.items()]
        return {
            **base,
            "status": "proposed",
            "reason": "resolved",
            "source": source,
            "speaker_map": mapping,
            "map_specs": specs,
        }

    def proposeAutoContextMappings(
        self,
        project_name: str = DEFAULT_PROJECT,
        collections: Optional[Sequence[str]] = None,
        audiox_root: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Propose unambiguous 2-person speaker maps across collections."""
        aud = self._getAuditor()
        ax_root = (
            Path(audiox_root).expanduser().resolve()
            if audiox_root is not None
            else self.paths.defaultAudioxRoot(project_name)
        )
        rep = aud.auditCollections(
            project_name=project_name,
            collections=collections,
            audiox_root=ax_root,
            sample_limit=0,
        )
        proposed: List[Dict[str, Any]] = []
        skipped: List[Dict[str, Any]] = []
        map_specs: List[str] = []
        for item in rep["flagged_items"]:
            item_p = self.paths.projects_root / str(item["item_dir_rel"])
            res = self.inferAutoContextItem(
                item_p, item["collection"], project_name, ax_root, inspected=item
            )
            if res["status"] == "proposed":
                proposed.append(res)
                map_specs.extend(res["map_specs"])
            else:
                skipped.append(res)
        return {
            "schema_version": 1,
            "project": project_name,
            "collections": rep["collections"],
            "excluded_count": rep["excluded_count"],
            "proposed_item_count": len(proposed),
            "skipped_item_count": len(skipped),
            "clean_item_count": rep["clean_item_count"],
            "map_specs": map_specs,
            "proposed_items": proposed,
            "skipped_items": skipped,
        }
