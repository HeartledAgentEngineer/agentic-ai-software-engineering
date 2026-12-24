/**
 * Ordnet die Zeilen einer Fallstudie automatisch den genannten Projekten zu (#362).
 * Grundlage sind nur Hinweise im Text selbst:
 *   1. Überschrift oder Zeile nennt genau ein Projekt (Project1, Projekt 2 …).
 *   2. Namen mit Ziffer (Agent1, storage1) gehören zu dem Projekt, mit dem sie vorkommen.
 *   3. Lange Hauptwörter (Produktdatenblätter) gehören zu dem Projekt, in dessen Zeilen sie allein vorkommen.
 * Alles Übrige bleibt „allgemein“. Ohne mindestens zwei Projekte wird nichts eingefärbt.
 */
export const ALLGEMEIN = "allgemein";
const REITER = ["uebersicht", "umgebung", "anforderungen"];
const PROJEKT = /\b(?:project|projekt)\s?\d+\b/gi;
const KENNUNG = /[A-Za-z]+\d+/g;
const HAUPTWORT = /\p{Lu}[\p{L}-]{13,}/gu;

const text = (wert, lang) => (typeof wert === "string" ? wert : wert?.[lang] || wert?.de || wert?.en || "");
const normal = (name) => name.toLowerCase().replace(/\s/g, "");

/** Zeile ohne Aufzählungszeichen, damit Darstellung und Zuordnung denselben Schlüssel nutzen. */
export function zeilenSchluessel(zeile) {
  return String(zeile ?? "").trim().replace(/^(?:[-*•]|\d+[.)])\s+/, "");
}

export function ordneFallstudie(cs, lang = "de") {
  const zeilen = [];
  for (const reiter of REITER) {
    let abschnitt = null;
    for (const roh of text(cs?.[reiter], lang).split(/\r?\n/)) {
      if (!roh.trim()) continue;
      const titel = /^\s*#{1,3}\s+(.+)$/.exec(roh);
      if (titel) {
        const genannt = new Set((titel[1].match(PROJEKT) || []).map(normal));
        abschnitt = genannt.size === 1 ? [...genannt][0] : null;
      }
      zeilen.push({ schluessel: zeilenSchluessel(titel ? titel[1] : roh), titel: Boolean(titel), abschnitt });
    }
  }

  const namen = new Map();
  for (const z of zeilen) for (const n of z.schluessel.match(PROJEKT) || []) if (!namen.has(normal(n))) namen.set(normal(n), n);
  const projekte = [...namen].sort(([a], [b]) => a.localeCompare(b, "de", { numeric: true }));
  if (projekte.length < 2) return { projekte: [], gruppen: new Map() };

  const gehoert = new Map(); // Begriff -> Projekt, oder null bei Widerspruch
  const merke = (begriff, projekt) => gehoert.set(begriff, gehoert.has(begriff) && gehoert.get(begriff) !== projekt ? null : projekt);
  const kennungen = (s) => (s.match(KENNUNG) || []).filter((k) => !namen.has(normal(k)));
  const projektVon = (z) => {
    const direkt = new Set((z.schluessel.match(PROJEKT) || []).map(normal));
    if (direkt.size > 1) return null;
    if (direkt.size === 1) return [...direkt][0];
    if (z.abschnitt) return z.abschnitt;
    const ueber = new Set(kennungen(z.schluessel).map((k) => gehoert.get(k)).filter(Boolean));
    return ueber.size === 1 ? [...ueber][0] : null;
  };

  // Kennungen weiterreichen: Project1 -> Agent1 -> storage1.
  for (let runde = 0; runde < 3; runde += 1) {
    for (const z of zeilen) {
      const p = projektVon(z);
      if (p) for (const k of kennungen(z.schluessel)) merke(k, p);
    }
  }
  const woerter = new Map();
  for (const z of zeilen) {
    const p = projektVon(z);
    if (!p || z.titel) continue;
    for (const w of z.schluessel.match(HAUPTWORT) || []) woerter.set(w, woerter.has(w) && woerter.get(w) !== p ? null : p);
  }

  const gruppen = new Map();
  for (const z of zeilen) {
    let p = projektVon(z);
    const mehrere = new Set((z.schluessel.match(PROJEKT) || []).map(normal)).size > 1;
    if (!p && !mehrere && !z.titel) {
      const ueber = new Set((z.schluessel.match(HAUPTWORT) || []).map((w) => woerter.get(w)).filter(Boolean));
      if (ueber.size === 1) p = [...ueber][0];
    }
    // Überschriften und Einleitungen („… folgende Anforderungen:“) tragen selbst keine Aussage.
    if (!p && (z.titel || z.schluessel.endsWith(":"))) continue;
    gruppen.set(z.schluessel, p ? projekte.findIndex(([key]) => key === p) : ALLGEMEIN);
  }
  return { projekte: projekte.map(([, name]) => name), gruppen };
}

/** Anzahl der Zeilen je Reiter, in denen ein Signalwort der Frage steht. */
export function zaehleSignalstellen(cs, lang, woerter = []) {
  const suche = (Array.isArray(woerter) ? woerter : []).filter((w) => typeof w === "string" && w.trim()).map((w) => w.toLowerCase());
  return Object.fromEntries(REITER.map((r) => [r, text(cs?.[r], lang).split(/\r?\n/)
    .filter((z) => suche.some((w) => z.toLowerCase().includes(w))).length]));
}
