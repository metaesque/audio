"""Meeting stage validity scanner and induced-context byte estimator."""

from pathlib import Path
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence

_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.audio import core  # AudioxProjectConfig, AudioxWorkspacePaths  # noqa: E402

from .ConversationAssembler import ConversationAssembler  # noqa: E402
from .CorpusJsonlSanitizer import CorpusJsonlSanitizer  # noqa: E402
from .CorpusLayerPostHook import CorpusLayerPostHook  # noqa: E402
from .ReadinessAuditor import ReadinessAuditor  # noqa: E402


class MeetingStageScanner:
    """Classifies meeting folders across pipeline stages and estimates context."""

    DEFAULT_PROJECT: str = "hcip"
    DEFAULT_COLLECTIONS: Sequence[str] = ("meetings",)
    EST_LAYER_A_OUT_BYTES: int = 20_000

    def __init__(
        self, paths: Optional[core.AudioxWorkspacePaths] = None
    ) -> None:
        """Bind zero-CWD workspace paths for meeting stage scanning."""
        self.paths = paths or core.AudioxWorkspacePaths(
            domain_project=self.DEFAULT_PROJECT
        )

    def formatRel(self, target_path: Path) -> str:
        """Format target_path relative to projects_root when contained."""
        root = self.paths.projects_root.resolve()
        resolved = Path(target_path).expanduser().resolve()
        try:
            return resolved.relative_to(root).as_posix()
        except ValueError:
            return resolved.as_posix()

    @classmethod
    def hasValidLayerA(cls, item_dir: Path, target_epoch: int = 1) -> bool:
        """Return True when item_dir has an up-to-date Layer-A analysis."""
        an_p = item_dir / "analysis.md"
        if an_p.is_file() and not an_p.is_symlink():
            txt = an_p.read_text(encoding="utf-8", errors="replace").strip()
            if len(txt) >= 120:
                meta = CorpusJsonlSanitizer.parseHeaderMeta(txt)
                ep = meta.get("layer_a_epoch", "")
                return not ep.isdigit() or int(ep) >= target_epoch
        sm_p = item_dir / "summary.md"
        if sm_p.is_file() and not sm_p.is_symlink():
            sm_txt = sm_p.read_text(encoding="utf-8", errors="replace").strip()
            return (
                len(sm_txt) >= 120
                and ConversationAssembler.isLegacyLayerASummary(sm_txt)
            )
        return False

    @classmethod
    def hasValidLayerB(
        cls, item_dir: Path, target_version: int, target_epoch: int = 1
    ) -> bool:
        """Return True when item_dir has zero-JSONL summary and versioned details."""
        sm_p, dt_p = item_dir / "summary.md", item_dir / "details.md"
        if not (sm_p.is_file() and dt_p.is_file()):
            return False
        sm_txt = sm_p.read_text(encoding="utf-8", errors="replace")
        if CorpusJsonlSanitizer.verifyZeroJsonlSummary(sm_txt) is not None:
            return False
        dt_txt = dt_p.read_text(encoding="utf-8", errors="replace").strip()
        if len(dt_txt) < 120:
            return False
        meta = CorpusJsonlSanitizer.parseHeaderMeta(dt_txt)
        ver_s = meta.get("project_version", "")
        ep_s = meta.get("layer_b_epoch", "")
        if ver_s.isdigit() and int(ver_s) < target_version:
            return False
        return not (ep_s.isdigit() and int(ep_s) < target_epoch)

    def classifyItemDir(
        self, item_dir: Path, col_name: str, ver_int: int, force: bool = False
    ) -> Optional[Dict[str, Any]]:
        """Classify one meeting folder across transcribe, Layer-A, and Layer-B."""
        tr_p = item_dir / "transcript.md"
        has_tr = tr_p.is_file() and tr_p.stat().st_size > 0
        has_m4a = (item_dir / "original.m4a").is_file() or any(
            item_dir.glob("part*_of_*.m4a")
        )
        if not has_tr and not has_m4a:
            return None
        ep_a = CorpusLayerPostHook.DEFAULT_LAYER_A_EPOCH
        ep_b = CorpusLayerPostHook.DEFAULT_LAYER_B_EPOCH
        need_tr = not has_tr and has_m4a
        need_la = need_tr or force or not self.hasValidLayerA(item_dir, ep_a)
        need_lb = (
            need_tr
            or need_la
            or force
            or not self.hasValidLayerB(item_dir, ver_int, ep_b)
        )
        return {
            "item_dir": item_dir,
            "item_name": item_dir.name,
            "collection": col_name,
            "item_dir_rel": self.formatRel(item_dir),
            "has_transcript": has_tr,
            "needs_transcribe": need_tr,
            "needs_layer_a": need_la,
            "needs_layer_b": need_lb,
        }

    def inspectMeetingItems(
        self,
        project_name: str = DEFAULT_PROJECT,
        collections: Sequence[str] = DEFAULT_COLLECTIONS,
        target_version: Optional[int] = None,
        force: bool = False,
    ) -> Dict[str, Any]:
        """Classify meeting folders across transcribe, Layer-A, and Layer-B."""
        ver_int = target_version or self.paths.detectProjectVersion(
            project_name, default_ver=CorpusLayerPostHook.DEFAULT_PROJECT_VERSION
        )
        ax_root = self.paths.defaultAudioxRoot(project_name)
        excl_rules = core.AudioxProjectConfig.loadExcludedItems(
            self.paths, project_name=project_name, audio_root=ax_root
        )
        cols = ReadinessAuditor.normalizeCollections(collections)
        col_dirs = ReadinessAuditor.resolveCollectionDirs(ax_root, cols)
        excluded_found: List[str] = []
        pend_tr: List[Path] = []
        pend_la: List[Path] = []
        pend_lb: List[Path] = []
        items: List[Dict[str, Any]] = []

        for col_dir in col_dirs:
            for item_dir in sorted(col_dir.iterdir(), key=lambda p: p.name):
                if (
                    not item_dir.is_dir()
                    or item_dir.name.startswith((".", "_"))
                    or item_dir.name in ReadinessAuditor.SKIP_DIRS
                ):
                    continue
                if core.AudioxProjectConfig.isItemExcluded(
                    item_dir.name, excl_rules, collection=col_dir.name
                ):
                    excluded_found.append(item_dir.name)
                    continue
                rec = self.classifyItemDir(item_dir, col_dir.name, ver_int, force)
                if rec is None:
                    continue
                if rec["needs_transcribe"]:
                    pend_tr.append(item_dir)
                if rec["needs_layer_a"]:
                    pend_la.append(item_dir)
                if rec["needs_layer_b"]:
                    pend_lb.append(item_dir)
                items.append({k: v for k, v in rec.items() if k != "item_dir"})
        return {
            "project": project_name,
            "collections": list(cols),
            "target_version": ver_int,
            "excluded_count": len(excluded_found),
            "excluded_items": excluded_found,
            "items": items,
            "pending_transcribe_dirs": pend_tr,
            "pending_layer_a_dirs": pend_la,
            "pending_layer_b_dirs": pend_lb,
        }

    def measureInducedContext(
        self,
        context_files: Sequence[str],
        batches: Sequence[Mapping[str, Any]],
        pack_bytes_override: Optional[Dict[str, int]] = None,
        per_batch_out_bytes: int = EST_LAYER_A_OUT_BYTES,
    ) -> int:
        """Compute total induced context bytes across attachments and turns."""
        root = self.paths.projects_root.resolve()
        overrides = pack_bytes_override or {}
        total = 0
        for rel in context_files:
            if rel in overrides:
                total += int(overrides[rel])
                continue
            p = root / rel
            if not p.is_file():
                continue
            if p.suffix.lower() in (".m4a", ".mp3", ".wav", ".ogg", ".opus"):
                total += min(110_000, max(24_000, p.stat().st_size // 64))
            else:
                total += p.stat().st_size
        for b_spec in batches:
            prompt_s = str(b_spec.get("prompt") or "")
            total += len(prompt_s.encode("utf-8")) + int(per_batch_out_bytes)
        return total
