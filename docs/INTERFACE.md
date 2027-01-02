# audio Project Interface Index

Auto-generated interface index. Attach alongside CLI scripts or WORKSPACE_INTERFACE.md
so AI collaborators can pinpoint exact class files before requesting source.

## 1. CLI Entrypoints (bin/)

- See audio/docs/CLI.md and WORKSPACE_CLI.md for CLI flags, subcommands, and Make targets.
- Entrypoints (15): audio.py, audio_live.py, bundle_analysis.py, bundle_meeting_metas.py, bundle_summaries.py, clean_interview_audio.py, diarize_youtube.py, export_corpus_queue.py, import_recordings.py, migrate_audio_layout.py, prep_interview_audio.py, render_conversation_html.py, resolve_speakers.py, reversion_audio.py, run_meetings_pipeline.py

## 2. Python Library Classes (lib/python/mxy/)

### audio/lib/python/mxy/audio/chunk/AudioChunkPlanner.py (559 lines, 22,431 bytes | Test: OK (audio/tests/python/mxy/audio/chunk/TestAudioChunkPlanner.py))

- Summary: Deterministic audio chunk planner and multi-zone FFmpeg filter builder.
- Class AudioChunkPlanner - Computes chunk plans, profile timelines, and FFmpeg filter graphs.
  - buildAfChain(cls, profile: str = PROFILE_DEFAULT_INTERVIEW) -> str - Build complete single-zone FFmpeg -af chain for profile.
  - resolveProfileTimeline(cls, profile: Optional[str] = PROFILE_AUTO, switch_profiles: Optional[Sequence[str]] = None, context_text: str = '', context_path: Optional[Path] = None) -> Dict[str, Any] - Resolve base profile, context.md hints, and timeline switches.
  - resolveChunkFilterSpec(cls, start_s: float, end_s: float, timeline: Optional[Sequence[Tuple[float, str]]] = None, relative_trim: bool = True) -> Dict[str, Any] - Build single-zone -af or multi-zone -filter_complex for chunk.
  - chunkSecondsFromMinutes(cls, chunk_mins: Optional[float] = None, profile: str = PROFILE_DEFAULT_INTERVIEW) -> float - Convert chunk_mins (or profile default) to bounded seconds.
  - formatHhmmss(cls, seconds: float) -> str - Format seconds as zero-padded 00h00m00s.
  - formatCumulativeMmss(cls, seconds: float) -> str - Format seconds as cumulative [MM:SS] from master start.
  - formatPartChunkFilename(part_num: int, total_parts: int, start_hhmmss: str, end_hhmmss: str) -> str - Return canonical partXX_of_NN_00h00m00s_to_00h30m00s.m4a name.
  - buildChunkMetadata(cls, part_num: int, total_parts: int, start_s: float, end_s: float, size_bytes: int = 0, timeline: Optional[Sequence[Tuple[float, str]]] = None) -> Dict[str, Any] - Build chunk metadata dict for progress.json and wave manifests.
  - buildPlannedChunks(cls, total_sec: float, chunk_sec: float, overlap: float = 0.0, timeline: Optional[Sequence[Tuple[float, str]]] = None) -> List[Dict[str, Any]] - Build planned chunk metadata list across total_sec.

### audio/lib/python/mxy/audio/chunk/AudioxBridgeHandler.py (575 lines, 21,684 bytes | Test: OK (audio/tests/python/mxy/audio/chunk/TestAudioxBridgeHandler.py))

- Summary: Sandboxed localhost HTTP companion bridge for FFmpeg, symlinks, and rollups.
- WMC Imports: mxy.audio (core)
- Class AudioxBridgeHandler(BaseHTTPRequestHandler) - Serves /ping, /status, /project-context, /list-rollups, and /prepare.
  - createServer(cls, audio_root: Path, engine: FfmpegChunkEngine, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, projects_root: Optional[Path] = None) -> ThreadingHTTPServer - Instantiate a ThreadingHTTPServer bound to audio_root and engine.
  - log_message(self, format: str, *args: Any) -> None - Suppress noisy per-poll HTTP access logs on stderr.
  - isAllowedOrigin(cls, origin: Optional[str]) -> bool - Return True if Origin header is absent or matches allowed origins.
  - do_OPTIONS(self) -> None - Handle CORS preflight OPTIONS requests from trusted origins.
  - do_GET(self) -> None - Serve /ping, /status, /project-context, and /list-rollups endpoints.
  - do_POST(self) -> None - Serve /prepare (async FFmpeg chunking) and /sync-symlinks.

### audio/lib/python/mxy/audio/chunk/ChunkPromptRenderer.py (491 lines, 19,162 bytes | Test: OK (audio/tests/python/mxy/audio/chunk/TestChunkPromptRenderer.py))

- Summary: Structured chunk transcription prompt renderer, pack namer, and model resolver.
- WMC Imports: mxy.core (workspace)
- Class ChunkPromptRenderer - Renders multi-line [00:00] chunk prompts and ax_ctx_<slug8>.txt names.
  - formatContextPackName(cls, raw_label: str, wave_num: Optional[int] = None) -> str - Format a deterministic <=20-char ax_ctx_<slug8>.txt pack filename.
  - normalizeModelOption(cls, model: Optional[str], default_model: str = '4 Neon') -> str - Return default when None, '' on effort-only, or explicit model label.
  - normalizeGearOption(cls, gear: Optional[str], default_gear: str = 'MED') -> str - Normalize optional transcription gear to LOW, MED, or HIGH.
  - formatSlashHeader(cls, model: Optional[str], gear: str = 'MED') -> str - Format column-0 line-1 slash header like '/neon med' or ''.
  - computeClipCheckpoints(cls, start_sec: float, end_sec: float, duration_sec: Optional[float] = None) -> List[str] - Compute 5 natural 0-based clip playback checkpoints from [00:00].
  - extractProperNounHints(cls, rough_text: str, max_terms: int = MAX_PROPER_NOUN_HINTS) -> List[str] - Extract deduplicated capitalized proper-noun hints from rough text.
  - cleanUtteranceLine(cls, raw_line: str) -> str - Clean bold speaker markup and backticks from one utterance line.
  - extractPreviousCarry(cls, prev_md_path: Optional[Path], max_lines: int = CARRY_LINE_COUNT) -> Dict[str, Any] - Extract established speaker roster and trailing lines from part k-1.
  - selectCarryUtterances(cls, tail_lines: Sequence[str], max_utterances: int = MAX_CARRY_UTTERANCES, max_total_chars: int = 720) -> List[str] - Select final 2-3 complete utterances without mid-word slicing.
  - loadTemplateSection(cls, section_title: str, projects_root: Optional[Path] = None) -> str - Load one ATX section from audio/data/chunk_prompt_templates.md.
  - formatScheduleSection(cls, chunks: Sequence[Mapping[str, Any]], rest_flags: Mapping[int, bool], carries: Mapping[int, Mapping[str, Any]]) -> List[str] - Format per-chunk clip playback checkpoints and clean carry lines.
  - renderWaveBrief(cls, item_name: str, context_text: str, vocab_list: Sequence[str], primer_text: str, noun_hints: Sequence[str], schedule_lines: Sequence[str], any_restaurant: bool = False, context_pack_name: str = '', projects_root: Optional[Path] = None) -> str - Render zero-backtick wave brief referencing context_pack_name.
  - buildChunkPrompt(cls, chunk_meta: Mapping[str, Any], target_md_rel: str, restaurant_active: bool = False, prev_carry: Optional[Mapping[str, Any]] = None, context_pack_name: str = 'ax_ctx_context.txt', gear: str = 'MED', projects_root: Optional[Path] = None, model: Optional[str] = '4 Neon') -> str - Render structured multi-line [00:00] chunk batch prompt.

### audio/lib/python/mxy/audio/chunk/ChunkTimestampNormalizer.py (481 lines, 18,845 bytes | Test: OK (audio/tests/python/mxy/audio/chunk/TestChunkTimestampNormalizer.py))

- Summary: Deterministic chunk timestamp shifter, HH:MM:SS formatter, and overlap deduper.
- Class ChunkTimestampNormalizer - Shifts 0-based clip timestamps to master time and deduplicates overlaps.
  - parseSeconds(cls, raw_ts: str) -> Optional[int] - Parse MM:SS, MMM:SS, or HH:MM:SS into non-negative integer seconds.
  - formatTimestamp(cls, seconds: float) -> str - Format seconds into canonical [MM:SS] (<3600s) or [HH:MM:SS] (>=3600s).
  - formatClipTimestamp(cls, seconds: float) -> str - Format 0-based clip-local playback seconds as [MM:SS] or [HH:MM:SS].
  - canonicalizeSpeaker(cls, raw_speaker: str, roster: Sequence[str] = ()) -> str - Canonicalize speaker label against nomenclature rules and roster.
  - cleanPayload(cls, raw_text: str) -> str - Strip outer Markdown fences, telemetry lines, and inline backticks.
  - resolveBounds(cls, chunk_desc: Optional[Mapping[str, Any]]) -> Tuple[int, Optional[int]] - Resolve (start_sec, end_sec) preferring verified duration_sec.
  - computeShiftOffset(cls, cleaned_text: str, start_sec: int, end_sec: Optional[Any] = None, min_floor_sec: int = 0) -> int - Return +start_sec for 0-based clip timestamps or 0 when already master.
  - normalizeMarkdown(cls, markdown_text: str, chunk_desc: Optional[Mapping[str, Any]] = None, roster: Optional[Sequence[str]] = None, min_floor_sec: int = 0) -> Dict[str, Any] - Shift clip timestamps to master [MM:SS]/[HH:MM:SS] and normalize turns.
  - dialogueFingerprint(cls, line: str) -> str - Compute lowercase alphanumeric utterance fingerprint without timestamp.
  - relocalizeTailLines(cls, tail_lines: Sequence[str], start_sec: int, max_lines: int = 3, max_chars: int = 240) -> List[str] - Convert master tail utterances back to whole clip-local [MM:SS] lines.
  - mergeContinuation(cls, base_text: str, cont_text: str, chunk_desc: Optional[Mapping[str, Any]] = None, roster: Optional[Sequence[str]] = None) -> Dict[str, Any] - Normalize and merge a continuation transcript onto base_text cleanly.
  - dedupeSegments(cls, segments: Sequence[str], window_lines: int = OVERLAP_WINDOW_LINES) -> List[str] - Deduplicate overlapping boundary turns across adjacent chunk segments.

### audio/lib/python/mxy/audio/chunk/ChunkTranscriptPostHook.py (720 lines, 30,870 bytes | Test: OK (audio/tests/python/mxy/audio/chunk/TestChunkTranscriptPostHook.py))

- Summary: Post-batch transcribe_chunk normalizer, truncation recovery, and stitcher.
- WMC Imports: mxy.audio (corpus), mxy.core (workspace), mxy.audio (core)
- Class ChunkTranscriptPostHook - Normalizes chunk transcripts, queues continuations, and stitches output.
  - parseTimestampSeconds(cls, raw_ts: str) -> Optional[int] - Parse MM:SS, MMM:SS, or HH:MM:SS into non-negative integer seconds.
  - parseChunkDescriptor(cls, item_dir: Path, md_filename: str, run_cmd: Optional[Callable[..., Any]] = None) -> Optional[Dict[str, Any]] - Parse part index, total parts, continuation index, and time bounds.
  - collectSpeakerRoster(cls, item_dir: Path, upto_part: int) -> List[str] - Collect established speaker names from context.md and prior parts.
  - normalizeChunkMarkdown(cls, markdown_text: str, chunk_desc: Optional[Mapping[str, Any]] = None, roster: Optional[Sequence[str]] = None, min_floor_sec: int = 0) -> Dict[str, Any] - Normalize clip-relative or cumulative timestamps and speaker labels.
  - mergeContinuationLines(cls, base_text: str, cont_text: str, chunk_desc: Optional[Mapping[str, Any]] = None, roster: Optional[Sequence[str]] = None) -> Dict[str, Any] - Normalize and merge a continuation payload onto base_text cleanly.
  - isChunkTruncated(cls, norm_info: Mapping[str, Any], chunk_desc: Optional[Mapping[str, Any]]) -> bool - Return True when normalized chunk ends early before verified end_sec.
  - buildContinuationUpdate(cls, projects_root: Path, item_dir: Path, base_md: Path, chunk_desc: Mapping[str, Any], norm_info: Mapping[str, Any], next_cont_idx: int, batch_id: str = '', model: Optional[str] = '4 Neon', gear: str = 'MED') -> Dict[str, Any] - Build SPRINT_UPDATE insert_next batch with clip-local timestamps.
  - stitchCompleteTranscript(cls, projects_root: Path, item_dir: Path, total_parts: int) -> Tuple[Optional[str], int] - Atomically stitch part01..partNN files and promote provenance.
  - runHook(cls, projects_root: Path, body: Mapping[str, Any], resolved_targets: Optional[Sequence[Tuple[str, Path]]] = None) -> Dict[str, Any] - Execute transcribe_chunk normalization, truncation, and stitching.
  - repairProjectTimestamps(cls, projects_root: Path, project_name: str = 'hcip', collections: Optional[Sequence[str]] = None, item_paths: Optional[Sequence[str | Path]] = None, dry_run: bool = False) -> Dict[str, Any] - Re-normalize part*_of_*.md timestamps and re-stitch transcript.md offline.
  - registerWithDispatcher(cls, dispatcher_cls: Any) -> str - Register ChunkTranscriptPostHook on CorpusPostBatchHookDispatcher.

### audio/lib/python/mxy/audio/chunk/ChunkTranscriptRepairer.py (418 lines, 17,324 bytes | Test: OK (audio/tests/python/mxy/audio/chunk/TestChunkTranscriptRepairer.py))

- Summary: Multi-part chunk transcript stitcher and offline timestamp repairer.
- WMC Imports: mxy.audio (corpus), mxy.core (workspace)
- Class ChunkTranscriptRepairer - Stitches completed chunk parts and repairs drifted timestamps offline.
  - stitchCompleteTranscript(cls, projects_root: Path, item_dir: Path, total_parts: int) -> Tuple[Optional[str], int] - Atomically stitch and overlap-dedupe part01..partNN files.
  - assembleConversationIfEligible(cls, projects_root: Path, item_dirs: Sequence[Path]) -> List[str] - Refresh conversation.md when transcript.md and syntheses coexist.
  - discoverRepairItemDirs(cls, root: Path, project_name: str, collections: Optional[Sequence[str]] = None, item_paths: Optional[Sequence[str | Path]] = None) -> List[Path] - Discover item dirs with part*_of_*.md or transcript.md + original.m4a.
  - repairItemDir(cls, root: Path, item_dir: Path, dry_run: bool = False, run_cmd: Optional[Callable[..., Any]] = None, use_acoustic: bool = True) -> Dict[str, Any] - Re-normalize part files or standalone transcript.md for one item.
  - repairProjectTimestamps(cls, projects_root: Path, project_name: str = 'hcip', collections: Optional[Sequence[str]] = None, item_paths: Optional[Sequence[str | Path]] = None, dry_run: bool = False, run_cmd: Optional[Callable[..., Any]] = None, use_acoustic: bool = True) -> Dict[str, Any] - Re-normalize part*_of_*.md and standalone transcript.md timestamps.

### audio/lib/python/mxy/audio/chunk/ChunkWaveManifestBuilder.py (604 lines, 25,653 bytes | Test: OK (audio/tests/python/mxy/audio/chunk/TestChunkWaveManifestBuilder.py))

- Summary: Auto-profile FFmpeg chunk preparer and transcribe_chunk wave builder.
- WMC Imports: mxy.audio (core), mxy.core (log, workspace)
- Class ChunkWaveManifestBuilder - Prepares profile='auto' chunks and emits transcribe_chunk SPRINT waves.
  - __init__(self, paths: Optional[core.AudioxWorkspacePaths] = None, engine: Optional[FfmpegChunkEngine] = None) -> None - Bind AudioxWorkspacePaths and injectable FfmpegChunkEngine.
  - buildRawFileSpec(cls, file_path: Path, rel_path: str, base_url: str = '') -> Dict[str, Any] - Build streaming GET /raw-file attachment metadata for one chunk.
  - discoverPendingItems(self, project_name: str = 'hcip', collections: Optional[Sequence[str]] = None) -> List[Path] - Return sorted item dirs having original.m4a without transcript.md.
  - ensureItemChunks(self, item_dir: Path, force_rechunk: bool = False, dry_run: bool = False) -> Dict[str, Any] - Ensure profile='auto' .m4a chunks exist for item_dir/original.m4a.
  - isRestaurantActive(cls, chunk_meta: Mapping[str, Any], profile_plan: Optional[Mapping[str, Any]] = None) -> bool - Return True when restaurant_suppress covers any slice of chunk.
  - computeCheckpoints(cls, start_sec: float, end_sec: float, duration_sec: Optional[float] = None) -> List[str] - Compute 5 natural 0-based clip playback checkpoints from [00:00].
  - extractProperNounHints(cls, rough_text: str, max_terms: int = MAX_PROPER_NOUN_HINTS) -> List[str] - Extract deduplicated capitalized proper-noun hints from rough text.
  - resolveTranscribedChunk(cls, item_dir: Path, chunk_meta: Mapping[str, Any]) -> Optional[Path] - Return validated on-disk partXX_of_YY.md path if complete, else None.
  - extractPreviousChunkCarry(cls, prev_md_path: Optional[Path]) -> Dict[str, Any] - Extract established speaker roster and trailing 4 lines from k-1.
  - renderWaveBrief(self, project_name: str, item_dir: Path, chunks: Sequence[Mapping[str, Any]], profile_plan: Mapping[str, Any], context_pack_name: str = '') -> str - Render zero-backtick wave brief from chunk_prompt_templates.md.
  - buildChunkBatchPrompt(cls, chunk_meta: Mapping[str, Any], target_md_rel: str, restaurant_active: bool = False, prev_carry: Optional[Mapping[str, Any]] = None, projects_root: Optional[Path] = None, context_pack_name: str = 'ax_ctx_context.txt', gear: str = DEFAULT_GEAR, model: Optional[str] = DEFAULT_MODEL) -> str - Build structured multi-line chunk batch prompt via ChunkPromptRenderer.
  - buildSprintWaves(self, project_name: str = 'hcip', collections: Optional[Sequence[str]] = None, prep_only: bool = False, force_rechunk: bool = False, dry_run: bool = False, model: Optional[str] = None, progress_stream: Optional[TextIO] = None, json_mode: bool = False, gear: Optional[str] = None) -> Dict[str, Any] - Prepare auto-profile chunks and emit pre-seeded transcribe waves.

### audio/lib/python/mxy/audio/chunk/ChunkWavePacker.py (316 lines, 12,043 bytes | Test: OK (audio/tests/python/mxy/audio/chunk/TestChunkWavePacker.py))

- Summary: 32-tok/sec chunk wave budgeter, raw-file spec builder, and manifest writer.
- WMC Imports: mxy.core (workspace)
- Class ChunkWavePacker - Packs chunk lists into <=6-batch, <=380k-token corpus SPRINT waves.
  - buildRawFileSpec(cls, file_path: Path, rel_path: str, base_url: str = '') -> Dict[str, Any] - Build streaming GET /raw-file attachment metadata for one chunk.
  - chunkDurationSec(cls, chunk_meta: Mapping[str, Any]) -> float - Return chunk duration in seconds from verified metadata or span.
  - partitionWaveChunks(cls, chunks: Sequence[Mapping[str, Any]]) -> List[Tuple[List[Mapping[str, Any]], float, int]] - Pack up to 6 sequential chunks within the 380k token wave budget.
  - buildWaveSprintDict(cls, builder: Any, project_name: str, item_dir: Path, wave_num: int, wave_chunks: Sequence[Mapping[str, Any]], all_chunks: Sequence[Mapping[str, Any]], brief_rel: str, sprint_prefix: str = 'ax-tr', pack_name: str = '', model: Optional[str] = None, gear: Optional[str] = None) -> Tuple[Dict[str, Any], List[Dict[str, Any]]] - Build one corpus SPRINT manifest dict and raw-file attachment list.
  - emitItemWaves(cls, builder: Any, project_name: str, ax_root: Path, item_dir: Path, item_dir_rel: str, untranscribed: Sequence[Mapping[str, Any]], all_chunks: Sequence[Mapping[str, Any]], profile_plan: Mapping[str, Any], start_wave_idx: int, dry_run: bool, outputs: List[str], scope_slug: str = '', sprint_prefix: str = 'ax-tr', model: Optional[str] = None, gear: Optional[str] = None) -> List[Dict[str, Any]] - Write bounded <=6-chunk, <=380k-token wave brief and SPRINT files.

### audio/lib/python/mxy/audio/chunk/FfmpegChunkEngine.py (729 lines, 29,553 bytes | Test: OK (audio/tests/python/mxy/audio/chunk/TestFfmpegChunkEngine.py))

- Summary: FFmpeg broadcast voice leveler, exact-second slicer, and progress tracker.
- WMC Imports: mxy.core (workspace)
- Class FfmpegChunkEngine - Executes ffprobe/ffmpeg chunking pipelines and tracks job progress.
  - __init__(self, planner: Optional[AudioChunkPlanner] = None, run_cmd: Optional[Callable[..., subprocess.CompletedProcess]] = None, popen_cmd: Optional[Callable[..., Any]] = None, emit_stdout: bool = True) -> None - Initialize engine with optional injectable subprocess runners.
  - getJobStatus(self, job_key: str, resolved_dir: Optional[Path] = None) -> Optional[Dict[str, Any]] - Return latest in-memory progress dict for resolved_dir or job_key.
  - waitForJob(self, job_key: str, timeout: float = 5.0, resolved_dir: Optional[Path] = None) -> Optional[Dict[str, Any]] - Wait for an in-flight async prepare job event and return status.
  - getDurationSeconds(self, input_path: Path) -> float - Probe audio file duration in seconds via ffprobe.
  - probeChunkDuration(self, chunk_path: Path, fallback_sec: Optional[float] = None) -> Tuple[float, str] - Probe chunk .m4a duration via ffprobe with filename-span fallback.
  - ensureChunkDurations(self, item_dir: Path, chunks: Sequence[Dict[str, Any]], persist: bool = True) -> List[Dict[str, Any]] - Populate missing duration_sec on chunks and optionally update cache.
  - writeProgress(self, out_dir: Path, job_key: str, phase: str, percent: float, current_chunk: int, total_chunks: int, chunks: Optional[List[Dict[str, Any]]] = None, message: str = '', error: Optional[str] = None, job_id: str = '', started_at: Optional[float] = None, profile_meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any] - Update job state, write progress.json atomically, and emit JSON.
  - runFfmpegWithProgress(self, cmd: List[str], total_sec: float, chunk_sec: float, total_chunks: int, out_dir: Path, job_key: str, phase: str, planned_chunks: List[Dict[str, Any]], pct_start: float, pct_span: float, job_id: str = '', started_at: Optional[float] = None, fixed_chunk_index: Optional[int] = None) -> None - Stream ffmpeg -progress pipe:1 while draining stderr concurrently.
  - processAudioFile(self, in_path: Path, chunk_mins: Optional[float] = None, overlap_secs: float = AudioChunkPlanner.DEFAULT_OVERLAP_DURATION_SECS, job_id: str = '', started_at: Optional[float] = None, profile: str = AudioChunkPlanner.PROFILE_AUTO, switch_profiles: Optional[Sequence[str]] = None) -> Dict[str, Any] - Filter, level, and slice in_path into canonical partXX_of_NN chunks.
  - queueAsyncPrepare(self, target_path: Path, chunk_mins: Optional[float] = None, overlap_secs: float = AudioChunkPlanner.DEFAULT_OVERLAP_DURATION_SECS, profile: str = AudioChunkPlanner.PROFILE_AUTO, switch_profiles: Optional[Sequence[str]] = None) -> Dict[str, Any] - Validate profile, deduplicate active dir jobs, and spawn worker.

### audio/lib/python/mxy/audio/chunk/TimestampCalibrator.py (693 lines, 27,532 bytes | Test: OK (audio/tests/python/mxy/audio/chunk/TestTimestampCalibrator.py))

- Summary: FFprobe chunk-boundary and acoustic speech-onset timestamp calibrator.
- WMC Imports: mxy.core (workspace)
- Class TimestampCalibrator - Anchors transcript timestamps to ffprobe durations and speech windows.
  - __init__(self, run_cmd: Optional[Callable[..., subprocess.CompletedProcess]] = None, use_acoustic: bool = True) -> None - Initialize calibrator with injectable subprocess runner.
  - probeMediaMeta(self, media_path: Path, fallback_sec: Optional[float] = None) -> Dict[str, Any] - Probe media duration and PTS start offset via ffprobe with fallback.
  - detectSpeechWindows(self, media_path: Path, duration_sec: Optional[float] = None, noise_db: float = DEFAULT_NOISE_DB, min_silence_sec: float = DEFAULT_MIN_SILENCE_SECS) -> List[Tuple[float, float]] - Detect active speech intervals by inverting ffmpeg silencedetect.
  - buildChunkTimeline(self, item_dir: Path, descriptors: Optional[Sequence[Mapping[str, Any]]] = None) -> Dict[str, Any] - Anchor chunk bounds to probed durations, overlaps, and original.m4a.
  - calibratePartMarkdown(self, markdown_text: str, chunk_bounds: Mapping[str, Any], speech_windows: Optional[Sequence[Tuple[float, float]]] = None) -> Dict[str, Any] - Calibrate one chunk part markdown against true chunk boundaries.
  - calibrateTranscriptMarkdown(self, markdown_text: str, master_duration_sec: float, speech_windows: Optional[Sequence[Tuple[float, float]]] = None) -> Dict[str, Any] - Calibrate standalone transcript.md against original.m4a duration.
  - alignItemDir(self, projects_root: Path, item_dir: Path, dry_run: bool = False, use_acoustic: Optional[bool] = None) -> Dict[str, Any] - Calibrate part files or standalone transcript.md inside item_dir.
  - discoverAudioSources(cls, item_dir: Path) -> Dict[str, Any] - Discover original.m4a or canonical chunk .m4a files with cached spans.

### audio/lib/python/mxy/audio/chunk/YtAudioChunkSlicer.py (458 lines, 17,652 bytes | Test: OK (audio/tests/python/mxy/audio/chunk/TestYtAudioChunkSlicer.py))

- Summary: Auto-cleaned yt-dlp scratch audio downloader and ffprobe PTS chunk slicer.
- WMC Imports: mxy.core (workspace)
- Class YtAudioChunkSlicer - Downloads YouTube audio to temp scratch and slices PTS-probed chunks.
  - __init__(self, run_cmd: Optional[Callable[..., subprocess.CompletedProcess]] = None, which_fn: Optional[Callable[[str], Optional[str]]] = None, local_source_resolver: Optional[LocalSourceResolver] = None, scratch_parent: Optional[Path] = None, python_exe: Optional[str] = None) -> None - Initialize slicer with injectable subprocess and scratch seams.
  - extractVideoId(cls, video_id_or_url: str) -> str - Extract 11-character YouTube video ID from a bare ID or URL.
  - buildYoutubeUrl(cls, video_id_or_url: str) -> str - Normalize a bare 11-char video_id or watch URL safely.
  - resolveYtDlpCommand(self) -> List[str] - Resolve yt-dlp binary path or fall back to python -m yt_dlp.
  - probePtsMeta(self, media_path: Path, fallback_duration_sec: float = 0.0, fallback_pts_sec: float = 0.0) -> Dict[str, Any] - Probe audio stream duration and start_time PTS offset via ffprobe.
  - downloadToScratch(self, video_id_or_url: str, scratch_dir: Path) -> Dict[str, Any] - Download audio-only stream and metadata JSON into scratch_dir.
  - sliceScratchAudio(self, source_audio: Path, item_dir: Path, chunk_mins: Optional[float] = None, fallback_duration_sec: float = 0.0) -> Dict[str, Any] - Slice source_audio into item_dir chunks with exact ffprobe PTS.
  - writeProgressManifest(cls, item_dir: Path, chunks: Sequence[Mapping[str, Any]], video_id: str = '', master_duration_sec: float = 0.0, master_pts_offset_sec: float = 0.0, acoustic_profile: str = 'default_interview') -> Path - Persist progress.json with PTS offsets for downstream wave builders.
  - extractAndSlice(self, video_id_or_url: str, item_dir: Path, chunk_mins: Optional[float] = None, dry_run: bool = False) -> Dict[str, Any] - Download YouTube audio into auto-cleaned scratch and slice chunks.

### audio/lib/python/mxy/audio/cli/CorpusCommands.py (90 lines, 3,357 bytes | Test: OK (audio/tests/python/mxy/audio/cli/TestCorpusCommands.py))

- Summary: Category command handler for corpus|co audio CLI workflows.
- Class CorpusCommands - Dispatch corpus|co subcommands to in-process audio/bin scripts.
  - __init__(self, invoker: Optional[ScriptInvoker] = None, err: Optional[TextIO] = None) -> None - Initialize corpus handler with an injectable ScriptInvoker.
  - subcommands(cls) -> Tuple[Tuple[str, str], ...] - Return (label, description) rows for dnd-style help rendering.
  - aliases(cls) -> Tuple[str, ...] - Return category name and short alias tokens.
  - flatVerbs(cls) -> Tuple[str, ...] - Return supported flat subcommand and alias tokens.
  - dispatch(self, subcmd: str, argv: Sequence[str] = ()) -> int - Route a corpus subcommand and arguments to its target script.

### audio/lib/python/mxy/audio/cli/MediaCommands.py (133 lines, 4,570 bytes | Test: OK (audio/tests/python/mxy/audio/cli/TestMediaCommands.py))

- Summary: Category command handler for media|md audio CLI workflows.
- Class MediaCommands - Dispatch media|md subcommands to in-process audio/bin scripts.
  - __init__(self, invoker: Optional[ScriptInvoker] = None, err: Optional[TextIO] = None) -> None - Initialize media handler with an injectable ScriptInvoker.
  - subcommands(cls) -> Tuple[Tuple[str, str], ...] - Return (label, description) rows for dnd-style help rendering.
  - aliases(cls) -> Tuple[str, ...] - Return category name and short alias tokens.
  - flatVerbs(cls) -> Tuple[str, ...] - Return supported flat subcommand and alias tokens.
  - dispatch(self, subcmd: str, argv: Sequence[str] = ()) -> int - Route a media subcommand and arguments to its target script.

### audio/lib/python/mxy/audio/cli/MeetingsCommands.py (157 lines, 6,043 bytes | Test: OK (audio/tests/python/mxy/audio/cli/TestMeetingsCommands.py))

- Summary: Category command handler for meetings|mt audio CLI workflows.
- Class MeetingsCommands - Dispatch meetings|mt subcommands to in-process audio/bin scripts.
  - __init__(self, invoker: Optional[ScriptInvoker] = None, err: Optional[TextIO] = None) -> None - Initialize meetings handler with an injectable ScriptInvoker.
  - subcommands(cls) -> Tuple[Tuple[str, str], ...] - Return (label, description) rows for dnd-style help rendering.
  - aliases(cls) -> Tuple[str, ...] - Return category name and short alias tokens.
  - flatVerbs(cls) -> Tuple[str, ...] - Return supported flat subcommand and alias tokens.
  - dispatch(self, subcmd: str, argv: Sequence[str] = ()) -> int - Route a meetings subcommand and arguments to its target script.

### audio/lib/python/mxy/audio/cli/Router.py (155 lines, 6,451 bytes | Test: OK (audio/tests/python/mxy/audio/cli/TestRouter.py))

- Summary: Top-level categorized CLI router and dnd-style help formatter for maudio.
- Class Router - Route maudio CLI arguments and render dnd-style help output.
  - __init__(self, invoker: Optional[ScriptInvoker] = None, exe_path: Optional[Path | str] = None, out: Optional[TextIO] = None, err: Optional[TextIO] = None, input_fn: Optional[InputFn] = None) -> None - Initialize router with category handlers and injectable I/O seams.
  - formatRow(cls, indent: int, label: str, desc: str) -> str - Format a single dnd-style help row with description at column 28.
  - renderHelpsh(self, exe_path: Optional[Path | str] = None) -> str - Render full dnd-style help text with column-28 aligned descriptions.
  - renderCategoryHelp(self, category: str) -> str - Render dnd-style help for a single category and its subcommands.
  - dispatch(self, argv: Sequence[str]) -> int - Dispatch CLI arguments to help, REPL, category, or flat command.

### audio/lib/python/mxy/audio/cli/ScriptInvoker.py (98 lines, 3,866 bytes | Test: OK (audio/tests/python/mxy/audio/cli/TestScriptInvoker.py))

- Summary: In-process loader and invoker for audio/bin/*.py compatibility scripts.
- Class ScriptInvoker - Resolve, cache, and execute audio/bin/*.py entrypoints in-process.
  - __init__(self, bin_dir: Optional[Path] = None, invoker_fn: Optional[InvokerFn] = None, err: Optional[TextIO] = None) -> None - Initialize invoker anchored to audio/bin/ with optional test seam.
  - binDir(self) -> Path - Return resolved audio/bin directory path.
  - resolveScriptPath(self, script_name: str) -> Path - Resolve a script filename safely inside audio/bin/.
  - loadModule(self, script_name: str) -> types.ModuleType - Load and cache a script module by filename via importlib.
  - invoke(self, script_name: str, argv: Sequence[str] = ()) -> int - Execute target script in-process and normalize SystemExit to int.

### audio/lib/python/mxy/audio/cli/ServerCommands.py (65 lines, 2,374 bytes | Test: OK (audio/tests/python/mxy/audio/cli/TestServerCommands.py))

- Summary: Category command handler for server|sv audio CLI workflows.
- Class ServerCommands - Dispatch server|sv subcommands to in-process audio/bin scripts.
  - __init__(self, invoker: Optional[ScriptInvoker] = None, err: Optional[TextIO] = None) -> None - Initialize server handler with an injectable ScriptInvoker.
  - subcommands(cls) -> Tuple[Tuple[str, str], ...] - Return (label, description) rows for dnd-style help rendering.
  - aliases(cls) -> Tuple[str, ...] - Return category name and short alias tokens.
  - flatVerbs(cls) -> Tuple[str, ...] - Return supported flat subcommand and alias tokens.
  - dispatch(self, subcmd: str, argv: Sequence[str] = ()) -> int - Route a server subcommand and arguments to its target script.

### audio/lib/python/mxy/audio/cli/ShellRepl.py (96 lines, 3,496 bytes | Test: OK (audio/tests/python/mxy/audio/cli/TestShellRepl.py))

- Summary: Interactive REPL loop for the categorized maudio CLI.
- Class ShellRepl - Read-eval-print loop dispatching maudio commands in-process.
  - __init__(self, dispatch_fn: DispatchFn, prompt: str = 'maudio> ', out: Optional[TextIO] = None, err: Optional[TextIO] = None, input_fn: Optional[InputFn] = None) -> None - Initialize REPL with dispatch callback and injectable I/O seams.
  - parseLine(self, raw_line: str) -> List[str] - Tokenize a single REPL line, ignoring blanks and # comments.
  - executeLine(self, raw_line: str) -> Tuple[bool, int] - Execute one REPL line; return (keep_running, exit_code).
  - run(self, lines: Optional[Iterable[str]] = None) -> int - Run interactive or scripted REPL loop, returning 0 on exit/EOF.

### audio/lib/python/mxy/audio/core/AudioRecordingCleaner.py (594 lines, 22,460 bytes | Test: OK (audio/tests/python/mxy/audio/core/TestAudioRecordingCleaner.py))

- Summary: Two-tier invariant-gated cleaner and symlink syncer for audiox items.
- Class AudioRecordingCleaner - Purges regenerable intermediates across audio and transcript folders.
  - isPartialFilename(filename: str) -> bool - Return True if filename is an incomplete .partial staging file.
  - isProtectedFilename(cls, filename: str) -> bool - Return True if filename is a permanent source or synthesis file.
  - isRemovableIntermediate(cls, filename: str) -> bool - Return True if filename is a regenerable chunk or scratch file.
  - inspectRecordingDir(cls, rec_dir: Path) -> Dict[str, Any] - Evaluate two-tier completion invariants across 5-file and _vN dirs.
  - cleanRecordingDir(cls, rec_dir: Path, dry_run: bool = False) -> Dict[str, Any] - Clean removable intermediates in rec_dir and sync item symlink.
  - discoverRecordingDirs(cls, inputs: Sequence[str | Path]) -> List[Path] - Discover unique candidate item directories across input roots.
  - cleanTargets(cls, inputs: Sequence[str | Path], dry_run: bool = False) -> Dict[str, Any] - Inspect and clean discovered item folders and sync rollup links.
  - retireLegacyExtension(cls, audiox_project_root: Path, dry_run: bool = False, force: bool = False) -> Dict[str, Any] - Remove retired MV3 ext/, manifests, and unreferenced common JS.
  - retireTopLevelShims(cls, audiox_project_root: Path, dry_run: bool = False) -> Dict[str, Any] - Remove retired top-level mxy.audio shims, shim tests, and *.bak.

### audio/lib/python/mxy/audio/core/AudioxLayoutMigrator.py (657 lines, 29,368 bytes | Test: OK (audio/tests/python/mxy/audio/core/TestAudioxLayoutMigrator.py))

- Summary: Idempotent layout migrator and synthesis reversioner for data/audiox.
- WMC Imports: mxy.core (workspace)
- Class AudioxLayoutMigrator - Migrates data/{audio,youtube} trees and reversions _v<N> syntheses.
  - slugifyTitle(cls, raw_title: str, max_len: int = MAX_TITLE_SLUG_LEN) -> str - Convert video title into a compact lowercase underscore slug.
  - deriveYoutubeFolderName(cls, yyyymmdd: str, video_id: str, title: str) -> str - Return canonical <YYYYmmdd>-<ytcode>-<title_slug> folder name.
  - splitCombinedSynthesisText(cls, combined_syn: str) -> Tuple[str, str] - Split a combined synthesis block into (summary_md, actions_md).
  - splitYoutubeMarkdown(cls, raw_md: str) -> Tuple[str, Optional[str], Optional[str]] - Split a legacy YouTube .md file into transcript, summary, actions.
  - buildDefaultHcipProjectConfig(cls, legacy_ctx: Optional[Dict[str, Any]] = None) -> Dict[str, Any] - Build canonical hcip/data/audio/audiox_project.json config.
  - reversionSyntheses(cls, audiox_root: Path, from_version: int = 10, to_version: int = 9, dry_run: bool = True, overwrite: bool = False, resplit_stubs: bool = True) -> Dict[str, Any] - Rename *_v<from>.* files under audiox_root to *_v<to>.* and sync.
  - migrateProject(cls, paths: AudioxWorkspacePaths, project_name: str = 'hcip', version: Optional[int] = None, dry_run: bool = True, keep_legacy_youtube: bool = False) -> Dict[str, Any] - Migrate <project>/data/{audio,youtube} into <project>/data/audio/.

### audio/lib/python/mxy/audio/core/AudioxProjectConfig.py (407 lines, 15,659 bytes | Test: OK (audio/tests/python/mxy/audio/core/TestAudioxProjectConfig.py))

- Summary: Declarative engine defaults, version detector, and context resolver.
- WMC Imports: mxy.core (workspace)
- Class AudioxProjectConfig - Loads audiox configs, detects versions, and resolves context files.
  - loadEngineDefaults(cls, paths: Optional[Any] = None) -> Dict[str, Any] - Load audiox_defaults.json with in-place mtime cache and fallback.
  - normalizeAttachmentSpec(cls, raw_entry: Any) -> Optional[Dict[str, Any]] - Normalize a string or mapping contextAttachment into candidates.
  - loadProjectConfig(cls, paths: Any, project_name: Optional[str] = None, audio_root: Optional[Path] = None) -> Dict[str, Any] - Load and normalize audiox_project.json for project_name.
  - extractVersionInt(cls, metadata: Any) -> Optional[int] - Extract positive integer major version from a manifest mapping.
  - detectProjectVersion(cls, paths: Any, project_name: Optional[str] = None, default_ver: Optional[int] = None) -> int - Detect active integer version from manifests or _v<N> files.
  - hydratePattern(pattern: str, version: int, project_name: str = '') -> str - Substitute {VER} and {PROJECT} placeholders inside pattern.
  - toSafeUploadName(rel_path: str) -> str - Convert a relative path into a Gemini-safe upload filename.
  - resolveContextAttachments(cls, paths: Any, project_name: Optional[str] = None, target_version: Optional[int] = None, audio_root: Optional[Path] = None, primer_only: bool = False) -> Dict[str, Any] - Resolve primer and versioned or living context files for project.
  - loadExcludedItems(cls, paths: Any, project_name: Optional[str] = None, audio_root: Optional[Path] = None) -> Tuple[str, ...] - Return normalized excluded item slugs from project configuration.
  - isItemExcluded(cls, item_name: str, excluded_items: Sequence[str] = (), collection: str = '') -> bool - Return True when item_name or collection/item_name is excluded.

### audio/lib/python/mxy/audio/core/AudioxWorkspacePaths.py (245 lines, 10,689 bytes | Test: OK (audio/tests/python/mxy/audio/core/TestAudioxWorkspacePaths.py))

- Summary: Zero-CWD workspace path resolver and sandbox guard for mxy.audio.
- WMC Imports: mxy.core (workspace)
- Class AudioxWorkspacePaths(workspace.BaseWorkspacePaths) - Resolves audiox engine paths and project data/audiox trees.
  - __init__(self, projects_root: Optional[Path] = None, domain_project: Optional[str] = None, explicit_audio_root: Optional[str | Path] = None) -> None - Initialize workspace roots anchored via __file__ and defaults.
  - resolveLexicalContainedPath(base_root: Path, rel_str: str) -> Optional[Path] - Validate parent containment while keeping leaf symlinks lexical.
  - domainDataDir(self, project_name: Optional[str] = None) -> Path - Return <domain_project>/data directory.
  - defaultAudioxRoot(self, project_name: Optional[str] = None) -> Path - Return canonical <domain_project>/data/audio root or override.
  - legacyAudioRoot(self, project_name: Optional[str] = None) -> Path - Return pre-v2.0 <domain_project>/data/audio directory.
  - legacyYoutubeRoot(self, project_name: Optional[str] = None) -> Path - Return pre-v2.0 <domain_project>/data/youtube directory.
  - defaultAudioRoot(self, project_name: Optional[str] = None) -> Path - Return active audiox root, falling back to legacy data/audio.
  - meetingsCollectionDir(self, project_name: Optional[str] = None) -> Path - Return <domain_project>/data/audio/meetings or legacy fallback.
  - collectionDir(self, collection: str, project_name: Optional[str] = None) -> Path - Return <domain_project>/data/audio/<collection> directory.
  - liveSessionsDir(self, project_name: Optional[str] = None) -> Path - Return <domain_project>/data/audio/live directory for streams.
  - defaultMeetingsBundlePath(self, project_name: Optional[str] = None) -> Path - Return default bundled meeting synthesis Markdown output path.
  - projectConfigPath(self, audio_root: Optional[Path] = None) -> Path - Return audiox_project.json path inside audio_root or default.
  - contextJsonPath(self, audio_root: Optional[Path] = None) -> Path - Return legacy audiox_context.json path inside audio_root.
  - channelsJsonPath(self, project_name: Optional[str] = None) -> Path - Return <project>/data/audio/channels.json or youtube fallback.
  - discoverAudioxProjects(self) -> List[str] - Return formal projects having data/audiox or legacy data/audio.
  - detectProjectVersion(self, project_name: Optional[str] = None, default_ver: Optional[int] = None) -> int - Detect active project version from manifests or _v<N> files.
  - webDir(self) -> Path - Return audio/web static PWA asset directory.

### audio/lib/python/mxy/audio/core/ContextAttachmentResolver.py (309 lines, 11,544 bytes | Test: OK (audio/tests/python/mxy/audio/core/TestContextAttachmentResolver.py))

- Summary: Context attachment spec normalization, pattern hydration, and resolution.
- WMC Imports: mxy.core (workspace)
- Class ContextAttachmentResolver - Normalizes attachment specs and resolves primer/versioned context files.
  - normalizeAttachmentSpec(cls, raw_entry: Any) -> Optional[Dict[str, Any]] - Normalize a string or mapping contextAttachment into candidates.
  - hydratePattern(pattern: str, version: int, project_name: str = '') -> str - Substitute {VER} and {PROJECT} placeholders inside pattern.
  - toSafeUploadName(rel_path: str) -> str - Convert a relative path into a Gemini-safe upload filename.
  - resolveContextAttachments(cls, cfg: Mapping[str, Any], data_dir: Path, ax_dir: Path, proj: str, ver_int: int, active_ver: int, primer_only: bool = False) -> Dict[str, Any] - Resolve primer and versioned or living context files for project.

### audio/lib/python/mxy/audio/core/ItemProvenanceStore.py (292 lines, 11,599 bytes | Test: OK (audio/tests/python/mxy/audio/core/TestItemProvenanceStore.py))

- Summary: Provenance state store and non-destructive caption upgrade manager.
- WMC Imports: mxy.core (workspace)
- Class ItemProvenanceStore - Tracks caption_auto vs audio_diarized provenance in item_meta.json.
  - parseFolderMetadata(cls, folder_name: str) -> Dict[str, str] - Extract publish_date, video_id, and title_slug from folder name.
  - loadMeta(cls, item_dir: Path) -> Dict[str, Any] - Load item_meta.json dictionary or return empty dict when absent.
  - saveMeta(cls, item_dir: Path, updates: Mapping[str, Any], dry_run: bool = False) -> Dict[str, Any] - Merge updates into item_meta.json atomically and return dict.
  - inferTranscriptProvenance(cls, markdown_text: str) -> str - Classify raw transcript text as caption_auto, audio_diarized, or none.
  - resolveProvenance(cls, item_dir: Path) -> str - Resolve canonical transcript provenance from meta or disk files.
  - stampProvenance(cls, item_dir: Path, provenance: Optional[str] = None, extra: Optional[Mapping[str, Any]] = None, dry_run: bool = False, clock_fn: Optional[Callable[[], str]] = None) -> Dict[str, Any] - Validate or infer provenance and record it inside item_meta.json.
  - needsDiarizeUpgrade(cls, item_dir: Path, force: bool = False) -> bool - Return True when item lacks an audio_diarized transcript or forced.
  - prepareUpgradeSlot(cls, item_dir: Path, dry_run: bool = False, force: bool = False, clock_fn: Optional[Callable[[], str]] = None) -> Dict[str, Any] - Back up caption_auto transcript.md and open slot for diarized waves.
  - promoteToAudioDiarized(cls, item_dir: Path, speaker_roster: Sequence[str] = (), dry_run: bool = False, clock_fn: Optional[Callable[[], str]] = None) -> Dict[str, Any] - Promote item_meta.json provenance to audio_diarized after stitch.

### audio/lib/python/mxy/audio/core/LegacyArtifactRetirer.py (186 lines, 7,114 bytes | Test: OK (audio/tests/python/mxy/audio/core/TestLegacyArtifactRetirer.py))

- Summary: Retirement cleaner for legacy audiox MV3 packaging, shims, and backups.
- Class LegacyArtifactRetirer - Removes retired MV3 artifacts, top-level shims, and .bak clutter.
  - hasActiveJsModules(cls, audiox_project_root: Path) -> bool - Return True when active ES6 modules remain under wmc/audiox.
  - removePathTree(target: Path, dry_run: bool = False) -> Tuple[int, int, int] - Remove a file or directory tree bottom-up without rmtree.
  - retireLegacyExtension(cls, audiox_project_root: Path, dry_run: bool = False, force: bool = False) -> Dict[str, Any] - Remove retired MV3 ext/, manifests, and unreferenced common JS.
  - retireTopLevelShims(cls, audiox_project_root: Path, dry_run: bool = False) -> Dict[str, Any] - Remove retired top-level mxy.audio shims, shim tests, and *.bak.

### audio/lib/python/mxy/audio/core/RecorderImportStager.py (584 lines, 23,869 bytes | Test: OK (audio/tests/python/mxy/audio/core/TestRecorderImportStager.py))

- Summary: Idempotent Recorder downloads importer and speaker-seeded context stager.
- WMC Imports: mxy.core (workspace)
- Class RecorderImportStager - Stages novel Recorder downloads and scaffolds speaker-seeded context.md.
  - __init__(self, paths: Optional[AudioxWorkspacePaths] = None, run_cmd: Optional[Callable[..., subprocess.CompletedProcess]] = None, downloads_dir: Optional[Path] = None, emit_stdout: bool = True) -> None - Initialize stager with workspace paths and injectable command seams.
  - computeFileSha256(cls, file_path: Path) -> str - Compute streaming 64-hex SHA-256 digest of file_path.
  - slugifyTitle(cls, raw_stem: str, fallback: str = 'Recording') -> Tuple[str, str] - Derive (TitleSlug, HumanTitle) stripped of Recorder date prefixes.
  - probeMediaMeta(self, media_path: Path) -> Dict[str, Any] - Probe creation_time and duration_sec via injectable ffprobe seam.
  - deriveEdmontonTimestamp(cls, filename_hint: str, creation_time: str = '', mtime_sec: Optional[float] = None) -> Tuple[datetime, str] - Derive local America/Edmonton datetime and provenance label.
  - discoverSources(self, source: Optional[Path], scratch_root: Path) -> List[Dict[str, Any]] - Discover direct audio files and safe zip bundles under source.
  - matchSpeakers(self, project_name: str, audiox_root: Path, title_text: str, rough_text: str = '') -> List[str] - Match candidate participant names against project primer and vocab.
  - renderContextMd(cls, human_title: str, edmonton_dt: datetime, duration_sec: Optional[float], participants: Sequence[str]) -> str - Render zero-backtick speaker-seeded context.md scaffold.
  - stageCandidate(self, candidate: Mapping[str, Any], project_name: str = DEFAULT_PROJECT, collection: str = DEFAULT_COLLECTION, known_digests: Optional[Dict[str, str]] = None, dry_run: bool = False) -> Dict[str, Any] - Stage one discovered recording candidate idempotently.
  - importSource(self, source: Optional[Path] = None, project_name: str = DEFAULT_PROJECT, collection: str = DEFAULT_COLLECTION, dry_run: bool = False) -> Dict[str, Any] - Scan source, stage novel recordings idempotently, and emit receipts.

### audio/lib/python/mxy/audio/core/RecorderMediaProber.py (374 lines, 14,983 bytes | Test: OK (audio/tests/python/mxy/audio/core/TestRecorderMediaProber.py))

- Summary: Media probing, timestamp derivation, and safe archive discovery for Recorder.
- Class RecorderMediaProber - Probes Recorder audio digests, Edmonton timestamps, and safe zip sources.
  - computeFileSha256(cls, file_path: Path) -> str - Compute streaming 64-hex SHA-256 digest of file_path.
  - slugifyTitle(cls, raw_stem: str, fallback: str = 'Recording') -> Tuple[str, str] - Derive (TitleSlug, HumanTitle) stripped of Recorder date prefixes.
  - probeMediaMeta(cls, media_path: Path, run_cmd: Optional[Callable[..., subprocess.CompletedProcess]] = None) -> Dict[str, Any] - Probe creation_time and duration_sec via injectable ffprobe seam.
  - deriveEdmontonTimestamp(cls, filename_hint: str, creation_time: str = '', mtime_sec: Optional[float] = None) -> Tuple[datetime, str] - Derive local America/Edmonton datetime and provenance label.
  - discoverSources(cls, source: Path, scratch_root: Path) -> List[Dict[str, Any]] - Discover direct audio files and safe zip bundles under source.

### audio/lib/python/mxy/audio/core/SymlinkMaintainer.py (403 lines, 15,154 bytes | Test: OK (audio/tests/python/mxy/audio/core/TestSymlinkMaintainer.py))

- Summary: Relative POSIX symlink and regular-file guard helpers for audiox.
- Class SymlinkMaintainer - Resolves active Layer-B paths and maintains legacy audiox symlinks.
  - parseLayerBVersion(cls, markdown_text: str) -> Optional[int] - Extract integer project_version from top 40 lines of details.md.
  - listConversationVersions(cls, item_dir: Path) -> List[int] - Return sorted integer versions K for conversation_v<K>.md files.
  - resolveLayerBPath(cls, item_dir: Path, version: Optional[int] = None) -> Optional[Path] - Return unversioned details.md or versioned details_vK/actions_vK.
  - resolveActiveLayerBPath(cls, item_dir: Path, max_version: Optional[int] = None) -> Optional[Path] - Prefer unversioned details.md, falling back to newest _vN file.
  - findHighestCompleteVersion(cls, item_dir: Path, max_version: Optional[int] = None) -> Optional[int] - Return highest version K (<= max_version) having summary + dossier.
  - syncItemSymlink(cls, item_dir: Path, dry_run: bool = False, replace_regular_file: bool = False) -> Dict[str, Any] - Maintain legacy conversation.md symlink without clobbering files.
  - syncRollupSymlinks(cls, directory: Path, dry_run: bool = False) -> List[Dict[str, Any]] - Maintain legacy rollup symlinks while preserving regular files.
  - syncTree(cls, roots: Sequence[str | Path], dry_run: bool = False) -> Dict[str, Any] - Recursively sync legacy symlinks across roots safely.

### audio/lib/python/mxy/audio/corpus/AnalysisRollupBundler.py (513 lines, 19,542 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestAnalysisRollupBundler.py))

- Summary: Cross-collection context.md, summary.md, and analysis.md rollup bundler.
- WMC Imports: mxy.core (workspace)
- Class AnalysisRollupBundler - Discovers and bundles item context.md, summary.md, or analysis.md.
  - resolveBundleKind(include_summary: bool, include_context: bool, include_analysis: bool = False) -> str - Validate mode flags and return canonical rollup bundle_kind slug.
  - normalizeYmdBound(raw_ymd: Optional[str]) -> Optional[str] - Normalize YYYY-MM-DD or YYYYmmdd into an 8-digit string, or None.
  - extractItemDateYmd(cls, folder_name: str) -> str - Extract 8-digit YYYYmmdd prefix from folder_name (or '00000000').
  - formatIsoDate(ymd: str) -> str - Format 8-digit YYYYmmdd as YYYY-MM-DD (or Unknown-Date).
  - isLegacyLayerASummary(cls, markdown_text: str, analysis_text: str = '') -> bool - Return True when summary text is a legacy Layer-A ledger or copy.
  - extractAnalysisSection1(cls, markdown_text: str) -> str - Extract H1 header plus Section 1 from analysis.md without JSONL.
  - resolveExplicitItemPath(cls, audiox_root: Path, raw_item: str | Path) -> Path - Resolve an explicit item path against audiox_root or filesystem.
  - discoverCandidates(cls, audiox_root: Path, collections: Optional[Sequence[str]] = None, explicit_items: Optional[Sequence[str | Path]] = None, start_ymd: Optional[str] = None, end_ymd: Optional[str] = None, limit: Optional[int] = None, reverse: bool = False, include_summary: bool = True, include_context: bool = False, require_context: bool = False, include_analysis: bool = False) -> Dict[str, Any] - Discover, filter, and order item directories matching mode flags.
  - renderRollupMarkdown(cls, selected_entries: Sequence[Dict[str, Any]], scope_slug: str, start_ymd: str, end_ymd: str, reverse: bool = False, include_summary: bool = True, include_context: bool = False, include_analysis: bool = False) -> Tuple[str, Dict[str, Any]] - Render zero-backtick rollup Markdown via RollupMarkdownRenderer.
  - defaultOutputFilename(cls, scope_slug: str, start_ymd: str, end_ymd: str, include_summary: bool = True, include_context: bool = False, include_analysis: bool = False) -> str - Return canonical rollup_kind_scope_start_to_end.md filename.
  - bundleToFile(cls, audiox_root: Path, output_path: Optional[Path] = None, collections: Optional[Sequence[str]] = None, explicit_items: Optional[Sequence[str | Path]] = None, start_ymd: Optional[str] = None, end_ymd: Optional[str] = None, limit: Optional[int] = None, reverse: bool = False, include_summary: bool = True, include_context: bool = False, require_context: bool = False, include_analysis: bool = False) -> Dict[str, Any] - Discover, render, and atomically write a cross-collection rollup.

### audio/lib/python/mxy/audio/corpus/BridgeWaveClient.py (226 lines, 8,747 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestBridgeWaveClient.py))

- Summary: Proxy-free loopback HTTP client for staging AudioX waves to Hodo bridge.
- WMC Imports: mxy.audio (chunk)
- Class BridgeWaveClient - Stages AudioX SPRINT waves onto /composer-queue with loopback safety.
  - buildHeaders(cls) -> Dict[str, str] - Build authenticated JSON headers for Hodo /composer-queue POSTs.
  - isLoopbackUrl(cls, url: str) -> bool - Return True when url targets 127.0.0.1, localhost, or IPv6 ::1.
  - buildOpener(cls, url: str) -> urllib.request.OpenerDirector - Build a proxy-free urllib opener on loopback or default opener.
  - resolvePackName(cls, wave: Mapping[str, Any]) -> str - Resolve a <=20-char ax_ctx_<slug8>.txt pack name for wave staging.
  - postJson(cls, url: str, payload: Mapping[str, Any], headers: Optional[Mapping[str, str]] = None, timeout: int = 10) -> Dict[str, Any] - POST JSON payload bypassing loopback proxies and decoding errors.
  - stageWave(cls, projects_root: Path, wave: Mapping[str, Any], bridge_url: str = DEFAULT_BRIDGE_URL, http_post_fn: Optional[Callable[[str, Mapping[str, Any], Mapping[str, str]], Dict[str, Any]]] = None, mode: str = 'stage', target_selector: str = 'new') -> Dict[str, Any] - Stage a synthesis or transcription SPRINT wave onto /composer-queue.

### audio/lib/python/mxy/audio/corpus/ChainLockRecoverer.py (562 lines, 21,429 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestChainLockRecoverer.py))

- Summary: Stale-lock detector and auto-recoverer for MeetingPipelineChainer queues.
- WMC Imports: mxy.core (workspace)
- Class ChainLockRecoverer - Detects and atomically recovers stale Chain=RUNNING pipeline queues.
  - countCommittedOutputs(cls, projects_root: Path, wave: Mapping[str, Any]) -> int - Return count of non-empty expected_files committed on disk for wave.
  - isWaveSatisfiedOnDisk(cls, projects_root: Path, wave: Mapping[str, Any]) -> bool - Return True when all expected_files for wave exist non-empty.
  - findActiveWave(cls, state: Mapping[str, Any]) -> Optional[Dict[str, Any]] - Locate the currently ENQUEUED or active_wave_index wave entry.
  - lookupSprintLedger(cls, projects_root: Path, sprint_id: str) -> Dict[str, Any] - Inspect workspace sprint ledgers for sprint_id status or supersession.
  - lookupComposerQueueItem(cls, projects_root: Path, wave: Mapping[str, Any]) -> Dict[str, Any] - Inspect composer-queue JSON read-only to check if wave ever advanced.
  - inspectQueueState(cls, projects_root: Path, state: Mapping[str, Any], ledger_lookup: Optional[LedgerLookupFn] = None, queue_lookup: Optional[QueueLookupFn] = None, clock_fn: Callable[[], float] = time.time, allow_unsent_recovery: bool = False) -> Dict[str, Any] - Evaluate whether a RUNNING pipeline queue state is healthy or stale.
  - recoverQueueFile(cls, projects_root: Path, queue_path: Path, ledger_lookup: Optional[LedgerLookupFn] = None, clock_fn: Callable[[], float] = time.time, dry_run: bool = False, read_only_fallback: bool = False, queue_lookup: Optional[QueueLookupFn] = None, allow_unsent_recovery: bool = False) -> Dict[str, Any] - Atomically clear a stale Chain=RUNNING queue file to RECOVERED.
  - buildStatusSummary(cls, projects_root: Path, queue_path: Path, queue_rel: str, ledger_lookup: Optional[LedgerLookupFn] = None, clock_fn: Callable[[], float] = time.time, read_only: bool = True, queue_lookup: Optional[QueueLookupFn] = None) -> Optional[Dict[str, Any]] - Inspect or recover stale RUNNING queue state and build status dict.

### audio/lib/python/mxy/audio/corpus/ConversationAssembler.py (387 lines, 14,694 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestConversationAssembler.py))

- Summary: Deterministic zero-LLM-token regular-file conversation.md assembler.
- WMC Imports: mxy.audio (core), mxy.core (workspace)
- Class ConversationAssembler - Stitches context.md, summary.md, details.md, analysis.md, transcript.md.
  - formatContextSection(cls, context_text: str) -> str - Wrap non-empty human-attested context.md text in zero-backtick tags.
  - isLegacyLayerASummary(cls, markdown_text: str) -> bool - Return True when summary text carries RECORDS_JSONL or layer_a_epoch.
  - discoverTargetVersions(cls, item_dir: Path, explicit_version: Optional[int] = None) -> List[int] - Return integer Layer-B version(s) from details.md or _vK files.
  - assembleItemVersion(cls, item_dir: Path, version: Optional[int] = None, dry_run: bool = False) -> Dict[str, Any] - Stitch regular-file conversation.md in reader-priority 5-file order.
  - assembleItemDir(cls, item_dir: Path, version: Optional[int] = None, dry_run: bool = False) -> Dict[str, Any] - Assemble regular-file conversation.md for item_dir without symlinks.
  - discoverItemDirs(cls, roots: Sequence[str | Path]) -> List[Path] - Discover unique corpus item folders across audiox or qs analysis.
  - assembleTree(cls, roots: Sequence[str | Path], version: Optional[int] = None, dry_run: bool = False) -> Dict[str, Any] - Deterministically assemble regular-file conversation.md across roots.

### audio/lib/python/mxy/audio/corpus/CorpusJsonlSanitizer.py (317 lines, 12,167 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestCorpusJsonlSanitizer.py))

- Summary: Sanitizer for 9-Kind RECORDS_JSONL, QA_INDEX, and zero-JSONL summaries.
- Class CorpusJsonlSanitizer - Sanitizes corpus JSONL/index blocks and builds zero-JSONL summaries.
  - computeSha12(cls, raw_text: str) -> str - Compute deterministic 12-hex SHA-256 digest over LF text.
  - scrubScalarText(cls, raw_text: str) -> str - Scrub inline backticks and canonicalize founder and family names.
  - hasForbiddenSummaryBlock(cls, markdown_text: str) -> bool - Return True when markdown_text carries any JSONL or index fence.
  - parseHeaderMeta(cls, markdown_text: str) -> Dict[str, str] - Parse epoch, project_version, and prompt_sha12 header bullets.
  - sanitizeRecordsJsonl(cls, markdown_text: str) -> str - Sanitize 9-Kind RECORDS_JSONL blocks and scrub prose nomenclature.
  - sanitizeQaAndGemsBlocks(cls, markdown_text: str) -> str - Sanitize QA_INDEX and CHAT_GEMS_INDEX blocks into RFC 8259 JSON.
  - verifyZeroJsonlSummary(cls, markdown_text: str, rel_label: str = 'summary.md') -> Optional[str] - Verify Layer-B summary.md is non-empty with zero JSONL blocks.
  - buildStandaloneSummary(cls, analysis_markdown: str, max_chars: int = STANDALONE_SUMMARY_MAX_CHARS) -> str - Build a zero-JSONL <= 3,500-char executive brief from analysis.md.

### audio/lib/python/mxy/audio/corpus/CorpusLayerPostHook.py (673 lines, 26,435 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestCorpusLayerPostHook.py))

- Summary: Post-batch 5-file Layer-A and Layer-B stamper, rotator, and HTML compiler.
- WMC Imports: mxy.audio (core, render), mxy.core (workspace)
- Class CorpusLayerPostHook - Sanitizes, stamps, rotates, and compiles Layer-A and Layer-B outputs.
  - computeSha12(cls, raw_text: str) -> str - Compute deterministic 12-hex SHA-256 digest over LF text.
  - scrubScalarText(cls, raw_text: str) -> str - Scrub inline backticks and canonicalize founder and family names.
  - sanitizeRecordsJsonl(cls, markdown_text: str) -> str - Sanitize 9-Kind RECORDS_JSONL blocks and scrub prose nomenclature.
  - sanitizeQaAndGemsBlocks(cls, markdown_text: str) -> str - Sanitize QA_INDEX and CHAT_GEMS_INDEX blocks into RFC 8259 JSON.
  - verifyZeroJsonlSummary(cls, markdown_text: str, rel_label: str = 'summary.md') -> Optional[str] - Verify Layer-B summary.md is non-empty with zero JSONL blocks.
  - buildStandaloneSummary(cls, analysis_markdown: str, max_chars: int = STANDALONE_SUMMARY_MAX_CHARS) -> str - Build a zero-JSONL <= 3,500-char executive brief from analysis.md.
  - stampLayerAMarkdown(cls, markdown_text: str, epoch: int = DEFAULT_LAYER_A_EPOCH, prompt_sha12: str = '') -> str - Stamp analysis.md idempotently below H1 with layer_a_epoch.
  - stampLayerBMarkdown(cls, markdown_text: str, project_version: int, epoch: int = DEFAULT_LAYER_B_EPOCH, prompt_sha12: str = '') -> str - Stamp details.md idempotently below H1 with project_version.
  - promoteAndRotateLayerA(cls, item_dir: Path, target_epoch: int = DEFAULT_LAYER_A_EPOCH) -> List[str] - Promote legacy summary.md to analysis.md and rotate old epochs.
  - rotateLayerBArtifacts(cls, item_dir: Path, target_version: int, target_epoch: int = DEFAULT_LAYER_B_EPOCH) -> List[str] - Non-destructively rotate superseded details.md and _vN files.
  - runLayerAHook(cls, projects_root: Path, body: Mapping[str, Any], resolved_targets: Optional[Sequence[Tuple[str, Path]]] = None) -> Dict[str, Any] - Execute corpus_layer_a sanitization, stamping, and brief write.
  - runLayerBHook(cls, projects_root: Path, body: Mapping[str, Any], resolved_targets: Optional[Sequence[Tuple[str, Path]]] = None) -> Dict[str, Any] - Execute corpus_layer_b sanitization, rotation, and HTML compile.

### audio/lib/python/mxy/audio/corpus/MeetingMetaBundler.py (484 lines, 18,683 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestMeetingMetaBundler.py))

- Summary: Version-aware synthesis bundler for meetings and channel collections.
- WMC Imports: mxy.audio (core), mxy.core (workspace)
- Class MeetingMetaBundler - Collects unversioned and versioned syntheses into a Markdown bundle.
  - inspectRecordingDir(cls, rec_dir: Path, entries: Dict[str, Tuple[str, str, bytes]], max_version: Optional[int] = None) -> None - Inspect an item directory and select synthesis <= max_version.
  - collectMeetingEntries(cls, inputs: Sequence[str | Path], max_version: Optional[int] = None) -> List[Tuple[str, str, bytes]] - Return sorted (dir_name, source_label, combined_utf8_bytes) items.
  - renderBundleMarkdown(meetings: Sequence[Tuple[str, str, bytes]], heading_title: str = 'RECORDED MEETINGS & TRANSCRIPT SYNTHESIS BUNDLE', item_label: str = 'Meeting') -> Tuple[str, int] - Render bundled Markdown string and return (text, total_raw_bytes).
  - bundleToFile(cls, inputs: Sequence[str | Path], output_path: Path, max_version: Optional[int] = None, heading_title: str = 'RECORDED MEETINGS & TRANSCRIPT SYNTHESIS BUNDLE', item_label: str = 'Meeting') -> Tuple[int, int, Path] - Collect items, write bundled Markdown atomically, and return stats.

### audio/lib/python/mxy/audio/corpus/MeetingPipelineChainer.py (696 lines, 29,376 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestMeetingPipelineChainer.py))

- Summary: Autonomous multi-wave HCIP meeting chainer with auto-chat rotation.
- WMC Imports: mxy.audio (chunk, core), mxy.core (workspace)
- Class MeetingPipelineChainer - Plans, chains, auto-rotates, and finalizes multi-wave meeting sprints.
  - __init__(self, paths: Optional[core.AudioxWorkspacePaths] = None, chunk_builder: Optional[chunk.ChunkWaveManifestBuilder] = None, speaker_patcher: Optional[SpeakerPatcher] = None, wave_packer: Optional[MeetingWavePacker] = None, clock_fn: Callable[[], float] = time.time, ledger_lookup: Optional[LedgerLookupFn] = None, queue_lookup: Optional[ChainLockRecoverer.QueueLookupFn] = None) -> None - Bind zero-CWD workspace paths, wave packer, and speaker gate.
  - resolveWorkspacePython(cls, projects_root: Optional[Path] = None, env: Optional[Mapping[str, str]] = None, sys_executable: Optional[str] = None, which_fn: Callable[[str], Optional[str]] = shutil.which) -> str - Resolve active workspace venv python3 ahead of /usr/bin/python3.
  - queueStatePath(self, project_name: str = DEFAULT_PROJECT) -> Path - Return persistent multi-wave pipeline queue JSON path for project.
  - inspectMeetingItems(self, project_name: str = DEFAULT_PROJECT, collections: Sequence[str] = DEFAULT_COLLECTIONS, target_version: Optional[int] = None, force: bool = False) -> Dict[str, Any] - Classify meeting folders across transcribe, Layer-A, and Layer-B.
  - measureInducedContext(self, context_files: Sequence[str], batches: Sequence[Mapping[str, Any]], pack_bytes_override: Optional[Dict[str, int]] = None, per_batch_out_bytes: int = EST_LAYER_A_OUT_BYTES) -> int - Compute total induced context bytes across attachments and turns.
  - buildPipelinePlan(self, project_name: str = DEFAULT_PROJECT, collections: Sequence[str] = DEFAULT_COLLECTIONS, target_version: Optional[int] = None, allow_unknown_speakers: bool = False, transcribe_only: bool = False, force: bool = False, dry_run: bool = False, tier: Optional[str] = None, model: Optional[str] = None, repair_timestamps: bool = True, strict_all_speakers: bool = False, gear: Optional[str] = None) -> Dict[str, Any] - Build ordered transcribe, Layer-A, and Layer-B chained wave plan.
  - finalizePipeline(self, project_name: str = DEFAULT_PROJECT, collections: Sequence[str] = DEFAULT_COLLECTIONS, index_runner: Optional[IndexRunnerFn] = None, dry_run: bool = False, run_cmd: Optional[RunCmdFn] = None) -> Dict[str, Any] - Stitch conversation.md, compile conversation.html, and refresh indexes.
  - startPipeline(self, project_name: str = DEFAULT_PROJECT, collections: Sequence[str] = DEFAULT_COLLECTIONS, target_version: Optional[int] = None, allow_unknown_speakers: bool = False, transcribe_only: bool = False, force: bool = False, dry_run: bool = False, plan_only: bool = False, enqueue_mode: str = 'send', bridge_url: str = SpeakerPatcher.DEFAULT_BRIDGE_URL, http_post_fn: Optional[HttpPostFn] = None, index_runner: Optional[IndexRunnerFn] = None, tier: Optional[str] = None, model: Optional[str] = None, repair_timestamps: bool = True, strict_all_speakers: bool = False, gear: Optional[str] = None) -> Dict[str, Any] - Recover stale locks, plan multi-wave chain, and enqueue Wave 1.
  - advancePipeline(self, project_name: str = DEFAULT_PROJECT, hook_slug: str = '', sprint_id: str = '', http_post_fn: Optional[HttpPostFn] = None, index_runner: Optional[IndexRunnerFn] = None) -> Dict[str, Any] - Advance active queue when Wave k completes and auto-rotate Wave k+1.
  - notifyHookCompleted(cls, projects_root: Path, hook_slug: str, body: Mapping[str, Any], http_post_fn: Optional[HttpPostFn] = None, index_runner: Optional[IndexRunnerFn] = None) -> Dict[str, Any] - Inspect post-batch hook targets and advance active meeting chain.
  - getPipelineStatus(self, project_name: str = DEFAULT_PROJECT, collections: Sequence[str] = DEFAULT_COLLECTIONS, read_only: bool = True) -> Dict[str, Any] - Return combined 5-file readiness, speaker audit, and chain status.

### audio/lib/python/mxy/audio/corpus/MeetingStageScanner.py (198 lines, 8,274 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestMeetingStageScanner.py))

- Summary: Meeting stage validity scanner and induced-context byte estimator.
- WMC Imports: mxy.audio (core)
- Class MeetingStageScanner - Classifies meeting folders across pipeline stages and estimates context.
  - __init__(self, paths: Optional[core.AudioxWorkspacePaths] = None) -> None - Bind zero-CWD workspace paths for meeting stage scanning.
  - formatRel(self, target_path: Path) -> str - Format target_path relative to projects_root when contained.
  - hasValidLayerA(cls, item_dir: Path, target_epoch: int = 1) -> bool - Return True when item_dir has an up-to-date Layer-A analysis.
  - hasValidLayerB(cls, item_dir: Path, target_version: int, target_epoch: int = 1) -> bool - Return True when item_dir has zero-JSONL summary and versioned details.
  - classifyItemDir(self, item_dir: Path, col_name: str, ver_int: int, force: bool = False) -> Optional[Dict[str, Any]] - Classify one meeting folder across transcribe, Layer-A, and Layer-B.
  - inspectMeetingItems(self, project_name: str = DEFAULT_PROJECT, collections: Sequence[str] = DEFAULT_COLLECTIONS, target_version: Optional[int] = None, force: bool = False) -> Dict[str, Any] - Classify meeting folders across transcribe, Layer-A, and Layer-B.
  - measureInducedContext(self, context_files: Sequence[str], batches: Sequence[Mapping[str, Any]], pack_bytes_override: Optional[Dict[str, int]] = None, per_batch_out_bytes: int = EST_LAYER_A_OUT_BYTES) -> int - Compute total induced context bytes across attachments and turns.

### audio/lib/python/mxy/audio/corpus/MeetingWavePacker.py (676 lines, 26,628 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestMeetingWavePacker.py))

- Summary: Compaction-safe Layer-A and Layer-B meeting wave packer and item scanner.
- WMC Imports: mxy.audio (chunk, core), mxy.core (workspace)
- Class MeetingWavePacker - Scans meeting stages and packs <600KB Layer-A and Layer-B SPRINT waves.
  - __init__(self, paths: Optional[core.AudioxWorkspacePaths] = None) -> None - Bind zero-CWD workspace paths for meeting wave packing.
  - formatRel(self, target_path: Path) -> str - Format target_path relative to projects_root when contained.
  - formatContextPackName(cls, raw_label: str, wave_idx: Optional[int] = None) -> str - Format a deterministic <=20-char ax_ctx_<slug8>.txt pack filename.
  - resolveSynthesisTierSpec(cls, tier: Optional[str] = None, model: Optional[str] = None) -> Dict[str, str] - Resolve synthesis tier and optional model override into spec dict.
  - hasValidLayerA(cls, item_dir: Path, target_epoch: int = 1) -> bool - Return True when item_dir has an up-to-date Layer-A analysis.
  - hasValidLayerB(cls, item_dir: Path, target_version: int, target_epoch: int = 1) -> bool - Return True when item_dir has zero-JSONL summary and versioned details.
  - inspectMeetingItems(self, project_name: str = DEFAULT_PROJECT, collections: Sequence[str] = DEFAULT_COLLECTIONS, target_version: Optional[int] = None, force: bool = False) -> Dict[str, Any] - Classify meeting folders across transcribe, Layer-A, and Layer-B.
  - measureInducedContext(self, context_files: Sequence[str], batches: Sequence[Mapping[str, Any]], pack_bytes_override: Optional[Dict[str, int]] = None, per_batch_out_bytes: int = EST_LAYER_A_OUT_BYTES) -> int - Compute total induced context bytes across attachments and turns.
  - resolvePhaseContextFiles(self, project_name: str, phase: str) -> List[str] - Resolve unbiased Layer-A vs. spec-grounded Layer-B context files.
  - compactSourceForBudget(cls, raw_text: str, max_bytes: int) -> str - Trim excess prose to fit max_bytes while preserving RECORDS_JSONL.
  - buildItemSection(self, item_dir: Path, phase: str, max_item_bytes: int) -> str - Render one item's attested context and source payload for a wave pack.
  - buildSynthesisPrompt(cls, phase: str, item_name: str, item_rel: str, pack_rel: str, ver_int: int, projects_root: Optional[Path] = None) -> Tuple[List[str], str] - Build expected_files and <=650-char zero-backtick batch prompt.
  - writeSynthesisWave(self, project_name: str, ax_root: Path, phase: str, wave_idx: int, ver_int: int, base_ctx: Sequence[str], item_dirs: Sequence[Path], dry_run: bool = False, precomputed_sections: Optional[Sequence[str]] = None, tier: Optional[str] = None, model: Optional[str] = None) -> Dict[str, Any] - Materialize one bounded Layer-A or Layer-B wave pack and SPRINT file.
  - packPhaseWaves(self, project_name: str, ax_root: Path, phase: str, item_dirs: Sequence[Path], start_wave_idx: int, ver_int: int, dry_run: bool, outputs: List[str], tier: Optional[str] = None, model: Optional[str] = None) -> List[Dict[str, Any]] - Partition item_dirs into <=6-batch, <600KB chained synthesis waves.
  - wrapTranscribeWaves(self, chunk_waves: Sequence[Mapping[str, Any]], start_idx: int = 0, model: Optional[str] = None, gear: Optional[str] = None) -> List[Dict[str, Any]] - Normalize ChunkWaveManifestBuilder wave dicts into chain descriptors.

### audio/lib/python/mxy/audio/corpus/PipelineFinalizer.py (211 lines, 8,424 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestPipelineFinalizer.py))

- Summary: Workspace Python resolver, pipeline finalizer, and status assembler.
- WMC Imports: mxy.audio (core, render)
- Class PipelineFinalizer - Resolves workspace python3, finalizes meetings, and summarizes status.
  - resolveWorkspacePython(cls, projects_root: Optional[Path] = None, env: Optional[Mapping[str, str]] = None, sys_executable: Optional[str] = None, which_fn: Callable[[str], Optional[str]] = shutil.which) -> str - Resolve active workspace venv python3 ahead of /usr/bin/python3.
  - runCorpusIndexScript(cls, projects_root: Path, project_name: str, run_cmd: Optional[RunCmdFn] = None) -> Dict[str, Any] - Execute compile_corpus_indexes.py via an injectable run_cmd seam.
  - buildTranscribeOnlyFinalization() -> Dict[str, Any] - Return lightweight completion summary for transcribe-only runs.
  - finalizePipeline(cls, paths: core.AudioxWorkspacePaths, project_name: str = DEFAULT_PROJECT, collections: Sequence[str] = DEFAULT_COLLECTIONS, index_runner: Optional[IndexRunnerFn] = None, run_cmd: Optional[RunCmdFn] = None, dry_run: bool = False) -> Dict[str, Any] - Stitch conversation.md, compile conversation.html, and refresh indexes.
  - getPipelineStatus(cls, chainer: Any, project_name: str = DEFAULT_PROJECT, collections: Sequence[str] = DEFAULT_COLLECTIONS, read_only: bool = True) -> Dict[str, Any] - Return combined 5-file readiness, speaker audit, and chain status.

### audio/lib/python/mxy/audio/corpus/PipelinePreflight.py (281 lines, 10,764 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestPipelinePreflight.py))

- Summary: Preflight chunk timestamp repair and clean-subset synthesis partitioning.
- WMC Imports: mxy.audio (chunk), mxy.core (log)
- Class PipelinePreflight - Runs preflight timestamp repair and partitions clean vs. Sanitize items.
  - runTimestampRepair(cls, projects_root: Path, project_name: str = DEFAULT_PROJECT, collections: Optional[Sequence[str]] = None, dry_run: bool = False, enabled: bool = True, repair_fn: Optional[RepairFn] = None) -> Dict[str, Any] - Run idempotent chunk timestamp repair unless disabled by opt-out.
  - partitionSynthesisItems(cls, speaker_patcher: SpeakerPatcher, project_name: str, collections: Sequence[str], scan: Mapping[str, Any], allow_unknown: bool = False, strict_all: bool = False, transcribe_only: bool = False, dry_run: bool = False) -> Dict[str, Any] - Partition 0-unknown-speaker synthesis dirs from deferred Sanitize.
  - renderDeferredTable(cls, deferred_items: Sequence[Mapping[str, Any]], project_name: str = DEFAULT_PROJECT, collections: Sequence[str] = DEFAULT_COLLECTIONS, max_width: int = MAX_WIDTH) -> str - Render <=80-col TextTable listing deferred Sanitize items.
  - formatRepairSummary(cls, repair_res: Mapping[str, Any], show_noop: bool = False) -> str - Format concise single-line preflight timestamp repair receipt.

### audio/lib/python/mxy/audio/corpus/ReadinessAuditor.py (432 lines, 16,428 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestReadinessAuditor.py))

- Summary: Collection-scoped 5-file readiness and chunk status auditor for audiox.
- WMC Imports: mxy.audio (core)
- Class ReadinessAuditor - Audits chunk transcription, 5-file synthesis, and HTML readiness.
  - __init__(self, paths: Optional[core.AudioxWorkspacePaths] = None) -> None - Bind AudioxWorkspacePaths without relying on Path.cwd().
  - normalizeCollections(cls, collections: Optional[Sequence[str]] = None) -> Tuple[str, ...] - Normalize comma-split or sequence collection names deterministically.
  - resolveCollectionDirs(cls, audiox_root: Path, collections: Optional[Sequence[str]] = None) -> List[Path] - Return existing collection directories under audiox_root in order.
  - inspectItem(cls, item_dir: Path, collection: str = '', projects_root: Optional[Path] = None) -> Dict[str, Any] - Inspect one item folder across raw chunks, 5-file DAG, and HTML.
  - auditCollections(self, project_name: str = 'hcip', collections: Optional[Sequence[str]] = None, audiox_root: Optional[Path] = None) -> Dict[str, Any] - Audit item stages, chunk counts, and view readiness across collections.
  - renderStatusTable(cls, report: Mapping[str, Any], include_items: bool = True) -> str - Render a deterministic zero-backtick <=80-col readiness table.

### audio/lib/python/mxy/audio/corpus/ReadinessTableFormatter.py (404 lines, 16,155 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestReadinessTableFormatter.py))

- Summary: Column-aligned <=80-col stage-grouped ASCII formatter for audiox status.
- WMC Imports: mxy.core (log)
- Class ReadinessTableFormatter - Renders <=80-col stage-grouped readiness tables and pipeline footers.
  - classifyDisplayStage(cls, item: Mapping[str, Any]) -> str - Map an audited item record into its actionable display stage.
  - resolveNextCommand(cls, display_stage: str, project_name: str = 'hcip', collections: Sequence[str] = ('meetings',), missing_html: bool = False) -> str - Return exact zero-backtick next-step CLI or Make target for stage.
  - truncateCell(text: str, width: int) -> str - Truncate text deterministically to width chars using trailing '$'.
  - formatItemRow(cls, row: Mapping[str, Any], multi_collection: bool = False) -> Tuple[str, str, str, str] - Format bounded (item, chunks, unk_turns, views) cells for one row.
  - wrapBannerLines(cls, text: str, width: int = MAX_WIDTH, indent: str = '  ') -> List[str] - Word-wrap a single or multi-line banner cleanly within width cols.
  - renderReadinessReport(cls, report: Mapping[str, Any], include_items: bool = True) -> str - Render zero-backtick <=80-col stage-grouped readiness tables.
  - renderPipelineStatus(cls, status_obj: Mapping[str, Any], include_items: bool = True) -> str - Render complete <=80-col meetings status report with chain footer.

### audio/lib/python/mxy/audio/corpus/RollupMarkdownRenderer.py (414 lines, 15,889 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestRollupMarkdownRenderer.py))

- Summary: Markdown rollup header, item block, and EOF sentinel renderer for audiox.
- Class RollupMarkdownRenderer - Normalizes rollup dates, slices Section 1 briefs, and renders rollups.
  - resolveBundleKind(include_summary: bool, include_context: bool, include_analysis: bool = False) -> str - Validate mode flags and return canonical rollup bundle_kind slug.
  - normalizeYmdBound(raw_ymd: Optional[str]) -> Optional[str] - Normalize YYYY-MM-DD or YYYYmmdd into an 8-digit string, or None.
  - extractItemDateYmd(cls, folder_name: str) -> str - Extract 8-digit YYYYmmdd prefix from folder_name (or '00000000').
  - formatIsoDate(ymd: str) -> str - Format 8-digit YYYYmmdd as YYYY-MM-DD (or Unknown-Date).
  - hasHeaderKey(cls, markdown_text: str, keys: Sequence[str]) -> bool - Return True when top header lines carry a positive int for a key.
  - isLegacyLayerASummary(cls, markdown_text: str, analysis_text: str = '') -> bool - Return True when summary text is a legacy Layer-A ledger or copy.
  - extractAnalysisSection1(cls, markdown_text: str) -> str - Extract H1 header plus Section 1 from analysis.md without JSONL.
  - renderRollupMarkdown(cls, selected_entries: Sequence[Dict[str, Any]], scope_slug: str, start_ymd: str, end_ymd: str, reverse: bool = False, include_summary: bool = True, include_context: bool = False, include_analysis: bool = False) -> Tuple[str, Dict[str, Any]] - Render zero-backtick rollup Markdown with head and EOF sentinels.
  - defaultOutputFilename(cls, scope_slug: str, start_ymd: str, end_ymd: str, include_summary: bool = True, include_context: bool = False, include_analysis: bool = False) -> str - Return canonical rollup_kind_scope_start_to_end.md filename.

### audio/lib/python/mxy/audio/corpus/SpeakerAuditor.py (408 lines, 19,982 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestSpeakerAuditor.py))

- Summary: Unknown-speaker detector, exchange sampler, and roster hint auditor.
- WMC Imports: mxy.audio (core), mxy.core (log)
- Class SpeakerAuditor - Scans transcripts for unattributed speakers, samples, and roster hints.
  - __init__(self, paths: Optional[core.AudioxWorkspacePaths] = None) -> None - Bind AudioxWorkspacePaths without relying on Path.cwd().
  - canonicalizeName(cls, raw_name: str) -> str - Normalize whitespace, strip backticks, and apply family nomenclature.
  - isUnknownSpeaker(cls, speaker_label: str) -> bool - Return True when speaker_label is an unattributed placeholder.
  - parseTranscriptTurns(cls, markdown_text: str) -> List[Dict[str, Any]] - Extract timestamped speaker turns from transcript.md skipping fences.
  - selectSampleExchanges(cls, turns: Sequence[Mapping[str, Any]], target_indices: Sequence[int], limit: int = DEFAULT_SAMPLE_LIMIT, offset: int = 0) -> List[Dict[str, Any]] - Select dialogue exchanges with surrounding turns and timestamps.
  - extractCandidateHints(self, item_dir: Path, project_name: str = DEFAULT_PROJECT, audiox_root: Optional[Path] = None, known_speakers: Sequence[str] = ()) -> Dict[str, Any] - Collect candidate speaker hints from slug, context, and proposed md.
  - inspectItem(self, item_dir: Path, collection: str = '', project_name: str = DEFAULT_PROJECT, audiox_root: Optional[Path] = None, sample_limit: int = DEFAULT_SAMPLE_LIMIT) -> Dict[str, Any] - Inspect one item folder for unknown speakers, samples, and hints.
  - auditCollections(self, project_name: str = DEFAULT_PROJECT, collections: Optional[Sequence[str]] = None, audiox_root: Optional[Path] = None, sample_limit: int = DEFAULT_SAMPLE_LIMIT, progress_stream: Optional[TextIO] = None, json_mode: bool = False) -> Dict[str, Any] - Audit transcript.md files across collections for unknown speakers.
  - inferAutoContextItem(self, item_dir: Path, collection: str = '', project_name: str = DEFAULT_PROJECT, audiox_root: Optional[Path] = None, inspected: Optional[Mapping[str, Any]] = None) -> Dict[str, Any] - Infer Old to New speaker map for an unambiguous 2-person item.
  - proposeAutoContextMappings(self, project_name: str = DEFAULT_PROJECT, collections: Optional[Sequence[str]] = None, audiox_root: Optional[Path] = None) -> Dict[str, Any] - Propose unambiguous 2-person speaker maps across collections.
  - renderAuditTable(cls, report: Mapping[str, Any], include_samples: bool = True) -> str - Render a deterministic zero-backtick speaker audit TextTable.
  - exportTriage(self, project_name: str = DEFAULT_PROJECT, collections: Optional[Sequence[str]] = None, audiox_root: Optional[Path] = None, sample_limit: int = DEFAULT_SAMPLE_LIMIT, dry_run: bool = False) -> Dict[str, Any] - Export consolidated SPEAKER_TRIAGE.md and speaker_resolutions.json.

### audio/lib/python/mxy/audio/corpus/SpeakerContextInferrer.py (503 lines, 21,822 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestSpeakerContextInferrer.py))

- Summary: Candidate speaker hint extraction and 2-person auto-context inference.
- WMC Imports: mxy.audio (core)
- Class SpeakerContextInferrer - Extracts candidate speaker hints and infers 2-person speaker mappings.
  - __init__(self, paths: Optional[core.AudioxWorkspacePaths] = None, auditor: Optional[Any] = None) -> None - Bind AudioxWorkspacePaths and optional sibling SpeakerAuditor.
  - isCandidatePerson(cls, candidate: str) -> bool - Return True when candidate looks like a person name rather than noise.
  - extractSlugCandidates(cls, folder_name: str, project_roster: Sequence[str]) -> List[str] - Extract candidate speaker names from an item folder slug.
  - extractMarkdownCandidates(cls, markdown_text: str, project_roster: Sequence[str]) -> List[str] - Extract candidate speaker names from context.md or proposed notes.
  - loadProjectRoster(self, project_name: str, audiox_root: Path) -> List[str] - Load canonical participant names from audiox_project.json defaults.
  - extractCandidateHints(self, item_dir: Path, project_name: str = DEFAULT_PROJECT, audiox_root: Optional[Path] = None, known_speakers: Sequence[str] = ()) -> Dict[str, Any] - Collect candidate speaker hints from slug, context, and proposed md.
  - samePerson(cls, left: str, right: str) -> bool - Return True when two speaker labels refer to the same person.
  - inferTwoUnknownOrder(cls, turns: Sequence[Mapping[str, Any]], unk_labels: Sequence[str], pair: Sequence[str]) -> Dict[str, str] - Disambiguate 2 unknown labels via intro or vocative turn cues.
  - inferAutoContextItem(self, item_dir: Path, collection: str = '', project_name: str = DEFAULT_PROJECT, audiox_root: Optional[Path] = None, inspected: Optional[Mapping[str, Any]] = None) -> Dict[str, Any] - Infer Old to New speaker map for an unambiguous 2-person item.
  - proposeAutoContextMappings(self, project_name: str = DEFAULT_PROJECT, collections: Optional[Sequence[str]] = None, audiox_root: Optional[Path] = None) -> Dict[str, Any] - Propose unambiguous 2-person speaker maps across collections.

### audio/lib/python/mxy/audio/corpus/SpeakerInteractivePrompt.py (153 lines, 5,853 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestSpeakerInteractivePrompt.py))

- Summary: Interactive TTY speaker-resolution prompt and sample pager for audiox.
- Class SpeakerInteractivePrompt - Drives interactive unknown-speaker sample paging and resolution.
  - formatItemHeader(item: Mapping[str, Any]) -> str - Format the per-item header showing known speakers and hints.
  - formatSampleLines(samples: Sequence[Mapping[str, Any]]) -> List[str] - Format contextual exchange sample lines for interactive display.
  - promptSingleUnknown(cls, turns: Sequence[Mapping[str, Any]], unk: Mapping[str, Any], input_fn: Callable[[str], str], out: Any) -> Tuple[Optional[str], bool] - Prompt interactively for one unknown speaker label with paging.
  - runInteractive(cls, patcher: Any, project_name: str = SpeakerAuditor.DEFAULT_PROJECT, collections: Optional[Sequence[str]] = None, audiox_root: Optional[Path] = None, input_fn: Callable[[str], str] = input, out_stream: Any = None, dry_run: bool = False) -> Dict[str, Any] - Interactively resolve unknown speakers across flagged meetings.

### audio/lib/python/mxy/audio/corpus/SpeakerPatcher.py (594 lines, 23,153 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestSpeakerPatcher.py))

- Summary: Atomic transcript speaker patcher, context upserter, and wave stager.
- WMC Imports: mxy.audio (core), mxy.core (workspace)
- Class SpeakerPatcher - Rewrites transcript speaker labels, updates context.md, and stages waves.
  - __init__(self, paths: Optional[core.AudioxWorkspacePaths] = None, auditor: Optional[SpeakerAuditor] = None) -> None - Bind AudioxWorkspacePaths and SpeakerAuditor without Path.cwd().
  - parseMapSpecs(cls, raw_specs: Optional[Sequence[str]]) -> Dict[str, Dict[str, str]] - Parse repeatable Old=New or ItemSlug:Old=New CLI mapping rules.
  - resolveItemMappings(cls, item_name: str, parsed_maps: Mapping[str, Mapping[str, str]], candidate_labels: Optional[Sequence[str]] = None) -> Dict[str, str] - Resolve effective Old->New mappings for item_name.
  - rewriteTranscriptMarkdown(cls, markdown_text: str, speaker_map: Mapping[str, str]) -> Tuple[str, Dict[str, Any]] - Rewrite mapped speaker headers and turns preserving timestamps/text.
  - upsertContextSpeakers(cls, existing_context: str, verified_speakers: Sequence[str], item_title: str = '') -> str - Idempotently upsert Verified Speakers bullet into context.md text.
  - patchItem(self, item_dir: Path, speaker_map: Mapping[str, str], dry_run: bool = False) -> Dict[str, Any] - Atomically patch transcript.md and upsert context.md for item_dir.
  - applyMappings(self, parsed_maps: Mapping[str, Mapping[str, str]], project_name: str = SpeakerAuditor.DEFAULT_PROJECT, collections: Optional[Sequence[str]] = None, audiox_root: Optional[Path] = None, dry_run: bool = False) -> Dict[str, Any] - Apply deterministic --map rules across scoped collections.
  - applyTriage(self, project_name: str = SpeakerAuditor.DEFAULT_PROJECT, collections: Optional[Sequence[str]] = None, audiox_root: Optional[Path] = None, map_file: Optional[str | Path] = None, dry_run: bool = False) -> Dict[str, Any] - Apply confirmed resolutions from speaker_resolutions.json or map_file.
  - runInteractive(self, project_name: str = SpeakerAuditor.DEFAULT_PROJECT, collections: Optional[Sequence[str]] = None, audiox_root: Optional[Path] = None, input_fn: Callable[[str], str] = input, out_stream: Any = None, dry_run: bool = False) -> Dict[str, Any] - Interactively resolve unknown speakers across flagged meetings.
  - evaluateWaveGate(self, project_name: str = SpeakerAuditor.DEFAULT_PROJECT, collections: Optional[Sequence[str]] = None, queued_items: Optional[Sequence[str]] = None, allow_unknown: bool = False, dry_run: bool = False) -> Dict[str, Any] - Evaluate unknown-speaker warning or synthesis wave blocking gate.
  - stageWaveToBridge(cls, projects_root: Path, wave: Mapping[str, Any], bridge_url: str = DEFAULT_BRIDGE_URL, http_post_fn: Optional[Callable[..., Dict[str, Any]]] = None, mode: str = 'stage', target_selector: str = 'new') -> Dict[str, Any] - Stage a synthesis or transcription wave onto /composer-queue.

### audio/lib/python/mxy/audio/corpus/SpeakerSanitizerServer.py (715 lines, 29,530 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestSpeakerSanitizerServer.py))

- Summary: Loopback HTTP server and Range audio streamer for speaker sanitization.
- WMC Imports: mxy.audio (chunk, core, render), mxy.core (web)
- Class SpeakerSanitizerServer - Serves the loopback speaker sanitizer UI, Range audio, and patch APIs.
  - __init__(self, paths: Optional[core.AudioxWorkspacePaths] = None, project_name: str = DEFAULT_PROJECT, collections: Optional[Sequence[str]] = None, audiox_root: Optional[Path] = None, auditor: Optional[SpeakerAuditor] = None, inferrer: Optional[SpeakerContextInferrer] = None, patcher: Optional[SpeakerPatcher] = None, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, out_stream: Any = None) -> None - Bind workspace paths, speaker collaborators, and loopback endpoint.
  - isLoopbackOrigin(cls, origin: Optional[str]) -> bool - Return True when Origin is absent or targets a loopback host.
  - parseTimestampSec(cls, raw_ts: str) -> int - Parse [MM:SS] or [HH:MM:SS] text into non-negative integer seconds.
  - discoverAudioSources(cls, item_dir: Path) -> Dict[str, Any] - Delegate audio source discovery to TimestampCalibrator.
  - mapTurnAudio(cls, timestamp_str: str, audio_info: Mapping[str, Any]) -> Tuple[str, int] - Map a transcript timestamp to (audio_filename, offset_seconds).
  - resolveItemDir(self, collection: str, item_name: str) -> Optional[Path] - Resolve a contained meeting directory under audiox_root, or None.
  - buildState(self) -> Dict[str, Any] - Audit scoped collections and build the browser UI state payload.
  - getSamples(self, collection: str, item_name: str, speaker: str, offset: int = 0, limit: int = 3) -> Dict[str, Any] - Return paginated dialogue exchanges with audio seek offsets.
  - applySpeakers(self, collection: str, item_name: str, mappings: Mapping[str, str], dry_run: bool = False) -> Dict[str, Any] - Atomically apply confirmed speaker names to transcript and context.
  - dispatchRequest(self, method: str, raw_target: str, headers: Optional[Mapping[str, str]] = None, body: bytes = b'') -> Tuple[int, Dict[str, str], Iterator[bytes]] - Dispatch an HTTP request across UI, state, samples, audio, and apply.
  - writeChunks(wfile: Any, chunks: Iterator[bytes]) -> bool - Stream response chunks to wfile, ignoring normal client disconnects.
  - createHttpServer(self, host: Optional[str] = None, port: Optional[int] = None, bind_and_activate: bool = True) -> ThreadingHTTPServer - Create a loopback ThreadingHTTPServer bound to dispatchRequest.

### audio/lib/python/mxy/audio/corpus/SpeakerTriage.py (536 lines, 20,603 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestSpeakerTriage.py))

- Summary: Consolidated 1-file speaker triage dossier exporter and batch map applier.
- WMC Imports: mxy.audio (core), mxy.core (workspace)
- Class SpeakerTriage - Exports consolidated SPEAKER_TRIAGE.md/JSON dossiers and applies maps.
  - __init__(self, paths: Optional[core.AudioxWorkspacePaths] = None, auditor: Optional[SpeakerAuditor] = None, patcher: Optional[SpeakerPatcher] = None) -> None - Bind AudioxWorkspacePaths, SpeakerAuditor, and SpeakerPatcher.
  - isMetadataNoise(cls, raw_name: str) -> bool - Return True when raw_name is a non-person heading or placeholder.
  - filterCandidateNames(cls, candidates: Sequence[str]) -> List[str] - Canonicalize, filter metadata noise, and dedupe candidate names.
  - extractContextCandidates(cls, context_text: str) -> List[str] - Parse explicit participant/speaker bullets from context.md text.
  - exportTriage(self, project_name: str = SpeakerAuditor.DEFAULT_PROJECT, collections: Optional[Sequence[str]] = None, audiox_root: Optional[Path] = None, sample_limit: int = DEFAULT_SAMPLE_LIMIT, dry_run: bool = False) -> Dict[str, Any] - Export SPEAKER_TRIAGE.md and speaker_resolutions.json per collection.
  - loadResolutionMap(cls, map_path: Path) -> Dict[str, Any] - Load rich JSON, flat JSON, or ItemSlug:Old=New speaker map file.
  - applyTriage(self, project_name: str = SpeakerAuditor.DEFAULT_PROJECT, collections: Optional[Sequence[str]] = None, audiox_root: Optional[Path] = None, map_file: Optional[str | Path] = None, dry_run: bool = False) -> Dict[str, Any] - Apply confirmed resolutions from map_file or collection JSON maps.

### audio/lib/python/mxy/audio/corpus/SummaryRollupBundler.py (77 lines, 2,761 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestSummaryRollupBundler.py))

- Summary: Summary and 5-file brief rollup facade over AnalysisRollupBundler.
- Class SummaryRollupBundler(AnalysisRollupBundler) - Bundles Layer-B1 summary.md briefs with analysis.md Sec-1 fallbacks.
  - discoverCandidates(cls, audiox_root: Path, collections: Optional[Sequence[str]] = None, explicit_items: Optional[Sequence[str | Path]] = None, start_ymd: Optional[str] = None, end_ymd: Optional[str] = None, limit: Optional[int] = None, reverse: bool = False, include_summary: bool = True, include_context: bool = False, require_context: bool = False, include_analysis: bool = False) -> Dict[str, Any] - Discover item briefs reading Layer-B1 summary.md first.
  - bundleToFile(cls, audiox_root: Path, output_path: Optional[Path] = None, collections: Optional[Sequence[str]] = None, explicit_items: Optional[Sequence[str | Path]] = None, start_ymd: Optional[str] = None, end_ymd: Optional[str] = None, limit: Optional[int] = None, reverse: bool = False, include_summary: bool = True, include_context: bool = False, require_context: bool = False, include_analysis: bool = False) -> Dict[str, Any] - Write sentinel-guarded brief rollup reading summary.md first.

### audio/lib/python/mxy/audio/corpus/YtDiarizePipeline.py (575 lines, 23,658 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestYtDiarizePipeline.py))

- Summary: Speaker-attributed YouTube audio diarization wave pipeline orchestrator.
- WMC Imports: mxy.audio (chunk, core), mxy.core (workspace)
- Class YtDiarizePipeline - Upgrades YouTube items from caption_auto to speaker-diarized waves.
  - __init__(self, paths: Optional[core.AudioxWorkspacePaths] = None, slicer: Optional[chunk.YtAudioChunkSlicer] = None, wave_builder: Optional[chunk.ChunkWaveManifestBuilder] = None, http_post_fn: Optional[HttpPostFn] = None) -> None - Bind workspace paths, PTS audio slicer, wave builder, and bridge.
  - normalizeDateBound(cls, raw_date: Optional[str]) -> str - Normalize YYYY-MM-DD or YYYYMMDD date bound into 8-digit YYYYMMDD.
  - resolveItemVideoId(cls, item_dir: Path) -> str - Resolve 11-char YouTube video ID from folder, item_meta, or text.
  - matchesItemQuery(cls, item_dir: Path, item_query: Optional[str]) -> bool - Return True when item_dir matches an item slug, folder, or video ID.
  - discoverItems(self, project_name: str = 'hcip', collections: Optional[Sequence[str]] = None, since: Optional[str] = None, until: Optional[str] = None, item_query: Optional[str] = None) -> List[Dict[str, Any]] - Discover candidate YouTube item folders matching date/slug filters.
  - stampCollectionProvenance(self, project_name: str = 'hcip', collections: Optional[Sequence[str]] = None, since: Optional[str] = None, until: Optional[str] = None, item_query: Optional[str] = None, dry_run: bool = False) -> Dict[str, Any] - Backfill item_meta.json transcript_provenance across matched items.
  - prepareItemWaves(self, project_name: str, collection: str, item_rec: Mapping[str, Any], start_wave_idx: int = 0, chunk_mins: Optional[float] = None, model: Optional[str] = None, gear: Optional[str] = None, force: bool = False, dry_run: bool = False, outputs: Optional[List[str]] = None) -> Dict[str, Any] - Prepare context.md, slice PTS audio chunks, and emit item waves.
  - runPipeline(self, project_name: str = 'hcip', collections: Optional[Sequence[str]] = None, since: Optional[str] = None, until: Optional[str] = None, item_query: Optional[str] = None, limit: Optional[int] = None, chunk_mins: Optional[float] = None, model: Optional[str] = None, gear: Optional[str] = None, stage_next: bool = False, bridge_url: str = BridgeWaveClient.DEFAULT_BRIDGE_URL, force: bool = False, dry_run: bool = False) -> Dict[str, Any] - Execute selective YouTube diarization wave export and optional stage.
  - renderSummaryReport(cls, summary: Mapping[str, Any]) -> str - Render concise <=80-column plain-text pipeline execution report.

### audio/lib/python/mxy/audio/corpus/YtSpeakerHintExtractor.py (624 lines, 20,771 bytes | Test: OK (audio/tests/python/mxy/audio/corpus/TestYtSpeakerHintExtractor.py))

- Summary: YouTube and Moonshots title/description speaker hint extractor.
- WMC Imports: mxy.audio (core), mxy.core (workspace)
- Class YtSpeakerHintExtractor - Extracts host, panelist, and guest speaker hints into context.md.
  - collectionPresetSpeakers(cls, collection: str) -> List[str] - Return canonical preset host and panelist roster for collection.
  - isPlausiblePersonName(cls, candidate: str) -> bool - Return True when candidate is a 2-to-3-word human proper name.
  - parseLegacyFrontmatter(cls, markdown_text: str) -> Dict[str, str] - Extract YAML frontmatter keys and pre-transcript description text.
  - extractTitleGuests(cls, title: str) -> List[str] - Extract named guest candidates from a YouTube episode title.
  - extractDescriptionGuests(cls, description: str) -> List[str] - Extract named guest and panelist candidates from video description.
  - extractChapters(cls, info_meta: Optional[Mapping[str, Any]] = None, description: str = '') -> List[str] - Extract bounded chapter timestamp and title cues for context.md.
  - buildSpeakerHints(cls, collection: str = 'moonshots', title: str = '', description: str = '', folder_name: str = '') -> Dict[str, List[str]] - Combine collection preset panelists with episode title/desc guests.
  - renderContextMarkdown(cls, collection: str, video_meta: Mapping[str, Any], hints: Mapping[str, Sequence[str]], chapters: Sequence[str] = (), existing_context: str = '') -> str - Render canonical context.md with speaker hints and chapter outline.
  - syncItemContext(cls, item_dir: Path, collection: str = 'moonshots', info_meta: Optional[Mapping[str, Any]] = None, dry_run: bool = False, force: bool = False) -> Dict[str, Any] - Extract hints from metadata or caption files and write context.md.

### audio/lib/python/mxy/audio/live/LiveAsrNormalizer.py (225 lines, 8,366 bytes | Test: OK (audio/tests/python/mxy/audio/live/TestLiveAsrNormalizer.py))

- Summary: ASR payload normalizer, chunked-stream decoder, and multipart builder.
- Class LiveAsrNormalizer - Decodes chunked audio frames, builds ASR forms, and normalizes turns.
  - mockAsrAdapter(cls, audio_bytes: bytes, filename: str, content_type: str, speaker_hints: Sequence[str] = ()) -> List[Dict[str, Any]] - Produce deterministic offline diarized segments for dry runs.
  - inferChunkExtension(cls, content_type: str = '', filename: str = '') -> str - Resolve a safe audio file extension from MIME type or filename.
  - decodeChunkedStream(raw_stream: bytes) -> List[bytes] - Decode RFC 7230 HTTP chunked-transfer bytes into frame payloads.
  - normalizeAsrSegments(cls, raw_payload: Any, speaker_hints: Sequence[str] = ()) -> List[Dict[str, Any]] - Normalize Whisper, Parakeet, or Omi outputs into turn dicts.
  - buildMultipartRequest(fields: Mapping[str, str], file_field: str, filename: str, content_type: str, file_bytes: bytes) -> Tuple[bytes, str] - Encode multipart/form-data body and Content-Type header tuple.

### audio/lib/python/mxy/audio/live/LiveTranscriptAppender.py (602 lines, 22,998 bytes | Test: OK (audio/tests/python/mxy/audio/live/TestLiveTranscriptAppender.py))

- Summary: Crash-safe monotonic diarized transcript appender for live sessions.
- WMC Imports: mxy.core (workspace)
- Class LiveTranscriptAppender - Manages live session state, monotonic turns, recovery, and promotion.
  - __init__(self, audiox_root: str | Path, clock_fn: Callable[[], float] = time.time) -> None - Bind target audiox root directory and injectable wall-clock seam.
  - sanitizeSlug(cls, raw_slug: str, fallback: str = 'session', max_len: int = 48) -> str - Normalize raw title or slug into a safe ASCII folder suffix.
  - formatTimestamp(seconds: float) -> str - Format non-negative seconds as bracketed MM:SS or HH:MM:SS.
  - parseTimestamp(raw_ts: str) -> Optional[int] - Parse MM:SS or HH:MM:SS (with or without brackets) into seconds.
  - scrubText(raw_text: str) -> str - Strip inline backticks, em-dashes, and control newlines from text.
  - startSession(self, slug: str = 'session', title: str = '', speakers: Optional[Sequence[str]] = None, session_id: Optional[str] = None) -> Dict[str, Any] - Initialize a new live session directory or resume an active ID.
  - readState(self, session_id: str) -> Dict[str, Any] - Read current session_state.json for session_id or recover state.
  - listSessions(self, status: Optional[str] = None) -> List[Dict[str, Any]] - Return chronologically sorted live session state dictionaries.
  - appendTurns(self, session_id: str, turns: Sequence[Mapping[str, Any]], chunk_offset_sec: float = 0.0, seq: Optional[int] = None) -> Dict[str, Any] - Atomically append monotonic diarized speaker turns to transcript.
  - addBookmark(self, session_id: str, label: str = 'Bookmark', offset_sec: Optional[float] = None, inline: bool = True) -> Dict[str, Any] - Record a 1-tap timestamped bookmark in state and transcript.md.
  - readTail(self, session_id: str, max_chars: int = 12000) -> Dict[str, Any] - Return session state and line-aligned trailing transcript.md text.
  - recoverSession(self, session_id: str) -> Dict[str, Any] - Purge partial staging files and heal state from transcript.md.
  - finalizeSession(self, session_id: str, collection: str = 'meetings', purge_raw_chunks: bool = False) -> Dict[str, Any] - Promote a live session into a standard audiox collection folder.

### audio/lib/python/mxy/audio/live/MetaudioLiveServer.py (513 lines, 19,611 bytes | Test: OK (audio/tests/python/mxy/audio/live/TestMetaudioLiveServer.py))

- Summary: Thread-safe live Opus chunk receiver, ASR adapter, and Omi webhook server.
- Class MetaudioLiveServer - Receives live Opus/WebM/PCM chunks and Omi webhooks into transcript.md.
  - __init__(self, audiox_root: str | Path, appender: Optional[LiveTranscriptAppender] = None, asr_adapter: Optional[AsrCallable] = None, asr_endpoint: str = '', asr_model: str = DEFAULT_ASR_MODEL, asr_api_key: str = '', asr_timeout_sec: float = DEFAULT_ASR_TIMEOUT_SEC, http_post_fn: Optional[HttpPostCallable] = None, clock_fn: Callable[[], float] = time.time, default_speakers: Sequence[str] = ()) -> None - Initialize live receiver, session lock, appender, and ASR seams.
  - mockAsrAdapter(audio_bytes: bytes, filename: str, content_type: str, speaker_hints: Sequence[str] = ()) -> List[Dict[str, Any]] - Produce deterministic offline diarized segments for dry runs.
  - inferChunkExtension(content_type: str = '', filename: str = '') -> str - Resolve a safe audio file extension from MIME type or filename.
  - decodeChunkedStream(raw_stream: bytes) -> List[bytes] - Decode RFC 7230 HTTP chunked-transfer bytes into frame payloads.
  - normalizeAsrSegments(cls, raw_payload: Any, speaker_hints: Sequence[str] = ()) -> List[Dict[str, Any]] - Normalize Whisper, Parakeet, or Omi outputs into turn dicts.
  - startSession(self, slug: str = 'session', title: str = '', speakers: Optional[Sequence[str]] = None, session_id: Optional[str] = None) -> Dict[str, Any] - Start or resume a live session and bind it as active.
  - stopSession(self, session_id: Optional[str] = None, collection: str = 'meetings', finalize: bool = True, purge_raw_chunks: bool = False) -> Dict[str, Any] - Stop an active live session and optionally finalize to collection.
  - getStatus(self, session_id: Optional[str] = None, max_tail_chars: int = 6000) -> Dict[str, Any] - Return live server status, active session tail, and catalog.
  - addBookmark(self, label: str = 'Bookmark', session_id: Optional[str] = None, offset_sec: Optional[float] = None) -> Dict[str, Any] - Append a 1-tap wrist or mobile bookmark to the active session.
  - ingestAudioChunk(self, audio_bytes: bytes, session_id: Optional[str] = None, content_type: str = 'audio/ogg; codecs=opus', filename: str = '', seq: Optional[int] = None, chunk_offset_sec: Optional[float] = None, duration_sec: Optional[float] = None) -> Dict[str, Any] - Persist one raw audio frame, run ASR diarization, and append turns.
  - ingestChunkedStream(self, raw_stream: bytes, session_id: Optional[str] = None, content_type: str = 'audio/ogg; codecs=opus', start_seq: Optional[int] = None) -> Dict[str, Any] - Decode an HTTP chunked-transfer stream and ingest each frame.
  - ingestOmiWebhook(self, payload: Mapping[str, Any] | Sequence[Any] | bytes, session_id: Optional[str] = None, content_type: str = 'application/json') -> Dict[str, Any] - Ingest Omi BLE pendant JSON segments or raw audio packets.

### audio/lib/python/mxy/audio/live/MetaudioWebPortal.py (643 lines, 23,663 bytes | Test: OK (audio/tests/python/mxy/audio/live/TestMetaudioWebPortal.py))

- Summary: BorgWebServer portal mounting audio/web PWA and /api/live endpoints.
- WMC Imports: mxy.audio (core), mxy.core (web)
- Class MetaudioWebPortal - Composes BorgWebServer with authenticated live Opus and co-pilot APIs.
  - __init__(self, domain_project: str = 'hcip', projects_root: Optional[str | Path] = None, explicit_audio_root: Optional[str | Path] = None, web_root: Optional[str | Path] = None, blob_store: Optional[web.BlobStoreAdapter] = None, auth: Optional[web.OidcAndMagicLinkAuth] = None, policy: Optional[web.RolePolicyEngine] = None, secret_key: str = '', trigger_token: str = '', live_server: Optional[MetaudioLiveServer] = None, copilot: Optional[WarmKvVoiceCopilot] = None, catalog_items: Optional[Sequence[Mapping[str, Any]]] = None, cli_runner: Optional[Callable[[List[str], float], Tuple[int, str, str]]] = None, clock_fn: Callable[[], float] = time.time, cors_origin: str = '*') -> None - Bind workspace paths, RBAC auth, BorgWebServer, and live services.
  - buildDefaultPolicy(cls) -> web.RolePolicyEngine - Create default RolePolicyEngine with advisor and recorder roles.
  - issueTriggerToken(self, email: str = 'operator@local', roles: Sequence[str] = ('recorder',), ttl_sec: int = 86400 * 30) -> str - Mint an HS256 Bearer session token for Watch and Pixel clients.
  - rewriteBorgAlias(cls, raw_target: str) -> Optional[str] - Rewrite GFE-safe /api/* aliases into canonical BorgWebServer paths.
  - authenticateLiveRequest(self, headers: Mapping[str, str], query_map: Mapping[str, List[str]]) -> Dict[str, Any] - Authenticate a live API call via trigger token or OIDC/magic link.
  - dispatchLiveApi(self, verb: str, path: str, norm_hdrs: Mapping[str, str], query_map: Mapping[str, List[str]], body: bytes) -> Tuple[int, Dict[str, str], Iterator[bytes]] - Authorize and execute /api/live/* endpoints with JSON errors.
  - dispatchRequest(self, method: str, raw_target: str, headers: Optional[Mapping[str, str]] = None, body: bytes = b'') -> Tuple[int, Dict[str, str], Iterator[bytes]] - Dispatch HTTP requests across /api/live/*, aliases, and Borg.
  - createHttpServer(self, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, bind_and_activate: bool = True) -> ThreadingHTTPServer - Create a ThreadingHTTPServer bound to this MetaudioWebPortal.

### audio/lib/python/mxy/audio/live/WarmKvVoiceCopilot.py (527 lines, 20,440 bytes | Test: OK (audio/tests/python/mxy/audio/live/TestWarmKvVoiceCopilot.py))

- Summary: Warm-KV prefix-pinned spoken co-pilot and injectable TTS synthesizer.
- WMC Imports: mxy.audio (core), mxy.core (workspace)
- Class WarmKvVoiceCopilot - Combines byte-stable domain prefixes with live transcripts for Q&A.
  - __init__(self, audiox_root: Optional[str | Path] = None, paths: Optional[core.AudioxWorkspacePaths] = None, appender: Optional[LiveTranscriptAppender] = None, system_charter: Optional[str] = None, chat_adapter: Optional[ChatCallable] = None, chat_endpoint: str = '', chat_model: str = DEFAULT_CHAT_MODEL, chat_api_key: str = '', tts_adapter: Optional[TtsCallable] = None, tts_endpoint: str = '', tts_model: str = DEFAULT_TTS_MODEL, tts_voice: str = DEFAULT_TTS_VOICE, tts_api_key: str = '', tts_response_format: str = 'opus', http_post_fn: Optional[HttpPostCallable] = None, timeout_sec: float = DEFAULT_TIMEOUT_SEC, clock_fn: Callable[[], float] = time.time) -> None - Initialize Warm-KV prefix cache, live appender, chat, and TTS.
  - computePrefixHash(prefix_text: str) -> str - Compute deterministic 16-hex SHA-256 digest of a pinned prefix.
  - scrubSpokenText(cls, raw_text: str) -> str - Clean raw LLM Markdown output into smooth zero-backtick speech.
  - mockTtsWav(spoken_text: str, sample_rate: int = 16000) -> Tuple[bytes, str] - Synthesize a deterministic offline 16-bit mono RIFF WAV buffer.
  - mockChatAdapter(cls, messages: Sequence[Mapping[str, str]]) -> str - Return a deterministic offline spoken answer from trailing prompt.
  - discoverProjectContextFiles(cls, paths: core.AudioxWorkspacePaths, project_name: Optional[str] = None, audio_root: Optional[Path] = None, extra_files: Sequence[str | Path] = ()) -> List[Path] - Resolve ordered primer, context specs, and extra dossier files.
  - loadPinnedPrefix(self, extra_files: Sequence[str | Path] = (), force_reload: bool = False) -> Dict[str, Any] - Build or return cached byte-stable prefix context and SHA-256 hash.
  - buildMessages(self, question: str, session_id: Optional[str] = None, max_tail_chars: int = 8000, extra_files: Sequence[str | Path] = ()) -> Dict[str, Any] - Compose prefix-pinned system message and dynamic user prompt.
  - synthesizeSpeech(self, spoken_text: str, voice: str = '') -> Dict[str, Any] - Generate TTS audio bytes and base64 payload via adapter or HTTP.
  - ask(self, question: str, session_id: Optional[str] = None, include_tts: bool = True, voice: str = '', max_tail_chars: int = 8000, extra_files: Sequence[str | Path] = ()) -> Dict[str, Any] - Query the prefix-pinned co-pilot and optionally synthesize speech.

### audio/lib/python/mxy/audio/render/ConversationDomBuilder.py (612 lines, 23,655 bytes | Test: OK (audio/tests/python/mxy/audio/render/TestConversationDomBuilder.py))

- Summary: DOM tree, inline Markdown, and block HTML builders for conversation.html.
- Class ConversationDomBuilder - Renders parsed conversation blocks and section trees into HTML5 nodes.
  - renderInline(cls, raw_text: str, turn_seconds: Sequence[int] = (), link_timestamps: bool = True, style_stage_cues: bool = False) -> str - Render inline Markdown while stripping all matched single backticks.
  - buildSectionTree(cls, blocks: Sequence[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]] - Arrange flat blocks into (preamble_blocks, nested_section_nodes).
  - computeSectionMetrics(cls, sec_node: Dict[str, Any]) -> Dict[str, int] - Recursively compute subsection, table-row, and dialogue-turn counts.
  - speakerColorClass(cls, speaker: str, speaker_map: Dict[str, str]) -> str - Assign a stable speaker accent CSS class per participant.
  - renderListGroups(cls, groups: Sequence[Dict[str, Any]], turn_seconds: Sequence[int]) -> str - Render nested unordered and ordered list groups recursively.
  - renderLeafBlock(cls, blk: Dict[str, Any], turn_seconds: Sequence[int], seen_ts_ids: Dict[int, int], speaker_map: Dict[str, str]) -> str - Render a single non-section parsed Markdown block into HTML.
  - renderSectionNode(cls, sec_node: Dict[str, Any], turn_seconds: Sequence[int], seen_ts_ids: Dict[int, int], speaker_map: Dict[str, str], collapse_transcript: bool = False) -> str - Render a collapsible details card and all nested subsections.
  - renderTocNodes(cls, nodes: Sequence[Dict[str, Any]], max_depth: int = 3) -> str - Render hierarchical left-rail Table of Contents links.
  - extractHeaderMetadata(cls, roots: Sequence[Dict[str, Any]], source_path: Optional[Path] = None, resolved_target_name: str = '') -> Dict[str, str] - Infer item title, formatted date, collection slug, and spec version.

### audio/lib/python/mxy/audio/render/ConversationHtmlRenderer.py (402 lines, 15,203 bytes | Test: OK (audio/tests/python/mxy/audio/render/TestConversationHtmlRenderer.py))

- Summary: Standalone collapsible HTML5 renderer for audiox conversation.md artifacts.
- WMC Imports: mxy.audio (core), mxy.core (workspace)
- Class ConversationHtmlRenderer - Compiles conversation.md into collapsible, backtick-cleaned HTML5.
  - parseTimestampSeconds(raw_ts: str) -> int - Convert MM:SS or HH:MM:SS into integer seconds.
  - resolveNearestTurnSecond(target_sec: int, turn_seconds: Sequence[int]) -> Optional[int] - Return the largest recorded transcript turn second <= target_sec.
  - stripSingleMatchedBackticks(cls, text: str) -> str - Strip matched single backticks while preserving 2+ backticks.
  - renderInline(cls, raw_text: str, turn_seconds: Sequence[int] = (), link_timestamps: bool = True, style_stage_cues: bool = False) -> str - Render inline Markdown while stripping all matched single backticks.
  - splitTableRow(cls, line: str) -> List[str] - Split a Markdown pipe-table row into cells respecting backticks.
  - parseMarkdownBlocks(cls, markdown_text: str) -> List[Dict[str, Any]] - Parse conversation.md text into structured block dictionaries.
  - buildSectionTree(cls, blocks: Sequence[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]] - Arrange flat blocks into (preamble_blocks, nested_section_nodes).
  - renderMarkdownToHtml(cls, markdown_text: str, title: Optional[str] = None, source_path: Optional[Path] = None, resolved_target_name: str = '', collapse_transcript: bool = False) -> str - Convert raw conversation.md content into a standalone HTML5 string.
  - resolveConversationInput(cls, raw_target: str | Path, paths: Optional[core.AudioxWorkspacePaths] = None, project_name: Optional[str] = None) -> Tuple[Path, Path, str] - Resolve raw_target into (lexical_md, read_md, resolved_ver_name).
  - discoverConversationDirs(cls, root_or_col: Path) -> List[Path] - Discover item directories under root_or_col with conversation files.
  - renderFile(cls, input_target: str | Path, output_path: Optional[str | Path] = None, paths: Optional[core.AudioxWorkspacePaths] = None, project_name: Optional[str] = None, collapse_transcript: bool = False) -> Dict[str, Any] - Render a conversation.md or item directory atomically to HTML5.

### audio/lib/python/mxy/audio/render/ConversationHtmlTheme.py (452 lines, 23,871 bytes | Test: OK (audio/tests/python/mxy/audio/render/TestConversationHtmlTheme.py))

- Summary: Sanitizer-safe HTML5 shell, CSS theme, and client JS for conversation.html.
- Class ConversationHtmlTheme - Builds HTML5 elements, CSS stylesheets, client JS, and shell template.
  - buildElement(tag: str, body: str = '', **attrs: Any) -> str - Build an HTML element string without raw angle brackets in source.
  - expandTags(cls, template: str) -> str - Convert [[tag ...]] tokens in template strings into HTML tags.
  - renderThemeVariablesCss(cls) -> str - Return light/dark CSS custom properties and base document resets.
  - renderLayoutChromeCss(cls) -> str - Return sticky topbar, search controls, TOC rail, and hero CSS.
  - renderSectionCardCss(cls) -> str - Return collapsible section card, summary bar, and pillar badge CSS.
  - renderContentCss(cls) -> str - Return prose, table, transcript stream, code, and media-query CSS.
  - renderClientScript(cls) -> str - Return client-side theme, disclosure, jump-link, and filter JS.
  - buildShellTemplate(cls) -> str - Assemble and expand the standalone HTML5 shell template.

### audio/lib/python/mxy/audio/render/ConversationMarkdownParser.py (514 lines, 19,280 bytes | Test: OK (audio/tests/python/mxy/audio/render/TestConversationMarkdownParser.py))

- Summary: Markdown block lexer and timestamp helpers for audiox conversation.md.
- Class ConversationMarkdownParser - Parses conversation.md into structured blocks and resolves timestamps.
  - parseTimestampSeconds(raw_ts: str) -> int - Convert MM:SS or HH:MM:SS into integer seconds.
  - resolveNearestTurnSecond(target_sec: int, turn_seconds: Sequence[int]) -> Optional[int] - Return the largest recorded transcript turn second <= target_sec.
  - stripSingleMatchedBackticks(cls, text: str) -> str - Strip matched single backticks while preserving 2+ backticks.
  - splitTableRow(cls, line: str) -> List[str] - Split a Markdown pipe-table row into cells respecting backticks.
  - parseMarkdownBlocks(cls, markdown_text: str) -> List[Dict[str, Any]] - Parse conversation.md text into structured block dictionaries.

### audio/lib/python/mxy/audio/render/ConversationSectionLayout.py (222 lines, 8,986 bytes | Test: OK (audio/tests/python/mxy/audio/render/TestConversationSectionLayout.py))

- Summary: Pillar classifier and collapsible disclosure policy for conversation.html.
- Class ConversationSectionLayout - Classifies 5-file conversation pillars and computes disclosure state.
  - classifyPillar(cls, title: str, body_hint: str = '') -> Tuple[str, str] - Classify an H1 section title and body hint into (kind, badge).
  - shouldExpandSection(cls, pillar_kind: str, level: int, root_index: int = 0, has_summary_pillar: bool = True, collapse_transcript: bool = True) -> bool - Return True when a disclosure node renders expanded by default.
  - annotateSectionRoots(cls, roots: Sequence[Dict[str, Any]], collapse_transcript: bool = True) -> List[Dict[str, Any]] - Classify root pillars and set default_open across the section tree.
  - computeNodeMetrics(cls, sec_node: Dict[str, Any]) -> Dict[str, int] - Count nested subsections and transcript dialogue turns in sec_node.
  - computeTreeMetrics(cls, roots: Sequence[Dict[str, Any]]) -> Dict[str, int] - Aggregate total root pillars, nested subsections, and turns.

### audio/lib/python/mxy/audio/render/SpeakerSanitizerHtml.py (530 lines, 28,179 bytes | Test: OK (audio/tests/python/mxy/audio/render/TestSpeakerSanitizerHtml.py))

- Summary: Zero-CDN HTML5 speaker sanitizer workbench renderer for mxy.audio.
- Class SpeakerSanitizerHtml - Renders the sanitizer-safe zero-CDN HTML5 speaker sanitizer page.
  - escape(value: Any) -> str - Escape arbitrary text safely for HTML body and attribute contexts.
  - openTag(cls, name: str, attrs: Optional[Mapping[str, Any]] = None) -> str - Build an opening HTML5 tag without raw angle brackets in source.
  - closeTag(name: str) -> str - Build a closing HTML5 tag without raw angle brackets in source.
  - wrapTag(cls, name: str, body: str = '', attrs: Optional[Mapping[str, Any]] = None) -> str - Wrap body content inside matching opening and closing HTML5 tags.
  - renderCss(cls) -> str - Return complete zero-CDN CSS stylesheet for the speaker sanitizer.
  - renderClientJs(cls, api_base: str = '') -> str - Return complete zero-CDN client JS for audio playback and patching.
  - renderBody(cls, title: str = DEFAULT_TITLE, project: str = 'hcip') -> str - Return the HTML5 body markup for the speaker sanitizer workbench.
  - renderPage(cls, title: str = DEFAULT_TITLE, project: str = 'hcip', api_base: str = '') -> str - Render the complete standalone zero-CDN HTML5 speaker sanitizer page.

## 3. JavaScript Extension & Library Modules

### audio/lib/javascript/mxy/audio/AudioxBridgeClient.js (204 lines, 6,615 bytes | Test: OK (audio/tests/javascript/mxy/audio/TestAudioxBridgeClient.js))

- Summary: Localhost HTTP companion bridge client for FFmpeg audio preparation, progress
- Class AudioxBridgeClient
  - constructor(opts = {})
  - async ping(timeoutMs = AudioxConfig.NETWORK.BRIDGE_PING_TIMEOUT_MS)
  - async syncSymlinks(projectId, itemRelDir = "")
  - async prepareAudio({ projectId, relSourcePath, chunkMins = AudioxConfig.CHUNKING.DEFAULT_DURATION_MINS, overlapSecs = AudioxConfig.CHUNKING.DEFAULT_OVERLAP_SECS, })
  - static isFreshProgressPayload(prog, minUpdatedAtSec = 0, expectedJobId = "")
  - async waitForFfmpegCompletion({ projectId, relDirForBridge, itemHandle = null, bridgeOnline = true, minUpdatedAtSec = 0, expectedJobId = "", pollIntervalMs = AudioxConfig.POLLING.FFMPEG_POLL_INTERVAL_MS, maxWaitMs = AudioxConfig.POLLING.FFMPEG_MAX_WAIT_MS, isCancelled = () => false, onProgress = () => {}, })

### audio/lib/javascript/mxy/audio/AudioxConfig.js (536 lines, 20,338 bytes | Test: OK (audio/tests/javascript/mxy/audio/TestAudioxConfig.js))

- Summary: Centralized immutable configuration, status enums, 4-mode batch enums,
- Class AudioxConfig - Central configuration constants and versioned artifact helpers for audiox v2.8.
  - static formatVersionedFilename(stem, version) - Formats a generic versioned Markdown filename such as details_v11.md or actions_v11.md.
  - static formatDetailsFilename(version = null, opts = {}) - Formats details_v{VER}.md when version is given, or unversioned details.md.
  - static formatUnversionedDetailsFilename(scope = "") - Formats unversioned details.md or scoped details-{scope}.md filename.
  - static formatRollupDetailsFilename(scope = "rollup", version = null, opts = {}) - Formats unversioned details-{scope}.md (or versioned _v{VER}.md when requested).
  - static formatSynthesisPartialFilename(version = null, opts = {}) - Formats synthesis.partial.md (unversioned) or synthesis_v{VER}.partial.md.
  - static formatResumeBundleFilename(version = null, opts = {}) - Formats synthesis_resume_bundle.md or synthesis_resume_bundle_v{VER}.md.
  - static resolveMaxItemsForBatchMode(itemsPerPrompt, batchMode = BATCH_MODE.FULL_SUMMARY_AND_ACTIONS) - Clamps itemsPerPrompt against the per-mode batch packing ceiling.
  - static mergeDirectoryContext(rawJsonObj) - Merges speaker and domain vocabulary defaults from raw audiox JSON configuration.
  - static normalizeContextAttachmentSpec(rawEntry) - Normalizes a string or object contextAttachment entry into multi-candidate form.
  - static normalizeProjectConfig(rawObj, fallbackProjectId = AudioxConfig.DEFAULTS.PROJECT_ID) - Normalizes audiox_project.json including versionSources, candidates, and profiles.
- Public Functions:
  - rawJsonObjIsObject(val) - Checks whether val is a non-null object reference.

### audio/lib/javascript/mxy/audio/AudioxItemInspector.js (595 lines, 26,719 bytes | Test: OK (audio/tests/javascript/mxy/audio/TestAudioxItemInspector.js))

- Summary: Item folder inspector enforcing unversioned summary.md + versioned details_vN.md
- Class AudioxItemInspector - Inspects item folders, manages context.md vs context.proposed.md, and writes syntheses.
  - static classifyItemFiles(itemName, fileSizesInput, targetVersion, itemMeta = null) - Classifies item status across 5-file (analysis.md + summary.md + details.md) and legacy layouts.
  - static async inspectItemDir(collectionDirHandle, itemName, targetVersion) - Inspects an item directory handle and parses Layer-A and Layer-B headers.
  - static async scanCollectionItems(collectionDirHandle, targetVersion) - Scans collection item subdirectories and aggregates status counts.
  - static filterBatchQueue(itemDescriptors, opts = {}) - Filters and orders eligible item descriptors for the 4-mode batch queue.
  - static async setItemArchived(collectionDirHandle, itemName, archived) - Updates item_meta.json archived status for itemName inside collectionDirHandle.
  - static async readItemContext(collectionDirHandle, itemName) - Reads strictly human-attested context.md (never reading unpromoted context.proposed.md).
  - static async readItemProposedContext(collectionDirHandle, itemName) - Reads optional LLM-proposed context.proposed.md without treating it as attested context.md.
  - static async writeItemProposedContext(collectionDirHandle, itemName, proposedMd) - Persists context.proposed.md without auto-renaming or overwriting human context.md.
  - static async writeItemContext(collectionDirHandle, itemName, contextMd) - Writes human-attested context.md and refreshes regular conversation.md.
  - static async readItemAnalysis(collectionDirHandle, itemName) - Reads analysis.md (>=200 B) first, falling back to legacy Layer-A summary.md.
  - static async readItemSummary(collectionDirHandle, itemName) - Reads human brief summary.md first, falling back to analysis.md when absent.
  - static async readFusedSummaryPayload(collectionDirHandle, itemName) - Reads and fuses human-attested context.md + analysis.md (or legacy summary.md) for Layer B.
  - static async readItemLayerB(collectionDirHandle, itemName, version = null) - Reads unversioned details.md first, falling back to legacy _vN.md files.
  - static async readItemTranscript(collectionDirHandle, itemName) - Reads verbatim transcript.md with fallback extraction from conversation.md.
  - static async writeSummaryOnly(collectionDirHandle, itemName, summaryMd, opts = {}) - Writes stamped summary.md (or analysis.md via opts.targetAnalysis) and conversation.md.
  - static async writeVersionedSynthesis(collectionDirHandle, itemName, version, summaryMd, layerBMd, transcriptMd, contextMd = null, opts = {}) - Promotes legacy Layer-A summary, rotates stale details, and writes synthesis + conversation.md.

### audio/lib/javascript/mxy/audio/AudioxProjectCatalog.js (750 lines, 30,749 bytes | Test: OK (audio/tests/javascript/mxy/audio/TestAudioxProjectCatalog.js))

- Summary: Multi-project workspace, context-attachment (with primerAttachment auto-loader
- Class AudioxProjectCatalog - Resolves audiox project descriptors, primer/spec attachments, and rollup bundles.
  - static async tryGetDirectory(parentHandle, name) - Safely opens a child directory handle without creating missing directories.
  - static async hasFile(dirHandle, filename) - Returns true when dirHandle contains a regular file named filename.
  - static async inspectPickedHandle(pickedHandle) - Inspects a picked directory across workspace, project, or audiox roots.
  - static async detectProjectVersion(dataDirHandle, prefix = "hcip_", defaultVer = AudioxConfig.DEFAULTS.TARGET_VERSION, opts = {}) - Detects active project version from manifests or _v<N> files.
  - static async loadProjectDescriptor(projectEntry) - Loads project config, detected version, and collection handles.
  - static classifyRollupFilename(rollupFilename) - Classifies a rollup_*.md filename into summaries, context, or context_summaries.
  - static deriveRollupDetailsFilename(rollupFilename, targetVersion, basePrefixOrOpts = AudioxConfig.FILES.LAYER_B_STEM, opts = {}) - Derives canonical unversioned details-{scope}.md rollup filename.
  - static deriveRollupActionsFilename(rollupFilename, targetVersion, opts = {}) - Derives rollup output filename, defaulting to details-{scope}.md.
  - static async scanRollupBundles(audioxDirHandle) - Scans audioxDirHandle for sorted rollup_*.md bundles.
  - static hydrateAttachmentPattern(pattern, version, projectId = "") - Replaces {VER} and {PROJECT} placeholders in an attachment pattern.
  - static toUploadSafeAttachmentName(relPath) - Converts a relative workspace path into a Gemini-safe upload attachment filename.
  - static async loadPrimerAttachment(projectEntry, projectConfig) - Auto-loads the version-free entity primerAttachment configured for the project.
  - static formatContextPackFilename(projectId = AudioxConfig.DEFAULTS.PROJECT_ID, targetVersion = AudioxConfig.DEFAULTS.TARGET_VERSION) - Formats deterministic '{project}_v{VER}_context_pack.txt' filename.
  - static buildContextPack(rawFiles, opts = {}) - Bundles context files into 1 deterministic pack with SHA receipts.
  - static ensureContextPack(filesInput, opts = {}) - Consolidates attachments into <= 1 context pack upload chip.
  - static async loadContextAttachments(projectEntry, projectConfig, targetVersion, opts = {}) - Loads context specs and packs them into <= 1 deterministic chip.

### audio/lib/javascript/mxy/audio/BatchAndRollupRunner.js (609 lines, 22,993 bytes | Test: OK (audio/tests/javascript/mxy/audio/TestBatchAndRollupRunner.js) | Frozen Monolith: 0 net growth (ratchet <= 830L))

- Summary: Orchestrates 4-mode multi-item batch runs (FULL_SUMMARY_AND_ACTIONS,
- Class BatchAndRollupRunner
  - constructor(opts = {})
  - static resolveParseOptionsForMode(batchMode)
  - async runBatchQueue(ctx, skipModelCheck = false) - Executes 4-mode multi-item packed batch synthesis with <= 2 upload chips per turn.
  - async runRollupBundle(ctx, skipModelCheck = false) - Executes cross-collection rollup synthesis with <= 2 upload chips and epoch stamping.
  - async harvestLastTurn(ctx)

### audio/lib/javascript/mxy/audio/BatchCaptureParser.js (316 lines, 13,160 bytes | Test: OK (audio/tests/javascript/mxy/audio/TestBatchCaptureParser.js))

- Summary: Multi-item pack builder (with context.md + summary.md fusion), 24-slot
- Class BatchCaptureParser - Builds multi-item packs, parses details_vN/actions_vN blocks, and sanitizes QA_INDEX JSON.
  - static generateHexToken(len = 6) - Generates a random uppercase hexadecimal nonce of length len.
  - static armTurn1OneTimePad(primaryFileSpec, slotCount = AudioxConfig.BATCH.PAD_SLOT_COUNT) - Wraps primaryFileSpec with a 24-slot positional One-Time-Pad at head and EOF.
  - static verifyTurn1PadEcho(rawResponse, slotSpec) - Verifies that rawResponse echoes the expected Turn-1 head and EOF pad tokens.
  - static extractPackEofSentinel(markdownContent) - Extracts the 6..16-hex AUDIOX_PACK_EOF_SENTINEL token from a packed Markdown file.
  - static verifyPackEofEcho(rawResponse, expectedPackSentinel) - Verifies that rawResponse echoes the expected PackEof anti-truncation sentinel.
  - static formatPackFilename(packIndex = 1, prefix = "transcripts_pack") - Formats a numbered batch pack filename such as transcripts_pack_01.md.
  - static selectNextPack(queuedItems, sizeMap = new Map(), opts = {}) - Selects the next bounded slice of queued items within maxItems and maxPackKb.
  - static fuseContextAndSummary(contextMd, summaryMd) - Fuses human-attested context.md above summary.md or transcript.md for multi-version runs.
  - static buildTranscriptPack(itemPayloads, packIndex = 1, opts = {}) - Builds a multi-transcript, multi-analysis, or multi-summary pack with PackEof.
  - static extractImmutablePrefix(itemName) - Extracts the immutable date+ID prefix of a YouTube or meeting item folder name.
  - static resolveItemDirMatch(rawDirSegment, expectedItemNames) - Matches a raw directory segment from [FILE:...] against expectedItemNames safely.
  - static classifyArtifactLeaf(leafFilename, targetVersion) - Classifies a FILE leaf into analysis, summary, details, actions, or context.
  - static extractProposedContextBlock(markdownText) - Extracts and removes optional CONTEXT_PROPOSED blocks from Markdown text.
  - static sanitizeQaIndexBlocks(markdownText) - Sanitizes RECORDS_JSONL, QA_INDEX, and CHAT_GEMS_INDEX into clean JSON.
  - static parseMultiFileOutput(rawResponse, expectedItemNames, targetVersion, opts = {}) - Parses multi-item 5-file analysis.md, summary.md, details.md, and context.
  - static parseRollupFileOutput(rawResponse, expectedFilename, opts = {}) - Extracts, sanitizes, and stamps a details-{scope}.md rollup output block.

### audio/lib/javascript/mxy/audio/ChunkMetadataParser.js (654 lines, 25,170 bytes | Test: OK (audio/tests/javascript/mxy/audio/TestChunkMetadataParser.js))

- Summary: Pure parser for audio chunk filenames, cumulative [MM:SS] offsets, 0-based
- Class ChunkMetadataParser
  - static formatCumulativeMMSS(totalSecs)
  - static parseChunkFilename(filename, recordingDirName = "")
  - static parseVersionedArtifactFilename(filename)
  - static extractTimestampRangeFromMarkdown(mdText)
  - static extractLastTimestampFromMarkdown(mdText)
  - static normalizeChunkTranscriptTimestamps(mdText, chunk = null) - Normalizes chunk transcript timestamps in two monotonic passes:
  - static isNoFurtherSpeechNotice(cleanedMd, rawResponse = "")
  - static inferChunkPartIndexFromTranscript(cleanedMd, chunks = [], rawResponse = "")
  - static validateChunkTranscriptOutput(cleanedMd, rawResponse = "", chunk = null)
  - static formatPartSectionHeader(chunk)
  - static formatItemContextSection(contextMd)
  - static prependItemContextToDocument(contextMd, documentMd)
  - static trimBrokenTrailingLineIfAborted(text, wasAbortedMidStream)
  - static getLastLinesFromText(rawText, lineCount = AudioxConfig.VALIDATION.BOUNDARY_STITCH_LINE_COUNT)
  - static extractOuterMarkdownBlock(rawResponse)
  - static splitSynthesisIntoSections(rawSynthesisMd) - Splits single-turn synthesis output across 5-file FILE tags or split markers.
  - static extractVerbatimTranscriptFromConversation(conversationMd)
  - static isPartialArtifactFilename(filename)
  - static isProtectedFilename(filename) - Returns true when filename is a permanent source or synthesis artifact.
  - static isRemovableIntermediateFilename(filename)
  - static hasAudioFootprint(filenames)
  - static evaluateCleanEligibility(fileSizesInput) - Evaluates two-tier chunk cleanup invariants across unversioned details.md and legacy _vN artifacts.

### audio/lib/javascript/mxy/audio/GeminiDomRunner.js (550 lines, 26,713 bytes | Test: OK (audio/tests/javascript/mxy/audio/TestGeminiDomRunner.js))

- Summary: Chrome MV3 MAIN-world Gemini DOM runner for audiox (v2.6.2), reusing mounted
- Class GeminiDomRunner - Executes MAIN-world Gemini DOM commands and escalates unfocused .m4a uploads via CdpTabKeepAwake.
  - static getMainWorldUnthrottler() - Returns the self-contained MAIN-world unthrottler and runtime bootstrap function.
  - static getInPageRunner() - Returns the self-contained MAIN-world AudioX pageRunner function.
  - static async pageRunner(msg) - Runs _geminiPageRunner directly inside the current JavaScript context for unit tests.
  - static async sendToTab(tabId, payload, scriptingApi = globalThis.chrome?.scripting, opts = {}) - Executes _geminiPageRunner in MAIN world with single-shot CDP .m4a upload escalation on unfocused tabs.

### audio/lib/javascript/mxy/audio/GeminiTurnCoordinator.js (635 lines, 22,193 bytes | Test: OK (audio/tests/javascript/mxy/audio/TestGeminiTurnCoordinator.js))

- Summary: Manages window-scoped pinned Gemini tab resolution, 24-slot Turn-1 One-Time-Pad
- Class GeminiTurnCoordinator
  - constructor(opts = {})
  - static createEmptyBatchSession(projectKey = "")
  - resetBatchSession(projectKey = "")
  - async sleepCancellable(totalMs, isCancelled = () => false)
  - formatLockedTabLabel()
  - getNewChatUrl(currentTabUrl)
  - async resolveLockedTab()
  - async navigateFreshChat(tabId, currentTabUrl, stepId = "SYNTHESIS", statusText = "NEW CHAT...")
  - async verifyOrSelectModel({ tabId, desiredModel, verifyOnly = false, stepId = "SYNTHESIS" })
  - async preparePadGuardedTurn({ tab, desiredModel, needContext, preloadedContextFiles, incomingPackChars, sessionProjectKey, skipModelCheck = false, confirmedCurrentTurn = false, verifyOnly = false, stepId = "SYNTHESIS", })
  - recordCompletedBatchTurn({ reusingChatContext, contextTotalChars, packChars, outputChars })
  - armAttachmentContinueResume() - Marks that the pipeline halted on ATTACHMENT_FAILED so Continue preserves staged chips.
  - clearAttachmentContinueResume() - Clears any pending ATTACHMENT_FAILED resume state when starting a fresh run.
  - activateAttachmentResumeIfPending(skipModelCheck = false) - Consumes pending ATTACHMENT_FAILED state on Continue so the next turn reuses staged tray chips.
  - async syncTabKeepAwake(tabId, active = true, opts = {}) - Synchronizes MV3 chrome.debugger focus/screencast keep-awake on tabId via background.js.
  - async stageUploadAndSend({ tabId, files, prompt, stepId = "SYNTHESIS", subPartIdx = 0, existingChars = 0, preserveExistingAttachments = false, isCancelled = () => false, uploadMaxWaitMs = AudioxConfig.POLLING.UPLOAD_MAX_WAIT_MS, uploadPollMs = AudioxConfig.POLLING.UPLOAD_POLL_INTERVAL_MS, }) - Stages attachments and prompt (escalating once via CDP when unfocused) and polls until Send starts.
  - async pollForTurnCompletion({ tabId, beforeFp, stepId = "SYNTHESIS", subPartIdx = 0, isCancelled = () => false, pollIntervalMs = AudioxConfig.POLLING.TURN_POLL_INTERVAL_MS, hardTimeoutMs = AudioxConfig.POLLING.TURN_HARD_TIMEOUT_MS, stallTimeoutMs = AudioxConfig.POLLING.STREAM_STALL_TIMEOUT_MS, thinkingHangTimeoutMs = AudioxConfig.POLLING.THINKING_HANG_TIMEOUT_MS, })

### audio/lib/javascript/mxy/audio/ItemSynthesisStore.js (487 lines, 19,974 bytes | Test: OK (audio/tests/javascript/mxy/audio/TestItemSynthesisStore.js))

- Summary: Persistence collaborator for 5-file audiox syntheses (analysis.md, zero-JSONL
- Class ItemSynthesisStore - Manages 5-file synthesis reads, legacy promotion, epoch rotation, and conversation stitching.
  - static stripJsonlAndIndexBlocks(markdownText = "") - Scrubs JSONL/index blocks, backticks, and middle name from zero-JSONL Layer-B1 briefs.
  - static async promoteLegacySummaryToAnalysis(itemHandle, opts = {}) - Atomically promotes legacy Layer-A summary.md to analysis.md when analysis.md is absent.
  - static async writeItemProposedContext(collectionDirHandle, itemName, proposedMd) - Persists context.proposed.md without auto-renaming or overwriting human context.md.
  - static async readItemAnalysis(collectionDirHandle, itemName) - Reads analysis.md (>=200 B) first, falling back to legacy Layer-A summary.md.
  - static async readItemSummary(collectionDirHandle, itemName) - Reads human brief summary.md first, falling back to analysis.md when absent.
  - static async readFusedAnalysisPayload(collectionDirHandle, itemName, readContextFn = null) - Fuses human-attested context.md with analysis.md (or legacy summary.md) for Layer-B runs.
  - static async refreshExistingConversations(collectionDirHandle, itemName, itemHandle, readTranscriptFn = null) - Rebuilds regular conversation.md (and legacy conversation_vN.md) in reader-priority order.
  - static async writeAnalysisOnly(collectionDirHandle, itemName, analysisMd, opts = {}) - Writes Turn-1 stamped analysis.md, optional standalone brief/proposed context, and conversations.
  - static async writeSummaryOnly(collectionDirHandle, itemName, summaryMd, opts = {}) - Writes stamped summary.md (or analysis.md when opts.targetAnalysis is set) and refreshes conversations.
  - static async writeFiveFileSynthesis(collectionDirHandle, itemName, version, payload = {}, opts = {}) - Promotes legacy Layer-A summary, rotates stale artifacts, and writes 5-file synthesis + conversation.md.
  - static async writeVersionedSynthesis(collectionDirHandle, itemName, version, summaryMd, layerBMd, transcriptMd, contextMd = null, opts = {}) - Backward-compatible adapter writing versioned/unversioned synthesis artifacts via writeFiveFileSynthesis.

### audio/lib/javascript/mxy/audio/LayerEpochStamper.js (688 lines, 27,309 bytes | Test: OK (audio/tests/javascript/mxy/audio/TestLayerEpochStamper.js))

- Summary: Deterministic SHA-256 / sha12 stamper, H1 epoch metadata parser, non-destructive
- Class LayerEpochStamper - Stamps and parses Layer-A/Layer-B H1 metadata, rotates details.md, and hydrates disk state.
  - static sha256Hex(rawInput = "") - Computes a synchronous 64-hex UTF-8 SHA-256 digest in both Node and Chrome MV3 contexts.
  - static computePromptSha12(promptText = "") - Computes the deterministic 12-hex SHA-256 prefix over LF-normalized prompt text.
  - static parseLayerAHeader(markdownText = "") - Parses layer_a_epoch and prompt_sha12 from the top 40 lines of summary.md.
  - static parseLayerBHeader(markdownText = "") - Parses project_version, layer_b_epoch, and prompt_sha12 from the top 40 lines of details.md.
  - static isLegacyLayerASummary(markdownText = "") - Returns true when markdownText is a legacy Layer-A summary carrying RECORDS_JSONL or layer_a_epoch.
  - static async promoteLegacySummaryToAnalysis(itemHandle, opts = {}) - Atomically promotes legacy Layer-A summary.md to analysis.md when analysis.md is absent.
  - static formatLayerAHeaderLines(layerAEpoch = AudioxConfig.DEFAULTS.DEFAULT_LAYER_A_EPOCH, promptSha12 = "") - Formats zero-backtick Layer-A metadata bullets placed immediately below H1 in summary.md.
  - static formatLayerBHeaderLines(projectVersion, layerBEpoch = AudioxConfig.DEFAULTS.DEFAULT_LAYER_B_EPOCH, promptSha12 = "") - Formats zero-backtick Layer-B metadata bullets placed immediately below H1 in details.md.
  - static stampLayerAMarkdown(markdownText, opts = {}) - Stamps summary.md idempotently below H1 with layer_a_epoch and prompt_sha12.
  - static stampLayerBMarkdown(markdownText, opts = {}) - Stamps details.md or details-{scope}.md idempotently below H1 with project_version and layer_b_epoch.
  - static formatArchivedDetailsFilename(oldVer, oldEpoch, sha12, seq = 0) - Formats canonical _legacy_archive/details_v{oldVer}_epoch{oldEpoch}_{sha12}.md archive leaf name.
  - static async rotateSupersededAnalysis(itemHandle, targetEpoch = AudioxConfig.DEFAULTS.DEFAULT_LAYER_A_EPOCH, opts = {}) - Non-destructively rotates superseded analysis.md into _legacy_archive/ on layer_a_epoch upgrade.
  - static async rotateSupersededDetails(itemHandle, targetVersion, targetEpoch = AudioxConfig.DEFAULTS.DEFAULT_LAYER_B_EPOCH, opts = {}) - Non-destructively rotates superseded details.md and paired summary.md into _legacy_archive/.
  - static async hydrateItemDiskState(colHandle, desc, ver, runState, readTranscriptFn) - Hydrates single-item chunk, transcript, analysis.md, summary.md, and details.md disk state.
  - static computeResumeOptions(detectedChunks, activeItemDesc, runState, ver, resumeDirectToken = "SYNTHESIS_DIRECT") - Builds single-item resume dropdown options labeling unversioned summary.md + details.md.
- Public Functions:
  - rotr32(x, n)

### audio/lib/javascript/mxy/audio/PromptBuilder.js (398 lines, 24,187 bytes | Test: OK (audio/tests/javascript/mxy/audio/TestPromptBuilder.js))

- Summary: Builds chunk transcription prompts and composes zero-backtick v2.8 Layer A
- Class PromptBuilder - Builds prompts for chunk transcription, single-item v2.8 synthesis, 4-mode batches, and rollups.
  - static resolvePromptGearPrefix(targetModel = "") - Maps a target model and thinking level label to its leading prompt gear tag.
  - static buildSecurityGuardClause(opts = {}) - Builds pre-flight Turn1Pad compaction and PackEof integrity checks.
  - static buildSymmetricFactCheckCharter(opts = {})
  - static buildForensicSummarySpecBullets(opts = {})
  - static buildExecutiveBriefSpecBullets(verInt = AudioxConfig.DEFAULTS.TARGET_VERSION, opts = {})
  - static buildDetailsSpecBullets(projectLabel, verInt, profileKey, opts = {})
  - static buildActionsSpecBullets(projectLabel, verInt, profileKey, opts = {})
  - static isRestaurantSuppressActive(chunk, speakerCtx = {}) - Returns true when restaurant_suppress is active within the chunk time window.
  - static buildChunkTranscriptionPrompt(chunk, prevFourLines, speakerCtx = {}) - Builds verbatim chunk transcription prompt via PromptCatalog.
  - static buildMidChunkContinuationPrompt(chunk, lastSeenMMSS, lastFourLines, targetModel = "", speakerCtx = {}) - Builds mid-chunk continuation prompt via synced PromptCatalog.
  - static buildFinalSynthesisPrompt(recDir, opts = {}) - Builds single-item 5-file synthesis prompt via PromptCatalog.
  - static buildBatchSynthesisPrompt(itemNames, packAttachmentName, opts = {}) - Builds multi-item 5-file batch synthesis prompt via PromptCatalog.
  - static buildRollupSynthesisPrompt(rollupFilename, outputDetailsFilename, opts = {}) - Builds cross-collection rollup prompt via synced PromptCatalog.
  - static buildSynthesisContinuationPrompt(recDir, subPartIdx, partialSynthesisSoFar, opts = {}) - Builds single-item 5-file synthesis continuation via PromptCatalog.

### audio/lib/javascript/mxy/audio/RecordsJsonlSanitizer.js (478 lines, 17,219 bytes | Test: OK (audio/tests/javascript/mxy/audio/TestRecordsJsonlSanitizer.js))

- Class RecordsJsonlSanitizer - Validates and sanitizes 7-kind [RECORDS_JSONL] streams against the 24-slug HCIP taxonomy.
  - static buildPromptSchemaInstructions(opts = {}) - Builds zero-backtick 9-kind [RECORDS_JSONL] schema rules via catalog.
  - static normalizePrivacyTier(rawTier) - Normalizes a privacy tier label into 'public', 'trusted', or 'private'.
  - static normalizePersonRecord(out) - Normalizes PERSON slug, 3-tier vis, basis/by, and 1-token acquaintance fields.
  - static normalizeMemOrStoryRecord(out, kindUpper = "MEM") - Normalizes a MEM or STORY record for durable MemoryStore and Story Weaver ingestion.
  - static scrubText(rawStr = "") - Scrubs founder middle name, inline backticks, and raw currency symbols from scalar text.
  - static normalizeTopicField(rawTopic, rawReason = "") - Normalizes a topic slug against the 24 canonical slugs and bans bare 'other'.
  - static sanitizeSingleRecord(rawObj) - Sanitizes one parsed JSONL record object, returning null if quarantined or invalid.
  - static sanitizeRecordsJsonlBlocks(markdownText = "") - Fault-tolerantly sanitizes all [RECORDS_JSONL] blocks into canonical 1-object-per-line JSONL.
  - static sanitizeSummaryMarkdown(markdownText = "") - Scrubs inline backticks, middle name, and [RECORDS_JSONL] inside Layer A summary.md text.

### audio/lib/javascript/mxy/audio/SingleItemPipelineRunner.js (878 lines, 30,636 bytes | Test: OK (audio/tests/javascript/mxy/audio/TestSingleItemPipelineRunner.js) | Frozen Monolith: 0 net growth (ratchet <= 1121L))

- Summary: Stateful single-item pipeline runner handling disk-state hydration (including
- Class SingleItemPipelineRunner
  - constructor(opts = {})
  - get transcriptionChatState()
  - set transcriptionChatState(nextState)
  - get transcriptionChatOpenedForKey()
  - set transcriptionChatOpenedForKey(nextKey)
  - resetChatKeys()
  - resetSynthesisChatKey()
  - static async hydrateItemDiskState(colHandle, desc, ver, runState) - Hydrates chunk, transcript, summary.md, and details.md disk state.
  - static computeResumeOptions(detectedChunks, activeItemDesc, runState, ver) - Computes single-item resume dropdown options via LayerEpochStamper.
  - static areAllChunksTranscribed(detectedChunks, partTranscripts = {})
  - static async persistIncrementalTranscript(colHandle, itemName, detectedChunks, runState, speakerOpts = {}) - Persists completed partXX_of_NN.md chunk files (hydrating any missing
  - static async cleanSingleItemIfEligible(colHandle, itemName, ver)
  - async ensureAudioChunksOrTranscriptReady(ctx)
  - async executeStep(ctx, skipModelCheck = false, subPartIdx = 0) - Executes one chunk transcription or <=2-chip synthesis turn.

### audio/lib/javascript/mxy/audio/SynthesisOutputParser.js (557 lines, 22,040 bytes | Test: OK (audio/tests/javascript/mxy/audio/TestSynthesisOutputParser.js))

- Summary: Collaborator classifying, sanitizing, splitting, and epoch-stamping 5-file
- Class SynthesisOutputParser - Parses, scrubs, and stamps 5-file synthesis and rollup Markdown blocks.
  - static classifyArtifactLeaf(leafFilename, targetVersion) - Classifies a FILE leaf into analysis, summary, details, actions, or context.
  - static scrubFounderAndCurrencyText(rawStr = "") - Scrubs backticks, middle name, and currency symbols into ISO text codes.
  - static sanitizeZeroJsonlBrief(markdownText = "") - Strips accidental JSONL/index blocks and backticks from zero-JSONL briefs.
  - static extractProposedContextBlock(markdownText = "") - Extracts and removes optional CONTEXT_PROPOSED blocks from Markdown text.
  - static sanitizeQaIndexBlocks(markdownText = "") - Sanitizes RECORDS_JSONL, QA_INDEX, and CHAT_GEMS_INDEX into clean JSON.
  - static resolveStampConfig(targetVersion, opts = {}) - Resolves Layer-A and Layer-B epoch numbers and 12-hex prompt SHA digests.
  - static parseMultiFileOutput(rawResponse, expectedItemNames, targetVersion, opts = {}) - Parses multi-item 5-file analysis.md, summary.md, details.md, and context.
  - static parseRollupFileOutput(rawResponse, expectedFilename, opts = {}) - Extracts, sanitizes, and stamps a details-{scope}.md rollup output block.
  - static splitSynthesisIntoSections(rawSynthesisMd = "", targetVersion = null) - Splits single-item synthesis output across 5-file FILE blocks or markers.

### audio/lib/javascript/mxy/audio/SynthesisPromptCatalog.js (308 lines, 17,987 bytes | Test: OK (audio/tests/javascript/mxy/audio/TestSynthesisPromptCatalog.js))

- Summary: Provides zero-backtick v2.8 synthesis charters, 3 lossless-signal compression laws,
- Class SynthesisPromptCatalog - Catalog of v2.8 synthesis, lossless compression, primer, privacy, and QA_INDEX contracts.
  - static hasInlineBackticks(text = "") - Returns true when text contains any single inline backtick outside multi-backtick fences.
  - static buildThinkingAndHygieneRules(maxLines = SynthesisPromptCatalog.MAX_SYNTHESIS_THINKING_LINES)
  - static buildLosslessSignalLaws()
  - static buildSymmetricFactCheckCharter(opts = {}) - Builds speaker-blind epistemic charter via synced PromptCatalog.
  - static buildPrimerScopeClause(primerName = "")
  - static buildLayerAMetadataRule(opts = {})
  - static buildLayerBMetadataRule(verInt = AudioxConfig.DEFAULTS.TARGET_VERSION, opts = {})
  - static buildProposedContextInstructions(opts = {})
  - static buildForensicSummarySpecBullets(opts = {}) - Builds 7-section Layer-A analysis.md rules via synced PromptCatalog.
  - static buildExecutiveBriefSpecBullets(verInt = AudioxConfig.DEFAULTS.TARGET_VERSION, opts = {}) - Builds zero-JSONL summary.md rules with project_version + layer_b_epoch: 1.
  - static buildQaIndexSchemaInstructions(verInt = 12, layerBFile = "")
  - static buildDetailsSpecBullets(projectLabel, verInt, profileKey, opts = {}) - Builds 8-section Layer-B details.md dossier rules via PromptCatalog.
  - static buildActionsSpecBullets(projectLabel, verInt, profileKey, opts = {})
  - static buildBatchModePayload(opts = {}) - Builds per-mode instructions and FILE templates via PromptCatalog.
  - static buildRollupSectionsBullets(projectLabel, verInt, hasProjectContext = true, opts = {}) - Builds cross-collection rollup rules via synced PromptCatalog.

### audio/lib/javascript/mxy/audio/TranscriptionSessionTracker.js (273 lines, 10,103 bytes | Test: OK (audio/tests/javascript/mxy/audio/TestTranscriptionSessionTracker.js))

- Class TranscriptionSessionTracker - Manages single-chat multi-chunk transcription reuse, synthesis chat reuse, and chunk validation.
  - constructor(opts = {}) - Initializes transcription chat session state and logging hooks.
  - static createEmptyState(itemKey = "", chatSegment = 1) - Creates an initialized transcription chat state record for itemKey and chatSegment.
  - static estimateChunkTokens(chunk = null, textChars = TranscriptionSessionTracker.DEFAULT_EXPECTED_CHUNK_TEXT_CHARS) - Estimates audio plus prompt/transcript text token usage for a single chunk turn.
  - reset() - Resets active transcription chat tracking so the next turn opens and verifies a fresh chat.
  - canReuseChatForSynthesis(itemKey, incomingSynthesisTokens = 0) - Returns true when an active item chat can safely host synthesis within the token ceiling.
  - async prepareChunkTurn({ tab, projectId, collectionId, itemName, currentChunk, stepId, desiredModel, verifyOnly = false, skipModelCheck = false, retryCount = 0, subPartIdx = 0, }) - Ensures an item-scoped Gemini chat is open (rotating only on capacity) and model-verified.
  - recordTurnUsage(chunkForAudio, textChars, countChunk = true) - Records completed or partial turn audio/text token usage against the active chat window.
  - evaluateChunkTurnOutput({ currentChunk, stepId, subPartIdx = 0, activeChunkBasePartial = "", rawOut = "", cleaned = "", stalledMidStream = false, abortedByErrorBanner = false, requestedOverflow = false, }) - Normalizes timestamps, salvages silent tails, and classifies chunk output as complete or needing continuation.

### audio/lib/javascript/mxy/audio/TurnHarvestCoordinator.js (342 lines, 12,812 bytes | Test: OK (audio/tests/javascript/mxy/audio/TestTurnHarvestCoordinator.js))

- Class TurnHarvestCoordinator - Harvests visible rollup, batch, chunk transcript, and single-synthesis turns.
  - constructor(opts = {}) - Binds turn coordinator, symlink bridge client, and diagnostic logger.
  - static resolveParseOptionsForMode(batchMode) - Maps a 4-mode batch enum to summary/actions parser requirement flags.
  - static async persistParsedBatchItem(colHandle, done, ver, batchMode, transcriptMd = "", contextMd = null, opts = {}) - Persists one parsed 5-file or legacy item block from a batch/harvest turn.
  - async harvestLastTurn(ctx) - Extracts the latest completed response from the locked tab and saves it.

### audio/lib/javascript/mxy/core/chromex/AlternatePickerAdapter.js (747 lines, 73,417 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestAlternatePickerAdapter.js))

- Class AlternatePickerAdapter - Adapter handling dialog, bottom-sheet, segmented pill, Periodic-Table, and two-step thinking menus.
  - constructor(runtime = null) - Initializes AlternatePickerAdapter with optional runtime reference.
  - get name() - Returns the canonical adapter identifier.
  - async ensureThinkingLevel(targetLevel, opts = {}, doc = globalThis.document) - Synchronizes thinking level across segmented pills, dialogs, bottom-sheets, and two-step menus.
  - async ensureModelAndThinking(targetModel, targetLevel = null, opts = {}, doc = globalThis.document) - Synchronizes both target model and thinking level with closest-live catalog fallback.
  - static getMainWorldBootstraps() - Returns ordered self-contained MAIN-world bootstrap functions with zero ES6 closures.
  - static getMainWorldBootstrap() - Returns the primary MAIN-world alternate-picker runner stage function.
  - static installInCurrentContext(targetKernel = null) - Installs all alternate-picker stages in deterministic order and returns the kernel.

### audio/lib/javascript/mxy/core/chromex/CdpTabKeepAwake.js (749 lines, 58,365 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestCdpTabKeepAwake.js))

- Class CdpTabKeepAwake - Manages per-tab chrome.debugger focus/screencast keep-awake and CDP file-input upload escalation.
  - constructor(opts = {}) - Initializes per-tab debugger state, counters, and event listeners.
  - bindChromeApi(chromeApi = globalThis.chrome) - Binds chrome.debugger and chrome.tabs listeners idempotently.
  - isHeld(tabId) - Returns true when tabId holds an active keep-awake record.
  - isSuppressedByUser(tabId) - Returns true when user dismissed the debugger banner for tabId.
  - clearUserSuppression(tabId) - Clears canceled_by_user suppression on tabId upon explicit start.
  - getTabStatus(tabId) - Returns a shallow status snapshot for tabId and screencast counters.
  - static createIpcBreaker(opts = {}) - Creates a TabIpcBreaker wired to detach chrome.debugger when a tab hangs.
  - async acquire(tabId, opts = {}) - Attaches chrome.debugger to tabId and enables CDP focus (screencast opt-in).
  - async syncActive(tabId, active = true, opts = {}) - Acquires keep-awake when active is true and releases when false.
  - async uploadFilesViaDebugger(tabId, fileSpecs = [], opts = {}) - Escalates attachment staging sequentially with live tray diff.
  - async release(tabId, reason = "released", opts = {}) - Stops active screencast and detaches debugger without touching DevTools.
  - async releaseAll(reason = "dispose", opts = {}) - Releases all currently tracked keep-awake tabs cleanly.
  - static async stageWithColdEscalation(tabId, { runStageFn, runReadyFn = null, fileSpecs = [], prompt = "", isColdTab = false, editorWaitMs = 15000, keepAwake = null, chromeApi = globalThis.chrome, sleepFn = null, opts = {} } = {}) - Stages files and prompt with CDP escalation and chip settling.
  - static async notifyStageErrorInTab(tabId, errText, { fileSpecs = [], msg = {}, kind = "stage", brandLabel = "MetaClaw", noticeType = "WMC_SHOW_NOTICE", bannerId = "wmc-gemx-stage-error-banner", injectedAttr = "data-gemx-injected", chromeApi = globalThis.chrome, sleepFn = null, keepAwake = null, opts = {} } = {}) - Surfaces a stage error or warning via HUD notice or MAIN-world banner.
  - static async clearStageErrorBannerInTab(tabId, { keepAwake = null, chromeApi = globalThis.chrome, ipcBreaker = null } = {}) - Clears any injected stage-error banner in tabId once chips mount.
- Public Functions:
  - installCdpTabKeepAwakeRouter(keepAwake, chromeApi = globalThis.chrome) - Installs MV3 runtime.onMessage handlers for CdpTabKeepAwake messages.

### audio/lib/javascript/mxy/core/chromex/DomFileChipHelper.js (312 lines, 26,646 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestDomFileChipHelper.js))

- Class DomFileChipHelper - Encapsulates generic DOM file-chip matching, tray inspection, and drop-target discovery.
  - static toSafeUploadName(rawName) - Normalizes a filename for attachment trays, wrapping .json and .dot with .txt.
  - static extractUploadStem(safeName) - Extracts the lowercase stem of a safe upload filename for chip comparisons.
  - static doesChipEntryMatchSpec(chipLabel, spec, opts = null) - Returns true when a rendered attachment chip label matches a normalized spec.
  - static hasNewChipForSpec(preLabels, curLabels, spec) - Returns true when curLabels contains a newly appeared chip matching spec.
  - static findMissingSpecsAgainstChips(fileNames, chipLabels, stepVerified = null) - Returns normalized specs from fileNames without a matching chip in chipLabels.
  - static hasUploadAffordanceInDoc(doc = globalThis.document, visFn = null) - Returns true when doc exposes an enabled upload button, file input, or dropzone.
  - static collectAttachmentChips(doc = globalThis.document, visFn = null, cleanFn = null) - Collects visible attachment chip entries and metadata from doc's composer zone.
  - static collectPriorityDropTargets(doc = globalThis.document, editorEl = null) - Collects prioritized dropzone and composer targets from doc for file dispatch.
  - static getMainWorldBootstrap() - Returns the self-contained MAIN-world chip-helper bootstrap function.
  - static getMainWorldBootstraps() - Returns the ordered array of native zero-closure MAIN-world stage functions.
  - static installInCurrentContext(targetRt = null) - Installs all chip-matching and tray-DOM runtime helpers onto targetRt or window.

### audio/lib/javascript/mxy/core/chromex/FlightEventRingBuffer.js (161 lines, 6,242 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestFlightEventRingBuffer.js))

- Class FlightEventRingBuffer - Bounded FIFO ring buffer storing up to 50 state-transition and picker flight events.
  - constructor(capacity = FlightEventRingBuffer.DEFAULT_CAPACITY) - Creates a bounded flight event ring buffer with default capacity of 50 events.
  - get capacity() - Returns maximum ring buffer event capacity.
  - get size() - Returns current number of buffered flight events.
  - record(eventInput = {}) - Appends a structured flight event and evicts oldest entry when exceeding capacity.
  - recordStateTransition(fromState, toState, detail = "") - Records a state transition when fromState and toState differ; returns entry or null.
  - snapshot() - Returns a shallow-cloned chronological array of buffered flight events.
  - clear() - Clears all buffered flight events in place.
  - static getMainWorldBootstrap() - Returns the self-contained MAIN-world bootstrap function with zero ES6 module closures.
  - static installInCurrentContext() - Installs the flight ring buffer helpers and runtime hooks in the current context.

### audio/lib/javascript/mxy/core/chromex/FsHandleStore.js (170 lines, 5,718 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestFsHandleStore.js))

- Class FsHandleStore - IndexedDB FileSystemDirectoryHandle store, permission verifier, relative
  - constructor(opts = {})
  - open(idbFactory = globalThis.indexedDB)
  - async saveHandle(handle, key = this.defaultKey, idbFactory = globalThis.indexedDB)
  - async loadHandle(key = this.defaultKey, idbFactory = globalThis.indexedDB)
  - static async verifyPermission(handle, readWrite = true, allowPrompt = true)
  - static splitRelPath(relPath)
  - static async resolveDirChain(rootDirHandle, dirs, createDirs = false)
  - static async readTextFile(rootDirHandle, relPath)
  - static async readBinaryBase64(rootDirHandle, relPath, sliceBytes = FsHandleStore.DEFAULT_BASE64_SLICE_BYTES)
  - static async writeTextFile(rootDirHandle, relPath, content)
  - static async removeEntryIfExists(rootDirHandle, relPath)

### audio/lib/javascript/mxy/core/chromex/GemMenuPopoverAdapter.js (229 lines, 14,710 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestGemMenuPopoverAdapter.js))

- Class GemMenuPopoverAdapter - Adapter driving Gemini primary gem-menu and CDK overlay popover picker surface.
  - constructor(runtime = null) - Initializes GemMenuPopoverAdapter with optional runtime reference.
  - get name() - Returns the canonical adapter identifier.
  - async ensureThinkingLevel(targetLevel, opts = {}, doc = globalThis.document) - Synchronizes thinking level via runtime ensureThinkingLevelOnly or standalone gem-menu scan.
  - static getMainWorldBootstraps() - Returns ordered self-contained MAIN-world bootstrap functions with zero ES6 closures.
  - static getMainWorldBootstrap() - Returns the primary MAIN-world runner stage function for single-step inspection.
  - static installInCurrentContext(targetKernel = null) - Installs standalone gem-menu helpers in the current context and returns the kernel.

### audio/lib/javascript/mxy/core/chromex/GeminiAccountIdentity.js (231 lines, 11,219 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestGeminiAccountIdentity.js))

- Class GeminiAccountIdentity - Extracts verified Google account identity and constructs account-scoped Gemini URLs.
  - static extractVerifiedAccountIdentity(doc = globalThis.document, win = globalThis.window, urlStr = "") - Extracts verified Google account email, Gaia ID, and /u/N index from OneGoogleBar and WIZ_global_data.
  - static buildAccountScopedGeminiUrl(targetUrlOrPath = "/app", identityOrEmail = null, fallbackUrlStr = "") - Builds an account-scoped Gemini URL preferring same-origin /u/N paths with ?authuser=email fallback.
  - static getMainWorldBootstrap() - Returns the self-contained MAIN-world bootstrap function with zero ES6 module closures.
  - static installInCurrentContext() - Installs verified account identity helpers onto window and runtime in the current context.
- Public Functions:
  - extractVerifiedAccountIdentity(doc = globalThis.document, win = globalThis.window, urlStr = "") - Extracts verified Google account email, Gaia ID, and /u/N index from OneGoogleBar and WIZ_global_data.
  - buildAccountScopedGeminiUrl(targetUrlOrPath = "/app", identityOrEmail = null, fallbackUrlStr = "") - Builds an account-scoped Gemini URL preferring same-origin /u/N paths with ?authuser=email fallback.

### audio/lib/javascript/mxy/core/chromex/GeminiComposerUploader.js (490 lines, 81,970 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestGeminiComposerUploader.js))

- Class GeminiComposerUploader - Encapsulates Stage-3 MAIN-world Quill composer, user-draft guard, and binary/audio attachment uploader.
  - static toSafeUploadName(rawName) - Normalizes a filename for Gemini's attachment tray, wrapping .json and .dot files with .txt.
  - static inferUploadMime(rawName, explicitMime = "", isBinary = false) - Normalizes upload MIME type to text/plain for UTF-8 text/code and canonical binary MIMEs.
  - static extractUploadStem(safeName) - Extracts the lowercase stem of a safe upload filename for chip-matching comparisons.
  - static doesChipEntryMatchSpec(chipLabel, spec, opts = null) - Returns true when a rendered Gemini attachment chip label matches a normalized upload spec.
  - static hasNewChipForSpec(preLabels, curLabels, spec) - Returns true when curLabels contains a newly appeared chip matching spec's stem prefix over preLabels.
  - static findMissingSpecsAgainstChips(fileNames, chipLabels, stepVerified = null) - Returns normalized specs from fileNames that do not yet have a matching chip in chipLabels.
  - static hasUploadAffordanceInDoc(doc = globalThis.document, visFn = null) - Returns true when doc exposes an enabled upload button, file input, or dropzone affordance.
  - static clearComposerAttachmentChips(doc = globalThis.document) - Click-removes all composer attachment chips and resets file inputs.
  - static pruneDuplicateAttachmentChips(doc = globalThis.document, expectedSpecs = []) - Click-removes numbered duplicate (1)/(2) chips when base chip exists.
  - static getMainWorldBootstrap() - Returns the self-contained Stage-3 MAIN-world bootstrap function with zero ES6 closures.
  - static getMainWorldBootstraps() - Returns the ordered array of native Stage-3 MAIN-world bootstrap functions.
  - static installInCurrentContext(targetRt = null) - Installs Stage-3 composer and uploader runtime helpers onto targetRt or window.

### audio/lib/javascript/mxy/core/chromex/GeminiMainWorldKernel.js (406 lines, 25,899 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestGeminiMainWorldKernel.js))

- Class GeminiMainWorldKernel - Encapsulates Stage-1 MAIN-world state, velocity/auto-heal, CustomEvent sleep/rAF, and DOM helpers.
  - static getMainWorldBootstrap() - Returns the self-contained Stage-1 MAIN-world bootstrap function with zero ES6 closures.
  - static getMainWorldBootstraps() - Returns the ordered array of native Stage-1 MAIN-world bootstrap functions.
  - static getMainWorldSleepBootstrap() - Returns the self-contained MAIN-world hidden-tab CustomEvent sleep and rAF bridge bootstrap.
  - static installInCurrentContext(targetRt = null) - Installs all Stage-1 MAIN-world kernel primitives in the current context and returns version.

### audio/lib/javascript/mxy/core/chromex/GeminiModalAndPickerRuntime.js (709 lines, 63,668 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestGeminiModalAndPickerRuntime.js))

- Class GeminiModalAndPickerRuntime - Encapsulates Stage-2 MAIN-world wellness modal dismissal and strict-IDLE thinking/model selection.
  - static dismissWellnessBreakModal(doc = globalThis.document) - Detects and clicks the dismiss or continue control on an open Gemini wellness-break modal.
  - static scrapeCatalogFromDoc(doc = globalThis.document, opts = {}) - Scrapes live bard-mode-switcher and CDK overlay model/thinking capabilities from doc.
  - static resolveClosestLiveOption(discoveredSnapshot, desired = {}) - Resolves the closest verified live model and thinking level when exact match is disabled.
  - static getMainWorldBootstrap() - Returns the self-contained Stage-2 MAIN-world bootstrap function with zero ES6 closures.
  - static getMainWorldBootstraps() - Returns the ordered array of native Stage-2 MAIN-world bootstrap functions.
  - static installInCurrentContext(targetRt = null) - Installs Stage-2 wellness dismissal and picker runtime helpers onto targetRt or window.

### audio/lib/javascript/mxy/core/chromex/GeminiModelCatalogScraper.js (335 lines, 18,484 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestGeminiModelCatalogScraper.js))

- Class GeminiModelCatalogScraper - Scrapes live Gemini model/thinking pickers, caches per /u/{N} slot, and detects catalog drift.
  - static get VERSION() - Returns the scraper schema version string.
  - static normalizeSlotKey(urlOrSlot = "") - Extracts the non-negative integer /u/{N} account slot from a URL, path, or integer.
  - static slugifyModelLabel(rawLabel = "", rawId = "") - Normalizes a Gemini model label or identifier into a canonical lowercase slug.
  - static normalizeThinkingLevel(rawText = "") - Normalizes a thinking-level label into XHIGH, HIGH, MED, LOW, or NONE.
  - static scrapeCatalogFromDoc(doc = globalThis.document, opts = {}) - Scrapes live bard-mode-switcher and CDK overlay items and thinking levels from doc.
  - static buildSlotCatalogSnapshot(rawInput = {}, opts = {}) - Normalizes and caches a discovered model catalog snapshot keyed by /u/{N} slot.
  - static diffCatalogAgainstExpected(discoveredSnapshot, expectedCatalog, opts = {}) - Compares a discovered live catalog snapshot against expected_catalog for drift.
  - static resolveClosestLiveOption(discoveredSnapshot, desired = {}) - Resolves the closest verified live model and thinking level when exact match is unavailable.
  - static getMainWorldBootstrap() - Returns the primary MAIN-world catalog-scraper stage function with zero ES6 closures.
  - static getMainWorldBootstraps() - Returns the ordered array of native MAIN-world bootstrap functions with zero closures.
  - static installInCurrentContext(targetRt = null) - Installs all model catalog scraper stages onto targetRt or window in current context.

### audio/lib/javascript/mxy/core/chromex/GeminiPageRuntime.js (303 lines, 18,005 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestGeminiPageRuntime.js))

- Class GeminiPageRuntime - ES6 wrapper for the self-contained Chrome MV3 MAIN-world Gemini DOM runtime.
  - static getMainWorldBootstrap() - Returns the self-contained MAIN-world bootstrap function suitable for executeScript serialization.
  - static getMainWorldPickerBootstrap() - Returns the self-contained MAIN-world picker, UI snapshot, and identity bootstrap function.
  - static getMainWorldWellnessBootstrap() - Returns the self-contained MAIN-world wellness-modal dismisser and strict IDLE picker guard bootstrap.
  - static getMainWorldSleepBootstrap() - Returns the self-contained MAIN-world hidden-tab CustomEvent sleep bridge bootstrap without hijacking global setTimeout.
  - static dismissWellnessBreakModal(doc = globalThis.document) - Detects and clicks the dismiss or continue control on an open Gemini wellness-break modal.
  - static serializeUiAnomalySnapshot(doc = globalThis.document, opts = {}) - Serializes a sanitized <= 8 KB UI anomaly DOM skeleton with zero chat or attachment text.
  - static extractVerifiedAccountIdentity(doc = globalThis.document, win = globalThis.window, urlStr = "") - Extracts verified Google account email, Gaia ID, and /u/N index from DOM and WIZ_global_data.
  - static buildAccountScopedGeminiUrl(targetUrlOrPath = "/app", identityOrEmail = null, fallbackUrlStr = "") - Builds an account-scoped Gemini URL preferring ?authuser=email with /u/N fallback.
  - static installInCurrentContext() - Installs the Gemini runtime, wellness/IDLE guards, sleep bridge, and picker/identity addon.
  - static toSafeUploadName(rawName) - Normalizes a filename for Gemini's attachment tray, wrapping .json and .dot files with .txt.
  - static extractUploadStem(safeName) - Extracts the lowercase stem of a safe upload filename for chip-matching comparisons.
  - static doesChipEntryMatchSpec(chipLabel, spec) - Returns true when a rendered Gemini attachment chip label matches a normalized upload spec.
  - static findMissingSpecsAgainstChips(fileNames, chipLabels) - Returns normalized specs from fileNames that do not yet have a matching chip in chipLabels.
  - static async waitForEditorReady(tabIdOrOpts = 15000, opts = {}, scriptingApi = globalThis.chrome?.scripting) - Waits up to maxWaitMs (default 15000ms) for Gemini's .ql-editor (and optional upload affordance) to mount.
  - static async attachAndPopulateOrSendInMainWorld(tabIdOrPayload = {}, payload = {}, scriptingApi = globalThis.chrome?.scripting) - Populates non-empty Quill prompt text first, uploads fileSpecs second, and optionally triggers Send in MAIN world.
  - static async executeInMainWorld(tabId, pageRunnerFn, payload, scriptingApi = globalThis.chrome?.scripting, opts = {}) - Ensures the MAIN-world bootstrap is mounted in tabId and executes pageRunnerFn with payload.

### audio/lib/javascript/mxy/core/chromex/GeminiPickerAndIdentity.js (233 lines, 15,577 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestGeminiPickerAndIdentity.js))

- Class GeminiPickerAndIdentity - Static bootstrapper and backward-compatible facade for MAIN-world picker adapters and identity.
  - static getMainWorldBootstrap() - Returns the self-contained MAIN-world bootstrap function with zero ES6 module closures.
  - static getMainWorldBootstraps() - Returns the ordered array of native zero-closure MAIN-world stage bootstrap functions.
  - static installInCurrentContext() - Installs picker fallback adapters, flight ring buffer, snapshot, and identity in current context.

### audio/lib/javascript/mxy/core/chromex/GeminiSidebarController.js (227 lines, 14,144 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestGeminiSidebarController.js))

- Class GeminiSidebarController - Drives Gemini left-sidebar canonical sprint chat renaming with safe collapsed fallback.
  - static formatCanonicalSprintTitle(opts = {}) - Formats a canonical '<primary_project>: Sprint <sprint_id>' chat title.
  - static extractChatIdFromUrl(urlOrPath = "") - Extracts the lowercase Gemini chatId from a conversation URL or pathname.
  - static isSidebarMounted(doc = globalThis.document) - Returns true when Gemini's left conversation sidebar is mounted and visible in doc.
  - static findChatRowInSidebar(doc = globalThis.document, chatId = "") - Locates the active or chatId-matched conversation row in Gemini's left sidebar.
  - static async renameChatInSidebar(opts = {}, doc = globalThis.document) - Renames the target chat in Gemini's left sidebar via 3-dot More -> Rename idempotently.
  - static getMainWorldBootstrap() - Returns the self-contained MAIN-world sidebar bootstrap function with zero closures.
  - static getMainWorldBootstraps() - Returns the ordered array of native zero-closure MAIN-world sidebar stages.
  - static installInCurrentContext(targetRt = null) - Installs sidebar discovery and rename runtime helpers onto targetRt or window.

### audio/lib/javascript/mxy/core/chromex/GeminiStreamAndStopRuntime.js (472 lines, 56,685 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestGeminiStreamAndStopRuntime.js))

- Class GeminiStreamAndStopRuntime - Encapsulates Stage-4 MAIN-world stream polling, turn Markdown extraction, and zombie-stream Stop recovery.
  - static detectZombieReconnectBanner(doc = globalThis.document) - Detects an active non-code Reconnecting to response banner in doc and returns its text or empty string.
  - static getMainWorldBootstrap() - Returns the self-contained Stage-4 MAIN-world bootstrap function with zero ES6 closures.
  - static getMainWorldBootstraps() - Returns the ordered array of native Stage-4 MAIN-world bootstrap functions.
  - static installInCurrentContext(targetRt = null) - Installs Stage-4 stream, stop, Markdown, and zombie-recovery helpers onto targetRt or window.

### audio/lib/javascript/mxy/core/chromex/GeminiUiAnomalySerializer.js (274 lines, 17,572 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestGeminiUiAnomalySerializer.js))

- Class GeminiUiAnomalySerializer - Serializes sanitized <= 8 KB UI anomaly DOM skeletons with zero chat or composer leakage.
  - static classifyNodePriority(el = null) - Classifies a candidate DOM element into priority bucket 0..3 for snapshot retention.
  - static serializeUiAnomalySnapshot(doc = globalThis.document, opts = {}) - Serializes a sanitized <= 8 KB DOM skeleton with zero chat prose, composer, or attachment text.
  - static sanitizeShortText(raw = "", maxLen = GeminiUiAnomalySerializer.MAX_LABEL_CHARS) - Sanitizes short UI control text, collapsing whitespace and redacting any email literals.
  - static utf8ByteLength(str = "") - Computes exact UTF-8 byte length of a string with pure-JS surrogate fallback.
  - static getMainWorldBootstrap() - Returns the self-contained MAIN-world bootstrap function with zero ES6 module closures.
  - static installInCurrentContext() - Installs the UI anomaly serializer onto window and runtime in the current context.
- Public Functions:
  - serializeUiAnomalySnapshot(doc = globalThis.document, opts = {}) - Serializes a sanitized <= 8 KB DOM skeleton with zero chat prose, composer, or attachment text.

### audio/lib/javascript/mxy/core/chromex/GeminiUsageScraper.js (467 lines, 20,013 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestGeminiUsageScraper.js))

- Class GeminiUsageScraper - Extracts 5-hour and weekly quota percentages and reset epochs from Gemini usage pages.
  - static extractAccountSlot(urlOrSlot = "", fallbackSlot = 0) - Extracts non-negative integer /u/{N} account slot from a URL, path, or integer.
  - static buildUsageUrl(accountSlotOrUrl = 0, origin = GEMINI_DEFAULT_ORIGIN) - Builds the canonical https://gemini.google.com/u/{N}/usage endpoint URL.
  - static parsePercentage(rawVal) - Parses a percentage token or number into a clamped [0, 100] value, or null.
  - static parseResetTimestamp(rawInput, nowMs = Date.now()) - Parses relative countdowns, ISO dates, or wall times into epoch milliseconds.
  - static isSignInOrWafHtml(rawHtml = "", finalUrl = "") - Returns true when rawHtml indicates a Google /sorry WAF challenge or sign-in redirect.
  - static parseUsageHtml(htmlText = "", opts = {}) - Parses a /u/{N}/usage HTML or WIZ response string into a structured quota snapshot.
  - static parseUsageDom(doc, opts = {}) - Extracts a structured quota snapshot from a live or mock DOM Document or Element.
  - static parseUsageSnapshot(input, opts = {}) - Parses an HTML string, DOM root, or plain object into a normalized quota snapshot.

### audio/lib/javascript/mxy/core/chromex/HumanPaceClock.js (172 lines, 8,004 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestHumanPaceClock.js))

- Class HumanPaceClock - Generates jittered 1.2-2.6s human dwell delays across MV3 service-worker and MAIN-world steps.
  - constructor(opts = {}) - Initializes a reusable dwell clock with optional range, rngFn, sleepFn, and skip defaults.
  - static resolveRange(opts = null) - Resolves normalized [minMs, maxMs] dwell bounds defaulting to 1200-2600ms.
  - static sampleDelayMs(opts = null) - Samples a jittered integer dwell duration in milliseconds, or 0 when skipped.
  - static async dwell(phase = "step", opts = {}) - Awaits a jittered 1.2-2.6s dwell delay for phase using injectable sleep or WorkerTimer.
  - sampleDelayMs(overrides = {}) - Samples a jittered dwell duration using instance defaults merged with overrides.
  - async dwell(phase = "step", overrides = {}) - Awaits a jittered dwell delay for phase using instance defaults merged with overrides.
  - static getMainWorldBootstrap() - Returns the zero-closure MAIN-world human-pace bootstrap function.
  - static getMainWorldBootstraps() - Returns the ordered array of zero-closure MAIN-world human-pace bootstrap functions.
  - static installInCurrentContext(targetRt = null) - Installs rt.dwellHumanPace onto targetRt or window in the current context.

### audio/lib/javascript/mxy/core/chromex/KvPossessionLedger.js (752 lines, 35,168 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestKvPossessionLedger.js))

- Class KvPossessionLedger - Tracks CSPRNG multi-anchor Proof-of-KV-Possession pads, per-turn pins, and KV-ACK verification.
  - constructor(opts = {}) - Initializes a per-chat KV-possession ledger with optional crypto, chatScope, and maxKnownTurn bindings.
  - static classifyTurnBand(turnCount = 0) - Classifies turnCount into GREEN (0-19), YELLOW (20-23), or RED (24+) compaction-risk bands.
  - static generateHexSecret(hexLen = KvPossessionLedger.DEFAULT_HEX_LEN, cryptoApi = globalThis.crypto) - Generates a lowercase hexadecimal CSPRNG secret of hexLen characters via WebCrypto.
  - static stripFencedCodeBlocks(rawText = "") - Strips 3..6-backtick/tilde fenced blocks and inline backtick code spans so literals never spoof KV-ACK tags.
  - allocateFilePadId(preferredId = null) - Allocates or normalizes a monotonic F{n} file-pad identifier without colliding with prior file pads.
  - nextFilePadId() - Peeks the next unused monotonic F{n} file-pad identifier without mutating ledger state.
  - generateTurn1Pad(chatScope = this.chatScope, slotCount = KvPossessionLedger.DEFAULT_TURN1_SLOTS, opts = {}) - Mints and stores a 1-line 40-slot Turn-1 or late-bootstrap anchor_turn=k pad where each slot is used once.
  - generateFileEofPad(fileId = null, fileName = "attachment.txt", slotCount = KvPossessionLedger.DEFAULT_FILE_SLOTS) - Mints and registers an 8-slot attachment EOF pad trailer using monotonic F{n} identifiers.
  - registerFilePad(padSpec = {}, opts = {}) - Registers a file-EOF pad, rewriting duplicate F{n} IDs on different fileNames or recording legacy variants.
  - recordTurnPin(turnIndex, pinHex = null) - Records or mints the 6-hex breadcrumb pin for positive integer turnIndex and updates maxKnownTurn.
  - prepareOutboundChallenge(turnIndex, opts = {}) - Mints Turn-t pin and selects up to 3 un-echoed historical challenges (T1, midpoint T{m}, F{n}).
  - stampOutboundPrompt(promptText = "", turnIndex = 1, opts = {}) - Stamps an outbound user prompt idempotently with Turn-1/anchor_turn=k pad and tail WMC-KV challenge.
  - verifyAssistantResponse(responseText = "", expectedChallenge = null) - Verifies a settled assistant response against expectedChallenge outside fenced and inline code spans.
  - rehydrateFromDomTurns(domTurns = [], opts = {}) - Reconstructs pads, stamped t=N pins, maxKnownTurn, and consumed slots from rendered browser DOM turns.
  - toJSON() - Serializes ledger pads, stamped pins, monotonic counters, and consumed challenge state to plain JSON.
  - static fromJSON(snapshot = {}, opts = {}) - Hydrates a KvPossessionLedger instance from a serialized toJSON snapshot.
- Public Functions:
  - sanitizeIdentifier(rawVal, fallback = "chat", maxLen = 48) - Sanitizes a raw identifier into a bounded alphanumeric/underscore slug.
  - formatSlotNumber(slotNum, padWidth = 2) - Formats a 1-based slot number with leading zero-padding below 100.
  - normalizeChallengeKey(rawKey) - Normalizes a challenge key such as T1#02, F1#03, or T05 into canonical uppercase form.
  - parseSlotPairs(rawPairsText = "") - Parses whitespace-separated slot=hex pairs from a pad body string into a 1-based slot object.
  - maskPromptCodeSpans(rawPrompt = "") - Masks fenced (closed or unclosed) and inline code spans with non-whitespace sentinels for tail scans.

### audio/lib/javascript/mxy/core/chromex/PeriodicTablePickerGuard.js (248 lines, 13,874 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestPeriodicTablePickerGuard.js))

- Class PeriodicTablePickerGuard - Manages MAIN-world Periodic Table Easter-egg detection, dismissal, and picker entry hooks.
  - static getPreSyncBootstraps() - Returns zero-closure stages that run after menu overlay setup and before picker sync.
  - static getPostSyncBootstraps() - Returns zero-closure stages that wrap ensureThinkingLevelOnly and ensureModelSelected.
  - static getMainWorldBootstraps() - Returns all zero-closure Periodic Table guard stages in installation order.
  - static getMainWorldBootstrap() - Returns the primary Periodic Table detection bootstrap stage.
  - static installInCurrentContext(targetRt = null) - Installs all Periodic Table guard stages onto targetRt or window runtime.

### audio/lib/javascript/mxy/core/chromex/PickerClosedPillResolver.js (608 lines, 36,473 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestPickerClosedPillResolver.js))

- Class PickerClosedPillResolver - Resolves closed/split model & thinking pills, per-tab cache, and picker DOM diagnostics.
  - static isExplicitModeSwitcher(el = null) - Returns true when el is or resides inside an explicit bard-mode-switcher target.
  - static async unoccludeMobileSidenav(doc = globalThis.document, opts = {}) - Collapses an open mobile sidenav occluding the header mode picker before inspection.
  - static normalizeSlotKey(urlOrSlot = "") - Extracts the non-negative integer /u/{N} account slot key from a URL, path, or number.
  - static normalizeModelAndGear(rawText = "") - Normalizes a raw picker label into canonical model family and thinking gear tokens.
  - static parseCurrentlyAriaLabel(rawText = "") - Parses 'Open mode picker, currently <Family> <Level>' aria-labels into family and gear.
  - static readPickerSpans(el = null) - Reads live .picker-primary-text and .picker-secondary-text closed pill spans.
  - static recordVerifiedPickerState(state = {}, opts = {}) - Records verified model family and thinking gear in the per-slot/pathname tab cache.
  - static invalidateVerifiedPickerCache(opts = {}) - Invalidates cached verified picker state for the active scope or all scopes.
  - static resolveClosedOrSplitPill(doc = globalThis.document, desired = {}, opts = {}) - Resolves closed/split pills, open-menu checked state, or cached verified tab state.
  - static buildPickerDiagnostics(doc = globalThis.document, ctx = {}) - Collects structured pillText, menuFound, activeSlot, and sibling diagnostics from doc.
  - static formatFailureDetail(diag = {}, prefix = "") - Formats structured picker DOM diagnostics into an explicit failure detail suffix.
  - static getMainWorldBootstraps() - Returns ordered zero-closure MAIN-world bootstrap stage functions.
  - static getMainWorldBootstrap() - Returns the primary MAIN-world stage function.
  - static installInCurrentContext(targetRt = null) - Installs closed-pill resolver stages onto targetRt or window runtime and returns it.

### audio/lib/javascript/mxy/core/chromex/PickerSubmenuHelper.js (312 lines, 17,865 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestPickerSubmenuHelper.js))

- Class PickerSubmenuHelper - Handles Helium family parsing, closed-pill aria-labels, and two-step Thinking submenus.
  - static get FAMILY_TOKENS() - Returns canonical model family tokens including helium alongside hydrogen.
  - static normalizeModelText(raw = "") - Normalizes raw picker text by stripping icons, prefixes, and hyphen separators.
  - static extractFamily(raw = "") - Extracts the canonical lowercase model family token including helium.
  - static normalizeGear(raw = "") - Normalizes thinking effort text into XHIGH, HIGH, MED, LOW, or empty string.
  - static parseCurrentlyAriaLabel(rawText = "") - Parses 'Open mode picker, currently <Family> <Level>' aria-labels into family and gear.
  - static isThinkingSubmenuRow(elOrText, getTextParts = null) - Returns true when elOrText represents a collapsed Thinking level submenu row.
  - static findThinkingSubmenuRow(items = [], getTextParts = null) - Finds the first collapsed Thinking level submenu trigger row in items.
  - static async expandThinkingSubmenu(submenuEl, opts = {}) - Expands a collapsed Thinking level submenu row via click or keyboard navigation.
  - static async selectLevelFromSubmenu(spec, opts = {}) - Expands a collapsed Thinking level submenu and selects/verifies the requested gear.
  - static getMainWorldBootstraps() - Returns ordered zero-closure MAIN-world bootstrap stage functions.
  - static getMainWorldBootstrap() - Returns the primary MAIN-world core stage function.
  - static installInCurrentContext(targetRt = null) - Installs all PickerSubmenuHelper stages onto targetRt or window runtime.

### audio/lib/javascript/mxy/core/chromex/PromptAttachmentGuard.js (743 lines, 30,897 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestPromptAttachmentGuard.js))

- Class PromptAttachmentGuard - Capture-phase guard preventing composer sends with missing attachments.
  - constructor(opts = {}) - Bind DOM handles, upload registry, bypass callbacks, and modal state.
  - static stripIgnoredRegions(rawText = "") - Strip fenced blocks, blockquotes, and WMC-KV stamps from prompt text.
  - static normalizeAttachmentToken(rawName = "") - Strip paths, __ prefixes, and .txt wrappers into {full, stem} tokens.
  - static editDistance(a = "", b = "") - Compute Levenshtein edit distance between two strings.
  - static doesCandidateMatchClaim(claimName = "", candidateName = "") - Match claim against candidate by stem, prefix, or edit distance <= 2.
  - static extractAttachmentClaims(rawText = "", chipCount = 0) - Extract named and 0-chip unnamed attachment claims from prompt text.
  - static evaluatePrompt(rawText = "", { chipLabels = [], registryNames = [] } = {}) - Evaluate prompt text against chips and registry for missing files.
  - collectAvailableAttachments() - Collect live composer chip labels and scoped uploadedRegistry names.
  - inspectCurrentComposer(editorEl = null) - Inspect current composer text and attachments and return verdict.
  - dismissModal(focusEditor = true) - Close the confirmation modal and return focus to the composer.
  - async forceSubmitPending() - Close the modal and submit the pending prompt with guard bypassed.
  - install() - Attach capture-phase keydown and click listeners idempotently.
  - uninstall() - Remove capture-phase listeners and close any open modal cleanly.

### audio/lib/javascript/mxy/core/chromex/SafeTabSpawner.js (470 lines, 20,432 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestSafeTabSpawner.js))

- Class SafeTabSpawner - Coordinates rate-limited, same-window, WAF-aware Gemini tab creation across Chrome MV3 extensions.
  - constructor(opts = {}) - Initialize rate-limit windows, bound sleep, WAF cooldown, and clock.
  - static isSorryOrWafUrl(urlStr = "") - Returns true when urlStr points to Google's /sorry rate-limit challenge endpoint.
  - static isUnusualTrafficError(errOrText = "") - Returns true when an error message or page text indicates a Google /sorry unusual-traffic block.
  - static formatWafBlockMessage(detail = "", remainingMs = 0) - Formats an operator-facing diagnostic message when Google's /sorry block trips the circuit breaker.
  - static formatRetryWait(waitMs = 0) - Formats a millisecond retry cooldown into compact human-readable minutes and seconds (e.g. '3m 42s').
  - static sanitizeWindowBounds(rawBounds = null) - Sanitizes optional Chrome window bounds into integer {left, top, width, height} fields.
  - recordWafBlock(reason = "google_sorry_redirect", chromeApi = globalThis.chrome) - Latches the browser-wide WAF cooldown circuit breaker and invokes onWafTripped to halt background activity.
  - clearWafBlock(chromeApi = globalThis.chrome) - Clears any active WAF cooldown latch and resets persisted session block timestamps.
  - getWafStatus(chromeApi = globalThis.chrome) - Returns current WAF cooldown status and remaining milliseconds for chromeApi.
  - async inspectTabForWaf(tabId, chromeApi = globalThis.chrome) - Inspects tabId URL after navigation and trips the WAF circuit breaker if redirected to google.com/sorry.
  - claimTab(tabId, claimOwner = "claimed", chromeApi = globalThis.chrome) - Exclusively claim tabId for claimOwner; return false if taken.
  - isTabClaimed(tabId, chromeApi = globalThis.chrome) - Return true when tabId has already been exclusively claimed.
  - async openGeminiTab(opts = {}) - Open a Gemini tab or right-docked window with optional FIFO queuing and tab claim.

### audio/lib/javascript/mxy/core/chromex/TabIpcBreaker.js (221 lines, 10,173 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestTabIpcBreaker.js))

- Class TabIpcBreaker - Per-tab 1-in-flight 4s IPC timeout circuit breaker for MV3 sendMessage and executeScript.
  - constructor(opts = {}) - Initializes per-tab in-flight locks, hung-tab pause map, and injectable timer seams.
  - isInFlight(tabId) - Returns true when tabId currently has an in-flight IPC call.
  - isTabHung(tabId) - Returns true when tabId tripped the timeout circuit breaker and is paused.
  - shouldSkipTick(tabId) - Returns true when periodic ticks for tabId must pause due to in-flight or hung state.
  - getTabState(tabId) - Returns a shallow diagnostic snapshot of in-flight and hung state for tabId.
  - resetTab(tabId) - Clears the hung-tab pause latch for tabId so ticks and IPC resume.
  - clearTab(tabId) - Removes all in-flight and hung tracking state for tabId on tab removal.
  - async runWithGuard(tabId, opName, invokeFn, opts = {}) - Enforces 1-in-flight concurrency and a 4s timeout circuit breaker around invokeFn.
  - async sendMessage(tabId, payload, opts = {}) - Sends a 1-in-flight 4s timeout-guarded chrome.tabs.sendMessage call to tabId.
  - async executeScript(tabId, injectSpec, opts = {}) - Runs a 1-in-flight 4s timeout-guarded chrome.scripting.executeScript call on tabId.
  - dispose() - Clears all tracked in-flight and hung tab states on teardown.

### audio/lib/javascript/mxy/core/chromex/TabSidePanelRouter.js (401 lines, 13,383 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestTabSidePanelRouter.js))

- Class TabSidePanelRouter - Shared Chrome MV3 per-tab sidepanel router, sidepanel-side tab resolver,
  - static install(opts = {}, chromeApi = globalThis.chrome)
  - static parseTabIdFromSearch(locationSearch = "")
  - static deriveAccountScopedUrl(currentTabUrl, origin, defaultUrl, appPathSuffix = "/app")
  - static async isTabOpen(tabId, chromeApi = globalThis.chrome)
  - static async resolveInitialTabId(initialTabId, origin = "", chromeApi = globalThis.chrome)
  - static async resolveLockedTab(opts = {}, chromeApi = globalThis.chrome)
  - static formatTabStateKey(keyPrefix, tabId = null)
  - static async loadIsolatedTabState(opts = {}, chromeApi = globalThis.chrome) - Loads isolated per-tab run state (<keyPrefix><tabId>) with live-tab verification:
  - static async saveIsolatedTabState(keyPrefix, tabId, stateObj, chromeApi = globalThis.chrome)
  - static async loadVersionedState(storageKey, schemaVersion, defaultState = {}, busyStatuses = [], pausedStatus = "PAUSED", chromeApi = globalThis.chrome)
  - static async saveVersionedState(storageKey, stateObj, chromeApi = globalThis.chrome)

### audio/lib/javascript/mxy/core/chromex/ThinkingIdleGuard.js (233 lines, 9,021 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestThinkingIdleGuard.js))

- Class ThinkingIdleGuard - Evaluates 600s pre-output thinking holds and structural DOM readiness.
  - static bindMonitor(monitorCls) - Binds ThinkingIdleGuard onto a GeminiPageStateMonitor class seam.
  - static bindHostCallable(fn, receiver = globalThis) - Binds a host callable to its owning receiver to prevent Illegal invocation.
  - static hasCompletedDuration(headerText = "") - Returns true when headerText indicates a completed thought duration.
  - static evaluateThinking({ hasThoughtsContainer = false, thoughtHeaderText = "", hasBottomActionBar = false, ariaBusy = false, hasProgressSpinner = false, visibleChars = 0, stopVisible = false, hasExplicitError = false, stalledMs = 0, maxPreOutputStallMs = ThinkingIdleGuard.PRE_OUTPUT_THINKING_CAP_MS, maxPostOutputStallMs = ThinkingIdleGuard.POST_OUTPUT_THOUGHT_STALL_MS, } = {}) - Evaluates active pre-output (600s) and post-output (15s) thinking.
  - static hasTelemetryFooter(text = "") - Returns true when text contains a settled Context Telemetry footer.
  - static isSettledErrorStubText(text = "", { hasCodeBlocks = false } = {}) - Returns true when text is a short non-code canned Neon or platform error stub.
  - static canClearPhantomStop({ stopVisible = false, hasBottomActionBar = false, hasTurnTelemetry = false, hasTelemetryFooter = false, hasTelemetry = false, hasExplicitError = false, hasCodeBlocks = false, cleanTurnText = "", turnText = "", thinkingActive = false, uploadInProgress = false, replaySendActive = false, zeroDeltaMs = 0, minIdleMs = ThinkingIdleGuard.PHANTOM_STOP_AUTO_HEAL_MS, minErrorIdleMs = ThinkingIdleGuard.ERROR_STOP_AUTO_CLEAR_MS, } = {}) - Returns true when a phantom or error-stub Stop latch clears with zero char delta.
  - static canAutoHealStream({ stopVisible = false, explicitStoppedOrAbort = false, hasBottomActionBar = false, hasTurnTelemetry = false, hasTelemetryFooter = false, hasTelemetry = false, hasExplicitError = false, hasCodeBlocks = false, cleanTurnText = "", turnText = "", thinkingActive = false, uploadInProgress = false, replaySendActive = false, visibleChars = 0, hasNewModelTurn = false, zeroDeltaMs = 0, staleStreamAutoHealMs = ThinkingIdleGuard.PHANTOM_STOP_AUTO_HEAL_MS, minErrorIdleMs = ThinkingIdleGuard.ERROR_STOP_AUTO_CLEAR_MS, } = {}) - Evaluates whether a stalled stream, baseline, or error-stub Stop latch can auto-heal.
  - static normalizeStructuralSignals(raw = {}, opts = {}) - Normalizes raw or poll signals into structural DOM readiness fields.
  - static evaluateStructuralReadiness(raw = {}, opts = {}) - Evaluates structural DOM turn readiness with the 600s safety backstop.
  - static isPickerIdlePageState(pageState = "") - Returns true when pageState is IDLE or COMPLETE for picker checks.

### audio/lib/javascript/mxy/core/chromex/UploadSpinnerTimeoutHelper.js (178 lines, 11,528 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestUploadSpinnerTimeoutHelper.js))

- Class UploadSpinnerTimeoutHelper - Encapsulates 25s UPLOADING chip-spinner timeout detection, wedged chip clearing, and 1-shot retry.
  - static resolveTimeoutMs(opts = null) - Resolves effective spinner timeout milliseconds, defaulting to 25000ms.
  - static isWedgedSpinnerActive(rt = null) - Returns true when the supplied runtime reports an active upload spinner.
  - static clearWedgedUploadChips(doc = globalThis.document, targetSpecs = []) - Click-removes wedged composer upload chips matching targetSpecs and resets file inputs.
  - static async waitForSpinnerOrTimeout(rtOrOpts = null, timeoutMs = UploadSpinnerTimeoutHelper.DEFAULT_SPINNER_TIMEOUT_MS, pollMs = 150) - Polls upload spinner activity until cleared or timeoutMs elapses.
  - static async runWithSpinnerTimeoutRetry(opts = {}) - Executes an upload attempt with bounded 1-shot clear-and-retry on spinner timeout.
  - static async waitColdTabPostUploadSettle(opts = {}) - Awaits the 2.5s post-upload settle delay on cold-tab uploads before submission.
  - static async dwellHumanPace(phase = "step", opts = {}) - Awaits a jittered 1.2-2.6s human dwell delay via HumanPaceClock.
  - static getMainWorldBootstrap() - Returns the self-contained MAIN-world spinner-timeout bootstrap function.
  - static getColdTabSettleBootstrap() - Returns the zero-closure MAIN-world cold-tab post-upload settle bootstrap stage.
  - static getMainWorldBootstraps() - Returns the ordered array of native zero-closure MAIN-world stage functions.
  - static installInCurrentContext(targetRt = null) - Installs upload spinner timeout recovery helpers onto targetRt or window.

### audio/lib/javascript/mxy/core/chromex/WebTurnReadinessMonitor.js (492 lines, 18,015 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestWebTurnReadinessMonitor.js))

- Class WebTurnReadinessMonitor - Evaluates multi-LLM web turn readiness from structural DOM signals.
  - constructor(opts = {}) - Initializes provider adapter, 600s safety backstop, and mutation state.
  - static bindHostCallable(fn, receiver = globalThis) - Binds a host callable to its owning receiver to prevent Illegal invocation.
  - static normalizeProvider(provider = "gemini") - Normalizes a provider token to gemini, claude, chatgpt, or grok.
  - static getAdapterSpec(provider = "gemini") - Returns structural DOM selector descriptors for provider.
  - static normalizeSignals(raw = {}, opts = {}) - Normalizes raw or poll fields into the 5 structural DOM signals.
  - static extractDomSignals(doc, opts = {}) - Extracts normalized structural DOM signals from a document or container.
  - static evaluateReadiness(rawSignals = {}, opts = {}) - Evaluates structural DOM signals with a 600,000ms dead-socket backstop.
  - static isBusySnapshot(rawSignals = {}, opts = {}) - Returns true when structural signals indicate an active turn or lock.
  - observe(rawSignals = {}, opts = {}) - Records structural DOM mutation activity and evaluates turn readiness.
  - reset(nowMs = null) - Resets tracked DOM mutation timestamps and cached structural verdict.

### audio/lib/javascript/mxy/core/chromex/WorkerTimer.js (219 lines, 6,930 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/chromex/TestWorkerTimer.js))

- Class WorkerTimer - Unthrottled MV3 Blob Worker timer with bound host fallbacks & Web Locks.
  - static bindHostFn(fn, receiver = globalThis) - Bind a host function to its receiver to avoid Illegal invocation.
  - static canUseBlobWorker(opts = {}) - Return true when Blob Workers are available and CSP-safe.
  - constructor(opts = {}) - Initialize an extension Blob Worker timer or setTimeout fallback.
  - sleep(ms) - Resolve after ms via the Blob Worker or bound setTimeout.
  - dispose() - Terminate active Blob Worker, revoke URL, and resolve sleeps.
  - static sleep(ms) - Sleep for ms using the shared process-wide WorkerTimer.
  - static resetSharedInstance() - Dispose and clear the shared WorkerTimer instance.
  - static formatTabLockName(lockPrefix, tabId = null) - Format a Web Lock name scoped to tabId or unpinned.
  - static async runWithWakeLock(lockName, asyncTaskFn, locksApi = globalThis.navigator?.locks) - Run asyncTaskFn inside a bound navigator.locks.request lease.
  - static async runWithTabWakeLock(lockPrefix, tabId, asyncTaskFn, locksApi = globalThis.navigator?.locks) - Run asyncTaskFn inside a tab-scoped Web Lock lease.

### audio/lib/javascript/mxy/core/markdown/MarkdownFenceCodec.js (293 lines, 10,876 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/markdown/TestMarkdownFenceCodec.js))

- Class MarkdownFenceCodec - Provides outer code-fence unwrapping, stream pipe-escape repair, and chunk overlap joining.
  - static hasSanitizerCorruption(text) - Returns true when text contains Gemini's LaTeX pipe-escape corruption sequence.
  - static normalizePipeEscapes(text) - Replaces all LaTeX pipe-escape sequences with ASCII | characters.
  - static stripBracketTrailers(text, trailerTags = MarkdownFenceCodec.DEFAULT_TRAILER_TAGS) - Strips configured bracketed trailer tags and telemetry footers.
  - static unwrapOuterFence(rawResponse, opts = {}) - Unwraps an outer 3..6-backtick fence, strips trailers, and repairs pipe escapes for code payloads.
  - static stripDuplicatedLineOverlap(prevTrim, nextTrim, minMatchChars = 60, maxLines = 30) - Strips duplicated boundary lines between two adjacent continuation chunks.
  - static smartJoinChunks(chunks, explicitSeparator, dedupeCodeOverlap = true) - Joins multi-turn text or code chunks while deduplicating overlapping boundary lines.

### audio/lib/javascript/mxy/core/prompts/PromptCatalog.js (373 lines, 13,201 bytes | Synced (core) | Test: OK (core/tests/javascript/mxy/core/prompts/TestPromptCatalog.js))

- Class PromptCatalog - Zero-data reader and hydrator for compiled prompts_catalog.json files.
  - static normalizeStem(nameOrStem = "") - Normalizes a prompt or snippet path/filename into a validated stem.
  - static resetCache() - Clears the in-memory prompt catalog cache and pending preload promise.
  - static setCatalog(catalogObj) - Installs a parsed prompt catalog object into the in-memory cache.
  - static loadFromFile(filePath) - Loads and caches a prompts_catalog.json file synchronously in Node.
  - static async preload(opts = {}) - Preloads data/prompts_catalog.json asynchronously in MV3 or browser.
  - static getCatalog(opts = {}) - Returns the active prompt catalog, lazily discovering it in Node tests.
  - static extractSection(markdownText = "", sectionTitle = "", strict = true) - Extracts trimmed Markdown beneath an ATX heading outside code fences.
  - static hydrateVars(templateText = "", vars = {}, opts = {}) - Substitutes {{VAR}} placeholders in a single simultaneous pass.
  - static getEntry(stemOrKey, bucket = "prompts", opts = {}) - Looks up a compiled entry object from prompts, profiles, or snippets.
  - static getTemplate(stemOrKey, opts = {}) - Returns expanded template text (supporting 'stem#Section' selectors).
  - static render(stemOrKey, vars = {}, opts = {}) - Renders a template or 'stem#Section' slice with single-pass variables.
  - static renderSection(stem, sectionTitle, vars = {}, opts = {}) - Renders an explicit ATX section inside stem with single-pass variables.
