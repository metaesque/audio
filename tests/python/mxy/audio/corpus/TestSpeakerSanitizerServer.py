"""Unit tests for mxy.audio.corpus.SpeakerSanitizerServer."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

AUDIO_LIB = Path(__file__).resolve().parents[5] / "lib" / "python"
CORE_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
for _p in (CORE_LIB, AUDIO_LIB):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core, corpus  # AudioxWorkspacePaths, SpeakerSanitizerServer  # noqa: E402


class TestSpeakerSanitizerServer(unittest.TestCase):
    """Offline unit tests for SpeakerSanitizerServer routes and Range audio."""

    def _buildWorkspace(self, tmp_str: str) -> tuple[Path, Path, corpus.SpeakerSanitizerServer]:
        """Create a temp workspace with master-audio and chunk-audio meetings."""
        root = Path(tmp_str).resolve()
        ax_root = root / "hcip" / "data" / "audio"
        meetings = ax_root / "meetings"
        meetings.mkdir(parents=True, exist_ok=True)
        (ax_root / "audiox_project.json").write_text(
            json.dumps(
                {
                    "project": "hcip",
                    "defaults": {
                        "primarySpeakers": "Wade Holst, Todd Holst, Mark Speaker"
                    },
                }
            ),
            encoding="utf-8",
        )
        m1 = meetings / "20270101-1000-SiteWalk"
        m1.mkdir()
        (m1 / "original.m4a").write_bytes(bytes(range(100)))
        (m1 / "context.md").write_text(
            "# Context\n- Participants: Wade Holst, Todd Holst\n",
            encoding="utf-8",
        )
        (m1 / "transcript.md").write_text(
            "\n".join(
                [
                    "# Transcript",
                    "[00:05] **Wade Holst:** Welcome to the site walk.",
                    "[00:12] **Speaker 2:** Thanks Wade, pump pressure looks solid.",
                    "[00:25] **Wade Holst:** Great, let us check the manifold.",
                    "[00:40] **Speaker 2:** Flow meter is calibrated at 2 MW.",
                    "[01:05] **Speaker 2:** We can order valves next week.",
                    "[01:30] **Speaker 2:** Sending the quote tonight.",
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        m2 = meetings / "20270101-1400-ChunksOnly"
        m2.mkdir()
        (m2 / "part01_of_02_00h00m00s_to_00h30m00s.m4a").write_bytes(b"A" * 40)
        (m2 / "part02_of_02_00h30m00s_to_01h00m00s.m4a").write_bytes(b"B" * 60)
        (m2 / "transcript.md").write_text(
            "\n".join(
                [
                    "# Transcript",
                    "[35:10] **Speaker 1:** Second chunk test utterance.",
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        paths = core.AudioxWorkspacePaths(
            projects_root=root, domain_project="hcip"
        )
        srv = corpus.SpeakerSanitizerServer(
            paths=paths,
            project_name="hcip",
            collections=("meetings",),
            audiox_root=ax_root,
        )
        return root, meetings, srv

    @staticmethod
    def _collect(chunks) -> bytes:
        """Join an HTTP response byte iterator into a single bytes buffer."""
        return b"".join(chunks)

    def test_isLoopbackOrigin(self) -> None:
        """Verify loopback origins are permitted and remote origins rejected."""
        cls = corpus.SpeakerSanitizerServer
        self.assertTrue(cls.isLoopbackOrigin(None))
        self.assertTrue(cls.isLoopbackOrigin("http://127.0.0.1:7706"))
        self.assertTrue(cls.isLoopbackOrigin("http://localhost:7706"))
        self.assertFalse(cls.isLoopbackOrigin("https://evil.example.com"))

    def test_parseTimestampSec(self) -> None:
        """Verify MM:SS and HH:MM:SS timestamps parse to integer seconds."""
        cls = corpus.SpeakerSanitizerServer
        self.assertEqual(cls.parseTimestampSec("[02:15]"), 135)
        self.assertEqual(cls.parseTimestampSec("[01:02:03]"), 3723)
        self.assertEqual(cls.parseTimestampSec("invalid"), 0)

    def test_discoverAudioSources_master(self) -> None:
        """Verify original.m4a takes precedence as master audio source."""
        with tempfile.TemporaryDirectory() as tmp:
            _, meetings, _ = self._buildWorkspace(tmp)
            info = corpus.SpeakerSanitizerServer.discoverAudioSources(
                meetings / "20270101-1000-SiteWalk"
            )
            self.assertEqual(info["mode"], "master")
            self.assertEqual(info["default"], "original.m4a")

    def test_discoverAudioSources_chunks(self) -> None:
        """Verify canonical part*_of_*.m4a files are used when master absent."""
        with tempfile.TemporaryDirectory() as tmp:
            _, meetings, _ = self._buildWorkspace(tmp)
            info = corpus.SpeakerSanitizerServer.discoverAudioSources(
                meetings / "20270101-1400-ChunksOnly"
            )
            self.assertEqual(info["mode"], "chunks")
            self.assertEqual(len(info["chunks"]), 2)
            self.assertEqual(info["chunks"][1]["start_sec"], 1800)

    def test_mapTurnAudio_chunks(self) -> None:
        """Verify chunk fallback subtracts chunk start_sec from turn time."""
        with tempfile.TemporaryDirectory() as tmp:
            _, meetings, _ = self._buildWorkspace(tmp)
            info = corpus.SpeakerSanitizerServer.discoverAudioSources(
                meetings / "20270101-1400-ChunksOnly"
            )
            fname, offset = corpus.SpeakerSanitizerServer.mapTurnAudio(
                "[35:10]", info
            )
            self.assertEqual(fname, "part02_of_02_00h30m00s_to_01h00m00s.m4a")
            self.assertEqual(offset, 310)

    def test_resolveItemDir_traversal(self) -> None:
        """Verify traversal segments outside audiox_root are rejected."""
        with tempfile.TemporaryDirectory() as tmp:
            _, _, srv = self._buildWorkspace(tmp)
            self.assertIsNone(srv.resolveItemDir("..", "meetings"))
            self.assertIsNone(srv.resolveItemDir("meetings", "../audiox_project.json"))
            self.assertIsNotNone(
                srv.resolveItemDir("meetings", "20270101-1000-SiteWalk")
            )

    def test_buildState(self) -> None:
        """Verify buildState lists flagged meetings, roster, and audio offsets."""
        with tempfile.TemporaryDirectory() as tmp:
            _, _, srv = self._buildWorkspace(tmp)
            state = srv.buildState()
            self.assertEqual(state["flagged_item_count"], 2)
            self.assertTrue("Mark Speaker" in state["project_roster"])
            by_name = {m["item_name"]: m for m in state["meetings"]}
            chunks_mtg = by_name["20270101-1400-ChunksOnly"]
            self.assertEqual(chunks_mtg["audio_mode"], "chunks")
            sample_turns = chunks_mtg["unknown_speakers"][0]["samples"][0]["turns"]
            self.assertEqual(sample_turns[0]["audio_offset_sec"], 310)

    def test_getSamples(self) -> None:
        """Verify getSamples paginates unknown-speaker dialogue exchanges."""
        with tempfile.TemporaryDirectory() as tmp:
            _, _, srv = self._buildWorkspace(tmp)
            res = srv.getSamples(
                "meetings", "20270101-1000-SiteWalk", "Speaker 2", offset=2, limit=2
            )
            self.assertEqual(res["total_turns"], 4)
            self.assertGreaterEqual(len(res["samples"]), 1)

    def test_applySpeakers(self) -> None:
        """Verify applySpeakers atomically updates transcript.md and context.md."""
        with tempfile.TemporaryDirectory() as tmp:
            _, meetings, srv = self._buildWorkspace(tmp)
            res = srv.applySpeakers(
                "meetings",
                "20270101-1000-SiteWalk",
                {"Speaker 2": "Todd Holst"},
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["remaining_unknown_count"], 0)
            tx = (meetings / "20270101-1000-SiteWalk" / "transcript.md").read_text(
                encoding="utf-8"
            )
            self.assertTrue("Todd Holst" in tx and "Speaker 2" not in tx)

    def test_dispatchRequest_root(self) -> None:
        """Verify GET / serves zero-CDN HTML5 sanitizer page."""
        with tempfile.TemporaryDirectory() as tmp:
            _, _, srv = self._buildWorkspace(tmp)
            status, hdrs, chunks = srv.dispatchRequest("GET", "/")
            body = self._collect(chunks).decode("utf-8")
            self.assertEqual(status, 200)
            self.assertTrue("text/html" in hdrs["Content-Type"])
            self.assertTrue(
                "audio-player" in body,
                f"Missing audio-player in {len(body)}B (head={body[:120]!r})",
            )

    def test_dispatchRequest_ping(self) -> None:
        """Verify GET /ping returns loopback health JSON."""
        with tempfile.TemporaryDirectory() as tmp:
            _, _, srv = self._buildWorkspace(tmp)
            status, _, chunks = srv.dispatchRequest("GET", "/ping")
            data = json.loads(self._collect(chunks).decode("utf-8"))
            self.assertEqual(status, 200)
            self.assertTrue(data["ok"])

    def test_dispatchRequest_origin(self) -> None:
        """Verify non-loopback Origin headers fail closed with HTTP 403."""
        with tempfile.TemporaryDirectory() as tmp:
            _, _, srv = self._buildWorkspace(tmp)
            status, _, _ = srv.dispatchRequest(
                "GET", "/api/state", headers={"Origin": "https://attacker.test"}
            )
            self.assertEqual(status, 403)

    def test_dispatchRequest_range206(self) -> None:
        """Verify GET /api/audio honors HTTP Range bytes=10-19 with 206."""
        with tempfile.TemporaryDirectory() as tmp:
            _, _, srv = self._buildWorkspace(tmp)
            url = (
                "/api/audio?collection=meetings"
                "&item=20270101-1000-SiteWalk&file=original.m4a"
            )
            status, hdrs, chunks = srv.dispatchRequest(
                "GET", url, headers={"Range": "bytes=10-19"}
            )
            self.assertEqual(status, 206)
            self.assertEqual(hdrs["Content-Range"], "bytes 10-19/100")
            self.assertEqual(hdrs["Accept-Ranges"], "bytes")
            self.assertEqual(self._collect(chunks), bytes(range(10, 20)))

    def test_dispatchRequest_range416(self) -> None:
        """Verify invalid or out-of-bounds HTTP Range returns 416."""
        with tempfile.TemporaryDirectory() as tmp:
            _, _, srv = self._buildWorkspace(tmp)
            url = (
                "/api/audio?collection=meetings"
                "&item=20270101-1000-SiteWalk&file=original.m4a"
            )
            status, hdrs, _ = srv.dispatchRequest(
                "GET", url, headers={"Range": "bytes=500-600"}
            )
            self.assertEqual(status, 416)
            self.assertEqual(hdrs["Content-Range"], "bytes */100")

    def test_dispatchRequest_head(self) -> None:
        """Verify HEAD /api/audio returns headers and zero body bytes."""
        with tempfile.TemporaryDirectory() as tmp:
            _, _, srv = self._buildWorkspace(tmp)
            url = (
                "/api/audio?collection=meetings"
                "&item=20270101-1000-SiteWalk&file=original.m4a"
            )
            status, hdrs, chunks = srv.dispatchRequest("HEAD", url)
            self.assertEqual(status, 200)
            self.assertEqual(hdrs["Content-Length"], "100")
            self.assertEqual(self._collect(chunks), b"")

    def test_dispatchRequest_traversal(self) -> None:
        """Verify GET /api/audio rejects path traversal and non-m4a files."""
        with tempfile.TemporaryDirectory() as tmp:
            _, _, srv = self._buildWorkspace(tmp)
            s1, _, _ = srv.dispatchRequest(
                "GET",
                "/api/audio?collection=meetings&item=20270101-1000-SiteWalk&file=../x.m4a",
            )
            s2, _, _ = srv.dispatchRequest(
                "GET",
                "/api/audio?collection=meetings&item=20270101-1000-SiteWalk&file=transcript.md",
            )
            self.assertEqual(s1, 400)
            self.assertEqual(s2, 400)

    def test_dispatchRequest_apply(self) -> None:
        """Verify POST /api/apply patches transcript and returns updated count."""
        with tempfile.TemporaryDirectory() as tmp:
            _, _, srv = self._buildWorkspace(tmp)
            payload = json.dumps(
                {
                    "collection": "meetings",
                    "item": "20270101-1000-SiteWalk",
                    "mappings": {"Speaker 2": "Todd Holst"},
                }
            ).encode("utf-8")
            status, _, chunks = srv.dispatchRequest(
                "POST", "/api/apply", body=payload
            )
            data = json.loads(self._collect(chunks).decode("utf-8"))
            self.assertEqual(status, 200)
            self.assertEqual(data["remaining_unknown_count"], 0)

    def test_createHttpServer(self) -> None:
        """Verify createHttpServer constructs an unbound loopback server."""
        with tempfile.TemporaryDirectory() as tmp:
            _, _, srv = self._buildWorkspace(tmp)
            httpd = srv.createHttpServer(bind_and_activate=False)
            self.assertEqual(httpd.server_address, ("127.0.0.1", 7706))
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
