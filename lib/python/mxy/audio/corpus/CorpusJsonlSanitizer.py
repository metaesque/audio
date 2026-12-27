"""Sanitizer for 9-Kind RECORDS_JSONL, QA_INDEX, and zero-JSONL summaries."""

import hashlib
import json
import re
from typing import Any, Dict, List, Mapping, Optional


class CorpusJsonlSanitizer:
    """Sanitizes corpus JSONL/index blocks and builds zero-JSONL summaries."""

    STANDALONE_SUMMARY_MAX_CHARS: int = 3500
    HEADER_SCAN_LINES: int = 40

    ALLOWED_RECORD_KINDS = frozenset(
        {
            "FACT",
            "DECISION",
            "ACTION",
            "QUESTION",
            "RISK",
            "QUOTE",
            "PERSON",
            "MEM",
            "STORY",
        }
    )
    VALID_PRIVACY_TIERS = frozenset({"public", "trusted", "private"})
    JSONL_RECORD_KEYS = frozenset(
        {"kind", "topic_id", "gem_id", "story_slug"}
    )

    RECORDS_BLOCK_RE = re.compile(
        r"\[RECORDS_JSONL\](.*?)\[/RECORDS_JSONL\]",
        re.DOTALL | re.IGNORECASE,
    )
    INDEX_BLOCK_RE = re.compile(
        r"\[(QA_INDEX|CHAT_GEMS_INDEX)\](.*?)\[/\1\]",
        re.DOTALL | re.IGNORECASE,
    )
    FORBIDDEN_SUMMARY_RE = re.compile(
        r"\[/?(?:RECORDS_JSONL|QA_INDEX|CHAT_GEMS_INDEX)\]|\x60{3,}\s*jsonl\b",
        re.IGNORECASE,
    )
    HEADER_KV_RE = re.compile(
        r"^\s*[-*+]?\s*\*{0,2}"
        r"(project_version|layer_a_epoch|layer_b_epoch|prompt_sha12)"
        r"\*{0,2}\s*[:=]\s*([A-Za-z0-9_.-]+)\s*$",
        re.IGNORECASE,
    )
    _SLUG_CLEAN_RE = re.compile(r"[^a-z0-9]+")

    @classmethod
    def computeSha12(cls, raw_text: str) -> str:
        """Compute deterministic 12-hex SHA-256 digest over LF text."""
        norm = str(raw_text or "").replace("\r\n", "\n")
        return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:12]

    @classmethod
    def scrubScalarText(cls, raw_text: str) -> str:
        """Scrub inline backticks and canonicalize founder and family names."""
        cleaned = str(raw_text or "").replace("\x60", "")
        cleaned = re.sub(
            r"\bWade\s+Martin\s+Holst\b",
            "Wade Holst",
            cleaned,
            flags=re.IGNORECASE,
        )
        cleaned = re.sub(
            r"\bPaige\s+Fletcher\b",
            "Paige Holst",
            cleaned,
            flags=re.IGNORECASE,
        )
        return cleaned

    @classmethod
    def hasForbiddenSummaryBlock(cls, markdown_text: str) -> bool:
        """Return True when markdown_text carries any JSONL or index fence."""
        return bool(cls.FORBIDDEN_SUMMARY_RE.search(str(markdown_text or "")))

    @classmethod
    def parseHeaderMeta(cls, markdown_text: str) -> Dict[str, str]:
        """Parse epoch, project_version, and prompt_sha12 header bullets."""
        meta: Dict[str, str] = {}
        lines = str(markdown_text or "").splitlines()[: cls.HEADER_SCAN_LINES]
        for line in lines:
            match = cls.HEADER_KV_RE.match(line.replace("\x60", "").strip())
            if match:
                meta[match.group(1).lower()] = match.group(2).strip()
        return meta

    @classmethod
    def _sanitizeValueTree(cls, val: Any) -> Any:
        if isinstance(val, str):
            return cls.scrubScalarText(val).strip()
        if isinstance(val, list):
            return [cls._sanitizeValueTree(item) for item in val]
        if isinstance(val, dict):
            return {str(k): cls._sanitizeValueTree(v) for k, v in val.items()}
        return val

    @classmethod
    def _sanitizeSingleRecord(cls, raw_obj: Any) -> Optional[Dict[str, Any]]:
        if not isinstance(raw_obj, Mapping):
            return None
        kind = str(raw_obj.get("kind") or "").strip().upper()
        if kind not in cls.ALLOWED_RECORD_KINDS:
            return None
        out: Dict[str, Any] = cls._sanitizeValueTree(dict(raw_obj))
        out["kind"] = kind
        if "topic" in out:
            raw_topic = cls._SLUG_CLEAN_RE.sub(
                "_", str(out["topic"]).lower()
            ).strip("_")
            if raw_topic == "other" or not raw_topic:
                return None
            out["topic"] = raw_topic
        if kind == "PERSON":
            raw_vis = str(
                out.get("vis") or out.get("privacy_tier") or "private"
            ).lower()
            out["vis"] = (
                raw_vis if raw_vis in cls.VALID_PRIVACY_TIERS else "private"
            )
            if not out.get("slug"):
                seed = str(out.get("name") or out.get("person") or "")
                out["slug"] = cls._SLUG_CLEAN_RE.sub(
                    "_", seed.lower()
                ).strip("_")
            if not out["slug"]:
                return None
        elif kind in ("MEM", "STORY"):
            slug_key = (
                "story_slug"
                if kind == "STORY" and "story_slug" in out
                else "slug"
            )
            raw_slug = str(
                out.get(slug_key) or out.get("slug") or out.get("title") or ""
            )
            clean_slug = cls._SLUG_CLEAN_RE.sub("-", raw_slug.lower()).strip(
                "-"
            )
            if not clean_slug or not str(out.get("summary") or "").strip():
                return None
            out[slug_key] = clean_slug
        return out

    @classmethod
    def sanitizeRecordsJsonl(cls, markdown_text: str) -> str:
        """Sanitize 9-Kind RECORDS_JSONL blocks and scrub prose nomenclature."""
        text = str(markdown_text or "").replace("\r\n", "\n")

        def _replace_block(match: re.Match[str]) -> str:
            body = match.group(1)
            clean_rows: List[str] = []
            for raw_line in body.splitlines():
                stripped = raw_line.strip()
                if not stripped or stripped.startswith("\x60\x60\x60"):
                    continue
                stripped = stripped.rstrip(",")
                try:
                    parsed = json.loads(stripped)
                except ValueError:
                    continue
                candidates = parsed if isinstance(parsed, list) else [parsed]
                for item in candidates:
                    san = cls._sanitizeSingleRecord(item)
                    if san is not None:
                        clean_rows.append(
                            json.dumps(
                                san,
                                ensure_ascii=False,
                                separators=(",", ":"),
                            )
                        )
            if not clean_rows:
                return "[RECORDS_JSONL]\n[/RECORDS_JSONL]"
            return (
                "[RECORDS_JSONL]\n"
                + "\n".join(clean_rows)
                + "\n[/RECORDS_JSONL]"
            )

        parts = cls.RECORDS_BLOCK_RE.split(text)
        if len(parts) == 1:
            return cls.scrubScalarText(text).strip() + "\n"
        rebuilt = cls.RECORDS_BLOCK_RE.sub(_replace_block, text)
        out_lines = [cls.scrubScalarText(ln) for ln in rebuilt.splitlines()]
        return "\n".join(out_lines).strip() + "\n"

    @classmethod
    def sanitizeQaAndGemsBlocks(cls, markdown_text: str) -> str:
        """Sanitize QA_INDEX and CHAT_GEMS_INDEX blocks into RFC 8259 JSON."""
        text = cls.sanitizeRecordsJsonl(markdown_text)

        def _replace_idx(match: re.Match[str]) -> str:
            tag = match.group(1).upper()
            raw_body = match.group(2).strip()
            unwrapped = re.sub(
                r"^\s*\x60{3,}[A-Za-z0-9_-]*\n|\n\x60{3,}\s*$", "", raw_body
            ).strip()
            entries: List[Any] = []
            if unwrapped:
                try:
                    parsed = json.loads(unwrapped)
                    entries = parsed if isinstance(parsed, list) else [parsed]
                except ValueError:
                    for raw_line in unwrapped.splitlines():
                        ln = raw_line.strip().rstrip(",")
                        if not ln or ln in ("[", "]"):
                            continue
                        try:
                            obj = json.loads(ln)
                            if isinstance(obj, dict):
                                entries.append(obj)
                        except ValueError:
                            continue
            clean_entries = [
                cls._sanitizeValueTree(e)
                for e in entries
                if isinstance(e, Mapping)
            ]
            serialized = json.dumps(
                clean_entries, indent=2, ensure_ascii=False
            )
            return f"[{tag}]\n{serialized}\n[/{tag}]"

        return cls.INDEX_BLOCK_RE.sub(_replace_idx, text).strip() + "\n"

    @classmethod
    def verifyZeroJsonlSummary(
        cls, markdown_text: str, rel_label: str = "summary.md"
    ) -> Optional[str]:
        """Verify Layer-B summary.md is non-empty with zero JSONL blocks."""
        text = str(markdown_text or "")
        if not text.strip():
            return f"Layer-B {rel_label} is empty."
        hit = cls.FORBIDDEN_SUMMARY_RE.search(text)
        if hit is not None:
            return (
                f"Layer-B {rel_label} must contain zero JSONL blocks "
                f"(found {hit.group(0).strip()})."
            )
        for line_no, raw_line in enumerate(text.splitlines(), 1):
            stripped = raw_line.strip()
            if not (stripped.startswith("{") and stripped.endswith("}")):
                continue
            try:
                parsed = json.loads(stripped)
            except ValueError:
                continue
            if isinstance(parsed, dict) and (
                set(parsed.keys()) & cls.JSONL_RECORD_KEYS
            ):
                return (
                    f"Layer-B {rel_label} must contain zero JSONL records "
                    f"(found JSON object on line {line_no})."
                )
        return None

    @classmethod
    def buildStandaloneSummary(
        cls,
        analysis_markdown: str,
        max_chars: int = STANDALONE_SUMMARY_MAX_CHARS,
    ) -> str:
        """Build a zero-JSONL <= 3,500-char executive brief from analysis.md."""
        stripped = cls.RECORDS_BLOCK_RE.sub("", str(analysis_markdown or ""))
        stripped = cls.INDEX_BLOCK_RE.sub("", stripped)
        kept: List[str] = []
        h2_seen = 0
        for raw_line in stripped.splitlines():
            line = cls.scrubScalarText(raw_line).rstrip()
            if cls.HEADER_KV_RE.match(line.strip()):
                continue
            if line.strip().startswith("\x60\x60\x60"):
                continue
            if line.lstrip().startswith("## "):
                h2_seen += 1
                if h2_seen > 2 and sum(len(x) + 1 for x in kept) >= 900:
                    break
            kept.append(line)
        if kept and kept[0].lstrip().startswith("# "):
            title_tail = kept[0].lstrip()[2:].strip()
            title_tail = re.sub(
                r"^Forensic\s+Analysis\s*:\s*",
                "",
                title_tail,
                flags=re.IGNORECASE,
            )
            kept[0] = (
                f"# Executive Summary: {title_tail}"
                if title_tail
                else "# Executive Summary"
            )
        else:
            kept.insert(0, "# Executive Summary")
        text = "\n".join(kept).strip() + "\n"
        if len(text) <= max_chars:
            return text
        clipped = text[: max_chars - 1].rsplit("\n", 1)[0].rstrip()
        return (clipped or text[: max_chars - 1].rstrip()) + "\n"

    # Compatibility alias for computeSha12 until CLEAN-SHIMS.
    compute_sha12 = computeSha12
    # Compatibility alias for scrubScalarText until CLEAN-SHIMS.
    scrub_scalar_text = scrubScalarText
    # Compatibility alias for sanitizeRecordsJsonl until CLEAN-SHIMS.
    sanitize_records_jsonl = sanitizeRecordsJsonl
    # Compatibility alias for sanitizeQaAndGemsBlocks until CLEAN-SHIMS.
    sanitize_qa_and_gems_blocks = sanitizeQaAndGemsBlocks
    # Compatibility alias for verifyZeroJsonlSummary until CLEAN-SHIMS.
    verify_zero_jsonl_summary = verifyZeroJsonlSummary
    # Compatibility alias for buildStandaloneSummary until CLEAN-SHIMS.
    build_standalone_summary = buildStandaloneSummary
