"""Unit tests for mxy.audio.corpus.PipelineFinalizer."""

import errno
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any, List
import unittest
from unittest import mock

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
AUDIOX_ROOT = Path(__file__).resolve().parents[5]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    AUDIOX_ROOT / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core, corpus  # AudioxWorkspacePaths, PipelineFinalizer  # noqa: E402
from mxy.core import workspace  # AtomicFileWriter  # noqa: E402


class TestPipelineFinalizer(unittest.TestCase):
    """Verify python3 resolution, injectable index runner, and finalization."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create shared temporary directory root for finalizer unit tests."""
        cls._tmp = tempfile.TemporaryDirectory()
        cls._root = Path(cls._tmp.name).resolve()

    @classmethod
    def tearDownClass(cls) -> None:
        """Remove shared temporary root after all tests complete."""
        cls._tmp.cleanup()

    def test_resolveWorkspacePython_venv(self) -> None:
        """Prefer VIRTUAL_ENV and ancestor .venv ahead of /usr/bin/python3."""
        fin = corpus.PipelineFinalizer
        ws = self._root / "venv_ws"
        v_py = ws / ".venv" / "bin" / "python3"
        v_py.parent.mkdir(parents=True, exist_ok=True)
        v_py.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        v_py.chmod(0o755)

        found = fin.resolveWorkspacePython(
            ws, env={}, sys_executable="/usr/bin/python3", which_fn=lambda _n: None
        )
        self.assertEqual(found, str(v_py))

        env_venv = self._root / "explicit_venv"
        e_py = env_venv / "bin" / "python3"
        e_py.parent.mkdir(parents=True, exist_ok=True)
        e_py.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        e_py.chmod(0o755)
        found_env = fin.resolveWorkspacePython(
            ws,
            env={"VIRTUAL_ENV": str(env_venv)},
            sys_executable="/usr/bin/python3",
        )
        self.assertEqual(found_env, str(e_py))

    def test_runCorpusIndexScript_injected(self) -> None:
        """Invoke compile_corpus_indexes.py strictly through run_cmd seam."""
        fin = corpus.PipelineFinalizer
        ws = self._root / "idx_ws"
        script = ws / "hcip" / "bin" / "compile_corpus_indexes.py"
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text("# stub compiler\n", encoding="utf-8")

        seen_cmds: List[List[str]] = []

        def fake_run(cmd: List[str], **_kw: Any) -> subprocess.CompletedProcess:
            seen_cmds.append(list(cmd))
            return subprocess.CompletedProcess(
                cmd, 0, stdout=json.dumps({"records": 14}), stderr=""
            )

        res = fin.runCorpusIndexScript(ws, "hcip", run_cmd=fake_run)
        self.assertTrue(res["executed"] and res["ok"])
        self.assertEqual(res["summary"], {"records": 14})
        self.assertEqual(len(seen_cmds), 1)
        self.assertEqual(seen_cmds[0][1], str(script))

        def fail_run(cmd: List[str], **_kw: Any) -> subprocess.CompletedProcess:
            return subprocess.CompletedProcess(cmd, 2, stdout="", stderr="boom")

        fail_res = fin.runCorpusIndexScript(ws, "hcip", run_cmd=fail_run)
        self.assertTrue(fail_res["executed"])
        self.assertFalse(fail_res["ok"])
        self.assertEqual(fail_res["stderr"], "boom")

    def test_runCorpusIndexScript_absent(self) -> None:
        """Skip execution cleanly when compile_corpus_indexes.py is absent."""
        fin = corpus.PipelineFinalizer
        ws = self._root / "missing_idx_ws"
        ws.mkdir(parents=True, exist_ok=True)
        res = fin.runCorpusIndexScript(ws, "hcip")
        self.assertFalse(res["executed"])
        self.assertEqual(res["reason"], "script_absent")

    def test_finalizePipeline_apply(self) -> None:
        """Assemble conversation.md, render HTML, and run injected index seam."""
        fin = corpus.PipelineFinalizer
        ws = self._root / "fin_ws"
        item = ws / "hcip" / "data" / "audio" / "meetings" / "20261218-1000-Call"
        item.mkdir(parents=True, exist_ok=True)
        body = "Detailed technical synthesis content. " * 10
        (item / "transcript.md").write_text(
            "[" + "00:05] Wade Holst: Site power confirmed.\n" * 10, encoding="utf-8"
        )
        (item / "analysis.md").write_text(
            f"# Analysis\n- layer_a_epoch: 1\n\n{body}\n", encoding="utf-8"
        )
        (item / "summary.md").write_text(
            f"# Executive Brief\n\n{body}\n", encoding="utf-8"
        )
        (item / "details.md").write_text(
            f"# Details\n- project_version: 12\n- layer_b_epoch: 1\n\n{body}\n",
            encoding="utf-8",
        )
        paths = core.AudioxWorkspacePaths(projects_root=ws, domain_project="hcip")

        dry = fin.finalizePipeline(paths, "hcip", ("meetings",), dry_run=True)
        self.assertEqual(dry["corpus_indexes"]["reason"], "dry_run")
        self.assertFalse((item / "conversation.html").exists())

        called: List[str] = []
        live = fin.finalizePipeline(
            paths,
            "hcip",
            ("meetings",),
            index_runner=lambda _r, p: (called.append(p) or {"executed": True, "ok": True}),
            dry_run=False,
        )
        self.assertEqual(live["assembled_items"], 1)
        self.assertEqual(live["html_rendered_count"], 1)
        self.assertEqual(called, ["hcip"])
        self.assertTrue((item / "conversation.md").is_file())
        self.assertTrue((item / "conversation.html").is_file())

    def test_getPipelineStatus_summary(self) -> None:
        """Combine readiness, speaker gate, pending counts, and chain summary."""
        fin = corpus.PipelineFinalizer
        ws = self._root / "status_ws"
        m_dir = ws / "hcip" / "data" / "audio" / "meetings" / "20261218-1100-Open"
        m_dir.mkdir(parents=True, exist_ok=True)
        (m_dir / "transcript.md").write_text(
            "[" + "00:05] Wade Holst: Status check.\n", encoding="utf-8"
        )
        paths = core.AudioxWorkspacePaths(projects_root=ws, domain_project="hcip")
        chainer = corpus.MeetingPipelineChainer(paths=paths)
        st = fin.getPipelineStatus(chainer, "hcip", ("meetings",))
        self.assertEqual(st["project"], "hcip")
        self.assertEqual(st["pending_counts"]["layer_a"], 1)
        self.assertEqual(st["pending_counts"]["layer_b"], 1)
        self.assertIsNone(st["active_chain"])
        self.assertTrue(fin.buildTranscribeOnlyFinalization()["transcribe_only"])

    def test_getPipelineStatus_readonly(self) -> None:
        """Keep getPipelineStatus non-destructive under read-only Seatbelt."""
        fin = corpus.PipelineFinalizer
        ws = self._root / "status_ro_ws"
        m_dir = ws / "hcip" / "data" / "audio" / "meetings" / "20261218-1200-Stale"
        m_dir.mkdir(parents=True, exist_ok=True)
        (m_dir / "transcript.md").write_text(
            "[" + "00:05] Wade Holst: Read-only check.\n", encoding="utf-8"
        )
        paths = core.AudioxWorkspacePaths(projects_root=ws, domain_project="hcip")
        chainer = corpus.MeetingPipelineChainer(
            paths=paths,
            ledger_lookup=lambda _r, _s: {"found": True, "status": "PAUSED"},
        )
        q_path = chainer.queueStatePath("hcip")
        q_path.parent.mkdir(parents=True, exist_ok=True)
        q_path.write_text(
            json.dumps(
                {
                    "status": "RUNNING",
                    "active_wave_index": 1,
                    "wave_count": 1,
                    "waves": [
                        {
                            "wave_index": 1,
                            "sprint_id": "ax-mt-tr-w01",
                            "status": "ENQUEUED",
                            "expected_files": ["missing.md"],
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        perm_err = PermissionError(errno.EPERM, "Operation not permitted")
        with mock.patch.object(
            workspace.AtomicFileWriter, "writeJsonAtomic", side_effect=perm_err
        ):
            st_ro = chainer.getPipelineStatus("hcip", ("meetings",))
            st_fb = fin.getPipelineStatus(
                chainer, "hcip", ("meetings",), read_only=False
            )
        for st in (st_ro, st_fb):
            chain = st["active_chain"]
            self.assertEqual(chain["status"], "RECOVERED")
            self.assertTrue(chain["recovered"])
            self.assertFalse(chain["persisted"])
            self.assertTrue(chain["read_only"])
            self.assertTrue(chain["stale_lock"])
            self.assertEqual(chain["recovery_reason"], "ledger_paused")
        self.assertEqual(json.loads(q_path.read_text("utf-8"))["status"], "RUNNING")


if __name__ == "__main__":
    unittest.main()
