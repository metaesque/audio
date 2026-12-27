"""32-tok/sec chunk wave budgeter, raw-file spec builder, and manifest writer."""

import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
import urllib.parse

_LIB_PYTHON = Path(__file__).resolve().parents[3]
_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
for _p in (_COMMON_LIB, _LIB_PYTHON):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.core import workspace  # AtomicFileWriter  # noqa: E402

from .AudioChunkPlanner import AudioChunkPlanner  # noqa: E402
from .ChunkPromptRenderer import ChunkPromptRenderer  # noqa: E402


class ChunkWavePacker:
    """Packs chunk lists into <=6-batch, <=380k-token corpus SPRINT waves."""

    POST_BATCH_HOOK: str = "transcribe_chunk"
    DEFAULT_TIER: str = "mechanical"
    DEFAULT_MODEL: str = "4 Neon"
    DEFAULT_GEAR: str = "MED"
    RAW_FILE_ROUTE: str = "/raw-file"
    WAVE_DIRNAME: str = "sprint_waves"
    MAX_CHUNKS_PER_WAVE: int = 6
    AUDIO_TOKENS_PER_SEC: int = 32
    MAX_WAVE_TOKENS: int = 380000
    EST_CHUNK_TEXT_TOKENS: int = 5000
    EST_WAVE_BRIEF_TOKENS: int = 4000
    HASH_CHUNK_BYTES: int = 65536

    _PART_M4A_RE = re.compile(
        r"^part(\d+)_of_(\d+)_(\d{2}h\d{2}m\d{2}s)_to_(\d{2}h\d{2}m\d{2}s)\.m4a$",
        re.IGNORECASE,
    )

    @classmethod
    def buildRawFileSpec(
        cls, file_path: Path, rel_path: str, base_url: str = ""
    ) -> Dict[str, Any]:
        """Build streaming GET /raw-file attachment metadata for one chunk."""
        norm_rel = str(rel_path).replace("\\", "/").lstrip("./")
        hasher = hashlib.sha256()
        total_bytes = 0
        with Path(file_path).open("rb") as handle:
            while True:
                buf = handle.read(cls.HASH_CHUNK_BYTES)
                if not buf:
                    break
                hasher.update(buf)
                total_bytes += len(buf)
        encoded = urllib.parse.quote(norm_rel, safe="/_.-")
        route = f"{cls.RAW_FILE_ROUTE}?rel_path={encoded}"
        clean_base = str(base_url or "").strip().rstrip("/")
        fname = Path(file_path).name
        return {
            "name": fname,
            "upload_name": fname,
            "rel_path": norm_rel,
            "mime_type": "audio/mp4",
            "size_bytes": total_bytes,
            "sha256_12": hasher.hexdigest()[:12],
            "is_binary": True,
            "raw_url": f"{clean_base}{route}" if clean_base else route,
        }

    @classmethod
    def chunkDurationSec(cls, chunk_meta: Mapping[str, Any]) -> float:
        """Return chunk duration in seconds from verified metadata or span."""
        raw_dur = chunk_meta.get("duration_sec")
        if raw_dur is not None and float(raw_dur) > 0.0:
            return float(raw_dur)
        s_sec = chunk_meta.get("start_sec")
        e_sec = chunk_meta.get("end_sec")
        if s_sec is not None and e_sec is not None and float(e_sec) > float(s_sec):
            return float(e_sec) - float(s_sec)
        match = cls._PART_M4A_RE.match(str(chunk_meta.get("filename") or ""))
        if match:
            st = AudioChunkPlanner._parseTimestampSeconds(match.group(3))
            en = AudioChunkPlanner._parseTimestampSeconds(match.group(4))
            if en > st:
                return float(en - st)
        return 1800.0

    @classmethod
    def partitionWaveChunks(
        cls, chunks: Sequence[Mapping[str, Any]]
    ) -> List[Tuple[List[Mapping[str, Any]], float, int]]:
        """Pack up to 6 sequential chunks within the 380k token wave budget."""
        groups: List[Tuple[List[Mapping[str, Any]], float, int]] = []
        cur: List[Mapping[str, Any]] = []
        cur_dur, cur_tok = 0.0, cls.EST_WAVE_BRIEF_TOKENS
        for c_meta in chunks:
            dur = cls.chunkDurationSec(c_meta)
            c_tok = (
                int(round(dur * cls.AUDIO_TOKENS_PER_SEC))
                + cls.EST_CHUNK_TEXT_TOKENS
            )
            if cur and (
                len(cur) >= cls.MAX_CHUNKS_PER_WAVE
                or cur_tok + c_tok > cls.MAX_WAVE_TOKENS
            ):
                groups.append((cur, cur_dur, cur_tok))
                cur, cur_dur, cur_tok = [], 0.0, cls.EST_WAVE_BRIEF_TOKENS
            cur.append(c_meta)
            cur_dur += dur
            cur_tok += c_tok
        if cur:
            groups.append((cur, cur_dur, cur_tok))
        return groups

    @classmethod
    def _buildChunkBatchEntry(
        cls,
        builder: Any,
        item_dir: Path,
        c_meta: Mapping[str, Any],
        by_part: Mapping[int, Mapping[str, Any]],
        eff_pack: str,
        eff_model: str,
        raw_specs: List[Dict[str, Any]],
        eff_gear: str = DEFAULT_GEAR,
    ) -> Dict[str, Any]:
        """Build one isolated per-batch chunk entry and append raw_file_spec."""
        p_idx, total = int(c_meta["part_index"]), int(c_meta["total_parts"])
        m4a_p = item_dir / str(c_meta["filename"])
        m4a_rel = builder._formatRel(m4a_p)
        md_rel = builder._formatRel(item_dir / str(c_meta["md_filename"]))
        if m4a_p.is_file():
            raw_specs.append(cls.buildRawFileSpec(m4a_p, m4a_rel))
        prev_c = by_part.get(
            p_idx - 1, {"part_index": p_idx - 1, "total_parts": total}
        )
        prev_md = builder.resolveTranscribedChunk(item_dir, prev_c) or (
            item_dir / str(prev_c["md_filename"])
            if prev_c.get("md_filename")
            else None
        )
        carry = builder.extractPreviousChunkCarry(prev_md) if p_idx > 1 else None
        prompt = builder.buildChunkBatchPrompt(
            c_meta,
            md_rel,
            builder.isRestaurantActive(c_meta),
            carry,
            projects_root=builder.paths.projects_root,
            context_pack_name=eff_pack,
            gear=eff_gear,
            model=eff_model,
        )
        entry: Dict[str, Any] = {
            "id": f"p{p_idx:02d}-of-{total:02d}"[:24],
            "title": f"Transcribe {item_dir.name} part {p_idx:02d}/{total:02d}",
            "tier": cls.DEFAULT_TIER,
            "gear": eff_gear,
            "run_tests": False,
            "post_batch_hook": cls.POST_BATCH_HOOK,
            "input_files": [m4a_rel],
            "expected_files": [md_rel],
            "prompt": prompt,
        }
        if eff_model:
            entry["model"] = eff_model
        return entry

    @classmethod
    def buildWaveSprintDict(
        cls,
        builder: Any,
        project_name: str,
        item_dir: Path,
        wave_num: int,
        wave_chunks: Sequence[Mapping[str, Any]],
        all_chunks: Sequence[Mapping[str, Any]],
        brief_rel: str,
        sprint_prefix: str = "ax-tr",
        pack_name: str = "",
        model: Optional[str] = None,
        gear: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        """Build one corpus SPRINT manifest dict and raw-file attachment list."""
        sprint_id = f"{sprint_prefix}-w{wave_num:02d}"[:16]
        eff_pack = pack_name or ChunkPromptRenderer.formatContextPackName(
            item_dir.name, wave_num
        )
        eff_model = ChunkPromptRenderer.normalizeModelOption(
            model, default_model=cls.DEFAULT_MODEL
        )
        eff_gear = ChunkPromptRenderer.normalizeGearOption(
            gear, default_gear=cls.DEFAULT_GEAR
        )
        ctx_files = ["AGENTS.md", "config/prompts/profiles/gemini_web.md", brief_rel]
        raw_specs: List[Dict[str, Any]] = []
        by_part = {int(c["part_index"]): c for c in all_chunks}
        batches = [
            cls._buildChunkBatchEntry(
                builder,
                item_dir,
                c_meta,
                by_part,
                eff_pack,
                eff_model,
                raw_specs,
                eff_gear=eff_gear,
            )
            for c_meta in wave_chunks
        ]
        manifest: Dict[str, Any] = {
            "sprint_id": sprint_id,
            "title": f"Transcribe {item_dir.name} ({len(wave_chunks)} chunk(s))",
            "kind": "corpus",
            "tier": cls.DEFAULT_TIER,
            "gear": eff_gear,
            "autonomy_mode": "yolo",
            "max_discovery_turns": 0,
            "data_only": True,
            "post_batch_hook": cls.POST_BATCH_HOOK,
            "target_projects": [project_name],
            "context_files": ctx_files,
            "batches": batches,
        }
        if eff_model:
            manifest["model"] = eff_model
        return manifest, raw_specs

    @classmethod
    def emitItemWaves(
        cls,
        builder: Any,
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
        wave_dir = ax_root / cls.WAVE_DIRNAME
        waves: List[Dict[str, Any]] = []
        wave_counter = start_wave_idx
        writer = workspace.AtomicFileWriter
        tag = f"_{scope_slug}" if scope_slug else ""
        eff_model = ChunkPromptRenderer.normalizeModelOption(
            model, default_model=cls.DEFAULT_MODEL
        )
        eff_gear = ChunkPromptRenderer.normalizeGearOption(
            gear, default_gear=cls.DEFAULT_GEAR
        )
        for sub_chunks, dur_sec, est_tok in cls.partitionWaveChunks(untranscribed):
            wave_counter += 1
            pack_name = ChunkPromptRenderer.formatContextPackName(
                item_dir.name, wave_counter
            )
            brief_p = wave_dir / f"chunk_brief{tag}_w{wave_counter:02d}_{item_dir.name}.md"
            sprint_p = wave_dir / f"sprint_transcribe{tag}_w{wave_counter:02d}_{item_dir.name}.txt"
            brief_rel = builder._formatRel(brief_p)
            sprint_rel = builder._formatRel(sprint_p)
            brief_txt = builder.renderWaveBrief(
                project_name,
                item_dir,
                sub_chunks,
                profile_plan,
                context_pack_name=pack_name,
            )
            sprint_dict, raw_specs = cls.buildWaveSprintDict(
                builder,
                project_name,
                item_dir,
                wave_counter,
                sub_chunks,
                all_chunks,
                brief_rel,
                sprint_prefix=sprint_prefix,
                pack_name=pack_name,
                model=model,
                gear=eff_gear,
            )
            sprint_block = "[SPRINT]\n" + json.dumps(sprint_dict, indent=2) + "\n[/SPRINT]\n"
            if not dry_run:
                wave_dir.mkdir(parents=True, exist_ok=True)
                writer.write_text_atomic(brief_p, brief_txt)
                writer.write_text_atomic(sprint_p, sprint_block)
            outputs.extend([brief_rel, sprint_rel])
            waves.append(
                {
                    "wave_index": wave_counter,
                    "sprint_id": sprint_dict["sprint_id"],
                    "pack_name": pack_name,
                    "tier": cls.DEFAULT_TIER,
                    "model": eff_model,
                    "gear": eff_gear,
                    "item_dir_rel": item_dir_rel,
                    "batch_count": len(sprint_dict["batches"]),
                    "audio_duration_sec": round(dur_sec, 2),
                    "est_wave_tokens": est_tok,
                    "brief_rel": brief_rel,
                    "sprint_file_rel": sprint_rel,
                    "raw_file_specs": raw_specs,
                    "manifest": sprint_dict,
                }
            )
        return waves
