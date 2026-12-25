import test from "node:test";
import assert from "node:assert/strict";
import { AI103_STARTER_PACK } from "../src/data/ai103-starter.js";
import {
  createSession,
  orderQuestions,
  serializeSession,
  rehydrateSession,
  recordAnswer,
  revealCurrentAnswer,
  confirmSeriesAndAdvance,
  canNavigateTo,
  tickTimer,
  selectWeaknessQuestions,
  finishSession
} from "../src/domain/session.js";
import {
  createInitialState,
  loadState,
  saveState,
  saveActiveSessionToState,
  recordSinglePracticeResult,
  recordCompletedRun,
  reportQuestionForHermes,
  saveTrainerExplanation,
  exportBackupJson,
  importBackupJson,
  exportHermesFeedbackJson
} from "../src/domain/storage.js";

class MemoryStorage {
  constructor() {
    this.map = new Map();
  }
  getItem(k) {
    return this.map.has(k) ? this.map.get(k) : null;
  }
  setItem(k, v) {
    this.map.set(k, String(v));
  }
}

const byId = Object.fromEntries(AI103_STARTER_PACK.fragen.map((q) => [q.id, q]));

test("Prüfungsmodus sperrt vorzeitige Auflösung, zählt Zeit sauber und sperrt Eingaben bei Zeitablauf", () => {
  const qs = [byId["ai103-agents-0002"], byId["ai103-case-0001"]];
  let sess = createSession({
    modus: "simulation",
    pruefung: "AI-103",
    questions: qs,
    durationMinutes: 0.05 // 3 Sekunden
  });
  assert.equal(sess.remainingSec, 3);

  // Vorzeitige Auflösung im Prüfungsmodus verboten
  const rev = revealCurrentAnswer(sess);
  assert.ok(rev.error);

  // Antwort geben & Learn-Zeit messen
  sess = recordAnswer(sess, qs[0].id, "A").session;
  sess.learnOpen = true;
  sess = tickTimer(sess, 2);
  assert.equal(sess.remainingSec, 1);
  assert.equal(sess.learnDurationSec, 2);
  assert.equal(sess.finished, false);

  // Letzte Sekunde -> automatischer Abschluss + Eingabesperre
  sess = tickTimer(sess, 1);
  assert.equal(sess.remainingSec, 0);
  assert.equal(sess.finished, true);
  assert.equal(sess.timedOut, true);
  assert.ok(sess.summary);

  const editAfterTimeout = recordAnswer(sess, qs[0].id, "B");
  assert.equal(editAfterTimeout.changed, false);
  assert.equal(sess.answers[qs[0].id], "A");
});

test("Ja/Nein-Serie unterbindet Rücknavigation im Prüfungsmodus nach Bestätigung", () => {
  const seriesQs = [byId["ai103-plan-0001"], byId["ai103-plan-0002"], byId["ai103-plan-0003"]];
  let sess = createSession({
    modus: "simulation",
    pruefung: "AI-103",
    questions: seriesQs,
    durationMinutes: 10
  });

  sess = recordAnswer(sess, seriesQs[0].id, "JA").session;
  sess = confirmSeriesAndAdvance(sess);
  assert.equal(sess.currentIndex, 1);
  assert.equal(canNavigateTo(sess, 0), false);

  // Auch direkte Änderung der gesperrten Frage wird abgewiesen
  const lockedEdit = recordAnswer(sess, seriesQs[0].id, "NEIN");
  assert.equal(lockedEdit.changed, false);
});

test("Schwächen-Training bevorzugt frische Varianten derselben Kompetenz und überlebt Reload", () => {
  const storage = new MemoryStorage();
  let state = createInitialState();

  // ai103-agents-0001 (Kompetenz: foundry-agent-tools) falsch beantworten
  const q1 = byId["ai103-agents-0001"];
  const q2 = byId["ai103-agents-0002"]; // gleiche Kompetenz: foundry-agent-tools!
  let learn = createSession({ modus: "lernmodus", pruefung: "AI-103", questions: [q1] });
  learn = recordAnswer(learn, q1.id, ["D"]).session;
  const rev = revealCurrentAnswer(learn);
  assert.equal(rev.evaluation.status, "falsch");

  state = recordSinglePracticeResult(state, "AI-103", q1, rev.evaluation);
  saveState(storage, state);

  // Simulierter Browser-Reload
  const reloaded = loadState(storage);
  assert.equal(reloaded.profiles["AI-103"].questionHistory[q1.id].letzterStatus, "falsch");

  // Schwächen-Queue muss zuerst die ungesehene Variante q2 derselben Kompetenz vorschlagen, danach q1
  const weak = selectWeaknessQuestions(AI103_STARTER_PACK.fragen, reloaded.profiles["AI-103"].questionHistory, 5);
  assert.equal(weak[0].id, q2.id);
  assert.ok(weak.some((w) => w.id === q1.id));
});

test("Lernmodus und Prüfungssimulation werden getrennt gespeichert; Backup-Import ist atomar; Hermes-Rückkanal funktioniert", () => {
  let state = createInitialState();
  const qs = [byId["ai103-plan-0005"]];

  let learnSess = createSession({ modus: "lernmodus", pruefung: "AI-103", questions: qs });
  learnSess = recordAnswer(learnSess, qs[0].id, "A").session;
  learnSess = finishSession(learnSess);
  state = recordCompletedRun(state, learnSess.summary, byId);

  let simSess = createSession({ modus: "simulation", pruefung: "AI-103", questions: qs, durationMinutes: 5 });
  simSess = recordAnswer(simSess, qs[0].id, "A").session;
  simSess = finishSession(simSess);
  state = recordCompletedRun(state, simSess.summary, byId);

  assert.equal(state.profiles["AI-103"].learningRuns.length, 1);
  assert.equal(state.profiles["AI-103"].simulationRuns.length, 1);
  assert.equal(state.profiles["AI-200"].simulationRuns.length, 0);

  // Backup Export & Import + Schutz bei kaputtem Backup
  const backupStr = exportBackupJson(state);
  const badRestore = importBackupJson(state, '{"typ":"falsch"}');
  assert.equal(badRestore.ok, false);
  assert.equal(badRestore.state, state);

  const restored = importBackupJson(createInitialState(), backupStr);
  assert.equal(restored.ok, true);
  assert.equal(restored.state.profiles["AI-103"].simulationRuns.length, 1);

  // Hermes-Rückkanal: Frage melden (sperrt Frage) + Trainer-Erklärung speichern
  state = reportQuestionForHermes(state, "AI-103", qs[0].id, {
    grund: "quelle_pruefen",
    notiz: "URL bitte mit neuem Portal-Begriff abgleichen"
  });
  state = saveTrainerExplanation(state, "AI-103", byId["ai103-agents-0002"], {
    erklaerung: "Logic Apps stellt verwaltete Enterprise-Connectors bereit.",
    abgehakteKernpunkte: [0]
  });
  assert.equal(state.profiles["AI-103"].questionHistory[qs[0].id].gemeldetGesperrt, true);

  const feedback = JSON.parse(exportHermesFeedbackJson(state, "AI-103"));
  assert.equal(feedback.typ, "examtrainer-rueckkanal");
  assert.equal(feedback.gemeldeteFragen.length, 1);
  assert.equal(feedback.trainerErklaerungen.length, 1);
});

test("Reihenfolge-Auswahl: Sammlung, Zufall und Ungeübte zuerst arbeiten zuverlässig", () => {
  const qs = AI103_STARTER_PACK.fragen.slice(0, 6);

  // 1. Sammlung behält exakte Reihenfolge
  const seq = orderQuestions(qs, "sammlung");
  assert.deepEqual(seq.map((q) => q.id), qs.map((q) => q.id));

  // 2. Zufall mischt deterministisch bei festem RNG, ohne Fragen zu verlieren
  let seed = 0.37;
  const detRng = () => {
    seed = (seed * 9301 + 49297) % 233280;
    return seed / 233280;
  };
  const rnd = orderQuestions(qs, "zufall", { rng: detRng });
  assert.equal(rnd.length, qs.length);
  assert.deepEqual([...rnd.map((q) => q.id)].sort(), [...qs.map((q) => q.id)].sort());
  assert.notDeepEqual(rnd.map((q) => q.id), qs.map((q) => q.id));

  // 3. Ungeübte zuerst setzt bereits geübte Fragen ans Ende
  const history = {
    [qs[0].id]: { versuche: 2, richtig: 2 },
    [qs[1].id]: { versuche: 1, richtig: 0 }
  };
  const unseenFirst = orderQuestions(qs, "ungeuebt", { questionHistory: history });
  assert.equal(unseenFirst[0].id, qs[2].id);
  assert.equal(unseenFirst[unseenFirst.length - 2].id, qs[0].id);
  assert.equal(unseenFirst[unseenFirst.length - 1].id, qs[1].id);
});

test("Laufende Sitzung (Simulation & Lernmodus) wird gespeichert, pausiert und nach Reload exakt wiederhergestellt", () => {
  const storage = new MemoryStorage();
  const qs = AI103_STARTER_PACK.fragen.slice(0, 4);
  let sess = createSession({
    modus: "simulation",
    pruefung: "AI-103",
    questions: qs,
    durationMinutes: 20,
    orderMode: "zufall"
  });
  sess = recordAnswer(sess, qs[0].id, ["A", "B", "C"]).session;
  sess = tickTimer(sess, 42);
  sess = { ...sess, currentIndex: 2 };

  let state = createInitialState();
  state = saveActiveSessionToState(state, "AI-103", serializeSession(sess));
  saveState(storage, state);

  // Simulierter Browser-Reload + Kurswechsel (AI-200 hat keine Sitzung)
  const reloaded = loadState(storage);
  assert.equal(reloaded.profiles["AI-200"].activeSession, null);
  const restored = rehydrateSession(reloaded.profiles["AI-103"].activeSession, AI103_STARTER_PACK.fragen);
  assert.ok(restored);
  assert.equal(restored.modus, "simulation");
  assert.equal(restored.currentIndex, 2);
  assert.equal(restored.remainingSec, 20 * 60 - 42);
  assert.deepEqual(restored.answers[qs[0].id], ["A", "B", "C"]);
  assert.equal(restored.orderMode, "zufall");
});
