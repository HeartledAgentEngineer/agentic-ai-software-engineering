import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { EventEmitter } from "node:events";
import { PassThrough } from "node:stream";
import { createStaticServer } from "../server.mjs";

function fakeExecFile(antworten) {
  let nummer = 0;
  const calls = [];
  const impl = (executable, args, options, callback) => {
    const child = new EventEmitter();
    child.stdin = new PassThrough();
    child.kill = () => true;
    const call = { executable, args, options, stdin: "" };
    child.stdin.on("data", (chunk) => { call.stdin += chunk.toString("utf-8"); });
    child.stdin.on("finish", () => {
      calls.push(call);
      const naechste = antworten[Math.min(nummer, antworten.length - 1)];
      nummer += 1;
      if (naechste && naechste.art === "stdin-fehler") {
        queueMicrotask(() => child.stdin.emit("error", new Error("synthetischer Schreibfehler")));
        return;
      }
      queueMicrotask(() => callback(null, JSON.stringify(naechste), ""));
    });
    return child;
  };
  return { impl, calls };
}

const FRAGE = {
  id: "synthetic-question-1",
  form: "einzel",
  text: "SYNTHETIC_SCENARIO",
  frage: "SYNTHETIC_QUESTION",
  optionen: [{ key: "A", de: "OPTION_A", en: "OPTION_A", richtig: true, erklaerung: "ERKLAERUNG_A" }]
};

async function sync(base) {
  const res = await fetch(`${base}/api/current`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Origin: base },
    body: JSON.stringify({
      view: "session",
      activeExam: "AI-103",
      language: "de",
      modus: "lernmodus",
      questionIndex: 0,
      totalQuestions: 1,
      revealed: false,
      question: FRAGE
    })
  });
  return (await res.json()).snapshotToken;
}

test("Erfolgreicher Auftrag hebt eine frühere Sperre auf", async () => {
  const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), "examtrainer-freigabe-"));
  const { impl } = fakeExecFile([
    { art: "stdin-fehler" },
    { ok: true, status: "eingereiht", meldung: "Hermes-Auftrag gestartet." }
  ]);
  const server = createStaticServer(undefined, { dataDir, execFileImpl: impl });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const base = `http://127.0.0.1:${server.address().port}`;

  try {
    let token = await sync(base);
    const erster = await fetch(`${base}/api/an-chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Origin: base, "If-Match": token },
      body: JSON.stringify({ ziel: "hermes" })
    });
    assert.equal(erster.status, 409, "fehlgeschlagene Zustellung wird als Konflikt gemeldet");

    // Gleicher Kontext: der Knopf bleibt gesperrt, damit nichts doppelt gesendet wird.
    token = await sync(base);
    const gesperrt = await fetch(`${base}/api/an-chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Origin: base, "If-Match": token },
      body: JSON.stringify({ ziel: "hermes" })
    });
    assert.equal(gesperrt.status, 409);
    const gesperrtBody = await gesperrt.json();
    assert.match(gesperrtBody.error, /nicht bestätigt/i);

    const freigabe = await fetch(`${base}/api/an-chat/freigeben`, {
      method: "POST",
      headers: { Origin: base }
    });
    assert.equal(freigabe.status, 200);
    assert.equal((await freigabe.json()).status, "freigegeben");

    token = await sync(base);
    const zweiter = await fetch(`${base}/api/an-chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Origin: base, "If-Match": token },
      body: JSON.stringify({ ziel: "hermes" })
    });
    assert.equal(zweiter.status, 200);
    assert.equal((await zweiter.json()).status, "eingereiht");

    // Nach Erfolg ist der Knopf frei, ohne dass erneut freigegeben werden muss.
    token = await sync(base);
    const dritter = await fetch(`${base}/api/an-chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Origin: base, "If-Match": token },
      body: JSON.stringify({ ziel: "hermes" })
    });
    assert.equal(dritter.status, 200);
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }
});

test("Freigabe verlangt den lokalen Origin", async () => {
  const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), "examtrainer-freigabe-origin-"));
  const server = createStaticServer(undefined, { dataDir, execFileImpl: fakeExecFile([]).impl });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const base = `http://127.0.0.1:${server.address().port}`;

  try {
    const res = await fetch(`${base}/api/an-chat/freigeben`, {
      method: "POST",
      headers: { Origin: "http://fremde-seite.example" }
    });
    assert.equal(res.status, 403);
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }
});
