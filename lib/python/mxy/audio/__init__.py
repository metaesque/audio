"""Lazy PEP 549 and PEP 562 package exports for mxy.audio."""

import importlib
from pathlib import Path
import pkgutil
import sys
from typing import Any, Dict, List

_COMMON_LIB = Path(__file__).resolve().parents[5] / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # PackageExports  # noqa: E402

_SUBPACKAGE_EXPORTS: Dict[str, str] = {
    "ChunkTranscriptPostHook": "chunk",
    "CorpusLayerPostHook": "corpus",
    "ConversationAssembler": "corpus",
    "MeetingPipelineChainer": "corpus",
}

__path__ = pkgutil.extend_path(__path__, __name__)
_PKG_ALL, _PKG_GETATTR, _PKG_DIR = workspace.PackageExports.bindPackage(
    __name__, __path__, globals(), eager=False
)
__all__: List[str] = sorted(set(_PKG_ALL) | set(_SUBPACKAGE_EXPORTS.keys()))


def __getattr__(name: str) -> Any:
    """Lazily resolve subpackage exports without top-level shim files."""
    subpkg = _SUBPACKAGE_EXPORTS.get(name)
    if subpkg is not None:
        submod = importlib.import_module(f"{__name__}.{subpkg}")
        obj = getattr(submod, name)
        globals()[name] = obj
        return obj
    return _PKG_GETATTR(name)


def __dir__() -> List[str]:
    """Return sorted directory listing including lazy subpackage exports."""
    return sorted(set(_PKG_DIR()) | set(__all__))
