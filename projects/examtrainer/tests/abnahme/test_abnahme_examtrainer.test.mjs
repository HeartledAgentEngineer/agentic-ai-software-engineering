import test from "node:test";
import assert from "node:assert/strict";
import { createStaticServer } from "../../server.mjs";
import { renderApp } from "../../src/ui/render.js";
import { createInitialState, getQuestionsForProfile, getCaseStudiesForProfile } from "../../src/domain/storage.js";
import { STARTER_PACKS_BY_EXAM } from "../../src/data/ai103-starter.js";
import { selectWeaknessQuestions } from "../../src/domain/session.js";

test("Abnahme: Lokaler HTTP-Server liefert index.html, CSS, JS und PWA-Manifest mit korrekten Headern aus", async () => {
  const server = createStaticServer();
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address();
  const base = `http://127.0.0.1:${port}`;

  try {
    const htmlRes = await fetch(`${base}/`);
    assert.equal(htmlRes.status, 200);
    const html = await htmlRes.text();
    assert.ok(html.includes("<title>ExamTrainer"));
    assert.ok(html.includes("?v="), "Cache-Busting ?v= Parameter in index.html erwartet");

    const cssRes = await fetch(`${base}/src/styles.css`);
    assert.equal(cssRes.status, 200);
    assert.ok(cssRes.headers.get("content-type").includes("text/css"));

    const jsRes = await fetch(`${base}/src/ui/app.js`);
    assert.equal(jsRes.status, 200);
    assert.ok(jsRes.headers.get("content-type").includes("javascript"));

    const manifestRes = await fetch(`${base}/manifest.webmanifest`);
    assert.equal(manifestRes.status, 200);
    const manifest = await manifestRes.json();
    assert.equal(manifest.short_name, "ExamTrainer");

    // Path-Traversal-, Nullbyte- und Bad-Encoding-Schutz
    const traversalRes = await fetch(`${base}/..%2F..%2FAGENTS.md`);
    assert.ok(traversalRes.status === 403 || traversalRes.status === 404);

    const badEncodingRes = await fetch(`${base}/%E0%A4%A`);
    assert.equal(badEncodingRes.status, 400);

    const nullByteRes = await fetch(`${base}/index.html%00.txt`);
    assert.equal(nullByteRes.status, 400);
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }
});

test("Abnahme: AI-200 und AI-300 starten ehrlich als leere importierbare Profile ohne gefälschte Beispielwerte", () => {
  for (const examCode of ["AI-200", "AI-300"]) {
    const state = { ...createInitialState(), activeExam: examCode };
    const allQ = getQuestionsForProfile(state, examCode, STARTER_PACKS_BY_EXAM);
    assert.equal(allQ.length, 0);

    const html = renderApp({
      state,
      view: "home",
      session: null,
      allQuestions: allQ,
      activeQuestions: allQ,
      weakQuestions: [],
      caseStudiesMap: getCaseStudiesForProfile(state, examCode, STARTER_PACKS_BY_EXAM),
      lastSummary: null,
      ui: {}
    });

    assert.ok(html.includes(`Profil ${examCode} enthält noch keine Fragen`));
    assert.ok(html.includes("0 von 2"));
    assert.ok(html.includes("<header") && html.includes("<nav") && html.includes("<main") && html.includes("<footer"));
  }
});

test("Abnahme: Startseite AI-103 rendert alle 4 Modi, echte 0-Startwerte und eindeutige Button-IDs", () => {
  const state = createInitialState();
  const allQ = getQuestionsForProfile(state, "AI-103", STARTER_PACKS_BY_EXAM);
  const html = renderApp({
    state,
    view: "home",
    session: null,
    allQuestions: allQ,
    activeQuestions: allQ,
    weakQuestions: selectWeaknessQuestions(allQ, {}, 12),
    caseStudiesMap: getCaseStudiesForProfile(state, "AI-103", STARTER_PACKS_BY_EXAM),
    lastSummary: null,
    ui: {}
  });

  for (const id of [
    'id="btn-start-simulation"',
    'id="btn-start-learn"',
    'id="btn-start-weakness"',
    'id="btn-open-trainer"',
    'id="btn-cert-AI-103"',
    'id="btn-cert-AI-200"',
    'id="btn-cert-AI-300"'
  ]) {
    assert.ok(html.includes(id), `Erwartete eindeutige ID fehlt: ${id}`);
  }
  assert.ok(html.includes("Noch keine Fehlermuster erfasst"));
});
