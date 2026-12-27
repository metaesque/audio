/** Zero-CDN Pixel 10 Opus streamer, Pixel Watch trigger client, and spoken co-pilot UI. */

const TOKEN_STORAGE_KEY = "wmc_metaudio_bearer_token";
const POLL_INTERVAL_MS = 2500;

const state = {
  activeSessionId: null,
  chunkSeq: 0,
  isStreamingMic: false,
  mediaRecorder: null,
  mediaStream: null,
  wakeLock: null,
  pollTimer: null,
  magicToken: "",
  audioUrl: null,
};

/** Resolves a required DOM element by ID. */
export function el(id) {
  return document.getElementById(id);
}

/** Extracts URL token parameters and hydrates persisted Bearer auth state. */
export function hydrateAuthFromLocation() {
  const params = new URLSearchParams(window.location.search || "");
  const urlBearer = params.get("token") || "";
  if (urlBearer) {
    localStorage.setItem(TOKEN_STORAGE_KEY, urlBearer.trim());
  }
  state.magicToken = (params.get("magic_token") || "").trim();
  const saved = localStorage.getItem(TOKEN_STORAGE_KEY) || "";
  const input = el("tokenInput");
  if (input && saved) {
    input.value = saved;
  }
}

/** Builds HTTP headers including Bearer token when configured. */
export function buildAuthHeaders(extraHeaders = {}) {
  const hdrs = Object.assign({}, extraHeaders);
  const saved = (localStorage.getItem(TOKEN_STORAGE_KEY) || "").trim();
  if (saved && !hdrs.Authorization) {
    hdrs.Authorization = "Bearer " + saved;
  }
  return hdrs;
}

/** Appends magic_token query parameter when operating via Magic Link. */
export function withAuthQuery(path) {
  if (!state.magicToken) {
    return path;
  }
  const sep = path.indexOf("?") >= 0 ? "&" : "?";
  return path + sep + "magic_token=" + encodeURIComponent(state.magicToken);
}

/** Executes an authenticated JSON or binary fetch against /api/live endpoints. */
export async function callLiveApi(path, opts = {}) {
  const method = opts.method || "GET";
  const headers = buildAuthHeaders(opts.headers || {});
  let body = opts.body;
  if (body && !(body instanceof Blob) && !(body instanceof ArrayBuffer) && typeof body === "object") {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  const resp = await fetch(withAuthQuery(path), { method, headers, body });
  const text = await resp.text();
  let parsed = {};
  try {
    parsed = text ? JSON.parse(text) : {};
  } catch (_err) {
    parsed = { error: text };
  }
  if (!resp.ok) {
    throw new Error(parsed.error || ("HTTP " + resp.status));
  }
  return parsed;
}

/** Updates status text and live indicator dot in the header. */
export function setStatusBanner(message, badgeLabel = null) {
  const line = el("statusLine");
  if (line) {
    line.textContent = message;
  }
  const badge = el("statusBadge");
  if (badge && badgeLabel !== null) {
    badge.textContent = badgeLabel;
  }
  const dot = el("liveDot");
  if (dot) {
    dot.className = "dot " + (
      state.isStreamingMic ? "recording" : (state.activeSessionId ? "active" : "idle")
    );
  }
}

/** Renders active session transcript tail and bookmark chips. */
export function renderLiveSnapshot(payload) {
  state.activeSessionId = payload.active_id || null;
  const session = payload.session || null;
  const st = session && session.state ? session.state : null;
  if (st && typeof st.seq === "number" && st.seq > state.chunkSeq) {
    state.chunkSeq = st.seq;
  }

  const badgeText = state.isStreamingMic
    ? "MIC LIVE"
    : (state.activeSessionId ? ("ACTIVE: " + state.activeSessionId) : "IDLE");
  setStatusBanner(
    state.activeSessionId
      ? ("Session " + state.activeSessionId + " (" + (st ? st.turns : 0) + " turns)")
      : "No active live session. Tap Start Session to begin.",
    badgeText
  );

  const txBox = el("transcriptBox");
  if (txBox) {
    txBox.textContent = session && session.tail ? session.tail : "No active session.";
    txBox.scrollTop = txBox.scrollHeight;
  }

  const marksBar = el("marksBar");
  if (marksBar) {
    marksBar.textContent = "";
    const marks = session && Array.isArray(session.marks) ? session.marks : [];
    for (const mark of marks.slice(-8)) {
      const chip = document.createElement("span");
      chip.className = "mark-chip";
      chip.textContent = (mark.ts || "") + " " + (mark.label || "Bookmark");
      marksBar.appendChild(chip);
    }
  }
}

/** Polls /api/live/status and updates the recorder surface. */
export async function refreshLiveStatus() {
  try {
    const status = await callLiveApi("/api/live/status");
    renderLiveSnapshot(status);
  } catch (err) {
    setStatusBanner("Status sync error: " + err.message, "AUTH / OFFLINE");
  }
}

/** Parses comma-separated speaker hints from the input field. */
export function readSpeakerHints() {
  const raw = el("speakersInput") ? el("speakersInput").value : "";
  return raw
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

/** Starts or resumes a live session on the compute node. */
export async function startLiveSession() {
  const slugVal = el("slugInput") ? el("slugInput").value.trim() : "field-sync";
  const speakers = readSpeakerHints();
  const res = await callLiveApi("/api/live/start", {
    method: "POST",
    body: { slug: slugVal || "field-sync", title: slugVal || "Field Sync", speakers },
  });
  state.activeSessionId = res.active_id || (res.state && res.state.id) || null;
  state.chunkSeq = (res.state && res.state.seq) || 0;
  await refreshLiveStatus();
  return state.activeSessionId;
}

/** Selects the preferred Opus MediaRecorder MIME type supported by the browser. */
export function pickSupportedAudioMime() {
  const candidates = [
    "audio/webm;codecs=opus",
    "audio/ogg;codecs=opus",
    "audio/webm",
    "audio/mp4",
  ];
  if (typeof MediaRecorder === "undefined" || !MediaRecorder.isTypeSupported) {
    return "";
  }
  for (const mime of candidates) {
    if (MediaRecorder.isTypeSupported(mime)) {
      return mime;
    }
  }
  return "";
}

/** Acquires or releases a Pixel 10 screen wake lock during active mic streaming. */
export async function syncScreenWakeLock(enable) {
  try {
    if (enable && navigator.wakeLock && !state.wakeLock) {
      state.wakeLock = await navigator.wakeLock.request("screen");
    } else if (!enable && state.wakeLock) {
      await state.wakeLock.release();
      state.wakeLock = null;
    }
  } catch (_err) {
    state.wakeLock = null;
  }
}

/** Uploads a single recorded Opus Blob slice to /api/live/chunk. */
export async function uploadAudioSlice(blob, mimeType) {
  if (!blob || blob.size === 0) {
    return;
  }
  state.chunkSeq += 1;
  const seq = state.chunkSeq;
  const sidQuery = state.activeSessionId
    ? ("&session_id=" + encodeURIComponent(state.activeSessionId))
    : "";
  const url = "/api/live/chunk?seq=" + seq + sidQuery;
  try {
    await callLiveApi(url, {
      method: "POST",
      headers: { "Content-Type": mimeType || blob.type || "audio/webm;codecs=opus" },
      body: blob,
    });
    await refreshLiveStatus();
  } catch (err) {
    setStatusBanner("Chunk #" + seq + " upload failed: " + err.message, "NET RETRY");
  }
}

/** Toggles Pixel 10 MediaRecorder Opus streaming on or off. */
export async function toggleMicStream() {
  const micBtn = el("btnMic");
  if (state.isStreamingMic) {
    await stopMicStreamOnly();
    if (micBtn) {
      micBtn.textContent = "Stream Mic";
    }
    await refreshLiveStatus();
    return;
  }
  if (!state.activeSessionId) {
    await startLiveSession();
  }
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 },
  });
  const mimeType = pickSupportedAudioMime();
  const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
  const sliceMs = Math.max(1000, parseInt((el("sliceMsInput") && el("sliceMsInput").value) || "3000", 10));

  recorder.ondataavailable = (ev) => {
    if (ev.data && ev.data.size > 0) {
      uploadAudioSlice(ev.data, recorder.mimeType || mimeType);
    }
  };
  recorder.start(sliceMs);
  state.mediaStream = stream;
  state.mediaRecorder = recorder;
  state.isStreamingMic = true;
  await syncScreenWakeLock(true);
  if (micBtn) {
    micBtn.textContent = "Pause Mic";
  }
  setStatusBanner("Streaming Opus slices every " + sliceMs + " ms.", "MIC LIVE");
}

/** Stops local MediaRecorder tracks and releases the screen wake lock. */
export async function stopMicStreamOnly() {
  if (state.mediaRecorder && state.mediaRecorder.state !== "inactive") {
    state.mediaRecorder.stop();
  }
  if (state.mediaStream) {
    for (const track of state.mediaStream.getTracks()) {
      track.stop();
    }
  }
  state.mediaRecorder = null;
  state.mediaStream = null;
  state.isStreamingMic = false;
  await syncScreenWakeLock(false);
}

/** Stops local mic capture if active and finalizes the session into meetings/. */
export async function stopAndFinalizeSession() {
  await stopMicStreamOnly();
  const micBtn = el("btnMic");
  if (micBtn) {
    micBtn.textContent = "Stream Mic";
  }
  const res = await callLiveApi("/api/live/stop", {
    method: "POST",
    body: { session_id: state.activeSessionId, finalize: true, collection: "meetings" },
  });
  state.activeSessionId = null;
  state.chunkSeq = 0;
  setStatusBanner("Finalized session " + (res.id || "") + " to meetings.", "FINALIZED");
  await refreshLiveStatus();
}

/** Sends a 1-tap wrist or mobile bookmark to /api/live/bookmark. */
export async function sendBookmark() {
  const noteInput = el("bookmarkInput");
  const label = noteInput && noteInput.value.trim() ? noteInput.value.trim() : "Wrist Bookmark";
  await callLiveApi("/api/live/bookmark", {
    method: "POST",
    body: { session_id: state.activeSessionId, label },
  });
  if (noteInput) {
    noteInput.value = "";
  }
  setStatusBanner("Recorded bookmark: " + label, null);
  await refreshLiveStatus();
}

/** Decodes base64 TTS audio into an object URL and plays it on the audio element. */
export function playBase64Tts(base64Audio, mimeType) {
  const player = el("ttsPlayer");
  if (!player || !base64Audio) {
    return;
  }
  const binStr = atob(base64Audio);
  const bytes = new Uint8Array(binStr.length);
  for (let i = 0; i < binStr.length; i += 1) {
    bytes[i] = binStr.charCodeAt(i);
  }
  if (state.audioUrl) {
    URL.revokeObjectURL(state.audioUrl);
  }
  const blob = new Blob([bytes], { type: mimeType || "audio/wav" });
  state.audioUrl = URL.createObjectURL(blob);
  player.src = state.audioUrl;
  player.play().catch(() => {});
}

/** Dispatches a spoken co-pilot query to /api/live/ask and plays returned TTS audio. */
export async function askVoiceCopilot() {
  const input = el("askInput");
  const ansBox = el("copilotAnswer");
  const question = input ? input.value.trim() : "";
  if (!question) {
    setStatusBanner("Enter a co-pilot question first.", null);
    return;
  }
  if (ansBox) {
    ansBox.textContent = "Querying Warm-KV co-pilot...";
  }
  const res = await callLiveApi("/api/live/ask", {
    method: "POST",
    body: { question, session_id: state.activeSessionId, include_tts: true },
  });
  if (ansBox) {
    ansBox.textContent = res.answer || "(empty answer)";
  }
  if (res.tts_audio_base64) {
    playBase64Tts(res.tts_audio_base64, res.tts_mime_type);
  }
}

/** Binds button listeners and starts periodic live transcript tail polling. */
export function initMetaudioApp() {
  hydrateAuthFromLocation();
  const bind = (id, fn) => {
    const node = el(id);
    if (node) {
      node.addEventListener("click", () => {
        Promise.resolve(fn()).catch((err) => setStatusBanner("Error: " + err.message, "ERROR"));
      });
    }
  };
  bind("btnStart", startLiveSession);
  bind("btnMic", toggleMicStream);
  bind("btnBookmark", sendBookmark);
  bind("btnStop", stopAndFinalizeSession);
  bind("btnAsk", askVoiceCopilot);
  bind("btnRefresh", refreshLiveStatus);
  bind("btnSaveToken", () => {
    const val = el("tokenInput") ? el("tokenInput").value.trim() : "";
    localStorage.setItem(TOKEN_STORAGE_KEY, val);
    setStatusBanner("Saved Bearer token locally.", null);
    return refreshLiveStatus();
  });

  const askIn = el("askInput");
  if (askIn) {
    askIn.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        Promise.resolve(askVoiceCopilot()).catch((err) => setStatusBanner("Error: " + err.message, "ERROR"));
      }
    });
  }

  refreshLiveStatus();
  state.pollTimer = window.setInterval(refreshLiveStatus, POLL_INTERVAL_MS);
}

if (typeof document !== "undefined") {
  initMetaudioApp();
}
