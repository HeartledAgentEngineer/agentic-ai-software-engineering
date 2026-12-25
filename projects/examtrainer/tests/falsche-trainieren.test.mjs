import test from "node:test";
import assert from "node:assert/strict";
import { selectWrongFromRecentRuns } from "../src/domain/session.js";
import { createInitialState } from "../src/domain/storage.js";
import { renderApp } from "../src/ui/render.js";

const lauf = (modus, abgeschlossenAm, anzahlFragen = 50) => ({ modus, abgeschlossenAm, anzahlFragen });
const stand = (letzterStatus, zuletztGeuebtAm, extra = {}) => ({ versuche: 1, letzterStatus, zuletztGeuebtAm, ...extra });
const fragen = ["alt", "sim", "lern", "teil", "gut", "gesperrt", "neu"].map((id) => ({ id }));

const profil = () => ({
  simulationRuns: [lauf("simulation", "2026-12-19T15:00:00.000Z", 56)],
  learningRuns: [
    lauf("lernmodus", "2026-12-01T10:00:00.000Z"),
    lauf("lernmodus", "2026-12-19T16:00:00.000Z"),
    lauf("lernmodus", "2026-12-21T16:00:00.000Z", 56)
  ],
  questionHistory: {
    alt: stand("falsch", "2026-12-01T10:00:00.000Z"),
    sim: stand("falsch", "2026-12-19T15:00:00.000Z"),
    lern: stand("falsch", "2026-12-21T16:00:00.000Z"),
    teil: stand("teilweise", "2026-12-19T16:00:00.000Z"),
    gut: stand("richtig", "2026-12-21T16:00:00.000Z"),
    gesperrt: stand("falsch", "2026-12-21T16:00:00.000Z", { gemeldetGesperrt: true })
  }
});
const ids = (p) => selectWrongFromRecentRuns(fragen, p).map((q) => q.id);

test("Falsche und teilweise richtige Fragen der letzten drei Durchläufe, neueste zuerst", () => {
  assert.deepEqual(ids(profil()), ["lern", "teil", "sim"]);
});

test("Schwächen-Läufe und kurze Übungen verschieben das Fenster nicht", () => {
  const p = profil();
  p.learningRuns.push(lauf("schwaechen", "2026-12-22T10:00:00.000Z", 44), lauf("lernmodus", "2026-12-22T11:00:00.000Z", 5));
  assert.deepEqual(ids(p), ["lern", "teil", "sim"]);
});

test("Im Training richtig beantwortet fällt heraus, weiter falsch bleibt", () => {
  const p = profil();
  p.questionHistory.lern = stand("richtig", "2026-12-22T10:00:00.000Z");
  p.questionHistory.sim = stand("falsch", "2026-12-22T10:00:00.000Z");
  assert.deepEqual(ids(p), ["sim", "teil"]);
});

test("Ohne Durchläufe bleibt die Liste leer", () => {
  assert.deepEqual(selectWrongFromRecentRuns(fragen, { questionHistory: profil().questionHistory }), []);
  assert.deepEqual(selectWrongFromRecentRuns(fragen, undefined), []);
});

test("Die Karte Schwächen-Training hat genau einen Knopf mit der Anzahl offener Fragen (#335)", () => {
  const state = createInitialState();
  const html = (wrongQuestions) => renderApp({
    state, view: "home", session: null, allQuestions: [], reviewQuestions: [], activeQuestions: [],
    availablePacks: [], weakQuestions: [{ id: "x" }], wrongQuestions, caseStudiesMap: {}, lastSummary: null, ui: {}
  });
  const karte = (h) => h.split("<h3>Schwächen-Training</h3>")[1].split("</article>")[0];
  const offen = karte(html([{ id: "a" }, { id: "b" }]));
  assert.equal(offen.match(/<button/g).length, 1);
  assert.match(offen, /data-action="start-wrong"/);
  assert.match(offen, /2 offene Fragen/);
  assert.doesNotMatch(offen, /Ähnliche neue|disabled/);
  assert.match(karte(html([])), /disabled/);
});
