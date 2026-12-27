"""Unknown-speaker detector, exchange sampler, and roster hint auditor."""

import json
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, TextIO, Tuple

_LIB_PYTHON = Path(__file__).resolve().parents[3]
_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
for _cand in (_COMMON_LIB, _LIB_PYTHON):
    if _cand.is_dir() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

from mxy.audio import core  # AudioxProjectConfig, AudioxWorkspacePaths  # noqa: E402
from mxy.core import log  # ProgressColumn, ProgressTable, TextTable  # noqa: E402

from .ReadinessAuditor import ReadinessAuditor  # noqa: E402


from .SpeakerContextInferrer import SpeakerContextInferrer  # noqa: E402

class SpeakerAuditor:
    """Scans transcripts for unattributed speakers, samples, and roster hints."""

    DEFAULT_PROJECT: str = "hcip"
    DEFAULT_COLLECTIONS: Tuple[str, ...] = ("meetings",)
    DEFAULT_SAMPLE_LIMIT: int = 3

    _FENCE_RE = re.compile(r"^\s*(\x60{3,6}|~{3,6})")
    _STAGE_ONLY_RE = re.compile(r"^\s*(?:[-*+]\s+)?\[\d{1,3}:\d{2}(?::\d{2})?\]\s*\[[^\]\n]+\]\s*$")
    _TURN_RE = re.compile(
        r"^\s*(?:[-*+]\s+)?\[(?P<ts>\d{1,3}:\d{2}(?::\d{2})?)\]\s*"
        r"(?:\*\*(?P<b_spk>[^*\n]{1,72}?)(?::\*\*|\*\*:)"
        r"|(?P<p_spk>[^:\[\]\n*]{1,72}?):)\s*(?P<text>.+?)\s*$"
    )
    _PAREN_SUFFIX_RE = re.compile(r"\s*\([^()\n]{1,48}\)\s*$")
    _UNKNOWN_STEM_RE = re.compile(
        r"^(?:" r"unknown(?:\s+speaker)?(?:\s*#?\s*(?:\d+|[a-z]))?"
        r"|unidentified(?:\s+speaker)?(?:\s*#?\s*(?:\d+|[a-z]))?"
        r"|(?:male|female|guest|other|background)\s+speaker" r"(?:\s*#?\s*(?:\d+|[a-z]))?"
        r"|speaker(?:\s*#?\s*(?:\d+|[a-z]))?" r")$", re.IGNORECASE
    )

    def __init__(self, paths: Optional[core.AudioxWorkspacePaths] = None) -> None:
        """Bind AudioxWorkspacePaths without relying on Path.cwd()."""
        self.paths = paths or core.AudioxWorkspacePaths()
        self._inferrer = SpeakerContextInferrer(paths=self.paths, auditor=self)

    @classmethod
    def canonicalizeName(cls, raw_name: str) -> str:
        """Normalize whitespace, strip backticks, and apply family nomenclature."""
        cleaned = " ".join(
            str(raw_name or "").replace("\x60", "").replace("*", "").split()
        ).strip(" :;,-.\t")
        cleaned = re.sub(r"\bWade\s+Martin\s+Holst\b", "Wade Holst", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\bPaige\s+Fletcher\b", "Paige Holst", cleaned, flags=re.IGNORECASE)
        return cleaned

    @classmethod
    def isUnknownSpeaker(cls, speaker_label: str) -> bool:
        """Return True when speaker_label is an unattributed placeholder."""
        cleaned = cls.canonicalizeName(speaker_label)
        if not cleaned:
            return True
        stem = cls._PAREN_SUFFIX_RE.sub("", cleaned).strip(" :;-")
        if not stem:
            return True
        return cls._UNKNOWN_STEM_RE.match(stem) is not None

    @classmethod
    def parseTranscriptTurns(cls, markdown_text: str) -> List[Dict[str, Any]]:
        """Extract timestamped speaker turns from transcript.md skipping fences."""
        turns: List[Dict[str, Any]] = []
        in_fence, fence_tok = False, ""
        for idx, raw_line in enumerate(str(markdown_text or "").splitlines(), 1):
            m_fence = cls._FENCE_RE.match(raw_line)
            if m_fence:
                tok = m_fence.group(1)[:3]
                if not in_fence:
                    in_fence, fence_tok = True, tok
                elif tok == fence_tok:
                    in_fence, fence_tok = False, ""
                continue
            if in_fence or cls._STAGE_ONLY_RE.match(raw_line):
                continue
            m_turn = cls._TURN_RE.match(raw_line)
            if m_turn is None:
                continue
            raw_b, raw_p = m_turn.group("b_spk"), m_turn.group("p_spk")
            spk = cls.canonicalizeName(raw_b if raw_b is not None else raw_p)
            if not spk or spk.lower().startswith(("http", "https")):
                continue
            utt = " ".join(m_turn.group("text").replace("\x60", "").split())
            turns.append({
                "turn_index": len(turns), "line_no": idx,
                "timestamp": f"[{m_turn.group('ts')}]", "speaker": spk,
                "is_unknown": cls.isUnknownSpeaker(spk),
                "is_bold": raw_b is not None, "text": utt,
                "word_count": len(utt.split()) if utt else 0,
            })
        return turns

    @classmethod
    def _orderSamplePositions(cls, count: int, initial_k: int = 3) -> List[int]:
        """Order indices with initial_k spaced anchors followed by remaining."""
        if count <= 0:
            return []
        if count <= initial_k or initial_k <= 1:
            return list(range(count))
        anchors: List[int] = []
        for step in range(initial_k):
            pos = int(round(step * (count - 1) / (initial_k - 1)))
            if pos not in anchors:
                anchors.append(pos)
        rest = [i for i in range(count) if i not in anchors]
        return anchors + rest

    @classmethod
    def selectSampleExchanges(
        cls, turns: Sequence[Mapping[str, Any]], target_indices: Sequence[int],
        limit: int = DEFAULT_SAMPLE_LIMIT, offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """Select dialogue exchanges with surrounding turns and timestamps."""
        if not turns or not target_indices or limit <= 0:
            return []
        ordered = cls._orderSamplePositions(len(target_indices), initial_k=cls.DEFAULT_SAMPLE_LIMIT)
        picked = ordered[max(0, offset) : max(0, offset) + limit]
        exchanges: List[Dict[str, Any]] = []
        for pos in picked:
            t_idx = int(target_indices[pos])
            target = turns[t_idx]
            ctx_turns = [
                { "timestamp": str(turns[i]["timestamp"]), "speaker": str(turns[i]["speaker"]),
                "text": str(turns[i]["text"]), "is_target": i == t_idx, }
                for i in range(max(0, t_idx - 1), min(len(turns), t_idx + 2))
            ]
            exchanges.append({
                "occurrence_number": pos + 1,
                "total_occurrences": len(target_indices),
                "turn_index": t_idx, "line_no": int(target["line_no"]),
                "timestamp": str(target["timestamp"]),
                "speaker": str(target["speaker"]),
                "text": str(target["text"]), "exchange": ctx_turns,
            })
        return exchanges

    def extractCandidateHints(
        self,
        item_dir: Path,
        project_name: str = DEFAULT_PROJECT,
        audiox_root: Optional[Path] = None,
        known_speakers: Sequence[str] = (),
    ) -> Dict[str, Any]:
        """Collect candidate speaker hints from slug, context, and proposed md."""
        return self._inferrer.extractCandidateHints(
            item_dir,
            project_name=project_name,
            audiox_root=audiox_root,
            known_speakers=known_speakers,
        )

    def inspectItem(
        self, item_dir: Path, collection: str = "",
        project_name: str = DEFAULT_PROJECT, audiox_root: Optional[Path] = None,
        sample_limit: int = DEFAULT_SAMPLE_LIMIT,
    ) -> Dict[str, Any]:
        """Inspect one item folder for unknown speakers, samples, and hints."""
        resolved = Path(item_dir).expanduser().resolve()
        eff_col = str(collection or resolved.parent.name).strip()
        tr_path = resolved / "transcript.md"
        has_tr = tr_path.is_file() and not tr_path.is_symlink()
        raw_md = tr_path.read_text(encoding="utf-8", errors="replace") if has_tr else ""
        turns = self.parseTranscriptTurns(raw_md) if has_tr else []
        known_speakers: List[str] = []
        unknown_indices: Dict[str, List[int]] = {}
        for idx, turn in enumerate(turns):
            spk = str(turn["speaker"])
            if turn["is_unknown"]:
                unknown_indices.setdefault(spk, []).append(idx)
            elif spk not in known_speakers:
                known_speakers.append(spk)
        hints = self.extractCandidateHints(
            resolved, project_name=project_name,
            audiox_root=audiox_root, known_speakers=known_speakers,
        )
        unknown_entries = [
            { "label": label, "turn_count": len(indices),
            "word_count": sum(int(turns[i]["word_count"]) for i in indices),
            "first_timestamp": str(turns[indices[0]]["timestamp"]),
            "last_timestamp": str(turns[indices[-1]]["timestamp"]), "turn_indices": indices,
            "samples": self.selectSampleExchanges(turns, indices, limit=sample_limit), }
            for label, indices in unknown_indices.items()
        ]
        rel_fn = ReadinessAuditor._formatRel
        return {
            "collection": eff_col, "item_name": resolved.name,
            "item_dir_rel": rel_fn(self.paths.projects_root, resolved),
            "transcript_rel": rel_fn(self.paths.projects_root, tr_path) if has_tr else None,
            "has_transcript_md": has_tr, "has_context_md": (resolved / "context.md").is_file(),
            "has_proposed_context_md": (resolved / "context.proposed.md").is_file(),
            "total_turns": len(turns), "known_speakers": known_speakers,
            "unknown_speaker_count": len(unknown_entries),
            "unknown_turn_count": sum(e["turn_count"] for e in unknown_entries),
            "unknown_word_count": sum(e["word_count"] for e in unknown_entries),
            "unknown_speakers": unknown_entries, "candidate_hints": hints
        }

    def auditCollections(
        self, project_name: str = DEFAULT_PROJECT, collections: Optional[Sequence[str]] = None,
        audiox_root: Optional[Path] = None, sample_limit: int = DEFAULT_SAMPLE_LIMIT,
        progress_stream: Optional[TextIO] = None, json_mode: bool = False
    ) -> Dict[str, Any]:
        """Audit transcript.md files across collections for unknown speakers."""
        eff_cols = (
            ReadinessAuditor.normalizeCollections(collections)
            if collections else self.DEFAULT_COLLECTIONS
        )
        ax_root = (
            Path(audiox_root).expanduser().resolve() if audiox_root is not None
            else self.paths.defaultAudioxRoot(project_name)
        )
        excl_rules = core.AudioxProjectConfig.loadExcludedItems(
            self.paths, project_name=project_name, audio_root=ax_root
        )
        excluded_found: List[str] = []
        candidates: List[Tuple[str, Path]] = []
        for col_dir in ReadinessAuditor.resolveCollectionDirs(ax_root, eff_cols):
            for child in sorted(col_dir.iterdir(), key=lambda p: p.name):
                if (
                    not child.is_dir() or child.name.startswith((".", "_"))
                    or child.name in ReadinessAuditor.SKIP_DIRS
                ):
                    continue
                if core.AudioxProjectConfig.isItemExcluded(
                    child.name, excl_rules, collection=col_dir.name
                ):
                    excluded_found.append(child.name)
                    continue
                candidates.append((col_dir.name, child))
        prog = log.ProgressTable(
            title="AudioX Speaker Audit", total=len(candidates), columns=[
            log.ProgressColumn.indexColumn(len(candidates)),
            log.ProgressColumn("item", label="item", width=34, align="left"),
            log.ProgressColumn("unk", label="unk_turns", width=9, align="right", fmt=",d"),
            log.ProgressColumn.elapsedColumn(), ],
            every=1, stream=progress_stream, json_mode=json_mode, quiet=json_mode, eager_header=True
        ) if (candidates and progress_stream is not None and not json_mode) else None
        if prog is not None:
            prog.start()
        items: List[Dict[str, Any]] = []
        flagged: List[Dict[str, Any]] = []
        for col_name, child in candidates:
            rec = self.inspectItem(child, col_name, project_name, ax_root, sample_limit)
            if rec["has_transcript_md"]:
                items.append(rec)
                if rec["unknown_speaker_count"] > 0:
                    flagged.append(rec)
            if prog is not None:
                prog.step(item=child.name, unk=rec["unknown_turn_count"])
        return {
            "schema_version": 1, "project": project_name,
            "audiox_root_rel": ReadinessAuditor._formatRel(self.paths.projects_root, ax_root),
            "collections": list(eff_cols),
            "excluded_count": len(excluded_found), "excluded_items": excluded_found,
            "transcribed_item_count": len(items), "flagged_item_count": len(flagged),
            "clean_item_count": len(items) - len(flagged),
            "total_unknown_labels": sum(r["unknown_speaker_count"] for r in flagged),
            "total_unknown_turns": sum(r["unknown_turn_count"] for r in flagged),
            "total_unknown_words": sum(r["unknown_word_count"] for r in flagged),
            "items": items, "flagged_items": flagged,
        }

    def inferAutoContextItem(
        self,
        item_dir: Path,
        collection: str = "",
        project_name: str = DEFAULT_PROJECT,
        audiox_root: Optional[Path] = None,
        inspected: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Infer Old to New speaker map for an unambiguous 2-person item."""
        return self._inferrer.inferAutoContextItem(
            item_dir,
            collection=collection,
            project_name=project_name,
            audiox_root=audiox_root,
            inspected=inspected,
        )

    def proposeAutoContextMappings(
        self,
        project_name: str = DEFAULT_PROJECT,
        collections: Optional[Sequence[str]] = None,
        audiox_root: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Propose unambiguous 2-person speaker maps across collections."""
        return self._inferrer.proposeAutoContextMappings(
            project_name=project_name,
            collections=collections,
            audiox_root=audiox_root,
        )

    @classmethod
    def renderAuditTable(
        cls, report: Mapping[str, Any], include_samples: bool = True
    ) -> str:
        """Render a deterministic zero-backtick speaker audit TextTable."""
        proj = str(report.get("project") or cls.DEFAULT_PROJECT)
        cols = ",".join(str(c) for c in (report.get("collections") or ()))
        lines: List[str] = [
            f"[AUDIOX-SPEAKERS] Project={proj} | Collections={cols} | "
            f"Transcribed={report.get('transcribed_item_count', 0)} | "
            f"Flagged={report.get('flagged_item_count', 0)} | "
            f"UnknownLabels={report.get('total_unknown_labels', 0)} | "
            f"UnknownTurns={report.get('total_unknown_turns', 0)} | "
            f"UnknownWords={report.get('total_unknown_words', 0)}"
        ]
        flagged = list(report.get("flagged_items") or ())
        if not flagged:
            lines.append("  All transcribed items have attributed speakers.")
            return "\n".join(lines).replace("\x60", "")
        table = log.TextTable(
            columns=[
                log.ProgressColumn("col", label="Collection", width=10, align="left", truncate_marker="$"),
                log.ProgressColumn("item", label="Item", width=28, align="left", truncate_marker="$"),
                log.ProgressColumn("label", label="Unknown Label", width=18, align="left", truncate_marker="$"),
                log.ProgressColumn("turns", label="Turns", width=5, align="right", fmt=",d"),
                log.ProgressColumn("words", label="Words", width=5, align="right", fmt=",d"),
                log.ProgressColumn("span", label="Span", width=17, align="left", truncate_marker="$"),
                log.ProgressColumn("hints", label="Hints", width=22, align="left", truncate_marker="$"),
            ],
            truncate_marker="$",
        )
        rows: List[Dict[str, Any]] = []
        for item in flagged:
            hints = item.get("candidate_hints") or {}
            hint_list = hints.get("unmatched_hints") or hints.get("all_hints") or ()
            hint_str = ", ".join(str(h) for h in hint_list[:5]) or "-"
            for unk in item.get("unknown_speakers") or ():
                rows.append({
                    "col": item["collection"], "item": item["item_name"],
                    "label": unk["label"], "turns": int(unk["turn_count"]),
                    "words": int(unk["word_count"]),
                    "span": f"{unk['first_timestamp']}..{unk['last_timestamp']}",
                    "hints": hint_str,
                })
        lines.append("")
        lines.extend(table.renderLines(rows))
        if include_samples:
            for item in flagged:
                lines.extend(cls._renderItemSamples(item))
        return "\n".join(lines).replace("\x60", "")

    def exportTriage(
        self, project_name: str = DEFAULT_PROJECT, collections: Optional[Sequence[str]] = None,
        audiox_root: Optional[Path] = None, sample_limit: int = DEFAULT_SAMPLE_LIMIT, dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Export consolidated SPEAKER_TRIAGE.md and speaker_resolutions.json."""
        from .SpeakerTriage import SpeakerTriage  # noqa: PLC0415

        return SpeakerTriage(paths=self.paths, auditor=self).exportTriage(
            project_name=project_name, collections=collections, audiox_root=audiox_root, sample_limit=sample_limit, dry_run=dry_run
        )

    @classmethod
    def _renderItemSamples(cls, item: Mapping[str, Any]) -> List[str]:
        """Render contextual sample dialogue exchanges for one flagged item."""
        known = ", ".join(item.get("known_speakers") or ()) or "none"
        cand = ", ".join((item.get("candidate_hints") or {}).get("all_hints") or ()) or "none"
        out: List[str] = [
            "", f"=== {item['collection']}/{item['item_name']} ===",
            f"  Known Speakers: {known}", f"  Candidate Hints: {cand}",
        ]
        for unk in item.get("unknown_speakers") or ():
            out.append(
                f"  Label: {unk['label']} ({unk['turn_count']} turns, "
                f"{unk['word_count']} words, {unk['first_timestamp']} to {unk['last_timestamp']})"
            )
            for idx, ex in enumerate(unk.get("samples") or (), start=1):
                out.append(
                    f"    Sample {idx} (turn {ex['occurrence_number']}/{ex['total_occurrences']}):"
                )
                for turn in ex.get("exchange") or ():
                    mark = ">>" if turn.get("is_target") else "  "
                    out.append(f"      {mark} {turn['timestamp']} {turn['speaker']}: {turn['text']}")
        return out

    # Compatibility alias for canonicalizeName until CLEAN-SHIMS.
    canonicalize_name = canonicalizeName
    # Compatibility alias for isUnknownSpeaker until CLEAN-SHIMS.
    is_unknown_speaker = isUnknownSpeaker
    # Compatibility alias for parseTranscriptTurns until CLEAN-SHIMS.
    parse_transcript_turns = parseTranscriptTurns
    # Compatibility alias for selectSampleExchanges until CLEAN-SHIMS.
    select_sample_exchanges = selectSampleExchanges
    # Compatibility alias for extractCandidateHints until CLEAN-SHIMS.
    extract_candidate_hints = extractCandidateHints
    # Compatibility alias for inspectItem until CLEAN-SHIMS.
    inspect_item = inspectItem
    # Compatibility alias for auditCollections until CLEAN-SHIMS.
    audit_collections = auditCollections
    # Compatibility alias for renderAuditTable until CLEAN-SHIMS.
    render_audit_table = renderAuditTable
    # Compatibility alias for inferAutoContextItem until CLEAN-SHIMS.
    infer_auto_context_item = inferAutoContextItem
    # Compatibility alias for proposeAutoContextMappings until CLEAN-SHIMS.
    propose_auto_context_mappings = proposeAutoContextMappings
