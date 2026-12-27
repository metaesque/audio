#!/usr/bin/env python3
"""Unit tests for mxy.audio.corpus.SpeakerTriage."""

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

from mxy.audio import core, corpus  # AudioxWorkspacePaths, SpeakerTriage  # noqa: E402


class TestSpeakerTriage(unittest.TestCase):
    """Verify 1-file speaker triage dossier export and atomic map application."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    @staticmethod
    def _seedWorkspace(root: Path) -> core.AudioxWorkspacePaths:
        """Create synthetic hcip meetings tree with noisy context metadata."""
        for proj in ("audio", "hcip"):
            for sub in ("bin", "data", "docs", "lib", "tests"):
                (root / proj / sub).mkdir(parents=True, exist_ok=True)
        mt = root / "hcip" / "data" / "audio" / "meetings"
        m1 = mt / "20261201-1338-Bros"
        m2 = mt / "20261212-1326-Trevor-Oliveira"
        m1.mkdir(parents=True, exist_ok=True)
        m2.mkdir(parents=True, exist_ok=True)
        (m1 / "context.md").write_text(
            "# Meeting Context: Bros\n\n"
            "- **Acoustic Profile:** auto\n"
            "- **Transcription Rule:** Keep timestamps\n"
            "- **Candidate Participants:** Wade Martin Holst, Todd Holst, "
            "Sherry Holst (spouse)\n",
            encoding="utf-8",
        )
        (m1 / "transcript.md").write_text(
            "[" + "18:10] **Wade Holst:** What timezone are we in?\n"
            "[" + "18:15] **Unknown Speaker #1:** I work tonight.\n"
            "[" + "18:42] **Unknown Speaker #1:** Make it 11:30 or 1:00.\n"
            "[" + "19:15] **Todd Holst:** Sounds good.\n",
            encoding="utf-8",
        )
        (m2 / "context.md").write_text(
            "# Meeting Context\n"
            "- **Acoustic Profile:** restaurant_suppress\n"
            "- **Attended:** Confirmed\n"
            "- **Participants:** Wade Holst, Trevor Oliveira, Paige Fletcher\n",
            encoding="utf-8",
        )
        (m2 / "transcript.md").write_text(
            "[" + "00:10] Wade Holst: Welcome to Hays.\n"
            "[" + "01:20] Unknown Speaker #1: Let us review the substation.\n"
            "[" + "05:30] Unknown Speaker #2: Bringing lunch shortly.\n",
            encoding="utf-8",
        )
        return core.AudioxWorkspacePaths(
            projects_root=root, domain_project="hcip"
        )

    def test_extractContextCandidates_clean(self) -> None:
        """Extract participant bullets while stripping metadata noise headings."""
        self.assertTrue("SpeakerTriage" in corpus.__all__)
        ctx = (
            "# Meeting Context\n"
            "- **Acoustic Profile:** restaurant_suppress\n"
            "- **Transcription Rule:** Strict\n"
            "- **Candidate Participants:** Wade Martin Holst, "
            "Paige Fletcher (partner), Confirmed\n"
            "- **Attendees:** Trevor Oliveira; Unknown Speaker #1\n"
        )
        names = corpus.SpeakerTriage.extractContextCandidates(ctx)
        self.assertEqual(names, ["Wade Holst", "Paige Holst", "Trevor Oliveira"])

    def test_filterCandidateNames_noise(self) -> None:
        """Drop metadata headings, placeholders, and duplicate names."""
        filtered = corpus.SpeakerTriage.filterCandidateNames(
            [
                "Acoustic Profile",
                "Transcription Rule",
                "Confirmed",
                "Sherry Holst",
                "sherry holst",
                "Unknown Speaker #2",
                "Burt Vance",
            ]
        )
        self.assertEqual(filtered, ["Sherry Holst", "Burt Vance"])

    def test_exportTriage_preserve(self) -> None:
        """Export zero-backtick dossier and preserve confirmed names on rerun."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._seedWorkspace(root)
            triage = corpus.SpeakerTriage(paths=paths)
            exp1 = triage.exportTriage(project_name="hcip", collections=["meetings"])
            self.assertTrue(exp1["ok"])
            self.assertEqual(exp1["flagged_item_count"], 2)
            self.assertEqual(exp1["unknown_label_count"], 3)
            md_p = root / "hcip/data/audio/meetings/SPEAKER_TRIAGE.md"
            js_p = root / "hcip/data/audio/meetings/speaker_resolutions.json"
            self.assertTrue(md_p.is_file() and js_p.is_file())
            md_txt = md_p.read_text(encoding="utf-8")
            self.assertTrue("\x60" not in md_txt, self._diag(md_txt, "\x60", False))
            for needle in (
                "## 20261201-1338-Bros",
                "Sherry Holst",
                "[" + "18:15]..[" + "18:42]",
                ">>> [" + "18:15] Unknown Speaker #1: I work tonight.",
                "Trevor Oliveira",
            ):
                self.assertTrue(needle in md_txt, self._diag(md_txt, needle))
            self.assertFalse("Acoustic Profile" in md_txt)
            self.assertFalse("Transcription Rule" in md_txt)

            data = json.loads(js_p.read_text(encoding="utf-8"))
            data["items"][0]["unknowns"][0]["resolved_name"] = "Sherry Holst"
            js_p.write_text(json.dumps(data, indent=2), encoding="utf-8")

            triage.exportTriage(project_name="hcip", collections=["meetings"])
            data2 = json.loads(js_p.read_text(encoding="utf-8"))
            self.assertEqual(
                data2["items"][0]["unknowns"][0]["resolved_name"],
                "Sherry Holst",
            )

    def test_loadResolutionMap_formats(self) -> None:
        """Parse rich JSON, flat JSON, and text ItemSlug:Old=New map files."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            flat_p = root / "flat.json"
            flat_p.write_text(
                json.dumps(
                    {
                        "20261201-1338-Bros": {
                            "Unknown Speaker #1": "Sherry Holst",
                            "Unknown Speaker #2": "",
                        }
                    }
                ),
                encoding="utf-8",
            )
            flat = corpus.SpeakerTriage.loadResolutionMap(flat_p)
            self.assertEqual(
                flat["mappings"],
                {"20261201-1338-Bros": {"Unknown Speaker #1": "Sherry Holst"}},
            )
            self.assertEqual(flat["skipped_blank_count"], 1)

            txt_p = root / "speakers.map"
            txt_p.write_text(
                "# comment\n"
                "20261201-1338-Bros:Unknown Speaker #1=Paige Fletcher\n",
                encoding="utf-8",
            )
            parsed_txt = corpus.SpeakerTriage.loadResolutionMap(txt_p)
            self.assertEqual(
                parsed_txt["mappings"],
                {"20261201-1338-Bros": {"Unknown Speaker #1": "Paige Holst"}},
            )

    def test_loadResolutionMap_invalid(self) -> None:
        """Reject unresolved unknown placeholders inside resolution map files."""
        with tempfile.TemporaryDirectory() as tmp:
            bad_p = Path(tmp).resolve() / "bad.json"
            bad_p.write_text(
                json.dumps(
                    {
                        "items": [
                            {
                                "item_name": "20261201-1338-Bros",
                                "unknowns": [
                                    {
                                        "label": "Unknown Speaker #1",
                                        "resolved_name": "Speaker 2",
                                    }
                                ],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                corpus.SpeakerTriage.loadResolutionMap(bad_p)

    def test_applyTriage_atomic(self) -> None:
        """Patch confirmed speakers atomically while skipping blank entries."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._seedWorkspace(root)
            triage = corpus.SpeakerTriage(paths=paths)
            triage.exportTriage(project_name="hcip", collections=["meetings"])
            js_p = root / "hcip/data/audio/meetings/speaker_resolutions.json"
            data = json.loads(js_p.read_text(encoding="utf-8"))
            data["items"][0]["unknowns"][0]["resolved_name"] = "Sherry Holst"
            data["items"][1]["unknowns"][0]["resolved_name"] = "Trevor Oliveira"
            js_p.write_text(json.dumps(data, indent=2), encoding="utf-8")

            applied = triage.applyTriage(
                project_name="hcip", collections=["meetings"]
            )
            self.assertEqual(applied["patched_item_count"], 2)
            self.assertEqual(applied["total_turn_replacements"], 3)
            self.assertEqual(applied["skipped_blank_count"], 1)
            self.assertTrue(
                "hcip/data/audio/meetings/20261201-1338-Bros/transcript.md"
                in applied["outputs"]
            )
            tr1 = (
                root / "hcip/data/audio/meetings/20261201-1338-Bros/transcript.md"
            ).read_text(encoding="utf-8")
            tr2 = (
                root
                / "hcip/data/audio/meetings/20261212-1326-Trevor-Oliveira/transcript.md"
            ).read_text(encoding="utf-8")
            self.assertTrue("**Sherry Holst:** I work tonight." in tr1)
            self.assertTrue("Trevor Oliveira: Let us review" in tr2)
            self.assertTrue("Unknown Speaker #2" in tr2)

    def test_applyTriage_mapfile(self) -> None:
        """Support explicit --map-file overrides and dry-run preview safely."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = self._seedWorkspace(root)
            triage = corpus.SpeakerTriage(paths=paths)
            ext_map = root / "custom.map"
            ext_map.write_text(
                "Bros:Unknown Speaker #1=Sherry Holst\n", encoding="utf-8"
            )
            dry = triage.applyTriage(
                project_name="hcip",
                collections=["meetings"],
                map_file=ext_map,
                dry_run=True,
            )
            self.assertEqual(dry["patched_item_count"], 1)
            tr1 = (
                root / "hcip/data/audio/meetings/20261201-1338-Bros/transcript.md"
            ).read_text(encoding="utf-8")
            self.assertTrue("Unknown Speaker #1" in tr1)


if __name__ == "__main__":
    unittest.main()
