#!/usr/bin/env python3
"""Unit tests for mxy.audio.live.LiveAsrNormalizer."""

from pathlib import Path
import sys
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    Path(__file__).resolve().parents[5] / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import live  # LiveAsrNormalizer  # noqa: E402


class TestLiveAsrNormalizer(unittest.TestCase):
    """Verify MIME inference, chunked decoding, multipart forms, and ASR."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_inferChunkExtension(self) -> None:
        """Resolve audio extensions across MIME headers and file suffixes."""
        norm = live.LiveAsrNormalizer
        self.assertEqual(
            norm.inferChunkExtension("audio/ogg; codecs=opus"), ".opus"
        )
        self.assertEqual(
            norm.inferChunkExtension("audio/webm;codecs=opus"), ".webm"
        )
        self.assertEqual(
            norm.inferChunkExtension("application/octet-stream", "clip.wav"),
            ".wav",
        )
        self.assertEqual(
            norm.infer_chunk_extension("unknown/type", "clip.bin"), ".opus"
        )

    def test_decodeChunkedStream(self) -> None:
        """Decode RFC 7230 frames and reject malformed or truncated streams."""
        norm = live.LiveAsrNormalizer
        body = b"4\r\nOggS\r\n6;ext=1\r\nOpusPK\r\n0\r\n\r\n"
        self.assertEqual(
            norm.decodeChunkedStream(body), [b"OggS", b"OpusPK"]
        )
        for bad in (
            b"4\r\nOggS",
            b"zz\r\nOggS\r\n0\r\n\r\n",
            b"4\r\nOg\r\n0\r\n\r\n",
        ):
            with self.assertRaises(ValueError):
                norm.decode_chunked_stream(bad)

    def test_normalizeAsrSegments_mock(self) -> None:
        """Map speaker indices, is_user flags, and mock payloads cleanly."""
        norm = live.LiveAsrNormalizer
        raw = {
            "segments": [
                {
                    "start": 0.0,
                    "end": 3.5,
                    "is_user": True,
                    "text": "Testing `busbar`.",
                },
                {
                    "start": 3.8,
                    "end": 7.0,
                    "speaker": "SPEAKER_01",
                    "text": "Voltage steady.",
                },
            ]
        }
        turns = norm.normalizeAsrSegments(raw, speaker_hints=("Wade", "Todd"))
        self.assertEqual(len(turns), 2)
        self.assertEqual(turns[0]["speaker"], "Wade")
        self.assertEqual(turns[1]["speaker"], "Todd")
        self.assertTrue(
            "\x60" not in turns[0]["text"],
            self._diag(turns[0]["text"], "\x60", False),
        )

        mock_turns = norm.mockAsrAdapter(
            b"MOCK_TEXT:Inlet nominal.", "chunk.opus", "audio/opus", ("Wade",)
        )
        self.assertEqual(len(mock_turns), 1)
        self.assertEqual(mock_turns[0]["speaker"], "Wade")
        self.assertEqual(
            norm.mock_asr_adapter(b"", "c.opus", "audio/opus"), []
        )

    def test_buildMultipartRequest(self) -> None:
        """Build valid multipart/form-data body with fields and binary part."""
        norm = live.LiveAsrNormalizer
        body, ctype = norm.buildMultipartRequest(
            fields={"model": "whisper-large-v3-turbo"},
            file_field="file",
            filename="chunk_0001.opus",
            content_type="audio/opus",
            file_bytes=b"OggS-frame",
        )
        self.assertTrue(
            ctype.startswith("multipart/form-data; boundary=wmcmetaudio"),
            self._diag(ctype, "multipart/form-data"),
        )
        decoded = body.decode("utf-8", errors="replace")
        self.assertTrue(
            'filename="chunk_0001.opus"' in decoded,
            self._diag(decoded, 'filename="chunk_0001.opus"'),
        )
        self.assertTrue(
            "OggS-frame" in decoded, self._diag(decoded, "OggS-frame")
        )


if __name__ == "__main__":
    unittest.main()
