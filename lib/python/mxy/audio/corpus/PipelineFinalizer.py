"""Workspace Python resolver, pipeline finalizer, and status assembler."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.audio import core, render  # AudioxWorkspacePaths, ConversationHtmlRenderer  # noqa: E402

from .ChainLockRecoverer import ChainLockRecoverer  # noqa: E402
from .ConversationAssembler import ConversationAssembler  # noqa: E402
from .ReadinessAuditor import ReadinessAuditor  # noqa: E402

IndexRunnerFn = Callable[[Path, str], Dict[str, Any]]
RunCmdFn = Callable[..., subprocess.CompletedProcess]


class PipelineFinalizer:
    """Resolves workspace python3, finalizes meetings, and summarizes status."""

    DEFAULT_PROJECT: str = "hcip"
    DEFAULT_COLLECTIONS: Sequence[str] = ("meetings",)

    @classmethod
    def resolveWorkspacePython(
        cls,
        projects_root: Optional[Path] = None,
        env: Optional[Mapping[str, str]] = None,
        sys_executable: Optional[str] = None,
        which_fn: Callable[[str], Optional[str]] = shutil.which,
    ) -> str:
        """Resolve active workspace venv python3 ahead of /usr/bin/python3."""
        eff_env = os.environ if env is None else env
        cands: List[Path] = []
        venv_raw = str(eff_env.get("VIRTUAL_ENV") or "").strip()
        if venv_raw:
            cands.append(Path(venv_raw).expanduser() / "bin" / "python3")
        if projects_root is not None:
            base = Path(projects_root).expanduser().resolve()
            for anc in (base, *list(base.parents)[:4]):
                cands.append(anc / ".venv" / "bin" / "python3")
                cands.append(anc / "venv" / "bin" / "python3")
        for cand in cands:
            if cand.is_file() and os.access(cand, os.X_OK):
                return str(cand)
        sys_exe = (
            str(sys.executable or "").strip()
            if sys_executable is None
            else str(sys_executable or "").strip()
        )
        if sys_exe and sys_exe != "/usr/bin/python3":
            sys_p = Path(sys_exe)
            if sys_p.is_file() and os.access(sys_p, os.X_OK):
                return sys_exe
        which_py = str(which_fn("python3") or "").strip()
        if which_py and which_py != "/usr/bin/python3":
            return which_py
        return sys_exe or which_py or "/usr/bin/python3"

    @classmethod
    def runCorpusIndexScript(
        cls,
        projects_root: Path,
        project_name: str,
        run_cmd: Optional[RunCmdFn] = None,
    ) -> Dict[str, Any]:
        """Execute compile_corpus_indexes.py via an injectable run_cmd seam."""
        root = Path(projects_root).expanduser().resolve()
        script_p = root / project_name / "bin" / "compile_corpus_indexes.py"
        if not script_p.is_file():
            return {"executed": False, "reason": "script_absent"}
        py_bin = cls.resolveWorkspacePython(root)
        runner = run_cmd or subprocess.run
        proc = runner(
            [py_bin, str(script_p), "--projects-root", str(root), "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        parsed: Dict[str, Any] = {}
        stdout_s = str(getattr(proc, "stdout", "") or "")
        stderr_s = str(getattr(proc, "stderr", "") or "")
        rc = int(getattr(proc, "returncode", 1))
        if rc == 0 and stdout_s.strip():
            try:
                parsed = json.loads(stdout_s)
            except ValueError:
                parsed = {}
        return {
            "executed": True,
            "python_executable": py_bin,
            "returncode": rc,
            "ok": rc == 0,
            "summary": parsed,
            "stderr": stderr_s.strip()[:400],
        }

    @staticmethod
    def buildTranscribeOnlyFinalization() -> Dict[str, Any]:
        """Return lightweight completion summary for transcribe-only runs."""
        return {
            "transcribe_only": True,
            "assembled_items": 0,
            "html_rendered_count": 0,
            "html_outputs": [],
            "corpus_indexes": {"executed": False, "reason": "transcribe_only"},
        }

    @staticmethod
    def _formatRel(projects_root: Path, target_path: Path) -> str:
        """Format target_path relative to projects_root when contained."""
        root = Path(projects_root).expanduser().resolve()
        resolved = Path(target_path).expanduser().resolve()
        try:
            return resolved.relative_to(root).as_posix()
        except ValueError:
            return resolved.as_posix()

    @classmethod
    def finalizePipeline(
        cls,
        paths: core.AudioxWorkspacePaths,
        project_name: str = DEFAULT_PROJECT,
        collections: Sequence[str] = DEFAULT_COLLECTIONS,
        index_runner: Optional[IndexRunnerFn] = None,
        run_cmd: Optional[RunCmdFn] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Stitch conversation.md, compile conversation.html, and refresh indexes."""
        root = paths.projects_root.resolve()
        ax_root = paths.defaultAudioxRoot(project_name)
        cols = ReadinessAuditor.normalizeCollections(collections)
        col_dirs = ReadinessAuditor.resolveCollectionDirs(ax_root, cols)
        asm_res = ConversationAssembler.assembleTree(col_dirs, dry_run=dry_run)
        html_rels: List[str] = []
        if not dry_run:
            renderer = render.ConversationHtmlRenderer
            for base in col_dirs:
                for item_dir in renderer.discoverConversationDirs(base):
                    conv_p = item_dir / "conversation.md"
                    if not conv_p.is_file():
                        continue
                    html_p = item_dir / "conversation.html"
                    renderer.renderFile(
                        conv_p, output_path=html_p, collapse_transcript=True
                    )
                    if html_p.is_file():
                        html_rels.append(cls._formatRel(root, html_p))
        if dry_run:
            idx_res: Dict[str, Any] = {"executed": False, "reason": "dry_run"}
        elif index_runner is not None:
            idx_res = index_runner(root, project_name)
        else:
            idx_res = cls.runCorpusIndexScript(root, project_name, run_cmd=run_cmd)
        return {
            "assembled_items": int(asm_res.get("assembled_items") or 0),
            "html_rendered_count": len(html_rels),
            "html_outputs": html_rels,
            "corpus_indexes": idx_res,
        }

    @classmethod
    def getPipelineStatus(
        cls,
        chainer: Any,
        project_name: str = DEFAULT_PROJECT,
        collections: Sequence[str] = DEFAULT_COLLECTIONS,
        read_only: bool = True,
    ) -> Dict[str, Any]:
        """Return combined 5-file readiness, speaker audit, and chain status."""
        auditor = ReadinessAuditor(paths=chainer.paths)
        cols = list(auditor.normalizeCollections(collections))
        readiness = auditor.auditCollections(project_name, collections=cols)
        spk_gate = chainer.speaker_patcher.evaluateWaveGate(
            project_name=project_name,
            collections=cols,
            allow_unknown=True,
            dry_run=True,
        )
        scan = chainer.inspectMeetingItems(
            project_name=project_name, collections=cols
        )
        q_path = chainer.queueStatePath(project_name)
        chain_state = ChainLockRecoverer.buildStatusSummary(
            chainer.paths.projects_root,
            q_path,
            chainer.wave_packer.formatRel(q_path),
            ledger_lookup=chainer._ledger_lookup,
            clock_fn=chainer._clock_fn,
            read_only=read_only,
        )
        return {
            "project": project_name,
            "collections": cols,
            "target_version": scan["target_version"],
            "readiness": readiness,
            "speaker_gate": spk_gate,
            "pending_counts": {
                "transcribe": len(scan["pending_transcribe_dirs"]),
                "layer_a": len(scan["pending_layer_a_dirs"]),
                "layer_b": len(scan["pending_layer_b_dirs"]),
            },
            "active_chain": chain_state,
        }
