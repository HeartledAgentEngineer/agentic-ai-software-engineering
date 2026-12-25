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
import { createSession } from "../src/domain/session.js";
import { STARTER_PACKS_BY_EXAM } from "../src/data/ai103-starter.js";

test("Frage-an-KI-Sync gibt Origin-gebundenen Einmalbeleg für einen Fake-Versand", async () => {
  const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), "examtrainer-an-chat-"));
  const calls = [];
  const execFileImpl = (executable, args, options, callback) => {
    const child = new EventEmitter();
    child.stdin = new PassThrough();
    child.kill = () => true;
    const call = { executable, args, options, stdin: "" };
    child.stdin.on("data", (chunk) => { call.stdin += chunk.toString("utf-8"); });
    child.stdin.on("finish", () => {
      calls.push(call);
      queueMicrotask(() => callback(null, JSON.stringify({ ok: true, status: "zugestellt", meldung: "Synthetisch zugestellt." }), ""));
    });
    return child;
  };
  const server = createStaticServer(undefined, { dataDir, execFileImpl });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const base = `http://127.0.0.1:${server.address().port}`;

  try {
    const sync = await fetch(`${base}/api/current`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Origin: base },
      body: JSON.stringify({
        view: "session",
        activeExam: "AI-103",
        language: "de",
        modus: "simulation",
        questionIndex: 0,
        totalQuestions: 1,
        revealed: false,
        question: {
          id: "synthetic-question-1",
          form: "einzel",
          text: "SYNTHETIC_SCENARIO",
          frage: "SYNTHETIC_QUESTION",
          optionen: [{ key: "A", de: "VISIBLE_OPTION", en: "VISIBLE_OPTION", richtig: true, erklaerung: "SPOILER_ANSWER" }],
          merksatz: "SPOILER_MEMORY_AID"
        }
      })
    });
    assert.equal(sync.status, 200);
    const syncBody = await sync.json();
    assert.equal(typeof syncBody.snapshotToken, "string", "same-origin sync stellt Snapshot-Beleg aus");
    assert.match(syncBody.snapshotToken, /^[A-Za-z0-9_-]{32,}$/);

    const sent = await fetch(`${base}/api/an-chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Origin: base,
        "If-Match": syncBody.snapshotToken
      },
      body: JSON.stringify({ ziel: "codex" })
    });
    assert.equal(sent.status, 200);
    assert.equal((await sent.json()).status, "zugestellt");
    assert.equal(calls.length, 1);
    assert.equal(calls[0].args.at(-1), "codex");
    assert.equal(JSON.stringify(JSON.parse(calls[0].stdin)), calls[0].stdin);
    assert.deepEqual(Object.keys(JSON.parse(calls[0].stdin)), ["nachricht"]);
    assert.match(calls[0].stdin, /SYNTHETIC_SCENARIO/);
    assert.match(calls[0].stdin, /SYNTHETIC_QUESTION/);
    assert.match(calls[0].stdin, /VISIBLE_OPTION/);
    assert.doesNotMatch(calls[0].stdin, /SPOILER_ANSWER|SPOILER_MEMORY_AID/);

    const replay = await fetch(`${base}/api/an-chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Origin: base,
        "If-Match": syncBody.snapshotToken
      },
      body: JSON.stringify({ ziel: "codex" })
    });
    assert.equal(replay.status, 409);
    assert.equal(calls.length, 1);
  } finally {
    await new Promise((resolve) => server.close(resolve));
    fs.rmSync(dataDir, { recursive: true, force: true });
  }
});

test("Fremd-Origin, Origin null und fehlender Origin erhalten keinen Sendebeleg", async () => {
  const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), "examtrainer-an-chat-origin-"));
  const server = createStaticServer(undefined, { dataDir });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const base = `http://127.0.0.1:${server.address().port}`;

  try {
    const foreign = await fetch(`${base}/api/current`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Origin: `http://localhost:${server.address().port}` },
      body: JSON.stringify({ view: "session", question: { id: "synthetic" } })
    });
    assert.equal(foreign.status, 200);
    assert.equal((await foreign.json()).snapshotToken, undefined);

    for (const origin of ["null", `http://localhost:${server.address().port}`, undefined]) {
      const headers = { "Content-Type": "application/json", "If-Match": "synthetic-proof" };
      if (origin !== undefined) headers.Origin = origin;
      const rejected = await fetch(`${base}/api/an-chat`, {
        method: "POST",
        headers,
        body: JSON.stringify({ ziel: "codex" })
      });
      assert.equal(rejected.status, 403, `Origin ${String(origin)} wird abgewiesen`);
    }
  } finally {
    await new Promise((resolve) => server.close(resolve));
    fs.rmSync(dataDir, { recursive: true, force: true });
  }
});

test("Neuer Kontext-Sync entwertet den alten Snapshot-Beleg vor jedem Versand", async () => {
  const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), "examtrainer-an-chat-snapshot-"));
  let bridgeCalls = 0;
  const execFileImpl = (executable, args, options, callback) => {
    bridgeCalls += 1;
    const child = new EventEmitter();
    child.stdin = new PassThrough();
    child.kill = () => true;
    child.stdin.on("finish", () => queueMicrotask(() => callback(null, JSON.stringify({ ok: true, status: "zugestellt", meldung: "synthetisch" }), "")));
    return child;
  };
  const server = createStaticServer(undefined, { dataDir, execFileImpl });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const base = `http://127.0.0.1:${server.address().port}`;

  const syncContext = async (text) => {
    const response = await fetch(`${base}/api/current`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Origin: base },
      body: JSON.stringify({ view: "session", activeExam: "AI-103", modus: "lernmodus", question: { id: "synthetic", text, frage: "synthetic?" } })
    });
    return response.json();
  };

  try {
    const first = await syncContext("SYNTHETIC_OLD_CONTEXT");
    const second = await syncContext("SYNTHETIC_NEW_CONTEXT");
    assert.equal(typeof first.snapshotToken, "string");
    assert.equal(typeof second.snapshotToken, "string");
    assert.notEqual(first.snapshotToken, second.snapshotToken);

    const stale = await fetch(`${base}/api/an-chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Origin: base, "If-Match": first.snapshotToken },
      body: JSON.stringify({ ziel: "codex" })
    });
    assert.equal(stale.status, 409);
    assert.equal(bridgeCalls, 0);
  } finally {
    await new Promise((resolve) => server.close(resolve));
    fs.rmSync(dataDir, { recursive: true, force: true });
  }
});

test("Session-UI rendert Zielwahl (Claude/Codex/Hermes), Frage-an-KI-Button und escaped Statusmeldung", () => {
  const state = createInitialState();
  const questions = STARTER_PACKS_BY_EXAM["AI-103"].fragen.slice(0, 2);
  const session = createSession({ pruefung: "AI-103", modus: "lernmodus", questions });
  const html = renderApp({
    state,
    view: "session",
    session,
    allQuestions: questions,
    activeQuestions: questions,
    availablePacks: [],
    weakQuestions: [],
    caseStudiesMap: new Map(),
    lastSummary: null,
    ui: {
      flash: null,
      anChatTarget: "claude",
      anChatSending: false,
      anChatStatus: {
        ok: true,
        status: "zugestellt",
        questionId: questions[0].id,
        text: "Zugestellt <script>alert(1)</script>"
      }
    }
  });

  assert.match(html, /id="select-an-chat-target"/);
  assert.match(html, /value="agy"/);
  assert.match(html, /value="claude" selected/);
  assert.match(html, /value="codex"/);
  assert.match(html, /value="hermes"/);
  assert.match(html, /id="btn-send-an-chat"/);
  assert.match(html, /id="an-chat-status"/);
  assert.doesNotMatch(html, /<script>alert\(1\)<\/script>/);
  assert.match(html, /&lt;script&gt;alert\(1\)&lt;\/script&gt;/);
});

test("Auflösung bei Dropdown blendet doppelte Gesamterklärung pro Lücke aus und vermeidet Doppel-Doppelpunkt", () => {
  const state = createInitialState();
  const sharedExpl =
    "Erklärung:\nFeld 1: string\nDer Typ ist string.\nFeld 2: generate\nDie Methode ist generate.\nReferenzen:\nhttps://learn.microsoft.com/en-us/azure/ai-services/content-understanding/video/elements";
  const q = {
    id: "dd-dedup-1",
    pruefung: "AI-103",
    bereich: "Test",
    teilziel: "Test",
    kompetenz: "test",
    schwierigkeit: "mittel",
    form: "dropdown",
    text: { de: "Szenario", en: "Scenario" },
    frage: { de: "Wähle", en: "Choose" },
    codeVorlage: "type: {{0}}\nmethod: {{1}}",
    luecken: [
      { id: "g1", label: { de: "Feldwerttyp:", en: "Field value type:" }, optionen: ["string"], richtig: "string", erklaerung: { de: sharedExpl, en: sharedExpl } },
      { id: "g2", label: { de: "Feldmethode:", en: "Field method:" }, optionen: ["generate"], richtig: "generate", erklaerung: { de: sharedExpl, en: sharedExpl } }
    ],
    erklaerungText: sharedExpl,
    merksatz: { de: "Merksatz", en: "Takeaway" },
    quellen: []
  };
  const session = createSession({ pruefung: "AI-103", modus: "lernmodus", questions: [q] });
  session.answers[q.id] = { g1: "string", g2: "generate" };
  session.revealed[q.id] = {
    status: "richtig",
    erreichtePunkte: 2,
    maxPunkte: 2,
    zusammenfassung: "Alle 2 Lücken richtig.",
    details: { luecken: [{ id: "g1", ok: true, gewaehlt: "string" }, { id: "g2", ok: true, gewaehlt: "generate" }] }
  };

  const html = renderApp({
    state,
    view: "session",
    session,
    allQuestions: [q],
    activeQuestions: [q],
    availablePacks: [],
    weakQuestions: [],
    caseStudiesMap: new Map(),
    lastSummary: null,
    ui: { flash: null }
  });

  // Kein Doppel-Doppelpunkt ("Feldwerttyp::")
  assert.doesNotMatch(html, /Feldwerttyp::/);
  assert.doesNotMatch(html, /Feldmethode::/);
  // Gesamterklärung erscheint exakt EINMAL (nicht 3x!)
  const matches = html.match(/Der Typ ist string\./g) || [];
  assert.equal(matches.length, 1);
  // Kein doppeltes "Erklärung:" im Body
  assert.doesNotMatch(html, /Erklärung:<\/strong>\s*<div[^>]*>\s*<p[^>]*>Erklärung:/);
  // Strukturierte Feld-Überschriften & klickbare Referenz
  assert.match(html, /class="expl-heading"[^>]*>Feld 1: string</);
  assert.match(html, /href="https:\/\/learn\.microsoft\.com\/en-us\/azure\/ai-services\/content-understanding\/video\/elements"/);
});

test("Inline-Markdown (**fett** und `code`) in Erklärungen wird sauber und XSS-sicher gerendert", () => {
  const state = createInitialState();
  const q = {
    id: "md-inline-1",
    pruefung: "AI-103",
    bereich: "Test",
    teilziel: "Test",
    kompetenz: "test",
    schwierigkeit: "mittel",
    form: "einzel",
    text: { de: "Frage mit `AIProjectClient`", en: "Question" },
    frage: { de: "Wähle", en: "Choose" },
    optionen: [
      { key: "A", de: "Opt A", en: "Opt A", richtig: true, erklaerung: { de: "", en: "" } },
      { key: "B", de: "Opt B", en: "Opt B", richtig: false, erklaerung: { de: "", en: "" } }
    ],
    erklaerungText: "**Lösung:** **Option A** mit `DefaultAzureCredential` und **<b>kein XSS</b>**.",
    merksatz: { de: "Merksatz", en: "Takeaway" },
    quellen: []
  };
  const session = createSession({ pruefung: "AI-103", modus: "lernmodus", questions: [q] });
  session.answers[q.id] = "A";
  session.revealed[q.id] = { status: "richtig", erreichtePunkte: 1, maxPunkte: 1, zusammenfassung: "Richtig." };

  const html = renderApp({
    state,
    view: "session",
    session,
    allQuestions: [q],
    activeQuestions: [q],
    availablePacks: [],
    weakQuestions: [],
    caseStudiesMap: new Map(),
    lastSummary: null,
    ui: { flash: null }
  });

  assert.match(html, /<strong>Lösung:<\/strong> <strong>Option A<\/strong>/);
  assert.match(html, /<code>DefaultAzureCredential<\/code>/);
  assert.match(html, /<strong>&lt;b&gt;kein XSS&lt;\/b&gt;<\/strong>/);
  assert.doesNotMatch(html, /\*\*Lösung:\*\*/);
});

test("Session-Toolbar rendert Zurück/Weiter oben und Auto-Auflösen-Toggle nur im Lernmodus", () => {
  const state = createInitialState();
  const questions = STARTER_PACKS_BY_EXAM["AI-103"].fragen.slice(0, 2);
  const learnSession = createSession({ pruefung: "AI-103", modus: "lernmodus", questions });
  const learnHtml = renderApp({
    state,
    view: "session",
    session: learnSession,
    allQuestions: questions,
    activeQuestions: questions,
    availablePacks: [],
    weakQuestions: [],
    caseStudiesMap: new Map(),
    lastSummary: null,
    ui: { flash: null, autoRevealOnNext: true }
  });
  assert.match(learnHtml, /id="btn-prev-top"/);
  assert.match(learnHtml, /id="btn-next-top"/);
  assert.match(learnHtml, /id="chk-auto-reveal-next"[^>]*checked/);
  assert.match(learnHtml, /Auflösen →/);

  const simSession = createSession({ pruefung: "AI-103", modus: "simulation", questions });
  const simHtml = renderApp({
    state,
    view: "session",
    session: simSession,
    allQuestions: questions,
    activeQuestions: questions,
    availablePacks: [],
    weakQuestions: [],
    caseStudiesMap: new Map(),
    lastSummary: null,
    ui: { flash: null, autoRevealOnNext: true }
  });
  assert.match(simHtml, /id="btn-prev-top"/);
  assert.match(simHtml, /id="btn-next-top"/);
  assert.doesNotMatch(simHtml, /id="chk-auto-reveal-next"/);
});

test("Tailscale-Serve-HTTPS-Origin darf Kontext syncen, Rückfrage senden, Bewertungen lesen und Audio transkribieren", async () => {
  const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), "examtrainer-tailscale-"));
  const calls = [];
  const execFileImpl = (executable, args, options, callback) => {
    const child = new EventEmitter();
    child.stdin = new PassThrough();
    child.kill = () => true;
    const call = { args, stdin: "" };
    child.stdin.on("data", (chunk) => { call.stdin += chunk.toString("utf-8"); });
    child.stdin.on("finish", () => {
      calls.push(call);
      queueMicrotask(() => callback(null, JSON.stringify({ ok: true, status: "zugestellt", meldung: "OK" }), ""));
    });
    return child;
  };
  const transcribeAudioImpl = async (buf, mime, lang) => ({
    ok: true,
    text: `Transkribiert (${lang}, ${buf.length}B, ${mime})`,
    provider: "test"
  });
  const server = createStaticServer(undefined, { dataDir, execFileImpl, transcribeAudioImpl });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const port = server.address().port;
  const tsHost = "laptop-lenovo-yoga-530.tailba05b5.ts.net";

  const httpReq = (method, reqPath, headers, bodyBuf = null) =>
    new Promise((resolve, reject) => {
      import("node:http").then(({ default: http }) => {
        const req = http.request({ host: "127.0.0.1", port, method, path: reqPath, headers }, (res) => {
          const chunks = [];
          res.on("data", (c) => chunks.push(c));
          res.on("end", () => resolve({ status: res.statusCode, body: Buffer.concat(chunks).toString("utf-8") }));
        });
        req.on("error", reject);
        if (bodyBuf) req.write(bodyBuf);
        req.end();
      });
    });

  try {
    // 1. Unverschlüsseltes http://*.ts.net wird abgewiesen
    const httpRejected = await httpReq(
      "POST",
      "/api/transkribieren",
      { Host: tsHost, Origin: `http://${tsHost}`, "Content-Type": "audio/webm" },
      Buffer.alloc(256, 1)
    );
    assert.equal(httpRejected.status, 403);

    // 2. HTTPS über Tailscale Serve transkribiert Audio sauber
    const tr = await httpReq(
      "POST",
      "/api/transkribieren?lang=de",
      { Host: tsHost, Origin: `https://${tsHost}`, "Content-Type": "audio/webm" },
      Buffer.alloc(256, 7)
    );
    assert.equal(tr.status, 200);
    const trJson = JSON.parse(tr.body);
    assert.equal(trJson.ok, true);
    assert.match(trJson.text, /Transkribiert \(de, 256B/);

    // 3. Nicht-Audio wird mit 415 abgewiesen
    const wrongMime = await httpReq(
      "POST",
      "/api/transkribieren",
      { Host: tsHost, Origin: `https://${tsHost}`, "Content-Type": "text/plain" },
      Buffer.from("kein audio")
    );
    assert.equal(wrongMime.status, 415);

    // 4. Sync + Rückfrage über Tailscale Serve HTTPS + GET /api/bewertungen
    const sync = await httpReq(
      "POST",
      "/api/current",
      { Host: tsHost, Origin: `https://${tsHost}`, "Content-Type": "application/json" },
      Buffer.from(JSON.stringify({
        view: "session",
        activeExam: "AI-103",
        language: "de",
        modus: "lernmodus",
        questionIndex: 0,
        totalQuestions: 1,
        revealed: true,
        userAnswer: "B",
        question: { id: "q-ts-1", form: "einzel", text: "Szenario", frage: "Frage?", optionen: [{ key: "B", de: "Opt B", richtig: true }] }
      }))
    );
    assert.equal(sync.status, 200);
    const { snapshotToken } = JSON.parse(sync.body);
    assert.equal(typeof snapshotToken, "string");

    const rf = await httpReq(
      "POST",
      "/api/an-chat",
      { Host: tsHost, Origin: `https://${tsHost}`, "Content-Type": "application/json", "If-Match": snapshotToken },
      Buffer.from(JSON.stringify({ ziel: "agy", rueckfrage: "Warum scheidet Option A hier genau aus?" }))
    );
    assert.equal(rf.status, 200);
    const rfJson = JSON.parse(rf.body);
    assert.equal(rfJson.ok, true);
    assert.equal(typeof rfJson.auftrag, "string");
    assert.equal(calls.length, 1);
    assert.match(calls[0].stdin, /Rückfrage \(Erklär-Session\)/);
    assert.match(calls[0].stdin, /Warum scheidet Option A hier genau aus\?/);

    const bew = await httpReq("GET", "/api/bewertungen?exam=AI-103", { Host: tsHost, Origin: `https://${tsHost}` });
    assert.equal(bew.status, 200);
    const bewJson = JSON.parse(bew.body);
    assert.equal(bewJson.ok, true);
    assert.equal(bewJson.bewertungen.length, 1);
    assert.match(bewJson.bewertungen[0].begruendung, /\[Rückfrage\]/);
  } finally {
    await new Promise((resolve) => server.close(resolve));
    fs.rmSync(dataDir, { recursive: true, force: true });
  }
});

test("Lösungsweg-Panel rendert Mikrofon-Button und nach Auflösen das Rückfrage-Feld mit Mikrofon", () => {
  const state = createInitialState();
  const questions = STARTER_PACKS_BY_EXAM["AI-103"].fragen.slice(0, 1);
  const session = createSession({ pruefung: "AI-103", modus: "lernmodus", questions });
  const openHtml = renderApp({
    state,
    view: "session",
    session,
    allQuestions: questions,
    activeQuestions: questions,
    availablePacks: [],
    weakQuestions: [],
    caseStudiesMap: new Map(),
    lastSummary: null,
    ui: { flash: null, voiceState: "idle", voiceTarget: null, loesungsweg: {}, rueckfrage: {}, bewertungen: [] }
  });
  assert.match(openHtml, /id="btn-voice-loesungsweg"/);

  session.revealed[questions[0].id] = { status: "richtig", erreichtePunkte: 1, maxPunkte: 1, zusammenfassung: "Richtig." };
  const revealedHtml = renderApp({
    state,
    view: "session",
    session,
    allQuestions: questions,
    activeQuestions: questions,
    availablePacks: [],
    weakQuestions: [],
    caseStudiesMap: new Map(),
    lastSummary: null,
    ui: { flash: null, voiceState: "idle", voiceTarget: null, loesungsweg: {}, rueckfrage: {}, bewertungen: [] }
  });
  assert.match(revealedHtml, /id="input-rueckfrage"/);
  assert.match(revealedHtml, /id="btn-voice-rueckfrage"/);
  assert.match(revealedHtml, /id="btn-submit-rueckfrage"/);
});

test("Server-State-Sync (/api/state) speichert Lernstand atomar und liefert ihn über Tailscale HTTPS aus", async () => {
  const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), "examtrainer-state-sync-"));
  const server = createStaticServer(undefined, { dataDir });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const port = server.address().port;
  const tsHost = "laptop-lenovo-yoga-530.tailba05b5.ts.net";

  const httpReq = (method, reqPath, headers, bodyBuf = null) =>
    new Promise((resolve, reject) => {
      import("node:http").then(({ default: http }) => {
        const req = http.request({ host: "127.0.0.1", port, method, path: reqPath, headers }, (res) => {
          const chunks = [];
          res.on("data", (c) => chunks.push(c));
          res.on("end", () => resolve({ status: res.statusCode, body: Buffer.concat(chunks).toString("utf-8") }));
        });
        req.on("error", reject);
        if (bodyBuf) req.write(bodyBuf);
        req.end();
      });
    });

  try {
    // 1. Anfangs leer
    const init = await httpReq("GET", "/api/state", { Host: `127.0.0.1:${port}` });
    assert.equal(init.status, 200);
    assert.equal(JSON.parse(init.body).state, null);

    // 2. PC speichert Stand via PUT /api/state
    const pcState = createInitialState();
    pcState.profiles["AI-103"].savedSession = { modus: "lernmodus", currentIndex: 57 };
    const putRes = await httpReq(
      "PUT",
      "/api/state",
      { Host: `127.0.0.1:${port}`, Origin: `http://127.0.0.1:${port}`, "Content-Type": "application/json" },
      Buffer.from(JSON.stringify({ state: pcState }))
    );
    assert.equal(putRes.status, 200);
    assert.equal(JSON.parse(putRes.body).ok, true);

    // 3. Tablet holt denselben Stand über Tailscale HTTPS ab
    const tabletGet = await httpReq("GET", "/api/state", { Host: tsHost, Origin: `https://${tsHost}` });
    assert.equal(tabletGet.status, 200);
    const parsed = JSON.parse(tabletGet.body);
    assert.equal(parsed.state.profiles["AI-103"].savedSession.currentIndex, 57);

    // 4. Fremd-Origin wird bei PUT abgewiesen
    const foreignPut = await httpReq(
      "PUT",
      "/api/state",
      { Host: `127.0.0.1:${port}`, Origin: "https://evil.example", "Content-Type": "application/json" },
      Buffer.from(JSON.stringify({ state: pcState }))
    );
    assert.equal(foreignPut.status, 403);
  } finally {
    await new Promise((resolve) => server.close(resolve));
    fs.rmSync(dataDir, { recursive: true, force: true });
  }
});
