import test from "node:test";
import assert from "node:assert/strict";
import { AudioxConfig } from "../../../../lib/javascript/mxy/audio/AudioxConfig.js";
import { ChunkMetadataParser } from "../../../../lib/javascript/mxy/audio/ChunkMetadataParser.js";
import { TranscriptionSessionTracker } from "../../../../lib/javascript/mxy/audio/TranscriptionSessionTracker.js";

test("test_flow_sessionReuse", async () => {
  const navCalls = [];
  const verifyCalls = [];

  const tracker = new TranscriptionSessionTracker({
    coordinator: {
      async navigateFreshChat(_tabId, _url, stepId) {
        navCalls.push(stepId);
      },
      async verifyOrSelectModel(opts) {
        verifyCalls.push(`${opts.stepId}:${opts.desiredModel}`);
        return { verified: true };
      },
    },
  });

  const itemKey = "hcip/meetings/20261124-1407-Stringam-Stephen";
  const c1 = ChunkMetadataParser.parseChunkFilename(
    "part01_of_03_00h00m00s_to_00h30m00s.m4a",
    "20261124-1407-Stringam-Stephen"
  );
  const c2 = ChunkMetadataParser.parseChunkFilename(
    "part02_of_03_00h00m00s_to_01h00m00s.m4a",
    "20261124-1407-Stringam-Stephen"
  );
  const c3 = ChunkMetadataParser.parseChunkFilename(
    "part03_of_03_01h00m00s_to_01h01m15s.m4a",
    "20261124-1407-Stringam-Stephen"
  );
  const tab = { id: 12, url: "https://gemini.google.com/app" };

  assert.equal(tracker.canReuseChatForSynthesis(itemKey, 100000), false);

  await tracker.prepareChunkTurn({
    tab,
    projectId: "hcip",
    collectionId: "meetings",
    itemName: "20261124-1407-Stringam-Stephen",
    currentChunk: c1,
    stepId: "PART_01",
    desiredModel: "Carbon Low",
  });
  tracker.recordTurnUsage(c1, 18000, true);

  await tracker.prepareChunkTurn({
    tab,
    projectId: "hcip",
    collectionId: "meetings",
    itemName: "20261124-1407-Stringam-Stephen",
    currentChunk: c2,
    stepId: "PART_02",
    desiredModel: "Carbon Low",
  });
  tracker.recordTurnUsage(c2, 19000, true);

  assert.deepEqual(navCalls, ["PART_01"]);
  assert.deepEqual(verifyCalls, ["PART_01:Carbon Low"]);
  assert.equal(tracker.canReuseChatForSynthesis(itemKey, 120000), true);
  assert.equal(tracker.canReuseChatForSynthesis(itemKey, 500000), false);

  // Push estimated tokens over MAX_TRANSCRIPTION_CHAT_TOKENS -> rotates cleanly on Part 03
  tracker.state.estimatedTokens = AudioxConfig.CHUNKING.MAX_TRANSCRIPTION_CHAT_TOKENS;
  await tracker.prepareChunkTurn({
    tab,
    projectId: "hcip",
    collectionId: "meetings",
    itemName: "20261124-1407-Stringam-Stephen",
    currentChunk: c3,
    stepId: "PART_03",
    desiredModel: "Carbon Low",
  });

  assert.deepEqual(navCalls, ["PART_01", "PART_03"]);
  assert.deepEqual(verifyCalls, ["PART_01:Carbon Low", "PART_03:Carbon Low"]);
  assert.equal(tracker.state.chatSegment, 2);

  const basePartial = "[" + "00:15] **Wade Holst:** First ten minutes.\n[" + "10:00] **Stephen:** Pausing.";
  const finalizedFromCont = tracker.evaluateChunkTurnOutput({
    currentChunk: c1,
    stepId: "PART_01",
    subPartIdx: 1,
    activeChunkBasePartial: basePartial,
    rawOut: "There is no further audible speech in the recording.\n[Canary: PART_01_INTACT]",
    cleaned: "There is no further audible speech in the recording.",
  });
  assert.equal(finalizedFromCont.action, "complete");
  assert.equal(finalizedFromCont.combinedPart, basePartial);
});
