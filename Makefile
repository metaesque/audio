PROJECT_DESC := Multi-project audio importer, profile chunker, corpus wave builder & rollup synthesizer
PROJECT_BUILD_TARGETS := meetings-bundle
PROJECT_CLEAN_TARGETS := clean-chunks
PORT ?= 8765
LIVE_PORT ?= 8767

_AX_MAKEFILE_DIR := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
_AX_WS_ROOT := $(abspath $(_AX_MAKEFILE_DIR)/..)
_AX_PATH_PY := $(shell command -v python3 2>/dev/null)
_AX_NON_SYS_PY := $(if $(filter-out /usr/bin/python3,$(_AX_PATH_PY)),$(_AX_PATH_PY),)
PYTHON ?= $(or \
	$(if $(VIRTUAL_ENV),$(wildcard $(VIRTUAL_ENV)/bin/python3),),\
	$(wildcard $(_AX_WS_ROOT)/.venv/bin/python3),\
	$(wildcard $(_AX_WS_ROOT)/venv/bin/python3),\
	$(wildcard $(abspath $(_AX_WS_ROOT)/..)/.venv/bin/python3),\
	$(wildcard $(abspath $(_AX_WS_ROOT)/..)/venv/bin/python3),\
	$(wildcard $(abspath $(_AX_WS_ROOT)/../..)/.venv/bin/python3),\
	$(wildcard $(abspath $(_AX_WS_ROOT)/../../..)/.venv/bin/python3),\
	$(_AX_NON_SYS_PY),\
	$(_AX_PATH_PY),\
	/usr/bin/python3)

include ../.Makefile.inherit

.PHONY: import prep transcribe synthesize serve live-serve live-status chunk \
	html html-all assemble-conversations corpus-queue meetings-bundle \
	meetings-status meetings-transcribe meetings-analyze-all meetings-preflight \
	meetings-audit-speakers meetings-sanitize-speakers meetings-fix \
	meetings-export-triage meetings-apply-triage meetings-repair-timestamps \
	meetings-repair-timestamps-dry meetings-transcribe-waves \
	meetings-synthesize-waves meetings-html moonshots-provenance \
	moonshots-diarize-dry moonshots-diarize rollup-analysis rollup-summaries \
	clean-chunks clean-chunks-dry clean-top-shims-dry clean-top-shims \
	migrate-dry migrate

import: ## Import novel Recorder downloads into hcip/data/audio/meetings and seed context.md
	@$(PYTHON) "$(PROJECT_DIR)/bin/import_recordings.py"

import-%: ## Import Recorder downloads routed by project, collection, or project-collection slug
	@$(PYTHON) "$(PROJECT_DIR)/bin/import_recordings.py" --target "$*"

prep: ## Auto-chunk pending original.m4a recordings honoring context.md acoustic profiles
	@$(PYTHON) "$(PROJECT_DIR)/bin/export_corpus_queue.py" --prep

transcribe: ## Auto-chunk pending recordings and export pre-seeded transcribe_chunk SPRINT waves
	@$(PYTHON) "$(PROJECT_DIR)/bin/export_corpus_queue.py" --transcribe

synthesize: ## Export 5-file Layer-A/Layer-B synthesis waves and compile conversation.md + HTML
	@$(PYTHON) "$(PROJECT_DIR)/bin/export_corpus_queue.py" --synthesize

meetings-status: ## Print <=80-col stage-grouped 5-file readiness, speaker counts, and chain status
	@$(PYTHON) "$(PROJECT_DIR)/bin/run_meetings_pipeline.py" --project hcip --collections meetings --status

meetings-transcribe: ## Run unblocked raw .m4a chunk transcription waves across HCIP meetings
	@$(PYTHON) "$(PROJECT_DIR)/bin/run_meetings_pipeline.py" --project hcip --collections meetings --transcribe-only

meetings-analyze-all: ## Run autonomous multi-wave HCIP meeting chainer with auto-chat rotation and NEXT_STEPS refresh
	@$(PYTHON) "$(PROJECT_DIR)/bin/run_meetings_pipeline.py" --project hcip --collections meetings

meetings-preflight: ## Read-only meetings readiness, chunk transcription, and 5-file synthesis preflight
	@$(PYTHON) "$(PROJECT_DIR)/bin/export_corpus_queue.py" --project hcip --collections meetings --transcribe --synthesize --preflight

meetings-audit-speakers: ## Audit unresolved unknown speaker labels and dialogue samples across HCIP meetings
	@$(PYTHON) "$(PROJECT_DIR)/bin/resolve_speakers.py" --project hcip --collections meetings --audit

meetings-sanitize-speakers: ## Interactively resolve unknown speakers and update transcript.md + context.md in HCIP meetings
	@$(PYTHON) "$(PROJECT_DIR)/bin/resolve_speakers.py" --project hcip --collections meetings

meetings-fix: ## Launch loopback browser speaker sanitizer UI with audio playback for HCIP meetings
	@$(PYTHON) "$(PROJECT_DIR)/bin/resolve_speakers.py" --project hcip --collections meetings --ui

meetings-export-triage: ## Export consolidated SPEAKER_TRIAGE.md and speaker_resolutions.json across HCIP meetings
	@$(PYTHON) "$(PROJECT_DIR)/bin/resolve_speakers.py" --project hcip --collections meetings --export-triage

meetings-apply-triage: ## Apply confirmed names from speaker_resolutions.json across HCIP meetings atomically
	@$(PYTHON) "$(PROJECT_DIR)/bin/resolve_speakers.py" --project hcip --collections meetings --apply-triage

meetings-repair-timestamps: ## Calibrate chunk and transcript.md timestamps via ffprobe across HCIP meetings
	@$(PYTHON) "$(PROJECT_DIR)/bin/clean_interview_audio.py" --project hcip --collections meetings --repair-timestamps

meetings-repair-timestamps-dry: ## Dry-run preview of ffprobe timestamp calibration across HCIP meetings
	@$(PYTHON) "$(PROJECT_DIR)/bin/clean_interview_audio.py" --project hcip --collections meetings --repair-timestamps --dry-run

meetings-transcribe-waves: ## Auto-chunk pending HCIP meetings and export scoped transcribe_chunk waves
	@$(PYTHON) "$(PROJECT_DIR)/bin/export_corpus_queue.py" --project hcip --collections meetings --transcribe

meetings-synthesize-waves: ## Export scoped 5-file synthesis waves and compile HCIP meetings HTML
	@$(PYTHON) "$(PROJECT_DIR)/bin/export_corpus_queue.py" --project hcip --collections meetings --synthesize

meetings-html: ## Assemble conversation.md and compile conversation.html across HCIP meetings only
	@$(PYTHON) "$(PROJECT_DIR)/bin/export_corpus_queue.py" --project hcip --collections meetings --html

moonshots-provenance: ## Backfill item_meta.json caption_auto vs audio_diarized across HCIP Moonshots
	@$(PYTHON) "$(PROJECT_DIR)/bin/diarize_youtube.py" --project hcip --collection moonshots --stamp-provenance

moonshots-diarize-dry: ## Dry-run preview of speaker-attributed HCIP Moonshots diarization wave export
	@$(PYTHON) "$(PROJECT_DIR)/bin/diarize_youtube.py" --project hcip --collection moonshots --dry-run

moonshots-diarize: ## Download audio, extract hints, PTS-slice chunks, and export HCIP Moonshots waves
	@$(PYTHON) "$(PROJECT_DIR)/bin/diarize_youtube.py" --project hcip --collection moonshots

serve: ## Launch localhost:$(PORT) FFmpeg, context & symlink HTTP companion bridge
	@$(PYTHON) "$(PROJECT_DIR)/bin/prep_interview_audio.py" --serve --port $(PORT)

live-serve: ## Launch localhost:$(LIVE_PORT) Metaudio Live Borg portal, Opus ingest & spoken co-pilot
	@$(PYTHON) "$(PROJECT_DIR)/bin/audio_live.py" --serve --port $(LIVE_PORT)

live-status: ## Print active Metaudio Live session status and workspace-relative live directory
	@$(PYTHON) "$(PROJECT_DIR)/bin/audio_live.py" --status

chunk: prep ## Auto-chunk all pending original.m4a recordings honoring context.md acoustic profiles

chunk-%: ## One-shot FFmpeg level & slice for a specific original.m4a path or item target
	@$(PYTHON) "$(PROJECT_DIR)/bin/prep_interview_audio.py" "$*"

html: html-all ## Compile conversation.html across all items in <project>/data/audio/

html-%: ## Compile a specific conversation.md or item folder into collapsible conversation.html
	@$(PYTHON) "$(PROJECT_DIR)/bin/render_conversation_html.py" "$*"

html-all: ## Compile conversation.html across all items in <project>/data/audio/
	@$(PYTHON) "$(PROJECT_DIR)/bin/render_conversation_html.py" --all

assemble-conversations: ## Stitch context.md + summary.md + details.md + analysis.md + transcript.md
	@$(PYTHON) "$(PROJECT_DIR)/bin/export_corpus_queue.py" --assemble

corpus-queue: ## Export ready-to-run transcript synthesis batch manifest JSON
	@$(PYTHON) "$(PROJECT_DIR)/bin/export_corpus_queue.py"

meetings-bundle: ## Bundle recorded meeting syntheses into <project>/data/audio/<project>_meetings_bundle.md
	@$(PYTHON) "$(PROJECT_DIR)/bin/bundle_meeting_metas.py"

rollup-analysis: ## Bundle summary.md and/or context.md files
	@$(PYTHON) "$(PROJECT_DIR)/bin/bundle_analysis.py"

rollup-summaries: ## Bundle cross-collection summary.md files
	@$(PYTHON) "$(PROJECT_DIR)/bin/bundle_analysis.py" --summary

clean-chunks: ## Purge regenerable chunk/scratch files and sync conversation.md + rollup symlinks
	@$(PYTHON) "$(PROJECT_DIR)/bin/clean_interview_audio.py"

clean-chunks-dry: ## Dry-run preview of removable audiox chunk intermediates
	@$(PYTHON) "$(PROJECT_DIR)/bin/clean_interview_audio.py" --dry-run

clean-top-shims-dry: ## Preview retired top-level mxy.audio shims, shim tests, and *.bak files for removal
	@$(PYTHON) "$(PROJECT_DIR)/bin/clean_interview_audio.py" --retire-shims --dry-run

clean-top-shims: ## Remove retired top-level mxy.audio shims, duplicate shim tests, and *.bak clutter
	@$(PYTHON) "$(PROJECT_DIR)/bin/clean_interview_audio.py" --retire-shims

migrate-dry: ## Dry-run preview of <project>/data/{audio,youtube} -> <project>/data/audio migration
	@$(PYTHON) "$(PROJECT_DIR)/bin/migrate_audio_layout.py" --dry-run

migrate: ## Execute idempotent <project>/data/{audio,youtube} -> <project>/data/audio migration
	@$(PYTHON) "$(PROJECT_DIR)/bin/migrate_audio_layout.py" --apply
