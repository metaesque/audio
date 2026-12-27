"""Context attachment spec normalization, pattern hydration, and resolution."""

from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_ENGINE_ROOT = Path(__file__).resolve().parents[5]
_COMMON_LIB = _ENGINE_ROOT.parent / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # BaseWorkspacePaths  # noqa: E402


class ContextAttachmentResolver:
    """Normalizes attachment specs and resolves primer/versioned context files."""

    @classmethod
    def normalizeAttachmentSpec(
        cls, raw_entry: Any
    ) -> Optional[Dict[str, Any]]:
        """Normalize a string or mapping contextAttachment into candidates."""
        if isinstance(raw_entry, str):
            clean = raw_entry.strip()
            if not clean:
                return None
            return {
                "id": "",
                "pattern": clean,
                "candidates": [clean],
                "required": False,
                "sameVersionOnly": False,
            }
        if not isinstance(raw_entry, Mapping):
            return None
        raw_cands = (
            raw_entry.get("candidates") or raw_entry.get("patterns") or []
        )
        cands: List[str] = []
        if isinstance(raw_cands, Sequence) and not isinstance(
            raw_cands, (str, bytes)
        ):
            for item in raw_cands:
                s = str(item or "").strip()
                if s and s not in cands:
                    cands.append(s)
        single = str(raw_entry.get("pattern") or "").strip()
        if single and single not in cands:
            cands.insert(0, single)
        if not cands:
            return None
        return {
            "id": str(raw_entry.get("id") or "").strip(),
            "pattern": cands[0],
            "candidates": cands,
            "required": bool(raw_entry.get("required")),
            "sameVersionOnly": bool(raw_entry.get("sameVersionOnly")),
        }

    @staticmethod
    def hydratePattern(
        pattern: str, version: int, project_name: str = ""
    ) -> str:
        """Substitute {VER} and {PROJECT} placeholders inside pattern."""
        out = str(pattern or "").replace("{VER}", str(max(1, int(version))))
        if project_name:
            out = out.replace("{PROJECT}", project_name)
        return out

    @staticmethod
    def toSafeUploadName(rel_path: str) -> str:
        """Convert a relative path into a Gemini-safe upload filename."""
        base = Path(str(rel_path or "")).name.strip() or "context.txt"
        low = base.lower()
        if (low.endswith(".json") or low.endswith(".dot")) and not low.endswith(
            ".txt"
        ):
            return f"{base}.txt"
        return base

    @classmethod
    def _readCandidateText(
        cls, data_dir: Path, audiox_dir: Path, rel_path: str
    ) -> Optional[Tuple[Path, str]]:
        """Read non-empty UTF-8 text from data_dir or audiox_dir safely."""
        base_paths = workspace.BaseWorkspacePaths
        if data_dir.is_dir():
            safe_d = base_paths.resolve_contained_path(data_dir, rel_path)
            if safe_d is not None and safe_d.is_file():
                txt = safe_d.read_text(encoding="utf-8", errors="replace")
                if txt.strip():
                    return safe_d, txt
        if audiox_dir.is_dir():
            stripped = re.sub(r"^audio(?:x)?/+", "", rel_path, flags=re.IGNORECASE)
            rels = [stripped, rel_path] if stripped != rel_path else [rel_path]
            for cand_rel in rels:
                safe_a = base_paths.resolve_contained_path(audiox_dir, cand_rel)
                if safe_a is not None and safe_a.is_file():
                    txt = safe_a.read_text(encoding="utf-8", errors="replace")
                    if txt.strip():
                        return safe_a, txt
        return None

    @classmethod
    def _expandVersionProbes(
        cls,
        ver_pats: Sequence[str],
        ver_num: int,
        proj: str,
        archive_dirs: Sequence[str],
    ) -> List[Tuple[str, int]]:
        """Expand versioned patterns across root and legacyArchiveDirs."""
        out: List[Tuple[str, int]] = []
        for pat in ver_pats:
            hyd = cls.hydratePattern(pat, ver_num, proj)
            out.append((hyd, ver_num))
            if "/" not in hyd:
                for arch in archive_dirs:
                    arch_dir = cls.hydratePattern(arch, ver_num, proj).strip("/")
                    out.append((f"{arch_dir}/{hyd}", ver_num))
        return out

    @classmethod
    def _buildCandidateProbes(
        cls,
        spec: Mapping[str, Any],
        ver_int: int,
        active_ver: int,
        proj: str,
        archive_dirs: Sequence[str],
        resolved_primary_ver: Optional[int],
    ) -> List[Tuple[str, int]]:
        """Order candidate (rel_path, version) probes across trees."""
        cands = [str(c) for c in (spec.get("candidates") or ()) if str(c).strip()]
        unver = [c for c in cands if "{VER}" not in c]
        ver_pats = [c for c in cands if "{VER}" in c]
        is_addendum = bool(spec.get("sameVersionOnly")) or any(
            "addendum" in c.lower() for c in cands
        )
        allow_prev = len(ver_pats) > 0 and ver_int > 1 and (
            not is_addendum
            or (
                not spec.get("sameVersionOnly")
                and resolved_primary_ver == ver_int - 1
            )
        )
        unver_probes = [
            (cls.hydratePattern(p, ver_int, proj), active_ver) for p in unver
        ]
        cur_probes = cls._expandVersionProbes(ver_pats, ver_int, proj, archive_dirs)
        prev_probes = (
            cls._expandVersionProbes(ver_pats, ver_int - 1, proj, archive_dirs)
            if allow_prev
            else []
        )
        if ver_int >= active_ver:
            raw_probes = unver_probes + cur_probes + prev_probes
        else:
            raw_probes = cur_probes + prev_probes + ([] if is_addendum else unver_probes)
        deduped: List[Tuple[str, int]] = []
        seen: set[str] = set()
        for rel_p, v_num in raw_probes:
            if rel_p not in seen:
                seen.add(rel_p)
                deduped.append((rel_p, v_num))
        return deduped

    @classmethod
    def _makeContextFileDict(cls, rel_p: str, text: str) -> Dict[str, str]:
        """Build uploadable text descriptor for a resolved context file."""
        safe = cls.toSafeUploadName(rel_p)
        mime = "text/markdown" if safe.endswith(".md") else "text/plain"
        return {
            "name": safe,
            "relPath": rel_p,
            "content": text,
            "encoding": "text",
            "mimeType": mime,
        }

    @classmethod
    def _collectMatchedAttachments(
        cls,
        cfg: Mapping[str, Any],
        data_dir: Path,
        ax_dir: Path,
        ver_int: int,
        active_ver: int,
        proj: str,
        primer_rel: str,
        primer_hit: Optional[Tuple[Path, str]],
    ) -> Tuple[List[Dict[str, str]], List[Path], List[str], List[str]]:
        """Probe configured contextAttachments and splice primer in slot 1."""
        files: List[Dict[str, str]] = []
        abs_paths: List[Path] = []
        resolved_paths: List[str] = []
        missing_required: List[str] = []
        seen_safe: set[str] = set()
        resolved_primary_ver: Optional[int] = None

        for spec in cfg["contextAttachments"]:
            probes = cls._buildCandidateProbes(
                spec,
                ver_int=ver_int,
                active_ver=active_ver,
                proj=proj,
                archive_dirs=cfg["legacyArchiveDirs"],
                resolved_primary_ver=resolved_primary_ver,
            )
            matched: Optional[Tuple[str, int, Path, str]] = None
            for cand_rel, cand_ver in probes:
                hit = cls._readCandidateText(data_dir, ax_dir, cand_rel)
                if hit is not None:
                    matched = (cand_rel, cand_ver, hit[0], hit[1])
                    break
            if matched is not None:
                chosen_rel, chosen_ver, abs_p, content = matched
                if resolved_primary_ver is None and spec["required"]:
                    resolved_primary_ver = chosen_ver
                f_obj = cls._makeContextFileDict(chosen_rel, content)
                if f_obj["name"] not in seen_safe:
                    seen_safe.add(f_obj["name"])
                    files.append(f_obj)
                    abs_paths.append(abs_p)
                    resolved_paths.append(chosen_rel)
            elif spec["required"]:
                missing_required.append(
                    cls.hydratePattern(spec["pattern"], ver_int, proj)
                )

        if primer_hit is not None:
            p_obj = cls._makeContextFileDict(primer_rel, primer_hit[1])
            if p_obj["name"] not in seen_safe:
                idx = 1 if files else 0
                seen_safe.add(p_obj["name"])
                files.insert(idx, p_obj)
                abs_paths.insert(idx, primer_hit[0])
                resolved_paths.insert(idx, primer_rel)
        return files, abs_paths, resolved_paths, missing_required

    @classmethod
    def resolveContextAttachments(
        cls,
        cfg: Mapping[str, Any],
        data_dir: Path,
        ax_dir: Path,
        proj: str,
        ver_int: int,
        active_ver: int,
        primer_only: bool = False,
    ) -> Dict[str, Any]:
        """Resolve primer and versioned or living context files for project."""
        primer_rel = cfg["primerAttachment"] or next(
            (
                sp["pattern"]
                for sp in cfg["contextAttachments"]
                if sp["pattern"].lower().endswith("primer.md")
            ),
            "",
        )
        primer_hit = (
            cls._readCandidateText(data_dir, ax_dir, primer_rel)
            if primer_rel
            else None
        )
        if primer_only:
            p_files = (
                [cls._makeContextFileDict(primer_rel, primer_hit[1])]
                if primer_hit
                else []
            )
            return {
                "ok": True,
                "project": proj,
                "version": ver_int,
                "detectedVersion": active_ver,
                "files": p_files,
                "absPaths": [primer_hit[0]] if primer_hit else [],
                "missingRequired": [],
                "resolvedPaths": [primer_rel] if primer_hit else [],
            }

        if not data_dir.is_dir() and not ax_dir.is_dir():
            return {
                "ok": False,
                "project": proj,
                "version": ver_int,
                "detectedVersion": active_ver,
                "error": f"Project data directory not found for '{proj}'.",
                "files": [],
                "absPaths": [],
                "missingRequired": [],
                "resolvedPaths": [],
            }

        files, abs_p, res_p, missing = cls._collectMatchedAttachments(
            cfg, data_dir, ax_dir, ver_int, active_ver, proj, primer_rel, primer_hit
        )
        return {
            "ok": True,
            "project": proj,
            "version": ver_int,
            "detectedVersion": active_ver,
            "files": files,
            "absPaths": abs_p,
            "missingRequired": missing,
            "resolvedPaths": res_p,
        }
