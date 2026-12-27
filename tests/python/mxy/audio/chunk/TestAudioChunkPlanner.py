"""Unit tests for mxy.audio.chunk.AudioChunkPlanner."""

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

from mxy.audio import chunk  # AudioChunkPlanner  # noqa: E402


class TestAudioChunkPlanner(unittest.TestCase):
    """Verify acoustic filter profiles, timeline splits, and chunk math."""

    def test_formatHhmmss_metadata(self) -> None:
        """Verify HHhMMmSSs, cumulative [MM:SS], and canonical filenames."""
        planner = chunk.AudioChunkPlanner
        self.assertEqual(planner.formatHhmmss(3665), "01h01m05s")
        self.assertEqual(
            planner.formatCumulativeMmss(5415), "[" + "90:15]"
        )
        self.assertEqual(
            planner.formatPartChunkFilename(1, 2, "00h00m00s", "00h20m00s"),
            "part01_of_02_00h00m00s_to_00h20m00s.m4a",
        )
        meta = planner.buildChunkMetadata(
            2, 4, 1800.0, 3600.0, size_bytes=4096
        )
        self.assertEqual(
            meta["filename"], "part02_of_04_00h30m00s_to_01h00m00s.m4a"
        )
        self.assertEqual(
            meta["md_filename"], "part02_of_04_00h30m00s_to_01h00m00s.md"
        )
        self.assertEqual(meta["start_mmss"], "[" + "30:00]")
        self.assertEqual(meta["end_mmss"], "[" + "60:00]")
        self.assertEqual(meta["size_bytes"], 4096)

    def test_buildPlannedChunks_zones(self) -> None:
        """Verify planned chunk offsets and canonical names across zones."""
        planner = chunk.AudioChunkPlanner
        no_ov = planner.buildPlannedChunks(3700.0, 1800.0, 0.0)
        self.assertEqual(len(no_ov), 3)
        self.assertEqual(no_ov[0]["start_sec"], 0)
        self.assertEqual(no_ov[1]["start_sec"], 1800)
        self.assertEqual(no_ov[2]["end_sec"], 3700)

        with_ov = planner.buildPlannedChunks(3600.0, 1800.0, 15.0)
        self.assertEqual(len(with_ov), 2)
        self.assertEqual(with_ov[1]["start_sec"], 1785)

        timeline = [
            (0.0, "restaurant_suppress"),
            (3270.0, "pocket_enhance"),
        ]
        zoned = planner.buildPlannedChunks(
            4200.0, 1200.0, overlap=0.0, timeline=timeline
        )
        self.assertEqual(len(zoned), 4)
        self.assertEqual(
            zoned[2]["filename"], "part03_of_04_00h40m00s_to_01h00m00s.m4a"
        )
        self.assertEqual(zoned[0]["acoustic_profiles"], ["restaurant_suppress"])
        self.assertEqual(
            zoned[2]["acoustic_profiles"],
            ["restaurant_suppress", "pocket_enhance"],
        )
        self.assertEqual(zoned[3]["acoustic_profiles"], ["pocket_enhance"])

    def test_buildAfChain_profiles(self) -> None:
        """Verify default_interview, restaurant_suppress, and pocket_enhance."""
        planner = chunk.AudioChunkPlanner
        d_chain = planner.buildAfChain("default_interview")
        self.assertTrue("afftdn=nf=-25" in d_chain, d_chain[:120])
        self.assertTrue("loudnorm=I=-16" in d_chain, d_chain[:120])
        self.assertTrue("aresample=16000" in d_chain, d_chain[:120])

        r_chain = planner.buildAfChain("restaurant_suppress")
        self.assertTrue("highpass=f=130" in r_chain, r_chain[:120])
        self.assertTrue("lowpass=f=7200" in r_chain, r_chain[:120])
        self.assertTrue("afftdn=nf=-25" in r_chain, r_chain[:120])
        self.assertTrue("agate=mode=downward" in r_chain, r_chain[:120])
        self.assertTrue("range=0.1585" in r_chain, r_chain[:120])
        self.assertTrue(
            "alimiter=" in r_chain and "level=0" in r_chain, r_chain[:120]
        )
        self.assertTrue("loudnorm" not in r_chain, r_chain[:120])
        self.assertTrue("dynaudnorm" not in r_chain, r_chain[:120])
        self.assertTrue("acompressor" not in r_chain, r_chain[:120])

        p_chain = planner.buildAfChain("pocket_enhance")
        self.assertTrue("highpass=f=160" in p_chain, p_chain[:120])
        self.assertTrue("treble=g=5:f=2800" in p_chain, p_chain[:120])
        self.assertTrue("afftdn=nf=-25" in p_chain, p_chain[:120])
        self.assertTrue("dynaudnorm=" in p_chain, p_chain[:120])
        self.assertTrue("loudnorm" not in p_chain, p_chain[:120])

        with self.assertRaises(ValueError):
            planner.buildAfChain("unknown_profile")

    def test_chunkSecondsFromMinutes_defaults(self) -> None:
        """Verify 20.0m restaurant default vs 30.0m standard default."""
        planner = chunk.AudioChunkPlanner
        self.assertEqual(
            planner.chunkSecondsFromMinutes(None, "restaurant_suppress"),
            1200.0,
        )
        self.assertEqual(
            planner.chunkSecondsFromMinutes(None, "default_interview"),
            1800.0,
        )
        self.assertEqual(
            planner.chunkSecondsFromMinutes(None, "pocket_enhance"),
            1800.0,
        )
        self.assertEqual(
            planner.chunkSecondsFromMinutes(25.0, "restaurant_suppress"),
            1500.0,
        )
        self.assertEqual(
            planner.chunkSecondsFromMinutes(0.2, "default_interview"),
            60.0,
        )

    def test_resolveProfileTimeline_switches(self) -> None:
        """Verify comma-delimited and repeatable switch timeline parsing."""
        planner = chunk.AudioChunkPlanner
        spec = "00:00:restaurant_suppress,54:30:pocket_enhance"
        res = planner.resolveProfileTimeline(
            profile="auto", switch_profiles=[spec]
        )
        self.assertEqual(res["base_profile"], "restaurant_suppress")
        self.assertEqual(res["default_chunk_mins"], 20.0)
        self.assertTrue(res["is_multi_zone"])
        self.assertEqual(
            res["timeline_tuples"],
            [(0.0, "restaurant_suppress"), (3270.0, "pocket_enhance")],
        )

        collapsed = planner.resolveProfileTimeline(
            profile="restaurant_suppress",
            switch_profiles=[
                "15:00:restaurant_suppress",
                "01:02:05:pocket_enhance",
            ],
        )
        self.assertEqual(
            collapsed["timeline_tuples"],
            [(0.0, "restaurant_suppress"), (3725.0, "pocket_enhance")],
        )

        with self.assertRaises(ValueError):
            planner.resolveProfileTimeline(
                profile="auto", switch_profiles=["bad_ts:pocket_enhance"]
            )

    def test_resolveProfileTimeline_context(self) -> None:
        """Verify context.md Acoustic Profile and Profile Switch auto lookup."""
        planner = chunk.AudioChunkPlanner
        with tempfile.TemporaryDirectory() as tmp:
            item_dir = Path(tmp).resolve()
            ctx_path = item_dir / "context.md"
            ctx_path.write_text(
                "# Meeting Context\n"
                "- **Acoustic Profile:** restaurant_suppress (JOEY lunch)\n"
                "- **Profile Switch:** 54:30:pocket_enhance (walk to AER)\n",
                encoding="utf-8",
            )
            res = planner.resolveProfileTimeline(
                profile="auto", context_path=ctx_path
            )
            self.assertEqual(res["base_profile"], "restaurant_suppress")
            self.assertEqual(res["default_chunk_mins"], 20.0)
            self.assertEqual(
                res["timeline_tuples"],
                [(0.0, "restaurant_suppress"), (3270.0, "pocket_enhance")],
            )

            fallback = planner.resolveProfileTimeline(
                profile="auto", context_path=item_dir / "missing_context.md"
            )
            self.assertEqual(fallback["base_profile"], "default_interview")
            self.assertEqual(fallback["default_chunk_mins"], 30.0)
            self.assertFalse(fallback["is_multi_zone"])

    def test_resolveChunkFilterSpec_zones(self) -> None:
        """Verify single-zone -af vs split-zone -filter_complex concat graph."""
        planner = chunk.AudioChunkPlanner
        timeline = [
            (0.0, "restaurant_suppress"),
            (3270.0, "pocket_enhance"),
        ]
        c1 = planner.resolveChunkFilterSpec(0.0, 1200.0, timeline)
        self.assertEqual(c1["mode"], "af")
        self.assertEqual(c1["filter_arg"], "-af")
        self.assertTrue(
            "agate=mode=downward" in c1["filter_spec"], c1["filter_spec"][:120]
        )

        c3 = planner.resolveChunkFilterSpec(2400.0, 3600.0, timeline)
        self.assertEqual(c3["mode"], "filter_complex")
        self.assertEqual(c3["filter_arg"], "-filter_complex")
        fc = c3["filter_spec"]
        self.assertTrue(
            "atrim=start=0.000:end=870.000,asetpts=PTS-STARTPTS" in fc,
            fc[:120],
        )
        self.assertTrue(
            "atrim=start=870.000:end=1200.000,asetpts=PTS-STARTPTS" in fc,
            fc[:120],
        )
        self.assertTrue("agate=mode=downward" in fc, fc[:120])
        self.assertTrue("treble=g=5:f=2800" in fc, fc[:120])
        self.assertTrue("concat=n=2:v=0:a=1" in fc, fc[:120])

    def test_flow_snakeAliases(self) -> None:
        """Verify 2-line snake_case descriptor aliases stay bound for callers."""
        planner = chunk.AudioChunkPlanner
        chain = planner.build_af_chain()
        self.assertTrue("loudnorm=I=-16" in chain, chain[:120])
        self.assertEqual(planner.chunk_seconds_from_minutes(30.0), 1800.0)
        self.assertEqual(planner.format_hhmmss(65), "00h01m05s")
        self.assertEqual(
            planner.format_cumulative_mmss(65), "[" + "01:05]"
        )
        self.assertEqual(
            planner.format_part_chunk_filename(
                1, 2, "00h00m00s", "00h20m00s"
            ),
            "part01_of_02_00h00m00s_to_00h20m00s.m4a",
        )
        meta = planner.build_chunk_metadata(1, 2, 0.0, 600.0, size_bytes=256)
        self.assertEqual(meta["size_bytes"], 256)
        planned = planner.build_planned_chunks(1200.0, 600.0)
        self.assertEqual(len(planned), 2)


if __name__ == "__main__":
    unittest.main()
