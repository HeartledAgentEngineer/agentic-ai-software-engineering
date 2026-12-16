import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import http from "node:http";
import { AI103_STARTER_PACK } from "../src/data/ai103-starter.js";
import { createInitialState, importBackupJson, exportBackupJson, normalizeState } from "../src/domain/storage.js";
import { renderApp, safeUrl } from "../src/ui/render.js";
import { createSession } from "../src/domain/session.js";
import { createStaticServer } from "../server.mjs";

function backupWith(mutate) {
  const state = createInitialState();
  mutate(state.profiles["AI-103"]);
  return exportBackupJson(state);
}

function cloneQuestion(id, mutate = () => {}) {
  const q = structuredClone(AI103_STARTER_PACK.fragen.find((f) => f.form === "einzel"));
  q.id = id;
  mutate(q);
  return q;
}

test("Backup-Import verwirft Fragen mit javascript:-Quelle, behält gültige", () => {
  const good = cloneQuestion("ai103-agents-9001");
  const evil = cloneQuestion("ai103-agents-9002", (q) => {
    q.quellen[0].url = "javascript:alert(1)";
  });
  const raw = backupWith((p) => {
    p.importedQuestions = [good, evil, "kaputt", null];
  });
  const res = importBackupJson(createInitialState(), raw);
  assert.equal(res.ok, true);
  const ids = res.state.profiles["AI-103"].importedQuestions.map((q) => q.id);
  assert.deepEqual(ids, ["ai103-agents-9001"]);
});

test("Backup-Import normalisiert Läufe auf Zahlen und verwirft Fremdfelder", () => {
  const raw = backupWith((p) => {
    p.learningRuns = [
      {
        rohpunkte: "<img src=x onerror=alert(1)>",
        maxPunkte: "</td><script>1</script>",
        prozent: { a: 1 },
        anteilNeueFragen: "x",
        interneSkala1000: "<b>",
        fehlermuster: { verwechslung: "<svg onload=alert(1)>", ok: 3 },
        extra: "<script>"
      }
    ];
    p.simulationRuns = [{ rohpunkte: "7", maxPunkte: 10 }];
  });
  const res = importBackupJson(createInitialState(), raw);
  const run = res.state.profiles["AI-103"].learningRuns[0];
  for (const k of ["rohpunkte", "maxPunkte", "prozent", "anteilNeueFragen", "interneSkala1000"]) {
    assert.equal(typeof run[k], "number", k);
    assert.equal(run[k], 0, k);
  }
  assert.equal(run.fehlermuster.verwechslung, 0);
  assert.equal(run.fehlermuster.ok, 3);
  assert.equal("extra" in run, false);
  assert.equal(res.state.profiles["AI-103"].simulationRuns[0].rohpunkte, 7);
});

test("Backup-Import validiert customDomains und Meldungen", () => {
  const raw = backupWith((p) => {
    p.customDomains = [{ id: "d1", name: "Gut", gewicht: "10 %" }, { id: 1, name: {}, gewicht: null }, "x"];
    p.questionHistory = { q1: { versuche: 1, richtig: 1, meldungen: [{ grund: 5, notiz: "<x>" }], fehlermuster: ["a", { b: 1 }] } };
  });
  const p = importBackupJson(createInitialState(), raw).state.profiles["AI-103"];
  assert.equal(p.customDomains.length, 1);
  assert.equal(p.customDomains[0].name, "Gut");
  assert.equal(p.questionHistory.q1.meldungen[0].grund, "");
  assert.deepEqual(p.questionHistory.q1.fehlermuster, ["a"]);
});

test("safeUrl lässt nur https zu", () => {
  assert.equal(safeUrl("https://learn.microsoft.com/x"), "https://learn.microsoft.com/x");
  for (const bad of ["javascript:alert(1)", "JaVaScRiPt:1", "data:text/html,x", "http://x.de", "//x.de", "", null, undefined, 5, 'https://x.de/" onmouseover="1']) {
    assert.equal(safeUrl(bad), "#", String(bad));
  }
});

test("Render: manipulierter Zustand liefert keinen ausführbaren Link und keine rohen Zahlen", () => {
  const state = normalizeState(createInitialState());
  const p = state.profiles["AI-103"];
  // Direkt (am Import vorbei) manipulierter Zustand: render muss trotzdem sicher sein.
  p.learningRuns = [{ abgeschlossenAm: "x", rohpunkte: "<b>X</b>", maxPunkte: "<i>", prozent: "<u>", anteilNeueFragen: "<s>", modus: "m" }];
  p.questionHistory = {};
  const evil = cloneQuestion("ai103-agents-9003", (q) => {
    q.quellen[0].url = "javascript:alert(1)";
  });
  const session = createSession({ modus: "lernmodus", pruefung: "AI-103", questions: [evil], durationMinutes: 35, seenBeforeIds: new Set() });
  const ctx = {
    state, view: "session", session, allQuestions: [evil], activeQuestions: [evil], weakQuestions: [],
    caseStudiesMap: new Map(), lastSummary: null,
    ui: { flash: null, simMinutes: "\"><script>1</script>", simCount: 5, learnDomain: "" }
  };
  const html = renderApp(ctx);
  assert.equal(/href="javascript:/i.test(html), false);
  const home = renderApp({ ...ctx, view: "home", session: null });
  assert.equal(home.includes("<script>1"), false);
  const ausw = renderApp({ ...ctx, view: "auswertung", session: null });
  assert.equal(ausw.includes("<b>X</b>"), false);
});

test("Render: fehlende Felder und leere Sitzung stürzen nicht ab", () => {
  const state = createInitialState();
  const base = {
    state, view: "session", allQuestions: [], activeQuestions: [], weakQuestions: [],
    caseStudiesMap: new Map(), lastSummary: null, ui: { flash: null }
  };
  assert.doesNotThrow(() => renderApp({ ...base, session: { modus: "lernmodus", questions: [], currentIndex: 0, answers: {} } }));
  const q = AI103_STARTER_PACK.fragen[0];
  const sess = createSession({ modus: "lernmodus", pruefung: "AI-103", questions: [q], durationMinutes: 35, seenBeforeIds: new Set() });
  const stripped = { ...sess };
  delete stripped.revealed;
  delete stripped.flagged;
  delete stripped.orderLayouts;
  assert.doesNotThrow(() => renderApp({ ...base, session: stripped }));
  const noNotes = structuredClone(state);
  delete noNotes.profiles["AI-103"].trainerNotes;
  delete noNotes.profiles["AI-103"].flaggedForHermes;
  assert.doesNotThrow(() => renderApp({ ...base, state: noNotes, view: "hermes", session: null }));
  assert.doesNotThrow(() => renderApp({ ...base, state: { ...state, activeExam: "XX-000" }, view: "home", session: null }));
});

test("Fragekarte beginnt in Lernmodus und Simulation mit Fallstudie statt Metadatenkopf", () => {
  const state = createInitialState();
  const q = AI103_STARTER_PACK.fragen.find((item) => item.form === "fallstudie");
  const caseStudy = AI103_STARTER_PACK.fallstudien.find((item) => item.id === q.fallstudieId);
  const ctx = {
    state,
    view: "session",
    allQuestions: [q],
    activeQuestions: [q],
    weakQuestions: [],
    caseStudiesMap: new Map([[caseStudy.id, caseStudy]]),
    lastSummary: null,
    ui: { flash: null }
  };

  for (const modus of ["lernmodus", "simulation"]) {
    const session = createSession({ modus, pruefung: "AI-103", questions: [q], durationMinutes: 35, seenBeforeIds: new Set() });
    const html = renderApp({ ...ctx, session });
    const questionCard = html.match(/<article class="card">([\s\S]*?)<\/article>/)?.[1];

    assert.ok(questionCard, `${modus}: Fragekarte wird gerendert`);
    assert.match(questionCard, /^\s*<section class="case-panel"/, `${modus}: Fallstudie steht am Kartenanfang`);
    assert.ok(questionCard.includes(caseStudy.titel.de), `${modus}: Szenario bleibt sichtbar`);
    assert.ok(questionCard.includes(q.frage.de), `${modus}: Fragetext bleibt sichtbar`);
    assert.ok(html.includes('id="btn-toggle-lang"'), `${modus}: Hauptsprachschalter bleibt sichtbar`);
    assert.ok(!questionCard.includes("ID: <code>"), `${modus}: ID-Zeile entfällt`);
    assert.ok(!questionCard.includes("Schwierigkeit:"), `${modus}: Schwierigkeitszeile entfällt`);
    assert.ok(!questionCard.includes('id="btn-inline-lang"'), `${modus}: Inline-Sprachknopf entfällt`);
  }
});

test("Fallstudien-Panel rendert nur sichere Hash-Überschriften außerhalb von Code-Fences", () => {
  const state = createInitialState();
  const q = {
    id: "synthetic-headings", pruefung: "AI-103", bereich: "Synthetisch", teilziel: "Test", kompetenz: "test", schwierigkeit: "mittel",
    form: "einzel", fallstudieId: "synthetic-case", text: { de: "Szenario", en: "Scenario" }, frage: { de: "Frage", en: "Question" },
    optionen: [{ key: "A", de: "Option", en: "Option", richtig: true }], quellen: []
  };
  const caseStudy = {
    id: "synthetic-case", titel: { de: "Fallstudie", en: "Case Study" },
    uebersicht: { de: "Einleitung ohne Leerzeile\n# Ebene 1 <img src=x>\n## Ebene 2\n### Ebene 3\n#### vier\n#kein Abstand\n```md\n# bleibt Code\n<script>bad</script>\n```", en: "Overview" },
    umgebung: { de: "", en: "" }, anforderungen: { de: "", en: "" }
  };
  const session = createSession({ modus: "lernmodus", pruefung: "AI-103", questions: [q] });
  const html = renderApp({
    state, view: "session", session, allQuestions: [q], activeQuestions: [q], weakQuestions: [],
    caseStudiesMap: new Map([[caseStudy.id, caseStudy]]), lastSummary: null, ui: { flash: null }
  });

  assert.match(html, /Einleitung ohne Leerzeile<\/p><h1>Ebene 1 &lt;img src=x&gt;<\/h1>/);
  assert.match(html, /<h2>Ebene 2<\/h2>/);
  assert.match(html, /<h3>Ebene 3<\/h3>/);
  assert.match(html, /#### vier/);
  assert.match(html, /#kein Abstand/);
  assert.match(html, /<pre class="stem-code"><code># bleibt Code\n&lt;script&gt;bad&lt;\/script&gt;<\/code><\/pre>/);
  assert.doesNotMatch(html, /<script>bad<\/script>/);
});

function get(port, p) {
  return new Promise((resolve, reject) => {
    http.get({ host: "127.0.0.1", port, path: p }, (res) => {
      res.resume();
      res.on("end", () => resolve(res.statusCode));
    }).on("error", reject);
  });
}

test("Server: Symlink aus dem Projektordner heraus wird abgewiesen", async (t) => {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), "et-sym-"));
  const root = path.join(base, "root");
  const outside = path.join(base, "outside");
  fs.mkdirSync(root);
  fs.mkdirSync(outside);
  fs.writeFileSync(path.join(root, "index.html"), "ok");
  fs.writeFileSync(path.join(outside, "geheim.txt"), "geheim");
  try {
    fs.symlinkSync(outside, path.join(root, "link"), "junction");
  } catch {
    t.skip("Symlink/Junction nicht anlegbar");
    return;
  }
  const server = createStaticServer(root);
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const port = server.address().port;
  try {
    assert.equal(await get(port, "/index.html"), 200);
    assert.equal(await get(port, "/link/geheim.txt"), 403);
  } finally {
    await new Promise((r) => server.close(r));
    fs.rmSync(base, { recursive: true, force: true });
  }
});
