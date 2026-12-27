"""Unit tests for mxy.audio.core.AudioxProjectConfig."""

import json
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

from mxy.audio import core  # AudioxProjectConfig, AudioxWorkspacePaths  # noqa: E402
from mxy.core import workspace  # BaseWorkspacePaths  # noqa: E402


class TestAudioxProjectConfig(unittest.TestCase):
    """Verify engine defaults, version detection, and context attachments."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_loadEngineDefaults(self) -> None:
        """Load engine defaults with in-place mtime cache and snake alias."""
        cfg_cls = core.AudioxProjectConfig
        defaults = cfg_cls.loadEngineDefaults()
        self.assertEqual(defaults["defaultProject"], "hcip")
        self.assertEqual(defaults["defaultCollection"], "meetings")
        self.assertTrue("project.json" in defaults["projectMetadataFiles"])
        self.assertEqual(
            cfg_cls.load_engine_defaults()["defaultProject"], "hcip"
        )
        self.assertTrue(
            issubclass(core.AudioxWorkspacePaths, workspace.BaseWorkspacePaths)
        )

    def test_normalizeAttachmentSpec(self) -> None:
        """Normalize string and object attachment specs and reject blanks."""
        cfg_cls = core.AudioxProjectConfig
        self.assertIsNone(cfg_cls.normalizeAttachmentSpec("   "))
        from_str = cfg_cls.normalizeAttachmentSpec("spec/llm.md")
        self.assertIsNotNone(from_str)
        assert from_str is not None
        self.assertEqual(from_str["candidates"], ["spec/llm.md"])
        from_obj = cfg_cls.normalize_attachment_spec(
            {
                "id": "spec",
                "pattern": "a.md",
                "candidates": ["b.md", "a.md"],
                "required": True,
                "sameVersionOnly": True,
            }
        )
        assert from_obj is not None
        self.assertEqual(from_obj["candidates"], ["b.md", "a.md"])
        self.assertTrue(from_obj["required"])
        self.assertTrue(from_obj["sameVersionOnly"])

    def test_hydratePattern_upload(self) -> None:
        """Substitute version/project tokens and append .txt to json/dot."""
        cfg_cls = core.AudioxProjectConfig
        self.assertEqual(
            cfg_cls.hydratePattern("{PROJECT}_v{VER}.md", 12, "hcip"),
            "hcip_v12.md",
        )
        self.assertEqual(
            cfg_cls.toSafeUploadName("finance/bom.json"), "bom.json.txt"
        )
        self.assertEqual(cfg_cls.to_safe_upload_name("dag.dot"), "dag.dot.txt")
        self.assertEqual(cfg_cls.toSafeUploadName("spec/llm.md"), "llm.md")

    def test_detectProjectVersion_manifests(self) -> None:
        """Detect active integer version from project.json and version strings."""
        cfg_cls = core.AudioxProjectConfig
        self.assertEqual(cfg_cls.extractVersionInt({"version": "v14.2"}), 14)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            data_dir = root / "hcip" / "data"
            data_dir.mkdir(parents=True)
            (data_dir / "project.json").write_text(
                json.dumps(
                    {
                        "schema_version": "1.0",
                        "version": "12.0",
                        "major_version": 12,
                    }
                ),
                encoding="utf-8",
            )
            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            self.assertEqual(cfg_cls.detectProjectVersion(paths, "hcip"), 12)
            self.assertEqual(cfg_cls.detect_project_version(paths, "hcip"), 12)

    def test_resolveContextAttachments_living(self) -> None:
        """Resolve living candidates and splice primerAttachment into slot 1."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            data_dir = root / "hcip" / "data"
            (data_dir / "spec" / "deliverables").mkdir(parents=True)
            (data_dir / "finance").mkdir(parents=True)
            (data_dir / "audio").mkdir(parents=True)
            (data_dir / "project.json").write_text(
                json.dumps({"schema_version": "1.0", "major_version": 12}),
                encoding="utf-8",
            )
            (data_dir / "spec" / "deliverables" / "litepaper.md").write_text(
                "# HCIP v12 Litepaper\n", encoding="utf-8"
            )
            (data_dir / "finance" / "bom.json").write_text(
                '{"ver":12}\n', encoding="utf-8"
            )
            (data_dir / "audio" / "hcip_primer.md").write_text(
                "# Primer\n", encoding="utf-8"
            )
            (data_dir / "audio" / "audiox_project.json").write_text(
                json.dumps(
                    {
                        "projectId": "hcip",
                        "defaultTargetVersion": 12,
                        "primerAttachment": "audio/hcip_primer.md",
                        "contextAttachments": [
                            {
                                "id": "project_spec",
                                "candidates": [
                                    "spec/compiled/llm.md",
                                    "spec/deliverables/litepaper.md",
                                    "hcip_llm_v{VER}.md",
                                ],
                                "required": True,
                            },
                            {
                                "id": "master_bom",
                                "candidates": [
                                    "finance/bom.json",
                                    "hcip_bom_v{VER}.json",
                                ],
                                "required": False,
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )

            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            res = core.AudioxProjectConfig.resolveContextAttachments(
                paths, "hcip"
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["version"], 12)
            self.assertEqual(res["missingRequired"], [])
            self.assertEqual(
                res["resolvedPaths"],
                [
                    "spec/deliverables/litepaper.md",
                    "audio/hcip_primer.md",
                    "finance/bom.json",
                ],
            )
            self.assertEqual(res["files"][2]["name"], "bom.json.txt")

    def test_resolveContextAttachments_primer(self) -> None:
        """Handle missing project roots and primer_only resolution cleanly."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="missing_proj"
            )
            missing = core.AudioxProjectConfig.resolveContextAttachments(
                paths, "missing_proj"
            )
            self.assertFalse(missing["ok"])
            self.assertEqual(missing["files"], [])

            ax_dir = root / "hcip" / "data" / "audio"
            ax_dir.mkdir(parents=True)
            (ax_dir / "hcip_primer.md").write_text(
                "# Primer Only\n", encoding="utf-8"
            )
            (ax_dir / "audiox_project.json").write_text(
                json.dumps(
                    {
                        "projectId": "hcip",
                        "primerAttachment": "audio/hcip_primer.md",
                        "contextAttachments": [],
                    }
                ),
                encoding="utf-8",
            )
            primer_res = core.AudioxProjectConfig.resolveContextAttachments(
                paths, "hcip", primer_only=True
            )
            self.assertTrue(primer_res["ok"])
            self.assertEqual(
                primer_res["resolvedPaths"], ["audio/hcip_primer.md"]
            )
            self.assertEqual(len(primer_res["files"]), 1)

    def test_resolveContextAttachments_historical(self) -> None:
        """Prefer historical _legacy archive specs when target_version < active."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            data_dir = root / "hcip" / "data"
            (data_dir / "spec" / "deliverables").mkdir(parents=True)
            (data_dir / "releases" / "_legacy" / "v11").mkdir(parents=True)
            (data_dir / "audio").mkdir(parents=True)
            (data_dir / "project.json").write_text(
                json.dumps({"major_version": 12}), encoding="utf-8"
            )
            (data_dir / "spec" / "deliverables" / "litepaper.md").write_text(
                "# Living v12\n", encoding="utf-8"
            )
            (
                data_dir / "releases" / "_legacy" / "v11" / "hcip_llm_v11.md"
            ).write_text("# Historical v11\n", encoding="utf-8")
            (data_dir / "audio" / "audiox_project.json").write_text(
                json.dumps(
                    {
                        "projectId": "hcip",
                        "contextAttachments": [
                            {
                                "candidates": [
                                    "spec/deliverables/litepaper.md",
                                    "hcip_llm_v{VER}.md",
                                ],
                                "required": True,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            res = core.AudioxProjectConfig.resolveContextAttachments(
                paths, "hcip", target_version=11
            )
            self.assertEqual(
                res["resolvedPaths"], ["releases/_legacy/v11/hcip_llm_v11.md"]
            )

    def test_flow_projectManifest(self) -> None:
        """Verify audio/project.json style opt-in and .gitignore hygiene."""
        ax_proj = PROJECTS_ROOT / "audio"
        manifest_path = ax_proj / "project.json"
        self.assertTrue(manifest_path.is_file())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["name"], "audio")
        self.assertEqual(manifest["port"], 7706)
        style = manifest["style"]
        self.assertTrue(style["module_imports"])
        self.assertTrue(style["option_1b"])
        self.assertEqual(style["allowed_cross_imports"], ["qs"])

        gi_text = (ax_proj / ".gitignore").read_text(encoding="utf-8")
        for needle in (
            ".env",
            ".DS_Store",
            "audio_bundle.txt",
            "*.bak",
            "*.tmp",
            "*.done",
            "*.quarantined",
            "*.partial",
            "**/progress.json",
            "**/sprint_waves/",
            "**/live/**/chunks/",
        ):
            self.assertTrue(needle in gi_text, self._diag(gi_text, needle))

        for tracked_rel in (
            "bin",
            "lib",
            "tests",
            "docs",
            "web",
            "project.json",
            "data/audiox_defaults.json",
        ):
            self.assertTrue((ax_proj / tracked_rel).exists(), tracked_rel)

    def test_loadExcludedItems_filter(self) -> None:
        """Normalize exclude_items and match bare or collection-scoped slugs."""
        cfg_cls = core.AudioxProjectConfig
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            ax_dir = root / "hcip" / "data" / "audio"
            ax_dir.mkdir(parents=True)
            (ax_dir / "audiox_project.json").write_text(
                json.dumps(
                    {
                        "projectId": "hcip",
                        "exclude_items": [
                            " 20261205-1440-Baby-Shower ",
                            "meetings/20261206-0900-Personal",
                        ],
                        "excludeItems": [
                            "20261205-1440-Baby-Shower",
                            "misc/20261207-Clip",
                        ],
                    }
                ),
                encoding="utf-8",
            )
            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            loaded = cfg_cls.loadProjectConfig(paths, "hcip")
            expected = [
                "20261205-1440-Baby-Shower",
                "meetings/20261206-0900-Personal",
                "misc/20261207-Clip",
            ]
            self.assertEqual(loaded["exclude_items"], expected)
            self.assertEqual(loaded["excludeItems"], expected)
            excl = cfg_cls.loadExcludedItems(paths, "hcip")
            self.assertEqual(excl, tuple(expected))
            self.assertEqual(
                cfg_cls.load_excluded_items(paths, "hcip"), tuple(expected)
            )
            self.assertTrue(
                cfg_cls.isItemExcluded(
                    "20261205-1440-Baby-Shower", excl, collection="meetings"
                )
            )
            self.assertTrue(
                cfg_cls.is_item_excluded(
                    "20261206-0900-Personal", excl, collection="meetings"
                )
            )
            self.assertFalse(
                cfg_cls.isItemExcluded(
                    "20261206-0900-Personal", excl, collection="moonshots"
                )
            )
            self.assertFalse(
                cfg_cls.isItemExcluded(
                    "20261210-1259-Mark-Speaker", excl, collection="meetings"
                )
            )

        live_paths = core.AudioxWorkspacePaths(
            projects_root=PROJECTS_ROOT, domain_project="hcip"
        )
        live_excl = cfg_cls.loadExcludedItems(live_paths, "hcip")
        self.assertTrue(
            "20261205-1440-Baby-Shower" in live_excl,
            self._diag(str(live_excl), "20261205-1440-Baby-Shower"),
        )


if __name__ == "__main__":
    unittest.main()
