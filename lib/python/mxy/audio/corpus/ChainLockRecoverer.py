"""Stale-lock detector and auto-recoverer for MeetingPipelineChainer queues."""

import errno
import json
from pathlib import Path
import sys
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # AtomicFileWriter  # noqa: E402

LedgerLookupFn = Callable[[Path, str], Optional[Mapping[str, Any]]]


class ChainLockRecoverer:
    """Detects and atomically recovers stale Chain=RUNNING pipeline queues."""

    STALE_LEDGER_STATUSES = frozenset(
        {
            "COMPLETED",
            "PAUSED",
            "FAILED",
            "CANCELLED",
            "CANCELED",
            "ABORTED",
            "SUPERSEDED",
            "STOPPED",
            "DONE",
        }
    )
    ACTIVE_LEDGER_STATUSES = frozenset(
        {"RUNNING", "IN_PROGRESS", "ACTIVE", "QUEUED", "PENDING", "DISCOVERY"}
    )
    LEDGER_REL_PATHS: Tuple[str, ...] = (
        "tasks/data/sprint_ledger.json",
        "tasks/data/active_sprint.json",
        "tasks/data/sprints/sprint_ledger.json",
    )
    LEDGER_DIR_RELS: Tuple[str, ...] = (
        "tasks/data/sprints",
        "tasks/data/sprint_ledgers",
    )
    READ_ONLY_ERRNOS = frozenset({errno.EPERM, errno.EACCES, errno.EROFS})
    COMPOSER_QUEUE_REL_PATHS: Tuple[str, ...] = (
        "tasks/data/composer_queue.json",
        "tasks/data/gemx_composer_queue.json",
    )
    UNSENT_QUEUE_STATUSES = frozenset(
        {
            "QUEUED",
            "PENDING",
            "STAGED",
            "UNSENT",
            "DRAFT",
            "FAILED",
            "ERROR",
            "ABORTED",
            "CANCELLED",
            "CANCELED",
            "EXPIRED",
            "MISSING",
        }
    )
    TERMINAL_QUEUE_FAILURE_STATUSES = frozenset(
        {"FAILED", "ERROR", "ABORTED", "CANCELLED", "CANCELED", "EXPIRED"}
    )
    ADVANCED_QUEUE_STATUSES = frozenset(
        {
            "SENT",
            "SUBMITTED",
            "DISPATCHED",
            "RUNNING",
            "IN_PROGRESS",
            "COMPLETED",
            "DONE",
        }
    )
    STALE_UNSENT_GRACE_SECS: int = 120
    QueueLookupFn = Callable[[Path, Mapping[str, Any]], Optional[Mapping[str, Any]]]

    @classmethod
    def countCommittedOutputs(
        cls, projects_root: Path, wave: Mapping[str, Any]
    ) -> int:
        """Return count of non-empty expected_files committed on disk for wave."""
        root = Path(projects_root).expanduser().resolve()
        exp = list(wave.get("expected_files") or ())
        return sum(
            1
            for r in exp
            if (root / str(r)).is_file() and (root / str(r)).stat().st_size > 0
        )

    @classmethod
    def isWaveSatisfiedOnDisk(
        cls, projects_root: Path, wave: Mapping[str, Any]
    ) -> bool:
        """Return True when all expected_files for wave exist non-empty."""
        exp = list(wave.get("expected_files") or ())
        return bool(exp) and cls.countCommittedOutputs(projects_root, wave) == len(exp)

    @classmethod
    def findActiveWave(
        cls, state: Mapping[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Locate the currently ENQUEUED or active_wave_index wave entry."""
        waves = list(state.get("waves") or ())
        enq = next(
            (w for w in waves if isinstance(w, Mapping) and w.get("status") == "ENQUEUED"),
            None,
        )
        if enq is not None:
            return dict(enq)
        active_idx = int(state.get("active_wave_index") or 0)
        if active_idx > 0:
            by_idx = next(
                (
                    w
                    for w in waves
                    if isinstance(w, Mapping)
                    and int(w.get("wave_index") or 0) == active_idx
                ),
                None,
            )
            if by_idx is not None:
                return dict(by_idx)
        return None

    @classmethod
    def _extractLedgerRecords(cls, payload: Any) -> List[Dict[str, Any]]:
        """Normalize a parsed sprint ledger JSON payload into record dicts."""
        records: List[Dict[str, Any]] = []
        if isinstance(payload, list):
            return [dict(x) for x in payload if isinstance(x, Mapping)]
        if not isinstance(payload, Mapping):
            return records
        if payload.get("sprint_id") or payload.get("sprintId"):
            records.append(dict(payload))
        for key in ("sprints", "history", "items", "entries"):
            val = payload.get(key)
            if isinstance(val, list):
                records.extend(dict(x) for x in val if isinstance(x, Mapping))
        for key in ("ledgers", "by_id"):
            val = payload.get(key)
            if isinstance(val, Mapping):
                for sid, rec in val.items():
                    if isinstance(rec, Mapping):
                        row = dict(rec)
                        row.setdefault("sprint_id", str(sid))
                        records.append(row)
        return records

    @classmethod
    def _iterLedgerFiles(cls, projects_root: Path) -> List[Path]:
        """Collect existing candidate sprint ledger JSON files under todo/data."""
        root = Path(projects_root).expanduser().resolve()
        found: List[Path] = []
        seen: set[Path] = set()
        for rel in cls.LEDGER_REL_PATHS:
            cand = root / rel
            if cand.is_file():
                res = cand.resolve()
                if res not in seen:
                    seen.add(res)
                    found.append(cand)
        for dir_rel in cls.LEDGER_DIR_RELS:
            dpath = root / dir_rel
            if not dpath.is_dir():
                continue
            for cand in sorted(dpath.glob("*.json")):
                if cand.is_file():
                    res = cand.resolve()
                    if res not in seen:
                        seen.add(res)
                        found.append(cand)
        return found

    @classmethod
    def lookupSprintLedger(
        cls, projects_root: Path, sprint_id: str
    ) -> Dict[str, Any]:
        """Inspect workspace sprint ledgers for sprint_id status or supersession."""
        target = str(sprint_id or "").strip()
        if not target:
            return {"found": False, "status": "MISSING", "superseded_by": ""}
        matched_status = ""
        matched_source = ""
        other_active = ""
        for cand in cls._iterLedgerFiles(projects_root):
            try:
                raw = json.loads(cand.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(raw, Mapping):
                active_sid = str(
                    raw.get("active_sprint_id") or raw.get("activeSprintId") or ""
                ).strip()
                if active_sid and active_sid != target and not other_active:
                    other_active = active_sid
            for rec in cls._extractLedgerRecords(raw):
                sid = str(rec.get("sprint_id") or rec.get("sprintId") or "").strip()
                st = str(rec.get("status") or rec.get("state") or "").strip().upper()
                if sid == target and st:
                    matched_status = st
                    matched_source = cand.name
                elif sid and sid != target and st in cls.ACTIVE_LEDGER_STATUSES:
                    if not other_active:
                        other_active = sid
        if matched_status:
            return {
                "found": True,
                "status": matched_status,
                "superseded_by": other_active if matched_status not in cls.ACTIVE_LEDGER_STATUSES else "",
                "source": matched_source,
            }
        return {
            "found": False,
            "status": "SUPERSEDED" if other_active else "MISSING",
            "superseded_by": other_active,
            "source": "",
        }

    @classmethod
    def _extractComposerItems(cls, payload: Any) -> List[Dict[str, Any]]:
        """Normalize parsed composer-queue JSON into a flat list of item dicts."""
        if isinstance(payload, list):
            return [dict(x) for x in payload if isinstance(x, Mapping)]
        if not isinstance(payload, Mapping):
            return []
        items: List[Dict[str, Any]] = []
        for key in ("items", "queue", "entries", "pending", "history"):
            val = payload.get(key)
            if isinstance(val, list):
                items.extend(dict(x) for x in val if isinstance(x, Mapping))
        if not items and (payload.get("seq") is not None or payload.get("prompt")):
            items.append(dict(payload))
        return items

    @classmethod
    def _matchesComposerItem(
        cls, item: Mapping[str, Any], wave: Mapping[str, Any]
    ) -> bool:
        """Return True when a composer-queue item matches wave seq, id, or sprint."""
        w_seq = wave.get("composer_seq")
        if w_seq is not None and item.get("seq") is not None:
            try:
                if int(item["seq"]) == int(w_seq):
                    return True
            except (TypeError, ValueError):
                pass
        w_id = str(wave.get("composer_item_id") or "").strip()
        i_id = str(item.get("id") or item.get("item_id") or "").strip()
        if w_id and i_id and w_id == i_id:
            return True
        sid = str(wave.get("sprint_id") or "").strip()
        if not sid:
            return False
        i_sid = str(item.get("sprint_id") or item.get("sprintId") or "").strip()
        if i_sid == sid:
            return True
        return sid in str(item.get("prompt") or "")

    @classmethod
    def lookupComposerQueueItem(
        cls, projects_root: Path, wave: Mapping[str, Any]
    ) -> Dict[str, Any]:
        """Inspect composer-queue JSON read-only to check if wave ever advanced."""
        root = Path(projects_root).expanduser().resolve()
        saw_file = ""
        for rel in cls.COMPOSER_QUEUE_REL_PATHS:
            cand = root / rel
            if not cand.is_file():
                continue
            saw_file = cand.name
            try:
                raw = json.loads(cand.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            for item in reversed(cls._extractComposerItems(raw)):
                if not cls._matchesComposerItem(item, wave):
                    continue
                st = str(item.get("status") or item.get("state") or "PENDING").strip().upper()
                advanced = (
                    st in cls.ADVANCED_QUEUE_STATUSES
                    or bool(item.get("sent_at") or item.get("dispatched_at"))
                )
                return {
                    "found": True,
                    "status": st,
                    "advanced": advanced,
                    "seq": item.get("seq"),
                    "item_id": str(item.get("id") or item.get("item_id") or ""),
                    "source": cand.name,
                }
        return {
            "found": False,
            "status": "MISSING" if saw_file else "NO_QUEUE_FILE",
            "advanced": False,
            "seq": None,
            "item_id": "",
            "source": saw_file,
        }

    @classmethod
    def _evaluateUnsentQueue(
        cls,
        projects_root: Path,
        state: Mapping[str, Any],
        active_wave: Mapping[str, Any],
        committed: int,
        queue_lookup: Optional[QueueLookupFn],
        clock_fn: Callable[[], float],
        allow_unsent_recovery: bool,
    ) -> Optional[Dict[str, Any]]:
        """Return stale verdict when zero-part wave never advanced in composer queue."""
        q_fn = queue_lookup or cls.lookupComposerQueueItem
        q_info = dict(q_fn(projects_root, active_wave) or {})
        q_found = bool(q_info.get("found"))
        q_status = str(q_info.get("status") or "").strip().upper()
        q_adv = bool(q_info.get("advanced"))
        if q_adv:
            return None
        staged_at = active_wave.get("staged_at")
        if staged_at is None:
            staged_at = state.get("staged_at")
        grace_ok = (staged_at is None) or (
            (float(clock_fn()) - float(staged_at)) >= cls.STALE_UNSENT_GRACE_SECS
        )
        sid = str(active_wave.get("sprint_id") or "").strip()
        w_idx = int(active_wave.get("wave_index") or 0)
        if q_found and (
            allow_unsent_recovery
            or grace_ok
            or q_status in cls.TERMINAL_QUEUE_FAILURE_STATUSES
        ):
            return {
                "stale": True,
                "reason": "unsent_composer_queue",
                "composer_status": q_status or "PENDING",
                "committed_outputs": committed,
                "active_sprint_id": sid,
                "wave_index": w_idx,
            }
        if committed == 0 and (
            allow_unsent_recovery
            or (q_status == "MISSING" and staged_at is not None and grace_ok)
        ):
            return {
                "stale": True,
                "reason": "zero_committed_parts_unsent",
                "composer_status": q_status or "MISSING",
                "committed_outputs": 0,
                "active_sprint_id": sid,
                "wave_index": w_idx,
            }
        return None

    @classmethod
    def inspectQueueState(
        cls,
        projects_root: Path,
        state: Mapping[str, Any],
        ledger_lookup: Optional[LedgerLookupFn] = None,
        queue_lookup: Optional[QueueLookupFn] = None,
        clock_fn: Callable[[], float] = time.time,
        allow_unsent_recovery: bool = False,
    ) -> Dict[str, Any]:
        """Evaluate whether a RUNNING pipeline queue state is healthy or stale."""
        cur_status = str(state.get("status") or "").strip().upper()
        if cur_status != "RUNNING":
            return {"stale": False, "reason": "not_running", "status": cur_status}
        active_wave = cls.findActiveWave(state)
        if active_wave is None:
            return {"stale": True, "reason": "no_active_wave", "active_sprint_id": ""}
        sprint_id = str(active_wave.get("sprint_id") or "").strip()
        wave_idx = int(active_wave.get("wave_index") or 0)
        if cls.isWaveSatisfiedOnDisk(projects_root, active_wave):
            return {
                "stale": True,
                "reason": "wave_complete_on_disk",
                "active_sprint_id": sprint_id,
                "wave_index": wave_idx,
            }
        committed = cls.countCommittedOutputs(projects_root, active_wave)
        lookup = ledger_lookup or cls.lookupSprintLedger
        info = dict(lookup(projects_root, sprint_id) or {})
        l_status = str(info.get("status") or "").strip().upper()
        superseded_by = str(info.get("superseded_by") or "").strip()
        if superseded_by and superseded_by != sprint_id:
            return {
                "stale": True,
                "reason": f"ledger_superseded:{superseded_by}",
                "ledger_status": l_status or "SUPERSEDED",
                "superseded_by": superseded_by,
                "active_sprint_id": sprint_id,
                "wave_index": wave_idx,
            }
        if l_status in cls.STALE_LEDGER_STATUSES:
            return {
                "stale": True,
                "reason": f"ledger_{l_status.lower()}",
                "ledger_status": l_status,
                "active_sprint_id": sprint_id,
                "wave_index": wave_idx,
            }
        unsent = cls._evaluateUnsentQueue(
            projects_root,
            state,
            active_wave,
            committed,
            queue_lookup,
            clock_fn,
            allow_unsent_recovery,
        )
        if not info.get("found") or l_status == "MISSING":
            if unsent and unsent.get("reason") == "unsent_composer_queue":
                return {**unsent, "ledger_status": "MISSING"}
            return {
                "stale": True,
                "reason": "ledger_missing",
                "ledger_status": "MISSING",
                "active_sprint_id": sprint_id,
                "wave_index": wave_idx,
            }
        if unsent is not None:
            return {**unsent, "ledger_status": l_status}
        return {
            "stale": False,
            "reason": "ledger_active",
            "ledger_status": l_status,
            "committed_outputs": committed,
            "active_sprint_id": sprint_id,
            "wave_index": wave_idx,
        }

    @classmethod
    def recoverQueueFile(
        cls,
        projects_root: Path,
        queue_path: Path,
        ledger_lookup: Optional[LedgerLookupFn] = None,
        clock_fn: Callable[[], float] = time.time,
        dry_run: bool = False,
        read_only_fallback: bool = False,
        queue_lookup: Optional[QueueLookupFn] = None,
        allow_unsent_recovery: bool = False,
    ) -> Dict[str, Any]:
        """Atomically clear a stale Chain=RUNNING queue file to RECOVERED."""
        if not queue_path.is_file():
            return {"recovered": False, "state": None, "reason": "no_queue_file"}
        try:
            state = json.loads(queue_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"recovered": False, "state": None, "reason": "invalid_queue_json"}
        verdict = cls.inspectQueueState(
            projects_root,
            state,
            ledger_lookup=ledger_lookup,
            queue_lookup=queue_lookup,
            clock_fn=clock_fn,
            allow_unsent_recovery=allow_unsent_recovery,
        )
        if not verdict.get("stale"):
            return {
                "recovered": False,
                "state": state,
                "reason": verdict.get("reason", "healthy"),
                "verdict": verdict,
            }
        waves: List[Dict[str, Any]] = [
            dict(w) for w in (state.get("waves") or ()) if isinstance(w, Mapping)
        ]
        for w in waves:
            if w.get("status") == "ENQUEUED":
                w["status"] = (
                    "COMPLETED"
                    if cls.isWaveSatisfiedOnDisk(projects_root, w)
                    else "INTERRUPTED"
                )
        all_done = bool(waves) and all(w.get("status") == "COMPLETED" for w in waves)
        new_status = "COMPLETED" if all_done else "RECOVERED"
        state.update(
            {
                "status": new_status,
                "recovered_from": "RUNNING",
                "recovery_reason": str(verdict.get("reason") or "stale_lock"),
                "recovered_at": int(clock_fn()),
                "waves": waves,
            }
        )
        persisted = False
        read_only = bool(dry_run)
        if not dry_run:
            try:
                workspace.AtomicFileWriter.writeJsonAtomic(queue_path, state)
                persisted = True
            except OSError as exc:
                is_ro_err = (
                    isinstance(exc, PermissionError)
                    or exc.errno in cls.READ_ONLY_ERRNOS
                )
                if not read_only_fallback or not is_ro_err:
                    raise
                read_only = True
        return {
            "recovered": True,
            "persisted": persisted,
            "read_only": read_only,
            "previous_status": "RUNNING",
            "new_status": new_status,
            "reason": state["recovery_reason"],
            "active_sprint_id": str(verdict.get("active_sprint_id") or ""),
            "wave_index": verdict.get("wave_index"),
            "state": state,
            "verdict": verdict,
        }

    @classmethod
    def buildStatusSummary(
        cls,
        projects_root: Path,
        queue_path: Path,
        queue_rel: str,
        ledger_lookup: Optional[LedgerLookupFn] = None,
        clock_fn: Callable[[], float] = time.time,
        read_only: bool = True,
        queue_lookup: Optional[QueueLookupFn] = None,
    ) -> Optional[Dict[str, Any]]:
        """Inspect or recover stale RUNNING queue state and build status dict."""
        rec = cls.recoverQueueFile(
            projects_root,
            queue_path,
            ledger_lookup=ledger_lookup,
            clock_fn=clock_fn,
            dry_run=bool(read_only),
            read_only_fallback=True,
            queue_lookup=queue_lookup,
        )
        raw_q = rec.get("state")
        if not isinstance(raw_q, Mapping):
            return None
        summary: Dict[str, Any] = {
            "status": raw_q.get("status"),
            "active_wave_index": raw_q.get("active_wave_index"),
            "wave_count": raw_q.get("wave_count"),
            "queue_rel": queue_rel,
        }
        if rec.get("recovered") or raw_q.get("recovery_reason"):
            summary["recovered"] = bool(rec.get("recovered"))
            summary["recovery_reason"] = str(
                rec.get("reason") or raw_q.get("recovery_reason") or ""
            )
            if rec.get("recovered"):
                summary["persisted"] = bool(rec.get("persisted", False))
                summary["read_only"] = bool(rec.get("read_only", False))
                if not summary["persisted"]:
                    summary["stale_lock"] = True
        return summary
