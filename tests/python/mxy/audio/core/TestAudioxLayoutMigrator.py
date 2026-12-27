"""Unit tests for mxy.audio.core.AudioxLayoutMigrator."""

import importlib.util
import os
from pathlib import Path
import sys
import tempfile
from typing import Any, Sequence
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
AUDIOX_ROOT = Path(__file__).resolve().parents[5]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    AUDIOX_ROOT / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core  # AudioxLayoutMigrator, AudioxWorkspacePaths  # noqa: E402


def _loadBundleMeetingMetasCli() -> Any:
    """Dynamically load bundle_meeting_metas CLI module for path tests."""
    script_p = AUDIOX_ROOT / "bin" / "bundle_meeting_metas.py"
    spec = importlib.util.spec_from_file_location(
        "bundle_meeting_metas_cli", script_p
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestAudioxLayoutMigrator(unittest.TestCase):
    """Verify Option 1B layout migration, summary preservation, and reversion."""

    @staticmethod
    def _diag(buf: str, needle: str) -> str:
        """Return bounded 120-char diagnostic string for assertTrue."""
        return f"Missing {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    @staticmethod
    def _seqDiag(seq: Sequence[str], needle: str) -> str:
        """Return bounded diagnostic string for sequence membership."""
        preview = ", ".join(seq[:6])[:120]
        return f"Missing {needle!r} in [{preview}]"

    def test_slugifyTitle_youtube(self) -> None:
        """Slugify long video titles and format canonical YouTube folders."""
        mig = core.AudioxLayoutMigrator
        self.assertEqual(mig.slugifyTitle("   "), "video")
        folder = mig.deriveYoutubeFolderName(
            "20261023", "LeSIe50WfLI", "Moonshots #305 SpaceX AI"
        )
        self.assertEqual(
            folder, "20261023-LeSIe50WfLI-moonshots_305_spacex_ai"
        )
        cfg = mig.buildDefaultHcipProjectConfig()
        patterns = [item["pattern"] for item in cfg["contextAttachments"]]
        self.assertTrue(
            "meta_operations_manual.md" in patterns,
            self._seqDiag(patterns, "meta_operations_manual.md"),
        )

    def test_splitCombinedSynthesisText_stub(self) -> None:
        """Split legacy YouTube Markdown and stub single-section syntheses."""
        mig = core.AudioxLayoutMigrator
        sum_only, stub_act = mig.splitCombinedSynthesisText("# Solo Summary\nBody")
        self.assertTrue(
            "# Solo Summary" in sum_only, self._diag(sum_only, "# Solo Summary")
        )
        self.assertTrue(
            mig.STUB_MARKER_PREFIX in stub_act,
            self._diag(stub_act, mig.STUB_MARKER_PREFIX),
        )

    def test_migrateProject_reversion(self) -> None:
        """Preserve canonical summary.md, migrate YouTube, and reversion v10->v9."""
        mig = core.AudioxLayoutMigrator
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            hcip_data = root / "hcip" / "data"
            hcip_data.mkdir(parents=True, exist_ok=True)
            (hcip_data / "hcip_llm_v10.md").write_text("# v10", encoding="utf-8")

            memo_file = root / "external_memos" / "memo1.m4a"
            memo_file.parent.mkdir(parents=True)
            memo_file.write_bytes(b"audio-bytes")

            leg_m = hcip_data / "audio_legacy" / "20261113-1330-Simson"
            leg_m.mkdir(parents=True)
            rel_target = os.path.relpath(memo_file, start=leg_m)
            os.symlink(rel_target, leg_m / "original.m4a")
            (leg_m / "executive_summary.md").write_text(
                "# Executive Summary\nSum", encoding="utf-8"
            )
            (leg_m / "actions.md").write_text("# Actions\nAct", encoding="utf-8")
            (leg_m / "conversation.md").write_text(
                "# Executive Summary\nSum\n\n---\n\n# Actions\nAct\n\n---\n\n"
                "# Verbatim Master Transcript - 20261113-1330-Simson\nLine 1\n", encoding="utf-8"
            )

            existing_m = hcip_data / "audio" / "meetings" / "20261117-1000-MNP"
            existing_m.mkdir(parents=True)
            (existing_m / "transcript.md").write_text("# Transcript\nBody\n", encoding="utf-8")
            (existing_m / "summary.md").write_text(
                "# Timeless Canonical Summary\nKeep me!\n", encoding="utf-8"
            )
            (existing_m / "summary_v10.md").write_text("# Old v10 Sum\n", encoding="utf-8")
            (existing_m / "actions_v10.md").write_text("# Actions v10\n", encoding="utf-8")
            (existing_m / "conversation_v10.md").write_text("# Conv v10\n", encoding="utf-8")

            leg_yt_dir = hcip_data / "youtube" / "moonshots"
            leg_yt_dir.mkdir(parents=True)
            sample_yt = (
                '---\nvideo_id: "LeSIe50WfLI"\n'
                'title: "Moonshots #305 SpaceX AI"\n'
                'publish_date: "2026-10-23"\n---\n\n'
                "# Moonshots #305\n\n---\n\n"
                "## HCIP Strategic Synthesis & Speaker Analysis: Moonshots #305\n\n"
                "### 1. Executive Signal\nSignal body.\n\n"
                "### 2. Technical & Infrastructure Deltas\nDelta body.\n\n---\n\n"
                "## Verbatim Time-Coded Transcript\n\n```text\n"
                "[" + "00:00:07] Opening remarks.\n```\n"
            )
            (leg_yt_dir / "2026-10-23-LeSIe50WfLI.md").write_text(sample_yt, encoding="utf-8")

            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            dry = mig.migrateProject(paths, "hcip", dry_run=True)
            self.assertTrue(dry["dry_run"])
            self.assertFalse((hcip_data / "audio" / "moonshots").exists())

            live = mig.migrateProject(paths, "hcip", dry_run=False)
            self.assertEqual(live["version"], 10)

            new_m = hcip_data / "audio" / "meetings" / "20261113-1330-Simson"
            self.assertTrue(
                (new_m / "original.m4a").resolve().samefile(memo_file)
            )
            self.assertTrue((new_m / "summary.md").is_file())
            self.assertFalse((new_m / "summary_v10.md").exists())
            self.assertTrue((new_m / "actions_v10.md").is_file())
            self.assertEqual(
                os.readlink(new_m / "conversation.md"), "conversation_v10.md"
            )

            kept_sum = (existing_m / "summary.md").read_text(encoding="utf-8")
            self.assertTrue(
                "Timeless Canonical Summary" in kept_sum,
                self._diag(kept_sum, "Timeless Canonical Summary"),
            )

            yt_folder = next((hcip_data / "audio" / "moonshots").iterdir())
            yt_sum = (yt_folder / "summary.md").read_text(encoding="utf-8")
            yt_act = (yt_folder / "actions_v10.md").read_text(encoding="utf-8")
            self.assertTrue(
                "Signal body." in yt_sum, self._diag(yt_sum, "Signal body.")
            )
            self.assertFalse((yt_folder / "summary_v10.md").exists())
            self.assertTrue(
                "Delta body." in yt_act, self._diag(yt_act, "Delta body.")
            )

            rev = mig.reversionSyntheses(
                hcip_data / "audio",
                from_version=10,
                to_version=9,
                dry_run=False,
            )
            self.assertEqual(rev["renamed_count"], 7)
            self.assertTrue((new_m / "actions_v9.md").is_file())
            self.assertEqual(
                os.readlink(new_m / "conversation.md"), "conversation_v9.md"
            )
            self.assertTrue((yt_folder / "actions_v9.md").is_file())
            self.assertEqual(
                os.readlink(yt_folder / "conversation.md"), "conversation_v9.md"
            )

            cli_mod = _loadBundleMeetingMetasCli()
            inferred = cli_mod.infer_collection_from_paths(
                [str(hcip_data / "audio" / "moonshots")], paths, "hcip"
            )
            self.assertEqual(inferred, "moonshots")


if __name__ == "__main__":
    unittest.main()
