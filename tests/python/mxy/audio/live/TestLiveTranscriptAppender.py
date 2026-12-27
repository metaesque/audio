#!/usr/bin/env python3
"""Unit tests for mxy.audio.live.LiveTranscriptAppender."""

from pathlib import Path
import sys
import tempfile
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    Path(__file__).resolve().parents[5] / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core, live  # AudioRecordingCleaner, LiveTranscriptAppender  # noqa: E402


class _StepClock:
    """Deterministic monotonic clock stub for offline session tests."""

    def __init__(self, start: float = 1765000000.0, step: float = 5.0) -> None:
        """Initialize starting epoch and fixed increment step."""
        self.current = start
        self.step = step

    def __call__(self) -> float:
        """Return current timestamp and advance clock by step seconds."""
        val = self.current
        self.current += self.step
        return val


class TestLiveTranscriptAppender(unittest.TestCase):
    """Verify Option 1B monotonic turns, bookmarks, recovery, and promotion."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_formatTimestamp_hours(self) -> None:
        """Format seconds into bracketed MM:SS or HH:MM:SS timestamps."""
        app = live.LiveTranscriptAppender
        lb, rb = "[", "]"
        self.assertEqual(app.formatTimestamp(0), f"{lb}00:00{rb}")
        self.assertEqual(app.formatTimestamp(65.4), f"{lb}01:05{rb}")
        self.assertEqual(app.formatTimestamp(3599), f"{lb}59:59{rb}")
        self.assertEqual(app.formatTimestamp(3600), f"{lb}01:00:00{rb}")
        self.assertEqual(app.format_timestamp(3725), f"{lb}01:02:05{rb}")

    def test_parseTimestamp_slug(self) -> None:
        """Parse bracketed timestamps, sanitize slugs, and scrub backticks."""
        app = live.LiveTranscriptAppender
        ts_short = app.formatTimestamp(125)
        ts_long = app.formatTimestamp(7322)
        self.assertEqual(app.parseTimestamp(ts_short), 125)
        self.assertEqual(app.parse_timestamp(ts_long), 7322)
        self.assertIsNone(app.parseTimestamp("invalid"))
        self.assertIsNone(app.parseTimestamp("01:99"))
        self.assertEqual(
            app.sanitizeSlug("HCIP Field Walk #1!!"),
            "HCIP-Field-Walk-1",
        )
        self.assertEqual(app.sanitize_slug("   "), "session")
        scrubbed = app.scrubText(f"avoid {chr(96)}code{chr(96)}\u2014now")
        self.assertTrue(
            chr(96) not in scrubbed, self._diag(scrubbed, chr(96), False)
        )

    def test_startSession_unique(self) -> None:
        """Allocate collision-free session IDs and resume active sessions."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "audio"
            clock = _StepClock(start=1765022400.0, step=1.0)
            appender = live.LiveTranscriptAppender(root, clock_fn=clock)

            s1 = appender.startSession(
                slug="Site Walk", title="Site Walk", speakers=["Wade"]
            )
            s2 = appender.startSession(slug="Site Walk", title="Second Walk")
            self.assertNotEqual(s1["id"], s2["id"])
            self.assertTrue(s2["id"].endswith("-02"))
            self.assertEqual(len(appender.listSessions(status="active")), 2)

            resumed = appender.startSession(session_id=s1["id"])
            self.assertEqual(resumed["id"], s1["id"])

    def test_appendTurns_monotonic(self) -> None:
        """Clamp overlapping turn onsets monotonically and deduplicate seq."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "audio"
            appender = live.LiveTranscriptAppender(root, clock_fn=_StepClock())
            st = appender.startSession(slug="chp-sync", title="CHP Sync")
            sid = st["id"]

            after1 = appender.appendTurns(
                sid,
                [
                    {
                        "start": 4.2,
                        "end": 9.0,
                        "speaker": "Wade",
                        "text": "Checking 800 VDC bus.",
                    },
                    {
                        "start": 12.0,
                        "end": 18.0,
                        "speaker": "Todd",
                        "text": "Confirmed on meter.",
                    },
                ],
                chunk_offset_sec=0.0,
                seq=1,
            )
            self.assertEqual(after1["turns"], 2)
            self.assertEqual(after1["offset"], 12)

            dup = appender.appendTurns(
                sid,
                [{"start": 20.0, "speaker": "Wade", "text": "Duplicate"}],
                seq=1,
            )
            self.assertEqual(dup["turns"], 2)

            after2 = appender.appendTurns(
                sid,
                [
                    {
                        "start": 1.0,
                        "end": 5.0,
                        "speaker": "Wade",
                        "text": "Overlapped window.",
                    },
                    {
                        "start": 3605.0,
                        "end": 3610.0,
                        "speaker": "Todd",
                        "text": "Past one hour.",
                    },
                ],
                chunk_offset_sec=0.0,
                seq=2,
            )
            self.assertEqual(after2["turns"], 4)
            self.assertEqual(after2["offset"], 3605)

            tx = (root / "live" / sid / "transcript.md").read_text(
                encoding="utf-8"
            )
            n1 = (
                f"{live.LiveTranscriptAppender.formatTimestamp(12)} "
                "Wade: Overlapped window."
            )
            n2 = (
                f"{live.LiveTranscriptAppender.formatTimestamp(3605)} "
                "Todd: Past one hour."
            )
            self.assertTrue(n1 in tx, self._diag(tx, n1))
            self.assertTrue(n2 in tx, self._diag(tx, n2))

    def test_addBookmark_tail(self) -> None:
        """Append inline bookmarks and slice line-aligned transcript tails."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "audio"
            appender = live.LiveTranscriptAppender(
                root, clock_fn=_StepClock(step=10.0)
            )
            sid = appender.startSession(slug=" greenhouse ")["id"]

            appender.appendTurns(
                sid,
                [
                    {
                        "start": 25.0,
                        "end": 30.0,
                        "speaker": "Wade",
                        "text": "CO2 dosing check.",
                    }
                ],
                seq=1,
            )
            marked = appender.addBookmark(
                sid, label="Check valve quote", offset_sec=28.0
            )
            self.assertEqual(len(marked["marks"]), 1)
            self.assertEqual(marked["marks"][0]["sec"], 28)

            tail_info = appender.readTail(sid, max_chars=512)
            self.assertFalse(tail_info["truncated"])
            needle = "[BOOKMARK] Check valve quote"
            self.assertTrue(
                needle in tail_info["tail"],
                self._diag(tail_info["tail"], needle),
            )

    def test_recoverSession_orphan(self) -> None:
        """Purge partial staging files and reconstruct state from transcript."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "audio"
            appender = live.LiveTranscriptAppender(root, clock_fn=_StepClock())
            sid = appender.startSession(slug="recovery-check")["id"]
            appender.appendTurns(
                sid,
                [
                    {
                        "start": 42.0,
                        "end": 48.0,
                        "speaker": "Paige",
                        "text": "Pivot flow nominal.",
                    }
                ],
                seq=1,
            )
            appender.addBookmark(sid, label="Flow verified", offset_sec=50.0)

            s_dir = root / "live" / sid
            (s_dir / "session_state.json").unlink()
            (s_dir / "transcript.md.tmp").write_text("orphan", encoding="utf-8")
            (s_dir / "chunks" / "chunk_0001.opus").write_bytes(b"OggS")
            (s_dir / "chunks" / "chunk_0002.partial").write_bytes(b"broken")

            healed = appender.recoverSession(sid)
            self.assertEqual(healed["turns"], 1)
            self.assertEqual(healed["offset"], 50)
            self.assertEqual(healed["seq"], 1)
            spk_str = ",".join(healed["speakers"])
            self.assertTrue(
                "Paige" in healed["speakers"], self._diag(spk_str, "Paige")
            )
            self.assertEqual(len(healed["marks"]), 1)
            self.assertFalse((s_dir / "transcript.md.tmp").exists())
            self.assertFalse((s_dir / "chunks" / "chunk_0002.partial").exists())

    def test_finalizeSession_guard(self) -> None:
        """Promote session into collection and block path-traversal IDs."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "audio"
            appender = live.LiveTranscriptAppender(root, clock_fn=_StepClock())
            sid = appender.startSession(slug="board-call", title="Board Call")[
                "id"
            ]
            (root / "live" / sid / "chunks" / "chunk_0001.opus").write_bytes(
                b"OggS"
            )
            appender.appendTurns(
                sid,
                [
                    {
                        "start": 10.0,
                        "end": 20.0,
                        "speaker": "Wade",
                        "text": "Quorum established.",
                    }
                ],
                seq=1,
            )

            res = appender.finalizeSession(
                sid, collection="meetings", purge_raw_chunks=True
            )
            item_dir = Path(res["item_dir"])
            self.assertTrue((item_dir / "transcript.md").is_file())
            self.assertTrue((item_dir / "item_meta.json").is_file())
            self.assertEqual(res["state"]["status"], "finalized")

            inspection = core.AudioRecordingCleaner.inspectRecordingDir(
                item_dir
            )
            self.assertEqual(inspection["partial_files"], [])
            with self.assertRaises(ValueError):
                appender.appendTurns(sid, [{"start": 30.0, "text": "Late"}])
            for bad_id in ("", "../escape", "nested/dir", ".."):
                with self.assertRaises(ValueError):
                    appender.readState(bad_id)


if __name__ == "__main__":
    unittest.main()
