import test from "node:test";
import assert from "node:assert/strict";
import { erkenneAntwort, erkennungsHinweis, hatAntwort } from "../src/domain/antwort-erkennung.js";
import { renderApp } from "../src/ui/render.js";
import { createInitialState } from "../src/domain/storage.js";
import { STARTER_PACKS_BY_EXAM } from "../src/data/ai103-starter.js";

const einzel = {
  id: "q1",
  form: "einzel",
  optionen: [
    { key: "A", de: "Azure AI Search", en: "Azure AI Search", richtig: false },
    { key: "B", de: "Connection im Foundry-Projekt", en: "Connection in the Foundry project", richtig: true },
    { key: "C", de: "Private Endpoint", en: "Private endpoint", richtig: false },
    { key: "D", de: "Rollenzuweisung", en: "Role assignment", richtig: false }
  ]
};

test("einzel: Hinweiswort mit Buchstaben, auch kleingeschrieben und diktiert", () => {
  assert.equal(erkenneAntwort(einzel, "Antwort b, weil das Signalwort Verbindung ist.")?.antwort, "B");
  assert.equal(erkenneAntwort(einzel, "Die Lösung ist C, denn Netzwerk-Isolation.")?.antwort, "C");
  assert.equal(erkenneAntwort(einzel, "ich nehme d weil RBAC den Zugriff regelt")?.antwort, "D");
});

test("einzel: alleinstehender Großbuchstabe am Anfang oder im Satz", () => {
  assert.equal(erkenneAntwort(einzel, "B – Signalwort ist ohne Schlüssel im Code.")?.antwort, "B");
  assert.equal(erkenneAntwort(einzel, "Das muss eindeutig A sein, Suchindex wird gebraucht.")?.antwort, "A");
});

test("einzel: Optionstext statt Buchstabe", () => {
  assert.equal(erkenneAntwort(einzel, "Ich würde Private Endpoint nehmen, weil Netzwerk.")?.antwort, "C");
});

test("einzel: mehrdeutig oder ohne Nennung ergibt null", () => {
  assert.equal(erkenneAntwort(einzel, "A oder B, bin mir nicht sicher, eher Bauchgefühl."), null);
  assert.equal(erkenneAntwort(einzel, "Weil das Signalwort Verbindung lautet und Schlüssel raus sollen."), null);
  assert.equal(erkenneAntwort(einzel, ""), null);
});

test("mehrfach: Liste nach Hinweiswort und freie Buchstaben", () => {
  const mehrfach = { id: "q2", form: "mehrfach", optionen: ["A", "B", "C", "D", "E"].map((key) => ({ key, de: `Option ${key}x`, richtig: key === "B" || key === "D" })) };
  assert.deepEqual(erkenneAntwort(mehrfach, "Antworten B und D, weil beide Embeddings liefern.")?.antwort, ["B", "D"]);
  assert.deepEqual(erkenneAntwort(mehrfach, "lösung: e, a")?.antwort, ["A", "E"]);
  assert.deepEqual(erkenneAntwort(mehrfach, "B passt wegen Index, D wegen Vektoren.")?.antwort, ["B", "D"]);
  assert.equal(erkenneAntwort(mehrfach, "Keine Ahnung, rate einfach.")?.antwort ?? null, null);
});

test("raster: Ja/Nein-Folge, auch nummeriert, Prosa davor stört nicht", () => {
  const raster = { id: "q3", form: "raster", aussagen: [{ id: "a1" }, { id: "a2" }, { id: "a3" }] };
  assert.deepEqual(erkenneAntwort(raster, "Nein, Ja, Nein – kein Tracer, keine Traces.")?.antwort, { a1: false, a2: true, a3: false });
  assert.deepEqual(erkenneAntwort(raster, "Ich denke 1. Ja 2. Nein 3. Ja, weil …")?.antwort, { a1: true, a2: false, a3: true });
  assert.deepEqual(erkenneAntwort(raster, "Aussage eins nein, weil kein Tracer. Zwei ja. Drei nein.")?.antwort, { a1: false, a2: true, a3: false });
  assert.equal(erkenneAntwort(raster, "Nur einmal Ja gesagt."), null);
  assert.equal(erkenneAntwort(raster, "Ja, Nein, Ja")?.anzeige, "Ja · Nein · Ja");
});

test("Dropdown, Zuordnung, Reihenfolge werden nicht aus dem Text erkannt", () => {
  assert.equal(erkenneAntwort({ form: "dropdown", luecken: [] }, "Antwort B"), null);
  assert.equal(erkenneAntwort({ form: "zuordnung" }, "Antwort B"), null);
  assert.equal(erkenneAntwort({ form: "reihenfolge" }, "Antwort B"), null);
});

test("hatAntwort: leere Auswahl gilt als keine Antwort, Reihenfolge immer", () => {
  assert.equal(hatAntwort(einzel, undefined), false);
  assert.equal(hatAntwort(einzel, "B"), true);
  assert.equal(hatAntwort({ form: "mehrfach" }, []), false);
  assert.equal(hatAntwort({ form: "raster" }, {}), false);
  assert.equal(hatAntwort({ form: "raster" }, { a1: true }), true);
  assert.equal(hatAntwort({ form: "reihenfolge" }, undefined), true);
});

test("Regression Frage 52: ausgeschlossener Optionstext (Fluency) überschreibt nicht B", () => {
  const q52 = {
    form: "einzel",
    optionen: [
      { key: "A", de: "Groundedness, das einen Score von 1 bis 5 zurückgibt" },
      { key: "B", de: "Groundedness Pro" },
      { key: "C", de: "Fluency" },
      { key: "D", de: "Relevance" }
    ]
  };
  const diktiert =
    "deswegen kann ich es A ausschließen, B denke ich, ist richtig. Pro. Fluency ist Flüssigkeit, das ist erstmal egal, und Relevanz ist quasi Relevanz der Antworten.";
  assert.deepEqual(erkenneAntwort(q52, diktiert), { antwort: "B", anzeige: "B" });
});

test("Regression Frage 49: ausdrücklich ausgeschlossenes C wird nicht als Auswahl erkannt", () => {
  const q49 = {
    form: "einzel",
    optionen: [
      { key: "A", de: "Cognitive Services OpenAI User" },
      { key: "B", de: "Cognitive Services OpenAI Contributor" },
      { key: "C", de: "Azure AI Administrator" },
      { key: "D", de: "Azure AI Developer" }
    ]
  };
  const diktiert =
    "Und es geht nicht um Administratorrechte, deswegen ist auf jeden Fall C ausgeschlossen. Also brauchen wir Contributor.";
  assert.equal(erkenneAntwort(q49, diktiert), null);
});

test("erkennungsHinweis zeigt bei bereits angeklickter Auswahl Vorrang an", () => {
  assert.match(erkennungsHinweis(einzel, "C ausgeschlossen", true), /angeklickte Auswahl gilt/i);
});

test("Startseite Trainer-Stufe zählt KI-Lösungsweg-Bewertungen mit", () => {
  const state = createInitialState();
  const questions = STARTER_PACKS_BY_EXAM["AI-103"].fragen;
  const html = renderApp({
    state,
    view: "home",
    session: null,
    allQuestions: questions,
    activeQuestions: questions,
    availablePacks: [],
    weakQuestions: [],
    caseStudiesMap: new Map(),
    lastSummary: null,
    ui: {
      flash: null,
      bewertungen: [
        {
          auftrag: "lw-1",
          questionId: questions[0].id,
          exam: "AI-103",
          status: "bewertet",
          bewertung: { urteil: "richtig", tiefe: 3, thema: "RAG & Azure AI Search", feedback: "Gut", bewertetAm: "2026-12-15T19:00:00Z" }
        },
        {
          auftrag: "lw-2",
          questionId: questions[1].id,
          exam: "AI-103",
          status: "bewertet",
          bewertung: { urteil: "richtig", tiefe: 4, thema: "Bild & Video", feedback: "Top", bewertetAm: "2026-12-15T19:05:00Z" }
        }
      ]
    }
  });
  assert.match(html, /2 eigene Erklärungen gespeichert/);
  assert.match(html, /2 KI-bewertet · Ø Tiefe 3,5\/4/);
});

test("Trainer-Stufe rendert Schwachstellen-Dashboard mit Themen, Lücken und 1-Klick-Nachtraining", () => {
  const state = createInitialState();
  const questions = STARTER_PACKS_BY_EXAM["AI-103"].fragen;
  const html = renderApp({
    state,
    view: "trainer",
    session: null,
    allQuestions: questions,
    activeQuestions: questions,
    availablePacks: [],
    weakQuestions: [],
    caseStudiesMap: new Map(),
    lastSummary: null,
    ui: {
      flash: null,
      trainerFilter: "nachbessern",
      bewertungen: [
        {
          auftrag: "lw-weak",
          questionId: questions[0].id,
          exam: "AI-103",
          status: "bewertet",
          begruendung: "Meine Erklärung",
          bewertung: {
            urteil: "falsch",
            tiefe: 1,
            thema: "Planung, Sicherheit & Betrieb",
            feedback: "Scope beachten",
            luecken: ["Azure AI Developer für Projekte im Hub merken"],
            bewertetAm: "2026-12-15T19:00:00Z"
          }
        },
        {
          auftrag: "lw-strong",
          questionId: questions[1].id,
          exam: "AI-103",
          status: "bewertet",
          begruendung: "Starke Erklärung",
          bewertung: {
            urteil: "richtig",
            tiefe: 4,
            thema: "Bild & Video",
            feedback: "Perfekt",
            luecken: [],
            bewertetAm: "2026-12-15T19:05:00Z"
          }
        }
      ]
    }
  });
  assert.match(html, /id="btn-train-all-weak-expl"/);
  assert.match(html, /1 Schwachstellen nachtrainieren/);
  assert.match(html, /Planung, Sicherheit &amp; Betrieb/);
  assert.match(html, /Azure AI Developer für Projekte im Hub merken/);
  assert.match(html, /data-action="train-trainer-single"/);
  assert.doesNotMatch(html, /id="select-trainer-question"/);
});
