import test from "node:test";
import assert from "node:assert/strict";
import { normalizeLegacyCaseStudies } from "../src/domain/legacy-case-studies.js";

const caseBlock = (number, { locale = "en", overview = "Shared overview.", task = "Synthetic task." } = {}) => {
  const german = locale === "de";
  return [
    `${german ? "Fallstudie" : "Case Study"} ${number}: Contoso`,
    "Introductory case prose.",
    german ? "## Übersicht" : "## Overview",
    german ? "Gemeinsame Übersicht." : overview,
    german ? "# Bestehende Umgebung" : "# Existing Environment",
    german ? "Synthetische Umgebung." : "Synthetic environment.",
    "```md",
    "# Requirements",
    "Hotspot Question 88:",
    "```",
    german ? "### Anforderungen" : "### Requirements",
    german ? "Synthetische Anforderungen." : "Synthetic requirements.",
    "#### stays literal",
    `${german ? "Hotspot-Frage" : "Hotspot Question"} 1:`,
    task
  ].join("\n");
};

function member(id, number, { deOverview, enOverview, deSuffix = "Aufgabe", enSuffix = "Task" } = {}) {
  return {
    id, paketId: "synthetic-pack", form: "einzel", originalInteraction: "single", optionen: [{ key: "A", de: "A", en: "A" }],
    text: {
      de: caseBlock(number, { locale: "de", overview: deOverview || "Gemeinsame Übersicht.", task: deSuffix }),
      en: caseBlock(number, { locale: "en", overview: enOverview || "Shared overview.", task: enSuffix })
    }
  };
}

test("gemeinsamer DE/EN-Fallstudienblock wird sicher auf drei Tabs verteilt und nur der Fragesuffix bleibt", () => {
  const questions = [member("q1", 12, { deSuffix: "Aufgabe eins", enSuffix: "Task one" }), member("q2", 12, { deSuffix: "Aufgabe zwei", enSuffix: "Task two" })];
  const original = structuredClone(questions);
  const result = normalizeLegacyCaseStudies("synthetic-pack", questions, []);

  assert.equal(result.fallstudien.length, 1);
  assert.equal(result.fallstudien[0].id, "legacy-synthetic-pack-case-12");
  assert.equal(result.fallstudien[0].titel.de, "Fallstudie 12: Contoso");
  assert.equal(result.fallstudien[0].titel.en, "Case Study 12: Contoso");
  assert.equal(result.fallstudien[0].uebersicht.de, "Introductory case prose.\nGemeinsame Übersicht.");
  assert.equal(result.fallstudien[0].uebersicht.en, "Introductory case prose.\nShared overview.");
  assert.match(result.fallstudien[0].umgebung.en, /# Requirements\nHotspot Question 88:/, "fenced headings and boundaries are treated as literal text");
  assert.equal(result.fallstudien[0].anforderungen.en, "Synthetic requirements.\n#### stays literal");
  assert.equal(result.questions[0].fallstudieId, result.fallstudien[0].id);
  assert.equal(result.questions[0].text.de, "Hotspot-Frage 1:\nAufgabe eins");
  assert.equal(result.questions[0].text.en, "Hotspot Question 1:\nTask one");
  assert.deepEqual(result.questions[0].optionen, questions[0].optionen);
  assert.deepEqual(questions, original, "die Eingabe bleibt unverändert");
  assert.deepEqual(normalizeLegacyCaseStudies("synthetic-pack", result.questions, result.fallstudien), result, "wiederholte Anwendung ist idempotent");
});

test("unvollständige, widersprüchliche und sprachlich uneinheitliche Fallgruppen bleiben unverändert", () => {
  const incomplete = member("incomplete-good", 3);
  const incompletePeer = member("incomplete-peer", 3);
  incompletePeer.text.en = "Case Study 3: Contoso\nOverview:\nShared overview.";

  const mismatchedLocales = member("mismatch", 4);
  mismatchedLocales.text.en = mismatchedLocales.text.en.replace("Case Study 4:", "Case Study 5:");

  const conflictA = member("conflict-a", 6);
  const conflictB = member("conflict-b", 6, { deOverview: "Andere Übersicht.", enOverview: "Different overview." });
  const input = [incomplete, incompletePeer, mismatchedLocales, conflictA, conflictB];
  const before = structuredClone(input);
  const result = normalizeLegacyCaseStudies("synthetic-pack", input, []);

  assert.equal(result.fallstudien.length, 0);
  assert.deepEqual(result.questions.map((q) => q.text), before.map((q) => q.text));
  assert.ok(result.questions.every((q) => !q.fallstudieId));
  assert.deepEqual(input, before);
});

test("explizite Verknüpfungen bleiben und generierte IDs weichen deterministisch Kollisionen aus", () => {
  const linked = member("already-linked", 8);
  linked.fallstudieId = "explicit-case";
  const unlinked = member("new-legacy", 8);
  const explicit = { id: "legacy-synthetic-pack-case-8", titel: { de: "Explizit", en: "Explicit" }, uebersicht: { de: "", en: "" }, umgebung: { de: "", en: "" }, anforderungen: { de: "", en: "" } };

  const result = normalizeLegacyCaseStudies("synthetic-pack", [linked, unlinked], [explicit]);
  assert.equal(result.fallstudien.length, 2);
  assert.equal(result.fallstudien[0].id, explicit.id);
  assert.equal(result.questions[0].fallstudieId, "explicit-case");
  assert.equal(result.questions[0].text.de, linked.text.de);
  assert.equal(result.questions[1].fallstudieId, "legacy-synthetic-pack-case-8-2");
});

test("nur exakte alte Standardanweisungen werden je Aufgabenform ersetzt", () => {
  const oldDe = "HOTSPOT: Löse die Aufgabe für dich selbst (siehe Bild/Text) und vergleiche anschließend mit der Lösung.";
  const oldEn = "HOTSPOT: Solve the task yourself using the prompt/image, then compare with the solution.";
  const forms = ["einzel", "mehrfach", "fallstudie", "raster", "serie", "dropdown", "zuordnung", "reihenfolge", "selbsttest"];
  const questions = forms.map((form, index) => ({ id: `form-${index}`, form, originalInteraction: "hotspot", frage: { de: oldDe, en: oldEn }, options: [{ id: "preserved" }] }));
  questions.push({ id: "custom", form: "raster", frage: { de: "Eigene Anweisung.", en: "Custom instructions." } });
  questions.push({ id: "near", form: "dropdown", frage: { de: `${oldDe} `, en: oldEn.replace("then compare", "then check") } });
  questions.push({ id: "patched-unrelated", form: "zuordnung", veredeltAm: "synthetic-patch", frage: { de: oldDe, en: oldEn }, erklaerungText: "Patched explanation." });
  questions.push({ id: "patched-custom", form: "zuordnung", veredeltAm: "synthetic-patch", frage: { de: "PATCH eigene Anweisung.", en: "PATCH custom instruction." } });
  questions.push({ id: "multi-count", form: "mehrfach", frage: { de: "Wähle alle passenden Antworten (2 Optionen).", en: "Select all correct options (choose 2)." } });

  const result = normalizeLegacyCaseStudies("synthetic-pack", questions, []);
  assert.deepEqual(result.questions.slice(0, forms.length).map((q) => q.frage.de), [
    "Wähle die beste Antwortoption.", "Wähle alle passenden Antworten.", "Beantworte die Frage zur Fallstudie.",
    "Bewerte jede Aussage mit Ja oder Nein.", "Entscheide für jede Aussage, ob sie zutrifft.", "Wähle für jede Lücke die passende Option.",
    "Ordne jede Quelle dem passenden Ziel zu.", "Bringe die Schritte in die richtige Reihenfolge.", "Löse die Aufgabe selbst und prüfe sie mit der Lösung."
  ]);
  assert.equal(result.questions[0].frage.en, "Select the best answer option.");
  assert.equal(result.questions[forms.length].frage.de, "Eigene Anweisung.");
  assert.equal(result.questions[forms.length + 1].frage.en, oldEn.replace("then compare", "then check"));
  assert.equal(result.questions[forms.length + 2].frage.de, "Ordne jede Quelle dem passenden Ziel zu.");
  assert.equal(result.questions[forms.length + 2].erklaerungText, "Patched explanation.");
  assert.equal(result.questions[forms.length + 3].frage.de, "PATCH eigene Anweisung.");
  assert.equal(result.questions[forms.length + 3].frage.en, "PATCH custom instruction.");
  assert.equal(result.questions[forms.length + 4].frage.de, "Wähle alle passenden Antworten.");
  assert.equal(result.questions[forms.length + 4].frage.en, "Select all that apply.");
  assert.deepEqual(result.questions[0].options, [{ id: "preserved" }]);
});

test("Fallstudientitel akzeptieren alle vereinbarten Trennzeichen und Hotspot-Grenzen", () => {
  for (const separator of [":", "-", "–", "—"]) {
    const text = {
      de: `Fallstudie 21 ${separator} Contoso, Ltd\nÜberblick\nSynthetischer Kontext\nHotspot-Frage\nAufgabe` ,
      en: `Case Study 21 ${separator} Contoso, Ltd\nOverview\nSynthetic context\nHotspot Question: compute locally\nTask`
    };
    const result = normalizeLegacyCaseStudies("case-separators", [{ id: `sep-${separator}`, paketId: "case-separators", form: "einzel", text }], []);
    assert.equal(result.fallstudien.length, 1, `${separator}: legacy title is recognized`);
    assert.equal(result.fallstudien[0].titel.de, `Fallstudie 21 ${separator} Contoso, Ltd`);
    assert.equal(result.fallstudien[0].uebersicht.de, "Synthetischer Kontext");
    assert.equal(result.questions[0].text.de, "Hotspot-Frage\nAufgabe");
    assert.equal(result.questions[0].text.en, "Hotspot Question: compute locally\nTask");
  }
});

test("bekannte Legacy-Abschnittslabels werden als Subheadings erhalten und fehlerhafte Elemente überlebt", () => {
  const text = [
    "Case Study 2 – Contoso",
    "Unternehmensinformationen", "Synthetic organization.",
    "Identitätsumgebung", "Synthetic identity.",
    "Generative Umgebung", "Synthetic generation.",
    "Project1", "Synthetic project one.",
    "Project2", "Synthetic project two.",
    "Datenumgebung", "Synthetic data.",
    "Problembeschreibungen", "Synthetic problem.",
    "Geplante Änderungen", "Synthetic changes.",
    "Technische Anforderungen", "Synthetic technical requirement.",
    "Sicherheitsanforderungen", "Synthetic security requirement.",
    "Geschäftsanforderungen:", "Synthetic business requirement.",
    "Custom Overview", "Must stay ordinary text.",
    "Hotspot Question", "Synthetic task."
  ].join("\n");
  const malformed = null;
  const result = normalizeLegacyCaseStudies("semantic-labels-pack", [
    { id: "semantic-labels-q", form: "einzel", text: { de: text, en: "" } }, malformed
  ], [null]);

  assert.equal(result.fallstudien.length, 2);
  assert.equal(result.fallstudien[0], null);
  for (const heading of ["Unternehmensinformationen", "Identitätsumgebung", "Generative Umgebung", "Project1", "Project2", "Datenumgebung", "Problembeschreibungen", "Geplante Änderungen", "Technische Anforderungen", "Sicherheitsanforderungen", "Geschäftsanforderungen"]) {
    assert.ok(result.fallstudien[1].uebersicht.de.includes(`### ${heading}`), `${heading} becomes a semantic subheading`);
  }
  assert.ok(result.fallstudien[1].uebersicht.de.includes("Custom Overview\nMust stay ordinary text."));
  assert.ok(!result.fallstudien[1].uebersicht.de.includes("### Custom Overview"));
  assert.equal(result.questions[1], null);
  assert.notEqual(result.fallstudien[1], null);
});

test("lange Paketnamen mit gemeinsamem Anfang behalten kollisionsarme IDs innerhalb des Schemas", () => {
  const text = "Case Study 1—Contoso\nOverview\nShared\nHotspot Question\nTask";
  const create = (packId) => normalizeLegacyCaseStudies(packId, [{ id: "q", form: "einzel", text }], []).fallstudien[0].id;
  const first = create("legacy-pack-namespace-that-is-deliberately-long-and-shared-until-suffix-a");
  const second = create("legacy-pack-namespace-that-is-deliberately-long-and-shared-until-suffix-b");
  assert.notEqual(first, second);
  assert.ok(first.length <= 64);
  assert.ok(second.length <= 64);
});
