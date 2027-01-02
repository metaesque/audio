"""Post-batch transcribe_chunk normalizer, truncation recovery, and stitcher."""

import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

_LIB_PYTHON = Path(__file__).resolve().parents[3]
_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
for _p in (_COMMON_LIB, _LIB_PYTHON):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import corpus  # ConversationAssembler, MeetingPipelineChainer  # noqa: E402
from mxy.core import workspace  # AtomicFileWriter  # noqa: E402

from .AudioChunkPlanner import AudioChunkPlanner  # noqa: E402
from .ChunkPromptRenderer import ChunkPromptRenderer  # noqa: E402
from .ChunkTimestampNormalizer import ChunkTimestampNormalizer  # noqa: E402
from .ChunkTranscriptRepairer import ChunkTranscriptRepairer  # noqa: E402
from .FfmpegChunkEngine import FfmpegChunkEngine  # noqa: E402

class ChunkTranscriptPostHook:
    """Normalizes chunk transcripts, queues continuations, and stitches output."""

    HOOK_SLUG: str = "transcribe_chunk"
    MAX_CONTINUATIONS: int = 4
    CARRY_LINE_COUNT: int = 4
    MAX_PROMPT_CHARS: int = 750
    MIN_TRUNCATION_TOLERANCE_SECS: int = 60
    MAX_TRUNCATION_TOLERANCE_SECS: int = 150
    RELATIVE_OFFSET_SLACK_SECS: int = 15

    _PART_FILE_RE = re.compile(
        r"^(part_?(\d+)_of_(\d+)" r"(?:_(\d{2}h\d{2}m\d{2}s)(?:_to_(\d{2}h\d{2}m\d{2}s))?)?"
        r"(?:[._-](?!cont\d+\b).+?)?)" r"(?:_cont(\d+))?\.md$", re.IGNORECASE
    )
    _M4A_SPAN_RE = re.compile(
        r"^part_?(\d+)_of_(\d+)_(\d{2}h\d{2}m\d{2}s)_to_(\d{2}h\d{2}m\d{2}s)\.m4a$", re.IGNORECASE
    )
    _TURN_LINE_RE = re.compile(
        r"^\s*(?:[-*+]\s+)?\[(\d{1,3}:\d{2}(?::\d{2})?)\]\s*"
        r"(?:\*\*([^*:\n]{1,64}):?\*\*|([^:\n]{1,64})):?\s*(.*)$"
    )
    _BARE_TS_LINE_RE = re.compile(r"^\s*(?:[-*+]\s+)?\[(\d{1,3}:\d{2}(?::\d{2})?)\]\s+(.+)$")
    _END_SENTINEL_RE = re.compile(
        r"\[(?:NO\s+FURTHER\s+SPEECH|END\s+OF\s+(?:CHUNK|AUDIO|CLIP)|"
        r"SILENCE(?:\s+TO\s+END)?)\]", re.IGNORECASE
    )
    _CTX_PARTICIPANTS_RE = re.compile(
        r"^(?:(?:candidate|verified|primary|secondary|episode)\s+)?"
        r"(?:participants?|speakers?|guests?)\s*:\s*(.+)$",
        re.IGNORECASE,
    )
    _OUTER_FENCE_RE = re.compile(
        r"^\s*(\x60{3,5}|~{3,5})[^\n]*\n(.*?)\n\1\s*$", re.DOTALL
    )

    @classmethod
    def parseTimestampSeconds(cls, raw_ts: str) -> Optional[int]:
        """Parse MM:SS, MMM:SS, or HH:MM:SS into non-negative integer seconds."""
        return ChunkTimestampNormalizer.parseSeconds(raw_ts)

    @classmethod
    def _lookupPtsStartSec(
        cls, item_dir: Path, part_idx: int, total_parts: int
    ) -> Optional[float]:
        """Return cached ffprobe pts_start_sec from progress.json if present."""
        prog_p = Path(item_dir) / FfmpegChunkEngine.PROGRESS_FILENAME
        if not prog_p.is_file():
            return None
        try:
            parsed = json.loads(prog_p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(parsed, Mapping):
            return None
        for entry in parsed.get("chunks") or ():
            if (
                isinstance(entry, Mapping)
                and int(entry.get("part_index") or 0) == part_idx
                and int(entry.get("total_parts") or 0) == total_parts
                and entry.get("pts_start_sec") is not None
            ):
                try:
                    return round(float(entry["pts_start_sec"]), 3)
                except (TypeError, ValueError):
                    return None
        return None

    @classmethod
    def _lookupSiblingSpan(
        cls,
        item_dir: Path,
        part_idx: int,
        total_parts: int,
        run_cmd: Optional[Callable[..., Any]] = None,
    ) -> Tuple[Optional[int], Optional[int], str, Optional[float], str]:
        """Look up start_sec, end_sec, .m4a name, and cached/probed duration."""
        prog_p = item_dir / FfmpegChunkEngine.PROGRESS_FILENAME
        prog_obj: Optional[Dict[str, Any]] = None
        sib_start: Optional[int] = None
        sib_end: Optional[int] = None
        m4a_name = ""
        cached_dur: Optional[float] = None
        dur_src = ""
        if prog_p.is_file():
            try:
                parsed = json.loads(prog_p.read_text(encoding="utf-8"))
                if isinstance(parsed, dict):
                    prog_obj = parsed
                    for entry in parsed.get("chunks") or ():
                        if (
                            int(entry.get("part_index") or 0) == part_idx
                            and int(entry.get("total_parts") or 0) == total_parts
                        ):
                            sib_start = int(round(float(entry["start_sec"])))
                            sib_end = int(round(float(entry["end_sec"])))
                            m4a_name = str(entry.get("filename") or "")
                            raw_d = entry.get("duration_sec")
                            if raw_d is not None and float(raw_d) > 0.0:
                                cached_dur = round(float(raw_d), 3)
                                dur_src = str(
                                    entry.get("duration_source") or "progress_cache"
                                )
                            break
            except (OSError, ValueError, KeyError, TypeError):
                pass
        if not m4a_name:
            for m4a in sorted(item_dir.glob("part*_of_*.m4a")):
                m = cls._M4A_SPAN_RE.match(m4a.name)
                if m and int(m.group(1)) == part_idx and int(m.group(2)) == total_parts:
                    sib_start = int(
                        round(AudioChunkPlanner._parseTimestampSeconds(m.group(3)))
                    )
                    sib_end = int(
                        round(AudioChunkPlanner._parseTimestampSeconds(m.group(4)))
                    )
                    m4a_name = m4a.name
                    break
        if cached_dur is None and m4a_name:
            m4a_p = item_dir / m4a_name
            if m4a_p.is_file():
                cached_dur, dur_src = cls._probeAndCacheDuration(
                    prog_p, prog_obj, part_idx, total_parts, m4a_p, run_cmd=run_cmd
                )
        return sib_start, sib_end, m4a_name, cached_dur, dur_src

    @classmethod
    def _probeAndCacheDuration(
        cls,
        prog_p: Path,
        prog_obj: Optional[Dict[str, Any]],
        part_idx: int,
        total_parts: int,
        m4a_p: Path,
        run_cmd: Optional[Callable[..., Any]] = None,
    ) -> Tuple[Optional[float], str]:
        """Probe m4a duration via FfmpegChunkEngine and cache best-effort."""
        engine = FfmpegChunkEngine(run_cmd=run_cmd, emit_stdout=False)
        try:
            probed = float(engine.getDurationSeconds(m4a_p))
        except (
            OSError,
            RuntimeError,
            ValueError,
            KeyError,
            TypeError,
            subprocess.SubprocessError,
        ):
            return None, ""
        if probed <= 0.0:
            return None, ""
        dur_val = round(probed, 3)
        if prog_obj is not None and prog_p.is_file():
            try:
                updated = False
                for entry in prog_obj.get("chunks") or ():
                    if (
                        int(entry.get("part_index") or 0) == part_idx
                        and int(entry.get("total_parts") or 0) == total_parts
                    ):
                        entry["duration_sec"] = dur_val
                        entry["duration_source"] = "ffprobe"
                        updated = True
                        break
                if updated:
                    workspace.AtomicFileWriter.write_text_atomic(
                        prog_p, json.dumps(prog_obj, indent=2) + "\n"
                    )
            except (OSError, ValueError, TypeError):
                pass
        return dur_val, "ffprobe"

    @classmethod
    def parseChunkDescriptor(
        cls,
        item_dir: Path,
        md_filename: str,
        run_cmd: Optional[Callable[..., Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Parse part index, total parts, continuation index, and time bounds."""
        match = cls._PART_FILE_RE.match(str(md_filename or "").strip())
        if match is None:
            return None
        base_stem = match.group(1)
        part_idx, total_parts = int(match.group(2)), int(match.group(3))
        raw_start, raw_end, raw_cont = (
            match.group(4),
            match.group(5),
            match.group(6),
        )
        cont_idx = int(raw_cont) if raw_cont is not None else 0
        start_sec = (
            int(round(AudioChunkPlanner._parseTimestampSeconds(raw_start)))
            if raw_start
            else None
        )
        end_sec = (
            int(round(AudioChunkPlanner._parseTimestampSeconds(raw_end)))
            if raw_end
            else None
        )
        sib_start, sib_end, m4a_name, probed_dur, dur_src = (
            cls._lookupSiblingSpan(
                item_dir, part_idx, total_parts, run_cmd=run_cmd
            )
        )
        pts_start = cls._lookupPtsStartSec(item_dir, part_idx, total_parts)
        if pts_start is not None:
            eff_start = int(round(pts_start))
        else:
            eff_start = start_sec if start_sec is not None else (sib_start or 0)
        eff_end = end_sec if end_sec is not None else sib_end
        eff_dur: Optional[float] = None
        if probed_dur is not None and probed_dur > 0.0:
            eff_dur = probed_dur
            anchor = pts_start if pts_start is not None else float(eff_start)
            eff_end = int(round(anchor + probed_dur))
        elif eff_end is not None and eff_end > eff_start:
            eff_dur = float(eff_end - eff_start)
            dur_src = dur_src or "filename_span"
        if not m4a_name and raw_start and raw_end:
            m4a_name = AudioChunkPlanner.formatPartChunkFilename(
                part_idx, total_parts, raw_start, raw_end
            )
        desc: Dict[str, Any] = {
            "base_md_name": f"{base_stem}.md",
            "part_index": part_idx,
            "total_parts": total_parts,
            "cont_index": cont_idx,
            "start_sec": eff_start,
            "end_sec": eff_end,
            "duration_sec": eff_dur,
            "duration_source": dur_src or "filename_span",
            "m4a_filename": m4a_name or f"{base_stem}.m4a",
        }
        if pts_start is not None:
            desc["pts_start_sec"] = pts_start
        return desc

    @classmethod
    def _canonicalizeSpeaker(cls, raw_speaker: str, roster: Sequence[str]) -> str:
        """Canonicalize speaker label against nomenclature rules and roster."""
        return ChunkTimestampNormalizer.canonicalizeSpeaker(raw_speaker, roster)

    @classmethod
    def collectSpeakerRoster(cls, item_dir: Path, upto_part: int) -> List[str]:
        """Collect established speaker names from context.md and prior parts."""
        roster: List[str] = []
        ctx_p = item_dir / "context.md"
        if ctx_p.is_file():
            for raw_line in ctx_p.read_text(encoding="utf-8", errors="replace").splitlines():
                norm = raw_line.strip().lstrip("-*+").replace("**", "").strip()
                m_ctx = cls._CTX_PARTICIPANTS_RE.match(norm)
                if m_ctx:
                    for tok in m_ctx.group(1).split(","):
                        spk = cls._canonicalizeSpeaker(tok, ())
                        if spk and spk.upper() != "TBD" and spk not in roster:
                            roster.append(spk)
        if not item_dir.is_dir() or upto_part <= 1:
            return roster
        for child in sorted(item_dir.glob("part*_of_*.md")):
            desc = cls.parseChunkDescriptor(item_dir, child.name)
            if not desc or desc["cont_index"] > 0 or desc["part_index"] >= upto_part:
                continue
            for line in child.read_text(encoding="utf-8", errors="replace").splitlines():
                m_turn = cls._TURN_LINE_RE.match(line)
                if m_turn:
                    raw_spk = m_turn.group(2) or m_turn.group(3) or ""
                    spk = cls._canonicalizeSpeaker(raw_spk, roster)
                    if spk and not spk.lower().startswith("speaker ") and spk not in roster:
                        roster.append(spk)
        return roster

    @classmethod
    def normalizeChunkMarkdown(
        cls,
        markdown_text: str,
        chunk_desc: Optional[Mapping[str, Any]] = None,
        roster: Optional[Sequence[str]] = None,
        min_floor_sec: int = 0,
    ) -> Dict[str, Any]:
        """Normalize clip-relative or cumulative timestamps and speaker labels."""
        return ChunkTimestampNormalizer.normalizeMarkdown(
            markdown_text,
            chunk_desc=chunk_desc,
            roster=roster,
            min_floor_sec=min_floor_sec,
        )

    @classmethod
    def mergeContinuationLines(
        cls,
        base_text: str,
        cont_text: str,
        chunk_desc: Optional[Mapping[str, Any]] = None,
        roster: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """Normalize and merge a continuation payload onto base_text cleanly."""
        return ChunkTimestampNormalizer.mergeContinuation(
            base_text, cont_text, chunk_desc=chunk_desc, roster=roster
        )

    @classmethod
    def isChunkTruncated(
        cls, norm_info: Mapping[str, Any], chunk_desc: Optional[Mapping[str, Any]]
    ) -> bool:
        """Return True when normalized chunk ends early before verified end_sec."""
        if not chunk_desc:
            return False
        start_sec, end_sec = ChunkTimestampNormalizer.resolveBounds(chunk_desc)
        if end_sec is None:
            return False
        dur = end_sec - start_sec
        if dur <= 0 or bool(norm_info.get("has_end_marker")):
            return False
        last_sec = norm_info.get("last_sec")
        if last_sec is None:
            return dur > 120
        tol = max(
            cls.MIN_TRUNCATION_TOLERANCE_SECS,
            min(cls.MAX_TRUNCATION_TOLERANCE_SECS, int(round(dur * 0.10))),
        )
        return (end_sec - int(last_sec)) > tol

    @classmethod
    def _loadContinuationTemplate(cls, projects_root: Path) -> str:
        """Load Mid-Chunk Continuation section from audio/data templates."""
        candidates = (
            Path(projects_root) / "audio" / "data" / "chunk_prompt_templates.md",
            Path(__file__).resolve().parents[5] / "data" / "chunk_prompt_templates.md",
        )
        raw_tpl = ""
        for cand in candidates:
            if cand.is_file():
                raw_tpl = cand.read_text(encoding="utf-8", errors="replace")
                break
        if not raw_tpl:
            raw_tpl = workspace.PromptLoader(
                projects_root=projects_root
            ).readPromptTemplate("audiox_chunk_transcription")
        m_sec = re.search(
            r"^##[ \t]+Mid-Chunk Continuation[ \t]*\n([\s\S]*?)(?=^##[ \t]+|\Z)",
            raw_tpl,
            re.MULTILINE,
        )
        return (m_sec.group(1) if m_sec else raw_tpl).strip()

    @classmethod
    def buildContinuationUpdate(
        cls,
        projects_root: Path,
        item_dir: Path,
        base_md: Path,
        chunk_desc: Mapping[str, Any],
        norm_info: Mapping[str, Any],
        next_cont_idx: int,
        batch_id: str = "",
        model: Optional[str] = "4 Neon",
        gear: str = "MED",
    ) -> Dict[str, Any]:
        """Build SPRINT_UPDATE insert_next batch with clip-local timestamps."""
        root = Path(projects_root).expanduser().resolve()
        cont_md = item_dir / f"{base_md.stem}_cont{next_cont_idx:02d}.md"
        cont_rel = cont_md.resolve().relative_to(root).as_posix()
        p_idx, total = int(chunk_desc["part_index"]), int(chunk_desc["total_parts"])
        start_sec, resolved_end = ChunkTimestampNormalizer.resolveBounds(chunk_desc)
        end_sec = int(resolved_end if resolved_end is not None else chunk_desc["end_sec"])
        last_sec = int(norm_info.get("last_sec") or start_sec)
        master_last = ChunkTimestampNormalizer.formatTimestamp(last_sec)
        master_end = ChunkTimestampNormalizer.formatTimestamp(end_sec)
        clip_last = ChunkTimestampNormalizer.formatClipTimestamp(max(0, last_sec - start_sec))
        clip_end = ChunkTimestampNormalizer.formatClipTimestamp(max(0, end_sec - start_sec))
        rem_sec = max(0, end_sec - last_sec)
        m4a_name = str(chunk_desc.get("m4a_filename") or f"{base_md.stem}.m4a")
        speakers = [str(s) for s in (norm_info.get("speakers") or ()) if str(s).strip()]
        tails = ChunkTimestampNormalizer.relocalizeTailLines(
            norm_info.get("tail_lines") or (), start_sec, max_lines=3, max_chars=220
        )
        raw_stem = re.sub(
            r"[^A-Za-z0-9_.-]+", "-", str(batch_id or f"p{p_idx:02d}-of-{total:02d}")
        ).strip("-")
        raw_stem = re.sub(r"-c\d+$", "", raw_stem)[:20] or f"p{p_idx:02d}"
        cont_id = f"{raw_stem}-c{next_cont_idx}"[:24]
        eff_gear = str(gear or "MED").strip().upper() or "MED"
        eff_model = ChunkPromptRenderer.normalizeModelOption(model, default_model="4 Neon")
        slash_hdr = ChunkPromptRenderer.formatSlashHeader(eff_model, gear=eff_gear)
        gear_prefix = "" if slash_hdr else (f"[{eff_gear}] " if eff_gear != "NONE" else "")
        sec_tpl = cls._loadContinuationTemplate(root)
        roster_line = (
            f"\n- **Speakers:** Keep verified roster ({', '.join(speakers[:5])})."
            if speakers
            else ""
        )
        tail_block = (
            "\n- **Prior Cutoff Turns (continue after without repeating):**\n  "
            + "\n  ".join(tails)
            if tails
            else ""
        )
        rendered = workspace.PromptLoader.hydrateTemplate(
            sec_tpl,
            variables={
                "GEAR_PREFIX": gear_prefix,
                "PART_LABEL": f"{m4a_name} (part {p_idx}/{total})",
                "CLIP_LAST_MMSS": clip_last,
                "CLIP_END_MMSS": clip_end,
                "REMAINING_SECS": rem_sec,
                "ROSTER_LINE": roster_line,
                "LAST_TAIL_BLOCK": tail_block,
                "TARGET_MD_REL": cont_rel,
            },
        )
        lines = [
            ln.rstrip().replace("\x60", "").replace('"', "'")
            for ln in rendered.splitlines()
            if ln.strip()
        ]
        if slash_hdr:
            lines.insert(0, slash_hdr)
        prompt = "\n".join(lines)[: cls.MAX_PROMPT_CHARS]
        batch_entry: Dict[str, Any] = {
            "id": cont_id,
            "title": f"Continue {item_dir.name} part {p_idx:02d}/{total:02d} from {clip_last}",
            "gear": eff_gear,
            "tier": "mechanical",
            "run_tests": False,
            "post_batch_hook": cls.HOOK_SLUG,
            "expected_files": [cont_rel],
            "prompt": prompt,
        }
        if eff_model:
            batch_entry["model"] = eff_model
        return {
            "op": "insert_next",
            "reason": (
                f"Mid-chunk truncation at {master_last} (clip {clip_last}) "
                f"before {master_end} in {base_md.name}"
            ),
            "batches": [batch_entry],
        }

    @classmethod
    def stitchCompleteTranscript(
        cls, projects_root: Path, item_dir: Path, total_parts: int
    ) -> Tuple[Optional[str], int]:
        """Atomically stitch part01..partNN files and promote provenance."""
        from mxy.audio import core  # ItemProvenanceStore

        stitched_rel, found_cnt = (
            ChunkTranscriptRepairer.stitchCompleteTranscript(
                projects_root, item_dir, total_parts
            )
        )
        if stitched_rel:
            resolved_dir = Path(item_dir).expanduser().resolve()
            store = core.ItemProvenanceStore
            has_meta = (resolved_dir / store.ITEM_META_FILENAME).is_file()
            has_bak = (resolved_dir / store.CAPTION_BACKUP_FILENAME).is_file()
            if has_meta or has_bak:
                roster = cls.collectSpeakerRoster(
                    resolved_dir, total_parts + 1
                )
                store.promoteToAudioDiarized(
                    resolved_dir, speaker_roster=roster
                )
        return stitched_rel, found_cnt

    @classmethod
    def _assembleConversationIfEligible(
        cls, projects_root: Path, item_dirs: Sequence[Path]
    ) -> List[str]:
        """Refresh conversation.md when transcript.md and syntheses coexist."""
        return ChunkTranscriptRepairer.assembleConversationIfEligible(
            projects_root, item_dirs
        )

    @classmethod
    def _resolveHookTargets(
        cls,
        root: Path,
        body: Mapping[str, Any],
        resolved_targets: Optional[Sequence[Tuple[str, Path]]],
    ) -> Tuple[Optional[List[Tuple[str, Path]]], Optional[Dict[str, Any]]]:
        """Resolve and sandbox-check batch target paths from body."""
        if resolved_targets is not None:
            return list(resolved_targets), None
        raw_files = body.get("verified_files") or body.get("expected_files") or []
        targets: List[Tuple[str, Path]] = []
        for item in raw_files:
            if not isinstance(item, str) or not item.strip():
                err = {
                    "ok": False, "status_code": 422, "sprint_update": None,
                    "written_files": [], "detail": "Invalid batch target path.",
                }
                return None, err
            abs_p = (root / item.strip()).resolve()
            try:
                rel_p = abs_p.relative_to(root).as_posix()
            except ValueError:
                err = {
                    "ok": False, "status_code": 422, "sprint_update": None,
                    "written_files": [], "detail": f"Path escapes workspace: {item!r}",
                }
                return None, err
            targets.append((rel_p, abs_p))
        return targets, None

    @classmethod
    def _processChunkTarget(
        cls,
        root: Path,
        rel: str,
        tp: Path,
        batch_id: str,
        written: List[str],
        part_groups: Dict[Path, int],
        notes: List[str],
        run_cmd: Optional[Callable[..., Any]] = None,
        model: Optional[str] = "4 Neon",
        gear: str = "MED",
    ) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
        """Normalize or merge one .md chunk target and check truncation."""
        if not tp.is_file() or not tp.read_text(encoding="utf-8", errors="replace").strip():
            return None, {
                "ok": False, "status_code": 422, "sprint_update": None,
                "written_files": [], "detail": f"Missing or empty transcript chunk: {rel}",
            }
        item_dir = tp.parent
        raw_txt = tp.read_text(encoding="utf-8", errors="replace")
        desc = cls.parseChunkDescriptor(item_dir, tp.name, run_cmd=run_cmd)
        if desc is None:
            return None, None
        part_groups[item_dir] = desc["total_parts"]
        roster = cls.collectSpeakerRoster(item_dir, desc["part_index"])
        base_md = item_dir / desc["base_md_name"]
        base_rel = base_md.resolve().relative_to(root).as_posix()
        if desc["cont_index"] > 0 and base_md.is_file():
            existing = base_md.read_text(encoding="utf-8", errors="replace")
            norm_info = cls.mergeContinuationLines(existing, raw_txt, desc, roster=roster)
        else:
            norm_info = cls.normalizeChunkMarkdown(raw_txt, desc, roster=roster)
        prev_base = base_md.read_text(encoding="utf-8", errors="replace") if base_md.is_file() else None
        if norm_info["markdown"] and norm_info["markdown"] != prev_base:
            workspace.AtomicFileWriter.write_text_atomic(base_md, norm_info["markdown"])
            if base_rel not in written and (
                (prev_base is not None and base_md != tp)
                or norm_info["markdown"].strip() != raw_txt.strip()
            ):
                written.append(base_rel)
        if not cls.isChunkTruncated(norm_info, desc):
            return None, None
        next_cont = desc["cont_index"] + 1
        if next_cont > cls.MAX_CONTINUATIONS:
            return None, {
                "ok": False, "status_code": 422, "sprint_update": None,
                "written_files": written,
                "detail": (
                    f"Chunk {base_md.name} still truncated after "
                    f"{cls.MAX_CONTINUATIONS} continuations."
                ),
            }
        upd = cls.buildContinuationUpdate(
            root, item_dir, base_md, desc, norm_info, next_cont,
            batch_id=batch_id, model=model, gear=gear,
        )
        notes.append(
            f"truncated {base_md.name} at {norm_info['last_mmss']} -> queued cont{next_cont:02d}"
        )
        return upd, None

    @classmethod
    def _notifyPipelineChain(
        cls, root: Path, body: Mapping[str, Any]
    ) -> Dict[str, Any]:
        """Advance active multi-wave meeting pipeline when chunk wave finishes."""
        raw_post = body.get("http_post_fn")
        raw_idx = body.get("index_runner")
        post_fn = raw_post if callable(raw_post) else None
        idx_fn = raw_idx if callable(raw_idx) else None
        try:
            return corpus.MeetingPipelineChainer.notifyHookCompleted(
                root,
                cls.HOOK_SLUG,
                body,
                http_post_fn=post_fn,
                index_runner=idx_fn,
            )
        except (OSError, ValueError) as exc:
            return {"chained": False, "reason": "hook_error", "error": str(exc)}

    @classmethod
    def runHook(
        cls,
        projects_root: Path,
        body: Mapping[str, Any],
        resolved_targets: Optional[Sequence[Tuple[str, Path]]] = None,
    ) -> Dict[str, Any]:
        """Execute transcribe_chunk normalization, truncation, and stitching."""
        root = Path(projects_root).expanduser().resolve()
        targets, target_err = cls._resolveHookTargets(root, body, resolved_targets)
        if target_err is not None or targets is None:
            return target_err or {"ok": False, "status_code": 422}

        md_targets = [(rel, tp) for rel, tp in targets if tp.suffix.lower() == ".md"]
        written: List[str] = []
        part_groups: Dict[Path, int] = {}
        item_dirs: List[Path] = []
        pending_update: Optional[Dict[str, Any]] = None
        notes: List[str] = []
        batch_id = str(body.get("batch_id") or body.get("batchId") or "").strip()
        raw_run = body.get("run_cmd")
        run_cmd = raw_run if callable(raw_run) else None
        raw_model = body["model"] if "model" in body else "4 Neon"
        eff_gear = str(body.get("gear") or "MED").strip().upper() or "MED"

        for rel, tp in md_targets:
            if tp.parent not in item_dirs:
                item_dirs.append(tp.parent)
            upd, proc_err = cls._processChunkTarget(
                root, rel, tp, batch_id, written, part_groups, notes,
                run_cmd=run_cmd, model=raw_model, gear=eff_gear,
            )
            if proc_err is not None:
                return proc_err
            if upd is not None and pending_update is None:
                pending_update = upd

        chain_res: Optional[Dict[str, Any]] = None
        if pending_update is None:
            for item_dir, total in part_groups.items():
                stitched_rel, found_cnt = cls.stitchCompleteTranscript(root, item_dir, total)
                if stitched_rel and stitched_rel not in written:
                    written.append(stitched_rel)
                    notes.append(f"stitched {stitched_rel} ({total}/{total} parts)")
                else:
                    notes.append(f"{item_dir.name} ({found_cnt}/{total} parts)")
            for rel_conv in cls._assembleConversationIfEligible(root, item_dirs):
                if rel_conv not in written:
                    written.append(rel_conv)
            chain_res = cls._notifyPipelineChain(root, body)

        summary = "; ".join(notes) if notes else f"verified {len(md_targets)} transcript file(s)"
        return {
            "ok": True,
            "sprint_update": pending_update,
            "written_files": written,
            "pipeline_chain": chain_res,
            "detail": f"transcribe_chunk ok: {summary}.",
        }

    @classmethod
    def repairProjectTimestamps(
        cls,
        projects_root: Path,
        project_name: str = "hcip",
        collections: Optional[Sequence[str]] = None,
        item_paths: Optional[Sequence[str | Path]] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Re-normalize part*_of_*.md timestamps and re-stitch transcript.md offline."""
        return ChunkTranscriptRepairer.repairProjectTimestamps(
            projects_root,
            project_name=project_name,
            collections=collections,
            item_paths=item_paths,
            dry_run=dry_run,
        )

    @classmethod
    def registerWithDispatcher(cls, dispatcher_cls: Any) -> str:
        """Register ChunkTranscriptPostHook on CorpusPostBatchHookDispatcher."""
        return dispatcher_cls.register_hook(
            cls.HOOK_SLUG,
            lambda paths, body: cls.runHook(paths.projects_root, body),
        )

    # Compatibility alias for parseTimestampSeconds until CLEAN-SHIMS.
    parse_timestamp_seconds = parseTimestampSeconds
    # Compatibility alias for parseChunkDescriptor until CLEAN-SHIMS.
    parse_chunk_descriptor = parseChunkDescriptor
    # Compatibility alias for collectSpeakerRoster until CLEAN-SHIMS.
    collect_speaker_roster = collectSpeakerRoster
    # Compatibility alias for normalizeChunkMarkdown until CLEAN-SHIMS.
    normalize_chunk_markdown = normalizeChunkMarkdown
    # Compatibility alias for mergeContinuationLines until CLEAN-SHIMS.
    merge_continuation_lines = mergeContinuationLines
    # Compatibility alias for isChunkTruncated until CLEAN-SHIMS.
    is_chunk_truncated = isChunkTruncated
    # Compatibility alias for buildContinuationUpdate until CLEAN-SHIMS.
    build_continuation_update = buildContinuationUpdate
    # Compatibility alias for stitchCompleteTranscript until CLEAN-SHIMS.
    stitch_complete_transcript = stitchCompleteTranscript
    # Compatibility alias for runHook until CLEAN-SHIMS.
    run_hook = runHook
    # Compatibility alias for registerWithDispatcher until CLEAN-SHIMS.
    register_with_dispatcher = registerWithDispatcher
