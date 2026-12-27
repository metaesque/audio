"""Idempotent layout migrator and synthesis reversioner for data/audiox."""

import json
import os
from pathlib import Path
import re
import shutil
import sys
from typing import Any, Dict, List, Optional, Tuple

_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # AtomicFileWriter  # noqa: E402

from .AudioxWorkspacePaths import AudioxWorkspacePaths  # noqa: E402
from .SymlinkMaintainer import SymlinkMaintainer  # noqa: E402


class AudioxLayoutMigrator:
    """Migrates data/{audio,youtube} trees and reversions _v<N> syntheses."""

    MEETING_DIR_RE = re.compile(r"^\d{8}-\d{4}-.+")
    DATED_YT_STEM_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})-([A-Za-z0-9_-]{11})$")
    BARE_YT_STEM_RE = re.compile(r"^([A-Za-z0-9_-]{11})$")
    FRONTMATTER_VIDEO_ID_RE = re.compile(
        r'^video_id:\s*["\']?([A-Za-z0-9_-]{11})["\']?', re.MULTILINE
    )
    FRONTMATTER_PUB_DATE_RE = re.compile(
        r'^publish_date:\s*["\']?(\d{4})-(\d{2})-(\d{2})["\']?', re.MULTILINE
    )
    FRONTMATTER_TITLE_RE = re.compile(
        r'^title:\s*["\']?(.*?)["\']?\s*$', re.MULTILINE
    )
    SLUG_WORD_RE = re.compile(r"[^a-z0-9]+")
    SUMMARY_VER_RE = re.compile(r"^summary_v(\d+)\.md$", re.IGNORECASE)
    VERBATIM_HEADING_RE = re.compile(
        r"(?:^|\n)(#\s+Verbatim Master Transcript\b[\s\S]*)$", re.IGNORECASE
    )
    YT_PENDING_SECTION_RE = re.compile(
        r"\n---\s*\n+##\s+HCIP Strategic Synthesis[^\n]*\n+"
        r"\x3c!--\s*HCIP_ANALYSIS_INSERT_POINT\s*--\x3e\s*\n*"
        r"(?:\*\(Pending[^\n]*\*\s*\n*)?",
        re.IGNORECASE,
    )
    YT_VERBATIM_SECTION_RE = re.compile(
        r"(##\s+Verbatim Time-Coded Transcript\s*\n+```text\n[\s\S]*?\n```)",
        re.IGNORECASE,
    )
    YT_INLINE_SYNTHESIS_RE = re.compile(
        r"\n---\s*\n+(#{1,2}\s+HCIP[^\n]*Synthesis[\s\S]*?)"
        r"(?=\n---\s*\n+##\s+Verbatim Time-Coded Transcript\b)",
        re.IGNORECASE,
    )
    YT_SECTION_2_SPLIT_RE = re.compile(
        r"\n(?:---\s*\n+)?(?=#{2,3}\s+(?:2\.|Part\s+2\b|"
        r"Technical,\s+Thermodynamic|HCIP\s+Strategic\s+Impact))",
        re.IGNORECASE,
    )
    SKIP_DIR_NAMES = frozenset(
        {"_legacy_archive", "legacy", "old", ".git", "__pycache__"}
    )
    STUB_MARKER_PREFIX = "# Extracted Strategic Synthesis & Takeaways"
    MAX_TITLE_SLUG_LEN: int = 48
    DEFAULT_HCIP_VOCAB = (
        "HCIP", "Regional Ag-Energy Corp.", "Regional Compute Corp.",
        "Regional Ventures Inc.", "Metaxy Research Inc.", "Vera Rubin NVL72",
        "DSX POD", "MD of Taber", "BRID", "HSGA", "FortisAlberta", "MNP LLP",
        "Stringam LLP",
    )

    @classmethod
    def slugifyTitle(
        cls, raw_title: str, max_len: int = MAX_TITLE_SLUG_LEN
    ) -> str:
        """Convert video title into a compact lowercase underscore slug."""
        cleaned = cls.SLUG_WORD_RE.sub("_", (raw_title or "").lower()).strip("_")
        if not cleaned:
            return "video"
        if len(cleaned) <= max_len:
            return cleaned
        clipped = cleaned[:max_len].rstrip("_")
        last_sep = clipped.rfind("_")
        return clipped[:last_sep] if last_sep >= 16 else (clipped or "video")

    @classmethod
    def deriveYoutubeFolderName(
        cls, yyyymmdd: str, video_id: str, title: str
    ) -> str:
        """Return canonical <YYYYmmdd>-<ytcode>-<title_slug> folder name."""
        ok = bool(re.fullmatch(r"\d{8}", yyyymmdd or ""))
        safe_date = yyyymmdd if ok else "00000000"
        return f"{safe_date}-{video_id}-{cls.slugifyTitle(title)}"

    @classmethod
    def splitCombinedSynthesisText(cls, combined_syn: str) -> Tuple[str, str]:
        """Split a combined synthesis block into (summary_md, actions_md)."""
        cleaned = combined_syn.strip()
        m_sec2 = cls.YT_SECTION_2_SPLIT_RE.search(cleaned)
        if m_sec2:
            summary_md = cleaned[: m_sec2.start()].strip()
            actions_body = cleaned[m_sec2.end() :].strip()
            hdr = "# Strategic Impact, Meta-Trends, Deltas & Action Items\n\n"
            actions_md = (
                actions_body if actions_body.startswith("# ") else hdr + actions_body
            )
            return summary_md + "\n", actions_md + "\n"

        actions_md = (
            f"{cls.STUB_MARKER_PREFIX}\n\n"
            "* Pre-v2.0 single-section synthesis is preserved in full inside "
            "the paired summary.md artifact for this item.\n"
            "* Run Step 3 Synthesis in audiox against your target "
            "specification version whenever you want dedicated delta sections "
            "regenerated.\n"
        )
        return cleaned + "\n", actions_md

    @classmethod
    def splitYoutubeMarkdown(
        cls, raw_md: str
    ) -> Tuple[str, Optional[str], Optional[str]]:
        """Split a legacy YouTube .md file into transcript, summary, actions."""
        text = raw_md.replace("\r\n", "\n")
        inline_syn = ""
        eof_syn = ""

        m_inline = cls.YT_INLINE_SYNTHESIS_RE.search(text)
        if m_inline and "HCIP_ANALYSIS_INSERT_POINT" not in m_inline.group(1):
            inline_syn = m_inline.group(1).strip()
            text = text[: m_inline.start()] + text[m_inline.end() :]

        text = cls.YT_PENDING_SECTION_RE.sub("\n", text)
        m_verb = cls.YT_VERBATIM_SECTION_RE.search(text)
        if m_verb:
            after_fence = text[m_verb.end() :].strip()
            if after_fence:
                eof_syn = after_fence
                text = text[: m_verb.end()].rstrip() + "\n"

        pure_transcript = re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"
        combined_syn = "\n\n".join(s for s in (inline_syn, eof_syn) if s).strip()
        if not combined_syn:
            return pure_transcript, None, None
        sum_md, act_md = cls.splitCombinedSynthesisText(combined_syn)
        return pure_transcript, sum_md, act_md

    @classmethod
    def buildDefaultHcipProjectConfig(
        cls, legacy_ctx: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Build canonical hcip/data/audio/audiox_project.json config."""
        ctx = legacy_ctx or {}
        vocab = list(ctx.get("domainVocab") or cls.DEFAULT_HCIP_VOCAB)
        prim = str(ctx.get("primarySpeakers") or "Wade Holst, Todd Holst")
        sec = str(ctx.get("secondarySpeakers") or "")
        return {
            "schemaVersion": 1,
            "projectId": "hcip",
            "projectLabel": "Campus Innovation Park (HCIP)",
            "versionDetectPrefix": "hcip_",
            "defaultChunkModel": "Carbon Low",
            "contextAttachments": [
                {"pattern": "hcip_llm_v{VER}.md", "required": True},
                {"pattern": "hcip_master_v{VER}_addendum.md", "required": False},
                {"pattern": "meta_operations_manual.md", "required": False},
                {"pattern": "mail/VENDOR_QUOTES_VS_BOM.md", "required": False},
                {"pattern": "tasks/hcip_todo_v{VER}.md", "required": False},
            ],
            "defaults": {
                "primarySpeakers": prim,
                "secondarySpeakers": sec,
                "domainVocab": vocab,
            },
            "profiles": {
                "meeting": {
                    "label": "First-Party Stakeholder / Vendor Meeting",
                    "chunkModel": "Carbon Low",
                    "synthesisModel": "Carbon High",
                    "targetCharsMin": 22000,
                    "targetCharsMax": 30000,
                },
                "external_digest": {
                    "label": "External YouTube / Podcast Intelligence Digest",
                    "chunkModel": "Carbon Low",
                    "synthesisModel": "Carbon Medium",
                    "targetCharsMin": 16000,
                    "targetCharsMax": 24000,
                },
            },
            "collections": {
                "meetings": {
                    "label": "Recorded Meetings & Vendor Calls",
                    "profile": "meeting",
                    "includeInMeetingsBundle": True,
                },
                "moonshots": {
                    "label": "Moonshots with Peter Diamandis",
                    "profile": "external_digest",
                    "includeInMeetingsBundle": False,
                },
                "misc": {
                    "label": "Ad-Hoc Industry & Technical Videos",
                    "profile": "external_digest",
                    "includeInMeetingsBundle": False,
                },
            },
        }

    @classmethod
    def _reanchorMoveDir(cls, src_dir: Path, dst_dir: Path, dry_run: bool) -> None:
        """Move src_dir to dst_dir while preserving relative external links."""
        symlink_targets: Dict[str, Path] = {}
        src_resolved = str(src_dir.resolve())
        for entry in src_dir.iterdir():
            if entry.is_symlink():
                raw_link = os.readlink(entry)
                if not os.path.isabs(raw_link):
                    target = (src_dir / raw_link).resolve()
                    if target.exists() and not str(target).startswith(src_resolved):
                        symlink_targets[entry.name] = target
        if dry_run:
            return
        dst_dir.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src_dir), str(dst_dir))
        for link_name, abs_target in symlink_targets.items():
            link_path = dst_dir / link_name
            rel_from_new = os.path.relpath(abs_target, start=dst_dir)
            if link_path.exists() or link_path.is_symlink():
                link_path.unlink()
            os.symlink(rel_from_new, link_path)

    @classmethod
    def _findHighestLegacySummary(cls, meeting_dir: Path) -> Optional[Path]:
        """Return highest non-empty legacy summary_v<K>.md in meeting_dir."""
        best_ver, best_path = -1, None
        for entry in meeting_dir.iterdir():
            if not entry.is_symlink() and entry.is_file():
                m = cls.SUMMARY_VER_RE.match(entry.name)
                if m and entry.stat().st_size > 0 and int(m.group(1)) > best_ver:
                    best_ver, best_path = int(m.group(1)), entry
        return best_path

    @staticmethod
    def _readTrimmed(path: Path) -> str:
        """Read stripped UTF-8 text from path when it is an existing file."""
        if not path.is_file():
            return ""
        return path.read_text(encoding="utf-8", errors="replace").strip()

    @classmethod
    def _stitchMeetingConversation(
        cls, meeting_dir: Path, version: int
    ) -> Optional[str]:
        """Build conversation_v<N>.md when absent and sync item symlink."""
        ctx_p = meeting_dir / "context.md"
        conv_ver_p = meeting_dir / f"conversation_v{version}.md"
        c_txt = ""
        if ctx_p.is_file() and not ctx_p.is_symlink():
            raw_ctx = cls._readTrimmed(ctx_p)
            if raw_ctx:
                c_txt = (
                    "\x3c!-- === AUDIOX_ITEM_CONTEXT_START === --\x3e\n"
                    "# Authoritative User-Provided Context (context.md)\n\n"
                    f"{raw_ctx}\n"
                    "\x3c!-- === AUDIOX_ITEM_CONTEXT_END === --\x3e"
                )
        s_txt = cls._readTrimmed(meeting_dir / "summary.md")
        a_txt = cls._readTrimmed(meeting_dir / f"actions_v{version}.md")
        m_txt = cls._readTrimmed(meeting_dir / f"meta_v{version}.md")
        t_txt = cls._readTrimmed(meeting_dir / "transcript.md")
        sections = [
            x for x in (c_txt, s_txt, a_txt, "" if s_txt else m_txt, t_txt) if x
        ]
        built: Optional[str] = None
        if sections and not conv_ver_p.is_file():
            workspace.AtomicFileWriter.write_text_atomic(
                conv_ver_p, "\n\n---\n\n".join(sections) + "\n"
            )
            built = f"built {conv_ver_p.name}"
        SymlinkMaintainer.syncItemSymlink(
            meeting_dir, dry_run=False, replace_regular_file=True
        )
        return built

    @classmethod
    def _normalizeMeetingFiles(
        cls, meeting_dir: Path, version: int, dry_run: bool
    ) -> Dict[str, Any]:
        """Normalize a meeting folder to transcript.md + summary.md + actions."""
        actions_taken: List[str] = []
        trans_p = meeting_dir / "transcript.md"
        conv_p = meeting_dir / "conversation.md"
        writer = workspace.AtomicFileWriter

        if not trans_p.is_file() and conv_p.is_file() and not conv_p.is_symlink():
            conv_raw = cls._readTrimmed(conv_p)
            m_verb = cls.VERBATIM_HEADING_RE.search(conv_raw)
            extracted = m_verb.group(1).strip() if m_verb else conv_raw
            if extracted:
                if not dry_run:
                    writer.write_text_atomic(trans_p, extracted + "\n")
                actions_taken.append("extracted transcript.md")

        sum_p = meeting_dir / "summary.md"
        exec_sum_p = meeting_dir / "executive_summary.md"
        act_ver_p = meeting_dir / f"actions_v{version}.md"
        meta_ver_p = meeting_dir / f"meta_v{version}.md"
        has_sum = sum_p.is_file() and not sum_p.is_symlink() and sum_p.stat().st_size > 0
        if has_sum:
            if exec_sum_p.is_file():
                if not dry_run:
                    exec_sum_p.unlink()
                actions_taken.append("removed superseded executive_summary.md")
        elif exec_sum_p.is_file() and exec_sum_p.stat().st_size > 0:
            if not dry_run:
                exec_sum_p.rename(sum_p)
            actions_taken.append("executive_summary.md -> summary.md")
        else:
            leg_sum = cls._findHighestLegacySummary(meeting_dir)
            if leg_sum is not None:
                if not dry_run:
                    writer.write_text_atomic(sum_p, cls._readTrimmed(leg_sum) + "\n")
                actions_taken.append(f"{leg_sum.name} -> summary.md")

        for old_act in ("actions.md", "action_items.md"):
            p = meeting_dir / old_act
            if p.is_file() and not act_ver_p.is_file():
                if not dry_run:
                    p.rename(act_ver_p)
                actions_taken.append(f"{old_act} -> {act_ver_p.name}")
            elif p.is_file() and act_ver_p.is_file() and not dry_run:
                p.unlink()

        old_meta = meeting_dir / "meta.md"
        if old_meta.is_file() and not meta_ver_p.is_file():
            if not dry_run:
                old_meta.rename(meta_ver_p)
            actions_taken.append(f"meta.md -> {meta_ver_p.name}")

        if not dry_run:
            built = cls._stitchMeetingConversation(meeting_dir, version)
            if built:
                actions_taken.append(built)
        else:
            actions_taken.append(
                f"would sync conversation.md -> conversation_v{version}.md"
            )
        return {"dir": meeting_dir.name, "actions": actions_taken}

    @classmethod
    def _migrateYoutubeMdFile(
        cls, md_file: Path, dest_channel_dir: Path, version: int,
        dry_run: bool, keep_legacy_youtube: bool = False,
    ) -> Dict[str, Any]:
        """Convert one legacy <channel>/<date>-<ytcode>.md into an item dir."""
        raw_text = md_file.read_text(encoding="utf-8", errors="replace")
        head_slice = raw_text[:2000]
        vid, yyyymmdd = "", "00000000"
        m_stem = cls.DATED_YT_STEM_RE.match(md_file.stem)
        if m_stem:
            yyyymmdd = f"{m_stem.group(1)}{m_stem.group(2)}{m_stem.group(3)}"
            vid = m_stem.group(4)
        elif cls.BARE_YT_STEM_RE.match(md_file.stem):
            vid = md_file.stem
        if not vid:
            m_vid = cls.FRONTMATTER_VIDEO_ID_RE.search(head_slice)
            vid = m_vid.group(1) if m_vid else md_file.stem[:11]
        if yyyymmdd == "00000000":
            m_dt = cls.FRONTMATTER_PUB_DATE_RE.search(head_slice)
            if m_dt:
                yyyymmdd = f"{m_dt.group(1)}{m_dt.group(2)}{m_dt.group(3)}"
        m_title = cls.FRONTMATTER_TITLE_RE.search(head_slice)
        title = m_title.group(1).strip() if m_title else md_file.stem

        folder_name = cls.deriveYoutubeFolderName(yyyymmdd, vid, title)
        item_dir = dest_channel_dir / folder_name
        pure_trans, sum_md, act_md = cls.splitYoutubeMarkdown(raw_text)
        had_synthesis = bool(sum_md and act_md)
        writer = workspace.AtomicFileWriter

        if not dry_run:
            item_dir.mkdir(parents=True, exist_ok=True)
            writer.write_text_atomic(item_dir / "transcript.md", pure_trans)
            if sum_md and act_md:
                writer.write_text_atomic(item_dir / "summary.md", sum_md)
                writer.write_text_atomic(item_dir / f"actions_v{version}.md", act_md)
                combined = "\n\n---\n\n".join(
                    [sum_md.strip(), act_md.strip(), pure_trans.strip()]
                )
                writer.write_text_atomic(
                    item_dir / f"conversation_v{version}.md", combined + "\n"
                )
                SymlinkMaintainer.syncItemSymlink(
                    item_dir, dry_run=False, replace_regular_file=True
                )
            if not keep_legacy_youtube:
                md_file.unlink()
        return {
            "source_file": md_file.name,
            "dest_folder": folder_name,
            "split_synthesis": had_synthesis,
        }

    @classmethod
    def _walkReversionRenames(
        cls, cur_dir: Path, root: Path, file_re: re.Pattern[str], to_ver: int,
        dry_run: bool, overwrite: bool, renamed: List[Tuple[str, str]],
        touched: List[Path],
    ) -> None:
        """Recursively rename matching _v<from> artifacts under cur_dir."""
        mutated = False
        for entry in sorted(cur_dir.iterdir(), key=lambda p: p.name):
            if entry.is_dir():
                if not entry.name.startswith(".") and entry.name not in cls.SKIP_DIR_NAMES:
                    cls._walkReversionRenames(
                        entry, root, file_re, to_ver, dry_run, overwrite, renamed, touched
                    )
                continue
            if entry.is_symlink() or not entry.is_file():
                continue
            m = file_re.match(entry.name)
            if not m:
                continue
            dst_path = cur_dir / f"{m.group('prefix')}_v{to_ver}{m.group('suffix')}"
            if dst_path.exists() and not overwrite:
                continue
            renamed.append((str(entry.relative_to(root)), str(dst_path.relative_to(root))))
            mutated = True
            if not dry_run:
                entry.replace(dst_path)
        if mutated:
            touched.append(cur_dir)

    @classmethod
    def _resplitStubIfNeeded(
        cls, item_dir: Path, root: Path, from_ver: int, to_ver: int,
        dry_run: bool, resplit_dirs: List[str],
    ) -> None:
        """Re-split single-section stub syntheses during reversioning."""
        if dry_run:
            old_txt = cls._readTrimmed(item_dir / f"actions_v{from_ver}.md")
            if old_txt.startswith(cls.STUB_MARKER_PREFIX):
                resplit_dirs.append(str(item_dir.relative_to(root)))
            return
        unver_sum = item_dir / "summary.md"
        sum_p = unver_sum if unver_sum.is_file() else (item_dir / f"summary_v{to_ver}.md")
        act_p = item_dir / f"actions_v{to_ver}.md"
        if not (sum_p.is_file() and act_p.is_file()):
            return
        if not cls._readTrimmed(act_p).startswith(cls.STUB_MARKER_PREFIX):
            return
        new_sum, new_act = cls.splitCombinedSynthesisText(cls._readTrimmed(sum_p))
        writer = workspace.AtomicFileWriter
        writer.write_text_atomic(sum_p, new_sum)
        writer.write_text_atomic(act_p, new_act)
        t_txt = cls._readTrimmed(item_dir / "transcript.md")
        if t_txt:
            joined = "\n\n---\n\n".join([new_sum.strip(), new_act.strip(), t_txt])
            writer.write_text_atomic(item_dir / f"conversation_v{to_ver}.md", joined + "\n")
        resplit_dirs.append(str(item_dir.relative_to(root)))

    @classmethod
    def reversionSyntheses(
        cls, audiox_root: Path, from_version: int = 10, to_version: int = 9,
        dry_run: bool = True, overwrite: bool = False, resplit_stubs: bool = True,
    ) -> Dict[str, Any]:
        """Rename *_v<from>.* files under audiox_root to *_v<to>.* and sync."""
        resolved_root = Path(audiox_root).expanduser().resolve()
        if not resolved_root.is_dir():
            raise FileNotFoundError(f"audiox root not found: {resolved_root}")
        from_v, to_v = int(from_version), int(to_version)
        file_re = re.compile(
            rf"^(?P<prefix>.+)_v{from_v}(?P<suffix>(?:\.partial)?\.[^.]+)$"
        )
        renamed_files: List[Tuple[str, str]] = []
        resplit_dirs: List[str] = []
        touched_dirs: List[Path] = []
        cls._walkReversionRenames(
            resolved_root, resolved_root, file_re, to_v, dry_run, overwrite,
            renamed_files, touched_dirs,
        )
        symlinks_synced = 0
        for item_dir in touched_dirs:
            if resplit_stubs:
                cls._resplitStubIfNeeded(
                    item_dir, resolved_root, from_v, to_v, dry_run, resplit_dirs
                )
            sym_res = SymlinkMaintainer.syncItemSymlink(
                item_dir, dry_run=dry_run, replace_regular_file=True
            )
            if sym_res["updated"]:
                symlinks_synced += 1
        return {
            "dry_run": dry_run, "audiox_root": resolved_root,
            "from_version": from_v, "to_version": to_v,
            "renamed_count": len(renamed_files), "renamed_files": renamed_files,
            "resplit_count": len(resplit_dirs), "resplit_dirs": resplit_dirs,
            "symlinks_synced": symlinks_synced,
        }

    @classmethod
    def _migrateMeetingsTree(
        cls, paths: AudioxWorkspacePaths, audiox_root: Path, meetings_dir: Path,
        legacy_audio: Path, eff_ver: int, dry_run: bool,
    ) -> List[Dict[str, Any]]:
        """Move and normalize legacy data/audio and existing meetings folders."""
        migrated: List[Dict[str, Any]] = []
        if not dry_run:
            meetings_dir.mkdir(parents=True, exist_ok=True)
        if legacy_audio.is_dir():
            for entry in sorted(legacy_audio.iterdir(), key=lambda p: p.name):
                if entry.is_dir() and cls.MEETING_DIR_RE.match(entry.name):
                    dst = meetings_dir / entry.name
                    if not dst.exists():
                        cls._reanchorMoveDir(entry, dst, dry_run=dry_run)
                    target = entry if dry_run else dst
                    migrated.append(cls._normalizeMeetingFiles(target, eff_ver, dry_run))
                elif entry.is_file() and (
                    entry.name.endswith("_meetings_bundle.md")
                    or entry.name == paths.LEGACY_CONTEXT_FILENAME
                ):
                    dst_f = audiox_root / entry.name
                    if not dry_run and not dst_f.exists():
                        shutil.move(str(entry), str(dst_f))
        if meetings_dir.is_dir():
            seen = {m["dir"] for m in migrated}
            for entry in sorted(meetings_dir.iterdir(), key=lambda p: p.name):
                if entry.is_dir() and cls.MEETING_DIR_RE.match(entry.name) and entry.name not in seen:
                    migrated.append(cls._normalizeMeetingFiles(entry, eff_ver, dry_run))
        return migrated

    @classmethod
    def _migrateYoutubeTree(
        cls, paths: AudioxWorkspacePaths, audiox_root: Path, legacy_yt: Path,
        eff_ver: int, dry_run: bool, keep_legacy_youtube: bool,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, str]]:
        """Convert legacy data/youtube channel files into audiox item folders."""
        migrated_yt: List[Dict[str, Any]] = []
        channels: Dict[str, str] = {}
        if not legacy_yt.is_dir():
            return migrated_yt, channels
        leg_ch = legacy_yt / paths.CHANNELS_JSON_FILENAME
        dst_ch = audiox_root / paths.CHANNELS_JSON_FILENAME
        if leg_ch.is_file():
            try:
                ch_obj = json.loads(leg_ch.read_text(encoding="utf-8"))
                for slug, cfg in (ch_obj.get("channels") or {}).items():
                    channels[slug] = str(cfg.get("label") or slug)
            except (OSError, ValueError):
                pass
            if not dry_run and not dst_ch.is_file():
                if keep_legacy_youtube:
                    shutil.copy2(leg_ch, dst_ch)
                else:
                    shutil.move(str(leg_ch), str(dst_ch))
        for ch_dir in sorted(legacy_yt.iterdir(), key=lambda p: p.name):
            if not ch_dir.is_dir() or ch_dir.name.startswith((".", "_")):
                continue
            ch_slug = ch_dir.name
            channels.setdefault(ch_slug, ch_slug)
            for md_file in sorted(ch_dir.glob("*.md")):
                yt_res = cls._migrateYoutubeMdFile(
                    md_file, audiox_root / ch_slug, eff_ver, dry_run, keep_legacy_youtube
                )
                yt_res["channel"] = ch_slug
                migrated_yt.append(yt_res)
            if not dry_run and not keep_legacy_youtube:
                try:
                    if not any(ch_dir.iterdir()):
                        ch_dir.rmdir()
                except OSError:
                    pass
        return migrated_yt, channels

    @classmethod
    def migrateProject(
        cls, paths: AudioxWorkspacePaths, project_name: str = "hcip",
        version: Optional[int] = None, dry_run: bool = True,
        keep_legacy_youtube: bool = False,
    ) -> Dict[str, Any]:
        """Migrate <project>/data/{audio,youtube} into <project>/data/audio/."""
        eff_ver = version or paths.detectProjectVersion(project_name, default_ver=11)
        audiox_root = paths.defaultAudioxRoot(project_name)
        meetings_dir = audiox_root / paths.MEETINGS_COLLECTION_NAME
        legacy_audio = paths.legacyAudioRoot(project_name)
        legacy_yt = paths.legacyYoutubeRoot(project_name)

        legacy_ctx: Dict[str, Any] = {}
        for cand in (
            legacy_audio / paths.LEGACY_CONTEXT_FILENAME,
            audiox_root / paths.LEGACY_CONTEXT_FILENAME,
        ):
            if cand.is_file():
                try:
                    legacy_ctx = json.loads(cand.read_text(encoding="utf-8"))
                    break
                except (OSError, ValueError):
                    pass

        migrated_meetings = cls._migrateMeetingsTree(
            paths, audiox_root, meetings_dir, legacy_audio, eff_ver, dry_run
        )
        migrated_youtube, channels = cls._migrateYoutubeTree(
            paths, audiox_root, legacy_yt, eff_ver, dry_run, keep_legacy_youtube
        )

        proj_cfg_path = audiox_root / paths.PROJECT_CONFIG_FILENAME
        wrote_project_json = not proj_cfg_path.is_file()
        if wrote_project_json:
            cfg = cls.buildDefaultHcipProjectConfig(legacy_ctx)
            if project_name != "hcip":
                cfg["projectId"] = project_name
                cfg["projectLabel"] = project_name.upper()
                cfg["versionDetectPrefix"] = f"{project_name}_"
                cfg["contextAttachments"] = []
            for ch_slug, ch_lbl in channels.items():
                cfg["collections"].setdefault(
                    ch_slug,
                    {
                        "label": ch_lbl, "profile": "external_digest",
                        "includeInMeetingsBundle": False,
                    },
                )
            if not dry_run:
                workspace.AtomicFileWriter.write_json_atomic(proj_cfg_path, cfg)

        if not dry_run:
            for old_root in (legacy_audio, legacy_yt):
                if old_root.is_dir():
                    try:
                        if not any(p for p in old_root.iterdir() if p.name != ".DS_Store"):
                            (old_root / ".DS_Store").unlink(missing_ok=True)
                            old_root.rmdir()
                    except OSError:
                        pass
        return {
            "dry_run": dry_run, "project": project_name, "version": eff_ver,
            "audiox_root": audiox_root, "meetings_migrated": migrated_meetings,
            "youtube_migrated": migrated_youtube, "wrote_project_json": wrote_project_json,
        }

    # Compatibility alias for slugifyTitle until CLEAN-SHIMS.
    slugify_title = slugifyTitle
    # Compatibility alias for deriveYoutubeFolderName until CLEAN-SHIMS.
    derive_youtube_folder_name = deriveYoutubeFolderName
    # Compatibility alias for splitCombinedSynthesisText until CLEAN-SHIMS.
    split_combined_synthesis_text = splitCombinedSynthesisText
    # Compatibility alias for splitYoutubeMarkdown until CLEAN-SHIMS.
    split_youtube_markdown = splitYoutubeMarkdown
    # Compatibility alias for buildDefaultHcipProjectConfig until CLEAN-SHIMS.
    build_default_hcip_project_config = buildDefaultHcipProjectConfig
    # Compatibility alias for reversionSyntheses until CLEAN-SHIMS.
    reversion_syntheses = reversionSyntheses
    # Compatibility alias for migrateProject until CLEAN-SHIMS.
    migrate_project = migrateProject
