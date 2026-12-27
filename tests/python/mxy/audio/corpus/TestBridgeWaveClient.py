#!/usr/bin/env python3
"""Unit tests for BridgeWaveClient loopback proxy bypass and wave staging."""

import email.message
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any, Dict, List, Mapping
import unittest
from unittest import mock
import urllib.error
import urllib.request

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
AUDIOX_ROOT = Path(__file__).resolve().parents[5]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    AUDIOX_ROOT / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import corpus  # BridgeWaveClient, SpeakerPatcher  # noqa: E402


class _FakeHttpResponse:
    """In-memory context manager emulating urllib HTTPResponse objects."""

    def __init__(
        self, body_text: str, code: int = 200, msg: str = "OK"
    ) -> None:
        """Store UTF-8 body bytes and HTTP status fields for OpenerDirector."""
        self._raw = body_text.encode("utf-8")
        self.code = code
        self.status = code
        self.msg = msg
        self._headers = email.message.Message()

    def read(self) -> bytes:
        """Return encoded payload bytes."""
        return self._raw

    def info(self) -> email.message.Message:
        """Return response headers for HTTPErrorProcessor inspection."""
        return self._headers

    def getcode(self) -> int:
        """Return HTTP status code."""
        return self.code

    def __enter__(self) -> "_FakeHttpResponse":
        """Enter response context."""
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        """Exit response context cleanly."""
        return False


class TestBridgeWaveClient(unittest.TestCase):
    """Verify BridgeWaveClient headers, proxy bypass, pack names, and models."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_buildHeaders_hodoClient(self) -> None:
        """Emit X-WMC-Hodo-Client gemclaw-audiox alongside legacy headers."""
        self.assertTrue("BridgeWaveClient" in corpus.__all__)
        hdrs = corpus.BridgeWaveClient.buildHeaders()
        self.assertEqual(hdrs["X-WMC-Hodo-Client"], "gemclaw-audiox")
        self.assertEqual(hdrs["X-Hodo-Client"], "1")
        self.assertEqual(hdrs["X-GemX-Client"], "1")
        self.assertEqual(corpus.BridgeWaveClient.build_headers(), hdrs)

    def test_isLoopbackUrl_hosts(self) -> None:
        """Classify 127.0.0.1, localhost, and ::1 URLs as loopback."""
        cls = corpus.BridgeWaveClient
        self.assertTrue(cls.isLoopbackUrl("http://127.0.0.1:8766/composer"))
        self.assertTrue(cls.is_loopback_url("http://localhost:8766/status"))
        self.assertTrue(cls.isLoopbackUrl("http://[::1]:8766/composer-queue"))
        self.assertFalse(
            cls.isLoopbackUrl("https://example.com/composer-queue")
        )

    def test_buildOpener_proxyBypass(self) -> None:
        """Bypass HTTP_PROXY on 127.0.0.1 and localhost while proxying remote."""
        cls = corpus.BridgeWaveClient
        env = {
            "HTTP_PROXY": "http://10.99.0.1:3128",
            "HTTPS_PROXY": "http://10.99.0.1:3128",
            "http_proxy": "http://10.99.0.1:3128",
            "https_proxy": "http://10.99.0.1:3128",
            "NO_PROXY": "",
            "no_proxy": "",
        }
        seen_hosts: List[str] = []

        def fake_http_open(
            _handler: Any, req: urllib.request.Request
        ) -> _FakeHttpResponse:
            seen_hosts.append(str(req.host))
            return _FakeHttpResponse('{"ok": true}')

        with mock.patch.dict(os.environ, env, clear=False):
            ip_opener = cls.buildOpener("http://127.0.0.1:8766/composer-queue")
            lh_opener = cls.buildOpener("http://localhost:8766/composer-queue")
            rm_opener = cls.build_opener(
                "http://example.com:8080/composer-queue"
            )
            for loop_op in (ip_opener, lh_opener):
                proxies = [
                    h
                    for h in loop_op.handlers
                    if isinstance(h, urllib.request.ProxyHandler)
                ]
                self.assertEqual(len(proxies), 0)
            rm_proxies = [
                h
                for h in rm_opener.handlers
                if isinstance(h, urllib.request.ProxyHandler)
            ]
            self.assertEqual(len(rm_proxies), 1)
            with mock.patch.object(
                urllib.request.HTTPHandler, "http_open", fake_http_open
            ):
                ip_opener.open("http://127.0.0.1:8766/composer-queue")
                lh_opener.open("http://localhost:8766/composer-queue")
                rm_opener.open("http://example.com:8080/composer-queue")
        self.assertEqual(
            seen_hosts,
            ["127.0.0.1:8766", "localhost:8766", "10.99.0.1:3128"],
        )

    def test_resolvePackName_cleanSlug(self) -> None:
        """Replace opaque ax_po_* names with <=20-char ax_ctx_<slug8>.txt."""
        cls = corpus.BridgeWaveClient
        kept = cls.resolvePackName({"pack_name": "ax_ctx_joey01.txt"})
        self.assertEqual(kept, "ax_ctx_joey01.txt")
        replaced = cls.resolvePackName(
            {
                "pack_name": "ax_po_99f18a.txt",
                "item_names": ["20261210-1215-Joey-Lunch"],
                "wave_index": 2,
            }
        )
        self.assertEqual(replaced, "ax_ctx_joeylu02.txt")
        self.assertLessEqual(len(replaced), 20)

    def test_postJson_httpErrors(self) -> None:
        """Decode 403/500 JSON error keys and plain-text HTTPError bodies."""
        cls = corpus.BridgeWaveClient
        cases = [
            (
                403,
                "Forbidden",
                json.dumps(
                    {"ok": False, "error": "Missing X-WMC-Hodo-Client header"}
                ),
                ("HTTP 403", "Missing X-WMC-Hodo-Client header"),
            ),
            (
                502,
                "Bad Gateway",
                "Upstream proxy refused plain text",
                ("HTTP 502", "Upstream proxy refused plain text"),
            ),
        ]
        for code, reason, raw_body, needles in cases:
            http_err = urllib.error.HTTPError(
                url="http://127.0.0.1:8766/composer-queue",
                code=code,
                msg=reason,
                hdrs=email.message.Message(),
                fp=io.BytesIO(raw_body.encode("utf-8")),
            )
            fake_opener = mock.MagicMock()
            fake_opener.open.side_effect = http_err
            with mock.patch.object(cls, "buildOpener", return_value=fake_opener):
                with self.assertRaises(RuntimeError) as ctx:
                    cls.postJson(
                        "http://127.0.0.1:8766/composer-queue",
                        {"action": "enqueue"},
                    )
            err_msg = str(ctx.exception)
            for needle in needles:
                self.assertTrue(
                    needle in err_msg, self._diag(err_msg, needle)
                )

    def test_postJson_responses(self) -> None:
        """Decode JSON responses, empty bodies, and SpeakerPatcher delegate."""
        cls = corpus.BridgeWaveClient
        fake_opener = mock.MagicMock()
        fake_opener.open.side_effect = [
            _FakeHttpResponse('{"ok": true, "seq": 4}'),
            _FakeHttpResponse("   "),
            _FakeHttpResponse('{"ok": true, "via": "patcher"}'),
        ]
        with mock.patch.object(cls, "buildOpener", return_value=fake_opener):
            r1 = cls.postJson("http://localhost:8766/composer-queue", {"a": 1})
            r2 = cls.post_json("http://localhost:8766/composer-queue", {"a": 2})
            r3 = corpus.SpeakerPatcher._defaultHttpPostJson(
                "http://127.0.0.1:8766/composer-queue",
                {"a": 3},
                cls.buildHeaders(),
            )
        self.assertEqual(r1, {"ok": True, "seq": 4})
        self.assertEqual(r2, {"ok": True})
        self.assertEqual(r3, {"ok": True, "via": "patcher"})

    def test_stageWave_effortOnly(self) -> None:
        """Stamp ax_ctx_<slug8>.txt pack_name and omit model on effort-only."""
        cls = corpus.BridgeWaveClient
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            pack_rel = "hcip/data/audio/sprint_waves/pack01.txt"
            wave_rel = "hcip/data/audio/sprint_waves/wave01.txt"
            (root / pack_rel).parent.mkdir(parents=True, exist_ok=True)
            (root / pack_rel).write_text("wave-pack", encoding="utf-8")
            (root / wave_rel).write_text(
                "[SPRINT]\n{\"sprint_id\": \"ax-pre\"}\n[/SPRINT]",
                encoding="utf-8",
            )

            seen: List[Dict[str, Any]] = []

            def capture_post(
                url: str, body: Mapping[str, Any], hdrs: Mapping[str, str]
            ) -> Dict[str, Any]:
                seen.append(
                    {"url": url, "body": dict(body), "hdrs": dict(hdrs)}
                )
                return {"ok": True, "item": {"seq": len(seen)}}

            res_eff = cls.stageWave(
                root,
                {
                    "sprint_id": "ax-w01",
                    "wave_index": 1,
                    "item_names": ["20261210-1215-Joey"],
                    "model": "effort-only",
                    "gear": "MED",
                    "manifest": {
                        "sprint_id": "ax-w01",
                        "model": "4 Neon",
                        "batches": [{"id": "b1", "model": "4 Neon"}],
                    },
                    "wave_pack_rel": pack_rel,
                },
                http_post_fn=capture_post,
            )
            res_file = cls.stage_wave(
                root,
                {
                    "sprint_id": "ax-pre",
                    "pack_name": "ax_ctx_custom01.txt",
                    "model": "4 Carbon",
                    "gear": "HIGH",
                    "sprint_file_rel": wave_rel,
                },
                http_post_fn=capture_post,
            )
            self.assertTrue(res_eff["ok"])
            self.assertTrue(res_file["ok"])
            self.assertEqual(seen[0]["body"]["pack_name"], "ax_ctx_joey01.txt")
            self.assertEqual(seen[0]["body"]["gear"], "MED")
            self.assertFalse("model" in seen[0]["body"])
            self.assertTrue("4 Neon" not in seen[0]["body"]["prompt"])
            self.assertEqual(seen[1]["body"]["pack_name"], "ax_ctx_custom01.txt")
            self.assertEqual(seen[1]["body"]["model"], "4 Carbon")
            with self.assertRaises(ValueError):
                cls.stageWave(root, {"sprint_id": "broken"})


if __name__ == "__main__":
    unittest.main()
