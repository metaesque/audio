"""Unit tests for mxy.audio.core.AudioxWorkspacePaths."""

import json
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

from mxy.audio import core  # AudioxWorkspacePaths  # noqa: E402
from mxy.core import workspace  # BaseWorkspacePaths  # noqa: E402


class TestAudioxWorkspacePaths(unittest.TestCase):
    """Verify Option 1B path resolution, fallbacks, and lexical symlinks."""

    def test_defaultAudioRoot_fallback(self) -> None:
        """Resolve modern data/audiox and pre-v2.0 data/audio fallbacks."""
        self.assertTrue(
            issubclass(core.AudioxWorkspacePaths, workspace.BaseWorkspacePaths)
        )
        default_paths = core.AudioxWorkspacePaths(domain_project="hcip")
        self.assertEqual(default_paths.projects_root, PROJECTS_ROOT)
        self.assertEqual(default_paths.project_root, PROJECTS_ROOT / "audio")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            self.assertEqual(paths.project_root, root / "audio")
            self.assertEqual(paths.engine_data_dir(), root / "audio" / "data")
            self.assertEqual(
                paths.defaultAudioRoot(), root / "hcip" / "data" / "audio"
            )
            self.assertEqual(
                paths.meetingsCollectionDir(),
                root / "hcip" / "data" / "audio" / "meetings",
            )
            self.assertEqual(
                paths.projectConfigPath(),
                root / "hcip" / "data" / "audio" / "audiox_project.json",
            )
            self.assertEqual(paths.detectProjectVersion("hcip"), 11)

            (root / "hcip" / "data" / "audio_legacy").mkdir(parents=True)
            self.assertEqual(
                paths.defaultAudioRoot(), root / "hcip" / "data" / "audio_legacy"
            )
            self.assertEqual(
                paths.meetingsCollectionDir(), root / "hcip" / "data" / "audio_legacy"
            )

            (root / "hcip" / "data" / "audio").mkdir(parents=True)
            self.assertEqual(
                paths.default_audio_root(), root / "hcip" / "data" / "audio"
            )
            (root / "hcip" / "data" / "project.json").write_text(
                json.dumps({"schema_version": "1.0", "major_version": 12}),
                encoding="utf-8",
            )
            self.assertEqual(paths.detectProjectVersion("hcip"), 12)

    def test_resolveLexicalContainedPath_symlinks(self) -> None:
        """Keep external leaf file symlinks lexical while blocking dir escapes."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            ext_memos = root / "external_voice_memos"
            ext_memos.mkdir(parents=True)
            ext_audio = ext_memos / "memo.m4a"
            ext_audio.write_bytes(b"audio-data")

            data_dir = root / "hcip" / "data"
            data_dir.mkdir(parents=True)
            (data_dir / "hcip_llm_v10.md").write_text("# v10", encoding="utf-8")
            (data_dir / "hcip_llm_v11.md").write_text("# v11", encoding="utf-8")

            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            self.assertEqual(paths.detectProjectVersion("hcip"), 11)

            base = data_dir / "audio"
            rec = base / "meetings" / "20261113-1330-Test"
            rec.mkdir(parents=True)
            os.symlink(ext_audio, rec / "original.m4a")

            cls_p = core.AudioxWorkspacePaths
            self.assertIsNone(
                cls_p.resolve_contained_path(
                    base, "meetings/20261113-1330-Test/original.m4a"
                )
            )
            lex_resolved = cls_p.resolveLexicalContainedPath(
                base, "meetings/20261113-1330-Test/original.m4a"
            )
            self.assertEqual(lex_resolved, rec / "original.m4a")
            assert lex_resolved is not None
            self.assertTrue(lex_resolved.is_symlink())
            self.assertEqual(lex_resolved.resolve(), ext_audio)

            self.assertIsNone(
                cls_p.resolveLexicalContainedPath(base, "../secret.txt")
            )
            os.symlink(ext_memos, base / "meetings" / "escaped_dir")
            self.assertIsNone(
                cls_p.resolveLexicalContainedPath(
                    base, "meetings/escaped_dir/memo.m4a"
                )
            )
            self.assertIsNone(
                cls_p.resolve_lexical_contained_path(
                    base, "meetings/escaped_dir"
                )
            )

    def test_collectionDir_channels(self) -> None:
        """Verify collectionDir, bundle path, contextJsonPath, and channels."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            self.assertEqual(
                paths.collectionDir("moonshots"),
                root / "hcip" / "data" / "audio" / "moonshots",
            )
            self.assertEqual(
                paths.defaultMeetingsBundlePath(),
                root / "hcip" / "data" / "audio" / "hcip_meetings_bundle.md",
            )
            self.assertEqual(
                paths.contextJsonPath(),
                root / "hcip" / "data" / "audio" / "audiox_context.json",
            )

            yt_dir = paths.legacyYoutubeRoot()
            yt_dir.mkdir(parents=True)
            (yt_dir / "channels.json").write_text("{}", encoding="utf-8")
            self.assertEqual(paths.channelsJsonPath(), yt_dir / "channels.json")

            ax_dir = paths.defaultAudioxRoot()
            ax_dir.mkdir(parents=True)
            (ax_dir / "channels.json").write_text("{}", encoding="utf-8")
            self.assertEqual(paths.channelsJsonPath(), ax_dir / "channels.json")

    def test_discoverAudioxProjects_live(self) -> None:
        """Discover formal projects and resolve liveSessionsDir and webDir."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for proj in ("hcip", "qs", "plain"):
                for sub in ("bin", "data", "docs", "lib", "tests"):
                    (root / proj / sub).mkdir(parents=True)
            (root / "hcip" / "data" / "audio").mkdir(parents=True)
            (root / "qs" / "data" / "audio_legacy").mkdir(parents=True)

            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            self.assertEqual(paths.discoverAudioxProjects(), ["hcip", "qs"])
            self.assertEqual(
                paths.liveSessionsDir(),
                root / "hcip" / "data" / "audio" / "live",
            )
            self.assertEqual(
                paths.liveSessionsDir("qs"),
                root / "qs" / "data" / "audio" / "live",
            )
            self.assertEqual(paths.webDir(), root / "audio" / "web")

            override_root = root / "custom_audiox"
            override_paths = core.AudioxWorkspacePaths(
                projects_root=root,
                domain_project="hcip",
                explicit_audio_root=override_root,
            )
            self.assertEqual(
                override_paths.live_sessions_dir(), override_root / "live"
            )


if __name__ == "__main__":
    unittest.main()
