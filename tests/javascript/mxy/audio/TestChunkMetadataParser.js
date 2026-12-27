import test from "node:test";
import assert from "node:assert/strict";
import { AudioxConfig } from "../../../../lib/javascript/mxy/audio/AudioxConfig.js";
import { ChunkMetadataParser } from "../../../../lib/javascript/mxy/audio/ChunkMetadataParser.js";

test("test_splitSynthesisIntoSections_markers", () => {
  const B5 = AudioxConfig.MARKERS.B5_FENCE;
  const anaText = "# Forensic Fact & Quantitative Digest\n\n" + "A".repeat(260);
  const sumText = "# HCIP Executive Human Brief\n\n" + "S".repeat(160);
  const detText = "# HCIP Contextual Intelligence, Q&A & Action Dossier (v12)\n\n" + "D".repeat(240);

  const rawFiveFile = [
    `${B5}text`,
    "[FILE:20261129-1842-Bros/analysis.md]",
    anaText,
    "[/FILE:20261129-1842-Bros/analysis.md]",
    "[FILE:20261129-1842-Bros/summary.md]",
    sumText,
    "[/FILE:20261129-1842-Bros/summary.md]",
    "[FILE:20261129-1842-Bros/details.md]",
    detText,
    "[/FILE:20261129-1842-Bros/details.md]",
    "[Turn1Pad: 112233-445566]",
    "[PackEof: DEADBEEF]",
    "[Canary: SYNTHESIS_INTACT]",
    `${B5}`,
  ].join("\n");

  const splitFive = ChunkMetadataParser.splitSynthesisIntoSections(rawFiveFile);
  assert.equal(splitFive.hasAnalysis, true);
  assert.equal(splitFive.hasBothSections, true);
  assert.ok(splitFive.analysis.startsWith("# Forensic Fact"));
  assert.ok(splitFive.summary.startsWith("# HCIP Executive Human Brief"));
  assert.ok(splitFive.details.startsWith("# HCIP Contextual Intelligence"));

  const unwrapped = ChunkMetadataParser.extractOuterMarkdownBlock(
    `${B5}text\n${anaText}\n${AudioxConfig.MARKERS.DETAILS_SPLIT}\n${detText}\n[Turn1Pad: 112233-445566]\n${B5}`
  );
  assert.ok(!unwrapped.includes("Turn1Pad"));
  const splitDet = ChunkMetadataParser.splitSynthesisIntoSections(unwrapped);
  assert.equal(splitDet.hasBothSections, true);
  assert.equal(splitDet.summary, anaText);
  assert.equal(splitDet.details, detText);

  const nonSplit = ChunkMetadataParser.splitSynthesisIntoSections(
    "[" + "60:05] **Stephen:** Bye for now!"
  );
  assert.equal(nonSplit.hasBothSections, false);
  assert.equal(nonSplit.details, "");

  const verbatimDoc = "# Verbatim Master Transcript - 20261113\n[" + "00:05] Opening line.";
  const fused = ChunkMetadataParser.prependItemContextToDocument(
    "Recording began 10 minutes after introductions.",
    verbatimDoc
  );
  assert.ok(fused.includes(AudioxConfig.MARKERS.ITEM_CONTEXT_START));
  assert.equal(
    ChunkMetadataParser.extractVerbatimTranscriptFromConversation(fused),
    verbatimDoc
  );

  const regularFiveConv = [
    sumText,
    "---",
    detText,
    "---",
    anaText,
    "---",
    "# Podcast Episode 305\n\n[" + "00:00:07] Speaker line one.",
  ].join("\n\n");
  assert.equal(
    ChunkMetadataParser.extractVerbatimTranscriptFromConversation(regularFiveConv),
    "# Podcast Episode 305\n\n[" + "00:00:07] Speaker line one."
  );
});

test("test_evaluateCleanEligibility_fivefile", () => {
  const chunk = ChunkMetadataParser.parseChunkFilename(
    "part01_of_02_00h00m00s_to_00h30m00s.m4a",
    "20261122-1449-Family"
  );
  assert.equal(
    ChunkMetadataParser.validateChunkTranscriptOutput(
      "I'm sorry, I cannot access or listen to the attached audio file. Please upload it again.",
      "",
      chunk
    ).valid,
    false
  );
  assert.equal(
    ChunkMetadataParser.validateChunkTranscriptOutput(
      "Plain paragraph over sixty characters with zero timestamps anywhere in the body text.",
      "",
      chunk
    ).reason,
    "missing_timestamps"
  );

  assert.equal(ChunkMetadataParser.isProtectedFilename("analysis.md"), true);
  assert.equal(ChunkMetadataParser.isProtectedFilename("summary.md"), true);
  assert.equal(ChunkMetadataParser.isProtectedFilename("details.md"), true);
  assert.equal(ChunkMetadataParser.isProtectedFilename("details-moonshots-202611.md"), true);
  assert.equal(ChunkMetadataParser.isProtectedFilename("conversation.md"), true);
  assert.equal(ChunkMetadataParser.isProtectedFilename("conversation.html"), true);

  const fiveFileEligible = ChunkMetadataParser.evaluateCleanEligibility({
    "original.m4a": 50000,
    "part01_of_01_00h00m00s_to_00h20m00s.m4a": 25000,
    "part01_of_01_00h00m00s_to_00h20m00s.md": 1200,
    "context.md": 180,
    "transcript.md": 1200,
    "analysis.md": 15400,
    "summary.md": 140,
    "details.md": 420,
    "conversation.md": 17200,
    "analysis_pack_01.md": 16000,
  });
  assert.equal(fiveFileEligible.eligible, true);
  assert.deepEqual(fiveFileEligible.removableFiles, [
    "analysis_pack_01.md",
    "part01_of_01_00h00m00s_to_00h20m00s.m4a",
    "part01_of_01_00h00m00s_to_00h20m00s.md",
  ]);
});

test("test_normalizeChunkTranscriptTimestamps", () => {
  const c1 = ChunkMetadataParser.parseChunkFilename(
    "part01_of_03_00h00m00s_to_00h30m00s.m4a",
    "20261124-1407-Stringam-Stephen"
  );
  const c2 = ChunkMetadataParser.parseChunkFilename(
    "part02_of_03_00h30m00s_to_01h00m00s.m4a",
    "20261124-1407-Stringam-Stephen"
  );
  const c3 = ChunkMetadataParser.parseChunkFilename(
    "part03_of_03_01h00m00s_to_01h01m25s.m4a",
    "20261124-1407-Stringam-Stephen"
  );
  const chunks = [c1, c2, c3];

  const driftedPart1 = [
    "[" + "00:00] **Wade Holst:** Hello Stephen.",
    "[" + "17:06] **Stephen:** Halfway mark.",
    "[" + "34:12] **Wade Holst:** End of part 1.",
  ].join("\n");
  const rescaled1 = ChunkMetadataParser.normalizeChunkTranscriptTimestamps(driftedPart1, c1);
  assert.equal(rescaled1.shifted, false);
  assert.equal(rescaled1.scaled, true);
  assert.equal(rescaled1.originalMaxMMSS, "[" + "34:12]");
  assert.ok(rescaled1.text.includes("[" + "15:00] **Stephen:** Halfway mark."));
  assert.ok(rescaled1.text.includes("[" + "30:00] **Wade Holst:** End of part 1."));

  const driftedRelPart2 = [
    "[" + "00:00] **Stephen:** Resuming.",
    "[" + "34:12] **Wade Holst:** End of part 2.",
  ].join("\n");
  const normDrifted2 = ChunkMetadataParser.normalizeChunkTranscriptTimestamps(driftedRelPart2, c2);
  assert.equal(normDrifted2.shifted, true);
  assert.equal(normDrifted2.scaled, true);
  assert.ok(normDrifted2.text.includes("[" + "30:00] **Stephen:** Resuming."));

  const relPart3 =
    "[" + "00:04] **Wade Holst:** Thanks Stephen.\n[" + "01:12] **Stephen:** Talk soon!";
  const norm3 = ChunkMetadataParser.normalizeChunkTranscriptTimestamps(relPart3, c3);
  assert.equal(norm3.shifted, true);
  assert.equal(norm3.offsetSecs, 3600);
  assert.equal(
    ChunkMetadataParser.inferChunkPartIndexFromTranscript(
      relPart3,
      chunks,
      `${relPart3}\n[Canary: PART_03_INTACT]`
    ),
    3
  );
  assert.equal(
    ChunkMetadataParser.isNoFurtherSpeechNotice(
      "There is no further audible speech in the recording."
    ),
    true
  );
});
