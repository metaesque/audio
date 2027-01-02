"""Speaker-attributed YouTube audio diarization wave pipeline orchestrator."""

import json
from pathlib import Path
import re
import sys
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

_LIB_PYTHON = Path(__file__).resolve().parents[3]
_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
for _p in (_COMMON_LIB, _LIB_PYTHON):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import chunk, core  # AudioChunkPlanner, AudioxProjectConfig, AudioxWorkspacePaths, ChunkPromptRenderer, ChunkWaveManifestBuilder, ChunkWavePacker, ItemProvenanceStore, YtAudioChunkSlicer  # noqa: E402
from mxy.core import workspace  # AtomicFileWriter  # noqa: E402

from .BridgeWaveClient import BridgeWaveClient  # noqa: E402
from .ReadinessAuditor import ReadinessAuditor  # noqa: E402
from .YtSpeakerHintExtractor import YtSpeakerHintExtractor  # noqa: E402

HttpPostFn = Callable[[str, Mapping[str, Any], Mapping[str, str]], Dict[str, Any]]


class YtDiarizePipeline:
    """Upgrades YouTube items from caption_auto to speaker-diarized waves."""

    DEFAULT_COLLECTIONS: Tuple[str, ...] = ("moonshots",)
    DEFAULT_MODEL: str = chunk.ChunkWavePacker.DEFAULT_MODEL
    DEFAULT_GEAR: str = chunk.ChunkWavePacker.DEFAULT_GEAR

    _ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
    _COMPACT_DATE_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
    _CTX_VIDEO_ID_RE = re.compile(
        r"Video\s+ID(?:\*\*)?\s*:\s*(?:\*\*)?\s*([A-Za-z0-9_-]{11})\b",
        re.IGNORECASE,
    )
    _PART_MD_RE = re.compile(
        r"^part\d+_of_\d+_\d{2}h\d{2}m\d{2}s_to_\d{2}h\d{2}m\d{2}s"
        r"(?:_cont\d+)?(?:\.partial)?\.md$",
        re.IGNORECASE,
    )

    def __init__(
        self,
        paths: Optional[core.AudioxWorkspacePaths] = None,
        slicer: Optional[chunk.YtAudioChunkSlicer] = None,
        wave_builder: Optional[chunk.ChunkWaveManifestBuilder] = None,
        http_post_fn: Optional[HttpPostFn] = None,
    ) -> None:
        """Bind workspace paths, PTS audio slicer, wave builder, and bridge."""
        self.paths = paths or core.AudioxWorkspacePaths()
        self.slicer = slicer or chunk.YtAudioChunkSlicer()
        self.wave_builder = wave_builder or chunk.ChunkWaveManifestBuilder(
            paths=self.paths
        )
        self._http_post_fn = http_post_fn

    def _formatRel(self, target_path: Path) -> str:
        """Format target_path relative to projects_root when contained."""
        root = self.paths.projects_root.resolve()
        resolved = Path(target_path).expanduser().resolve()
        try:
            return resolved.relative_to(root).as_posix()
        except ValueError:
            return resolved.as_posix()

    @classmethod
    def normalizeDateBound(cls, raw_date: Optional[str]) -> str:
        """Normalize YYYY-MM-DD or YYYYMMDD date bound into 8-digit YYYYMMDD."""
        cleaned = str(raw_date or "").strip()
        if not cleaned:
            return ""
        m_iso = cls._ISO_DATE_RE.match(cleaned)
        if m_iso:
            y, mo, d = m_iso.groups()
        else:
            m_cmp = cls._COMPACT_DATE_RE.match(cleaned)
            if not m_cmp:
                raise ValueError(
                    f"Expected YYYY-MM-DD or YYYYMMDD date bound, got {raw_date!r}"
                )
            y, mo, d = m_cmp.groups()
        if not (1 <= int(mo) <= 12 and 1 <= int(d) <= 31):
            raise ValueError(f"Out-of-range calendar date bound: {raw_date!r}")
        return f"{y}{mo}{d}"

    @classmethod
    def resolveItemVideoId(cls, item_dir: Path) -> str:
        """Resolve 11-char YouTube video ID from folder, item_meta, or text."""
        resolved = Path(item_dir).expanduser().resolve()
        folder_info = core.ItemProvenanceStore.parseFolderMetadata(resolved.name)
        if folder_info["video_id"]:
            return folder_info["video_id"]
        meta = core.ItemProvenanceStore.loadMeta(resolved)
        meta_vid = chunk.YtAudioChunkSlicer.extractVideoId(
            str(meta.get("video_id") or "")
        )
        if meta_vid:
            return meta_vid
        ctx_p = resolved / "context.md"
        if ctx_p.is_file():
            ctx_txt = ctx_p.read_text(encoding="utf-8", errors="replace")
            m_ctx = cls._CTX_VIDEO_ID_RE.search(ctx_txt)
            if m_ctx:
                return m_ctx.group(1)
        for leaf in (
            core.ItemProvenanceStore.CAPTION_BACKUP_FILENAME,
            core.ItemProvenanceStore.TRANSCRIPT_FILENAME,
        ):
            cand = resolved / leaf
            if cand.is_file():
                head = cand.read_text(encoding="utf-8", errors="replace")[:1200]
                fm = YtSpeakerHintExtractor.parseLegacyFrontmatter(head)
                fm_vid = chunk.YtAudioChunkSlicer.extractVideoId(
                    fm.get("video_id", "")
                )
                if fm_vid:
                    return fm_vid
        return ""

    @classmethod
    def matchesItemQuery(
        cls, item_dir: Path, item_query: Optional[str]
    ) -> bool:
        """Return True when item_dir matches an item slug, folder, or video ID."""
        query = str(item_query or "").strip()
        if not query:
            return True
        resolved = Path(item_dir).expanduser().resolve()
        q_vid = chunk.YtAudioChunkSlicer.extractVideoId(query)
        item_vid = cls.resolveItemVideoId(resolved)
        if q_vid and item_vid and q_vid == item_vid:
            return True
        q_low = query.lower().strip("/")
        name_low = resolved.name.lower()
        if q_low == name_low or q_low in name_low:
            return True
        slug_low = core.ItemProvenanceStore.parseFolderMetadata(resolved.name)[
            "title_slug"
        ].lower()
        return bool(slug_low and q_low in slug_low)

    @classmethod
    def _resolvePublishDate(cls, item_dir: Path) -> Tuple[str, str]:
        """Return (yyyymmdd, iso_date) from folder name, meta, or frontmatter."""
        folder_info = core.ItemProvenanceStore.parseFolderMetadata(item_dir.name)
        if folder_info["yyyymmdd"] and folder_info["yyyymmdd"] != "00000000":
            return folder_info["yyyymmdd"], folder_info["publish_date"]
        meta = core.ItemProvenanceStore.loadMeta(item_dir)
        raw_pub = str(meta.get("publish_date") or "").strip()
        if raw_pub:
            try:
                ymd = cls.normalizeDateBound(raw_pub)
                return ymd, f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:8]}"
            except ValueError:
                pass
        for leaf in (
            core.ItemProvenanceStore.CAPTION_BACKUP_FILENAME,
            core.ItemProvenanceStore.TRANSCRIPT_FILENAME,
        ):
            cand = item_dir / leaf
            if cand.is_file():
                head = cand.read_text(encoding="utf-8", errors="replace")[:1200]
                fm_pub = YtSpeakerHintExtractor.parseLegacyFrontmatter(head).get(
                    "publish_date", ""
                )
                if fm_pub:
                    try:
                        ymd = cls.normalizeDateBound(fm_pub)
                        return ymd, f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:8]}"
                    except ValueError:
                        pass
        return "", ""

    @classmethod
    def _normalizeCollections(
        cls, collections: Optional[Sequence[str]] = None
    ) -> Tuple[str, ...]:
        """Normalize collection slugs defaulting to ('moonshots',)."""
        if not collections:
            return cls.DEFAULT_COLLECTIONS
        return ReadinessAuditor.normalizeCollections(collections)

    @staticmethod
    def _buildScopeMeta(collections: Sequence[str]) -> Tuple[str, str, str]:
        """Return (scope_slug, sprint_prefix, queue_filename) for collections."""
        scope_slug = "_".join(collections)
        if tuple(collections) == ("moonshots",):
            short = "ms"
        else:
            short = re.sub(r"[^a-z0-9]+", "", scope_slug.lower())[:4] or "yt"
        return (
            f"yt_{scope_slug}",
            f"ax-{short}-yd",
            f"corpus_{scope_slug}_yt_diarize_queue.json",
        )

    def discoverItems(
        self,
        project_name: str = "hcip",
        collections: Optional[Sequence[str]] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
        item_query: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Discover candidate YouTube item folders matching date/slug filters."""
        cols = self._normalizeCollections(collections)
        since_ymd = self.normalizeDateBound(since)
        until_ymd = self.normalizeDateBound(until)
        ax_root = self.paths.defaultAudioxRoot(project_name)
        if not ax_root.is_dir():
            return []
        excl = core.AudioxProjectConfig.loadExcludedItems(
            self.paths, project_name=project_name, audio_root=ax_root
        )
        found: List[Dict[str, Any]] = []
        for col_dir in ReadinessAuditor.resolveCollectionDirs(ax_root, cols):
            col_name = col_dir.name
            for child in sorted(col_dir.iterdir(), key=lambda p: p.name):
                if (
                    not child.is_dir()
                    or child.name.startswith((".", "_"))
                    or child.name in ReadinessAuditor.SKIP_DIRS
                ):
                    continue
                if core.AudioxProjectConfig.isItemExcluded(
                    child.name, excl, collection=col_name
                ):
                    continue
                if not self.matchesItemQuery(child, item_query):
                    continue
                ymd, pub_iso = self._resolvePublishDate(child)
                if since_ymd and (not ymd or ymd < since_ymd):
                    continue
                if until_ymd and (not ymd or ymd > until_ymd):
                    continue
                prov = core.ItemProvenanceStore.resolveProvenance(child)
                found.append(
                    {
                        "collection": col_name,
                        "item_dir": child,
                        "item_name": child.name,
                        "item_dir_rel": self._formatRel(child),
                        "video_id": self.resolveItemVideoId(child),
                        "publish_date": pub_iso,
                        "yyyymmdd": ymd,
                        "transcript_provenance": prov,
                        "needs_upgrade": (
                            core.ItemProvenanceStore.needsDiarizeUpgrade(child)
                        ),
                    }
                )
        return found

    def stampCollectionProvenance(
        self,
        project_name: str = "hcip",
        collections: Optional[Sequence[str]] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
        item_query: Optional[str] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Backfill item_meta.json transcript_provenance across matched items."""
        cols = self._normalizeCollections(collections)
        items = self.discoverItems(
            project_name=project_name,
            collections=cols,
            since=since,
            until=until,
            item_query=item_query,
        )
        rows: List[Dict[str, Any]] = []
        counts = {
            core.ItemProvenanceStore.PROVENANCE_CAPTION_AUTO: 0,
            core.ItemProvenanceStore.PROVENANCE_AUDIO_DIARIZED: 0,
            core.ItemProvenanceStore.PROVENANCE_NONE: 0,
        }
        for rec in items:
            meta = core.ItemProvenanceStore.stampProvenance(
                rec["item_dir"],
                provenance=rec["transcript_provenance"],
                dry_run=dry_run,
            )
            prov = str(meta["transcript_provenance"])
            counts[prov] = counts.get(prov, 0) + 1
            rows.append(
                {
                    "collection": rec["collection"],
                    "item_name": rec["item_name"],
                    "item_dir_rel": rec["item_dir_rel"],
                    "video_id": rec["video_id"],
                    "publish_date": rec["publish_date"],
                    "transcript_provenance": prov,
                }
            )
        return {
            "mode": "stamp_provenance",
            "project": project_name,
            "collections": list(cols),
            "dry_run": dry_run,
            "total_items": len(rows),
            "caption_auto_count": counts["caption_auto"],
            "audio_diarized_count": counts["audio_diarized"],
            "none_count": counts["none"],
            "items": rows,
        }

    @classmethod
    def _purgeStalePartMarkdown(cls, item_dir: Path) -> None:
        """Delete stale partXX_of_NN*.md files during a forced re-diarize run."""
        if not item_dir.is_dir():
            return
        for child in item_dir.iterdir():
            if child.is_file() and cls._PART_MD_RE.match(child.name):
                child.unlink(missing_ok=True)

    def prepareItemWaves(
        self, project_name: str, collection: str, item_rec: Mapping[str, Any],
        start_wave_idx: int = 0, chunk_mins: Optional[float] = None, model: Optional[str] = None,
        gear: Optional[str] = None, force: bool = False, dry_run: bool = False,
        outputs: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """Prepare context.md, slice PTS audio chunks, and emit item waves."""
        item_dir = Path(item_rec["item_dir"]).expanduser().resolve()
        ax_root = self.paths.defaultAudioxRoot(project_name)
        out_files = outputs if outputs is not None else []
        scope_slug, sprint_prefix, _ = self._buildScopeMeta((collection,))

        ctx_res = YtSpeakerHintExtractor.syncItemContext(
            item_dir, collection=collection, dry_run=dry_run, force=force
        )
        slot_res = core.ItemProvenanceStore.prepareUpgradeSlot(
            item_dir, dry_run=dry_run, force=force
        )
        if force and not dry_run:
            self._purgeStalePartMarkdown(item_dir)

        plan = chunk.AudioChunkPlanner.resolveProfileTimeline(
            profile=chunk.AudioChunkPlanner.PROFILE_AUTO, context_path=item_dir / "context.md"
        )
        existing = (
            [] if force else self.wave_builder._parseExistingChunks(
            item_dir, plan["timeline_tuples"] )
        )
        video_id = str(item_rec.get("video_id") or ctx_res.get("video_id") or "")
        downloaded_now = False
        if existing:
            all_chunks = existing
        else:
            if not video_id:
                raise ValueError(f"Missing 11-char YouTube video_id for {item_dir.name}")
            sliced = self.slicer.extractAndSlice(
                video_id, item_dir, chunk_mins=chunk_mins, dry_run=dry_run
            )
            all_chunks = [dict(c) for c in sliced["chunks"]]
            downloaded_now = not dry_run
            info_meta = sliced.get("info_meta") or {}
            if info_meta:
                ctx_res = YtSpeakerHintExtractor.syncItemContext(
                    item_dir, collection=collection, info_meta=info_meta, dry_run=dry_run,
                    force=True
                )
                core.ItemProvenanceStore.saveMeta(
                    item_dir,
                    {
                        "title": ctx_res["title"],
                        "publish_date": ctx_res["publish_date"],
                    },
                    dry_run=dry_run,
                )
            if downloaded_now:
                for c_meta in all_chunks:
                    out_files.append(
                        self._formatRel(item_dir / str(c_meta["filename"]))
                    )

        untranscribed = [
            c
            for c in all_chunks
            if (
                force
                or self.wave_builder.resolveTranscribedChunk(item_dir, c)
                is None
            )
        ]
        waves: List[Dict[str, Any]] = []
        if untranscribed:
            waves = chunk.ChunkWavePacker.emitItemWaves(
                self.wave_builder,
                project_name,
                ax_root,
                item_dir,
                self._formatRel(item_dir),
                untranscribed,
                all_chunks,
                plan,
                start_wave_idx,
                dry_run,
                out_files,
                scope_slug=scope_slug,
                sprint_prefix=sprint_prefix,
                model=model,
                gear=gear,
            )
        return {
            "collection": collection,
            "item_name": item_dir.name,
            "item_dir_rel": self._formatRel(item_dir),
            "video_id": video_id,
            "publish_date": str(
                ctx_res.get("publish_date")
                or item_rec.get("publish_date")
                or ""
            ),
            "previous_provenance": str(
                item_rec.get("transcript_provenance") or "none"
            ),
            "caption_backed_up": bool(slot_res.get("backed_up")),
            "downloaded_now": downloaded_now,
            "candidate_speakers": list(ctx_res.get("candidate_speakers") or ()),
            "episode_guests": list(ctx_res.get("episode_guests") or ()),
            "total_chunks": len(all_chunks),
            "pending_chunks": len(untranscribed),
            "wave_count": len(waves),
            "waves": waves,
        }

    def runPipeline(
        self,
        project_name: str = "hcip",
        collections: Optional[Sequence[str]] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
        item_query: Optional[str] = None,
        limit: Optional[int] = None,
        chunk_mins: Optional[float] = None,
        model: Optional[str] = None,
        gear: Optional[str] = None,
        stage_next: bool = False,
        bridge_url: str = BridgeWaveClient.DEFAULT_BRIDGE_URL,
        force: bool = False,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Execute selective YouTube diarization wave export and optional stage."""
        cols = self._normalizeCollections(collections)
        eff_model = chunk.ChunkPromptRenderer.normalizeModelOption(
            model, default_model=self.DEFAULT_MODEL
        )
        eff_gear = chunk.ChunkPromptRenderer.normalizeGearOption(
            gear, default_gear=self.DEFAULT_GEAR
        )
        discovered = self.discoverItems(
            project_name=project_name,
            collections=cols,
            since=since,
            until=until,
            item_query=item_query,
        )
        skipped_diarized: List[str] = []
        skipped_no_vid: List[str] = []
        eligible: List[Dict[str, Any]] = []
        for rec in discovered:
            if not force and not rec["needs_upgrade"]:
                skipped_diarized.append(rec["item_name"])
                continue
            has_chunks = bool(list(Path(rec["item_dir"]).glob("part*_of_*.m4a")))
            if not rec["video_id"] and not has_chunks:
                skipped_no_vid.append(rec["item_name"])
                continue
            eligible.append(rec)
        if limit is not None and int(limit) > 0:
            eligible = eligible[: int(limit)]

        prepared_items: List[Dict[str, Any]] = []
        waves_out: List[Dict[str, Any]] = []
        outputs: List[str] = []
        for rec in eligible:
            prep = self.prepareItemWaves(
                project_name=project_name,
                collection=rec["collection"],
                item_rec=rec,
                start_wave_idx=len(waves_out),
                chunk_mins=chunk_mins,
                model=model,
                gear=eff_gear,
                force=force,
                dry_run=dry_run,
                outputs=outputs,
            )
            waves_out.extend(prep.pop("waves"))
            prepared_items.append(prep)

        ax_root = self.paths.defaultAudioxRoot(project_name)
        _, _, queue_name = self._buildScopeMeta(cols)
        queue_p = ax_root / queue_name
        queue_rel = self._formatRel(queue_p)
        staged_res: Optional[Dict[str, Any]] = None
        if not dry_run and waves_out:
            ax_root.mkdir(parents=True, exist_ok=True)
            outputs.append(queue_rel)
        summary: Dict[str, Any] = {
            "schema_version": 1,
            "kind": "audiox_yt_diarize_queue",
            "project": project_name,
            "collections": list(cols),
            "since": str(since or ""),
            "until": str(until or ""),
            "item_query": str(item_query or ""),
            "model": eff_model,
            "gear": eff_gear,
            "force": force,
            "dry_run": dry_run,
            "discovered_count": len(discovered),
            "skipped_already_diarized": skipped_diarized,
            "skipped_missing_video_id": skipped_no_vid,
            "upgraded_item_count": len(prepared_items),
            "wave_count": len(waves_out),
            "queue_rel": queue_rel,
            "items": prepared_items,
            "waves": waves_out,
            "outputs": outputs,
            "staged": None,
        }
        if not dry_run and waves_out:
            workspace.AtomicFileWriter.write_text_atomic(
                queue_p, json.dumps(summary, indent=2, ensure_ascii=False) + "\n"
            )
            if stage_next:
                staged_res = BridgeWaveClient.stageWave(
                    self.paths.projects_root,
                    waves_out[0],
                    bridge_url=bridge_url,
                    http_post_fn=self._http_post_fn,
                )
                summary["staged"] = staged_res
        return summary

    @classmethod
    def renderSummaryReport(cls, summary: Mapping[str, Any]) -> str:
        """Render concise <=80-column plain-text pipeline execution report."""
        if summary.get("mode") == "stamp_provenance":
            tag = "YT-PROVENANCE DRY-RUN" if summary.get("dry_run") else "YT-PROVENANCE"
            cols = ",".join(summary.get("collections") or ())
            return (
                f"[{tag}] Project={summary.get('project')} | "
                f"Collections={cols} | Total={summary.get('total_items')}\n"
                f"  caption_auto={summary.get('caption_auto_count')} | "
                f"audio_diarized={summary.get('audio_diarized_count')} | "
                f"none={summary.get('none_count')}"
            )
        tag = "YT-DIARIZE DRY-RUN" if summary.get("dry_run") else "YT-DIARIZE"
        cols = ",".join(summary.get("collections") or ())
        lines = [
            f"[{tag}] Project={summary.get('project')} | "
            f"Collections={cols} | Waves={summary.get('wave_count')}",
            f"  Discovered={summary.get('discovered_count')} | "
            f"Selected={summary.get('upgraded_item_count')} | "
            f"SkippedDiarized={len(summary.get('skipped_already_diarized') or ())}",
        ]
        for row in summary.get("items") or ():
            guests = ", ".join(row.get("episode_guests") or ()) or "panelists"
            lines.append(
                f"  - {row['item_name'][:42]} "
                f"(chunks={row['pending_chunks']}/{row['total_chunks']}, "
                f"guests={guests[:18]})"
            )
        staged = summary.get("staged")
        if isinstance(staged, Mapping) and staged.get("ok"):
            lines.append(
                f"[AUDIOX-STAGE-NEXT] Staged {staged.get('sprint_id')} "
                f"({staged.get('pack_name')})"
            )
        return "\n".join(lines)
