#!/usr/bin/env python3
"""Unit tests for mxy.audio.corpus.ChainLockRecoverer."""

import errno
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
AUDIOX_ROOT = Path(__file__).resolve().parents[5]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    AUDIOX_ROOT / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import corpus  # ChainLockRecoverer  # noqa: E402
from mxy.core import workspace  # AtomicFileWriter  # noqa: E402


class TestChainLockRecoverer(unittest.TestCase):
    """Verify stale Chain=RUNNING detection and atomic queue recovery."""

    @staticmethod
    def _sampleState(
        status: str = "RUNNING",
        sprint_id: str = "ax-mt-tr-w01",
        exp_rel: str = "hcip/data/audio/meetings/m1/part01.md",
    ) -> dict:
        """Build a minimal 2-wave pipeline queue state dictionary."""
        return {
            "schema_version": 1,
            "status": status,
            "active_wave_index": 1,
            "wave_count": 2,
            "waves": [
                {
                    "wave_index": 1,
                    "sprint_id": sprint_id,
                    "status": "ENQUEUED",
                    "expected_files": [exp_rel],
                },
                {
                    "wave_index": 2,
                    "sprint_id": "ax-mt-la-w02",
                    "status": "PENDING",
                    "expected_files": ["hcip/data/audio/meetings/m1/analysis.md"],
                },
            ],
        }

    def test_lookupSprintLedger_statuses(self) -> None:
        """Resolve COMPLETED, PAUSED, and superseded sprint statuses from disk."""
        cls = corpus.ChainLockRecoverer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            ledger_p = root / "tasks" / "data" / "sprint_ledger.json"
            ledger_p.parent.mkdir(parents=True, exist_ok=True)
            ledger_p.write_text(
                json.dumps(
                    {
                        "active_sprint_id": "ax-mt-tr-w09",
                        "sprints": [
                            {"sprint_id": "ax-mt-tr-w01", "status": "COMPLETED"},
                            {"sprint_id": "ax-mt-tr-w02", "status": "PAUSED"},
                            {"sprint_id": "ax-mt-tr-w09", "status": "RUNNING"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            r1 = cls.lookupSprintLedger(root, "ax-mt-tr-w01")
            self.assertTrue(r1["found"])
            self.assertEqual(r1["status"], "COMPLETED")
            self.assertEqual(r1["superseded_by"], "ax-mt-tr-w09")

            r2 = cls.lookupSprintLedger(root, "ax-mt-tr-w02")
            self.assertEqual(r2["status"], "PAUSED")

            r3 = cls.lookupSprintLedger(root, "ax-mt-tr-w09")
            self.assertEqual(r3["status"], "RUNNING")
            self.assertEqual(r3["superseded_by"], "")

    def test_inspectQueueState_active(self) -> None:
        """Keep healthy RUNNING chain untouched when sprint ledger is RUNNING."""
        cls = corpus.ChainLockRecoverer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            state = self._sampleState()
            verdict = cls.inspectQueueState(
                root,
                state,
                ledger_lookup=lambda _r, _s: {"found": True, "status": "RUNNING"},
            )
            self.assertFalse(verdict["stale"])
            self.assertEqual(verdict["reason"], "ledger_active")

    def test_inspectQueueState_paused(self) -> None:
        """Flag RUNNING chain stale when referenced sprint ledger is PAUSED."""
        cls = corpus.ChainLockRecoverer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            state = self._sampleState()
            verdict = cls.inspectQueueState(
                root,
                state,
                ledger_lookup=lambda _r, _s: {"found": True, "status": "PAUSED"},
            )
            self.assertTrue(verdict["stale"])
            self.assertEqual(verdict["reason"], "ledger_paused")

    def test_inspectQueueState_superseded(self) -> None:
        """Flag RUNNING chain stale when superseded by a newer sprint ledger."""
        cls = corpus.ChainLockRecoverer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            state = self._sampleState()
            verdict = cls.inspectQueueState(
                root,
                state,
                ledger_lookup=lambda _r, _s: {
                    "found": False,
                    "status": "SUPERSEDED",
                    "superseded_by": "ax-mt-tr-w99",
                },
            )
            self.assertTrue(verdict["stale"])
            self.assertEqual(verdict["reason"], "ledger_superseded:ax-mt-tr-w99")

    def test_recoverQueueFile_completed(self) -> None:
        """Atomically recover stale RUNNING queue when ledger is COMPLETED."""
        cls = corpus.ChainLockRecoverer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            q_path = root / "hcip" / "data" / "audio" / "queue.json"
            q_path.parent.mkdir(parents=True, exist_ok=True)
            q_path.write_text(json.dumps(self._sampleState()), encoding="utf-8")

            rec = cls.recoverQueueFile(
                root,
                q_path,
                ledger_lookup=lambda _r, _s: {"found": True, "status": "COMPLETED"},
                clock_fn=lambda: 1700000000.0,
            )
            self.assertTrue(rec["recovered"])
            self.assertEqual(rec["new_status"], "RECOVERED")
            self.assertEqual(rec["reason"], "ledger_completed")

            persisted = json.loads(q_path.read_text(encoding="utf-8"))
            self.assertEqual(persisted["status"], "RECOVERED")
            self.assertEqual(persisted["recovered_from"], "RUNNING")
            self.assertEqual(persisted["waves"][0]["status"], "INTERRUPTED")

    def test_recoverQueueFile_readOnly(self) -> None:
        """Handle dry_run and EPERM/EROFS fallback non-destructively."""
        cls = corpus.ChainLockRecoverer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            q_path = root / "hcip" / "data" / "audio" / "queue.json"
            q_path.parent.mkdir(parents=True, exist_ok=True)
            q_path.write_text(json.dumps(self._sampleState()), encoding="utf-8")
            paused = lambda _r, _s: {"found": True, "status": "PAUSED"}

            dry = cls.recoverQueueFile(
                root, q_path, ledger_lookup=paused, dry_run=True
            )
            self.assertTrue(dry["recovered"])
            self.assertFalse(dry["persisted"])
            self.assertTrue(dry["read_only"])
            self.assertEqual(json.loads(q_path.read_text("utf-8"))["status"], "RUNNING")

            for err in (
                PermissionError(errno.EPERM, "Operation not permitted"),
                OSError(errno.EROFS, "Read-only file system"),
            ):
                with mock.patch.object(
                    workspace.AtomicFileWriter, "writeJsonAtomic", side_effect=err
                ):
                    fb = cls.recoverQueueFile(
                        root,
                        q_path,
                        ledger_lookup=paused,
                        dry_run=False,
                        read_only_fallback=True,
                    )
                    self.assertTrue(fb["recovered"])
                    self.assertFalse(fb["persisted"])
                    self.assertTrue(fb["read_only"])
                    with self.assertRaises(OSError):
                        cls.recoverQueueFile(
                            root,
                            q_path,
                            ledger_lookup=paused,
                            dry_run=False,
                            read_only_fallback=False,
                        )

    def test_recoverQueueFile_diskComplete(self) -> None:
        """Mark wave COMPLETED and recover lock when outputs exist on disk."""
        cls = corpus.ChainLockRecoverer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            exp_rel = "hcip/data/audio/meetings/m1/part01.md"
            (root / exp_rel).parent.mkdir(parents=True, exist_ok=True)
            (root / exp_rel).write_text("[" + "00:05] Wade Holst: Done.\n", encoding="utf-8")
            q_path = root / "hcip" / "data" / "audio" / "queue.json"
            state = self._sampleState(exp_rel=exp_rel)
            state["waves"] = [state["waves"][0]]
            state["wave_count"] = 1
            q_path.write_text(json.dumps(state), encoding="utf-8")

            rec = cls.recoverQueueFile(root, q_path, clock_fn=lambda: 1700000001.0)
            self.assertTrue(rec["recovered"])
            self.assertEqual(rec["new_status"], "COMPLETED")
            self.assertEqual(rec["reason"], "wave_complete_on_disk")

    def test_buildStatusSummary_write(self) -> None:
        """Persist recovery when read_only=False and fall back on EPERM."""
        cls = corpus.ChainLockRecoverer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            q_path = root / "hcip" / "data" / "audio" / "queue.json"
            q_path.parent.mkdir(parents=True, exist_ok=True)
            q_path.write_text(json.dumps(self._sampleState()), encoding="utf-8")

            with mock.patch.object(
                workspace.AtomicFileWriter,
                "writeJsonAtomic",
                side_effect=PermissionError(errno.EPERM, "Operation not permitted"),
            ):
                ro_fb = cls.buildStatusSummary(
                    root, q_path, "hcip/data/audio/queue.json", read_only=False
                )
            assert ro_fb is not None
            self.assertEqual(ro_fb["status"], "RECOVERED")
            self.assertFalse(ro_fb["persisted"])
            self.assertTrue(ro_fb["read_only"])
            self.assertTrue(ro_fb["stale_lock"])

            rw = cls.buildStatusSummary(
                root, q_path, "hcip/data/audio/queue.json", read_only=False
            )
            assert rw is not None
            self.assertEqual(rw["status"], "RECOVERED")
            self.assertTrue(rw["persisted"])
            self.assertFalse(rw["read_only"])
            self.assertEqual(json.loads(q_path.read_text("utf-8"))["status"], "RECOVERED")

    def test_buildStatusSummary_missing(self) -> None:
        """Report abandoned RUNNING lock non-destructively by default."""
        cls = corpus.ChainLockRecoverer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            q_path = root / "hcip" / "data" / "audio" / "queue.json"
            q_path.parent.mkdir(parents=True, exist_ok=True)
            q_path.write_text(json.dumps(self._sampleState()), encoding="utf-8")

            summary = cls.buildStatusSummary(
                root, q_path, "hcip/data/audio/queue.json"
            )
            self.assertIsNotNone(summary)
            assert summary is not None
            self.assertEqual(summary["status"], "RECOVERED")
            self.assertTrue(summary["recovered"])
            self.assertFalse(summary["persisted"])
            self.assertTrue(summary["read_only"])
            self.assertTrue(summary["stale_lock"])
            self.assertEqual(summary["recovery_reason"], "ledger_missing")
            self.assertEqual(json.loads(q_path.read_text("utf-8"))["status"], "RUNNING")

    def test_countCommittedOutputs_parts(self) -> None:
        """Count only non-empty committed expected_files on disk."""
        cls = corpus.ChainLockRecoverer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            p1 = root / "hcip/data/audio/meetings/m1/part01.md"
            p2 = root / "hcip/data/audio/meetings/m1/part02.md"
            p1.parent.mkdir(parents=True, exist_ok=True)
            p1.write_text("[" + "00:05] Wade Holst: Committed.\n", encoding="utf-8")
            p2.write_text("", encoding="utf-8")
            wave = {
                "expected_files": [
                    "hcip/data/audio/meetings/m1/part01.md",
                    "hcip/data/audio/meetings/m1/part02.md",
                    "hcip/data/audio/meetings/m1/part03.md",
                ]
            }
            self.assertEqual(cls.countCommittedOutputs(root, wave), 1)

    def test_lookupComposerQueueItem_match(self) -> None:
        """Match composer_queue.json items by seq, id, or sprint_id read-only."""
        cls = corpus.ChainLockRecoverer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            cq = root / "tasks" / "data" / "composer_queue.json"
            cq.parent.mkdir(parents=True, exist_ok=True)
            cq.write_text(
                json.dumps(
                    {
                        "items": [
                            {
                                "seq": 7,
                                "id": "cq-7",
                                "status": "PENDING",
                                "prompt": "[SPRINT]\n{\"sprint_id\":\"ax-mt-tr-w01\"}\n[/SPRINT]",
                            },
                            {
                                "seq": 8,
                                "id": "cq-8",
                                "status": "SENT",
                                "sent_at": 1700000010,
                                "prompt": "[SPRINT]\n{\"sprint_id\":\"ax-mt-tr-w02\"}\n[/SPRINT]",
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            r1 = cls.lookupComposerQueueItem(
                root, {"sprint_id": "ax-mt-tr-w01", "composer_seq": 7}
            )
            self.assertTrue(r1["found"])
            self.assertFalse(r1["advanced"])
            self.assertEqual(r1["status"], "PENDING")

            r2 = cls.lookupComposerQueueItem(root, {"sprint_id": "ax-mt-tr-w02"})
            self.assertTrue(r2["found"])
            self.assertTrue(r2["advanced"])

            r3 = cls.lookupComposerQueueItem(root, {"sprint_id": "ax-mt-tr-w99"})
            self.assertFalse(r3["found"])
            self.assertEqual(r3["status"], "MISSING")

    def test_inspectQueueState_unsent(self) -> None:
        """Flag unsent composer item after grace or immediately when allowed."""
        cls = corpus.ChainLockRecoverer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            state = self._sampleState()
            state["waves"][0]["staged_at"] = 1000
            active_ledger = lambda _r, _s: {"found": True, "status": "RUNNING"}
            pending_q = lambda _r, _w: {
                "found": True,
                "status": "PENDING",
                "advanced": False,
            }
            fresh = cls.inspectQueueState(
                root,
                state,
                ledger_lookup=active_ledger,
                queue_lookup=pending_q,
                clock_fn=lambda: 1030.0,
                allow_unsent_recovery=False,
            )
            self.assertFalse(fresh["stale"])

            imm = cls.inspectQueueState(
                root,
                state,
                ledger_lookup=active_ledger,
                queue_lookup=pending_q,
                clock_fn=lambda: 1030.0,
                allow_unsent_recovery=True,
            )
            self.assertTrue(imm["stale"])
            self.assertEqual(imm["reason"], "unsent_composer_queue")

            aged = cls.inspectQueueState(
                root,
                state,
                ledger_lookup=active_ledger,
                queue_lookup=pending_q,
                clock_fn=lambda: 1200.0,
                allow_unsent_recovery=False,
            )
            self.assertTrue(aged["stale"])
            self.assertEqual(aged["reason"], "unsent_composer_queue")

            zero_parts = cls.inspectQueueState(
                root,
                state,
                ledger_lookup=active_ledger,
                queue_lookup=lambda _r, _w: {
                    "found": False,
                    "status": "NO_QUEUE_FILE",
                    "advanced": False,
                },
                clock_fn=lambda: 1030.0,
                allow_unsent_recovery=True,
            )
            self.assertTrue(zero_parts["stale"])
            self.assertEqual(zero_parts["reason"], "zero_committed_parts_unsent")

    def test_buildStatusSummary_unsent(self) -> None:
        """Report stale unsent composer queue read-only without mutating disk."""
        cls = corpus.ChainLockRecoverer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            q_path = root / "hcip" / "data" / "audio" / "queue.json"
            q_path.parent.mkdir(parents=True, exist_ok=True)
            state = self._sampleState()
            state["waves"][0]["staged_at"] = 1000
            q_path.write_text(json.dumps(state), encoding="utf-8")

            summary = cls.buildStatusSummary(
                root,
                q_path,
                "hcip/data/audio/queue.json",
                ledger_lookup=lambda _r, _s: {"found": True, "status": "RUNNING"},
                queue_lookup=lambda _r, _w: {
                    "found": True,
                    "status": "STAGED",
                    "advanced": False,
                },
                clock_fn=lambda: 1500.0,
            )
            assert summary is not None
            self.assertTrue(summary["stale_lock"])
            self.assertTrue(summary["read_only"])
            self.assertFalse(summary["persisted"])
            self.assertEqual(summary["recovery_reason"], "unsent_composer_queue")
            self.assertEqual(json.loads(q_path.read_text("utf-8"))["status"], "RUNNING")


if __name__ == "__main__":
    unittest.main()
