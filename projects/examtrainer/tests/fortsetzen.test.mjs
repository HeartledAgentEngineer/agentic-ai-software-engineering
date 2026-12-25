import test from "node:test";
import assert from "node:assert/strict";

// app.js startet beim Import nur, wenn ein Element "app" existiert.
globalThis.document ??= { getElementById: () => null };
const { ExamTrainerApp } = await import("../src/ui/app.js");
const { createInitialState } = await import("../src/domain/storage.js");

const paket = { meta: { paketId: "lokal", pruefung: "AI-103" }, questions: [{ id: "lokal-1", form: "einzel" }, { id: "lokal-2", form: "einzel" }] };

function baueApp({ laden, fertig = false, pakete = [] }) {
  const app = Object.create(ExamTrainerApp.prototype);
  app.state = createInitialState();
  app.state.activeExam = "AI-103";
  const importiert = [{ id: "import-1", form: "einzel" }];
  app.state.profiles["AI-103"].importedQuestions = importiert;
  app.state.profiles["AI-103"].activeSession = {
    id: "s1", modus: "schwaechen", pruefung: "AI-103", currentIndex: 2,
    questionIds: ["import-1", "lokal-1", "lokal-2"], answers: { "lokal-1": "A" }, revealed: { "lokal-1": true }
  };
  app.serverPacks = pakete;
  app.serverPacksReady = fertig;
  app.ui = {};
  app.session = null;
  app.view = "home";
  app.meldungen = [];
  app.ladungen = 0;
  app.loadServerPacks = async () => { app.ladungen += 1; laden?.(app); };
  app.setFlash = (typ, text) => app.meldungen.push([typ, text]);
  app.render = () => {};
  app.persist = () => {};
  app.startTimer = () => {};
  return app;
}

test("Fortsetzen vor dem Laden der Pakete wartet und behält alle Fragen", async () => {
  const app = baueApp({ laden: (a) => { a.serverPacks = [paket]; a.serverPacksReady = true; } });
  await app.resumeSavedSession();
  assert.equal(app.ladungen, 1);
  assert.deepEqual(app.session.questions.map((q) => q.id), ["import-1", "lokal-1", "lokal-2"]);
  assert.equal(app.session.currentIndex, 2);
  assert.equal(app.view, "session");
});

test("Paket nicht ladbar: Sitzung bleibt unverändert gespeichert, Meldung statt Kürzung", async () => {
  const app = baueApp({ laden: () => {} });
  const vorher = structuredClone(app.state.profiles["AI-103"].activeSession);
  await app.resumeSavedSession();
  assert.equal(app.session, null);
  assert.deepEqual(app.state.profiles["AI-103"].activeSession, vorher);
  assert.equal(app.meldungen.at(-1)[0], "error");
  assert.match(app.meldungen.at(-1)[1], /2 von 3 Fragen/);
});

test("Paket wirklich gelöscht: Es geht mit den übrigen Fragen weiter", async () => {
  const app = baueApp({ fertig: true });
  await app.resumeSavedSession();
  assert.deepEqual(app.session.questions.map((q) => q.id), ["import-1"]);
});

test("Doppelklick während des Ladens setzt die Sitzung nur einmal fort", async () => {
  const app = baueApp({ laden: (a) => { a.serverPacks = [paket]; a.serverPacksReady = true; } });
  let starts = 0;
  app.startTimer = () => { starts += 1; };
  await Promise.all([app.resumeSavedSession(), app.resumeSavedSession()]);
  assert.equal(starts, 1);
});

test("loadServerPacks meldet Fertig nur, wenn jedes Paket geladen wurde", async () => {
  const altesFetch = globalThis.fetch;
  try {
    for (const [paketOk, erwartet] of [[true, true], [false, false]]) {
      globalThis.fetch = async (url) => url === "/api/packs"
        ? { ok: true, json: async () => ({ packs: [{ paketId: "lokal" }] }) }
        : { ok: paketOk, json: async () => ({ ok: true, ...paket }) };
      const app = Object.create(ExamTrainerApp.prototype);
      app.render = () => {};
      await app.loadServerPacks();
      assert.equal(app.serverPacksReady, erwartet);
    }
  } finally {
    globalThis.fetch = altesFetch;
  }
});
