"""Zero-CDN HTML5 speaker sanitizer workbench renderer for mxy.audio."""

import html
import json
from typing import Any, List, Mapping, Optional

_LT: str = chr(60)
_GT: str = chr(62)


class SpeakerSanitizerHtml:
    """Renders the sanitizer-safe zero-CDN HTML5 speaker sanitizer page."""

    DEFAULT_TITLE: str = "AudioX Speaker Sanitizer"

    @staticmethod
    def escape(value: Any) -> str:
        """Escape arbitrary text safely for HTML body and attribute contexts."""
        return html.escape(str(value if value is not None else ""), quote=True)

    @classmethod
    def openTag(
        cls, name: str, attrs: Optional[Mapping[str, Any]] = None
    ) -> str:
        """Build an opening HTML5 tag without raw angle brackets in source."""
        if not attrs:
            return f"{_LT}{name}{_GT}"
        parts: List[str] = [name]
        for raw_key, raw_val in attrs.items():
            if raw_val is None or raw_val is False:
                continue
            key = "class" if raw_key == "cls" else raw_key.replace("_", "-")
            if raw_val is True:
                parts.append(key)
            else:
                parts.append(f'{key}="{cls.escape(raw_val)}"')
        return f"{_LT}{' '.join(parts)}{_GT}"

    @staticmethod
    def closeTag(name: str) -> str:
        """Build a closing HTML5 tag without raw angle brackets in source."""
        return f"{_LT}/{name}{_GT}"

    @classmethod
    def wrapTag(
        cls,
        name: str,
        body: str = "",
        attrs: Optional[Mapping[str, Any]] = None,
    ) -> str:
        """Wrap body content inside matching opening and closing HTML5 tags."""
        return f"{cls.openTag(name, attrs)}{body}{cls.closeTag(name)}"

    @classmethod
    def _renderLayoutCss(cls) -> str:
        """Return dark theme variables, topbar, sidebar, and layout CSS."""
        return "\n".join(
            [
                ":root{--bg:#0f172a;--panel:#1e293b;--card:#162033;",
                "--ink:#f1f5f9;--muted:#94a3b8;--border:#334155;",
                "--accent:#38bdf8;--ok:#22c55e;--warn:#f59e0b;--err:#ef4444;}",
                "*{box-sizing:border-box;}",
                "body{margin:0;font-family:system-ui,-apple-system,sans-serif;",
                "background:var(--bg);color:var(--ink);line-height:1.45;}",
                ".topbar{position:sticky;top:0;z-index:20;background:var(--panel);",
                "border-bottom:1px solid var(--border);padding:10px 16px;",
                "display:flex;align-items:center;justify-content:space-between;gap:12px;}",
                ".brand{font-weight:700;font-size:16px;display:flex;gap:10px;align-items:center;}",
                ".pill{font-size:12px;padding:2px 8px;border-radius:999px;",
                "background:#0c4a6e;color:#bae6fd;border:1px solid #0369a1;}",
                ".shell{display:grid;grid-template-columns:300px 1fr;",
                "min-height:calc(100vh - 116px);}",
                ".sidebar{border-right:1px solid var(--border);padding:12px;",
                "overflow-y:auto;background:#111c30;}",
                ".main{padding:16px 20px 96px;overflow-y:auto;}",
                "@media(max-width:860px){.shell{grid-template-columns:1fr;}}",
            ]
        )

    @classmethod
    def _renderCardCss(cls) -> str:
        """Return meeting cards, speaker inputs, turns, and audio bar CSS."""
        return "\n".join(
            [
                ".mtg-btn{width:100%;text-align:left;background:var(--card);",
                "color:var(--ink);border:1px solid var(--border);border-radius:8px;",
                "padding:10px;margin-bottom:8px;cursor:pointer;}",
                ".mtg-btn.active{border-color:var(--accent);background:#1b2c47;}",
                ".mtg-meta{font-size:12px;color:var(--muted);margin-top:4px;",
                "display:flex;gap:6px;flex-wrap:wrap;}",
                ".badge{font-size:11px;padding:1px 6px;border-radius:4px;",
                "background:#1e293b;border:1px solid var(--border);color:var(--muted);}",
                ".badge-ok{color:#86efac;border-color:#166534;}",
                ".badge-warn{color:#fde68a;border-color:#92400e;}",
                ".spk-card{background:var(--card);border:1px solid var(--border);",
                "border-radius:10px;padding:14px;margin-bottom:14px;}",
                ".spk-hdr{display:flex;align-items:center;gap:10px;flex-wrap:wrap;",
                "margin-bottom:10px;}",
                ".spk-input{background:var(--bg);color:var(--ink);",
                "border:1px solid var(--border);border-radius:6px;padding:6px 10px;",
                "min-width:220px;font-size:14px;}",
                ".btn{background:#0284c7;color:#fff;border:none;border-radius:6px;",
                "padding:6px 12px;cursor:pointer;font-size:13px;font-weight:600;}",
                ".btn-sec{background:var(--panel);color:var(--ink);",
                "border:1px solid var(--border);}",
                ".btn-ok{background:#15803d;}",
                ".turn-row{padding:6px 8px;border-radius:6px;margin:4px 0;",
                "display:flex;gap:8px;align-items:flex-start;font-size:13px;}",
                ".turn-row.target{background:#172554;border-left:3px solid var(--accent);}",
                ".turn-row.playing{outline:1px solid var(--warn);}",
                ".ts-btn{font-family:monospace;font-size:12px;background:#0f172a;",
                "color:var(--accent);border:1px solid #0369a1;border-radius:4px;",
                "padding:2px 6px;cursor:pointer;white-space:nowrap;}",
                ".audio-bar{position:fixed;left:0;right:0;bottom:0;z-index:30;",
                "background:var(--panel);border-top:1px solid var(--border);",
                "padding:8px 16px;display:flex;align-items:center;gap:10px;flex-wrap:wrap;}",
                ".audio-bar audio{flex:1;min-width:220px;height:34px;}",
                ".toast{font-size:13px;color:var(--ok);margin-left:auto;}",
                ".toast.err{color:var(--err);}",
                ".auto-banner{background:#14532d;border:1px solid #22c55e;",
                "border-radius:8px;padding:10px 12px;margin-bottom:12px;",
                "display:flex;align-items:center;justify-content:space-between;gap:10px;}",
                ".shortcuts{font-size:11px;color:var(--muted);}",
            ]
        )

    @classmethod
    def renderCss(cls) -> str:
        """Return complete zero-CDN CSS stylesheet for the speaker sanitizer."""
        return f"{cls._renderLayoutCss()}\n{cls._renderCardCss()}"

    @classmethod
    def _renderStateAndAudioJs(cls, api_base: str = "") -> str:
        """Return client JS state store, API helpers, and audio seek controller."""
        base_js = json.dumps(str(api_base or ""))
        return "\n".join(
            [
                f"const API_BASE = {base_js};",
                "const SPEEDS = [1.0, 1.25, 1.5, 2.0];",
                "const state = {meetings:[], roster:[], activeIdx:0, speedIdx:0,",
                "  turnCursor:0, targetTurns:[], loadedAudioKey:'', loadToken:0,",
                "  offsets:{}, seekOffsets:{}, drafts:{}};",
                "const $ = (id) => document.getElementById(id);",
                "function el(tag, cls, text) {",
                "  const n = document.createElement(tag);",
                "  if (cls) n.className = cls;",
                "  if (text !== undefined && text !== null) n.textContent = String(text);",
                "  return n;",
                "}",
                "function setToast(msg, isErr) {",
                "  const t = $('toast'); if (!t) return;",
                "  t.textContent = msg || '';",
                "  t.className = isErr ? 'toast err' : 'toast';",
                "}",
                "function getSeekOffset(mtg) {",
                "  if (!mtg) return 0;",
                "  const k = mtg.collection + '/' + mtg.item_name;",
                "  return Number(state.seekOffsets[k] || 0);",
                "}",
                "function updateOffsetBadge(mtg) {",
                "  const b = $('offset-badge'); if (!b) return;",
                "  const v = getSeekOffset(mtg);",
                "  b.textContent = 'Offset: ' + (v > 0 ? '+' : '') + v + 's';",
                "}",
                "function audioUrl(mtg, fname) {",
                "  const q = new URLSearchParams({collection: mtg.collection,",
                "    item: mtg.item_name, file: fname});",
                "  return API_BASE + '/api/audio?' + q.toString();",
                "}",
                "function loadAudioSource(mtg, turnObj, rowEl, autoPlay) {",
                "  const player = $('audio-player'); if (!player || !mtg) return;",
                "  updateOffsetBadge(mtg);",
                "  const srcFile = (turnObj && turnObj.audio_source) || mtg.audio_default || '';",
                "  state.loadToken += 1;",
                "  const tok = state.loadToken;",
                "  document.querySelectorAll('.turn-row.playing').forEach(",
                "    (r) => r.classList.remove('playing'));",
                "  if (rowEl) rowEl.classList.add('playing');",
                "  if (!srcFile) {",
                "    player.pause(); player.removeAttribute('src'); player.load();",
                "    state.loadedAudioKey = '';",
                "    $('now-playing').textContent = 'No audio';",
                "    if (autoPlay) setToast('No audio file for this meeting.', true);",
                "    return;",
                "  }",
                "  const offset = Number((turnObj && turnObj.audio_offset_sec) || 0);",
                "  const key = mtg.collection + '/' + mtg.item_name + '/' + srcFile;",
                "  const tsLabel = (turnObj && turnObj.timestamp) || '00:00';",
                "  const spkLabel = (turnObj && turnObj.speaker) || mtg.item_name;",
                "  $('now-playing').textContent = tsLabel + ' ' + spkLabel + ' (' + srcFile + ')';",
                "  const applySeek = () => {",
                "    if (tok !== state.loadToken) return;",
                "    let target = Math.max(0, offset + getSeekOffset(mtg));",
                "    if (Number.isFinite(player.duration) && player.duration > 0) {",
                "      const maxSeek = Math.max(0, player.duration - 0.5);",
                "      if (target > maxSeek) {",
                "        target = maxSeek;",
                "        setToast('Seek clamped to audio duration.', false);",
                "      }",
                "    }",
                "    player.currentTime = target;",
                "    player.playbackRate = SPEEDS[state.speedIdx];",
                "    if (autoPlay) player.play().catch(() => {});",
                "  };",
                "  if (state.loadedAudioKey !== key) {",
                "    player.pause();",
                "    state.loadedAudioKey = key;",
                "    player.src = audioUrl(mtg, srcFile);",
                "    player.addEventListener('loadedmetadata', applySeek, {once: true});",
                "    player.load();",
                "  } else { applySeek(); }",
                "}",
                "function seekAndPlay(mtg, turnObj, rowEl) {",
                "  loadAudioSource(mtg, turnObj, rowEl, true);",
                "}",
                "function cueMeetingAudio(mtg) {",
                "  if (!mtg) return;",
                "  updateOffsetBadge(mtg);",
                "  const firstHit = state.targetTurns.length ? state.targetTurns[0] : null;",
                "  loadAudioSource(mtg, firstHit ? firstHit.turn : null, firstHit ? firstHit.row : null, false);",
                "}",
            ]
        )

    @classmethod
    def _renderMeetingUiJs(cls) -> str:
        """Return client JS rendering meeting list, speaker cards, and turns."""
        return "\n".join(
            [
                "function renderSidebar() {",
                "  const list = $('meeting-list'); list.textContent = '';",
                "  $('hdr-count').textContent = state.meetings.length + ' flagged';",
                "  if (!state.meetings.length) {",
                "    list.appendChild(el('div', 'badge badge-ok', 'All speakers resolved'));",
                "    return;",
                "  }",
                "  state.meetings.forEach((m, idx) => {",
                "    const b = el('button', idx === state.activeIdx ? 'mtg-btn active' : 'mtg-btn');",
                "    b.type = 'button';",
                "    b.appendChild(el('div', '', m.item_name));",
                "    const meta = el('div', 'mtg-meta');",
                "    meta.appendChild(el('span', 'badge badge-warn',",
                "      m.unknown_speakers.length + ' unknown'));",
                "    const aLabel = m.audio_mode === 'master' ? 'original.m4a'",
                "      : (m.audio_mode === 'chunks' ? 'chunks .m4a' : 'no audio');",
                "    meta.appendChild(el('span',",
                "      m.audio_mode === 'none' ? 'badge' : 'badge badge-ok', aLabel));",
                "    b.appendChild(meta);",
                "    b.addEventListener('click', () => {",
                "      state.activeIdx = idx; state.turnCursor = 0;",
                "      renderSidebar(); renderDetail(); cueMeetingAudio(m);",
                "    });",
                "    list.appendChild(b);",
                "  });",
                "}",
                "function renderExchange(mtg, ex, wrap) {",
                "  const turns = ex.turns || [];",
                "  turns.forEach((t) => {",
                "    const row = el('div', t.is_target ? 'turn-row target' : 'turn-row');",
                "    const tsBtn = el('button', 'ts-btn', t.timestamp || '00:00');",
                "    tsBtn.type = 'button';",
                "    tsBtn.addEventListener('click', () => seekAndPlay(mtg, t, row));",
                "    row.appendChild(tsBtn);",
                "    row.appendChild(el('strong', '', (t.speaker || '') + ':'));",
                "    row.appendChild(el('span', '', t.text || ''));",
                "    if (t.is_target) state.targetTurns.push({mtg, turn: t, row});",
                "    wrap.appendChild(row);",
                "  });",
                "}",
                "function renderSpeakerCard(mtg, unk, dlId) {",
                "  const card = el('div', 'spk-card');",
                "  const hdr = el('div', 'spk-hdr');",
                "  hdr.appendChild(el('strong', '', unk.label));",
                "  hdr.appendChild(el('span', 'badge', unk.turn_count + ' turns'));",
                "  const inp = el('input', 'spk-input');",
                "  inp.type = 'text'; inp.setAttribute('list', dlId);",
                "  inp.placeholder = 'Assign confirmed speaker name...';",
                "  const dKey = mtg.item_name + '::' + unk.label;",
                "  inp.value = state.drafts[dKey] || '';",
                "  inp.addEventListener('input', () => { state.drafts[dKey] = inp.value; });",
                "  hdr.appendChild(inp);",
                "  const moreBtn = el('button', 'btn btn-sec', 'More samples');",
                "  moreBtn.type = 'button';",
                "  const exWrap = el('div', 'ex-wrap');",
                "  (unk.samples || []).forEach((ex) => renderExchange(mtg, ex, exWrap));",
                "  moreBtn.addEventListener('click', () => loadMoreSamples(mtg, unk, exWrap));",
                "  hdr.appendChild(moreBtn);",
                "  card.appendChild(hdr); card.appendChild(exWrap);",
                "  return card;",
                "}",
            ]
        )

    @classmethod
    def _renderDetailAndActionsJs(cls) -> str:
        """Return client JS for meeting detail, /api/samples, /api/apply, and keys."""
        return "\n".join(
            [
                "function renderDetail() {",
                "  const root = $('detail-root'); root.textContent = '';",
                "  state.targetTurns = [];",
                "  const mtg = state.meetings[state.activeIdx];",
                "  if (!mtg) { root.appendChild(el('p', '', 'No unresolved meetings.')); return; }",
                "  const dlId = 'roster-datalist';",
                "  const dl = el('datalist'); dl.id = dlId;",
                "  const opts = Array.from(new Set([].concat(",
                "    mtg.candidates || [], mtg.known_speakers || [], state.roster || [])));",
                "  opts.forEach((name) => {",
                "    const o = el('option'); o.value = name; dl.appendChild(o);",
                "  });",
                "  root.appendChild(dl);",
                "  const top = el('div', 'spk-hdr');",
                "  top.appendChild(el('h2', '', mtg.item_name));",
                "  const applyBtn = el('button', 'btn btn-ok', 'Apply Confirmed Speakers');",
                "  applyBtn.type = 'button';",
                "  applyBtn.addEventListener('click', () => applyMappings(mtg));",
                "  top.appendChild(applyBtn); root.appendChild(top);",
                "  if (mtg.auto_proposal && Object.keys(mtg.auto_proposal).length) {",
                "    const ban = el('div', 'auto-banner');",
                "    const desc = Object.entries(mtg.auto_proposal)",
                "      .map((kv) => kv[0] + ' -> ' + kv[1]).join(', ');",
                "    ban.appendChild(el('span', '', 'Auto-context proposal: ' + desc));",
                "    const fillBtn = el('button', 'btn', 'Fill Proposal');",
                "    fillBtn.type = 'button';",
                "    fillBtn.addEventListener('click', () => {",
                "      Object.entries(mtg.auto_proposal).forEach((kv) => {",
                "        state.drafts[mtg.item_name + '::' + kv[0]] = kv[1];",
                "      });",
                "      renderDetail();",
                "    });",
                "    ban.appendChild(fillBtn); root.appendChild(ban);",
                "  }",
                "  (mtg.unknown_speakers || []).forEach((u) => {",
                "    root.appendChild(renderSpeakerCard(mtg, u, dlId));",
                "  });",
                "}",
                "async function loadMoreSamples(mtg, unk, wrap) {",
                "  const oKey = mtg.item_name + '::' + unk.label;",
                "  const nextOff = (state.offsets[oKey] || (unk.samples || []).length);",
                "  const q = new URLSearchParams({collection: mtg.collection,",
                "    item: mtg.item_name, speaker: unk.label,",
                "    offset: String(nextOff), limit: '3'});",
                "  const r = await fetch(API_BASE + '/api/samples?' + q.toString());",
                "  const data = await r.json();",
                "  if (!r.ok) { setToast(data.error || 'Failed to load samples', true); return; }",
                "  const added = data.samples || [];",
                "  if (!added.length) { setToast('No more samples for ' + unk.label); return; }",
                "  state.offsets[oKey] = nextOff + added.length;",
                "  added.forEach((ex) => renderExchange(mtg, ex, wrap));",
                "}",
                "async function applyMappings(mtg) {",
                "  const mappings = {};",
                "  (mtg.unknown_speakers || []).forEach((u) => {",
                "    const val = (state.drafts[mtg.item_name + '::' + u.label] || '').trim();",
                "    if (val) mappings[u.label] = val;",
                "  });",
                "  if (!Object.keys(mappings).length) {",
                "    setToast('Enter at least one speaker name first.', true); return;",
                "  }",
                "  const r = await fetch(API_BASE + '/api/apply', {",
                "    method: 'POST', headers: {'Content-Type': 'application/json'},",
                "    body: JSON.stringify({collection: mtg.collection,",
                "      item: mtg.item_name, mappings})});",
                "  const data = await r.json();",
                "  if (!r.ok) { setToast(data.error || 'Apply failed', true); return; }",
                "  setToast('Applied ' + (data.turn_replacements || 0) + ' replacements.');",
                "  await loadState();",
                "}",
            ]
        )

    @classmethod
    def _renderShortcutsAndBootJs(cls) -> str:
        """Return client JS for audio shortcuts, offset trim, speed, and boot."""
        return "\n".join(
            [
                "function stepAudio(deltaSec) {",
                "  const p = $('audio-player'); if (!p) return;",
                "  p.currentTime = Math.max(0, (p.currentTime || 0) + deltaSec);",
                "}",
                "function adjustSeekOffset(deltaSec, reset) {",
                "  const mtg = state.meetings[state.activeIdx]; if (!mtg) return;",
                "  const k = mtg.collection + '/' + mtg.item_name;",
                "  const nextVal = reset ? 0 : (getSeekOffset(mtg) + deltaSec);",
                "  state.seekOffsets[k] = nextVal;",
                "  updateOffsetBadge(mtg);",
                "  setToast('Seek offset set to ' + (nextVal > 0 ? '+' : '') + nextVal + 's.');",
                "}",
                "function togglePlay() {",
                "  const p = $('audio-player'); if (!p) return;",
                "  if (p.paused) p.play().catch(() => {}); else p.pause();",
                "}",
                "function nextSample() {",
                "  if (!state.targetTurns.length) return;",
                "  const hit = state.targetTurns[state.turnCursor % state.targetTurns.length];",
                "  state.turnCursor += 1;",
                "  seekAndPlay(hit.mtg, hit.turn, hit.row);",
                "}",
                "function cycleSpeed() {",
                "  state.speedIdx = (state.speedIdx + 1) % SPEEDS.length;",
                "  const rate = SPEEDS[state.speedIdx];",
                "  const p = $('audio-player'); if (p) p.playbackRate = rate;",
                "  $('btn-speed').textContent = rate + 'x';",
                "}",
                "async function loadState() {",
                "  const r = await fetch(API_BASE + '/api/state');",
                "  const data = await r.json();",
                "  state.meetings = data.meetings || [];",
                "  state.roster = data.project_roster || [];",
                "  if (state.activeIdx >= state.meetings.length) state.activeIdx = 0;",
                "  renderSidebar(); renderDetail();",
                "  if (state.meetings.length) cueMeetingAudio(state.meetings[state.activeIdx]);",
                "}",
                "document.addEventListener('keydown', (ev) => {",
                "  const tag = (ev.target && ev.target.tagName || '').toLowerCase();",
                "  if (tag === 'input' || tag === 'textarea') return;",
                "  if (ev.code === 'Space') { ev.preventDefault(); togglePlay(); }",
                "  else if (ev.key === '[' || ev.key === 'ArrowLeft') {",
                "    ev.preventDefault(); stepAudio(-5); }",
                "  else if (ev.key === ']' || ev.key === 'ArrowRight') {",
                "    ev.preventDefault(); stepAudio(5); }",
                "  else if (ev.key === 'n' || ev.key === 'N') {",
                "    ev.preventDefault(); nextSample(); }",
                "});",
                "$('btn-play').addEventListener('click', togglePlay);",
                "$('btn-back').addEventListener('click', () => stepAudio(-5));",
                "$('btn-fwd').addEventListener('click', () => stepAudio(5));",
                "$('btn-next').addEventListener('click', nextSample);",
                "$('btn-speed').addEventListener('click', cycleSpeed);",
                "$('btn-off-dec').addEventListener('click', () => adjustSeekOffset(-5, false));",
                "$('btn-off-inc').addEventListener('click', () => adjustSeekOffset(5, false));",
                "$('btn-off-reset').addEventListener('click', () => adjustSeekOffset(0, true));",
                "loadState();",
            ]
        )

    @classmethod
    def renderClientJs(cls, api_base: str = "") -> str:
        """Return complete zero-CDN client JS for audio playback and patching."""
        return "\n".join(
            [
                "(function () {",
                "'use strict';",
                cls._renderStateAndAudioJs(api_base=api_base),
                cls._renderMeetingUiJs(),
                cls._renderDetailAndActionsJs(),
                cls._renderShortcutsAndBootJs(),
                "})();",
            ]
        )

    @classmethod
    def renderBody(
        cls, title: str = DEFAULT_TITLE, project: str = "hcip"
    ) -> str:
        """Return the HTML5 body markup for the speaker sanitizer workbench."""
        brand = cls.wrapTag(
            "div",
            cls.wrapTag("span", cls.escape(title))
            + cls.wrapTag("span", cls.escape(project), {"cls": "pill"})
            + cls.wrapTag("span", "0 flagged", {"id": "hdr-count", "cls": "pill"}),
            {"cls": "brand"},
        )
        shortcuts = cls.wrapTag(
            "div",
            "Space: Play/Pause | [ / Left: -5s | ] / Right: +5s | n: Next sample",
            {"cls": "shortcuts"},
        )
        topbar = cls.wrapTag("header", brand + shortcuts, {"cls": "topbar"})
        sidebar = cls.wrapTag(
            "aside",
            cls.wrapTag("div", "", {"id": "meeting-list"}),
            {"cls": "sidebar"},
        )
        main = cls.wrapTag(
            "main",
            cls.wrapTag("div", "Loading meetings...", {"id": "detail-root"}),
            {"cls": "main"},
        )
        shell = cls.wrapTag("div", sidebar + main, {"cls": "shell"})
        controls = "".join(
            [
                cls.wrapTag("button", "Play/Pause", {"id": "btn-play", "type": "button", "cls": "btn"}),
                cls.wrapTag("button", "-5s", {"id": "btn-back", "type": "button", "cls": "btn btn-sec"}),
                cls.wrapTag("button", "+5s", {"id": "btn-fwd", "type": "button", "cls": "btn btn-sec"}),
                cls.wrapTag("button", "Next", {"id": "btn-next", "type": "button", "cls": "btn btn-sec"}),
                cls.wrapTag("button", "1x", {"id": "btn-speed", "type": "button", "cls": "btn btn-sec"}),
                cls.wrapTag("button", "-5s Off", {"id": "btn-off-dec", "type": "button", "cls": "btn btn-sec"}),
                cls.wrapTag("span", "Offset: 0s", {"id": "offset-badge", "cls": "badge"}),
                cls.wrapTag("button", "+5s Off", {"id": "btn-off-inc", "type": "button", "cls": "btn btn-sec"}),
                cls.wrapTag("button", "0s", {"id": "btn-off-reset", "type": "button", "cls": "btn btn-sec"}),
                cls.wrapTag("audio", "", {"id": "audio-player", "controls": True, "preload": "metadata"}),
                cls.wrapTag("span", "", {"id": "now-playing", "cls": "badge"}),
                cls.wrapTag("span", "", {"id": "toast", "cls": "toast"}),
            ]
        )
        audio_bar = cls.wrapTag("footer", controls, {"cls": "audio-bar"})
        return topbar + shell + audio_bar

    @classmethod
    def renderPage(
        cls,
        title: str = DEFAULT_TITLE,
        project: str = "hcip",
        api_base: str = "",
    ) -> str:
        """Render the complete standalone zero-CDN HTML5 speaker sanitizer page."""
        head_inner = "".join(
            [
                cls.openTag("meta", {"charset": "utf-8"}),
                cls.openTag(
                    "meta",
                    {
                        "name": "viewport",
                        "content": "width=device-width, initial-scale=1",
                    },
                ),
                cls.wrapTag("title", cls.escape(title)),
                cls.wrapTag("style", cls.renderCss()),
            ]
        )
        body_inner = cls.renderBody(title=title, project=project) + cls.wrapTag(
            "script", cls.renderClientJs(api_base=api_base)
        )
        doc = cls.wrapTag(
            "html",
            cls.wrapTag("head", head_inner) + cls.wrapTag("body", body_inner),
            {"lang": "en"},
        )
        return f"{_LT}!DOCTYPE html{_GT}\n{doc}\n"
