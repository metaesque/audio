"""Relative POSIX symlink and regular-file guard helpers for audiox."""

import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple


class SymlinkMaintainer:
    """Resolves active Layer-B paths and maintains legacy audiox symlinks."""

    CONVERSATION_SYMLINK_NAME: str = "conversation.md"
    SUMMARY_MD_NAME: str = "summary.md"
    DETAILS_MD_NAME: str = "details.md"
    ACTIONS_MD_NAME: str = "actions.md"
    HEADER_SCAN_LINES: int = 40
    CONVERSATION_VER_RE = re.compile(
        r"^conversation_v(\d+)\.md$", re.IGNORECASE
    )
    SUMMARY_VER_RE = re.compile(r"^summary_v(\d+)\.md$", re.IGNORECASE)
    DETAILS_VER_RE = re.compile(r"^details_v(\d+)\.md$", re.IGNORECASE)
    ACTIONS_VER_RE = re.compile(r"^actions_v(\d+)\.md$", re.IGNORECASE)
    PROJECT_VERSION_LINE_RE = re.compile(
        r"project_version[\s*_\x60]*[:=][\s*_\x60]*(\d+)",
        re.IGNORECASE,
    )
    ROLLUP_ACTIONS_VER_RE = re.compile(
        r"^((?:details|actions)-[A-Za-z0-9_-]+?)_v(\d+)\.md$",
        re.IGNORECASE,
    )

    @classmethod
    def parseLayerBVersion(cls, markdown_text: str) -> Optional[int]:
        """Extract integer project_version from top 40 lines of details.md."""
        lines = (
            str(markdown_text or "")
            .replace("\r\n", "\n")
            .split("\n")[: cls.HEADER_SCAN_LINES]
        )
        for raw_line in lines:
            match = cls.PROJECT_VERSION_LINE_RE.search(raw_line)
            if match:
                val = int(match.group(1))
                if val > 0:
                    return val
        return None

    @classmethod
    def listConversationVersions(cls, item_dir: Path) -> List[int]:
        """Return sorted integer versions K for conversation_v<K>.md files."""
        resolved = Path(item_dir).expanduser().resolve()
        if not resolved.is_dir():
            return []
        versions: List[int] = []
        for entry in resolved.iterdir():
            if entry.is_symlink() or not entry.is_file():
                continue
            m = cls.CONVERSATION_VER_RE.match(entry.name)
            if m and entry.stat().st_size > 0:
                versions.append(int(m.group(1)))
        return sorted(set(versions))

    @classmethod
    def resolveLayerBPath(
        cls, item_dir: Path, version: Optional[int] = None
    ) -> Optional[Path]:
        """Return unversioned details.md or versioned details_vK/actions_vK."""
        resolved = Path(item_dir).expanduser().resolve()
        if version is None:
            return cls.resolveActiveLayerBPath(resolved)
        ver_int = int(version)
        unver = resolved / cls.DETAILS_MD_NAME
        if (
            unver.is_file()
            and not unver.is_symlink()
            and unver.stat().st_size > 0
        ):
            hdr_ver = cls.parseLayerBVersion(
                unver.read_text(encoding="utf-8", errors="replace")
            )
            if hdr_ver == ver_int:
                return unver
        for cand_name in (f"details_v{ver_int}.md", f"actions_v{ver_int}.md"):
            cand = resolved / cand_name
            if (
                cand.is_file()
                and not cand.is_symlink()
                and cand.stat().st_size > 0
            ):
                return cand
        return None

    @classmethod
    def resolveActiveLayerBPath(
        cls, item_dir: Path, max_version: Optional[int] = None
    ) -> Optional[Path]:
        """Prefer unversioned details.md, falling back to newest _vN file."""
        resolved = Path(item_dir).expanduser().resolve()
        if not resolved.is_dir():
            return None
        unver_det = resolved / cls.DETAILS_MD_NAME
        if (
            unver_det.is_file()
            and not unver_det.is_symlink()
            and unver_det.stat().st_size > 0
        ):
            if max_version is None:
                return unver_det
            hdr_ver = cls.parseLayerBVersion(
                unver_det.read_text(encoding="utf-8", errors="replace")
            )
            if hdr_ver is None or hdr_ver <= int(max_version):
                return unver_det

        best_ver: Optional[int] = None
        best_path: Optional[Path] = None
        best_is_details = False
        for entry in resolved.iterdir():
            if (
                entry.is_symlink()
                or not entry.is_file()
                or entry.stat().st_size <= 0
            ):
                continue
            m_det = cls.DETAILS_VER_RE.match(entry.name)
            m_act = None if m_det else cls.ACTIONS_VER_RE.match(entry.name)
            if not m_det and not m_act:
                continue
            ver = int((m_det or m_act).group(1))  # type: ignore[union-attr]
            if max_version is not None and ver > int(max_version):
                continue
            is_det = m_det is not None
            if (
                best_ver is None
                or ver > best_ver
                or (ver == best_ver and is_det and not best_is_details)
            ):
                best_ver = ver
                best_path = entry
                best_is_details = is_det
        if best_path is not None:
            return best_path

        unver_act = resolved / cls.ACTIONS_MD_NAME
        if (
            unver_act.is_file()
            and not unver_act.is_symlink()
            and unver_act.stat().st_size > 0
        ):
            return unver_act
        return None

    @classmethod
    def findHighestCompleteVersion(
        cls, item_dir: Path, max_version: Optional[int] = None
    ) -> Optional[int]:
        """Return highest version K (<= max_version) having summary + dossier."""
        resolved = Path(item_dir).expanduser().resolve()
        if not resolved.is_dir():
            return None
        unver_sum = resolved / cls.SUMMARY_MD_NAME
        has_unver_sum = (
            unver_sum.is_file()
            and not unver_sum.is_symlink()
            and unver_sum.stat().st_size > 0
        )
        sum_vers: set[int] = set()
        layer_b_vers: set[int] = set()
        unver_det = resolved / cls.DETAILS_MD_NAME
        if (
            unver_det.is_file()
            and not unver_det.is_symlink()
            and unver_det.stat().st_size > 0
        ):
            hdr_ver = cls.parseLayerBVersion(
                unver_det.read_text(encoding="utf-8", errors="replace")
            )
            if hdr_ver is not None:
                layer_b_vers.add(hdr_ver)
        for entry in resolved.iterdir():
            if not entry.is_file():
                continue
            ms = cls.SUMMARY_VER_RE.match(entry.name)
            if ms and entry.stat().st_size > 0:
                sum_vers.add(int(ms.group(1)))
            md = cls.DETAILS_VER_RE.match(entry.name)
            if md and entry.stat().st_size > 0:
                layer_b_vers.add(int(md.group(1)))
            ma = cls.ACTIONS_VER_RE.match(entry.name)
            if ma and entry.stat().st_size > 0:
                layer_b_vers.add(int(ma.group(1)))
        common = (
            layer_b_vers if has_unver_sum else (sum_vers & layer_b_vers)
        )
        if max_version is not None:
            common = {v for v in common if v <= max_version}
        return max(common) if common else None

    @classmethod
    def _atomicPointSymlink(
        cls, directory: Path, link_name: str, target_name: str
    ) -> bool:
        """Atomically point directory/link_name to target_name if changed."""
        link_path = directory / link_name
        if link_path.is_symlink() and os.readlink(link_path) == target_name:
            return False
        tmp_link = directory / f".{link_name}.tmp_link"
        if tmp_link.exists() or tmp_link.is_symlink():
            tmp_link.unlink()
        os.symlink(target_name, tmp_link)
        os.replace(tmp_link, link_path)
        return True

    @classmethod
    def syncItemSymlink(
        cls,
        item_dir: Path,
        dry_run: bool = False,
        replace_regular_file: bool = False,
    ) -> Dict[str, Any]:
        """Maintain legacy conversation.md symlink without clobbering files."""
        resolved = Path(item_dir).expanduser().resolve()
        link_path = resolved / cls.CONVERSATION_SYMLINK_NAME
        unver_det = resolved / cls.DETAILS_MD_NAME
        has_modern_details = (
            unver_det.is_file()
            and not unver_det.is_symlink()
            and unver_det.stat().st_size > 0
        )
        if (
            has_modern_details
            and link_path.is_file()
            and not link_path.is_symlink()
        ):
            return {
                "item_dir": resolved,
                "updated": False,
                "target": cls.CONVERSATION_SYMLINK_NAME,
                "reason": "regular_conversation_preserved",
            }

        versions = cls.listConversationVersions(resolved)
        if not versions:
            return {
                "item_dir": resolved,
                "updated": False,
                "target": None,
                "reason": "no_versioned_conversation",
            }

        newest_ver = versions[-1]
        target_name = f"conversation_v{newest_ver}.md"
        if link_path.is_symlink():
            if os.readlink(link_path) == target_name:
                return {
                    "item_dir": resolved,
                    "updated": False,
                    "target": target_name,
                    "reason": "already_current",
                }
        elif link_path.exists():
            if not replace_regular_file:
                target_bytes = (resolved / target_name).read_bytes()
                reason = (
                    "regular_file_differs"
                    if link_path.read_bytes() != target_bytes
                    else "regular_file_preserved"
                )
                return {
                    "item_dir": resolved,
                    "updated": False,
                    "target": target_name,
                    "reason": reason,
                }

        if not dry_run:
            cls._atomicPointSymlink(
                resolved, cls.CONVERSATION_SYMLINK_NAME, target_name
            )
        return {
            "item_dir": resolved,
            "updated": True,
            "target": target_name,
            "reason": "linked",
        }

    @classmethod
    def syncRollupSymlinks(
        cls, directory: Path, dry_run: bool = False
    ) -> List[Dict[str, Any]]:
        """Maintain legacy rollup symlinks while preserving regular files."""
        resolved = Path(directory).expanduser().resolve()
        if not resolved.is_dir():
            return []

        by_stem: Dict[str, List[Tuple[int, str]]] = {}
        for entry in resolved.iterdir():
            if entry.is_symlink() or not entry.is_file():
                continue
            m = cls.ROLLUP_ACTIONS_VER_RE.match(entry.name)
            if m and entry.stat().st_size > 0:
                by_stem.setdefault(m.group(1), []).append(
                    (int(m.group(2)), entry.name)
                )

        updates: List[Dict[str, Any]] = []
        for stem, pairs in sorted(by_stem.items()):
            pairs.sort(key=lambda x: x[0])
            _, newest_file = pairs[-1]
            link_name = f"{stem}.md"
            link_p = resolved / link_name
            if link_p.exists() and not link_p.is_symlink():
                updates.append(
                    {
                        "link": link_name,
                        "target": link_name,
                        "updated": False,
                        "reason": "regular_file_preserved",
                    }
                )
                continue
            already = (
                link_p.is_symlink() and os.readlink(link_p) == newest_file
            )
            if not already and not dry_run:
                cls._atomicPointSymlink(resolved, link_name, newest_file)
            updates.append(
                {
                    "link": link_name,
                    "target": newest_file,
                    "updated": not already,
                }
            )
        return updates

    @classmethod
    def syncTree(
        cls, roots: Sequence[str | Path], dry_run: bool = False
    ) -> Dict[str, Any]:
        """Recursively sync legacy symlinks across roots safely."""
        updated_count = 0
        inspected_count = 0
        rollup_links_updated = 0
        details: List[Dict[str, Any]] = []
        visited: set[str] = set()

        for raw in roots:
            base = Path(raw).expanduser().resolve()
            if not base.exists():
                continue
            candidates = [base]
            if base.is_dir():
                for child in sorted(base.iterdir(), key=lambda p: p.name):
                    if child.is_dir() and not child.name.startswith((".", "_")):
                        candidates.append(child)
                        for sub in sorted(
                            child.iterdir(), key=lambda p: p.name
                        ):
                            if sub.is_dir() and not sub.name.startswith(
                                (".", "_")
                            ):
                                candidates.append(sub)
            for cand in candidates:
                key = str(cand)
                if key in visited or not cand.is_dir():
                    continue
                visited.add(key)
                for r_up in cls.syncRollupSymlinks(cand, dry_run=dry_run):
                    if r_up["updated"]:
                        rollup_links_updated += 1
                if cls.listConversationVersions(cand):
                    inspected_count += 1
                    res = cls.syncItemSymlink(
                        cand, dry_run=dry_run, replace_regular_file=False
                    )
                    details.append(res)
                    if res["updated"]:
                        updated_count += 1

        return {
            "dry_run": dry_run,
            "inspected_count": inspected_count,
            "updated_count": updated_count,
            "rollup_links_updated": rollup_links_updated,
            "details": details,
        }

    # Compatibility alias for parseLayerBVersion until CLEAN-SHIMS.
    parse_layer_b_version = parseLayerBVersion
    # Compatibility alias for listConversationVersions until CLEAN-SHIMS.
    list_conversation_versions = listConversationVersions
    # Compatibility alias for resolveLayerBPath until CLEAN-SHIMS.
    resolve_layer_b_path = resolveLayerBPath
    # Compatibility alias for resolveActiveLayerBPath until CLEAN-SHIMS.
    resolve_active_layer_b_path = resolveActiveLayerBPath
    # Compatibility alias for findHighestCompleteVersion until CLEAN-SHIMS.
    find_highest_complete_version = findHighestCompleteVersion
    # Compatibility alias for syncItemSymlink until CLEAN-SHIMS.
    sync_item_symlink = syncItemSymlink
    # Compatibility alias for syncRollupSymlinks until CLEAN-SHIMS.
    sync_rollup_symlinks = syncRollupSymlinks
    # Compatibility alias for syncTree until CLEAN-SHIMS.
    sync_tree = syncTree
