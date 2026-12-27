"""Unit tests for mxy.audio.render.ConversationHtmlTheme."""

from pathlib import Path
import sys
import unittest

PROJECTS_ROOT = Path(__file__).resolve().parents[6]
for _p in (
    PROJECTS_ROOT / "core" / "lib" / "python",
    Path(__file__).resolve().parents[5] / "lib" / "python",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import render  # ConversationHtmlTheme  # noqa: E402


class TestConversationHtmlTheme(unittest.TestCase):
    """Verify sanitizer-safe HTML element builders, CSS, JS, and shell slots."""

    @staticmethod
    def _diag(buf: str, needle: str, want: bool = True) -> str:
        """Format a bounded 120-char diagnostic string for assertTrue."""
        verb = "Missing" if want else "Unexpected"
        return f"{verb} {needle!r} in {len(buf)}B (head={buf[:120]!r})"

    def test_buildElement_voidAndContainer(self) -> None:
        """Escape attributes, map cls/underscores, and close void tags."""
        theme = render.ConversationHtmlTheme
        hr_el = theme.buildElement("hr", cls="sec-divider", hidden=False)
        self.assertEqual(hr_el, '\x3chr class="sec-divider" /\x3e')
        span_alias = theme.build_element("span", "v12", cls="meta-pill")
        self.assertEqual(
            span_alias, '\x3cspan class="meta-pill"\x3ev12\x3c/span\x3e'
        )
        inst_el = theme().buildElement("span", "ok", cls="pill")
        self.assertEqual(inst_el, '\x3cspan class="pill"\x3eok\x3c/span\x3e')

        det_el = theme.buildElement(
            "details",
            "Inner",
            cls="sec-card",
            data_level="1",
            title='A "quote"',
            open=True,
            disabled=None,
        )
        for needle in (
            'class="sec-card"',
            'data-level="1"',
            'title="A &quot;quote&quot;"',
            " open\x3eInner\x3c/details\x3e",
        ):
            self.assertTrue(needle in det_el, self._diag(det_el, needle))
        self.assertEqual(theme.build_element("br"), "\x3cbr /\x3e")

    def test_expandTags_doubleBrackets(self) -> None:
        """Expand [[tag]] tokens into HTML tags while leaving text intact."""
        theme = render.ConversationHtmlTheme
        raw = '[[!DOCTYPE html]][[div class="x"]]Keep [00:12] brackets[[/div]]'
        out = theme.expandTags(raw)
        self.assertTrue(
            out.startswith("\x3c!DOCTYPE html\x3e\x3cdiv"),
            self._diag(out, "\x3c!DOCTYPE html\x3e"),
        )
        self.assertTrue(
            "Keep [00:12] brackets" in out,
            self._diag(out, "Keep [00:12] brackets"),
        )

    def test_renderCssAndClientScript(self) -> None:
        """Include light/dark theme variables, layout rules, and controls JS."""
        theme = render.ConversationHtmlTheme
        css = "\n".join([
            theme.renderThemeVariablesCss(),
            theme.renderLayoutChromeCss(),
            theme.renderSectionCardCss(),
            theme.renderContentCss(),
        ])
        for needle in (
            'html[data-theme="dark"]',
            "--summary-accent:",
            ".toc-sidebar",
            "details[open] > .sec-summary .chev",
            ".transcript-stream",
            "@media print",
        ):
            self.assertTrue(needle in css, self._diag(css, needle))

        script = theme.renderClientScript()
        for needle in (
            "audiox_conv_theme",
            "btn-expand-all",
            "btn-pillars-only",
            "btn-collapse-all",
            "a.ts-ref[data-target-sec]",
            "filter-input",
        ):
            self.assertTrue(needle in script, self._diag(script, needle))

    def test_buildShellTemplate_placeholders(self) -> None:
        """Expand all [[tag]] tokens and retain all six document slots."""
        theme = render.ConversationHtmlTheme
        shell = theme.buildShellTemplate()
        self.assertTrue("[[" not in shell, self._diag(shell, "[[", False))
        for slot in (
            "__PAGE_TITLE__",
            "__HEADER_TITLE__",
            "__HEADER_BADGES__",
            "__TOC_HTML__",
            "__HERO_HTML__",
            "__DOCUMENT_BODY__",
            'id="content-root"',
        ):
            self.assertTrue(slot in shell, self._diag(shell, slot))


if __name__ == "__main__":
    unittest.main()
