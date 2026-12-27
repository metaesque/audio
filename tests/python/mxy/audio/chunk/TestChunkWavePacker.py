"""Unit tests for mxy.audio.chunk.ChunkWavePacker."""

import json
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

from mxy.audio import chunk, core  # ChunkWaveManifestBuilder, ChunkWavePacker  # noqa: E402


class TestChunkWavePacker(unittest.TestCase):
    """Verify raw-file specs, 32-tok/sec wave partitioning, and SPRINT packing."""

    def test_buildRawFileSpec_digest(self) -> None:
        """Compute deterministic sha256_12, byte count, and encoded raw_url."""
        packer = chunk.ChunkWavePacker
        with tempfile.TemporaryDirectory() as tmp:
            m4a = Path(tmp).resolve() / "part01_of_01_00h00m00s_to_00h10m00s.m4a"
            m4a.write_bytes(b"ftypM4A-payload")
            spec = packer.buildRawFileSpec(
                m4a,
                "hcip/data/audio/meetings/20261218-Call/part01_of_01_00h00m00s_to_00h10m00s.m4a",
                base_url="http://127.0.0.1:8766/",
            )
            self.assertEqual(spec["size_bytes"], 15)
            self.assertEqual(len(spec["sha256_12"]), 12)
            self.assertEqual(spec["mime_type"], "audio/mp4")
            self.assertTrue(spec["is_binary"])
            self.assertTrue(
                spec["raw_url"].startswith("http://127.0.0.1:8766/raw-file?rel_path="),
                spec["raw_url"][:120],
            )

    def test_chunkDurationSec_sources(self) -> None:
        """Resolve duration from start/end metadata, filename span, or default."""
        packer = chunk.ChunkWavePacker
        self.assertEqual(
            packer.chunkDurationSec({"start_sec": 60, "end_sec": 660}), 600.0
        )
        self.assertEqual(
            packer.chunkDurationSec(
                {"filename": "part02_of_03_00h30m00s_to_00h45m00s.m4a"}
            ),
            900.0,
        )
        self.assertEqual(packer.chunkDurationSec({"filename": "misc.m4a"}), 1800.0)

    def test_chunkDurationSec_verified(self) -> None:
        """Prefer verified duration_sec metadata ahead of nominal start/end."""
        packer = chunk.ChunkWavePacker
        self.assertEqual(
            packer.chunkDurationSec(
                {"start_sec": 0, "end_sec": 1800, "duration_sec": 1420.5}
            ),
            1420.5,
        )

    def test_partitionWaveChunks_budget(self) -> None:
        """Pack 6 half-hour chunks together and split 5 one-hour chunks at 380k."""
        packer = chunk.ChunkWavePacker
        six_half = [
            {"part_index": i, "start_sec": (i - 1) * 1800, "end_sec": i * 1800}
            for i in range(1, 7)
        ]
        g_six = packer.partitionWaveChunks(six_half)
        self.assertEqual(len(g_six), 1)
        self.assertEqual(len(g_six[0][0]), 6)
        self.assertEqual(g_six[0][1], 10800.0)
        self.assertEqual(g_six[0][2], 379600)

        five_hour = [
            {"part_index": i, "start_sec": (i - 1) * 3600, "end_sec": i * 3600}
            for i in range(1, 6)
        ]
        g_five = packer.partitionWaveChunks(five_hour)
        self.assertEqual(len(g_five), 2)
        self.assertEqual([len(g[0]) for g in g_five], [3, 2])
        self.assertLessEqual(g_five[0][2], 380000)
        self.assertLessEqual(g_five[1][2], 380000)

    def test_buildWaveSprintDict_isolation(self) -> None:
        """Isolate per-batch .m4a input_files and omit model on effort-only."""
        packer = chunk.ChunkWavePacker
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            item = root / "hcip" / "data" / "audio" / "meetings" / "20261218-1000-Iso"
            item.mkdir(parents=True)
            fname = "part01_of_01_00h00m00s_to_00h10m00s.m4a"
            (item / fname).write_bytes(b"chunk-bytes")
            paths = core.AudioxWorkspacePaths(projects_root=root, domain_project="hcip")
            builder = chunk.ChunkWaveManifestBuilder(paths=paths)
            c_meta = chunk.AudioChunkPlanner.buildChunkMetadata(1, 1, 0.0, 600.0, 11)

            manifest, raw_specs = packer.buildWaveSprintDict(
                builder,
                "hcip",
                item,
                1,
                [c_meta],
                [c_meta],
                "hcip/data/audio/sprint_waves/brief.md",
                sprint_prefix="ax-mt-tr",
                model="effort-only",
            )
            self.assertEqual(manifest["sprint_id"], "ax-mt-tr-w01")
            self.assertFalse("model" in manifest)
            self.assertEqual(len(raw_specs), 1)
            self.assertFalse(any(p.endswith(".m4a") for p in manifest["context_files"]))
            b0 = manifest["batches"][0]
            self.assertEqual(b0["input_files"], [raw_specs[0]["rel_path"]])
            self.assertFalse("model" in b0)

    def test_buildWaveSprintDict_slash(self) -> None:
        """Stamp clean /neon med and --model headers across Turn 1 and Batch 2."""
        packer = chunk.ChunkWavePacker
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            item = root / "hcip" / "data" / "audio" / "meetings" / "20261218-1000-Hdr"
            item.mkdir(parents=True)
            c1 = chunk.AudioChunkPlanner.buildChunkMetadata(1, 2, 0.0, 600.0, 10)
            c2 = chunk.AudioChunkPlanner.buildChunkMetadata(2, 2, 600.0, 1200.0, 10)
            (item / c1["filename"]).write_bytes(b"c1")
            (item / c2["filename"]).write_bytes(b"c2")
            paths = core.AudioxWorkspacePaths(projects_root=root, domain_project="hcip")
            builder = chunk.ChunkWaveManifestBuilder(paths=paths)

            m_def, _ = packer.buildWaveSprintDict(
                builder, "hcip", item, 1, [c1, c2], [c1, c2], "brief.md"
            )
            for batch in m_def["batches"]:
                self.assertTrue(
                    batch["prompt"].startswith("/neon med\nTranscribe "),
                    batch["prompt"][:120],
                )
                self.assertTrue(
                    "[MED]" not in batch["prompt"],
                    batch["prompt"][:120],
                )

            m_carb, _ = packer.buildWaveSprintDict(
                builder,
                "hcip",
                item,
                1,
                [c1, c2],
                [c1, c2],
                "brief.md",
                model="4 Carbon",
            )
            for batch in m_carb["batches"]:
                self.assertTrue(
                    batch["prompt"].startswith("/carbon med\nTranscribe "),
                    batch["prompt"][:120],
                )
                self.assertTrue(
                    "[MED]" not in batch["prompt"],
                    batch["prompt"][:120],
                )

            m_eff, _ = packer.buildWaveSprintDict(
                builder,
                "hcip",
                item,
                1,
                [c1],
                [c1],
                "brief.md",
                model="effort-only",
            )
            self.assertTrue(m_eff["batches"][0]["prompt"].startswith("[MED] "))

    def test_buildWaveSprintDict_gear(self) -> None:
        """Propagate HIGH/LOW gear into manifest, batches, and clean headers."""
        packer = chunk.ChunkWavePacker
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            item = root / "hcip" / "data" / "audio" / "meetings" / "20261218-1100-Gear"
            item.mkdir(parents=True)
            c1 = chunk.AudioChunkPlanner.buildChunkMetadata(1, 1, 0.0, 600.0, 10)
            (item / c1["filename"]).write_bytes(b"c1")
            paths = core.AudioxWorkspacePaths(projects_root=root, domain_project="hcip")
            builder = chunk.ChunkWaveManifestBuilder(paths=paths)

            m_hi, _ = packer.buildWaveSprintDict(
                builder, "hcip", item, 1, [c1], [c1], "brief.md", gear="HIGH"
            )
            self.assertEqual(m_hi["gear"], "HIGH")
            self.assertEqual(m_hi["batches"][0]["gear"], "HIGH")
            p_hi = m_hi["batches"][0]["prompt"]
            self.assertTrue(p_hi.startswith("/neon high\nTranscribe "), p_hi[:120])
            self.assertTrue("[HIGH]" not in p_hi, p_hi[:120])

            m_lo, _ = packer.buildWaveSprintDict(
                builder, "hcip", item, 1, [c1], [c1], "brief.md", gear="low"
            )
            self.assertEqual(m_lo["gear"], "LOW")
            self.assertEqual(m_lo["batches"][0]["gear"], "LOW")
            p_lo = m_lo["batches"][0]["prompt"]
            self.assertTrue(p_lo.startswith("/neon low\nTranscribe "), p_lo[:120])
            self.assertTrue("[LOW]" not in p_lo, p_lo[:120])

            m_eff, _ = packer.buildWaveSprintDict(
                builder, "hcip", item, 1, [c1], [c1], "brief.md",
                model="effort-only", gear="HIGH",
            )
            self.assertTrue(m_eff["batches"][0]["prompt"].startswith("[HIGH] "))

            with self.assertRaises(ValueError):
                packer.buildWaveSprintDict(
                    builder, "hcip", item, 1, [c1], [c1], "brief.md", gear="XHIGH"
                )

    def test_emitItemWaves_writes(self) -> None:
        """Skip writes in dry_run and emit brief plus SPRINT files live."""
        packer = chunk.ChunkWavePacker
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            ax = root / "hcip" / "data" / "audio"
            item = ax / "meetings" / "20261218-1100-Emit"
            item.mkdir(parents=True)
            fname = "part01_of_01_00h00m00s_to_00h10m00s.m4a"
            (item / fname).write_bytes(b"audio-data")
            paths = core.AudioxWorkspacePaths(projects_root=root, domain_project="hcip")
            builder = chunk.ChunkWaveManifestBuilder(paths=paths)
            c_meta = chunk.AudioChunkPlanner.buildChunkMetadata(1, 1, 0.0, 600.0, 10)
            plan = chunk.AudioChunkPlanner.resolveProfileTimeline()

            dry_out: list[str] = []
            dry_waves = packer.emitItemWaves(
                builder, "hcip", ax, item, "hcip/data/audio/meetings/20261218-1100-Emit",
                [c_meta], [c_meta], plan, 0, True, dry_out, scope_slug="meetings",
                sprint_prefix="ax-mt-tr",
            )
            self.assertEqual(len(dry_waves), 1)
            self.assertFalse((ax / "sprint_waves").exists())

            live_out: list[str] = []
            live_waves = packer.emitItemWaves(
                builder, "hcip", ax, item, "hcip/data/audio/meetings/20261218-1100-Emit",
                [c_meta], [c_meta], plan, 0, False, live_out, scope_slug="meetings",
                sprint_prefix="ax-mt-tr",
            )
            self.assertEqual(len(live_waves), 1)
            sprint_p = root / live_waves[0]["sprint_file_rel"]
            self.assertTrue(sprint_p.is_file())
            body = sprint_p.read_text(encoding="utf-8")
            parsed = json.loads(
                body.split("[SPRINT]\n", 1)[1].rsplit("\n[/SPRINT]", 1)[0]
            )
            self.assertEqual(parsed["sprint_id"], "ax-mt-tr-w01")


if __name__ == "__main__":
    unittest.main()
