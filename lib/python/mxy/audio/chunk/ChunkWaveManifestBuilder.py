"""Auto-profile FFmpeg chunk preparer and transcribe_chunk wave builder."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, TextIO, Tuple
import urllib.parse

_LIB_PYTHON = Path(__file__).resolve().parents[3]
_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
for _p in (_COMMON_LIB, _LIB_PYTHON):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core  # AudioxProjectConfig, AudioxWorkspacePaths  # noqa: E402
from mxy.core import log, workspace  # AtomicFileWriter, ProgressColumn, ProgressTable  # noqa: E402

from .AudioChunkPlanner import AudioChunkPlanner  # noqa: E402
from .ChunkPromptRenderer import ChunkPromptRenderer  # noqa: E402
from .FfmpegChunkEngine import FfmpegChunkEngine  # noqa: E402


from .ChunkWavePacker import ChunkWavePacker  # noqa: E402

class ChunkWaveManifestBuilder:
    """Prepares profile='auto' chunks and emits transcribe_chunk SPRINT waves."""

    DEFAULT_COLLECTIONS: Tuple[str, ...] = ("meetings", "moonshots", "misc")
    POST_BATCH_HOOK: str = "transcribe_chunk"
    DEFAULT_TIER: str = "mechanical"
    DEFAULT_MODEL: str = "4 Neon"
    DEFAULT_GEAR: str = "MED"
    RAW_FILE_ROUTE: str = "/raw-file"
    WAVE_DIRNAME: str = "sprint_waves"
    QUEUE_FILENAME: str = "corpus_chunk_transcribe_queue.json"
    MAX_CHUNKS_PER_WAVE: int = 6
    AUDIO_TOKENS_PER_SEC: int = 32
    MAX_WAVE_TOKENS: int = 380000
    EST_CHUNK_TEXT_TOKENS: int = 5000
    EST_WAVE_BRIEF_TOKENS: int = 4000
    MAX_BATCH_PROMPT_CHARS: int = ChunkPromptRenderer.MAX_PROMPT_CHARS
    MAX_PROPER_NOUN_HINTS: int = 28
    CARRY_LINE_COUNT: int = 4
    HASH_CHUNK_BYTES: int = 65536

    _PART_M4A_RE = re.compile(
        r"^part(\d+)_of_(\d+)_(\d{2}h\d{2}m\d{2}s)_to_(\d{2}h\d{2}m\d{2}s)\.m4a$", re.IGNORECASE
    )
    _DIARIZED_TURN_RE = re.compile(
        r"^\s*(?:[-*+]\s+)?\[(\d{1,3}:\d{2}(?::\d{2})?)\]\s+"
        r"(?:\*\*([^*\n]{2,64}?)(?::\*\*|\*\*:)|([^:\[\]\n*]{2,64}?):)\s+(.+)$"
    )
    _NO_SPEECH_RE = re.compile(r"\bNO_FURTHER_SPEECH\b", re.IGNORECASE)

    def __init__(
        self, paths: Optional[core.AudioxWorkspacePaths] = None,
        engine: Optional[FfmpegChunkEngine] = None
    ) -> None:
        """Bind AudioxWorkspacePaths and injectable FfmpegChunkEngine."""
        self.paths = paths or core.AudioxWorkspacePaths()
        self.engine = engine or FfmpegChunkEngine(emit_stdout=False)

    def _formatRel(self, target_path: Path) -> str:
        """Format target_path relative to projects_root when contained."""
        root = self.paths.projects_root.resolve()
        resolved = Path(target_path).expanduser().resolve()
        try:
            return resolved.relative_to(root).as_posix()
        except ValueError:
            return resolved.as_posix()

    @classmethod
    def buildRawFileSpec(
        cls, file_path: Path, rel_path: str, base_url: str = ""
    ) -> Dict[str, Any]:
        """Build streaming GET /raw-file attachment metadata for one chunk."""
        return ChunkWavePacker.buildRawFileSpec(
            file_path, rel_path, base_url=base_url
        )

    @classmethod
    def _resolveCollectionScope(
        cls, collections: Optional[Sequence[str]] = None
    ) -> Tuple[Tuple[str, ...], str, str, str]:
        """Return normalized collections, scope slug, sprint prefix, and queue file."""
        cleaned: List[str] = []
        for raw in collections or ():
            for token in str(raw or "").split(","):
                slug = token.strip()
                if slug and slug not in cleaned:
                    cleaned.append(slug)
        cols = tuple(cleaned) if cleaned else cls.DEFAULT_COLLECTIONS
        if cols == cls.DEFAULT_COLLECTIONS:
            return cols, "", "ax-tr", cls.QUEUE_FILENAME
        scope_slug = "_".join(cols)
        short = (
            "mt"
            if cols == ("meetings",)
            else (re.sub(r"[^a-z0-9]+", "", scope_slug.lower())[:4] or "sc")
        )
        return (
            cols,
            scope_slug,
            f"ax-{short}-tr",
            f"corpus_{scope_slug}_chunk_transcribe_queue.json",
        )

    def discoverPendingItems(
        self,
        project_name: str = "hcip",
        collections: Optional[Sequence[str]] = None,
    ) -> List[Path]:
        """Return sorted item dirs having original.m4a without transcript.md."""
        ax_root = self.paths.defaultAudioxRoot(project_name)
        if not ax_root.is_dir():
            return []
        cols, _, _, _ = self._resolveCollectionScope(collections)
        excluded = core.AudioxProjectConfig.loadExcludedItems(
            self.paths, project_name=project_name, audio_root=ax_root
        )
        pending: List[Path] = []
        seen: set[Path] = set()
        for col in cols:
            col_dir = ax_root / col
            if not col_dir.is_dir():
                continue
            for item_dir in sorted(col_dir.iterdir()):
                if not item_dir.is_dir() or item_dir.name.startswith((".", "_")):
                    continue
                if core.AudioxProjectConfig.isItemExcluded(
                    item_dir.name, excluded, collection=col
                ):
                    continue
                resolved = item_dir.resolve()
                if resolved in seen:
                    continue
                tr_p = item_dir / "transcript.md"
                has_tr = tr_p.is_file() and tr_p.stat().st_size > 0
                if (item_dir / "original.m4a").is_file() and not has_tr:
                    seen.add(resolved)
                    pending.append(item_dir)
        return pending

    @classmethod
    def _parseExistingChunks(
        cls, item_dir: Path, timeline: Sequence[Tuple[float, str]]
    ) -> List[Dict[str, Any]]:
        """Hydrate complete on-disk chunk metadata from progress.json or m4a."""
        prog_p = item_dir / FfmpegChunkEngine.PROGRESS_FILENAME
        if prog_p.is_file():
            try:
                prog = json.loads(prog_p.read_text(encoding="utf-8"))
                chunks = prog.get("chunks") or []
                if (
                    prog.get("phase") == "completed"
                    and chunks
                    and all((item_dir / str(c.get("filename") or "")).is_file() for c in chunks)
                ):
                    return [dict(c) for c in chunks]
            except (OSError, ValueError):
                pass
        by_idx: Dict[int, Tuple[int, float, float, Path]] = {}
        expected_total: Optional[int] = None
        for cand in sorted(item_dir.glob("part*_of_*.m4a")):
            match = cls._PART_M4A_RE.match(cand.name)
            if not match or not cand.is_file() or cand.stat().st_size <= 0:
                continue
            idx, total = int(match.group(1)), int(match.group(2))
            expected_total = total if expected_total is None else expected_total
            if total != expected_total:
                return []
            s_sec = AudioChunkPlanner._parseTimestampSeconds(match.group(3))
            e_sec = AudioChunkPlanner._parseTimestampSeconds(match.group(4))
            by_idx[idx] = (total, s_sec, e_sec, cand)
        if not expected_total or len(by_idx) != expected_total:
            return []
        rebuilt: List[Dict[str, Any]] = []
        for idx in range(1, expected_total + 1):
            if idx not in by_idx:
                return []
            total, s_sec, e_sec, path = by_idx[idx]
            rebuilt.append(
                AudioChunkPlanner.buildChunkMetadata(
                    idx, total, s_sec, e_sec, size_bytes=path.stat().st_size, timeline=timeline
                )
            )
        return rebuilt

    def ensureItemChunks(
        self, item_dir: Path, force_rechunk: bool = False, dry_run: bool = False
    ) -> Dict[str, Any]:
        """Ensure profile='auto' .m4a chunks exist for item_dir/original.m4a."""
        orig_p = item_dir / "original.m4a"
        plan = AudioChunkPlanner.resolveProfileTimeline(
            profile=AudioChunkPlanner.PROFILE_AUTO, context_path=item_dir / "context.md"
        )
        timeline = plan["timeline_tuples"]
        existing = [] if force_rechunk else self._parseExistingChunks(item_dir, timeline)
        if existing:
            hydrated = self.engine.ensureChunkDurations(
                item_dir, existing, persist=not dry_run
            )
            return {
                "item_dir": item_dir, "chunked_now": False,
                "profile_plan": plan, "chunks": hydrated,
            }
        if dry_run:
            chunk_sec = AudioChunkPlanner.chunkSecondsFromMinutes(
                None, profile=plan["base_profile"]
            )
            try:
                total_sec = float(self.engine.getDurationSeconds(orig_p.resolve()))
            except (
                OSError,
                RuntimeError,
                ValueError,
                KeyError,
                TypeError,
                subprocess.SubprocessError,
            ):
                total_sec = 0.0
            eff_sec = total_sec if total_sec > 0.0 else chunk_sec
            planned = AudioChunkPlanner.buildPlannedChunks(
                eff_sec, chunk_sec, overlap=0.0, timeline=timeline
            )
            return {
                "item_dir": item_dir, "chunked_now": False,
                "profile_plan": plan, "chunks": planned,
            }
        res = self.engine.processAudioFile(orig_p, profile=AudioChunkPlanner.PROFILE_AUTO)
        if res.get("phase") != "completed":
            err = res.get("error") or res.get("phase")
            raise RuntimeError(f"FFmpeg chunking failed for {item_dir.name}: {err}")
        return {
            "item_dir": item_dir, "chunked_now": True,
            "profile_plan": plan, "chunks": [dict(c) for c in (res.get("chunks") or [])],
        }

    @classmethod
    def isRestaurantActive(
        cls, chunk_meta: Mapping[str, Any], profile_plan: Optional[Mapping[str, Any]] = None
    ) -> bool:
        """Return True when restaurant_suppress covers any slice of chunk."""
        profs = list(chunk_meta.get("acoustic_profiles") or ())
        if chunk_meta.get("acoustic_profile"):
            profs.append(str(chunk_meta["acoustic_profile"]))
        rest = AudioChunkPlanner.PROFILE_RESTAURANT_SUPPRESS
        if rest in profs:
            return True
        if profile_plan:
            start_s = float(chunk_meta.get("start_sec") or 0.0)
            end_s = float(chunk_meta.get("end_sec") or start_s)
            spec = AudioChunkPlanner.resolveChunkFilterSpec(
                start_s, end_s, profile_plan.get("timeline_tuples") or ()
            )
            return rest in (spec.get("profiles") or ())
        return False

    @classmethod
    def computeCheckpoints(
        cls,
        start_sec: float,
        end_sec: float,
        duration_sec: Optional[float] = None,
    ) -> List[str]:
        """Compute 5 natural 0-based clip playback checkpoints from [00:00]."""
        return ChunkPromptRenderer.computeClipCheckpoints(
            start_sec, end_sec, duration_sec=duration_sec
        )

    @classmethod
    def extractProperNounHints(
        cls, rough_text: str, max_terms: int = MAX_PROPER_NOUN_HINTS
    ) -> List[str]:
        """Extract deduplicated capitalized proper-noun hints from rough text."""
        return ChunkPromptRenderer.extractProperNounHints(
            rough_text, max_terms=max_terms
        )

    @classmethod
    def resolveTranscribedChunk(
        cls, item_dir: Path, chunk_meta: Mapping[str, Any]
    ) -> Optional[Path]:
        """Return validated on-disk partXX_of_YY.md path if complete, else None."""
        p_idx = int(chunk_meta.get("part_index") or 0)
        tot = int(chunk_meta.get("total_parts") or 0)
        prefix = f"part{p_idx:02d}_of_{tot:02d}_"
        if p_idx > 0 and tot > 0:
            for pending in item_dir.glob(f"{prefix}*"):
                low = pending.name.lower()
                if low.endswith(".partial.md") or "_cont" in low:
                    return None
        cands: List[Path] = []
        md_name = str(chunk_meta.get("md_filename") or "").strip()
        if md_name:
            cands.append(item_dir / md_name)
        if p_idx > 0 and tot > 0:
            for extra in sorted(item_dir.glob(f"{prefix}*.md")):
                if extra not in cands:
                    cands.append(extra)
        for cand in cands:
            if not cand.is_file() or cand.is_symlink() or cand.stat().st_size <= 0:
                continue
            txt = cand.read_text(encoding="utf-8", errors="replace").strip()
            if not txt or txt.splitlines()[0].strip().upper().startswith("COMPACTED"):
                continue
            if cls._NO_SPEECH_RE.search(txt) or any(
                cls._DIARIZED_TURN_RE.match(ln.replace("\x60", "").strip())
                for ln in txt.splitlines()
            ):
                return cand
        return None

    @classmethod
    def extractPreviousChunkCarry(
        cls, prev_md_path: Optional[Path]
    ) -> Dict[str, Any]:
        """Extract established speaker roster and trailing 4 lines from k-1."""
        return ChunkPromptRenderer.extractPreviousCarry(
            prev_md_path, max_lines=cls.CARRY_LINE_COUNT
        )

    def _loadPrimerAndVocab(self, project_name: str, audiox_root: Path) -> Tuple[str, List[str]]:
        """Load scrubbed entity primer text and project domainVocab terms."""
        cfg = core.AudioxProjectConfig.loadProjectConfig(
            self.paths, project_name=project_name, audio_root=audiox_root
        )
        raw_file = audiox_root / "audiox_project.json"
        raw_vocab: Sequence[Any] = ()
        if raw_file.is_file():
            try:
                parsed = json.loads(raw_file.read_text(encoding="utf-8"))
                raw_vocab = ((parsed.get("defaults") or {}).get("domainVocab")) or ()
            except (OSError, ValueError):
                raw_vocab = ()
        vocab_src = (
            cfg.get("domainVocab")
            or (cfg.get("defaults") or {}).get("domainVocab")
            or raw_vocab
        )
        vocab_list = [str(v).replace("\x60", "").strip() for v in vocab_src if str(v).strip()]
        resolved = core.AudioxProjectConfig.resolveContextAttachments(
            self.paths, project_name=project_name, audio_root=audiox_root, primer_only=True
        )
        primer_texts: List[str] = []
        for entry in resolved.get("files") or ():
            if not isinstance(entry, Mapping):
                continue
            if entry.get("content"):
                primer_texts.append(str(entry["content"]).replace("\x60", "").strip())
            elif entry.get("path") and Path(entry["path"]).is_file():
                txt = Path(entry["path"]).read_text(encoding="utf-8", errors="replace")
                primer_texts.append(txt.replace("\x60", "").strip())
        return "\n\n".join(t for t in primer_texts if t), vocab_list

    def _renderChunkScheduleLines(
        self,
        item_dir: Path,
        chunks: Sequence[Mapping[str, Any]],
        profile_plan: Mapping[str, Any],
    ) -> List[str]:
        """Format per-chunk clip playback checkpoints and speaker carry lines."""
        rest_flags: Dict[int, bool] = {}
        carries: Dict[int, Mapping[str, Any]] = {}
        for c_meta in chunks:
            p_idx, tot = int(c_meta["part_index"]), int(c_meta["total_parts"])
            rest_flags[p_idx] = self.isRestaurantActive(c_meta, profile_plan)
            if p_idx > 1:
                prev_meta = next(
                    (x for x in chunks if int(x["part_index"]) == p_idx - 1),
                    {"part_index": p_idx - 1, "total_parts": tot, "md_filename": ""},
                )
                prev_p = self.resolveTranscribedChunk(item_dir, prev_meta)
                if prev_p is None and prev_meta.get("md_filename"):
                    prev_p = item_dir / str(prev_meta["md_filename"])
                carries[p_idx] = self.extractPreviousChunkCarry(prev_p)
        return ChunkPromptRenderer.formatScheduleSection(
            chunks, rest_flags, carries
        )

    def renderWaveBrief(
        self,
        project_name: str,
        item_dir: Path,
        chunks: Sequence[Mapping[str, Any]],
        profile_plan: Mapping[str, Any],
        context_pack_name: str = "",
    ) -> str:
        """Render zero-backtick wave brief from chunk_prompt_templates.md."""
        ax_root = self.paths.defaultAudioxRoot(project_name)
        ctx_p = item_dir / "context.md"
        ctx_txt = (
            ctx_p.read_text(encoding="utf-8", errors="replace").replace("\x60", "").strip()
            if ctx_p.is_file()
            else "No context.md provided."
        )
        rough_p = item_dir / "recorder_rough.txt"
        rough_txt = (
            rough_p.read_text(encoding="utf-8", errors="replace")
            if rough_p.is_file()
            else ""
        )
        primer_txt, vocab_list = self._loadPrimerAndVocab(project_name, ax_root)
        return ChunkPromptRenderer.renderWaveBrief(
            item_name=item_dir.name,
            context_text=ctx_txt,
            vocab_list=vocab_list,
            primer_text=primer_txt,
            noun_hints=self.extractProperNounHints(rough_txt),
            schedule_lines=self._renderChunkScheduleLines(
                item_dir, chunks, profile_plan
            ),
            any_restaurant=any(
                self.isRestaurantActive(c, profile_plan) for c in chunks
            ),
            context_pack_name=context_pack_name,
            projects_root=self.paths.projects_root,
        )

    @classmethod
    def buildChunkBatchPrompt(
        cls,
        chunk_meta: Mapping[str, Any],
        target_md_rel: str,
        restaurant_active: bool = False,
        prev_carry: Optional[Mapping[str, Any]] = None,
        projects_root: Optional[Path] = None,
        context_pack_name: str = "ax_ctx_context.txt",
        gear: str = DEFAULT_GEAR,
        model: Optional[str] = DEFAULT_MODEL,
    ) -> str:
        """Build structured multi-line chunk batch prompt via ChunkPromptRenderer."""
        return ChunkPromptRenderer.buildChunkPrompt(
            chunk_meta=chunk_meta,
            target_md_rel=target_md_rel,
            restaurant_active=restaurant_active,
            prev_carry=prev_carry,
            context_pack_name=context_pack_name,
            gear=gear,
            projects_root=projects_root,
            model=model,
        )

    def _emitItemWaves(
        self,
        project_name: str,
        ax_root: Path,
        item_dir: Path,
        item_dir_rel: str,
        untranscribed: Sequence[Mapping[str, Any]],
        all_chunks: Sequence[Mapping[str, Any]],
        profile_plan: Mapping[str, Any],
        start_wave_idx: int,
        dry_run: bool,
        outputs: List[str],
        scope_slug: str = "",
        sprint_prefix: str = "ax-tr",
        model: Optional[str] = None,
        gear: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Write bounded <=6-chunk, <=380k-token wave brief and SPRINT files."""
        return ChunkWavePacker.emitItemWaves(
            self,
            project_name,
            ax_root,
            item_dir,
            item_dir_rel,
            untranscribed,
            all_chunks,
            profile_plan,
            start_wave_idx,
            dry_run,
            outputs,
            scope_slug=scope_slug,
            sprint_prefix=sprint_prefix,
            model=model,
            gear=gear,
        )

    def buildSprintWaves(
        self,
        project_name: str = "hcip",
        collections: Optional[Sequence[str]] = None,
        prep_only: bool = False,
        force_rechunk: bool = False,
        dry_run: bool = False,
        model: Optional[str] = None,
        progress_stream: Optional[TextIO] = None,
        json_mode: bool = False,
        gear: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Prepare auto-profile chunks and emit pre-seeded transcribe waves."""
        ax_root = self.paths.defaultAudioxRoot(project_name)
        cols, scope_slug, sprint_prefix, queue_name = self._resolveCollectionScope(collections)
        eff_model = ChunkPromptRenderer.normalizeModelOption(
            model, default_model=self.DEFAULT_MODEL
        )
        eff_gear = ChunkPromptRenderer.normalizeGearOption(
            gear, default_gear=self.DEFAULT_GEAR
        )
        pending_dirs = self.discoverPendingItems(project_name, collections=cols)
        prepared_items: List[Dict[str, Any]] = []
        waves_out: List[Dict[str, Any]] = []
        outputs: List[str] = []
        prog = log.ProgressTable(
            title="AudioX Chunk Wave Prep",
            total=len(pending_dirs),
            columns=[
                log.ProgressColumn.indexColumn(len(pending_dirs)),
                log.ProgressColumn("item", label="item", width=32, align="left"),
                log.ProgressColumn("chunks", label="chunks", width=8, align="right"),
                log.ProgressColumn("waves", label="waves", width=6, align="right"),
                log.ProgressColumn("tok", label="est_tok", width=9, align="right", fmt=",d"),
                log.ProgressColumn.elapsedColumn(),
            ],
            every=1, stream=progress_stream, json_mode=json_mode,
            quiet=json_mode, eager_header=True,
        ) if (pending_dirs and not json_mode) else None
        if prog is not None:
            prog.start()
        for item_dir in pending_dirs:
            prep = self.ensureItemChunks(item_dir, force_rechunk=force_rechunk, dry_run=dry_run)
            all_chunks = prep["chunks"]
            untranscribed = [
                c for c in all_chunks if self.resolveTranscribedChunk(item_dir, c) is None
            ]
            item_rec = {
                "item_dir_rel": self._formatRel(item_dir),
                "acoustic_profile": prep["profile_plan"]["base_profile"],
                "active_profiles": prep["profile_plan"]["active_profiles"],
                "chunked_now": prep["chunked_now"],
                "total_chunks": len(all_chunks),
                "completed_chunks": len(all_chunks) - len(untranscribed),
                "pending_chunks": len(untranscribed),
            }
            prepared_items.append(item_rec)
            if prep["chunked_now"]:
                for c_meta in all_chunks:
                    outputs.append(self._formatRel(item_dir / str(c_meta["filename"])))
            item_waves: List[Dict[str, Any]] = []
            if not prep_only and untranscribed:
                item_waves = self._emitItemWaves(
                    project_name, ax_root, item_dir, item_rec["item_dir_rel"],
                    untranscribed, all_chunks, prep["profile_plan"], len(waves_out),
                    dry_run, outputs, scope_slug=scope_slug,
                    sprint_prefix=sprint_prefix, model=model, gear=eff_gear,
                )
                waves_out.extend(item_waves)
            if prog is not None:
                prog.step(
                    item=item_dir.name,
                    chunks=f"{len(untranscribed)}/{len(all_chunks)}",
                    waves=len(item_waves),
                    tok=sum(int(w.get("est_wave_tokens") or 0) for w in item_waves),
                )
        queue_p = ax_root / queue_name
        queue_rel = self._formatRel(queue_p)
        summary = {
            "schema_version": 1,
            "kind": "audiox_chunk_transcription_queue",
            "project": project_name,
            "collections": list(cols),
            "model": eff_model,
            "gear": eff_gear,
            "prep_only": prep_only,
            "dry_run": dry_run,
            "pending_item_count": len(prepared_items),
            "wave_count": len(waves_out),
            "items": prepared_items,
            "waves": waves_out,
            "outputs": outputs if prep_only else [*outputs, queue_rel],
        }
        if not prep_only and not dry_run:
            ax_root.mkdir(parents=True, exist_ok=True)
            workspace.AtomicFileWriter.write_text_atomic(
                queue_p, json.dumps(summary, indent=2) + "\n"
            )
        return summary

    # Compatibility alias for buildRawFileSpec until CLEAN-SHIMS.
    build_raw_file_spec = buildRawFileSpec
    # Compatibility alias for discoverPendingItems until CLEAN-SHIMS.
    discover_pending_items = discoverPendingItems
    # Compatibility alias for ensureItemChunks until CLEAN-SHIMS.
    ensure_item_chunks = ensureItemChunks
    # Compatibility alias for isRestaurantActive until CLEAN-SHIMS.
    is_restaurant_active = isRestaurantActive
    # Compatibility alias for computeCheckpoints until CLEAN-SHIMS.
    compute_checkpoints = computeCheckpoints
    # Compatibility alias for extractProperNounHints until CLEAN-SHIMS.
    extract_proper_noun_hints = extractProperNounHints
    # Compatibility alias for resolveTranscribedChunk until CLEAN-SHIMS.
    resolve_transcribed_chunk = resolveTranscribedChunk
    # Compatibility alias for extractPreviousChunkCarry until CLEAN-SHIMS.
    extract_previous_chunk_carry = extractPreviousChunkCarry
    # Compatibility alias for renderWaveBrief until CLEAN-SHIMS.
    render_wave_brief = renderWaveBrief
    # Compatibility alias for buildChunkBatchPrompt until CLEAN-SHIMS.
    build_chunk_batch_prompt = buildChunkBatchPrompt
    # Compatibility alias for buildSprintWaves until CLEAN-SHIMS.
    build_sprint_waves = buildSprintWaves
