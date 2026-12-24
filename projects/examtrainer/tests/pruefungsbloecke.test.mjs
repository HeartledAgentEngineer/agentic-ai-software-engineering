import test from "node:test";
import assert from "node:assert/strict";
import { erkenneSerien, waehlePruefungsfragen, getSerienInfo, zufaelligeFragenzahl } from "../src/domain/pruefungsbloecke.js";
import {
  createSession, getSections, getCurrentQuestion, canNavigateTo, navigateTo, recordAnswer,
  confirmSeriesAndAdvance, closeCurrentSection, serializeSession, rehydrateSession
} from "../src/domain/session.js";
import { renderApp } from "../src/ui/render.js";
import { createInitialState } from "../src/domain/storage.js";
import { validateQuestion } from "../src/domain/schema.js";

globalThis.document ??= { getElementById: () => null };
const { ExamTrainerApp } = await import("../src/ui/app.js");

// Erfundene Beispiele, keine Fragen aus lokalen Paketen
const GARTEN = "Hinweis: Nach der Antwort gibt es kein Zurück.\nSie pflegen einen Garten mit vielen trockenen Beeten.\nSie müssen die Beete feucht halten.";
const KUECHE = "Hinweis: Nach der Antwort gibt es kein Zurück.\nEine Küche liefert kalte Suppe an wartende Gäste.\nDie Suppe muss heiß ankommen.";
const jaNein = (id, fall, loesung) => ({
  id, form: "einzel", text: { de: `${fall}\nLösung: ${loesung}\nErfüllt dies das Ziel?` }, frage: { de: "Wähle." },
  optionen: [{ key: "A", de: "Ja", en: "Yes", richtig: false }, { key: "B", de: "Nein", en: "No", richtig: true }]
});
const einzel = (id) => ({
  id, form: "einzel", text: { de: `Eigenständige Frage ${id} mit einem ausreichend langen und eindeutigen Aufgabentext.` }, frage: { de: "Was?" },
  optionen: [{ key: "A", de: "eins", en: "one", richtig: true }, { key: "B", de: "zwei", en: "two", richtig: false }]
});
const fallfrage = (id, cs = "cs-a") => ({ ...einzel(id), fallstudieId: cs });
const ids = (qs) => qs.map((q) => q.id);

const vorrat = () => erkenneSerien([
  einzel("e1"), jaNein("g1", GARTEN, "Sie gießen abends."), fallfrage("c1"), jaNein("k1", KUECHE, "Sie nutzen Wärmeboxen."),
  einzel("e2"), jaNein("g2", GARTEN.replace("vielen trockenen", "vielen, trockenen"), "Sie streuen Kies."), fallfrage("c2"), einzel("e3"),
  jaNein("k2", KUECHE, "Sie kochen früher.")
]);

test("Ja/Nein-Fragen zum gleichen Fall werden als Serie erkannt, andere bleiben unverändert", () => {
  const qs = vorrat();
  const serie = Object.fromEntries(qs.filter((q) => q.form === "serie").map((q) => [q.id, q.serieId]));
  assert.deepEqual(Object.keys(serie), ["g1", "k1", "g2", "k2"]);
  assert.equal(serie.g1, serie.g2);
  assert.equal(serie.k1, serie.k2);
  assert.notEqual(serie.g1, serie.k1);
  const ohneLoesung = { ...jaNein("x", GARTEN, "y"), text: { de: "Ist Wasser nass?" } };
  assert.equal(erkenneSerien([ohneLoesung])[0], ohneLoesung);
});

test("Jede Sitzung stellt die Fälle hintereinander: Einzelfragen, Ja/Nein-Block, Fallstudie", () => {
  const ende = createSession({ modus: "lernmodus", pruefung: "AI-103", questions: vorrat() });
  assert.deepEqual(ids(ende.questions), ["e1", "e2", "e3", "g1", "g2", "k1", "k2", "c1", "c2"]);
  assert.deepEqual(getSections(ende).map((s) => s.typ), ["einzel", "serie", "fallstudie"]);
  assert.deepEqual(getSerienInfo(ende, 5), { fall: 2, faelle: 2, position: 1, anzahl: 2 });
  assert.equal(getSerienInfo(ende, 0), null);
  assert.equal(canNavigateTo({ ...ende, currentIndex: 5 }, 3), true);
  const anfang = createSession({ modus: "simulation", pruefung: "AI-103", questions: vorrat(), caseStudyPosition: "anfang" });
  assert.deepEqual(ids(anfang.questions), ["c1", "c2", "e1", "e2", "e3", "g1", "g2", "k1", "k2"]);
});

test("Simulation: im Ja/Nein-Block kein Zurück, danach direkt in den nächsten Abschnitt", () => {
  let s = createSession({ modus: "simulation", pruefung: "AI-103", questions: vorrat(), durationMinutes: 5 });
  assert.equal(canNavigateTo(s, 3), false);
  s = closeCurrentSection(s).session;
  for (const id of ["g1", "g2", "k1", "k2"]) {
    assert.equal(getCurrentQuestion(s).id, id);
    const index = s.currentIndex;
    s = confirmSeriesAndAdvance(recordAnswer(s, id, "A").session);
    assert.equal(canNavigateTo(s, index), false);
    assert.equal(recordAnswer(s, id, "B").changed, false);
  }
  assert.equal(getCurrentQuestion(s).id, "c1");
  assert.equal(s.reviewMode, false);
  const neu = rehydrateSession(JSON.parse(JSON.stringify(serializeSession(s))), vorrat());
  assert.equal(navigateTo(neu, 6).session.currentIndex, neu.currentIndex);
});

test("Liegt der Ja/Nein-Block am Schluss, folgt nur noch der Abschluss", () => {
  let s = createSession({ modus: "simulation", pruefung: "AI-103", questions: vorrat().filter((q) => ["e1", "g1"].includes(q.id)) });
  s = closeCurrentSection(s).session;
  s = confirmSeriesAndAdvance(recordAnswer(s, "g1", "A").session);
  assert.equal(s.reviewMode, true);
  assert.equal(getSections(s).every((x) => s.closedSections[x.key]), true);
});

const grosserVorrat = () => {
  const qs = Array.from({ length: 80 }, (_, i) => einzel(`e${i}`));
  const rest = vorrat().filter((q) => !q.id.startsWith("e"));
  rest.forEach((q, i) => qs.splice(70 + i, 0, q));
  return [...qs, { ...einzel("e5"), id: "e5-kopie" }, { ...rest.find((q) => q.id === "g2"), id: "g2-kopie" }];
};

test("Begrenzte Simulation enthält Fallstudie und Ja/Nein-Fälle vollständig und nichts doppelt", () => {
  const wahl = waehlePruefungsfragen(grosserVorrat(), 64);
  assert.equal(wahl.length, 64);
  assert.equal(new Set(ids(wahl)).size, 64);
  for (const id of ["c1", "c2", "g1", "g2", "k1", "k2"]) assert.ok(ids(wahl).includes(id), id);
  assert.equal(ids(wahl).some((id) => id.endsWith("-kopie")), false);
});

test("Kleine Simulation nimmt nur ganze Blöcke; ein knapper Vorrat wird trotzdem voll genutzt", () => {
  const klein = ids(waehlePruefungsfragen(grosserVorrat(), 6));
  assert.equal(klein.length, 6);
  for (const [a, b] of [["c1", "c2"], ["g1", "g2"], ["k1", "k2"]]) assert.equal(klein.includes(a), klein.includes(b));
  assert.equal(waehlePruefungsfragen(grosserVorrat(), 500).length, grosserVorrat().length);
  assert.equal(waehlePruefungsfragen(vorrat().filter((q) => q.form === "serie"), 3).length, 3);
});

function seite(session) {
  const state = createInitialState();
  state.activeExam = "AI-103";
  return renderApp({ state, view: "session", session, caseStudiesMap: new Map(), questions: session.questions, allQuestions: session.questions, activeQuestions: session.questions, ui: {} });
}

test("Oberfläche: Serienfrage zeigt Fall und Lösung, in der Simulation ohne Überprüfen und Markieren", () => {
  const sim = closeCurrentSection(createSession({ modus: "simulation", pruefung: "AI-103", questions: vorrat() })).session;
  const html = seite(sim);
  assert.match(html, /Ja\/Nein-Fälle/);
  assert.match(html, /Fall 1 von 2 · Lösung 1 von 2/);
  assert.equal(/data-action="(open-review|toggle-flag)"/.test(html), false);
  assert.match(html, /id="btn-prev"[^>]*disabled/);
  const lern = { ...createSession({ modus: "lernmodus", pruefung: "AI-103", questions: vorrat() }), currentIndex: 4 };
  assert.match(seite(lern), /Fall 1 von 2 · Lösung 2 von 2/);
  assert.match(seite(lern), /data-action="toggle-flag"/);
});

test("Voreinstellung AI-103: 100 Minuten, je Prüfung zufällig 40 bis 60 Fragen", () => {
  const app = Object.create(ExamTrainerApp.prototype);
  const state = createInitialState();
  state.activeExam = "AI-103";
  const qs = Array.from({ length: 80 }, (_, i) => einzel(`e${i}`));
  const html = renderApp({ state, view: "home", session: null, allQuestions: qs, reviewQuestions: qs, activeQuestions: qs, availablePacks: [], wrongQuestions: [], caseStudiesMap: new Map(), ui: {} });
  assert.match(html, /id="input-sim-minutes"[^>]*value="100"/);
  assert.match(html, /id="input-sim-count"[^>]*value="" placeholder="40–60"/);
  assert.match(html, /value="zufall" selected/);
  Object.assign(app, { state, ui: {}, startNewSession: (modus, opt) => { app.start = [modus, opt]; } });
  app.handleAction("start-simulation", { dataset: {} });
  assert.equal(app.start[1].durationMinutes, 100);
  assert.equal(app.start[1].orderMode, "zufall");
  assert.ok(app.start[1].count >= 40 && app.start[1].count <= 60);
  assert.equal(app.ui.simCount, null); // bleibt zufällig, auch bei der nächsten Prüfung
  app.ui.simCount = 25;
  app.handleAction("start-simulation", { dataset: {} });
  assert.equal(app.start[1].count, 25);
  assert.equal(zufaelligeFragenzahl([40, 60], () => 0), 40);
  assert.equal(zufaelligeFragenzahl([40, 60], () => 0.9999), 60);
});

test("Erkannte Serienfragen erfüllen das Fragenschema für Serien", () => {
  const q = vorrat().find((x) => x.form === "serie");
  assert.equal(validateQuestion(q, 0).errors?.some?.((e) => /serieId/.test(e)) ?? false, false);
});
