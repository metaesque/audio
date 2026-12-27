"""Idempotent Recorder downloads importer and speaker-seeded context stager."""

from datetime import datetime
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # AtomicFileWriter  # noqa: E402

from .AudioxProjectConfig import AudioxProjectConfig  # noqa: E402
from .AudioxWorkspacePaths import AudioxWorkspacePaths  # noqa: E402
from .RecorderMediaProber import RecorderMediaProber  # noqa: E402


class RecorderImportStager:
    """Stages novel Recorder downloads and scaffolds speaker-seeded context.md."""

    DEFAULT_PROJECT: str = "hcip"
    DEFAULT_COLLECTION: str = "meetings"
    EDMONTON_TZ_NAME: str = RecorderMediaProber.EDMONTON_TZ_NAME
    EDMONTON_TZ = RecorderMediaProber.EDMONTON_TZ

    AUDIO_EXTENSIONS: Tuple[str, ...] = RecorderMediaProber.AUDIO_EXTENSIONS
    ARCHIVE_EXTENSION: str = RecorderMediaProber.ARCHIVE_EXTENSION
    ROUGH_TRANSCRIPT_FILENAME: str = "recorder_rough.txt"
    IMPORT_RECEIPT_FILENAME: str = "import_receipt.json"
    CONTEXT_FILENAME: str = "context.md"
    ORIGINAL_M4A_FILENAME: str = "original.m4a"

    HASH_CHUNK_BYTES: int = RecorderMediaProber.HASH_CHUNK_BYTES
    MAX_ZIP_ENTRIES: int = RecorderMediaProber.MAX_ZIP_ENTRIES
    MAX_ZIP_UNCOMPRESSED_BYTES: int = (
        RecorderMediaProber.MAX_ZIP_UNCOMPRESSED_BYTES
    )
    MAX_TITLE_SLUG_CHARS: int = RecorderMediaProber.MAX_TITLE_SLUG_CHARS
    GENERIC_STEMS = RecorderMediaProber.GENERIC_STEMS

    _CORP_TOKENS = frozenset(
        {
            "inc", "corp", "ltd", "llp", "llc", "association", "campus", "park",
            "block", "holdings", "ventures", "farms", "research", "compute",
            "system", "systems", "regulator", "hospital", "irrigation", "the",
            "entity", "primer", "alberta", "energy", "travers", "dam", "meeting",
            "context", "joey", "eau", "claire", "regional", "medical",
            "community", "innovation", "southern", "hamlet", "municipal",
            "district",
        }
    )
    _PRIMER_NAME_RE = re.compile(
        r"\b([A-Z][a-z]+(?:\s+[A-Z]\.)?\s+[A-Z][A-Za-z'-]+)\b"
    )

    def __init__(
        self,
        paths: Optional[AudioxWorkspacePaths] = None,
        run_cmd: Optional[Callable[..., subprocess.CompletedProcess]] = None,
        downloads_dir: Optional[Path] = None,
        emit_stdout: bool = True,
    ) -> None:
        """Initialize stager with workspace paths and injectable command seams."""
        self.paths: AudioxWorkspacePaths = paths or AudioxWorkspacePaths()
        self._run_cmd = run_cmd or subprocess.run
        self.downloads_dir: Path = (
            Path(downloads_dir).expanduser().resolve()
            if downloads_dir is not None
            else (Path.home() / "Downloads").resolve()
        )
        self.emit_stdout: bool = emit_stdout

    @classmethod
    def computeFileSha256(cls, file_path: Path) -> str:
        """Compute streaming 64-hex SHA-256 digest of file_path."""
        return RecorderMediaProber.computeFileSha256(file_path)

    @classmethod
    def slugifyTitle(
        cls, raw_stem: str, fallback: str = "Recording"
    ) -> Tuple[str, str]:
        """Derive (TitleSlug, HumanTitle) stripped of Recorder date prefixes."""
        return RecorderMediaProber.slugifyTitle(raw_stem, fallback=fallback)

    def probeMediaMeta(self, media_path: Path) -> Dict[str, Any]:
        """Probe creation_time and duration_sec via injectable ffprobe seam."""
        return RecorderMediaProber.probeMediaMeta(
            media_path, run_cmd=self._run_cmd
        )

    @classmethod
    def deriveEdmontonTimestamp(
        cls,
        filename_hint: str,
        creation_time: str = "",
        mtime_sec: Optional[float] = None,
    ) -> Tuple[datetime, str]:
        """Derive local America/Edmonton datetime and provenance label."""
        return RecorderMediaProber.deriveEdmontonTimestamp(
            filename_hint, creation_time=creation_time, mtime_sec=mtime_sec
        )

    def discoverSources(
        self, source: Optional[Path], scratch_root: Path
    ) -> List[Dict[str, Any]]:
        """Discover direct audio files and safe zip bundles under source."""
        eff_source = source if source is not None else self.downloads_dir
        return RecorderMediaProber.discoverSources(eff_source, scratch_root)

    def _collectExistingDigests(self, audiox_root: Path) -> Dict[str, str]:
        """Collect SHA-256 digests from receipts and original.* audio files."""
        known: Dict[str, str] = {}
        if not audiox_root.is_dir():
            return known
        for item_dir in sorted(audiox_root.rglob("*")):
            if not item_dir.is_dir() or "_legacy_archive" in item_dir.parts:
                continue
            receipt_p = item_dir / self.IMPORT_RECEIPT_FILENAME
            rel_dir = self._formatWorkspaceRel(item_dir)
            if receipt_p.is_file():
                try:
                    rec = json.loads(receipt_p.read_text(encoding="utf-8"))
                    for key in ("source_sha256", "staged_sha256"):
                        val = str(rec.get(key) or "").strip().lower()
                        if len(val) == 64 and val not in known:
                            known[val] = rel_dir
                except (OSError, ValueError):
                    pass
            for orig in sorted(item_dir.glob("original.*")):
                if orig.is_file():
                    digest = self.computeFileSha256(orig)
                    if digest not in known:
                        known[digest] = self._formatWorkspaceRel(orig)
        return known

    @classmethod
    def _extractRosterDefaults(
        cls, cfg: Mapping[str, Any], audiox_root: Path
    ) -> Tuple[str, str, Sequence[Any]]:
        """Extract primary/secondary speaker strings and domainVocab sequence."""
        raw_obj: Dict[str, Any] = {}
        cfg_file = audiox_root / "audiox_project.json"
        if cfg_file.is_file():
            try:
                parsed = json.loads(cfg_file.read_text(encoding="utf-8"))
                if isinstance(parsed, dict):
                    raw_obj = parsed
            except (OSError, ValueError):
                raw_obj = {}
        defs_a = (
            cfg.get("defaults") if isinstance(cfg.get("defaults"), Mapping) else {}
        )
        defs_b = (
            raw_obj.get("defaults")
            if isinstance(raw_obj.get("defaults"), Mapping)
            else {}
        )
        primary = str(
            defs_a.get("primarySpeakers")
            or defs_a.get("primary_speakers")
            or cfg.get("primarySpeakers")
            or cfg.get("primary_speakers")
            or defs_b.get("primarySpeakers")
            or ""
        )
        secondary = str(
            defs_a.get("secondarySpeakers")
            or defs_a.get("secondary_speakers")
            or cfg.get("secondarySpeakers")
            or cfg.get("secondary_speakers")
            or defs_b.get("secondarySpeakers")
            or ""
        )
        vocab = (
            defs_a.get("domainVocab")
            or defs_a.get("domain_vocab")
            or cfg.get("domainVocab")
            or cfg.get("domain_vocab")
            or defs_b.get("domainVocab")
            or ()
        )
        seq_vocab = (
            vocab
            if isinstance(vocab, Sequence) and not isinstance(vocab, str)
            else ()
        )
        return primary, secondary, seq_vocab

    def _loadProjectRoster(
        self, project_name: str, audiox_root: Path
    ) -> Tuple[List[str], List[str]]:
        """Assemble primary speakers and full person roster from config/primer."""
        cfg = AudioxProjectConfig.loadProjectConfig(
            self.paths, project_name=project_name, audio_root=audiox_root
        )
        raw_prim, raw_sec, raw_vocab = self._extractRosterDefaults(
            cfg, audiox_root
        )
        primary = [
            self._sanitizePersonName(s) for s in raw_prim.split(",") if s.strip()
        ]
        roster: List[str] = [p for p in primary if p]
        for sec_item in raw_sec.split(","):
            clean_sec = self._sanitizePersonName(sec_item)
            if clean_sec and clean_sec not in roster:
                roster.append(clean_sec)
        for vocab in raw_vocab:
            cand = self._sanitizePersonName(str(vocab))
            if self._looksLikePersonName(cand) and cand not in roster:
                roster.append(cand)
        resolved = AudioxProjectConfig.resolveContextAttachments(
            self.paths,
            project_name=project_name,
            audio_root=audiox_root,
            primer_only=True,
        )
        primer_paths: List[Path] = [
            Path(p) for p in (resolved.get("absPaths") or ()) if Path(p).is_file()
        ]
        for extra_glob in ("*primer*.md", "*people*.md"):
            for cand_md in sorted(audiox_root.glob(extra_glob)):
                if cand_md.is_file() and cand_md not in primer_paths:
                    primer_paths.append(cand_md)
        for doc_p in primer_paths:
            txt = doc_p.read_text(encoding="utf-8", errors="replace")
            for match in self._PRIMER_NAME_RE.finditer(txt):
                cand = self._sanitizePersonName(match.group(1))
                if self._looksLikePersonName(cand) and cand not in roster:
                    roster.append(cand)
        return [p for p in primary if p], roster

    @classmethod
    def _sanitizePersonName(cls, raw_name: str) -> str:
        """Strip ticks and normalize canonical full names in raw_name."""
        clean = " ".join(
            str(raw_name or "").replace("\x60", "").split()
        ).strip(" ,.;:-")
        clean = re.sub(
            r"\bWade\s+Martin\s+Holst\b", "Wade Holst", clean, flags=re.IGNORECASE
        )
        return re.sub(
            r"\bPaige\s+Fletcher\b", "Paige Holst", clean, flags=re.IGNORECASE
        )

    @classmethod
    def _looksLikePersonName(cls, candidate: str) -> bool:
        """Return True when candidate is a 2-to-3-token capitalized human name."""
        words = [w.strip(".") for w in candidate.split() if w.strip(".")]
        if not (2 <= len(words) <= 3):
            return False
        for word in words:
            if not word[0].isupper() or any(ch.isdigit() for ch in word):
                return False
            if word.lower() in cls._CORP_TOKENS:
                return False
        return True

    def matchSpeakers(
        self,
        project_name: str,
        audiox_root: Path,
        title_text: str,
        rough_text: str = "",
    ) -> List[str]:
        """Match candidate participant names against project primer and vocab."""
        primary, roster = self._loadProjectRoster(project_name, audiox_root)
        norm_title = self._sanitizePersonName(title_text)
        norm_rough = self._sanitizePersonName(rough_text[:24000])
        haystack = f"{norm_title}\n{norm_rough}".lower()
        title_low = norm_title.lower()
        matched: List[str] = [s for s in primary[:1] if s]
        last_counts: Dict[str, int] = {}
        for person in roster:
            last_tok = person.split()[-1].lower()
            last_counts[last_tok] = last_counts.get(last_tok, 0) + 1
        for person in roster:
            low_full = person.lower()
            parts = low_full.split()
            first_tok, last_tok = parts[0], parts[-1]
            full_hit = re.search(rf"\b{re.escape(low_full)}\b", haystack) is not None
            unique_last = (
                len(last_tok) >= 4
                and last_counts.get(last_tok, 0) == 1
                and re.search(rf"\b{re.escape(last_tok)}\b", haystack) is not None
            )
            title_first = (
                len(first_tok) >= 4
                and re.search(rf"\b{re.escape(first_tok)}\b", title_low) is not None
            )
            if (full_hit or unique_last or title_first) and person not in matched:
                matched.append(person)
        return matched

    @staticmethod
    def _formatDurationLabel(duration_sec: Optional[float]) -> str:
        """Format duration_sec as MM:SS or HH:MM:SS (or 'unknown')."""
        if duration_sec is None or duration_sec <= 0:
            return "unknown"
        total = int(round(duration_sec))
        mm, ss = divmod(total, 60)
        hh, mm = divmod(mm, 60)
        return f"{hh:02d}:{mm:02d}:{ss:02d}" if hh > 0 else f"{mm:02d}:{ss:02d}"

    @classmethod
    def renderContextMd(
        cls,
        human_title: str,
        edmonton_dt: datetime,
        duration_sec: Optional[float],
        participants: Sequence[str],
    ) -> str:
        """Render zero-backtick speaker-seeded context.md scaffold."""
        safe_title = str(human_title or "Recording").replace("\x60", "").strip()
        date_str = (
            f"{edmonton_dt.strftime('%Y-%m-%d %H:%M')} {cls.EDMONTON_TZ_NAME}"
        )
        dur_str = cls._formatDurationLabel(duration_sec)
        speakers_str = (
            ", ".join(p.replace("\x60", "") for p in participants if p) or "TBD"
        )
        return "\n".join(
            [
                f"# Meeting Context: {safe_title}",
                "",
                f"- **Date:** {date_str}",
                f"- **Duration:** {dur_str}",
                f"- **Title:** {safe_title}",
                "- **Acoustic Profile:** auto",
                f"- **Candidate Participants:** {speakers_str}",
                "",
                "## Notes & Acoustic Cues",
                "",
                "- Edit participants, spelling notes, or Acoustic Profile above before chunking.",
                "",
            ]
        )

    def _transcodeOrCopyToM4a(self, src_audio: Path, dst_m4a: Path) -> None:
        """Copy .m4a directly or transcode wav/mp3 to 64k AAC original.m4a."""
        dst_m4a.parent.mkdir(parents=True, exist_ok=True)
        tmp_out = dst_m4a.with_name(f".{dst_m4a.stem}.staging.m4a")
        tmp_out.unlink(missing_ok=True)
        if src_audio.suffix.lower() == ".m4a":
            shutil.copy2(src_audio, tmp_out)
        else:
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(src_audio), "-vn", "-c:a", "aac", "-b:a", "64k",
                str(tmp_out),
            ]
            res = self._run_cmd(cmd, capture_output=True, text=True, check=False)
            if res.returncode != 0 or not tmp_out.is_file():
                tmp_out.unlink(missing_ok=True)
                err = (res.stderr or "").strip()[-400:]
                raise RuntimeError(
                    f"ffmpeg transcode failed for {src_audio.name}: {err}"
                )
        tmp_out.replace(dst_m4a)

    def _formatWorkspaceRel(self, target_path: Path) -> str:
        """Format target_path relative to projects_root when contained."""
        root = self.paths.projects_root.resolve()
        resolved = Path(target_path).expanduser().resolve()
        try:
            return resolved.relative_to(root).as_posix()
        except ValueError:
            return resolved.as_posix()

    @staticmethod
    def _allocateItemDir(col_dir: Path, base_folder: str) -> Path:
        """Allocate col_dir/base_folder or a numeric suffix on collision."""
        cand = col_dir / base_folder
        if not cand.exists() or not any(cand.glob("original.*")):
            return cand
        suffix = 2
        while True:
            alt = col_dir / f"{base_folder}-{suffix}"
            if not alt.exists() or not any(alt.glob("original.*")):
                return alt
            suffix += 1

    def _writeStagedArtifacts(
        self,
        item_dir: Path,
        audio_p: Path,
        comp_txt: Optional[Path],
        rough_text: str,
        has_existing_ctx: bool,
        human_title: str,
        edm_dt: datetime,
        ts_source: str,
        duration_sec: Optional[float],
        speakers: Sequence[str],
        src_sha: str,
        origin_label: str,
    ) -> str:
        """Persist original.m4a, optional rough text/context.md, and receipt."""
        item_dir.mkdir(parents=True, exist_ok=True)
        orig_m4a = item_dir / self.ORIGINAL_M4A_FILENAME
        self._transcodeOrCopyToM4a(audio_p, orig_m4a)
        staged_sha = self.computeFileSha256(orig_m4a)
        writer = workspace.AtomicFileWriter
        if comp_txt and comp_txt.is_file():
            writer.write_text_atomic(
                item_dir / self.ROUGH_TRANSCRIPT_FILENAME, rough_text
            )
        if not has_existing_ctx:
            ctx_md = self.renderContextMd(
                human_title, edm_dt, duration_sec, speakers
            )
            writer.write_text_atomic(item_dir / self.CONTEXT_FILENAME, ctx_md)
        receipt = {
            "origin": origin_label,
            "source_sha256": src_sha,
            "staged_sha256": staged_sha,
            "timestamp_edmonton": edm_dt.isoformat(),
            "timestamp_source": ts_source,
            "duration_sec": duration_sec,
            "participants": list(speakers),
        }
        writer.write_text_atomic(
            item_dir / self.IMPORT_RECEIPT_FILENAME,
            json.dumps(receipt, indent=2) + "\n",
        )
        return staged_sha

    def stageCandidate(
        self,
        candidate: Mapping[str, Any],
        project_name: str = DEFAULT_PROJECT,
        collection: str = DEFAULT_COLLECTION,
        known_digests: Optional[Dict[str, str]] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Stage one discovered recording candidate idempotently."""
        audio_p = Path(candidate["audio_path"])
        origin = str(candidate.get("origin_label") or audio_p.name)
        src_sha = self.computeFileSha256(audio_p)
        ax_root = self.paths.defaultAudioxRoot(project_name)
        digests = (
            known_digests
            if known_digests is not None
            else self._collectExistingDigests(ax_root)
        )
        if src_sha in digests:
            return {
                "status": "duplicate",
                "source_sha256": src_sha,
                "existing_rel": digests[src_sha],
                "origin": origin,
                "outputs": [],
            }
        meta = self.probeMediaMeta(audio_p)
        edm_dt, ts_source = self.deriveEdmontonTimestamp(
            str(candidate.get("timestamp_hint") or audio_p.name),
            creation_time=str(meta.get("creation_time") or ""),
            mtime_sec=candidate.get("mtime_sec"),
        )
        slug, human_title = self.slugifyTitle(
            str(candidate.get("title_hint") or audio_p.stem)
        )
        col_dir = self.paths.collectionDir(collection, project_name=project_name)
        item_dir = self._allocateItemDir(
            col_dir, f"{edm_dt.strftime('%Y%m%d-%H%M')}-{slug}"
        )
        orig_m4a = item_dir / self.ORIGINAL_M4A_FILENAME
        ctx_path = item_dir / self.CONTEXT_FILENAME
        raw_comp = candidate.get("companion_txt")
        comp_p = Path(raw_comp) if raw_comp and Path(raw_comp).is_file() else None
        rough_text = (
            comp_p.read_text(encoding="utf-8", errors="replace")
            if comp_p
            else ""
        )
        speakers = self.matchSpeakers(
            project_name, ax_root, human_title, rough_text=rough_text
        )
        has_ctx = ctx_path.is_file() and bool(
            ctx_path.read_text(encoding="utf-8", errors="replace").strip()
        )
        outputs: List[str] = [self._formatWorkspaceRel(orig_m4a)]
        if comp_p is not None:
            outputs.append(
                self._formatWorkspaceRel(
                    item_dir / self.ROUGH_TRANSCRIPT_FILENAME
                )
            )
        if not has_ctx:
            outputs.append(self._formatWorkspaceRel(ctx_path))
        if dry_run:
            digests[src_sha] = outputs[0]
            return {
                "status": "planned",
                "source_sha256": src_sha,
                "timestamp_source": ts_source,
                "item_dir_rel": self._formatWorkspaceRel(item_dir),
                "participants": speakers,
                "outputs": outputs,
            }
        staged_sha = self._writeStagedArtifacts(
            item_dir, audio_p, comp_p, rough_text, has_ctx, human_title,
            edm_dt, ts_source, meta.get("duration_sec"), speakers, src_sha, origin,
        )
        digests[src_sha] = outputs[0]
        digests[staged_sha] = outputs[0]
        return {
            "status": "staged",
            "source_sha256": src_sha,
            "staged_sha256": staged_sha,
            "timestamp_source": ts_source,
            "item_dir_rel": self._formatWorkspaceRel(item_dir),
            "participants": speakers,
            "context_preserved": has_ctx,
            "outputs": outputs,
        }

    def importSource(
        self,
        source: Optional[Path] = None,
        project_name: str = DEFAULT_PROJECT,
        collection: str = DEFAULT_COLLECTION,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Scan source, stage novel recordings idempotently, and emit receipts."""
        ax_root = self.paths.defaultAudioxRoot(project_name)
        known = self._collectExistingDigests(ax_root)
        staged_items: List[Dict[str, Any]] = []
        duplicates: List[Dict[str, Any]] = []
        all_outputs: List[str] = []
        with tempfile.TemporaryDirectory() as scratch_tmp:
            candidates = self.discoverSources(source, Path(scratch_tmp).resolve())
            for cand in candidates:
                res = self.stageCandidate(
                    cand,
                    project_name=project_name,
                    collection=collection,
                    known_digests=known,
                    dry_run=dry_run,
                )
                if res["status"] == "duplicate":
                    duplicates.append(res)
                else:
                    staged_items.append(res)
                    for rel_out in res["outputs"]:
                        if rel_out not in all_outputs:
                            all_outputs.append(rel_out)
                            if self.emit_stdout:
                                print(f"Output: {rel_out}")
        return {
            "project": project_name,
            "collection": collection,
            "dry_run": dry_run,
            "discovered_count": len(staged_items) + len(duplicates),
            "staged_count": len(staged_items),
            "duplicate_count": len(duplicates),
            "staged": staged_items,
            "duplicates": duplicates,
            "outputs": all_outputs,
        }

    # Compatibility alias for computeFileSha256 until CLEAN-SHIMS.
    compute_file_sha256 = computeFileSha256
    # Compatibility alias for slugifyTitle until CLEAN-SHIMS.
    slugify_title = slugifyTitle
    # Compatibility alias for probeMediaMeta until CLEAN-SHIMS.
    probe_media_meta = probeMediaMeta
    # Compatibility alias for deriveEdmontonTimestamp until CLEAN-SHIMS.
    derive_edmonton_timestamp = deriveEdmontonTimestamp
    # Compatibility alias for discoverSources until CLEAN-SHIMS.
    discover_sources = discoverSources
    # Compatibility alias for matchSpeakers until CLEAN-SHIMS.
    match_speakers = matchSpeakers
    # Compatibility alias for renderContextMd until CLEAN-SHIMS.
    render_context_md = renderContextMd
    # Compatibility alias for stageCandidate until CLEAN-SHIMS.
    stage_candidate = stageCandidate
    # Compatibility alias for importSource until CLEAN-SHIMS.
    import_source = importSource
