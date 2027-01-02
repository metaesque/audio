"""Unit tests for mxy.audio.corpus.YtDiarizePipeline."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any, Dict, List, Mapping, Optional, Tuple
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
AUDIOX_ROOT = Path(__file__).resolve().parents[5]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    AUDIOX_ROOT / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import chunk, core, corpus  # AudioxWorkspacePaths, ItemProvenanceStore, YtAudioChunkSlicer, YtDiarizePipeline  # noqa: E402


class TestYtDiarizePipeline(unittest.TestCase):
    """Offline Seatbelt tests for YouTube diarization pipeline waves."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format bounded assertion diagnostic string."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    @staticmethod
    def _seedWorkspace(root: Path) -> Tuple[Path, Path, Path]:
        """Scaffold synthetic hcip moonshots folders across caption states."""
        (root / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
        prof = root / "config" / "prompts" / "profiles"
        prof.mkdir(parents=True, exist_ok=True)
        (prof / "gemini_web.md").write_text("# Profile\n", encoding="utf-8")

        ms = root / "hcip" / "data" / "audio" / "moonshots"
        old_cap = ms / "20260919-LNBzLTLuLUo-robinhood_s_vlad_tenev"
        new_cap = ms / "20261005-FO8VXvS8aw4-astro_teller_inside_google_x"
        done_dia = ms / "20261023-LeSIe50WfLI-spacex_ai_business"
        for folder in (old_cap, new_cap, done_dia):
            folder.mkdir(parents=True, exist_ok=True)

        (old_cap / "transcript.md").write_text(
            '---\nvideo_id: "LNBzLTLuLUo"\n'
            'title: "Robinhood\'s Vlad Tenev on Tokenizing"\n'
            'publish_date: "2026-09-19"\n---\n\n'
            "## Verbatim Time-Coded Transcript\n\n"
            "[" + "00:00:04] >> Speaker-blind September auto caption.\n",
            encoding="utf-8",
        )
        (new_cap / "transcript.md").write_text(
            '---\nvideo_id: "FO8VXvS8aw4"\n'
            'title: "Astro Teller: Inside Google X"\n'
            'publish_date: "2026-10-05"\n---\n\n'
            "Guests: Astro Teller, Martine Rothblatt\n\n"
            "## Verbatim Time-Coded Transcript\n\n"
            "[" + "00:00:06] >> Speaker-blind October auto caption.\n",
            encoding="utf-8",
        )
        (new_cap / "summary.md").write_text(
            "# Preserve Existing Summary\n", encoding="utf-8"
        )
        (done_dia / "transcript.md").write_text(
            "# Verbatim Master Transcript\n\n"
            "[" + "00:04] Peter Diamandis: Welcome to Moonshots.\n"
            "[" + "00:19] Salim Ismail: Orbital compute update.\n",
            encoding="utf-8",
        )
        core.ItemProvenanceStore.promoteToAudioDiarized(
            done_dia, speaker_roster=["Peter Diamandis", "Salim Ismail"]
        )
        return old_cap, new_cap, done_dia

    @staticmethod
    def _buildOfflineSlicer(root: Path) -> chunk.YtAudioChunkSlicer:
        """Build an offline YtAudioChunkSlicer backed by synthetic fixtures."""
        fixture = root / "offline_fixture.m4a"
        fixture.write_bytes(b"synthetic-aac-stream")
        scratch_host = root / "scratch_root"

        def local_resolver(
            vid: str, _scratch: Path
        ) -> Optional[Tuple[Path, Dict[str, Any]]]:
            return (
                fixture,
                {
                    "id": vid,
                    "title": "Palmer Luckey: Autonomous Systems",
                    "description": "Featuring Palmer Luckey and Salim Ismail.",
                    "upload_date": "20261005",
                    "duration": 1500.0,
                    "chapters": [{"start_time": 0, "title": "Cold Open"}],
                },
            )

        def fake_run(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
            if Path(cmd[0]).name == "ffmpeg":
                Path(cmd[-1]).write_bytes(b"sliced-part-m4a")
                return subprocess.CompletedProcess(cmd, 0, "", "")
            payload = {
                "streams": [{"duration": "1500.0", "start_time": "0.015"}]
            }
            return subprocess.CompletedProcess(
                cmd, 0, stdout=json.dumps(payload), stderr=""
            )

        return chunk.YtAudioChunkSlicer(
            run_cmd=fake_run,
            local_source_resolver=local_resolver,
            scratch_parent=scratch_host,
        )

    def test_normalizeDateBound(self) -> None:
        """Accept ISO and compact dates while rejecting malformed bounds."""
        pipe = corpus.YtDiarizePipeline
        self.assertEqual(pipe.normalizeDateBound(None), "")
        self.assertEqual(pipe.normalizeDateBound("2026-10-05"), "20261005")
        self.assertEqual(pipe.normalizeDateBound("20261005"), "20261005")
        with self.assertRaises(ValueError):
            pipe.normalizeDateBound("2026/10/05")
        with self.assertRaises(ValueError):
            pipe.normalizeDateBound("2026-13-40")

    def test_resolveItemVideoId(self) -> None:
        """Resolve 11-char video ID from folder name, item_meta, or context.md."""
        pipe = corpus.YtDiarizePipeline
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            d_slug = root / "20261005-FO8VXvS8aw4-astro"
            d_slug.mkdir()
            self.assertEqual(pipe.resolveItemVideoId(d_slug), "FO8VXvS8aw4")

            d_ctx = root / "20261006-custom_episode_folder"
            d_ctx.mkdir()
            (d_ctx / "context.md").write_text(
                "- **Video ID:** LNBzLTLuLUo\n", encoding="utf-8"
            )
            self.assertEqual(pipe.resolveItemVideoId(d_ctx), "LNBzLTLuLUo")

    def test_matchesItemQuery(self) -> None:
        """Match items by video ID, watch URL, exact folder, or slug token."""
        pipe = corpus.YtDiarizePipeline
        with tempfile.TemporaryDirectory() as tmp:
            item = (
                Path(tmp).resolve()
                / "20261005-FO8VXvS8aw4-astro_teller_google_x"
            )
            item.mkdir()
            self.assertTrue(pipe.matchesItemQuery(item, None))
            self.assertTrue(pipe.matchesItemQuery(item, "FO8VXvS8aw4"))
            self.assertTrue(
                pipe.matchesItemQuery(
                    item, "https://www.youtube.com/watch?v=FO8VXvS8aw4"
                )
            )
            self.assertTrue(pipe.matchesItemQuery(item, "astro_teller"))
            self.assertFalse(pipe.matchesItemQuery(item, "vlad_tenev"))

    def test_discoverItems_filters(self) -> None:
        """Filter moonshots items by --since, --until, and --item cleanly."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self._seedWorkspace(root)
            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            pipe = corpus.YtDiarizePipeline(paths=paths)

            all_ms = pipe.discoverItems("hcip")
            self.assertEqual(len(all_ms), 3)

            oct_only = pipe.discoverItems("hcip", since="2026-10-01")
            self.assertEqual(len(oct_only), 2)

            bounded = pipe.discoverItems(
                "hcip", since="2026-10-01", until="2026-10-15"
            )
            self.assertEqual(len(bounded), 1)
            self.assertEqual(bounded[0]["video_id"], "FO8VXvS8aw4")

            by_slug = pipe.discoverItems("hcip", item_query="vlad_tenev")
            self.assertEqual(len(by_slug), 1)
            self.assertEqual(by_slug[0]["video_id"], "LNBzLTLuLUo")

    def test_stampCollectionProvenance(self) -> None:
        """Stamp item_meta.json provenance across caption and diarized folders."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            old_cap, new_cap, _ = self._seedWorkspace(root)
            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            pipe = corpus.YtDiarizePipeline(paths=paths)

            dry = pipe.stampCollectionProvenance("hcip", dry_run=True)
            self.assertEqual(dry["caption_auto_count"], 2)
            self.assertEqual(dry["audio_diarized_count"], 1)
            self.assertFalse((old_cap / "item_meta.json").exists())

            live = pipe.stampCollectionProvenance("hcip", dry_run=False)
            self.assertEqual(live["total_items"], 3)
            self.assertTrue((old_cap / "item_meta.json").is_file())
            self.assertTrue((new_cap / "item_meta.json").is_file())

    def test_prepareItemWaves_upgrade(self) -> None:
        """Back up caption_auto transcript, enrich context.md, and emit wave."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            _, new_cap, _ = self._seedWorkspace(root)
            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            pipe = corpus.YtDiarizePipeline(
                paths=paths, slicer=self._buildOfflineSlicer(root)
            )
            recs = pipe.discoverItems("hcip", item_query="FO8VXvS8aw4")
            prep = pipe.prepareItemWaves("hcip", "moonshots", recs[0])

            self.assertTrue(prep["caption_backed_up"])
            self.assertTrue(prep["downloaded_now"])
            self.assertEqual(prep["wave_count"], 1)
            self.assertTrue("Palmer Luckey" in prep["episode_guests"])
            self.assertFalse((new_cap / "transcript.md").exists())
            self.assertTrue((new_cap / "transcript.caption_auto.md").is_file())
            self.assertTrue((new_cap / "summary.md").is_file())
            ctx_md = (new_cap / "context.md").read_text(encoding="utf-8")
            self.assertTrue(
                "Palmer Luckey" in ctx_md, self._diag(ctx_md, "Palmer Luckey")
            )

    def test_prepareItemWaves_reuse(self) -> None:
        """Reuse valid on-disk PTS chunks without re-invoking yt_dlp slicer."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            _, new_cap, _ = self._seedWorkspace(root)
            part_name = "part01_of_01_00h00m00s_to_00h25m00s.m4a"
            (new_cap / part_name).write_bytes(b"cached-part")
            (new_cap / "progress.json").write_text(
                json.dumps(
                    {
                        "phase": "completed",
                        "chunks": [
                            {
                                "part_index": 1,
                                "total_parts": 1,
                                "filename": part_name,
                                "md_filename": part_name.replace(".m4a", ".md"),
                                "start_sec": 0.0,
                                "end_sec": 1500.0,
                                "pts_start_sec": 0.012,
                                "duration_sec": 1500.0,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            bad_slicer = chunk.YtAudioChunkSlicer(
                run_cmd=lambda *a, **k: (_ for _ in ()).throw(
                    AssertionError("slicer should not run when chunks exist")
                )
            )
            pipe = corpus.YtDiarizePipeline(paths=paths, slicer=bad_slicer)
            recs = pipe.discoverItems("hcip", item_query="FO8VXvS8aw4")
            prep = pipe.prepareItemWaves("hcip", "moonshots", recs[0])
            self.assertFalse(prep["downloaded_now"])
            self.assertEqual(prep["wave_count"], 1)

    def test_runPipeline_dryrun(self) -> None:
        """Plan upgrades since cutoff in dry_run without mutating disk."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            _, new_cap, _ = self._seedWorkspace(root)
            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            pipe = corpus.YtDiarizePipeline(
                paths=paths, slicer=self._buildOfflineSlicer(root)
            )
            res = pipe.runPipeline(
                project_name="hcip",
                collections=["moonshots"],
                since="2026-10-01",
                dry_run=True,
            )
            self.assertEqual(res["discovered_count"], 2)
            self.assertEqual(res["upgraded_item_count"], 1)
            self.assertEqual(len(res["skipped_already_diarized"]), 1)
            self.assertEqual(res["wave_count"], 1)
            self.assertTrue((new_cap / "transcript.md").is_file())
            self.assertFalse((root / res["queue_rel"]).exists())

    def test_runPipeline_stage(self) -> None:
        """Export queue JSON and stage wave 1 onto Hodo /composer-queue."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self._seedWorkspace(root)
            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            posted: List[Dict[str, Any]] = []

            def capture_post(
                url: str, body: Mapping[str, Any], hdrs: Mapping[str, str]
            ) -> Dict[str, Any]:
                posted.append(
                    {"url": url, "body": dict(body), "hdrs": dict(hdrs)}
                )
                return {"ok": True, "item": {"seq": 1}}

            pipe = corpus.YtDiarizePipeline(
                paths=paths,
                slicer=self._buildOfflineSlicer(root),
                http_post_fn=capture_post,
            )
            res = pipe.runPipeline(
                project_name="hcip",
                collections=["moonshots"],
                since="2026-10-01",
                stage_next=True,
                gear="HIGH",
            )
            self.assertEqual(res["upgraded_item_count"], 1)
            self.assertTrue((root / res["queue_rel"]).is_file())
            self.assertEqual(len(posted), 1)
            self.assertEqual(posted[0]["body"]["gear"], "HIGH")
            self.assertTrue(res["staged"]["ok"])

    def test_renderSummaryReport(self) -> None:
        """Render <=80-col zero-backtick reports for stamp and diarize runs."""
        rep = corpus.YtDiarizePipeline.renderSummaryReport(
            {
                "project": "hcip",
                "collections": ["moonshots"],
                "dry_run": False,
                "wave_count": 1,
                "discovered_count": 2,
                "upgraded_item_count": 1,
                "skipped_already_diarized": ["20261023-LeSIe50WfLI-spacex"],
                "items": [
                    {
                        "item_name": "20261005-FO8VXvS8aw4-astro_teller",
                        "pending_chunks": 1,
                        "total_chunks": 1,
                        "episode_guests": ["Palmer Luckey"],
                    }
                ],
                "staged": {
                    "ok": True,
                    "sprint_id": "ax-ms-yd-w01",
                    "pack_name": "ax_ctx_astrot01.txt",
                },
            }
        )
        self.assertTrue("\x60" not in rep, self._diag(rep, "\x60", False))
        for line in rep.splitlines():
            self.assertLessEqual(len(line), 80, line)
        self.assertTrue(
            "[AUDIOX-STAGE-NEXT] Staged ax-ms-yd-w01" in rep,
            self._diag(rep, "ax-ms-yd-w01"),
        )


if __name__ == "__main__":
    unittest.main()
