import test from "node:test";
import assert from "node:assert/strict";
import { STARTER_PACKS_BY_EXAM } from "../src/data/ai103-starter.js";
import {
  createInitialState, normalizeState, recordCompletedRun, exportBackupJson, importBackupJson, getQuestionsForProfile, computeDomainMastery
} from "../src/domain/storage.js";
import { createSession, recordAnswer, finishSession } from "../src/domain/session.js";
import { renderApp } from "../src/ui/render.js";

globalThis.document ??= { getElementById: () => null };
const { ExamTrainerApp } = await import("../src/ui/app.js");

test("Prüfungsversuche behalten Antworten nach Wiederholung und Backup", () => {
  let state = createInitialState();
  const questions = getQuestionsForProfile(state, "AI-103", STARTER_PACKS_BY_EXAM);
  const question = questions.find((q) => q.form === "einzel");
  const original = recordAnswer(createSession({
    modus: "simulation", pruefung: "AI-103", questions: [question], durationMinutes: 45
  }), question.id, question.optionen.find((o) => !o.richtig).key).session;
  const complete = finishSession(original);
  const byId = { [question.id]: question };
  state = recordCompletedRun(state, complete.summary, byId, complete);
  const retry = recordAnswer(createSession({
    modus: "simulation", pruefung: "AI-103", questions: [question], durationMinutes: 45
  }), question.id, question.optionen.find((o) => o.richtig).key).session;
  const completedRetry = finishSession(retry);
  state = recordCompletedRun(state, completedRetry.summary, byId, completedRetry);
  const restored = normalizeState(JSON.parse(JSON.stringify(state)));
  const [first, second] = restored.profiles["AI-103"].simulationRuns;
  assert.notEqual(first.id, second.id);
  assert.equal(first.versuchsdaten.zeitlimitSekunden, 2700);
  assert.deepEqual(first.versuchsdaten.fragen[0], {
    id: question.id, antwort: original.answers[question.id], richtig: false, punkte: 0, maxPunkte: 1
  });
  assert.equal(second.versuchsdaten.fragen[0].antwort, retry.answers[question.id]);
  assert.equal(second.versuchsdaten.fragen[0].richtig, true);
  const backup = importBackupJson(createInitialState(), exportBackupJson(restored));
  assert.deepEqual(backup.state.profiles["AI-103"].simulationRuns, [first, second]);

  const html = renderApp({ state: restored, view: "auswertung", allQuestions: questions, ui: { selectedRunId: first.id } });
  assert.match(html, /Problemfragen \(1\)/);
  assert.match(html, /data-action="review-run-question"/);
  assert.match(html, /data-action="repeat-run"/);
  assert.match(html, /data-action="practice-run-wrong"[^>]*>1 falsche Frage im Lernmodus üben/);
  const ohneFehler = renderApp({ state: restored, view: "auswertung", allQuestions: questions, ui: { selectedRunId: second.id } });
  assert.doesNotMatch(ohneFehler, /practice-run-wrong/);
  const lauf = { ...first, interneSkala1000: 863, qualifiziertFuerReife: false };
  const start = { ...restored, profiles: { ...restored.profiles, "AI-103": { ...restored.profiles["AI-103"], simulationRuns: [lauf] } } };
  const startseite = renderApp({ state: start, view: "home", allQuestions: questions, reviewQuestions: questions, activeQuestions: questions, availablePacks: [], wrongQuestions: [], caseStudiesMap: new Map(), ui: {} });
  assert.match(startseite, /<strong>1 von 2<\/strong>/);

  const simulation = renderApp({ state: restored, view: "session", session: original, ui: {} });
  assert.doesNotMatch(simulation, /data-action="submit-rueckfrage"|Nachbesprechung/);
  const review = renderApp({
    state: restored, view: "session", ui: {},
    session: {
      ...complete, modus: "lernmodus", postExamReview: true,
      revealed: { [question.id]: complete.summary.einzelergebnisse[0].bewertung }
    }
  });
  assert.match(review, /Nachbesprechung/);
  assert.match(review, /data-action="submit-rueckfrage"/);
  assert.doesNotMatch(review, /data-action="retry-question"/);
});

test("Falsche Fragen eines Versuchs starten als Lernlauf und überschreiben keine laufende Sitzung (#379)", () => {
  const app = Object.create(ExamTrainerApp.prototype);
  app.state = createInitialState();
  app.state.activeExam = "AI-103";
  const profil = app.state.profiles["AI-103"];
  profil.simulationRuns = [{ id: "lauf-1", modus: "simulation", versuchsdaten: { zeitlimitSekunden: 6000, fragen: [
    { id: "a", richtig: true }, { id: "b", richtig: false }, { id: "weg", richtig: false }, { id: "c", richtig: false }
  ] } }];
  const meldungen = [];
  const starts = [];
  Object.assign(app, {
    ui: {}, view: "auswertung", session: null, render: () => {}, setFlash: (typ, text) => meldungen.push([typ, text]),
    getAllQuestions: () => [{ id: "a" }, { id: "b" }, { id: "c" }], startNewSession: (modus, opt) => starts.push([modus, opt.repeatQuestions.map((q) => q.id)])
  });
  const knopf = { dataset: { run: "lauf-1" } };
  app.handleAction("practice-run-wrong", knopf);
  assert.deepEqual(starts, [["lernmodus", ["b", "c"]]]);
  profil.activeSession = { id: "offen" };
  app.handleAction("practice-run-wrong", knopf);
  assert.equal(starts.length, 1);
  assert.equal(meldungen.at(-1)[0], "error");
});

test("Fortschritt aus importierten Fragen ohne Bereich bleibt sichtbar", () => {
  const state = createInitialState();
  state.profiles["AI-103"].questionHistory["import-1"] = { versuche: 2, richtig: 1 };
  const mastery = computeDomainMastery(state, "AI-103", [{ id: "import-1", bereich: "" }]);
  assert.deepEqual(mastery.at(-1), {
    id: "ohne-bereich", name: "Ohne Bereichszuordnung", gewicht: "",
    fragenImPool: 1, geuebteFragen: 1, versuche: 2, richtig: 1, quote: 50, level: 1
  });
});

test("der Verlauf zeigt auch ältere Versuche ohne erfundene Einzelantworten", () => {
  const state = createInitialState();
  state.profiles["AI-103"].simulationRuns = Array.from({ length: 10 }, (_, index) => ({
    id: `legacy-${index}`, modus: "simulation", abgeschlossenAm: "2026-01-01T10:00:00Z"
  }));
  const restored = normalizeState(state);
  const html = renderApp({ state: restored, view: "auswertung", allQuestions: [], ui: { selectedRunId: "legacy-0" } });
  assert.match(html, /data-run="legacy-0"/);
  assert.match(html, /nur das Gesamtergebnis gespeichert/);
  assert.doesNotMatch(html, /data-action="repeat-run"|data-action="review-run-question"/);
});
