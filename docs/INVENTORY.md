# WORKSPACE INVENTORY: projects
Scope: audio | Listed Files: 238 (3.52M)

## audio (5 files, 21.3K)
- .gitignore | 1.3K 83L
- LICENSE | 10.5K 190L
- Makefile | 8.7K 155L
- project.json | 207B 13L | json:dict(name,port,style,+1)
- README.md | 549B 21L

## audio/bin (16 files, 121.4K)
- audio.py | 1.6K 55L | cli; fn:resolveExePath,runCli,run_cli,+1
- audio_live.py | 9.4K 278L | cli; fn:buildParser,build_parser,buildPortal,+4
- bundle_analysis.py | 5.7K 184L | cli; fn:buildParser,build_parser,runCli,+2
- bundle_meeting_metas.py | 6.1K 206L | cli; fn:inferCollectionFromPaths,infer_collection_from_paths,buildParser,+4
- bundle_summaries.py | 1.7K 54L | cli; fn:buildParser,build_parser,runCli,+2
- clean_interview_audio.py | 9.0K 261L | cli; fn:buildParser,build_parser,runCli,+2
- diarize_youtube.py | 7.2K 231L | cli; fn:buildParser,build_parser,runCli,+2
- export_corpus_queue.py | 26.3K 726L | cli; fn:buildParser,build_parser,runCli,+2
- import_recordings.py | 6.6K 210L | cli; fn:resolveTargetSlug,resolve_target_slug,buildParser,+4
- maudio | 918B bin
- migrate_audio_layout.py | 3.6K 119L | cli; fn:buildParser,build_parser,runCli,+2
- prep_interview_audio.py | 6.7K 212L | cli; fn:buildParser,build_parser,formatWorkspaceReceiptPath,+6
- render_conversation_html.py | 5.3K 173L | cli; fn:buildParser,build_parser,runCli,+2
- resolve_speakers.py | 13.9K 421L | cli; fn:buildParser,build_parser,runCli,+2
- reversion_audio.py | 4.4K 146L | cli; fn:purgeVersionedSummaries,purge_versioned_summaries,buildParser,+4
- run_meetings_pipeline.py | 13.0K 379L | cli; fn:resolveWorkspacePython,resolve_workspace_python,buildParser,+4

## audio/data (4 files, 133.2K)
- .gitignore | 63B 4L
- audiox_defaults.json | 1000B 46L | json:dict(schemaVersion,defaultProject,defaultCollection,+7)
- chunk_prompt_templates.md | 2.3K 35L
- prompts_catalog.json | 129.9K 448L | json:dict(schema_version,catalog_sha12,prompts,+2)

## audio/docs (8 files, 255.5K)
- AGENTS.md | 3.4K 52L
- CHANGELOG.md | 17.4K 296L
- CLI.md | 16.2K 299L
- DECISIONS.md | 3.6K 63L
- DESIGN.md | 11.9K 183L
- IMPLEMENTATION.md | 1.4K 25L
- INTERFACE.md | 200.4K 1622L
- ROADMAP.md | 1.1K 23L

## audio/lib/javascript/mxy/audio (18 files, 368.1K)
- AudioxBridgeClient.js | 6.5K 204L | ✓test; cls:AudioxBridgeClient(5m:ping,syncSymlinks,prepareAudio,isFreshProgressPayload,waitForFfmpegCompletion)
- AudioxConfig.js | 19.9K 536L | ✓test; cls:AudioxConfig(10m:formatVersionedFilename,formatDetailsFilename,formatUnversionedDetailsFilename,formatRollupDetailsFilename,formatSynthesisPartialFilename,formatResumeBundleFilename,resolveMaxItemsForBatchMode,mergeDirectoryContext,+2); fn:rawJsonObjIsObject
- AudioxItemInspector.js | 26.1K 595L | ✓test; cls:AudioxItemInspector(16m:classifyItemFiles,inspectItemDir,scanCollectionItems,filterBatchQueue,setItemArchived,readItemContext,readItemProposedContext,writeItemProposedContext,+8)
- AudioxProjectCatalog.js | 30.0K 750L | ✓test; cls:AudioxProjectCatalog(16m:tryGetDirectory,hasFile,inspectPickedHandle,detectProjectVersion,loadProjectDescriptor,classifyRollupFilename,deriveRollupDetailsFilename,deriveRollupActionsFilename,+8)
- BatchAndRollupRunner.js | 22.5K 609L | ✓test; cls:BatchAndRollupRunner(4m:resolveParseOptionsForMode,runBatchQueue,runRollupBundle,harvestLastTurn)
- BatchCaptureParser.js | 12.9K 316L | ✓test; cls:BatchCaptureParser(16m:generateHexToken,armTurn1OneTimePad,verifyTurn1PadEcho,extractPackEofSentinel,verifyPackEofEcho,formatPackFilename,selectNextPack,fuseContextAndSummary,+8)
- ChunkMetadataParser.js | 24.6K 654L | ✓test; cls:ChunkMetadataParser(22m:formatCumulativeMMSS,parseChunkFilename,parseVersionedArtifactFilename,extractTimestampRangeFromMarkdown,extractLastTimestampFromMarkdown,normalizeChunkTranscriptTimestamps,isNoFurtherSpeechNotice,inferChunkPartIndexFromTranscript,+14)
- GeminiDomRunner.js | 26.1K 550L | ✓test; cls:GeminiDomRunner(4m:getMainWorldUnthrottler,getInPageRunner,pageRunner,sendToTab)
- GeminiTurnCoordinator.js | 21.7K 635L | ✓test; cls:GeminiTurnCoordinator(16m:createEmptyBatchSession,resetBatchSession,sleepCancellable,formatLockedTabLabel,getNewChatUrl,resolveLockedTab,navigateFreshChat,verifyOrSelectModel,+8)
- ItemSynthesisStore.js | 19.5K 487L | ✓test; cls:ItemSynthesisStore(11m:stripJsonlAndIndexBlocks,promoteLegacySummaryToAnalysis,writeItemProposedContext,readItemAnalysis,readItemSummary,readFusedAnalysisPayload,refreshExistingConversations,writeAnalysisOnly,+3)
- LayerEpochStamper.js | 26.7K 688L | ✓test; cls:LayerEpochStamper(15m:sha256Hex,computePromptSha12,parseLayerAHeader,parseLayerBHeader,isLegacyLayerASummary,promoteLegacySummaryToAnalysis,formatLayerAHeaderLines,formatLayerBHeaderLines,+7)
- PromptBuilder.js | 23.6K 398L | ✓test; cls:PromptBuilder(14m:resolvePromptGearPrefix,buildSecurityGuardClause,buildSymmetricFactCheckCharter,buildForensicSummarySpecBullets,buildExecutiveBriefSpecBullets,buildDetailsSpecBullets,buildActionsSpecBullets,isRestaurantSuppressActive,+6)
- RecordsJsonlSanitizer.js | 16.8K 478L | ✓test; cls:RecordsJsonlSanitizer(9m:buildPromptSchemaInstructions,normalizePrivacyTier,normalizePersonRecord,normalizeMemOrStoryRecord,scrubText,normalizeTopicField,sanitizeSingleRecord,sanitizeRecordsJsonlBlocks,+1)
- SingleItemPipelineRunner.js | 29.9K 878L | ✓test; cls:SingleItemPipelineRunner(11m:transcriptionChatState,transcriptionChatOpenedForKey,resetChatKeys,resetSynthesisChatKey,hydrateItemDiskState,computeResumeOptions,areAllChunksTranscribed,persistIncrementalTranscript,+3)
- SynthesisOutputParser.js | 21.5K 557L | ✓test; cls:SynthesisOutputParser(9m:classifyArtifactLeaf,scrubFounderAndCurrencyText,sanitizeZeroJsonlBrief,extractProposedContextBlock,sanitizeQaIndexBlocks,resolveStampConfig,parseMultiFileOutput,parseRollupFileOutput,+1)
- SynthesisPromptCatalog.js | 17.6K 308L | ✓test; cls:SynthesisPromptCatalog(15m:hasInlineBackticks,buildThinkingAndHygieneRules,buildLosslessSignalLaws,buildSymmetricFactCheckCharter,buildPrimerScopeClause,buildLayerAMetadataRule,buildLayerBMetadataRule,buildProposedContextInstructions,+7)
- TranscriptionSessionTracker.js | 9.9K 273L | ✓test; cls:TranscriptionSessionTracker(7m:createEmptyState,estimateChunkTokens,reset,canReuseChatForSynthesis,prepareChunkTurn,recordTurnUsage,evaluateChunkTurnOutput)
- TurnHarvestCoordinator.js | 12.5K 342L | ✓test; cls:TurnHarvestCoordinator(3m:resolveParseOptionsForMode,persistParsedBatchItem,harvestLastTurn)

## audio/lib/javascript/mxy/core/chromex (30 files, 742.3K)
- AlternatePickerAdapter.js | 71.7K 747L | ✓vendored-test; cls:AlternatePickerAdapter
- CdpTabKeepAwake.js | 57.0K 749L | ✓vendored-test; cls:CdpTabKeepAwake; fn:installCdpTabKeepAwakeRouter
- DomFileChipHelper.js | 26.0K 312L | ✓vendored-test; cls:DomFileChipHelper
- FlightEventRingBuffer.js | 6.1K 161L | ✓vendored-test; cls:FlightEventRingBuffer
- FsHandleStore.js | 5.6K 170L | ✓vendored-test; cls:FsHandleStore
- GeminiAccountIdentity.js | 11.0K 231L | ✓vendored-test; cls:GeminiAccountIdentity; fn:extractVerifiedAccountIdentity,buildAccountScopedGeminiUrl
- GeminiComposerUploader.js | 80.0K 490L | ✓vendored-test; cls:GeminiComposerUploader
- GeminiMainWorldKernel.js | 25.3K 406L | ✓vendored-test; cls:GeminiMainWorldKernel
- GeminiModalAndPickerRuntime.js | 62.2K 709L | ✓vendored-test; cls:GeminiModalAndPickerRuntime
- GeminiModelCatalogScraper.js | 18.1K 335L | ✓vendored-test; cls:GeminiModelCatalogScraper
- GeminiPageRuntime.js | 17.6K 303L | ✓vendored-test; cls:GeminiPageRuntime
- GeminiPickerAndIdentity.js | 15.2K 233L | ✓vendored-test; cls:GeminiPickerAndIdentity
- GeminiSidebarController.js | 13.8K 227L | ✓vendored-test; cls:GeminiSidebarController
- GeminiStreamAndStopRuntime.js | 55.4K 472L | ✓vendored-test; cls:GeminiStreamAndStopRuntime
- GeminiUiAnomalySerializer.js | 17.2K 274L | ✓vendored-test; cls:GeminiUiAnomalySerializer; fn:serializeUiAnomalySnapshot
- GeminiUsageScraper.js | 19.5K 467L | ✓vendored-test; cls:GeminiUsageScraper
- GemMenuPopoverAdapter.js | 14.4K 229L | ✓vendored-test; cls:GemMenuPopoverAdapter
- HumanPaceClock.js | 7.8K 172L | ✓vendored-test; cls:HumanPaceClock
- KvPossessionLedger.js | 34.3K 752L | ✓vendored-test; cls:KvPossessionLedger
- PeriodicTablePickerGuard.js | 13.5K 248L | ✓vendored-test; cls:PeriodicTablePickerGuard
- PickerClosedPillResolver.js | 35.6K 608L | ✓vendored-test; cls:PickerClosedPillResolver
- PickerSubmenuHelper.js | 17.4K 312L | ✓vendored-test; cls:PickerSubmenuHelper
- PromptAttachmentGuard.js | 30.2K 743L | ✓vendored-test; cls:PromptAttachmentGuard
- SafeTabSpawner.js | 20.0K 470L | ✓vendored-test; cls:SafeTabSpawner
- TabIpcBreaker.js | 9.9K 221L | ✓vendored-test; cls:TabIpcBreaker
- TabSidePanelRouter.js | 13.1K 401L | ✓vendored-test; cls:TabSidePanelRouter
- ThinkingIdleGuard.js | 8.8K 233L | ✓vendored-test; cls:ThinkingIdleGuard
- UploadSpinnerTimeoutHelper.js | 11.3K 178L | ✓vendored-test; cls:UploadSpinnerTimeoutHelper
- WebTurnReadinessMonitor.js | 17.6K 492L | ✓vendored-test; cls:WebTurnReadinessMonitor
- WorkerTimer.js | 6.8K 219L | ✓vendored-test; cls:WorkerTimer

## audio/lib/javascript/mxy/core/markdown (1 files, 10.6K)
- MarkdownFenceCodec.js | 10.6K 293L | ✓vendored-test; cls:MarkdownFenceCodec

## audio/lib/javascript/mxy/core/prompts (1 files, 12.9K)
- PromptCatalog.js | 12.9K 373L | ✓vendored-test; cls:PromptCatalog

## audio/lib/python/mxy/audio (1 files, 1.3K)
- __init__.py | 1.3K 42L

## audio/lib/python/mxy/audio/chunk (12 files, 237.6K)
- __init__.py | 533B 16L
- AudioChunkPlanner.py | 21.9K 559L | ✓test; cls:AudioChunkPlanner(9m:buildAfChain,resolveProfileTimeline,resolveChunkFilterSpec,chunkSecondsFromMinutes,formatHhmmss,formatCumulativeMmss,formatPartChunkFilename,buildChunkMetadata,+1)
- AudioxBridgeHandler.py | 21.2K 575L | ✓test; cls:AudioxBridgeHandler(6m:createServer,log_message,isAllowedOrigin,do_OPTIONS,do_GET,do_POST)
- ChunkPromptRenderer.py | 18.7K 491L | ✓test; cls:ChunkPromptRenderer(13m:formatContextPackName,normalizeModelOption,normalizeGearOption,formatSlashHeader,computeClipCheckpoints,extractProperNounHints,cleanUtteranceLine,extractPreviousCarry,+5)
- ChunkTimestampNormalizer.py | 18.4K 481L | ✓test; cls:ChunkTimestampNormalizer(12m:parseSeconds,formatTimestamp,formatClipTimestamp,canonicalizeSpeaker,cleanPayload,resolveBounds,computeShiftOffset,normalizeMarkdown,+4)
- ChunkTranscriptPostHook.py | 30.1K 720L | ✓test; cls:ChunkTranscriptPostHook(11m:parseTimestampSeconds,parseChunkDescriptor,collectSpeakerRoster,normalizeChunkMarkdown,mergeContinuationLines,isChunkTruncated,buildContinuationUpdate,stitchCompleteTranscript,+3)
- ChunkTranscriptRepairer.py | 16.9K 418L | ✓test; cls:ChunkTranscriptRepairer(5m:stitchCompleteTranscript,assembleConversationIfEligible,discoverRepairItemDirs,repairItemDir,repairProjectTimestamps)
- ChunkWaveManifestBuilder.py | 25.1K 604L | ✓test; cls:ChunkWaveManifestBuilder(11m:buildRawFileSpec,discoverPendingItems,ensureItemChunks,isRestaurantActive,computeCheckpoints,extractProperNounHints,resolveTranscribedChunk,extractPreviousChunkCarry,+3)
- ChunkWavePacker.py | 11.8K 316L | ✓test; cls:ChunkWavePacker(5m:buildRawFileSpec,chunkDurationSec,partitionWaveChunks,buildWaveSprintDict,emitItemWaves)
- FfmpegChunkEngine.py | 28.9K 729L | ✓test; cls:FfmpegChunkEngine(9m:getJobStatus,waitForJob,getDurationSeconds,probeChunkDuration,ensureChunkDurations,writeProgress,runFfmpegWithProgress,processAudioFile,+1)
- TimestampCalibrator.py | 26.9K 693L | ✓test; cls:TimestampCalibrator(7m:probeMediaMeta,detectSpeechWindows,buildChunkTimeline,calibratePartMarkdown,calibrateTranscriptMarkdown,alignItemDir,discoverAudioSources)
- YtAudioChunkSlicer.py | 17.2K 458L | ✓test; cls:YtAudioChunkSlicer(8m:extractVideoId,buildYoutubeUrl,resolveYtDlpCommand,probePtsMeta,downloadToScratch,sliceScratchAudio,writeProgressManifest,extractAndSlice)

## audio/lib/python/mxy/audio/cli (8 files, 29.9K)
- __init__.py | 457B 14L
- CorpusCommands.py | 3.3K 90L | ✓test; cls:CorpusCommands(4m:subcommands,aliases,flatVerbs,dispatch)
- MediaCommands.py | 4.5K 133L | ✓test; cls:MediaCommands(4m:subcommands,aliases,flatVerbs,dispatch)
- MeetingsCommands.py | 5.9K 157L | ✓test; cls:MeetingsCommands(4m:subcommands,aliases,flatVerbs,dispatch)
- Router.py | 6.3K 155L | ✓test; cls:Router(4m:formatRow,renderHelpsh,renderCategoryHelp,dispatch)
- ScriptInvoker.py | 3.8K 98L | ✓test; cls:ScriptInvoker(4m:binDir,resolveScriptPath,loadModule,invoke)
- ServerCommands.py | 2.3K 65L | ✓test; cls:ServerCommands(4m:subcommands,aliases,flatVerbs,dispatch)
- ShellRepl.py | 3.4K 96L | ✓test; cls:ShellRepl(3m:parseLine,executeLine,run)

## audio/lib/python/mxy/audio/core (11 files, 159.2K)
- __init__.py | 532B 16L
- AudioRecordingCleaner.py | 21.9K 594L | ✓test; cls:AudioRecordingCleaner(9m:isPartialFilename,isProtectedFilename,isRemovableIntermediate,inspectRecordingDir,cleanRecordingDir,discoverRecordingDirs,cleanTargets,retireLegacyExtension,+1)
- AudioxLayoutMigrator.py | 28.7K 657L | ✓test; cls:AudioxLayoutMigrator(7m:slugifyTitle,deriveYoutubeFolderName,splitCombinedSynthesisText,splitYoutubeMarkdown,buildDefaultHcipProjectConfig,reversionSyntheses,migrateProject)
- AudioxProjectConfig.py | 15.3K 407L | ✓test; cls:AudioxProjectConfig(10m:loadEngineDefaults,normalizeAttachmentSpec,loadProjectConfig,extractVersionInt,detectProjectVersion,hydratePattern,toSafeUploadName,resolveContextAttachments,+2)
- AudioxWorkspacePaths.py | 10.4K 245L | ✓test; cls:AudioxWorkspacePaths(16m:resolveLexicalContainedPath,domainDataDir,defaultAudioxRoot,legacyAudioRoot,legacyYoutubeRoot,defaultAudioRoot,meetingsCollectionDir,collectionDir,+8)
- ContextAttachmentResolver.py | 11.3K 309L | ✓test; cls:ContextAttachmentResolver(4m:normalizeAttachmentSpec,hydratePattern,toSafeUploadName,resolveContextAttachments)
- ItemProvenanceStore.py | 11.3K 292L | ✓test; cls:ItemProvenanceStore(9m:parseFolderMetadata,loadMeta,saveMeta,inferTranscriptProvenance,resolveProvenance,stampProvenance,needsDiarizeUpgrade,prepareUpgradeSlot,+1)
- LegacyArtifactRetirer.py | 6.9K 186L | ✓test; cls:LegacyArtifactRetirer(4m:hasActiveJsModules,removePathTree,retireLegacyExtension,retireTopLevelShims)
- RecorderImportStager.py | 23.3K 584L | ✓test; cls:RecorderImportStager(9m:computeFileSha256,slugifyTitle,probeMediaMeta,deriveEdmontonTimestamp,discoverSources,matchSpeakers,renderContextMd,stageCandidate,+1)
- RecorderMediaProber.py | 14.6K 374L | ✓test; cls:RecorderMediaProber(5m:computeFileSha256,slugifyTitle,probeMediaMeta,deriveEdmontonTimestamp,discoverSources)
- SymlinkMaintainer.py | 14.8K 403L | ✓test; cls:SymlinkMaintainer(8m:parseLayerBVersion,listConversationVersions,resolveLayerBPath,resolveActiveLayerBPath,findHighestCompleteVersion,syncItemSymlink,syncRollupSymlinks,syncTree)

## audio/lib/python/mxy/audio/corpus (25 files, 412.9K)
- __init__.py | 994B 23L
- AnalysisRollupBundler.py | 19.1K 513L | ✓test; cls:AnalysisRollupBundler(11m:resolveBundleKind,normalizeYmdBound,extractItemDateYmd,formatIsoDate,isLegacyLayerASummary,extractAnalysisSection1,resolveExplicitItemPath,discoverCandidates,+3)
- BridgeWaveClient.py | 8.5K 226L | ✓test; cls:BridgeWaveClient(6m:buildHeaders,isLoopbackUrl,buildOpener,resolvePackName,postJson,stageWave)
- ChainLockRecoverer.py | 20.9K 562L | ✓test; cls:ChainLockRecoverer(8m:countCommittedOutputs,isWaveSatisfiedOnDisk,findActiveWave,lookupSprintLedger,lookupComposerQueueItem,inspectQueueState,recoverQueueFile,buildStatusSummary)
- ConversationAssembler.py | 14.3K 387L | ✓test; cls:ConversationAssembler(7m:formatContextSection,isLegacyLayerASummary,discoverTargetVersions,assembleItemVersion,assembleItemDir,discoverItemDirs,assembleTree)
- CorpusJsonlSanitizer.py | 11.9K 317L | ✓test; cls:CorpusJsonlSanitizer(8m:computeSha12,scrubScalarText,hasForbiddenSummaryBlock,parseHeaderMeta,sanitizeRecordsJsonl,sanitizeQaAndGemsBlocks,verifyZeroJsonlSummary,buildStandaloneSummary)
- CorpusLayerPostHook.py | 25.8K 673L | ✓test; cls:CorpusLayerPostHook(12m:computeSha12,scrubScalarText,sanitizeRecordsJsonl,sanitizeQaAndGemsBlocks,verifyZeroJsonlSummary,buildStandaloneSummary,stampLayerAMarkdown,stampLayerBMarkdown,+4)
- MeetingMetaBundler.py | 18.2K 484L | ✓test; cls:MeetingMetaBundler(4m:inspectRecordingDir,collectMeetingEntries,renderBundleMarkdown,bundleToFile)
- MeetingPipelineChainer.py | 28.7K 696L | ✓test; cls:MeetingPipelineChainer(10m:resolveWorkspacePython,queueStatePath,inspectMeetingItems,measureInducedContext,buildPipelinePlan,finalizePipeline,startPipeline,advancePipeline,+2)
- MeetingStageScanner.py | 8.1K 198L | ✓test; cls:MeetingStageScanner(6m:formatRel,hasValidLayerA,hasValidLayerB,classifyItemDir,inspectMeetingItems,measureInducedContext)
- MeetingWavePacker.py | 26.0K 676L | ✓test; cls:MeetingWavePacker(14m:formatRel,formatContextPackName,resolveSynthesisTierSpec,hasValidLayerA,hasValidLayerB,inspectMeetingItems,measureInducedContext,resolvePhaseContextFiles,+6)
- PipelineFinalizer.py | 8.2K 211L | ✓test; cls:PipelineFinalizer(5m:resolveWorkspacePython,runCorpusIndexScript,buildTranscribeOnlyFinalization,finalizePipeline,getPipelineStatus)
- PipelinePreflight.py | 10.5K 281L | ✓test; cls:PipelinePreflight(4m:runTimestampRepair,partitionSynthesisItems,renderDeferredTable,formatRepairSummary)
- ReadinessAuditor.py | 16.0K 432L | ✓test; cls:ReadinessAuditor(5m:normalizeCollections,resolveCollectionDirs,inspectItem,auditCollections,renderStatusTable)
- ReadinessTableFormatter.py | 15.8K 404L | ✓test; cls:ReadinessTableFormatter(7m:classifyDisplayStage,resolveNextCommand,truncateCell,formatItemRow,wrapBannerLines,renderReadinessReport,renderPipelineStatus)
- RollupMarkdownRenderer.py | 15.5K 414L | ✓test; cls:RollupMarkdownRenderer(9m:resolveBundleKind,normalizeYmdBound,extractItemDateYmd,formatIsoDate,hasHeaderKey,isLegacyLayerASummary,extractAnalysisSection1,renderRollupMarkdown,+1)
- SpeakerAuditor.py | 19.5K 408L | ✓test; cls:SpeakerAuditor(11m:canonicalizeName,isUnknownSpeaker,parseTranscriptTurns,selectSampleExchanges,extractCandidateHints,inspectItem,auditCollections,inferAutoContextItem,+3)
- SpeakerContextInferrer.py | 21.3K 503L | ✓test; cls:SpeakerContextInferrer(9m:isCandidatePerson,extractSlugCandidates,extractMarkdownCandidates,loadProjectRoster,extractCandidateHints,samePerson,inferTwoUnknownOrder,inferAutoContextItem,+1)
- SpeakerInteractivePrompt.py | 5.7K 153L | ✓test; cls:SpeakerInteractivePrompt(4m:formatItemHeader,formatSampleLines,promptSingleUnknown,runInteractive)
- SpeakerPatcher.py | 22.6K 594L | ✓test; cls:SpeakerPatcher(10m:parseMapSpecs,resolveItemMappings,rewriteTranscriptMarkdown,upsertContextSpeakers,patchItem,applyMappings,applyTriage,runInteractive,+2)
- SpeakerSanitizerServer.py | 28.8K 715L | ✓test; cls:SpeakerSanitizerServer(11m:isLoopbackOrigin,parseTimestampSec,discoverAudioSources,mapTurnAudio,resolveItemDir,buildState,getSamples,applySpeakers,+3)
- SpeakerTriage.py | 20.1K 536L | ✓test; cls:SpeakerTriage(6m:isMetadataNoise,filterCandidateNames,extractContextCandidates,exportTriage,loadResolutionMap,applyTriage)
- SummaryRollupBundler.py | 2.7K 77L | ✓test; cls:SummaryRollupBundler(2m:discoverCandidates,bundleToFile)
- YtDiarizePipeline.py | 23.1K 575L | ✓test; cls:YtDiarizePipeline(8m:normalizeDateBound,resolveItemVideoId,matchesItemQuery,discoverItems,stampCollectionProvenance,prepareItemWaves,runPipeline,renderSummaryReport)
- YtSpeakerHintExtractor.py | 20.3K 624L | ✓test; cls:YtSpeakerHintExtractor(9m:collectionPresetSpeakers,isPlausiblePersonName,parseLegacyFrontmatter,extractTitleGuests,extractDescriptionGuests,extractChapters,buildSpeakerHints,renderContextMarkdown,+1)

## audio/lib/python/mxy/audio/live (6 files, 93.4K)
- __init__.py | 536B 16L
- LiveAsrNormalizer.py | 8.2K 225L | ✓test; cls:LiveAsrNormalizer(5m:mockAsrAdapter,inferChunkExtension,decodeChunkedStream,normalizeAsrSegments,buildMultipartRequest)
- LiveTranscriptAppender.py | 22.5K 602L | ✓test; cls:LiveTranscriptAppender(12m:sanitizeSlug,formatTimestamp,parseTimestamp,scrubText,startSession,readState,listSessions,appendTurns,+4)
- MetaudioLiveServer.py | 19.2K 513L | ✓test; cls:MetaudioLiveServer(11m:mockAsrAdapter,inferChunkExtension,decodeChunkedStream,normalizeAsrSegments,startSession,stopSession,getStatus,addBookmark,+3)
- MetaudioWebPortal.py | 23.1K 643L | ✓test; cls:MetaudioWebPortal(7m:buildDefaultPolicy,issueTriggerToken,rewriteBorgAlias,authenticateLiveRequest,dispatchLiveApi,dispatchRequest,createHttpServer)
- WarmKvVoiceCopilot.py | 20.0K 527L | ✓test; cls:WarmKvVoiceCopilot(9m:computePrefixHash,scrubSpokenText,mockTtsWav,mockChatAdapter,discoverProjectContextFiles,loadPinnedPrefix,buildMessages,synthesizeSpeech,+1)

## audio/lib/python/mxy/audio/render (7 files, 116.9K)
- __init__.py | 538B 16L
- ConversationDomBuilder.py | 23.1K 612L | ✓test; cls:ConversationDomBuilder(9m:renderInline,buildSectionTree,computeSectionMetrics,speakerColorClass,renderListGroups,renderLeafBlock,renderSectionNode,renderTocNodes,+1)
- ConversationHtmlRenderer.py | 14.8K 402L | ✓test; cls:ConversationHtmlRenderer(11m:parseTimestampSeconds,resolveNearestTurnSecond,stripSingleMatchedBackticks,renderInline,splitTableRow,parseMarkdownBlocks,buildSectionTree,renderMarkdownToHtml,+3)
- ConversationHtmlTheme.py | 23.3K 452L | ✓test; cls:ConversationHtmlTheme(8m:buildElement,expandTags,renderThemeVariablesCss,renderLayoutChromeCss,renderSectionCardCss,renderContentCss,renderClientScript,buildShellTemplate)
- ConversationMarkdownParser.py | 18.8K 514L | ✓test; cls:ConversationMarkdownParser(5m:parseTimestampSeconds,resolveNearestTurnSecond,stripSingleMatchedBackticks,splitTableRow,parseMarkdownBlocks)
- ConversationSectionLayout.py | 8.8K 222L | ✓test; cls:ConversationSectionLayout(5m:classifyPillar,shouldExpandSection,annotateSectionRoots,computeNodeMetrics,computeTreeMetrics)
- SpeakerSanitizerHtml.py | 27.5K 530L | ✓test; cls:SpeakerSanitizerHtml(8m:escape,openTag,closeTag,wrapTag,renderCss,renderClientJs,renderBody,renderPage)

## audio/tests/javascript/mxy/audio (18 files, 167.4K)
- TestAudioxBridgeClient.js | 3.3K 105L
- TestAudioxConfig.js | 4.4K 91L
- TestAudioxItemInspector.js | 10.1K 266L
- TestAudioxProjectCatalog.js | 9.6K 280L
- TestBatchAndRollupRunner.js | 20.1K 599L | cls:MemDir
- TestBatchCaptureParser.js | 8.3K 217L
- TestChunkMetadataParser.js | 6.6K 181L
- TestGeminiDomRunner.js | 13.2K 435L
- TestGeminiTurnCoordinator.js | 11.9K 419L
- TestItemSynthesisStore.js | 6.8K 183L
- TestLayerEpochStamper.js | 8.8K 223L
- TestPromptBuilder.js | 10.7K 259L
- TestRecordsJsonlSanitizer.js | 7.3K 147L
- TestSingleItemPipelineRunner.js | 20.3K 628L
- TestSynthesisOutputParser.js | 5.6K 142L
- TestSynthesisPromptCatalog.js | 9.4K 208L
- TestTranscriptionSessionTracker.js | 3.3K 94L
- TestTurnHarvestCoordinator.js | 7.7K 243L

## audio/tests/python/mxy/audio/chunk (11 files, 165.2K)
- TestAudioChunkPlanner.py | 9.9K 246L | cli; cls:TestAudioChunkPlanner(8m)
- TestAudioxBridgeHandler.py | 20.2K 496L | cli; cls:_SingleChunkPopen(2m),TestAudioxBridgeHandler(6m)
- TestChunkPromptRenderer.py | 10.3K 243L | cli; cls:TestChunkPromptRenderer(10m)
- TestChunkTimestampNormalizer.py | 11.1K 254L | cli; cls:TestChunkTimestampNormalizer(11m)
- TestChunkTranscriptPostHook.py | 22.1K 509L | cli; cls:TestChunkTranscriptPostHook(9m)
- TestChunkTranscriptRepairer.py | 10.8K 236L | cli; cls:TestChunkTranscriptRepairer(6m)
- TestChunkWaveManifestBuilder.py | 32.9K 747L | cli; cls:_StubPopen(2m),TestChunkWaveManifestBuilder(18m)
- TestChunkWavePacker.py | 11.1K 263L | cli; cls:TestChunkWavePacker(8m)
- TestFfmpegChunkEngine.py | 15.7K 363L | cli; cls:_FakePopen(2m),TestFfmpegChunkEngine(8m)
- TestTimestampCalibrator.py | 10.0K 233L | cli; cls:TestTimestampCalibrator(7m)
- TestYtAudioChunkSlicer.py | 11.2K 259L | cli; cls:TestYtAudioChunkSlicer(8m)

## audio/tests/python/mxy/audio/cli (7 files, 35.9K)
- TestCorpusCommands.py | 7.7K 216L | cli; cls:TestCorpusCommands(8m)
- TestMediaCommands.py | 4.7K 118L | cli; cls:TestMediaCommands(6m)
- TestMeetingsCommands.py | 7.0K 193L | cli; cls:TestMeetingsCommands(8m)
- TestRouter.py | 6.3K 159L | cli; cls:TestRouter(7m)
- TestScriptInvoker.py | 3.8K 96L | cli; cls:TestScriptInvoker(5m)
- TestServerCommands.py | 2.8K 76L | cli; cls:TestServerCommands(4m)
- TestShellRepl.py | 3.6K 99L | cli; cls:TestShellRepl(6m)

## audio/tests/python/mxy/audio/core (10 files, 89.5K)
- TestAudioRecordingCleaner.py | 15.8K 367L | cli; cls:TestAudioRecordingCleaner(6m)
- TestAudioxLayoutMigrator.py | 8.0K 191L | cli; cls:TestAudioxLayoutMigrator(3m)
- TestAudioxProjectConfig.py | 14.3K 365L | cli; cls:TestAudioxProjectConfig(9m)
- TestAudioxWorkspacePaths.py | 7.6K 191L | cli; cls:TestAudioxWorkspacePaths(4m)
- TestContextAttachmentResolver.py | 8.4K 209L | cli; cls:TestContextAttachmentResolver(6m)
- TestItemProvenanceStore.py | 8.5K 197L | cli; cls:TestItemProvenanceStore(9m)
- TestLegacyArtifactRetirer.py | 5.8K 127L | cli; cls:TestLegacyArtifactRetirer(5m)
- TestRecorderImportStager.py | 10.9K 283L | cli; cls:TestRecorderImportStager(4m)
- TestRecorderMediaProber.py | 5.1K 135L | cli; cls:TestRecorderMediaProber(3m)
- TestSymlinkMaintainer.py | 5.0K 123L | cli; cls:TestSymlinkMaintainer(4m)

## audio/tests/python/mxy/audio/corpus (24 files, 313.6K)
- TestAnalysisRollupBundler.py | 8.5K 200L | cli; cls:TestAnalysisRollupBundler(4m)
- TestBridgeWaveClient.py | 10.8K 282L | cli; cls:_FakeHttpResponse(3m),TestBridgeWaveClient(7m)
- TestChainLockRecoverer.py | 17.8K 430L | cli; cls:TestChainLockRecoverer(13m)
- TestConversationAssembler.py | 9.1K 226L | cli; cls:TestConversationAssembler(4m)
- TestCorpusJsonlSanitizer.py | 5.5K 126L | cli; cls:TestCorpusJsonlSanitizer(4m)
- TestCorpusLayerPostHook.py | 10.7K 272L | cli; cls:TestCorpusLayerPostHook(7m)
- TestMeetingMetaBundler.py | 11.7K 292L | cli; cls:TestMeetingMetaBundler(4m)
- TestMeetingPipelineChainer.py | 37.8K 749L | cli; cls:TestMeetingPipelineChainer(20m)
- TestMeetingStageScanner.py | 6.8K 169L | cli; cls:TestMeetingStageScanner(6m)
- TestMeetingWavePacker.py | 16.0K 352L | cli; cls:TestMeetingWavePacker(9m)
- TestPipelineFinalizer.py | 8.9K 217L | cli; cls:TestPipelineFinalizer(8m)
- TestPipelinePreflight.py | 12.3K 313L | cli; cls:TestPipelinePreflight(7m)
- TestReadinessAuditor.py | 27.7K 650L | cli; cls:TestReadinessAuditor(11m)
- TestReadinessTableFormatter.py | 9.9K 250L | cli; cls:TestReadinessTableFormatter(5m)
- TestRollupMarkdownRenderer.py | 4.5K 115L | cli; cls:TestRollupMarkdownRenderer(3m)
- TestSpeakerAuditor.py | 24.8K 604L | cli; cls:TestSpeakerAuditor(16m)
- TestSpeakerContextInferrer.py | 7.5K 186L | cli; cls:TestSpeakerContextInferrer(10m)
- TestSpeakerInteractivePrompt.py | 6.0K 154L | cli; cls:TestSpeakerInteractivePrompt(4m)
- TestSpeakerPatcher.py | 15.2K 394L | cli; cls:TestSpeakerPatcher(10m)
- TestSpeakerSanitizerServer.py | 19.2K 470L | cli; cls:TestSpeakerSanitizerServer(22m)
- TestSpeakerTriage.py | 10.9K 258L | cli; cls:TestSpeakerTriage(7m)
- TestSummaryRollupBundler.py | 7.8K 188L | cli; cls:TestSummaryRollupBundler(3m)
- TestYtDiarizePipeline.py | 15.6K 372L | cli; cls:TestYtDiarizePipeline(10m)
- TestYtSpeakerHintExtractor.py | 8.5K 215L | cli; cls:TestYtSpeakerHintExtractor(9m)

## audio/tests/python/mxy/audio/live (5 files, 62.8K)
- TestLiveAsrNormalizer.py | 4.2K 121L | cli; cls:TestLiveAsrNormalizer(4m)
- TestLiveTranscriptAppender.py | 10.8K 281L | cli; cls:_StepClock(0m),TestLiveTranscriptAppender(7m)
- TestMetaudioLiveServer.py | 11.7K 305L | cli; cls:_FakeClock(0m),TestMetaudioLiveServer(9m)
- TestMetaudioWebPortal.py | 19.6K 537L | cli; cls:_StepClock(0m),TestMetaudioWebPortal(10m)
- TestWarmKvVoiceCopilot.py | 16.6K 435L | cli; cls:_StepClock(0m),TestWarmKvVoiceCopilot(9m)

## audio/tests/python/mxy/audio/render (6 files, 37.1K)
- TestConversationDomBuilder.py | 5.5K 146L | cli; cls:TestConversationDomBuilder(4m)
- TestConversationHtmlRenderer.py | 13.3K 329L | cli; cls:TestConversationHtmlRenderer(6m)
- TestConversationHtmlTheme.py | 4.3K 119L | cli; cls:TestConversationHtmlTheme(4m)
- TestConversationMarkdownParser.py | 5.0K 142L | cli; cls:TestConversationMarkdownParser(4m)
- TestConversationSectionLayout.py | 4.7K 128L | cli; cls:TestConversationSectionLayout(3m)
- TestSpeakerSanitizerHtml.py | 4.3K 104L | cli; cls:TestSpeakerSanitizerHtml(8m)

## audio/web (4 files, 20.7K)
- app.js | 12.3K 394L | fn:el,hydrateAuthFromLocation,buildAuthHeaders,+17
- index.html | 3.6K 85L
- manifest.json | 819B 19L | json:dict(name,short_name,description,+7)
- styles.css | 4.0K 277L
