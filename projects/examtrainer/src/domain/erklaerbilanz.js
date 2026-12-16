/**
 * Erklär-Bilanz (#9): fasst die KI-Bewertungen eingereichter Lösungswege je
 * Themenbereich zusammen. Rein, ohne Seiteneffekte; im Browser und in Tests nutzbar.
 */

export const TIEFEN = [
  "keine tragfähige Begründung",
  "Ergebnis genannt, kaum begründet",
  "Signalwort/Kernbegriff erkannt und begründet",
  "zusätzlich Köder begründet ausgeschlossen",
  "Konzept erklärt und übertragbar"
];

export function tiefeLabel(tiefe) {
  return Number.isInteger(tiefe) && TIEFEN[tiefe] ? TIEFEN[tiefe] : "unbekannt";
}

/** Nur die jeweils neueste Bewertung je Frage zählt (Fortschritt statt Altlast). */
export function summarizeBewertungen(eintraege, exam) {
  const bewertet = (Array.isArray(eintraege) ? eintraege : [])
    .filter((e) => e && e.status === "bewertet" && e.bewertung && (!exam || e.exam === exam))
    .sort((a, b) => String(a.bewertung.bewertetAm).localeCompare(String(b.bewertung.bewertetAm)));
  const neuesteJeFrage = new Map();
  for (const e of bewertet) neuesteJeFrage.set(e.questionId, e);

  const themen = new Map();
  for (const e of neuesteJeFrage.values()) {
    const name = e.bewertung.thema || "Sonstiges";
    const t = themen.get(name) || { thema: name, anzahl: 0, richtig: 0, teilweise: 0, falsch: 0, tiefeSumme: 0 };
    t.anzahl += 1;
    t[e.bewertung.urteil] += 1;
    t.tiefeSumme += e.bewertung.tiefe;
    themen.set(name, t);
  }
  const liste = [...themen.values()].map(({ tiefeSumme, ...t }) => ({
    ...t,
    tiefeSchnitt: Math.round((tiefeSumme / t.anzahl) * 10) / 10,
    quote: Math.round((t.richtig / t.anzahl) * 100)
  }));
  // Schwächste zuerst: niedrige Quote, dann geringe Tiefe.
  liste.sort((a, b) => a.quote - b.quote || a.tiefeSchnitt - b.tiefeSchnitt || a.thema.localeCompare(b.thema));

  const nacharbeiten = [...neuesteJeFrage.values()]
    .filter((e) => e.bewertung.urteil !== "richtig" || e.bewertung.tiefe <= 1)
    .sort((a, b) => a.bewertung.tiefe - b.bewertung.tiefe)
    .map((e) => ({
      questionId: e.questionId,
      thema: e.bewertung.thema,
      urteil: e.bewertung.urteil,
      tiefe: e.bewertung.tiefe,
      luecken: e.bewertung.luecken || []
    }));

  return { anzahl: neuesteJeFrage.size, themen: liste, nacharbeiten };
}
