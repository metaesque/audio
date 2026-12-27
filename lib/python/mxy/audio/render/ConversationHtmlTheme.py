"""Sanitizer-safe HTML5 shell, CSS theme, and client JS for conversation.html."""

import html
import re
from typing import Any, List

LT: str = "\x3c"
GT: str = "\x3e"


class ConversationHtmlTheme:
    """Builds HTML5 elements, CSS stylesheets, client JS, and shell template."""

    VOID_TAGS = frozenset({"hr", "br", "meta", "input"})
    TAG_TOKEN_RE = re.compile(
        r"\[\[(/?(?:!DOCTYPE|!--|[a-zA-Z][a-zA-Z0-9-]*)(?:\s[^\]]*)?)\]\]"
    )

    @staticmethod
    def buildElement(tag: str, body: str = "", **attrs: Any) -> str:
        """Build an HTML element string without raw angle brackets in source."""
        attr_parts: List[str] = []
        for raw_k, val in attrs.items():
            if val is None or val is False:
                continue
            key = "class" if raw_k == "cls" else raw_k.replace("_", "-")
            if val is True:
                attr_parts.append(f" {key}")
            else:
                escaped_v = html.escape(str(val), quote=True)
                attr_parts.append(f' {key}="{escaped_v}"')
        attr_str = "".join(attr_parts)
        if tag in ConversationHtmlTheme.VOID_TAGS:
            return f"{LT}{tag}{attr_str} /{GT}"
        return f"{LT}{tag}{attr_str}{GT}{body}{LT}/{tag}{GT}"

    @classmethod
    def expandTags(cls, template: str) -> str:
        """Convert [[tag ...]] tokens in template strings into HTML tags."""
        return cls.TAG_TOKEN_RE.sub(
            lambda m: f"{LT}{m.group(1)}{GT}", template
        )

    @classmethod
    def renderThemeVariablesCss(cls) -> str:
        """Return light/dark CSS custom properties and base document resets."""
        return """    :root {
      --bg: #f4f6fb; --surface: #ffffff; --surface-alt: #f8fafc;
      --surface-hover: #f1f5f9; --border: #e2e8f0; --border-strong: #cbd5e1;
      --text: #0f172a; --text-soft: #334155; --muted: #64748b;
      --accent: #0284c7; --accent-soft: rgba(2, 132, 199, 0.10);
      --summary-accent: #0284c7; --actions-accent: #7c3aed;
      --transcript-accent: #0d9488; --context-accent: #d97706;
      --shadow-sm: 0 1px 3px rgba(15, 23, 42, 0.05);
      --shadow-md: 0 6px 20px rgba(15, 23, 42, 0.06);
      --flash-bg: rgba(245, 158, 11, 0.24); --spk-wade: #0369a1;
      --spk-0: #0f766e; --spk-1: #7c3aed; --spk-2: #b45309;
      --spk-3: #be123c; --spk-4: #4338ca; --spk-5: #15803d;
    }
    html[data-theme="dark"] {
      --bg: #0b1120; --surface: #111827; --surface-alt: #182234;
      --surface-hover: #1e293b; --border: #263349; --border-strong: #334155;
      --text: #f1f5f9; --text-soft: #cbd5e1; --muted: #94a3b8;
      --accent: #38bdf8; --accent-soft: rgba(56, 189, 248, 0.14);
      --summary-accent: #38bdf8; --actions-accent: #a78bfa;
      --transcript-accent: #2dd4bf; --context-accent: #fbbf24;
      --shadow-sm: 0 1px 3px rgba(0, 0, 0, 0.30);
      --shadow-md: 0 8px 24px rgba(0, 0, 0, 0.35);
      --flash-bg: rgba(251, 191, 36, 0.26); --spk-wade: #38bdf8;
      --spk-0: #2dd4bf; --spk-1: #c084fc; --spk-2: #fbbf24;
      --spk-3: #fb7185; --spk-4: #818cf8; --spk-5: #4ade80;
    }
    * { box-sizing: border-box; }
    html { scroll-behavior: smooth; }
    body {
      margin: 0; background: var(--bg); color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
      font-size: 15.5px; line-height: 1.68; -webkit-font-smoothing: antialiased;
    }"""

    @classmethod
    def renderLayoutChromeCss(cls) -> str:
        """Return sticky topbar, search controls, TOC rail, and hero CSS."""
        return """    .topbar {
      position: sticky; top: 0; z-index: 40; background: var(--surface);
      border-bottom: 1px solid var(--border); box-shadow: var(--shadow-sm);
      padding: 10px 20px;
    }
    .topbar-inner {
      max-width: 1440px; margin: 0 auto; display: flex; align-items: center;
      justify-content: space-between; gap: 14px; flex-wrap: wrap;
    }
    .brand-group { display: flex; align-items: center; gap: 10px; min-width: 0; flex: 1 1 320px; }
    .doc-title {
      font-size: 16px; font-weight: 800; letter-spacing: -0.01em; color: var(--text);
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    }
    .meta-pill {
      display: inline-flex; align-items: center; padding: 2px 9px; border-radius: 999px;
      font-size: 11.5px; font-weight: 700; background: var(--surface-alt);
      border: 1px solid var(--border); color: var(--muted); white-space: nowrap;
    }
    .meta-pill.ver-pill { background: var(--accent-soft); color: var(--accent); border-color: transparent; }
    .controls-group { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
    .search-box { position: relative; display: flex; align-items: center; }
    .search-input {
      background: var(--surface-alt); color: var(--text); border: 1px solid var(--border);
      border-radius: 7px; padding: 6px 10px; font-size: 12.5px; width: 210px;
      transition: border-color 0.15s, width 0.15s;
    }
    .search-input:focus { outline: none; border-color: var(--accent); width: 250px; }
    .search-count { font-size: 11px; color: var(--muted); margin-left: 4px; min-width: 42px; font-variant-numeric: tabular-nums; }
    .ctrl-btn {
      background: var(--surface-alt); color: var(--text-soft); border: 1px solid var(--border);
      border-radius: 7px; padding: 6px 10px; font-size: 12px; font-weight: 650;
      cursor: pointer; transition: all 0.14s ease; white-space: nowrap;
    }
    .ctrl-btn:hover { background: var(--surface-hover); border-color: var(--accent); color: var(--text); }
    .layout {
      max-width: 1440px; margin: 0 auto; padding: 20px; display: grid;
      grid-template-columns: 276px minmax(0, 1fr); gap: 24px; align-items: start;
    }
    .toc-sidebar {
      position: sticky; top: 72px; max-height: calc(100vh - 92px); overflow-y: auto;
      background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
      padding: 14px 12px; box-shadow: var(--shadow-sm);
    }
    .toc-heading {
      font-size: 11px; font-weight: 800; text-transform: uppercase; letter-spacing: 0.06em;
      color: var(--muted); padding: 0 6px 8px; border-bottom: 1px solid var(--border);
      margin-bottom: 8px; display: flex; justify-content: space-between;
    }
    .toc-list { list-style: none; margin: 0; padding: 0; }
    .toc-item { margin: 2px 0; }
    .toc-item .toc-list { padding-left: 11px; border-left: 1px solid var(--border); margin-left: 7px; }
    .toc-link {
      display: block; padding: 4px 7px; border-radius: 6px; color: var(--text-soft);
      text-decoration: none; font-size: 12.5px; line-height: 1.35; transition: background 0.12s, color 0.12s;
    }
    .toc-link:hover { background: var(--surface-hover); color: var(--accent); }
    .toc-l1 { font-weight: 750; color: var(--text); margin-top: 6px; }
    .toc-l3 { font-size: 11.8px; color: var(--muted); }
    .content-main { min-width: 0; display: flex; flex-direction: column; gap: 18px; }
    .hero-card {
      background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
      padding: 18px 22px; box-shadow: var(--shadow-sm); display: flex; flex-wrap: wrap;
      align-items: center; justify-content: space-between; gap: 12px;
    }
    .hero-folder { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; color: var(--muted); }
    .hero-stats { display: flex; gap: 8px; flex-wrap: wrap; }"""

    @classmethod
    def renderSectionCardCss(cls) -> str:
        """Return collapsible section card, summary bar, and pillar badge CSS."""
        return """    .sec-card { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; overflow: hidden; }
    .sec-l1 { box-shadow: var(--shadow-md); border-top: 3.5px solid var(--accent); }
    .sec-l1.sec-pillar-summary { border-top-color: var(--summary-accent); }
    .sec-l1.sec-pillar-actions { border-top-color: var(--actions-accent); }
    .sec-l1.sec-pillar-transcript { border-top-color: var(--transcript-accent); }
    .sec-l1.sec-pillar-context { border-top-color: var(--context-accent); }
    .sec-l2 { margin: 14px 0; border-radius: 10px; background: var(--surface); }
    .sec-l3, .sec-l4 { margin: 10px 0; border-radius: 8px; background: var(--surface-alt); border-color: var(--border); }
    .sec-summary {
      list-style: none; cursor: pointer; user-select: none; display: flex;
      align-items: center; justify-content: space-between; gap: 12px; transition: background 0.12s ease;
    }
    .sec-summary::-webkit-details-marker { display: none; }
    .sec-summary:hover { background: var(--surface-hover); }
    .sec-summary-l1 { padding: 16px 20px; font-size: 18.5px; font-weight: 800; letter-spacing: -0.015em; }
    .sec-summary-l2 { padding: 12px 16px; font-size: 15.5px; font-weight: 750; background: var(--surface-alt); }
    .sec-summary-l3, .sec-summary-l4 { padding: 10px 14px; font-size: 14.2px; font-weight: 700; }
    .sec-summary-left { display: flex; align-items: baseline; gap: 9px; min-width: 0; }
    .sec-summary-right { display: flex; align-items: center; gap: 6px; flex-shrink: 0; }
    .chev { display: inline-block; font-size: 13px; color: var(--muted); transition: transform 0.16s ease; flex-shrink: 0; }
    details[open] > .sec-summary .chev { transform: rotate(90deg); color: var(--accent); }
    details[open] > .sec-summary { border-bottom: 1px solid var(--border); }
    .pillar-pill {
      font-size: 10.5px; font-weight: 800; text-transform: uppercase; letter-spacing: 0.05em;
      padding: 2px 8px; border-radius: 999px; background: var(--accent-soft); color: var(--accent);
    }
    .pillar-summary { color: var(--summary-accent); }
    .pillar-actions { color: var(--actions-accent); }
    .pillar-transcript { color: var(--transcript-accent); }
    .pillar-context { color: var(--context-accent); }
    .sec-count {
      font-size: 11px; font-weight: 650; color: var(--muted); padding: 2px 8px;
      border-radius: 999px; background: var(--bg); border: 1px solid var(--border); font-variant-numeric: tabular-nums;
    }
    .sec-body-l1 { padding: 16px 22px 20px; }
    .sec-body-l2 { padding: 14px 18px 16px; }
    .sec-body-l3, .sec-body-l4 { padding: 12px 16px 14px; background: var(--surface); }"""

    @classmethod
    def renderContentCss(cls) -> str:
        """Return prose, table, transcript stream, code, and media-query CSS."""
        return """    p { margin: 0 0 12px; color: var(--text); }
    p:last-child { margin-bottom: 0; }
    strong { font-weight: 720; color: var(--text); }
    a { color: var(--accent); text-decoration: none; }
    a:hover { text-decoration: underline; }
    .md-list { margin: 6px 0 12px; padding-left: 22px; }
    .md-list li { margin: 6px 0; padding-left: 2px; }
    .md-list .md-list { margin: 5px 0 6px; }
    .task-box {
      display: inline-flex; align-items: center; justify-content: center; width: 17px; height: 17px;
      border-radius: 4px; font-size: 11px; font-weight: 800; border: 1px solid var(--border-strong); color: var(--muted);
    }
    .task-done { background: rgba(16, 185, 129, 0.16); border-color: #10b981; color: #10b981; }
    blockquote {
      margin: 12px 0; padding: 10px 16px; border-left: 3.5px solid var(--accent);
      background: var(--surface-alt); border-radius: 0 8px 8px 0; color: var(--text-soft);
    }
    .table-wrap { width: 100%; overflow-x: auto; margin: 10px 0 14px; border: 1px solid var(--border); border-radius: 9px; }
    .md-table { width: 100%; border-collapse: collapse; font-size: 13.8px; line-height: 1.52; }
    .md-table th, .md-table td { padding: 9px 12px; border-bottom: 1px solid var(--border); vertical-align: top; }
    .md-table th {
      background: var(--surface-alt); font-size: 11.5px; font-weight: 800; text-transform: uppercase;
      letter-spacing: 0.04em; color: var(--muted); position: sticky; top: 0;
    }
    .md-table tr:last-child td { border-bottom: none; }
    .md-table tbody tr:hover { background: var(--surface-hover); }
    .align-left { text-align: left; }
    .align-center { text-align: center; }
    .align-right { text-align: right; font-variant-numeric: tabular-nums; }
    .ts-ref, .ts-pill {
      display: inline-block; font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 12px; font-weight: 650; padding: 0 5px; border-radius: 5px;
      background: var(--accent-soft); color: var(--accent); font-variant-numeric: tabular-nums; text-decoration: none;
    }
    .ts-ref:hover { filter: brightness(1.1); text-decoration: none; box-shadow: 0 0 0 1px var(--accent); }
    .transcript-stream { display: flex; flex-direction: column; gap: 2px; }
    .turn-row {
      display: grid; grid-template-columns: 68px minmax(0, 1fr); gap: 12px;
      padding: 6px 10px; border-radius: 7px; align-items: baseline; transition: background-color 0.35s ease;
    }
    .turn-row:hover { background: var(--surface-hover); }
    .turn-row.flash-highlight { background: var(--flash-bg); }
    .turn-ts {
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px;
      color: var(--muted); font-variant-numeric: tabular-nums; text-decoration: none;
    }
    .turn-ts:hover { color: var(--accent); }
    .turn-body { min-width: 0; }
    .turn-speaker { font-weight: 780; margin-right: 7px; }
    .turn-speaker::after { content: ":"; }
    .spk-wade { color: var(--spk-wade); }
    .spk-0 { color: var(--spk-0); } .spk-1 { color: var(--spk-1); } .spk-2 { color: var(--spk-2); }
    .spk-3 { color: var(--spk-3); } .spk-4 { color: var(--spk-4); } .spk-5 { color: var(--spk-5); }
    .stage-only, .stage-cue { font-style: italic; color: var(--muted); font-size: 13.8px; }
    .fm-grid {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 8px 14px;
      padding: 12px 16px; background: var(--surface-alt); border: 1px solid var(--border);
      border-radius: 10px; margin-bottom: 12px; font-size: 13px;
    }
    .fm-key { font-weight: 750; color: var(--muted); margin-right: 6px; text-transform: uppercase; font-size: 11px; }
    .code-block {
      background: var(--surface-alt); border: 1px solid var(--border); border-radius: 8px;
      padding: 12px 14px; overflow-x: auto; font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 12.8px; line-height: 1.5;
    }
    .inline-code {
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.9em;
      padding: 1px 5px; border-radius: 4px; background: var(--surface-alt); border: 1px solid var(--border);
    }
    .sec-divider { border: none; border-top: 1px solid var(--border); margin: 16px 0; }
    .filter-hidden { display: none !important; }
    @media (max-width: 1024px) {
      .layout { grid-template-columns: 1fr; padding: 12px; }
      .toc-sidebar { position: static; max-height: none; }
    }
    @media print {
      .topbar, .toc-sidebar { display: none !important; }
      .layout { display: block; padding: 0; }
      body { background: #ffffff; color: #000000; font-size: 11pt; }
      .sec-card { box-shadow: none; break-inside: avoid-page; margin-bottom: 12pt; }
    }"""

    @classmethod
    def renderClientScript(cls) -> str:
        """Return client-side theme, disclosure, jump-link, and filter JS."""
        return """    (function () {
      var rootHtml = document.documentElement;
      var savedTheme = null;
      try { savedTheme = localStorage.getItem("audiox_conv_theme"); } catch (e) {}
      if (savedTheme === "dark" || savedTheme === "light") {
        rootHtml.setAttribute("data-theme", savedTheme);
      } else if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
        rootHtml.setAttribute("data-theme", "dark");
      }
      function allDetails() { return Array.prototype.slice.call(document.querySelectorAll("details.sec-card")); }
      function openAncestors(el) {
        var cur = el;
        while (cur) { if (cur.tagName === "DETAILS") { cur.open = true; } cur = cur.parentElement; }
      }
      document.getElementById("btn-expand-all").addEventListener("click", function () {
        allDetails().forEach(function (d) { d.open = true; });
      });
      document.getElementById("btn-collapse-all").addEventListener("click", function () {
        allDetails().forEach(function (d) { d.open = false; });
      });
      document.getElementById("btn-pillars-only").addEventListener("click", function () {
        allDetails().forEach(function (d) { d.open = d.getAttribute("data-level") === "1"; });
      });
      document.getElementById("btn-theme").addEventListener("click", function () {
        var next = rootHtml.getAttribute("data-theme") === "dark" ? "light" : "dark";
        rootHtml.setAttribute("data-theme", next);
        try { localStorage.setItem("audiox_conv_theme", next); } catch (e) {}
      });
      document.querySelectorAll("a[data-sec-target]").forEach(function (link) {
        link.addEventListener("click", function (ev) {
          var id = link.getAttribute("data-sec-target");
          var target = id ? document.getElementById(id) : null;
          if (target) {
            ev.preventDefault(); openAncestors(target); target.open = true;
            target.scrollIntoView({ behavior: "smooth", block: "start" });
            history.replaceState(null, "", "#" + id);
          }
        });
      });
      var turnRows = Array.prototype.slice.call(document.querySelectorAll(".turn-row[data-ts-sec]"));
      document.querySelectorAll("a.ts-ref[data-target-sec]").forEach(function (ref) {
        ref.addEventListener("click", function (ev) {
          if (turnRows.length === 0) { return; }
          ev.preventDefault();
          var wanted = parseInt(ref.getAttribute("data-target-sec") || "0", 10);
          var chosen = turnRows[0];
          for (var i = 0; i < turnRows.length; i++) {
            var s = parseInt(turnRows[i].getAttribute("data-ts-sec") || "0", 10);
            if (s <= wanted) { chosen = turnRows[i]; } else { break; }
          }
          openAncestors(chosen); chosen.scrollIntoView({ behavior: "smooth", block: "center" });
          chosen.classList.remove("flash-highlight"); void chosen.offsetWidth;
          chosen.classList.add("flash-highlight");
          setTimeout(function () { chosen.classList.remove("flash-highlight"); }, 2200);
          if (chosen.id) { history.pushState(null, "", "#" + chosen.id); }
        });
      });
      var filterInput = document.getElementById("filter-input");
      var filterCount = document.getElementById("filter-count");
      filterInput.addEventListener("input", function () {
        var q = (filterInput.value || "").trim().toLowerCase();
        var cards = allDetails();
        if (!q) {
          turnRows.forEach(function (r) { r.classList.remove("filter-hidden"); });
          cards.forEach(function (c) { c.classList.remove("filter-hidden"); });
          filterCount.textContent = ""; return;
        }
        var hits = 0;
        turnRows.forEach(function (r) {
          var match = (r.textContent || "").toLowerCase().indexOf(q) !== -1;
          r.classList.toggle("filter-hidden", !match);
          if (match) { hits += 1; openAncestors(r); }
        });
        for (var k = cards.length - 1; k >= 0; k--) {
          var card = cards[k];
          var txtMatch = (card.textContent || "").toLowerCase().indexOf(q) !== -1;
          card.classList.toggle("filter-hidden", !txtMatch);
          if (txtMatch) { card.open = true; }
        }
        filterCount.textContent = hits > 0 ? hits + " turns" : "match";
      });
      document.addEventListener("keydown", function (ev) {
        if (ev.key === "/" && document.activeElement !== filterInput) {
          var tag = document.activeElement ? document.activeElement.tagName : "";
          if (tag !== "INPUT" && tag !== "TEXTAREA") { ev.preventDefault(); filterInput.focus(); }
        }
      });
    })();"""

    @classmethod
    def buildShellTemplate(cls) -> str:
        """Assemble and expand the standalone HTML5 shell template."""
        css = "\n".join([
            cls.renderThemeVariablesCss(),
            cls.renderLayoutChromeCss(),
            cls.renderSectionCardCss(),
            cls.renderContentCss(),
        ])
        js = cls.renderClientScript()
        raw = "\n".join([
            "[[!DOCTYPE html]]",
            '[[html lang="en" data-theme="light"]]',
            "[[head]]",
            '  [[meta charset="UTF-8"]]',
            '  [[meta name="viewport" content="width=device-width, initial-scale=1.0"]]',
            "  [[title]]__PAGE_TITLE__[[/title]]",
            "  [[style]]",
            css,
            "  [[/style]]",
            "[[/head]]",
            "[[body]]",
            '  [[header class="topbar"]]',
            '    [[div class="topbar-inner"]]',
            '      [[div class="brand-group"]]',
            '        [[span class="doc-title"]]__HEADER_TITLE__[[/span]]',
            "        __HEADER_BADGES__",
            "      [[/div]]",
            '      [[div class="controls-group"]]',
            '        [[div class="search-box"]]',
            '          [[input type="search" id="filter-input" class="search-input"'
            ' placeholder="Filter text or speaker ( / )..." aria-label="Filter conversation"]]',
            '          [[span id="filter-count" class="search-count"]][[/span]]',
            "        [[/div]]",
            '        [[button type="button" id="btn-expand-all" class="ctrl-btn"'
            ' title="Expand all sections and subsections"]]Expand All[[/button]]',
            '        [[button type="button" id="btn-pillars-only" class="ctrl-btn"'
            ' title="Keep major pillars open and collapse inner subsections"]]Sections Only[[/button]]',
            '        [[button type="button" id="btn-collapse-all" class="ctrl-btn"'
            ' title="Collapse all sections"]]Collapse All[[/button]]',
            '        [[button type="button" id="btn-theme" class="ctrl-btn"'
            ' title="Switch between light and dark theme"]]Theme[[/button]]',
            "      [[/div]]",
            "    [[/div]]",
            "  [[/header]]",
            '  [[div class="layout"]]',
            '    [[aside class="toc-sidebar" aria-label="Table of contents"]]',
            '      [[div class="toc-heading"]]',
            "        [[span]]Contents[[/span]]",
            '        [[a href="#" id="btn-top"]]Top[[/a]]',
            "      [[/div]]",
            "      __TOC_HTML__",
            "    [[/aside]]",
            '    [[main class="content-main" id="content-root"]]',
            "      __HERO_HTML__",
            "      __DOCUMENT_BODY__",
            "    [[/main]]",
            "  [[/div]]",
            "  [[script]]",
            js,
            "  [[/script]]",
            "[[/body]]",
            "[[/html]]",
            "",
        ])
        return cls.expandTags(raw)

    # Compatibility alias for buildElement until CLEAN-SHIMS.
    build_element = buildElement
    # Compatibility alias for expandTags until CLEAN-SHIMS.
    expand_tags = expandTags
    # Compatibility alias for renderThemeVariablesCss until CLEAN-SHIMS.
    render_theme_variables_css = renderThemeVariablesCss
    # Compatibility alias for renderLayoutChromeCss until CLEAN-SHIMS.
    render_layout_chrome_css = renderLayoutChromeCss
    # Compatibility alias for renderSectionCardCss until CLEAN-SHIMS.
    render_section_card_css = renderSectionCardCss
    # Compatibility alias for renderContentCss until CLEAN-SHIMS.
    render_content_css = renderContentCss
    # Compatibility alias for renderClientScript until CLEAN-SHIMS.
    render_client_script = renderClientScript
    # Compatibility alias for buildShellTemplate until CLEAN-SHIMS.
    build_shell_template = buildShellTemplate
