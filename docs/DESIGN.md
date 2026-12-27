# audiox Architecture: Subpackages, Five-File Synthesis, and Metaudio Live

audiox automates Recorder media import, acoustic-profile FFmpeg voice leveling
and slicing, sidecar context.md speaker framing, timeless speaker-blind Layer-A
forensic analysis, version-reconciled Layer-B brief and dossier extraction,
cross-collection sentinel rollups, collapsible conversation.html compilation,
and real-time Metaudio Live Opus ingest and Warm-KV spoken co-pilot Q&A under
{project}/data/audio/.

## Subpackage Decomposition and Module Boundaries

* **mxy.audio.core (9 Classes):** Houses AudioxProjectConfig,
  ContextAttachmentResolver, AudioxWorkspacePaths, SymlinkMaintainer,
  AudioRecordingCleaner, LegacyArtifactRetirer, AudioxLayoutMigrator,
  RecorderMediaProber, and RecorderImportStager for declarative defaults,
  attachment candidate probing, lexical symlink containment, two-tier chunk
  cleanup, active-JS-guarded MV3 and top-level shim retirement, legacy layout
  migration, and SHA-256 deduplicated Recorder staging.
* **mxy.audio.chunk (9 Classes):** Houses AudioChunkPlanner,
  FfmpegChunkEngine (with threading.Event waitForJob synchronization),
  AudioxBridgeHandler, ChunkPromptRenderer, ChunkTimestampNormalizer,
  ChunkWavePacker, ChunkWaveManifestBuilder, ChunkTranscriptRepairer, and
  ChunkTranscriptPostHook for default_interview, restaurant_suppress, and
  pocket_enhance FFmpeg filter chains, multi-zone timelines, localhost HTTP
  bridge endpoints, 32-tok/sec raw-file wave packing, offline proportional
  timestamp drift repair, and mid-chunk truncation recovery.
* **mxy.audio.render (5 Classes):** Houses ConversationSectionLayout,
  ConversationMarkdownParser, ConversationHtmlTheme, ConversationDomBuilder,
  and ConversationHtmlRenderer for sanitizer-safe HTML5 shell expansion, single
  backtick stripping, timestamp jump-links, and five-pillar collapsible cards.
* **mxy.audio.corpus (21 Classes):** Houses ConversationAssembler,
  MeetingMetaBundler, RollupMarkdownRenderer, AnalysisRollupBundler,
  SummaryRollupBundler, CorpusJsonlSanitizer, CorpusLayerPostHook,
  ReadinessAuditor, ReadinessTableFormatter, SpeakerAuditor,
  SpeakerContextInferrer, SpeakerInteractivePrompt, SpeakerPatcher,
  SpeakerTriage, BridgeWaveClient, ChainLockRecoverer, MeetingStageScanner,
  MeetingWavePacker, PipelinePreflight, PipelineFinalizer (with injectable
  run_cmd index compilation seam), and MeetingPipelineChainer for
  reader-priority conversation.md stitching, 9-Kind RECORDS_JSONL and QA_INDEX
  sanitization, epoch rotation, 2-person context inference, 1-file speaker
  triage, preflight timestamp repair, clean-subset partitioning, and multi-wave
  chaining.
* **mxy.audio.live (5 Classes):** Houses LiveTranscriptAppender,
  LiveAsrNormalizer, MetaudioLiveServer, WarmKvVoiceCopilot, and
  MetaudioWebPortal for monotonic diarized live turns, RFC 7230 chunked Opus
  and Omi BLE ingest, SHA-256 prefix-pinned Q&A, and BorgWebServer RBAC on
  assigned project port 7706.

## Core Design Principles

1. **Symmetric Speaker-Blind Epistemic Rigor and BOM/RFQ Reconciliation:**
   Evaluates statements by Wade Holst, Todd Holst, family members, CPAs,
   counsel, officials, vendors, and external speakers with identical rigor,
   separating timeless forensic fact-checking and 9-Kind RECORDS_JSONL in
   analysis.md from zero-JSONL executive briefs in summary.md and Class (A),
   (B), and (C) discrepancy classification plus VENDOR_QUOTES_VS_BOM.md
   reconciliation in details.md (and legacy details_vN.md or actions_vN.md).
2. **Preflight Chunk Timestamp Repair and Clean-Subset Partitioning:**
   PipelinePreflight runs idempotent proportional chunk timestamp repair
   automatically during MeetingPipelineChainer preflight (opt-out via
   --no-repair-timestamps) and partitions 0-unknown-speaker SynthReady and
   Legacy items forward into Layer-A and Layer-B v2.10 5-file synthesis waves
   immediately while reporting deferred Sanitize items via a <= 80-column
   mxy.core.log.TextTable (preserving --strict-all-speakers opt-in).
3. **Consolidated Single-File Speaker Triage Workflow:** SpeakerTriage compiles
   one {audiox_root}/{collection}/SPEAKER_TRIAGE.md dossier (turn counts,
   first/last timestamps, noise-filtered context.md participant candidates, and
   2 to 3 bounded dialogue excerpts per unknown label) paired with an editable
   speaker_resolutions.json map that preserves prior confirmed names on
   re-export and atomically patches all confirmed meetings via
   resolve_speakers.py --apply-triage or --map-file PATH.
4. **Unified Single-Chat Pipeline and Deterministic Offline Test Seams:**
   Runs multi-chunk transcription (4 Neon Medium) and synthesis (4 Neon High)
   inside bounded waves, shifts 0-based relative timestamps on Part 02+, queues
   continuation batches on mid-chunk truncation, and stitches transcript.md
   atomically once 100% of parts pass verification. Production subprocesses and
   async workers expose injectable seams (FfmpegChunkEngine waitForJob,
   PipelineFinalizer run_cmd) so Seatbelt unit suites execute deterministically
   with zero sleep polling loops.
5. **Hardware-Aligned Live Opus Ingest and Warm-KV Spoken Co-Pilot:**
   Exposes 1-tap HTTP wrist triggers for Pixel Watch while streaming sustained
   Opus frames from a Pixel 10 PWA or Nordic BLE Omi Pendant into
   MetaudioLiveServer and LiveTranscriptAppender, and pins project primers and
   living specs into WarmKvVoiceCopilot mounted on BorgWebServer port 7706.

## Tracked vs. Ignored Filesystem Boundary

* **Tracked Source, Web PWA, Templates, Tests, and Governance Docs:** Version
  control tracks project.json (with module_imports, option_1b, and
  single_sut_tests enabled), Makefile, .gitignore, data/.gitignore,
  data/audiox_defaults.json, data/chunk_prompt_templates.md, bin/,
  lib/python/mxy/audio/ (five subpackages plus lazy subpackage re-exports in
  __init__.py with zero retired top-level shims), lib/javascript/mxy/audio/,
  web/, tests/, and docs/.
* **Ignored Secrets, Bundles, Caches, and Scratch Intermediates:**
  audio/.gitignore and audio/data/.gitignore exclude .env*, *.pem, *.key,
  *secret*.json, *credentials*.json, .DS_Store, *.bak, *.tmp, *.done,
  *.quarantined, *.partial*, __pycache__/, node_modules/, audio_bundle*.txt,
  data/prompts_catalog.json, original.m4a, recorder_rough.txt,
  import_receipt.json, part*_of_*.m4a, part*_of_*.md, progress.json,
  segments.csv, _raw_seg_*.m4a, normalized_master.m4a, sprint_waves/,
  corpus_*_queue*.json, meeting_pipeline_queue*.json, pipeline_queue*.json,
  SPEAKER_TRIAGE.md, speaker_resolutions.json, _legacy_archive/,
  live/**/chunks/, and live/**/session_state.json.
* **Regenerable Runtime Speaker Triage Artifacts:** Consolidated
  {audiox_root}/{collection}/SPEAKER_TRIAGE.md and speaker_resolutions.json
  files are generated at runtime inside domain project data/audiox/ collection
  directories (outside the audiox engine package) and are idempotently
  refreshed by make -C audiox meetings-export-triage.
* **Promoted Durable Corpus Artifacts:** Finalizing a live session or chunk
  wave promotes clean, monotonic transcript.md and item_meta.json files into
  standard {project}/data/audio/{collection}/ item folders ready for 5-file
  Layer-A and Layer-B synthesis without orphan staging files.

## Evaluated Options and Why Rejected or Superseded

* **Flat 22-File Top-Level Python Package (Superseded in CLEAN-AUDIOX):**
  Keeping all Python classes flat under mxy.audio exceeded the 12-class flat
  ceiling and coupled FFmpeg, HTML rendering, rollup bundling, and live Borg
  servers; partitioning into five cohesive subpackages restored deep-module
  boundaries while preserving backward compatibility.
* **Monolithic HTML Renderer and Near-Cap Pipeline Modules (Superseded in
  CLEAN-AUDIOX and SWEEP-AUDIOX):** Single-file monoliths approached the
  750-line ceiling; extracting ConversationMarkdownParser,
  ConversationHtmlTheme, ConversationDomBuilder, RollupMarkdownRenderer,
  CorpusJsonlSanitizer, LiveAsrNormalizer, LegacyArtifactRetirer,
  ContextAttachmentResolver, ChunkTranscriptRepairer, ChunkWavePacker,
  SpeakerContextInferrer, SpeakerInteractivePrompt, MeetingStageScanner, and
  PipelineFinalizer kept every class well below the 750-line cap.
* **Unconditional Vendored Common JS Deletion in retireLegacyExtension
  (Superseded in SWEEP-AUDIOX):** Deleting lib/javascript/mxy/core while
  active audio/lib/javascript/mxy/audio/*.js modules and Node tests remain
  would break ES6 imports; LegacyArtifactRetirer guards synced common JS
  automatically unless force=True is passed.
* **Standalone Root Chrome MV3 Extension Packaging (Superseded):** Maintaining
  a separate audio/ext/ Chrome extension and root manifest.json duplicated
  GemX and BorgWebServer PWA workflows; LegacyArtifactRetirer removes retired
  root MV3 packaging while preserving reusable ES6 pipeline modules and tests.
* **Version-Suffixed summary_vN.md and Symlink-Only conversation.md
  (Superseded):** Emitting summary_vN.md duplicated timeless forensic digests
  on every spec bump and symlinking conversation.md risked clobbering writes;
  the 5-file architecture separates timeless analysis.md, zero-JSONL
  summary.md, and unversioned details.md (rotating prior epochs into
  _legacy_archive/) and writes regular-file conversation.md in under 50 ms.
