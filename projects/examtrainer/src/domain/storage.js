import { enrichAI103 } from "./ai103-areas.js";
import { PROFILES, VALID_EXAMS } from "../data/profiles.js";
import { validateQuestionPack, filterValidImportedContent } from "./schema.js";

export const STORAGE_KEY = "examtrainer.state.v1";

function createEmptyProfileState(code) {
  const profileDef = PROFILES[code];
  return {
    code,
    customDomains: [],
    importedPacks: [], // Metadaten importierter Pakete
    importedQuestions: [], // Vom Nutzer importierte Fragen (nur dieses Profil!)
    importedCaseStudies: [],
    disabledPackIds: [], // Abgewählte Pakete in der Portfolio-Auswahl
    activeSession: null, // Kompakt gespeicherte laufende Sitzung (Pausieren/Fortsetzen)
    questionHistory: {}, // frageId -> { versuche, richtig, letzterStatus, zuletztGeuebtAm, gemeldetGesperrt, meldungen[] }
    learningRuns: [], // Getrennt von Prüfungssimulationen!
    simulationRuns: [], // Zeitgesteuerte Prüfungen getrennt ausgewertet!
    trainerNotes: {}, // frageId -> { erklaerung, abgehakteKernpunkte[], gespeichertAm }
    flaggedForHermes: [] // Lokaler Rückkanal
  };
}

export function createInitialState() {
  const profiles = {};
  for (const code of VALID_EXAMS) {
    profiles[code] = createEmptyProfileState(code);
  }
  return {
    version: 1,
    activeExam: "AI-103",
    language: "de", // "de" | "en"
    theme: "light", // "light" | "dark"
    profiles
  };
}

export function loadState(storage) {
  if (!storage) return createInitialState();
  try {
    const raw = storage.getItem(STORAGE_KEY);
    if (!raw) return createInitialState();
    const parsed = JSON.parse(raw);
    return normalizeState(parsed);
  } catch {
    return createInitialState();
  }
}

export function saveState(storage, state) {
  if (!storage) return false;
  try {
    storage.setItem(STORAGE_KEY, JSON.stringify(state));
    return true;
  } catch {
    return false;
  }
}

function sanitizeObjectMap(map, validator) {
  if (!map || typeof map !== "object" || Array.isArray(map)) return {};
  const out = {};
  for (const [k, v] of Object.entries(map)) {
    if (v && typeof v === "object" && !Array.isArray(v)) {
      out[k] = validator ? validator(v) : v;
    }
  }
  return out;
}

function str(v, max = 500) {
  return typeof v === "string" ? v.slice(0, max) : "";
}

function num(v) {
  const n = Number(v);
  return Number.isFinite(n) ? n : 0;
}

function sanitizeDomains(list) {
  if (!Array.isArray(list)) return [];
  const out = [];
  for (const d of list) {
    if (!d || typeof d !== "object" || Array.isArray(d)) continue;
    if (typeof d.id !== "string" || typeof d.name !== "string" || typeof d.gewicht !== "string") continue;
    if (!d.id.trim() || !d.name.trim() || !d.gewicht.trim()) continue;
    out.push({ id: str(d.id, 100), name: str(d.name, 200), gewicht: str(d.gewicht, 50) });
  }
  return out;
}

function sanitizePacks(list) {
  if (!Array.isArray(list)) return [];
  return list
    .filter((p) => p && typeof p === "object" && !Array.isArray(p))
    .map((p) => ({
      paketId: str(p.paketId, 100),
      titel: str(p.titel, 300),
      pruefung: str(p.pruefung, 20),
      erstelltAm: str(p.erstelltAm, 50),
      importiertAm: str(p.importiertAm, 50),
      anzahlFragen: num(p.anzahlFragen)
    }));
}

function sanitizeReports(list) {
  if (!Array.isArray(list)) return [];
  return list
    .filter((r) => r && typeof r === "object" && !Array.isArray(r))
    .map((r) => ({
      frageId: str(r.frageId, 200),
      grund: str(r.grund, 100),
      notiz: str(r.notiz, 2000),
      gemeldetAm: str(r.gemeldetAm, 50)
    }));
}

function sanitizeErrorPatternMap(map) {
  const out = {};
  if (!map || typeof map !== "object" || Array.isArray(map)) return out;
  for (const [k, v] of Object.entries(map)) {
    out[k] = num(v);
  }
  return out;
}

function sanitizeAttempt(attempt) {
  if (!Array.isArray(attempt?.fragen) || attempt.fragen.length === 0) return null;
  return {
    zeitlimitSekunden: Math.max(0, num(attempt.zeitlimitSekunden)),
    fragen: attempt.fragen.filter((item) => typeof item?.id === "string").map((item) => {
      const answer = item.antwort;
      const isScalar = (value) => typeof value === "boolean" || typeof value === "string";
      return {
        id: str(item.id, 200),
        antwort: isScalar(answer) ? answer
          : Array.isArray(answer) ? answer.filter(isScalar)
          : answer && typeof answer === "object"
            ? Object.fromEntries(Object.entries(answer).filter(([, value]) => isScalar(value)))
            : null,
        richtig: Boolean(item.richtig),
        punkte: num(item.punkte),
        maxPunkte: num(item.maxPunkte)
      };
    })
  };
}

function sanitizeRunList(list) {
  if (!Array.isArray(list)) return [];
  return list
    .filter((r) => r && typeof r === "object" && !Array.isArray(r))
    .map((r) => ({
      id: str(r.id, 100),
      modus: str(r.modus, 50),
      abgeschlossenAm: str(r.abgeschlossenAm, 50),
      zeitAbgelaufen: Boolean(r.zeitAbgelaufen),
      anzahlFragen: num(r.anzahlFragen),
      rohpunkte: num(r.rohpunkte),
      maxPunkte: num(r.maxPunkte),
      prozent: num(r.prozent),
      interneSkala1000: num(r.interneSkala1000),
      anteilNeueFragen: num(r.anteilNeueFragen),
      qualifiziertFuerReife: Boolean(r.qualifiziertFuerReife),
      gesamtDauerSekunden: num(r.gesamtDauerSekunden),
      learnDauerSekunden: num(r.learnDauerSekunden),
      fehlermuster: sanitizeErrorPatternMap(r.fehlermuster),
      versuchsdaten: sanitizeAttempt(r.versuchsdaten)
    }));
}

function sanitizeSavedSession(s, examCode) {
  if (!s || typeof s !== "object" || Array.isArray(s) || !Array.isArray(s.questionIds) || s.questionIds.length === 0) {
    return null;
  }
  const modus = ["lernmodus", "simulation", "schwaechen"].includes(s.modus) ? s.modus : "lernmodus";
  return {
    id: str(s.id, 100),
    modus,
    pruefung: examCode,
    startedAt: str(s.startedAt, 50),
    orderMode: ["sammlung", "zufall", "ungeuebt"].includes(s.orderMode) ? s.orderMode : "sammlung",
    questionIds: s.questionIds.filter((id) => typeof id === "string" && id.trim()).map((id) => str(id, 120)),
    currentIndex: Math.max(0, Math.floor(num(s.currentIndex))),
    answers: s.answers && typeof s.answers === "object" && !Array.isArray(s.answers) ? s.answers : {},
    orderLayouts: s.orderLayouts && typeof s.orderLayouts === "object" && !Array.isArray(s.orderLayouts) ? s.orderLayouts : {},
    revealed: s.revealed && typeof s.revealed === "object" && !Array.isArray(s.revealed) ? s.revealed : {},
    lockedSeriesIds: s.lockedSeriesIds && typeof s.lockedSeriesIds === "object" && !Array.isArray(s.lockedSeriesIds) ? s.lockedSeriesIds : {},
    flagged: s.flagged && typeof s.flagged === "object" && !Array.isArray(s.flagged) ? s.flagged : {},
    durationsSec: s.durationsSec && typeof s.durationsSec === "object" && !Array.isArray(s.durationsSec) ? s.durationsSec : {},
    totalDurationSec: Math.max(0, num(s.totalDurationSec)),
    remainingSec: typeof s.remainingSec === "number" && Number.isFinite(s.remainingSec) ? Math.max(0, s.remainingSec) : null,
    learnDurationSec: Math.max(0, num(s.learnDurationSec)),
    caseStudyDurationSec: Math.max(0, num(s.caseStudyDurationSec)),
    activeCaseTab: ["uebersicht", "umgebung", "anforderungen"].includes(s.activeCaseTab) ? s.activeCaseTab : "uebersicht",
    seenBeforeIds: Array.isArray(s.seenBeforeIds) ? s.seenBeforeIds.filter((id) => typeof id === "string") : []
  };
}

export function saveActiveSessionToState(state, examCode, serializedSession) {
  const profile = state.profiles[examCode];
  if (!profile) return state;
  return {
    ...state,
    profiles: {
      ...state.profiles,
      [examCode]: {
        ...profile,
        activeSession: serializedSession || null
      }
    }
  };
}

export function normalizeState(candidate) {
  const base = createInitialState();
  if (!candidate || typeof candidate !== "object") return base;

  if (VALID_EXAMS.includes(candidate.activeExam)) {
    base.activeExam = candidate.activeExam;
  }
  if (candidate.language === "en" || candidate.language === "de") {
    base.language = candidate.language;
  }
  if (candidate.theme === "dark" || candidate.theme === "light") {
    base.theme = candidate.theme;
  }

  if (candidate.profiles && typeof candidate.profiles === "object") {
    for (const code of VALID_EXAMS) {
      const p = candidate.profiles[code];
      if (!p || typeof p !== "object") continue;
      const content = filterValidImportedContent(code, p.importedQuestions, p.importedCaseStudies);
      base.profiles[code] = {
        ...createEmptyProfileState(code),
        customDomains: sanitizeDomains(p.customDomains),
        importedPacks: sanitizePacks(p.importedPacks),
        importedQuestions: content.questions,
        importedCaseStudies: content.caseStudies,
        disabledPackIds: Array.isArray(p.disabledPackIds)
          ? [...new Set(p.disabledPackIds.filter((id) => typeof id === "string" && id.trim()).map((id) => str(id, 100)))]
          : [],
        activeSession: sanitizeSavedSession(p.activeSession, code),
        questionHistory: sanitizeObjectMap(p.questionHistory, (h) => ({
          versuche: Number(h.versuche) || 0,
          richtig: Number(h.richtig) || 0,
          letzterStatus: typeof h.letzterStatus === "string" ? h.letzterStatus : null,
          zuletztGeuebtAm: typeof h.zuletztGeuebtAm === "string" ? h.zuletztGeuebtAm : null,
          gemeldetGesperrt: Boolean(h.gemeldetGesperrt),
          meldungen: sanitizeReports(h.meldungen),
          bereich: typeof h.bereich === "string" ? h.bereich : undefined,
          kompetenz: typeof h.kompetenz === "string" ? h.kompetenz : undefined,
          fehlermuster: Array.isArray(h.fehlermuster) ? h.fehlermuster.filter((m) => typeof m === "string") : []
        })),
        learningRuns: sanitizeRunList(p.learningRuns),
        simulationRuns: sanitizeRunList(p.simulationRuns),
        trainerNotes: sanitizeObjectMap(p.trainerNotes, (n) => ({
          frageId: str(n.frageId, 200),
          bereich: str(n.bereich, 200),
          kompetenz: str(n.kompetenz, 200),
          teilziel: str(n.teilziel, 200),
          gespeichertAm: str(n.gespeichertAm, 50),
          erklaerung: typeof n.erklaerung === "string" ? n.erklaerung : "",
          abgehakteKernpunkte: Array.isArray(n.abgehakteKernpunkte) ? n.abgehakteKernpunkte : []
        })),
        flaggedForHermes: sanitizeReports(p.flaggedForHermes)
      };
    }
  }

  return base;
}

/**
 * Liefert alle Fragen genau eines Zertifizierungsprofils (Starter + v1-Import + lokale Server-Pakete),
 * strikt isoliert von anderen Profilen.
 */
export function getQuestionsForProfile(
  state,
  examCode,
  starterPacksByExam = {},
  { serverPacks = [], respectPortfolio = false } = {}
) {
  const starterPack = starterPacksByExam[examCode];
  const starterPackId = `starter:${examCode}`;
  const starterQuestions =
    starterPack && Array.isArray(starterPack.fragen)
      ? starterPack.fragen.map((q) => (q.paketId ? q : { ...q, paketId: starterPackId }))
      : [];
  const profileState = state.profiles[examCode];
  const imported =
    profileState && Array.isArray(profileState.importedQuestions) ? profileState.importedQuestions : [];
  const serverQuestions = Array.isArray(serverPacks)
    ? serverPacks
        .filter((sp) => sp && sp.meta && sp.meta.pruefung === examCode && Array.isArray(sp.questions))
        .flatMap((sp) => sp.questions)
    : [];

  const raw = [...starterQuestions, ...imported, ...serverQuestions];
  const combined = examCode === "AI-103" ? raw.map(enrichAI103) : raw;
  if (!respectPortfolio) return combined;

  const disabled = new Set(profileState?.disabledPackIds || []);
  return combined.filter((q) => !disabled.has(q.paketId || starterPackId));
}

export function getAvailablePacksForProfile(state, examCode, starterPacksByExam = {}, serverPacks = []) {
  const packs = [];
  const profileState = state.profiles[examCode];
  const disabled = new Set(profileState?.disabledPackIds || []);

  const starterPack = starterPacksByExam[examCode];
  if (starterPack && Array.isArray(starterPack.fragen) && starterPack.fragen.length > 0) {
    const id = `starter:${examCode}`;
    packs.push({
      paketId: id,
      titel: starterPack.titel || `${examCode} Starterpaket`,
      pruefung: examCode,
      quelle: "starter",
      anzahlFragen: starterPack.fragen.length,
      loeschbar: false,
      aktiv: !disabled.has(id)
    });
  }

  for (const p of profileState?.importedPacks || []) {
    if (!p || !p.paketId) continue;
    packs.push({
      paketId: p.paketId,
      titel: p.titel || p.paketId,
      pruefung: examCode,
      quelle: "v1-localstorage",
      anzahlFragen: Number(p.anzahlFragen) || 0,
      loeschbar: true,
      aktiv: !disabled.has(p.paketId)
    });
  }

  for (const sp of Array.isArray(serverPacks) ? serverPacks : []) {
    if (!sp || !sp.meta || sp.meta.pruefung !== examCode) continue;
    packs.push({
      paketId: sp.meta.paketId,
      titel: sp.meta.titel || sp.meta.paketId,
      pruefung: examCode,
      quelle: "server-lokal",
      format: sp.meta.format || "hermes-v2",
      anzahlFragen: Number(sp.meta.anzahlFragen) || (sp.questions?.length || 0),
      mitLoesung: Number(sp.meta.mitLoesung) || 0,
      imageCount: Number(sp.meta.imageCount) || 0,
      sha256Verified: Boolean(sp.meta.sha256Verified),
      loeschbar: true,
      aktiv: !disabled.has(sp.meta.paketId)
    });
  }

  return packs;
}

export function togglePackInPortfolio(state, examCode, paketId) {
  const profile = state.profiles[examCode];
  if (!profile || !paketId) return state;
  const set = new Set(profile.disabledPackIds || []);
  if (set.has(paketId)) set.delete(paketId);
  else set.add(paketId);
  return {
    ...state,
    profiles: {
      ...state.profiles,
      [examCode]: {
        ...profile,
        disabledPackIds: [...set]
      }
    }
  };
}

export function deleteV1PackFromState(state, examCode, paketId) {
  const profile = state.profiles[examCode];
  if (!profile || !paketId) return state;
  return {
    ...state,
    profiles: {
      ...state.profiles,
      [examCode]: {
        ...profile,
        importedPacks: (profile.importedPacks || []).filter((p) => p.paketId !== paketId),
        importedQuestions: (profile.importedQuestions || []).filter((q) => q.paketId !== paketId),
        disabledPackIds: (profile.disabledPackIds || []).filter((id) => id !== paketId)
      }
    }
  };
}

export function getCaseStudiesForProfile(state, examCode, starterPacksByExam = {}) {
  const starterPack = starterPacksByExam[examCode];
  const starterCs = starterPack && Array.isArray(starterPack.fallstudien) ? starterPack.fallstudien : [];
  const profileState = state.profiles[examCode];
  const importedCs = profileState && Array.isArray(profileState.importedCaseStudies) ? profileState.importedCaseStudies : [];
  const map = new Map();
  for (const cs of [...starterCs, ...importedCs]) {
    map.set(cs.id, cs);
  }
  return map;
}

export function getDomainsForProfile(state, examCode) {
  const def = PROFILES[examCode];
  const baseDomains = def ? def.domains : [];
  const custom = state.profiles[examCode]?.customDomains || [];
  const seen = new Set(baseDomains.map((d) => d.name));
  const merged = [...baseDomains];
  for (const c of custom) {
    if (!seen.has(c.name)) {
      merged.push(c);
      seen.add(c.name);
    }
  }
  return merged;
}

/**
 * Importiert ein JSON-Fragenpaket atomar in das zugehörige Zertifizierungsprofil.
 * Bei Fehlern bleibt der alte Zustand unverändert.
 */
export function importQuestionPackIntoState(
  state,
  rawInput,
  { starterPacksByExam = {}, duplicatePolicy = "reject", requireApproved = true } = {}
) {
  // Zuerst pruefung bestimmen, um bestehende IDs genau dieses Profils zu prüfen
  let previewObj = rawInput;
  if (typeof rawInput === "string") {
    try {
      previewObj = JSON.parse(rawInput);
    } catch (err) {
      return {
        ok: false,
        state,
        errors: [`Ungültiges JSON: ${err.message}`],
        warnings: []
      };
    }
  }

  const targetExam = previewObj && VALID_EXAMS.includes(previewObj.pruefung) ? previewObj.pruefung : state.activeExam;
  const existingQuestions = getQuestionsForProfile(state, targetExam, starterPacksByExam);
  const existingIds = existingQuestions.map((q) => q.id);

  const validation = validateQuestionPack(previewObj, {
    existingIds,
    duplicatePolicy,
    requireApproved
  });

  if (!validation.ok) {
    return {
      ok: false,
      state,
      errors: validation.errors,
      warnings: validation.warnings
    };
  }

  const examCode = validation.packMeta.pruefung;
  const prevProfile = state.profiles[examCode];
  const starterCs = starterPacksByExam[examCode]?.fallstudien || [];
  const existingCsIds = new Set([
    ...starterCs.map((c) => c.id),
    ...prevProfile.importedCaseStudies.map((c) => c.id)
  ]);
  const newCaseStudies = validation.fallstudien.filter((c) => !existingCsIds.has(c.id));

  const nextProfile = {
    ...prevProfile,
    customDomains: mergeDomains(prevProfile.customDomains, validation.bereiche),
    importedPacks: [
      ...prevProfile.importedPacks,
      {
        ...validation.packMeta,
        importiertAm: new Date().toISOString(),
        anzahlFragen: validation.acceptedQuestions.length
      }
    ],
    importedQuestions: [
      ...prevProfile.importedQuestions,
      ...validation.acceptedQuestions.map((q) => ({ ...q, paketId: validation.packMeta.paketId }))
    ],
    importedCaseStudies: [...prevProfile.importedCaseStudies, ...newCaseStudies]
  };

  return {
    ok: true,
    state: {
      ...state,
      profiles: {
        ...state.profiles,
        [examCode]: nextProfile
      }
    },
    importedCount: validation.acceptedQuestions.length,
    skippedCount: validation.skippedDuplicateIds.length,
    examCode,
    warnings: validation.warnings,
    errors: []
  };
}

function mergeDomains(existing, incoming) {
  const seen = new Set(existing.map((d) => d.name));
  const out = [...existing];
  for (const d of incoming) {
    if (!seen.has(d.name)) {
      out.push(d);
      seen.add(d.name);
    }
  }
  return out;
}

/**
 * Speichert eine einzelne Lernantwort sofort im Profil (z. B. nach „Auflösen“ im Lernmodus),
 * damit ein Reload den Fortschritt nie verliert.
 */
export function recordSinglePracticeResult(state, examCode, question, evalResult) {
  const profile = state.profiles[examCode];
  if (!profile) return state;

  const prev = profile.questionHistory[question.id] || {
    versuche: 0,
    richtig: 0,
    letzterStatus: null,
    zuletztGeuebtAm: null,
    gemeldetGesperrt: false,
    meldungen: []
  };

  const nextEntry = {
    ...prev,
    versuche: prev.versuche + 1,
    richtig: prev.richtig + (evalResult.vollstaendigRichtig ? 1 : 0),
    letzterStatus: evalResult.status,
    zuletztGeuebtAm: new Date().toISOString(),
    bereich: question.bereich,
    kompetenz: question.kompetenz,
    fehlermuster: !evalResult.vollstaendigRichtig ? (question.fehlermuster || []) : []
  };

  return {
    ...state,
    profiles: {
      ...state.profiles,
      [examCode]: {
        ...profile,
        questionHistory: {
          ...profile.questionHistory,
          [question.id]: nextEntry
        }
      }
    }
  };
}

/**
 * Verbucht einen abgeschlossenen Lauf getrennt nach Lernmodus/Schwächen vs. Prüfungssimulation.
 */
export function recordCompletedRun(state, summary, questionsById = {}, session = null) {
  const examCode = summary.pruefung;
  const profile = state.profiles[examCode];
  if (!profile) return state;

  const nextHistory = { ...profile.questionHistory };
  for (const item of summary.einzelergebnisse) {
    const q = questionsById[item.frageId];
    const prev = nextHistory[item.frageId] || {
      versuche: 0,
      richtig: 0,
      letzterStatus: null,
      zuletztGeuebtAm: null,
      gemeldetGesperrt: false,
      meldungen: []
    };
    nextHistory[item.frageId] = {
      ...prev,
      versuche: prev.versuche + 1,
      richtig: prev.richtig + (item.bewertung.vollstaendigRichtig ? 1 : 0),
      letzterStatus: item.bewertung.status,
      zuletztGeuebtAm: summary.abgeschlossenAm,
      bereich: item.bereich,
      kompetenz: item.kompetenz,
      fehlermuster: !item.bewertung.vollstaendigRichtig && q ? (q.fehlermuster || []) : []
    };
  }

  const runRecord = {
    id: `run-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    modus: summary.modus,
    abgeschlossenAm: summary.abgeschlossenAm,
    zeitAbgelaufen: summary.zeitAbgelaufen,
    anzahlFragen: summary.anzahlFragen,
    rohpunkte: summary.rohpunkte,
    maxPunkte: summary.maxPunkte,
    prozent: summary.prozent,
    interneSkala1000: summary.interneSkala1000,
    anteilNeueFragen: summary.anteilNeueFragen,
    qualifiziertFuerReife: Boolean(summary.pruefungsreife?.qualifiziertDieserLauf),
    gesamtDauerSekunden: summary.gesamtDauerSekunden,
    learnDauerSekunden: summary.learnDauerSekunden,
    fehlermuster: summary.fehlermuster,
    versuchsdaten: session ? sanitizeAttempt({
      zeitlimitSekunden: session.modus === "simulation" ? session.totalDurationSec + session.remainingSec : 0,
      fragen: summary.einzelergebnisse.map(({ frageId, bewertung }) => ({
        id: frageId,
        antwort: session.answers[frageId] ?? null,
        richtig: bewertung.vollstaendigRichtig,
        punkte: bewertung.erreichtePunkte,
        maxPunkte: bewertung.maxPunkte
      }))
    }) : null
  };

  const nextProfile = {
    ...profile,
    questionHistory: nextHistory,
    learningRuns:
      summary.modus === "simulation" ? profile.learningRuns : [...profile.learningRuns, runRecord],
    simulationRuns:
      summary.modus === "simulation" ? [...profile.simulationRuns, runRecord] : profile.simulationRuns
  };

  return {
    ...state,
    profiles: {
      ...state.profiles,
      [examCode]: nextProfile
    }
  };
}

/**
 * Meldet eine Frage für den Hermes-Rückkanal und sperrt sie lokal bis zur Nachprüfung.
 */
export function reportQuestionForHermes(state, examCode, questionId, { grund, notiz }) {
  const profile = state.profiles[examCode];
  if (!profile) return state;

  const entry = {
    frageId: questionId,
    grund: grund || "unklare_formulierung",
    notiz: (notiz || "").trim(),
    gemeldetAm: new Date().toISOString()
  };

  const prevQ = profile.questionHistory[questionId] || {
    versuche: 0,
    richtig: 0,
    letzterStatus: null,
    zuletztGeuebtAm: null,
    gemeldetGesperrt: false,
    meldungen: []
  };

  return {
    ...state,
    profiles: {
      ...state.profiles,
      [examCode]: {
        ...profile,
        questionHistory: {
          ...profile.questionHistory,
          [questionId]: {
            ...prevQ,
            gemeldetGesperrt: true,
            meldungen: [...(prevQ.meldungen || []), entry]
          }
        },
        flaggedForHermes: [...profile.flaggedForHermes, entry]
      }
    }
  };
}

export function unlockReportedQuestion(state, examCode, questionId) {
  const profile = state.profiles[examCode];
  if (!profile || !profile.questionHistory[questionId]) return state;
  return {
    ...state,
    profiles: {
      ...state.profiles,
      [examCode]: {
        ...profile,
        questionHistory: {
          ...profile.questionHistory,
          [questionId]: {
            ...profile.questionHistory[questionId],
            gemeldetGesperrt: false
          }
        }
      }
    }
  };
}

export function saveTrainerExplanation(state, examCode, question, { erklaerung, abgehakteKernpunkte }) {
  const profile = state.profiles[examCode];
  if (!profile) return state;
  return {
    ...state,
    profiles: {
      ...state.profiles,
      [examCode]: {
        ...profile,
        trainerNotes: {
          ...profile.trainerNotes,
          [question.id]: {
            frageId: question.id,
            bereich: question.bereich,
            kompetenz: question.kompetenz,
            teilziel: question.teilziel,
            erklaerung: (erklaerung || "").trim(),
            abgehakteKernpunkte: Array.isArray(abgehakteKernpunkte) ? abgehakteKernpunkte : [],
            gespeichertAm: new Date().toISOString()
          }
        }
      }
    }
  };
}

/**
 * Berechnet echte Beherrschungsstufen (0–4) je Bereich aus dem realen Nutzerverlauf.
 */
export function computeDomainMastery(state, examCode, allQuestions) {
  const profile = state.profiles[examCode];
  const domains = getDomainsForProfile(state, examCode);
  const history = profile?.questionHistory || {};
  const trainerNotes = profile?.trainerNotes || {};

  const domainNames = new Set(domains.map((domain) => domain.name));
  const byId = new Map(allQuestions.map(q => [q.id, q]));
  for (const [id, item] of Object.entries(history)) {
    if (!byId.has(id) && item.versuche > 0) byId.set(id, { id, bereich: item.bereich, kompetenz: item.kompetenz, historicalOnly: true });
  }
  const pool = [...byId.values()].map(q => examCode === "AI-103" ? enrichAI103(q) : q);
  const unassigned = pool.filter((question) => !domainNames.has(question.bereich));
  const groups = domains.map((domain) => ({
    ...domain, questions: pool.filter((question) => question.bereich === domain.name)
  }));
  if (unassigned.length) {
    groups.push({ id: "ohne-bereich", name: "Ohne Bereichszuordnung", gewicht: "", questions: unassigned });
  }
  return groups.map(({ questions: domQuestions, ...dom }) => {
    let versuche = 0;
    let richtig = 0;
    let geuebteFragen = 0;
    let hatTrainerNote = false;

    for (const q of domQuestions) {
      const h = history[q.id];
      if (h && h.versuche > 0) {
        geuebteFragen += 1;
        versuche += h.versuche;
        richtig += h.richtig;
      }
      if (typeof trainerNotes[q.id]?.erklaerung === "string" && trainerNotes[q.id].erklaerung.length >= 20) {
        hatTrainerNote = true;
      }
    }

    const quote = versuche > 0 ? Math.round((richtig / versuche) * 100) : 0;
    let level = 0;
    if (versuche > 0) {
      level = 1;
      if (quote >= 70 && geuebteFragen >= 2) level = 2;
      if (quote >= 75 && hatTrainerNote) level = 3;
      if (quote >= 85 && geuebteFragen >= 3 && hatTrainerNote) level = 4;
    }

    return {
      ...dom,
      fragenImPool: domQuestions.filter(q => !q.historicalOnly).length,
      geuebteFragen,
      versuche,
      richtig,
      quote,
      level
    };
  });
}

/**
 * Exportiert den gesamten lokalen Lernstand als portables JSON-Backup.
 */
export function exportBackupJson(state) {
  return JSON.stringify(
    {
      schemaVersion: "1.0",
      typ: "examtrainer-lernstand-backup",
      exportiertAm: new Date().toISOString(),
      state
    },
    null,
    2
  );
}

/**
 * Importiert ein Lernstand-Backup atomar; ungültige Dateien lassen den aktuellen Stand unberührt.
 */
export function importBackupJson(currentState, rawJson) {
  try {
    const parsed = typeof rawJson === "string" ? JSON.parse(rawJson) : rawJson;
    if (!parsed || parsed.typ !== "examtrainer-lernstand-backup" || !parsed.state) {
      return {
        ok: false,
        state: currentState,
        error: "Ungültige Backup-Datei: Erwartet typ='examtrainer-lernstand-backup' mit state-Objekt."
      };
    }
    const normalized = normalizeState(parsed.state);
    return { ok: true, state: normalized, error: null };
  } catch (err) {
    return {
      ok: false,
      state: currentState,
      error: `Backup konnte nicht gelesen werden: ${err.message}`
    };
  }
}

/**
 * Erzeugt das lokale Hermes-Rückkanal-Paket (ohne persönliche Daten).
 */
export function exportHermesFeedbackJson(state, examCode) {
  const profile = state.profiles[examCode];
  const fehlermusterStatistik = {};
  for (const run of [...(profile?.learningRuns || []), ...(profile?.simulationRuns || [])]) {
    for (const [k, v] of Object.entries(run.fehlermuster || {})) {
      fehlermusterStatistik[k] = (fehlermusterStatistik[k] || 0) + v;
    }
  }

  return JSON.stringify(
    {
      schemaVersion: "1.0",
      typ: "examtrainer-rueckkanal",
      exportiertAm: new Date().toISOString(),
      pruefung: examCode,
      gemeldeteFragen: profile?.flaggedForHermes || [],
      trainerErklaerungen: Object.values(profile?.trainerNotes || {}),
      fehlermusterStatistik
    },
    null,
    2
  );
}
