# audio CLI & Make Target Reference

Auto-generated Zero-CWD CLI and Make target index for audio.

## 1. Make Targets

- **make -C audio import** - Import novel Recorder downloads into hcip/data/audio/meetings and seed context.md
- **make -C audio import-%** (pattern) - Import Recorder downloads routed by project, collection, or project-collection slug
- **make -C audio prep** - Auto-chunk pending original.m4a recordings honoring context.md acoustic profiles
- **make -C audio transcribe** - Auto-chunk pending recordings and export pre-seeded transcribe_chunk SPRINT waves
- **make -C audio synthesize** - Export 5-file Layer-A/Layer-B synthesis waves and compile conversation.md + HTML
- **make -C audio meetings-status** - Print =80-col stage-grouped 5-file readiness, speaker counts, and chain status
- **make -C audio meetings-transcribe** - Run unblocked raw .m4a chunk transcription waves across HCIP meetings
- **make -C audio meetings-analyze-all** - Run autonomous multi-wave HCIP meeting chainer with auto-chat rotation and NEXT_STEPS refresh
- **make -C audio meetings-preflight** - Read-only meetings readiness, chunk transcription, and 5-file synthesis preflight
- **make -C audio meetings-audit-speakers** - Audit unresolved unknown speaker labels and dialogue samples across HCIP meetings
- **make -C audio meetings-sanitize-speakers** - Interactively resolve unknown speakers and update transcript.md + context.md in HCIP meetings
- **make -C audio meetings-fix** - Launch loopback browser speaker sanitizer UI with audio playback for HCIP meetings
- **make -C audio meetings-export-triage** - Export consolidated SPEAKER_TRIAGE.md and speaker_resolutions.json across HCIP meetings
- **make -C audio meetings-apply-triage** - Apply confirmed names from speaker_resolutions.json across HCIP meetings atomically
- **make -C audio meetings-repair-timestamps** - Calibrate chunk and transcript.md timestamps via ffprobe across HCIP meetings
- **make -C audio meetings-repair-timestamps-dry** - Dry-run preview of ffprobe timestamp calibration across HCIP meetings
- **make -C audio meetings-transcribe-waves** - Auto-chunk pending HCIP meetings and export scoped transcribe_chunk waves
- **make -C audio meetings-synthesize-waves** - Export scoped 5-file synthesis waves and compile HCIP meetings HTML
- **make -C audio meetings-html** - Assemble conversation.md and compile conversation.html across HCIP meetings only
- **make -C audio moonshots-provenance** - Backfill item_meta.json caption_auto vs audio_diarized across HCIP Moonshots
- **make -C audio moonshots-diarize-dry** - Dry-run preview of speaker-attributed HCIP Moonshots diarization wave export
- **make -C audio moonshots-diarize** - Download audio, extract hints, PTS-slice chunks, and export HCIP Moonshots waves
- **make -C audio serve** - Launch localhost:$(PORT) FFmpeg, context & symlink HTTP companion bridge
- **make -C audio live-serve** - Launch localhost:$(LIVE_PORT) Metaudio Live Borg portal, Opus ingest & spoken co-pilot
- **make -C audio live-status** - Print active Metaudio Live session status and workspace-relative live directory
- **make -C audio chunk** - Auto-chunk all pending original.m4a recordings honoring context.md acoustic profiles
- **make -C audio chunk-%** (pattern) - One-shot FFmpeg level & slice for a specific original.m4a path or item target
- **make -C audio html** - Compile conversation.html across all items in PROJECT/data/audio/
- **make -C audio html-%** (pattern) - Compile a specific conversation.md or item folder into collapsible conversation.html
- **make -C audio html-all** - Compile conversation.html across all items in PROJECT/data/audio/
- **make -C audio assemble-conversations** - Stitch context.md + summary.md + details.md + analysis.md + transcript.md
- **make -C audio corpus-queue** - Export ready-to-run transcript synthesis batch manifest JSON
- **make -C audio meetings-bundle** - Bundle recorded meeting syntheses into PROJECT/data/audio/PROJECT_meetings_bundle.md
- **make -C audio rollup-analysis** - Bundle summary.md and/or context.md files
- **make -C audio rollup-summaries** - Bundle cross-collection summary.md files
- **make -C audio clean-chunks** - Purge regenerable chunk/scratch files and sync conversation.md + rollup symlinks
- **make -C audio clean-chunks-dry** - Dry-run preview of removable audiox chunk intermediates
- **make -C audio clean-top-shims-dry** - Preview retired top-level mxy.audio shims, shim tests, and *.bak files for removal
- **make -C audio clean-top-shims** - Remove retired top-level mxy.audio shims, duplicate shim tests, and *.bak clutter
- **make -C audio migrate-dry** - Dry-run preview of PROJECT/data/{audio,youtube} - PROJECT/data/audio migration
- **make -C audio migrate** - Execute idempotent PROJECT/data/{audio,youtube} - PROJECT/data/audio migration
- **Inherited (.Makefile.inherit):** help, test, index, bundle, bundle-dl, bundle-tests, scan, build, version-check, release-preflight, clean-temp, clean

## 2. CLI Entrypoints (bin/)

### audio/bin/audio.py

- **Summary:** Zero-CWD single-entrypoint categorized CLI for Metaxy Audio (maudio).
- **Invoke:** python3 audio/bin/audio.py

### audio/bin/audio_live.py

- **Summary:** Zero-CWD CLI for Metaudio Live Opus ingest, triggers, and co-pilot.
- **Invoke:** python3 audio/bin/audio_live.py
- **Options:**
  - --project
  - --projects-root
  - --audio-root
  - --host
  - --port
  - --serve
  - --status
  - --start SLUG
  - --title
  - --speakers
  - --session-id
  - --stop
  - --collection
  - --bookmark LABEL
  - --ingest-file PATH
  - --ask QUESTION
  - --no-tts
  - --voice
  - --tts-out
  - --issue-token
  - --email
  - --roles
  - --asr-endpoint
  - --chat-endpoint
  - --tts-endpoint

### audio/bin/bundle_analysis.py

- **Summary:** Zero-CWD CLI bundling summary.md and/or context.md rollups with sentinels.
- **Invoke:** python3 audio/bin/bundle_analysis.py
- **Options:**
  - items - Optional explicit item folder paths (audiox-relative or disk)
  - -s, --summary - Include unversioned summary.md files in the bundle
  - -c, --context - Include user-authored context.md files in the bundle
  - --require-context - With --summary --context, restrict to items with context.md
  - --project - Target domain project (default: hcip)
  - --audiox-root
  - --collections - Comma-separated collection names (default: all subdirs)
  - --start - Inclusive start date prefix YYYYmmdd (or YYYY-MM-DD)
  - --end - Inclusive end date prefix YYYYmmdd (or YYYY-MM-DD)
  - -n, --limit - Select at most the N most recent matching items (0 = unlimited)
  - --reverse - Order Newest-to-Oldest instead of chronological Oldest-to-Newest
  - -o, --output - Optional explicit output Markdown file path

### audio/bin/bundle_meeting_metas.py

- **Summary:** Version-aware Zero-CWD CLI bundler for audiox meeting and channel items.
- **Invoke:** python3 audio/bin/bundle_meeting_metas.py
- **Options:**
  - paths
  - --project - Domain project (default: hcip)
  - --collection - Collection folder under data/audiox/ (inferred or meetings)
  - --max-version - Optional upper version bound N when selecting _vK syntheses
  - -o, --output - Output bundled Markdown path

### audio/bin/bundle_summaries.py

- **Summary:** Zero-CWD CLI wrapper around bundle_analysis defaulting to --summary.
- **Invoke:** python3 audio/bin/bundle_summaries.py

### audio/bin/clean_interview_audio.py

- **Summary:** Zero-CWD CLI for audiox chunk cleanup, timestamp alignment, and retirement.
- **Invoke:** python3 audio/bin/clean_interview_audio.py
- **Options:**
  - paths
  - --projects-root PATH - Optional PROJECTS_ROOT override.
  - --project - Domain project when paths are omitted (default: hcip)
  - --collections - Optional collection slugs to scope timestamp calibration.
  - --repair-timestamps - Calibrate part and transcript.md timestamps against ffprobe durations.
  - --acoustic - Enable ffmpeg silencedetect speech-onset anchoring (default).
  - --no-acoustic - Disable ffmpeg silencedetect speech-onset anchoring.
  - --json - Emit machine-readable JSON summary for timestamp calibration.
  - --retire-ext - Remove retired audio/ext/, MV3 manifests, and vendored JS.
  - --retire-shims - Remove retired top-level mxy.audio shims, shim tests, and *.bak.
  - -n, --dry-run - Preview removable files, repairs, and symlink updates without writes
  - -q, --quiet - Print only aggregate summary lines

### audio/bin/diarize_youtube.py

- **Summary:** Zero-CWD CLI for YouTube and Moonshots speaker-attributed diarization.
- **Invoke:** python3 audio/bin/diarize_youtube.py
- **Options:**
  - --projects-root PATH
  - -p, --project SLUG
  - -c, --collection, --collections SLUG - Target collection slug(s) (default: moonshots).
  - --since YYYY-MM-DD - Inclusive publish_date lower bound (YYYY-MM-DD or YYYYMMDD).
  - --until YYYY-MM-DD - Inclusive publish_date upper bound (YYYY-MM-DD or YYYYMMDD).
  - --item SLUG - Filter to one episode folder slug, 11-char video ID, or URL.
  - -n, --limit N - Upgrade at most N eligible items in this invocation.
  - --chunk-mins MINS - Optional chunk window length in minutes (default: profile auto).
  - --gear - Optional transcription wave gear override (LOW, MED, HIGH).
  - --model MODEL - Optional picker model label or effort-only.
  - --stage-next - Stage wave 1 onto Hodo /composer-queue after export.
  - --bridge-url URL
  - --status - Print collection readiness and transcript provenance audit.
  - --stamp-provenance - Backfill item_meta.json caption_auto vs audio_diarized records.
  - -n-dry, --dry-run - Preview planned upgrades and waves without mutating disk.
  - --force - Re-slice and re-export waves even for audio_diarized items.
  - --json

### audio/bin/export_corpus_queue.py

- **Summary:** Zero-CWD CLI preparing chunks, exporting waves, and compiling HTML.
- **Invoke:** python3 audio/bin/export_corpus_queue.py
- **Options:**
  - --projects-root PATH
  - -p, --project SLUG
  - --target-version VER
  - --collections - Optional collection slugs (default: meetings moonshots misc).
  - --status
  - --prep
  - --transcribe
  - --gear - Optional transcription wave gear override (LOW, MED, HIGH).
  - --synthesize
  - --html
  - --archive-pre-v29
  - --assemble
  - --export-sprints
  - --preflight
  - --allow-unknown-speakers - Allow synthesis wave export when unknown speaker labels remain.
  - --stage-next - Stage the next exported SPRINT wave onto /composer-queue.
  - --bridge-url URL
  - --summaries-only
  - --details-only
  - --force
  - -o, --output PATH
  - --json

### audio/bin/import_recordings.py

- **Summary:** Zero-CWD CLI to stage Recorder downloads and scaffold speaker context.md.
- **Invoke:** python3 audio/bin/import_recordings.py
- **Options:**
  - --projects-root PATH - Optional workspace PROJECTS_ROOT override.
  - -s, --source PATH - Explicit audio file, .zip bundle, or dir (default: ~/Downloads).
  - -p, --project SLUG - Target sibling project slug (default: hcip).
  - -c, --collection SLUG - Target audiox collection slug (default: meetings).
  - -t, --target SLUG - Pattern target resolving project, collection, or proj-collection.
  - --dry-run - Preview planned staging paths without writing files.
  - --json - Emit structured JSON import summary on stdout.

### audio/bin/migrate_audio_layout.py

- **Summary:** Zero-CWD CLI migrating data/audio and data/youtube into data/audiox.
- **Invoke:** python3 audio/bin/migrate_audio_layout.py
- **Options:**
  - --project - Target domain project name (default: hcip)
  - --version - Explicit version N for migrated *_vN.md syntheses
  - --apply - Execute live filesystem migration (defaults to dry-run)
  - --dry-run - Preview migration actions without mutating disk (default)
  - --keep-legacy-youtube - Copy rather than remove source data/youtube/CHANNEL/*.md

### audio/bin/prep_interview_audio.py

- **Summary:** Zero-CWD CLI for multi-profile FFmpeg chunking and HTTP companion bridge.
- **Invoke:** python3 audio/bin/prep_interview_audio.py
- **Options:**
  - input_file - Path to item_dir/original.m4a
  - --project - Default domain project for --serve (default: hcip)
  - --profile - Acoustic filter profile (default: auto; checks context.md)
  - --switch-profile MM:SS:PROFILE - Repeatable mid-recording profile transition timestamp and profile
  - --chunk-mins - Chunk duration in minutes (20.0 restaurant, 30.0 otherwise)
  - --overlap-secs - Overlap seconds between consecutive chunks (default: 0.0)
  - --serve - Run local HTTP companion bridge
  - --audio-root
  - --port

### audio/bin/render_conversation_html.py

- **Summary:** Zero-CWD CLI compiling audiox conversation.md files into conversation.html.
- **Invoke:** python3 audio/bin/render_conversation_html.py
- **Options:**
  - targets - Path(s) to conversation.md, item folder(s), or collections
  - -o, --output - Explicit output .html file path (single target only)
  - --project - Domain project for --all or relative audiox paths (default: hcip)
  - --all
  - --collapse-transcript - Start Verbatim Master Transcript section collapsed by default
  - --open - Open generated conversation.html file(s) in default browser

### audio/bin/resolve_speakers.py

- **Summary:** Zero-CWD CLI auditing, triaging, and resolving unknown speakers.
- **Invoke:** python3 audio/bin/resolve_speakers.py
- **Options:**
  - --projects-root PATH
  - -p, --project SLUG
  - --collections - Collection slugs to scan (default: meetings).
  - --audit - Print read-only unknown-speaker audit table and sample turns.
  - --ui - Launch loopback browser speaker sanitizer UI with audio playback.
  - --host - Loopback bind host for --ui (default: 127.0.0.1).
  - --port - Loopback bind port for --ui (default: 7706).
  - --no-open - Do not automatically open the browser when launching --ui.
  - --export-triage - Export consolidated SPEAKER_TRIAGE.md and speaker_resolutions.json.
  - --apply-triage - Apply confirmed speaker names from speaker_resolutions.json or --map-file.
  - --map-file PATH - Explicit JSON or ItemSlug:Old=New map file for --apply-triage.
  - --auto-context - Infer unambiguous 2-person speaker maps from context.md and slugs.
  - --no-samples - Omit 3-exchange dialogue samples in --audit table output.
  - --map OLD=NEW - Deterministic speaker mapping (Old=New or ItemSlug:Old=New).
  - --dry-run - Preview transcript and context updates without writing files.
  - --json

### audio/bin/reversion_audio.py

- **Summary:** Zero-CWD CLI renaming *_vFROM.* to *_vTO.* or purging summary_v*.md.
- **Invoke:** python3 audio/bin/reversion_audio.py
- **Options:**
  - --project - Target domain project (default: hcip)
  - --from-version - Source version integer to rename from (default: 10)
  - --to-version - Destination version integer to rename to (default: 9)
  - --purge-versioned-summaries - Delete legacy summary_v*.md files under data/audiox/
  - --apply - Execute changes on disk (defaults to --dry-run preview)
  - --dry-run - Preview changes without modifying disk (default)
  - --overwrite - Overwrite destination *_vTO.* if it already exists

### audio/bin/run_meetings_pipeline.py

- **Summary:** Zero-CWD CLI orchestrating chained multi-wave HCIP meeting sprints.
- **Invoke:** python3 audio/bin/run_meetings_pipeline.py
- **Options:**
  - --projects-root PATH
  - -p, --project SLUG
  - --collections - Optional collection slugs (default: meetings).
  - --target-version VER
  - --tier - Synthesis capability tier for Layer-A and Layer-B waves.
  - --model MODEL - Optional picker model override or effort-only to omit model switching and rely on active browser model...
  - --gear - Optional transcription wave gear override (LOW, MED, HIGH).
  - --status - Print =80-col stage-grouped readiness tables and chain status.
  - --transcribe-only, --transcribe - Run raw M4A chunk transcription waves without speaker blocking.
  - --dry-run - Preview multi-wave plan without writing files or enqueuing.
  - --plan-only - Write wave packs and SPRINT manifests without enqueuing Wave 1.
  - --stage-only - Stage Wave 1 onto /composer-queue without auto-sending.
  - --allow-unknown-speakers - Allow synthesis waves when unknown speaker labels remain.
  - --strict-all-speakers - Block all synthesis waves if any sibling has unknown speakers.
  - --no-repair-timestamps - Skip automatic preflight chunk timestamp repair.
  - --force - Force Layer-A and Layer-B re-synthesis on completed meetings.
  - --bridge-url URL - Companion bridge base URL hosting /composer-queue.
  - --json
