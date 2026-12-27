"""Consolidated 1-file speaker triage dossier exporter and batch map applier."""

import json
from pathlib import Path
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from mxy.audio import core  # AudioxWorkspacePaths
from mxy.core import workspace  # AtomicFileWriter

from .ReadinessAuditor import ReadinessAuditor
from .SpeakerAuditor import SpeakerAuditor
from .SpeakerPatcher import SpeakerPatcher


class SpeakerTriage:
    """Exports consolidated SPEAKER_TRIAGE.md/JSON dossiers and applies maps."""

    TRIAGE_MD_NAME: str = "SPEAKER_TRIAGE.md"
    RESOLUTIONS_JSON_NAME: str = "speaker_resolutions.json"
    DEFAULT_SAMPLE_LIMIT: int = 3
    MAX_EXCERPT_CHARS: int = 180

    METADATA_NOISE_PHRASES: frozenset[str] = frozenset(
        {
            "acoustic profile",
            "action items",
            "attended",
            "attendees",
            "audio profile",
            "background",
            "candidate participants",
            "confirm",
            "confirmed",
            "context",
            "date",
            "diarization",
            "duration",
            "location",
            "meeting context",
            "meeting notes",
            "notes",
            "notes summary",
            "overview",
            "participants",
            "primary speakers",
            "profile",
            "recording",
            "recording date",
            "rules",
            "speaker notes",
            "speakers",
            "status",
            "summary",
            "title",
            "topic",
            "topics",
            "transcript",
            "transcription rule",
            "transcription rules",
            "verified speakers",
        }
    )

    _BULLET_SPEAKER_RE = re.compile(
        r"^\s*[-*]\s*(?:\*\*)?"
        r"(?:Candidate\s+Participants|Verified\s+Speakers|Primary\s+Speakers"
        r"|Participants|Attendees|Speakers)"
        r"\s*:?(?:\*\*)?\s*:?\s*(.+?)\s*$",
        re.IGNORECASE,
    )
    _SPLIT_NAME_RE = re.compile(r"\s*(?:,|;|/|\band\b)\s*", re.IGNORECASE)
    _PAREN_NOTE_RE = re.compile(r"\s*\([^)]*\)")

    def __init__(
        self,
        paths: Optional[core.AudioxWorkspacePaths] = None,
        auditor: Optional[SpeakerAuditor] = None,
        patcher: Optional[SpeakerPatcher] = None,
    ) -> None:
        """Bind AudioxWorkspacePaths, SpeakerAuditor, and SpeakerPatcher."""
        self.paths = paths or core.AudioxWorkspacePaths(
            domain_project=SpeakerAuditor.DEFAULT_PROJECT
        )
        self.auditor = auditor or SpeakerAuditor(paths=self.paths)
        self.patcher = patcher or SpeakerPatcher(
            paths=self.paths, auditor=self.auditor
        )

    @classmethod
    def isMetadataNoise(cls, raw_name: str) -> bool:
        """Return True when raw_name is a non-person heading or placeholder."""
        cleaned = str(raw_name or "").replace("\x60", "").replace("*", "")
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" :-_#")
        if not cleaned or len(cleaned) < 2 or len(cleaned) > 48:
            return True
        low = cleaned.lower()
        if low in cls.METADATA_NOISE_PHRASES:
            return True
        if any(
            low.startswith(p + " ") or low.endswith(" " + p)
            for p in (
                "acoustic",
                "transcription",
                "confirmed",
                "confirm",
                "attended",
                "profile",
                "rule",
                "rules",
                "section",
                "notes",
                "context",
            )
        ):
            return True
        if len(cleaned.split()) > 4 or any(ch.isdigit() for ch in cleaned):
            return True
        return SpeakerAuditor.isUnknownSpeaker(cleaned)

    @classmethod
    def filterCandidateNames(cls, candidates: Sequence[str]) -> List[str]:
        """Canonicalize, filter metadata noise, and dedupe candidate names."""
        out: List[str] = []
        seen: set[str] = set()
        for raw in candidates:
            canon = SpeakerAuditor.canonicalizeName(str(raw or ""))
            canon = cls._PAREN_NOTE_RE.sub("", canon).strip(" ,;:-")
            if cls.isMetadataNoise(canon):
                continue
            key = canon.lower()
            if key not in seen:
                seen.add(key)
                out.append(canon)
        return out

    @classmethod
    def extractContextCandidates(cls, context_text: str) -> List[str]:
        """Parse explicit participant/speaker bullets from context.md text."""
        raw_names: List[str] = []
        in_fence = False
        for line in str(context_text or "").splitlines():
            stripped = line.strip()
            if stripped.startswith(("\x60\x60\x60", "~~~")):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            m = cls._BULLET_SPEAKER_RE.match(line)
            if not m:
                continue
            val = m.group(1).replace("**", "").replace("\x60", "").strip()
            for part in cls._SPLIT_NAME_RE.split(val):
                piece = part.strip(" .:-")
                if piece:
                    raw_names.append(piece)
        return cls.filterCandidateNames(raw_names)

    @classmethod
    def _collectItemCandidates(
        cls, item_dir: Path, audited_item: Mapping[str, Any]
    ) -> List[str]:
        """Merge filtered context.md participants with audited roster hints."""
        ctx_p = item_dir / "context.md"
        ctx_txt = (
            ctx_p.read_text(encoding="utf-8", errors="replace")
            if ctx_p.is_file()
            else ""
        )
        ctx_names = cls.extractContextCandidates(ctx_txt)
        hints = audited_item.get("candidate_hints") or {}
        raw_pool = [
            *ctx_names,
            *list(hints.get("unmatched_hints") or ()),
            *list(hints.get("all_hints") or ()),
        ]
        return cls.filterCandidateNames(raw_pool)

    @classmethod
    def _loadExistingResolutions(
        cls, json_path: Path
    ) -> Dict[Tuple[str, str], str]:
        """Read non-empty resolved_name values from an existing JSON map."""
        if not json_path.is_file():
            return {}
        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        preserved: Dict[Tuple[str, str], str] = {}
        items = data.get("items") if isinstance(data, Mapping) else None
        if isinstance(items, list):
            for entry in items:
                if not isinstance(entry, Mapping):
                    continue
                slug = str(entry.get("item_name") or "").strip()
                for unk in entry.get("unknowns") or ():
                    if not isinstance(unk, Mapping):
                        continue
                    lbl = str(unk.get("label") or "").strip()
                    res = str(unk.get("resolved_name") or "").strip()
                    if slug and lbl and res:
                        preserved[(slug, lbl)] = res
        return preserved

    @classmethod
    def _formatExcerptLines(
        cls,
        samples: Sequence[Mapping[str, Any]],
        max_chars: int = MAX_EXCERPT_CHARS,
    ) -> List[str]:
        """Render 2-3 bounded zero-backtick dialogue excerpts for one label."""
        lines: List[str] = []
        for ex in list(samples)[: cls.DEFAULT_SAMPLE_LIMIT]:
            occ = int(ex.get("occurrence_number") or 1)
            tot = int(ex.get("total_occurrences") or 1)
            ts = str(ex.get("timestamp") or "")
            lines.append(f"  - Excerpt {occ}/{tot} at {ts}:")
            for turn in ex.get("exchange") or ():
                marker = ">>>" if turn.get("is_target") else "   "
                t_ts = str(turn.get("timestamp") or "")
                t_spk = str(turn.get("speaker") or "").replace("\x60", "")
                t_txt = re.sub(
                    r"\s+", " ", str(turn.get("text") or "").replace("\x60", "")
                ).strip()
                if len(t_txt) > max_chars:
                    t_txt = t_txt[: max_chars - 3].rstrip() + "..."
                lines.append(f"    {marker} {t_ts} {t_spk}: {t_txt}")
        return lines

    @classmethod
    def _renderTriageMarkdown(
        cls,
        project_name: str,
        collection: str,
        entries: Sequence[Mapping[str, Any]],
        json_rel: str,
    ) -> str:
        """Compile zero-backtick consolidated SPEAKER_TRIAGE.md dossier."""
        total_labels = sum(len(e["unknowns"]) for e in entries)
        total_turns = sum(int(e["unknown_turn_count"]) for e in entries)
        lines: List[str] = [
            f"# Speaker Triage Dossier: {project_name}/{collection}",
            "",
            f"- **Flagged Meetings:** {len(entries)}",
            f"- **Unknown Labels:** {total_labels}",
            f"- **Unknown Turns:** {total_turns}",
            f"- **Editable Map File:** {json_rel}",
            "- **Apply Command:** make -C audiox meetings-apply-triage",
            "",
        ]
        if not entries:
            lines.append("All transcribed meetings have 0 unknown speakers.")
            return "\n".join(lines).replace("\x60", "") + "\n"
        for entry in entries:
            cands = ", ".join(entry["candidate_participants"]) or "(none)"
            known = ", ".join(entry["known_speakers"]) or "(none)"
            lines.extend(
                [
                    f"## {entry['item_name']}",
                    "",
                    f"- **Known Speakers:** {known}",
                    f"- **Candidate Participants:** {cands}",
                    f"- **Unknown Turns:** {entry['unknown_turn_count']}",
                    "",
                ]
            )
            for unk in entry["unknowns"]:
                res_note = (
                    f" | Current Resolution: {unk['resolved_name']}"
                    if unk.get("resolved_name")
                    else ""
                )
                lines.append(
                    f"### {unk['label']} ({unk['turn_count']} turn(s), "
                    f"{unk['first_timestamp']}..{unk['last_timestamp']}"
                    f"{res_note})"
                )
                lines.append("")
                lines.extend(cls._formatExcerptLines(unk["samples"]))
                lines.append("")
        return "\n".join(lines).replace("\x60", "").rstrip() + "\n"

    def _exportCollection(
        self,
        project_name: str,
        col: str,
        col_dir: Path,
        flagged_items: Sequence[Mapping[str, Any]],
        dry_run: bool,
    ) -> Tuple[Dict[str, Any], List[str]]:
        """Export SPEAKER_TRIAGE.md and speaker_resolutions.json for one collection."""
        rel_fn = ReadinessAuditor._formatRel
        md_path = col_dir / self.TRIAGE_MD_NAME
        json_path = col_dir / self.RESOLUTIONS_JSON_NAME
        preserved = self._loadExistingResolutions(json_path)
        entries: List[Dict[str, Any]] = []
        for item in flagged_items:
            slug = str(item["item_name"])
            cands = self._collectItemCandidates(col_dir / slug, item)
            unks = [
                {
                    "label": str(u["label"]),
                    "turn_count": int(u["turn_count"]),
                    "word_count": int(u["word_count"]),
                    "first_timestamp": str(u["first_timestamp"]),
                    "last_timestamp": str(u["last_timestamp"]),
                    "resolved_name": preserved.get(
                        (slug, str(u["label"])), ""
                    ),
                    "samples": list(u.get("samples") or ()),
                }
                for u in (item.get("unknown_speakers") or ())
            ]
            entries.append(
                {
                    "item_name": slug,
                    "known_speakers": list(item.get("known_speakers") or ()),
                    "candidate_participants": cands,
                    "unknown_turn_count": int(item["unknown_turn_count"]),
                    "unknowns": unks,
                }
            )
        json_rel = rel_fn(self.paths.projects_root, json_path)
        md_rel = rel_fn(self.paths.projects_root, md_path)
        md_txt = self._renderTriageMarkdown(
            project_name, col, entries, json_rel
        )
        json_payload = {
            "schema_version": 1,
            "project": project_name,
            "collection": col,
            "flagged_item_count": len(entries),
            "items": [
                {
                    "item_name": e["item_name"],
                    "candidate_participants": e["candidate_participants"],
                    "unknowns": [
                        {k: v for k, v in u.items() if k != "samples"}
                        for u in e["unknowns"]
                    ],
                }
                for e in entries
            ],
        }
        if not dry_run:
            workspace.AtomicFileWriter.writeTextAtomic(md_path, md_txt)
            workspace.AtomicFileWriter.writeJsonAtomic(json_path, json_payload)
        summary = {
            "collection": col,
            "flagged_item_count": len(entries),
            "unknown_label_count": sum(len(e["unknowns"]) for e in entries),
            "unknown_turn_count": sum(
                int(e["unknown_turn_count"]) for e in entries
            ),
            "triage_md_rel": md_rel,
            "resolutions_json_rel": json_rel,
        }
        return summary, [md_rel, json_rel]

    def exportTriage(
        self,
        project_name: str = SpeakerAuditor.DEFAULT_PROJECT,
        collections: Optional[Sequence[str]] = None,
        audiox_root: Optional[Path] = None,
        sample_limit: int = DEFAULT_SAMPLE_LIMIT,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Export SPEAKER_TRIAGE.md and speaker_resolutions.json per collection."""
        ax_root = (
            Path(audiox_root).expanduser().resolve()
            if audiox_root is not None
            else self.paths.defaultAudioxRoot(project_name)
        )
        eff_cols = list(
            ReadinessAuditor.normalizeCollections(
                collections or SpeakerAuditor.DEFAULT_COLLECTIONS
            )
        )
        rep = self.auditor.auditCollections(
            project_name=project_name,
            collections=eff_cols,
            audiox_root=ax_root,
            sample_limit=sample_limit,
        )
        by_col: Dict[str, List[Mapping[str, Any]]] = {c: [] for c in eff_cols}
        for item in rep.get("flagged_items") or ():
            by_col.setdefault(str(item["collection"]), []).append(item)

        outputs: List[str] = []
        col_summaries: List[Dict[str, Any]] = []
        for col in eff_cols:
            summary, col_outs = self._exportCollection(
                project_name, col, ax_root / col, by_col.get(col, ()), dry_run
            )
            col_summaries.append(summary)
            outputs.extend(col_outs)
        return {
            "ok": True,
            "project": project_name,
            "collections": eff_cols,
            "dry_run": bool(dry_run),
            "flagged_item_count": sum(
                c["flagged_item_count"] for c in col_summaries
            ),
            "unknown_label_count": sum(
                c["unknown_label_count"] for c in col_summaries
            ),
            "unknown_turn_count": sum(
                c["unknown_turn_count"] for c in col_summaries
            ),
            "collections_exported": col_summaries,
            "outputs": outputs,
        }

    @classmethod
    def _recordValidatedPair(
        cls,
        target: Dict[str, Dict[str, str]],
        scope: str,
        raw_label: str,
        raw_name: str,
    ) -> int:
        """Validate one (scope, label -> name) mapping; return 1 if skipped."""
        label = str(raw_label or "").strip()
        val = str(raw_name or "").strip()
        if not label or not val:
            return 1
        canon = SpeakerAuditor.canonicalizeName(val)
        if not canon or SpeakerAuditor.isUnknownSpeaker(canon):
            raise ValueError(
                f"Resolved name {val!r} for {scope}:{label} is still an "
                "unknown speaker placeholder."
            )
        target.setdefault(scope, {})[label] = canon
        return 0

    @classmethod
    def loadResolutionMap(cls, map_path: Path) -> Dict[str, Any]:
        """Load rich JSON, flat JSON, or ItemSlug:Old=New speaker map file."""
        resolved = Path(map_path).expanduser().resolve()
        if not resolved.is_file():
            raise FileNotFoundError(f"Speaker map file not found: {resolved}")
        raw_txt = resolved.read_text(encoding="utf-8")
        mappings: Dict[str, Dict[str, str]] = {}
        skipped_blank = 0
        if resolved.suffix.lower() == ".json":
            data = json.loads(raw_txt)
            if not isinstance(data, Mapping):
                raise ValueError("Resolution JSON must be a top-level object.")
            items = data.get("items")
            if isinstance(items, list):
                for entry in items:
                    if not isinstance(entry, Mapping):
                        continue
                    slug = str(entry.get("item_name") or "").strip()
                    for unk in entry.get("unknowns") or ():
                        if isinstance(unk, Mapping):
                            skipped_blank += cls._recordValidatedPair(
                                mappings,
                                slug,
                                str(unk.get("label") or ""),
                                str(unk.get("resolved_name") or ""),
                            )
            else:
                src = items if isinstance(items, Mapping) else data
                for slug, sub in src.items():
                    if not isinstance(sub, Mapping):
                        continue
                    for lbl, name in sub.items():
                        skipped_blank += cls._recordValidatedPair(
                            mappings, str(slug).strip(), str(lbl), str(name)
                        )
        else:
            specs = [
                ln.strip()
                for ln in raw_txt.splitlines()
                if ln.strip() and not ln.lstrip().startswith("#")
            ]
            parsed = SpeakerPatcher.parseMapSpecs(specs)
            for scope, sub in parsed.items():
                for lbl, name in sub.items():
                    skipped_blank += cls._recordValidatedPair(
                        mappings, scope, lbl, name
                    )
        return {
            "mappings": mappings,
            "skipped_blank_count": skipped_blank,
        }

    def applyTriage(
        self,
        project_name: str = SpeakerAuditor.DEFAULT_PROJECT,
        collections: Optional[Sequence[str]] = None,
        audiox_root: Optional[Path] = None,
        map_file: Optional[str | Path] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Apply confirmed resolutions from map_file or collection JSON maps."""
        ax_root = (
            Path(audiox_root).expanduser().resolve()
            if audiox_root is not None
            else self.paths.defaultAudioxRoot(project_name)
        )
        eff_cols = list(
            ReadinessAuditor.normalizeCollections(
                collections or SpeakerAuditor.DEFAULT_COLLECTIONS
            )
        )
        map_paths = (
            [Path(map_file).expanduser().resolve()]
            if map_file is not None
            else [ax_root / col / self.RESOLUTIONS_JSON_NAME for col in eff_cols]
        )
        combined: Dict[str, Dict[str, str]] = {}
        skipped_blank = 0
        loaded_files: List[str] = []
        rel_fn = ReadinessAuditor._formatRel
        for mp in map_paths:
            loaded = self.loadResolutionMap(mp)
            skipped_blank += int(loaded["skipped_blank_count"])
            loaded_files.append(rel_fn(self.paths.projects_root, mp))
            for scope, sub in loaded["mappings"].items():
                combined.setdefault(scope, {}).update(sub)
        res = self.patcher.applyMappings(
            combined,
            project_name=project_name,
            collections=eff_cols,
            audiox_root=ax_root,
            dry_run=dry_run,
        )
        return {
            **res,
            "map_files": loaded_files,
            "skipped_blank_count": skipped_blank,
        }
