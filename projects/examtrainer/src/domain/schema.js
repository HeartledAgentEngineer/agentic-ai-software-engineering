import {
  VALID_EXAMS,
  VALID_FORMS,
  VALID_DIFFICULTIES,
  VALID_ERROR_PATTERNS
} from "../data/profiles.js";

const ID_PATTERN = /^[a-z0-9]+-[a-z0-9-]+-[0-9]{3,5}$/;
const PACK_ID_PATTERN = /^[a-z0-9][a-z0-9._-]{2,63}$/;
const DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;
/** Kennzeichnung der Herkunft: KI-erstellt aus Lernmaterial; „eigenformulierung“ bleibt als Altwert lesbar. */
export const ERLAUBTE_HERKUNFT = ["ki-erstellt", "eigenformulierung"];

const OFFICIAL_URL_PATTERN = /^https:\/\/(learn\.microsoft\.com|docs\.microsoft\.com|azure\.microsoft\.com)\//i;

function isNonEmptyString(value) {
  return typeof value === "string" && value.trim().length > 0;
}

function validateBilingual(obj, path, errors) {
  if (!obj || typeof obj !== "object" || Array.isArray(obj)) {
    errors.push(`${path}: Zweisprachiges Objekt { de, en } erforderlich.`);
    return false;
  }
  let ok = true;
  if (!isNonEmptyString(obj.de)) {
    errors.push(`${path}.de: Deutscher Text fehlt oder ist leer.`);
    ok = false;
  }
  if (!isNonEmptyString(obj.en)) {
    errors.push(`${path}.en: Englischer Text fehlt oder ist leer.`);
    ok = false;
  }
  return ok;
}

function validateOptions(frage, prefix, errors, { exactCorrect = null, minCorrect = 1, minOptions = 2 } = {}) {
  if (!Array.isArray(frage.optionen) || frage.optionen.length < minOptions) {
    errors.push(`${prefix}.optionen: Mindestens ${minOptions} Antwortoptionen erforderlich.`);
    return;
  }
  const seenKeys = new Set();
  let correctCount = 0;
  frage.optionen.forEach((opt, idx) => {
    const op = `${prefix}.optionen[${idx}]`;
    if (!opt || typeof opt !== "object") {
      errors.push(`${op}: Ungültiges Optionsobjekt.`);
      return;
    }
    if (!isNonEmptyString(opt.key)) {
      errors.push(`${op}.key: Kennbuchstabe/-schlüssel fehlt.`);
    } else if (seenKeys.has(opt.key)) {
      errors.push(`${op}.key: Doppelter Optionsschlüssel „${opt.key}“.`);
    } else {
      seenKeys.add(opt.key);
    }
    if (!isNonEmptyString(opt.de)) errors.push(`${op}.de: Deutscher Optionstext fehlt.`);
    if (!isNonEmptyString(opt.en)) errors.push(`${op}.en: Englischer Optionstext fehlt.`);
    if (typeof opt.richtig !== "boolean") {
      errors.push(`${op}.richtig: Wahrheitswert (true/false) erforderlich.`);
    } else if (opt.richtig) {
      correctCount += 1;
    }
    validateBilingual(opt.erklaerung, `${op}.erklaerung`, errors);
  });

  if (exactCorrect !== null && correctCount !== exactCorrect) {
    errors.push(`${prefix}.optionen: Genau ${exactCorrect} richtige Option erwartet, gefunden: ${correctCount}.`);
  } else if (exactCorrect === null && correctCount < minCorrect) {
    errors.push(`${prefix}.optionen: Mindestens ${minCorrect} richtige Optionen erwartet, gefunden: ${correctCount}.`);
  }
}

export function validateQuestion(frage, index, { packExam = null, caseStudyIds = new Set(), requireApproved = true } = {}) {
  const errors = [];
  const prefix = `fragen[${index}]${frage && frage.id ? ` (${frage.id})` : ""}`;

  if (!frage || typeof frage !== "object" || Array.isArray(frage)) {
    return [`${prefix}: Frage muss ein JSON-Objekt sein.`];
  }

  if (!isNonEmptyString(frage.id) || !ID_PATTERN.test(frage.id)) {
    errors.push(`${prefix}.id: Ungültige stabile ID (erwartet z. B. „ai103-agents-0001“).`);
  }

  if (!VALID_EXAMS.includes(frage.pruefung)) {
    errors.push(`${prefix}.pruefung: Muss eine von ${VALID_EXAMS.join(", ")} sein.`);
  } else if (packExam && frage.pruefung !== packExam) {
    errors.push(`${prefix}.pruefung: „${frage.pruefung}“ passt nicht zur Paket-Prüfung „${packExam}“.`);
  }

  if (!isNonEmptyString(frage.bereich)) errors.push(`${prefix}.bereich: Prüfungsbereich fehlt.`);
  if (!isNonEmptyString(frage.teilziel)) errors.push(`${prefix}.teilziel: Teilziel fehlt.`);
  if (!isNonEmptyString(frage.kompetenz)) errors.push(`${prefix}.kompetenz: Kompetenz-Schlüssel fehlt.`);

  if (!VALID_DIFFICULTIES.includes(frage.schwierigkeit)) {
    errors.push(`${prefix}.schwierigkeit: Muss leicht, mittel oder schwer sein.`);
  }

  if (!VALID_FORMS.includes(frage.form)) {
    errors.push(`${prefix}.form: Unbekannte Aufgabenform „${frage.form}“.`);
  }

  if (frage.fehlermuster !== undefined) {
    if (!Array.isArray(frage.fehlermuster)) {
      errors.push(`${prefix}.fehlermuster: Muss ein Array sein.`);
    } else {
      for (const m of frage.fehlermuster) {
        if (!VALID_ERROR_PATTERNS.includes(m)) {
          errors.push(`${prefix}.fehlermuster: Unbekanntes Fehlermuster „${m}“.`);
        }
      }
    }
  }

  validateBilingual(frage.text, `${prefix}.text`, errors);
  validateBilingual(frage.frage, `${prefix}.frage`, errors);
  validateBilingual(frage.merksatz, `${prefix}.merksatz`, errors);

  // Offizielle Quellenpflicht
  if (!Array.isArray(frage.quellen) || frage.quellen.length < 1) {
    errors.push(`${prefix}.quellen: Mindestens eine offizielle Microsoft-Quelle erforderlich.`);
  } else {
    frage.quellen.forEach((q, qi) => {
      const qp = `${prefix}.quellen[${qi}]`;
      if (!q || typeof q !== "object") {
        errors.push(`${qp}: Ungültiges Quellenobjekt.`);
        return;
      }
      if (!isNonEmptyString(q.titel)) errors.push(`${qp}.titel: Quellentitel fehlt.`);
      if (!isNonEmptyString(q.url) || !OFFICIAL_URL_PATTERN.test(q.url)) {
        errors.push(`${qp}.url: Nur offizielle Microsoft-Learn-/Docs-/Azure-URLs erlaubt.`);
      }
      if (!isNonEmptyString(q.abgerufenAm) || !DATE_PATTERN.test(q.abgerufenAm)) {
        errors.push(`${qp}.abgerufenAm: Abrufdatum im Format YYYY-MM-DD erforderlich.`);
      }
    });
  }

  // Herkunfts- und Prüfstand-Prüfung (Schutzgrenze)
  const ps = frage.pruefstand;
  if (!ps || typeof ps !== "object") {
    errors.push(`${prefix}.pruefstand: Prüfstand-Metadaten fehlen.`);
  } else {
    if (!ERLAUBTE_HERKUNFT.includes(ps.herkunft)) {
      errors.push(`${prefix}.pruefstand.herkunft: Nur „ki-erstellt“ (Altwert „eigenformulierung“) erlaubt – keine Prüfungsdumps oder Fremdtexte.`);
    }
    if (!["freigegeben", "in_pruefung", "gesperrt"].includes(ps.status)) {
      errors.push(`${prefix}.pruefstand.status: Ungültiger Status „${ps.status}“.`);
    } else if (requireApproved && ps.status !== "freigegeben") {
      errors.push(`${prefix}.pruefstand.status: Frage ist nicht freigegeben (Status: „${ps.status}“).`);
    }
    if (!isNonEmptyString(ps.erstellerModell)) errors.push(`${prefix}.pruefstand.erstellerModell: Fehlt.`);
    if (!isNonEmptyString(ps.prueferModell)) errors.push(`${prefix}.pruefstand.prueferModell: Fehlt.`);
    if (!isNonEmptyString(ps.prueferFamilie)) errors.push(`${prefix}.pruefstand.prueferFamilie: Fehlt.`);
    if (!isNonEmptyString(ps.geprueftAm) || !DATE_PATTERN.test(ps.geprueftAm)) {
      errors.push(`${prefix}.pruefstand.geprueftAm: Datum YYYY-MM-DD erforderlich.`);
    }
  }

  // Formspezifische Validierung
  switch (frage.form) {
    case "einzel":
      validateOptions(frage, prefix, errors, { exactCorrect: 1, minOptions: 2 });
      break;
    case "mehrfach":
      validateOptions(frage, prefix, errors, { minCorrect: 2, minOptions: 3 });
      if (frage.auswahlAnzahl !== undefined) {
        const correctTotal = Array.isArray(frage.optionen)
          ? frage.optionen.filter((o) => o && o.richtig === true).length
          : 0;
        if (!Number.isInteger(frage.auswahlAnzahl) || frage.auswahlAnzahl !== correctTotal) {
          errors.push(`${prefix}.auswahlAnzahl: Muss der Anzahl richtiger Optionen (${correctTotal}) entsprechen.`);
        }
      }
      break;
    case "serie":
      validateOptions(frage, prefix, errors, { exactCorrect: 1, minOptions: 2 });
      if (!isNonEmptyString(frage.serieId)) {
        errors.push(`${prefix}.serieId: Ja/Nein-Serien benötigen eine gemeinsame serieId.`);
      }
      break;
    case "raster":
      if (!Array.isArray(frage.aussagen) || frage.aussagen.length < 2) {
        errors.push(`${prefix}.aussagen: Mindestens 2 Aussagen für ein Ja/Nein-Raster erforderlich.`);
      } else {
        const seen = new Set();
        frage.aussagen.forEach((a, ai) => {
          const ap = `${prefix}.aussagen[${ai}]`;
          if (!a || typeof a !== "object") {
            errors.push(`${ap}: Ungültiges Aussage-Objekt.`);
            return;
          }
          if (!isNonEmptyString(a.id) || seen.has(a.id)) {
            errors.push(`${ap}.id: Eindeutige Aussagen-ID fehlt oder doppelt.`);
          } else {
            seen.add(a.id);
          }
          if (!isNonEmptyString(a.de)) errors.push(`${ap}.de: Deutscher Text fehlt.`);
          if (!isNonEmptyString(a.en)) errors.push(`${ap}.en: Englischer Text fehlt.`);
          if (typeof a.richtig !== "boolean") errors.push(`${ap}.richtig: Wahrheitswert erforderlich.`);
          validateBilingual(a.erklaerung, `${ap}.erklaerung`, errors);
        });
      }
      break;
    case "dropdown":
      if (!isNonEmptyString(frage.codeVorlage)) {
        errors.push(`${prefix}.codeVorlage: Vorlagentext mit Platzhaltern ({{0}}, …) fehlt.`);
      }
      if (!Array.isArray(frage.luecken) || frage.luecken.length < 1) {
        errors.push(`${prefix}.luecken: Mindestens eine Dropdown-Lücke erforderlich.`);
      } else {
        const seen = new Set();
        frage.luecken.forEach((l, li) => {
          const lp = `${prefix}.luecken[${li}]`;
          if (!l || typeof l !== "object") {
            errors.push(`${lp}: Ungültige Lücke.`);
            return;
          }
          if (!isNonEmptyString(l.id) || seen.has(l.id)) {
            errors.push(`${lp}.id: Eindeutige Lücken-ID fehlt oder doppelt.`);
          } else {
            seen.add(l.id);
          }
          validateBilingual(l.label, `${lp}.label`, errors);
          if (!Array.isArray(l.optionen) || l.optionen.length < 2) {
            errors.push(`${lp}.optionen: Mindestens 2 Auswahlwerte erforderlich.`);
          } else if (!l.optionen.includes(l.richtig)) {
            errors.push(`${lp}.richtig: Korrekter Wert „${l.richtig}“ ist nicht in optionen enthalten.`);
          }
          validateBilingual(l.erklaerung, `${lp}.erklaerung`, errors);
          if (isNonEmptyString(frage.codeVorlage) && !frage.codeVorlage.includes(`{{${li}}}`)) {
            errors.push(`${prefix}.codeVorlage: Platzhalter {{${li}}} fehlt für Lücke „${l.id}“.`);
          }
        });
      }
      break;
    case "zuordnung":
      if (!Array.isArray(frage.zuordnungQuellen) || frage.zuordnungQuellen.length < 2) {
        errors.push(`${prefix}.zuordnungQuellen: Mindestens 2 Quell-Elemente erforderlich.`);
      }
      if (!Array.isArray(frage.zuordnungZiele) || frage.zuordnungZiele.length < 2) {
        errors.push(`${prefix}.zuordnungZiele: Mindestens 2 Ziel-Elemente erforderlich.`);
      }
      if (Array.isArray(frage.zuordnungQuellen) && Array.isArray(frage.zuordnungZiele)) {
        const qIds = new Set();
        frage.zuordnungQuellen.forEach((q, qi) => {
          if (!q || !isNonEmptyString(q.id) || qIds.has(q.id)) {
            errors.push(`${prefix}.zuordnungQuellen[${qi}].id: Fehlt oder doppelt.`);
          } else {
            qIds.add(q.id);
          }
          if (!q || !isNonEmptyString(q.de) || !isNonEmptyString(q.en)) {
            errors.push(`${prefix}.zuordnungQuellen[${qi}]: de und en erforderlich.`);
          }
        });
        const zIds = new Set();
        frage.zuordnungZiele.forEach((z, zi) => {
          const zp = `${prefix}.zuordnungZiele[${zi}]`;
          if (!z || !isNonEmptyString(z.id) || zIds.has(z.id)) {
            errors.push(`${zp}.id: Fehlt oder doppelt.`);
          } else {
            zIds.add(z.id);
          }
          if (!z || !isNonEmptyString(z.de) || !isNonEmptyString(z.en)) {
            errors.push(`${zp}: de und en erforderlich.`);
          }
          if (!z || !qIds.has(z.richtigQuelleId)) {
            errors.push(`${zp}.richtigQuelleId: Verweist auf unbekannte Quelle „${z && z.richtigQuelleId}“.`);
          }
          validateBilingual(z && z.erklaerung, `${zp}.erklaerung`, errors);
        });
      }
      break;
    case "reihenfolge":
      if (!Array.isArray(frage.schritte) || frage.schritte.length < 3) {
        errors.push(`${prefix}.schritte: Mindestens 3 Schritte für eine Reihenfolge-Aufgabe erforderlich.`);
      } else {
        const sIds = new Set();
        frage.schritte.forEach((s, si) => {
          const sp = `${prefix}.schritte[${si}]`;
          if (!s || !isNonEmptyString(s.id) || sIds.has(s.id)) {
            errors.push(`${sp}.id: Eindeutige Schritt-ID fehlt oder doppelt.`);
          } else {
            sIds.add(s.id);
          }
          if (!s || !isNonEmptyString(s.de) || !isNonEmptyString(s.en)) {
            errors.push(`${sp}: de und en erforderlich.`);
          }
          validateBilingual(s && s.erklaerung, `${sp}.erklaerung`, errors);
        });
      }
      break;
    case "fallstudie":
      if (!isNonEmptyString(frage.fallstudieId)) {
        errors.push(`${prefix}.fallstudieId: Verweis auf Fallstudie fehlt.`);
      } else if (!caseStudyIds.has(frage.fallstudieId)) {
        errors.push(`${prefix}.fallstudieId: Fallstudie „${frage.fallstudieId}“ ist im Paket nicht definiert.`);
      }
      validateOptions(frage, prefix, errors, { minCorrect: 1, minOptions: 2 });
      break;
    default:
      break;
  }

  return errors;
}

/**
 * Validiert ein vollständiges JSON-Fragenpaket atomar.
 * Bestehende Daten werden niemals verändert; bei Fehlern liefert ok=false + Fehlerliste.
 *
 * @param {unknown} rawInput JSON-String oder bereits geparstes Objekt
 * @param {object} options
 * @param {string[]} [options.existingIds] Bereits im Profil vorhandene Fragen-IDs
 * @param {"reject"|"skip"} [options.duplicatePolicy="reject"] Umgang mit bereits vorhandenen IDs
 * @param {boolean} [options.requireApproved=true] Nur freigegebene Fragen akzeptieren
 */
export function validateQuestionPack(
  rawInput,
  { existingIds = [], duplicatePolicy = "reject", requireApproved = true } = {}
) {
  let pack = rawInput;
  if (typeof rawInput === "string") {
    try {
      pack = JSON.parse(rawInput);
    } catch (err) {
      return {
        ok: false,
        errors: [`Ungültiges JSON: ${err.message}`],
        warnings: [],
        acceptedQuestions: [],
        skippedDuplicateIds: []
      };
    }
  }

  const errors = [];
  const warnings = [];

  if (!pack || typeof pack !== "object" || Array.isArray(pack)) {
    return {
      ok: false,
      errors: ["Das Fragenpaket muss ein JSON-Objekt sein."],
      warnings,
      acceptedQuestions: [],
      skippedDuplicateIds: []
    };
  }

  if (pack.schemaVersion !== "1.0") {
    errors.push(`schemaVersion muss "1.0" sein (gefunden: ${JSON.stringify(pack.schemaVersion)}).`);
  }
  if (!isNonEmptyString(pack.paketId) || !PACK_ID_PATTERN.test(pack.paketId)) {
    errors.push("paketId fehlt oder entspricht nicht dem Muster (Kleinbuchstaben, Ziffern, . _ -).");
  }
  if (!VALID_EXAMS.includes(pack.pruefung)) {
    errors.push(`pruefung muss eine von ${VALID_EXAMS.join(", ")} sein.`);
  }
  if (!isNonEmptyString(pack.erstelltAm) || Number.isNaN(Date.parse(pack.erstelltAm))) {
    errors.push("erstelltAm muss ein gültiger ISO-Zeitstempel sein.");
  }

  const caseStudyIds = new Set();
  const fallstudien = Array.isArray(pack.fallstudien) ? pack.fallstudien : [];
  if (pack.fallstudien !== undefined && !Array.isArray(pack.fallstudien)) {
    errors.push("fallstudien muss ein Array sein.");
  } else {
    fallstudien.forEach((cs, idx) => {
      const cp = `fallstudien[${idx}]`;
      if (!cs || typeof cs !== "object") {
        errors.push(`${cp}: Ungültige Fallstudie.`);
        return;
      }
      if (!isNonEmptyString(cs.id) || caseStudyIds.has(cs.id)) {
        errors.push(`${cp}.id: Eindeutige Fallstudien-ID fehlt oder doppelt.`);
      } else {
        caseStudyIds.add(cs.id);
      }
      validateBilingual(cs.titel, `${cp}.titel`, errors);
      validateBilingual(cs.uebersicht, `${cp}.uebersicht`, errors);
      validateBilingual(cs.umgebung, `${cp}.umgebung`, errors);
      validateBilingual(cs.anforderungen, `${cp}.anforderungen`, errors);
    });
  }

  if (pack.bereiche !== undefined) {
    if (!Array.isArray(pack.bereiche)) {
      errors.push("bereiche muss ein Array sein.");
    } else {
      pack.bereiche.forEach((b, bi) => {
        if (!b || !isNonEmptyString(b.id) || !isNonEmptyString(b.name) || !isNonEmptyString(b.gewicht)) {
          errors.push(`bereiche[${bi}]: id, name und gewicht sind Pflichtfelder.`);
        }
      });
    }
  }

  if (!Array.isArray(pack.fragen) || pack.fragen.length === 0) {
    errors.push("fragen muss mindestens eine Frage enthalten.");
    return { ok: false, errors, warnings, acceptedQuestions: [], skippedDuplicateIds: [] };
  }

  const existingSet = new Set(existingIds);
  const seenInPack = new Set();
  const acceptedQuestions = [];
  const skippedDuplicateIds = [];

  pack.fragen.forEach((frage, idx) => {
    const qErrors = validateQuestion(frage, idx, {
      packExam: VALID_EXAMS.includes(pack.pruefung) ? pack.pruefung : null,
      caseStudyIds,
      requireApproved
    });
    errors.push(...qErrors);

    if (frage && isNonEmptyString(frage.id)) {
      if (seenInPack.has(frage.id)) {
        errors.push(`fragen[${idx}] (${frage.id}): Doppelte Fragen-ID innerhalb desselben Pakets.`);
      } else {
        seenInPack.add(frage.id);
        if (existingSet.has(frage.id)) {
          if (duplicatePolicy === "skip") {
            skippedDuplicateIds.push(frage.id);
            warnings.push(`Frage „${frage.id}“ existiert bereits im Profil und wurde übersprungen.`);
          } else {
            errors.push(`fragen[${idx}] (${frage.id}): ID existiert bereits im Profil (Duplikat-Schutz).`);
          }
        } else if (qErrors.length === 0) {
          acceptedQuestions.push(structuredClone(frage));
        }
      }
    }
  });

  if (errors.length > 0) {
    return {
      ok: false,
      errors,
      warnings,
      acceptedQuestions: [],
      skippedDuplicateIds: []
    };
  }

  return {
    ok: true,
    errors: [],
    warnings,
    packMeta: {
      paketId: pack.paketId,
      titel: pack.titel || pack.paketId,
      pruefung: pack.pruefung,
      erstelltAm: pack.erstelltAm
    },
    bereiche: Array.isArray(pack.bereiche) ? structuredClone(pack.bereiche) : [],
    fallstudien: structuredClone(fallstudien),
    acceptedQuestions,
    skippedDuplicateIds
  };
}

/**
 * Filtert gespeicherte/zurückgespielte importierte Inhalte (Backup-Import, Reload) mit
 * derselben Schemaprüfung wie der Fragenpaket-Import. Ungültige Einträge werden verworfen.
 * Fallstudien werden zuerst geprüft; Fragen vom Typ „fallstudie“ brauchen eine gültige
 * Fallstudie derselben Liste.
 */
export function filterValidImportedContent(examCode, questions, caseStudies) {
  const csErrors = [];
  const validCs = [];
  const csIds = new Set();
  (Array.isArray(caseStudies) ? caseStudies : []).forEach((cs, idx) => {
    const before = csErrors.length;
    const cp = `fallstudien[${idx}]`;
    if (!cs || typeof cs !== "object" || Array.isArray(cs)) return;
    if (!isNonEmptyString(cs.id) || csIds.has(cs.id)) return;
    validateBilingual(cs.titel, `${cp}.titel`, csErrors);
    validateBilingual(cs.uebersicht, `${cp}.uebersicht`, csErrors);
    validateBilingual(cs.umgebung, `${cp}.umgebung`, csErrors);
    validateBilingual(cs.anforderungen, `${cp}.anforderungen`, csErrors);
    if (csErrors.length === before) {
      csIds.add(cs.id);
      validCs.push(cs);
    }
  });

  const validQ = [];
  const qIds = new Set();
  (Array.isArray(questions) ? questions : []).forEach((q, idx) => {
    if (!q || typeof q !== "object" || Array.isArray(q)) return;
    const errs = validateQuestion(q, idx, {
      packExam: examCode,
      caseStudyIds: csIds,
      requireApproved: true
    });
    if (errs.length === 0 && !qIds.has(q.id)) {
      qIds.add(q.id);
      validQ.push(q);
    }
  });
  return { questions: validQ, caseStudies: validCs };
}
