"""Unit tests for mxy.audio.core.ItemProvenanceStore."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
AUDIOX_ROOT = Path(__file__).resolve().parents[5]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    AUDIOX_ROOT / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core  # ItemProvenanceStore  # noqa: E402


class TestItemProvenanceStore(unittest.TestCase):
    """Single-SUT tests for ItemProvenanceStore metadata and upgrades."""

    def test_parseFolderMetadata_youtube(self) -> None:
        """Parse YouTube video_id, publish_date, and slug from folder names."""
        store = core.ItemProvenanceStore
        yt_info = store.parseFolderMetadata(
            "20261005-FO8VXvS8aw4-astro_teller_inside_google_x"
        )
        self.assertEqual(yt_info["publish_date"], "2026-10-05")
        self.assertEqual(yt_info["yyyymmdd"], "20261005")
        self.assertEqual(yt_info["video_id"], "FO8VXvS8aw4")
        self.assertEqual(yt_info["title_slug"], "astro_teller_inside_google_x")

        mt_info = store.parseFolderMetadata("20261210-1259-Mark-Speaker")
        self.assertEqual(mt_info["publish_date"], "2026-12-10")
        self.assertEqual(mt_info["video_id"], "")

    def test_saveMeta_merge(self) -> None:
        """Preserve existing item_meta.json keys when saving updates."""
        store = core.ItemProvenanceStore
        with tempfile.TemporaryDirectory() as tmp:
            item = (
                Path(tmp).resolve()
                / "20261023-LeSIe50WfLI-spacex_ai_business"
            )
            item.mkdir()
            (item / "item_meta.json").write_text(
                json.dumps({"archived": False, "custom_tag": "v12"}),
                encoding="utf-8",
            )
            merged = store.saveMeta(
                item, {"transcript_provenance": "caption_auto"}
            )
            self.assertFalse(merged["archived"])
            self.assertEqual(merged["custom_tag"], "v12")
            self.assertEqual(merged["video_id"], "LeSIe50WfLI")
            self.assertEqual(merged["publish_date"], "2026-10-23")
            self.assertEqual(store.loadMeta(item)["video_id"], "LeSIe50WfLI")

    def test_inferTranscriptProvenance_caption(self) -> None:
        """Classify legacy VTT frontmatter and bare timestamps as caption_auto."""
        store = core.ItemProvenanceStore
        self.assertEqual(store.inferTranscriptProvenance("   "), "none")
        vtt_md = (
            '---\nvideo_id: "LeSIe50WfLI"\npublish_date: "2026-10-23"\n---\n\n'
            "## Verbatim Time-Coded Transcript\n\n"
            "[" + "00:00:07] >> Welcome back to Moonshots.\n"
            "[" + "00:00:15] Today we cover orbital AI clusters.\n"
        )
        self.assertEqual(
            store.inferTranscriptProvenance(vtt_md), "caption_auto"
        )

    def test_inferTranscriptProvenance_diarized(self) -> None:
        """Classify speaker-attributed timestamp turns as audio_diarized."""
        store = core.ItemProvenanceStore
        diarized_md = (
            "# Verbatim Master Transcript\n\n"
            "[" + "00:05] Peter Diamandis: Welcome to Moonshots episode 305.\n"
            "[" + "00:18] Salim Ismail: Great to be here with the mates.\n"
            "[" + "00:42] Astro Teller: Let us test the bottleneck first.\n"
        )
        self.assertEqual(
            store.inferTranscriptProvenance(diarized_md), "audio_diarized"
        )

    def test_resolveProvenance_fallback(self) -> None:
        """Prefer item_meta.json provenance and fall back to disk inference."""
        store = core.ItemProvenanceStore
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp).resolve() / "20261005-FO8VXvS8aw4-astro"
            item.mkdir()
            self.assertEqual(store.resolveProvenance(item), "none")
            (item / "transcript.md").write_text(
                "[" + "00:00:03] >> Unattributed auto caption stream.\n",
                encoding="utf-8",
            )
            self.assertEqual(store.resolveProvenance(item), "caption_auto")
            store.stampProvenance(
                item,
                provenance="audio_diarized",
                clock_fn=lambda: "2027-01-02T00:00:00Z",
            )
            self.assertEqual(store.resolveProvenance(item), "audio_diarized")

    def test_stampProvenance_dryrun(self) -> None:
        """Skip writing item_meta.json during dry_run provenance stamping."""
        store = core.ItemProvenanceStore
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp).resolve() / "20261005-FO8VXvS8aw4-dry"
            item.mkdir()
            res = store.stampProvenance(
                item,
                provenance="caption_auto",
                dry_run=True,
                clock_fn=lambda: "2027-01-02T01:00:00Z",
            )
            self.assertEqual(res["transcript_provenance"], "caption_auto")
            self.assertFalse((item / "item_meta.json").exists())
            with self.assertRaises(ValueError):
                store.stampProvenance(item, provenance="invalid_kind")

    def test_needsDiarizeUpgrade_states(self) -> None:
        """Flag caption_auto and empty dirs for upgrade while skipping diarized."""
        store = core.ItemProvenanceStore
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp).resolve() / "20261005-FO8VXvS8aw4-upg"
            item.mkdir()
            self.assertTrue(store.needsDiarizeUpgrade(item))
            (item / "transcript.md").write_text(
                "[" + "00:02] Peter Diamandis: Opening turn.\n"
                "[" + "00:09] Dave Blundin: Second turn.\n",
                encoding="utf-8",
            )
            store.promoteToAudioDiarized(item, speaker_roster=["Peter Diamandis"])
            self.assertFalse(store.needsDiarizeUpgrade(item))
            self.assertTrue(store.needsDiarizeUpgrade(item, force=True))

    def test_prepareUpgradeSlot_backup(self) -> None:
        """Back up caption_auto transcript.md without deleting syntheses."""
        store = core.ItemProvenanceStore
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp).resolve() / "20261005-FO8VXvS8aw4-slot"
            item.mkdir()
            caption_body = (
                '---\nvideo_id: "FO8VXvS8aw4"\n---\n'
                "[" + "00:00:05] >> Auto caption line.\n"
            )
            (item / "transcript.md").write_text(caption_body, encoding="utf-8")
            (item / "summary.md").write_text("# Keep Summary\n", encoding="utf-8")

            dry = store.prepareUpgradeSlot(item, dry_run=True)
            self.assertTrue(dry["prepared"])
            self.assertTrue((item / "transcript.md").is_file())
            self.assertFalse((item / "transcript.caption_auto.md").exists())

            live = store.prepareUpgradeSlot(item, dry_run=False)
            self.assertTrue(live["prepared"])
            self.assertTrue(live["backed_up"])
            self.assertFalse((item / "transcript.md").exists())
            self.assertEqual(
                (item / "transcript.caption_auto.md").read_text(encoding="utf-8"),
                caption_body,
            )
            self.assertTrue((item / "summary.md").is_file())
            meta = store.loadMeta(item)
            self.assertEqual(meta["diarize_status"], "pending_waves")
            self.assertEqual(
                meta["caption_backup_filename"], "transcript.caption_auto.md"
            )

    def test_promoteToAudioDiarized(self) -> None:
        """Record audio_diarized status and speaker roster in item_meta.json."""
        store = core.ItemProvenanceStore
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp).resolve() / "20261005-FO8VXvS8aw4-done"
            item.mkdir()
            (item / "transcript.md").write_text(
                "[" + "00:01] Peter Diamandis: Done.\n", encoding="utf-8"
            )
            meta = store.promoteToAudioDiarized(
                item,
                speaker_roster=["Peter Diamandis", "Astro Teller"],
                clock_fn=lambda: "2027-01-02T02:00:00Z",
            )
            self.assertEqual(meta["transcript_provenance"], "audio_diarized")
            self.assertEqual(meta["diarize_status"], "complete")
            self.assertEqual(
                meta["diarized_speakers"], ["Peter Diamandis", "Astro Teller"]
            )
            skip = store.prepareUpgradeSlot(item)
            self.assertFalse(skip["prepared"])


if __name__ == "__main__":
    unittest.main()
