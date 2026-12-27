"""Markdown rollup header, item block, and EOF sentinel renderer for audiox."""

import hashlib
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple


class RollupMarkdownRenderer:
    """Normalizes rollup dates, slices Section 1 briefs, and renders rollups."""

    ANALYSIS_MD_FILENAME: str = "analysis.md"
    SUMMARY_MD_FILENAME: str = "summary.md"
    CONTEXT_MD_FILENAME: str = "context.md"
    HEADER_SCAN_LINES: int = 40
    DEFAULT_RECENT_ANCHOR_COUNT: int = 5
    ITEM_DATE_PREFIX_RE = re.compile(
        r"^(\d{4})(\d{2})(\d{2})(?:-(\d{4}))?-(.+)$"
    )
    SECTION1_HEADING_RE = re.compile(
        r"^##\s+(?:1\b|Section\s+1\b)", re.IGNORECASE | re.MULTILINE
    )
    NEXT_SECTION_RE = re.compile(
        r"^(?:##\s+(?:[2-9]\d*\b|Section\s+[2-9]\d*\b)|#\s+\S)",
        re.IGNORECASE | re.MULTILINE,
    )
    TRAILING_BLOCKS_RE = re.compile(
        r"\[(?:RECORDS_JSONL|QA_INDEX|CHAT_GEMS_INDEX)\][\s\S]*?"
        r"\[/(?:RECORDS_JSONL|QA_INDEX|CHAT_GEMS_INDEX)\]",
        re.IGNORECASE,
    )
    HEADING_MAP: Dict[str, Tuple[str, str, str, str, str]] = {
        "summaries": (
            "CROSS-ITEM EXECUTIVE SUMMARY ROLLUP",
            "SUMMARY",
            "Total Summaries Bundled",
            "unversioned summary.md or analysis.md",
            "summary.md",
        ),
        "analysis": (
            "CROSS-ITEM FORENSIC ANALYSIS ROLLUP",
            "ANALYSIS",
            "Total Analyses Bundled",
            "unversioned analysis.md or legacy summary.md",
            "analysis.md",
        ),
        "context": (
            "CROSS-ITEM AUTHORITATIVE USER CONTEXT ROLLUP",
            "CONTEXT",
            "Total Context Notes Bundled",
            "non-empty context.md",
            "summary.md",
        ),
        "context_summaries": (
            "CROSS-ITEM MERGED CONTEXT & SUMMARY ROLLUP",
            "ANALYSIS",
            "Total Items Bundled",
            "context.md, summary.md, or analysis.md",
            "summary.md",
        ),
        "context_analysis": (
            "CROSS-ITEM MERGED CONTEXT & FORENSIC ANALYSIS ROLLUP",
            "ANALYSIS",
            "Total Items Bundled",
            "context.md or forensic analysis.md",
            "analysis.md",
        ),
    }

    @staticmethod
    def resolveBundleKind(
        include_summary: bool,
        include_context: bool,
        include_analysis: bool = False,
    ) -> str:
        """Validate mode flags and return canonical rollup bundle_kind slug."""
        if include_analysis:
            return "context_analysis" if include_context else "analysis"
        if include_summary and include_context:
            return "context_summaries"
        if include_summary:
            return "summaries"
        if include_context:
            return "context"
        raise ValueError(
            "At least one of include_summary, include_analysis, or"
            " include_context must be True."
        )

    @staticmethod
    def normalizeYmdBound(raw_ymd: Optional[str]) -> Optional[str]:
        """Normalize YYYY-MM-DD or YYYYmmdd into an 8-digit string, or None."""
        if not raw_ymd:
            return None
        digits = re.sub(r"[^0-9]", "", str(raw_ymd).strip())
        if len(digits) != 8:
            raise ValueError(
                f"Invalid date bound {raw_ymd!r}; expected YYYYmmdd or"
                " YYYY-MM-DD."
            )
        return digits

    @classmethod
    def extractItemDateYmd(cls, folder_name: str) -> str:
        """Extract 8-digit YYYYmmdd prefix from folder_name (or '00000000')."""
        match = cls.ITEM_DATE_PREFIX_RE.match(str(folder_name or "").strip())
        if not match:
            return "00000000"
        return f"{match.group(1)}{match.group(2)}{match.group(3)}"

    @staticmethod
    def formatIsoDate(ymd: str) -> str:
        """Format 8-digit YYYYmmdd as YYYY-MM-DD (or Unknown-Date)."""
        if len(ymd) == 8 and ymd.isdigit() and ymd != "00000000":
            return f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:8]}"
        return "Unknown-Date"

    @classmethod
    def hasHeaderKey(cls, markdown_text: str, keys: Sequence[str]) -> bool:
        """Return True when top header lines carry a positive int for a key."""
        lines = (
            str(markdown_text or "")
            .replace("\r\n", "\n")
            .split("\n")[: cls.HEADER_SCAN_LINES]
        )
        for raw_line in lines:
            cleaned = raw_line.replace("*", " ").replace("\x60", " ").lower()
            for key in keys:
                idx = cleaned.find(key)
                if idx < 0:
                    continue
                tail = cleaned[idx + len(key) :].lstrip(" _\t")
                if not tail or tail[0] not in (":", "="):
                    continue
                num = re.match(r"^\d+", tail[1:].lstrip(" _\t"))
                if num and int(num.group(0)) > 0:
                    return True
        return False

    @classmethod
    def isLegacyLayerASummary(
        cls, markdown_text: str, analysis_text: str = ""
    ) -> bool:
        """Return True when summary text is a legacy Layer-A ledger or copy."""
        txt = str(markdown_text or "").strip()
        if not txt:
            return False
        if "[RECORDS_JSONL]" in txt:
            return True
        if analysis_text and txt == analysis_text.strip():
            return True
        if cls.hasHeaderKey(txt, ("project_version", "layer_b_epoch")):
            return False
        return not bool(analysis_text)

    @classmethod
    def extractAnalysisSection1(cls, markdown_text: str) -> str:
        """Extract H1 header plus Section 1 from analysis.md without JSONL."""
        norm = str(markdown_text or "").replace("\r\n", "\n")
        scrubbed = cls.TRAILING_BLOCKS_RE.sub("", norm)
        rec_idx = scrubbed.find("[RECORDS_JSONL]")
        if rec_idx >= 0:
            scrubbed = scrubbed[:rec_idx]
        scrubbed = scrubbed.strip()
        if not scrubbed:
            return ""

        m_sec1 = cls.SECTION1_HEADING_RE.search(scrubbed)
        search_from = m_sec1.end() if m_sec1 else 0
        m_next = cls.NEXT_SECTION_RE.search(scrubbed[search_from:])
        if m_next:
            return scrubbed[: search_from + m_next.start()].strip()
        return scrubbed

    @classmethod
    def _composeEntryBody(
        cls, entry: Dict[str, Any], bundle_kind: str
    ) -> Tuple[str, str]:
        from pathlib import Path

        ctx_txt = str(entry.get("context_text") or "").strip()
        sum_txt = str(entry.get("summary_text") or "").strip()
        if not sum_txt and entry.get("summary_path"):
            sum_txt = (
                Path(entry["summary_path"])
                .read_text(encoding="utf-8", errors="replace")
                .strip()
            )
        if not ctx_txt and entry.get("context_path"):
            ctx_txt = (
                Path(entry["context_path"])
                .read_text(encoding="utf-8", errors="replace")
                .strip()
            )
        default_src = (
            cls.ANALYSIS_MD_FILENAME
            if "analysis" in bundle_kind
            else cls.SUMMARY_MD_FILENAME
        )
        primary_src = str(entry.get("summary_source") or "").strip() or (
            Path(entry["summary_path"]).name
            if entry.get("summary_path")
            else default_src
        )

        if bundle_kind in ("summaries", "analysis"):
            return sum_txt, primary_src
        if bundle_kind == "context":
            return ctx_txt, cls.CONTEXT_MD_FILENAME

        sections: List[str] = []
        sources: List[str] = []
        if ctx_txt:
            sections.append(
                "### User-Provided Item Context (context.md)\n\n" + ctx_txt
            )
            sources.append(cls.CONTEXT_MD_FILENAME)
        if sum_txt:
            sec_title = (
                "Forensic Transcript Analysis"
                if "analysis" in bundle_kind
                else "Executive Transcript Summary"
            )
            sections.append(f"### {sec_title} ({primary_src})\n\n" + sum_txt)
            sources.append(primary_src)
        return "\n\n---\n\n".join(sections), " + ".join(sources)

    @classmethod
    def _renderItemEntries(
        cls,
        selected_entries: Sequence[Dict[str, Any]],
        bundle_kind: str,
        block_noun: str,
    ) -> Dict[str, Any]:
        total = len(selected_entries)
        by_date = sorted(
            selected_entries, key=lambda e: (e["ymd"], e["name"]), reverse=True
        )
        recent_names = {
            e["name"] for e in by_date[: cls.DEFAULT_RECENT_ANCHOR_COUNT]
        }
        hasher = hashlib.sha256()
        item_blocks: List[str] = []
        manifest_rows: List[str] = []
        total_bytes = 0
        counts = {"context": 0, "summary": 0, "analysis": 0}
        merged_mode = bundle_kind in ("context_summaries", "context_analysis")
        sep = "=" * 80

        for idx, entry in enumerate(selected_entries, 1):
            body, src_label = cls._composeEntryBody(entry, bundle_kind)
            if "context.md" in src_label:
                counts["context"] += 1
            if "summary.md" in src_label or "analysis.md" in src_label:
                counts["summary"] += 1
            if "analysis.md" in src_label:
                counts["analysis"] += 1
            raw_b = body.encode("utf-8")
            total_bytes += len(raw_b)
            hasher.update(raw_b)
            item_sha8 = hashlib.sha256(raw_b).hexdigest()[:8].upper()
            iso_dt = cls.formatIsoDate(entry["ymd"])
            rec_tag = (
                " [RECENT-ANCHOR]" if entry["name"] in recent_names else ""
            )
            src_tag = f" | SOURCES: {src_label}" if merged_mode else ""
            manifest_rows.append(
                f"| {idx} | {entry['collection']} | {iso_dt} | {entry['name']}"
                f" | {src_label} | {len(raw_b):,} | {item_sha8} |"
            )
            item_blocks.extend(
                [
                    sep,
                    f"===== [{block_noun} {idx} OF {total} | COLLECTION:"
                    f" {entry['collection']} | DATE: {iso_dt} | ITEM_DIR:"
                    f" {entry['name']}{src_tag}{rec_tag}] =====",
                    sep,
                    "",
                    body,
                    "",
                    f"===== [END {block_noun} {idx} OF {total} | ITEM_EOF:"
                    f" {item_sha8} | ITEM_DIR: {entry['name']}] =====",
                    "",
                ]
            )
        return {
            "eof_sentinel": hasher.hexdigest()[:10].upper(),
            "manifest_rows": manifest_rows,
            "item_blocks": item_blocks,
            "total_payload_bytes": total_bytes,
            "context_count": counts["context"],
            "summary_count": counts["summary"],
            "analysis_count": counts["analysis"],
        }

    @classmethod
    def renderRollupMarkdown(
        cls,
        selected_entries: Sequence[Dict[str, Any]],
        scope_slug: str,
        start_ymd: str,
        end_ymd: str,
        reverse: bool = False,
        include_summary: bool = True,
        include_context: bool = False,
        include_analysis: bool = False,
    ) -> Tuple[str, Dict[str, Any]]:
        """Render zero-backtick rollup Markdown with head and EOF sentinels."""
        bundle_kind = cls.resolveBundleKind(
            include_summary, include_context, include_analysis=include_analysis
        )
        total = len(selected_entries)
        doc_title, block_noun, count_lbl, err_lbl, primary_lbl = (
            cls.HEADING_MAP[bundle_kind]
        )
        if total == 0:
            raise ValueError(
                f"0 eligible {err_lbl} files matched the requested filter."
            )

        rendered = cls._renderItemEntries(
            selected_entries, bundle_kind, block_noun
        )
        eof_s = rendered["eof_sentinel"]
        head_seed = (
            f"HEAD:{bundle_kind}:{scope_slug}:{start_ymd}:{end_ymd}:"
            f"{total}:{eof_s}"
        )
        head_s = hashlib.sha256(head_seed.encode("utf-8")).hexdigest()[:8].upper()
        order_lbl = (
            "Newest-to-Oldest (--reverse)"
            if reverse
            else "Chronological Oldest-to-Newest (Recency-Peak Anchored at EOF)"
        )
        c_open, c_close = "<" + "!--", "--" + ">"
        tot_b = rendered["total_payload_bytes"]
        ctx_n, sum_n = rendered["context_count"], rendered["summary_count"]
        header_lines = [
            f"{c_open} AUDIOX_ROLLUP_HEAD_SENTINEL: {head_s} | KIND:"
            f" {bundle_kind} | ITEMS: {total} | EXPECTED_EOF: {eof_s} {c_close}",
            f"# {doc_title} ({scope_slug}: {start_ymd} to {end_ymd})",
            "",
            f"* **{count_lbl}:** {total} ({tot_b:,} raw payload bytes;"
            f" {ctx_n} context.md, {sum_n} {primary_lbl})",
            f"* **Bundle Mode:** {bundle_kind}",
            f"* **Ordering:** {order_lbl}",
            f"* **Truncation Guard:** Head {head_s} -> Mandatory Final Line"
            f" AUDIOX_PACK_EOF_SENTINEL: {eof_s}",
            "",
            "## ROLLUP MANIFEST & INTEGRITY INDEX",
            "",
            "| # | Collection | Date | Item Directory | Sources | Bytes | Item EOF |",
            "| :--- | :--- | :--- | :--- | :--- | ---: | :--- |",
            *rendered["manifest_rows"],
            "",
            "---",
            "",
        ]
        footer_lines = [
            f"{c_open} AUDIOX_PACK_EOF_SENTINEL: {eof_s} |"
            f" TOTAL_ITEMS_VERIFIED: {total} {c_close}",
            "",
        ]
        full_md = "\n".join(header_lines + rendered["item_blocks"] + footer_lines)
        meta = {
            "bundle_kind": bundle_kind,
            "count": total,
            "context_count": ctx_n,
            "summary_count": sum_n,
            "analysis_count": rendered["analysis_count"],
            "raw_summary_bytes": tot_b,
            "raw_payload_bytes": tot_b,
            "bundle_bytes": len(full_md.encode("utf-8")),
            "head_sentinel": head_s,
            "eof_sentinel": eof_s,
            "scope_slug": scope_slug,
            "start_ymd": start_ymd,
            "end_ymd": end_ymd,
        }
        return full_md, meta

    @classmethod
    def defaultOutputFilename(
        cls,
        scope_slug: str,
        start_ymd: str,
        end_ymd: str,
        include_summary: bool = True,
        include_context: bool = False,
        include_analysis: bool = False,
    ) -> str:
        """Return canonical rollup_kind_scope_start_to_end.md filename."""
        bundle_kind = cls.resolveBundleKind(
            include_summary, include_context, include_analysis=include_analysis
        )
        return f"rollup_{bundle_kind}_{scope_slug}_{start_ymd}_to_{end_ymd}.md"

    # Compatibility alias for resolveBundleKind until CLEAN-SHIMS.
    resolve_bundle_kind = resolveBundleKind
    # Compatibility alias for normalizeYmdBound until CLEAN-SHIMS.
    normalize_ymd_bound = normalizeYmdBound
    # Compatibility alias for extractItemDateYmd until CLEAN-SHIMS.
    extract_item_date_ymd = extractItemDateYmd
    # Compatibility alias for formatIsoDate until CLEAN-SHIMS.
    format_iso_date = formatIsoDate
    # Compatibility alias for hasHeaderKey until CLEAN-SHIMS.
    has_header_key = hasHeaderKey
    # Compatibility alias for isLegacyLayerASummary until CLEAN-SHIMS.
    is_legacy_layer_a_summary = isLegacyLayerASummary
    # Compatibility alias for extractAnalysisSection1 until CLEAN-SHIMS.
    extract_analysis_section1 = extractAnalysisSection1
    # Compatibility alias for renderRollupMarkdown until CLEAN-SHIMS.
    render_rollup_markdown = renderRollupMarkdown
    # Compatibility alias for defaultOutputFilename until CLEAN-SHIMS.
    default_output_filename = defaultOutputFilename
