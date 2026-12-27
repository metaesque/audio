"""Unit tests for mxy.audio.chunk.AudioxBridgeHandler."""

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, List, Optional
import unittest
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

from mxy.audio import chunk  # AudioxBridgeHandler, FfmpegChunkEngine  # noqa: E402


class _SingleChunkPopen:
    """Minimal Popen stub producing a single 60-second raw segment."""

    def __init__(
        self,
        out_dir: Path,
        cmd: Optional[List[str]] = None,
        seg_rows: str = "_raw_seg_000.m4a,0.0,60.0\n",
    ) -> None:
        """Stage synthetic ffmpeg stdout progress and segment or direct output."""
        self.stdout = io.StringIO("out_time_us=60000000\n")
        self.stderr = io.StringIO("")
        self.returncode = 0
        if cmd is None or "-segment_list" in cmd:
            for idx, _ in enumerate(seg_rows.strip().splitlines()):
                (out_dir / f"_raw_seg_{idx:03d}.m4a").write_bytes(b"chunk0")
            (out_dir / "segments.csv").write_text(seg_rows, encoding="utf-8")
        else:
            Path(cmd[-1]).write_bytes(b"directchunk")

    def poll(self) -> int:
        """Return simulated zero exit status."""
        return 0

    def communicate(self) -> tuple[str, str]:
        """Return empty stdout and stderr pipe buffers."""
        return ("", "")


class TestAudioxBridgeHandler(unittest.TestCase):
    """Verify /ping, /project-context, /list-rollups, /prepare, and CORS."""

    @classmethod
    def setUpClass(cls) -> None:
        """Cache prep_interview_audio CLI module once across test methods."""
        cli_path = AUDIOX_ROOT / "bin" / "prep_interview_audio.py"
        spec = importlib.util.spec_from_file_location("prep_cli_mod", cli_path)
        assert spec is not None and spec.loader is not None
        cli_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli_mod)
        cls._prep_cli = cli_mod

    def test_createServer_cors(self) -> None:
        """Verify trusted CORS echo, 403 untrusted Origin, and /list-rollups."""
        with tempfile.TemporaryDirectory() as tmp:
            projects_root = Path(tmp).resolve()
            hcip_data = projects_root / "hcip" / "data"
            audiox_root = hcip_data / "audio"
            audiox_root.mkdir(parents=True)

            (hcip_data / "hcip_llm_v11.md").write_text("# v11\n", encoding="utf-8")
            (hcip_data / "hcip_master_v10_addendum.md").write_text(
                "# Stale v10 Addendum\n", encoding="utf-8"
            )
            (audiox_root / "audiox_project.json").write_text(
                json.dumps(
                    {
                        "projectId": "hcip",
                        "contextAttachments": [
                            {"pattern": "hcip_llm_v{VER}.md", "required": True},
                            {
                                "pattern": "hcip_master_v{VER}_addendum.md",
                                "required": False,
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (
                audiox_root / "rollup_summaries_moonshots_20261001_to_20261115.md"
            ).write_text("# Summary Rollup\n", encoding="utf-8")
            (
                audiox_root / "rollup_context_meetings_20261101_to_20261115.md"
            ).write_text("# Context Rollup\n", encoding="utf-8")

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                return subprocess.CompletedProcess(
                    cmd, 0, stdout='{"format":{"duration":"60.0"}}', stderr=""
                )

            engine = chunk.FfmpegChunkEngine(run_cmd=fake_run, emit_stdout=False)
            server = chunk.AudioxBridgeHandler.createServer(
                audio_root=audiox_root,
                engine=engine,
                port=0,
                projects_root=projects_root,
            )
            port = server.server_address[1]
            threading.Thread(
                target=server.serve_forever,
                kwargs={"poll_interval": 0.005},
                daemon=True,
            ).start()
            base_url = f"http://{chunk.AudioxBridgeHandler.DEFAULT_HOST}:{port}"

            try:
                ext_origin = "chrome-extension://abcdefghijklmnop"
                ext_req = urllib.request.Request(
                    f"{base_url}/ping", headers={"Origin": ext_origin}
                )
                with urllib.request.urlopen(ext_req, timeout=3) as ping_resp:
                    self.assertEqual(
                        ping_resp.headers.get("Access-Control-Allow-Origin"),
                        ext_origin,
                    )

                evil_req = urllib.request.Request(
                    f"{base_url}/project-context?project=hcip&version=11",
                    headers={"Origin": "https://evil.example"},
                )
                with self.assertRaises(urllib.error.HTTPError) as cm:
                    urllib.request.urlopen(evil_req, timeout=3)
                self.assertEqual(cm.exception.code, 403)
                cm.exception.close()

                with urllib.request.urlopen(
                    f"{base_url}/project-context?project=hcip&version=11",
                    timeout=3,
                ) as ctx_resp:
                    ctx_data = json.loads(ctx_resp.read().decode("utf-8"))
                self.assertEqual(ctx_data["resolvedPaths"], ["hcip_llm_v11.md"])

                (hcip_data / "hcip_master_v11_addendum.md").write_text(
                    "# Active v11 Addendum\n", encoding="utf-8"
                )
                with urllib.request.urlopen(
                    f"{base_url}/project-context?project=hcip&version=11",
                    timeout=3,
                ) as ctx_resp2:
                    ctx_data2 = json.loads(ctx_resp2.read().decode("utf-8"))
                self.assertEqual(
                    ctx_data2["resolvedPaths"],
                    ["hcip_llm_v11.md", "hcip_master_v11_addendum.md"],
                )

                with urllib.request.urlopen(
                    f"{base_url}/list-rollups?project=hcip", timeout=3
                ) as resp:
                    r_data = json.loads(resp.read().decode("utf-8"))
                names = [r["filename"] for r in r_data["rollups"]]
                self.assertEqual(
                    names,
                    [
                        "rollup_context_meetings_20261101_to_20261115.md",
                        "rollup_summaries_moonshots_20261001_to_20261115.md",
                    ],
                )
            finally:
                server.shutdown()
                server.server_close()

    def test_flow_prepareSymlinkedOriginal(self) -> None:
        """Accept external and internal symlinked original.m4a cleanly."""
        with tempfile.TemporaryDirectory() as tmp:
            outer = Path(tmp).resolve()
            ext_memos = outer / "ExternalVoiceMemos"
            ext_memos.mkdir()
            ext_file = ext_memos / "voice_outside.m4a"
            ext_file.write_bytes(b"external-audio")

            projects_root = outer / "workspace" / "projects"
            int_raw_dir = projects_root / "hcip" / "data" / "raw_vault"
            int_raw_dir.mkdir(parents=True)
            int_file = int_raw_dir / "voice_inside.m4a"
            int_file.write_bytes(b"internal-audio")

            audiox_root = projects_root / "hcip" / "data" / "audio"
            ext_item = audiox_root / "meetings" / "20261115-1000-ExtMemo"
            int_item = audiox_root / "meetings" / "20261116-1000-IntMemo"
            ext_item.mkdir(parents=True)
            int_item.mkdir(parents=True)

            os.symlink(ext_file, ext_item / "original.m4a")
            os.symlink(int_file, int_item / "original.m4a")

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                return subprocess.CompletedProcess(
                    cmd, 0, stdout='{"format":{"duration":"60.0"}}', stderr=""
                )

            def fake_popen(cmd: List[str], **kw: Any) -> _SingleChunkPopen:
                return _SingleChunkPopen(Path(cmd[-1]).parent)

            engine = chunk.FfmpegChunkEngine(
                run_cmd=fake_run, popen_cmd=fake_popen, emit_stdout=False
            )
            server = chunk.AudioxBridgeHandler.createServer(
                audio_root=audiox_root,
                engine=engine,
                port=0,
                projects_root=projects_root,
            )
            port = server.server_address[1]
            threading.Thread(
                target=server.serve_forever,
                kwargs={"poll_interval": 0.005},
                daemon=True,
            ).start()
            base_url = f"http://{chunk.AudioxBridgeHandler.DEFAULT_HOST}:{port}"

            try:
                for rel_dir, item_dir in (
                    ("meetings/20261115-1000-ExtMemo", ext_item),
                    ("meetings/20261116-1000-IntMemo", int_item),
                ):
                    body = json.dumps(
                        {
                            "project": "hcip",
                            "filepath": f"{rel_dir}/original.m4a",
                            "chunk_mins": 30,
                        }
                    ).encode("utf-8")
                    req = urllib.request.Request(
                        f"{base_url}/prepare?ts=1",
                        data=body,
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=3) as prep_resp:
                        prep_json = json.loads(prep_resp.read().decode("utf-8"))
                    self.assertTrue(prep_json["ok"])

                    engine.waitForJob(
                        item_dir.name, timeout=2.0, resolved_dir=item_dir
                    )
                    with urllib.request.urlopen(
                        f"{base_url}/status?project=hcip&dir={rel_dir}",
                        timeout=3,
                    ) as st_resp:
                        st_json = json.loads(st_resp.read().decode("utf-8"))
                    self.assertTrue(st_json.get("ok"))
                    self.assertEqual(st_json["progress"].get("phase"), "completed")
                    self.assertTrue(
                        (
                            item_dir / "part01_of_01_00h00m00s_to_00h01m00s.m4a"
                        ).is_file()
                    )
                self.assertEqual(list(ext_memos.iterdir()), [ext_file])
                self.assertEqual(list(int_raw_dir.iterdir()), [int_file])
            finally:
                server.shutdown()
                server.server_close()

    def test_do_GET_context(self) -> None:
        """Resolve multi-candidate living specs over GET /project-context."""
        with tempfile.TemporaryDirectory() as tmp:
            projects_root = Path(tmp).resolve()
            hcip_data = projects_root / "hcip" / "data"
            audiox_root = hcip_data / "audio"
            (hcip_data / "spec" / "deliverables").mkdir(parents=True)
            audiox_root.mkdir(parents=True)

            (hcip_data / "project.json").write_text(
                json.dumps({"schema_version": "1.0", "major_version": 12}),
                encoding="utf-8",
            )
            (hcip_data / "spec" / "deliverables" / "litepaper.md").write_text(
                "# HCIP v12 Litepaper\n", encoding="utf-8"
            )
            (audiox_root / "audiox_project.json").write_text(
                json.dumps(
                    {
                        "projectId": "hcip",
                        "contextAttachments": [
                            {
                                "candidates": [
                                    "spec/compiled/llm.md",
                                    "spec/deliverables/litepaper.md",
                                    "hcip_llm_v{VER}.md",
                                ],
                                "required": True,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            engine = chunk.FfmpegChunkEngine(emit_stdout=False)
            server = chunk.AudioxBridgeHandler.createServer(
                audio_root=audiox_root,
                engine=engine,
                port=0,
                projects_root=projects_root,
            )
            port = server.server_address[1]
            threading.Thread(
                target=server.serve_forever,
                kwargs={"poll_interval": 0.005},
                daemon=True,
            ).start()
            base_url = f"http://{chunk.AudioxBridgeHandler.DEFAULT_HOST}:{port}"
            try:
                with urllib.request.urlopen(
                    f"{base_url}/project-context?project=hcip", timeout=3
                ) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(payload["ok"])
                self.assertEqual(payload["version"], 12)
                self.assertEqual(
                    payload["resolvedPaths"], ["spec/deliverables/litepaper.md"]
                )
            finally:
                server.shutdown()
                server.server_close()

    def test_do_POST_prepare(self) -> None:
        """Verify /prepare profile + switch_profiles 200 and invalid 400 checks."""
        with tempfile.TemporaryDirectory() as tmp:
            projects_root = Path(tmp).resolve()
            audiox_root = projects_root / "hcip" / "data" / "audio"
            item_dir = audiox_root / "meetings" / "20261210-1215-JoeyWalk"
            item_dir.mkdir(parents=True)
            (item_dir / "original.m4a").write_bytes(b"audio")
            (item_dir / "context.md").write_text(
                "# Context\n- **Acoustic Profile:** restaurant_suppress\n",
                encoding="utf-8",
            )
            captured_cmds: List[List[str]] = []

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                return subprocess.CompletedProcess(
                    cmd, 0, stdout='{"format":{"duration":"2400.0"}}', stderr=""
                )

            def fake_popen(cmd: List[str], **kw: Any) -> _SingleChunkPopen:
                captured_cmds.append(cmd)
                return _SingleChunkPopen(item_dir, cmd=cmd)

            engine = chunk.FfmpegChunkEngine(
                run_cmd=fake_run, popen_cmd=fake_popen, emit_stdout=False
            )
            server = chunk.AudioxBridgeHandler.createServer(
                audio_root=audiox_root,
                engine=engine,
                port=0,
                projects_root=projects_root,
            )
            port = server.server_address[1]
            threading.Thread(
                target=server.serve_forever,
                kwargs={"poll_interval": 0.005},
                daemon=True,
            ).start()
            base_url = f"http://{chunk.AudioxBridgeHandler.DEFAULT_HOST}:{port}"

            try:
                for bad_payload in (
                    {
                        "project": "hcip",
                        "filepath": "meetings/20261210-1215-JoeyWalk/original.m4a",
                        "profile": "bogus_profile",
                    },
                    {
                        "project": "hcip",
                        "filepath": "meetings/20261210-1215-JoeyWalk/original.m4a",
                        "switch_profiles": ["not_a_time:pocket_enhance"],
                    },
                ):
                    bad_req = urllib.request.Request(
                        f"{base_url}/prepare",
                        data=json.dumps(bad_payload).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with self.assertRaises(urllib.error.HTTPError) as cm:
                        urllib.request.urlopen(bad_req, timeout=3)
                    self.assertEqual(cm.exception.code, 400)
                    cm.exception.close()

                good_body = json.dumps(
                    {
                        "project": "hcip",
                        "filepath": "meetings/20261210-1215-JoeyWalk/original.m4a",
                        "profile": "auto",
                        "switch_profiles": ["25:00:pocket_enhance"],
                    }
                ).encode("utf-8")
                req = urllib.request.Request(
                    f"{base_url}/prepare",
                    data=good_body,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=3) as resp:
                    prep_data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(prep_data["ok"])
                self.assertEqual(
                    prep_data["progress"]["acoustic_profile"],
                    "restaurant_suppress",
                )

                engine.waitForJob(
                    item_dir.name, timeout=2.0, resolved_dir=item_dir
                )
                with urllib.request.urlopen(
                    f"{base_url}/status?project=hcip&dir=meetings/20261210-1215-JoeyWalk",
                    timeout=3,
                ) as st_resp:
                    st = json.loads(st_resp.read().decode("utf-8"))
                self.assertTrue(st.get("ok"))
                self.assertEqual(st["progress"].get("phase"), "completed")
                self.assertEqual(len(captured_cmds), 2)
                self.assertTrue("-af" in captured_cmds[0])
                self.assertTrue("-filter_complex" in captured_cmds[1])
            finally:
                server.shutdown()
                server.server_close()

    def test_flow_prepCliProfilesAndReceipts(self) -> None:
        """Verify prep_interview_audio CLI flags and workspace Output receipts."""
        cli_mod = self._prep_cli
        with tempfile.TemporaryDirectory() as tmp:
            projects_root = Path(tmp).resolve()
            item_dir = (
                projects_root
                / "hcip"
                / "data"
/ "audio"
                / "meetings"
                / "20261210-1200-CliTest"
            )
            item_dir.mkdir(parents=True)
            audio_file = item_dir / "original.m4a"
            audio_file.write_bytes(b"master")

            def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
                return subprocess.CompletedProcess(
                    cmd, 0, stdout='{"format":{"duration":"2400.0"}}', stderr=""
                )

            def fake_popen(cmd: List[str], **kw: Any) -> _SingleChunkPopen:
                return _SingleChunkPopen(item_dir, cmd=cmd)

            engine = chunk.FfmpegChunkEngine(
                run_cmd=fake_run, popen_cmd=fake_popen, emit_stdout=False
            )
            out_buf = io.StringIO()
            with contextlib.redirect_stdout(out_buf):
                rc = cli_mod.runCli(
                    argv=[
                        str(audio_file),
                        "--profile", "restaurant_suppress",
                        "--switch-profile", "00:00:restaurant_suppress",
                        "--switch-profile", "25:00:pocket_enhance",
                    ],
                    engine=engine,
                    projects_root=projects_root,
                )
            self.assertEqual(rc, 0)
            stdout_txt = out_buf.getvalue()
            exp_prog = (
                "Output: hcip/data/audio/meetings/"
                "20261210-1200-CliTest/progress.json"
            )
            exp_c1 = (
                "Output: hcip/data/audio/meetings/20261210-1200-CliTest/"
                "part01_of_02_00h00m00s_to_00h20m00s.m4a"
            )
            self.assertTrue(exp_prog in stdout_txt, stdout_txt[:120])
            self.assertTrue(exp_c1 in stdout_txt, stdout_txt[:120])


if __name__ == "__main__":
    unittest.main()
