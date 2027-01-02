"""Unit tests for mxy.audio.corpus.YtSpeakerHintExtractor."""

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

from mxy.audio import corpus  # SpeakerContextInferrer, YtSpeakerHintExtractor  # noqa: E402


class TestYtSpeakerHintExtractor(unittest.TestCase):
    """Single-SUT tests for Moonshots panelist and guest hint extraction."""

    @staticmethod
    def _diag(buf: str, needle: str) -> str:
        """Return bounded diagnostic string for context.md assertions."""
        return f"Missing {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_collectionPresetSpeakers(self) -> None:
        """Return regular Moonshots panelists and empty list for unknown."""
        ext = corpus.YtSpeakerHintExtractor
        ms = ext.collectionPresetSpeakers("moonshots")
        self.assertEqual(
            ms,
            [
                "Peter Diamandis",
                "Salim Ismail",
                "Dave Blundin",
                "Astro Teller",
            ],
        )
        self.assertEqual(ext.collectionPresetSpeakers("misc"), [])

    def test_isPlausiblePersonName_noise(self) -> None:
        """Accept real multi-word person names and reject company or topic noise."""
        ext = corpus.YtSpeakerHintExtractor
        self.assertTrue(ext.isPlausiblePersonName("Vlad Tenev"))
        self.assertTrue(ext.isPlausiblePersonName("Martine Rothblatt"))
        self.assertTrue(ext.isPlausiblePersonName("Dr. Paul Parks"))
        self.assertFalse(ext.isPlausiblePersonName("Anthropic"))
        self.assertFalse(ext.isPlausiblePersonName("Hugging Face"))
        self.assertFalse(ext.isPlausiblePersonName("White House"))
        self.assertFalse(ext.isPlausiblePersonName("Autonomous Weapons"))
        self.assertFalse(ext.isPlausiblePersonName("Moonshots Live"))

    def test_parseLegacyFrontmatter(self) -> None:
        """Extract frontmatter fields and pre-transcript description text."""
        ext = corpus.YtSpeakerHintExtractor
        raw = (
            '---\nvideo_id: "LNBzLTLuLUo"\n'
            'title: "Robinhood\'s Vlad Tenev on Tokenizing"\n'
            'publish_date: "2026-09-19"\n---\n\n'
            "# Robinhood Episode\n\n"
            "Guests: Vlad Tenev, Emad Mostaque\n\n"
            "## Verbatim Time-Coded Transcript\n\n"
            "[" + "00:00:05] Opening line.\n"
        )
        fm = ext.parseLegacyFrontmatter(raw)
        self.assertEqual(fm["video_id"], "LNBzLTLuLUo")
        self.assertEqual(fm["publish_date"], "2026-09-19")
        self.assertTrue("Vlad Tenev" in fm["description"])

    def test_extractTitleGuests_patterns(self) -> None:
        """Extract named episode guests across colon, on, and featuring titles."""
        ext = corpus.YtSpeakerHintExtractor
        g1 = ext.extractTitleGuests(
            "Robinhood's Vlad Tenev on Tokenizing Private AI Labs"
        )
        self.assertEqual(g1, ["Vlad Tenev"])
        g2 = ext.extractTitleGuests(
            "Palmer Luckey: Autonomous Weapons Are Ancient History"
        )
        self.assertEqual(g2, ["Palmer Luckey"])
        g3 = ext.extractTitleGuests(
            "AI Capex Outlook featuring Jared Isaacman | Moonshots #298"
        )
        self.assertEqual(g3, ["Jared Isaacman"])

    def test_extractDescriptionGuests(self) -> None:
        """Parse Guests lines, cue phrases, and executive bio roles cleanly."""
        ext = corpus.YtSpeakerHintExtractor
        desc = (
            "In this episode Peter Diamandis sits down with Brian Armstrong.\n"
            "Panelists: Salim Ismail, Dave Blundin, Emad Mostaque\n"
            "We also hear from Bret Taylor, Co-Founder of Sierra.\n"
        )
        guests = ext.extractDescriptionGuests(desc)
        for expected in (
            "Brian Armstrong",
            "Salim Ismail",
            "Dave Blundin",
            "Emad Mostaque",
            "Bret Taylor",
        ):
            self.assertTrue(expected in guests, f"Missing {expected} in {guests}")

    def test_extractChapters(self) -> None:
        """Format structured yt_dlp chapters and fallback description lines."""
        ext = corpus.YtSpeakerHintExtractor
        ch_struct = ext.extractChapters(
            {
                "chapters": [
                    {"start_time": 0, "title": "Intro"},
                    {"start_time": 615, "title": "Orbital Compute Economics"},
                ]
            }
        )
        self.assertEqual(
            ch_struct, ["00:00 - Intro", "10:15 - Orbital Compute Economics"]
        )
        ch_desc = ext.extractChapters(
            None, description="00:00 Cold Open\n14:20 Sodium Grid Storage\n"
        )
        self.assertEqual(
            ch_desc, ["00:00 - Cold Open", "14:20 - Sodium Grid Storage"]
        )

    def test_buildSpeakerHints_moonshots(self) -> None:
        """Deduplicate Moonshots panelists from episode-specific guest names."""
        ext = corpus.YtSpeakerHintExtractor
        hints = ext.buildSpeakerHints(
            collection="moonshots",
            title="Cathie Wood on Tesla SpaceX Merger",
            description="Joined by Salim Ismail and Astro Teller.",
        )
        self.assertEqual(hints["episode_guests"], ["Cathie Wood"])
        self.assertEqual(
            hints["candidate_speakers"],
            [
                "Peter Diamandis",
                "Salim Ismail",
                "Dave Blundin",
                "Astro Teller",
                "Cathie Wood",
            ],
        )

    def test_renderContextMarkdown(self) -> None:
        """Render context.md compatible with SpeakerContextInferrer parsing."""
        ext = corpus.YtSpeakerHintExtractor
        hints = ext.buildSpeakerHints(
            collection="moonshots",
            title="Martine Rothblatt: Growing Unlimited Organs",
        )
        md = ext.renderContextMarkdown(
            collection="moonshots",
            video_meta={
                "title": "Martine Rothblatt: Growing Unlimited Organs",
                "video_id": "2uiIEdmL040",
                "publish_date": "2026-09-15",
            },
            hints=hints,
            chapters=["00:00 - Intro"],
            existing_context="## Operator Notes\n\nKeep custom bio glossary.\n",
        )
        self.assertTrue(
            "Candidate Speakers: Peter Diamandis" in md
            or "**Candidate Speakers:** Peter Diamandis" in md,
            self._diag(md, "Candidate Speakers"),
        )
        self.assertTrue(
            "Martine Rothblatt" in md, self._diag(md, "Martine Rothblatt")
        )
        self.assertTrue(
            "Keep custom bio glossary." in md,
            self._diag(md, "Keep custom bio glossary."),
        )
        parsed = corpus.SpeakerContextInferrer.extractMarkdownCandidates(
            md, ()
        )
        self.assertTrue("Martine Rothblatt" in parsed, str(parsed))
        self.assertTrue("Peter Diamandis" in parsed, str(parsed))

    def test_syncItemContext_preserve(self) -> None:
        """Hydrate context.md from legacy caption frontmatter and info_meta."""
        ext = corpus.YtSpeakerHintExtractor
        with tempfile.TemporaryDirectory() as tmp:
            item = (
                Path(tmp).resolve()
                / "20260611-isd2y37j8v4-brian_armstrong_on_bitcoin"
            )
            item.mkdir()
            (item / "transcript.md").write_text(
                '---\nvideo_id: "isd2y37j8v4"\n'
                'title: "Brian Armstrong on Bitcoin & Base"\n'
                'publish_date: "2026-06-11"\n---\n\n'
                "Guests: Brian Armstrong\n\n"
                "## Verbatim Time-Coded Transcript\n\n"
                "[" + "00:00:04] Hello.\n",
                encoding="utf-8",
            )
            dry = ext.syncItemContext(item, collection="moonshots", dry_run=True)
            self.assertTrue(dry["updated"])
            self.assertEqual(dry["episode_guests"], ["Brian Armstrong"])
            self.assertFalse((item / "context.md").exists())

            live = ext.syncItemContext(item, collection="moonshots", dry_run=False)
            self.assertTrue(live["updated"])
            self.assertTrue((item / "context.md").is_file())

            again = ext.syncItemContext(item, collection="moonshots", dry_run=False)
            self.assertFalse(again["updated"])


if __name__ == "__main__":
    unittest.main()
