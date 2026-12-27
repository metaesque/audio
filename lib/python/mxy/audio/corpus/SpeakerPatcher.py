"""Atomic transcript speaker patcher, context upserter, and wave stager."""

import json
from pathlib import Path
import re
import sys
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple
import urllib.request

_LIB_PYTHON = Path(__file__).resolve().parents[3]
_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
for _cand in (_COMMON_LIB, _LIB_PYTHON):
    if _cand.is_dir() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

from mxy.audio import core  # AudioxWorkspacePaths  # noqa: E402
from mxy.core import workspace  # AtomicFileWriter  # noqa: E402

from .ReadinessAuditor import ReadinessAuditor  # noqa: E402
from .SpeakerAuditor import SpeakerAuditor  # noqa: E402
from .BridgeWaveClient import BridgeWaveClient  # noqa: E402


from .SpeakerInteractivePrompt import SpeakerInteractivePrompt  # noqa: E402

class SpeakerPatcher:
    """Rewrites transcript speaker labels, updates context.md, and stages waves."""

    DEFAULT_BRIDGE_URL: str = "http://127.0.0.1:8766"
    GLOBAL_SCOPE_KEY: str = "*"

    _PATCH_TURN_RE = re.compile(
        r"^(?P<pre>\s*(?:[-*+]\s+)?\[\d{1,3}:\d{2}(?::\d{2})?\]\s*)"
        r"(?:"
        r"\*\*(?P<bi_spk>[^*\n]{1,72}?):\*\*"
        r"|\*\*(?P<bo_spk>[^*\n]{1,72}?)\*\*:"
        r"|(?P<pl_spk>[^:\[\]\n*]{1,72}?):"
        r")"
        r"(?P<post>\s*.+)$"
    )
    _HEADER_SPEAKERS_RE = re.compile(
        r"^(?P<lead>\s*(?:[-*+]\s+)?(?:\*\*)?"
        r"(?:Primary\s+|Secondary\s+|Verified\s+|Candidate\s+)?"
        r"(?:Speakers?|Participants?)"
        r"(?::\*\*|\*\*:|:)\s*)(?P<rhs>.+?)\s*$",
        re.IGNORECASE,
    )
    _HEADING_SPEAKER_RE = re.compile(
        r"^(?P<hashes>#{2,4}\s+)(?P<lbl>[^#\n]{1,72}?)\s*$"
    )
    _VERIFIED_CTX_RE = re.compile(
        r"^\s*(?:[-*+]\s+)?(?:\*\*)?Verified\s+Speakers?"
        r"(?::\*\*|\*\*:|:)\s*.+$",
        re.IGNORECASE,
    )
    _META_LINE_RE = re.compile(
        r"^(?:[-*+]\s+\*\*[^*]+\*\*|[A-Za-z][A-Za-z0-9 _-]{1,32}:)\s*.+$"
    )

    def __init__(
        self,
        paths: Optional[core.AudioxWorkspacePaths] = None,
        auditor: Optional[SpeakerAuditor] = None,
    ) -> None:
        """Bind AudioxWorkspacePaths and SpeakerAuditor without Path.cwd()."""
        self.paths = paths or core.AudioxWorkspacePaths()
        self.auditor = auditor or SpeakerAuditor(paths=self.paths)

    @classmethod
    def parseMapSpecs(
        cls, raw_specs: Optional[Sequence[str]]
    ) -> Dict[str, Dict[str, str]]:
        """Parse repeatable Old=New or ItemSlug:Old=New CLI mapping rules."""
        parsed: Dict[str, Dict[str, str]] = {}
        for raw in raw_specs or ():
            spec = str(raw or "").strip()
            if not spec:
                continue
            if "=" not in spec:
                raise ValueError(
                    f"Invalid speaker mapping {spec!r}; expected Old=New."
                )
            lhs, rhs = spec.split("=", 1)
            scope = cls.GLOBAL_SCOPE_KEY
            old_raw = lhs.strip()
            if ":" in old_raw:
                maybe_scope, rest = old_raw.split(":", 1)
                if maybe_scope.strip() and rest.strip():
                    scope = maybe_scope.strip()
                    old_raw = rest.strip()
            old_name = SpeakerAuditor.canonicalizeName(old_raw)
            new_name = SpeakerAuditor.canonicalizeName(rhs)
            if not old_name or not new_name:
                raise ValueError(
                    f"Speaker mapping requires non-empty names: {spec!r}"
                )
            parsed.setdefault(scope, {})[old_name] = new_name
        return parsed

    @classmethod
    def resolveItemMappings(
        cls,
        item_name: str,
        parsed_maps: Mapping[str, Mapping[str, str]],
        candidate_labels: Optional[Sequence[str]] = None,
    ) -> Dict[str, str]:
        """Resolve effective Old->New mappings for item_name."""
        combined: Dict[str, str] = {}
        for old_k, new_v in (parsed_maps.get(cls.GLOBAL_SCOPE_KEY) or {}).items():
            combined[old_k] = new_v
        item_low = str(item_name or "").lower()
        for scope, entries in parsed_maps.items():
            if scope == cls.GLOBAL_SCOPE_KEY:
                continue
            s_low = scope.lower()
            if s_low == item_low or s_low in item_low:
                for old_k, new_v in entries.items():
                    combined[old_k] = new_v
        if candidate_labels is None:
            return combined
        by_low = {
            SpeakerAuditor.canonicalizeName(k).lower(): v
            for k, v in combined.items()
        }
        filtered: Dict[str, str] = {}
        for lbl in candidate_labels:
            norm_lbl = SpeakerAuditor.canonicalizeName(lbl)
            hit = by_low.get(norm_lbl.lower())
            if hit and hit != norm_lbl:
                filtered[norm_lbl] = hit
        return filtered

    @classmethod
    def _normalizeMapLookup(
        cls, speaker_map: Mapping[str, str]
    ) -> Dict[str, str]:
        """Build lowercase canonicalized lookup dictionary for speaker_map."""
        lookup: Dict[str, str] = {}
        for old_raw, new_raw in (speaker_map or {}).items():
            old_c = SpeakerAuditor.canonicalizeName(old_raw)
            new_c = SpeakerAuditor.canonicalizeName(new_raw)
            if old_c and new_c and old_c != new_c:
                lookup[old_c.lower()] = new_c
        return lookup

    @classmethod
    def _rewriteHeaderSpeakerLine(
        cls, raw_line: str, norm_lookup: Mapping[str, str]
    ) -> Tuple[str, int]:
        """Rewrite top-of-file speaker bullets or ATX speaker section headers."""
        m_hdr = cls._HEADER_SPEAKERS_RE.match(raw_line)
        if m_hdr:
            tokens = [t.strip() for t in m_hdr.group("rhs").split(",")]
            updated: List[str] = []
            changed = 0
            for tok in tokens:
                canon = SpeakerAuditor.canonicalizeName(tok)
                if not canon:
                    continue
                repl = norm_lookup.get(canon.lower())
                final = repl if repl is not None else tok
                if repl is not None and repl != canon:
                    changed += 1
                if final not in updated:
                    updated.append(final)
            if changed > 0:
                return f"{m_hdr.group('lead')}{', '.join(updated)}", changed
            return raw_line, 0
        m_atx = cls._HEADING_SPEAKER_RE.match(raw_line)
        if m_atx:
            canon = SpeakerAuditor.canonicalizeName(m_atx.group("lbl"))
            repl = norm_lookup.get(canon.lower())
            if repl is not None:
                return f"{m_atx.group('hashes')}{repl}", 1
        return raw_line, 0

    @classmethod
    def _rewriteTurnLine(
        cls, raw_line: str, norm_lookup: Mapping[str, str]
    ) -> Tuple[str, Optional[str], Optional[str]]:
        """Rewrite a single timestamped turn preserving format and spoken text."""
        if SpeakerAuditor._STAGE_ONLY_RE.match(raw_line):
            return raw_line, None, None
        m_turn = cls._PATCH_TURN_RE.match(raw_line)
        if m_turn is None:
            return raw_line, None, None
        bi, bo, pl = (
            m_turn.group("bi_spk"),
            m_turn.group("bo_spk"),
            m_turn.group("pl_spk"),
        )
        raw_spk = bi if bi is not None else (bo if bo is not None else pl)
        canon = SpeakerAuditor.canonicalizeName(raw_spk or "")
        if not canon or canon.lower().startswith(("http", "https")):
            return raw_line, None, None
        repl = norm_lookup.get(canon.lower())
        if repl is None:
            return raw_line, None, None
        pre, post = m_turn.group("pre"), m_turn.group("post")
        if bi is not None:
            rebuilt = f"{pre}**{repl}:**{post}"
        elif bo is not None:
            rebuilt = f"{pre}**{repl}**:{post}"
        else:
            rebuilt = f"{pre}{repl}:{post}"
        return rebuilt, canon, repl

    @classmethod
    def rewriteTranscriptMarkdown(
        cls, markdown_text: str, speaker_map: Mapping[str, str]
    ) -> Tuple[str, Dict[str, Any]]:
        """Rewrite mapped speaker headers and turns preserving timestamps/text."""
        src = str(markdown_text or "")
        norm_lookup = cls._normalizeMapLookup(speaker_map)
        if not src or not norm_lookup:
            return src, {
                "changed": False,
                "turn_replacements": 0,
                "header_replacements": 0,
                "per_label_counts": {},
            }
        has_trailing_nl = src.endswith("\n")
        out_lines: List[str] = []
        in_fence = False
        fence_tok = ""
        in_header = True
        turn_repls = 0
        hdr_repls = 0
        per_label: Dict[str, int] = {}

        for line in src.splitlines():
            m_fence = SpeakerAuditor._FENCE_RE.match(line)
            if m_fence:
                tok = m_fence.group(1)[:3]
                if not in_fence:
                    in_fence, fence_tok = True, tok
                elif tok == fence_tok:
                    in_fence, fence_tok = False, ""
                out_lines.append(line)
                continue
            if in_fence:
                out_lines.append(line)
                continue
            new_line, old_lbl, _ = cls._rewriteTurnLine(line, norm_lookup)
            if old_lbl is not None:
                in_header = False
                turn_repls += 1
                per_label[old_lbl] = per_label.get(old_lbl, 0) + 1
                out_lines.append(new_line)
                continue
            if line.lstrip().startswith("## "):
                in_header = False
            if in_header or line.lstrip().startswith("#"):
                h_line, h_cnt = cls._rewriteHeaderSpeakerLine(line, norm_lookup)
                if h_cnt > 0:
                    hdr_repls += h_cnt
                    out_lines.append(h_line)
                    continue
            out_lines.append(line)

        if turn_repls == 0 and hdr_repls == 0:
            return src, {
                "changed": False,
                "turn_replacements": 0,
                "header_replacements": 0,
                "per_label_counts": {},
            }
        rebuilt = "\n".join(out_lines) + ("\n" if has_trailing_nl else "")
        return rebuilt, {
            "changed": rebuilt != src,
            "turn_replacements": turn_repls,
            "header_replacements": hdr_repls,
            "per_label_counts": per_label,
        }

    @classmethod
    def _collectVerifiedSpeakers(cls, markdown_text: str) -> List[str]:
        """Return ordered deduplicated attributed speakers from transcript.md."""
        verified: List[str] = []
        for turn in SpeakerAuditor.parseTranscriptTurns(markdown_text):
            spk = str(turn["speaker"])
            if not turn["is_unknown"] and spk not in verified:
                verified.append(spk)
        return verified

    @classmethod
    def upsertContextSpeakers(
        cls,
        existing_context: str,
        verified_speakers: Sequence[str],
        item_title: str = "",
    ) -> str:
        """Idempotently upsert Verified Speakers bullet into context.md text."""
        deduped: List[str] = []
        for raw in verified_speakers:
            clean = SpeakerAuditor.canonicalizeName(raw)
            if (
                clean
                and not SpeakerAuditor.isUnknownSpeaker(clean)
                and clean not in deduped
            ):
                deduped.append(clean)
        if not deduped:
            return str(existing_context or "")
        bullet = f"- **Verified Speakers:** {', '.join(deduped)}"
        raw_ctx = str(existing_context or "").replace("\r\n", "\n")
        if not raw_ctx.strip():
            safe_title = SpeakerAuditor.canonicalizeName(item_title)
            heading = f"# Context: {safe_title}" if safe_title else "# Context"
            return f"{heading}\n\n{bullet}\n"

        lines = raw_ctx.splitlines()
        for idx, ln in enumerate(lines):
            if cls._VERIFIED_CTX_RE.match(ln):
                lines[idx] = bullet
                return "\n".join(lines).rstrip("\n") + "\n"

        h1_idx = next(
            (i for i, ln in enumerate(lines) if ln.lstrip().startswith("# ")),
            None,
        )
        if h1_idx is None:
            return f"# Context\n\n{bullet}\n\n" + raw_ctx.lstrip("\n").rstrip("\n") + "\n"

        scan = h1_idx + 1
        while scan < len(lines) and not lines[scan].strip():
            scan += 1
        if scan < len(lines) and cls._META_LINE_RE.match(lines[scan].strip()):
            end_meta = scan
            while end_meta < len(lines) and lines[end_meta].strip():
                end_meta += 1
            lines.insert(end_meta, bullet)
        else:
            insert_at = h1_idx + 1
            lines[insert_at:insert_at] = ["", bullet]
        return "\n".join(lines).rstrip("\n") + "\n"

    def patchItem(
        self,
        item_dir: Path,
        speaker_map: Mapping[str, str],
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Atomically patch transcript.md and upsert context.md for item_dir."""
        resolved = Path(item_dir).expanduser().resolve()
        rel_fn = ReadinessAuditor._formatRel
        tr_path = resolved / "transcript.md"
        ctx_path = resolved / "context.md"
        if not tr_path.is_file() or tr_path.is_symlink():
            return {
                "item_name": resolved.name,
                "item_dir_rel": rel_fn(self.paths.projects_root, resolved),
                "changed": False,
                "turn_replacements": 0,
                "header_replacements": 0,
                "per_label_counts": {},
                "verified_speakers": [],
                "remaining_unknown_speakers": [],
                "outputs": [],
            }

        orig_tr = tr_path.read_text(encoding="utf-8", errors="replace")
        new_tr, stats = self.rewriteTranscriptMarkdown(orig_tr, speaker_map)
        verified = self._collectVerifiedSpeakers(new_tr)
        remaining = [
            str(t["speaker"])
            for t in SpeakerAuditor.parseTranscriptTurns(new_tr)
            if t["is_unknown"]
        ]
        rem_unique = list(dict.fromkeys(remaining))

        outputs: List[str] = []
        writer = workspace.AtomicFileWriter
        if stats["changed"]:
            tr_rel = rel_fn(self.paths.projects_root, tr_path)
            outputs.append(tr_rel)
            if not dry_run:
                writer.write_text_atomic(tr_path, new_tr)
            orig_ctx = (
                ctx_path.read_text(encoding="utf-8", errors="replace")
                if ctx_path.is_file()
                else ""
            )
            new_ctx = self.upsertContextSpeakers(
                orig_ctx, verified, item_title=resolved.name
            )
            if new_ctx != orig_ctx:
                ctx_rel = rel_fn(self.paths.projects_root, ctx_path)
                outputs.append(ctx_rel)
                if not dry_run:
                    writer.write_text_atomic(ctx_path, new_ctx)

        return {
            "item_name": resolved.name,
            "item_dir_rel": rel_fn(self.paths.projects_root, resolved),
            "changed": bool(outputs),
            "turn_replacements": stats["turn_replacements"],
            "header_replacements": stats["header_replacements"],
            "per_label_counts": stats["per_label_counts"],
            "verified_speakers": verified,
            "remaining_unknown_speakers": rem_unique,
            "outputs": outputs,
        }

    def applyMappings(
        self,
        parsed_maps: Mapping[str, Mapping[str, str]],
        project_name: str = SpeakerAuditor.DEFAULT_PROJECT,
        collections: Optional[Sequence[str]] = None,
        audiox_root: Optional[Path] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Apply deterministic --map rules across scoped collections."""
        eff_cols = (
            ReadinessAuditor.normalizeCollections(collections)
            if collections
            else SpeakerAuditor.DEFAULT_COLLECTIONS
        )
        ax_root = (
            Path(audiox_root).expanduser().resolve()
            if audiox_root is not None
            else self.paths.defaultAudioxRoot(project_name)
        )
        patched_items: List[Dict[str, Any]] = []
        outputs: List[str] = []
        total_turns = 0

        for col_dir in ReadinessAuditor.resolveCollectionDirs(
            ax_root, eff_cols
        ):
            for child in sorted(col_dir.iterdir(), key=lambda p: p.name):
                if (
                    not child.is_dir()
                    or child.name.startswith((".", "_"))
                    or child.name in ReadinessAuditor.SKIP_DIRS
                ):
                    continue
                if not (child / "transcript.md").is_file():
                    continue
                item_map = self.resolveItemMappings(child.name, parsed_maps)
                if not item_map:
                    continue
                res = self.patchItem(child, item_map, dry_run=dry_run)
                if res["changed"]:
                    patched_items.append(res)
                    total_turns += int(res["turn_replacements"])
                    outputs.extend(res["outputs"])

        return {
            "project": project_name,
            "collections": list(eff_cols),
            "dry_run": dry_run,
            "patched_item_count": len(patched_items),
            "total_turn_replacements": total_turns,
            "items": patched_items,
            "outputs": list(dict.fromkeys(outputs)),
        }

    def applyTriage(
        self,
        project_name: str = SpeakerAuditor.DEFAULT_PROJECT,
        collections: Optional[Sequence[str]] = None,
        audiox_root: Optional[Path] = None,
        map_file: Optional[str | Path] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Apply confirmed resolutions from speaker_resolutions.json or map_file."""
        from .SpeakerTriage import SpeakerTriage  # noqa: PLC0415

        triage = SpeakerTriage(
            paths=self.paths, auditor=self.auditor, patcher=self
        )
        return triage.applyTriage(
            project_name=project_name,
            collections=collections,
            audiox_root=audiox_root,
            map_file=map_file,
            dry_run=dry_run,
        )

    def runInteractive(
        self,
        project_name: str = SpeakerAuditor.DEFAULT_PROJECT,
        collections: Optional[Sequence[str]] = None,
        audiox_root: Optional[Path] = None,
        input_fn: Callable[[str], str] = input,
        out_stream: Any = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Interactively resolve unknown speakers across flagged meetings."""
        return SpeakerInteractivePrompt.runInteractive(
            self,
            project_name=project_name,
            collections=collections,
            audiox_root=audiox_root,
            input_fn=input_fn,
            out_stream=out_stream,
            dry_run=dry_run,
        )

    def evaluateWaveGate(
        self,
        project_name: str = SpeakerAuditor.DEFAULT_PROJECT,
        collections: Optional[Sequence[str]] = None,
        queued_items: Optional[Sequence[str]] = None,
        allow_unknown: bool = False,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Evaluate unknown-speaker warning or synthesis wave blocking gate."""
        report = self.auditor.auditCollections(
            project_name=project_name, collections=collections
        )
        flagged = list(report.get("flagged_items") or ())
        if queued_items is not None:
            q_set = {Path(str(x)).name for x in queued_items if str(x).strip()}
            flagged = [f for f in flagged if f["item_name"] in q_set]
        unk_turns = sum(int(f["unknown_turn_count"]) for f in flagged)
        unk_labels = sum(int(f["unknown_speaker_count"]) for f in flagged)
        blocked = bool(flagged and not dry_run and not allow_unknown)
        msg = ""
        if flagged:
            tag = (
                "[AUDIOX-SPEAKERS GATE BLOCKED]"
                if blocked
                else "[AUDIOX-SPEAKERS WARNING]"
            )
            names = ", ".join(f["item_name"] for f in flagged[:5])
            extra = (
                f" (+{len(flagged) - 5} more)" if len(flagged) > 5 else ""
            )
            remedy = (
                "Run 'make -C hcip meetings-sanitize-speakers' or pass "
                "--allow-unknown-speakers."
            )
            msg = (
                f"{tag} {len(flagged)} item(s) carry {unk_labels} unresolved "
                f"unknown label(s) across {unk_turns} turn(s): "
                f"{names}{extra}. {remedy}"
            )
        return {
            "has_unknowns": bool(flagged),
            "blocked": blocked,
            "flagged_count": len(flagged),
            "unknown_label_count": unk_labels,
            "unknown_turn_count": unk_turns,
            "flagged_items": flagged,
            "message": msg,
        }

    @staticmethod
    def _defaultHttpPostJson(
        url: str, payload: Mapping[str, Any], headers: Mapping[str, str]
    ) -> Dict[str, Any]:
        """Delegate JSON POST transport to BridgeWaveClient.postJson."""
        return BridgeWaveClient.postJson(url, payload, headers)

    @classmethod
    def stageWaveToBridge(
        cls,
        projects_root: Path,
        wave: Mapping[str, Any],
        bridge_url: str = DEFAULT_BRIDGE_URL,
        http_post_fn: Optional[Callable[..., Dict[str, Any]]] = None,
        mode: str = "stage",
        target_selector: str = "new",
    ) -> Dict[str, Any]:
        """Stage a synthesis or transcription wave onto /composer-queue."""
        return BridgeWaveClient.stageWave(
            projects_root,
            wave,
            bridge_url=bridge_url,
            http_post_fn=http_post_fn,
            mode=mode,
            target_selector=target_selector,
        )

    # Compatibility alias for parseMapSpecs until CLEAN-SHIMS.
    parse_map_specs = parseMapSpecs
    # Compatibility alias for resolveItemMappings until CLEAN-SHIMS.
    resolve_item_mappings = resolveItemMappings
    # Compatibility alias for rewriteTranscriptMarkdown until CLEAN-SHIMS.
    rewrite_transcript_markdown = rewriteTranscriptMarkdown
    # Compatibility alias for upsertContextSpeakers until CLEAN-SHIMS.
    upsert_context_speakers = upsertContextSpeakers
    # Compatibility alias for patchItem until CLEAN-SHIMS.
    patch_item = patchItem
    # Compatibility alias for applyMappings until CLEAN-SHIMS.
    apply_mappings = applyMappings
    # Compatibility alias for runInteractive until CLEAN-SHIMS.
    run_interactive = runInteractive
    # Compatibility alias for evaluateWaveGate until CLEAN-SHIMS.
    evaluate_wave_gate = evaluateWaveGate
    # Compatibility alias for stageWaveToBridge until CLEAN-SHIMS.
    stage_wave_to_bridge = stageWaveToBridge
