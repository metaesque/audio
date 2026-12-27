#!/usr/bin/env python3
"""Unit tests for mxy.audio.live.WarmKvVoiceCopilot."""

import base64
import json
from pathlib import Path
import sys
import tempfile
from typing import Dict, List, Mapping, Tuple
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    Path(__file__).resolve().parents[5] / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import core, live  # AudioxWorkspacePaths, LiveTranscriptAppender, WarmKvVoiceCopilot  # noqa: E402


class _StepClock:
    """Deterministic step clock for offline WarmKvVoiceCopilot unit tests."""

    def __init__(self, start: float = 1765040000.0, step: float = 0.25) -> None:
        self.now = start
        self.step = step

    def __call__(self) -> float:
        val = self.now
        self.now += self.step
        return val


class TestWarmKvVoiceCopilot(unittest.TestCase):
    """Verify Option 1B Warm-KV prefix pinning, live tails, chat, and TTS."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_computePrefixHash_scrub(self) -> None:
        """Compute stable 16-hex SHA-256 digests and scrub spoken Markdown."""
        cop = live.WarmKvVoiceCopilot
        h1 = cop.computePrefixHash("Pinned primer v12")
        h2 = cop.compute_prefix_hash("Pinned primer v12")
        self.assertEqual(h1, h2)
        self.assertEqual(len(h1), 16)

        dirty = (
            f"# Heading\n**Bold** {chr(96)}inline{chr(96)}\u2014check"
            " [spec](https://example.org)"
        )
        cleaned = cop.scrubSpokenText(dirty)
        self.assertTrue(
            chr(96) not in cleaned, self._diag(cleaned, chr(96), False)
        )
        self.assertTrue(
            "\u2014" not in cleaned, self._diag(cleaned, "\u2014", False)
        )
        self.assertTrue("#" not in cleaned, self._diag(cleaned, "#", False))
        needle = "Bold inline, check spec"
        self.assertTrue(needle in cleaned, self._diag(cleaned, needle))

    def test_mockTtsWav_riff(self) -> None:
        """Synthesize valid 16-bit mono RIFF WAVE audio buffers offline."""
        wav_bytes, mime = live.WarmKvVoiceCopilot.mockTtsWav(
            "Busbar voltage nominal."
        )
        self.assertEqual(mime, "audio/wav")
        self.assertEqual(wav_bytes[:4], b"RIFF")
        self.assertEqual(wav_bytes[8:12], b"WAVE")
        self.assertGreater(len(wav_bytes), 44)

    def test_loadPinnedPrefix_stability(self) -> None:
        """Keep primer first and cache deterministic SHA-256 prefix payloads."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            data_dir = root / "hcip" / "data"
            audiox_root = data_dir / "audio"
            audiox_root.mkdir(parents=True)

            (data_dir / "hcip_primer.md").write_text(
                "Primer: 800 VDC bus.", encoding="utf-8"
            )
            (data_dir / "hcip_llm_v12.md").write_text(
                "Spec v12: Vera Rubin.", encoding="utf-8"
            )
            (data_dir / "stakeholder_dossier.md").write_text(
                "Dossier: Todd Holst.", encoding="utf-8"
            )
            (audiox_root / "audiox_project.json").write_text(
                json.dumps(
                    {
                        "projectId": "hcip",
                        "primerAttachment": "hcip_primer.md",
                        "contextAttachments": [
                            {"pattern": "hcip_llm_v{VER}.md"}
                        ],
                    }
                ),
                encoding="utf-8",
            )

            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            copilot = live.WarmKvVoiceCopilot(paths=paths, clock_fn=_StepClock())

            p1 = copilot.loadPinnedPrefix(extra_files=["stakeholder_dossier.md"])
            p2 = copilot.load_pinned_prefix(
                extra_files=["stakeholder_dossier.md"]
            )
            self.assertEqual(p1["prefix_hash"], p2["prefix_hash"])
            self.assertEqual(
                p1["files"],
                [
                    "hcip/data/hcip_primer.md",
                    "hcip/data/hcip_llm_v12.md",
                    "hcip/data/stakeholder_dossier.md",
                ],
            )
            needle = "Spec v12: Vera Rubin."
            self.assertTrue(
                needle in p1["prefix_text"],
                self._diag(p1["prefix_text"], needle),
            )

    def test_buildMessages_marks(self) -> None:
        """Keep system prefix byte-identical while updating live user tail."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            data_dir = root / "hcip" / "data"
            audiox_root = data_dir / "audio"
            audiox_root.mkdir(parents=True)
            (data_dir / "primer.md").write_text(
                "Net CapEx 18,874,000 USD.", encoding="utf-8"
            )

            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            clock = _StepClock()
            appender = live.LiveTranscriptAppender(audiox_root, clock_fn=clock)
            sid = appender.startSession(slug="bom-review")["id"]
            appender.appendTurns(
                sid,
                [
                    {
                        "start": 14.0,
                        "end": 19.0,
                        "speaker": "Wade",
                        "text": "Reviewing genset quote.",
                    }
                ],
                seq=1,
            )
            appender.addBookmark(
                sid, label="Verify CHP heat rate", offset_sec=20.0
            )

            copilot = live.WarmKvVoiceCopilot(
                paths=paths, appender=appender, clock_fn=clock
            )
            env1 = copilot.buildMessages(
                "What is our Net CapEx?", extra_files=["primer.md"]
            )
            appender.appendTurns(
                sid,
                [
                    {
                        "start": 25.0,
                        "end": 30.0,
                        "speaker": "Todd",
                        "text": "Lead time is 26 weeks.",
                    }
                ],
                seq=2,
            )
            env2 = copilot.buildMessages(
                "What was the lead time?", extra_files=["primer.md"]
            )

            self.assertEqual(env1["prefix_hash"], env2["prefix_hash"])
            self.assertEqual(
                env1["messages"][0]["content"], env2["messages"][0]["content"]
            )
            usr_msg = env2["messages"][1]["content"]
            self.assertTrue(
                "Verify CHP heat rate" in usr_msg,
                self._diag(usr_msg, "Verify CHP heat rate"),
            )
            self.assertTrue(
                "Lead time is 26 weeks." in usr_msg,
                self._diag(usr_msg, "Lead time is 26 weeks."),
            )

    def test_ask_mock(self) -> None:
        """Run offline mock chat + RIFF WAV TTS synthesis end to end."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            clock = _StepClock()
            appender = live.LiveTranscriptAppender(
                paths.defaultAudioxRoot(), clock_fn=clock
            )
            sid = appender.startSession(slug="live-qa")["id"]
            appender.appendTurns(
                sid,
                [
                    {
                        "start": 5.0,
                        "end": 9.0,
                        "speaker": "Wade",
                        "text": "Testing Pixel Buds Pro 2.",
                    }
                ],
                seq=1,
            )

            copilot = live.WarmKvVoiceCopilot(
                paths=paths, appender=appender, clock_fn=clock
            )
            res = copilot.ask("Summarize the last turn.", include_tts=True)
            self.assertTrue(res["ok"])
            self.assertEqual(res["session_id"], sid)
            self.assertEqual(res["chat_mode"], "mock")
            self.assertEqual(res["tts_mime_type"], "audio/wav")
            self.assertGreater(res["elapsed_ms"], 0.0)
            decoded = base64.b64decode(res["tts_audio_base64"])
            self.assertEqual(decoded[:4], b"RIFF")

    def test_ask_openai(self) -> None:
        """Dispatch OpenAI-compatible chat and Opus TTS HTTP requests."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            recorded: List[Tuple[str, Dict[str, str], Dict[str, object]]] = []

            def fake_post(
                url: str,
                body: bytes,
                headers: Mapping[str, str],
                _timeout: float,
            ) -> Tuple[int, bytes]:
                parsed = json.loads(body.decode("utf-8"))
                recorded.append((url, dict(headers), parsed))
                if url.endswith("/v1/chat/completions"):
                    reply = {
                        "choices": [
                            {
                                "message": {
                                    "content": (
                                        f"Use {chr(96)}800 VDC{chr(96)}"
                                        "\u2014confirmed."
                                    )
                                }
                            }
                        ]
                    }
                    return 200, json.dumps(reply).encode("utf-8")
                return 200, b"OggS-simulated-opus-tts"

            copilot = live.WarmKvVoiceCopilot(
                paths=paths,
                chat_endpoint="http://100.64.0.12:8000/v1/chat/completions",
                chat_api_key="farm-token",
                tts_endpoint="http://100.64.0.12:8880/v1/audio/speech",
                tts_api_key="tts-token",
                tts_response_format="opus",
                http_post_fn=fake_post,
                clock_fn=_StepClock(),
            )
            out = copilot.ask(
                "Confirm bus voltage.", include_tts=True, voice="bm_george"
            )
            self.assertEqual(out["answer"], "Use 800 VDC, confirmed.")
            self.assertEqual(out["tts_mime_type"], "audio/opus")
            self.assertEqual(
                base64.b64decode(out["tts_audio_base64"]),
                b"OggS-simulated-opus-tts",
            )
            self.assertEqual(len(recorded), 2)
            self.assertEqual(
                recorded[0][1]["Authorization"], "Bearer farm-token"
            )
            self.assertEqual(recorded[1][2]["voice"], "bm_george")

    def test_ask_gemini(self) -> None:
        """Dispatch Gemini generateContent JSON with systemInstruction."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )

            def fake_gemini_post(
                _url: str,
                body: bytes,
                headers: Mapping[str, str],
                _timeout: float,
            ) -> Tuple[int, bytes]:
                req = json.loads(body.decode("utf-8"))
                self.assertTrue("systemInstruction" in req)
                self.assertEqual(headers.get("x-goog-api-key"), "gem-key")
                resp = {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {"text": "Gemini flash spoken reply."}
                                ]
                            }
                        }
                    ]
                }
                return 200, json.dumps(resp).encode("utf-8")

            copilot = live.WarmKvVoiceCopilot(
                paths=paths,
                chat_endpoint=(
                    "https://generativelanguage.googleapis.com/v1beta/"
                    "models/gemini-2.5-flash:generateContent"
                ),
                chat_api_key="gem-key",
                http_post_fn=fake_gemini_post,
                clock_fn=_StepClock(),
            )
            res = copilot.ask("Check thermal loop.", include_tts=False)
            self.assertEqual(res["answer"], "Gemini flash spoken reply.")
            self.assertTrue("tts_audio_base64" not in res)

    def test_discoverProjectContextFiles_living(self) -> None:
        """Order primer first when resolving living multi-candidate specs."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            data_dir = root / "hcip" / "data"
            (data_dir / "spec" / "deliverables").mkdir(parents=True)
            (data_dir / "audio").mkdir(parents=True)
            (data_dir / "project.json").write_text(
                json.dumps({"major_version": 12}), encoding="utf-8"
            )
            (data_dir / "spec" / "deliverables" / "litepaper.md").write_text(
                "Litepaper v12.", encoding="utf-8"
            )
            (data_dir / "audio" / "hcip_primer.md").write_text(
                "Primer entities.", encoding="utf-8"
            )
            (data_dir / "audio" / "audiox_project.json").write_text(
                json.dumps(
                    {
                        "projectId": "hcip",
                        "primerAttachment": "audio/hcip_primer.md",
                        "contextAttachments": [
                            {
                                "candidates": [
                                    "spec/compiled/llm.md",
                                    "spec/deliverables/litepaper.md",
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
            copilot = live.WarmKvVoiceCopilot(paths=paths, clock_fn=_StepClock())
            pinned = copilot.loadPinnedPrefix()
            self.assertEqual(
                pinned["files"],
                [
                    "hcip/data/audio/hcip_primer.md",
                    "hcip/data/spec/deliverables/litepaper.md",
                ],
            )

    def test_loadPinnedPrefix_charter(self) -> None:
        """Load DEFAULT_SYSTEM_CHARTER from audiox_voice_copilot.md cleanly."""
        from mxy.core import workspace

        canon = workspace.PromptLoader(
            projects_root=PROJECTS_ROOT
        ).readPromptTemplate("audiox_voice_copilot")
        charter = live.WarmKvVoiceCopilot.DEFAULT_SYSTEM_CHARTER
        self.assertEqual(charter, canon)
        self.assertTrue("Wade Holst" in charter, self._diag(charter, "Wade Holst"))
        self.assertTrue(chr(96) not in charter, self._diag(charter, chr(96), False))
        self.assertTrue("\u2014" not in charter, self._diag(charter, "\u2014", False))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            prompts_dir = root / "config" / "prompts"
            prompts_dir.mkdir(parents=True, exist_ok=True)
            (prompts_dir / "audiox_voice_copilot.md").write_text(
                "Custom Workspace Voice Charter for Wade Holst.",
                encoding="utf-8",
            )
            paths = core.AudioxWorkspacePaths(
                projects_root=root, domain_project="hcip"
            )
            ws_copilot = live.WarmKvVoiceCopilot(
                paths=paths, clock_fn=_StepClock()
            )
            pinned = ws_copilot.loadPinnedPrefix()
            self.assertTrue(
                pinned["prefix_text"].startswith(
                    "Custom Workspace Voice Charter for Wade Holst."
                ),
                self._diag(
                    pinned["prefix_text"],
                    "Custom Workspace Voice Charter for Wade Holst.",
                ),
            )

            explicit_copilot = live.WarmKvVoiceCopilot(
                paths=paths,
                system_charter="Explicit Override Charter.",
                clock_fn=_StepClock(),
            )
            self.assertEqual(
                explicit_copilot.system_charter, "Explicit Override Charter."
            )


if __name__ == "__main__":
    unittest.main()
