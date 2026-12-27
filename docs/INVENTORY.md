# WORKSPACE INVENTORY: projects
Scope: audio | Listed Files: 206 (3.17M)

## audio (5 files, 20.1K)
- .gitignore | 1.3K 79L 12-27
- LICENSE | 10.5K 190L 12-27
- Makefile | 7.6K 138L 12-26
- project.json | 207B 13L 12-26 | json:dict(name,port,style,+1)
- README.md | 549B 21L 12-27

## audio/bin (13 files, 107.7K)
- audio_live.py | 9.4K 278L 12-27 | cli; fn:buildParser,build_parser,buildPortal,+4
- bundle_analysis.py | 5.7K 184L 12-26 | cli; fn:buildParser,build_parser,runCli,+2
- bundle_meeting_metas.py | 6.1K 206L 12-26 | cli; fn:inferCollectionFromPaths,infer_collection_from_paths,buildParser,+4
- bundle_summaries.py | 1.7K 54L 12-26 | cli; fn:buildParser,build_parser,runCli,+2
- clean_interview_audio.py | 7.5K 218L 12-26 | cli; fn:buildParser,build_parser,runCli,+2
- export_corpus_queue.py | 26.2K 723L 12-26 | cli; fn:buildParser,build_parser,runCli,+2
- import_recordings.py | 6.6K 210L 12-26 | cli; fn:resolveTargetSlug,resolve_target_slug,buildParser,+4
- migrate_audio_layout.py | 3.6K 119L 12-26 | cli; fn:buildParser,build_parser,runCli,+2
- prep_interview_audio.py | 6.7K 212L 12-26 | cli; fn:buildParser,build_parser,formatWorkspaceReceiptPath,+6
- render_conversation_html.py | 5.3K 173L 12-26 | cli; fn:buildParser,build_parser,runCli,+2
- resolve_speakers.py | 11.5K 343L 12-26 | cli; fn:buildParser,build_parser,runCli,+2
- reversion_audio.py | 4.4K 146L 12-26 | cli; fn:purgeVersionedSummaries,purge_versioned_summaries,buildParser,+4
- run_meetings_pipeline.py | 13.0K 379L 12-26 | cli; fn:resolveWorkspacePython,resolve_workspace_python,buildParser,+4

## audio/data (4 files, 133.1K)
- .gitignore | 63B 4L 12-18
- audiox_defaults.json | 1000B 46L 12-26 | json:dict(schemaVersion,defaultProject,defaultCollection,+7)
- chunk_prompt_templates.md | 2.3K 35L 12-17
- prompts_catalog.json | 129.8K 448L 12-27 | json:dict(schema_version,catalog_sha12,prompts,+2)

## audio/docs (8 files, 229.3K)
- AGENTS.md | 3.4K 52L 12-26
- CHANGELOG.md | 17.4K 296L 12-18
- CLI.md | 13.6K 258L 12-26
- DECISIONS.md | 3.6K 63L 12-06
- DESIGN.md | 9.2K 144L 12-26
- IMPLEMENTATION.md | 1.4K 25L 12-26
- INTERFACE.md | 179.5K 1448L 12-27
- ROADMAP.md | 1.1K 23L 12-26

## audio/lib/javascript/mxy/audio (18 files, 368.1K)
- AudioxBridgeClient.js | 6.5K 204L 12-26 | ✓test; cls:AudioxBridgeClient(5m:ping,syncSymlinks,prepareAudio,isFreshProgressPayload,waitForFfmpegCompletion)
- AudioxConfig.js | 19.9K 536L 12-26 | ✓test; cls:AudioxConfig(10m:formatVersionedFilename,formatDetailsFilename,formatUnversionedDetailsFilename,formatRollupDetailsFilename,formatSynthesisPartialFilename,formatResumeBundleFilename,resolveMaxItemsForBatchMode,mergeDirectoryContext,+2); fn:rawJsonObjIsObject
- AudioxItemInspector.js | 26.1K 595L 12-26 | ✓test; cls:AudioxItemInspector(16m:classifyItemFiles,inspectItemDir,scanCollectionItems,filterBatchQueue,setItemArchived,readItemContext,readItemProposedContext,writeItemProposedContext,+8)
- AudioxProjectCatalog.js | 30.0K 750L 12-26 | ✓test; cls:AudioxProjectCatalog(16m:tryGetDirectory,hasFile,inspectPickedHandle,detectProjectVersion,loadProjectDescriptor,classifyRollupFilename,deriveRollupDetailsFilename,deriveRollupActionsFilename,+8)
- BatchAndRollupRunner.js | 22.5K 609L 12-26 | ✓test; cls:BatchAndRollupRunner(4m:resolveParseOptionsForMode,runBatchQueue,runRollupBundle,harvestLastTurn)
- BatchCaptureParser.js | 12.9K 316L 12-10 | ✓test; cls:BatchCaptureParser(16m:generateHexToken,armTurn1OneTimePad,verifyTurn1PadEcho,extractPackEofSentinel,verifyPackEofEcho,formatPackFilename,selectNextPack,fuseContextAndSummary,+8)
- ChunkMetadataParser.js | 24.6K 654L 12-26 | ✓test; cls:ChunkMetadataParser(22m:formatCumulativeMMSS,parseChunkFilename,parseVersionedArtifactFilename,extractTimestampRangeFromMarkdown,extractLastTimestampFromMarkdown,normalizeChunkTranscriptTimestamps,isNoFurtherSpeechNotice,inferChunkPartIndexFromTranscript,+14)
- GeminiDomRunner.js | 26.1K 550L 12-26 | ✓test; cls:GeminiDomRunner(4m:getMainWorldUnthrottler,getInPageRunner,pageRunner,sendToTab)
- GeminiTurnCoordinator.js | 21.7K 635L 12-26 | ✓test; cls:GeminiTurnCoordinator(16m:createEmptyBatchSession,resetBatchSession,sleepCancellable,formatLockedTabLabel,getNewChatUrl,resolveLockedTab,navigateFreshChat,verifyOrSelectModel,+8)
- ItemSynthesisStore.js | 19.5K 487L 12-26 | ✓test; cls:ItemSynthesisStore(11m:stripJsonlAndIndexBlocks,promoteLegacySummaryToAnalysis,writeItemProposedContext,readItemAnalysis,readItemSummary,readFusedAnalysisPayload,refreshExistingConversations,writeAnalysisOnly,+3)
- LayerEpochStamper.js | 26.7K 688L 12-26 | ✓test; cls:LayerEpochStamper(15m:sha256Hex,computePromptSha12,parseLayerAHeader,parseLayerBHeader,isLegacyLayerASummary,promoteLegacySummaryToAnalysis,formatLayerAHeaderLines,formatLayerBHeaderLines,+7)
- PromptBuilder.js | 23.6K 398L 12-26 | ✓test; cls:PromptBuilder(14m:resolvePromptGearPrefix,buildSecurityGuardClause,buildSymmetricFactCheckCharter,buildForensicSummarySpecBullets,buildExecutiveBriefSpecBullets,buildDetailsSpecBullets,buildActionsSpecBullets,isRestaurantSuppressActive,+6)
- RecordsJsonlSanitizer.js | 16.8K 478L 12-27 | ✓test; cls:RecordsJsonlSanitizer(9m:buildPromptSchemaInstructions,normalizePrivacyTier,normalizePersonRecord,normalizeMemOrStoryRecord,scrubText,normalizeTopicField,sanitizeSingleRecord,sanitizeRecordsJsonlBlocks,+1)
- SingleItemPipelineRunner.js | 29.9K 878L 12-26 | ✓test; cls:SingleItemPipelineRunner(11m:transcriptionChatState,transcriptionChatOpenedForKey,resetChatKeys,resetSynthesisChatKey,hydrateItemDiskState,computeResumeOptions,areAllChunksTranscribed,persistIncrementalTranscript,+3)
- SynthesisOutputParser.js | 21.5K 557L 12-10 | ✓test; cls:SynthesisOutputParser(9m:classifyArtifactLeaf,scrubFounderAndCurrencyText,sanitizeZeroJsonlBrief,extractProposedContextBlock,sanitizeQaIndexBlocks,resolveStampConfig,parseMultiFileOutput,parseRollupFileOutput,+1)
- SynthesisPromptCatalog.js | 17.6K 308L 12-26 | ✓test; cls:SynthesisPromptCatalog(15m:hasInlineBackticks,buildThinkingAndHygieneRules,buildLosslessSignalLaws,buildSymmetricFactCheckCharter,buildPrimerScopeClause,buildLayerAMetadataRule,buildLayerBMetadataRule,buildProposedContextInstructions,+7)
- TranscriptionSessionTracker.js | 9.9K 273L 12-26 | ✓test; cls:TranscriptionSessionTracker(7m:createEmptyState,estimateChunkTokens,reset,canReuseChatForSynthesis,prepareChunkTurn,recordTurnUsage,evaluateChunkTurnOutput)
- TurnHarvestCoordinator.js | 12.5K 342L 12-26 | ✓test; cls:TurnHarvestCoordinator(3m:resolveParseOptionsForMode,persistParsedBatchItem,harvestLastTurn)

## audio/lib/javascript/mxy/core/chromex (30 files, 742.3K)
- AlternatePickerAdapter.js | 71.7K 747L 12-26 | ✓vendored-test; cls:AlternatePickerAdapter
- CdpTabKeepAwake.js | 57.0K 749L 12-26 | ✓vendored-test; cls:CdpTabKeepAwake; fn:installCdpTabKeepAwakeRouter
- DomFileChipHelper.js | 26.0K 312L 12-26 | ✓vendored-test; cls:DomFileChipHelper
- FlightEventRingBuffer.js | 6.1K 161L 12-26 | ✓vendored-test; cls:FlightEventRingBuffer
- FsHandleStore.js | 5.6K 170L 12-26 | ✓vendored-test; cls:FsHandleStore
- GeminiAccountIdentity.js | 11.0K 231L 12-26 | ✓vendored-test; cls:GeminiAccountIdentity; fn:extractVerifiedAccountIdentity,buildAccountScopedGeminiUrl
- GeminiComposerUploader.js | 80.0K 490L 12-26 | ✓vendored-test; cls:GeminiComposerUploader
- GeminiMainWorldKernel.js | 25.3K 406L 12-26 | ✓vendored-test; cls:GeminiMainWorldKernel
- GeminiModalAndPickerRuntime.js | 62.2K 709L 12-26 | ✓vendored-test; cls:GeminiModalAndPickerRuntime
- GeminiModelCatalogScraper.js | 18.1K 335L 12-26 | ✓vendored-test; cls:GeminiModelCatalogScraper
- GeminiPageRuntime.js | 17.6K 303L 12-26 | ✓vendored-test; cls:GeminiPageRuntime
- GeminiPickerAndIdentity.js | 15.2K 233L 12-26 | ✓vendored-test; cls:GeminiPickerAndIdentity
- GeminiSidebarController.js | 13.8K 227L 12-26 | ✓vendored-test; cls:GeminiSidebarController
- GeminiStreamAndStopRuntime.js | 55.4K 472L 12-26 | ✓vendored-test; cls:GeminiStreamAndStopRuntime
- GeminiUiAnomalySerializer.js | 17.2K 274L 12-26 | ✓vendored-test; cls:GeminiUiAnomalySerializer; fn:serializeUiAnomalySnapshot
- GeminiUsageScraper.js | 19.5K 467L 12-26 | ✓vendored-test; cls:GeminiUsageScraper
- GemMenuPopoverAdapter.js | 14.4K 229L 12-26 | ✓vendored-test; cls:GemMenuPopoverAdapter
- HumanPaceClock.js | 7.8K 172L 12-26 | ✓vendored-test; cls:HumanPaceClock
- KvPossessionLedger.js | 34.3K 752L 12-26 | ✓vendored-test; cls:KvPossessionLedger
- PeriodicTablePickerGuard.js | 13.5K 248L 12-26 | ✓vendored-test; cls:PeriodicTablePickerGuard
- PickerClosedPillResolver.js | 35.6K 608L 12-26 | ✓vendored-test; cls:PickerClosedPillResolver
- PickerSubmenuHelper.js | 17.4K 312L 12-26 | ✓vendored-test; cls:PickerSubmenuHelper
- PromptAttachmentGuard.js | 30.2K 743L 12-26 | ✓vendored-test; cls:PromptAttachmentGuard
- SafeTabSpawner.js | 20.0K 470L 12-26 | ✓vendored-test; cls:SafeTabSpawner
- TabIpcBreaker.js | 9.9K 221L 12-26 | ✓vendored-test; cls:TabIpcBreaker
- TabSidePanelRouter.js | 13.1K 401L 12-26 | ✓vendored-test; cls:TabSidePanelRouter
- ThinkingIdleGuard.js | 8.8K 233L 12-26 | ✓vendored-test; cls:ThinkingIdleGuard
- UploadSpinnerTimeoutHelper.js | 11.3K 178L 12-26 | ✓vendored-test; cls:UploadSpinnerTimeoutHelper
- WebTurnReadinessMonitor.js | 17.6K 492L 12-26 | ✓vendored-test; cls:WebTurnReadinessMonitor
- WorkerTimer.js | 6.8K 219L 12-26 | ✓vendored-test; cls:WorkerTimer

## audio/lib/javascript/mxy/core/markdown (1 files, 10.6K)
- MarkdownFenceCodec.js | 10.6K 293L 12-26 | ✓vendored-test; cls:MarkdownFenceCodec

## audio/lib/javascript/mxy/core/prompts (1 files, 12.9K)
- PromptCatalog.js | 12.9K 373L 12-26 | ✓vendored-test; cls:PromptCatalog

## audio/lib/python/mxy/audio (1 files, 1.3K)
- __init__.py | 1.3K 42L 12-26

## audio/lib/python/mxy/audio/chunk (10 files, 186.6K)
- __init__.py | 533B 16L 12-26
- AudioChunkPlanner.py | 21.9K 559L 12-13 | ✓test; cls:AudioChunkPlanner(9m:buildAfChain,resolveProfileTimeline,resolveChunkFilterSpec,chunkSecondsFromMinutes,formatHhmmss,formatCumulativeMmss,formatPartChunkFilename,buildChunkMetadata,+1)
- AudioxBridgeHandler.py | 21.2K 575L 12-26 | ✓test; cls:AudioxBridgeHandler(6m:createServer,log_message,isAllowedOrigin,do_OPTIONS,do_GET,do_POST)
- ChunkPromptRenderer.py | 18.7K 491L 12-26 | ✓test; cls:ChunkPromptRenderer(13m:formatContextPackName,normalizeModelOption,normalizeGearOption,formatSlashHeader,computeClipCheckpoints,extractProperNounHints,cleanUtteranceLine,extractPreviousCarry,+5)
- ChunkTimestampNormalizer.py | 18.4K 481L 12-23 | ✓test; cls:ChunkTimestampNormalizer(12m:parseSeconds,formatTimestamp,formatClipTimestamp,canonicalizeSpeaker,cleanPayload,resolveBounds,computeShiftOffset,normalizeMarkdown,+4)
- ChunkTranscriptPostHook.py | 27.9K 658L 12-26 | ✓test; cls:ChunkTranscriptPostHook(11m:parseTimestampSeconds,parseChunkDescriptor,collectSpeakerRoster,normalizeChunkMarkdown,mergeContinuationLines,isChunkTruncated,buildContinuationUpdate,stitchCompleteTranscript,+3)
- ChunkTranscriptRepairer.py | 12.3K 311L 12-26 | ✓test; cls:ChunkTranscriptRepairer(5m:stitchCompleteTranscript,assembleConversationIfEligible,discoverRepairItemDirs,repairItemDir,repairProjectTimestamps)
- ChunkWaveManifestBuilder.py | 25.1K 604L 12-26 | ✓test; cls:ChunkWaveManifestBuilder(11m:buildRawFileSpec,discoverPendingItems,ensureItemChunks,isRestaurantActive,computeCheckpoints,extractProperNounHints,resolveTranscribedChunk,extractPreviousChunkCarry,+3)
- ChunkWavePacker.py | 11.8K 316L 12-26 | ✓test; cls:ChunkWavePacker(5m:buildRawFileSpec,chunkDurationSec,partitionWaveChunks,buildWaveSprintDict,emitItemWaves)
- FfmpegChunkEngine.py | 28.9K 729L 12-26 | ✓test; cls:FfmpegChunkEngine(9m:getJobStatus,waitForJob,getDurationSeconds,probeChunkDuration,ensureChunkDurations,writeProgress,runFfmpegWithProgress,processAudioFile,+1)

## audio/lib/python/mxy/audio/core (10 files, 147.6K)
- __init__.py | 532B 16L 12-26
- AudioRecordingCleaner.py | 21.7K 588L 12-26 | ✓test; cls:AudioRecordingCleaner(9m:isPartialFilename,isProtectedFilename,isRemovableIntermediate,inspectRecordingDir,cleanRecordingDir,discoverRecordingDirs,cleanTargets,retireLegacyExtension,+1)
- AudioxLayoutMigrator.py | 28.7K 657L 12-27 | ✓test; cls:AudioxLayoutMigrator(7m:slugifyTitle,deriveYoutubeFolderName,splitCombinedSynthesisText,splitYoutubeMarkdown,buildDefaultHcipProjectConfig,reversionSyntheses,migrateProject)
- AudioxProjectConfig.py | 15.3K 407L 12-26 | ✓test; cls:AudioxProjectConfig(10m:loadEngineDefaults,normalizeAttachmentSpec,loadProjectConfig,extractVersionInt,detectProjectVersion,hydratePattern,toSafeUploadName,resolveContextAttachments,+2)
- AudioxWorkspacePaths.py | 10.4K 245L 12-26 | ✓test; cls:AudioxWorkspacePaths(16m:resolveLexicalContainedPath,domainDataDir,defaultAudioxRoot,legacyAudioRoot,legacyYoutubeRoot,defaultAudioRoot,meetingsCollectionDir,collectionDir,+8)
- ContextAttachmentResolver.py | 11.3K 309L 12-26 | ✓test; cls:ContextAttachmentResolver(4m:normalizeAttachmentSpec,hydratePattern,toSafeUploadName,resolveContextAttachments)
- LegacyArtifactRetirer.py | 6.9K 186L 12-26 | ✓test; cls:LegacyArtifactRetirer(4m:hasActiveJsModules,removePathTree,retireLegacyExtension,retireTopLevelShims)
- RecorderImportStager.py | 23.3K 584L 12-26 | ✓test; cls:RecorderImportStager(9m:computeFileSha256,slugifyTitle,probeMediaMeta,deriveEdmontonTimestamp,discoverSources,matchSpeakers,renderContextMd,stageCandidate,+1)
- RecorderMediaProber.py | 14.6K 374L 12-13 | ✓test; cls:RecorderMediaProber(5m:computeFileSha256,slugifyTitle,probeMediaMeta,deriveEdmontonTimestamp,discoverSources)
- SymlinkMaintainer.py | 14.8K 403L 12-13 | ✓test; cls:SymlinkMaintainer(8m:parseLayerBVersion,listConversationVersions,resolveLayerBPath,resolveActiveLayerBPath,findHighestCompleteVersion,syncItemSymlink,syncRollupSymlinks,syncTree)

## audio/lib/python/mxy/audio/corpus (22 files, 336.7K)
- __init__.py | 994B 23L 12-26
- AnalysisRollupBundler.py | 19.1K 513L 12-26 | ✓test; cls:AnalysisRollupBundler(11m:resolveBundleKind,normalizeYmdBound,extractItemDateYmd,formatIsoDate,isLegacyLayerASummary,extractAnalysisSection1,resolveExplicitItemPath,discoverCandidates,+3)
- BridgeWaveClient.py | 8.5K 226L 12-26 | ✓test; cls:BridgeWaveClient(6m:buildHeaders,isLoopbackUrl,buildOpener,resolvePackName,postJson,stageWave)
- ChainLockRecoverer.py | 20.9K 562L 12-26 | ✓test; cls:ChainLockRecoverer(8m:countCommittedOutputs,isWaveSatisfiedOnDisk,findActiveWave,lookupSprintLedger,lookupComposerQueueItem,inspectQueueState,recoverQueueFile,buildStatusSummary)
- ConversationAssembler.py | 14.3K 387L 12-26 | ✓test; cls:ConversationAssembler(7m:formatContextSection,isLegacyLayerASummary,discoverTargetVersions,assembleItemVersion,assembleItemDir,discoverItemDirs,assembleTree)
- CorpusJsonlSanitizer.py | 11.9K 317L 12-13 | ✓test; cls:CorpusJsonlSanitizer(8m:computeSha12,scrubScalarText,hasForbiddenSummaryBlock,parseHeaderMeta,sanitizeRecordsJsonl,sanitizeQaAndGemsBlocks,verifyZeroJsonlSummary,buildStandaloneSummary)
- CorpusLayerPostHook.py | 25.8K 673L 12-26 | ✓test; cls:CorpusLayerPostHook(12m:computeSha12,scrubScalarText,sanitizeRecordsJsonl,sanitizeQaAndGemsBlocks,verifyZeroJsonlSummary,buildStandaloneSummary,stampLayerAMarkdown,stampLayerBMarkdown,+4)
- MeetingMetaBundler.py | 18.2K 484L 12-26 | ✓test; cls:MeetingMetaBundler(4m:inspectRecordingDir,collectMeetingEntries,renderBundleMarkdown,bundleToFile)
- MeetingPipelineChainer.py | 28.7K 696L 12-26 | ✓test; cls:MeetingPipelineChainer(10m:resolveWorkspacePython,queueStatePath,inspectMeetingItems,measureInducedContext,buildPipelinePlan,finalizePipeline,startPipeline,advancePipeline,+2)
- MeetingStageScanner.py | 8.1K 198L 12-26 | ✓test; cls:MeetingStageScanner(6m:formatRel,hasValidLayerA,hasValidLayerB,classifyItemDir,inspectMeetingItems,measureInducedContext)
- MeetingWavePacker.py | 23.7K 610L 12-26 | ✓test; cls:MeetingWavePacker(14m:formatRel,formatContextPackName,resolveSynthesisTierSpec,hasValidLayerA,hasValidLayerB,inspectMeetingItems,measureInducedContext,resolvePhaseContextFiles,+6)
- PipelineFinalizer.py | 8.2K 211L 12-26 | ✓test; cls:PipelineFinalizer(5m:resolveWorkspacePython,runCorpusIndexScript,buildTranscribeOnlyFinalization,finalizePipeline,getPipelineStatus)
- PipelinePreflight.py | 10.5K 281L 12-26 | ✓test; cls:PipelinePreflight(4m:runTimestampRepair,partitionSynthesisItems,renderDeferredTable,formatRepairSummary)
- ReadinessAuditor.py | 14.5K 386L 12-26 | ✓test; cls:ReadinessAuditor(5m:normalizeCollections,resolveCollectionDirs,inspectItem,auditCollections,renderStatusTable)
- ReadinessTableFormatter.py | 15.8K 404L 12-26 | ✓test; cls:ReadinessTableFormatter(7m:classifyDisplayStage,resolveNextCommand,truncateCell,formatItemRow,wrapBannerLines,renderReadinessReport,renderPipelineStatus)
- RollupMarkdownRenderer.py | 15.5K 414L 12-13 | ✓test; cls:RollupMarkdownRenderer(9m:resolveBundleKind,normalizeYmdBound,extractItemDateYmd,formatIsoDate,hasHeaderKey,isLegacyLayerASummary,extractAnalysisSection1,renderRollupMarkdown,+1)
- SpeakerAuditor.py | 19.5K 408L 12-26 | ✓test; cls:SpeakerAuditor(11m:canonicalizeName,isUnknownSpeaker,parseTranscriptTurns,selectSampleExchanges,extractCandidateHints,inspectItem,auditCollections,inferAutoContextItem,+3)
- SpeakerContextInferrer.py | 21.3K 503L 12-26 | ✓test; cls:SpeakerContextInferrer(9m:isCandidatePerson,extractSlugCandidates,extractMarkdownCandidates,loadProjectRoster,extractCandidateHints,samePerson,inferTwoUnknownOrder,inferAutoContextItem,+1)
- SpeakerInteractivePrompt.py | 5.7K 153L 12-18 | ✓test; cls:SpeakerInteractivePrompt(4m:formatItemHeader,formatSampleLines,promptSingleUnknown,runInteractive)
- SpeakerPatcher.py | 22.6K 594L 12-26 | ✓test; cls:SpeakerPatcher(10m:parseMapSpecs,resolveItemMappings,rewriteTranscriptMarkdown,upsertContextSpeakers,patchItem,applyMappings,applyTriage,runInteractive,+2)
- SpeakerTriage.py | 20.1K 536L 12-26 | ✓test; cls:SpeakerTriage(6m:isMetadataNoise,filterCandidateNames,extractContextCandidates,exportTriage,loadResolutionMap,applyTriage)
- SummaryRollupBundler.py | 2.7K 77L 12-13 | ✓test; cls:SummaryRollupBundler(2m:discoverCandidates,bundleToFile)

## audio/lib/python/mxy/audio/live (6 files, 93.4K)
- __init__.py | 536B 16L 12-26
- LiveAsrNormalizer.py | 8.2K 225L 12-13 | ✓test; cls:LiveAsrNormalizer(5m:mockAsrAdapter,inferChunkExtension,decodeChunkedStream,normalizeAsrSegments,buildMultipartRequest)
- LiveTranscriptAppender.py | 22.5K 602L 12-26 | ✓test; cls:LiveTranscriptAppender(12m:sanitizeSlug,formatTimestamp,parseTimestamp,scrubText,startSession,readState,listSessions,appendTurns,+4)
- MetaudioLiveServer.py | 19.2K 513L 12-13 | ✓test; cls:MetaudioLiveServer(11m:mockAsrAdapter,inferChunkExtension,decodeChunkedStream,normalizeAsrSegments,startSession,stopSession,getStatus,addBookmark,+3)
- MetaudioWebPortal.py | 23.1K 643L 12-26 | ✓test; cls:MetaudioWebPortal(7m:buildDefaultPolicy,issueTriggerToken,rewriteBorgAlias,authenticateLiveRequest,dispatchLiveApi,dispatchRequest,createHttpServer)
- WarmKvVoiceCopilot.py | 20.0K 527L 12-26 | ✓test; cls:WarmKvVoiceCopilot(9m:computePrefixHash,scrubSpokenText,mockTtsWav,mockChatAdapter,discoverProjectContextFiles,loadPinnedPrefix,buildMessages,synthesizeSpeech,+1)

## audio/lib/python/mxy/audio/render (6 files, 89.4K)
- __init__.py | 538B 16L 12-26
- ConversationDomBuilder.py | 23.1K 612L 12-13 | ✓test; cls:ConversationDomBuilder(9m:renderInline,buildSectionTree,computeSectionMetrics,speakerColorClass,renderListGroups,renderLeafBlock,renderSectionNode,renderTocNodes,+1)
- ConversationHtmlRenderer.py | 14.8K 402L 12-26 | ✓test; cls:ConversationHtmlRenderer(11m:parseTimestampSeconds,resolveNearestTurnSecond,stripSingleMatchedBackticks,renderInline,splitTableRow,parseMarkdownBlocks,buildSectionTree,renderMarkdownToHtml,+3)
- ConversationHtmlTheme.py | 23.3K 452L 12-13 | ✓test; cls:ConversationHtmlTheme(8m:buildElement,expandTags,renderThemeVariablesCss,renderLayoutChromeCss,renderSectionCardCss,renderContentCss,renderClientScript,buildShellTemplate)
- ConversationMarkdownParser.py | 18.8K 514L 12-13 | ✓test; cls:ConversationMarkdownParser(5m:parseTimestampSeconds,resolveNearestTurnSecond,stripSingleMatchedBackticks,splitTableRow,parseMarkdownBlocks)
- ConversationSectionLayout.py | 8.8K 222L 12-13 | ✓test; cls:ConversationSectionLayout(5m:classifyPillar,shouldExpandSection,annotateSectionRoots,computeNodeMetrics,computeTreeMetrics)

## audio/tests/javascript/mxy/audio (18 files, 167.4K)
- TestAudioxBridgeClient.js | 3.3K 105L 12-26
- TestAudioxConfig.js | 4.4K 91L 12-26
- TestAudioxItemInspector.js | 10.1K 266L 12-26
- TestAudioxProjectCatalog.js | 9.6K 280L 12-26
- TestBatchAndRollupRunner.js | 20.1K 599L 12-26 | cls:MemDir
- TestBatchCaptureParser.js | 8.3K 217L 12-26
- TestChunkMetadataParser.js | 6.6K 181L 12-26
- TestGeminiDomRunner.js | 13.2K 435L 12-26
- TestGeminiTurnCoordinator.js | 11.9K 419L 12-26
- TestItemSynthesisStore.js | 6.8K 183L 12-26
- TestLayerEpochStamper.js | 8.8K 223L 12-26
- TestPromptBuilder.js | 10.7K 259L 12-26
- TestRecordsJsonlSanitizer.js | 7.3K 147L 12-27
- TestSingleItemPipelineRunner.js | 20.3K 628L 12-26
- TestSynthesisOutputParser.js | 5.6K 142L 12-26
- TestSynthesisPromptCatalog.js | 9.4K 208L 12-26
- TestTranscriptionSessionTracker.js | 3.3K 94L 12-26
- TestTurnHarvestCoordinator.js | 7.7K 243L 12-26

## audio/tests/python/mxy/audio/chunk (9 files, 138.0K)
- TestAudioChunkPlanner.py | 9.9K 246L 12-26 | cli; cls:TestAudioChunkPlanner(8m)
- TestAudioxBridgeHandler.py | 20.2K 496L 12-26 | cli; cls:_SingleChunkPopen(2m),TestAudioxBridgeHandler(6m)
- TestChunkPromptRenderer.py | 10.3K 243L 12-26 | cli; cls:TestChunkPromptRenderer(10m)
- TestChunkTimestampNormalizer.py | 11.1K 254L 12-26 | cli; cls:TestChunkTimestampNormalizer(11m)
- TestChunkTranscriptPostHook.py | 18.0K 414L 12-26 | cli; cls:TestChunkTranscriptPostHook(8m)
- TestChunkTranscriptRepairer.py | 8.8K 197L 12-26 | cli; cls:TestChunkTranscriptRepairer(5m)
- TestChunkWaveManifestBuilder.py | 32.9K 747L 12-26 | cli; cls:_StubPopen(2m),TestChunkWaveManifestBuilder(18m)
- TestChunkWavePacker.py | 11.1K 263L 12-26 | cli; cls:TestChunkWavePacker(8m)
- TestFfmpegChunkEngine.py | 15.7K 363L 12-26 | cli; cls:_FakePopen(2m),TestFfmpegChunkEngine(8m)

## audio/tests/python/mxy/audio/core (9 files, 80.8K)
- TestAudioRecordingCleaner.py | 15.6K 362L 12-26 | cli; cls:TestAudioRecordingCleaner(6m)
- TestAudioxLayoutMigrator.py | 8.0K 191L 12-26 | cli; cls:TestAudioxLayoutMigrator(3m)
- TestAudioxProjectConfig.py | 14.3K 365L 12-26 | cli; cls:TestAudioxProjectConfig(9m)
- TestAudioxWorkspacePaths.py | 7.6K 191L 12-26 | cli; cls:TestAudioxWorkspacePaths(4m)
- TestContextAttachmentResolver.py | 8.4K 209L 12-26 | cli; cls:TestContextAttachmentResolver(6m)
- TestLegacyArtifactRetirer.py | 5.8K 127L 12-26 | cli; cls:TestLegacyArtifactRetirer(5m)
- TestRecorderImportStager.py | 10.9K 283L 12-26 | cli; cls:TestRecorderImportStager(4m)
- TestRecorderMediaProber.py | 5.1K 135L 12-26 | cli; cls:TestRecorderMediaProber(3m)
- TestSymlinkMaintainer.py | 5.0K 123L 12-26 | cli; cls:TestSymlinkMaintainer(4m)

## audio/tests/python/mxy/audio/corpus (21 files, 264.3K)
- TestAnalysisRollupBundler.py | 8.5K 200L 12-26 | cli; cls:TestAnalysisRollupBundler(4m)
- TestBridgeWaveClient.py | 10.8K 282L 12-26 | cli; cls:_FakeHttpResponse(3m),TestBridgeWaveClient(7m)
- TestChainLockRecoverer.py | 17.8K 430L 12-26 | cli; cls:TestChainLockRecoverer(13m)
- TestConversationAssembler.py | 9.1K 226L 12-26 | cli; cls:TestConversationAssembler(4m)
- TestCorpusJsonlSanitizer.py | 5.5K 126L 12-26 | cli; cls:TestCorpusJsonlSanitizer(4m)
- TestCorpusLayerPostHook.py | 10.7K 272L 12-26 | cli; cls:TestCorpusLayerPostHook(7m)
- TestMeetingMetaBundler.py | 11.7K 292L 12-26 | cli; cls:TestMeetingMetaBundler(4m)
- TestMeetingPipelineChainer.py | 37.8K 749L 12-26 | cli; cls:TestMeetingPipelineChainer(20m)
- TestMeetingStageScanner.py | 6.8K 169L 12-26 | cli; cls:TestMeetingStageScanner(6m)
- TestMeetingWavePacker.py | 11.8K 263L 12-26 | cli; cls:TestMeetingWavePacker(8m)
- TestPipelineFinalizer.py | 8.9K 217L 12-26 | cli; cls:TestPipelineFinalizer(8m)
- TestPipelinePreflight.py | 12.3K 313L 12-26 | cli; cls:TestPipelinePreflight(7m)
- TestReadinessAuditor.py | 25.9K 612L 12-26 | cli; cls:TestReadinessAuditor(10m)
- TestReadinessTableFormatter.py | 9.9K 250L 12-26 | cli; cls:TestReadinessTableFormatter(5m)
- TestRollupMarkdownRenderer.py | 4.5K 115L 12-26 | cli; cls:TestRollupMarkdownRenderer(3m)
- TestSpeakerAuditor.py | 24.8K 604L 12-26 | cli; cls:TestSpeakerAuditor(16m)
- TestSpeakerContextInferrer.py | 7.5K 186L 12-26 | cli; cls:TestSpeakerContextInferrer(10m)
- TestSpeakerInteractivePrompt.py | 6.0K 154L 12-26 | cli; cls:TestSpeakerInteractivePrompt(4m)
- TestSpeakerPatcher.py | 15.2K 394L 12-26 | cli; cls:TestSpeakerPatcher(10m)
- TestSpeakerTriage.py | 10.9K 258L 12-26 | cli; cls:TestSpeakerTriage(7m)
- TestSummaryRollupBundler.py | 7.8K 188L 12-26 | cli; cls:TestSummaryRollupBundler(3m)

## audio/tests/python/mxy/audio/live (5 files, 62.8K)
- TestLiveAsrNormalizer.py | 4.2K 121L 12-26 | cli; cls:TestLiveAsrNormalizer(4m)
- TestLiveTranscriptAppender.py | 10.8K 281L 12-26 | cli; cls:_StepClock(0m),TestLiveTranscriptAppender(7m)
- TestMetaudioLiveServer.py | 11.7K 305L 12-26 | cli; cls:_FakeClock(0m),TestMetaudioLiveServer(9m)
- TestMetaudioWebPortal.py | 19.6K 537L 12-27 | cli; cls:_StepClock(0m),TestMetaudioWebPortal(10m)
- TestWarmKvVoiceCopilot.py | 16.6K 435L 12-26 | cli; cls:_StepClock(0m),TestWarmKvVoiceCopilot(9m)

## audio/tests/python/mxy/audio/render (5 files, 32.8K)
- TestConversationDomBuilder.py | 5.5K 146L 12-27 | cli; cls:TestConversationDomBuilder(4m)
- TestConversationHtmlRenderer.py | 13.3K 329L 12-27 | cli; cls:TestConversationHtmlRenderer(6m)
- TestConversationHtmlTheme.py | 4.3K 119L 12-26 | cli; cls:TestConversationHtmlTheme(4m)
- TestConversationMarkdownParser.py | 5.0K 142L 12-26 | cli; cls:TestConversationMarkdownParser(4m)
- TestConversationSectionLayout.py | 4.7K 128L 12-26 | cli; cls:TestConversationSectionLayout(3m)

## audio/web (4 files, 20.7K)
- app.js | 12.3K 394L 12-06 | fn:el,hydrateAuthFromLocation,buildAuthHeaders,+17
- index.html | 3.6K 85L 12-06
- manifest.json | 819B 19L 12-06 | json:dict(name,short_name,description,+7)
- styles.css | 4.0K 277L 12-06
