"""Unit tests for mxy.audio.chunk.ChunkTimestampNormalizer."""

from pathlib import Path
import sys
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    Path(__file__).resolve().parents[5] / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import chunk  # ChunkTimestampNormalizer  # noqa: E402


class TestChunkTimestampNormalizer(unittest.TestCase):
    """Verify [MM:SS]/[HH:MM:SS] shifting, drift rescaling, and overlap dedup."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_parseSeconds(self) -> None:
        """Parse MM:SS, cumulative MMM:SS, and HH:MM:SS timestamps."""
        norm = chunk.ChunkTimestampNormalizer
        self.assertEqual(norm.parseSeconds("[" + "00:00]"), 0)
        self.assertEqual(norm.parseSeconds("29:59"), 1799)
        self.assertEqual(norm.parseSeconds("60:00"), 3600)
        self.assertEqual(norm.parseSeconds("[" + "01:05:30]"), 3930)
        self.assertIsNone(norm.parseSeconds("12:60"))

    def test_formatTimestamp_rollover(self) -> None:
        """Emit [MM:SS] below 3600s and [HH:MM:SS] at or above 3600s."""
        norm = chunk.ChunkTimestampNormalizer
        self.assertEqual(norm.formatTimestamp(0), "[" + "00:00]")
        self.assertEqual(norm.formatTimestamp(3599), "[" + "59:59]")
        self.assertEqual(norm.formatTimestamp(3600), "[" + "01:00:00]")
        self.assertEqual(norm.formatTimestamp(3675), "[" + "01:01:15]")
        self.assertNotEqual(norm.formatTimestamp(3600), "[" + "60:00]")

    def test_computeShiftOffset_idempotent(self) -> None:
        """Shift 0-based clip timestamps and return 0 on shifted master input."""
        norm = chunk.ChunkTimestampNormalizer
        clip_txt = (
            "[" + "00:05] Wade Holst: Starting part two.\n"
            "[" + "29:50] Mark Speaker: Wrapping part two.\n"
        )
        self.assertEqual(norm.computeShiftOffset(clip_txt, 1800, 3600), 1800)
        master_txt = (
            "[" + "30:05] Wade Holst: Starting part two.\n"
            "[" + "59:50] Mark Speaker: Wrapping part two.\n"
        )
        self.assertEqual(norm.computeShiftOffset(master_txt, 1800, 3600), 0)

    def test_computeShiftOffset_drift(self) -> None:
        """Accept drifted 0-based clips up to 1.35x duration for +start_sec shift."""
        norm = chunk.ChunkTimestampNormalizer
        drifted = (
            "[" + "00:00] Wade Holst: Part three opening.\n"
            "[" + "32:28] Mark Speaker: Drifted past thirty minutes.\n"
        )
        self.assertEqual(norm.computeShiftOffset(drifted, 3600, 5400), 3600)
        self.assertEqual(norm.computeShiftOffset(drifted, 1800, 3600), 1800)
        excessive = (
            "[" + "00:00] Wade Holst: Way over drift bound.\n"
            "[" + "45:00] Mark Speaker: Exceeds 1.35x clip duration.\n"
        )
        self.assertEqual(norm.computeShiftOffset(excessive, 3600, 5400), 0)

    def test_normalizeMarkdown_shift(self) -> None:
        """Shift part 2 clip timestamps across the 1-hour boundary idempotently."""
        norm = chunk.ChunkTimestampNormalizer
        desc = {"part_index": 2, "total_parts": 3, "start_sec": 1800, "end_sec": 3600}
        raw = (
            "[" + "00:00] **Wade Martin Holst:** Midpoint check.\n"
            "[" + "29:55] Mark: Nearing one hour.\n"
            "[" + "30:00] Paige Fletcher: Exact hour rollover.\n"
        )
        first_pass = norm.normalizeMarkdown(
            raw, chunk_desc=desc, roster=["Wade Holst", "Mark Speaker", "Paige Holst"]
        )
        md = first_pass["markdown"]
        for needle in (
            "[" + "30:00] Wade Holst: Midpoint check.",
            "[" + "59:55] Mark Speaker: Nearing one hour.",
            "[" + "01:00:00] Paige Holst: Exact hour rollover.",
        ):
            self.assertTrue(needle in md, self._diag(md, needle))
        self.assertFalse(first_pass["rescaled"])
        second_pass = norm.normalizeMarkdown(
            md, chunk_desc=desc, roster=first_pass["speakers"]
        )
        self.assertEqual(second_pass["markdown"], md)
        self.assertEqual(second_pass["last_mmss"], "[" + "01:00:00]")

    def test_normalizeMarkdown_rescale(self) -> None:
        """Proportionally rescale drifted 32:28 clip onto [0, 30:00] before shift."""
        norm = chunk.ChunkTimestampNormalizer
        desc = {"part_index": 3, "total_parts": 3, "start_sec": 3600, "end_sec": 5400}
        raw = (
            "[" + "00:00] Wade Holst: Part three start.\n"
            "[" + "16:14] Mark Speaker: Halfway through drifted clip.\n"
            "[" + "32:28] Wade Holst: End of drifted thirty-minute clip.\n"
        )
        first = norm.normalizeMarkdown(raw, chunk_desc=desc)
        self.assertTrue(first["rescaled"])
        self.assertAlmostEqual(first["drift_scale"], 1800.0 / 1948.0, places=5)
        md = first["markdown"]
        for needle in (
            "[" + "01:00:00] Wade Holst: Part three start.",
            "[" + "01:15:00] Mark Speaker: Halfway through drifted clip.",
            "[" + "01:30:00] Wade Holst: End of drifted thirty-minute clip.",
        ):
            self.assertTrue(needle in md, self._diag(md, needle))
        second = norm.normalizeMarkdown(md, chunk_desc=desc)
        self.assertFalse(second["rescaled"])
        self.assertEqual(second["markdown"], md)

    def test_normalizeMarkdown_master(self) -> None:
        """Rescale drifted Part 1 and master-shifted Part 2; ignore >1.35x drift."""
        norm = chunk.ChunkTimestampNormalizer
        p1_desc = {"part_index": 1, "total_parts": 3, "start_sec": 0, "end_sec": 1800}
        p1 = norm.normalizeMarkdown(
            "[" + "00:00] Wade Holst: Start.\n[" + "32:28] Mark Speaker: End.\n",
            chunk_desc=p1_desc,
        )
        self.assertTrue(p1["rescaled"])
        self.assertEqual(p1["last_mmss"], "[" + "30:00]")

        p2_desc = {"part_index": 2, "total_parts": 3, "start_sec": 1800, "end_sec": 3600}
        p2_master = (
            "[" + "30:00] Wade Holst: Master start.\n"
            "[" + "01:02:28] Mark Speaker: Master drifted end.\n"
        )
        p2 = norm.normalizeMarkdown(p2_master, chunk_desc=p2_desc)
        self.assertTrue(p2["rescaled"])
        self.assertEqual(p2["last_mmss"], "[" + "01:00:00]")
        self.assertEqual(norm.normalizeMarkdown(p2["markdown"], chunk_desc=p2_desc)["markdown"], p2["markdown"])

        over = norm.normalizeMarkdown(
            "[" + "00:00] Wade Holst: Start.\n[" + "45:00] Mark Speaker: Way over.\n",
            chunk_desc=p1_desc,
        )
        self.assertFalse(over["rescaled"])
        self.assertEqual(over["last_mmss"], "[" + "45:00]")

    def test_resolveBounds_duration(self) -> None:
        """Prefer verified duration_sec over nominal end_sec when resolving bounds."""
        norm = chunk.ChunkTimestampNormalizer
        self.assertEqual(
            norm.resolveBounds(
                {"start_sec": 1800, "end_sec": 3600, "duration_sec": 1712.4}
            ),
            (1800, 3512),
        )
        self.assertEqual(
            norm.resolveBounds({"start_sec": 1800, "end_sec": 3600}),
            (1800, 3600),
        )

    def test_normalizeMarkdown_overshoot(self) -> None:
        """Rescale 33m55s and 1.40x overshoot monotonically onto verified bounds."""
        norm = chunk.ChunkTimestampNormalizer
        self.assertEqual(norm.MAX_DRIFT_RATIO, 1.40)
        desc = {
            "part_index": 2,
            "total_parts": 3,
            "start_sec": 1800,
            "end_sec": 3600,
            "duration_sec": 1800.0,
        }
        raw_3355 = (
            "[" + "00:00] Wade Holst: Opening second clip.\n"
            "[" + "16:58] Mark Speaker: Midpoint check.\n"
            "[" + "33:55] Wade Holst: Final line overshot past thirty minutes.\n"
        )
        res = norm.normalizeMarkdown(raw_3355, chunk_desc=desc)
        self.assertTrue(res["rescaled"])
        self.assertEqual(res["first_sec"], 1800)
        self.assertEqual(res["last_sec"], 3600)
        self.assertEqual(res["last_mmss"], "[" + "01:00:00]")
        idem = norm.normalizeMarkdown(res["markdown"], chunk_desc=desc)
        self.assertFalse(idem["rescaled"])
        self.assertEqual(idem["markdown"], res["markdown"])

        raw_140 = (
            "[" + "00:00] Wade Holst: Start.\n"
            "[" + "42:00] Mark Speaker: Exact 1.40x bound.\n"
        )
        res_140 = norm.normalizeMarkdown(raw_140, chunk_desc=desc)
        self.assertTrue(res_140["rescaled"])
        self.assertEqual(res_140["last_sec"], 3600)

        short_desc = {
            "part_index": 3,
            "total_parts": 3,
            "start_sec": 3600,
            "end_sec": 5400,
            "duration_sec": 600.0,
        }
        res_short = norm.normalizeMarkdown(
            "[" + "00:00] Wade Holst: Final part.\n"
            "[" + "13:00] Mark Speaker: Overshot short final clip.\n",
            chunk_desc=short_desc,
        )
        self.assertTrue(res_short["rescaled"])
        self.assertEqual(res_short["last_sec"], 4200)
        self.assertEqual(res_short["last_mmss"], "[" + "01:10:00]")

    def test_relocalizeTailLines(self) -> None:
        """Convert shifted master tail lines back to whole clip-local utterances."""
        norm = chunk.ChunkTimestampNormalizer
        tails = [
            "[" + "42:10] Wade Holst: Reviewing behind-the-meter gas interconnect.",
            "[" + "01:00:05] Mark Speaker: Confirmed regulatory filing path.",
        ]
        rel = norm.relocalizeTailLines(tails, start_sec=1800, max_lines=2)
        self.assertEqual(len(rel), 2)
        self.assertTrue(rel[0].startswith("[" + "12:10] Wade Holst:"))
        self.assertTrue(rel[1].startswith("[" + "30:05] Mark Speaker:"))

    def test_dedupeSegments_boundary(self) -> None:
        """Strip overlapping boundary utterances between adjacent chunks."""
        norm = chunk.ChunkTimestampNormalizer
        seg1 = (
            "[" + "29:40] Wade Holst: First unique turn before boundary.\n"
            "[" + "29:52] Mark Speaker: Shared overlap sentence across chunks.\n"
            "[" + "29:58] Wade Holst: Second shared overlap turn at boundary."
        )
        seg2 = (
            "[" + "29:52] Mark Speaker: Shared overlap sentence across chunks.\n"
            "[" + "29:59] Wade Holst: Second shared overlap turn at boundary.\n"
            "[" + "30:08] Mark Speaker: Fresh part two discussion begins here."
        )
        deduped = norm.dedupeSegments([seg1, seg2])
        joined = "\n\n".join(deduped)
        self.assertEqual(
            joined.count("Shared overlap sentence across chunks."), 1
        )
        self.assertEqual(
            joined.count("Second shared overlap turn at boundary."), 1
        )
        self.assertTrue(
            "Fresh part two discussion begins here." in joined,
            self._diag(joined, "Fresh part two discussion begins here."),
        )


if __name__ == "__main__":
    unittest.main()
