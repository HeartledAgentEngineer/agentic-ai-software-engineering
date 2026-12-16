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
