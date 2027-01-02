"""Compaction-safe Layer-A and Layer-B meeting wave packer and item scanner."""

import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.audio import chunk, core  # AudioxWorkspacePaths, ChunkTranscriptPostHook  # noqa: E402
from mxy.core import workspace  # AtomicFileWriter  # noqa: E402

from .ConversationAssembler import ConversationAssembler  # noqa: E402
from .CorpusJsonlSanitizer import CorpusJsonlSanitizer  # noqa: E402
from .CorpusLayerPostHook import CorpusLayerPostHook  # noqa: E402
from .ReadinessAuditor import ReadinessAuditor  # noqa: E402


from .MeetingStageScanner import MeetingStageScanner  # noqa: E402

class MeetingWavePacker:
    """Scans meeting stages and packs <600KB Layer-A and Layer-B SPRINT waves."""

    WAVE_DIRNAME: str = "sprint_waves"
    DEFAULT_PROJECT: str = "hcip"
    DEFAULT_COLLECTIONS: Tuple[str, ...] = ("meetings",)
    MAX_BATCHES_PER_WAVE: int = 6
    HARD_CONTEXT_CEILING_BYTES: int = 600_000
    TARGET_CONTEXT_CAP_BYTES: int = 594_000
    EST_LAYER_A_OUT_BYTES: int = 20_000
    EST_LAYER_B_OUT_BYTES: int = 18_000
    EST_CHUNK_OUT_BYTES: int = 14_000
    MIN_PACK_BUDGET_BYTES: int = 6_000
    GEMINI_WEB_PROFILE_REL: str = "config/prompts/profiles/gemini_web.md"
    MAX_BATCH_PROMPT_CHARS: int = 650
    GOVERNANCE_CONTEXT_RELS: Tuple[str, ...] = (
        "AGENTS.md",
        GEMINI_WEB_PROFILE_REL,
        "audio/docs/AGENTS.md",
    )
    SYNTHESIS_RUBRIC_RELS: Tuple[str, ...] = (
        "config/prompts/corpus_recording_synthesis_v28.md",
        "config/prompts/snippets/schema_records_jsonl_9kind.md",
        "config/prompts/snippets/schema_person_mem_story.md",
        "config/prompts/snippets/schema_topics_default_24.md",
    )
    LAYER_B_RUBRIC_RELS: Tuple[str, ...] = (
        "config/prompts/snippets/schema_qa_and_gems_index.md",
    )
    DEFAULT_SYNTHESIS_TIER: str = "standard"
    DEFAULT_SYNTHESIS_MODEL: str = "4 Neon"
    DEFAULT_SYNTHESIS_GEAR: str = "HIGH"
    _SYNTHESIS_TIERS: Mapping[str, Tuple[str, str]] = {
        "frontier": ("4 Carbon", "HIGH"),
        "standard": ("4 Neon", "HIGH"),
        "mechanical": ("4 Neon", "MED"),
        "fast": ("4 Hydrogen", "LOW"),
    }

    def __init__(
        self, paths: Optional[core.AudioxWorkspacePaths] = None
    ) -> None:
        """Bind zero-CWD workspace paths for meeting wave packing."""
        self.paths = paths or core.AudioxWorkspacePaths(
            domain_project=self.DEFAULT_PROJECT
        )
        self._scanner = MeetingStageScanner(paths=self.paths)

    def formatRel(self, target_path: Path) -> str:
        """Format target_path relative to projects_root when contained."""
        root = self.paths.projects_root.resolve()
        resolved = Path(target_path).expanduser().resolve()
        try:
            return resolved.relative_to(root).as_posix()
        except ValueError:
            return resolved.as_posix()

    @classmethod
    def formatContextPackName(
        cls, raw_label: str, wave_idx: Optional[int] = None
    ) -> str:
        """Format a deterministic <=20-char ax_ctx_<slug8>.txt pack filename."""
        return chunk.ChunkPromptRenderer.formatContextPackName(
            raw_label, wave_num=wave_idx
        )

    @classmethod
    def resolveSynthesisTierSpec(
        cls,
        tier: Optional[str] = None,
        model: Optional[str] = None,
    ) -> Dict[str, str]:
        """Resolve synthesis tier and optional model override into spec dict."""
        key = str(tier or cls.DEFAULT_SYNTHESIS_TIER).strip().lower()
        if key not in cls._SYNTHESIS_TIERS:
            allowed = ", ".join(cls._SYNTHESIS_TIERS.keys())
            raise ValueError(
                f"Unsupported synthesis tier {tier!r}; expected one of: {allowed}"
            )
        default_model, gear_lbl = cls._SYNTHESIS_TIERS[key]
        eff_model = chunk.ChunkPromptRenderer.normalizeModelOption(
            model, default_model=default_model
        )
        return {"tier": key, "model": eff_model, "gear": gear_lbl}

    @classmethod
    def hasValidLayerA(cls, item_dir: Path, target_epoch: int = 1) -> bool:
        """Return True when item_dir has an up-to-date Layer-A analysis."""
        return MeetingStageScanner.hasValidLayerA(
            item_dir, target_epoch=target_epoch
        )

    @classmethod
    def hasValidLayerB(
        cls, item_dir: Path, target_version: int, target_epoch: int = 1
    ) -> bool:
        """Return True when item_dir has zero-JSONL summary and versioned details."""
        return MeetingStageScanner.hasValidLayerB(
            item_dir, target_version, target_epoch=target_epoch
        )

    def inspectMeetingItems(
        self,
        project_name: str = DEFAULT_PROJECT,
        collections: Sequence[str] = DEFAULT_COLLECTIONS,
        target_version: Optional[int] = None,
        force: bool = False,
    ) -> Dict[str, Any]:
        """Classify meeting folders across transcribe, Layer-A, and Layer-B."""
        return self._scanner.inspectMeetingItems(
            project_name=project_name,
            collections=collections,
            target_version=target_version,
            force=force,
        )

    def measureInducedContext(
        self,
        context_files: Sequence[str],
        batches: Sequence[Mapping[str, Any]],
        pack_bytes_override: Optional[Dict[str, int]] = None,
        per_batch_out_bytes: int = EST_LAYER_A_OUT_BYTES,
    ) -> int:
        """Compute total induced context bytes across attachments and turns."""
        return self._scanner.measureInducedContext(
            context_files,
            batches,
            pack_bytes_override=pack_bytes_override,
            per_batch_out_bytes=per_batch_out_bytes,
        )

    def resolvePhaseContextFiles(
        self, project_name: str, phase: str
    ) -> List[str]:
        """Resolve unbiased Layer-A vs. spec-grounded Layer-B context files."""
        root = self.paths.projects_root.resolve()
        out: List[str] = []
        for rel in (
            *self.GOVERNANCE_CONTEXT_RELS,
            *self.SYNTHESIS_RUBRIC_RELS,
        ):
            if (root / rel).is_file() and rel not in out:
                out.append(rel)
        if phase == "layer_a":
            primer = (
                self.paths.defaultAudioxRoot(project_name)
                / f"{project_name}_primer.md"
            )
            if primer.is_file():
                rel = self.formatRel(primer)
                if rel not in out:
                    out.append(rel)
            return out
        for rel in self.LAYER_B_RUBRIC_RELS:
            if (root / rel).is_file() and rel not in out:
                out.append(rel)
        data_dir = self.paths.domainDataDir(project_name)
        for cand in (
            data_dir / "spec" / "compiled" / "llm.md",
            data_dir / "finance" / "bom.json",
        ):
            if cand.is_file():
                rel = self.formatRel(cand)
                if rel not in out:
                    out.append(rel)
        return out

    @classmethod
    def compactSourceForBudget(cls, raw_text: str, max_bytes: int) -> str:
        """Trim excess prose to fit max_bytes while preserving RECORDS_JSONL."""
        encoded = raw_text.encode("utf-8")
        if len(encoded) <= max_bytes:
            return raw_text
        marker = "[RECORDS_JSONL]"
        if marker in raw_text:
            head_part, tail_part = raw_text.split(marker, 1)
            jsonl_block = marker + tail_part
            head_budget = max(
                1200, max_bytes - len(jsonl_block.encode("utf-8")) - 120
            )
            trimmed = head_part.encode("utf-8")[:head_budget].decode(
                "utf-8", errors="ignore"
            )
            trimmed = trimmed.rsplit("\n", 1)[0].rstrip()
            return (
                f"{trimmed}\n\n[PROSE COMPACTED FOR <600KB CONTEXT CAP]\n\n"
                f"{jsonl_block.strip()}\n"
            )
        clipped = encoded[: max(1200, max_bytes - 80)].decode(
            "utf-8", errors="ignore"
        )
        return clipped.rsplit("\n", 1)[0].rstrip() + "\n"

    def buildItemSection(
        self, item_dir: Path, phase: str, max_item_bytes: int
    ) -> str:
        """Render one item's attested context and source payload for a wave pack."""
        ctx_p = item_dir / "context.md"
        ctx_txt = (
            ctx_p.read_text(encoding="utf-8", errors="replace")
            .replace("\x60", "")
            .strip()
            if ctx_p.is_file()
            else ""
        )
        if phase == "layer_a":
            src_p, lbl, fallback = (
                item_dir / "transcript.md",
                "VERBATIM TRANSCRIPT",
                "[PENDING TRANSCRIPT STITCH]",
            )
        else:
            an_p = item_dir / "analysis.md"
            src_p = an_p if an_p.is_file() else (item_dir / "summary.md")
            lbl, fallback = (
                "TIMELESS LAYER-A ANALYSIS",
                "[PENDING LAYER-A ANALYSIS]",
            )
        body = (
            src_p.read_text(encoding="utf-8", errors="replace")
            .replace("\x60", "")
            .strip()
            if src_p.is_file()
            else fallback
        )
        header = f"=== MEETING ITEM: {item_dir.name} ({lbl}) ===\n"
        ctx_blk = f"### Attested Context\n\n{ctx_txt}\n\n" if ctx_txt else ""
        overhead = len((header + ctx_blk + "\n\n").encode("utf-8"))
        fitted = self.compactSourceForBudget(
            body, max(1600, max_item_bytes - overhead)
        )
        return f"{header}\n{ctx_blk}### Source Payload\n\n{fitted}\n"

    @classmethod
    def _compactSynthesisPrompt(
        cls,
        phase: str,
        item_name: str,
        exp_files: Sequence[str],
        pack_rel: str,
        ver_int: int,
    ) -> str:
        """Build a <=650-char fallback prompt listing expected_files verbatim."""
        if phase == "layer_a":
            candidate = (
                f"Layer-A for {item_name} from {pack_rel} per attached "
                "corpus_recording_synthesis_v28.md and 9-Kind 24-slug "
                "snippets (0 backticks, USD/CAD, 0 DO-NOT-INGEST). Emit "
                f"[FILE:{exp_files[0]}] (layer_a_epoch: 1, prompt_sha12, "
                "[RECORDS_JSONL])."
            )
        else:
            candidate = (
                f"Layer-B v{ver_int} for {item_name} from {pack_rel} per "
                "attached rubrics (0 backticks, USD/CAD, 0 DO-NOT-INGEST). "
                f"Emit [FILE:{exp_files[0]}] (0 JSONL) and "
                f"[FILE:{exp_files[1]}] ([RECORDS_JSONL] and [QA_INDEX])."
            )
        if len(candidate) <= cls.MAX_BATCH_PROMPT_CHARS:
            return candidate
        tags = " and ".join(f"[FILE:{rel}]" for rel in exp_files)
        minimal = (
            "Follow attached rubrics (0 backticks, USD/CAD, 0 DO-NOT-INGEST). "
            f"Emit {tags}."
        )
        if len(minimal) <= cls.MAX_BATCH_PROMPT_CHARS:
            return minimal
        return f"Emit {tags}."

    @classmethod
    def buildSynthesisPrompt(
        cls,
        phase: str,
        item_name: str,
        item_rel: str,
        pack_rel: str,
        ver_int: int,
        projects_root: Optional[Path] = None,
    ) -> Tuple[List[str], str]:
        """Build expected_files and <=650-char zero-backtick batch prompt."""
        loader = (
            workspace.PromptLoader(projects_root=Path(projects_root))
            if projects_root is not None
            else None
        )
        if phase == "layer_a":
            exp_files = [f"{item_rel}/analysis.md"]
            tpl_key = "corpus_wave_layer_a"
            tpl_vars: Dict[str, Any] = {
                "MASTER_PROMPT_LABEL": "Layer-A Forensic Synthesis",
                "SOURCE_NOTE": f"from {pack_rel}",
                "TARGET_LABEL": item_name,
                "TARGET_DIR": item_rel,
                "SECTION_NOTE": "speaker-blind ",
            }
        else:
            exp_files = [f"{item_rel}/summary.md", f"{item_rel}/details.md"]
            tpl_key = "corpus_wave_layer_b"
            tpl_vars = {
                "TARGET_LABEL": item_name,
                "WAVE_PACK_REL": pack_rel,
                "MASTER_PROMPT_LABEL": "HCIP llm.md and bom.json",
                "VERSION": ver_int,
                "TARGET_DIR": item_rel,
                "EXTRA_INDEX_NOTE": " and [QA_INDEX]",
            }
        rendered = (
            loader.renderPrompt(tpl_key, variables=tpl_vars)
            if loader is not None
            else ""
        ) or workspace.PromptLoader().renderPrompt(tpl_key, variables=tpl_vars)
        flat = (
            " ".join(rendered.split())
            .replace("\x60", "")
            .replace('"', "'")
            .replace("\u2014", "-")
        )
        has_all_targets = all(f"[FILE:{rel}]" in flat for rel in exp_files)
        if (
            not flat
            or len(flat) > cls.MAX_BATCH_PROMPT_CHARS
            or not has_all_targets
        ):
            flat = cls._compactSynthesisPrompt(
                phase, item_name, exp_files, pack_rel, ver_int
            )
        return exp_files, flat

    def _buildWaveBatches(
        self,
        phase: str,
        wave_idx: int,
        ver_int: int,
        pack_rel: str,
        hook: str,
        item_dirs: Sequence[Path],
        tier: Optional[str] = None,
        model: Optional[str] = None,
    ) -> Tuple[List[Dict[str, Any]], List[str]]:
        t_spec = self.resolveSynthesisTierSpec(tier, model=model)
        short = "la" if phase == "layer_a" else "lb"
        batches: List[Dict[str, Any]] = []
        expected_all: List[str] = []
        for idx, item_dir in enumerate(item_dirs, 1):
            exp_files, prompt = self.buildSynthesisPrompt(
                phase,
                item_dir.name,
                self.formatRel(item_dir),
                pack_rel,
                ver_int,
                projects_root=self.paths.projects_root,
            )
            expected_all.extend(exp_files)
            batch_entry: Dict[str, Any] = {
                "id": f"{short}-w{wave_idx:02d}-b{idx:02d}"[:24],
                "title": f"{phase.upper()} {item_dir.name}"[:72],
                "tier": t_spec["tier"],
                "gear": t_spec["gear"],
                "run_tests": False,
                "post_batch_hook": hook,
                "expected_files": exp_files,
                "prompt": prompt,
            }
            if t_spec["model"]:
                batch_entry["model"] = t_spec["model"]
            batches.append(batch_entry)
        return batches, expected_all

    def writeSynthesisWave(
        self,
        project_name: str,
        ax_root: Path,
        phase: str,
        wave_idx: int,
        ver_int: int,
        base_ctx: Sequence[str],
        item_dirs: Sequence[Path],
        dry_run: bool = False,
        precomputed_sections: Optional[Sequence[str]] = None,
        tier: Optional[str] = None,
        model: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Materialize one bounded Layer-A or Layer-B wave pack and SPRINT file."""
        t_spec = self.resolveSynthesisTierSpec(tier, model=model)
        is_la = phase == "layer_a"
        short = "la" if is_la else "lb"
        pack_name = self.formatContextPackName(
            f"{project_name}{short}", wave_idx=wave_idx
        )
        hook = (
            CorpusLayerPostHook.HOOK_LAYER_A
            if is_la
            else CorpusLayerPostHook.HOOK_LAYER_B
        )
        out_est = self.EST_LAYER_A_OUT_BYTES if is_la else self.EST_LAYER_B_OUT_BYTES
        wave_dir = ax_root / self.WAVE_DIRNAME
        pack_p = wave_dir / f"meetings_{phase}_pack_w{wave_idx:02d}.md"
        sprint_p = wave_dir / f"sprint_meetings_{phase}_w{wave_idx:02d}.txt"
        pack_rel, sprint_rel = self.formatRel(pack_p), self.formatRel(sprint_p)
        base_b = self.measureInducedContext(base_ctx, [], per_batch_out_bytes=0)
        turn_oh = len(item_dirs) * (out_est + 780) + 512
        item_cap = max(
            self.MIN_PACK_BUDGET_BYTES // max(1, len(item_dirs)),
            (self.TARGET_CONTEXT_CAP_BYTES - base_b - turn_oh) // max(1, len(item_dirs)),
        )
        secs = (
            list(precomputed_sections)
            if precomputed_sections is not None
            else [self.buildItemSection(d, phase, item_cap) for d in item_dirs]
        )
        hdr = (
            "# Unbiased Layer-A Meeting Transcript Pack"
            if is_la
            else f"# HCIP v{ver_int} Layer-B Meeting Analysis Pack"
        )
        pack_txt = f"{hdr}\n\n" + "\n---\n\n".join(secs).strip() + "\n"
        pack_bytes = len(pack_txt.encode("utf-8"))
        batches, expected_all = self._buildWaveBatches(
            phase,
            wave_idx,
            ver_int,
            pack_rel,
            hook,
            item_dirs,
            tier=t_spec["tier"],
            model=model,
        )
        ctx_files = [*base_ctx, pack_rel]
        sprint_id = f"ax-mt-{short}-w{wave_idx:02d}"[:16]
        lbl = "Layer-A Unbiased Analysis" if is_la else f"Layer-B v{ver_int} Reconciliation"
        manifest: Dict[str, Any] = {
            "sprint_id": sprint_id,
            "title": f"HCIP Meetings Wave {wave_idx:02d}: {lbl} ({len(batches)} item(s))",
            "kind": "corpus",
            "tier": t_spec["tier"],
            "autonomy_mode": "yolo",
            "max_discovery_turns": 0,
            "data_only": True,
            "post_batch_hook": hook,
            "target_projects": [project_name],
            "context_files": ctx_files,
            "batches": batches,
        }
        if t_spec["model"]:
            manifest["model"] = t_spec["model"]
        induced = self.measureInducedContext(
            ctx_files,
            batches,
            pack_bytes_override={pack_rel: pack_bytes},
            per_batch_out_bytes=out_est,
        )
        if not dry_run:
            wave_dir.mkdir(parents=True, exist_ok=True)
            workspace.AtomicFileWriter.write_text_atomic(pack_p, pack_txt)
            workspace.AtomicFileWriter.write_text_atomic(
                sprint_p, "[SPRINT]\n" + json.dumps(manifest, indent=2) + "\n[/SPRINT]\n"
            )
        return {
            "wave_index": wave_idx,
            "phase": phase,
            "sprint_id": sprint_id,
            "pack_name": pack_name,
            "tier": t_spec["tier"],
            "model": t_spec["model"],
            "gear": t_spec["gear"],
            "post_batch_hook": hook,
            "status": "PENDING",
            "item_names": [d.name for d in item_dirs],
            "item_dir_rels": [self.formatRel(d) for d in item_dirs],
            "batch_count": len(batches),
            "wave_pack_bytes": pack_bytes,
            "induced_context_bytes": induced,
            "wave_pack_rel": pack_rel,
            "sprint_file_rel": sprint_rel,
            "expected_files": expected_all,
            "manifest": manifest,
        }

    def packPhaseWaves(
        self,
        project_name: str,
        ax_root: Path,
        phase: str,
        item_dirs: Sequence[Path],
        start_wave_idx: int,
        ver_int: int,
        dry_run: bool,
        outputs: List[str],
        tier: Optional[str] = None,
        model: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Partition item_dirs into <=6-batch, <600KB chained synthesis waves."""
        if not item_dirs:
            return []
        t_spec = self.resolveSynthesisTierSpec(tier, model=model)
        base_ctx = self.resolvePhaseContextFiles(project_name, phase)
        out_est = (
            self.EST_LAYER_A_OUT_BYTES
            if phase == "layer_a"
            else self.EST_LAYER_B_OUT_BYTES
        )
        base_b = self.measureInducedContext(base_ctx, [], per_batch_out_bytes=0)
        avail = max(
            self.MIN_PACK_BUDGET_BYTES + out_est + 900,
            self.TARGET_CONTEXT_CAP_BYTES - base_b,
        )
        groups: List[List[Tuple[Path, str]]] = []
        cur_grp: List[Tuple[Path, str]] = []
        cur_used = 256
        for item_dir in item_dirs:
            turn_cost = out_est + 780
            sec_txt = self.buildItemSection(
                item_dir, phase, max(self.MIN_PACK_BUDGET_BYTES, avail - turn_cost - 512)
            )
            sec_cost = len(sec_txt.encode("utf-8")) + turn_cost
            if cur_grp and (
                len(cur_grp) >= self.MAX_BATCHES_PER_WAVE
                or (cur_used + sec_cost) > avail
            ):
                groups.append(cur_grp)
                cur_grp, cur_used = [(item_dir, sec_txt)], 256 + sec_cost
            else:
                cur_grp.append((item_dir, sec_txt))
                cur_used += sec_cost
        if cur_grp:
            groups.append(cur_grp)

        waves: List[Dict[str, Any]] = []
        for idx, grp in enumerate(groups, start_wave_idx + 1):
            w_entry = self.writeSynthesisWave(
                project_name,
                ax_root,
                phase,
                idx,
                ver_int,
                base_ctx,
                [p for p, _ in grp],
                dry_run=dry_run,
                precomputed_sections=[s for _, s in grp],
                tier=t_spec["tier"],
                model=model,
            )
            outputs.extend([w_entry["wave_pack_rel"], w_entry["sprint_file_rel"]])
            waves.append(w_entry)
        return waves

    def wrapTranscribeWaves(
        self,
        chunk_waves: Sequence[Mapping[str, Any]],
        start_idx: int = 0,
        model: Optional[str] = None,
        gear: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Normalize ChunkWaveManifestBuilder wave dicts into chain descriptors."""
        waves: List[Dict[str, Any]] = []
        for offset, cw in enumerate(chunk_waves, 1):
            w_num = start_idx + offset
            mf = dict(cw["manifest"])
            b_list = [dict(b) for b in (mf.get("batches") or ())]
            if model is not None:
                eff_model = chunk.ChunkPromptRenderer.normalizeModelOption(
                    model, default_model="4 Neon"
                )
            elif "model" in cw:
                eff_model = chunk.ChunkPromptRenderer.normalizeModelOption(
                    cw.get("model"), default_model=""
                )
            elif "model" in mf:
                eff_model = chunk.ChunkPromptRenderer.normalizeModelOption(
                    mf.get("model"), default_model=""
                )
            else:
                eff_model = ""
            raw_gear = gear if gear is not None else (cw.get("gear") or mf.get("gear"))
            eff_gear = chunk.ChunkPromptRenderer.normalizeGearOption(
                raw_gear, default_gear="MED"
            )
            mf["gear"] = eff_gear
            for b_item in b_list:
                b_item["gear"] = eff_gear
            if eff_model:
                mf["model"] = eff_model
                for b_item in b_list:
                    b_item["model"] = eff_model
            else:
                mf.pop("model", None)
                for b_item in b_list:
                    b_item.pop("model", None)
            mf["batches"] = b_list
            item_name = Path(str(cw["item_dir_rel"])).name
            raw_pack = str(cw.get("pack_name") or "").strip()
            pack_name = (
                raw_pack
                if raw_pack and not raw_pack.startswith("ax_po_")
                else self.formatContextPackName(item_name, wave_idx=w_num)
            )
            exp_all = [
                rel for b in b_list for rel in (b.get("expected_files") or ())
            ]
            ind = self.measureInducedContext(
                mf.get("context_files") or (),
                b_list,
                per_batch_out_bytes=self.EST_CHUNK_OUT_BYTES,
            )
            waves.append(
                {
                    "wave_index": w_num,
                    "phase": "transcribe",
                    "sprint_id": str(cw["sprint_id"]),
                    "pack_name": pack_name,
                    "tier": str(cw.get("tier") or mf.get("tier") or "mechanical"),
                    "model": eff_model,
                    "gear": eff_gear,
                    "post_batch_hook": chunk.ChunkTranscriptPostHook.HOOK_SLUG,
                    "status": "PENDING",
                    "item_names": [item_name],
                    "item_dir_rels": [str(cw["item_dir_rel"])],
                    "batch_count": len(b_list),
                    "wave_pack_bytes": 0,
                    "induced_context_bytes": ind,
                    "wave_pack_rel": "",
                    "sprint_file_rel": str(cw["sprint_file_rel"]),
                    "expected_files": exp_all,
                    "manifest": mf,
                }
            )
        return waves

    # Compatibility alias for formatRel until CLEAN-SHIMS.
    format_rel = formatRel
    # Compatibility alias for resolveSynthesisTierSpec until CLEAN-SHIMS.
    resolve_synthesis_tier_spec = resolveSynthesisTierSpec
    # Compatibility alias for hasValidLayerA until CLEAN-SHIMS.
    has_valid_layer_a = hasValidLayerA
    # Compatibility alias for hasValidLayerB until CLEAN-SHIMS.
    has_valid_layer_b = hasValidLayerB
    # Compatibility alias for inspectMeetingItems until CLEAN-SHIMS.
    inspect_meeting_items = inspectMeetingItems
    # Compatibility alias for measureInducedContext until CLEAN-SHIMS.
    measure_induced_context = measureInducedContext
    # Compatibility alias for resolvePhaseContextFiles until CLEAN-SHIMS.
    resolve_phase_context_files = resolvePhaseContextFiles
    # Compatibility alias for compactSourceForBudget until CLEAN-SHIMS.
    compact_source_for_budget = compactSourceForBudget
    # Compatibility alias for buildItemSection until CLEAN-SHIMS.
    build_item_section = buildItemSection
    # Compatibility alias for buildSynthesisPrompt until CLEAN-SHIMS.
    build_synthesis_prompt = buildSynthesisPrompt
    # Compatibility alias for writeSynthesisWave until CLEAN-SHIMS.
    write_synthesis_wave = writeSynthesisWave
    # Compatibility alias for packPhaseWaves until CLEAN-SHIMS.
    pack_phase_waves = packPhaseWaves
    # Compatibility alias for wrapTranscribeWaves until CLEAN-SHIMS.
    wrap_transcribe_waves = wrapTranscribeWaves
