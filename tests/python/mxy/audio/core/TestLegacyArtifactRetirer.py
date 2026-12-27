"""Unit tests for mxy.audio.core.LegacyArtifactRetirer."""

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

from mxy.audio import core  # LegacyArtifactRetirer  # noqa: E402


class TestLegacyArtifactRetirer(unittest.TestCase):
    """Verify active-JS vendor guard, bottom-up removal, and shim cleanup."""

    def test_hasActiveJsModules_detect(self) -> None:
        """Detect active ES6 modules under lib/javascript/mxy/audiox."""
        retirer = core.LegacyArtifactRetirer
        with tempfile.TemporaryDirectory() as tmp:
            ax_proj = Path(tmp).resolve() / "audio"
            js_dir = ax_proj / "lib" / "javascript" / "mxy" / "audio"
            js_dir.mkdir(parents=True)
            self.assertFalse(retirer.hasActiveJsModules(ax_proj))
            (js_dir / "AudioxConfig.js").write_text("// js\n", encoding="utf-8")
            self.assertTrue(retirer.hasActiveJsModules(ax_proj))

    def test_removePathTree_bottomUp(self) -> None:
        """Remove nested directories and files bottom-up without rmtree."""
        retirer = core.LegacyArtifactRetirer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            nested = root / "tree" / "sub"
            nested.mkdir(parents=True)
            (nested / "leaf.txt").write_text("payload", encoding="utf-8")

            dry_f, dry_d, dry_b = retirer.removePathTree(
                root / "tree", dry_run=True
            )
            self.assertEqual((dry_f, dry_d, dry_b), (1, 2, 7))
            self.assertTrue((nested / "leaf.txt").is_file())

            live_f, live_d, live_b = retirer.removePathTree(
                root / "tree", dry_run=False
            )
            self.assertEqual((live_f, live_d, live_b), (1, 2, 7))
            self.assertFalse((root / "tree").exists())

    def test_retireLegacyExtension_guarded(self) -> None:
        """Protect synced common JS when active audiox JS exists unless forced."""
        retirer = core.LegacyArtifactRetirer
        with tempfile.TemporaryDirectory() as tmp:
            ax_proj = Path(tmp).resolve() / "audio"
            (ax_proj / "ext").mkdir(parents=True)
            (ax_proj / "ext" / "sidepanel.js").write_text(
                "// ext\n", encoding="utf-8"
            )
            active_js = ax_proj / "lib" / "javascript" / "mxy" / "audio"
            active_js.mkdir(parents=True)
            (active_js / "AudioxConfig.js").write_text(
                "// active\n", encoding="utf-8"
            )
            vend = ax_proj / "lib" / "javascript" / "mxy" / "core" / "chromex"
            vend.mkdir(parents=True)
            (vend / "WorkerTimer.js").write_text("// vend\n", encoding="utf-8")

            guarded = retirer.retireLegacyExtension(ax_proj, dry_run=False)
            self.assertTrue(guarded["skipped_active_js_vendor"])
            self.assertFalse((ax_proj / "ext").exists())
            self.assertTrue((vend / "WorkerTimer.js").is_file())

            forced = retirer.retireLegacyExtension(
                ax_proj, dry_run=False, force=True
            )
            self.assertFalse(forced["skipped_active_js_vendor"])
            self.assertFalse((vend / "WorkerTimer.js").exists())
            self.assertTrue((active_js / "AudioxConfig.js").is_file())

    def test_retireLegacyExtension_clean(self) -> None:
        """Remove ext, manifests, and common JS when no active JS remains."""
        retirer = core.LegacyArtifactRetirer
        with tempfile.TemporaryDirectory() as tmp:
            ax_proj = Path(tmp).resolve() / "audio"
            (ax_proj / "ext").mkdir(parents=True)
            (ax_proj / "ext" / "bg.js").write_text("// bg\n", encoding="utf-8")
            (ax_proj / "manifest.json").write_text("{}\n", encoding="utf-8")
            vend = ax_proj / "lib" / "javascript" / "mxy" / "core"
            vend.mkdir(parents=True)
            (vend / "Helper.js").write_text("// h\n", encoding="utf-8")

            res = retirer.retireLegacyExtension(ax_proj, dry_run=False)
            self.assertFalse(res["skipped_active_js_vendor"])
            self.assertEqual(res["removed_files_count"], 3)
            self.assertFalse((ax_proj / "lib" / "javascript").exists())

    def test_retireTopLevelShims_prune(self) -> None:
        """Remove top-level shims, shim tests, and .bak while keeping pkg."""
        retirer = core.LegacyArtifactRetirer
        with tempfile.TemporaryDirectory() as tmp:
            ax_proj = Path(tmp).resolve() / "audio"
            lib_top = ax_proj / "lib" / "python" / "mxy" / "audio"
            lib_sub = lib_top / "core"
            tst_top = ax_proj / "tests" / "python" / "mxy" / "audio"
            lib_sub.mkdir(parents=True)
            tst_top.mkdir(parents=True)
            (lib_top / "__init__.py").write_text("# pkg\n", encoding="utf-8")
            (lib_top / "OldShim.py").write_text("# shim\n", encoding="utf-8")
            (lib_sub / "Real.py").write_text("# real\n", encoding="utf-8")
            (tst_top / "TestOldShim.py").write_text("# tst\n", encoding="utf-8")
            (ax_proj / "notes.bak").write_text("bak\n", encoding="utf-8")

            res = retirer.retireTopLevelShims(ax_proj, dry_run=False)
            self.assertEqual(res["removed_files_count"], 3)
            self.assertTrue((lib_top / "__init__.py").is_file())
            self.assertTrue((lib_sub / "Real.py").is_file())
            self.assertFalse((lib_top / "OldShim.py").exists())
            self.assertFalse((tst_top / "TestOldShim.py").exists())
            self.assertFalse((ax_proj / "notes.bak").exists())


if __name__ == "__main__":
    unittest.main()
