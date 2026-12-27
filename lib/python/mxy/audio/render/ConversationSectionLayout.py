"""Pillar classifier and collapsible disclosure policy for conversation.html."""

import re
from typing import Any, Dict, List, Sequence, Tuple


class ConversationSectionLayout:
    """Classifies 5-file conversation pillars and computes disclosure state."""

    PILLAR_CONTEXT: str = "context"
    PILLAR_SUMMARY: str = "summary"
    PILLAR_DETAILS: str = "details"
    PILLAR_ANALYSIS: str = "analysis"
    PILLAR_TRANSCRIPT: str = "transcript"
    PILLAR_SECTION: str = "section"

    CONTEXT_TITLE_RE = re.compile(
        r"(?:authoritative\s+user-provided\s+context|\bcontext\.md\b|"
        r"\bhuman\s+context\b)",
        re.IGNORECASE,
    )
    TRANSCRIPT_TITLE_RE = re.compile(
        r"(?:\bverbatim\b[^\n]*\btranscript\b|\blossless\s+chat\s+transcript\b"
        r"|\bde-?bloated\s+chat\s+transcript\b|\bmaster\s+transcript\b"
        r"|^\s*transcript(?:\b|\s*[-:\u2014]))",
        re.IGNORECASE,
    )
    DETAILS_TITLE_RE = re.compile(
        r"(?:\bcontextual\s+(?:intelligence|dossier)\b|\baction\s+dossier\b"
        r"|\bstrategic\s+(?:deltas|impact|rollup)\b|\baction\s+(?:plan|items)\b"
        r"|\bbaseline\s+reconciliation\b|\bstress-test\b|\bdetails\.md\b"
        r"|\bchat\s+details\b|\bhcip\b[^\n]*\bdetails\b"
        r"|^\s*details(?:\b|\s*[-:\u2014(]))",
        re.IGNORECASE,
    )
    ANALYSIS_TITLE_RE = re.compile(
        r"(?:\bforensic\s+(?:fact|digest|analysis|ledger)\b|"
        r"\bquantitative\s+digest\b|\bspec-unbiased\b|\banalysis\.md\b|"
        r"\bturn-by-turn\s+ledger\b|^\s*analysis(?:\b|\s*[-:\u2014]))",
        re.IGNORECASE,
    )
    SUMMARY_TITLE_RE = re.compile(
        r"(?:\bexecutive\s+(?:human\s+)?(?:brief|summary)\b|\b5-min(?:ute)?\b"
        r"|\bhuman\s+brief\b|\bsummary\.md\b|\bchat\s+summary\b"
        r"|^\s*(?:brief|summary)(?:\b|\s*[-:\u2014]))",
        re.IGNORECASE,
    )
    LAYER_A_BODY_RE = re.compile(
        r"\blayer_a_epoch\b\s*[:=]\s*\d+", re.IGNORECASE
    )
    LAYER_B_BODY_RE = re.compile(
        r"\b(?:project_version|layer_b_epoch)\b\s*[:=]\s*\d+", re.IGNORECASE
    )

    @classmethod
    def classifyPillar(cls, title: str, body_hint: str = "") -> Tuple[str, str]:
        """Classify an H1 section title and body hint into (kind, badge)."""
        clean_title = str(title or "").replace("\x60", "").strip()
        hint = str(body_hint or "")
        has_records = "[RECORDS_JSONL]" in hint
        has_lb_idx = "[QA_INDEX]" in hint or "[CHAT_GEMS_INDEX]" in hint

        if cls.CONTEXT_TITLE_RE.search(clean_title):
            return cls.PILLAR_CONTEXT, "User Context"
        if cls.TRANSCRIPT_TITLE_RE.search(clean_title):
            return cls.PILLAR_TRANSCRIPT, "Verbatim Transcript"
        if cls.DETAILS_TITLE_RE.search(clean_title) or has_lb_idx:
            return cls.PILLAR_DETAILS, "Project Details"
        if cls.ANALYSIS_TITLE_RE.search(clean_title):
            return cls.PILLAR_ANALYSIS, "Forensic Analysis"
        if cls.SUMMARY_TITLE_RE.search(clean_title):
            if has_records and not cls.LAYER_B_BODY_RE.search(hint):
                return cls.PILLAR_ANALYSIS, "Forensic Analysis"
            return cls.PILLAR_SUMMARY, "Executive Summary"
        if (
            has_records
            and cls.LAYER_A_BODY_RE.search(hint)
            and not cls.LAYER_B_BODY_RE.search(hint)
        ):
            return cls.PILLAR_ANALYSIS, "Forensic Analysis"
        return cls.PILLAR_SECTION, "Section"

    @classmethod
    def shouldExpandSection(
        cls,
        pillar_kind: str,
        level: int,
        root_index: int = 0,
        has_summary_pillar: bool = True,
        collapse_transcript: bool = True,
    ) -> bool:
        """Return True when a disclosure node renders expanded by default."""
        if int(level) >= 2:
            return True
        kind = str(pillar_kind or cls.PILLAR_SECTION).lower()
        if kind in (cls.PILLAR_SUMMARY, cls.PILLAR_CONTEXT):
            return True
        if kind in (cls.PILLAR_DETAILS, cls.PILLAR_ANALYSIS):
            return False
        if kind == cls.PILLAR_TRANSCRIPT:
            return False if collapse_transcript is not False else False
        return bool(not has_summary_pillar and int(root_index) == 0)

    @classmethod
    def _collectNodeHint(
        cls, node: Dict[str, Any], max_chars: int = 2400
    ) -> str:
        """Extract bounded plain-text hint from a root section node's blocks."""
        chunks: List[str] = []
        used = 0
        for blk in node.get("blocks") or ():
            raw = str(blk.get("text") or blk.get("code") or "")
            if not raw and blk.get("items"):
                raw = "\n".join(
                    str(it.get("text") or "") for it in blk["items"][:6]
                )
            if raw:
                chunks.append(raw)
                used += len(raw)
                if used >= max_chars:
                    break
        return "\n".join(chunks)[:max_chars]

    @classmethod
    def _annotateChildren(
        cls, children: Sequence[Dict[str, Any]], pillar_kind: str
    ) -> None:
        """Propagate root pillar_kind and default_open onto nested H2/H3 nodes."""
        for child in children:
            lvl = int(child.get("level") or 2)
            child["pillar_kind"] = pillar_kind
            child["default_open"] = cls.shouldExpandSection(pillar_kind, lvl)
            cls._annotateChildren(child.get("children") or (), pillar_kind)

    @classmethod
    def annotateSectionRoots(
        cls, roots: Sequence[Dict[str, Any]], collapse_transcript: bool = True
    ) -> List[Dict[str, Any]]:
        """Classify root pillars and set default_open across the section tree."""
        root_list = list(roots)
        for node in root_list:
            hint = cls._collectNodeHint(node)
            has_root_turns = any(
                b.get("type") == "transcript" and b.get("turns")
                for b in (node.get("blocks") or ())
            )
            has_child_turns = any(
                any(
                    b.get("type") == "transcript" and b.get("turns")
                    for b in (ch.get("blocks") or ())
                )
                for ch in (node.get("children") or ())
            )
            if has_root_turns or has_child_turns:
                p_kind, p_badge = cls.PILLAR_TRANSCRIPT, "Verbatim Transcript"
            else:
                p_kind, p_badge = cls.classifyPillar(
                    str(node.get("title") or ""), hint
                )
            node["pillar_kind"] = p_kind
            node["pillar_badge"] = p_badge
            if "pillar_cls" in node:
                node["pillar_cls"] = f"pillar-{p_kind}"

        has_summary = any(
            n.get("pillar_kind") == cls.PILLAR_SUMMARY for n in root_list
        )
        for idx, node in enumerate(root_list):
            p_kind = str(node.get("pillar_kind") or cls.PILLAR_SECTION)
            node["default_open"] = cls.shouldExpandSection(
                p_kind,
                int(node.get("level") or 1),
                root_index=idx,
                has_summary_pillar=has_summary,
                collapse_transcript=collapse_transcript,
            )
            cls._annotateChildren(node.get("children") or (), p_kind)
        return root_list

    @classmethod
    def computeNodeMetrics(cls, sec_node: Dict[str, Any]) -> Dict[str, int]:
        """Count nested subsections and transcript dialogue turns in sec_node."""
        turns = sum(
            len(blk.get("turns") or ())
            for blk in (sec_node.get("blocks") or ())
            if blk.get("type") == "transcript"
        )
        children = sec_node.get("children") or ()
        subsecs = len(children)
        for child in children:
            cm = cls.computeNodeMetrics(child)
            subsecs += cm["subsecs"]
            turns += cm["turns"]
        return {"subsecs": subsecs, "turns": turns}

    @classmethod
    def computeTreeMetrics(
        cls, roots: Sequence[Dict[str, Any]]
    ) -> Dict[str, int]:
        """Aggregate total root pillars, nested subsections, and turns."""
        total_subsecs = 0
        total_turns = 0
        for root in roots:
            m = cls.computeNodeMetrics(root)
            total_subsecs += m["subsecs"]
            total_turns += m["turns"]
        return {
            "pillars": len(roots),
            "subsecs": total_subsecs,
            "turns": total_turns,
        }

    # Compatibility alias for classifyPillar until CLEAN-SHIMS.
    classify_pillar = classifyPillar
    # Compatibility alias for shouldExpandSection until CLEAN-SHIMS.
    should_expand_section = shouldExpandSection
    # Compatibility alias for annotateSectionRoots until CLEAN-SHIMS.
    annotate_section_roots = annotateSectionRoots
    # Compatibility alias for computeNodeMetrics until CLEAN-SHIMS.
    compute_node_metrics = computeNodeMetrics
    # Compatibility alias for computeTreeMetrics until CLEAN-SHIMS.
    compute_tree_metrics = computeTreeMetrics
