#!/usr/bin/env python3
"""Unit tests for mxy.audio.corpus.ReadinessTableFormatter."""

from pathlib import Path
import sys
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
AUDIOX_ROOT = Path(__file__).resolve().parents[5]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    AUDIOX_ROOT / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import corpus  # ReadinessTableFormatter  # noqa: E402


class TestReadinessTableFormatter(unittest.TestCase):
    """Verify <=80-col stage-grouped TextTable output, truncation, and footers."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_classifyDisplayStage_fiveGroups(self) -> None:
        """Route items across raw, speaker-sanitize, synth-ready, legacy, 5f."""
        fmt = corpus.ReadinessTableFormatter
        self.assertTrue("ReadinessTableFormatter" in corpus.__all__)
        self.assertEqual(
            fmt.classifyDisplayStage({"stage": "raw_audio_pending_transcription"}),
            fmt.DISPLAY_RAW_AUDIO,
        )
        self.assertEqual(
            fmt.classify_display_stage(
                {"stage": "transcript_pending_synthesis", "unknown_turn_count": 14}
            ),
            fmt.DISPLAY_NEEDS_SPEAKERS,
        )
        self.assertEqual(
            fmt.classifyDisplayStage(
                {"stage": "transcript_pending_synthesis", "unknown_turn_count": 0}
            ),
            fmt.DISPLAY_SYNTH_READY,
        )
        self.assertEqual(
            fmt.classifyDisplayStage(
                {"stage": "legacy_synthesized", "unknown_turn_count": 0}
            ),
            fmt.DISPLAY_LEGACY_SYNTH,
        )
        self.assertEqual(
            fmt.classifyDisplayStage(
                {"stage": "five_file_complete", "unknown_turn_count": 2}
            ),
            fmt.DISPLAY_FIVE_FILE,
        )

    def test_resolveNextCommand_targets(self) -> None:
        """Return exact Make targets for meetings and CLI commands for other."""
        fmt = corpus.ReadinessTableFormatter
        self.assertEqual(
            fmt.resolveNextCommand(fmt.DISPLAY_RAW_AUDIO, "hcip", ["meetings"]),
            "make -C hcip meetings-transcribe",
        )
        self.assertEqual(
            fmt.resolve_next_command(fmt.DISPLAY_NEEDS_SPEAKERS, "hcip", ["meetings"]),
            "make -C hcip meetings-sanitize-speakers",
        )
        self.assertEqual(
            fmt.resolveNextCommand(fmt.DISPLAY_SYNTH_READY, "hcip", ["meetings"]),
            "make -C hcip meetings-analyze-all",
        )
        self.assertEqual(
            fmt.resolveNextCommand(
                fmt.DISPLAY_FIVE_FILE, "hcip", ["meetings"], missing_html=True
            ),
            "make -C hcip meetings-html",
        )
        self.assertEqual(
            fmt.resolveNextCommand(
                fmt.DISPLAY_FIVE_FILE, "hcip", ["meetings"], missing_html=False
            ),
            "make -C hcip corpus-indexes",
        )
        other = fmt.resolveNextCommand(fmt.DISPLAY_RAW_AUDIO, "hcip", ["moonshots"])
        self.assertTrue("export_corpus_queue.py" in other, other)

    def test_formatItemRow_dollar(self) -> None:
        """Keep 40-char HCIP slugs intact and truncate >41-char slugs with '$'."""
        fmt = corpus.ReadinessTableFormatter
        hcip_long = "20261113-1426-Generators-Simmson-Maxwell"
        c_it, c_ch, c_un, c_vw = fmt.formatItemRow(
            {
                "collection": "meetings",
                "item_name": hcip_long,
                "part_m4a_count": 4,
                "part_md_count": 0,
                "has_transcript_md": False,
                "has_conversation_md": False,
                "has_conversation_html": False,
            }
        )
        self.assertEqual(c_it, hcip_long)
        self.assertEqual(c_ch, "0/4 m4a")
        self.assertEqual(c_un, "-")
        self.assertEqual(c_vw, "-/-")

        overlong = "20261215-1000-Extremely-Long-Synthetic-Vendor-Meeting-Name"
        c_it2, c_ch2, c_un2, c_vw2 = fmt.format_item_row(
            {
                "collection": "meetings",
                "item_name": overlong,
                "part_m4a_count": 3,
                "part_md_count": 3,
                "has_transcript_md": True,
                "unknown_turn_count": 48,
                "unknown_speaker_count": 3,
                "has_conversation_symlink": True,
                "has_conversation_html": True,
            },
            multi_collection=True,
        )
        self.assertEqual(len(c_it2), fmt.ITEM_WIDTH)
        self.assertTrue(c_it2.endswith("$"), c_it2)
        self.assertFalse(c_it2.endswith("..."), c_it2)
        self.assertEqual(c_ch2, "3/3 done")
        self.assertEqual(c_un2, "48t (3u)")
        self.assertEqual(c_vw2, "sym/html")

    def test_renderReadinessReport_eightyCol(self) -> None:
        """Enforce <=80 cols, TextTable '$' truncation, and zero backticks."""
        fmt = corpus.ReadinessTableFormatter
        report = {
            "project": "hcip",
            "collections": ["meetings"],
            "total_items": 4,
            "excluded_count": 1,
            "part_m4a_total": 7,
            "part_md_total": 3,
            "pending_chunk_total": 4,
            "unchunked_raw_count": 0,
            "conversation_md_count": 1,
            "conversation_html_count": 0,
            "needs_v210_synthesis_count": 3,
            "items": [
                {
                    "collection": "meetings",
                    "item_name": "20261215-1000-Extremely-Long-Synthetic-Vendor-Meeting-Name",
                    "stage": "raw_audio_pending_transcription",
                    "part_m4a_count": 4,
                    "part_md_count": 0,
                    "has_transcript_md": False,
                },
                {
                    "collection": "meetings",
                    "item_name": "20261122-1449-Family",
                    "stage": "transcript_pending_synthesis",
                    "part_m4a_count": 0,
                    "part_md_count": 0,
                    "has_transcript_md": True,
                    "unknown_turn_count": 35,
                    "unknown_speaker_count": 2,
                },
                {
                    "collection": "meetings",
                    "item_name": "20261106-0950-Paul-Parks",
                    "stage": "transcript_pending_synthesis",
                    "part_m4a_count": 3,
                    "part_md_count": 3,
                    "has_transcript_md": True,
                    "unknown_turn_count": 0,
                    "unknown_speaker_count": 0,
                },
                {
                    "collection": "meetings",
                    "item_name": "20261202-1301-Dell-DSX",
                    "stage": "legacy_synthesized",
                    "part_m4a_count": 0,
                    "part_md_count": 0,
                    "has_transcript_md": True,
                    "unknown_turn_count": 0,
                    "has_conversation_md": True,
                },
            ],
        }
        out = fmt.render_readiness_report(report, include_items=True)
        self.assertTrue("\x60" not in out, self._diag(out, "\x60", False))
        self.assertFalse("..." in out, self._diag(out, "...", False))
        for line in out.splitlines():
            self.assertLessEqual(len(line), 80, f"Over 80 cols ({len(line)}): {line}")
        for needle in (
            "TotalItems=4 (Excl=1)",
            "=== Raw Audio Pending Transcription (1) ===",
            "Next: make -C hcip meetings-transcribe",
            "20261215-1000-Extremely-Long-Synthetic-V$",
            "=== Needs Speaker Sanitization (1) ===",
            "Next: make -C hcip meetings-sanitize-speakers",
            "=== Transcript Ready for v2.10 Synthesis (1) ===",
            "Next: make -C hcip meetings-analyze-all",
            "=== Legacy Synthesized (1) ===",
            "=== 5-File Complete (0) -- none ===",
            "35t (2u)",
        ):
            self.assertTrue(needle in out, self._diag(out, needle))

    def test_renderPipelineStatus_wrapsWarnings(self) -> None:
        """Wrap long speaker warnings and chain status lines within <=80 cols."""
        fmt = corpus.ReadinessTableFormatter
        long_warn = (
            "[AUDIOX-SPEAKERS WARNING] 9 item(s) carry 22 unresolved unknown "
            "label(s) across 240 turn(s): 20261116-1458-MD-Land-Permissions, "
            "20261122-1449-Family, 20261126-1906-Hays75-School, "
            "20261127-1908-Brad-Leeson (+5 more). Run "
            "\x60make -C hcip meetings-sanitize-speakers\x60."
        )
        status_obj = {
            "project": "hcip",
            "target_version": 12,
            "readiness": {
                "project": "hcip",
                "collections": ["meetings"],
                "total_items": 0,
                "items": [],
            },
            "speaker_gate": {"has_unknowns": True, "message": long_warn},
            "pending_counts": {"transcribe": 13, "layer_a": 38, "layer_b": 40},
            "active_chain": {
                "status": "RUNNING",
                "active_wave_index": 2,
                "wave_count": 5,
            },
        }
        rendered = fmt.render_pipeline_status(status_obj)
        self.assertTrue("\x60" not in rendered, self._diag(rendered, "\x60", False))
        for line in rendered.splitlines():
            self.assertLessEqual(len(line), 80, f"Over 80 cols ({len(line)}): {line}")
        for needle in (
            "[AUDIOX-SPEAKERS WARNING]",
            "[MEETINGS-CHAIN STATUS] Project=hcip (v12) | Chain=RUNNING (wave 2/5)",
            "PendingTranscribe=13 | PendingLayerA=38 | PendingLayerB=40",
        ):
            self.assertTrue(needle in rendered, self._diag(rendered, needle))


if __name__ == "__main__":
    unittest.main()
