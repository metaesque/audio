"""Column-aligned <=80-col stage-grouped ASCII formatter for audiox status."""

from pathlib import Path
import sys
import textwrap
from typing import Any, Dict, List, Mapping, Sequence, Tuple

_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import log  # ProgressColumn, TextTable  # noqa: E402


class ReadinessTableFormatter:
    """Renders <=80-col stage-grouped readiness tables and pipeline footers."""

    MAX_WIDTH: int = 80
    ITEM_WIDTH: int = 41
    CHUNKS_WIDTH: int = 9
    UNK_WIDTH: int = 10
    VIEWS_WIDTH: int = 8

    DISPLAY_RAW_AUDIO: str = "raw_audio_pending_transcription"
    DISPLAY_NEEDS_SPEAKERS: str = "needs_speaker_sanitization"
    DISPLAY_SYNTH_READY: str = "transcript_ready_for_synthesis"
    DISPLAY_LEGACY_SYNTH: str = "legacy_synthesized"
    DISPLAY_FIVE_FILE: str = "five_file_complete"
    DISPLAY_CONTEXT_EMPTY: str = "context_or_empty"

    DISPLAY_STAGE_ORDER: Tuple[str, ...] = (
        DISPLAY_RAW_AUDIO,
        DISPLAY_NEEDS_SPEAKERS,
        DISPLAY_SYNTH_READY,
        DISPLAY_LEGACY_SYNTH,
        DISPLAY_FIVE_FILE,
        DISPLAY_CONTEXT_EMPTY,
    )
    PRIMARY_STAGE_ORDER: Tuple[str, ...] = (
        DISPLAY_RAW_AUDIO,
        DISPLAY_NEEDS_SPEAKERS,
        DISPLAY_SYNTH_READY,
        DISPLAY_LEGACY_SYNTH,
        DISPLAY_FIVE_FILE,
    )
    STAGE_TITLES: Mapping[str, str] = {
        DISPLAY_RAW_AUDIO: "Raw Audio Pending Transcription",
        DISPLAY_NEEDS_SPEAKERS: "Needs Speaker Sanitization",
        DISPLAY_SYNTH_READY: "Transcript Ready for v2.10 Synthesis",
        DISPLAY_LEGACY_SYNTH: "Legacy Synthesized",
        DISPLAY_FIVE_FILE: "5-File Complete",
        DISPLAY_CONTEXT_EMPTY: "Context or Empty",
    }

    @classmethod
    def classifyDisplayStage(cls, item: Mapping[str, Any]) -> str:
        """Map an audited item record into its actionable display stage."""
        explicit = str(item.get("display_stage") or "").strip()
        if explicit in cls.STAGE_TITLES:
            return explicit
        raw_stage = str(item.get("stage") or "").strip()
        if raw_stage == cls.DISPLAY_FIVE_FILE:
            return cls.DISPLAY_FIVE_FILE
        if raw_stage == cls.DISPLAY_RAW_AUDIO:
            return cls.DISPLAY_RAW_AUDIO
        if raw_stage == cls.DISPLAY_CONTEXT_EMPTY:
            return cls.DISPLAY_CONTEXT_EMPTY
        unk_turns = int(item.get("unknown_turn_count") or 0)
        if unk_turns > 0:
            return cls.DISPLAY_NEEDS_SPEAKERS
        if raw_stage == cls.DISPLAY_LEGACY_SYNTH:
            return cls.DISPLAY_LEGACY_SYNTH
        return cls.DISPLAY_SYNTH_READY

    @classmethod
    def resolveNextCommand(
        cls,
        display_stage: str,
        project_name: str = "hcip",
        collections: Sequence[str] = ("meetings",),
        missing_html: bool = False,
    ) -> str:
        """Return exact zero-backtick next-step CLI or Make target for stage."""
        proj = str(project_name or "hcip").strip() or "hcip"
        norm_cols = tuple(str(c).strip() for c in collections if str(c).strip())
        is_meetings = norm_cols == ("meetings",) and proj in ("hcip", "audio", "audiox")
        if is_meetings:
            if display_stage == cls.DISPLAY_RAW_AUDIO:
                return f"make -C {proj} meetings-transcribe"
            if display_stage == cls.DISPLAY_NEEDS_SPEAKERS:
                return f"make -C {proj} meetings-sanitize-speakers"
            if display_stage in (
                cls.DISPLAY_SYNTH_READY,
                cls.DISPLAY_LEGACY_SYNTH,
            ):
                return f"make -C {proj} meetings-analyze-all"
            if display_stage == cls.DISPLAY_FIVE_FILE:
                if missing_html:
                    return f"make -C {proj} meetings-html"
                return (
                    "make -C hcip corpus-indexes"
                    if proj == "hcip"
                    else "make -C audiox meetings-bundle"
                )
            return f"Add original.m4a or exclude_items in {proj} config"

        if display_stage == cls.DISPLAY_RAW_AUDIO:
            return (
                f"python3 audio/bin/export_corpus_queue.py"
                f" -p {proj} --transcribe"
            )
        if display_stage == cls.DISPLAY_NEEDS_SPEAKERS:
            return f"python3 audio/bin/resolve_speakers.py -p {proj} --audit"
        if display_stage in (cls.DISPLAY_SYNTH_READY, cls.DISPLAY_LEGACY_SYNTH):
            return (
                f"python3 audio/bin/export_corpus_queue.py"
                f" -p {proj} --synthesize"
            )
        if display_stage == cls.DISPLAY_FIVE_FILE:
            return "make -C audiox html-all"
        return "Stage original.m4a or transcript.md"

    @staticmethod
    def truncateCell(text: str, width: int) -> str:
        """Truncate text deterministically to width chars using trailing '$'."""
        clean = log.ProgressColumn.sanitizeText(text)
        if width <= 0:
            return ""
        if len(clean) <= width:
            return clean
        if width == 1:
            return clean[:1]
        return f"{clean[: width - 1]}$"

    @classmethod
    def formatItemRow(
        cls, row: Mapping[str, Any], multi_collection: bool = False
    ) -> Tuple[str, str, str, str]:
        """Format bounded (item, chunks, unk_turns, views) cells for one row."""
        name = str(row.get("item_name") or "").strip()
        col = str(row.get("collection") or "").strip()
        raw_item = f"{col}/{name}" if multi_collection and col else name
        item_cell = cls.truncateCell(raw_item, cls.ITEM_WIDTH)

        m4a_cnt = int(row.get("part_m4a_count") or 0)
        md_cnt = int(row.get("part_md_count") or 0)
        has_tr = bool(row.get("has_transcript_md"))
        if row.get("needs_chunking"):
            chunks_raw = "raw m4a"
        elif m4a_cnt > 0:
            suffix = "done" if has_tr and md_cnt >= m4a_cnt else (
                "md" if has_tr else "m4a"
            )
            done_n = m4a_cnt if has_tr and md_cnt == 0 else md_cnt
            chunks_raw = f"{done_n}/{m4a_cnt} {suffix}"
            if len(chunks_raw) > cls.CHUNKS_WIDTH:
                chunks_raw = f"{done_n}/{m4a_cnt}"
        elif md_cnt > 0:
            chunks_raw = f"{md_cnt} md"
        else:
            chunks_raw = "-"
        chunks_cell = cls.truncateCell(chunks_raw, cls.CHUNKS_WIDTH)

        unk_turns = int(row.get("unknown_turn_count") or 0)
        unk_spks = int(row.get("unknown_speaker_count") or 0)
        if not has_tr:
            unk_raw = "-"
        elif unk_turns > 0:
            unk_raw = (
                f"{unk_turns}t ({unk_spks}u)"
                if unk_spks > 0
                else f"{unk_turns}t"
            )
        else:
            unk_raw = "0"
        unk_cell = cls.truncateCell(unk_raw, cls.UNK_WIDTH)

        conv_tok = (
            "md"
            if row.get("has_conversation_md")
            else ("sym" if row.get("has_conversation_symlink") else "-")
        )
        html_tok = "html" if row.get("has_conversation_html") else "-"
        views_cell = cls.truncateCell(
            f"{conv_tok}/{html_tok}", cls.VIEWS_WIDTH
        )
        return item_cell, chunks_cell, unk_cell, views_cell

    @classmethod
    def wrapBannerLines(
        cls,
        text: str,
        width: int = MAX_WIDTH,
        indent: str = "  ",
    ) -> List[str]:
        """Word-wrap a single or multi-line banner cleanly within width cols."""
        eff_w = max(20, int(width))
        out: List[str] = []
        for raw_ln in str(text or "").replace("\x60", "").splitlines():
            clean = raw_ln.rstrip()
            if not clean:
                out.append("")
                continue
            if len(clean) <= eff_w:
                out.append(clean)
                continue
            lead = "  " if clean.startswith("  ") else ""
            sub_ind = indent if indent else lead
            wrapped = textwrap.wrap(
                clean.strip(),
                width=eff_w,
                initial_indent=lead,
                subsequent_indent=sub_ind,
                break_long_words=True,
                break_on_hyphens=False,
            )
            out.extend(wrapped or [clean[:eff_w]])
        return out

    @classmethod
    def _renderSummaryHeader(
        cls,
        report: Mapping[str, Any],
        grouped: Mapping[str, List[Mapping[str, Any]]],
    ) -> List[str]:
        """Render <=80-col readiness summary lines above stage tables."""
        proj = str(report.get("project") or "hcip")
        cols = [str(c) for c in (report.get("collections") or ())]
        cols_csv = ",".join(cols)
        total = int(report.get("total_items") or 0)
        excl = int(report.get("excluded_count") or 0)

        base_h1 = (
            f"[AUDIOX-READINESS] Project={proj} | Collections={cols_csv} | "
            f"TotalItems={total}"
        )
        with_excl = f"{base_h1} (Excl={excl})" if excl > 0 else base_h1
        lines: List[str] = cls.wrapBannerLines(with_excl, cls.MAX_WIDTH)

        c_raw = len(grouped.get(cls.DISPLAY_RAW_AUDIO, ()))
        c_spk = len(grouped.get(cls.DISPLAY_NEEDS_SPEAKERS, ()))
        c_syn = len(grouped.get(cls.DISPLAY_SYNTH_READY, ()))
        c_leg = len(grouped.get(cls.DISPLAY_LEGACY_SYNTH, ()))
        c_fiv = len(grouped.get(cls.DISPLAY_FIVE_FILE, ()))
        c_emp = len(grouped.get(cls.DISPLAY_CONTEXT_EMPTY, ()))
        st_line = (
            f"  Stages: Raw={c_raw} | Sanitize={c_spk} | "
            f"SynthReady={c_syn} | Legacy={c_leg} | FiveFile={c_fiv}"
        )
        if c_emp > 0:
            st_line = f"{st_line} | Empty={c_emp}"
        lines.extend(cls.wrapBannerLines(st_line, cls.MAX_WIDTH, "    "))

        m4a_tot = int(report.get("part_m4a_total") or 0)
        md_tot = int(report.get("part_md_total") or 0)
        pend_tot = int(report.get("pending_chunk_total") or 0)
        unchunked = int(report.get("unchunked_raw_count") or 0)
        lines.append(
            f"  Chunks: PartMD={md_tot}/{m4a_tot} | "
            f"Pending={pend_tot} | UnchunkedRaw={unchunked}"
        )
        c_md = int(report.get("conversation_md_count") or 0)
        c_ht = int(report.get("conversation_html_count") or 0)
        v210 = int(report.get("needs_v210_synthesis_count") or 0)
        lines.append(
            f"  Views : ConvMD={c_md}/{total} | "
            f"ConvHTML={c_ht}/{total} | NeedsV210={v210}"
        )
        return lines

    @classmethod
    def _renderStageBlock(
        cls,
        display_stage: str,
        rows: Sequence[Mapping[str, Any]],
        project_name: str,
        collections: Sequence[str],
    ) -> List[str]:
        """Render one <=80-col stage heading, next command, and TextTable."""
        title = cls.STAGE_TITLES.get(display_stage, display_stage)
        if not rows:
            return ["", f"=== {title} (0) -- none ==="]

        missing_html = any(not r.get("has_conversation_html") for r in rows)
        next_cmd = cls.resolveNextCommand(
            display_stage,
            project_name=project_name,
            collections=collections,
            missing_html=missing_html,
        )
        multi_col = len(tuple(collections)) > 1
        table = log.TextTable(
            columns=[
                log.ProgressColumn("item", label="Item", width=cls.ITEM_WIDTH, align="left", truncate_marker="$"),
                log.ProgressColumn("chunks", label="Chunks", width=cls.CHUNKS_WIDTH, align="left", truncate_marker="$"),
                log.ProgressColumn("unk", label="UnkTurns", width=cls.UNK_WIDTH, align="left", truncate_marker="$"),
                log.ProgressColumn("views", label="Views", width=cls.VIEWS_WIDTH, align="left", truncate_marker="$"),
            ],
            max_width=cls.MAX_WIDTH - 2,
            truncate_marker="$",
        )
        table_rows = [
            dict(zip(("item", "chunks", "unk", "views"), cls.formatItemRow(r, multi_collection=multi_col)))
            for r in rows
        ]
        out: List[str] = [
            "",
            f"=== {title} ({len(rows)}) ===",
            *cls.wrapBannerLines(f"  Next: {next_cmd}", cls.MAX_WIDTH, "    "),
        ]
        out.extend(f"  {ln}" for ln in table.renderLines(table_rows))
        return out

    @classmethod
    def renderReadinessReport(
        cls, report: Mapping[str, Any], include_items: bool = True
    ) -> str:
        """Render zero-backtick <=80-col stage-grouped readiness tables."""
        items = list(report.get("items") or ())
        grouped: Dict[str, List[Mapping[str, Any]]] = {
            st: [] for st in cls.DISPLAY_STAGE_ORDER
        }
        for row in items:
            d_stage = cls.classifyDisplayStage(row)
            grouped.setdefault(d_stage, []).append(row)

        lines = cls._renderSummaryHeader(report, grouped)
        if include_items and items:
            proj = str(report.get("project") or "hcip")
            cols = [str(c) for c in (report.get("collections") or ())]
            for st in cls.PRIMARY_STAGE_ORDER:
                lines.extend(
                    cls._renderStageBlock(st, grouped.get(st, ()), proj, cols)
                )
            empty_rows = grouped.get(cls.DISPLAY_CONTEXT_EMPTY, ())
            if empty_rows:
                lines.extend(
                    cls._renderStageBlock(
                        cls.DISPLAY_CONTEXT_EMPTY, empty_rows, proj, cols
                    )
                )
        return "\n".join(lines).replace("\x60", "")

    @classmethod
    def renderPipelineStatus(
        cls, status_obj: Mapping[str, Any], include_items: bool = True
    ) -> str:
        """Render complete <=80-col meetings status report with chain footer."""
        readiness = dict(status_obj.get("readiness") or {})
        lines = cls.renderReadinessReport(
            readiness, include_items=include_items
        ).splitlines()

        spk = dict(status_obj.get("speaker_gate") or {})
        if spk.get("has_unknowns") and spk.get("message"):
            lines.append("")
            lines.extend(
                cls.wrapBannerLines(str(spk["message"]), cls.MAX_WIDTH, "  ")
            )

        proj = str(status_obj.get("project") or readiness.get("project") or "hcip")
        ver = status_obj.get("target_version") or 12
        chain = status_obj.get("active_chain")
        chain_lbl = (
            f"{chain['status']} (wave {chain['active_wave_index']}/"
            f"{chain['wave_count']})"
            if isinstance(chain, Mapping)
            else "IDLE"
        )
        pend = dict(status_obj.get("pending_counts") or {})
        lines.append("")
        lines.extend(
            cls.wrapBannerLines(
                f"[MEETINGS-CHAIN STATUS] Project={proj} (v{ver}) | "
                f"Chain={chain_lbl}",
                cls.MAX_WIDTH,
                "  ",
            )
        )
        lines.extend(
            cls.wrapBannerLines(
                f"  PendingTranscribe={pend.get('transcribe', 0)} | "
                f"PendingLayerA={pend.get('layer_a', 0)} | "
                f"PendingLayerB={pend.get('layer_b', 0)}",
                cls.MAX_WIDTH,
                "    ",
            )
        )
        return "\n".join(lines).replace("\x60", "")

    # Compatibility alias for classifyDisplayStage until CLEAN-SHIMS.
    classify_display_stage = classifyDisplayStage
    # Compatibility alias for resolveNextCommand until CLEAN-SHIMS.
    resolve_next_command = resolveNextCommand
    # Compatibility alias for truncateCell until CLEAN-SHIMS.
    truncate_cell = truncateCell
    # Compatibility alias for formatItemRow until CLEAN-SHIMS.
    format_item_row = formatItemRow
    # Compatibility alias for wrapBannerLines until CLEAN-SHIMS.
    wrap_banner_lines = wrapBannerLines
    # Compatibility alias for renderReadinessReport until CLEAN-SHIMS.
    render_readiness_report = renderReadinessReport
    # Compatibility alias for renderPipelineStatus until CLEAN-SHIMS.
    render_pipeline_status = renderPipelineStatus
