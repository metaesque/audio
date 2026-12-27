#!/usr/bin/env python3
"""Unit tests for mxy.audio.corpus.MeetingMetaBundler."""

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

from mxy.audio import core, corpus  # AudioRecordingCleaner, MeetingMetaBundler  # noqa: E402


class TestMeetingMetaBundler(unittest.TestCase):
    """Verify Option 1B 5-file synthesis bundling, caps, and canary checks."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_bundleToFile_cap(self) -> None:
        """Prefer unversioned details.md, scrub context ticks, honor max_version."""
        bundler = corpus.MeetingMetaBundler
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            audiox_dir = root / "audio"
            m1 = audiox_dir / "meetings" / "20261110-0900-LegacyMeta"
            m2 = audiox_dir / "meetings" / "20261114-1400-VersionedCall"
            m3 = audiox_dir / "meetings" / "20261129-1842-ModernDetails"
            yt1 = audiox_dir / "moonshots" / "20261102-uA5NMUadmgg-episode"
            for d in (m1, m2, m3, yt1):
                d.mkdir(parents=True)

            (m1 / "meta_v10.md").write_text(
                "# Legacy Notes v10\n", encoding="utf-8"
            )
            (m2 / "summary_v10.md").write_text(
                "# Summary v10\n", encoding="utf-8"
            )
            (m2 / "actions_v10.md").write_text(
                "# Actions v10\n", encoding="utf-8"
            )
            (m2 / "summary_v11.md").write_text(
                "# Summary v11\n", encoding="utf-8"
            )
            (m2 / "details_v11.md").write_text(
                "# Details v11 M2\n", encoding="utf-8"
            )

            (m3 / "context.md").write_text(
                "Started 10 mins into `3d.html` review.\n", encoding="utf-8"
            )
            (m3 / "summary.md").write_text(
                "# Timeless Summary M3\n", encoding="utf-8"
            )
            (m3 / "actions_v10.md").write_text(
                "# Actions v10 M3\n", encoding="utf-8"
            )
            (m3 / "details.md").write_text(
                "# HCIP Details M3\n"
                "- **project_version:** 12\n"
                "- **layer_b_epoch:** 1\n\nModern v12 dossier.\n",
                encoding="utf-8",
            )

            (yt1 / "summary.md").write_text("# YT Summary\n", encoding="utf-8")
            (yt1 / "details.md").write_text("# YT Details\n", encoding="utf-8")

            out_file = audiox_dir / "hcip_meetings_bundle.md"
            count, _, _ = bundler.bundleToFile([audiox_dir], out_file)
            self.assertEqual(count, 3)

            text = out_file.read_text(encoding="utf-8")
            self.assertTrue(
                "# Details v11 M2" in text,
                self._diag(text, "# Details v11 M2"),
            )
            self.assertTrue(
                "# Authoritative User-Provided Context (context.md)" in text,
                self._diag(text, "Authoritative User-Provided Context"),
            )
            self.assertTrue(
                "(`context.md`)" not in text,
                self._diag(text, "(`context.md`)", False),
            )
            self.assertTrue(
                "Started 10 mins into 3d.html review." in text,
                self._diag(text, "Started 10 mins into 3d.html review."),
            )
            self.assertTrue(
                "Modern v12 dossier." in text,
                self._diag(text, "Modern v12 dossier."),
            )
            self.assertTrue(
                "# Actions v10 M3" not in text,
                self._diag(text, "# Actions v10 M3", False),
            )
            self.assertTrue(
                "# YT Summary" not in text,
                self._diag(text, "# YT Summary", False),
            )

            out_v10 = audiox_dir / "hcip_meetings_v10.md"
            bundler.bundle_to_file([audiox_dir], out_v10, max_version=10)
            v10_txt = out_v10.read_text(encoding="utf-8")
            self.assertTrue(
                "# Summary v10" in v10_txt,
                self._diag(v10_txt, "# Summary v10"),
            )
            self.assertTrue(
                "# Actions v10 M3" in v10_txt,
                self._diag(v10_txt, "# Actions v10 M3"),
            )
            self.assertTrue(
                "Modern v12 dossier." not in v10_txt,
                self._diag(v10_txt, "Modern v12 dossier.", False),
            )

    def test_bundleToFile_fivefile(self) -> None:
        """Bundle 5-file, standalone, and deduplicated legacy ledger folders."""
        bundler = corpus.MeetingMetaBundler
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            col = root / "channels"
            d_full = col / "20261204-0900-FiveFileFull"
            d_solo = col / "20261205-1100-FiveFileStandalone"
            d_dup = col / "20261206-1300-LegacyDupLedger"
            for d in (d_full, d_solo, d_dup):
                d.mkdir(parents=True)

            (d_full / "context.md").write_text(
                "Human note on speaker B.\n", encoding="utf-8"
            )
            (d_full / "summary.md").write_text(
                "# Executive Brief\n- **project_version:** 12\n\n"
                "Five-min brief v12.\n",
                encoding="utf-8",
            )
            (d_full / "details.md").write_text(
                "# Deep Baseline Dossier\n- **project_version:** 12\n\n"
                "Reconciled v12 clauses.\n",
                encoding="utf-8",
            )
            (d_full / "analysis.md").write_text(
                "# Timeless Forensic Analysis\n- **layer_a_epoch:** 1\n\n"
                "Forensic ledger facts.\n",
                encoding="utf-8",
            )
            (d_full / "actions_v11.md").write_text(
                "# Legacy Actions v11\n\nHistorical v11 actions.\n",
                encoding="utf-8",
            )

            (d_solo / "summary.md").write_text(
                "# Standalone Brief\n- **layer_a_epoch:** 1\n\n"
                "Zero-JSONL standalone brief.\n",
                encoding="utf-8",
            )
            (d_solo / "analysis.md").write_text(
                "# Standalone Analysis\n- **layer_a_epoch:** 1\n\n"
                "Standalone forensic ledger.\n",
                encoding="utf-8",
            )

            dup_ledger = (
                "# Legacy Ledger\n- **layer_a_epoch:** 1\n\nUnique dup marker.\n"
                '[RECORDS_JSONL]\n{"kind":"FACT"}\n[/RECORDS_JSONL]\n'
            )
            (d_dup / "summary.md").write_text(dup_ledger, encoding="utf-8")
            (d_dup / "analysis.md").write_text(dup_ledger, encoding="utf-8")

            out_latest = root / "bundle_latest.md"
            cnt, _, _ = bundler.bundleToFile([col], out_latest)
            self.assertEqual(cnt, 3)
            latest = out_latest.read_text(encoding="utf-8")

            i_brief = latest.find("Five-min brief v12.")
            i_det = latest.find("Reconciled v12 clauses.")
            i_ana = latest.find("Forensic ledger facts.")
            self.assertTrue(
                0 < i_brief < i_det < i_ana,
                self._diag(latest, "Five-min brief v12."),
            )
            self.assertTrue(
                "Historical v11 actions." not in latest,
                self._diag(latest, "Historical v11 actions.", False),
            )
            self.assertTrue(
                "Zero-JSONL standalone brief." in latest,
                self._diag(latest, "Zero-JSONL standalone brief."),
            )
            self.assertEqual(latest.count("Unique dup marker."), 1)

            out_v11 = root / "bundle_v11.md"
            bundler.bundleToFile([col], out_v11, max_version=11)
            v11_txt = out_v11.read_text(encoding="utf-8")
            self.assertTrue(
                "Five-min brief v12." not in v11_txt,
                self._diag(v11_txt, "Five-min brief v12.", False),
            )
            self.assertTrue(
                "Historical v11 actions." in v11_txt,
                self._diag(v11_txt, "Historical v11 actions."),
            )
            self.assertTrue(
                "Forensic ledger facts." in v11_txt,
                self._diag(v11_txt, "Forensic ledger facts."),
            )

    def test_bundleToFile_excluded(self) -> None:
        """Exclude v12-only 5-file brief+details under max_version=10."""
        bundler = corpus.MeetingMetaBundler
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            col = root / "meetings"
            v12_only = col / "20261208-0900-PureV12Only"
            v10_dup = col / "20261209-1000-PromotedDupV10"
            v12_only.mkdir(parents=True)
            v10_dup.mkdir(parents=True)

            (v12_only / "summary.md").write_text(
                "# Executive Brief\n- **project_version:** 12\n\nV12 brief.\n",
                encoding="utf-8",
            )
            (v12_only / "details.md").write_text(
                "# Dossier\n- **project_version:** 12\n\nV12 details.\n",
                encoding="utf-8",
            )

            dup_ledger = (
                "# Legacy Ledger\n- **layer_a_epoch:** 1\n\nSingle forensic.\n"
                '[RECORDS_JSONL]\n{"kind":"FACT"}\n[/RECORDS_JSONL]\n'
            )
            (v10_dup / "summary.md").write_text(dup_ledger, encoding="utf-8")
            (v10_dup / "analysis.md").write_text(dup_ledger, encoding="utf-8")
            (v10_dup / "actions_v10.md").write_text(
                "# Actions v10 OK\n", encoding="utf-8"
            )

            out_v10 = root / "capped_v10.md"
            cnt, _, _ = bundler.bundleToFile([col], out_v10, max_version=10)
            self.assertEqual(cnt, 1)
            txt = out_v10.read_text(encoding="utf-8")
            self.assertTrue(
                "V12 brief." not in txt, self._diag(txt, "V12 brief.", False)
            )
            self.assertTrue(
                "# Actions v10 OK" in txt,
                self._diag(txt, "# Actions v10 OK"),
            )
            self.assertEqual(txt.count("Single forensic."), 1)

    def test_collectMeetingEntries_empty(self) -> None:
        """Handle meta.md, file inputs, empty raises, and cleaner parity."""
        bundler = corpus.MeetingMetaBundler
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            empty_dir = root / "empty"
            empty_dir.mkdir()
            with self.assertRaises(FileNotFoundError):
                bundler.bundleToFile([empty_dir], root / "none.md")

            legacy_dir = root / "20260101-1000-OldMeta"
            legacy_dir.mkdir()
            meta_file = legacy_dir / "meta.md"
            meta_file.write_text("# Old Meta\nBody.", encoding="utf-8")

            entries = bundler.collectMeetingEntries([meta_file])
            self.assertEqual(len(entries), 1)
            md_txt, total_b = bundler.renderBundleMarkdown(
                entries, heading_title="CUSTOM BUNDLE", item_label="Episode"
            )
            self.assertEqual(total_b, len(entries[0][2]))
            self.assertTrue(
                "[BUNDLE-CANARY: INTACT | EPISODES: 1" in md_txt,
                self._diag(md_txt, "BUNDLE-CANARY: INTACT"),
            )
            self.assertTrue(
                core.AudioRecordingCleaner.isProtectedFilename("details.md")
            )


if __name__ == "__main__":
    unittest.main()
