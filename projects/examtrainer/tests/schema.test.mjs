import test from "node:test";
import assert from "node:assert/strict";
import { validateQuestionPack } from "../src/domain/schema.js";
import { AI103_STARTER_PACK, STARTER_PACKS_BY_EXAM } from "../src/data/ai103-starter.js";
import { PROFILES, VALID_FORMS } from "../src/data/profiles.js";
import { createInitialState, importQuestionPackIntoState, getQuestionsForProfile } from "../src/domain/storage.js";

test("AI-103 Starterpaket besteht vollständige Schema-Validierung ohne Fehler", () => {
  const res = validateQuestionPack(AI103_STARTER_PACK);
  assert.equal(res.ok, true, `Unerwartete Fehler: ${res.errors.join(" | ")}`);
  assert.equal(res.errors.length, 0);
  assert.equal(res.acceptedQuestions.length, AI103_STARTER_PACK.fragen.length);
});

test("AI-103 Starterpaket deckt alle 5 offiziellen Bereiche und alle 8 Aufgabenformen ab", () => {
  const domainsInPack = new Set(AI103_STARTER_PACK.fragen.map((q) => q.bereich));
  for (const dom of PROFILES["AI-103"].domains) {
    assert.ok(domainsInPack.has(dom.name), `Bereich fehlt im Starterpaket: ${dom.name}`);
  }

  const formsInPack = new Set(AI103_STARTER_PACK.fragen.map((q) => q.form));
  for (const form of VALID_FORMS) {
    assert.ok(formsInPack.has(form), `Aufgabenform fehlt im Starterpaket: ${form}`);
  }
});

test("Schutzgrenze: Nicht-Microsoft-Quellen, Fremdherkunft und unfreigegebene Fragen werden abgelehnt", () => {
  const badPack = structuredClone(AI103_STARTER_PACK);
  badPack.fragen = [structuredClone(AI103_STARTER_PACK.fragen[0])];
  badPack.fragen[0].id = "ai103-bad-0001";
  badPack.fragen[0].quellen[0].url = "https://example.com/dump";
  badPack.fragen[0].pruefstand.herkunft = "fremdquelle";
  badPack.fragen[0].pruefstand.status = "in_pruefung";

  const res = validateQuestionPack(badPack);
  assert.equal(res.ok, false);
  assert.ok(res.errors.some((e) => e.includes("Microsoft-Learn")));
  assert.ok(res.errors.some((e) => e.includes("eigenformulierung")));
  assert.ok(res.errors.some((e) => e.includes("nicht freigegeben")));
});

test("Fehlerhaftes JSON-Paket lässt bestehenden Zustand und Fragen vollständig unverändert", () => {
  const initial = createInitialState();
  const beforeCount = getQuestionsForProfile(initial, "AI-103", STARTER_PACKS_BY_EXAM).length;

  const badJson = importQuestionPackIntoState(initial, "{ kaputtes json", {
    starterPacksByExam: STARTER_PACKS_BY_EXAM
  });
  assert.equal(badJson.ok, false);
  assert.equal(badJson.state, initial);
  assert.equal(getQuestionsForProfile(badJson.state, "AI-103", STARTER_PACKS_BY_EXAM).length, beforeCount);

  const missingFields = importQuestionPackIntoState(initial, { schemaVersion: "9.9", fragen: [] }, {
    starterPacksByExam: STARTER_PACKS_BY_EXAM
  });
  assert.equal(missingFields.ok, false);
  assert.equal(missingFields.state, initial);
});

test("Doppelte Fragen-IDs werden sicher erkannt (Ablehnen als Standard, optional Überspringen)", () => {
  const initial = createInitialState();
  const dupPack = {
    schemaVersion: "1.0",
    paketId: "ai103-dup-test",
    pruefung: "AI-103",
    erstelltAm: "2026-12-07T14:00:00Z",
    fragen: [structuredClone(AI103_STARTER_PACK.fragen[0])]
  };

  const rejected = importQuestionPackIntoState(initial, dupPack, {
    starterPacksByExam: STARTER_PACKS_BY_EXAM,
    duplicatePolicy: "reject"
  });
  assert.equal(rejected.ok, false);
  assert.ok(rejected.errors.some((e) => e.includes("Duplikat-Schutz")));
  assert.equal(rejected.state, initial);

  const skipped = importQuestionPackIntoState(initial, dupPack, {
    starterPacksByExam: STARTER_PACKS_BY_EXAM,
    duplicatePolicy: "skip"
  });
  assert.equal(skipped.ok, true);
  assert.equal(skipped.importedCount, 0);
  assert.equal(skipped.skippedCount, 1);
});

test("Gültiger Import in AI-200 bleibt strikt isoliert von AI-103", () => {
  const initial = createInitialState();
  const qCopy = structuredClone(AI103_STARTER_PACK.fragen[1]);
  qCopy.id = "ai200-test-0001";
  qCopy.pruefung = "AI-200";
  qCopy.bereich = "Design Enterprise AI Architectures";

  const pack200 = {
    schemaVersion: "1.0",
    paketId: "ai200-pack-01",
    pruefung: "AI-200",
    erstelltAm: "2026-12-07T14:00:00Z",
    bereiche: [{ id: "ai200-arch", name: "Design Enterprise AI Architectures", gewicht: "30–35 %" }],
    fragen: [qCopy]
  };

  const imported = importQuestionPackIntoState(initial, pack200, {
    starterPacksByExam: STARTER_PACKS_BY_EXAM
  });
  assert.equal(imported.ok, true);
  assert.equal(imported.importedCount, 1);
  assert.equal(getQuestionsForProfile(imported.state, "AI-200", STARTER_PACKS_BY_EXAM).length, 1);
  assert.equal(getQuestionsForProfile(imported.state, "AI-300", STARTER_PACKS_BY_EXAM).length, 0);
  assert.equal(
    getQuestionsForProfile(imported.state, "AI-103", STARTER_PACKS_BY_EXAM).length,
    AI103_STARTER_PACK.fragen.length
  );
});

test("Fallstudien-Frage ohne definierte fallstudien im Paket wird abgelehnt", () => {
  const caseQ = structuredClone(AI103_STARTER_PACK.fragen.find((q) => q.form === "fallstudie"));
  caseQ.id = "ai103-case-9999";
  const badPack = {
    schemaVersion: "1.0",
    paketId: "ai103-nocase-01",
    pruefung: "AI-103",
    erstelltAm: "2026-12-07T14:00:00Z",
    fragen: [caseQ]
  };
  const res = validateQuestionPack(badPack);
  assert.equal(res.ok, false);
  assert.ok(res.errors.some((e) => e.includes("Fallstudie")));
});

test("Kennzeichnung: Herkunft „ki-erstellt“ ist Standard, Altwert „eigenformulierung“ wird weiter angenommen", () => {
  assert.ok(AI103_STARTER_PACK.fragen.every((q) => q.pruefstand.herkunft === "ki-erstellt"));
  const altPack = structuredClone(AI103_STARTER_PACK);
  altPack.fragen.forEach((q) => { q.pruefstand.herkunft = "eigenformulierung"; });
  const res = validateQuestionPack(altPack);
  assert.equal(res.ok, true, `Unerwartete Fehler: ${res.errors.join(" | ")}`);
});
