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

    def test_mapTurnAudio_clamp(self) -> None:
        """Clamp chunk-mode seek offset against cached duration_sec."""
        with tempfile.TemporaryDirectory() as tmp:
            _, meetings, _ = self._buildWorkspace(tmp)
            m2 = meetings / "20270101-1400-ChunksOnly"
            (m2 / "progress.json").write_text(
                json.dumps(
                    {
                        "phase": "completed",
                        "chunks": [
                            {
                                "filename": "part02_of_02_00h30m00s_to_01h00m00s.m4a",
                                "duration_sec": 1755.0,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            info = corpus.SpeakerSanitizerServer.discoverAudioSources(m2)
            fname, offset = corpus.SpeakerSanitizerServer.mapTurnAudio(
                "[" + "59:55]", info
            )
            self.assertEqual(fname, "part02_of_02_00h30m00s_to_01h00m00s.m4a")
            self.assertEqual(offset, 1755)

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

    def test_applySpeakers_receipt(self) -> None:
        """Verify applySpeakers flushes a single-line terminal receipt."""
        import io

        with tempfile.TemporaryDirectory() as tmp:
            root, _, _ = self._buildWorkspace(tmp)
            ax_root = root / "hcip" / "data" / "audio"
            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            buf = io.StringIO()
            srv = corpus.SpeakerSanitizerServer(
                paths=paths,
                project_name="hcip",
                collections=("meetings",),
                audiox_root=ax_root,
                out_stream=buf,
            )
            srv.applySpeakers(
                "meetings",
                "20270101-1000-SiteWalk",
                {"Speaker 2": "Todd Holst"},
            )
            lines = [ln for ln in buf.getvalue().splitlines() if ln.strip()]
            self.assertEqual(len(lines), 1)
            line = lines[0]
            self.assertTrue("[AUDIOX-SPEAKERS-UI APPLY]" in line, line)
            self.assertTrue("Item=20270101-1000-SiteWalk" in line, line)
            self.assertTrue("Remaining=0" in line, line)
            self.assertTrue("transcript.md" in line, line)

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

    def test_writeChunks(self) -> None:
        """Verify writeChunks handles BrokenPipeError cleanly and closes stream."""
        closed: list[bool] = []

        def _gen():
            try:
                yield b"first"
                yield b"second"
            finally:
                closed.append(True)

        class _BrokenWriter:
            """Fake socket writer raising BrokenPipeError on write."""

            def write(self, _data: bytes) -> None:
                """Simulate an aborted browser Range stream."""
                raise BrokenPipeError(32, "Broken pipe")

        ok = corpus.SpeakerSanitizerServer.writeChunks(_BrokenWriter(), _gen())
        self.assertFalse(ok)
        self.assertEqual(closed, [True])

    def test_flow_cliUi(self) -> None:
        """Verify resolve_speakers.py --ui, --port, and --no-open offline."""
        import importlib.util
        import io

        cli_path = (
            Path(__file__).resolve().parents[5] / "bin" / "resolve_speakers.py"
        )
        spec = importlib.util.spec_from_file_location(
            "audio_resolve_speakers_ui_test", cli_path
        )
        self.assertIsNotNone(spec)
        mod = importlib.util.module_from_spec(spec)
        assert spec is not None and spec.loader is not None
        spec.loader.exec_module(mod)

        events: list[tuple[str, object]] = []

        class _FakeHttpd:
            """Offline fake HTTP server recording lifecycle calls."""

            def serve_forever(self) -> None:
                """Simulate Ctrl-C stop after startup."""
                events.append(("serve", True))
                raise KeyboardInterrupt()

            def server_close(self) -> None:
                """Record clean server socket teardown."""
                events.append(("close", True))

        class _FakeApp:
            """Offline fake SpeakerSanitizerServer recording CLI wiring."""

            def __init__(self, **kwargs) -> None:
                """Capture injected server configuration."""
                events.append(("init", kwargs))

            def createHttpServer(self, host: str, port: int) -> _FakeHttpd:
                """Record requested bind address without opening a socket."""
                events.append(("bind", (host, port)))
                return _FakeHttpd()

        with tempfile.TemporaryDirectory() as tmp:
            root, _, _ = self._buildWorkspace(tmp)
            opened: list[str] = []
            buf = io.StringIO()
            rc1 = mod.runCli(
                [
                    "--projects-root",
                    str(root),
                    "--project",
                    "hcip",
                    "--collections",
                    "meetings",
                    "--ui",
                    "--port",
                    "7799",
                    "--no-open",
                ],
                out_stream=buf,
                server_factory=_FakeApp,
                open_browser_fn=opened.append,
            )
            self.assertEqual(rc1, 0)
            self.assertEqual(opened, [])
            self.assertTrue(("bind", ("127.0.0.1", 7799)) in events)
            self.assertTrue(("close", True) in events)

            events.clear()
            rc2 = mod.runCli(
                [
                    "--projects-root",
                    str(root),
                    "--project",
                    "hcip",
                    "--ui",
                    "--port",
                    "7798",
                ],
                out_stream=buf,
                server_factory=_FakeApp,
                open_browser_fn=opened.append,
            )
            self.assertEqual(rc2, 0)
            self.assertEqual(opened, ["http://127.0.0.1:7798"])


if __name__ == "__main__":
    unittest.main()
