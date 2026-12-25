import test from "node:test";
import assert from "node:assert/strict";
import { PassThrough } from "node:stream";
import { once } from "node:events";
import { createStaticServer } from "../server.mjs";
import { chunks } from "../src/ui/readfree.js";
import { STARTER_PACKS_BY_EXAM } from "../src/data/ai103-starter.js";
import { createInitialState, getQuestionsForProfile } from "../src/domain/storage.js";
import { createSession, revealCurrentAnswer } from "../src/domain/session.js";
import { renderApp } from "../src/ui/render.js";

test("readFREE nur beim Üben, Lösung erst nach Auflösung", () => {
  const state = createInitialState();
  const questions = getQuestionsForProfile(state, "AI-103", STARTER_PACKS_BY_EXAM);
  const view = session => renderApp({state, session, view:"session", ui:{}});
  const session = modus => createSession({modus, pruefung:"AI-103", questions});
  const study = session("lernmodus");
  assert.doesNotMatch(view(session("simulation")), /data-read/);
  assert.match(view(study), /data-read="task"/);
  assert.match(view(study), /data-read="draft"/);
  assert.doesNotMatch(view(study), /data-read="solution"/);
  assert.match(view(revealCurrentAnswer(study).session), /data-read="solution"/);
});

test("Vorleseabschnitte ohne URLs und ohne Textverlust", () => {
  const text = "Was ist das? Hier folgt ein längerer Satz. ".repeat(100);
  const parts = chunks(text + "https://example.org/");
  assert.ok(parts.every(s => s.length <= 750));
  assert.equal(parts.join(" "), text.trim());
});

test("readFREE prüft Origin, Stimme und Länge, übergibt UTF-8 per stdin", async t => {
  const calls = [];
  const server = createStaticServer(undefined, {execFileImpl(command, args, options, done) {
    const stdin = new PassThrough();
    stdin.once("data", data => {
      calls.push([args.at(-1), data.toString(), options.shell]);
      done(null, Buffer.from([1,2,3]));
    });
    return {stdin};
  }});
  server.listen(0,"127.0.0.1");
  await once(server,"listening");
  t.after(() => server.close());
  const base = "http://127.0.0.1:" + server.address().port;
  const post = (voice, text="Übung", origin=base) => fetch(base+"/api/vorlesen", {
    method:"POST", headers:{origin,"Content-Type":"application/json"}, body:JSON.stringify({voice,text})
  });
  assert.equal((await post("klaus","Test","https://example.org")).status,403);
  assert.equal((await post("other")).status,400);
  assert.equal((await post("klaus","x".repeat(1601))).status,400);
  assert.equal(calls.length,0);
  for (const voice of ["klaus","sadaltager","erinome"]) {
    const r = await post(voice);
    assert.equal(r.status,200);
    assert.equal(r.headers.get("content-type"),voice==="klaus"?"audio/mpeg":"audio/wav");
    assert.deepEqual([...new Uint8Array(await r.arrayBuffer())],[1,2,3]);
    assert.deepEqual(calls.at(-1),[voice,"Übung",false]);
  }
});

test("readFREE gewichtet Wortlänge, Satzzeichen und Blockgrenzen", async () => {
  const { wordTimeline, wordIndex } = await import("../src/ui/readfree.js");
  const words = wordTimeline("Ein Wort, dann Ende.");
  assert.deepEqual(words.map(w => w.end), [4, 12, 17, 27]);
  assert.equal(wordIndex(words, NaN), 0);
  assert.equal(wordIndex(words, 0.3), 1);
  assert.equal(wordIndex(words, 0.6), 2);
  assert.equal(wordIndex(words, 1), 3);
  assert.equal(wordIndex([], 0), -1);
});

test("Mitlesen verbindet Wörter über Textteile, trennt aber Blöcke und Umbrüche", async () => {
  const { wordSpans } = await import("../src/ui/readfree.js");
  const p = {}, h = {}, li = {};
  const words = pieces => wordSpans(pieces).map(w => w.word);
  // <p>mit <mark>Python berechnen</mark>.</p>
  const spans = wordSpans([{text:"mit ", block:p}, {text:"Python berechnen", block:p}, {text:".", block:p}]);
  assert.deepEqual(spans.map(w => w.word), ["mit", "Python", "berechnen."]);
  assert.deepEqual({...spans[2], block:0}, {word:"berechnen.", block:0, from:1, start:7, to:2, end:1});
  // <h4>Szenario</h4><li>Passende Tools</li>
  assert.deepEqual(words([{text:"Szenario", block:h}, {text:"Passende Tools", block:li}]), ["Szenario", "Passende", "Tools"]);
  // Zeile 1<br>Zeile 2 und ausgelassene Elemente kommen als Leerzeichen an
  assert.deepEqual(words([{text:"eins", block:p}, {text:" "}, {text:"zwei", block:p}]), ["eins", "zwei"]);
  assert.deepEqual(words([]), []);
});

test("Vorlesetempo bleibt im Bereich, Regler statt Mitlesefenster", async () => {
  const { readSpeed } = await import("../src/ui/readfree.js");
  assert.deepEqual(["1.3", 0.1, 9, null, "", "abc"].map(readSpeed), [1.3, 0.6, 2, 1, 1, 1]);
  const state = createInitialState();
  const questions = getQuestionsForProfile(state, "AI-103", STARTER_PACKS_BY_EXAM);
  const html = renderApp({state, session:createSession({modus:"lernmodus", pruefung:"AI-103", questions}), view:"session", ui:{}});
  assert.match(html, /<input type="range"[^>]*min="0\.6"[^>]*max="2"[^>]*data-read-speed/);
  assert.doesNotMatch(html, /data-read-along/);
});
