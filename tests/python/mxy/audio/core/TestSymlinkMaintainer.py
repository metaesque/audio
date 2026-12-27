"""Unit tests for mxy.audio.core.SymlinkMaintainer."""

import os
from pathlib import Path
import sys
import tempfile
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    Path(__file__).resolve().parents[5] / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core  # SymlinkMaintainer  # noqa: E402


class TestSymlinkMaintainer(unittest.TestCase):
    """Verify Layer-B version parsing, active resolution, and symlink sync."""

    def test_parseLayerBVersion(self) -> None:
        """Parse project_version headers across bold, italic, and snake API."""
        sm = core.SymlinkMaintainer
        self.assertEqual(
            sm.parseLayerBVersion("# Title\n- **project_version:** 12\n"), 12
        )
        self.assertEqual(
            sm.parse_layer_b_version("# Title\n- _project_version_: 11\n"), 11
        )
        self.assertIsNone(sm.parseLayerBVersion("# Title without version\n"))

    def test_resolveLayerBPath_active(self) -> None:
        """Prefer unversioned details.md and fall back to details_vN/actions."""
        sm = core.SymlinkMaintainer
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp).resolve() / "item_a"
            item.mkdir()
            (item / "actions_v10.md").write_text("A10", encoding="utf-8")
            (item / "details_v11.md").write_text("D11", encoding="utf-8")
            self.assertEqual(
                sm.resolveLayerBPath(item, 11), item / "details_v11.md"
            )
            self.assertEqual(
                sm.resolveLayerBPath(item, 10), item / "actions_v10.md"
            )
            self.assertEqual(
                sm.resolveActiveLayerBPath(item), item / "details_v11.md"
            )

            (item / "details.md").write_text(
                "# Dossier\n- **project_version:** 12\n", encoding="utf-8"
            )
            self.assertEqual(
                sm.resolveActiveLayerBPath(item), item / "details.md"
            )
            self.assertEqual(
                sm.resolveActiveLayerBPath(item, max_version=11),
                item / "details_v11.md",
            )
            self.assertEqual(sm.resolveLayerBPath(item, 12), item / "details.md")

    def test_syncItemSymlink_regular(self) -> None:
        """Preserve regular conversation.md files when modern details exist."""
        sm = core.SymlinkMaintainer
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp).resolve() / "item_reg"
            item.mkdir()
            (item / "details.md").write_text("# Dossier", encoding="utf-8")
            (item / "conversation_v11.md").write_text("Old", encoding="utf-8")
            (item / "conversation.md").write_text("Modern", encoding="utf-8")

            res = sm.syncItemSymlink(item, dry_run=False)
            self.assertFalse(res["updated"])
            self.assertEqual(res["reason"], "regular_conversation_preserved")
            self.assertFalse((item / "conversation.md").is_symlink())

    def test_syncTree_rollups(self) -> None:
        """Sync item conversation symlinks and details/actions rollup links."""
        sm = core.SymlinkMaintainer
        with tempfile.TemporaryDirectory() as tmp:
            ax = Path(tmp).resolve()
            item = ax / "moonshots" / "20261102-uA5NMUadmgg-compute_capital"
            item.mkdir(parents=True)

            (item / "summary.md").write_text("Summary", encoding="utf-8")
            (item / "actions_v10.md").write_text("Legacy A10", encoding="utf-8")
            (item / "conversation_v10.md").write_text("C10", encoding="utf-8")
            (item / "details_v11.md").write_text("Modern D11", encoding="utf-8")
            (item / "conversation_v11.md").write_text("C11", encoding="utf-8")

            self.assertEqual(sm.listConversationVersions(item), [10, 11])
            self.assertEqual(sm.findHighestCompleteVersion(item), 11)

            (ax / "details-meetings-20261101-20261130_v11.md").write_text(
                "DR11", encoding="utf-8"
            )
            (ax / "actions-moonshots-20261001-20261115_v10.md").write_text(
                "R10", encoding="utf-8"
            )
            (ax / "actions-moonshots-20261001-20261115_v11.md").write_text(
                "R11", encoding="utf-8"
            )

            tree = sm.syncTree([ax], dry_run=False)
            self.assertEqual(tree["updated_count"], 1)
            self.assertEqual(tree["rollup_links_updated"], 2)
            self.assertEqual(
                os.readlink(item / "conversation.md"), "conversation_v11.md"
            )
            self.assertEqual(
                os.readlink(ax / "details-meetings-20261101-20261130.md"),
                "details-meetings-20261101-20261130_v11.md",
            )
            self.assertEqual(
                os.readlink(ax / "actions-moonshots-20261001-20261115.md"),
                "actions-moonshots-20261001-20261115_v11.md",
            )


if __name__ == "__main__":
    unittest.main()
