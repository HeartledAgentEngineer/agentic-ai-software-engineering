import test from "node:test";
import assert from "node:assert/strict";
import { erkenneAntwort, hatAntwort } from "../src/domain/antwort-erkennung.js";

const einzel = {
  id: "q1",
  form: "einzel",
  optionen: [
    { key: "A", de: "Azure AI Search", en: "Azure AI Search", richtig: false },
    { key: "B", de: "Connection im Foundry-Projekt", en: "Connection in the Foundry project", richtig: true },
    { key: "C", de: "Private Endpoint", en: "Private endpoint", richtig: false },
    { key: "D", de: "Rollenzuweisung", en: "Role assignment", richtig: false }
  ]
};

test("einzel: Hinweiswort mit Buchstaben, auch kleingeschrieben und diktiert", () => {
  assert.equal(erkenneAntwort(einzel, "Antwort b, weil das Signalwort Verbindung ist.")?.antwort, "B");
  assert.equal(erkenneAntwort(einzel, "Die Lösung ist C, denn Netzwerk-Isolation.")?.antwort, "C");
  assert.equal(erkenneAntwort(einzel, "ich nehme d weil RBAC den Zugriff regelt")?.antwort, "D");
});

test("einzel: alleinstehender Großbuchstabe am Anfang oder im Satz", () => {
  assert.equal(erkenneAntwort(einzel, "B – Signalwort ist ohne Schlüssel im Code.")?.antwort, "B");
  assert.equal(erkenneAntwort(einzel, "Das muss eindeutig A sein, Suchindex wird gebraucht.")?.antwort, "A");
});

test("einzel: Optionstext statt Buchstabe", () => {
  assert.equal(erkenneAntwort(einzel, "Ich würde Private Endpoint nehmen, weil Netzwerk.")?.antwort, "C");
});

test("einzel: mehrdeutig oder ohne Nennung ergibt null", () => {
  assert.equal(erkenneAntwort(einzel, "A oder B, bin mir nicht sicher, eher Bauchgefühl."), null);
  assert.equal(erkenneAntwort(einzel, "Weil das Signalwort Verbindung lautet und Schlüssel raus sollen."), null);
  assert.equal(erkenneAntwort(einzel, ""), null);
});

test("mehrfach: Liste nach Hinweiswort und freie Buchstaben", () => {
  const mehrfach = { id: "q2", form: "mehrfach", optionen: ["A", "B", "C", "D", "E"].map((key) => ({ key, de: `Option ${key}x`, richtig: key === "B" || key === "D" })) };
  assert.deepEqual(erkenneAntwort(mehrfach, "Antworten B und D, weil beide Embeddings liefern.")?.antwort, ["B", "D"]);
  assert.deepEqual(erkenneAntwort(mehrfach, "lösung: e, a")?.antwort, ["A", "E"]);
  assert.deepEqual(erkenneAntwort(mehrfach, "B passt wegen Index, D wegen Vektoren.")?.antwort, ["B", "D"]);
  assert.equal(erkenneAntwort(mehrfach, "Keine Ahnung, rate einfach.")?.antwort ?? null, null);
});

test("raster: Ja/Nein-Folge, auch nummeriert, Prosa davor stört nicht", () => {
  const raster = { id: "q3", form: "raster", aussagen: [{ id: "a1" }, { id: "a2" }, { id: "a3" }] };
  assert.deepEqual(erkenneAntwort(raster, "Nein, Ja, Nein – kein Tracer, keine Traces.")?.antwort, { a1: false, a2: true, a3: false });
  assert.deepEqual(erkenneAntwort(raster, "Ich denke 1. Ja 2. Nein 3. Ja, weil …")?.antwort, { a1: true, a2: false, a3: true });
  assert.deepEqual(erkenneAntwort(raster, "Aussage eins nein, weil kein Tracer. Zwei ja. Drei nein.")?.antwort, { a1: false, a2: true, a3: false });
  assert.equal(erkenneAntwort(raster, "Nur einmal Ja gesagt."), null);
  assert.equal(erkenneAntwort(raster, "Ja, Nein, Ja")?.anzeige, "Ja · Nein · Ja");
});

test("Dropdown, Zuordnung, Reihenfolge werden nicht aus dem Text erkannt", () => {
  assert.equal(erkenneAntwort({ form: "dropdown", luecken: [] }, "Antwort B"), null);
  assert.equal(erkenneAntwort({ form: "zuordnung" }, "Antwort B"), null);
  assert.equal(erkenneAntwort({ form: "reihenfolge" }, "Antwort B"), null);
});

test("hatAntwort: leere Auswahl gilt als keine Antwort, Reihenfolge immer", () => {
  assert.equal(hatAntwort(einzel, undefined), false);
  assert.equal(hatAntwort(einzel, "B"), true);
  assert.equal(hatAntwort({ form: "mehrfach" }, []), false);
  assert.equal(hatAntwort({ form: "raster" }, {}), false);
  assert.equal(hatAntwort({ form: "raster" }, { a1: true }), true);
  assert.equal(hatAntwort({ form: "reihenfolge" }, undefined), true);
});
