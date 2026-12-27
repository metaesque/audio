# audiox Changelog

## Sprint AX-HOOK-RESCALE (2026-12-17)

- **Lazy Subpackage Re-Exports (wmc.audiox.__init__):** Added PEP 562 lazy
  re-exports on wmc.audiox for ChunkTranscriptPostHook (wmc.audiox.chunk),
  CorpusLayerPostHook, and ConversationAssembler (wmc.audiox.corpus) so
  cross-project hook dispatchers resolve relocated subpackage hooks reliably.
- **Proportional Clip-Duration Timestamp Drift Rescaling
  (ChunkTimestampNormalizer):** Added MAX_DRIFT_RATIO (1.35x) and expanded
  computeShiftOffset duration slack so drifted 0-based clips (such as 32:28 on
  a 30-minute clip) still detect +start_sec shifting and proportionally rescale
  onto [0, duration_sec] before shifting idempotently.
- **Offline Timestamp Repair CLI (ChunkTranscriptPostHook and
  clean_interview_audio.py):** Added ChunkTranscriptPostHook.repairProjectTimestamps
  and the zero-CWD --repair-timestamps flag on clean_interview_audio.py to
  re-normalize existing part*_of_*.md files, re-stitch transcript.md, and
  refresh conversation.md without re-transcribing.

## v2.10.5 (2026-12-17)

- **32-Tok/Sec Multi-Chunk Wave Packing (ChunkWaveManifestBuilder):** Updated
  ChunkWaveManifestBuilder to budget .m4a chunks by duration at 32 tokens per
  second plus prompt and transcript text tokens, packing up to 5 to 6
  sequential chunks (~150 to 180 minutes, <= 380k total tokens) per pre-seeded
  corpus chat wave without premature splits and recording audio_duration_sec
  and est_wave_tokens telemetry on emitted wave descriptors.
- **Self-Healing Stale-Lock Chain Recovery (ChainLockRecoverer):** Extracted
  Option 1B ChainLockRecoverer and TestChainLockRecoverer under
  wmc.audiox.corpus and delegated stale-lock recovery from
  MeetingPipelineChainer across startPipeline, advancePipeline, and
  getPipelineStatus so stale Chain=RUNNING queues auto-recover whenever the
  referenced sprint ledger is COMPLETED, PAUSED, FAILED, CANCELLED, superseded,
  missing, or already satisfied on disk, surfacing recovery banners cleanly in
  run_meetings_pipeline.py.
- **TextTable and Live Eager-Header ProgressTable Cutover:** Refactored
  ReadinessTableFormatter (meetings-status) and SpeakerAuditor summary tables
  to render through wmc.common.log.TextTable with single trailing $ cell
  truncation instead of three-dot ellipses, and wired multi-recording chunk
  preparation, speaker audit, HTML rendering, and wave export loops across
  ChunkWaveManifestBuilder, SpeakerAuditor, and export_corpus_queue.py to emit
  live per-iteration wmc.common.log.ProgressTable rows with eager headers.

## v2.10.4 (2026-12-17)

- **Natural Clip Playback Timestamps and Deterministic Offset Shifting:**
  Extracted Option 1B ChunkTimestampNormalizer under wmc.audiox.chunk and
  updated ChunkWaveManifestBuilder and ChunkTranscriptPostHook so transcription
  prompts request natural 0-based clip playback timestamps starting at 00:00
  while Python deterministically shifts chunk-local timestamps by
  chunk_start_sec into canonical master MM:SS or HH:MM:SS timestamps (rolling
  60 minutes and above to 01:00:00 without invalid 60:00 markers), preserves
  already-shifted master timestamps idempotently, and deduplicates overlapping
  boundary turns across stitched chunks.
- **Structured Multi-Line Chunk Prompts and Descriptive Context Pack Names:**
  Added tracked zero-backtick audiox/data/chunk_prompt_templates.md and
  extracted Option 1B ChunkPromptRenderer under wmc.audiox.chunk to render
  readable multi-line chunk prompts referencing <= 20-character
  ax_ctx_<slug8>.txt context pack names (replacing opaque ax_po_*.txt pack
  filenames across ChunkWaveManifestBuilder, MeetingWavePacker, and
  BridgeWaveClient) and formatting the final 2 to 3 complete utterances of
  chunk k-1 on separate lines without mid-word character slicing or slash
  concatenation.
- **Effort-Only and Custom Model Override Escape Hatch:** Added --model
  (supporting effort-only or empty model values alongside explicit picker model
  labels) across run_meetings_pipeline.py, MeetingPipelineChainer,
  ChunkWaveManifestBuilder, MeetingWavePacker, and BridgeWaveClient to omit
  explicit model-picker switching on SPRINT manifests, batches, and
  /composer-queue payloads while preserving MED and HIGH thinking gear tags
  across initial wave staging and mid-chain wave refreshes.

## v2.10.3 (2026-12-16)

- **Venv-Pinned AudioX Makefile and Pipeline Chainer:** Updated audiox/Makefile,
  MeetingPipelineChainer.resolveWorkspacePython, run_meetings_pipeline.py, and
  resolve_speakers.py to resolve active VIRTUAL_ENV and workspace or ancestor
  .venv/bin/python3 interpreters ahead of PATH python3 and /usr/bin/python3.
- **Validated Partial-Chunk Resume and 4-Neon Transcription Routing:** Added
  ChunkWaveManifestBuilder.resolveTranscribedChunk to skip individual
  partXX_of_YY.m4a chunks whenever a validated non-empty partXX_of_YY.md
  transcript already exists on disk, preserved bold-speaker roster and 4-line
  tail carry-over across skipped parts, and stamped tier mechanical, model 4
  Neon, and gear MED onto pre-seeded chunk transcription SPRINT waves.
- **4-Neon Synthesis Wave Defaults and Frontier Tier Override:** Updated
  MeetingWavePacker and MeetingPipelineChainer so Layer-A and Layer-B meeting
  synthesis waves default to tier standard, model 4 Neon, and gear HIGH while
  supporting --tier frontier overrides in run_meetings_pipeline.py across
  initial wave planning and mid-chain wave refreshes.
- **Context-Driven Two-Person Speaker Auto-Mapper:** Added
  SpeakerAuditor.inferAutoContextItem,
  SpeakerAuditor.proposeAutoContextMappings, and --auto-context support in
  resolve_speakers.py to infer and apply unambiguous 2-person speaker mappings
  from human-attested context.md files and YYYYMMDD-HHMM-GuestName directory
  slugs while failing closed on multi-party, multi-guest, or organization
  recordings.

## v2.10.2 (2026-12-15)

- **Per-Batch M4A input_files Isolation (ChunkWaveManifestBuilder):** Updated
  ChunkWaveManifestBuilder so top-level SPRINT context_files hold only shared
  text briefings (AGENTS.md, config/prompts/profiles/gemini_web.md, and the
  rendered wave brief) while each transcription batch declares its single
  workspace-relative chunk .m4a path in input_files and preserves wave-level
  /raw-file streaming specs in raw_file_specs.
- **Multi-Wave Per-Batch Audio Regression Suite:** Added multi-wave chunk
  splitting verification in TestChunkWaveManifestBuilder confirming zero .m4a
  entries in top-level context_files and exact 1:1 per-batch input_files
  routing across 4-chunk wave boundaries.

## v2.10.1 (2026-12-15)

- **Authenticated Hodo Bridge Wave Client (BridgeWaveClient):** Extracted
  Option 1B BridgeWaveClient and TestBridgeWaveClient under wmc.audiox.corpus
  and delegated SpeakerPatcher wave staging so /composer-queue POST requests
  send X-WMC-Hodo-Client set to gemclaw-audiox alongside legacy client headers,
  resolving HTTP 403 Forbidden rejections during meetings-transcribe and
  meetings-analyze-all runs while dropping SpeakerPatcher below 680 lines.
- **Proxy-Free Loopback Transport and HTTPError Decoding:** Configured
  BridgeWaveClient.buildOpener with an empty ProxyHandler on 127.0.0.1,
  localhost, and ::1 endpoints so shell HTTP_PROXY or HTTPS_PROXY variables
  never hijack local bridge requests, and decoded 4xx and 5xx JSON or
  plain-text error payloads into descriptive RuntimeError messages.

## v2.10.0 (2026-12-15)

- **Stage-Grouped 80-Column Readiness Tables (ReadinessTableFormatter):**
  Added Option 1B ReadinessTableFormatter and TestReadinessTableFormatter
  under wmc.audiox.corpus rendering aligned <= 80-column ASCII tables grouped
  across Raw Audio Pending Transcription, Needs Speaker Sanitization,
  Transcript Ready for v2.10 Synthesis, Legacy Synthesized, and 5-File
  Complete with chunk ratios, unknown-speaker turn counts, exact next-step
  commands, and wrapped chain status footers.
- **Declarative Project Item Exclusions (AudioxProjectConfig):** Added
  exclude_items normalization plus loadExcludedItems and isItemExcluded
  helpers in AudioxProjectConfig and enforced uniform folder exclusions across
  ChunkWaveManifestBuilder, ReadinessAuditor, SpeakerAuditor, and
  MeetingWavePacker.
- **Unblocked Raw M4A Transcription Waves (MeetingPipelineChainer):**
  Decoupled raw M4A chunk transcription waves from the text-synthesis
  unknown-speaker gate via --transcribe-only in run_meetings_pipeline.py,
  deferred full-chain speaker blocking until the transcribe-to-synthesis
  boundary when raw audio is pending, and exposed the zero-variable
  meetings-transcribe Make target in audiox/Makefile.

## v2.9.0 (2026-12-14)

- **Autonomous Multi-Wave Meeting Chainer (MeetingPipelineChainer):** Added
  Option 1B MeetingPipelineChainer and MeetingWavePacker (+ 1:1 TestClasses)
  under wmc.audiox.corpus scanning hcip/data/audiox/meetings for pending raw
  chunked M4A recordings and unsynthesized transcripts, enforcing unknown
  speaker cleanliness before synthesis, and packing compaction-safe corpus
  waves (< 600 KB induced context, <= 6 batches per chat) that isolate
  unbiased Layer-A analysis.md waves from HCIP-v12-grounded Layer-B
  summary.md and details.md waves.
- **Post-Batch Hook Auto-Chat Rotation and Finalization:** Wired
  ChunkTranscriptPostHook and CorpusLayerPostHook to notify
  MeetingPipelineChainer on wave completion so Wave k+1 auto-enqueues onto
  localhost:8766 /composer-queue in a fresh chat and Wave N stitches regular
  conversation.md plus collapsible conversation.html views before triggering
  compile_corpus_indexes.py.
- **Zero-CWD Pipeline CLI and Make Targets (run_meetings_pipeline.py):** Added
  Zero-CWD audiox/bin/run_meetings_pipeline.py supporting --status, --dry-run,
  --plan-only, --stage-only, --allow-unknown-speakers, --force, and --json,
  and exposed zero-variable meetings-status and meetings-analyze-all Make
  targets in audiox/Makefile.

## v2.8.0 (2026-12-14)

- **Unknown-Speaker Auditor (SpeakerAuditor):** Added Option 1B SpeakerAuditor
  and TestSpeakerAuditor under wmc.audiox.corpus detecting unattributed
  placeholder turns across bold and plain timestamps without surname
  false-positives, computing turn and word counts, extracting 3 spaced dialogue
  exchanges with surrounding speaker context, and surfacing candidate roster
  hints from folder slugs, context.md, and context.proposed.md.
- **Atomic Speaker Patcher and Interactive CLI (SpeakerPatcher):** Added
  SpeakerPatcher, TestSpeakerPatcher, and Zero-CWD audiox/bin/resolve_speakers.py
  supporting --audit tables, interactive TTY prompting with sample paging, and
  deterministic --map Old=New rules that atomically rewrite transcript.md
  speaker labels and idempotently upsert Verified Speakers into context.md.
- **Wave Readiness Guard, Bridge Stager, and Make Targets:** Gated synthesis
  wave export in export_corpus_queue.py when queued transcripts carry unknown
  speakers (overridable via --allow-unknown-speakers), added --stage-next to
  enqueue waves onto localhost:8766 /composer-queue, and wired
  meetings-audit-speakers and meetings-sanitize-speakers in audiox/Makefile.

## v2.7.0 (2026-12-14)

- **Collection-Scoped Five-File Readiness Auditor (ReadinessAuditor):** Added
  Option 1B ReadinessAuditor and TestReadinessAuditor under wmc.audiox.corpus
  auditing strictly requested collections across five readiness stages,
  on-disk M4A vs. transcribed MD chunk counts, and conversation.md / HTML
  view ratios with zero-backtick status tables.
- **Meetings-Isolated Queue, Wave, and HTML Export (export_corpus_queue.py):**
  Scoped ChunkWaveManifestBuilder and export_corpus_queue.py so --collections
  meetings isolates queue filenames, wave sprint IDs (ax-mt-tr-wNN and
  ax-mt-sy-wNN), ConversationAssembler roots, and HTML rendering from YouTube
  collections, added --status and --html flags, and enforced read-only dry-run
  execution whenever --preflight is active.
- **Zero-Variable Meetings Make Targets:** Added meetings-status,
  meetings-preflight, meetings-transcribe-waves, meetings-synthesize-waves,
  and meetings-html to audiox/Makefile and synchronized audiox/docs/CLI.md.

## v2.6.2 (2026-11-25)

- **Unified Single-Chat Transcription and Synthesis:** Reuses the active
  transcription chat in SingleItemPipelineRunner for Step 3 synthesis whenever
  projected tokens are <= 550,000, switching thinking level from Carbon Medium
  to Carbon High in-place via GeminiDomRunner and spawning a second chat only
  on marathon capacity spillover.
- **Carbon Medium Default, Duration Anchors, and Overrun Rescaling:** Promoted
  first-party meeting Chunk Gear default to Carbon Medium ([MED]), added
  three-point start-to-midpoint-to-ceiling duration anchors to chunk prompts,
  and added monotonic timestamp-overrun rescaling (34:12 to 30:00) in
  ChunkMetadataParser.normalizeChunkTranscriptTimestamps().
- **Dedicated BOM and VENDOR_QUOTES_VS_BOM.md Action Audit:** Added Section 2
  BOM, CapEx/OpEx, Schedule, and Vendor RFQ Ramifications to PromptBuilder
  meeting actions_vN.md outputs.

## v2.6.1 (2026-11-25)

- **Single-Chat Multi-Chunk Transcription (TranscriptionSessionTracker):**
  Fixed per-chunk new-chat regression and pre-mount multi-turn DOM stalls,
  lowered short-chunk floors (12 to 32 chars), shifted 0-based Part 02+
  timestamps, and added self-healing TurnHarvestCoordinator.

## v2.6.0 (2026-11-23)

- **Collapsible HTML Conversation Compiler (ConversationHtmlRenderer):** Added
  render_conversation_html.py, staged transcript.partial.md + 1:1 chunk
  cleanup parity, lexical symlink /prepare support, and Turn-1 Turn1Pad
  verification.

## v2.5.0 (2026-11-17)

- **Symmetric Speaker-Blind Fact-Checking and Per-Tab Isolation:** Added Class
  A, B, and C discrepancy taxonomy and per-tab Side Panel state/lock scoping.

## Sprint AX-MEET-UNBLOCK (2026-12-17)

- **Auto Preflight Chunk Timestamp Repair and Clean-Subset Synthesis
  Partitioning (PipelinePreflight and MeetingPipelineChainer):** Extracted
  Option 1B wmc.audiox.corpus.PipelinePreflight and updated
  MeetingPipelineChainer and audiox/bin/run_meetings_pipeline.py to run
  idempotent proportional chunk timestamp repair automatically in preflight
  (with --no-repair-timestamps opt-out) and partition 0-unknown-speaker
  SynthReady and Legacy meetings forward into Layer-A and Layer-B v2.10 5-file
  waves immediately while rendering deferred Sanitize items in a <= 80-column
  wmc.common.log.TextTable (preserving --strict-all-speakers opt-in).
- **Single-File Speaker Triage Dossier and Batch Map Applier (SpeakerTriage and
  resolve_speakers.py):** Added Option 1B wmc.audiox.corpus.SpeakerTriage plus
  SpeakerAuditor.exportTriage, SpeakerPatcher.applyTriage, and --export-triage,
  --apply-triage, and --map-file PATH flags in resolve_speakers.py compiling
  consolidated SPEAKER_TRIAGE.md dossiers (with noise-filtered context.md
  candidates and 2 to 3 bounded dialogue excerpts per label) and editable
  speaker_resolutions.json maps with atomic patching and workspace-relative
  Output receipts, exposed via zero-variable Make targets meetings-export-triage,
  meetings-apply-triage, and meetings-repair-timestamps.
- **Top-Level Shim Retirement, Slow-Test Optimization, and single_sut_tests
  Gate:** Added AudioRecordingCleaner.retireTopLevelShims and --retire-shims
  (plus clean-top-shims and clean-top-shims-dry Make targets), rewired internal
  wmc.audiox imports to subpackages, eliminated five ~530ms HTTP server
  shutdown stalls (poll_interval=0.005) and subprocess test forks, aligned all
  audiox Python unit tests to TestMethodAnchorVerifier, and enabled
  single_sut_tests: true in audiox/project.json.

## Sprint SWEEP-AUDIOX (2026-12-18)

- **Bidirectional .gitignore Hygiene and Active-JS Guarded Retirement
  (LegacyArtifactRetirer):** Updated audiox/.gitignore and
  audiox/data/.gitignore to un-ignore declarative
  data/chunk_prompt_templates.md while ignoring original.m4a,
  meeting_pipeline_queue*.json, pipeline_queue*.json, SPEAKER_TRIAGE.md,
  speaker_resolutions.json, live/**/session_state.json, and
  data/prompts_catalog.json. Extracted LegacyArtifactRetirer from
  AudioRecordingCleaner (706L to ~585L) guarding lib/javascript/wmc/common from
  accidental deletion while active audiox/lib/javascript/wmc/audiox/*.js
  modules remain unless force=True.
- **Near-Cap Module Decomposition (8 New Option 1B Collaborators):** Decomposed
  all 8 >= 680L Python modules into focused collaborators with 1:1 single-SUT
  unit tests: LegacyArtifactRetirer (core), ContextAttachmentResolver (core),
  ChunkTranscriptRepairer (chunk), ChunkWavePacker (chunk),
  SpeakerContextInferrer (corpus), SpeakerInteractivePrompt (corpus),
  MeetingStageScanner (corpus), and PipelineFinalizer (corpus).
- **Non-Privileged Subprocess Seams, Zero Sleep Loops, and Single-SUT Parity:**
  Isolated corpus index compilation behind PipelineFinalizer.runCorpusIndexScript
  with an injectable run_cmd seam, added threading.Event waitForJob on
  FfmpegChunkEngine to eliminate time.sleep polling loops in
  TestFfmpegChunkEngine and TestAudioxBridgeHandler, replaced setTimeout(1) in
  TestSingleItemPipelineRunner.js with Promise.resolve(), and split _and_
  multi-SUT test methods in TestMetaudioLiveServer into compliant single-SUT
  test methods with zero deleted assertions.
- **Top-8 Slow-Test Hotspot Optimization:** Cached importlib CLI loads, shared
  read-only prompt and PWA fixtures in setUpClass, and injected offline FFmpeg
  seams across TestMeetingPipelineChainer, TestChunkWaveManifestBuilder,
  TestReadinessAuditor, TestAudioxBridgeHandler, TestMetaudioWebPortal,
  TestSpeakerAuditor, TestCorpusLayerPostHook, and TestSpeakerPatcher.
