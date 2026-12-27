#!/usr/bin/env python3
"""Unit tests for mxy.audio.live.MetaudioWebPortal."""

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
from typing import Any, Dict, List, Tuple
import unittest
import urllib.request

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    Path(__file__).resolve().parents[5] / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import live  # MetaudioWebPortal  # noqa: E402


class _StepClock:
    """Deterministic monotonic clock for offline portal and JWT tests."""

    def __init__(self, start: float = 1765050000.0, step: float = 1.0) -> None:
        self.now = start
        self.step = step

    def __call__(self) -> float:
        val = self.now
        self.now += self.step
        return val


def _decodeJson(
    resp_tuple: Tuple[int, Dict[str, str], Any]
) -> Tuple[int, Dict[str, Any]]:
    status, _hdrs, stream = resp_tuple
    raw = b"".join(stream)
    return status, (json.loads(raw.decode("utf-8")) if raw.strip() else {})


class TestMetaudioWebPortal(unittest.TestCase):
    """Verify Option 1B BorgWebServer mount, PWA serving, RBAC, and live API."""

    @classmethod
    def setUpClass(cls) -> None:
        """Cache metaudio_live CLI module and PWA asset bytes once."""
        cli_path = PROJECTS_ROOT / "audio" / "bin" / "audio_live.py"
        spec = importlib.util.spec_from_file_location(
            "metaudio_live_cli", cli_path
        )
        assert spec is not None and spec.loader is not None
        cli_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli_mod)
        cls._live_cli = cli_mod

        cls._tmp = tempfile.TemporaryDirectory()
        cls._cls_root = Path(cls._tmp.name).resolve()
        real_web = PROJECTS_ROOT / "audio" / "web"
        cls._web_assets: Dict[str, bytes] = {
            asset: (real_web / asset).read_bytes()
            for asset in ("index.html", "styles.css", "app.js", "manifest.json")
        }

    @classmethod
    def tearDownClass(cls) -> None:
        """Clean up shared temporary directory after all tests."""
        cls._tmp.cleanup()

    @staticmethod
    def _diag(buf: str | bytes, needle: str | bytes, want: bool = True) -> str:
        verb = "Missing" if want else "Unexpected"
        head = buf[:120]
        return f"{verb} {needle!r} in {len(buf)}B (head={head!r})"

    @classmethod
    def _stageTempWorkspace(cls, root: Path) -> Path:
        """Stage lightweight synthetic audiox PWA and bin stubs under root."""
        dest_web = root / "audio" / "web"
        dest_bin = root / "audio" / "bin"
        audiox_root = root / "hcip" / "data" / "audio"
        for d in (dest_web, dest_bin, audiox_root):
            d.mkdir(parents=True, exist_ok=True)
        for asset, raw_bytes in cls._web_assets.items():
            (dest_web / asset).write_bytes(raw_bytes)
        (dest_bin / "bundle_meeting_metas.py").write_text(
            "#!/usr/bin/env python3\n", encoding="utf-8"
        )
        (dest_bin / "clean_interview_audio.py").write_text(
            "#!/usr/bin/env python3\n", encoding="utf-8"
        )
        return audiox_root

    def test_buildDefaultPolicy_roles(self) -> None:
        """Define advisor/recorder scopes and issue valid Bearer tokens."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self._stageTempWorkspace(root)
            with self.assertRaises(ValueError):
                live.MetaudioWebPortal(projects_root=root, secret_key="short")

            portal = live.MetaudioWebPortal(
                projects_root=root,
                secret_key="unit-test-portal-secret-key-01",
                clock_fn=_StepClock(),
            )
            self.assertTrue(portal.policy.can_read(("recorder",), "live:read"))
            self.assertTrue(
                portal.policy.can_write(("recorder",), "live:write")
            )
            self.assertFalse(
                portal.policy.can_write(("advisor",), "live:write")
            )

            tok = portal.issueTriggerToken(
                email="recorder@example.com", roles=("recorder",)
            )
            principal = portal.authenticateLiveRequest(
                {"authorization": f"Bearer {tok}"}, {}
            )
            self.assertTrue(principal["authenticated"])
            self.assertEqual(principal["sub"], "recorder@example.com")

    def test_rewriteBorgAlias_routes(self) -> None:
        """Rewrite GFE-safe /api/* endpoints while skipping /api/live/*."""
        portal_cls = live.MetaudioWebPortal
        self.assertEqual(
            portal_cls.rewriteBorgAlias("/api/healthz"), "/healthz"
        )
        self.assertEqual(
            portal_cls.rewriteBorgAlias("/api/statusz?verbose=1"),
            "/statusz?verbose=1",
        )
        self.assertEqual(
            portal_cls.rewriteBorgAlias("/api/artifactz/meetings/a.md"),
            "/artifactz/meetings/a.md",
        )
        self.assertEqual(
            portal_cls.rewrite_borg_alias("/api/actionz/meetings-bundle"),
            "/actionz/meetings-bundle",
        )
        self.assertIsNone(portal_cls.rewriteBorgAlias("/api/live/status"))

    def test_dispatchRequest_borg(self) -> None:
        """Serve static PWA assets, Borg health/artifacts, and root actions."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            audiox_root = self._stageTempWorkspace(root)
            (audiox_root / "public_note.md").write_text(
                "# Public\n", encoding="utf-8"
            )
            cli_calls: List[List[str]] = []

            def fake_cli(
                argv: List[str], _timeout: float
            ) -> Tuple[int, str, str]:
                cli_calls.append(argv)
                return 0, "bundled ok\n", ""

            portal = live.MetaudioWebPortal(
                projects_root=root,
                secret_key="borg-test-portal-secret-key-02",
                catalog_items=[
                    {
                        "id": "public_note.md",
                        "path": "public_note.md",
                        "roles": ["public"],
                    }
                ],
                cli_runner=fake_cli,
                clock_fn=_StepClock(),
            )

            st_idx, hdr_idx, stream_idx = portal.dispatchRequest("GET", "/")
            html_bytes = b"".join(stream_idx)
            self.assertEqual(st_idx, 200)
            ctype = hdr_idx["Content-Type"]
            self.assertTrue(
                "text/html" in ctype, self._diag(ctype, "text/html")
            )
            self.assertTrue(
                b"Metaudio Live" in html_bytes,
                self._diag(html_bytes, b"Metaudio Live"),
            )

            st_js, _hdr_js, stream_js = portal.dispatchRequest("GET", "/app.js")
            js_bytes = b"".join(stream_js)
            self.assertEqual(st_js, 200)
            self.assertTrue(
                b"initMetaudioApp" in js_bytes,
                self._diag(js_bytes, b"initMetaudioApp"),
            )

            st_h, h_json = _decodeJson(
                portal.dispatchRequest("GET", "/api/healthz")
            )
            self.assertEqual(st_h, 200)
            self.assertEqual(h_json["project"], "audio")

            st_cat, cat_json = _decodeJson(
                portal.dispatchRequest("GET", "/api/artifactz")
            )
            self.assertEqual(st_cat, 200)
            self.assertEqual(cat_json["count"], 1)

            root_tok = portal.issueTriggerToken(
                email="recorder@example.com", roles=("root",)
            )
            st_act, act_json = _decodeJson(
                portal.dispatchRequest(
                    "POST",
                    "/api/actionz/meetings-bundle",
                    headers={"Authorization": f"Bearer {root_tok}"},
                    body=b'{"params": {"project": "hcip"}}',
                )
            )
            self.assertEqual(st_act, 200)
            self.assertTrue(act_json["ok"])
            self.assertEqual(len(cli_calls), 1)

    def test_dispatchLiveApi_guards(self) -> None:
        """Enforce 401 anonymous and 403 preview/advisor write restrictions."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self._stageTempWorkspace(root)
            portal = live.MetaudioWebPortal(
                projects_root=root,
                secret_key="guard-test-portal-secret-key-03",
                clock_fn=_StepClock(),
            )

            st_anon, _ = _decodeJson(
                portal.dispatchRequest("GET", "/api/live/status")
            )
            self.assertEqual(st_anon, 401)

            st_post_anon, _ = _decodeJson(
                portal.dispatchRequest("POST", "/api/live/start", body=b"{}")
            )
            self.assertEqual(st_post_anon, 401)

            prev_tok = portal.auth.issue_preview_token(
                roles=("recorder",), scopes=("live:read",)
            )
            st_prev_get, _ = _decodeJson(
                portal.dispatchRequest(
                    "GET",
                    "/api/live/status",
                    headers={"Authorization": f"Bearer {prev_tok}"},
                )
            )
            self.assertEqual(st_prev_get, 200)

            st_prev_post, _ = _decodeJson(
                portal.dispatchRequest(
                    "POST",
                    "/api/live/start",
                    headers={"Authorization": f"Bearer {prev_tok}"},
                    body=b"{}",
                )
            )
            self.assertEqual(st_prev_post, 403)

            adv_tok = portal.issueTriggerToken(
                email="advisor@example.com", roles=("advisor",)
            )
            st_adv_post, _ = _decodeJson(
                portal.dispatchRequest(
                    "POST",
                    "/api/live/bookmark",
                    headers={"Authorization": f"Bearer {adv_tok}"},
                    body=b"{}",
                )
            )
            self.assertEqual(st_adv_post, 403)

    def test_dispatchLiveApi_triggers(self) -> None:
        """Execute start, bookmark, magic-link ask, and stop endpoints."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            audiox_root = self._stageTempWorkspace(root)
            portal = live.MetaudioWebPortal(
                projects_root=root,
                secret_key="watch-test-portal-secret-key-04",
                trigger_token="wrist-1tap-secret",
                clock_fn=_StepClock(),
            )
            hdrs = {"X-Metaudio-Token": "wrist-1tap-secret"}

            st_start, start_res = _decodeJson(
                portal.dispatchRequest(
                    "POST", "/api/live/start?slug=watch-walk", headers=hdrs
                )
            )
            self.assertEqual(st_start, 200)
            sid = start_res["active_id"]

            st_mark, mark_res = _decodeJson(
                portal.dispatchRequest(
                    "POST",
                    "/api/live/bookmark?label=Check+busbar",
                    headers=hdrs,
                )
            )
            self.assertEqual(st_mark, 200)
            self.assertEqual(len(mark_res["marks"]), 1)

            magic = portal.auth.issue_magic_link_token(
                "recorder@example.com", roles=("recorder",)
            )
            st_ask, ask_res = _decodeJson(
                portal.dispatchRequest(
                    "POST",
                    f"/api/live/ask?magic_token={magic}",
                    body=json.dumps({"question": "Status of busbar?"}).encode(
                        "utf-8"
                    ),
                )
            )
            self.assertEqual(st_ask, 200)
            self.assertTrue(ask_res["ok"])
            self.assertTrue(bool(ask_res["tts_audio_base64"]))

            st_stop, stop_res = _decodeJson(
                portal.dispatchRequest("POST", "/api/live/stop", headers=hdrs)
            )
            self.assertEqual(st_stop, 200)
            self.assertTrue(stop_res["finalized"])
            self.assertTrue(
                (audiox_root / "meetings" / sid / "transcript.md").is_file()
            )

    def test_dispatchLiveApi_chunks(self) -> None:
        """Ingest single chunks, RFC 7230 chunked streams, and Omi webhooks."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self._stageTempWorkspace(root)
            portal = live.MetaudioWebPortal(
                projects_root=root,
                secret_key="chunk-test-portal-secret-key-05",
                clock_fn=_StepClock(),
            )
            tok = portal.issueTriggerToken(roles=("recorder",))
            auth_hdr = {"Authorization": f"Bearer {tok}"}

            _decodeJson(
                portal.dispatchRequest(
                    "POST",
                    "/api/live/start",
                    headers=auth_hdr,
                    body=b'{"slug": "opus-ingest", "speakers": ["Wade", "Todd"]}',
                )
            )

            st_c1, c1 = _decodeJson(
                portal.dispatchRequest(
                    "POST",
                    "/api/live/chunk?seq=1",
                    headers={
                        **auth_hdr,
                        "Content-Type": "audio/webm;codecs=opus",
                    },
                    body=b"MOCK_TEXT:Pixel 10 slice one.",
                )
            )
            self.assertEqual(st_c1, 200)
            self.assertEqual(c1["turns_added"], 1)

            f_payload = b"MOCK_TEXT:Streamed frame two."
            framed = (
                f"{len(f_payload):x}\r\n".encode("ascii")
                + f_payload
                + b"\r\n0\r\n\r\n"
            )
            st_cs, cs = _decodeJson(
                portal.dispatchRequest(
                    "POST",
                    "/api/live/chunk",
                    headers={
                        **auth_hdr,
                        "Content-Type": "audio/opus",
                        "Transfer-Encoding": "chunked",
                    },
                    body=framed,
                )
            )
            self.assertEqual(st_cs, 200)
            self.assertEqual(cs["frames_ingested"], 1)

            st_omi, omi = _decodeJson(
                portal.dispatchRequest(
                    "POST",
                    "/api/live/omi-webhook",
                    headers={**auth_hdr, "Content-Type": "application/json"},
                    body=json.dumps(
                        {
                            "segments": [
                                {
                                    "start": 0.0,
                                    "end": 2.0,
                                    "speaker_id": 1,
                                    "text": "Omi ok.",
                                }
                            ]
                        }
                    ).encode("utf-8"),
                )
            )
            self.assertEqual(st_omi, 200)
            self.assertEqual(omi["state"]["turns"], 3)

    def test_createHttpServer_loopback(self) -> None:
        """Serve /healthz and /api/live/start over a live loopback socket."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self._stageTempWorkspace(root)
            portal = live.MetaudioWebPortal(
                projects_root=root,
                secret_key="loopback-test-portal-secret-06",
                trigger_token="loop-tok",
                clock_fn=_StepClock(),
            )
            server = portal.createHttpServer(host="127.0.0.1", port=0)
            port = server.server_address[1]
            thread = threading.Thread(
                target=server.serve_forever,
                kwargs={"poll_interval": 0.005},
                daemon=True,
            )
            thread.start()
            opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({})
            )
            base_url = f"http://127.0.0.1:{port}"

            try:
                with opener.open(f"{base_url}/healthz", timeout=3) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertTrue(
                        json.loads(resp.read().decode("utf-8"))["ok"]
                    )

                start_req = urllib.request.Request(
                    f"{base_url}/api/live/start?slug=socket-run",
                    data=b"{}",
                    headers={
                        "Content-Type": "application/json",
                        "X-Metaudio-Token": "loop-tok",
                    },
                    method="POST",
                )
                with opener.open(start_req, timeout=3) as s_resp:
                    self.assertEqual(s_resp.status, 200)
                    act_id = json.loads(s_resp.read().decode("utf-8"))[
                        "active_id"
                    ]
                    self.assertTrue(
                        "socket-run" in act_id,
                        self._diag(act_id, "socket-run"),
                    )
            finally:
                server.shutdown()
                server.server_close()

    def test_flow_liveCli(self) -> None:
        """Verify metaudio_live CLI subcommands and output receipts."""
        cli_mod = self._live_cli
        root = self._cls_root / "live_cli"
        self._stageTempWorkspace(root)
        sample_opus = root / "sample.opus"
        sample_opus.write_bytes(b"MOCK_TEXT:CLI ingested Opus packet.")
        tts_wav = root / "hcip" / "data" / "audio" / "reply.wav"
        base_flags = ["--projects-root", str(root), "--project", "hcip"]

        def run_capture(extra: List[str]) -> str:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cli_mod.run_cli([*base_flags, *extra])
            self.assertEqual(rc, 0)
            return buf.getvalue()

        tok_out = run_capture(["--issue-token", "--email", "recorder@example.com"])
        self.assertTrue(
            "token_principal=recorder@example.com" in tok_out,
            self._diag(tok_out, "token_principal=recorder@example.com"),
        )

        start_out = run_capture(
            ["--start", "cli-walk", "--speakers", "Wade,Todd"]
        )
        self.assertTrue(
            "hcip/data/audio/live/" in start_out,
            self._diag(start_out, "hcip/data/audio/live/"),
        )

        ing_out = run_capture(["--ingest-file", str(sample_opus)])
        self.assertTrue(
            "turns_added=1" in ing_out, self._diag(ing_out, "turns_added=1")
        )
        self.assertTrue(
            "chunks/chunk_0001.opus" in ing_out,
            self._diag(ing_out, "chunks/chunk_0001.opus"),
        )

        bm_out = run_capture(["--bookmark", "Check inverter"])
        self.assertTrue("marks=1" in bm_out, self._diag(bm_out, "marks=1"))

        ask_out = run_capture(
            ["--ask", "Summarize packet", "--tts-out", str(tts_wav)]
        )
        self.assertTrue(
            "tts_out=hcip/data/audio/reply.wav" in ask_out,
            self._diag(ask_out, "tts_out=hcip/data/audio/reply.wav"),
        )
        self.assertTrue(tts_wav.is_file())

        st_out = run_capture(["--status"])
        self.assertTrue(
            "live_dir=hcip/data/audio/live" in st_out,
            self._diag(st_out, "live_dir=hcip/data/audio/live"),
        )

        stop_out = run_capture(["--stop", "--collection", "meetings"])
        self.assertTrue(
            "item_dir=hcip/data/audio/meetings/" in stop_out,
            self._diag(stop_out, "item_dir=hcip/data/audio/meetings/"),
        )


if __name__ == "__main__":
    unittest.main()
