import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { EventEmitter } from "node:events";
import { PassThrough } from "node:stream";
import { createStaticServer } from "../server.mjs";
import { renderApp } from "../src/ui/render.js";
import { createInitialState } from "../src/domain/storage.js";
import { createSession, recordAnswer, revealCurrentAnswer } from "../src/domain/session.js";
import { STARTER_PACKS_BY_EXAM } from "../src/data/ai103-starter.js";
import { summarizeBewertungen } from "../src/domain/erklaerbilanz.js";

function fakeBridge(calls) {
  return (executable, args, options, callback) => {
    const child = new EventEmitter();
    child.stdin = new PassThrough();
    child.kill = () => true;
    const call = { args, stdin: "" };
    child.stdin.on("data", (chunk) => { call.stdin += chunk.toString("utf-8"); });
    child.stdin.on("finish", () => {
      calls.push(call);
      queueMicrotask(() => callback(null, JSON.stringify({ ok: true, status: "eingereiht", meldung: "Synthetisch eingereiht." }), ""));
    });
    return child;
  };
}

const QUESTION = {
  id: "synthetic-lw-1",
  form: "einzel",
  text: "SYNTHETIC_SCENARIO",
  frage: "SYNTHETIC_QUESTION",
  optionen: [
    { key: "A", de: "OPTION_A", en: "OPTION_A", richtig: true },
    { key: "B", de: "OPTION_B", en: "OPTION_B", richtig: false }
  ],
  merksatz: "MEMORY_AID"
};

async function withServer(fn) {
  const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), "examtrainer-lw-"));
  const calls = [];
  const server = createStaticServer(undefined, { dataDir, execFileImpl: fakeBridge(calls) });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const base = `http://127.0.0.1:${server.address().port}`;
  try {
    await fn({ base, calls, dataDir });
  } finally {
    await new Promise((resolve) => server.close(resolve));
    fs.rmSync(dataDir, { recursive: true, force: true });
  }
}

async function sync(base, modus) {
  const res = await fetch(`${base}/api/current`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Origin: base },
    body: JSON.stringify({
      view: "session", activeExam: "AI-103", language: "de", modus,
      questionIndex: 0, totalQuestions: 1, revealed: false, userAnswer: "B", question: QUESTION
    })
  });
  return (await res.json()).snapshotToken;
}

async function einreichen(base, token, begruendung) {
  return fetch(`${base}/api/an-chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Origin: base, "If-Match": token },
    body: JSON.stringify({ ziel: "claude", begruendung })
  });
}

test("Lösungsweg: Einreichen schickt Erklärung + Musterlösung an die KI, Bewertung kommt lokal zurück", async () => {
  await withServer(async ({ base, calls, dataDir }) => {
    const res = await einreichen(base, await sync(base, "lernmodus"), "Signalwort X zeigt auf B, weil A nur Y kann.");
    assert.equal(res.status, 200);
    const data = await res.json();
    assert.match(data.auftrag, /^lw-[A-Za-z0-9_-]+$/);
    assert.equal(calls.length, 1);
    const nachricht = JSON.parse(calls[0].stdin).nachricht;
    assert.match(nachricht, /Lösungsweg prüfen/);
    assert.match(nachricht, /Signalwort X zeigt auf B/);
    assert.match(nachricht, /Richtige Option\(en\): A: OPTION_A/);
    assert.match(nachricht, new RegExp(data.auftrag));
    assert.match(nachricht, /\/api\/bewertung/);
    assert.doesNotMatch(nachricht, /Lösungen und Bewertungen sind ausgeschlossen/);

    let liste = (await (await fetch(`${base}/api/bewertungen?exam=AI-103`)).json()).bewertungen;
    assert.equal(liste.length, 1);
    assert.equal(liste[0].status, "offen");
    assert.equal(liste[0].questionId, "synthetic-lw-1");

    // Agent schreibt zurück (wie curl: ohne Origin)
    const bewertung = await fetch(`${base}/api/bewertung`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ auftrag: data.auftrag, urteil: "falsch", tiefe: 2, thema: "Agenten & Workflows", feedback: "A ist richtig, weil …", luecken: ["Unterschied A/B"] })
    });
    assert.equal(bewertung.status, 200);
    liste = (await (await fetch(`${base}/api/bewertungen`)).json()).bewertungen;
    assert.equal(liste[0].status, "bewertet");
    assert.equal(liste[0].bewertung.tiefe, 2);
    assert.deepEqual(liste[0].bewertung.luecken, ["Unterschied A/B"]);
    assert.ok(fs.existsSync(path.join(dataDir, "bewertungen.json")));
  });
});

test("Lösungsweg: Simulation, zu kurze Erklärung, ungültige und fremde Bewertungen werden abgewiesen", async () => {
  await withServer(async ({ base, calls }) => {
    assert.equal((await einreichen(base, await sync(base, "simulation"), "Eine ausreichend lange Erklärung.")).status, 409);
    assert.equal((await einreichen(base, await sync(base, "lernmodus"), "kurz")).status, 400);
    assert.equal(calls.length, 0);

    const post = (body, headers = {}) => fetch(`${base}/api/bewertung`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...headers },
      body: JSON.stringify(body)
    });
    const gut = { auftrag: "lw-unbekannt123", urteil: "richtig", tiefe: 3, thema: "Sonstiges", feedback: "ok" };
    assert.equal((await post(gut)).status, 404);
    assert.equal((await post({ ...gut, tiefe: 7 })).status, 400);
    assert.equal((await post({ ...gut, urteil: "super" })).status, 400);
    assert.equal((await post({ ...gut, extra: 1 })).status, 400);
    assert.equal((await post(gut, { Origin: "https://evil.example" })).status, 403);
  });
});

test("Erklär-Bilanz: neueste Bewertung je Frage zählt, schwächste Themen zuerst", () => {
  const e = (q, thema, urteil, tiefe, zeit) => ({ exam: "AI-103", questionId: q, status: "bewertet", bewertung: { thema, urteil, tiefe, bewertetAm: zeit, luecken: [] } });
  const bilanz = summarizeBewertungen([
    e("q1", "RAG & Azure AI Search", "falsch", 1, "2026-12-15T10:00:00Z"),
    e("q1", "RAG & Azure AI Search", "richtig", 3, "2026-12-15T11:00:00Z"),
    e("q2", "Agenten & Workflows", "teilweise", 2, "2026-12-15T10:00:00Z"),
    e("q3", "Agenten & Workflows", "richtig", 4, "2026-12-15T10:00:00Z"),
    { exam: "AI-103", questionId: "q4", status: "offen" },
    { ...e("q5", "Sonstiges", "falsch", 0, "2026-12-15T10:00:00Z"), exam: "AI-200" }
  ], "AI-103");
  assert.equal(bilanz.anzahl, 3);
  assert.equal(bilanz.themen[0].thema, "Agenten & Workflows");
  assert.equal(bilanz.themen[0].quote, 50);
  assert.equal(bilanz.themen[0].tiefeSchnitt, 3);
  assert.equal(bilanz.themen[1].quote, 100);
  assert.deepEqual(bilanz.nacharbeiten.map((n) => n.questionId), ["q2"]);
});

test("Oberfläche: Reiter heißt „Fragen & Daten“, Lösungsweg-Feld nur außerhalb der Simulation, Bewertung escaped", () => {
  const state = createInitialState();
  const questions = STARTER_PACKS_BY_EXAM["AI-103"].fragen.slice(0, 2);
  const base = { state, view: "session", allQuestions: questions, activeQuestions: questions, availablePacks: [], weakQuestions: [], caseStudiesMap: new Map(), lastSummary: null };
  const ui = {
    flash: null, anChatTarget: "codex", anChatSending: false, anChatStatus: null, loesungsweg: {},
    bewertungen: [{
      exam: "AI-103", questionId: questions[0].id, ziel: "codex", begruendung: "Meine <b>Idee</b>", erstelltAm: "2026-12-15T10:00:00Z", status: "bewertet",
      bewertung: { urteil: "teilweise", tiefe: 2, thema: "Sonstiges", feedback: "Fast <script>x</script>", luecken: ["Köder B"], bewertetAm: "2026-12-15T10:05:00Z" }
    }]
  };
  const lern = renderApp({ ...base, session: createSession({ pruefung: "AI-103", modus: "lernmodus", questions }), ui });
  assert.match(lern, /Fragen &amp; Daten/);
  assert.doesNotMatch(lern, /Hermes &amp; Daten|Hermes-Rückkanal/);
  assert.match(lern, /id="input-loesungsweg"/);
  assert.match(lern, /Einreichen &amp; auflösen → Codex/);
  // #83: Solange die Frage offen ist (auch nach „Neu versuchen“), bleiben frühere Bewertungen verborgen.
  assert.doesNotMatch(lern, /Tiefe 2\/4/);

  // Nach dem Auflösen: Eingabefeld weg, neueste Bewertung offen, frühere eingeklappt, alles escaped.
  const frueher = {
    ...ui.bewertungen[0], erstelltAm: "2026-12-14T10:00:00Z",
    bewertung: { ...ui.bewertungen[0].bewertung, urteil: "falsch", tiefe: 1, feedback: "Alter Versuch" }
  };
  const uiZwei = { ...ui, bewertungen: [frueher, ...ui.bewertungen] };
  let s = createSession({ pruefung: "AI-103", modus: "lernmodus", questions });
  s = recordAnswer(s, questions[0].id, ["A"]).session;
  s = revealCurrentAnswer(s).session;
  const aufgeloest = renderApp({ ...base, session: s, ui: uiZwei });
  assert.doesNotMatch(aufgeloest, /id="input-loesungsweg"/);
  assert.match(aufgeloest, /Tiefe 2\/4/);
  assert.match(aufgeloest, /Fast &lt;script&gt;/);
  assert.doesNotMatch(aufgeloest, /<script>x<\/script>/);
  assert.match(aufgeloest, /<details id="loesungsweg-frueher"[^>]*><summary class="small">Frühere Erklärungen \(1\)<\/summary>[\s\S]*Alter Versuch/);
  assert.ok(aufgeloest.indexOf("Fast &lt;script&gt;") < aufgeloest.indexOf("Alter Versuch"), "neueste Bewertung steht vor den früheren");

  const sim = renderApp({ ...base, session: createSession({ pruefung: "AI-103", modus: "simulation", questions }), ui });
  assert.doesNotMatch(sim, /id="input-loesungsweg"/);

  const daten = renderApp({ ...base, view: "hermes", session: null, ui: { ...ui, importErrors: [] } });
  assert.doesNotMatch(daten, /Hermes-Rückkanal|Rückkanal-Paket/);

  const auswertung = renderApp({ ...base, view: "auswertung", session: null, ui });
  assert.match(auswertung, /Erklär-Bilanz \(AI-103\)/);
  assert.match(auswertung, /Gezielt nacharbeiten/);
});

test("Oberfläche: Standard-Erklärung wird eingeklappt sobald eine KI-Bewertung vorliegt", () => {
  const state = createInitialState();
  const qMitErklaerung = {
    ...STARTER_PACKS_BY_EXAM["AI-103"].fragen[0],
    erklaerungText: "Ausführliche Standard-Erklärung aus dem Paket."
  };
  const base = {
    state,
    view: "session",
    allQuestions: [qMitErklaerung],
    activeQuestions: [qMitErklaerung],
    availablePacks: [],
    weakQuestions: [],
    caseStudiesMap: new Map(),
    lastSummary: null
  };
  let s = createSession({ pruefung: "AI-103", modus: "lernmodus", questions: [qMitErklaerung] });
  s = recordAnswer(s, qMitErklaerung.id, ["A"]).session;
  s = revealCurrentAnswer(s).session;

  const uiOhneKi = { flash: null, anChatTarget: "agy", anChatSending: false, anChatStatus: null, loesungsweg: {}, bewertungen: [] };
  const htmlOhneKi = renderApp({ ...base, session: s, ui: uiOhneKi });
  assert.doesNotMatch(htmlOhneKi, /id="default-erklaerung-details"/);
  assert.match(htmlOhneKi, /Ausführliche Standard-Erklärung aus dem Paket\./);

  const uiMitKi = {
    ...uiOhneKi,
    bewertungen: [{
      exam: "AI-103",
      questionId: qMitErklaerung.id,
      ziel: "agy",
      begruendung: "Meine Begründung",
      erstelltAm: "2026-12-16T20:15:00Z",
      status: "bewertet",
      bewertung: { urteil: "richtig", tiefe: 3, thema: "Sonstiges", feedback: "Sehr gut.", luecken: [], bewertetAm: "2026-12-16T20:15:10Z" }
    }]
  };
  const htmlMitKi = renderApp({ ...base, session: s, ui: uiMitKi });
  assert.match(htmlMitKi, /<details id="default-erklaerung-details" class="callout">/);
  assert.match(htmlMitKi, /Standard-Erklärung anzeigen/);
  assert.match(htmlMitKi, /Ausführliche Standard-Erklärung aus dem Paket\./);
});

test("Meldungen stehen beim auslösenden Knopf der Frage statt oben auf der Seite (#328)", () => {
  const state = createInitialState();
  const questions = STARTER_PACKS_BY_EXAM["AI-103"].fragen.slice(0, 2);
  const id = questions[0].id;
  const base = { state, view: "session", allQuestions: questions, activeQuestions: questions, availablePacks: [], weakQuestions: [], caseStudiesMap: new Map(), lastSummary: null };
  const offen = createSession({ pruefung: "AI-103", modus: "lernmodus", questions });
  const geloest = revealCurrentAnswer(recordAnswer(offen, id, ["A"]).session).session;
  const zeige = (session, ui) => renderApp({ ...base, session, ui: { flash: null, anChatStatus: null, loesungsweg: {}, bewertungen: [], ...ui } });
  const nach = (html, knopf, text) => html.indexOf(text) > html.indexOf(knopf) && html.split(text).length === 2;

  const fehler = { type: "error", message: "MELDUNG", ort: "eingabe", questionId: id };
  const status = { ok: false, status: "fehler", text: "MELDUNG", ort: "eingabe", questionId: id };
  for (const ui of [{ flash: fehler }, { anChatStatus: status }]) {
    assert.ok(nach(zeige(offen, ui), 'id="btn-submit-loesungsweg"', "MELDUNG"));
    assert.ok(nach(zeige(geloest, ui), 'id="btn-submit-rueckfrage"', "MELDUNG"));
  }
  const aufloesen = zeige(offen, { flash: { ...fehler, ort: "aktionen" } });
  assert.ok(nach(aufloesen, 'id="btn-submit-loesungsweg"', "MELDUNG"));
  assert.ok(aufloesen.indexOf("MELDUNG") < aufloesen.indexOf('id="btn-reveal"'));
  // Andere Frage: keine fremde Meldung. Ohne Ort: wie bisher oben.
  assert.doesNotMatch(zeige(offen, { flash: { ...fehler, questionId: "andere" } }), /MELDUNG/);
  const oben = zeige(offen, { flash: { type: "success", message: "MELDUNG" } });
  assert.ok(oben.indexOf("MELDUNG") < oben.indexOf('id="btn-submit-loesungsweg"'));
});

test("Lokale Zwischenmeldung bleibt am Auftrag und kann keine fertige Bewertung überschreiben", async () => {
  await withServer(async ({base, calls}) => {
    const res = await einreichen(base, await sync(base,"lernmodus"), "Signalwort X zeigt auf B, weil A nur Y kann.");
    const {auftrag} = await res.json();
    const url = base + "/api/fortschritt/" + auftrag + "/";
    const post = (phase,headers={}) => fetch(url + phase,{method:"POST",headers});
    assert.ok(JSON.parse(calls[0].stdin).nachricht.includes(url+"arbeitet"));
    assert.equal((await post("arbeitet",{Origin:"https://example.org"})).status,403);
    assert.equal((await post("arbeitet")).status,200);
    assert.equal((await post("recherchiert")).status,200);
    assert.equal((await post("abgeholt")).status,200);
    assert.equal((await fetch(base+"/api/fortschritt/lw-000000000000/arbeitet",{method:"POST"})).status,404);
    const [item] = (await (await fetch(base+"/api/bewertungen")).json()).bewertungen;
    assert.equal(item.phase,"recherchiert");
    assert.ok(Date.parse(item.signalAm));
    const done = await fetch(base+"/api/bewertung",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({auftrag,urteil:"richtig",tiefe:3,thema:"Agenten & Workflows",feedback:"Richtig erklärt.",luecken:[]})});
    assert.equal(done.status,200);
    assert.equal((await post("arbeitet")).status,409);
  });
});

test("Zeit allein simuliert keine Aktivität", async () => {
  const {progressText} = await import("../src/ui/progress.js");
  const e = {status:"offen",erstelltAm:new Date(0).toISOString(),versand:"eingereiht"};
  assert.match(progressText(e,30000),/Eingereiht.*30 s.*keine Arbeitsbestätigung/);
  const active = {...e,phase:"arbeitet",signalAm:e.erstelltAm};
  assert.match(progressText(active,2000),/In Bearbeitung/);
  assert.match(progressText(active,91000),/unbekannt/);
  assert.match(progressText({...active,status:"bewertet"}),/Antwort angekommen/);
});

test("Fortschritt nur an der aktuellen Lernfrage, ohne fremde Meldungen", () => {
  const state = createInitialState();
  const questions = STARTER_PACKS_BY_EXAM["AI-103"].fragen.slice(0,2);
  const view = modus => {
    const session = createSession({pruefung:"AI-103", modus, questions});
    const ui = {bewertungen:[session.questions[0].id, "other"].map((questionId,i) => ({
      questionId, ziel:"claude", auftrag:"test"+i, status:"offen", phase:"recherchiert",
      erstelltAm:new Date().toISOString(), signalAm:new Date().toISOString()
    }))};
    return renderApp({state, session, view:"session",ui,caseStudiesMap:new Map()});
  };
  assert.match(view("lernmodus"),/data-job-progress="test0".*Recherchiert/);
  assert.doesNotMatch(view("lernmodus"),/data-job-progress="test1"/);
  assert.doesNotMatch(view("simulation"),/data-job-progress/);
});
