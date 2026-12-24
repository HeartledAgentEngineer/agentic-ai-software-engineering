import test from "node:test";
import assert from "node:assert/strict";
import { STARTER_PACKS_BY_EXAM } from "../src/data/ai103-starter.js";
import { createInitialState, getQuestionsForProfile } from "../src/domain/storage.js";
import { createSession, navigateTo, tickTimer, toggleFlag } from "../src/domain/session.js";
import { renderApp } from "../src/ui/render.js";

function fixture(modus) {
  const state = createInitialState();
  const starter = getQuestionsForProfile(state, "AI-103", STARTER_PACKS_BY_EXAM);
  const question = {
    ...starter.find((q) => q.form === "einzel"),
    teilziel: "Nicht automatisch übernehmen",
    erklaerungText: "Nicht während der Prüfung zeigen"
  };
  const session = createSession({ modus, pruefung: "AI-103", questions: [question], durationMinutes: 10 });
  return { state, session, question };
}

test("Microsoft Learn lässt sich im Lernmodus und in der Simulation manuell durchsuchen", () => {
  for (const modus of ["lernmodus", "simulation"]) {
    const { state, session } = fixture(modus);
    const closed = renderApp({ state, view: "session", session, ui: {} });
    assert.match(closed, /id="btn-toggle-learn"/);
    assert.doesNotMatch(closed, /id="learn-search-form"/);

    const opened = renderApp({ state, view: "session", session: { ...session, learnOpen: true }, ui: {} });
    assert.match(opened, /action="https:\/\/learn\.microsoft\.com\/en-us\/search\/" target="_blank" rel="noopener noreferrer"/);
    assert.match(opened, /name="terms"[^>]+value=""/);
    assert.match(opened, /id="btn-learn-search-window"/);
    assert.match(opened, /id="btn-learn-search-tab"/);
    assert.doesNotMatch(opened, /<iframe|Nicht automatisch übernehmen|Nicht während der Prüfung zeigen/);
    const filled = renderApp({
      state, view: "session", session: { ...session, learnOpen: true },
      ui: { learnSearch: 'Azure AI Search "wildcard"' }
    });
    assert.match(filled, /value="Azure AI Search &quot;wildcard&quot;"/);
  }
});

test("markierte Frage kann aus der Übersicht wieder geöffnet und unter Zeitdruck nachgeschlagen werden", () => {
  const { state, session, question } = fixture("simulation");
  const flagged = toggleFlag(session, question.id);
  const review = { ...flagged, reviewMode: true };
  const html = renderApp({ state, view: "session", session: review, ui: { reviewFilter: "flagged" } });
  assert.match(html, /data-filter="flagged"/);
  assert.match(html, /data-action="jump-question"/);
  const reopened = navigateTo(review, 0).session;
  assert.equal(reopened.reviewMode, false);
  const after = tickTimer({ ...reopened, learnOpen: true }, 12);
  assert.equal(after.learnDurationSec, 12);
  assert.equal(after.remainingSec, session.remainingSec - 12);
});

