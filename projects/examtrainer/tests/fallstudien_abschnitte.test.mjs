// #403: Fallstudien als zusammenhängende Prüfungsabschnitte (synthetische Fragen, keine Paketdaten)
import test from "node:test";
import assert from "node:assert/strict";
import {
  createSession,
  arrangeCaseStudyBlocks,
  getSections,
  getSectionInfo,
  canNavigateTo,
  navigateTo,
  closeCurrentSection,
  confirmSeriesAndAdvance,
  recordAnswer,
  getReviewOverview,
  serializeSession,
  rehydrateSession,
  hasScatteredCaseStudies
} from "../src/domain/session.js";

function q(id, fallstudieId = null, form = "einzel") {
  return {
    id,
    form,
    bereich: "b1",
    kompetenz: "k1",
    text: { de: id },
    frage: { de: "?" },
    optionen: [{ key: "A", de: "a", richtig: true }, { key: "B", de: "b", richtig: false }],
    ...(fallstudieId ? { fallstudieId } : {})
  };
}

// Verstreute Fallstudienfragen wie im echten Paket (Positionen 2, 4, 7)
const verstreut = [q("e1"), q("c1", "cs-a"), q("e2"), q("c2", "cs-a"), q("e3"), q("e4"), q("c3", "cs-a")];

test("verstreute Fallstudienfragen werden zu einem Block nach den Einzelfragen", () => {
  const ids = arrangeCaseStudyBlocks(verstreut).map((x) => x.id);
  assert.deepEqual(ids, ["e1", "e2", "e3", "e4", "c1", "c2", "c3"]);
});

test("Position anfang legt die Fallstudie vor die Einzelfragen", () => {
  const ids = arrangeCaseStudyBlocks(verstreut, { position: "anfang" }).map((x) => x.id);
  assert.deepEqual(ids, ["c1", "c2", "c3", "e1", "e2", "e3", "e4"]);
});

test("mehrere Fallstudien bleiben je Block zusammen, Reihenfolge nach erstem Vorkommen", () => {
  const qs = [q("b1", "cs-b"), q("e1"), q("a1", "cs-a"), q("b2", "cs-b"), q("a2", "cs-a")];
  const ids = arrangeCaseStudyBlocks(qs).map((x) => x.id);
  assert.deepEqual(ids, ["e1", "b1", "b2", "a1", "a2"]);
});

test("createSession ordnet die Fallstudie als Abschnitt; Positionsanzeige je Abschnitt", () => {
  const s = createSession({ modus: "lernmodus", pruefung: "AI-103", questions: verstreut });
  const secs = getSections(s);
  assert.equal(secs.length, 2);
  assert.equal(secs[0].typ, "einzel");
  assert.equal(secs[1].typ, "fallstudie");
  assert.equal(secs[1].fallstudieId, "cs-a");
  const info = getSectionInfo(s, 5); // zweite Fallstudienfrage
  assert.equal(info.position, 2);
  assert.equal(info.anzahl, 3);
});

test("Lernmodus: freie Navigation über Abschnittsgrenzen", () => {
  const s = createSession({ modus: "lernmodus", pruefung: "AI-103", questions: verstreut });
  assert.equal(canNavigateTo(s, 6), true);
  const moved = navigateTo(s, 6).session;
  assert.equal(canNavigateTo(moved, 0), true);
  assert.equal(closeCurrentSection(s).closed, false);
});

test("Simulation: nächster Abschnitt erst nach Abschluss, danach kein Zurück", () => {
  let s = createSession({ modus: "simulation", pruefung: "AI-103", questions: verstreut, durationMinutes: 5 });
  // innerhalb des ersten Abschnitts frei
  assert.equal(canNavigateTo(s, 3), true);
  // in die Fallstudie erst nach Abschluss
  assert.equal(canNavigateTo(s, 4), false);
  s = navigateTo(s, 3).session;
  const res = closeCurrentSection(s);
  assert.equal(res.closed, true);
  assert.equal(res.istLetzter, false);
  s = res.session;
  assert.equal(s.currentIndex, 4);
  // zurück in den abgeschlossenen Abschnitt gesperrt
  assert.equal(canNavigateTo(s, 3), false);
  assert.equal(navigateTo(s, 0).moved, false);
  // innerhalb der Fallstudie vor und zurück erlaubt
  assert.equal(canNavigateTo(s, 6), true);
  s = navigateTo(s, 6).session;
  assert.equal(canNavigateTo(s, 4), true);
  // Überprüfung zeigt nur den aktuellen Abschnitt, gesperrte Fragen sind markiert
  const nurAktuell = getReviewOverview(s, { nurAktuellerAbschnitt: true });
  assert.deepEqual(nurAktuell.map((i) => i.id), ["c1", "c2", "c3"]);
  const alle = getReviewOverview(s);
  assert.equal(alle.filter((i) => i.gesperrt).length, 4);
});

test("Simulation: Ja/Nein-Serie ist ein eigener Abschnitt und führt ohne Überprüfungsseite weiter (#366)", () => {
  const qs = [q("e1"), { ...q("s1", null, "serie") }, q("c1", "cs-a")];
  let s = createSession({ modus: "simulation", pruefung: "AI-103", questions: qs, durationMinutes: 5 });
  assert.equal(canNavigateTo(s, 1), false);
  s = closeCurrentSection(s).session;
  s = recordAnswer(s, "s1", "ja").session;
  s = confirmSeriesAndAdvance(s);
  assert.equal(s.currentIndex, 2);
  assert.equal(s.reviewMode, false);
  assert.equal(canNavigateTo(s, 1), false);
});

test("Abschnittssperre übersteht Speichern und Neuladen", () => {
  let s = createSession({ modus: "simulation", pruefung: "AI-103", questions: verstreut, durationMinutes: 5 });
  s = closeCurrentSection(s).session;
  const saved = JSON.parse(JSON.stringify(serializeSession(s)));
  const back = rehydrateSession(saved, verstreut);
  assert.deepEqual(back.questions.map((x) => x.id), s.questions.map((x) => x.id));
  assert.equal(back.currentIndex, 4);
  assert.equal(canNavigateTo(back, 0), false);
});

test("Simulation ohne Fallstudie bleibt unverändert frei navigierbar", () => {
  const s = createSession({ modus: "simulation", pruefung: "AI-103", questions: [q("e1"), q("e2"), q("e3")], durationMinutes: 5 });
  assert.equal(getSections(s).length, 1);
  assert.equal(canNavigateTo(s, 2), true);
  assert.equal(closeCurrentSection(s).closed, false);
});

test("#423: alte Sitzung mit verstreuten Fallstudienfragen wird beim Fortsetzen geordnet, aktuelle Frage bleibt", () => {
  // Snapshot wie vor #403 gespeichert: Fallstudienfragen verstreut, aktuelle Frage = e3
  const saved = {
    id: "alt",
    modus: "lernmodus",
    pruefung: "AI-103",
    questionIds: verstreut.map((x) => x.id),
    currentIndex: 4,
    answers: { c1: "A", e1: "B" }
  };
  assert.equal(hasScatteredCaseStudies(verstreut), true);
  const back = rehydrateSession(saved, verstreut);
  assert.deepEqual(back.questions.map((x) => x.id), ["e1", "e2", "e3", "e4", "c1", "c2", "c3"]);
  assert.equal(back.questions[back.currentIndex].id, "e3");
  assert.deepEqual(back.answers, { c1: "A", e1: "B" });
  assert.equal(getSections(back).length, 2);
});

test("#423: Sitzung mit abgeschlossenem Abschnitt wird beim Fortsetzen nicht umgeordnet", () => {
  const saved = {
    id: "gesperrt",
    modus: "simulation",
    pruefung: "AI-103",
    questionIds: verstreut.map((x) => x.id),
    currentIndex: 2,
    closedSections: { "einzel@0": true }
  };
  const back = rehydrateSession(saved, verstreut);
  assert.deepEqual(back.questions.map((x) => x.id), verstreut.map((x) => x.id));
});
