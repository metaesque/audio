"""Markdown block lexer and timestamp helpers for audiox conversation.md."""

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple


class ConversationMarkdownParser:
    """Parses conversation.md into structured blocks and resolves timestamps."""

    HTML_COMMENT_RE = re.compile(r"\x3c!--[\s\S]*?--\x3e")
    HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
    HR_RE = re.compile(r"^\s*(?:(?:-\s*){3,}|(?:\*\s*){3,}|(?:_\s*){3,})\s*$")
    FENCE_OPEN_RE = re.compile(r"^(\x60{3,6})([A-Za-z0-9_+-]*)\s*$")
    TABLE_SEP_CELL_RE = re.compile(r"^:?-{2,}:?$")
    LIST_ITEM_RE = re.compile(
        r"^(?P<indent>[ \t]*)(?P<marker>(?:[*+-])|(?:\d+[.)]))\s+(?P<body>.+)$"
    )
    TRANSCRIPT_LINE_RE = re.compile(
        r"^\[(?P<ts>(?:\d{1,2}:)?\d{1,3}:\d{2})\]\s*(?P<rest>.*)$"
    )
    SPEAKER_BOLD_RE = re.compile(
        r"^\*\*(?P<spk>[^*\n]{1,64}?)(?::\*\*|\*\*:)\s*(?P<utt>.*)$"
    )
    STAGE_ONLY_RE = re.compile(r"^\[[^\]\n]+\]\s*$")
    MULTI_TICK_RE = re.compile(r"(?<!\\)(?<!\x60)(\x60{2,})([^\n]+?)\1(?!\x60)")
    SINGLE_TICK_RE = re.compile(r"(?<!\\)(?<!\x60)\x60([^\x60\n]+?)\x60(?!\x60)")
    FM_KEY_RE = re.compile(r"^[A-Za-z0-9_-]+$")
    TRANSCRIPT_FENCE_LANGS = frozenset({"", "text", "txt", "markdown", "md"})

    @staticmethod
    def parseTimestampSeconds(raw_ts: str) -> int:
        """Convert MM:SS or HH:MM:SS into integer seconds."""
        parts = [int(p) for p in raw_ts.strip().split(":")]
        if len(parts) == 3:
            return parts[0] * 3600 + parts[1] * 60 + parts[2]
        if len(parts) == 2:
            return parts[0] * 60 + parts[1]
        return 0

    @staticmethod
    def resolveNearestTurnSecond(
        target_sec: int, turn_seconds: Sequence[int]
    ) -> Optional[int]:
        """Return the largest recorded transcript turn second <= target_sec."""
        if not turn_seconds:
            return None
        best: Optional[int] = None
        for sec in turn_seconds:
            if sec <= target_sec:
                best = sec
            else:
                break
        return best if best is not None else turn_seconds[0]

    @classmethod
    def stripSingleMatchedBackticks(cls, text: str) -> str:
        """Strip matched single backticks while preserving 2+ backticks."""
        placeholders: List[str] = []

        def _save_multi(match: re.Match[str]) -> str:
            idx = len(placeholders)
            placeholders.append(match.group(0))
            return f"\x00M{idx}\x00"

        masked = cls.MULTI_TICK_RE.sub(_save_multi, str(text or ""))
        stripped = cls.SINGLE_TICK_RE.sub(lambda m: m.group(1), masked)
        for idx in range(len(placeholders) - 1, -1, -1):
            stripped = stripped.replace(f"\x00M{idx}\x00", placeholders[idx])
        return stripped

    @classmethod
    def splitTableRow(cls, line: str) -> List[str]:
        """Split a Markdown pipe-table row into cells respecting backticks."""
        stripped = line.strip()
        if stripped.startswith("|"):
            stripped = stripped[1:]
        if stripped.endswith("|") and not stripped.endswith("\\|"):
            stripped = stripped[:-1]

        cells: List[str] = []
        buf: List[str] = []
        in_tick = False
        idx = 0
        length = len(stripped)
        while idx < length:
            ch = stripped[idx]
            if ch == "\\" and idx + 1 < length:
                buf.append(stripped[idx + 1])
                idx += 2
                continue
            if ch == "\x60":
                in_tick = not in_tick
                buf.append(ch)
                idx += 1
                continue
            if ch == "|" and not in_tick:
                cells.append("".join(buf).strip())
                buf = []
                idx += 1
                continue
            buf.append(ch)
            idx += 1
        cells.append("".join(buf).strip())
        return cells

    @classmethod
    def _isTableDividerLine(cls, line: str) -> Optional[List[str]]:
        """Return column alignments when line is a valid GFM table separator."""
        stripped = line.strip()
        if "|" not in stripped:
            return None
        cells = cls.splitTableRow(stripped)
        if not cells:
            return None
        alignments: List[str] = []
        for cell in cells:
            clean = cell.strip()
            if not cls.TABLE_SEP_CELL_RE.match(clean):
                return None
            if clean.startswith(":") and clean.endswith(":"):
                alignments.append("center")
            elif clean.endswith(":"):
                alignments.append("right")
            else:
                alignments.append("left")
        return alignments

    @classmethod
    def _parseYamlFrontmatter(
        cls, lines: List[str], start_idx: int
    ) -> Optional[Tuple[List[Tuple[str, str]], int]]:
        """Parse a simple key: value YAML frontmatter block at start_idx."""
        if start_idx >= len(lines) or lines[start_idx].strip() != "---":
            return None
        pairs: List[Tuple[str, str]] = []
        idx = start_idx + 1
        while idx < len(lines) and idx - start_idx <= 25:
            cur = lines[idx].strip()
            if cur == "---":
                return (pairs, idx + 1) if pairs else None
            if not cur:
                idx += 1
                continue
            if ":" not in cur or cur.startswith(("#", "-", "*")):
                return None
            key, val = cur.split(":", 1)
            key_clean = key.strip()
            if not cls.FM_KEY_RE.match(key_clean):
                return None
            pairs.append((key_clean, val.strip().strip("\"'")))
            idx += 1
        return None

    @classmethod
    def _parseTranscriptTurn(cls, line: str) -> Optional[Dict[str, Any]]:
        """Parse a [MM:SS] or [HH:MM:SS] line into a structured turn dict."""
        m = cls.TRANSCRIPT_LINE_RE.match(line.strip())
        if not m:
            return None
        ts_str = m.group("ts")
        sec = cls.parseTimestampSeconds(ts_str)
        rest = m.group("rest").strip()
        if not rest or cls.STAGE_ONLY_RE.match(rest):
            return {
                "timestamp": f"[{ts_str}]",
                "seconds": sec,
                "speaker": "",
                "text": rest,
                "is_stage": True,
            }
        m_spk = cls.SPEAKER_BOLD_RE.match(rest)
        if m_spk:
            spk = cls.stripSingleMatchedBackticks(m_spk.group("spk").strip())
            return {
                "timestamp": f"[{ts_str}]",
                "seconds": sec,
                "speaker": spk,
                "text": m_spk.group("utt").strip(),
                "is_stage": False,
            }
        return {
            "timestamp": f"[{ts_str}]",
            "seconds": sec,
            "speaker": "",
            "text": rest,
            "is_stage": False,
        }

    @classmethod
    def _parseListBlock(
        cls, lines: List[str], start_idx: int
    ) -> Tuple[Dict[str, Any], int]:
        """Parse contiguous, potentially nested unordered or ordered items."""
        raw_items: List[Dict[str, Any]] = []
        idx = start_idx
        n_lines = len(lines)

        while idx < n_lines:
            line = lines[idx]
            if not line.strip():
                if idx + 1 < n_lines and cls.LIST_ITEM_RE.match(lines[idx + 1]):
                    idx += 1
                    continue
                break

            m_item = cls.LIST_ITEM_RE.match(line)
            if m_item:
                indent_str = m_item.group("indent").replace("\t", "    ")
                ordered = m_item.group("marker")[0].isdigit()
                raw_items.append(
                    {
                        "indent": len(indent_str),
                        "ordered": ordered,
                        "text_lines": [m_item.group("body").strip()],
                    }
                )
                idx += 1
                continue

            stripped = line.strip()
            if (
                cls.HEADING_RE.match(stripped)
                or cls.HR_RE.match(stripped)
                or cls.FENCE_OPEN_RE.match(stripped)
                or cls.TRANSCRIPT_LINE_RE.match(stripped)
                or stripped.startswith("|")
            ):
                break

            expanded = line.replace("\t", "    ")
            lead_spaces = len(expanded) - len(line.lstrip(" \t"))
            if raw_items and lead_spaces >= raw_items[-1]["indent"] + 1:
                raw_items[-1]["text_lines"].append(stripped)
                idx += 1
                continue
            break

        return {"type": "list", "items": cls._nestListItems(raw_items)}, idx

    @classmethod
    def _nestListItems(
        cls, flat_items: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Convert indentation-annotated list items into a nested list tree."""
        root_groups: List[Dict[str, Any]] = []
        stack: List[Tuple[int, Dict[str, Any]]] = []

        for entry in flat_items:
            indent = entry["indent"]
            ordered = entry["ordered"]
            node: Dict[str, Any] = {
                "text": " ".join(entry["text_lines"]).strip(),
                "sublists": [],
            }
            while stack and indent < stack[-1][0]:
                stack.pop()

            if not stack:
                grp = {"ordered": ordered, "items": [node]}
                root_groups.append(grp)
                stack.append((indent, grp))
            elif indent > stack[-1][0]:
                parent_item = stack[-1][1]["items"][-1]
                sub_grp = {"ordered": ordered, "items": [node]}
                parent_item["sublists"].append(sub_grp)
                stack.append((indent, sub_grp))
            else:
                cur_grp = stack[-1][1]
                if cur_grp["ordered"] != ordered:
                    stack.pop()
                    new_grp = {"ordered": ordered, "items": [node]}
                    if stack:
                        stack[-1][1]["items"][-1]["sublists"].append(new_grp)
                    else:
                        root_groups.append(new_grp)
                    stack.append((indent, new_grp))
                else:
                    cur_grp["items"].append(node)
        return root_groups

    @classmethod
    def _parseFenceBlock(
        cls, lines: List[str], start_idx: int, m_fence: re.Match[str]
    ) -> Tuple[Dict[str, Any], int]:
        """Parse a fenced code or time-coded transcript block."""
        ticks = m_fence.group(1)
        lang = m_fence.group(2).strip().lower()
        close_re = re.compile(rf"^\x60{{{len(ticks)},6}}\s*$")
        code_lines: List[str] = []
        idx = start_idx + 1
        n_lines = len(lines)
        while idx < n_lines and not close_re.match(lines[idx].strip()):
            code_lines.append(lines[idx])
            idx += 1
        if idx < n_lines:
            idx += 1

        non_empty = [ln.strip() for ln in code_lines if ln.strip()]
        ts_hits = sum(1 for ln in non_empty if cls.TRANSCRIPT_LINE_RE.match(ln))
        if (
            lang in cls.TRANSCRIPT_FENCE_LANGS
            and non_empty
            and ts_hits >= max(1, int(len(non_empty) * 0.6))
        ):
            turns: List[Dict[str, Any]] = []
            for ln in code_lines:
                s_ln = ln.strip()
                if not s_ln:
                    continue
                parsed_t = cls._parseTranscriptTurn(s_ln)
                if parsed_t is not None:
                    turns.append(parsed_t)
                elif turns:
                    turns[-1]["text"] = f"{turns[-1]['text']} {s_ln}".strip()
            return {"type": "transcript", "turns": turns}, idx
        return {"type": "code", "lang": lang, "code": "\n".join(code_lines)}, idx

    @classmethod
    def _parseTableBlock(
        cls, lines: List[str], start_idx: int
    ) -> Tuple[Dict[str, Any], int]:
        """Parse a GFM pipe table starting at header line start_idx."""
        headers = cls.splitTableRow(lines[start_idx].strip())
        alignments = cls._isTableDividerLine(lines[start_idx + 1]) or []
        idx = start_idx + 2
        n_lines = len(lines)
        rows: List[List[str]] = []
        while idx < n_lines:
            row_line = lines[idx].strip()
            if (
                not row_line
                or "|" not in row_line
                or cls.HR_RE.match(row_line)
                or cls.HEADING_RE.match(row_line)
            ):
                break
            rows.append(cls.splitTableRow(row_line))
            idx += 1
        blk = {
            "type": "table",
            "headers": headers,
            "alignments": alignments,
            "rows": rows,
        }
        return blk, idx

    @classmethod
    def _parseTranscriptStream(
        cls, lines: List[str], start_idx: int, first_turn: Dict[str, Any]
    ) -> Tuple[Dict[str, Any], int]:
        """Parse contiguous unfenced [MM:SS] dialogue turns and continuations."""
        turns = [first_turn]
        idx = start_idx + 1
        n_lines = len(lines)
        while idx < n_lines:
            cur = lines[idx]
            s_cur = cur.strip()
            if not s_cur:
                if (
                    idx + 1 < n_lines
                    and cls._parseTranscriptTurn(lines[idx + 1].strip())
                    is not None
                ):
                    idx += 1
                    continue
                break
            nxt_turn = cls._parseTranscriptTurn(s_cur)
            if nxt_turn is not None:
                turns.append(nxt_turn)
                idx += 1
                continue
            if (
                cls.HEADING_RE.match(s_cur)
                or cls.HR_RE.match(s_cur)
                or cls.FENCE_OPEN_RE.match(s_cur)
                or cls.LIST_ITEM_RE.match(cur)
                or s_cur.startswith((">", "|"))
            ):
                break
            turns[-1]["text"] = f"{turns[-1]['text']} {s_cur}".strip()
            idx += 1
        return {"type": "transcript", "turns": turns}, idx

    @classmethod
    def _parseParagraphBlock(
        cls, lines: List[str], start_idx: int
    ) -> Tuple[Dict[str, Any], int]:
        """Parse a multi-line prose paragraph stopping at block boundaries."""
        para_lines: List[str] = [lines[start_idx].strip()]
        idx = start_idx + 1
        n_lines = len(lines)
        while idx < n_lines:
            cur = lines[idx]
            s_cur = cur.strip()
            if not s_cur:
                break
            is_tbl = (
                "|" in s_cur
                and idx + 1 < n_lines
                and cls._isTableDividerLine(lines[idx + 1]) is not None
            )
            if (
                cls.HEADING_RE.match(s_cur)
                or cls.HR_RE.match(s_cur)
                or cls.FENCE_OPEN_RE.match(s_cur)
                or cls.LIST_ITEM_RE.match(cur)
                or cls._parseTranscriptTurn(s_cur) is not None
                or s_cur.startswith(">")
                or is_tbl
            ):
                break
            para_lines.append(s_cur)
            idx += 1
        return {"type": "paragraph", "text": " ".join(para_lines)}, idx

    @staticmethod
    def _filterRedundantDividers(
        blocks: Sequence[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Drop leading, trailing, and pre-heading horizontal rules."""
        filtered: List[Dict[str, Any]] = []
        total = len(blocks)
        for idx, blk in enumerate(blocks):
            if blk["type"] == "hr":
                if idx == 0 or idx == total - 1:
                    continue
                if blocks[idx + 1]["type"] == "heading":
                    continue
            filtered.append(blk)
        return filtered

    @classmethod
    def parseMarkdownBlocks(cls, markdown_text: str) -> List[Dict[str, Any]]:
        """Parse conversation.md text into structured block dictionaries."""
        cleaned = cls.HTML_COMMENT_RE.sub(
            "", str(markdown_text or "").replace("\r\n", "\n")
        )
        lines = cleaned.split("\n")
        blocks: List[Dict[str, Any]] = []
        idx = 0
        n_lines = len(lines)

        while idx < n_lines:
            raw_line = lines[idx]
            stripped = raw_line.strip()
            if not stripped:
                idx += 1
                continue
            if stripped == "---":
                fm = cls._parseYamlFrontmatter(lines, idx)
                if fm is not None:
                    pairs, idx = fm
                    blocks.append({"type": "frontmatter", "pairs": pairs})
                    continue
            if cls.HR_RE.match(stripped):
                blocks.append({"type": "hr"})
                idx += 1
                continue
            m_fence = cls.FENCE_OPEN_RE.match(stripped)
            if m_fence:
                blk, idx = cls._parseFenceBlock(lines, idx, m_fence)
                blocks.append(blk)
                continue
            m_head = cls.HEADING_RE.match(stripped)
            if m_head:
                blocks.append({
                    "type": "heading",
                    "level": len(m_head.group(1)),
                    "raw_title": m_head.group(2).strip(),
                })
                idx += 1
                continue
            if (
                "|" in stripped
                and idx + 1 < n_lines
                and cls._isTableDividerLine(lines[idx + 1]) is not None
            ):
                blk, idx = cls._parseTableBlock(lines, idx)
                blocks.append(blk)
                continue
            if stripped.startswith(">"):
                q_lines: List[str] = []
                while idx < n_lines and lines[idx].strip().startswith(">"):
                    q_lines.append(re.sub(r"^\s*>\s?", "", lines[idx]).strip())
                    idx += 1
                blocks.append({
                    "type": "blockquote",
                    "text": " ".join(x for x in q_lines if x),
                })
                continue
            if cls.LIST_ITEM_RE.match(raw_line):
                blk, idx = cls._parseListBlock(lines, idx)
                blocks.append(blk)
                continue
            first_turn = cls._parseTranscriptTurn(stripped)
            if first_turn is not None:
                blk, idx = cls._parseTranscriptStream(lines, idx, first_turn)
                blocks.append(blk)
                continue
            blk, idx = cls._parseParagraphBlock(lines, idx)
            blocks.append(blk)

        return cls._filterRedundantDividers(blocks)

    # Compatibility alias for parseTimestampSeconds until CLEAN-SHIMS.
    parse_timestamp_seconds = parseTimestampSeconds
    # Compatibility alias for resolveNearestTurnSecond until CLEAN-SHIMS.
    resolve_nearest_turn_second = resolveNearestTurnSecond
    # Compatibility alias for stripSingleMatchedBackticks until CLEAN-SHIMS.
    strip_single_matched_backticks = stripSingleMatchedBackticks
    # Compatibility alias for splitTableRow until CLEAN-SHIMS.
    split_table_row = splitTableRow
    # Compatibility alias for parseMarkdownBlocks until CLEAN-SHIMS.
    parse_markdown_blocks = parseMarkdownBlocks
