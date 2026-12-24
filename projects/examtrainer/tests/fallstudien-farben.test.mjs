import test from "node:test";
import assert from "node:assert/strict";
import { ALLGEMEIN, ordneFallstudie, zaehleSignalstellen } from "../src/domain/fallstudien-farben.js";
import { createInitialState } from "../src/domain/storage.js";
import { createSession } from "../src/domain/session.js";
import { renderApp } from "../src/ui/render.js";

// Erfundene Fallstudie: Gärtnerei mit zwei Projekten.
const cs = {
  id: "cs-test",
  titel: { de: "Gärtnerei" },
  uebersicht: { de: "### Firma\nDie Gärtnerei verkauft Pflanzen." },
  umgebung: { de: "### Projekte\nEs gibt Project1 und Project2.\n### Project1\nProject1 enthält Agent1.\n- Der Speicher ist klein.\n### Project2\nProject2 erstellt Blumenvideofilme." },
  anforderungen: { de: "### Technik\nEs gilt Folgendes:\n- Agent1 liest Pflanzenschutzblätter aus storage1.\n- Das Konto storage1 wird gesichert.\n- Pflanzenschutzblätter werden geprüft.\n- Die Blumenvideofilme werden fertiggestellt.\n- Alle Daten bleiben in der EU." }
};

test("Zeilen werden über Projektname, Abschnitt, Kennung und Hauptwort zugeordnet", () => {
  const { projekte, gruppen } = ordneFallstudie(cs);
  assert.deepEqual(projekte, ["Project1", "Project2"]);
  assert.equal(gruppen.get("Der Speicher ist klein."), 0);
  assert.equal(gruppen.get("Agent1 liest Pflanzenschutzblätter aus storage1."), 0);
  assert.equal(gruppen.get("Das Konto storage1 wird gesichert."), 0);
  assert.equal(gruppen.get("Pflanzenschutzblätter werden geprüft."), 0);
  assert.equal(gruppen.get("Die Blumenvideofilme werden fertiggestellt."), 1);
  assert.equal(gruppen.get("Alle Daten bleiben in der EU."), ALLGEMEIN);
  assert.equal(gruppen.get("Es gibt Project1 und Project2."), ALLGEMEIN);
  assert.equal(gruppen.has("Es gilt Folgendes:"), false);
});

test("Ohne zwei Projekte gibt es keine Projektfarben", () => {
  assert.deepEqual(ordneFallstudie({ anforderungen: { de: "Project1 ist klein." } }).projekte, []);
  assert.deepEqual(ordneFallstudie(null).projekte, []);
});

test("Signalstellen werden je Reiter gezählt", () => {
  assert.deepEqual(zaehleSignalstellen(cs, "de", ["in der EU", "storage1"]), { uebersicht: 0, umgebung: 0, anforderungen: 3 });
  assert.deepEqual(zaehleSignalstellen(cs, "de"), { uebersicht: 0, umgebung: 0, anforderungen: 0 });
});

const frage = {
  id: "f1", form: "einzel", fallstudieId: "cs-test", text: { de: "Agent1 einrichten" }, frage: { de: "Was nun?" },
  signalwoerter: { de: ["bleiben in der EU"] }, optionen: [{ key: "A", text: { de: "a" }, richtig: true }, { key: "B", text: { de: "b" } }]
};
function seite(modus, aufgeloest) {
  const state = createInitialState();
  state.activeExam = "AI-103";
  const session = { ...createSession({ modus, pruefung: "AI-103", questions: [frage] }), activeCaseTab: "anforderungen" };
  if (aufgeloest) session.revealed = { f1: true };
  return renderApp({ state, view: "session", session, caseStudiesMap: new Map([["cs-test", cs]]), questions: [frage], allQuestions: [frage], ui: {} });
}

test("Farben und Sternchen erscheinen erst nach dem Auflösen", () => {
  const vorher = seite("schwaechen", false);
  assert.ok(vorher.includes("Alle Daten bleiben in der EU."));
  assert.equal(/case-g|case-legende|⭐/.test(vorher), false);
  const nachher = seite("schwaechen", true);
  assert.match(nachher, /<li class="case-g case-g0">Agent1/);
  assert.match(nachher, /<li class="case-g case-g1">Die Blumen/);
  assert.match(nachher, /<li class="case-g case-allgemein case-stern">Alle Daten <mark class="signal-mark">bleiben in der EU<\/mark>/);
  assert.match(nachher, /case-legende/);
  assert.match(nachher, /Anforderungen ⭐1/);
});

test("In der Simulation bleibt der Text ohne Markierung", () => {
  assert.equal(/case-g|case-legende|⭐/.test(seite("simulation", true)), false);
});
