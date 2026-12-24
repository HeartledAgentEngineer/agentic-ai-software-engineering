/**
 * Zusammenhängende Prüfungsblöcke (#366):
 * - erkennt Ja/Nein-Fragen „gleicher Fall, andere Lösung – erfüllt das das Ziel?“ als Serie,
 * - stellt eine Simulation so zusammen, dass Fallstudien und Ja/Nein-Fälle nur vollständig vorkommen.
 */

// Kleinbuchstaben und Ziffern; „l“ wird zu „i“, weil Texterkennung „AI“ und „Al“ verwechselt.
const norm = (s) => String(s || "").toLowerCase().replace(/l/g, "i").replace(/[^a-z0-9äöüß]+/g, " ").trim();
const texte = (q) => [q?.text?.en, q?.text?.de].filter((t) => typeof t === "string" && t.trim());

const JA = new Set(["ja", "yes"]);
const NEIN = new Set(["nein", "no"]);
const ZIEL_FRAGE = /(does (this|the solution) meet the goals?|erfüllt (dies|das|die lösung|diese lösung)[^?\n]{0,40}\bziele?\b)/i;
const LOESUNG = /(^|\n|\s)(solution|lösung)\s*:/gi;

function istJaNein(optionen) {
  if (!Array.isArray(optionen) || optionen.length !== 2) return false;
  const worte = optionen.map((o) => String(o?.de || o?.en || o?.text?.de || o?.text?.en || "").trim().toLowerCase());
  return worte.some((w) => JA.has(w)) && worte.some((w) => NEIN.has(w));
}

/** Trennt den gemeinsamen Fall von der vorgeschlagenen Lösung. */
function zerlege(text) {
  if (!ZIEL_FRAGE.test(text)) return null;
  const treffer = [...text.matchAll(LOESUNG)].pop();
  if (!treffer) return null;
  return { fall: new Set(norm(text.slice(0, treffer.index)).split(" ")), loesung: norm(text.slice(treffer.index)) };
}

function aehnlich(a, b) {
  let gemeinsam = 0;
  for (const wort of a) if (b.has(wort)) gemeinsam += 1;
  return gemeinsam / (a.size + b.size - gemeinsam);
}

/**
 * Macht aus passenden Einzelfragen Serienfragen mit gemeinsamer serieId.
 * Der Wortlaut des Falls darf leicht abweichen (Texterkennung, zwei Quellen).
 */
export function erkenneSerien(questions) {
  const faelle = [];
  return (Array.isArray(questions) ? questions : []).map((q) => {
    if (!q || q.form !== "einzel" || q.fallstudieId || !istJaNein(q.optionen)) return q;
    const teile = texte(q).map(zerlege).find(Boolean);
    if (!teile) return q;
    let fall = faelle.find((f) => aehnlich(f.woerter, teile.fall) >= 0.85);
    if (!fall) {
      fall = { id: `serie-${q.id}`, woerter: teile.fall };
      faelle.push(fall);
    }
    return { ...q, form: "serie", serieId: fall.id };
  });
}

/** Gleiche Frage aus zwei Quellen: gleicher Text, gleiche Form, gleiche Antwortmöglichkeiten. */
function inhaltsSchluessel(q) {
  const text = norm(texte(q)[0]).replaceAll(" ", "");
  if (text.length < 60 || (q.bilder || []).length > 0) return `id:${q.id}`;
  const auswahl = [
    ...(q.optionen || []).map((o) => o?.en || o?.de || ""),
    ...(q.luecken || []).flatMap((l) => l?.optionen || [])
  ].map((o) => norm(typeof o === "string" ? o : JSON.stringify(o)).replaceAll(" ", "")).sort();
  if (auswahl.length === 0) return `id:${q.id}`;
  return JSON.stringify([q.form, text, auswahl]);
}

const blockVon = (q) => (q.fallstudieId ? `cs:${q.fallstudieId}` : q.form === "serie" ? `serie:${q.serieId || q.id}` : null);

/**
 * Wählt die Fragen einer Simulation aus dem bereits sortierten bzw. gemischten Vorrat:
 * ganze Fallstudien und ganze Ja/Nein-Fälle (höchstens zwei Drittel der Fragen), dazu Einzelfragen.
 * Doppelte Fragen kommen nur vor, wenn der Vorrat sonst nicht reicht.
 */
export function waehlePruefungsfragen(pool, count = null) {
  const alle = Array.isArray(pool) ? pool : [];
  const anzahl = count > 0 ? Math.min(count, alle.length) : alle.length;
  const gesehen = new Set();
  const einmalig = [];
  const doppelt = [];
  for (const q of alle) {
    const schluessel = inhaltsSchluessel(q);
    (gesehen.has(schluessel) ? doppelt : einmalig).push(q);
    gesehen.add(schluessel);
  }

  const einzeln = [];
  const bloecke = new Map();
  for (const q of einmalig) {
    const id = blockVon(q);
    if (!id) einzeln.push(q);
    else bloecke.set(id, [...(bloecke.get(id) || []), q]);
  }

  const gewaehlt = new Set();
  const nimm = (fragen) => fragen.forEach((q) => gewaehlt.add(q));
  const nimmBloecke = (art, hoechstens, grenze) => {
    let genommen = 0;
    for (const [id, fragen] of bloecke) {
      if (genommen >= hoechstens) break;
      if (!id.startsWith(art) || gewaehlt.size + fragen.length > grenze) continue;
      nimm(fragen);
      bloecke.delete(id);
      genommen += 1;
    }
  };
  const blockGrenze = Math.floor((anzahl * 2) / 3);
  nimmBloecke("cs:", 1, blockGrenze);
  nimmBloecke("serie:", 3, blockGrenze);
  if (anzahl >= 40) nimmBloecke("cs:", 1, blockGrenze);
  nimm(einzeln.slice(0, anzahl - gewaehlt.size));

  // Reicht der Vorrat an Einzelfragen nicht: erst weitere ganze Blöcke, dann Reste und Doppelte.
  nimmBloecke("", Infinity, anzahl);
  nimm([...[...bloecke.values()].flat(), ...doppelt].slice(0, anzahl - gewaehlt.size));
  return alle.filter((q) => gewaehlt.has(q));
}

/** Zufällige Fragenzahl innerhalb der üblichen Spanne, beide Grenzen eingeschlossen. */
export function zufaelligeFragenzahl([min, max], rng = Math.random) {
  return min + Math.floor(rng() * (max - min + 1));
}

/** Position einer Serienfrage: Fall x von y, Lösung n von m. */
export function getSerienInfo(session, index = session?.currentIndex ?? 0) {
  const qs = (session?.questions || []).filter((q) => q?.form === "serie" && !q.fallstudieId);
  const q = session?.questions?.[index];
  if (!q || !qs.includes(q)) return null;
  const id = (x) => x.serieId || x.id;
  const faelle = [...new Set(qs.map(id))];
  const gruppe = qs.filter((x) => id(x) === id(q));
  return { fall: faelle.indexOf(id(q)) + 1, faelle: faelle.length, position: gruppe.indexOf(q) + 1, anzahl: gruppe.length };
}
