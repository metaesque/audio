"""Deterministic zero-LLM-token regular-file conversation.md assembler."""

from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.audio import core  # SymlinkMaintainer  # noqa: E402
from mxy.core import workspace  # AtomicFileWriter  # noqa: E402


class ConversationAssembler:
    """Stitches context.md, summary.md, details.md, analysis.md, transcript.md."""

    CONTEXT_MD_NAME: str = "context.md"
    CONTEXT_PROPOSED_MD_NAME: str = "context.proposed.md"
    ANALYSIS_MD_NAME: str = "analysis.md"
    SUMMARY_MD_NAME: str = "summary.md"
    DETAILS_MD_NAME: str = "details.md"
    ACTIONS_MD_NAME: str = "actions.md"
    TRANSCRIPT_MD_NAME: str = "transcript.md"
    CONVERSATION_MD_NAME: str = "conversation.md"
    ITEM_CONTEXT_START: str = "<!-- === AUDIOX_ITEM_CONTEXT_START === -->"
    ITEM_CONTEXT_END: str = "<!-- === AUDIOX_ITEM_CONTEXT_END === -->"
    ITEM_CONTEXT_HEADING: str = (
        "# Authoritative User-Provided Context (context.md)"
    )
    HEADER_SCAN_LINES: int = 40
    SKIP_DIRS = frozenset(
        {"_legacy_archive", "legacy", "old", ".git", "__pycache__"}
    )
    LAYER_B_VER_RE = re.compile(
        r"^(?:details|actions)_v(\d+)\.md$", re.IGNORECASE
    )
    LAYER_A_KEY_RE = re.compile(
        r"\blayer_a_epoch\b\s*[:=]\s*\d+", re.IGNORECASE
    )
    LAYER_B_KEY_RE = re.compile(
        r"\b(?:project_version|layer_b_epoch)\b\s*[:=]\s*\d+", re.IGNORECASE
    )

    @classmethod
    def formatContextSection(cls, context_text: str) -> str:
        """Wrap non-empty human-attested context.md text in zero-backtick tags."""
        clean = str(context_text or "").replace("\x60", "").strip()
        if not clean:
            return ""
        if cls.ITEM_CONTEXT_START in clean:
            return clean
        return "\n".join(
            [
                cls.ITEM_CONTEXT_START,
                cls.ITEM_CONTEXT_HEADING,
                "",
                clean,
                cls.ITEM_CONTEXT_END,
            ]
        )

    @classmethod
    def isLegacyLayerASummary(cls, markdown_text: str) -> bool:
        """Return True when summary text carries RECORDS_JSONL or layer_a_epoch."""
        raw = str(markdown_text or "").strip()
        if not raw:
            return False
        if "[RECORDS_JSONL]" in raw:
            return True
        head = "\n".join(
            raw.replace("\r\n", "\n").split("\n")[: cls.HEADER_SCAN_LINES]
        )
        cleaned = re.sub(
            r"(?<![A-Za-z0-9])_+|_+(?![A-Za-z0-9])",
            " ",
            head.replace("*", " ").replace("\x60", " "),
        )
        if cls.LAYER_B_KEY_RE.search(cleaned):
            return False
        return bool(cls.LAYER_A_KEY_RE.search(cleaned))

    @classmethod
    def _readRegularNonempty(cls, path: Path) -> str:
        if not path.is_file() or path.is_symlink():
            return ""
        return path.read_text(encoding="utf-8", errors="replace").strip()

    @classmethod
    def discoverTargetVersions(
        cls, item_dir: Path, explicit_version: Optional[int] = None
    ) -> List[int]:
        """Return integer Layer-B version(s) from details.md or _vK files."""
        resolved = Path(item_dir).expanduser().resolve()
        if not resolved.is_dir():
            return []
        if explicit_version is not None:
            ver_int = int(explicit_version)
            hit = core.SymlinkMaintainer.resolveLayerBPath(resolved, ver_int)
            return [ver_int] if hit is not None else []
        versions = set()
        unver_txt = cls._readRegularNonempty(resolved / cls.DETAILS_MD_NAME)
        if unver_txt:
            hdr_ver = core.SymlinkMaintainer.parseLayerBVersion(unver_txt)
            if hdr_ver is not None:
                versions.add(hdr_ver)
        for entry in resolved.iterdir():
            if entry.is_symlink() or not entry.is_file():
                continue
            match = cls.LAYER_B_VER_RE.match(entry.name)
            if match and entry.stat().st_size > 0:
                versions.add(int(match.group(1)))
        return sorted(versions)

    @classmethod
    def _resolveTargetLayerB(
        cls, resolved: Path, version: Optional[int] = None
    ) -> Tuple[Optional[Path], Optional[int]]:
        sm = core.SymlinkMaintainer
        if version is not None:
            ver_int = int(version)
            exact = sm.resolveLayerBPath(resolved, ver_int)
            if exact is not None:
                return exact, ver_int
            unver = resolved / cls.DETAILS_MD_NAME
            if (
                unver.is_file()
                and not unver.is_symlink()
                and unver.stat().st_size > 0
            ):
                hdr_ver = sm.parseLayerBVersion(
                    unver.read_text(encoding="utf-8", errors="replace")
                )
                if hdr_ver is None:
                    return unver, ver_int
            return None, ver_int

        active = sm.resolveActiveLayerBPath(resolved)
        if active is None:
            return None, None
        m_ver = cls.LAYER_B_VER_RE.match(active.name)
        if m_ver:
            return active, int(m_ver.group(1))
        hdr_ver = sm.parseLayerBVersion(
            active.read_text(encoding="utf-8", errors="replace")
        )
        return active, hdr_ver

    @classmethod
    def _resolveSummaryAndAnalysis(
        cls, resolved: Path, eff_ver: Optional[int]
    ) -> Tuple[str, str, str, str]:
        ana_text = cls._readRegularNonempty(resolved / cls.ANALYSIS_MD_NAME)
        ana_src = cls.ANALYSIS_MD_NAME if ana_text else ""
        sum_text = cls._readRegularNonempty(resolved / cls.SUMMARY_MD_NAME)
        sum_src = cls.SUMMARY_MD_NAME if sum_text else ""
        if not sum_text and eff_ver is not None:
            ver_sum = resolved / f"summary_v{eff_ver}.md"
            sum_text = cls._readRegularNonempty(ver_sum)
            sum_src = ver_sum.name if sum_text else ""

        if not ana_text and sum_text and cls.isLegacyLayerASummary(sum_text):
            return "", "", sum_text, sum_src
        if ana_text and sum_text == ana_text:
            return sum_text, sum_src, "", ""
        return sum_text, sum_src, ana_text, ana_src

    @classmethod
    def _stitchReaderSections(
        cls,
        raw_ctx: str,
        sum_slot: str,
        layer_b_text: str,
        ana_slot: str,
        transcript_text: str,
    ) -> Tuple[str, List[str]]:
        already_embedded = any(
            cls.ITEM_CONTEXT_START in blk
            for blk in (sum_slot, ana_slot, transcript_text)
            if blk
        )
        ctx_sec = "" if already_embedded else cls.formatContextSection(raw_ctx)
        labeled = [
            ("context", ctx_sec),
            ("summary", sum_slot),
            ("details", layer_b_text),
            ("analysis", ana_slot),
            ("transcript", transcript_text),
        ]
        sections = [body for _lbl, body in labeled if body]
        section_order = [lbl for lbl, body in labeled if body]
        return "\n\n---\n\n".join(sections) + "\n", section_order

    @classmethod
    def assembleItemVersion(
        cls, item_dir: Path, version: Optional[int] = None, dry_run: bool = False
    ) -> Dict[str, Any]:
        """Stitch regular-file conversation.md in reader-priority 5-file order."""
        resolved = Path(item_dir).expanduser().resolve()
        layer_b_path, eff_ver = cls._resolveTargetLayerB(
            resolved, version=version
        )
        ana_file = resolved / cls.ANALYSIS_MD_NAME
        has_ana_file = ana_file.is_file() and not ana_file.is_symlink()
        if layer_b_path is None and (version is not None or not has_ana_file):
            return {
                "item_dir": resolved,
                "version": eff_ver,
                "assembled": False,
                "reason": "missing_layer_b",
            }

        sum_slot, sum_src, ana_slot, ana_src = cls._resolveSummaryAndAnalysis(
            resolved, eff_ver
        )
        transcript_text = cls._readRegularNonempty(
            resolved / cls.TRANSCRIPT_MD_NAME
        )
        if not sum_slot and not ana_slot and not transcript_text:
            return {
                "item_dir": resolved,
                "version": eff_ver,
                "assembled": False,
                "reason": "missing_summary_and_transcript",
            }

        raw_ctx = cls._readRegularNonempty(resolved / cls.CONTEXT_MD_NAME)
        layer_b_text = (
            layer_b_path.read_text(encoding="utf-8", errors="replace").strip()
            if layer_b_path is not None
            else ""
        )
        combined, section_order = cls._stitchReaderSections(
            raw_ctx, sum_slot, layer_b_text, ana_slot, transcript_text
        )
        out_path = resolved / cls.CONVERSATION_MD_NAME

        mutated = False
        if not dry_run:
            if out_path.is_symlink():
                out_path.unlink()
            mutated = workspace.AtomicFileWriter.write_text_atomic(
                out_path, combined
            )

        return {
            "item_dir": resolved,
            "version": eff_ver or 0,
            "assembled": True,
            "mutated": mutated,
            "output_filename": cls.CONVERSATION_MD_NAME,
            "output_path": out_path,
            "layer_b_filename": (
                layer_b_path.name if layer_b_path is not None else None
            ),
            "summary_filename": sum_src,
            "analysis_filename": ana_src,
            "section_order": section_order,
            "has_context": bool(raw_ctx),
            "has_proposed_context_ignored": (
                resolved / cls.CONTEXT_PROPOSED_MD_NAME
            ).is_file(),
            "byte_count": len(combined.encode("utf-8")),
            "symlink_target": None,
            "symlink_updated": False,
        }

    @classmethod
    def assembleItemDir(
        cls, item_dir: Path, version: Optional[int] = None, dry_run: bool = False
    ) -> Dict[str, Any]:
        """Assemble regular-file conversation.md for item_dir without symlinks."""
        resolved = Path(item_dir).expanduser().resolve()
        res = cls.assembleItemVersion(
            resolved, version=version, dry_run=dry_run
        )
        assembled = bool(res.get("assembled"))
        eff_ver = res.get("version") or 0
        return {
            "item_dir": resolved,
            "assembled": assembled,
            "versions_assembled": [eff_ver] if assembled else [],
            "results": [res] if assembled else [],
            "output_filename": cls.CONVERSATION_MD_NAME if assembled else None,
            "layer_b_filename": res.get("layer_b_filename"),
            "symlink_target": None,
        }

    @classmethod
    def _isCandidateItemDir(cls, directory: Path) -> bool:
        if not directory.is_dir() or (
            directory / "audiox_project.json"
        ).is_file():
            return False
        for leaf in (
            cls.ANALYSIS_MD_NAME,
            cls.SUMMARY_MD_NAME,
            cls.DETAILS_MD_NAME,
            cls.ACTIONS_MD_NAME,
            cls.TRANSCRIPT_MD_NAME,
        ):
            if (directory / leaf).is_file():
                return True
        return any(
            cls.LAYER_B_VER_RE.match(p.name)
            for p in directory.iterdir()
            if p.is_file()
        )

    @classmethod
    def discoverItemDirs(cls, roots: Sequence[str | Path]) -> List[Path]:
        """Discover unique corpus item folders across audiox or qs analysis."""
        found: Dict[str, Path] = {}
        for raw in roots:
            base = Path(raw).expanduser().resolve()
            if not base.exists():
                continue
            if base.is_file():
                base = base.parent
            if cls._isCandidateItemDir(base):
                found[str(base)] = base
                continue
            for child in sorted(base.iterdir(), key=lambda p: p.name):
                if (
                    not child.is_dir()
                    or child.name.startswith(".")
                    or child.name in cls.SKIP_DIRS
                ):
                    continue
                if cls._isCandidateItemDir(child):
                    found[str(child)] = child
                else:
                    for sub in sorted(child.iterdir(), key=lambda p: p.name):
                        if (
                            sub.is_dir()
                            and not sub.name.startswith(".")
                            and sub.name not in cls.SKIP_DIRS
                            and cls._isCandidateItemDir(sub)
                        ):
                            found[str(sub)] = sub
        return [found[k] for k in sorted(found)]

    @classmethod
    def assembleTree(
        cls,
        roots: Sequence[str | Path],
        version: Optional[int] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Deterministically assemble regular-file conversation.md across roots."""
        item_dirs = cls.discoverItemDirs(roots)
        assembled_items = 0
        files_written = 0
        items_out: List[Dict[str, Any]] = []

        for item_dir in item_dirs:
            res = cls.assembleItemDir(
                item_dir, version=version, dry_run=dry_run
            )
            items_out.append(res)
            if res["assembled"]:
                assembled_items += 1
                files_written += 1

        return {
            "dry_run": dry_run,
            "inspected_dirs": len(item_dirs),
            "assembled_items": assembled_items,
            "conversation_files_assembled": files_written,
            "items": items_out,
        }

    # Compatibility alias for formatContextSection until CLEAN-SHIMS.
    format_context_section = formatContextSection
    # Compatibility alias for isLegacyLayerASummary until CLEAN-SHIMS.
    is_legacy_layer_a_summary = isLegacyLayerASummary
    # Compatibility alias for discoverTargetVersions until CLEAN-SHIMS.
    discover_target_versions = discoverTargetVersions
    # Compatibility alias for assembleItemVersion until CLEAN-SHIMS.
    assemble_item_version = assembleItemVersion
    # Compatibility alias for assembleItemDir until CLEAN-SHIMS.
    assemble_item_dir = assembleItemDir
    # Compatibility alias for discoverItemDirs until CLEAN-SHIMS.
    discover_item_dirs = discoverItemDirs
    # Compatibility alias for assembleTree until CLEAN-SHIMS.
    assemble_tree = assembleTree
