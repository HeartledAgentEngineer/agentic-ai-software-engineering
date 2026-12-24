import test from "node:test";
import assert from "node:assert/strict";
import { STARTER_PACKS_BY_EXAM } from "../src/data/ai103-starter.js";
import { createInitialState, getQuestionsForProfile } from "../src/domain/storage.js";
import { createSession, recordAnswer, revealCurrentAnswer } from "../src/domain/session.js";
import { renderApp } from "../src/ui/render.js";

const searchScreenshot = "https://learn.microsoft.com/en-us/azure/azure-monitor/logs/media/quick-create-workspace/azure-portal-01.png";
const createScreenshot = "https://learn.microsoft.com/en-us/azure/azure-monitor/logs/media/quick-create-workspace/create-workspace.png";

function example(modus) {
  const state = createInitialState();
  const starter = getQuestionsForProfile(state, "AI-103", STARTER_PACKS_BY_EXAM);
  const question = {
    ...starter.find((q) => q.form === "einzel"),
    erklaerungText: "Microsoft-Screenshot für die Azure-Portal-Suche: " + searchScreenshot
  };
  const initial = createSession({ modus, pruefung: "AI-103", questions: [question] });
  const session = recordAnswer(initial, question.id, question.optionen[0].key).session;
  return { state, question, session };
}

test("Standard-Erklärung zeigt offizielle Screenshots erst nach der Auflösung", () => {
  const { state, session } = example("lernmodus");
  assert.doesNotMatch(renderApp({ state, view: "session", session, ui: {} }), /class="learn-screenshot"/);
  const revealed = revealCurrentAnswer(session).session;
  const html = renderApp({ state, view: "session", session: revealed, ui: {} });
  assert.ok(html.includes('src="' + searchScreenshot + '"'));
  assert.ok(html.includes('href="' + searchScreenshot + '"'));
  assert.match(html, /referrerpolicy="no-referrer"/);
});

test("Tutor-Feedback akzeptiert gespeicherte Bildlinks, zeigt jedes Bild einmal und escaped Beschreibungen", () => {
  const { state, question, session } = example("lernmodus");
  const revealed = revealCurrentAnswer(session).session;
  const feedback = [
    "[Workspace anlegen <script>](" + createScreenshot + ")",
    "Doppelter Link: " + createScreenshot + ".",
    "https://learn.microsoft.com.evil.example/en-us/media/foreign.png",
    "https://learn.microsoft.com/a/media/redirect.png?target=https://evil.example/x.png",
    "http://learn.microsoft.com/en-us/media/insecure.png",
    "https://learn.microsoft.com/en-us/media/vector.svg"
  ].join("\n");
  const ui = { bewertungen: [{
    frageId: question.id, questionId: question.id, status: "bewertet", ziel: "codex",
    bewertung: { urteil: "richtig", tiefe: 2, thema: "Planung, Sicherheit & Betrieb", feedback }
  }] };
  const html = renderApp({ state, view: "session", session: revealed, ui });
  assert.equal(html.split('src="' + createScreenshot + '"').length, 2);
  assert.match(html, /Workspace anlegen &lt;script&gt;/);
  assert.doesNotMatch(html, /<img[^>]+(?:evil\.example|redirect\.png|insecure\.png|vector\.svg)/);
  assert.match(html, /<details id="default-erklaerung-details"/);
});

test("laufende Simulation zeigt keinen Screenshot aus der Aufgabenlösung", () => {
  const { state, session } = example("simulation");
  const html = renderApp({ state, view: "session", session, ui: {} });
  assert.doesNotMatch(html, /class="learn-screenshot"|azure-portal-01\.png/);
});


test("Tutor zeigt Studio-Link und Bilder direkt zwischen den Schritten", () => {
  const { state, question, session } = example("lernmodus");
  const feedback = `[Studio](https://documentintelligence.ai.azure.com/)\nErster Schritt\n[Bild eins](${createScreenshot})\nZweiter Schritt\n${searchScreenshot}\nEndkontrolle`;
  const ui = { bewertungen: [{ frageId: question.id, questionId: question.id, status: "bewertet", ziel: "codex",
    bewertung: { urteil: "richtig", tiefe: 3, feedback } }] };
  const html = renderApp({ state, view: "session", session: revealCurrentAnswer(session).session, ui });
  let pos = -1;
  for (const token of ['href="https://documentintelligence.ai.azure.com/"', "Erster Schritt", 'src="' + createScreenshot, "Zweiter Schritt", 'src="' + searchScreenshot, "Endkontrolle"]) {
    const next = html.indexOf(token, pos + 1);
    assert.ok(next > pos, token);
    pos = next;
  }
  assert.ok(!html.includes("[Bild eins]("));
});
