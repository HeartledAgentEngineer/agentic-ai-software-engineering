/**
 * Adapter für lokale Fragenpakete im Hermes-Spezifikationsformat v2
 * (fragen_paket.json mit questions[], interaction, context, images[], answer.image/blanks/source).
 *
 * WICHTIG: Externe Fragenpakete werden niemals ins Git-Repository kopiert, sondern
 * ausschließlich lokal im Nutzerverzeichnis (~/.examtrainer/packs/) verwaltet.
 */

import { VALID_EXAMS } from "../data/profiles.js";
import { normalizeLegacyCaseStudies } from "./legacy-case-studies.js";

const SAFE_ASSET_RE = /^(?:images\/)?[a-zA-Z0-9._-]+\.(png|jpg|jpeg|webp|gif)$/i;

export function sanitizePackId(raw) {
  const cleaned = String(raw || "")
    .toLowerCase()
    .replace(/[^a-z0-9._-]+/g, "-")
    .replace(/^[-._]+|[-._]+$/g, "")
    .slice(0, 60);
  return cleaned.length >= 3 ? cleaned : `paket-${Date.now()}`;
}

export function sanitizeRelativeAssetPath(relPath) {
  if (typeof relPath !== "string") return "";
  const normalized = relPath.trim().replace(/\\/g, "/").replace(/^\.\//, "");
  if (!normalized || normalized.includes("..") || normalized.startsWith("/")) return "";
  return SAFE_ASSET_RE.test(normalized) ? normalized : "";
}

export function detectPackFormat(obj) {
  if (!obj || typeof obj !== "object" || Array.isArray(obj)) return "unknown";
  if (obj.schemaVersion === "1.0" && Array.isArray(obj.fragen)) return "v1";
  if (Array.isArray(obj.questions)) return "hermes-v2";
  return "unknown";
}

function parseAnswerLetters(letterStr) {
  if (typeof letterStr !== "string") return [];
  const trimmed = letterStr.trim().toUpperCase();
  if (!trimmed) return [];
  if (trimmed === "YES" || trimmed === "JA") return ["YES"];
  if (trimmed === "NO" || trimmed === "NEIN") return ["NO"];
  // z. B. "B", "BD", "A, C", "A,C"
  const parts = trimmed.replace(/[^A-Z]/g, "").split("");
  return [...new Set(parts)];
}

function findWhyNotForLetter(whyNotArr, letter) {
  if (!Array.isArray(whyNotArr) || !letter) return "";
  const prefix = `${letter.toUpperCase()}:`;
  const hit = whyNotArr.find(
    (entry) => typeof entry === "string" && entry.trim().toUpperCase().startsWith(prefix)
  );
  return hit ? hit.trim().slice(prefix.length).trim() : "";
}

function normalizeExamCode(rawExam) {
  const upper = String(rawExam || "").trim().toUpperCase();
  if (VALID_EXAMS.includes(upper)) return upper;
  for (const code of VALID_EXAMS) {
    if (upper.includes(code)) return code;
  }
  return "AI-103";
}

function toBi(val, fallback = "") {
  if (val && typeof val === "object" && !Array.isArray(val)) {
    const de = typeof val.de === "string" && val.de.trim() ? val.de.trim() : "";
    const en = typeof val.en === "string" && val.en.trim() ? val.en.trim() : "";
    return { de: de || en || fallback, en: en || de || fallback };
  }
  const s = typeof val === "string" && val.trim() ? val.trim() : fallback;
  return { de: s, en: s };
}

function interactionPrompt(interaction, multiCount) {
  switch (interaction) {
    case "multi":
      return {
        de: `Wähle alle passenden Antworten (${multiCount > 1 ? `${multiCount} Optionen` : "Mehrfachauswahl"}).`,
        en: `Select all correct options (${multiCount > 1 ? `choose ${multiCount}` : "multi-select"}).`
      };
    case "yesno":
      return {
        de: "Entscheide, ob die vorgeschlagene Lösung die Anforderung erfüllt.",
        en: "Decide whether the proposed solution meets the goal."
      };
    case "hotspot":
      return {
        de: "HOTSPOT: Löse die Aufgabe für dich selbst (siehe Bild/Text) und vergleiche anschließend mit der Lösung.",
        en: "HOTSPOT: Solve the task yourself using the prompt/image, then compare with the solution."
      };
    case "dragdrop":
      return {
        de: "Zuordnung (Drag & Drop): Ordne die Elemente gedanklich/notiert zu und prüfe gegen die Lösung.",
        en: "Drag & Drop: Match the items yourself, then compare with the solution."
      };
    case "ranking":
      return {
        de: "Reihenfolge: Lege die Schrittfolge für dich fest und vergleiche anschließend mit der Lösung.",
        en: "Ordering: Determine the sequence yourself, then compare with the solution."
      };
    default:
      return {
        de: "Wähle die beste Antwortoption.",
        en: "Select the best answer option."
      };
  }
}

/**
 * Konvertiert ein Hermes-v2-Paket (fragen_paket.json) in normalisierte ExamTrainer-Fragen.
 *
 * @param {object} rawPack Geparstes fragen_paket.json
 * @param {object} [opts]
 * @param {string} [opts.packId] Stabile Paket-ID
 * @param {string} [opts.exam] Optionaler Override (z. B. aus uebergabe.json)
 * @param {string} [opts.assetBaseUrl] Präfix für relative Bildpfade (z. B. "/api/packs/hermes-ai103/assets/")
 */
export function normalizeHermesV2Pack(rawPack, { packId = null, exam = null, assetBaseUrl = "" } = {}) {
  if (!rawPack || typeof rawPack !== "object" || !Array.isArray(rawPack.questions)) {
    return { ok: false, errors: ["Kein gültiges Hermes-v2-Paket (Array 'questions' fehlt)."] };
  }

  const meta = rawPack.meta && typeof rawPack.meta === "object" ? rawPack.meta : {};
  const examCode = normalizeExamCode(exam || meta.exam || rawPack.exam || "AI-103");
  const finalPackId = sanitizePackId(packId || meta.pack_id || `hermes-${examCode.toLowerCase()}`);
  const titel = String(meta.title || `${examCode} Hermes-Fragenpaket`).slice(0, 160);
  const version = String(meta.version || "v2");
  const basePrefix = assetBaseUrl ? (assetBaseUrl.endsWith("/") ? assetBaseUrl : `${assetBaseUrl}/`) : "";

  const questions = [];
  const domainsSeen = new Map();
  let withSolutionCount = 0;

  const rawFallstudien = Array.isArray(rawPack.fallstudien)
    ? rawPack.fallstudien
    : Array.isArray(rawPack.case_studies)
      ? rawPack.case_studies
      : [];
  const fallstudien = [];
  const caseStudyIdSet = new Set();
  for (let ci = 0; ci < rawFallstudien.length; ci += 1) {
    const cs = rawFallstudien[ci];
    if (!cs || typeof cs !== "object") continue;
    const csId = typeof cs.id === "string" && cs.id.trim() ? cs.id.trim() : `${finalPackId}-cs-${ci + 1}`;
    if (caseStudyIdSet.has(csId)) continue;
    caseStudyIdSet.add(csId);
    fallstudien.push({
      id: csId,
      titel: toBi(cs.titel || cs.title, `Fallstudie ${ci + 1}`),
      uebersicht: toBi(cs.uebersicht || cs.overview, ""),
      umgebung: toBi(cs.umgebung || cs.existing_environment || cs.environment, ""),
      anforderungen: toBi(cs.anforderungen || cs.requirements, "")
    });
  }

  rawPack.questions.forEach((rawQ, idx) => {
    if (!rawQ || typeof rawQ !== "object") return;
    const rawId = rawQ.id !== undefined ? String(rawQ.id) : String(idx + 1);
    const id = `${finalPackId}-q${rawId.replace(/[^a-zA-Z0-9_-]/g, "")}`;
    const interaction = String(rawQ.interaction || rawQ.type || "single").toLowerCase();
    const context = String(rawQ.context || "standalone").toLowerCase();
    const seriesId = typeof rawQ.series_id === "string" && rawQ.series_id.trim() ? rawQ.series_id.trim() : null;
    const topicNum = rawQ.topic !== undefined && rawQ.topic !== null ? String(rawQ.topic) : "";
    const bereich =
      typeof rawQ.domain === "string" && rawQ.domain.trim()
        ? rawQ.domain.trim()
        : topicNum
          ? `Topic ${topicNum}`
          : `${examCode} Fragenpool`;

    if (!domainsSeen.has(bereich)) {
      domainsSeen.set(bereich, {
        id: sanitizePackId(`${finalPackId}-${bereich}`),
        name: bereich,
        gewicht: "Paket"
      });
    }

    const answerObj = rawQ.answer && typeof rawQ.answer === "object" ? rawQ.answer : {};
    const answerLetters = parseAnswerLetters(answerObj.letter || "");
    const rawOptions = Array.isArray(rawQ.options) ? rawQ.options : [];
    const explanation = typeof rawQ.explanation === "string" ? rawQ.explanation.trim() : "";
    const whyNot = Array.isArray(rawQ.why_not)
      ? rawQ.why_not.filter((w) => typeof w === "string" && w.trim())
      : [];

    const bilder = (Array.isArray(rawQ.images) ? rawQ.images : [])
      .map((p) => sanitizeRelativeAssetPath(p))
      .filter(Boolean)
      .map((rel) => `${basePrefix}${rel}`);

    const relAnsImg = sanitizeRelativeAssetPath(answerObj.image || "");
    const loesungBild = relAnsImg ? `${basePrefix}${relAnsImg}` : "";
    const loesungBlanks = Array.isArray(answerObj.blanks)
      ? answerObj.blanks.filter((b) => typeof b === "string" && b.trim())
      : [];
    const loesungQuelle = typeof answerObj.source === "string" ? answerObj.source.trim().toLowerCase() : "";
    const konfliktAntworten = Array.isArray(rawQ.answer_conflict)
      ? rawQ.answer_conflict.filter((c) => typeof c === "string" && c.trim())
      : [];

    const hasOptions = rawOptions.length >= 2;
    const isQuizInteraction = interaction === "single" || interaction === "multi" || interaction === "yesno";

    // Strukturierte native Formen (dropdown, raster, zuordnung, reihenfolge) direkt aus Hermes-v2 übernehmen
    const rawFormHint = String(rawQ.form || interaction || "").toLowerCase();
    const rawLuecken = Array.isArray(rawQ.luecken) ? rawQ.luecken : [];
    const rawAussagen = Array.isArray(rawQ.aussagen) ? rawQ.aussagen : [];
    const rawZuordnungQuellen = Array.isArray(rawQ.zuordnungQuellen) ? rawQ.zuordnungQuellen : [];
    const rawZuordnungZiele = Array.isArray(rawQ.zuordnungZiele) ? rawQ.zuordnungZiele : [];
    const rawSchritte = Array.isArray(rawQ.schritte) ? rawQ.schritte : [];

    let structuredFields = null;
    if (rawLuecken.length > 0 && (rawFormHint === "dropdown" || rawFormHint === "hotspot" || typeof rawQ.codeVorlage === "string")) {
      const luecken = rawLuecken.map((l, li) => ({
        id: String(l.id || `gap-${li + 1}`),
        label: toBi(l.label, `Lücke ${li + 1}`),
        optionen: Array.isArray(l.optionen) ? l.optionen.map((o) => String(o)) : [],
        richtig: String(l.richtig ?? ""),
        erklaerung: toBi(l.erklaerung, "")
      }));
      const codeVorlage =
        typeof rawQ.codeVorlage === "string" && rawQ.codeVorlage.trim()
          ? rawQ.codeVorlage
          : luecken.map((l, li) => `${l.label.en || l.label.de}: {{${li}}}`).join("\n");
      structuredFields = { form: "dropdown", codeVorlage, luecken };
    } else if (rawAussagen.length >= 2 && (rawFormHint === "raster" || rawFormHint === "yesno" || rawFormHint === "hotspot")) {
      const aussagen = rawAussagen.map((a, ai) => ({
        id: String(a.id || `st-${ai + 1}`),
        de: String(a.de || a.en || a.text || "").trim(),
        en: String(a.en || a.de || a.text || "").trim(),
        richtig: Boolean(a.richtig),
        erklaerung: toBi(a.erklaerung, "")
      }));
      structuredFields = { form: "raster", aussagen };
    } else if (rawZuordnungQuellen.length >= 2 && rawZuordnungZiele.length >= 2) {
      const zuordnungQuellen = rawZuordnungQuellen.map((s, si) => ({
        id: String(s.id || `src-${si + 1}`),
        de: String(s.de || s.en || s.text || "").trim(),
        en: String(s.en || s.de || s.text || "").trim()
      }));
      const zuordnungZiele = rawZuordnungZiele.map((z, zi) => ({
        id: String(z.id || `tgt-${zi + 1}`),
        de: String(z.de || z.en || z.text || "").trim(),
        en: String(z.en || z.de || z.text || "").trim(),
        richtigQuelleId: String(z.richtigQuelleId || ""),
        erklaerung: toBi(z.erklaerung, "")
      }));
      structuredFields = { form: "zuordnung", zuordnungQuellen, zuordnungZiele };
    } else if (rawSchritte.length >= 2 && (rawFormHint === "reihenfolge" || rawFormHint === "ranking")) {
      const schritte = rawSchritte.map((s, si) => ({
        id: String(s.id || `step-${si + 1}`),
        de: String(s.de || s.en || s.text || "").trim(),
        en: String(s.en || s.de || s.text || "").trim(),
        erklaerung: toBi(s.erklaerung, `Schritt ${si + 1}`)
      }));
      structuredFields = { form: "reihenfolge", schritte };
    }

    // Option-Mapping für single/multi/yesno
    let optionen = [];
    if (!structuredFields && hasOptions) {
      optionen = rawOptions.map((opt, oi) => {
        const key = String(opt.letter || String.fromCharCode(65 + oi)).trim().toUpperCase();
        const optText = String(opt.text || "").trim();
        const isCorrect =
          answerLetters.includes(key) ||
          (interaction === "yesno" &&
            ((answerLetters.includes("YES") && /^yes\b|^ja\b/i.test(optText)) ||
              (answerLetters.includes("NO") && /^no\b|^nein\b/i.test(optText))));
        const specificWhyNot = findWhyNotForLetter(whyNot, key);
        const explText = isCorrect
          ? explanation || "Als korrekte Antwort im Paket hinterlegt."
          : specificWhyNot || "Nicht als korrekte Lösung markiert.";
        return {
          key,
          de: optText,
          en: optText,
          richtig: isCorrect,
          erklaerung: { de: explText, en: explText }
        };
      });
    }

    const correctCount = optionen.filter((o) => o.richtig).length;
    const hatLoesung = Boolean(structuredFields || correctCount > 0 || loesungBild || loesungBlanks.length > 0);
    if (hatLoesung) withSolutionCount += 1;

    const rawCaseId =
      typeof rawQ.fallstudieId === "string" && rawQ.fallstudieId.trim()
        ? rawQ.fallstudieId.trim()
        : typeof rawQ.case_study_id === "string" && rawQ.case_study_id.trim()
          ? rawQ.case_study_id.trim()
          : undefined;
    const fallstudieId = rawCaseId && caseStudyIdSet.has(rawCaseId) ? rawCaseId : undefined;

    let form = "selbsttest";
    if (structuredFields) {
      form = structuredFields.form;
    } else if (hasOptions && isQuizInteraction) {
      if (fallstudieId && (rawFormHint === "fallstudie" || context === "case")) {
        form = "fallstudie";
      } else if (interaction === "multi" && correctCount >= 2) {
        form = "mehrfach";
      } else if (interaction === "yesno" && context === "series" && seriesId) {
        form = "serie";
      } else {
        form = "einzel";
      }
    }

    const textStr = toBi(rawQ.text || "", "");
    const prompt = interactionPrompt(interaction, correctCount);
    const comments = Array.isArray(rawQ.comments)
      ? rawQ.comments
          .filter((c) => c && typeof c === "object" && typeof c.text === "string" && c.text.trim())
          .slice(0, 5)
          .map((c) => ({
            user: String(c.user || "Community").slice(0, 80),
            date: String(c.date || "").slice(0, 40),
            answer: String(c.answer || "").slice(0, 20),
            upvotes: Number.isFinite(Number(c.upvotes)) ? Number(c.upvotes) : 0,
            text: String(c.text).trim().slice(0, 1200)
          }))
      : [];

    const votes = rawQ.votes && typeof rawQ.votes === "object" && !Array.isArray(rawQ.votes) ? rawQ.votes : null;

    questions.push({
      id,
      paketId: finalPackId,
      pruefung: examCode,
      bereich,
      teilziel: context === "case" ? "Case Study" : context === "series" ? "Series" : interaction.toUpperCase(),
      kompetenz: seriesId || (topicNum ? `topic-${topicNum}` : "hermes-pool"),
      schwierigkeit: "mittel",
      form,
      ...(fallstudieId ? { fallstudieId } : {}),
      originalInteraction: interaction,
      originalContext: context,
      serieId: form === "serie" ? seriesId : undefined,
      auswahlAnzahl: form === "mehrfach" ? correctCount : undefined,
      fehlermuster: form === "mehrfach" ? ["halbe_treffer"] : ["signalwort"],
      text: textStr,
      frage: prompt,
      optionen: structuredFields || form === "selbsttest" ? undefined : optionen,
      ...(structuredFields
        ? {
            codeVorlage: structuredFields.codeVorlage,
            luecken: structuredFields.luecken,
            aussagen: structuredFields.aussagen,
            zuordnungQuellen: structuredFields.zuordnungQuellen,
            zuordnungZiele: structuredFields.zuordnungZiele,
            schritte: structuredFields.schritte
          }
        : {}),
      bilder,
      loesungBild,
      loesungBlanks,
      loesungQuelle,
      hatLoesung,
      konfliktAntworten,
      erklaerungText: explanation,
      warumNicht: whyNot,
      votes,
      comments,
      merksatz: {
        de: explanation ? explanation.split(/\n/)[0].slice(0, 280) : "Siehe Lösung und Begründung oben.",
        en: explanation ? explanation.split(/\n/)[0].slice(0, 280) : "See solution and explanation above."
      },
      quellen: [],
      pruefstand: {
        status: "freigegeben",
        herkunft: "lokal-importiert",
        erstellerModell: "lokales-paket",
        prueferModell: "lokal",
        prueferFamilie: "lokal",
        geprueftAm: new Date().toISOString().slice(0, 10)
      }
    });
  });

  if (questions.length === 0) {
    return { ok: false, errors: ["Das Paket enthält keine verwertbaren Fragen."] };
  }

  const legacyCaseNormalization = normalizeLegacyCaseStudies(finalPackId, questions, fallstudien);

  return {
    ok: true,
    packMeta: {
      paketId: finalPackId,
      titel,
      pruefung: examCode,
      format: "hermes-v2",
      version,
      anzahlFragen: questions.length,
      mitLoesung: withSolutionCount,
      importiertAm: new Date().toISOString()
    },
    bereiche: [...domainsSeen.values()],
    fallstudien: legacyCaseNormalization.fallstudien,
    questions: legacyCaseNormalization.questions
  };
}
