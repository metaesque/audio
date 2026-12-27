"""Zero-CWD workspace path resolver and sandbox guard for mxy.audio."""

from pathlib import Path
import re
import sys
from typing import List, Optional

_PROJECTS_ROOT = Path(__file__).resolve().parents[6]
_COMMON_LIB = _PROJECTS_ROOT / "core" / "lib" / "python"
if _COMMON_LIB.is_dir() and str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # BaseWorkspacePaths  # noqa: E402

from .AudioxProjectConfig import AudioxProjectConfig  # noqa: E402


class AudioxWorkspacePaths(workspace.BaseWorkspacePaths):
    """Resolves audiox engine paths and project data/audiox trees."""

    AUDIOX_SUBDIR_NAME: str = "audio"
    LEGACY_AUDIO_SUBDIR_NAME: str = "audio_legacy"
    LEGACY_YOUTUBE_SUBDIR_NAME: str = "youtube"
    MEETINGS_COLLECTION_NAME: str = "meetings"
    LIVE_SUBDIR_NAME: str = "live"
    PROJECT_CONFIG_FILENAME: str = "audiox_project.json"
    LEGACY_CONTEXT_FILENAME: str = "audiox_context.json"
    CHANNELS_JSON_FILENAME: str = "channels.json"
    WEB_SUBDIR_NAME: str = "web"
    VERSION_FILE_RE = re.compile(
        r"_v(\d+)\.(?:md|json|dot|html)$", re.IGNORECASE
    )

    def __init__(
        self,
        projects_root: Optional[Path] = None,
        domain_project: Optional[str] = None,
        explicit_audio_root: Optional[str | Path] = None,
    ) -> None:
        """Initialize workspace roots anchored via __file__ and defaults."""
        eff_root = (
            Path(projects_root).expanduser().resolve()
            if projects_root is not None
            else _PROJECTS_ROOT
        )
        super().__init__(
            anchor_file=__file__,
            projects_root=eff_root,
            project_name="audio",
        )
        eng = AudioxProjectConfig.loadEngineDefaults(self)
        p_cfg = eng["paths"]
        self.AUDIOX_SUBDIR_NAME = str(p_cfg["audioxSubdir"])
        self.LEGACY_AUDIO_SUBDIR_NAME = str(p_cfg["legacyAudioSubdir"])
        self.LEGACY_YOUTUBE_SUBDIR_NAME = str(
            p_cfg.get("legacyYoutubeSubdir") or "youtube"
        )
        self.MEETINGS_COLLECTION_NAME = str(eng["defaultCollection"])
        self.LIVE_SUBDIR_NAME = str(p_cfg["liveSubdir"])
        self.PROJECT_CONFIG_FILENAME = str(p_cfg["projectConfigFile"])
        self.LEGACY_CONTEXT_FILENAME = str(p_cfg["legacyContextFile"])
        self.CHANNELS_JSON_FILENAME = str(p_cfg["channelsFile"])
        self.WEB_SUBDIR_NAME = str(p_cfg["webSubdir"])
        default_proj = str(eng["defaultProject"] or "hcip").strip()
        self.domain_project: str = str(domain_project or default_proj).strip()
        self._explicit_audio_root: Optional[Path] = (
            Path(explicit_audio_root).expanduser().resolve()
            if explicit_audio_root
            else None
        )

    @staticmethod
    def resolveLexicalContainedPath(
        base_root: Path, rel_str: str
    ) -> Optional[Path]:
        """Validate parent containment while keeping leaf symlinks lexical."""
        cleaned = str(rel_str or "").strip().lstrip("/")
        if not cleaned or "\x00" in cleaned or "\\" in cleaned:
            return None
        parts = Path(cleaned).parts
        if not parts or any(seg in ("", ".", "..") for seg in parts):
            return None

        resolved_base = Path(base_root).expanduser().resolve()
        lexical_target = Path(resolved_base, *parts)
        try:
            resolved_parent = lexical_target.parent.resolve()
            resolved_parent.relative_to(resolved_base)
        except (OSError, ValueError):
            return None

        lex_out = resolved_parent / lexical_target.name
        if lex_out.is_symlink() and lex_out.exists():
            try:
                deref = lex_out.resolve()
                if deref.is_dir():
                    deref.relative_to(resolved_base)
            except (OSError, ValueError):
                return None
        return lex_out

    def domainDataDir(self, project_name: Optional[str] = None) -> Path:
        """Return <domain_project>/data directory."""
        proj = (project_name or self.domain_project).strip()
        return self.projects_root / proj / "data"

    def defaultAudioxRoot(self, project_name: Optional[str] = None) -> Path:
        """Return canonical <domain_project>/data/audio root or override."""
        if self._explicit_audio_root is not None and project_name is None:
            return self._explicit_audio_root
        return self.domainDataDir(project_name) / self.AUDIOX_SUBDIR_NAME

    def legacyAudioRoot(self, project_name: Optional[str] = None) -> Path:
        """Return pre-v2.0 <domain_project>/data/audio directory."""
        return self.domainDataDir(project_name) / self.LEGACY_AUDIO_SUBDIR_NAME

    def legacyYoutubeRoot(self, project_name: Optional[str] = None) -> Path:
        """Return pre-v2.0 <domain_project>/data/youtube directory."""
        return (
            self.domainDataDir(project_name) / self.LEGACY_YOUTUBE_SUBDIR_NAME
        )

    def defaultAudioRoot(self, project_name: Optional[str] = None) -> Path:
        """Return active audiox root, falling back to legacy data/audio."""
        if self._explicit_audio_root is not None and project_name is None:
            return self._explicit_audio_root
        modern = self.defaultAudioxRoot(project_name)
        legacy = self.legacyAudioRoot(project_name)
        if modern.is_dir() or not legacy.is_dir():
            return modern
        return legacy

    def meetingsCollectionDir(
        self, project_name: Optional[str] = None
    ) -> Path:
        """Return <domain_project>/data/audio/meetings or legacy fallback."""
        root = self.defaultAudioRoot(project_name)
        meetings_sub = root / self.MEETINGS_COLLECTION_NAME
        if meetings_sub.is_dir() or root.name == self.AUDIOX_SUBDIR_NAME:
            return meetings_sub
        return root

    def collectionDir(
        self, collection: str, project_name: Optional[str] = None
    ) -> Path:
        """Return <domain_project>/data/audio/<collection> directory."""
        clean_col = (
            (collection or self.MEETINGS_COLLECTION_NAME).strip().strip("/")
        )
        return self.defaultAudioxRoot(project_name) / clean_col

    def liveSessionsDir(self, project_name: Optional[str] = None) -> Path:
        """Return <domain_project>/data/audio/live directory for streams."""
        return self.defaultAudioxRoot(project_name) / self.LIVE_SUBDIR_NAME

    def defaultMeetingsBundlePath(
        self, project_name: Optional[str] = None
    ) -> Path:
        """Return default bundled meeting synthesis Markdown output path."""
        proj = (project_name or self.domain_project).strip()
        return self.defaultAudioRoot(proj) / f"{proj}_meetings_bundle.md"

    def projectConfigPath(self, audio_root: Optional[Path] = None) -> Path:
        """Return audiox_project.json path inside audio_root or default."""
        base = (
            Path(audio_root).expanduser().resolve()
            if audio_root is not None
            else self.defaultAudioxRoot()
        )
        return base / self.PROJECT_CONFIG_FILENAME

    def contextJsonPath(self, audio_root: Optional[Path] = None) -> Path:
        """Return legacy audiox_context.json path inside audio_root."""
        base = (
            Path(audio_root).expanduser().resolve()
            if audio_root is not None
            else self.defaultAudioRoot()
        )
        return base / self.LEGACY_CONTEXT_FILENAME

    def channelsJsonPath(self, project_name: Optional[str] = None) -> Path:
        """Return <project>/data/audio/channels.json or youtube fallback."""
        modern = self.defaultAudioxRoot(project_name) / self.CHANNELS_JSON_FILENAME
        legacy = self.legacyYoutubeRoot(project_name) / self.CHANNELS_JSON_FILENAME
        if modern.is_file() or not legacy.is_file():
            return modern
        return legacy

    def discoverAudioxProjects(self) -> List[str]:
        """Return formal projects having data/audiox or legacy data/audio."""
        candidates: List[str] = []
        for proj in self.discover_formal_projects(self.projects_root):
            data_d = self.projects_root / proj / "data"
            if (data_d / self.AUDIOX_SUBDIR_NAME).is_dir() or (
                data_d / self.LEGACY_AUDIO_SUBDIR_NAME
            ).is_dir():
                candidates.append(proj)
        return candidates

    def detectProjectVersion(
        self,
        project_name: Optional[str] = None,
        default_ver: Optional[int] = None,
    ) -> int:
        """Detect active project version from manifests or _v<N> files."""
        return AudioxProjectConfig.detectProjectVersion(
            self, project_name=project_name, default_ver=default_ver
        )

    def webDir(self) -> Path:
        """Return audio/web static PWA asset directory."""
        return self.project_root / self.WEB_SUBDIR_NAME

    # Compatibility alias for resolveLexicalContainedPath until CLEAN-SHIMS.
    resolve_lexical_contained_path = resolveLexicalContainedPath
    # Compatibility alias for domainDataDir until CLEAN-SHIMS.
    domain_data_dir = domainDataDir
    # Compatibility alias for defaultAudioxRoot until CLEAN-SHIMS.
    default_audiox_root = defaultAudioxRoot
    # Compatibility alias for legacyAudioRoot until CLEAN-SHIMS.
    legacy_audio_root = legacyAudioRoot
    # Compatibility alias for legacyYoutubeRoot until CLEAN-SHIMS.
    legacy_youtube_root = legacyYoutubeRoot
    # Compatibility alias for defaultAudioRoot until CLEAN-SHIMS.
    default_audio_root = defaultAudioRoot
    # Compatibility alias for meetingsCollectionDir until CLEAN-SHIMS.
    meetings_collection_dir = meetingsCollectionDir
    # Compatibility alias for collectionDir until CLEAN-SHIMS.
    collection_dir = collectionDir
    # Compatibility alias for liveSessionsDir until CLEAN-SHIMS.
    live_sessions_dir = liveSessionsDir
    # Compatibility alias for defaultMeetingsBundlePath until CLEAN-SHIMS.
    default_meetings_bundle_path = defaultMeetingsBundlePath
    # Compatibility alias for projectConfigPath until CLEAN-SHIMS.
    project_config_path = projectConfigPath
    # Compatibility alias for contextJsonPath until CLEAN-SHIMS.
    context_json_path = contextJsonPath
    # Compatibility alias for channelsJsonPath until CLEAN-SHIMS.
    channels_json_path = channelsJsonPath
    # Compatibility alias for discoverAudioxProjects until CLEAN-SHIMS.
    discover_audiox_projects = discoverAudioxProjects
    # Compatibility alias for detectProjectVersion until CLEAN-SHIMS.
    detect_project_version = detectProjectVersion
    # Compatibility alias for webDir until CLEAN-SHIMS.
    web_dir = webDir
