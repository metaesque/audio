"""Standalone collapsible HTML5 renderer for audiox conversation.md artifacts."""

import hashlib
import html
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from mxy.audio import core  # AudioxWorkspacePaths
from mxy.core import workspace  # AtomicFileWriter

from .ConversationDomBuilder import ConversationDomBuilder
from .ConversationHtmlTheme import ConversationHtmlTheme
from .ConversationMarkdownParser import ConversationMarkdownParser
from .ConversationSectionLayout import ConversationSectionLayout


class ConversationHtmlRenderer:
    """Compiles conversation.md into collapsible, backtick-cleaned HTML5."""

    CONVERSATION_MD = "conversation.md"
    CONVERSATION_HTML = "conversation.html"
    CONVERSATION_VER_RE = re.compile(r"^conversation_v(\d+)\.md$", re.IGNORECASE)
    SKIP_DIR_NAMES = frozenset(
        {"_legacy_archive", "legacy", "old", ".git", "__pycache__"}
    )

    @staticmethod
    def _el(tag: str, body: str = "", **attrs: Any) -> str:
        return ConversationHtmlTheme.buildElement(tag, body, **attrs)

    @staticmethod
    def parseTimestampSeconds(raw_ts: str) -> int:
        """Convert MM:SS or HH:MM:SS into integer seconds."""
        return ConversationMarkdownParser.parseTimestampSeconds(raw_ts)

    @staticmethod
    def resolveNearestTurnSecond(
        target_sec: int, turn_seconds: Sequence[int]
    ) -> Optional[int]:
        """Return the largest recorded transcript turn second <= target_sec."""
        return ConversationMarkdownParser.resolveNearestTurnSecond(
            target_sec, turn_seconds
        )

    @classmethod
    def stripSingleMatchedBackticks(cls, text: str) -> str:
        """Strip matched single backticks while preserving 2+ backticks."""
        return ConversationMarkdownParser.stripSingleMatchedBackticks(text)

    @classmethod
    def renderInline(
        cls,
        raw_text: str,
        turn_seconds: Sequence[int] = (),
        link_timestamps: bool = True,
        style_stage_cues: bool = False,
    ) -> str:
        """Render inline Markdown while stripping all matched single backticks."""
        return ConversationDomBuilder.renderInline(
            raw_text,
            turn_seconds=turn_seconds,
            link_timestamps=link_timestamps,
            style_stage_cues=style_stage_cues,
        )

    @classmethod
    def splitTableRow(cls, line: str) -> List[str]:
        """Split a Markdown pipe-table row into cells respecting backticks."""
        return ConversationMarkdownParser.splitTableRow(line)

    @classmethod
    def parseMarkdownBlocks(cls, markdown_text: str) -> List[Dict[str, Any]]:
        """Parse conversation.md text into structured block dictionaries."""
        return ConversationMarkdownParser.parseMarkdownBlocks(markdown_text)

    @classmethod
    def buildSectionTree(
        cls, blocks: Sequence[Dict[str, Any]]
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Arrange flat blocks into (preamble_blocks, nested_section_nodes)."""
        return ConversationDomBuilder.buildSectionTree(blocks)

    @classmethod
    def _annotatePillarRoots(
        cls, roots: Sequence[Dict[str, Any]], collapse_transcript: bool
    ) -> Tuple[int, int]:
        total_subsecs = 0
        total_turns = 0
        for root in roots:
            metrics = ConversationDomBuilder.computeSectionMetrics(root)
            total_subsecs += metrics["subsecs"]
            total_turns += metrics["turns"]
            hint = "\n".join(
                str(child.get("text") or child.get("code") or "")
                for child in root["children"][:8]
                if child["type"] != "section"
            )
            if metrics["turns"] > 0 and root["pillar"] == "section":
                root["pillar"] = "transcript"
                root["pillar_badge"] = "Verbatim Transcript"
            else:
                root["pillar"], root["pillar_badge"] = (
                    ConversationSectionLayout.classifyPillar(
                        root["clean_title"], hint
                    )
                )
        has_summary = any(r["pillar"] == "summary" for r in roots)
        for idx, root in enumerate(roots):
            root["default_open"] = ConversationSectionLayout.shouldExpandSection(
                root["pillar"], 1, idx, has_summary, collapse_transcript
            )
        return total_subsecs, total_turns

    @classmethod
    def _buildHeroAndBadges(
        cls,
        meta: Dict[str, str],
        eff_title: str,
        root_count: int,
        total_subsecs: int,
        total_turns: int,
    ) -> Tuple[str, str]:
        badges = [
            cls._el("span", val, cls=cls_name)
            for val, cls_name in (
                (meta["collection"], "meta-pill"),
                (meta["date_display"], "meta-pill"),
                (meta["version"], "meta-pill ver-pill"),
            )
            if val
        ]
        hero_stats = [
            cls._el("span", f"{root_count} pillars", cls="meta-pill"),
            cls._el("span", f"{total_subsecs} subsections", cls="meta-pill"),
        ]
        if total_turns > 0:
            hero_stats.append(
                cls._el("span", f"{total_turns} dialogue turns", cls="meta-pill")
            )
        folder_lbl = (
            f"{meta['collection']}/{meta['item_name']}"
            if (meta["collection"] and meta["item_name"])
            else (meta["item_name"] or eff_title)
        )
        hero_html = cls._el(
            "div",
            cls._el("span", html.escape(folder_lbl), cls="hero-folder")
            + cls._el("div", "".join(hero_stats), cls="hero-stats"),
            cls="hero-card",
        )
        return "".join(badges), hero_html

    @classmethod
    def renderMarkdownToHtml(
        cls,
        markdown_text: str,
        title: Optional[str] = None,
        source_path: Optional[Path] = None,
        resolved_target_name: str = "",
        collapse_transcript: bool = False,
    ) -> str:
        """Convert raw conversation.md content into a standalone HTML5 string."""
        blocks = cls.parseMarkdownBlocks(markdown_text)
        all_turn_secs = sorted(
            {
                int(turn["seconds"])
                for blk in blocks
                if blk["type"] == "transcript"
                for turn in blk["turns"]
            }
        )
        preamble, roots = cls.buildSectionTree(blocks)
        total_subsecs, total_turns = cls._annotatePillarRoots(
            roots, collapse_transcript
        )
        meta = ConversationDomBuilder.extractHeaderMetadata(
            roots,
            source_path=source_path,
            resolved_target_name=resolved_target_name,
        )
        eff_title = title or meta["display_title"]
        badges_html, hero_html = cls._buildHeroAndBadges(
            meta, eff_title, len(roots), total_subsecs, total_turns
        )

        seen_ts_ids: Dict[int, int] = {}
        speaker_map: Dict[str, str] = {}
        body_parts = [
            *(
                ConversationDomBuilder.renderLeafBlock(
                    blk, all_turn_secs, seen_ts_ids, speaker_map
                )
                for blk in preamble
            ),
            *(
                ConversationDomBuilder.renderSectionNode(
                    root,
                    all_turn_secs,
                    seen_ts_ids,
                    speaker_map,
                    collapse_transcript=collapse_transcript,
                )
                for root in roots
            ),
        ]
        page_title = (
            f"{eff_title} ({meta['version']})" if meta["version"] else eff_title
        )
        toc_html = ConversationDomBuilder.renderTocNodes(roots, max_depth=3)
        return (
            ConversationHtmlTheme.buildShellTemplate()
            .replace("__PAGE_TITLE__", html.escape(page_title))
            .replace("__HEADER_TITLE__", html.escape(eff_title))
            .replace("__HEADER_BADGES__", badges_html)
            .replace("__TOC_HTML__", toc_html)
            .replace("__HERO_HTML__", hero_html)
            .replace("__DOCUMENT_BODY__", "\n".join(body_parts))
        )

    @classmethod
    def _findNewestVersionedConversation(cls, item_dir: Path) -> Optional[Path]:
        best_ver = -1
        best_path: Optional[Path] = None
        if not item_dir.is_dir():
            return None
        for entry in item_dir.iterdir():
            if not entry.is_file():
                continue
            match = cls.CONVERSATION_VER_RE.match(entry.name)
            if match and entry.stat().st_size > 0:
                ver = int(match.group(1))
                if ver > best_ver:
                    best_ver = ver
                    best_path = entry
        return best_path

    @classmethod
    def resolveConversationInput(
        cls,
        raw_target: str | Path,
        paths: Optional[core.AudioxWorkspacePaths] = None,
        project_name: Optional[str] = None,
    ) -> Tuple[Path, Path, str]:
        """Resolve raw_target into (lexical_md, read_md, resolved_ver_name)."""
        raw_str = str(raw_target).strip()
        candidates: List[Path] = [Path(raw_str).expanduser()]
        if paths is not None and not Path(raw_str).is_absolute():
            rel_clean = raw_str.lstrip("/")
            candidates.insert(0, paths.projects_root / rel_clean)
            candidates.append(paths.defaultAudioxRoot(project_name) / rel_clean)

        chosen: Optional[Path] = None
        for cand in candidates:
            if cand.exists() or cand.is_symlink():
                chosen = cand
                break
            if cand.name == cls.CONVERSATION_MD and cand.parent.is_dir():
                chosen = cand
                break

        if chosen is None:
            raise FileNotFoundError(f"Conversation path not found: {raw_target}")

        if chosen.is_dir():
            item_dir = chosen.resolve()
            conv_lex = item_dir / cls.CONVERSATION_MD
            if conv_lex.is_symlink() or conv_lex.is_file():
                link_name = (
                    os.readlink(conv_lex) if conv_lex.is_symlink() else ""
                )
                return conv_lex, conv_lex.resolve(), Path(link_name).name
            fallback = cls._findNewestVersionedConversation(item_dir)
            if fallback is not None:
                return conv_lex, fallback, fallback.name
            raise FileNotFoundError(
                f"No {cls.CONVERSATION_MD} or conversation_vN.md in {item_dir}"
            )

        parent_dir = chosen.parent.resolve()
        lex_file = parent_dir / chosen.name
        if lex_file.is_symlink() or lex_file.is_file():
            target_name = (
                Path(os.readlink(lex_file)).name
                if lex_file.is_symlink()
                else lex_file.name
            )
            return lex_file, lex_file.resolve(), target_name

        if lex_file.name == cls.CONVERSATION_MD:
            fallback = cls._findNewestVersionedConversation(parent_dir)
            if fallback is not None:
                return lex_file, fallback, fallback.name

        raise FileNotFoundError(
            f"Conversation Markdown file not found: {raw_target}"
        )

    @classmethod
    def discoverConversationDirs(cls, root_or_col: Path) -> List[Path]:
        """Discover item directories under root_or_col with conversation files."""
        resolved = Path(root_or_col).expanduser().resolve()
        if not resolved.is_dir():
            return []

        def _has_conv(cand_dir: Path) -> bool:
            return (
                (cand_dir / cls.CONVERSATION_MD).exists()
                or cls._findNewestVersionedConversation(cand_dir) is not None
            )

        if _has_conv(resolved):
            return [resolved]

        found: List[Path] = []
        for child in sorted(resolved.iterdir(), key=lambda p: p.name):
            if (
                not child.is_dir()
                or child.name.startswith(".")
                or child.name in cls.SKIP_DIR_NAMES
            ):
                continue
            if _has_conv(child):
                found.append(child)
                continue
            for sub in sorted(child.iterdir(), key=lambda p: p.name):
                if (
                    sub.is_dir()
                    and not sub.name.startswith(".")
                    and sub.name not in cls.SKIP_DIR_NAMES
                    and _has_conv(sub)
                ):
                    found.append(sub)
        return found

    @classmethod
    def renderFile(
        cls,
        input_target: str | Path,
        output_path: Optional[str | Path] = None,
        paths: Optional[core.AudioxWorkspacePaths] = None,
        project_name: Optional[str] = None,
        collapse_transcript: bool = False,
    ) -> Dict[str, Any]:
        """Render a conversation.md or item directory atomically to HTML5."""
        lex_src, read_src, ver_name = cls.resolveConversationInput(
            input_target, paths=paths, project_name=project_name
        )
        raw_md = read_src.read_text(encoding="utf-8", errors="replace")

        if output_path is not None:
            out_file = Path(output_path).expanduser().resolve()
        elif (
            lex_src.name == cls.CONVERSATION_MD
            or cls.CONVERSATION_VER_RE.match(lex_src.name)
        ):
            out_file = lex_src.parent / cls.CONVERSATION_HTML
        else:
            out_file = lex_src.with_suffix(".html")

        rendered_html = cls.renderMarkdownToHtml(
            raw_md,
            source_path=lex_src,
            resolved_target_name=ver_name,
            collapse_transcript=collapse_transcript,
        )
        mutated = workspace.AtomicFileWriter.write_text_atomic(
            out_file, rendered_html
        )
        sha12 = hashlib.sha256(rendered_html.encode("utf-8")).hexdigest()[:12]
        return {
            "source_path": lex_src,
            "read_path": read_src,
            "output_path": out_file,
            "bytes": len(rendered_html.encode("utf-8")),
            "mutated": mutated,
            "sha12": sha12,
        }

    # Backward-compatible snake_case alias
    parse_timestamp_seconds = parseTimestampSeconds
    # Backward-compatible snake_case alias
    resolve_nearest_turn_second = resolveNearestTurnSecond
    # Backward-compatible snake_case alias
    strip_single_matched_backticks = stripSingleMatchedBackticks
    # Backward-compatible snake_case alias
    render_inline = renderInline
    # Backward-compatible snake_case alias
    split_table_row = splitTableRow
    # Backward-compatible snake_case alias
    parse_markdown_blocks = parseMarkdownBlocks
    # Backward-compatible snake_case alias
    build_section_tree = buildSectionTree
    # Backward-compatible snake_case alias
    render_markdown_to_html = renderMarkdownToHtml
    # Backward-compatible snake_case alias
    resolve_conversation_input = resolveConversationInput
    # Backward-compatible snake_case alias
    discover_conversation_dirs = discoverConversationDirs
    # Backward-compatible snake_case alias
    render_file = renderFile
