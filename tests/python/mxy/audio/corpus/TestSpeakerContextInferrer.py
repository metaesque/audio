"""Unit tests for mxy.audio.corpus.SpeakerContextInferrer."""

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

from mxy.audio import core, corpus  # AudioxWorkspacePaths, SpeakerContextInferrer  # noqa: E402


class TestSpeakerContextInferrer(unittest.TestCase):
    """Verify candidate hint extraction and 2-person auto-context inference."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create shared temporary workspace with canonical project roster."""
        cls._tmp = tempfile.TemporaryDirectory()
        cls._root = Path(cls._tmp.name).resolve()
        ax = cls._root / "hcip" / "data" / "audio"
        (ax / "meetings").mkdir(parents=True, exist_ok=True)
        (ax / "audiox_project.json").write_text(
            json.dumps(
                {
                    "schemaVersion": 3,
                    "projectId": "hcip",
                    "defaults": {
                        "primarySpeakers": "Wade Holst, Todd Holst",
                        "secondarySpeakers": "Mark Speaker, Sherry Holst",
                        "domainVocab": ["Dr. Paul Parks", "Metaxy Research Inc."],
                    },
                }
            ),
            encoding="utf-8",
        )
        cls._paths = core.AudioxWorkspacePaths(
            projects_root=cls._root, domain_project="hcip"
        )
        cls._inferrer = corpus.SpeakerContextInferrer(paths=cls._paths)

    @classmethod
    def tearDownClass(cls) -> None:
        """Remove shared temporary workspace."""
        cls._tmp.cleanup()

    def test_isCandidatePerson_filter(self) -> None:
        """Accept person names while rejecting metadata and org tokens."""
        inf = corpus.SpeakerContextInferrer
        self.assertTrue(inf.isCandidatePerson("Mark Speaker"))
        self.assertTrue(inf.isCandidatePerson("Dr. Paul Parks"))
        self.assertFalse(inf.isCandidatePerson("Acoustic Profile"))
        self.assertFalse(inf.isCandidatePerson("Candidate Participants"))
        self.assertFalse(inf.isCandidatePerson("Unknown Speaker #1"))

    def test_extractSlugCandidates_aliases(self) -> None:
        """Resolve Bros alias and CamelCase multi-guest folder slugs."""
        inf = corpus.SpeakerContextInferrer
        self.assertEqual(
            inf.extractSlugCandidates("20261201-1338-Bros", ()),
            ["Wade Holst", "Todd Holst"],
        )
        names = inf.extractSlugCandidates(
            "20261107-1853-ErniePeters-ChrisSeimens", ()
        )
        self.assertEqual(names, ["Ernie Peters", "Chris Seimens"])

    def test_extractMarkdownCandidates_roster(self) -> None:
        """Extract participant bullets and expand first names via roster."""
        inf = corpus.SpeakerContextInferrer
        md = (
            "# Context\n"
            "- **Candidate Participants:** Wade, Sherry\n"
            "- Discussed with **Brad Leeson**.\n"
        )
        found = inf.extractMarkdownCandidates(
            md, ("Wade Holst", "Sherry Holst")
        )
        self.assertEqual(found, ["Wade Holst", "Sherry Holst", "Brad Leeson"])

    def test_samePerson_matching(self) -> None:
        """Match titles and first-name anchors while separating distinct people."""
        inf = corpus.SpeakerContextInferrer
        self.assertTrue(inf.samePerson("Dr. Paul Parks", "Paul Parks"))
        self.assertTrue(inf.samePerson("Wade", "Wade Holst"))
        self.assertFalse(inf.samePerson("Wade Holst", "Todd Holst"))

    def test_inferTwoUnknownOrder_cues(self) -> None:
        """Disambiguate two unknown labels via vocative greetings cleanly."""
        inf = corpus.SpeakerContextInferrer
        turns = [
            {"speaker": "Speaker 1", "text": "Thanks Trevor, good to connect."},
            {"speaker": "Speaker 2", "text": "Happy to help, Wade."},
        ]
        res = inf.inferTwoUnknownOrder(
            turns, ["Speaker 1", "Speaker 2"], ["Wade Holst", "Trevor Oliveira"]
        )
        self.assertEqual(
            res, {"Speaker 1": "Wade Holst", "Speaker 2": "Trevor Oliveira"}
        )

    def test_extractCandidateHints_unmatched(self) -> None:
        """Combine context, proposed, and slug hints minus known speakers."""
        ax = self._paths.defaultAudioxRoot("hcip")
        m_dir = ax / "meetings" / "20261218-1000-Meeting"
        m_dir.mkdir(parents=True, exist_ok=True)
        (m_dir / "context.md").write_text(
            "- **Candidate Participants:** Wade Holst, Brad Leeson\n",
            encoding="utf-8",
        )
        hints = self._inferrer.extractCandidateHints(
            m_dir, known_speakers=["Wade Holst"]
        )
        self.assertEqual(hints["unmatched_hints"], ["Brad Leeson"])

    def test_inferAutoContextItem_guest(self) -> None:
        """Infer 2-person guest mapping and fail closed on group slugs."""
        ax = self._paths.defaultAudioxRoot("hcip")
        ok_dir = ax / "meetings" / "20261218-1100-Mark-Speaker"
        org_dir = ax / "meetings" / "20261218-1130-BrooklinePR"
        ok_dir.mkdir(parents=True, exist_ok=True)
        org_dir.mkdir(parents=True, exist_ok=True)
        (ok_dir / "transcript.md").write_text(
            "[" + "00:05] Wade Holst: Hello.\n"
            "[" + "00:10] Unknown Speaker #1: Grid update.\n",
            encoding="utf-8",
        )
        (org_dir / "transcript.md").write_text(
            "[" + "00:05] Wade Holst: PR kickoff.\n"
            "[" + "00:10] Unknown Speaker #1: Timeline.\n",
            encoding="utf-8",
        )
        r_ok = self._inferrer.inferAutoContextItem(ok_dir)
        self.assertEqual(r_ok["status"], "proposed")
        self.assertEqual(r_ok["speaker_map"], {"Unknown Speaker #1": "Mark Speaker"})

        r_org = self._inferrer.inferAutoContextItem(org_dir)
        self.assertEqual(r_org["status"], "skipped")
        self.assertEqual(r_org["reason"], "group_or_org_slug")

    def test_proposeAutoContextMappings_batch(self) -> None:
        """Aggregate proposed and skipped items across scoped meetings."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            ax = root / "hcip" / "data" / "audio"
            m_dir = ax / "meetings" / "20261218-1200-Mark-Speaker"
            m_dir.mkdir(parents=True)
            (ax / "audiox_project.json").write_text(
                json.dumps(
                    {
                        "schemaVersion": 3,
                        "projectId": "hcip",
                        "defaults": {
                            "primarySpeakers": "Wade Holst",
                            "secondarySpeakers": "Mark Speaker",
                        },
                    }
                ),
                encoding="utf-8",
            )
            (m_dir / "transcript.md").write_text(
                "[" + "00:05] Wade Holst: Start.\n"
                "[" + "00:10] Unknown Speaker #1: Reply.\n",
                encoding="utf-8",
            )
            paths = core.AudioxWorkspacePaths(projects_root=root, domain_project="hcip")
            res = corpus.SpeakerContextInferrer(paths=paths).proposeAutoContextMappings(
                "hcip"
            )
            self.assertEqual(res["proposed_item_count"], 1)
            self.assertEqual(
                res["map_specs"],
                ["20261218-1200-Mark-Speaker:Unknown Speaker #1=Mark Speaker"],
            )


if __name__ == "__main__":
    unittest.main()
