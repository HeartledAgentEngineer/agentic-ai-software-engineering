/**
 * Lösungsweg-Bewertungen (#9): lokaler Speicher für eingereichte Erklärungen
 * und die Bewertung, die die gewählte KI zurückschreibt.
 *
 * Datei: <dataDir>/bewertungen.json — eine Liste von Einträgen
 *   { auftrag, exam, questionId, ziel, begruendung, antwortZusammenfassung,
 *     erstelltAm, status: "offen" | "bewertet",
 *     bewertung?: { urteil, tiefe, thema, feedback, luecken, bewertetAm } }
 * Geschrieben wird atomar (tmp + rename). Keine Netzaufrufe.
 */
import fs from "node:fs";
import path from "node:path";
import { randomBytes } from "node:crypto";

export const URTEILE = new Set(["richtig", "teilweise", "falsch"]);
export const BEGRUENDUNG_MIN = 15;
export const BEGRUENDUNG_MAX = 4000;
const MAX_EINTRAEGE = 2000;

/** Eigene Gruppierung für die Erklär-Bilanz, keine offizielle Microsoft-Gliederung. */
export const THEMEN = [
  "Planung, Sicherheit & Betrieb",
  "Generative KI & Prompting",
  "Agenten & Workflows",
  "RAG & Azure AI Search",
  "Bild & Video",
  "Sprache, Übersetzung & Speech",
  "Dokumente & Content Understanding",
  "Verantwortungsvolle KI & Content Safety",
  "Sonstiges"
];

export class BewertungsStore {
  constructor(dataDir) {
    this.file = path.join(dataDir, "bewertungen.json");
  }

  list() {
    try {
      const data = JSON.parse(fs.readFileSync(this.file, "utf-8"));
      return Array.isArray(data) ? data.filter((e) => e && typeof e === "object") : [];
    } catch {
      return [];
    }
  }

  #save(list) {
    fs.mkdirSync(path.dirname(this.file), { recursive: true });
    const tmp = `${this.file}.${process.pid}.tmp`;
    fs.writeFileSync(tmp, JSON.stringify(list.slice(-MAX_EINTRAEGE), null, 2), "utf-8");
    fs.renameSync(tmp, this.file);
  }

  neueAuftragsId() {
    return `lw-${randomBytes(9).toString("base64url")}`;
  }

  anlegen(eintrag) {
    const list = this.list();
    list.push({ ...eintrag, status: "offen" });
    this.#save(list);
  }

  /** Trägt eine Bewertung ein. Liefert { ok, code, error?, eintrag? }. */
  fortschritt(auftrag, phase) {
    const list = this.list();
    const item = list.find(e => e.auftrag === auftrag);
    if (!item) return 404;
    if (item.status !== "offen") return 409;
    if (phase === "abgeholt" && item.phase) return 200;
    item.phase = phase;
    item.signalAm = new Date().toISOString();
    this.#save(list);
    return 200;
  }

  bewerten(body) {
    const fehler = pruefeBewertung(body);
    if (fehler) return { ok: false, code: 400, error: fehler };
    const list = this.list();
    const eintrag = list.find((e) => e.auftrag === body.auftrag);
    if (!eintrag) return { ok: false, code: 404, error: "Unbekannter Auftrag." };
    eintrag.status = "bewertet";
    delete eintrag.phase;
    delete eintrag.signalAm;
    eintrag.bewertung = {
      urteil: body.urteil,
      tiefe: body.tiefe,
      thema: body.thema.trim().slice(0, 80),
      feedback: body.feedback.trim().slice(0, 6000),
      luecken: (body.luecken || []).filter((l) => typeof l === "string" && l.trim()).slice(0, 10).map((l) => l.trim().slice(0, 300)),
      bewertetAm: new Date().toISOString()
    };
    this.#save(list);
    return { ok: true, code: 200, eintrag };
  }
}

export function pruefeBewertung(body) {
  if (!body || typeof body !== "object" || Array.isArray(body)) return "Erwartet wird ein JSON-Objekt.";
  const erlaubt = new Set(["auftrag", "urteil", "tiefe", "thema", "feedback", "luecken"]);
  const fremd = Object.keys(body).filter((k) => !erlaubt.has(k));
  if (fremd.length) return `Unbekannte Felder: ${fremd.join(", ")}`;
  if (typeof body.auftrag !== "string" || !/^lw-[A-Za-z0-9_-]{8,32}$/.test(body.auftrag)) return "Feld auftrag fehlt oder ist ungültig.";
  if (!URTEILE.has(body.urteil)) return "urteil muss richtig, teilweise oder falsch sein.";
  if (!Number.isInteger(body.tiefe) || body.tiefe < 0 || body.tiefe > 4) return "tiefe muss eine ganze Zahl von 0 bis 4 sein.";
  if (typeof body.thema !== "string" || !body.thema.trim()) return "thema fehlt.";
  if (typeof body.feedback !== "string" || !body.feedback.trim()) return "feedback fehlt.";
  if (body.luecken !== undefined && !Array.isArray(body.luecken)) return "luecken muss eine Liste sein.";
  return null;
}
