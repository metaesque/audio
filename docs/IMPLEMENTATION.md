# `audiox` Technical Architecture (`v2.6.2`)

## Directory Layout

* `audiox/manifest.json` & `audiox/package.json` — Root least-privilege MV3
  (`gemini.google.com` + `127.0.0.1` / `localhost`) and ES6 manifests.
* `audio/ext/` — Chrome MV3 entrypoints (`background.js`, `content.js`,
  `sidepanel.html`, `sidepanel.js`) importing `@wmc/common` (`v1.5.0+`
  `chromex/` & `markdown/` sub-packages) and `wmc/audiox` classes.
* `audio/bin/` — Zero-CWD CLIs (`prep_interview_audio.py`,
  `clean_interview_audio.py`, `render_conversation_html.py`,
  `bundle_meeting_metas.py`, `bundle_analysis.py`, `bundle_summaries.py`,
  `migrate_audio_layout.py`, `reversion_audio.py`).
* `audio/lib/python/mxy/audio/` — Eleven single-class Python modules
  importing `mxy.core.workspace.{BaseWorkspacePaths,AtomicFileWriter}`:
  `AudioxWorkspacePaths`, `AudioChunkPlanner`, `FfmpegChunkEngine`,
  `SymlinkMaintainer`, `AudioRecordingCleaner`, `MeetingMetaBundler`,
  `AnalysisRollupBundler`, `SummaryRollupBundler`, `AudioxBridgeHandler`,
  `AudioxLayoutMigrator`, and `ConversationHtmlRenderer`.
* `audio/lib/javascript/mxy/audio/` — Thirteen single-class ES6 modules:
  `AudioxConfig`, `BatchCaptureParser`, `ChunkMetadataParser`,
  `AudioxProjectCatalog`, `AudioxItemInspector`, `PromptBuilder`,
  `GeminiDomRunner`, `AudioxBridgeClient`, `GeminiTurnCoordinator`,
  `TranscriptionSessionTracker`, `TurnHarvestCoordinator`,
  `SingleItemPipelineRunner`, and `BatchAndRollupRunner`.
