# audiox Agent Directives

Agents modifying audiox MUST enforce these project-specific invariants:

- **Five-Subpackage Python Layout and Option 1B Style:** Partition Python
  library classes across five cohesive subpackages under
  audio/lib/python/mxy/audio/ (core, chunk, render, corpus, and live) with
  lazy PackageExports in leaf __init__.py files and zero retired top-level
  shims. Keep collaborator boundaries clean (LegacyArtifactRetirer,
  ContextAttachmentResolver, ChunkTranscriptRepairer, ChunkWavePacker,
  SpeakerContextInferrer, SpeakerInteractivePrompt, MeetingStageScanner, and
  PipelineFinalizer) and honor audio/project.json (port 7706, module_imports
  true, option_1b true, single_sut_tests true, allowed_cross_imports qs)
  verified by OrwStyleVerifier and TestMethodAnchorVerifier: use relative
  imports for same-package siblings, module-qualified imports across package
  boundaries, Option 1B camelCase methods with 1-line docstrings, and 1:1
  single-SUT TestClass suites under audio/tests/ using bounded assertTrue
  diagnostics.
- **Zero-CWD CLI Entrypoints, Injectable Seams, and Local Ports:** Anchor all
  13 scripts in audio/bin/ strictly via file paths and CLI flags without
  Path.cwd(). Keep subprocess and async seams injectable (FfmpegChunkEngine
  run_cmd/popen_cmd/waitForJob, PipelineFinalizer run_cmd, and
  RecorderMediaProber run_cmd) so offline Seatbelt unit tests run with zero
  sleep polling loops or live subprocesses. Bind the FFmpeg companion bridge to
  port 8765 and bind BorgWebServer and Metaudio Live to loopback port 7706
  (with live-serve override port 8767).
- **ES6 Library Parity and Active-JS Retirement Guard:** Keep every ES6 class
  in its own file under audio/lib/javascript/mxy/audio/ mirrored 1:1 under
  audio/tests/javascript/mxy/audio/. Sync shared helpers from
  mxy/common/chromex/ and mxy/common/markdown/ via core/bin/sync_vendor.py
  without hand-editing downstream copies. LegacyArtifactRetirer
  retireLegacyExtension MUST guard lib/javascript/mxy/core from deletion
  whenever active lib/javascript/mxy/audio/*.js modules remain unless
  force=True, never invoke requestPermission during passive init, and isolate
  per-tab state via TabSidePanelRouter and WorkerTimer.runWithTabWakeLock.
- **Symmetric Speaker-Blind Five-File Synthesis:** Enforce zero protagonist
  favoritism across all speakers. Keep Layer-A analysis.md timeless and
  spec-unbiased with 9-Kind RECORDS_JSONL extraction, emit concise zero-JSONL
  Layer-B1 executive briefs in summary.md, and emit version-stamped Layer-B
  reconciliation dossiers (Class A, B, and C discrepancies plus QA_INDEX) in
  unversioned details.md (preserving legacy actions_vN.md, details_vN.md, and
  conversation_vN.md compatibility), stitched into regular conversation.md and
  collapsible conversation.html.
- **Compaction, Truncation Sentinels, and Gitignore Hygiene:** Guard multi-turn
  packs and rollups with armTurn1OneTimePad, AUDIOX_ROLLUP_HEAD_SENTINEL, and
  AUDIOX_PACK_EOF_SENTINEL, classify restored editor prompts as
  STREAM_ABORT_EARLY, and never clobber regular conversation.md files. Keep
  secrets, bundles, caches, prompts_catalog.json, original.m4a, queue JSONs,
  SPEAKER_TRIAGE.md, speaker_resolutions.json, and FFmpeg/wave/live
  intermediates gitignored in audio/.gitignore while leaving bin/, lib/,
  tests/, docs/, web/, project.json, data/audiox_defaults.json, and
  data/chunk_prompt_templates.md tracked and unmasked.
