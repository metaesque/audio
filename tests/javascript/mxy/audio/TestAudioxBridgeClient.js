import test from "node:test";
import assert from "node:assert/strict";
import { AudioxBridgeClient } from "../../../../lib/javascript/mxy/audio/AudioxBridgeClient.js";

test("test_flow_bridgeLifecycle", async () => {
  const logs = [];
  let bridgeOnline = false;
  let statusPolls = 0;

  const fakeFetch = async (url) => {
    if (!bridgeOnline) {
      throw new Error("ECONNREFUSED");
    }
    if (url.endsWith("/ping")) {
      return { ok: true, json: async () => ({ ok: true, version: "2.6.0" }) };
    }
    if (url.endsWith("/sync-symlinks")) {
      return { ok: true, json: async () => ({ ok: true, target: "conversation_v11.md" }) };
    }
    if (url.includes("/status?")) {
      statusPolls++;
      const pct = statusPolls === 1 ? 45.0 : 100.0;
      const phase = statusPolls === 1 ? "single_pass_chunking" : "completed";
      return {
        ok: true,
        json: async () => ({
          ok: true,
          progress: {
            job_id: "job_fresh",
            phase,
            percent: pct,
            part_label: "1/2",
            updated_at: 2000.0 + statusPolls,
          },
        }),
      };
    }
    return { ok: false };
  };

  const client = new AudioxBridgeClient({
    baseUrl: "http://127.0.0.1:8765",
    fetchFn: fakeFetch,
    sleepFn: async () => {},
    onProgress: () => {},
    onLog: (m) => logs.push(m),
  });

  await client.syncSymlinks("hcip", "meetings/20261117-MNP");
  await client.syncSymlinks("hcip", "meetings/20261117-Taber");
  const offlineHints = logs.filter((l) => l.includes("make -C audiox serve"));
  assert.equal(offlineHints.length, 1);

  // P1-5 regression guard: offline Force Re-Chunk must ignore stale 100% progress.json
  // until a newly written progress.json >= minUpdatedAtSec arrives!
  let diskPollCount = 0;
  const fakeItemHandle = {
    async getDirectoryHandle() {
      throw new Error("NotFound");
    },
    async getFileHandle(name) {
      assert.equal(name, "progress.json");
      return {
        async getFile() {
          diskPollCount++;
          const payload =
            diskPollCount === 1
              ? { phase: "completed", percent: 100.0, updated_at: 1000.0 }
              : { phase: "completed", percent: 100.0, updated_at: 1550.0 };
          return { text: async () => JSON.stringify(payload) };
        },
      };
    },
  };

  const offlineRes = await client.waitForFfmpegCompletion({
    projectId: "hcip",
    relDirForBridge: "meetings/20261117-MNP",
    itemHandle: fakeItemHandle,
    bridgeOnline: false,
    minUpdatedAtSec: 1500.0,
  });
  assert.equal(diskPollCount, 2, "Must ignore stale progress.json from prior run");
  assert.equal(offlineRes.updated_at, 1550.0);

  // Bridge comes online -> resets streak and syncs symlinks cleanly
  bridgeOnline = true;
  const pingRes = await client.ping(200);
  assert.equal(pingRes.version, "2.6.0");

  await client.syncSymlinks("hcip", "meetings/20261117-MNP");
  assert.ok(logs.some((l) => l.includes("conversation_v11.md")));

  const seenPcts = [];
  const finalProg = await client.waitForFfmpegCompletion({
    projectId: "hcip",
    relDirForBridge: "meetings/20261117-MNP",
    bridgeOnline: true,
    minUpdatedAtSec: 2000.0,
    expectedJobId: "job_fresh",
    onProgress: (_p, pct) => seenPcts.push(pct),
  });
  assert.equal(finalProg.phase, "completed");
  assert.deepEqual(seenPcts, [45.0, 100.0]);
});
