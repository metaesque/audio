import test from "node:test";
import assert from "node:assert/strict";
import { RecordsJsonlSanitizer } from "../../../../lib/javascript/mxy/audio/RecordsJsonlSanitizer.js";
import { SynthesisPromptCatalog } from "../../../../lib/javascript/mxy/audio/SynthesisPromptCatalog.js";

test("test_buildPromptSchemaInstructions", () => {
  assert.deepEqual(RecordsJsonlSanitizer.RECORD_KINDS, [
    "FACT",
    "QUOTE",
    "PERSON",
    "DEPENDENCY",
    "QA",
    "ISSUE",
    "TICKLER",
    "MEM",
    "STORY",
  ]);
  assert.deepEqual(RecordsJsonlSanitizer.PRIVACY_TIERS, ["public", "trusted", "private"]);
  assert.equal(RecordsJsonlSanitizer.CANONICAL_TOPIC_SLUGS.length, 24);
  assert.equal(RecordsJsonlSanitizer.CANONICAL_TOPIC_SLUGS.includes("other"), false);

  const layerAPrompt = RecordsJsonlSanitizer.buildPromptSchemaInstructions({ layer: "A" });
  const layerBPrompt = RecordsJsonlSanitizer.buildPromptSchemaInstructions({
    layer: "B",
    verInt: 12,
  });
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(layerAPrompt), false);
  assert.equal(SynthesisPromptCatalog.hasInlineBackticks(layerBPrompt), false);
  assert.equal(layerAPrompt.includes("9-Kind MECE Stream"), true);
  assert.equal(layerAPrompt.includes("Topics (unclassified.X"), true);
  assert.equal(layerAPrompt.includes("metaclaw_tooling"), true);
  assert.equal(layerAPrompt.includes("MEM"), true);
  assert.equal(layerAPrompt.includes("STORY"), true);
  assert.equal(layerAPrompt.includes("public | trusted | private"), true);
  assert.equal(layerBPrompt.includes("HCIP v12-reconciled"), true);
});

test("test_normalizePersonRecord_tiers", () => {
  const recPublic = RecordsJsonlSanitizer.sanitizeSingleRecord({
    kind: "PERSON",
    person: "Paige Holst",
    vis: "public",
    basis: "direct",
    skills_and_domain: "Agronomy & Pollination",
    mental_model_and_framing: "Long-horizon farm stewardship",
    communication_and_style: "Direct and structured",
    motivators_and_sensitivities: "Clear role boundaries",
    open_asks: "Confirm pollination window",
  });
  assert.equal(recPublic.person, "paige_holst");
  assert.equal(recPublic.vis, "public");
  assert.equal(recPublic.basis, "direct");
  assert.equal(recPublic.skills, "Agronomy & Pollination");
  assert.equal(recPublic.frame, "Long-horizon farm stewardship");
  assert.equal(recPublic.style, "Direct and structured");
  assert.equal(recPublic.triggers, "Clear role boundaries");
  assert.deepEqual(recPublic.open_asks, ["Confirm pollination window"]);

  const recTrustedReported = RecordsJsonlSanitizer.sanitizeSingleRecord({
    kind: "PERSON",
    person: "Local Contractor",
    privacy_tier: "cofounder",
    basis: "hearsay",
    reported_by: "Todd Holst",
    skills: "",
    detail: "Prefers fixed-bid trenching contracts.",
  });
  assert.equal(recTrustedReported.vis, "trusted");
  assert.equal(recTrustedReported.basis, "reported");
  assert.equal(recTrustedReported.by, "todd_holst");
  assert.equal("skills" in recTrustedReported, false);

  const recPrivateDefaultBy = RecordsJsonlSanitizer.sanitizeSingleRecord({
    kind: "PERSON",
    person: "External Guest",
    vis: "personal_dossier",
    basis: "reported",
    detail: "Voluntary travel schedule note.",
  });
  assert.equal(recPrivateDefaultBy.vis, "private");
  assert.equal(recPrivateDefaultBy.by, "unspecified_speaker");
});

test("test_sanitizeRecordsJsonlBlocks_clean", () => {
  const cur = String.fromCharCode(36);
  const tick = String.fromCharCode(96);
  const badName = "Wade " + "Martin " + "Holst";

  const rawMd = [
    "## 7. Commitments & Quarantine",
    "[RECORDS_JSONL]",
    '{"kind":"FACT","topic":"chp_and_fuel","secondary_topics":["ops_playbook_and_traps","chp_and_fuel","bogus"],"date":"2026-11-28","status":"VERIFIED_FACT","fact":"' +
      badName +
      " stripped CA" +
      cur +
      "609,000 HST on " +
      tick +
      "SO259387" +
      tick +
      " vs " +
      cur +
      '215,000 pond.","source":"Dinner @ 68:36"}',
    "{BROKEN JSON LINE THAT MUST NOT CRASH ADJACENT RECORDS",
    '{"kind":"QUOTE","quote_id":"quote.layfield-p22415","subkind":"VENDOR_QUOTE","counterparty":"Layfield","topic":"water_ro_and_pond","bom_ids":["6.4A"],"amount":"241878","currency":"CAD","qualifiers":"excl. GST turnkey","lead_time":"6-10 wks","disposition":"ACTIVE_CANDIDATE","source":"P22415"}',
    '{"kind":"QA","qa_id":"qa.sprint-latency","p_ref":"P8.1","topic":"metaclaw_tooling","question":"Why do sprints take 25 minutes?","answer_summary":"Cold tab + per-batch test/repair overhead.","resolution_status":"ANSWERED_AND_PERSISTED","source":"@chat:cc @ T8"}',
    '{"kind":"ISSUE","issue_id":"bug.gemx.list-strip","subkind":"BUG","project":"chatx","topic":"metaclaw_tooling","date":"2026-12-01","summary":"Quill list markers stripped on send.","acceptance_check":"Ordered and bulleted DOM nodes survive WMC-KV stamp.","disposition":"FIXED_ON_DISK","target_files":["chatx/lib/javascript/mxy/chatx/ComposerDomStamper.js"],"source":"@chat:cc @ T2"}',
    '{"kind":"MEM","scope":"user","category":"notation","slug":"Meta(X)-Abstraction","summary":"Parameterized Meta(X)<Y> domain framework.","details":"Unifies concrete tools under ' +
      tick +
      "Meta(X)" +
      tick +
      '.","privacy_tier":"trusted","date":"2026-12-02","source":"Dinner @ 14:20"}',
    '{"kind":"STORY","scope":"user","category":"biography","story_slug":"Myrias-Parallel-Era","summary":"Early parallel computing lessons at Myrias.","details":"Shaped distributed systems instincts.","vis":"public","recorded_at":"2026-12-02","source_ref":"Dinner @ 22:10"}',
    '{"kind":"MEM","scope":"user","category":"biography","slug":"bad_rumor","summary":"Rumor [DO-NOT-INGEST-PERSONAL-OR-THIRD-PARTY]","details":"Quarantined"}',
    '{"kind":"PERSON","person":"Someone","detail":"Medical rumor DO_NOT_INGEST","source":"Dinner @ 10:00"}',
    '{"kind":"FACT","topic":"other","date":"2026-11-28","status":"OPEN_HYPOTHESIS","fact":"Bare other fallback test.","source":"Dinner @ 70:00"}',
    '{"kind":"TICKLER","tickler_id":"tickler.abca-audit","topic":"minute_books_and_abca","due":"2028-05-01","action":"Waive audit.","source":"Playbook"}',
    "[/RECORDS_JSONL]",
  ].join("\n");

  const cleaned = RecordsJsonlSanitizer.sanitizeSummaryMarkdown(rawMd);
  assert.equal(cleaned.includes(tick), false);
  assert.equal(cleaned.includes(cur), false);
  assert.equal(cleaned.includes("DO-NOT-INGEST"), false);
  assert.equal(cleaned.includes("DO_NOT_INGEST"), false);

  const match = cleaned.match(/\[RECORDS_JSONL\]\n([\s\S]*?)\n\[\/RECORDS_JSONL\]/);
  assert.ok(match);
  const recs = match[1].trim().split("\n").map((l) => JSON.parse(l));
  assert.equal(recs.length, 8);
  assert.equal(recs[0].kind, "FACT");
  assert.ok(
    recs[0].fact.includes("Wade Holst stripped 609,000 CAD HST on SO259387 vs 215,000 USD pond.")
  );
  assert.equal(recs[1].kind, "QUOTE");
  assert.equal(recs[2].kind, "QA");
  assert.equal(recs[3].kind, "ISSUE");
  assert.equal(recs[4].kind, "MEM");
  assert.equal(recs[4].slug, "meta_x_abstraction");
  assert.equal(recs[4].privacy_tier, "trusted");
  assert.equal(recs[4].recorded_at, "2026-12-02");
  assert.equal(recs[4].source_ref, "Dinner @ 14:20");
  assert.equal(recs[5].kind, "STORY");
  assert.equal(recs[5].story_slug, "myrias_parallel_era");
  assert.equal(recs[5].privacy_tier, "public");
  assert.equal(recs[6].topic, "unclassified.unspecified");
  assert.equal(recs[7].kind, "TICKLER");
});
