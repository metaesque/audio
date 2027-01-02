"""Unit tests for mxy.audio.render.SpeakerSanitizerHtml."""

from pathlib import Path
import sys
import unittest

AUDIO_LIB = Path(__file__).resolve().parents[5] / "lib" / "python"
CORE_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
for _p in (CORE_LIB, AUDIO_LIB):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import render  # SpeakerSanitizerHtml  # noqa: E402


class TestSpeakerSanitizerHtml(unittest.TestCase):
    """Offline unit tests for zero-CDN SpeakerSanitizerHtml rendering."""

    def _assertHas(self, buf: str, needle: str) -> None:
        """Assert needle appears in buf with bounded failure diagnostics."""
        self.assertTrue(
            needle in buf,
            f"Missing {needle!r} in {len(buf)}B (head={buf[:120]!r})",
        )

    def test_escape(self) -> None:
        """Verify HTML special characters and quotes are escaped safely."""
        out = render.SpeakerSanitizerHtml.escape('A & "B" <C>')
        self.assertEqual(out, "A &amp; &quot;B&quot; &lt;C&gt;")

    def test_openTag(self) -> None:
        """Verify openTag maps cls to class, underscores to dashes, and bools."""
        out = render.SpeakerSanitizerHtml.openTag(
            "audio", {"cls": "bar", "data_id": "1", "controls": True, "x": False}
        )
        self.assertEqual(out, '<audio class="bar" data-id="1" controls>')

    def test_closeTag(self) -> None:
        """Verify closeTag emits a matching closing HTML5 tag."""
        self.assertEqual(render.SpeakerSanitizerHtml.closeTag("div"), "</div>")

    def test_wrapTag(self) -> None:
        """Verify wrapTag encloses inner body text with attributes."""
        out = render.SpeakerSanitizerHtml.wrapTag("span", "ok", {"cls": "pill"})
        self.assertEqual(out, '<span class="pill">ok</span>')

    def test_renderCss(self) -> None:
        """Verify CSS includes layout, speaker cards, and sticky audio bar."""
        css = render.SpeakerSanitizerHtml.renderCss()
        self._assertHas(css, ".topbar")
        self._assertHas(css, ".audio-bar")
        self._assertHas(css, ".spk-card")
        self._assertHas(css, ".turn-row.target")

    def test_renderClientJs(self) -> None:
        """Verify client JS wires APIs, offset trim, seek guard, and shortcuts."""
        js = render.SpeakerSanitizerHtml.renderClientJs(api_base="/sub")
        self._assertHas(js, 'const API_BASE = "/sub";')
        self._assertHas(js, "/api/state")
        self._assertHas(js, "/api/audio?")
        self._assertHas(js, "/api/samples?")
        self._assertHas(js, "/api/apply")
        self._assertHas(js, "cueMeetingAudio")
        self._assertHas(js, "seekOffsets")
        self._assertHas(js, "adjustSeekOffset")
        self._assertHas(js, "Number.isFinite(player.duration)")
        self._assertHas(js, "Seek clamped to audio duration.")
        self._assertHas(js, "ArrowLeft")
        self._assertHas(js, "ArrowRight")
        self._assertHas(js, "Space")
        self._assertHas(js, "datalist")

    def test_renderBody(self) -> None:
        """Verify body contains sidebar, detail root, offset controls, and player."""
        body = render.SpeakerSanitizerHtml.renderBody(
            title="Test Sanitizer", project="hcip"
        )
        self._assertHas(body, 'id="meeting-list"')
        self._assertHas(body, 'id="detail-root"')
        self._assertHas(body, 'id="audio-player"')
        self._assertHas(body, 'id="btn-play"')
        self._assertHas(body, 'id="btn-speed"')
        self._assertHas(body, 'id="btn-off-dec"')
        self._assertHas(body, 'id="offset-badge"')
        self._assertHas(body, 'id="btn-off-inc"')
        self._assertHas(body, 'id="btn-off-reset"')
        self._assertHas(body, "Test Sanitizer")

    def test_renderPage(self) -> None:
        """Verify renderPage emits standalone zero-CDN HTML5 document."""
        page = render.SpeakerSanitizerHtml.renderPage(
            title="HCIP Speakers", project="hcip"
        )
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        self._assertHas(page, "<title>HCIP Speakers</title>")
        self._assertHas(page, '<audio id="audio-player"')
        self.assertFalse(
            "https://cdn" in page,
            f"Unexpected external CDN reference in {len(page)}B page",
        )


if __name__ == "__main__":
    unittest.main()
