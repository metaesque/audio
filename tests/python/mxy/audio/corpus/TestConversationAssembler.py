#!/usr/bin/env python3
"""Unit tests for mxy.audio.corpus.ConversationAssembler."""

import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    Path(__file__).resolve().parents[5] / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core, corpus  # SymlinkMaintainer, ConversationAssembler  # noqa: E402


class TestConversationAssembler(unittest.TestCase):
    """Verify Option 1B 5-file reader-priority assembly and legacy routing."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_formatContextSection_legacy(self) -> None:
        """Scrub backticks in context blocks and detect legacy Layer-A files."""
        asm = corpus.ConversationAssembler
        self.assertEqual(asm.formatContextSection("   "), "")
        ctx = asm.formatContextSection("Call about `BESS` sizing.")
        self.assertTrue("\x60" not in ctx, self._diag(ctx, "\x60", False))
        self.assertTrue(
            asm.ITEM_CONTEXT_START in ctx,
            self._diag(ctx, asm.ITEM_CONTEXT_START),
        )
        self.assertEqual(asm.format_context_section(ctx), ctx)

        self.assertTrue(
            asm.isLegacyLayerASummary(
                "# Digest\n- **layer_a_epoch:** 1\n\nBody."
            )
        )
        self.assertTrue(
            asm.isLegacyLayerASummary(
                "# Digest\n- _layer_a_epoch_: 1\n\nBody."
            )
        )
        self.assertTrue(
            asm.is_legacy_layer_a_summary(
                "# Digest\n[RECORDS_JSONL]\n{}\n[/RECORDS_JSONL]"
            )
        )
        self.assertFalse(
            asm.isLegacyLayerASummary(
                "# Brief\n- **layer_a_epoch:** 1\n- _project_version_: 12\n"
            )
        )
        self.assertFalse(
            asm.isLegacyLayerASummary(
                "# Brief\n- **project_version:** 12\n\nBody."
            )
        )

    def test_discoverTargetVersions(self) -> None:
        """Discover versions across unversioned details.md and _vK files."""
        asm = corpus.ConversationAssembler
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp).resolve() / "20261130-0900-Vers"
            item.mkdir(parents=True)
            (item / "actions_v10.md").write_text("# v10", encoding="utf-8")
            (item / "details_v11.md").write_text("# v11", encoding="utf-8")
            (item / "details.md").write_text(
                "# v12\n- **project_version:** 12\n", encoding="utf-8"
            )

            self.assertEqual(asm.discoverTargetVersions(item), [10, 11, 12])
            self.assertEqual(asm.discover_target_versions(item, 11), [11])
            self.assertEqual(asm.discoverTargetVersions(item, 99), [])

    def test_assembleItemVersion_fivefile(self) -> None:
        """Stitch context -> summary -> details -> analysis -> transcript."""
        asm = corpus.ConversationAssembler
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            five_dir = root / "audio" / "meetings" / "20261130-0900-MNP"
            unmig_dir = root / "audio" / "meetings" / "20261129-1842-Bros"
            solo_dir = root / "qs_analysis" / "personal_hike"
            for d in (five_dir, unmig_dir, solo_dir):
                d.mkdir(parents=True)

            (five_dir / "context.md").write_text("MNP tax call context.", encoding="utf-8")
            (five_dir / "context.proposed.md").write_text("Unverified guess.", encoding="utf-8")
            (five_dir / "summary.md").write_text(
                "# HCIP Executive Brief\n- **project_version:** 12\n\nBrief.", encoding="utf-8"
            )
            (five_dir / "details.md").write_text(
                "# HCIP v12 Contextual Dossier\n- **project_version:** 12\n\nDeep.",
                encoding="utf-8",
            )
            (five_dir / "analysis.md").write_text(
                "# Forensic Fact & Quantitative Digest\n"
                "- **layer_a_epoch:** 1\n\n[RECORDS_JSONL]\n{}\n[/RECORDS_JSONL]", encoding="utf-8"
            )
            (five_dir / "transcript.md").write_text(
                "# Verbatim Master Transcript\n[" + "00:05] **Wade Holst:** Hello.",
                encoding="utf-8",
            )

            (unmig_dir / "summary.md").write_text(
                "# Legacy Forensic Digest\n- **layer_a_epoch:** 1\n\n"
                '[RECORDS_JSONL]\n{"kind":"FACT"}\n[/RECORDS_JSONL]', encoding="utf-8"
            )
            (unmig_dir / "details.md").write_text(
                "# HCIP Strategic Deltas\n- **project_version:** 12\n\nDeltas.", encoding="utf-8"
            )
            (unmig_dir / "transcript.md").write_text(
                "# Verbatim Master Transcript\n[" + "00:10] **Todd Holst:** Yard check.",
                encoding="utf-8",
            )
            os.symlink("conversation_v10.md", unmig_dir / "conversation.md")

            (solo_dir / "summary.md").write_text(
                "# Personal Brief\nTrail summary.", encoding="utf-8"
            )
            (solo_dir / "analysis.md").write_text(
                "# Personal Forensic Analysis\n"
                '[RECORDS_JSONL]\n{"kind":"MEM"}\n[/RECORDS_JSONL]',
                encoding="utf-8",
            )
            (solo_dir / "transcript.md").write_text(
                "# Lossless Chat Transcript\nTurn 1.", encoding="utf-8"
            )

            t0 = time.perf_counter()
            res_five = asm.assembleItemVersion(five_dir)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            self.assertTrue(res_five["assembled"])
            self.assertLess(elapsed_ms, 50.0)
            self.assertEqual(
                res_five["section_order"],
                ["context", "summary", "details", "analysis", "transcript"],
            )

            conv_five = (five_dir / "conversation.md").read_text(
                encoding="utf-8"
            )
            self.assertTrue(
                "Unverified guess." not in conv_five,
                self._diag(conv_five, "Unverified", False),
            )
            self.assertLess(
                conv_five.index("MNP tax call context."),
                conv_five.index("# HCIP Executive Brief"),
            )
            self.assertLess(
                conv_five.index("# HCIP Executive Brief"),
                conv_five.index("# HCIP v12 Contextual Dossier"),
            )
            self.assertLess(
                conv_five.index("# HCIP v12 Contextual Dossier"),
                conv_five.index("# Forensic Fact"),
            )
            self.assertLess(
                conv_five.index("# Forensic Fact"),
                conv_five.index("# Verbatim Master Transcript"),
            )

            tree_res = asm.assembleTree(
                [root / "audio", root / "qs_analysis"]
            )
            self.assertEqual(tree_res["assembled_items"], 3)

            conv_unmig = (unmig_dir / "conversation.md").read_text(
                encoding="utf-8"
            )
            self.assertFalse((unmig_dir / "conversation.md").is_symlink())
            self.assertEqual(conv_unmig.count("# Legacy Forensic Digest"), 1)
            self.assertLess(
                conv_unmig.index("# HCIP Strategic Deltas"),
                conv_unmig.index("# Legacy Forensic Digest"),
            )

            conv_solo = (solo_dir / "conversation.md").read_text(
                encoding="utf-8"
            )
            self.assertLess(
                conv_solo.index("# Personal Brief"),
                conv_solo.index("# Personal Forensic Analysis"),
            )

    def test_discoverItemDirs_dryrun(self) -> None:
        """Skip project roots/archives and honor dry_run without disk writes."""
        asm = corpus.ConversationAssembler
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            ax = root / "audio"
            ax.mkdir()
            (ax / "audiox_project.json").write_text("{}", encoding="utf-8")
            (ax / "summary.md").write_text("Ignore root", encoding="utf-8")
            item = ax / "meetings" / "20261201-Item"
            arch = ax / "_legacy_archive" / "20260101-Old"
            for d in (item, arch):
                d.mkdir(parents=True)
                (d / "details.md").write_text("# Details", encoding="utf-8")
                (d / "summary.md").write_text("# Summary", encoding="utf-8")

            found = asm.discoverItemDirs([ax, root / "missing"])
            self.assertEqual(found, [item])

            dry = asm.assembleItemDir(item, dry_run=True)
            self.assertTrue(dry["assembled"])
            self.assertFalse((item / "conversation.md").exists())

            item_sync = core.SymlinkMaintainer.syncItemSymlink(
                item, dry_run=False, replace_regular_file=True
            )
            self.assertFalse(item_sync["updated"])


if __name__ == "__main__":
    unittest.main()
