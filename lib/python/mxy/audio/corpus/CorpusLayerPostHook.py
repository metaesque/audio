"""Post-batch 5-file Layer-A and Layer-B stamper, rotator, and HTML compiler."""

import json
from pathlib import Path
import re
import shutil
import sys
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.audio import core, render  # AudioxWorkspacePaths, ConversationHtmlRenderer  # noqa: E402
from mxy.core import workspace  # AtomicFileWriter  # noqa: E402

from .ConversationAssembler import ConversationAssembler  # noqa: E402
from .CorpusJsonlSanitizer import CorpusJsonlSanitizer  # noqa: E402


class CorpusLayerPostHook:
    """Sanitizes, stamps, rotates, and compiles Layer-A and Layer-B outputs."""

    HOOK_LAYER_A: str = "corpus_layer_a"
    HOOK_LAYER_B: str = "corpus_layer_b"
    DEFAULT_LAYER_A_EPOCH: int = 1
    DEFAULT_LAYER_B_EPOCH: int = 1
    DEFAULT_PROJECT_VERSION: int = 12
    STANDALONE_SUMMARY_MAX_CHARS: int = (
        CorpusJsonlSanitizer.STANDALONE_SUMMARY_MAX_CHARS
    )
    LAYER_B_SUMMARY_MAX_CHARS: int = 7500
    HEADER_SCAN_LINES: int = CorpusJsonlSanitizer.HEADER_SCAN_LINES
    ALLOWED_RECORD_KINDS = CorpusJsonlSanitizer.ALLOWED_RECORD_KINDS
    VALID_PRIVACY_TIERS = CorpusJsonlSanitizer.VALID_PRIVACY_TIERS
    JSONL_RECORD_KEYS = CorpusJsonlSanitizer.JSONL_RECORD_KEYS
    _LEGACY_VER_FILE_RE = re.compile(
        r"^(?:details|actions|summary)_v(\d+)\.md$", re.IGNORECASE
    )

    @classmethod
    def computeSha12(cls, raw_text: str) -> str:
        """Compute deterministic 12-hex SHA-256 digest over LF text."""
        return CorpusJsonlSanitizer.computeSha12(raw_text)

    @classmethod
    def scrubScalarText(cls, raw_text: str) -> str:
        """Scrub inline backticks and canonicalize founder and family names."""
        return CorpusJsonlSanitizer.scrubScalarText(raw_text)

    @classmethod
    def sanitizeRecordsJsonl(cls, markdown_text: str) -> str:
        """Sanitize 9-Kind RECORDS_JSONL blocks and scrub prose nomenclature."""
        return CorpusJsonlSanitizer.sanitizeRecordsJsonl(markdown_text)

    @classmethod
    def sanitizeQaAndGemsBlocks(cls, markdown_text: str) -> str:
        """Sanitize QA_INDEX and CHAT_GEMS_INDEX blocks into RFC 8259 JSON."""
        return CorpusJsonlSanitizer.sanitizeQaAndGemsBlocks(markdown_text)

    @classmethod
    def verifyZeroJsonlSummary(
        cls, markdown_text: str, rel_label: str = "summary.md"
    ) -> Optional[str]:
        """Verify Layer-B summary.md is non-empty with zero JSONL blocks."""
        return CorpusJsonlSanitizer.verifyZeroJsonlSummary(
            markdown_text, rel_label=rel_label
        )

    @classmethod
    def buildStandaloneSummary(
        cls,
        analysis_markdown: str,
        max_chars: int = STANDALONE_SUMMARY_MAX_CHARS,
    ) -> str:
        """Build a zero-JSONL <= 3,500-char executive brief from analysis.md."""
        return CorpusJsonlSanitizer.buildStandaloneSummary(
            analysis_markdown, max_chars=max_chars
        )

    @classmethod
    def _stampBelowH1(
        cls,
        markdown_text: str,
        header_bullets: Sequence[str],
        default_h1: str,
    ) -> str:
        lines = str(markdown_text or "").replace("\r\n", "\n").splitlines()
        cleaned: List[str] = []
        kv_re = CorpusJsonlSanitizer.HEADER_KV_RE
        for idx, line in enumerate(lines):
            if idx < cls.HEADER_SCAN_LINES and kv_re.match(
                line.replace("\x60", "").strip()
            ):
                continue
            cleaned.append(line)
        while cleaned and not cleaned[0].strip():
            cleaned.pop(0)
        h1_idx = next(
            (
                i
                for i, ln in enumerate(cleaned[:10])
                if ln.lstrip().startswith("# ")
            ),
            None,
        )
        if h1_idx is None:
            out = [default_h1, "", *header_bullets, "", *cleaned]
        else:
            tail = cleaned[h1_idx + 1 :]
            while tail and not tail[0].strip():
                tail.pop(0)
            out = [*cleaned[: h1_idx + 1], "", *header_bullets, "", *tail]
        return "\n".join(out).strip() + "\n"

    @classmethod
    def stampLayerAMarkdown(
        cls,
        markdown_text: str,
        epoch: int = DEFAULT_LAYER_A_EPOCH,
        prompt_sha12: str = "",
    ) -> str:
        """Stamp analysis.md idempotently below H1 with layer_a_epoch."""
        eff_sha = prompt_sha12 or cls.computeSha12(markdown_text)
        bullets = [
            f"- layer_a_epoch: {int(epoch)}",
            f"- prompt_sha12: {eff_sha[:12]}",
        ]
        return cls._stampBelowH1(markdown_text, bullets, "# Forensic Analysis")

    @classmethod
    def stampLayerBMarkdown(
        cls,
        markdown_text: str,
        project_version: int,
        epoch: int = DEFAULT_LAYER_B_EPOCH,
        prompt_sha12: str = "",
    ) -> str:
        """Stamp details.md idempotently below H1 with project_version."""
        eff_sha = prompt_sha12 or cls.computeSha12(markdown_text)
        bullets = [
            f"- project_version: {int(project_version)}",
            f"- layer_b_epoch: {int(epoch)}",
            f"- prompt_sha12: {eff_sha[:12]}",
        ]
        return cls._stampBelowH1(
            markdown_text,
            bullets,
            "# Baseline Reconciliation & Action Dossier",
        )

    @classmethod
    def promoteAndRotateLayerA(
        cls, item_dir: Path, target_epoch: int = DEFAULT_LAYER_A_EPOCH
    ) -> List[str]:
        """Promote legacy summary.md to analysis.md and rotate old epochs."""
        rotated: List[str] = []
        if not item_dir.is_dir():
            return rotated
        arch_dir = item_dir / "_legacy_archive"
        an_p = item_dir / "analysis.md"
        sm_p = item_dir / "summary.md"

        if sm_p.is_file() and not sm_p.is_symlink():
            sm_txt = sm_p.read_text(encoding="utf-8", errors="replace")
            has_jsonl = CorpusJsonlSanitizer.hasForbiddenSummaryBlock(sm_txt)
            is_leg = has_jsonl or ConversationAssembler.isLegacyLayerASummary(
                sm_txt
            )
            if not an_p.is_file() and is_leg:
                workspace.AtomicFileWriter.write_text_atomic(an_p, sm_txt)
                arch_dir.mkdir(parents=True, exist_ok=True)
                bak = arch_dir / f"summary_promoted_{cls.computeSha12(sm_txt)}.md"
                shutil.copy2(sm_p, bak)
                sm_p.unlink(missing_ok=True)
                rotated.append(bak.name)
            elif an_p.is_file() and has_jsonl:
                arch_dir.mkdir(parents=True, exist_ok=True)
                bak = arch_dir / f"summary_legacy_{cls.computeSha12(sm_txt)}.md"
                shutil.copy2(sm_p, bak)
                sm_p.unlink(missing_ok=True)
                rotated.append(bak.name)

        if an_p.is_file() and not an_p.is_symlink():
            an_txt = an_p.read_text(encoding="utf-8", errors="replace")
            meta = CorpusJsonlSanitizer.parseHeaderMeta(an_txt)
            raw_ep = meta.get("layer_a_epoch", "")
            old_ep = int(raw_ep) if raw_ep.isdigit() else None
            if old_ep is not None and old_ep < int(target_epoch):
                arch_dir.mkdir(parents=True, exist_ok=True)
                sha = meta.get("prompt_sha12") or cls.computeSha12(an_txt)
                dst = arch_dir / f"analysis_epoch{old_ep}_{sha[:12]}.md"
                shutil.copy2(an_p, dst)
                rotated.append(dst.name)
        return rotated

    @classmethod
    def rotateLayerBArtifacts(
        cls,
        item_dir: Path,
        target_version: int,
        target_epoch: int = DEFAULT_LAYER_B_EPOCH,
    ) -> List[str]:
        """Non-destructively rotate superseded details.md and _vN files."""
        rotated: List[str] = []
        if not item_dir.is_dir():
            return rotated
        arch_dir = item_dir / "_legacy_archive"
        dt_p = item_dir / "details.md"
        if dt_p.is_file() and not dt_p.is_symlink():
            dt_txt = dt_p.read_text(encoding="utf-8", errors="replace")
            meta = CorpusJsonlSanitizer.parseHeaderMeta(dt_txt)
            raw_v = meta.get("project_version", "")
            raw_e = meta.get("layer_b_epoch", "")
            old_v = int(raw_v) if raw_v.isdigit() else None
            old_e = int(raw_e) if raw_e.isdigit() else None
            if (old_v is not None and old_v < int(target_version)) or (
                old_e is not None and old_e < int(target_epoch)
            ):
                arch_dir.mkdir(parents=True, exist_ok=True)
                sha = meta.get("prompt_sha12") or cls.computeSha12(dt_txt)
                v_lbl = old_v if old_v is not None else target_version
                e_lbl = old_e if old_e is not None else 0
                dst = arch_dir / f"details_v{v_lbl}_epoch{e_lbl}_{sha[:12]}.md"
                shutil.copy2(dt_p, dst)
                rotated.append(dst.name)

        for child in sorted(item_dir.iterdir()):
            if not child.is_file() or child.is_symlink():
                continue
            m_ver = cls._LEGACY_VER_FILE_RE.match(child.name)
            if m_ver and int(m_ver.group(1)) < int(target_version):
                arch_dir.mkdir(parents=True, exist_ok=True)
                dst = arch_dir / child.name
                shutil.copy2(child, dst)
                child.unlink(missing_ok=True)
                rotated.append(dst.name)
        return rotated

    @classmethod
    def _isProjectFreeItem(
        cls, projects_root: Path, item_dir: Path, body: Mapping[str, Any]
    ) -> bool:
        if "project_free" in body:
            return bool(body["project_free"])
        try:
            rel_parts = (
                item_dir.resolve().relative_to(projects_root.resolve()).parts
            )
        except ValueError:
            return False
        if not rel_parts:
            return False
        proj = rel_parts[0]
        if proj == "qs":
            return True
        ax_cfg_p = (
            projects_root / proj / "data" / "audio" / "audiox_project.json"
        )
        if not ax_cfg_p.is_file():
            return True
        try:
            cfg = json.loads(ax_cfg_p.read_text(encoding="utf-8"))
            return not bool(cfg.get("contextAttachments"))
        except (OSError, ValueError):
            return True

    @classmethod
    def _resolveTargets(
        cls,
        projects_root: Path,
        body: Mapping[str, Any],
        resolved_targets: Optional[Sequence[Tuple[str, Path]]],
    ) -> Tuple[Optional[List[Tuple[str, Path]]], Optional[str]]:
        root = Path(projects_root).expanduser().resolve()
        if resolved_targets is not None:
            return list(resolved_targets), None
        raw_list = (
            body.get("verified_files") or body.get("expected_files") or []
        )
        out: List[Tuple[str, Path]] = []
        for item in raw_list:
            if not isinstance(item, str) or not item.strip():
                return None, "Batch file entries must be non-empty strings."
            abs_p = (root / item.strip()).resolve()
            try:
                rel = abs_p.relative_to(root).as_posix()
            except ValueError:
                return None, f"Path escapes workspace: {item!r}"
            out.append((rel, abs_p))
        return out, None

    @classmethod
    def _compileConversationViews(
        cls,
        projects_root: Path,
        item_dirs: Sequence[Path],
        render_html: bool = True,
    ) -> Tuple[List[str], float]:
        t0 = time.perf_counter()
        root = Path(projects_root).expanduser().resolve()
        written: List[str] = []
        for item_dir in item_dirs:
            if not item_dir.is_dir() or not (
                item_dir / "transcript.md"
            ).is_file():
                continue
            if not any(
                (item_dir / leaf).is_file()
                for leaf in ("summary.md", "details.md", "analysis.md")
            ):
                continue
            conv_p = item_dir / "conversation.md"
            pre = (
                (conv_p.stat().st_mtime_ns, conv_p.stat().st_size)
                if conv_p.is_file()
                else None
            )
            try:
                ConversationAssembler.assembleItemDir(item_dir)
            except (OSError, ValueError):
                continue
            if conv_p.is_file():
                post = (conv_p.stat().st_mtime_ns, conv_p.stat().st_size)
                conv_rel = conv_p.resolve().relative_to(root).as_posix()
                if (pre is None or post != pre) and conv_rel not in written:
                    written.append(conv_rel)
                if render_html:
                    html_p = item_dir / "conversation.html"
                    try:
                        render.ConversationHtmlRenderer.renderFile(
                            conv_p,
                            output_path=html_p,
                            collapse_transcript=True,
                        )
                        if html_p.is_file():
                            h_rel = (
                                html_p.resolve().relative_to(root).as_posix()
                            )
                            if h_rel not in written:
                                written.append(h_rel)
                    except (OSError, ValueError):
                        pass
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return written, elapsed_ms

    @classmethod
    def _stampLayerAItem(
        cls,
        root: Path,
        item_dir: Path,
        target_epoch: int,
        prompt_sha: str,
        body: Mapping[str, Any],
        written: List[str],
    ) -> None:
        cls.promoteAndRotateLayerA(item_dir, target_epoch=target_epoch)
        an_p = item_dir / "analysis.md"
        if not an_p.is_file():
            return
        raw_an = an_p.read_text(encoding="utf-8", errors="replace")
        meta = CorpusJsonlSanitizer.parseHeaderMeta(raw_an)
        eff_sha = (
            prompt_sha
            or meta.get("prompt_sha12")
            or cls.computeSha12(raw_an)
        )
        sanitized = cls.sanitizeRecordsJsonl(raw_an)
        stamped = cls.stampLayerAMarkdown(
            sanitized, epoch=target_epoch, prompt_sha12=eff_sha
        )
        if stamped != raw_an:
            workspace.AtomicFileWriter.write_text_atomic(an_p, stamped)
            an_rel = an_p.resolve().relative_to(root).as_posix()
            if an_rel not in written:
                written.append(an_rel)
        if cls._isProjectFreeItem(root, item_dir, body):
            sm_p = item_dir / "summary.md"
            if (
                not sm_p.is_file()
                or cls.verifyZeroJsonlSummary(
                    sm_p.read_text(encoding="utf-8", errors="replace")
                )
                is not None
            ):
                brief = cls.buildStandaloneSummary(stamped)
                workspace.AtomicFileWriter.write_text_atomic(sm_p, brief)
                sm_rel = sm_p.resolve().relative_to(root).as_posix()
                if sm_rel not in written:
                    written.append(sm_rel)

    @classmethod
    def _notifyPipelineChain(
        cls, root: Path, hook_slug: str, body: Mapping[str, Any]
    ) -> Dict[str, Any]:
        """Advance active multi-wave meeting chainer when a layer wave finishes."""
        from .MeetingPipelineChainer import MeetingPipelineChainer

        raw_post = body.get("http_post_fn")
        raw_idx = body.get("index_runner")
        post_fn = raw_post if callable(raw_post) else None
        idx_fn = raw_idx if callable(raw_idx) else None
        try:
            return MeetingPipelineChainer.notifyHookCompleted(
                root,
                hook_slug,
                body,
                http_post_fn=post_fn,
                index_runner=idx_fn,
            )
        except (OSError, ValueError) as exc:
            return {"chained": False, "reason": "hook_error", "error": str(exc)}

    @classmethod
    def _scrubLayerBSummaries(
        cls, summary_paths: Sequence[Tuple[str, Path]], written: List[str]
    ) -> None:
        """Scrub nomenclature and cap length across Layer-B summary.md files."""
        for sum_rel, sum_p in summary_paths:
            raw_sum = sum_p.read_text(encoding="utf-8", errors="replace")
            clean_sum = cls.scrubScalarText(raw_sum).strip() + "\n"
            if len(clean_sum) > cls.LAYER_B_SUMMARY_MAX_CHARS:
                clipped = clean_sum[: cls.LAYER_B_SUMMARY_MAX_CHARS].rsplit(
                    "\n", 1
                )[0]
                clean_sum = clipped.rstrip() + "\n"
            if clean_sum != raw_sum:
                workspace.AtomicFileWriter.write_text_atomic(sum_p, clean_sum)
                if sum_rel not in written:
                    written.append(sum_rel)

    @classmethod
    def runLayerAHook(
        cls,
        projects_root: Path,
        body: Mapping[str, Any],
        resolved_targets: Optional[Sequence[Tuple[str, Path]]] = None,
    ) -> Dict[str, Any]:
        """Execute corpus_layer_a sanitization, stamping, and brief write."""
        root = Path(projects_root).expanduser().resolve()
        targets, err = cls._resolveTargets(root, body, resolved_targets)
        if err is not None or targets is None:
            return {
                "ok": False,
                "status_code": 422,
                "sprint_update": None,
                "written_files": [],
                "detail": err or "Invalid paths.",
            }
        md_targets = [
            (rel, tp) for rel, tp in targets if tp.suffix.lower() == ".md"
        ]
        target_epoch = int(
            body.get("layer_a_epoch") or cls.DEFAULT_LAYER_A_EPOCH
        )
        prompt_sha = str(body.get("prompt_sha12") or "").strip()[:12]
        if not prompt_sha and body.get("prompt"):
            prompt_sha = cls.computeSha12(str(body["prompt"]))
        written: List[str] = []
        item_dirs: List[Path] = []

        for rel, tp in md_targets:
            if not tp.is_file() or not tp.read_text(
                encoding="utf-8", errors="replace"
            ).strip():
                return {
                    "ok": False,
                    "status_code": 422,
                    "sprint_update": None,
                    "written_files": [],
                    "detail": f"Missing or empty Layer-A artifact: {rel}",
                }
            if tp.parent not in item_dirs:
                item_dirs.append(tp.parent)

        for item_dir in item_dirs:
            cls._stampLayerAItem(
                root, item_dir, target_epoch, prompt_sha, body, written
            )

        views, _ms = cls._compileConversationViews(
            root, item_dirs, render_html=False
        )
        for v_rel in views:
            if v_rel not in written:
                written.append(v_rel)
        chain_res = cls._notifyPipelineChain(root, cls.HOOK_LAYER_A, body)
        return {
            "ok": True,
            "sprint_update": None,
            "written_files": written,
            "pipeline_chain": chain_res,
            "detail": (
                f"corpus_layer_a sanitized and stamped {len(item_dirs)}"
                " item(s)."
            ),
        }

    @classmethod
    def _collectLayerBTargets(
        cls, root: Path, md_targets: Sequence[Tuple[str, Path]]
    ) -> Tuple[List[Path], List[Tuple[str, Path]], Optional[str]]:
        item_dirs: List[Path] = []
        summary_paths: List[Tuple[str, Path]] = []
        seen_sum: set[Path] = set()
        for rel, tp in md_targets:
            if not tp.is_file() or not tp.read_text(
                encoding="utf-8", errors="replace"
            ).strip():
                return [], [], f"Missing or empty Layer-B artifact: {rel}"
            if tp.parent not in item_dirs:
                item_dirs.append(tp.parent)
            if tp.name.lower() == "summary.md" and tp not in seen_sum:
                seen_sum.add(tp)
                summary_paths.append((rel, tp))
        for item_dir in item_dirs:
            sib_sum = item_dir / "summary.md"
            if sib_sum.is_file() and sib_sum not in seen_sum:
                seen_sum.add(sib_sum)
                s_rel = sib_sum.resolve().relative_to(root).as_posix()
                summary_paths.append((s_rel, sib_sum))
        for sum_rel, sum_p in summary_paths:
            z_err = cls.verifyZeroJsonlSummary(
                sum_p.read_text(encoding="utf-8", errors="replace"),
                rel_label=sum_rel,
            )
            if z_err is not None:
                return [], [], z_err
        return item_dirs, summary_paths, None

    @classmethod
    def _stampLayerBItem(
        cls,
        root: Path,
        item_dir: Path,
        ax_paths: core.AudioxWorkspacePaths,
        body: Mapping[str, Any],
        target_epoch: int,
        prompt_sha: str,
        written: List[str],
    ) -> None:
        rel_parts = item_dir.resolve().relative_to(root).parts
        proj_slug = rel_parts[0] if rel_parts else "hcip"
        ver_int = int(
            body.get("project_version")
            or ax_paths.detectProjectVersion(
                proj_slug, default_ver=cls.DEFAULT_PROJECT_VERSION
            )
        )
        cls.rotateLayerBArtifacts(
            item_dir, target_version=ver_int, target_epoch=target_epoch
        )
        dt_p = item_dir / "details.md"
        if not dt_p.is_file():
            return
        raw_dt = dt_p.read_text(encoding="utf-8", errors="replace")
        dt_meta = CorpusJsonlSanitizer.parseHeaderMeta(raw_dt)
        if (
            dt_meta.get("project_version", "").isdigit()
            and "project_version" not in body
        ):
            ver_int = int(dt_meta["project_version"])
        eff_sha = (
            prompt_sha
            or dt_meta.get("prompt_sha12")
            or cls.computeSha12(raw_dt)
        )
        san_dt = cls.sanitizeQaAndGemsBlocks(raw_dt)
        stamped_dt = cls.stampLayerBMarkdown(
            san_dt,
            project_version=ver_int,
            epoch=target_epoch,
            prompt_sha12=eff_sha,
        )
        if stamped_dt != raw_dt:
            workspace.AtomicFileWriter.write_text_atomic(dt_p, stamped_dt)
            dt_rel = dt_p.resolve().relative_to(root).as_posix()
            if dt_rel not in written:
                written.append(dt_rel)

    @classmethod
    def runLayerBHook(
        cls,
        projects_root: Path,
        body: Mapping[str, Any],
        resolved_targets: Optional[Sequence[Tuple[str, Path]]] = None,
    ) -> Dict[str, Any]:
        """Execute corpus_layer_b sanitization, rotation, and HTML compile."""
        root = Path(projects_root).expanduser().resolve()
        targets, err = cls._resolveTargets(root, body, resolved_targets)
        if err is not None or targets is None:
            return {
                "ok": False,
                "status_code": 422,
                "sprint_update": None,
                "written_files": [],
                "detail": err or "Invalid paths.",
            }
        md_targets = [
            (rel, tp) for rel, tp in targets if tp.suffix.lower() == ".md"
        ]
        item_dirs, summary_paths, c_err = cls._collectLayerBTargets(
            root, md_targets
        )
        if c_err is not None:
            return {
                "ok": False,
                "status_code": 422,
                "sprint_update": None,
                "written_files": [],
                "detail": c_err,
            }

        target_epoch = int(
            body.get("layer_b_epoch") or cls.DEFAULT_LAYER_B_EPOCH
        )
        prompt_sha = str(body.get("prompt_sha12") or "").strip()[:12]
        if not prompt_sha and body.get("prompt"):
            prompt_sha = cls.computeSha12(str(body["prompt"]))

        ax_paths = core.AudioxWorkspacePaths(projects_root=root)
        written: List[str] = []
        cls._scrubLayerBSummaries(summary_paths, written)

        for item_dir in item_dirs:
            cls._stampLayerBItem(
                root, item_dir, ax_paths, body, target_epoch, prompt_sha, written
            )

        views, elapsed_ms = cls._compileConversationViews(
            root, item_dirs, render_html=True
        )
        for v_rel in views:
            if v_rel not in written:
                written.append(v_rel)
        chain_res = cls._notifyPipelineChain(root, cls.HOOK_LAYER_B, body)
        return {
            "ok": True,
            "sprint_update": None,
            "written_files": written,
            "pipeline_chain": chain_res,
            "detail": (
                f"corpus_layer_b verified {len(summary_paths)} summary"
                f" file(s) with zero JSONL and compiled views in"
                f" {elapsed_ms:.2f}ms."
            ),
        }

    # Compatibility alias for computeSha12 until CLEAN-SHIMS.
    compute_sha12 = computeSha12
    # Compatibility alias for scrubScalarText until CLEAN-SHIMS.
    scrub_scalar_text = scrubScalarText
    # Compatibility alias for sanitizeRecordsJsonl until CLEAN-SHIMS.
    sanitize_records_jsonl = sanitizeRecordsJsonl
    # Compatibility alias for sanitizeQaAndGemsBlocks until CLEAN-SHIMS.
    sanitize_qa_and_gems_blocks = sanitizeQaAndGemsBlocks
    # Compatibility alias for verifyZeroJsonlSummary until CLEAN-SHIMS.
    verify_zero_jsonl_summary = verifyZeroJsonlSummary
    # Compatibility alias for stampLayerAMarkdown until CLEAN-SHIMS.
    stamp_layer_a_markdown = stampLayerAMarkdown
    # Compatibility alias for stampLayerBMarkdown until CLEAN-SHIMS.
    stamp_layer_b_markdown = stampLayerBMarkdown
    # Compatibility alias for promoteAndRotateLayerA until CLEAN-SHIMS.
    promote_and_rotate_layer_a = promoteAndRotateLayerA
    # Compatibility alias for rotateLayerBArtifacts until CLEAN-SHIMS.
    rotate_layer_b_artifacts = rotateLayerBArtifacts
    # Compatibility alias for buildStandaloneSummary until CLEAN-SHIMS.
    build_standalone_summary = buildStandaloneSummary
    # Compatibility alias for runLayerAHook until CLEAN-SHIMS.
    run_layer_a_hook = runLayerAHook
    # Compatibility alias for runLayerBHook until CLEAN-SHIMS.
    run_layer_b_hook = runLayerBHook
