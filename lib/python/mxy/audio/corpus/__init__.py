"""Lazy PEP 562 package exports for mxy.audio.corpus."""

from pathlib import Path
import pkgutil
import sys

_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # PackageExports  # noqa: E402

# Lazily exports AnalysisRollupBundler, BridgeWaveClient, ChainLockRecoverer,
# ConversationAssembler, CorpusJsonlSanitizer, CorpusLayerPostHook,
# MeetingMetaBundler, MeetingPipelineChainer, MeetingStageScanner,
# MeetingWavePacker, PipelineFinalizer, PipelinePreflight, ReadinessAuditor,
# ReadinessTableFormatter, RollupMarkdownRenderer, SpeakerAuditor,
# SpeakerContextInferrer, SpeakerInteractivePrompt, SpeakerPatcher,
# SpeakerTriage, and SummaryRollupBundler.
__path__ = pkgutil.extend_path(__path__, __name__)
__all__, __getattr__, __dir__ = workspace.PackageExports.bindPackage(
    __name__, __path__, globals(), eager=False
)
