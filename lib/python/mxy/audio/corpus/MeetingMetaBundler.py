"""Version-aware synthesis bundler for meetings and channel collections."""

import hashlib
from pathlib import Path
import re
import sys
from typing import Dict, List, Optional, Sequence, Tuple

_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.audio import core  # SymlinkMaintainer  # noqa: E402
from mxy.core import workspace  # AtomicFileWriter  # noqa: E402


class MeetingMetaBundler:
    """Collects unversioned and versioned syntheses into a Markdown bundle."""

    REC_DIR_RE = re.compile(r"^\d{8}(?:-\d{4})?-.+")
    META_VER_RE = re.compile(r"^meta_v(\d+)\.md$", re.IGNORECASE)
    LAYER_B_VER_RE = re.compile(
        r"^(?:details|actions)_v(\d+)\.md$", re.IGNORECASE
    )
    CONTEXT_MD_FILENAME: str = "context.md"
    ANALYSIS_MD_FILENAME: str = "analysis.md"
    SUMMARY_MD_FILENAME: str = "summary.md"
    DETAILS_MD_FILENAME: str = "details.md"
    ACTIONS_MD_FILENAME: str = "actions.md"
    LEGACY_EXEC_SUMMARY_MD_FILENAME: str = "executive_summary.md"
    LEGACY_ACTION_ITEMS_MD_FILENAME: str = "action_items.md"
    META_MD_FILENAME: str = "meta.md"

    @staticmethod
    def _readRegularMarkdown(path: Path) -> str:
        if not path.is_file() or path.is_symlink():
            return ""
        try:
            if path.stat().st_size <= 0:
                return ""
            return path.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            return ""

    @staticmethod
    def _isLegacyLayerASummary(
        markdown_text: str, analysis_text: str = ""
    ) -> bool:
        if not markdown_text:
            return False
        if "[RECORDS_JSONL]" in markdown_text:
            return True
        if analysis_text:
            return markdown_text.strip() == analysis_text.strip()
        top = "\n".join(markdown_text.splitlines()[:40]).lower()
        return "layer_a_epoch" in top and "project_version" not in top

    @classmethod
    def _findHighestMetaVersion(
        cls, rec_dir: Path, max_version: Optional[int] = None
    ) -> Optional[int]:
        vers: List[int] = []
        for entry in rec_dir.iterdir():
            if not entry.is_file():
                continue
            match = cls.META_VER_RE.match(entry.name)
            if match and entry.stat().st_size > 0:
                ver = int(match.group(1))
                if max_version is None or ver <= max_version:
                    vers.append(ver)
        return max(vers) if vers else None

    @classmethod
    def _readOptionalContextSection(cls, rec_dir: Path) -> Tuple[str, bool]:
        ctx_p = rec_dir / cls.CONTEXT_MD_FILENAME
        if not ctx_p.is_file() or ctx_p.is_symlink():
            return "", False
        txt = (
            ctx_p.read_text(encoding="utf-8", errors="replace")
            .replace("\x60", "")
            .strip()
        )
        if not txt:
            return "", False
        return f"# Authoritative User-Provided Context (context.md)\n\n{txt}", True

    @classmethod
    def _hasSynthesisFiles(cls, directory: Path) -> bool:
        if not directory.is_dir():
            return False
        sm = core.SymlinkMaintainer
        if sm.resolveActiveLayerBPath(directory) is not None:
            return True
        if sm.findHighestCompleteVersion(directory) is not None:
            return True
        if cls._findHighestMetaVersion(directory) is not None:
            return True
        return any(
            (directory / fname).is_file()
            for fname in (
                cls.ANALYSIS_MD_FILENAME,
                cls.SUMMARY_MD_FILENAME,
                cls.DETAILS_MD_FILENAME,
                cls.ACTIONS_MD_FILENAME,
                cls.LEGACY_EXEC_SUMMARY_MD_FILENAME,
                cls.LEGACY_ACTION_ITEMS_MD_FILENAME,
                cls.META_MD_FILENAME,
            )
        )

    @classmethod
    def _selectVersionedFallback(
        cls,
        rec_dir: Path,
        max_version: Optional[int],
        unver_sum_txt: str,
        sum_ver: Optional[int],
        ana_txt: str,
    ) -> Optional[Tuple[List[Tuple[str, str]], Optional[int]]]:
        sm = core.SymlinkMaintainer
        best_ver = sm.findHighestCompleteVersion(
            rec_dir, max_version=max_version
        )
        if best_ver is None:
            cand_vers: List[int] = []
            for p in rec_dir.iterdir():
                if not p.is_file():
                    continue
                match = cls.LAYER_B_VER_RE.match(p.name)
                if match and p.stat().st_size > 0 and (unver_sum_txt or ana_txt):
                    ver = int(match.group(1))
                    if max_version is None or ver <= int(max_version):
                        cand_vers.append(ver)
            best_ver = max(cand_vers) if cand_vers else None
        if best_ver is None:
            return None

        parts: List[Tuple[str, str]] = []
        ver_sum_p = rec_dir / f"summary_v{best_ver}.md"
        sum_allowed = (
            bool(unver_sum_txt)
            and (
                max_version is None
                or sum_ver is None
                or sum_ver <= int(max_version)
            )
            and not (
                ana_txt
                and cls._isLegacyLayerASummary(unver_sum_txt, ana_txt)
            )
        )
        if sum_allowed:
            parts.append((cls.SUMMARY_MD_FILENAME, unver_sum_txt))
        elif ver_sum_p.is_file():
            v_txt = ver_sum_p.read_text(
                encoding="utf-8", errors="replace"
            ).strip()
            if v_txt:
                parts.append((ver_sum_p.name, v_txt))
        elif ana_txt:
            parts.append((cls.ANALYSIS_MD_FILENAME, ana_txt))

        lb_p = sm.resolveLayerBPath(rec_dir, best_ver)
        if lb_p is not None and lb_p.is_file():
            lb_txt = lb_p.read_text(encoding="utf-8", errors="replace").strip()
            if lb_txt:
                parts.append((lb_p.name, lb_txt))
        if ana_txt and all(
            name != cls.ANALYSIS_MD_FILENAME for name, _ in parts
        ):
            parts.append((cls.ANALYSIS_MD_FILENAME, ana_txt))
        return (parts, best_ver) if parts else None

    @classmethod
    def _selectPrimarySynthesis(
        cls, rec_dir: Path, max_version: Optional[int] = None
    ) -> Optional[Tuple[List[Tuple[str, str]], Optional[int]]]:
        sm = core.SymlinkMaintainer
        unver_sum_txt = cls._readRegularMarkdown(
            rec_dir / cls.SUMMARY_MD_FILENAME
        )
        det_txt = cls._readRegularMarkdown(rec_dir / cls.DETAILS_MD_FILENAME)
        ana_txt = cls._readRegularMarkdown(rec_dir / cls.ANALYSIS_MD_FILENAME)
        sum_ver = (
            sm.parseLayerBVersion(unver_sum_txt) if unver_sum_txt else None
        )
        det_ver = sm.parseLayerBVersion(det_txt) if det_txt else None

        def _allow_sum() -> bool:
            return (
                bool(unver_sum_txt)
                and not cls._isLegacyLayerASummary(unver_sum_txt, ana_txt)
                and (
                    max_version is None
                    or sum_ver is None
                    or sum_ver <= int(max_version)
                )
            )

        if det_txt and (
            max_version is None
            or (det_ver is not None and det_ver <= int(max_version))
        ):
            parts: List[Tuple[str, str]] = []
            if _allow_sum():
                parts.append((cls.SUMMARY_MD_FILENAME, unver_sum_txt))
            parts.append((cls.DETAILS_MD_FILENAME, det_txt))
            if ana_txt:
                parts.append((cls.ANALYSIS_MD_FILENAME, ana_txt))
            return (parts, det_ver if det_ver is not None else sum_ver)

        ver_sel = cls._selectVersionedFallback(
            rec_dir, max_version, unver_sum_txt, sum_ver, ana_txt
        )
        if ver_sel is not None:
            return ver_sel

        if max_version is not None and det_txt and det_ver is None:
            parts = []
            if _allow_sum():
                parts.append((cls.SUMMARY_MD_FILENAME, unver_sum_txt))
            parts.append((cls.DETAILS_MD_FILENAME, det_txt))
            if ana_txt:
                parts.append((cls.ANALYSIS_MD_FILENAME, ana_txt))
            return (parts, None)

        if ana_txt and not det_txt:
            parts = []
            if _allow_sum():
                parts.append((cls.SUMMARY_MD_FILENAME, unver_sum_txt))
            parts.append((cls.ANALYSIS_MD_FILENAME, ana_txt))
            eff_v = sum_ver if parts[0][0] == cls.SUMMARY_MD_FILENAME else None
            return (parts, eff_v)
        return None

    @classmethod
    def _inspectLegacyFallback(
        cls,
        rec_dir: Path,
        entries: Dict[str, Tuple[str, str, bytes]],
        ctx_section: str,
        has_ctx: bool,
        max_version: Optional[int],
    ) -> None:
        sm = core.SymlinkMaintainer
        meta_ver = cls._findHighestMetaVersion(
            rec_dir, max_version=max_version
        )
        if meta_ver is not None:
            m_path = rec_dir / f"meta_v{meta_ver}.md"
            meta_txt = m_path.read_text(
                encoding="utf-8", errors="replace"
            ).strip()
            joined = "\n\n---\n\n".join(
                p for p in (ctx_section, meta_txt) if p
            ).encode("utf-8")
            lbl = (
                f"{rec_dir}/{{context.md, {m_path.name}}} [v{meta_ver}]"
                if has_ctx
                else f"{m_path} [v{meta_ver}]"
            )
            entries[str(rec_dir)] = (rec_dir.name, lbl, joined)
            return

        det_over_cap = False
        if max_version is not None:
            det_raw = cls._readRegularMarkdown(
                rec_dir / cls.DETAILS_MD_FILENAME
            )
            det_v = sm.parseLayerBVersion(det_raw) if det_raw else None
            det_over_cap = det_v is not None and det_v > int(max_version)

        for s_name, a_name in (
            (cls.SUMMARY_MD_FILENAME, cls.ACTIONS_MD_FILENAME),
            (
                cls.LEGACY_EXEC_SUMMARY_MD_FILENAME,
                cls.LEGACY_ACTION_ITEMS_MD_FILENAME,
            ),
        ):
            sp_txt = cls._readRegularMarkdown(rec_dir / s_name)
            if (
                sp_txt
                and s_name == cls.SUMMARY_MD_FILENAME
                and max_version is not None
            ):
                sp_ver = sm.parseLayerBVersion(sp_txt)
                if (
                    sp_ver is not None and sp_ver > int(max_version)
                ) or det_over_cap:
                    sp_txt = ""
            ap_txt = cls._readRegularMarkdown(rec_dir / a_name)
            if sp_txt or ap_txt:
                parts: List[str] = [ctx_section] if has_ctx else []
                labels: List[str] = [cls.CONTEXT_MD_FILENAME] if has_ctx else []
                if sp_txt:
                    parts.append(sp_txt)
                    labels.append(s_name)
                if ap_txt:
                    parts.append(ap_txt)
                    labels.append(a_name)
                joined = "\n\n---\n\n".join(p for p in parts if p).encode(
                    "utf-8"
                )
                if joined:
                    entries[str(rec_dir)] = (
                        rec_dir.name,
                        f"{rec_dir}/{{{', '.join(labels)}}}",
                        joined,
                    )
                return

        meta_p = rec_dir / cls.META_MD_FILENAME
        if meta_p.is_file():
            meta_txt = meta_p.read_text(
                encoding="utf-8", errors="replace"
            ).strip()
            joined = "\n\n---\n\n".join(
                p for p in (ctx_section, meta_txt) if p
            ).encode("utf-8")
            entries[str(rec_dir)] = (rec_dir.name, str(meta_p), joined)

    @classmethod
    def inspectRecordingDir(
        cls,
        rec_dir: Path,
        entries: Dict[str, Tuple[str, str, bytes]],
        max_version: Optional[int] = None,
    ) -> None:
        """Inspect an item directory and select synthesis <= max_version."""
        core.SymlinkMaintainer.syncItemSymlink(rec_dir, dry_run=False)
        ctx_section, has_ctx = cls._readOptionalContextSection(rec_dir)

        selected = cls._selectPrimarySynthesis(
            rec_dir, max_version=max_version
        )
        if selected is not None:
            part_pairs, ver_tag = selected
            src_names = ([cls.CONTEXT_MD_FILENAME] if has_ctx else []) + [
                name for name, txt in part_pairs if name and txt
            ]
            body_blocks = ([ctx_section] if has_ctx else []) + [
                txt for _name, txt in part_pairs if txt
            ]
            joined = "\n\n---\n\n".join(p for p in body_blocks if p).encode(
                "utf-8"
            )
            if joined:
                ver_suffix = f" [v{ver_tag}]" if ver_tag is not None else ""
                entries[str(rec_dir)] = (
                    rec_dir.name,
                    f"{rec_dir}/{{{', '.join(src_names)}}}{ver_suffix}",
                    joined,
                )
            return

        cls._inspectLegacyFallback(
            rec_dir, entries, ctx_section, has_ctx, max_version
        )

    @classmethod
    def collectMeetingEntries(
        cls,
        inputs: Sequence[str | Path],
        max_version: Optional[int] = None,
    ) -> List[Tuple[str, str, bytes]]:
        """Return sorted (dir_name, source_label, combined_utf8_bytes) items."""
        entries: Dict[str, Tuple[str, str, bytes]] = {}
        for raw in inputs:
            path = Path(raw).expanduser().resolve()
            if not path.exists():
                continue
            if path.is_file():
                cls.inspectRecordingDir(
                    path.parent, entries, max_version=max_version
                )
            elif path.is_dir():
                if cls._hasSynthesisFiles(path):
                    cls.inspectRecordingDir(
                        path, entries, max_version=max_version
                    )
                else:
                    meetings_sub = path / "meetings"
                    scan_root = (
                        meetings_sub if meetings_sub.is_dir() else path
                    )
                    for child in sorted(scan_root.iterdir()):
                        if child.is_dir() and not child.name.startswith(
                            (".", "_")
                        ):
                            cls.inspectRecordingDir(
                                child, entries, max_version=max_version
                            )
        return sorted(entries.values(), key=lambda item: item[0])

    @staticmethod
    def renderBundleMarkdown(
        meetings: Sequence[Tuple[str, str, bytes]],
        heading_title: str = "RECORDED MEETINGS & TRANSCRIPT SYNTHESIS BUNDLE",
        item_label: str = "Meeting",
    ) -> Tuple[str, int]:
        """Render bundled Markdown string and return (text, total_raw_bytes)."""
        total = len(meetings)
        total_raw_bytes = 0
        upper_item = item_label.upper()
        plural_item = f"{item_label}s"
        out_lines: List[str] = [
            f"# {heading_title}",
            "",
            f"* **Total {plural_item} Bundled:** {total}",
            "",
            f"## INDEX OF BUNDLED {plural_item.upper()}",
            "",
            f"| {item_label} # | Item Directory | Source Files | Raw Bytes | SHA-256 |",
            "| :--- | :--- | :--- | ---: | :--- |",
        ]

        payloads: List[Tuple[int, str, str, int, str, str]] = []
        for idx, (dir_name, src_label, raw_bytes) in enumerate(meetings, 1):
            b_len = len(raw_bytes)
            total_raw_bytes += b_len
            sha_short = hashlib.sha256(raw_bytes).hexdigest()[:12]
            text = raw_bytes.decode("utf-8", errors="replace").rstrip()
            out_lines.append(
                f"| **{item_label} {idx} of {total}** | `{dir_name}` |"
                f" `{src_label}` | {b_len:,} | `{sha_short}` |"
            )
            payloads.append((idx, dir_name, src_label, b_len, sha_short, text))

        out_lines.extend(["", "---", ""])
        for idx, dir_name, src_label, b_len, sha_short, text in payloads:
            out_lines.extend(
                [
                    f"[{upper_item}-{idx}-OF-{total}-START | DIR: {dir_name} |"
                    f" BYTES: {b_len} | SHA256: {sha_short}]",
                    f"# {upper_item} {idx} OF {total}: `{dir_name}`",
                    f"* **Source:** `{src_label}` ({b_len:,} bytes,"
                    f" SHA-256 `{sha_short}`)",
                    "",
                    text,
                    "",
                    f"[{upper_item}-{idx}-OF-{total}-END | DIR: {dir_name}]",
                    "",
                    "---",
                    "",
                ]
            )

        out_lines.append(
            f"[BUNDLE-CANARY: INTACT | {plural_item.upper()}: {total} |"
            f" RAW-BYTES: {total_raw_bytes}]"
        )
        return "\n".join(out_lines) + "\n", total_raw_bytes

    @classmethod
    def bundleToFile(
        cls,
        inputs: Sequence[str | Path],
        output_path: Path,
        max_version: Optional[int] = None,
        heading_title: str = "RECORDED MEETINGS & TRANSCRIPT SYNTHESIS BUNDLE",
        item_label: str = "Meeting",
    ) -> Tuple[int, int, Path]:
        """Collect items, write bundled Markdown atomically, and return stats."""
        meetings = cls.collectMeetingEntries(inputs, max_version=max_version)
        if not meetings:
            raise FileNotFoundError(
                "No details.md, analysis.md, details_v<N>.md,"
                " actions_v<N>.md, summary.md, or meta.md files found."
            )
        final_output, total_raw_bytes = cls.renderBundleMarkdown(
            meetings, heading_title=heading_title, item_label=item_label
        )
        resolved_out = Path(output_path).expanduser().resolve()
        workspace.AtomicFileWriter.write_text_atomic(resolved_out, final_output)
        return len(meetings), total_raw_bytes, resolved_out

    # Compatibility alias for inspectRecordingDir until CLEAN-SHIMS.
    inspect_recording_dir = inspectRecordingDir
    # Compatibility alias for collectMeetingEntries until CLEAN-SHIMS.
    collect_meeting_entries = collectMeetingEntries
    # Compatibility alias for renderBundleMarkdown until CLEAN-SHIMS.
    render_bundle_markdown = renderBundleMarkdown
    # Compatibility alias for bundleToFile until CLEAN-SHIMS.
    bundle_to_file = bundleToFile
