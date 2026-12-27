"""DOM tree, inline Markdown, and block HTML builders for conversation.html."""

import html
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .ConversationHtmlTheme import ConversationHtmlTheme
from .ConversationMarkdownParser import ConversationMarkdownParser
from .ConversationSectionLayout import ConversationSectionLayout

LT: str = "\x3c"
GT: str = "\x3e"


class ConversationDomBuilder:
    """Renders parsed conversation blocks and section trees into HTML5 nodes."""

    CONVERSATION_VER_RE = re.compile(
        r"^conversation_v(\d+)\.md$", re.IGNORECASE
    )
    TASK_CHECK_RE = re.compile(r"^\[(?P<chk>[ xX])\]\s+(?P<rest>.+)$")
    INLINE_STAGE_RE = re.compile(
        r"\[(?!(?:\d{1,2}:)?\d{1,3}:\d{2}\b)([^\]\n]{2,90})\]"
    )
    MULTI_TICK_RE = ConversationMarkdownParser.MULTI_TICK_RE
    SINGLE_TICK_RE = ConversationMarkdownParser.SINGLE_TICK_RE
    MD_LINK_RE = re.compile(
        r"\[([^\]]+)\]\(((?:https?://|mailto:|#)[^\s)]+)\)"
    )
    TS_TOKEN_RE = re.compile(
        r"\[(?P<start>(?:\d{1,2}:)?\d{1,3}:\d{2})"
        r"(?:\s*[-\u2013\u2014]\s*(?P<end>(?:\d{1,2}:)?\d{1,3}:\d{2}))?\]"
    )
    FULL_TS_TOKEN_RE = re.compile(
        r"^\[(?P<start>(?:\d{1,2}:)?\d{1,3}:\d{2})"
        r"(?:\s*[-\u2013\u2014]\s*(?P<end>(?:\d{1,2}:)?\d{1,3}:\d{2}))?\]$"
    )
    BOLD_ITALIC_RE = re.compile(r"\*\*\*(.+?)\*\*\*")
    BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
    ITALIC_STAR_RE = re.compile(r"(?<!\*)\*([^*\n]+?)\*(?!\*)")
    ITALIC_UNDER_RE = re.compile(
        r"(?:^|(?<=[\s(\[{\x27\x22]))_([^_\n]+?)_(?=$|[\s)\]}.,;:!?\x27\x22])"
    )
    SLUG_CLEAN_RE = re.compile(r"[^a-z0-9]+")
    ITEM_DIR_DATE_RE = re.compile(
        r"^(?P<y>\d{4})(?P<m>\d{2})(?P<d>\d{2})(?:-(?P<hm>\d{4}))?-(?P<slug>.+)$"
    )
    VERSION_IN_TITLE_RE = re.compile(r"\bv(\d+)\b", re.IGNORECASE)
    SPEAKER_PALETTE: Tuple[str, ...] = (
        "spk-0", "spk-1", "spk-2", "spk-3", "spk-4", "spk-5",
    )

    @classmethod
    def _renderTimestampAnchor(
        cls, raw_token: str, start_ts: str, turn_seconds: Sequence[int]
    ) -> str:
        """Render a timestamp token as a jump-link when transcript turns exist."""
        target_sec = ConversationMarkdownParser.parseTimestampSeconds(start_ts)
        nearest = ConversationMarkdownParser.resolveNearestTurnSecond(
            target_sec, turn_seconds
        )
        el = ConversationHtmlTheme.buildElement
        if nearest is None:
            return el("span", html.escape(raw_token), cls="ts-pill")
        return el(
            "a",
            html.escape(raw_token),
            href=f"#ts-{nearest}",
            cls="ts-ref",
            data_target_sec=str(target_sec),
            title=f"Jump to transcript at {start_ts}",
        )

    @staticmethod
    def _formatEscapedLink(label: str, url_escaped: str) -> str:
        """Format an HTML anchor tag from pre-escaped label and URL strings."""
        extra = (
            ""
            if url_escaped.startswith("#")
            else ' target="_blank" rel="noopener noreferrer"'
        )
        return f'{LT}a href="{url_escaped}"{extra}{GT}{label}{LT}/a{GT}'

    @classmethod
    def renderInline(
        cls,
        raw_text: str,
        turn_seconds: Sequence[int] = (),
        link_timestamps: bool = True,
        style_stage_cues: bool = False,
    ) -> str:
        """Render inline Markdown while stripping all matched single backticks."""
        if not raw_text:
            return ""
        el = ConversationHtmlTheme.buildElement
        placeholders: List[str] = []

        def _stash(rendered_html: str) -> str:
            idx = len(placeholders)
            placeholders.append(rendered_html)
            return f"\x00P{idx}\x00"

        def _replace_multi(match: re.Match[str]) -> str:
            inner = html.escape(match.group(2).strip(), quote=True)
            return _stash(el("code", inner, cls="inline-code"))

        def _replace_single(match: re.Match[str]) -> str:
            inner = match.group(1)
            if link_timestamps:
                m_ts = cls.FULL_TS_TOKEN_RE.match(inner.strip())
                if m_ts:
                    return _stash(
                        cls._renderTimestampAnchor(
                            inner.strip(), m_ts.group("start"), turn_seconds
                        )
                    )
            return _stash(html.escape(inner, quote=True))

        working = cls.MULTI_TICK_RE.sub(_replace_multi, raw_text)
        working = cls.SINGLE_TICK_RE.sub(_replace_single, working)
        working = html.escape(working, quote=True)
        working = cls.MD_LINK_RE.sub(
            lambda m: _stash(cls._formatEscapedLink(m.group(1), m.group(2))),
            working,
        )
        if link_timestamps:
            working = cls.TS_TOKEN_RE.sub(
                lambda m: _stash(
                    cls._renderTimestampAnchor(
                        m.group(0), m.group("start"), turn_seconds
                    )
                ),
                working,
            )
        if style_stage_cues:
            working = cls.INLINE_STAGE_RE.sub(
                lambda m: _stash(el("span", f"[{m.group(1)}]", cls="stage-cue")),
                working,
            )

        working = cls.BOLD_ITALIC_RE.sub(
            lambda m: el("strong", el("em", m.group(1))), working
        )
        working = cls.BOLD_RE.sub(lambda m: el("strong", m.group(1)), working)
        working = cls.ITALIC_STAR_RE.sub(lambda m: el("em", m.group(1)), working)
        working = cls.ITALIC_UNDER_RE.sub(lambda m: el("em", m.group(1)), working)

        for idx in range(len(placeholders) - 1, -1, -1):
            working = working.replace(f"\x00P{idx}\x00", placeholders[idx])
        return working

    @classmethod
    def _makeSlug(cls, text: str, used_slugs: Dict[str, int]) -> str:
        """Create a deterministic unique anchor ID from a heading title."""
        plain = ConversationMarkdownParser.stripSingleMatchedBackticks(text)
        plain = re.sub(r"[*_~]", "", plain).lower()
        base = cls.SLUG_CLEAN_RE.sub("-", plain).strip("-")[:56] or "section"
        count = used_slugs.get(base, 0) + 1
        used_slugs[base] = count
        return base if count == 1 else f"{base}-{count}"

    @classmethod
    def buildSectionTree(
        cls, blocks: Sequence[Dict[str, Any]]
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Arrange flat blocks into (preamble_blocks, nested_section_nodes)."""
        preamble: List[Dict[str, Any]] = []
        roots: List[Dict[str, Any]] = []
        stack: List[Dict[str, Any]] = []
        used_slugs: Dict[str, int] = {}

        for blk in blocks:
            if blk["type"] == "heading":
                level = blk["level"]
                raw_title = blk["raw_title"]
                clean_title = (
                    ConversationMarkdownParser.stripSingleMatchedBackticks(
                        raw_title
                    )
                )
                clean_title = re.sub(r"\*\*([^*]+)\*\*", r"\1", clean_title)
                slug = cls._makeSlug(raw_title, used_slugs)

                while stack and stack[-1]["level"] >= level:
                    stack.pop()

                if stack:
                    pillar, pillar_badge = stack[0]["pillar"], ""
                else:
                    pillar, pillar_badge = (
                        ConversationSectionLayout.classifyPillar(clean_title)
                    )

                sec_node: Dict[str, Any] = {
                    "type": "section",
                    "id": f"sec-{slug}",
                    "level": level,
                    "raw_title": raw_title,
                    "clean_title": clean_title,
                    "pillar": pillar,
                    "pillar_badge": pillar_badge,
                    "children": [],
                }
                if stack:
                    stack[-1]["children"].append(sec_node)
                else:
                    roots.append(sec_node)
                stack.append(sec_node)
            elif stack:
                stack[-1]["children"].append(blk)
            else:
                preamble.append(blk)
        return preamble, roots

    @classmethod
    def computeSectionMetrics(cls, sec_node: Dict[str, Any]) -> Dict[str, int]:
        """Recursively compute subsection, table-row, and dialogue-turn counts."""
        subsecs = 0
        turns = 0
        rows = 0
        for child in sec_node["children"]:
            ctype = child["type"]
            if ctype == "section":
                subsecs += 1
                sub_m = cls.computeSectionMetrics(child)
                turns += sub_m["turns"]
                rows += sub_m["rows"]
            elif ctype == "transcript":
                turns += len(child["turns"])
            elif ctype == "table":
                rows += len(child["rows"])
        sec_node["metrics"] = {"subsecs": subsecs, "turns": turns, "rows": rows}
        return sec_node["metrics"]

    @classmethod
    def speakerColorClass(
        cls, speaker: str, speaker_map: Dict[str, str]
    ) -> str:
        """Assign a stable speaker accent CSS class per participant."""
        key = speaker.strip().lower()
        if key not in speaker_map:
            if "wade" in key:
                speaker_map[key] = "spk-wade"
            else:
                idx = len(speaker_map) % len(cls.SPEAKER_PALETTE)
                speaker_map[key] = cls.SPEAKER_PALETTE[idx]
        return speaker_map[key]

    @classmethod
    def renderListGroups(
        cls, groups: Sequence[Dict[str, Any]], turn_seconds: Sequence[int]
    ) -> str:
        """Render nested unordered and ordered list groups recursively."""
        el = ConversationHtmlTheme.buildElement
        parts: List[str] = []
        for grp in groups:
            tag = "ol" if grp["ordered"] else "ul"
            li_parts: List[str] = []
            for item in grp["items"]:
                raw_txt = item["text"]
                m_chk = cls.TASK_CHECK_RE.match(raw_txt)
                prefix_html = ""
                if m_chk:
                    done = m_chk.group("chk").lower() == "x"
                    raw_txt = m_chk.group("rest")
                    box_cls = "task-box task-done" if done else "task-box"
                    prefix_html = (
                        el("span", "\u2713" if done else "\u25cb", cls=box_cls)
                        + " "
                    )
                body_html = prefix_html + cls.renderInline(
                    raw_txt, turn_seconds=turn_seconds, link_timestamps=True
                )
                if item["sublists"]:
                    body_html += cls.renderListGroups(
                        item["sublists"], turn_seconds
                    )
                li_parts.append(el("li", body_html))
            parts.append(el(tag, "".join(li_parts), cls="md-list"))
        return "".join(parts)

    @classmethod
    def _renderTableBlock(
        cls, blk: Dict[str, Any], turn_seconds: Sequence[int]
    ) -> str:
        """Render a parsed GFM pipe-table block into a scrollable HTML table."""
        el = ConversationHtmlTheme.buildElement
        headers: List[str] = blk["headers"]
        aligns: List[str] = blk["alignments"]
        th_cells = [
            el(
                "th",
                cls.renderInline(
                    h_txt, turn_seconds=turn_seconds, link_timestamps=True
                ),
                cls=f"align-{aligns[idx] if idx < len(aligns) else 'left'}",
            )
            for idx, h_txt in enumerate(headers)
        ]
        thead = el("thead", el("tr", "".join(th_cells)))
        tr_rows: List[str] = []
        for row in blk["rows"]:
            col_count = max(len(headers), len(row))
            td_cells = [
                el(
                    "td",
                    cls.renderInline(
                        row[c_idx] if c_idx < len(row) else "",
                        turn_seconds=turn_seconds,
                        link_timestamps=True,
                    ),
                    cls=f"align-{aligns[c_idx] if c_idx < len(aligns) else 'left'}",
                )
                for c_idx in range(col_count)
            ]
            tr_rows.append(el("tr", "".join(td_cells)))
        tbody = el("tbody", "".join(tr_rows))
        return el("div", el("table", thead + tbody, cls="md-table"), cls="table-wrap")

    @classmethod
    def _renderTranscriptBlock(
        cls,
        blk: Dict[str, Any],
        turn_seconds: Sequence[int],
        seen_ts_ids: Dict[int, int],
        speaker_map: Dict[str, str],
    ) -> str:
        """Render a diarized transcript block with unique timestamp anchors."""
        el = ConversationHtmlTheme.buildElement
        row_htmls: List[str] = []
        for turn in blk["turns"]:
            sec = int(turn["seconds"])
            dup = seen_ts_ids.get(sec, 0)
            seen_ts_ids[sec] = dup + 1
            dom_id = f"ts-{sec}" if dup == 0 else f"ts-{sec}-{dup}"
            ts_badge = el(
                "a", html.escape(turn["timestamp"]), href=f"#{dom_id}", cls="turn-ts"
            )
            if turn["is_stage"]:
                stage_txt = html.escape(turn["text"] or "[Pause]")
                body_div = el("div", stage_txt, cls="turn-body stage-only")
                row_htmls.append(
                    el(
                        "div",
                        ts_badge + body_div,
                        id=dom_id,
                        cls="turn-row turn-stage",
                        data_ts_sec=str(sec),
                    )
                )
                continue
            spk = turn["speaker"]
            utt_html = cls.renderInline(
                turn["text"],
                turn_seconds=turn_seconds,
                link_timestamps=False,
                style_stage_cues=True,
            )
            if spk:
                spk_cls = cls.speakerColorClass(spk, speaker_map)
                spk_el = el(
                    "span", html.escape(spk), cls=f"turn-speaker {spk_cls}"
                )
                body_div = el(
                    "div", spk_el + el("span", utt_html, cls="turn-utt"), cls="turn-body"
                )
            else:
                body_div = el(
                    "div", el("span", utt_html, cls="turn-utt"), cls="turn-body"
                )
            row_htmls.append(
                el(
                    "div",
                    ts_badge + body_div,
                    id=dom_id,
                    cls="turn-row",
                    data_ts_sec=str(sec),
                )
            )
        return el("div", "".join(row_htmls), cls="transcript-stream")

    @classmethod
    def renderLeafBlock(
        cls,
        blk: Dict[str, Any],
        turn_seconds: Sequence[int],
        seen_ts_ids: Dict[int, int],
        speaker_map: Dict[str, str],
    ) -> str:
        """Render a single non-section parsed Markdown block into HTML."""
        el = ConversationHtmlTheme.buildElement
        btype = blk["type"]
        if btype == "paragraph":
            return el(
                "p",
                cls.renderInline(
                    blk["text"], turn_seconds=turn_seconds, link_timestamps=True
                ),
            )
        if btype == "hr":
            return el("hr", cls="sec-divider")
        if btype == "blockquote":
            return el(
                "blockquote",
                cls.renderInline(
                    blk["text"], turn_seconds=turn_seconds, link_timestamps=True
                ),
            )
        if btype == "frontmatter":
            items = [
                el(
                    "div",
                    el("span", html.escape(k), cls="fm-key")
                    + el(
                        "span",
                        cls.renderInline(
                            v, turn_seconds=turn_seconds, link_timestamps=False
                        ),
                        cls="fm-val",
                    ),
                    cls="fm-item",
                )
                for k, v in blk["pairs"]
            ]
            return el("div", "".join(items), cls="fm-grid")
        if btype == "code":
            code_esc = html.escape(blk["code"], quote=False)
            return el(
                "pre",
                el("code", code_esc),
                cls="code-block",
                data_lang=blk["lang"] or "text",
            )
        if btype == "list":
            return cls.renderListGroups(blk["items"], turn_seconds)
        if btype == "table":
            return cls._renderTableBlock(blk, turn_seconds)
        if btype == "transcript":
            return cls._renderTranscriptBlock(
                blk, turn_seconds, seen_ts_ids, speaker_map
            )
        return ""

    @classmethod
    def renderSectionNode(
        cls,
        sec_node: Dict[str, Any],
        turn_seconds: Sequence[int],
        seen_ts_ids: Dict[int, int],
        speaker_map: Dict[str, str],
        collapse_transcript: bool = False,
    ) -> str:
        """Render a collapsible details card and all nested subsections."""
        el = ConversationHtmlTheme.buildElement
        level = min(4, max(1, int(sec_node["level"])))
        pillar = sec_node["pillar"]
        metrics = sec_node.get("metrics") or {"subsecs": 0, "turns": 0, "rows": 0}

        meta_chips: List[str] = []
        if level == 1 and sec_node["pillar_badge"]:
            meta_chips.append(
                el("span", sec_node["pillar_badge"], cls=f"pillar-pill pillar-{pillar}")
            )
        for key, noun in (("subsecs", "section"), ("turns", "turn"), ("rows", "row")):
            cnt = metrics[key]
            if cnt > 0:
                sfx = "" if cnt == 1 else "s"
                meta_chips.append(el("span", f"{cnt} {noun}{sfx}", cls="sec-count"))
                break

        chev = el("span", "\u25b8", cls="chev", aria_hidden="true")
        title_html = cls.renderInline(
            sec_node["raw_title"], turn_seconds=turn_seconds, link_timestamps=False
        )
        left_wrap = el(
            "span", chev + el("span", title_html, cls="sec-title-text"), cls="sec-summary-left"
        )
        right_wrap = el("span", "".join(meta_chips), cls="sec-summary-right")
        summary_el = el(
            "summary", left_wrap + right_wrap, cls=f"sec-summary sec-summary-l{level}"
        )

        inner_parts = [
            cls.renderSectionNode(
                child, turn_seconds, seen_ts_ids, speaker_map, collapse_transcript
            )
            if child["type"] == "section"
            else cls.renderLeafBlock(child, turn_seconds, seen_ts_ids, speaker_map)
            for child in sec_node["children"]
        ]
        body_el = el("div", "".join(inner_parts), cls=f"sec-body sec-body-l{level}")
        default_open = sec_node.get("default_open")
        is_open = (
            ConversationSectionLayout.shouldExpandSection(
                pillar, level, collapse_transcript=collapse_transcript
            )
            if default_open is None
            else bool(default_open)
        )
        if collapse_transcript and pillar == "transcript" and level <= 2:
            is_open = False

        return el(
            "details",
            summary_el + body_el,
            id=sec_node["id"],
            cls=f"sec-card sec-l{level} sec-pillar-{pillar}",
            data_level=str(level),
            data_pillar=pillar,
            open=is_open,
        )

    @classmethod
    def renderTocNodes(
        cls, nodes: Sequence[Dict[str, Any]], max_depth: int = 3
    ) -> str:
        """Render hierarchical left-rail Table of Contents links."""
        el = ConversationHtmlTheme.buildElement
        items: List[str] = []
        for node in nodes:
            if node["type"] != "section" or node["level"] > max_depth:
                continue
            link = el(
                "a",
                html.escape(node["clean_title"]),
                href=f"#{node['id']}",
                cls=f"toc-link toc-l{node['level']} toc-pillar-{node['pillar']}",
                data_sec_target=node["id"],
            )
            sub_secs = [
                c
                for c in node["children"]
                if c["type"] == "section" and c["level"] <= max_depth
            ]
            sub_html = cls.renderTocNodes(sub_secs, max_depth=max_depth) if sub_secs else ""
            items.append(el("li", link + sub_html, cls="toc-item"))
        return el("ul", "".join(items), cls="toc-list") if items else ""

    @classmethod
    def extractHeaderMetadata(
        cls,
        roots: Sequence[Dict[str, Any]],
        source_path: Optional[Path] = None,
        resolved_target_name: str = "",
    ) -> Dict[str, str]:
        """Infer item title, formatted date, collection slug, and spec version."""
        item_name = ""
        collection_name = ""
        version_badge = ""

        if source_path is not None:
            parent = source_path.parent
            item_name = parent.name
            if parent.parent and parent.parent.name not in ("", "audiox", "data"):
                collection_name = parent.parent.name

        if resolved_target_name:
            m_ver = cls.CONVERSATION_VER_RE.match(resolved_target_name)
            if m_ver:
                version_badge = f"v{m_ver.group(1)}"

        for root in roots:
            if not version_badge:
                m_v = cls.VERSION_IN_TITLE_RE.search(root["clean_title"])
                if m_v:
                    version_badge = f"v{m_v.group(1)}"
            if not item_name and "\u2014" in root["clean_title"]:
                item_name = root["clean_title"].split("\u2014")[-1].strip()

        date_display = ""
        display_title = item_name or (
            roots[0]["clean_title"] if roots else "Conversation"
        )
        m_dt = cls.ITEM_DIR_DATE_RE.match(item_name)
        if m_dt:
            ymd_iso = f"{m_dt.group('y')}-{m_dt.group('m')}-{m_dt.group('d')}"
            hm = m_dt.group("hm")
            date_display = (
                f"{ymd_iso} \u2022 {hm[0:2]}:{hm[2:4]}" if hm else ymd_iso
            )
            slug_raw = m_dt.group("slug")
            display_title = (
                slug_raw.replace("_", " ").replace("-", " ").strip() or item_name
            )

        return {
            "display_title": display_title,
            "item_name": item_name,
            "collection": collection_name,
            "date_display": date_display,
            "version": version_badge,
        }

    # Compatibility alias for renderInline until CLEAN-SHIMS.
    render_inline = renderInline
    # Compatibility alias for buildSectionTree until CLEAN-SHIMS.
    build_section_tree = buildSectionTree
    # Compatibility alias for computeSectionMetrics until CLEAN-SHIMS.
    compute_section_metrics = computeSectionMetrics
    # Compatibility alias for speakerColorClass until CLEAN-SHIMS.
    speaker_color_class = speakerColorClass
    # Compatibility alias for renderListGroups until CLEAN-SHIMS.
    render_list_groups = renderListGroups
    # Compatibility alias for renderLeafBlock until CLEAN-SHIMS.
    render_leaf_block = renderLeafBlock
    # Compatibility alias for renderSectionNode until CLEAN-SHIMS.
    render_section_node = renderSectionNode
    # Compatibility alias for renderTocNodes until CLEAN-SHIMS.
    render_toc_nodes = renderTocNodes
    # Compatibility alias for extractHeaderMetadata until CLEAN-SHIMS.
    extract_header_metadata = extractHeaderMetadata
