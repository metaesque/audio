/**
 * Localhost HTTP companion bridge client for FFmpeg audio preparation, progress
 * polling (with stale-`progress.json` timestamp/jobId guards), and POSIX symlink
 * syncing (with concise offline user hints) in audiox (v2.6.0).
 */

import { FsHandleStore } from "../core/chromex/FsHandleStore.js";
import { WorkerTimer } from "../core/chromex/WorkerTimer.js";
import { AudioxConfig } from "./AudioxConfig.js";

export class AudioxBridgeClient {
  constructor(opts = {}) {
    this.baseUrl = String(opts.baseUrl || AudioxConfig.NETWORK.BRIDGE_BASE_URL);
    this.fetchFn = opts.fetchFn || globalThis.fetch;
    this.sleepFn = opts.sleepFn || ((ms) => WorkerTimer.sleep(ms));
    this.onLog = typeof opts.onLog === "function" ? opts.onLog : () => {};
    this._loggedOfflineSymlinkHint = false;
  }

  _logOfflineSymlinkHintOnce() {
    if (this._loggedOfflineSymlinkHint) return;
    this._loggedOfflineSymlinkHint = true;
    this.onLog(
      "ℹ️ Bridge offline — skipped conversation.md symlink update (run 'make -C audiox serve' or 'make -C audiox clean-chunks' to sync symlinks)."
    );
  }

  async ping(timeoutMs = AudioxConfig.NETWORK.BRIDGE_PING_TIMEOUT_MS) {
    if (typeof this.fetchFn !== "function") return null;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const resp = await this.fetchFn(`${this.baseUrl}/ping`, {
        signal: controller.signal,
        cache: "no-store",
      });
      if (resp && resp.ok) {
        this._loggedOfflineSymlinkHint = false;
        return await resp.json();
      }
    } catch (_) {
      return null;
    } finally {
      clearTimeout(timer);
    }
    return null;
  }

  async syncSymlinks(projectId, itemRelDir = "") {
    if (typeof this.fetchFn !== "function") {
      this._logOfflineSymlinkHintOnce();
      return null;
    }
    try {
      const body = { project: String(projectId || AudioxConfig.DEFAULTS.PROJECT_ID) };
      if (itemRelDir) {
        body.item_rel_dir = String(itemRelDir);
      }
      const resp = await this.fetchFn(`${this.baseUrl}/sync-symlinks`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (resp && resp.ok) {
        this._loggedOfflineSymlinkHint = false;
        const data = await resp.json();
        if (data && data.ok && data.target) {
          this.onLog(`🔗 Synced symlink conversation.md -> ${data.target}`);
        } else if (
          data &&
          data.ok &&
          typeof data.rollup_links_updated === "number" &&
          data.rollup_links_updated > 0
        ) {
          this.onLog(`🔗 Synced ${data.rollup_links_updated} rollup action symlink(s).`);
        }
        return data;
      }
    } catch (_) {}
    this._logOfflineSymlinkHintOnce();
    return null;
  }

  async prepareAudio({
    projectId,
    relSourcePath,
    chunkMins = AudioxConfig.CHUNKING.DEFAULT_DURATION_MINS,
    overlapSecs = AudioxConfig.CHUNKING.DEFAULT_OVERLAP_SECS,
  }) {
    if (typeof this.fetchFn !== "function") {
      throw new Error("fetch API unavailable for bridge /prepare.");
    }
    const resp = await this.fetchFn(`${this.baseUrl}/prepare`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        project: projectId,
        filepath: relSourcePath,
        chunk_mins: chunkMins,
        overlap_secs: overlapSecs,
      }),
    });
    const data = resp ? await resp.json() : null;
    if (!resp || !resp.ok || !data || !data.ok) {
      throw new Error((data && data.error) || "Bridge /prepare request failed.");
    }
    this._loggedOfflineSymlinkHint = false;
    return data;
  }

  static isFreshProgressPayload(prog, minUpdatedAtSec = 0, expectedJobId = "") {
    if (!prog || typeof prog !== "object") return false;
    const wantedJob = String(expectedJobId || "").trim();
    if (wantedJob && prog.job_id && String(prog.job_id) !== wantedJob) {
      return false;
    }
    const minSec = Number(minUpdatedAtSec) || 0;
    if (minSec > 0) {
      if (typeof prog.updated_at !== "number" || !Number.isFinite(prog.updated_at)) {
        return false;
      }
      if (prog.updated_at < minSec) {
        return false;
      }
    }
    return true;
  }

  async waitForFfmpegCompletion({
    projectId,
    relDirForBridge,
    itemHandle = null,
    bridgeOnline = true,
    minUpdatedAtSec = 0,
    expectedJobId = "",
    pollIntervalMs = AudioxConfig.POLLING.FFMPEG_POLL_INTERVAL_MS,
    maxWaitMs = AudioxConfig.POLLING.FFMPEG_MAX_WAIT_MS,
    isCancelled = () => false,
    onProgress = () => {},
  }) {
    const startPoll = Date.now();
    while (Date.now() - startPoll < maxWaitMs) {
      if (isCancelled()) {
        throw new Error("USER_PAUSED: Paused.");
      }
      await this.sleepFn(pollIntervalMs);

      let prog = null;
      if (bridgeOnline && typeof this.fetchFn === "function") {
        try {
          const statusUrl =
            `${this.baseUrl}/status?project=${encodeURIComponent(projectId)}` +
            `&dir=${encodeURIComponent(relDirForBridge)}`;
          const sResp = await this.fetchFn(statusUrl, { cache: "no-store" });
          if (sResp && sResp.ok) {
            const sData = await sResp.json();
            if (
              sData &&
              sData.ok &&
              AudioxBridgeClient.isFreshProgressPayload(
                sData.progress,
                minUpdatedAtSec,
                expectedJobId
              )
            ) {
              prog = sData.progress;
            }
          }
        } catch (_) {}
      }

      if (!prog && itemHandle) {
        try {
          const rawP = await FsHandleStore.readTextFile(
            itemHandle,
            AudioxConfig.FILES.PROGRESS_JSON
          );
          const diskProg = JSON.parse(rawP);
          if (
            AudioxBridgeClient.isFreshProgressPayload(
              diskProg,
              minUpdatedAtSec,
              expectedJobId
            )
          ) {
            prog = diskProg;
          }
        } catch (_) {}
      }

      if (prog) {
        const pct = typeof prog.percent === "number" ? prog.percent : 0;
        onProgress(prog, pct);
        if (prog.phase === "error") {
          throw new Error(`FFmpeg error: ${prog.error || prog.message}`);
        }
        if (prog.phase === "completed" && pct >= AudioxConfig.CHUNKING.COMPLETE_UI_PCT) {
          return prog;
        }
      }
    }
    throw new Error("Timed out waiting for FFmpeg chunking.");
  }
}
