"""Unit tests for mxy.audio.core.ContextAttachmentResolver."""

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

from mxy.audio import core  # ContextAttachmentResolver  # noqa: E402


class TestContextAttachmentResolver(unittest.TestCase):
    """Verify attachment normalization, hydration, safe naming, and probing."""

    def test_normalizeAttachmentSpec_formats(self) -> None:
        """Normalize string, mapping, and invalid attachment entries cleanly."""
        res = core.ContextAttachmentResolver
        self.assertIsNone(res.normalizeAttachmentSpec("   "))
        self.assertIsNone(res.normalizeAttachmentSpec(123))
        str_spec = res.normalizeAttachmentSpec("spec/llm.md")
        assert str_spec is not None
        self.assertEqual(str_spec["pattern"], "spec/llm.md")
        self.assertEqual(str_spec["candidates"], ["spec/llm.md"])
        self.assertFalse(str_spec["required"])

        map_spec = res.normalizeAttachmentSpec(
            {
                "id": "primary",
                "pattern": "spec/llm.md",
                "candidates": ["spec/llm.md", "{PROJECT}_v{VER}.md"],
                "required": True,
                "sameVersionOnly": True,
            }
        )
        assert map_spec is not None
        self.assertEqual(map_spec["id"], "primary")
        self.assertEqual(
            map_spec["candidates"], ["spec/llm.md", "{PROJECT}_v{VER}.md"]
        )
        self.assertTrue(map_spec["required"])
        self.assertTrue(map_spec["sameVersionOnly"])

    def test_hydratePattern_tokens(self) -> None:
        """Substitute {VER} and {PROJECT} tokens with floor clamping."""
        res = core.ContextAttachmentResolver
        self.assertEqual(
            res.hydratePattern("releases/v{VER}/{PROJECT}_v{VER}.md", 12, "hcip"),
            "releases/v12/hcip_v12.md",
        )
        self.assertEqual(res.hydratePattern("spec_v{VER}.md", 0), "spec_v1.md")

    def test_toSafeUploadName_wrapping(self) -> None:
        """Wrap .json and .dot filenames with .txt while leaving .md intact."""
        res = core.ContextAttachmentResolver
        self.assertEqual(res.toSafeUploadName("a/b/graph.dot"), "graph.dot.txt")
        self.assertEqual(res.toSafeUploadName("data/cfg.json"), "cfg.json.txt")
        self.assertEqual(res.toSafeUploadName("spec/llm.md"), "llm.md")
        self.assertEqual(res.toSafeUploadName(""), "context.txt")

    def test_resolveContextAttachments_primer(self) -> None:
        """Resolve primer-only attachment from audiox dir without full specs."""
        res = core.ContextAttachmentResolver
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            data_dir = root / "hcip" / "data"
            ax_dir = data_dir / "audio"
            ax_dir.mkdir(parents=True)
            (ax_dir / "hcip_primer.md").write_text(
                "# Primer\nKey entities.\n", encoding="utf-8"
            )
            cfg = {
                "primerAttachment": "audio/hcip_primer.md",
                "contextAttachments": [],
                "legacyArchiveDirs": ["releases/_legacy/v{VER}"],
            }
            out = res.resolveContextAttachments(
                cfg=cfg,
                data_dir=data_dir,
                ax_dir=ax_dir,
                proj="hcip",
                ver_int=12,
                active_ver=12,
                primer_only=True,
            )
            self.assertTrue(out["ok"])
            self.assertEqual(len(out["files"]), 1)
            self.assertEqual(out["files"][0]["name"], "hcip_primer.md")
            self.assertEqual(out["resolvedPaths"], ["audio/hcip_primer.md"])

    def test_resolveContextAttachments_living(self) -> None:
        """Prefer living files at active version, splice primer, flag missing."""
        res = core.ContextAttachmentResolver
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            data_dir = root / "hcip" / "data"
            ax_dir = data_dir / "audio"
            (data_dir / "spec").mkdir(parents=True)
            ax_dir.mkdir(parents=True)
            (data_dir / "spec" / "llm.md").write_text(
                "# Living Spec\n", encoding="utf-8"
            )
            (data_dir / "hcip_v12.md").write_text(
                "# Versioned Spec\n", encoding="utf-8"
            )
            (data_dir / "finance.json").write_text('{"ok": true}\n', encoding="utf-8")
            (ax_dir / "hcip_primer.md").write_text("# Primer\n", encoding="utf-8")
            cfg = {
                "primerAttachment": "audio/hcip_primer.md",
                "contextAttachments": [
                    res.normalizeAttachmentSpec(
                        {
                            "pattern": "spec/llm.md",
                            "candidates": ["spec/llm.md", "{PROJECT}_v{VER}.md"],
                            "required": True,
                        }
                    ),
                    res.normalizeAttachmentSpec(
                        {"pattern": "finance.json", "required": False}
                    ),
                    res.normalizeAttachmentSpec(
                        {"pattern": "missing_v{VER}.md", "required": True}
                    ),
                ],
                "legacyArchiveDirs": ["releases/_legacy/v{VER}"],
            }
            out = res.resolveContextAttachments(
                cfg=cfg,
                data_dir=data_dir,
                ax_dir=ax_dir,
                proj="hcip",
                ver_int=12,
                active_ver=12,
            )
            self.assertTrue(out["ok"])
            names = [f["name"] for f in out["files"]]
            self.assertEqual(
                names, ["llm.md", "hcip_primer.md", "finance.json.txt"]
            )
            self.assertEqual(out["missingRequired"], ["missing_v12.md"])

    def test_resolveContextAttachments_historical(self) -> None:
        """Probe archive dirs for historical versions and enforce sameVersionOnly."""
        res = core.ContextAttachmentResolver
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            data_dir = root / "hcip" / "data"
            ax_dir = data_dir / "audio"
            arch_v10 = data_dir / "releases" / "_legacy" / "v10"
            arch_v10.mkdir(parents=True)
            ax_dir.mkdir(parents=True)
            (data_dir / "spec").mkdir(parents=True)
            (data_dir / "spec" / "llm.md").write_text("# Living\n", encoding="utf-8")
            (arch_v10 / "hcip_v10.md").write_text("# V10 Spec\n", encoding="utf-8")
            (data_dir / "hcip_addendum_v9.md").write_text(
                "# V9 Addendum\n", encoding="utf-8"
            )
            cfg = {
                "primerAttachment": "",
                "contextAttachments": [
                    res.normalizeAttachmentSpec(
                        {
                            "pattern": "{PROJECT}_v{VER}.md",
                            "candidates": ["spec/llm.md", "{PROJECT}_v{VER}.md"],
                            "required": True,
                        }
                    ),
                    res.normalizeAttachmentSpec(
                        {
                            "pattern": "{PROJECT}_addendum_v{VER}.md",
                            "required": False,
                            "sameVersionOnly": True,
                        }
                    ),
                ],
                "legacyArchiveDirs": ["releases/_legacy/v{VER}"],
            }
            out = res.resolveContextAttachments(
                cfg=cfg,
                data_dir=data_dir,
                ax_dir=ax_dir,
                proj="hcip",
                ver_int=10,
                active_ver=12,
            )
            self.assertTrue(out["ok"])
            self.assertEqual(
                out["resolvedPaths"], ["releases/_legacy/v10/hcip_v10.md"]
            )

            missing_out = res.resolveContextAttachments(
                cfg=cfg,
                data_dir=root / "missing" / "data",
                ax_dir=root / "missing" / "audio",
                proj="missing",
                ver_int=1,
                active_ver=1,
            )
            self.assertFalse(missing_out["ok"])


if __name__ == "__main__":
    unittest.main()
