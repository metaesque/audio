"""Preflight chunk timestamp repair and clean-subset synthesis partitioning."""

from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

from mxy.audio import chunk  # ChunkTranscriptPostHook
from mxy.core import log  # ProgressColumn, TextTable

from .SpeakerPatcher import SpeakerPatcher

RepairFn = Callable[..., Dict[str, Any]]


class PipelinePreflight:
    """Runs preflight timestamp repair and partitions clean vs. Sanitize items."""

    DEFAULT_PROJECT: str = "hcip"
    DEFAULT_COLLECTIONS: tuple[str, ...] = ("meetings",)
    MAX_WIDTH: int = 80

    @classmethod
    def runTimestampRepair(
        cls,
        projects_root: Path,
        project_name: str = DEFAULT_PROJECT,
        collections: Optional[Sequence[str]] = None,
        dry_run: bool = False,
        enabled: bool = True,
        repair_fn: Optional[RepairFn] = None,
    ) -> Dict[str, Any]:
        """Run idempotent chunk timestamp repair unless disabled by opt-out."""
        if not enabled:
            return {
                "ok": True,
                "enabled": False,
                "skipped": True,
                "project": project_name,
                "dry_run": bool(dry_run),
                "items_inspected": 0,
                "parts_updated_count": 0,
                "parts_rescaled_count": 0,
                "transcripts_updated_count": 0,
                "written_files": [],
                "results": [],
            }
        runner = (
            repair_fn
            if repair_fn is not None
            else chunk.ChunkTranscriptPostHook.repairProjectTimestamps
        )
        eff_cols = list(collections) if collections is not None else None
        rep = dict(
            runner(
                projects_root,
                project_name=project_name,
                collections=eff_cols,
                dry_run=bool(dry_run),
            )
        )
        return {**rep, "enabled": True, "skipped": False}

    @classmethod
    def _buildGateMessage(
        cls,
        flagged: Sequence[Mapping[str, Any]],
        blocked: bool,
        clean_count: int,
        project_name: str,
        collections: Sequence[str],
    ) -> str:
        """Build zero-backtick warning or block banner for unknown speakers."""
        if not flagged:
            return ""
        unk_turns = sum(int(f.get("unknown_turn_count") or 0) for f in flagged)
        unk_labels = sum(
            int(f.get("unknown_speaker_count") or 0) for f in flagged
        )
        names = ", ".join(str(f["item_name"]) for f in flagged[:5])
        extra = f" (+{len(flagged) - 5} more)" if len(flagged) > 5 else ""
        triage_cmd = cls._resolveTriageCommand(project_name, collections)
        if blocked:
            return (
                f"[AUDIOX-SPEAKERS GATE BLOCKED] {len(flagged)} item(s) carry "
                f"{unk_labels} unresolved unknown label(s) across {unk_turns} "
                f"turn(s): {names}{extra}. Run '{triage_cmd}' or pass "
                "--allow-unknown-speakers."
            ).replace("\x60", "")
        return (
            f"[AUDIOX-SPEAKERS DEFERRED] Deferring {len(flagged)} Sanitize "
            f"item(s) ({unk_labels} label(s), {unk_turns} turn(s): "
            f"{names}{extra}) while {clean_count} clean item(s) proceed. "
            f"Run '{triage_cmd}' to sanitize deferred items."
        ).replace("\x60", "")

    @classmethod
    def _resolveTriageCommand(
        cls, project_name: str, collections: Sequence[str]
    ) -> str:
        """Return exact zero-backtick speaker triage command for scope."""
        norm_cols = [str(c).strip() for c in collections if str(c).strip()]
        if project_name == cls.DEFAULT_PROJECT and norm_cols == ["meetings"]:
            return "make -C audiox meetings-export-triage"
        return (
            f"python3 audio/bin/resolve_speakers.py -p {project_name} "
            "--export-triage"
        )

    @classmethod
    def _collectCleanCount(
        cls,
        clean_la: Sequence[Path],
        clean_lb: Sequence[Path],
        pending_tr: Sequence[Path],
    ) -> int:
        """Count distinct clean synthesis item folders ready to advance."""
        raw_names = {p.name for p in pending_tr}
        clean_names = {
            p.name
            for p in (*clean_la, *clean_lb)
            if p.name not in raw_names
        }
        return len(clean_names)

    @classmethod
    def partitionSynthesisItems(
        cls,
        speaker_patcher: SpeakerPatcher,
        project_name: str,
        collections: Sequence[str],
        scan: Mapping[str, Any],
        allow_unknown: bool = False,
        strict_all: bool = False,
        transcribe_only: bool = False,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Partition 0-unknown-speaker synthesis dirs from deferred Sanitize."""
        cols = list(collections)
        pending_tr = list(scan.get("pending_transcribe_dirs") or ())
        all_la = list(scan.get("pending_layer_a_dirs") or ())
        all_lb = list(scan.get("pending_layer_b_dirs") or ())
        syn_names = [
            str(it["item_name"])
            for it in (scan.get("items") or ())
            if it.get("has_transcript")
            and (it.get("needs_layer_a") or it.get("needs_layer_b"))
        ]
        raw_gate = dict(
            speaker_patcher.evaluateWaveGate(
                project_name=project_name,
                collections=cols,
                queued_items=syn_names,
                allow_unknown=bool(allow_unknown or transcribe_only),
                dry_run=bool(dry_run or transcribe_only),
            )
        )
        flagged = list(raw_gate.get("flagged_items") or ())
        flagged_names = {
            str(f["item_name"]) for f in flagged if f.get("item_name")
        }
        if transcribe_only:
            clean_la, clean_lb, deferred = [], [], []
            blocked, partitioned = False, False
        elif allow_unknown or not flagged_names:
            clean_la, clean_lb, deferred = all_la, all_lb, []
            blocked, partitioned = False, False
        elif strict_all:
            clean_la, clean_lb, deferred = [], [], flagged
            blocked = bool(not dry_run)
            partitioned = False
        else:
            clean_la = [d for d in all_la if d.name not in flagged_names]
            clean_lb = [d for d in all_lb if d.name not in flagged_names]
            deferred = flagged
            has_work = bool(pending_tr or clean_la or clean_lb)
            blocked = bool(not has_work and not dry_run)
            partitioned = bool(not blocked)

        clean_count = cls._collectCleanCount(clean_la, clean_lb, pending_tr)
        if not transcribe_only and flagged:
            raw_gate["message"] = cls._buildGateMessage(
                flagged,
                blocked=blocked,
                clean_count=clean_count,
                project_name=project_name,
                collections=cols,
            )
        raw_gate["blocked"] = blocked
        raw_gate["strict_all_speakers"] = bool(strict_all)
        raw_gate["partitioned"] = partitioned
        raw_gate["deferred_count"] = len(deferred)
        raw_gate["deferred_items"] = deferred
        raw_gate["clean_item_count"] = clean_count
        raw_gate["deferred_until_synthesis"] = bool(
            pending_tr and not transcribe_only and not allow_unknown
        )
        return {
            "speaker_gate": raw_gate,
            "clean_layer_a_dirs": clean_la,
            "clean_layer_b_dirs": clean_lb,
            "deferred_items": deferred,
            "blocked": blocked,
            "partitioned": partitioned,
        }

    @classmethod
    def _formatSpan(cls, item: Mapping[str, Any]) -> str:
        """Compute bounded first..last timestamp span for a flagged item."""
        unknowns = list(item.get("unknown_speakers") or ())
        firsts = [
            str(u.get("first_timestamp") or "").strip()
            for u in unknowns
            if str(u.get("first_timestamp") or "").strip()
        ]
        lasts = [
            str(u.get("last_timestamp") or "").strip()
            for u in unknowns
            if str(u.get("last_timestamp") or "").strip()
        ]
        if not firsts or not lasts:
            return "-"
        return f"{firsts[0]}..{lasts[-1]}"

    @classmethod
    def renderDeferredTable(
        cls,
        deferred_items: Sequence[Mapping[str, Any]],
        project_name: str = DEFAULT_PROJECT,
        collections: Sequence[str] = DEFAULT_COLLECTIONS,
        max_width: int = MAX_WIDTH,
    ) -> str:
        """Render <=80-col TextTable listing deferred Sanitize items."""
        if not deferred_items:
            return ""
        cols = [
            log.ProgressColumn("item", label="Item", width=36, align="left"),
            log.ProgressColumn(
                "labels", label="Labels", width=6, align="right", fmt="d"
            ),
            log.ProgressColumn(
                "turns", label="Turns", width=6, align="right", fmt="d"
            ),
            log.ProgressColumn("span", label="Span", width=20, align="left"),
        ]
        title = f"Deferred Sanitize Items ({len(deferred_items)})"
        table = log.TextTable(cols, title=title, max_width=max_width)
        rows = [
            {
                "item": str(it.get("item_name") or ""),
                "labels": int(it.get("unknown_speaker_count") or 0),
                "turns": int(it.get("unknown_turn_count") or 0),
                "span": cls._formatSpan(it),
            }
            for it in deferred_items
        ]
        next_cmd = cls._resolveTriageCommand(project_name, collections)
        lines = table.renderLines(rows)
        lines.append(f"  Next: {next_cmd}")
        return "\n".join(lines).replace("\x60", "")

    @classmethod
    def formatRepairSummary(
        cls, repair_res: Mapping[str, Any], show_noop: bool = False
    ) -> str:
        """Format concise single-line preflight timestamp repair receipt."""
        if not repair_res or repair_res.get("skipped"):
            return ""
        parts = int(repair_res.get("parts_updated_count") or 0)
        rescaled = int(repair_res.get("parts_rescaled_count") or 0)
        tr_cnt = int(repair_res.get("transcripts_updated_count") or 0)
        inspected = int(repair_res.get("items_inspected") or 0)
        if not show_noop and parts == 0 and tr_cnt == 0:
            return ""
        tag = (
            "[PREFLIGHT-REPAIR DRY-RUN]"
            if repair_res.get("dry_run")
            else "[PREFLIGHT-REPAIR]"
        )
        return (
            f"{tag} Inspected={inspected} | Parts={parts} "
            f"({rescaled} rescaled) | Transcripts={tr_cnt}"
        )
