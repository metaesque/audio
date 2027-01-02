"""Multi-part chunk transcript stitcher and offline timestamp repairer."""

from pathlib import Path
import re
import sys
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

_LIB_PYTHON = Path(__file__).resolve().parents[3]
_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
for _p in (_COMMON_LIB, _LIB_PYTHON):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import corpus  # ConversationAssembler  # noqa: E402
from mxy.core import workspace  # AtomicFileWriter  # noqa: E402

from .ChunkTimestampNormalizer import ChunkTimestampNormalizer  # noqa: E402
from .TimestampCalibrator import TimestampCalibrator  # noqa: E402


class ChunkTranscriptRepairer:
    """Stitches completed chunk parts and repairs drifted timestamps offline."""

    _END_SENTINEL_RE = re.compile(
        r"\[(?:NO\s+FURTHER\s+SPEECH|END\s+OF\s+(?:CHUNK|AUDIO|CLIP)|"
        r"SILENCE(?:\s+TO\s+END)?)\]",
        re.IGNORECASE,
    )

    @staticmethod
    def _resolveHookCls() -> Any:
        """Lazily resolve sibling ChunkTranscriptPostHook without import cycle."""
        from .ChunkTranscriptPostHook import ChunkTranscriptPostHook

        return ChunkTranscriptPostHook

    @classmethod
    def stitchCompleteTranscript(
        cls, projects_root: Path, item_dir: Path, total_parts: int
    ) -> Tuple[Optional[str], int]:
        """Atomically stitch and overlap-dedupe part01..partNN files."""
        if total_parts < 1 or not item_dir.is_dir():
            return None, 0
        root = Path(projects_root).expanduser().resolve()
        hook = cls._resolveHookCls()
        by_idx: Dict[int, Tuple[Path, Dict[str, Any]]] = {}
        for child in sorted(item_dir.iterdir()):
            if not child.is_file() or child.suffix.lower() != ".md":
                continue
            desc = hook.parseChunkDescriptor(item_dir, child.name)
            if (
                desc is None
                or desc["cont_index"] > 0
                or desc["total_parts"] != total_parts
            ):
                continue
            idx = desc["part_index"]
            if 1 <= idx <= total_parts and idx not in by_idx:
                by_idx[idx] = (child, desc)

        complete_segments: List[str] = []
        valid_count = 0
        for idx in range(1, total_parts + 1):
            if idx not in by_idx:
                continue
            part_p, desc = by_idx[idx]
            raw_txt = part_p.read_text(encoding="utf-8", errors="replace").strip()
            if not raw_txt:
                continue
            norm = hook.normalizeChunkMarkdown(raw_txt, desc)
            if hook.isChunkTruncated(norm, desc):
                continue
            valid_count += 1
            cleaned = [
                ln
                for ln in norm["markdown"].splitlines()
                if not cls._END_SENTINEL_RE.search(ln)
            ]
            seg = "\n".join(cleaned).strip()
            if seg:
                complete_segments.append(seg)

        if valid_count < total_parts:
            return None, valid_count
        deduped = ChunkTimestampNormalizer.dedupeSegments(complete_segments)
        out_path = item_dir / "transcript.md"
        stitched = ("\n\n".join(deduped).strip() or "[NO SPEECH DETECTED]") + "\n"
        workspace.AtomicFileWriter.write_text_atomic(out_path, stitched)
        return out_path.resolve().relative_to(root).as_posix(), total_parts

    @classmethod
    def assembleConversationIfEligible(
        cls, projects_root: Path, item_dirs: Sequence[Path]
    ) -> List[str]:
        """Refresh conversation.md when transcript.md and syntheses coexist."""
        root = Path(projects_root).expanduser().resolve()
        written: List[str] = []
        synth_files = ("summary.md", "details.md", "analysis.md")
        for item_dir in item_dirs:
            if not (item_dir / "transcript.md").is_file():
                continue
            if not any((item_dir / f).is_file() for f in synth_files):
                continue
            conv_p = item_dir / "conversation.md"
            pre = (
                (conv_p.stat().st_mtime_ns, conv_p.stat().st_size)
                if conv_p.is_file()
                else None
            )
            try:
                corpus.ConversationAssembler.assembleItemDir(item_dir)
            except (OSError, ValueError):
                continue
            if conv_p.is_file():
                post = (conv_p.stat().st_mtime_ns, conv_p.stat().st_size)
                if pre is None or post != pre:
                    written.append(conv_p.resolve().relative_to(root).as_posix())
        return written

    @classmethod
    def discoverRepairItemDirs(
        cls,
        root: Path,
        project_name: str,
        collections: Optional[Sequence[str]] = None,
        item_paths: Optional[Sequence[str | Path]] = None,
    ) -> List[Path]:
        """Discover item dirs with part*_of_*.md or transcript.md + original.m4a."""
        scan_roots: List[Path] = []
        if item_paths:
            for raw in item_paths:
                cand = Path(raw).expanduser()
                cand = (
                    (root / cand).resolve()
                    if not cand.is_absolute()
                    else cand.resolve()
                )
                if cand.is_dir():
                    scan_roots.append(cand)
        else:
            ax_root = root / project_name / "data" / "audio"
            if ax_root.is_dir():
                if collections:
                    for col in collections:
                        c_dir = ax_root / str(col).strip()
                        if c_dir.is_dir():
                            scan_roots.append(c_dir)
                else:
                    scan_roots.append(ax_root)
        found: Dict[Path, None] = {}
        for base in scan_roots:
            for part_p in sorted(base.rglob("part*_of_*.md")):
                if part_p.is_file():
                    found[part_p.parent] = None
            for tr_p in sorted(base.rglob("transcript.md")):
                if tr_p.is_file() and (tr_p.parent / "original.m4a").is_file():
                    found[tr_p.parent] = None
        return sorted(found.keys())

    @staticmethod
    def _hasLocalMedia(item_dir: Path, parts: Sequence[Tuple[int, Path, Dict[str, Any]]]) -> bool:
        """Return True when original.m4a or any sibling part .m4a exists."""
        if (item_dir / "original.m4a").is_file():
            return True
        return any(part_p.with_suffix(".m4a").is_file() for _, part_p, _ in parts)

    @classmethod
    def _normalizeItemParts(
        cls,
        root: Path,
        item_dir: Path,
        dry_run: bool,
        calibrator: Optional[TimestampCalibrator] = None,
        use_acoustic: bool = True,
    ) -> Dict[str, Any]:
        """Normalize and optionally ffprobe-calibrate part*_of_*.md files."""
        hook = cls._resolveHookCls()
        parts: List[Tuple[int, Path, Dict[str, Any]]] = []
        for child in sorted(item_dir.iterdir()):
            if not child.is_file() or child.suffix.lower() != ".md":
                continue
            desc = hook.parseChunkDescriptor(item_dir, child.name)
            if desc is not None and desc["cont_index"] == 0:
                parts.append((desc["part_index"], child, desc))
        parts.sort(key=lambda item: item[0])

        has_media = calibrator is not None and cls._hasLocalMedia(item_dir, parts)
        timeline = (
            calibrator.buildChunkTimeline(item_dir)
            if (has_media and calibrator is not None)
            else {"master_duration_sec": 0.0, "chunks": []}
        )
        bounds_by_idx = {
            int(c["part_index"]): c for c in timeline.get("chunks") or ()
        }
        changed_parts: List[str] = []
        rescaled_parts: List[str] = []
        norm_segments: List[str] = []
        total_parts = 0
        valid_parts = 0
        last_before: Optional[int] = None
        last_after: Optional[int] = None
        max_drift = 0

        for part_idx, part_p, desc in parts:
            total_parts = max(total_parts, int(desc["total_parts"]))
            raw_txt = part_p.read_text(encoding="utf-8", errors="replace")
            if not raw_txt.strip():
                continue
            bounds = bounds_by_idx.get(part_idx)
            eff_desc = dict(desc)
            if bounds:
                eff_desc["start_sec"] = int(bounds["start_sec"])
                eff_desc["end_sec"] = int(bounds["end_sec"])
                eff_desc["duration_sec"] = float(bounds["duration_sec"])
            roster = hook.collectSpeakerRoster(item_dir, part_idx)
            norm = hook.normalizeChunkMarkdown(raw_txt, eff_desc, roster=roster)
            out_md = norm["markdown"]
            is_rescaled = bool(norm.get("rescaled"))
            if has_media and bounds and calibrator is not None:
                m4a_p = item_dir / str(bounds["filename"])
                wins = (
                    calibrator.detectSpeechWindows(
                        m4a_p, duration_sec=float(bounds["duration_sec"])
                    )
                    if (use_acoustic and m4a_p.is_file())
                    else []
                )
                cal = calibrator.calibratePartMarkdown(
                    out_md, bounds, speech_windows=wins or None
                )
                out_md = cal["markdown"]
                is_rescaled = is_rescaled or bool(cal["rescaled"])
                if cal["last_sec_before"] is not None:
                    last_before = cal["last_sec_before"]
                if cal["last_sec_after"] is not None:
                    last_after = cal["last_sec_after"]
                max_drift = max(max_drift, int(cal["max_drift_sec"]))
            elif norm.get("last_sec") is not None:
                last_after = int(norm["last_sec"])
            rel_p = part_p.resolve().relative_to(root).as_posix()
            if out_md and out_md != raw_txt:
                changed_parts.append(rel_p)
                if is_rescaled:
                    rescaled_parts.append(rel_p)
                if not dry_run:
                    workspace.AtomicFileWriter.write_text_atomic(part_p, out_md)
            if not hook.isChunkTruncated(norm, eff_desc):
                valid_parts += 1
                cleaned = [
                    ln
                    for ln in out_md.splitlines()
                    if not cls._END_SENTINEL_RE.search(ln)
                ]
                seg = "\n".join(cleaned).strip()
                if seg:
                    norm_segments.append(seg)
        return {
            "parts_checked": len(parts),
            "changed_parts": changed_parts,
            "rescaled_parts": rescaled_parts,
            "total_parts": total_parts,
            "valid_parts": valid_parts,
            "norm_segments": norm_segments,
            "master_duration_sec": float(timeline.get("master_duration_sec") or 0.0),
            "last_ts_before": last_before,
            "last_ts_after": last_after,
            "max_drift_sec": max_drift,
        }

    @classmethod
    def _syncRepairedTranscript(
        cls,
        root: Path,
        item_dir: Path,
        norm_state: Dict[str, Any],
        dry_run: bool,
    ) -> Tuple[bool, Optional[str], List[str]]:
        """Preview or re-stitch transcript.md and refresh conversation.md."""
        tr_path = item_dir / "transcript.md"
        prev_tr = (
            tr_path.read_text(encoding="utf-8", errors="replace")
            if tr_path.is_file()
            else None
        )
        total_parts = int(norm_state["total_parts"])
        valid_parts = int(norm_state["valid_parts"])
        if total_parts <= 0 or valid_parts < total_parts:
            return False, None, []

        if dry_run:
            deduped = ChunkTimestampNormalizer.dedupeSegments(
                norm_state["norm_segments"]
            )
            preview = ("\n\n".join(deduped).strip() or "[NO SPEECH DETECTED]") + "\n"
            if preview != prev_tr:
                return True, tr_path.resolve().relative_to(root).as_posix(), []
            return False, None, []

        stitched_rel, _ = cls.stitchCompleteTranscript(root, item_dir, total_parts)
        if not stitched_rel:
            return False, None, []
        new_tr = tr_path.read_text(encoding="utf-8", errors="replace")
        tr_updated = new_tr != prev_tr
        tr_rel = stitched_rel if tr_updated else None
        conv_updated: List[str] = []
        if (item_dir / "conversation.md").is_file() or any(
            (item_dir / f).is_file()
            for f in ("summary.md", "details.md", "analysis.md")
        ):
            conv_updated = cls.assembleConversationIfEligible(root, [item_dir])
        return tr_updated, tr_rel, conv_updated

    @classmethod
    def repairItemDir(
        cls,
        root: Path,
        item_dir: Path,
        dry_run: bool = False,
        run_cmd: Optional[Callable[..., Any]] = None,
        use_acoustic: bool = True,
    ) -> Dict[str, Any]:
        """Re-normalize part files or standalone transcript.md for one item."""
        calibrator = TimestampCalibrator(run_cmd=run_cmd, use_acoustic=use_acoustic)
        norm_state = cls._normalizeItemParts(
            root,
            item_dir,
            dry_run=dry_run,
            calibrator=calibrator,
            use_acoustic=use_acoustic,
        )
        if norm_state["parts_checked"] == 0 and (item_dir / "transcript.md").is_file():
            cal_res = calibrator.alignItemDir(
                root, item_dir, dry_run=dry_run, use_acoustic=use_acoustic
            )
            conv_updated: List[str] = []
            if not dry_run and cal_res["transcript_updated"]:
                conv_updated = cls.assembleConversationIfEligible(root, [item_dir])
            return {
                "item": item_dir.name,
                "item_rel": item_dir.resolve().relative_to(root).as_posix(),
                "parts_checked": 0,
                "parts_updated": [],
                "parts_rescaled": [],
                "transcript_updated": bool(cal_res["transcript_updated"]),
                "transcript_rel": cal_res["transcript_rel"],
                "conversations_updated": conv_updated,
                "master_duration_sec": float(cal_res["master_duration_sec"]),
                "last_ts_before": cal_res["last_ts_before"],
                "last_ts_after": cal_res["last_ts_after"],
                "max_drift_sec": int(cal_res["max_drift_sec"]),
            }
        tr_updated, tr_rel, conv_updated = cls._syncRepairedTranscript(
            root, item_dir, norm_state, dry_run=dry_run
        )
        return {
            "item": item_dir.name,
            "item_rel": item_dir.resolve().relative_to(root).as_posix(),
            "parts_checked": norm_state["parts_checked"],
            "parts_updated": norm_state["changed_parts"],
            "parts_rescaled": norm_state["rescaled_parts"],
            "transcript_updated": tr_updated,
            "transcript_rel": tr_rel,
            "conversations_updated": conv_updated,
            "master_duration_sec": float(norm_state["master_duration_sec"]),
            "last_ts_before": norm_state["last_ts_before"],
            "last_ts_after": norm_state["last_ts_after"],
            "max_drift_sec": int(norm_state["max_drift_sec"]),
        }

    @classmethod
    def repairProjectTimestamps(
        cls,
        projects_root: Path,
        project_name: str = "hcip",
        collections: Optional[Sequence[str]] = None,
        item_paths: Optional[Sequence[str | Path]] = None,
        dry_run: bool = False,
        run_cmd: Optional[Callable[..., Any]] = None,
        use_acoustic: bool = True,
    ) -> Dict[str, Any]:
        """Re-normalize part*_of_*.md and standalone transcript.md timestamps."""
        root = Path(projects_root).expanduser().resolve()
        item_dirs = cls.discoverRepairItemDirs(
            root, project_name, collections, item_paths
        )
        results: List[Dict[str, Any]] = []
        written: List[str] = []
        parts_updated_total = 0
        parts_rescaled_total = 0
        transcripts_updated = 0
        for item_dir in item_dirs:
            res = cls.repairItemDir(
                root,
                item_dir,
                dry_run=dry_run,
                run_cmd=run_cmd,
                use_acoustic=use_acoustic,
            )
            results.append(res)
            parts_updated_total += len(res["parts_updated"])
            parts_rescaled_total += len(res["parts_rescaled"])
            written.extend(res["parts_updated"])
            if res["transcript_updated"] and res["transcript_rel"]:
                transcripts_updated += 1
                written.append(res["transcript_rel"])
            written.extend(res["conversations_updated"])
        return {
            "ok": True,
            "project": project_name,
            "dry_run": bool(dry_run),
            "items_inspected": len(results),
            "parts_updated_count": parts_updated_total,
            "parts_rescaled_count": parts_rescaled_total,
            "transcripts_updated_count": transcripts_updated,
            "written_files": written,
            "results": results,
        }
