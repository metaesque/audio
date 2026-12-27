"""Retirement cleaner for legacy audiox MV3 packaging, shims, and backups."""

from pathlib import Path
from typing import Any, Dict, List, Tuple


class LegacyArtifactRetirer:
    """Removes retired MV3 artifacts, top-level shims, and .bak clutter."""

    SKIP_DIR_NAMES = frozenset(
        {"_legacy_archive", "legacy", "old", ".git", "__pycache__"}
    )
    ACTIVE_JS_LIB_REL_DIR: str = "lib/javascript/mxy/audio"
    VENDORED_COMMON_JS_REL_DIR: str = "lib/javascript/mxy/core"
    RETIRED_EXT_REL_DIRS = ("ext", VENDORED_COMMON_JS_REL_DIR)
    RETIRED_EXT_REL_FILES = (
        "manifest.json",
        "manifest.json.bak",
        "package.json",
        "package.json.bak",
    )

    @classmethod
    def hasActiveJsModules(cls, audiox_project_root: Path) -> bool:
        """Return True when active ES6 modules remain under wmc/audiox."""
        js_dir = Path(audiox_project_root) / cls.ACTIVE_JS_LIB_REL_DIR
        if not js_dir.is_dir():
            return False
        return any(
            entry.is_file() and entry.suffix == ".js"
            for entry in js_dir.iterdir()
        )

    @staticmethod
    def removePathTree(
        target: Path, dry_run: bool = False
    ) -> Tuple[int, int, int]:
        """Remove a file or directory tree bottom-up without rmtree."""
        if not target.exists() and not target.is_symlink():
            return 0, 0, 0
        if target.is_file() or target.is_symlink():
            sz = target.lstat().st_size if not target.is_symlink() else 0
            if not dry_run:
                target.unlink(missing_ok=True)
            return 1, 0, sz
        files_cnt, dirs_cnt, total_bytes = 0, 0, 0
        all_entries = sorted(
            target.rglob("*"), key=lambda p: len(p.parts), reverse=True
        )
        for entry in all_entries:
            if entry.is_file() or entry.is_symlink():
                sz = entry.lstat().st_size if not entry.is_symlink() else 0
                if not dry_run:
                    entry.unlink(missing_ok=True)
                files_cnt += 1
                total_bytes += sz
            elif entry.is_dir():
                if not dry_run:
                    entry.rmdir()
                dirs_cnt += 1
        if not dry_run:
            target.rmdir()
        return files_cnt, dirs_cnt + 1, total_bytes

    @classmethod
    def _collectShimCandidates(cls, proj_root: Path) -> List[Path]:
        """Collect top-level Python shims, shim tests, and .bak files."""
        candidates: List[Path] = []
        lib_top = proj_root / "lib" / "python" / "mxy" / "audio"
        if lib_top.is_dir():
            for entry in sorted(lib_top.iterdir(), key=lambda p: p.name):
                if (
                    entry.is_file()
                    and entry.suffix == ".py"
                    and entry.name != "__init__.py"
                ):
                    candidates.append(entry)
        tests_top = proj_root / "tests" / "python" / "mxy" / "audio"
        if tests_top.is_dir():
            for entry in sorted(tests_top.iterdir(), key=lambda p: p.name):
                if entry.is_file() and (
                    (entry.name.startswith("Test") and entry.suffix == ".py")
                    or entry.name == "__init__.py"
                ):
                    candidates.append(entry)
        for bak in sorted(proj_root.rglob("*.bak"), key=lambda p: p.as_posix()):
            if any(part in cls.SKIP_DIR_NAMES for part in bak.parts):
                continue
            if bak.is_file() or bak.is_symlink():
                candidates.append(bak)
        return candidates

    @classmethod
    def retireLegacyExtension(
        cls,
        audiox_project_root: Path,
        dry_run: bool = False,
        force: bool = False,
    ) -> Dict[str, Any]:
        """Remove retired MV3 ext/, manifests, and unreferenced common JS."""
        proj_root = Path(audiox_project_root).expanduser().resolve()
        projects_root = proj_root.parent
        removed_rels: List[str] = []
        files_removed = 0
        dirs_removed = 0
        reclaimed_bytes = 0
        active_js = cls.hasActiveJsModules(proj_root)
        skipped_vendor = False

        for rel_dir in cls.RETIRED_EXT_REL_DIRS:
            cand_dir = proj_root / rel_dir
            if not cand_dir.exists() and not cand_dir.is_symlink():
                continue
            if (
                rel_dir == cls.VENDORED_COMMON_JS_REL_DIR
                and active_js
                and not force
            ):
                skipped_vendor = True
                continue
            f_cnt, d_cnt, b_cnt = cls.removePathTree(cand_dir, dry_run=dry_run)
            files_removed += f_cnt
            dirs_removed += d_cnt
            reclaimed_bytes += b_cnt
            removed_rels.append(cand_dir.relative_to(projects_root).as_posix())

        for rel_file in cls.RETIRED_EXT_REL_FILES:
            cand_file = proj_root / rel_file
            if cand_file.is_file() or cand_file.is_symlink():
                f_cnt, _, b_cnt = cls.removePathTree(cand_file, dry_run=dry_run)
                files_removed += f_cnt
                reclaimed_bytes += b_cnt
                removed_rels.append(
                    cand_file.relative_to(projects_root).as_posix()
                )

        if not dry_run:
            for parent_rel in ("lib/javascript/mxy", "lib/javascript"):
                p_dir = proj_root / parent_rel
                if p_dir.is_dir() and not any(p_dir.iterdir()):
                    p_dir.rmdir()
                    dirs_removed += 1

        return {
            "dry_run": bool(dry_run),
            "project_root": proj_root,
            "removed_rel_paths": removed_rels,
            "removed_files_count": files_removed,
            "removed_dirs_count": dirs_removed,
            "reclaimed_bytes": reclaimed_bytes,
            "skipped_active_js_vendor": skipped_vendor,
        }

    @classmethod
    def retireTopLevelShims(
        cls, audiox_project_root: Path, dry_run: bool = False
    ) -> Dict[str, Any]:
        """Remove retired top-level mxy.audio shims, shim tests, and *.bak."""
        proj_root = Path(audiox_project_root).expanduser().resolve()
        projects_root = proj_root.parent
        candidates = cls._collectShimCandidates(proj_root)

        seen: set[Path] = set()
        removed_rels: List[str] = []
        files_removed = 0
        reclaimed_bytes = 0
        for cand in candidates:
            if cand in seen:
                continue
            seen.add(cand)
            f_cnt, _, b_cnt = cls.removePathTree(cand, dry_run=dry_run)
            files_removed += f_cnt
            reclaimed_bytes += b_cnt
            try:
                rel = cand.relative_to(projects_root).as_posix()
            except ValueError:
                rel = cand.as_posix()
            removed_rels.append(rel)

        return {
            "dry_run": bool(dry_run),
            "project_root": proj_root,
            "removed_rel_paths": removed_rels,
            "removed_files_count": files_removed,
            "reclaimed_bytes": reclaimed_bytes,
        }
