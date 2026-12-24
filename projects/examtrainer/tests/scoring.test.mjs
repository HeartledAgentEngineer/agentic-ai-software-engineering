import test from "node:test";
import assert from "node:assert/strict";
import { evaluateAnswer, computeRunSummary, zaehltFuerReife } from "../src/domain/scoring.js";
import { AI103_STARTER_PACK } from "../src/data/ai103-starter.js";

const byId = Object.fromEntries(AI103_STARTER_PACK.fragen.map((q) => [q.id, q]));

test("Einzelauswahl bewertet richtig, falsch und unbeantwortet korrekt", () => {
  const q = byId["ai103-agents-0002"];
  assert.equal(evaluateAnswer(q, "A").vollstaendigRichtig, true);
  assert.equal(evaluateAnswer(q, "A").erreichtePunkte, 1);

  assert.equal(evaluateAnswer(q, "B").status, "falsch");
  assert.equal(evaluateAnswer(q, "B").erreichtePunkte, 0);

  assert.equal(evaluateAnswer(q, null).unbeantwortet, true);
});

test("Mehrfachauswahl gibt je richtiger Auswahl einen Punkt und zieht für Fehlgriffe nichts ab", () => {
  const q = byId["ai103-agents-0001"]; // richtig: A, B, C

  const full = evaluateAnswer(q, ["A", "B", "C"]);
  assert.equal(full.status, "richtig");
  assert.equal(full.vollstaendigRichtig, true);
  assert.equal(full.erreichtePunkte, 3);
  assert.equal(full.maxPunkte, 3);

  const partial = evaluateAnswer(q, ["A", "B"]);
  assert.equal(partial.status, "teilweise");
  assert.equal(partial.vollstaendigRichtig, false);
  assert.equal(partial.teilweiseRichtig, true);
  assert.equal(partial.erreichtePunkte, 2);
  assert.ok(partial.zusammenfassung.includes("Nicht vollständig gelöst"));

  // Zwei richtig, einer falsch: 2 Punkte. Kein Abzug (Formulierung der Prüfung:
  // "Jede richtige Auswahl ist einen Punkt wert"). Vollständig gelöst ist es trotzdem nicht.
  const zwei_und_ein_falscher = evaluateAnswer(q, ["A", "B", "D"]);
  assert.equal(zwei_und_ein_falscher.erreichtePunkte, 2);
  assert.equal(zwei_und_ein_falscher.vollstaendigRichtig, false);

  const allPicked = evaluateAnswer(q, ["A", "B", "C", "D", "E"]);
  assert.equal(allPicked.vollstaendigRichtig, false);
  assert.equal(allPicked.erreichtePunkte, 3); // alle Treffer, Fehlgriffe ohne Abzug
});

test("Ja/Nein-Raster wertet jede Zeile einzeln", () => {
  const q = byId["ai103-agents-0003"]; // st1: true, st2: false, st3: true
  const full = evaluateAnswer(q, { st1: true, st2: false, st3: true });
  assert.equal(full.status, "richtig");
  assert.equal(full.erreichtePunkte, 3);

  const partial = evaluateAnswer(q, { st1: true, st2: true, st3: true });
  assert.equal(partial.status, "teilweise");
  assert.equal(partial.erreichtePunkte, 2);
  assert.equal(partial.details.zeilen[1].ok, false);
});

test("Dropdown / Code-Lücken wertet jede Lücke einzeln", () => {
  const q = byId["ai103-plan-0004"];
  const full = evaluateAnswer(q, {
    "gap-port": "8080:5000",
    "gap-eula": "Eula",
    "gap-billing": "Billing"
  });
  assert.equal(full.vollstaendigRichtig, true);
  assert.equal(full.erreichtePunkte, 3);

  const partial = evaluateAnswer(q, {
    "gap-port": "5000:8080",
    "gap-eula": "Eula",
    "gap-billing": "Billing"
  });
  assert.equal(partial.status, "teilweise");
  assert.equal(partial.erreichtePunkte, 2);
});

test("Zuordnung wertet jedes Ziel-Element korrekt", () => {
  const q = byId["ai103-vision-0001"];
  const full = evaluateAnswer(q, {
    "tgt-1": "src-custom-od",
    "tgt-2": "src-read",
    "tgt-3": "src-caption",
    "tgt-4": "src-face"
  });
  assert.equal(full.vollstaendigRichtig, true);
  assert.equal(full.erreichtePunkte, 4);

  const partial = evaluateAnswer(q, {
    "tgt-1": "src-read",
    "tgt-2": "src-read",
    "tgt-3": "src-caption",
    "tgt-4": "src-face"
  });
  assert.equal(partial.status, "teilweise");
  assert.equal(partial.erreichtePunkte, 3);
});

test("Reihenfolge erkennt exakte Positionen und meldet den genauen Kipppunkt", () => {
  const q = byId["ai103-lang-0002"]; // sp-1, sp-2, sp-3, sp-4
  const full = evaluateAnswer(q, ["sp-1", "sp-2", "sp-3", "sp-4"]);
  assert.equal(full.vollstaendigRichtig, true);
  assert.equal(full.details.kipppunktIndex, -1);

  const broken = evaluateAnswer(q, ["sp-1", "sp-3", "sp-2", "sp-4"]);
  assert.equal(broken.status, "teilweise");
  assert.equal(broken.erreichtePunkte, 2);
  assert.equal(broken.details.kipppunktIndex, 1); // kippt ab Schritt 2 (Index 1)
  assert.ok(broken.zusammenfassung.includes("Schritt 2"));
});

test("Auswertung kennzeichnet 0–1000 als nicht offiziell; geübte Fragen zählen für die Prüfungsreife (#379)", () => {
  const qs = [byId["ai103-agents-0002"], byId["ai103-plan-0005"]];
  const perfectAnswers = { "ai103-agents-0002": "A", "ai103-plan-0005": "A" };

  // Fall 1: alle Fragen schon geübt -> zählt, der Hinweis nennt aber den Anteil neuer Fragen
  const memorizedRun = computeRunSummary({
    modus: "simulation",
    pruefung: "AI-103",
    questions: qs,
    answers: perfectAnswers,
    seenBeforeIds: new Set(qs.map((q) => q.id)),
    previousSimulationRuns: [{ qualifiziertFuerReife: true }]
  });
  assert.equal(memorizedRun.istOffizielleMicrosoftSkala, false);
  assert.equal(memorizedRun.interneSkala1000, 1000);
  assert.equal(memorizedRun.neueFragen.anzahl, 0);
  assert.equal(memorizedRun.wiederholteFragen.anzahl, 2);
  assert.equal(memorizedRun.pruefungsreife.qualifiziertDieserLauf, true);
  assert.equal(memorizedRun.pruefungsreife.status, "reif");
  assert.match(memorizedRun.pruefungsreife.hinweis, /0 % der Fragen waren neu/);

  // Fall 2: 2. qualifizierte Simulation in Folge mit 100 % neuen Fragen -> Prüfungsreife bestätigt
  const freshRun = computeRunSummary({
    modus: "simulation",
    pruefung: "AI-103",
    questions: qs,
    answers: perfectAnswers,
    seenBeforeIds: new Set(),
    previousSimulationRuns: [{ qualifiziertFuerReife: true }]
  });
  assert.equal(freshRun.pruefungsreife.qualifiziertDieserLauf, true);
  assert.equal(freshRun.pruefungsreife.erfuellteLaeufeInFolge, 2);
  assert.equal(freshRun.pruefungsreife.status, "reif");

  // Fall 3: Frühere Läufe zählen nach Punktzahl, auch wenn sie damals nicht anerkannt wurden
  const lauf = (interneSkala1000) => ({ modus: "simulation", interneSkala1000, qualifiziertFuerReife: false });
  assert.equal(zaehltFuerReife(lauf(863)), true);
  assert.equal(zaehltFuerReife(lauf(849)), false);
  const serie = (previousSimulationRuns, answers = perfectAnswers) =>
    computeRunSummary({ modus: "simulation", pruefung: "AI-103", questions: qs, answers, previousSimulationRuns }).pruefungsreife;
  assert.equal(serie([lauf(863)]).erfuellteLaeufeInFolge, 2);
  assert.equal(serie([lauf(863), lauf(720)]).erfuellteLaeufeInFolge, 1);
  assert.equal(serie([lauf(863)], {}).erfuellteLaeufeInFolge, 0);
});
