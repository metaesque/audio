"""Proxy-free loopback HTTP client for staging AudioX waves to Hodo bridge."""

import json
from pathlib import Path
import sys
from typing import Any, Callable, Dict, List, Mapping, Optional
import urllib.error
import urllib.parse
import urllib.request

_LIB_PYTHON = Path(__file__).resolve().parents[3]
_COMMON_LIB = Path(__file__).resolve().parents[6] / "core" / "lib" / "python"
for _p in (_COMMON_LIB, _LIB_PYTHON):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy.audio import chunk  # ChunkPromptRenderer  # noqa: E402


class BridgeWaveClient:
    """Stages AudioX SPRINT waves onto /composer-queue with loopback safety."""

    DEFAULT_BRIDGE_URL: str = "http://127.0.0.1:8766"
    CLIENT_HEADER: str = "X-WMC-Hodo-Client"
    CLIENT_ID: str = "gemclaw-audiox"
    LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")

    @classmethod
    def buildHeaders(cls) -> Dict[str, str]:
        """Build authenticated JSON headers for Hodo /composer-queue POSTs."""
        return {
            "Content-Type": "application/json; charset=utf-8",
            cls.CLIENT_HEADER: cls.CLIENT_ID,
            "X-Hodo-Client": "1",
            "X-GemX-Client": "1",
        }

    @classmethod
    def isLoopbackUrl(cls, url: str) -> bool:
        """Return True when url targets 127.0.0.1, localhost, or IPv6 ::1."""
        host = (urllib.parse.urlsplit(str(url or "").strip()).hostname or "")
        return host.strip("[]").lower() in cls.LOOPBACK_HOSTS

    @classmethod
    def buildOpener(cls, url: str) -> urllib.request.OpenerDirector:
        """Build a proxy-free urllib opener on loopback or default opener."""
        if cls.isLoopbackUrl(url):
            return urllib.request.build_opener(urllib.request.ProxyHandler({}))
        return urllib.request.build_opener()

    @classmethod
    def resolvePackName(cls, wave: Mapping[str, Any]) -> str:
        """Resolve a <=20-char ax_ctx_<slug8>.txt pack name for wave staging."""
        explicit = str(wave.get("pack_name") or "").strip()
        if (
            explicit
            and len(explicit) <= chunk.ChunkPromptRenderer.MAX_CONTEXT_PACK_CHARS
            and explicit.startswith(chunk.ChunkPromptRenderer.CONTEXT_PACK_PREFIX)
            and explicit.endswith(".txt")
        ):
            return explicit
        items = list(wave.get("item_names") or ())
        seed = (
            str(items[0])
            if items
            else str(wave.get("phase") or wave.get("sprint_id") or "context")
        )
        raw_idx = wave.get("wave_index")
        w_num = int(raw_idx) if isinstance(raw_idx, int) and raw_idx > 0 else None
        return chunk.ChunkPromptRenderer.formatContextPackName(
            seed, wave_num=w_num
        )

    @classmethod
    def _decodeHttpError(cls, exc: urllib.error.HTTPError) -> str:
        """Extract concise server error text from an HTTPError JSON/body."""
        raw_text = ""
        try:
            raw_bytes = exc.read() if hasattr(exc, "read") else b""
            raw_text = raw_bytes.decode("utf-8", errors="replace").strip()
        except Exception:
            raw_text = ""
        if raw_text:
            try:
                parsed = json.loads(raw_text)
                if isinstance(parsed, Mapping):
                    for key in ("error", "message", "detail", "reason"):
                        val = parsed.get(key)
                        if isinstance(val, str) and val.strip():
                            return val.strip()
                        if isinstance(val, Mapping) and val:
                            return json.dumps(val, ensure_ascii=False)
                return raw_text
            except ValueError:
                return raw_text
        return str(getattr(exc, "reason", "") or "HTTP error").strip()

    @classmethod
    def postJson(
        cls,
        url: str,
        payload: Mapping[str, Any],
        headers: Optional[Mapping[str, str]] = None,
        timeout: int = 10,
    ) -> Dict[str, Any]:
        """POST JSON payload bypassing loopback proxies and decoding errors."""
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        eff_headers = (
            dict(headers) if headers is not None else cls.buildHeaders()
        )
        req = urllib.request.Request(
            url, data=raw, headers=eff_headers, method="POST"
        )
        opener = cls.buildOpener(url)
        try:
            with opener.open(req, timeout=timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                return json.loads(body) if body.strip() else {"ok": True}
        except urllib.error.HTTPError as exc:
            detail = cls._decodeHttpError(exc)
            raise RuntimeError(
                f"Bridge POST {url} failed with HTTP {exc.code}: {detail}"
            ) from exc

    @classmethod
    def stageWave(
        cls,
        projects_root: Path,
        wave: Mapping[str, Any],
        bridge_url: str = DEFAULT_BRIDGE_URL,
        http_post_fn: Optional[
            Callable[
                [str, Mapping[str, Any], Mapping[str, str]], Dict[str, Any]
            ]
        ] = None,
        mode: str = "stage",
        target_selector: str = "new",
    ) -> Dict[str, Any]:
        """Stage a synthesis or transcription SPRINT wave onto /composer-queue."""
        root = Path(projects_root).expanduser().resolve()
        sprint_rel = str(wave.get("sprint_file_rel") or "").strip()
        manifest_obj = (
            dict(wave["manifest"])
            if isinstance(wave.get("manifest"), Mapping)
            else None
        )
        has_wave_model = "model" in wave
        raw_model = (
            wave.get("model")
            if has_wave_model
            else ((manifest_obj or {}).get("model"))
        )
        eff_model = chunk.ChunkPromptRenderer.normalizeModelOption(
            raw_model, default_model=""
        )
        if sprint_rel and (root / sprint_rel).is_file():
            raw_txt = (root / sprint_rel).read_text(
                encoding="utf-8", errors="replace"
            ).strip()
        elif manifest_obj is not None:
            if not eff_model and has_wave_model:
                manifest_obj.pop("model", None)
                manifest_obj["batches"] = [
                    {k: v for k, v in dict(b).items() if k != "model"}
                    for b in (manifest_obj.get("batches") or ())
                ]
            raw_txt = json.dumps(manifest_obj, indent=2, ensure_ascii=False)
        else:
            raise ValueError("Wave entry lacks sprint_file_rel and manifest.")

        fence = "\x60" * 5
        prompt_body = (
            raw_txt
            if "[SPRINT]" in raw_txt
            else f"{fence}text\n[SPRINT]\n{raw_txt}\n[/SPRINT]\n{fence}"
        )
        files: List[str] = []
        pack_rel = str(wave.get("wave_pack_rel") or "").strip()
        if pack_rel and (root / pack_rel).is_file():
            files.append(pack_rel)
        pack_name = cls.resolvePackName(wave)
        gear = str(
            wave.get("gear") or (manifest_obj or {}).get("gear") or ""
        ).strip().upper()
        endpoint = f"{str(bridge_url).rstrip('/')}/composer-queue"
        payload: Dict[str, Any] = {
            "action": "enqueue",
            "prompt": prompt_body,
            "files": files,
            "pack_name": pack_name,
            "mode": mode,
            "target": target_selector,
            "target_selector": target_selector,
            "focus_browser": True,
            "source_label": "audiox-stage-next",
        }
        if gear:
            payload["gear"] = gear
        if eff_model:
            payload["model"] = eff_model
        headers = cls.buildHeaders()
        poster = http_post_fn or cls.postJson
        resp = poster(endpoint, payload, headers)
        return {
            "ok": bool(resp.get("ok", True)),
            "endpoint": endpoint,
            "sprint_id": str(wave.get("sprint_id") or ""),
            "pack_name": pack_name,
            "model": eff_model,
            "sprint_file_rel": sprint_rel,
            "files": files,
            "response": resp,
        }

    # Compatibility alias for buildHeaders until CLEAN-SHIMS.
    build_headers = buildHeaders
    # Compatibility alias for isLoopbackUrl until CLEAN-SHIMS.
    is_loopback_url = isLoopbackUrl
    # Compatibility alias for buildOpener until CLEAN-SHIMS.
    build_opener = buildOpener
    # Compatibility alias for resolvePackName until CLEAN-SHIMS.
    resolve_pack_name = resolvePackName
    # Compatibility alias for postJson until CLEAN-SHIMS.
    post_json = postJson
    # Compatibility alias for stageWave until CLEAN-SHIMS.
    stage_wave = stageWave
