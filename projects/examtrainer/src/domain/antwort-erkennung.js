/**
 * Erkennt die gewählte Antwort aus einem frei getippten oder diktierten Lösungsweg (#83).
 *
 * Deterministisch und seiteneffektfrei. Liefert `null`, wenn der Text keine eindeutige Antwort nennt –
 * dann gilt, was in der Oberfläche angeklickt ist.
 *
 * Unterstützt: einzel, serie, fallstudie (Buchstaben bzw. Optionstext), mehrfach (mehrere Buchstaben)
 * und raster (Folge aus Ja/Nein). Dropdown, Zuordnung und Reihenfolge werden weiter angeklickt.
 */

const KEY_GRENZE = "(?<![\\p{L}\\d])";
const KEY_ENDE = "(?![\\p{L}\\d])";
const HINWEISWORT =
  "(?:antwort(?:en)?|l(?:ö|oe)sung(?:en)?|optionen?|auswahl|wahl|richtig\\s+(?:ist|sind)|ich\\s+(?:nehme|w(?:ä|ae)hle|sage|tippe(?:\\s+auf)?)|tipp|answer)";

function normalisiere(text) {
  return String(text || "")
    .toLowerCase()
    .normalize("NFKC")
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim();
}

function optionsText(opt) {
  return [opt?.de, opt?.en, opt?.text].filter((v) => typeof v === "string" && v.trim());
}

function optionKeys(question) {
  return (Array.isArray(question.optionen) ? question.optionen : [])
    .map((o) => (o && typeof o.key === "string" ? o.key : null))
    .filter(Boolean);
}

const AUSSCHLUSS_MUSTER =
  /(?:ausschlie(?:ß|ss)|ausgeschlossen|scheide(?:t|n)\s+aus|f(?:ä|ae)llt\s+(?:auf\s+jeden\s+fall\s+)?(?:raus|weg)|(?:ist|w(?:ä|ae)re|sind)\s+(?:erstmal\s+)?(?:egal|falsch|ein\s+k(?:ö|oe)der|k(?:ö|oe)der|nicht|raus|weg)|nicht\s+(?:richtig|gemeint|n(?:ö|oe)tig)|brauchen\s+wir\s+nicht|kein(?:e|en)?\s+)/iu;

function istAusgeschlossen(text, start, ende) {
  const davor = String(text).slice(Math.max(0, start - 45), start);
  const danach = String(text).slice(ende, Math.min(String(text).length, ende + 50));
  // Prüfe nur innerhalb desselben Satzteils (bis Satzende . ! ? ;)
  const lokalDavor = davor.split(/[.!?;]/).pop() || "";
  const lokalDanach = (danach.split(/[.!?;]/)[0] || "");
  return AUSSCHLUSS_MUSTER.test(`${lokalDavor} ${lokalDanach}`);
}

/** Buchstaben nach einem Hinweiswort („Antwort B“, „Lösung: b und d“, „B denke ich, ist richtig“). */
function keysNachHinweis(text, keys) {
  const keyMuster = keys.map((k) => k.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|");
  const liste = `(?:${keyMuster})(?:\\s*(?:,|;|/|\\+|&|und|and|sowie)\\s*(?:${keyMuster}))*`;
  const re = new RegExp(`${HINWEISWORT}\\s*(?:ist|sind|lautet|lauten|=|:|-)?\\s*${KEY_GRENZE}(${liste})${KEY_ENDE}`, "giu");
  const treffer = [];
  for (const m of String(text).matchAll(re)) {
    for (const teil of m[1].split(/\s*(?:,|;|\/|\+|&|\bund\b|\band\b|\bsowie\b)\s*/iu)) {
      const k = keys.find((key) => key.toLowerCase() === teil.trim().toLowerCase());
      if (k && !treffer.includes(k)) treffer.push(k);
    }
  }
  if (treffer.length === 0) {
    const nachgestellt = new RegExp(
      `${KEY_GRENZE}(${keyMuster})${KEY_ENDE}\\s*(?:denke\\s+ich\\s*,?\\s*)?(?:ist|w(?:ä|ae)re)\\s+(?:hier\\s+)?(?:richtig|korrekt|die\\s+(?:richtige|beste))`,
      "giu"
    );
    for (const m of String(text).matchAll(nachgestellt)) {
      const k = keys.find((key) => key.toLowerCase() === m[1].trim().toLowerCase());
      if (k && !treffer.includes(k)) treffer.push(k);
    }
  }
  return treffer;
}

/** Alleinstehende Großbuchstaben, die einem Optionsschlüssel entsprechen („B, weil …“, „… also D“), ohne ausgeschlossene Köder. */
function freieKeys(text, keys) {
  const str = String(text);
  const treffer = [];
  for (const k of keys) {
    const re = new RegExp(`${KEY_GRENZE}${k.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}${KEY_ENDE}`, "gu");
    const matches = [...str.matchAll(re)];
    const aktiv = matches.some((m) => !istAusgeschlossen(str, m.index, m.index + m[0].length));
    if (aktiv) treffer.push(k);
  }
  return treffer;
}

/** Optionen, deren Text (de/en) vollständig im Lösungsweg vorkommt und nicht ausdrücklich ausgeschlossen wird. */
function keysNachOptionstext(text, question) {
  const str = String(text);
  const norm = ` ${normalisiere(str)} `;
  const treffer = [];
  for (const opt of Array.isArray(question.optionen) ? question.optionen : []) {
    const passt = optionsText(opt).some((t) => {
      const n = normalisiere(t);
      if (n.length < 2) return false;
      const idx = norm.indexOf(` ${n} `);
      if (idx === -1) return false;
      return !istAusgeschlossen(norm, idx, idx + n.length + 2);
    });
    if (passt && typeof opt.key === "string") treffer.push(opt.key);
  }
  return treffer;
}

function erkenneEinzel(question, text) {
  const keys = optionKeys(question);
  if (keys.length === 0) return null;
  const hinweis = keysNachHinweis(text, keys);
  if (hinweis.length === 1) return hinweis[0];
  const frei = freieKeys(text, keys);
  if (frei.length === 1) return frei[0];
  const nachText = keysNachOptionstext(text, question);
  if (nachText.length === 1) return nachText[0];
  return null;
}

function erkenneMehrfach(question, text) {
  const keys = optionKeys(question);
  if (keys.length === 0) return null;
  const hinweis = keysNachHinweis(text, keys);
  if (hinweis.length > 0) return [...hinweis].sort();
  const frei = freieKeys(text, keys);
  if (frei.length > 0) return frei;
  const nachText = keysNachOptionstext(text, question);
  return nachText.length > 0 ? nachText : null;
}

const JA_NEIN = /(?<![\p{L}\d])(ja|nein|yes|no)(?![\p{L}\d])/giu;
const NUR_TRENNER = /^[\s,;/·|.:()\-–—\d]*$/u;

function erkenneRaster(question, text) {
  const aussagen = Array.isArray(question.aussagen) ? question.aussagen : [];
  const n = aussagen.length;
  if (n === 0) return null;
  const marken = [...String(text).matchAll(JA_NEIN)].map((m) => ({
    wert: m[1].toLowerCase() === "ja" || m[1].toLowerCase() === "yes",
    start: m.index,
    ende: m.index + m[0].length
  }));
  if (marken.length < n) return null;
  // Erste zusammenhängende Folge aus n Ja/Nein, nur durch Trenner/Nummern getrennt („Ja, Nein, Ja“, „1 Ja 2 Nein 3 Ja“).
  for (let i = 0; i + n <= marken.length; i += 1) {
    let zusammen = true;
    for (let j = i; j < i + n - 1; j += 1) {
      if (!NUR_TRENNER.test(String(text).slice(marken[j].ende, marken[j + 1].start))) {
        zusammen = false;
        break;
      }
    }
    if (zusammen) {
      const antwort = {};
      aussagen.forEach((a, idx) => {
        antwort[a.id] = marken[i + idx].wert;
      });
      return antwort;
    }
  }
  if (marken.length === n) {
    const antwort = {};
    aussagen.forEach((a, idx) => {
      antwort[a.id] = marken[idx].wert;
    });
    return antwort;
  }
  return null;
}

/**
 * @returns {{ antwort: unknown, anzeige: string } | null}
 */
export function erkenneAntwort(question, text) {
  if (!question || typeof text !== "string" || !text.trim()) return null;
  const form = question.form;
  const mehrereRichtig =
    Array.isArray(question.optionen) && question.optionen.filter((o) => o && o.richtig).length > 1;

  if (form === "einzel" || form === "serie" || (form === "fallstudie" && !mehrereRichtig)) {
    const key = erkenneEinzel(question, text);
    return key ? { antwort: key, anzeige: key } : null;
  }
  if (form === "mehrfach" || (form === "fallstudie" && mehrereRichtig)) {
    const keys = erkenneMehrfach(question, text);
    return keys ? { antwort: keys, anzeige: keys.join(", ") } : null;
  }
  if (form === "raster") {
    const map = erkenneRaster(question, text);
    return map
      ? { antwort: map, anzeige: question.aussagen.map((a) => (map[a.id] ? "Ja" : "Nein")).join(" · ") }
      : null;
  }
  return null;
}

/** Ob für die Frage schon eine (angeklickte) Antwort vorliegt, die ohne Texterkennung eingereicht werden kann. */
export function hatAntwort(question, answer) {
  if (!question) return false;
  if (question.form === "reihenfolge") return true; // Reihenfolge hat immer ein Layout
  if (answer === undefined || answer === null) return false;
  if (typeof answer === "string") return answer.length > 0;
  if (Array.isArray(answer)) return answer.length > 0;
  if (typeof answer === "object") return Object.keys(answer).length > 0;
  return false;
}

/** Kurzer Hinweis unter dem Lösungsweg, welche Antwort beim Einreichen zählt (#83). */
export function erkennungsHinweis(question, text, hatBereitsGewaehlt = false) {
  if (!question) return "";
  if (hatBereitsGewaehlt) return "Deine angeklickte Auswahl gilt (wird beim Einreichen nicht überschrieben).";
  if (!String(text || "").trim()) return "";
  const erkannt = erkenneAntwort(question, text);
  if (erkannt) return `Erkannte Antwort: ${erkannt.anzeige}`;
  if (["dropdown", "zuordnung", "reihenfolge"].includes(question.form)) return "Bei diesem Aufgabentyp zählt die angeklickte Antwort.";
  return "Noch keine Antwort erkannt – nenne sie (z. B. „Antwort B“) oder klicke sie an.";
}
