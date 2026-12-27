"""Autonomous multi-wave HCIP meeting chainer with auto-chat rotation."""

import os
import subprocess
import json
from pathlib import Path
import shutil
import sys
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.audio import chunk, core  # AudioxWorkspacePaths, ChunkWaveManifestBuilder  # noqa: E402
from mxy.core import workspace  # AtomicFileWriter  # noqa: E402

from .ChainLockRecoverer import ChainLockRecoverer, LedgerLookupFn  # noqa: E402
from .CorpusLayerPostHook import CorpusLayerPostHook  # noqa: E402
from .MeetingWavePacker import MeetingWavePacker  # noqa: E402
from .PipelineFinalizer import IndexRunnerFn, PipelineFinalizer, RunCmdFn  # noqa: E402
from .PipelinePreflight import PipelinePreflight  # noqa: E402
from .ReadinessAuditor import ReadinessAuditor  # noqa: E402
from .SpeakerPatcher import SpeakerPatcher  # noqa: E402

HttpPostFn = Callable[[str, Mapping[str, Any], Mapping[str, str]], Dict[str, Any]]
IndexRunnerFn = Callable[[Path, str], Dict[str, Any]]

HttpPostFn = Callable[[str, Mapping[str, Any], Mapping[str, str]], Dict[str, Any]]
IndexRunnerFn = Callable[[Path, str], Dict[str, Any]]

HttpPostFn = Callable[[str, Mapping[str, Any], Mapping[str, str]], Dict[str, Any]]
IndexRunnerFn = Callable[[Path, str], Dict[str, Any]]


class MeetingPipelineChainer:
    """Plans, chains, auto-rotates, and finalizes multi-wave meeting sprints."""

    QUEUE_FILENAME: str = "corpus_meetings_pipeline_queue.json"
    WAVE_DIRNAME: str = MeetingWavePacker.WAVE_DIRNAME
    DEFAULT_PROJECT: str = MeetingWavePacker.DEFAULT_PROJECT
    DEFAULT_COLLECTIONS: Tuple[str, ...] = MeetingWavePacker.DEFAULT_COLLECTIONS
    MAX_BATCHES_PER_WAVE: int = MeetingWavePacker.MAX_BATCHES_PER_WAVE
    HARD_CONTEXT_CEILING_BYTES: int = MeetingWavePacker.HARD_CONTEXT_CEILING_BYTES
    TARGET_CONTEXT_CAP_BYTES: int = MeetingWavePacker.TARGET_CONTEXT_CAP_BYTES
    EST_LAYER_A_OUT_BYTES: int = MeetingWavePacker.EST_LAYER_A_OUT_BYTES
    EST_LAYER_B_OUT_BYTES: int = MeetingWavePacker.EST_LAYER_B_OUT_BYTES
    EST_CHUNK_OUT_BYTES: int = MeetingWavePacker.EST_CHUNK_OUT_BYTES

    def __init__(
        self,
        paths: Optional[core.AudioxWorkspacePaths] = None,
        chunk_builder: Optional[chunk.ChunkWaveManifestBuilder] = None,
        speaker_patcher: Optional[SpeakerPatcher] = None,
        wave_packer: Optional[MeetingWavePacker] = None,
        clock_fn: Callable[[], float] = time.time,
        ledger_lookup: Optional[LedgerLookupFn] = None,
        queue_lookup: Optional[ChainLockRecoverer.QueueLookupFn] = None,
    ) -> None:
        """Bind zero-CWD workspace paths, wave packer, and speaker gate."""
        self.paths = paths or core.AudioxWorkspacePaths(domain_project=self.DEFAULT_PROJECT)
        self.chunk_builder = chunk_builder or chunk.ChunkWaveManifestBuilder(paths=self.paths)
        self.speaker_patcher = speaker_patcher or SpeakerPatcher(paths=self.paths)
        self.wave_packer = wave_packer or MeetingWavePacker(paths=self.paths)
        self._clock_fn = clock_fn
        self._ledger_lookup = ledger_lookup
        self._queue_lookup = queue_lookup

    @classmethod
    def resolveWorkspacePython(
        cls,
        projects_root: Optional[Path] = None,
        env: Optional[Mapping[str, str]] = None,
        sys_executable: Optional[str] = None,
        which_fn: Callable[[str], Optional[str]] = shutil.which,
    ) -> str:
        """Resolve active workspace venv python3 ahead of /usr/bin/python3."""
        return PipelineFinalizer.resolveWorkspacePython(
            projects_root=projects_root,
            env=env,
            sys_executable=sys_executable,
            which_fn=which_fn,
        )

    def queueStatePath(self, project_name: str = DEFAULT_PROJECT) -> Path:
        """Return persistent multi-wave pipeline queue JSON path for project."""
        return (self.paths.defaultAudioxRoot(project_name) / self.QUEUE_FILENAME)

    def inspectMeetingItems(
        self, project_name: str = DEFAULT_PROJECT, collections: Sequence[str] = DEFAULT_COLLECTIONS,
        target_version: Optional[int] = None, force: bool = False
    ) -> Dict[str, Any]:
        """Classify meeting folders across transcribe, Layer-A, and Layer-B."""
        return self.wave_packer.inspectMeetingItems(
            project_name=project_name, collections=collections, target_version=target_version,
            force=force
        )

    def measureInducedContext(
        self, context_files: Sequence[str], batches: Sequence[Mapping[str, Any]],
        pack_bytes_override: Optional[Dict[str, int]] = None,
        per_batch_out_bytes: int = EST_LAYER_A_OUT_BYTES
    ) -> int:
        """Compute total induced context bytes across attachments and turns."""
        return self.wave_packer.measureInducedContext(
            context_files=context_files, batches=batches, pack_bytes_override=pack_bytes_override,
            per_batch_out_bytes=per_batch_out_bytes
        )

    @staticmethod
    def _buildPlanBase(
        project_name: str, cols: List[str], ver_int: int, t_spec: Mapping[str, str],
        model: Optional[str], transcribe_only: bool, repair_timestamps: bool,
        strict_all_speakers: bool, ts_repair: Mapping[str, Any], scan: Mapping[str, Any],
        part: Mapping[str, Any]
    ) -> Dict[str, Any]:
        """Assemble shared pipeline plan metadata and partitioned scan counts."""
        clean_la = part["clean_layer_a_dirs"]
        clean_lb = part["clean_layer_b_dirs"]
        deferred = part["deferred_items"]
        return {
            "project": project_name,
            "collections": cols,
            "target_version": ver_int,
            "synthesis_tier": t_spec["tier"],
            "synthesis_model": t_spec["model"],
            "synthesis_gear": t_spec["gear"],
            "model_override": model,
            "transcribe_only": bool(transcribe_only),
            "repair_timestamps": bool(repair_timestamps),
            "strict_all_speakers": bool(strict_all_speakers),
            "timestamp_repair": dict(ts_repair),
            "deferred_sanitize": deferred,
            "speaker_gate": part["speaker_gate"],
            "scan": {
                "total_items": len(scan["items"]),
                "excluded_count": int(scan.get("excluded_count") or 0),
                "pending_transcribe": len(scan["pending_transcribe_dirs"]),
                "pending_layer_a": 0 if transcribe_only else len(clean_la),
                "pending_layer_b": 0 if transcribe_only else len(clean_lb),
                "deferred_sanitize": len(deferred),
            },
        }

    def buildPipelinePlan(
        self, project_name: str = DEFAULT_PROJECT, collections: Sequence[str] = DEFAULT_COLLECTIONS,
        target_version: Optional[int] = None, allow_unknown_speakers: bool = False,
        transcribe_only: bool = False, force: bool = False, dry_run: bool = False,
        tier: Optional[str] = None, model: Optional[str] = None, repair_timestamps: bool = True,
        strict_all_speakers: bool = False, gear: Optional[str] = None
    ) -> Dict[str, Any]:
        """Build ordered transcribe, Layer-A, and Layer-B chained wave plan."""
        t_spec = MeetingWavePacker.resolveSynthesisTierSpec(tier, model=model)
        eff_tr_gear = chunk.ChunkPromptRenderer.normalizeGearOption(
            gear, default_gear="MED"
        )
        norm_cols = list(ReadinessAuditor.normalizeCollections(collections))
        ts_repair = PipelinePreflight.runTimestampRepair(
            self.paths.projects_root, project_name=project_name, collections=norm_cols,
            dry_run=dry_run, enabled=repair_timestamps
        )
        scan = self.inspectMeetingItems(
            project_name, norm_cols, target_version=target_version, force=force
        )
        ver_int, cols = int(scan["target_version"]), list(scan["collections"])
        part = PipelinePreflight.partitionSynthesisItems(
            self.speaker_patcher, project_name, cols, scan, allow_unknown=allow_unknown_speakers,
            strict_all=strict_all_speakers, transcribe_only=transcribe_only, dry_run=dry_run
        )
        base_out = self._buildPlanBase(
            project_name, cols, ver_int, t_spec, model, transcribe_only,
            repair_timestamps, strict_all_speakers, ts_repair, scan, part,
        )
        base_out["transcribe_gear"] = eff_tr_gear
        outputs: List[str] = (
            [] if dry_run else list(ts_repair.get("written_files") or ())
        )
        if part["blocked"]:
            return {
                **base_out, "ok": False, "blocked": True,
                "wave_count": 0, "waves": [],
                "outputs": list(dict.fromkeys(outputs)),
            }
        ax_root = self.paths.defaultAudioxRoot(project_name)
        waves: List[Dict[str, Any]] = []
        if scan["pending_transcribe_dirs"]:
            c_res = self.chunk_builder.buildSprintWaves(
                project_name=project_name, collections=cols,
                dry_run=dry_run, model=model, gear=eff_tr_gear,
            )
            outputs.extend(c_res.get("outputs") or ())
            waves.extend(
                self.wave_packer.wrapTranscribeWaves(
                    c_res.get("waves") or (), model=model, gear=eff_tr_gear
                )
            )
        if not transcribe_only:
            for phase, dirs in (
                ("layer_a", part["clean_layer_a_dirs"]),
                ("layer_b", part["clean_layer_b_dirs"]),
            ):
                waves.extend(
                    self.wave_packer.packPhaseWaves(
                        project_name, ax_root, phase, dirs, len(waves),
                        ver_int, dry_run, outputs,
                        tier=t_spec["tier"], model=model,
                    )
                )
        return {
            **base_out, "ok": True, "blocked": False,
            "wave_count": len(waves), "waves": waves,
            "outputs": list(dict.fromkeys(outputs)),
        }

    @staticmethod
    def _defaultIndexRunner(
        projects_root: Path,
        project_name: str,
        run_cmd: Optional[RunCmdFn] = None,
    ) -> Dict[str, Any]:
        """Delegate corpus index script invocation to PipelineFinalizer."""
        return PipelineFinalizer.runCorpusIndexScript(
            projects_root, project_name, run_cmd=run_cmd
        )

    def finalizePipeline(
        self,
        project_name: str = DEFAULT_PROJECT,
        collections: Sequence[str] = DEFAULT_COLLECTIONS,
        index_runner: Optional[IndexRunnerFn] = None,
        dry_run: bool = False,
        run_cmd: Optional[RunCmdFn] = None,
    ) -> Dict[str, Any]:
        """Stitch conversation.md, compile conversation.html, and refresh indexes."""
        return PipelineFinalizer.finalizePipeline(
            self.paths,
            project_name=project_name,
            collections=collections,
            index_runner=index_runner,
            run_cmd=run_cmd,
            dry_run=dry_run,
        )

    @staticmethod
    def _buildQueueStateDict(
        plan: Mapping[str, Any],
        status: str,
        allow_unknown: bool,
        enqueue_mode: str,
        bridge_url: str,
        active_idx: int,
        waves: List[Dict[str, Any]],
        finalization: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Build persistent JSON state dictionary for active meeting chain."""
        return {
            "schema_version": 1,
            "kind": "audiox_meetings_pipeline_chain",
            "project": plan["project"],
            "collections": plan["collections"],
            "target_version": plan["target_version"],
            "synthesis_tier": plan.get(
                "synthesis_tier", MeetingWavePacker.DEFAULT_SYNTHESIS_TIER
            ),
            "synthesis_model": plan.get(
                "synthesis_model", MeetingWavePacker.DEFAULT_SYNTHESIS_MODEL
            ),
            "synthesis_gear": plan.get(
                "synthesis_gear", MeetingWavePacker.DEFAULT_SYNTHESIS_GEAR
            ),
            "transcribe_gear": plan.get("transcribe_gear", "MED"),
            "model_override": plan.get("model_override"),
            "transcribe_only": bool(plan.get("transcribe_only")),
            "repair_timestamps": bool(plan.get("repair_timestamps", True)),
            "strict_all_speakers": bool(plan.get("strict_all_speakers", False)),
            "deferred_sanitize": list(plan.get("deferred_sanitize") or ()),
            "status": status,
            "allow_unknown_speakers": allow_unknown,
            "enqueue_mode": enqueue_mode,
            "bridge_url": bridge_url,
            "active_wave_index": active_idx,
            "wave_count": len(waves),
            "waves": waves,
            "finalization": finalization,
        }

    @staticmethod
    def _stampStagedMeta(
        wave: Dict[str, Any], staged: Mapping[str, Any], staged_at: float
    ) -> None:
        """Record staged_at and composer-queue identifiers onto an enqueued wave."""
        wave["staged_at"] = int(staged_at)
        resp = staged.get("response")
        if not isinstance(resp, Mapping):
            return
        item = resp.get("item") if isinstance(resp.get("item"), Mapping) else resp
        if item.get("seq") is not None:
            wave["composer_seq"] = item["seq"]
        item_id = str(item.get("id") or item.get("item_id") or "").strip()
        if item_id:
            wave["composer_item_id"] = item_id

    def startPipeline(
        self,
        project_name: str = DEFAULT_PROJECT,
        collections: Sequence[str] = DEFAULT_COLLECTIONS,
        target_version: Optional[int] = None,
        allow_unknown_speakers: bool = False,
        transcribe_only: bool = False,
        force: bool = False,
        dry_run: bool = False,
        plan_only: bool = False,
        enqueue_mode: str = "send",
        bridge_url: str = SpeakerPatcher.DEFAULT_BRIDGE_URL,
        http_post_fn: Optional[HttpPostFn] = None,
        index_runner: Optional[IndexRunnerFn] = None,
        tier: Optional[str] = None,
        model: Optional[str] = None,
        repair_timestamps: bool = True,
        strict_all_speakers: bool = False,
        gear: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Recover stale locks, plan multi-wave chain, and enqueue Wave 1."""
        q_path = self.queueStatePath(project_name)
        rec = ChainLockRecoverer.recoverQueueFile(
            self.paths.projects_root,
            q_path,
            ledger_lookup=self._ledger_lookup,
            clock_fn=self._clock_fn,
            dry_run=dry_run,
            queue_lookup=self._queue_lookup,
            allow_unsent_recovery=True,
        )
        lock_rec = rec if rec.get("recovered") else None
        plan = self.buildPipelinePlan(
            project_name=project_name,
            collections=collections,
            target_version=target_version,
            allow_unknown_speakers=allow_unknown_speakers,
            transcribe_only=transcribe_only,
            force=force,
            dry_run=dry_run,
            tier=tier,
            model=model,
            repair_timestamps=repair_timestamps,
            strict_all_speakers=strict_all_speakers,
            gear=gear,
        )
        if plan["blocked"] or dry_run or plan_only:
            return {
                **plan,
                "enqueued_wave": None,
                "finalization": None,
                "lock_recovery": lock_rec,
            }
        waves = list(plan["waves"])
        q_rel = self.wave_packer.formatRel(q_path)
        q_path.parent.mkdir(parents=True, exist_ok=True)
        if not waves:
            fin = (
                self._buildTranscribeOnlyFinalization()
                if transcribe_only
                else self.finalizePipeline(
                    project_name, collections, index_runner=index_runner
                )
            )
            idle = self._buildQueueStateDict(
                plan, "COMPLETED", allow_unknown_speakers,
                enqueue_mode, bridge_url, 0, [], fin,
            )
            workspace.AtomicFileWriter.write_json_atomic(q_path, idle)
            return {
                **plan, "queue_rel": q_rel, "enqueued_wave": None,
                "finalization": fin, "lock_recovery": lock_rec,
            }
        waves[0]["status"] = "ENQUEUED"
        staged = SpeakerPatcher.stageWaveToBridge(
            self.paths.projects_root, waves[0], bridge_url=bridge_url,
            http_post_fn=http_post_fn, mode=enqueue_mode, target_selector="new",
        )
        self._stampStagedMeta(waves[0], staged, self._clock_fn())
        running = self._buildQueueStateDict(
            plan, "RUNNING", allow_unknown_speakers,
            enqueue_mode, bridge_url, 1, waves,
        )
        workspace.AtomicFileWriter.write_json_atomic(q_path, running)
        return {
            **plan, "queue_rel": q_rel, "enqueued_wave": staged,
            "finalization": None, "lock_recovery": lock_rec,
        }

    def _isWaveSatisfiedOnDisk(self, wave: Mapping[str, Any]) -> bool:
        """Return True when all expected_files for wave exist non-empty."""
        return ChainLockRecoverer.isWaveSatisfiedOnDisk(
            self.paths.projects_root, wave
        )

    def _refreshWaveBeforeEnqueue(
        self, state: Mapping[str, Any], next_wave: Dict[str, Any]
    ) -> Dict[str, Any]:
        phase = str(next_wave.get("phase") or "")
        if phase not in ("layer_a", "layer_b"):
            return next_wave
        root = self.paths.projects_root.resolve()
        proj = str(state.get("project") or self.DEFAULT_PROJECT)
        ver_int = int(
            state.get("target_version") or CorpusLayerPostHook.DEFAULT_PROJECT_VERSION
        )
        eff_tier = str(
            next_wave.get("tier")
            or state.get("synthesis_tier")
            or MeetingWavePacker.DEFAULT_SYNTHESIS_TIER
        )
        eff_model: Optional[str] = None
        if state.get("model_override") is not None:
            eff_model = str(state.get("model_override"))
        elif "model" in next_wave:
            eff_model = str(next_wave.get("model") or "")
        elif "synthesis_model" in state:
            eff_model = str(state.get("synthesis_model") or "")
        base_ctx = self.wave_packer.resolvePhaseContextFiles(proj, phase)
        dirs = [root / str(r) for r in (next_wave.get("item_dir_rels") or ())]
        return self.wave_packer.writeSynthesisWave(
            proj,
            self.paths.defaultAudioxRoot(proj),
            phase,
            int(next_wave["wave_index"]),
            ver_int,
            base_ctx,
            dirs,
            dry_run=False,
            tier=eff_tier,
            model=eff_model,
        )

    def _checkMidChainSpeakers(
        self,
        project_name: str,
        state: Dict[str, Any],
        waves: List[Dict[str, Any]],
        cur_wave: Mapping[str, Any],
        next_idx: int,
        q_path: Path,
    ) -> Optional[Dict[str, Any]]:
        """Repair timestamps and gate or partition synthesis after transcription."""
        next_wave = waves[next_idx]
        if cur_wave.get("phase") != "transcribe" or next_wave.get("phase") not in (
            "layer_a",
            "layer_b",
        ):
            return None
        cols = state.get("collections") or self.DEFAULT_COLLECTIONS
        PipelinePreflight.runTimestampRepair(
            self.paths.projects_root,
            project_name=project_name,
            collections=cols,
            dry_run=False,
            enabled=bool(state.get("repair_timestamps", True)),
        )
        syn_names = [
            nm for w in waves[next_idx:] for nm in (w.get("item_names") or ())
        ]
        gate = self.speaker_patcher.evaluateWaveGate(
            project_name=project_name,
            collections=cols,
            queued_items=syn_names,
            allow_unknown=bool(state.get("allow_unknown_speakers")),
            dry_run=False,
        )
        if not gate["blocked"]:
            return None
        if not state.get("strict_all_speakers"):
            flagged = {
                str(f["item_name"]) for f in (gate.get("flagged_items") or ())
            }
            kept: List[Dict[str, Any]] = []
            for w in waves[next_idx:]:
                pairs = [
                    (nm, rel)
                    for nm, rel in zip(
                        w.get("item_names") or (), w.get("item_dir_rels") or ()
                    )
                    if nm not in flagged
                ]
                if pairs:
                    w["item_names"] = [p[0] for p in pairs]
                    w["item_dir_rels"] = [p[1] for p in pairs]
                    kept.append(w)
            if kept:
                waves[next_idx:] = kept
                state["deferred_sanitize"] = list(
                    gate.get("flagged_items") or ()
                )
                state["speaker_gate"] = gate
                return None
        next_wave["status"] = "BLOCKED_SPEAKERS"
        state.update(
            {"status": "BLOCKED_SPEAKERS", "speaker_gate": gate, "waves": waves}
        )
        workspace.AtomicFileWriter.write_json_atomic(q_path, state)
        return {"chained": False, "action": "blocked_speakers", "speaker_gate": gate}

    @staticmethod
    def _buildTranscribeOnlyFinalization() -> Dict[str, Any]:
        """Return lightweight completion summary for transcribe-only runs."""
        return PipelineFinalizer.buildTranscribeOnlyFinalization()

    def _completePipelineQueue(
        self,
        project_name: str,
        state: Dict[str, Any],
        waves: List[Dict[str, Any]],
        completed_wave: int,
        q_path: Path,
        index_runner: Optional[IndexRunnerFn],
    ) -> Dict[str, Any]:
        """Finalize active queue state when the last scheduled wave completes."""
        fin = (
            self._buildTranscribeOnlyFinalization()
            if state.get("transcribe_only")
            else self.finalizePipeline(
                project_name,
                state.get("collections") or self.DEFAULT_COLLECTIONS,
                index_runner=index_runner,
            )
        )
        state.update(
            {"status": "COMPLETED", "waves": waves, "finalization": fin}
        )
        workspace.AtomicFileWriter.write_json_atomic(q_path, state)
        return {
            "chained": True,
            "action": "pipeline_completed",
            "completed_wave": completed_wave,
            "finalization": fin,
        }

    def advancePipeline(
        self,
        project_name: str = DEFAULT_PROJECT,
        hook_slug: str = "",
        sprint_id: str = "",
        http_post_fn: Optional[HttpPostFn] = None,
        index_runner: Optional[IndexRunnerFn] = None,
    ) -> Dict[str, Any]:
        """Advance active queue when Wave k completes and auto-rotate Wave k+1."""
        q_path = self.queueStatePath(project_name)
        if not q_path.is_file():
            return {"chained": False, "reason": "no_queue_file"}
        try:
            state = json.loads(q_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"chained": False, "reason": "invalid_queue_json"}
        if state.get("status") not in ("RUNNING", "RECOVERED"):
            return {"chained": False, "reason": "pipeline_not_running"}

        waves: List[Dict[str, Any]] = list(state.get("waves") or ())
        cur_wave = next(
            (
                w
                for w in waves
                if (sprint_id and w.get("sprint_id") == sprint_id)
                or (not sprint_id and w.get("status") in ("ENQUEUED", "INTERRUPTED"))
            ),
            None,
        )
        if cur_wave is None:
            return {"chained": False, "reason": "no_matching_wave"}
        if hook_slug and cur_wave.get("post_batch_hook") != hook_slug:
            return {"chained": False, "reason": "hook_mismatch"}
        if not self._isWaveSatisfiedOnDisk(cur_wave):
            rec = ChainLockRecoverer.recoverQueueFile(
                self.paths.projects_root,
                q_path,
                ledger_lookup=self._ledger_lookup,
                clock_fn=self._clock_fn,
                queue_lookup=self._queue_lookup,
            )
            if rec.get("recovered"):
                return {
                    "chained": False, "reason": "stale_lock_recovered",
                    "wave_index": int(cur_wave["wave_index"]), "recovery": rec,
                }
            return {
                "chained": False, "reason": "wave_in_progress",
                "wave_index": int(cur_wave["wave_index"]),
            }

        cur_wave["status"] = "COMPLETED"
        next_idx = next(
            (
                i
                for i, w in enumerate(waves)
                if w.get("status") == "PENDING"
                and int(w["wave_index"]) > int(cur_wave["wave_index"])
            ),
            None,
        )
        if next_idx is None:
            return self._completePipelineQueue(
                project_name, state, waves,
                int(cur_wave["wave_index"]), q_path, index_runner,
            )
        blk = self._checkMidChainSpeakers(
            project_name, state, waves, cur_wave, next_idx, q_path
        )
        if blk is not None:
            return blk
        refreshed = self._refreshWaveBeforeEnqueue(state, waves[next_idx])
        refreshed["status"] = "ENQUEUED"
        waves[next_idx] = refreshed
        staged = SpeakerPatcher.stageWaveToBridge(
            self.paths.projects_root, refreshed,
            bridge_url=str(state.get("bridge_url") or SpeakerPatcher.DEFAULT_BRIDGE_URL),
            http_post_fn=http_post_fn,
            mode=str(state.get("enqueue_mode") or "send"),
            target_selector="new",
        )
        self._stampStagedMeta(refreshed, staged, self._clock_fn())
        state.update(
            {"status": "RUNNING", "active_wave_index": int(refreshed["wave_index"]), "waves": waves}
        )
        workspace.AtomicFileWriter.write_json_atomic(q_path, state)
        return {
            "chained": True, "action": "enqueued_next_wave",
            "completed_wave": int(cur_wave["wave_index"]),
            "next_wave": int(refreshed["wave_index"]), "staged": staged,
        }

    @classmethod
    def notifyHookCompleted(
        cls,
        projects_root: Path,
        hook_slug: str,
        body: Mapping[str, Any],
        http_post_fn: Optional[HttpPostFn] = None,
        index_runner: Optional[IndexRunnerFn] = None,
    ) -> Dict[str, Any]:
        """Inspect post-batch hook targets and advance active meeting chain."""
        root = Path(projects_root).expanduser().resolve()
        raw_files = list(
            body.get("verified_files") or body.get("expected_files") or ()
        )
        proj = cls.DEFAULT_PROJECT
        for item in raw_files:
            parts = Path(str(item).strip().lstrip("/")).parts
            if len(parts) >= 3 and parts[1] == "data" and parts[2] in ("audio", "audiox"):
                proj = parts[0]
                break
        chainer = cls(
            paths=core.AudioxWorkspacePaths(projects_root=root, domain_project=proj)
        )
        sprint_id = str(body.get("sprint_id") or body.get("sprintId") or "").strip()
        return chainer.advancePipeline(
            project_name=proj,
            hook_slug=hook_slug,
            sprint_id=sprint_id,
            http_post_fn=http_post_fn,
            index_runner=index_runner,
        )

    def getPipelineStatus(
        self,
        project_name: str = DEFAULT_PROJECT,
        collections: Sequence[str] = DEFAULT_COLLECTIONS,
        read_only: bool = True,
    ) -> Dict[str, Any]:
        """Return combined 5-file readiness, speaker audit, and chain status."""
        return PipelineFinalizer.getPipelineStatus(
            self,
            project_name=project_name,
            collections=collections,
            read_only=read_only,
        )

    # Compatibility alias for queueStatePath until CLEAN-SHIMS.
    # Compatibility alias for resolveWorkspacePython until CLEAN-SHIMS.
    resolve_workspace_python = resolveWorkspacePython
    queue_state_path = queueStatePath
    # Compatibility alias for inspectMeetingItems until CLEAN-SHIMS.
    inspect_meeting_items = inspectMeetingItems
    # Compatibility alias for measureInducedContext until CLEAN-SHIMS.
    measure_induced_context = measureInducedContext
    # Compatibility alias for buildPipelinePlan until CLEAN-SHIMS.
    build_pipeline_plan = buildPipelinePlan
    # Compatibility alias for finalizePipeline until CLEAN-SHIMS.
    finalize_pipeline = finalizePipeline
    # Compatibility alias for startPipeline until CLEAN-SHIMS.
    start_pipeline = startPipeline
    # Compatibility alias for advancePipeline until CLEAN-SHIMS.
    advance_pipeline = advancePipeline
    # Compatibility alias for notifyHookCompleted until CLEAN-SHIMS.
    notify_hook_completed = notifyHookCompleted
    # Compatibility alias for getPipelineStatus until CLEAN-SHIMS.
    get_pipeline_status = getPipelineStatus
