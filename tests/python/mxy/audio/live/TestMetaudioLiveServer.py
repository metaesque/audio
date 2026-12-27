#!/usr/bin/env python3
"""Unit tests for mxy.audio.live.MetaudioLiveServer."""

import base64
import json
from pathlib import Path
import sys
import tempfile
from typing import Dict, List, Mapping, Tuple
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    Path(__file__).resolve().parents[5] / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import live  # LiveTranscriptAppender, MetaudioLiveServer  # noqa: E402


class _FakeClock:
    """Deterministic step clock for offline MetaudioLiveServer tests."""

    def __init__(self, initial: float = 1765030000.0) -> None:
        self.now = initial

    def __call__(self) -> float:
        self.now += 2.0
        return self.now


class TestMetaudioLiveServer(unittest.TestCase):
    """Verify Option 1B live Opus ingest, stream framing, ASR, and Omi hooks."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_inferChunkExtension_helpers(self) -> None:
        """Delegate extension, chunked stream, and segment normalizer calls."""
        srv = live.MetaudioLiveServer
        self.assertEqual(
            srv.inferChunkExtension("audio/ogg; codecs=opus"), ".opus"
        )
        self.assertEqual(
            srv.decodeChunkedStream(b"4\r\nOggS\r\n0\r\n\r\n"), [b"OggS"]
        )
        turns = srv.normalizeAsrSegments(
            [{"start": 0.0, "end": 2.0, "is_user": True, "text": "Nominal."}],
            speaker_hints=("Wade",),
        )
        self.assertEqual(turns[0]["speaker"], "Wade")

    def test_startSession_guard(self) -> None:
        """Require an active session before ingest and bind started ID."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "audio"
            srv = live.MetaudioLiveServer(
                root, clock_fn=_FakeClock(), default_speakers=("Wade",)
            )
            with self.assertRaises(ValueError):
                srv.ingestAudioChunk(b"OggS")

            started = srv.startSession(slug="chp-walk", title="CHP Walk")
            self.assertTrue(started["ok"])
            self.assertEqual(srv.getStatus()["active_id"], started["active_id"])

    def test_stopSession_finalize(self) -> None:
        """Finalize an active live session into target collection folder."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "audio"
            srv = live.MetaudioLiveServer(
                root, clock_fn=_FakeClock(), default_speakers=("Wade",)
            )
            started = srv.startSession(slug="chp-walk", title="CHP Walk")
            sid = started["active_id"]
            srv.ingestAudioChunk(b"MOCK_TEXT:Turbine inlet nominal.", seq=1)

            stopped = srv.stopSession(collection="meetings", finalize=True)
            self.assertTrue(stopped["finalized"])
            self.assertIsNone(srv.getStatus()["active_id"])
            self.assertTrue(
                (root / "meetings" / sid / "transcript.md").is_file()
            )

    def test_ingestAudioChunk_dedup(self) -> None:
        """Persist raw Opus chunks, deduplicate seq retries, and shift offsets."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "audio"
            srv = live.MetaudioLiveServer(
                root, clock_fn=_FakeClock(), default_speakers=("Wade", "Todd")
            )
            sid = srv.startSession(slug="field-sync")["active_id"]

            r1 = srv.ingestAudioChunk(
                b"MOCK_JSON:"
                + json.dumps(
                    [
                        {
                            "start": 1.0,
                            "end": 6.0,
                            "speaker_id": 0,
                            "text": "First packet.",
                        }
                    ]
                ).encode("utf-8"),
                content_type="audio/ogg; codecs=opus",
                seq=1,
            )
            self.assertEqual(r1["turns_added"], 1)
            self.assertEqual(r1["chunk_file"], "chunk_0001.opus")
            self.assertTrue(
                (root / "live" / sid / "chunks" / "chunk_0001.opus").is_file()
            )

            dup = srv.ingestAudioChunk(b"MOCK_TEXT:Duplicate retry", seq=1)
            self.assertTrue(dup["deduplicated"])
            self.assertEqual(dup["turns_added"], 0)

            r2 = srv.ingestAudioChunk(
                b"MOCK_JSON:"
                + json.dumps(
                    [
                        {
                            "start": 0.4,
                            "end": 4.0,
                            "speaker_id": 1,
                            "text": "Second packet.",
                        }
                    ]
                ).encode("utf-8"),
                seq=2,
            )
            self.assertEqual(r2["state"]["turns"], 2)
            tx = (root / "live" / sid / "transcript.md").read_text(
                encoding="utf-8"
            )
            ts2 = live.LiveTranscriptAppender.formatTimestamp(6)
            needle = f"{ts2} Todd: Second packet."
            self.assertTrue(needle in tx, self._diag(tx, needle))

    def test_ingestAudioChunk_openaiHttp(self) -> None:
        """Post multipart audio to an OpenAI-compatible farm ASR endpoint."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "audio"
            calls: List[Tuple[str, Dict[str, str], int]] = []

            def fake_post(
                url: str,
                body: bytes,
                headers: Mapping[str, str],
                _timeout: float,
            ) -> Tuple[int, bytes]:
                calls.append((url, dict(headers), len(body)))
                payload = {
                    "segments": [
                        {
                            "start": 2.0,
                            "end": 5.5,
                            "speaker": "SPEAKER_00",
                            "text": "Parakeet local farm decoded.",
                        }
                    ]
                }
                return 200, json.dumps(payload).encode("utf-8")

            srv = live.MetaudioLiveServer(
                root,
                asr_endpoint="http://100.64.0.10:8000/v1/audio/transcriptions",
                asr_model="parakeet-tdt-0.6b-v2",
                asr_api_key="local-key",
                http_post_fn=fake_post,
                clock_fn=_FakeClock(),
                default_speakers=("Wade",),
            )
            sid = srv.startSession(slug="farm-asr")["active_id"]
            res = srv.ingestAudioChunk(
                b"OggS-opus-frame", content_type="audio/opus"
            )
            self.assertEqual(res["turns_added"], 1)
            self.assertEqual(len(calls), 1)
            ctype = calls[0][1]["Content-Type"]
            self.assertTrue(
                "multipart/form-data" in ctype,
                self._diag(ctype, "multipart/form-data"),
            )
            self.assertEqual(calls[0][1]["Authorization"], "Bearer local-key")
            tx = (root / "live" / sid / "transcript.md").read_text(
                encoding="utf-8"
            )
            needle = "Wade: Parakeet local farm decoded."
            self.assertTrue(needle in tx, self._diag(tx, needle))

    def test_ingestChunkedStream_frames(self) -> None:
        """Decode HTTP chunked-transfer stream and persist each frame."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "audio"
            srv = live.MetaudioLiveServer(
                root, clock_fn=_FakeClock(), default_speakers=("Wade", "Paul")
            )
            srv.startSession(slug="stream-test")

            f1 = b"MOCK_TEXT:Frame alpha."
            f2 = b"MOCK_TEXT:Frame beta."
            raw = (
                f"{len(f1):x}\r\n".encode("ascii")
                + f1
                + b"\r\n"
                + f"{len(f2):x}\r\n".encode("ascii")
                + f2
                + b"\r\n0\r\n\r\n"
            )
            out = srv.ingestChunkedStream(
                raw, content_type="audio/webm", start_seq=1
            )
            self.assertEqual(out["frames_ingested"], 2)
            self.assertEqual(
                out["chunk_files"], ["chunk_0001.webm", "chunk_0002.webm"]
            )

    def test_ingestOmiWebhook_packets(self) -> None:
        """Ingest Omi JSON segments, base64 Opus, and direct binary BLE frames."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "audio"
            srv = live.MetaudioLiveServer(
                root, clock_fn=_FakeClock(), default_speakers=("Wade", "Paul")
            )
            j_res = srv.ingestOmiWebhook(
                {
                    "session_id": "20261206-0900-omi-ble",
                    "seq": 1,
                    "segments": [
                        {
                            "start": 0.0,
                            "end": 4.0,
                            "is_user": True,
                            "text": "Omi BLE connected.",
                        },
                        {
                            "start": 4.5,
                            "end": 8.0,
                            "speaker_id": 1,
                            "text": "Clear audio.",
                        },
                    ],
                }
            )
            self.assertEqual(j_res["turns_added"], 2)

            b64_pkt = base64.b64encode(b"MOCK_TEXT:Base64 Opus packet.").decode(
                "ascii"
            )
            b_res = srv.ingestOmiWebhook(
                {
                    "session_id": "20261206-0900-omi-ble",
                    "seq": 2,
                    "opus_base64": b64_pkt,
                }
            )
            self.assertEqual(b_res["turns_added"], 1)

            raw_res = srv.ingestOmiWebhook(
                b"MOCK_TEXT:Direct binary BLE frame.",
                session_id="20261206-0900-omi-ble",
                content_type="audio/opus",
            )
            self.assertEqual(raw_res["state"]["turns"], 4)

    def test_addBookmark_marks(self) -> None:
        """Append wrist bookmark metadata to active session state."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "audio"
            srv = live.MetaudioLiveServer(root, clock_fn=_FakeClock())
            srv.startSession(slug="wrist-mark")
            srv.ingestAudioChunk(b"MOCK_TEXT:Checking switchgear quote.")
            bm = srv.addBookmark(
                label="Verify breaker lead time", offset_sec=15.0
            )
            self.assertEqual(len(bm["marks"]), 1)

    def test_getStatus_tail(self) -> None:
        """Report active session ID, mock ASR mode, and bookmarked tail."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "audio"
            srv = live.MetaudioLiveServer(root, clock_fn=_FakeClock())
            sid = srv.startSession(slug="wrist-mark")["active_id"]
            srv.ingestAudioChunk(b"MOCK_TEXT:Checking switchgear quote.")
            srv.addBookmark(label="Verify breaker lead time", offset_sec=15.0)

            status = srv.getStatus()
            self.assertEqual(status["active_id"], sid)
            self.assertEqual(status["asr_mode"], "mock")
            tail_txt = status["session"]["tail"]
            self.assertTrue(
                "Verify breaker lead time" in tail_txt,
                self._diag(tail_txt, "Verify breaker lead time"),
            )


if __name__ == "__main__":
    unittest.main()
