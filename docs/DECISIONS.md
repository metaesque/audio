# audiox Architectural Decision Records

## ADR-001: Pixel Watch 1-Tap Trigger vs. Continuous Wrist Capture

* **Context and Battery Physics:** Continuous microphone capture plus Wi-Fi or
  LTE streaming wakelocks draw 70 to 110 mA on a 300 to 420 mAh Pixel Watch,
  exhausting wrist battery in 3 to 5 hours during full-day field work. By
  contrast, a Pixel 10 (~4700 mAh, 12+ hours) or Nordic nRF52/nRF53 BLE Omi
  Pendant (12 to 14 hours) sustains all-day Opus capture effortlessly.
* **Evaluated Options:**
  1. Continuous Wear OS background audio recorder streaming directly from the
     Pixel Watch microphone over Wi-Fi/LTE.
  2. Split-role architecture: Pixel Watch executes sub-second stateless HTTP
     POST triggers (/api/live/start, /api/live/stop, /api/live/bookmark,
     /api/live/ask) while sustained Opus audio flows from the Pixel 10 zero-CDN
     PWA or Omi BLE webhook over Tailscale to local compute nodes.
* **Decision and Rationale:** Adopt Option 2. Reject Option 1 because wrist
  thermal and battery limits guarantee mid-afternoon capture loss. Option 2
  delivers instant 1-tap wrist ergonomics alongside 12+ hour battery endurance
  and sub-1.5-second local Whisper/Parakeet ASR latency.

## ADR-002: Crash-Safe Atomic Transcript Appends and Monotonic Clamping

* **Context:** Field mobile connections over cellular and Tailscale experience
  transient packet retries, overlapping VAD windows, and abrupt power loss.
* **Evaluated Options:**
  1. Keep live transcripts in RAM until /api/live/stop and flush once at end
     of meeting.
  2. Append raw lines directly via open(..., 'a') without sequence tracking or
     timestamp monotonicity guards.
  3. Persist raw chunks first under live/{session}/chunks/, track sequence IDs
     in atomic session_state.json, clamp regressed segment timestamps to the
     highest recorded second, and rewrite transcript.md via AtomicFileWriter.
* **Decision and Rationale:** Adopt Option 3 in LiveTranscriptAppender and
  MetaudioLiveServer. Reject Option 1 due to total data loss on process crash
  and inability to feed live co-pilot queries. Reject Option 2 because torn
  writes, retried packets, and drifted chunk offsets corrupt downstream
  ChunkMetadataParser and AudioRecordingCleaner invariants.

## ADR-003: Byte-Stable Prefix Pinning for Warm-KV Spoken Co-Pilot

* **Context:** Injecting live transcript deltas ahead of 50 to 150 KB of
  domain specs invalidates LLM KV-cache prefixes on every spoken question,
  adding multi-second time-to-first-token latency on local compute nodes.
* **Evaluated Options:**
  1. Concatenate live transcript turns at the top of the system prompt.
  2. Pin a deterministic, byte-identical system message built from the charter,
     primerAttachment, versioned specs, and dossiers (verified via SHA-256
     prefix_hash), placing bookmarks, live transcript tail, and the operator
     question strictly in the trailing user turn.
* **Decision and Rationale:** Adopt Option 2 in WarmKvVoiceCopilot. Reject
  Option 1 because prefix churn defeats KV caching across vLLM, SGLang,
  llama.cpp, OpenAI, and Gemini endpoints.

## ADR-004: Read-Only BorgWebServer Composition and Tracked/Ignored Split

* **Context:** Metaudio Live requires authenticated static PWA hosting, RBAC
  artifact/action endpoints, and clean git status during active recording.
* **Decision and Rationale:** Compose wmc.common.web.BorgWebServer,
  OidcAndMagicLinkAuth, RolePolicyEngine, and BlobStoreAdapter strictly via
  public APIs inside MetaudioWebPortal on port 8767 (avoiding port 8765
  AudioxBridgeHandler and port 8766 hodo-serve), and enforce audiox/.gitignore
  so raw live chunk buffers and staging files never pollute git history.
