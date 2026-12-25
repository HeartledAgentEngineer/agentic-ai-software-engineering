import test from "node:test";
import assert from "node:assert/strict";
import { createInitialState, computeDomainMastery, getQuestionsForProfile } from "../src/domain/storage.js";
import { enrichAI103 } from "../src/domain/ai103-areas.js";

test("Historie bleibt bei Paketwechsel erhalten und zählt jede ID nur einmal", () => {
  const state = createInitialState();
  const p = state.profiles["AI-103"];
  const q = {id:"x", bereich:"AI-103 Fragenpool", kompetenz:"hermes-pool", paketId:"archiv",
    quellen:[{url:"https://learn.microsoft.com/azure/search/search-query-overview"}]};
  p.disabledPackIds = ["archiv"];
  p.questionHistory.x = {versuche:3,richtig:2};
  const serverPacks = [{meta:{pruefung:"AI-103"},questions:[q]}];
  assert.equal(getQuestionsForProfile(state,"AI-103",{},{serverPacks,respectPortfolio:true}).length,0);
  const all = getQuestionsForProfile(state,"AI-103",{},{serverPacks});
  const d = computeDomainMastery(state,"AI-103",[...all,q]).find(d=>d.id==="info-extraction");
  assert.deepEqual([d.fragenImPool,d.versuche,d.richtig],[1,3,2]);
  assert.equal(q.bereich,"AI-103 Fragenpool");
});

test("Kompetenz korrigiert grobe Paketgruppe und respektiert bestehende Hinweise", () => {
  const q = {bereich:"Sprachmodelle und Agenten", kompetenz:"Diagnostic Logging",
    text:{de:"Diagnoseprotokollierung aktivieren"}, signalwoerter:{en:["logs"]}};
  const out = enrichAI103(q);
  assert.match(out.bereich,/Plan and manage/);
  assert.ok(out.signalwoerter.de.includes("Diagnoseprotokollierung"));
  assert.deepEqual(out.signalwoerter.en,["logs"]);
  assert.equal(q.signalwoerter.de,undefined);
  assert.equal(enrichAI103(out),out);
});

test("Entfernte Frage mit bekannter Historie bleibt ohne erfundene Poolfrage sichtbar", () => {
  const state = createInitialState();
  state.profiles["AI-103"].questionHistory.alt = {versuche:2,richtig:1,bereich:"Suche und Wissensgewinnung"};
  const row = computeDomainMastery(state,"AI-103",[]).at(-1);
  assert.deepEqual([row.fragenImPool,row.geuebteFragen,row.quote],[0,1,50]);
});
