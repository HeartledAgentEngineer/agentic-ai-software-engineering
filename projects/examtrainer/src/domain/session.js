import { evaluateAnswer, computeRunSummary } from "./scoring.js";

/**
 * Deterministische Mischung für Reihenfolge-Schritte (damit Anzeige nicht schon in Soll-Reihenfolge startet).
 */
export function deterministicShuffleOrder(items, seedStr = "") {
  const arr = [...items];
  if (arr.length <= 1) return arr;
  let hash = 2166136261;
  for (let i = 0; i < seedStr.length; i += 1) {
    hash ^= seedStr.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  for (let i = arr.length - 1; i > 0; i -= 1) {
    hash = Math.imul(hash ^ (i + 17), 2246822519) >>> 0;
    const j = hash % (i + 1);
    [arr[i], arr[j]] = [arr[j], arr[i]];
  }
  // Falls zufällig exakt die Soll-Reihenfolge herauskam: erste beiden tauschen
  const sameAsOriginal = arr.every((el, idx) => el === items[idx]);
  if (sameAsOriginal && arr.length >= 2) {
    [arr[0], arr[1]] = [arr[1], arr[0]];
  }
  return arr;
}

/**
 * Wählt Fragen für das Schwächen-Training aus:
 * 1. Findet falsch/teilweise beantwortete Fragen und deren Kompetenzen.
 * 2. Bevorzugt frische (noch nicht geübte) Varianten derselben Kompetenz statt bloßem Wiedererkennen.
 * 3. Füllt ggf. mit den fälligen Fehlfragen selbst auf.
 */
export function selectWeaknessQuestions(allQuestions, questionHistory = {}, limit = 10) {
  const active = allQuestions.filter((q) => !questionHistory[q.id]?.gemeldetGesperrt);
  const weakCompetencies = new Set();
  const wrongIds = [];

  for (const q of active) {
    const h = questionHistory[q.id];
    if (h && h.letzterStatus && h.letzterStatus !== "richtig") {
      weakCompetencies.add(q.kompetenz);
      wrongIds.push(q.id);
    }
  }

  const chosen = [];
  const chosenIds = new Set();

  // Priorität 1: Neue (ungeübte) Varianten zu schwachen Kompetenzen
  for (const q of active) {
    if (chosen.length >= limit) break;
    const h = questionHistory[q.id];
    const unseen = !h || (h.versuche || 0) === 0;
    if (weakCompetencies.has(q.kompetenz) && unseen && !chosenIds.has(q.id)) {
      chosen.push(q);
      chosenIds.add(q.id);
    }
  }

  // Priorität 2: Die falsch / teilweise beantworteten Fragen selbst (älteste zuerst)
  const wrongQuestions = active
    .filter((q) => wrongIds.includes(q.id) && !chosenIds.has(q.id))
    .sort((a, b) => {
      const ta = questionHistory[a.id]?.zuletztGeuebtAm || "";
      const tb = questionHistory[b.id]?.zuletztGeuebtAm || "";
      return ta.localeCompare(tb);
    });

  for (const q of wrongQuestions) {
    if (chosen.length >= limit) break;
    chosen.push(q);
    chosenIds.add(q.id);
  }

  return chosen;
}

/**
 * Alle Fragen, die seit dem ältesten der letzten Durchläufe zuletzt falsch oder nur teilweise richtig waren.
 * - Durchlauf: Prüfungssimulation oder Lernlauf ab MIN_FRAGEN_DURCHLAUF Fragen, keine Schwächen-Läufe.
 * - Keine Obergrenze, neueste zuerst. Was danach richtig beantwortet wurde, fehlt.
 */
export const MIN_FRAGEN_DURCHLAUF = 20;
export function selectWrongFromRecentRuns(allQuestions, profile, anzahlDurchlaeufe = 3) {
  const history = profile?.questionHistory || {};
  const zeiten = [...(profile?.simulationRuns || []), ...(profile?.learningRuns || [])]
    .filter((r) => r?.abgeschlossenAm && r.modus !== "schwaechen" && (r.anzahlFragen || 0) >= MIN_FRAGEN_DURCHLAUF)
    .map((r) => r.abgeschlossenAm)
    .sort()
    .slice(-anzahlDurchlaeufe);
  if (zeiten.length === 0) return [];
  const zeit = (q) => history[q.id]?.zuletztGeuebtAm || "";
  return allQuestions
    .filter((q) => {
      const h = history[q.id];
      return h && !h.gemeldetGesperrt && h.letzterStatus && h.letzterStatus !== "richtig" && zeit(q) >= zeiten[0];
    })
    .sort((a, b) => zeit(b).localeCompare(zeit(a)));
}

/**
 * Sortiert bzw. mischt einen Fragenpool nach gewählter Reihenfolge:
 * - "sammlung": Originalreihenfolge der Sammlung
 * - "zufall": Fisher-Yates-Zufallsmischung
 * - "ungeuebt": Noch nicht geübte Fragen zuerst, danach bereits geübte
 */
export function orderQuestions(questions, orderMode = "sammlung", { questionHistory = {}, rng = Math.random } = {}) {
  const arr = [...(Array.isArray(questions) ? questions : [])];
  if (orderMode === "zufall") {
    for (let i = arr.length - 1; i > 0; i -= 1) {
      const j = Math.floor(rng() * (i + 1));
      [arr[i], arr[j]] = [arr[j], arr[i]];
    }
    return arr;
  }
  if (orderMode === "ungeuebt") {
    const unseen = [];
    const seen = [];
    for (const q of arr) {
      const h = questionHistory[q.id];
      if (!h || (h.versuche || 0) === 0) unseen.push(q);
      else seen.push(q);
    }
    return [...unseen, ...seen];
  }
  return arr;
}

const istSerie = (q) => Boolean(q) && q.form === "serie" && !q.fallstudieId;
/** Abschnitt, zu dem eine Frage gehört: Fallstudie, Ja/Nein-Fälle (#366) oder Einzelfragen. */
const abschnittVon = (q) => (q?.fallstudieId ? `cs:${q.fallstudieId}` : istSerie(q) ? "serie" : "einzel");

/**
 * Fasst die Fragen jeder Fallstudie zu einem zusammenhängenden Block zusammen (#403).
 * Ja/Nein-Fälle folgen als eigener Block auf die Einzelfragen, je Fall direkt hintereinander (#366).
 * Eigenständige Fragen behalten ihre Reihenfolge; die Fallstudien folgen in der Reihenfolge
 * ihres ersten Vorkommens, innerhalb einer Fallstudie bleibt die Reihenfolge erhalten.
 * position: "ende" (Standard) = Fallstudien nach den eigenständigen Fragen, "anfang" = davor.
 */
export function arrangeCaseStudyBlocks(questions, { position = "ende" } = {}) {
  const list = Array.isArray(questions) ? questions : [];
  const standalone = [];
  const groups = new Map();
  const series = new Map();
  for (const q of list) {
    if (q && q.fallstudieId) {
      if (!groups.has(q.fallstudieId)) groups.set(q.fallstudieId, []);
      groups.get(q.fallstudieId).push(q);
    } else if (istSerie(q)) {
      const id = q.serieId || q.id;
      if (!series.has(id)) series.set(id, []);
      series.get(id).push(q);
    } else {
      standalone.push(q);
    }
  }
  const cases = [...groups.values()].flat();
  const rest = [...standalone, ...[...series.values()].flat()];
  return position === "anfang" ? [...cases, ...rest] : [...rest, ...cases];
}

/** true, wenn eine Fallstudie oder die Ja/Nein-Fälle nicht direkt hintereinander stehen. */
export function hasScatteredCaseStudies(questions) {
  const seen = new Set();
  let prev = null;
  for (const q of Array.isArray(questions) ? questions : []) {
    const id = q?.fallstudieId || istSerie(q) ? abschnittVon(q) : null;
    if (id && id !== prev) {
      if (seen.has(id)) return true;
      seen.add(id);
    }
    prev = id;
  }
  return false;
}

/**
 * Zerlegt die Sitzung in Abschnitte wie im Testcenter: jede zusammenhängende Folge von
 * Fragen derselben Fallstudie, von Ja/Nein-Fällen bzw. von eigenständigen Fragen ist ein Abschnitt.
 */
export function getSections(session) {
  const sections = [];
  const qs = session?.questions || [];
  for (let i = 0; i < qs.length; i += 1) {
    const csId = qs[i]?.fallstudieId || null;
    const art = abschnittVon(qs[i]);
    const last = sections[sections.length - 1];
    if (last && last.art === art) {
      last.end = i + 1;
    } else {
      sections.push({
        key: `${art}@${i}`,
        art,
        typ: csId ? "fallstudie" : art,
        fallstudieId: csId,
        start: i,
        end: i + 1
      });
    }
  }
  return sections;
}

export function getSectionInfo(session, index = session?.currentIndex ?? 0) {
  const sections = getSections(session);
  const sectionIndex = sections.findIndex((s) => index >= s.start && index < s.end);
  if (sectionIndex < 0) return null;
  const section = sections[sectionIndex];
  return {
    sections,
    section,
    sectionIndex,
    position: index - section.start + 1,
    anzahl: section.end - section.start,
    istLetzteImAbschnitt: index === section.end - 1,
    istLetzterAbschnitt: sectionIndex === sections.length - 1
  };
}

/** Nur in der Prüfungssimulation mit mehreren Abschnitten gelten Abschnittssperren. */
export function usesSectionLocks(session) {
  return session?.modus === "simulation" && getSections(session).length > 1;
}

/**
 * Schließt im Prüfungsmodus den aktuellen Abschnitt ab: danach kein Zurück mehr.
 * Springt zur ersten Frage des nächsten Abschnitts; istLetzter meldet, dass danach nur
 * noch der Prüfungsabschluss bleibt.
 */
export function closeCurrentSection(session) {
  if (session.finished || !usesSectionLocks(session)) return { session, closed: false, istLetzter: false };
  const info = getSectionInfo(session);
  if (!info) return { session, closed: false, istLetzter: false };
  const closedSections = { ...(session.closedSections || {}), [info.section.key]: true };
  const next = info.sections[info.sectionIndex + 1];
  return {
    session: {
      ...session,
      closedSections,
      currentIndex: next ? next.start : session.currentIndex,
      reviewMode: !next
    },
    closed: true,
    istLetzter: !next
  };
}

/**
 * Serialisiert eine laufende (nicht beendete) Sitzung kompakt für localStorage
 * (speichert nur Fragen-IDs statt kompletter Fragenobjekte — bleibt auch bei 1.500 Fragen klein).
 */
export function serializeSession(session) {
  if (!session || session.finished) return null;
  return {
    id: session.id,
    modus: session.modus,
    pruefung: session.pruefung,
    startedAt: session.startedAt,
    orderMode: session.orderMode || "sammlung",
    questionIds: session.questions.map((q) => q.id),
    currentIndex: session.currentIndex,
    answers: session.answers || {},
    orderLayouts: session.orderLayouts || {},
    revealed: session.revealed || {},
    lockedSeriesIds: session.lockedSeriesIds || {},
    flagged: session.flagged || {},
    durationsSec: session.durationsSec || {},
    totalDurationSec: session.totalDurationSec || 0,
    remainingSec: session.remainingSec ?? null,
    learnDurationSec: session.learnDurationSec || 0,
    caseStudyDurationSec: session.caseStudyDurationSec || 0,
    activeCaseTab: session.activeCaseTab || "uebersicht",
    closedSections: session.closedSections || {},
    seenBeforeIds: Array.isArray(session.seenBeforeIds) ? session.seenBeforeIds : []
  };
}

/**
 * Stellt eine gespeicherte Sitzung anhand des aktuellen Fragenpools wieder her.
 */
export function rehydrateSession(saved, availableQuestions = []) {
  if (!saved || typeof saved !== "object" || !Array.isArray(saved.questionIds)) return null;
  const byId = new Map(availableQuestions.map((q) => [q.id, q]));
  let questions = saved.questionIds.map((id) => byId.get(id)).filter(Boolean);
  if (questions.length === 0) return null;

  let safeIndex = Math.min(Math.max(0, Number(saved.currentIndex) || 0), questions.length - 1);
  const closedSections = saved.closedSections && typeof saved.closedSections === "object" ? saved.closedSections : {};
  // Vor #403 gespeicherte Sitzungen (oder nachträglich verknüpfte Fragen) liegen verstreut:
  // beim Fortsetzen in Fallstudien-Blöcke ordnen und die aktuelle Frage beibehalten (#423).
  // Sitzungen mit bereits abgeschlossenen Abschnitten bleiben unangetastet.
  if (Object.keys(closedSections).length === 0 && hasScatteredCaseStudies(questions)) {
    const currentId = questions[safeIndex].id;
    const position = questions[0]?.fallstudieId ? "anfang" : "ende";
    questions = arrangeCaseStudyBlocks(questions, { position });
    safeIndex = Math.max(0, questions.findIndex((q) => q.id === currentId));
  }
  return {
    id: String(saved.id || `sess-${Date.now()}`),
    modus: ["lernmodus", "simulation", "schwaechen"].includes(saved.modus) ? saved.modus : "lernmodus",
    pruefung: String(saved.pruefung || "AI-103"),
    startedAt: String(saved.startedAt || new Date().toISOString()),
    orderMode: String(saved.orderMode || "sammlung"),
    questions,
    currentIndex: safeIndex,
    answers: saved.answers && typeof saved.answers === "object" ? saved.answers : {},
    orderLayouts: saved.orderLayouts && typeof saved.orderLayouts === "object" ? saved.orderLayouts : {},
    revealed: saved.revealed && typeof saved.revealed === "object" ? saved.revealed : {},
    lockedSeriesIds: saved.lockedSeriesIds && typeof saved.lockedSeriesIds === "object" ? saved.lockedSeriesIds : {},
    flagged: saved.flagged && typeof saved.flagged === "object" ? saved.flagged : {},
    durationsSec: saved.durationsSec && typeof saved.durationsSec === "object" ? saved.durationsSec : {},
    totalDurationSec: Number(saved.totalDurationSec) || 0,
    remainingSec: typeof saved.remainingSec === "number" ? saved.remainingSec : null,
    learnOpen: false,
    learnDurationSec: Number(saved.learnDurationSec) || 0,
    caseStudyDurationSec: Number(saved.caseStudyDurationSec) || 0,
    activeCaseTab: String(saved.activeCaseTab || "uebersicht"),
    closedSections,
    reviewMode: false,
    finished: false,
    timedOut: false,
    seenBeforeIds: Array.isArray(saved.seenBeforeIds) ? saved.seenBeforeIds : [],
    summary: null
  };
}

/**
 * Erzeugt eine neue Lern- oder Prüfungssitzung.
 */
export function createSession({
  modus, // "lernmodus" | "simulation" | "schwaechen"
  pruefung,
  questions,
  durationMinutes = 100,
  seenBeforeIds = new Set(),
  orderMode = "sammlung",
  caseStudyPosition = "ende"
}) {
  if (!["lernmodus", "simulation", "schwaechen"].includes(modus)) {
    throw new Error(`Ungültiger Sitzungsmodus: ${modus}`);
  }
  if (!Array.isArray(questions) || questions.length === 0) {
    throw new Error("Für diese Sitzung stehen keine Fragen zur Verfügung.");
  }
  questions = arrangeCaseStudyBlocks(questions, { position: caseStudyPosition });

  // Initiale gemischte Schrittfolge für Reihenfolge-Fragen vorbelegen (damit User direkt schieben kann)
  const initialOrderState = {};
  for (const q of questions) {
    if (q.form === "reihenfolge") {
      initialOrderState[q.id] = deterministicShuffleOrder(
        q.schritte.map((s) => s.id),
        `${q.id}:${modus}`
      );
    }
  }

  const safeMinutes = Number.isFinite(durationMinutes) && durationMinutes > 0 ? durationMinutes : 100;
  const totalSec = modus === "simulation" ? Math.max(1, Math.round(safeMinutes * 60)) : null;

  return {
    id: `sess-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    modus,
    pruefung,
    startedAt: new Date().toISOString(),
    orderMode,
    questions,
    currentIndex: 0,
    answers: {},
    orderLayouts: initialOrderState,
    revealed: {}, // Im Lernmodus/Schwächen: frageId -> evalResult
    lockedSeriesIds: {}, // Bestätigte Ja/Nein-Serienfragen: kein Zurück mehr!
    flagged: {}, // frageId -> true
    durationsSec: {}, // frageId -> Sekunden
    totalDurationSec: 0,
    remainingSec: totalSec,
    learnOpen: false,
    learnDurationSec: 0,
    caseStudyDurationSec: 0,
    activeCaseTab: "uebersicht",
    closedSections: {}, // Prüfungsmodus: abgeschlossene Abschnitte, kein Zurück (#403)
    reviewMode: false,
    finished: false,
    timedOut: false,
    seenBeforeIds: [...seenBeforeIds],
    summary: null
  };
}

export function getCurrentQuestion(session) {
  return session.questions[session.currentIndex] || null;
}

/**
 * Prüft, ob die Navigation zu einem Ziel-Index erlaubt ist.
 * Bei Ja/Nein-Serien (form === "serie") im Prüfungsmodus sperrt das Bestätigen
 * die Rücknavigation zu bereits bestätigten Serienfragen.
 */
export function canNavigateTo(session, targetIndex) {
  if (session.finished) return false;
  if (targetIndex < 0 || targetIndex >= session.questions.length) return false;
  if (targetIndex === session.currentIndex) return true;

  if (session.modus === "simulation") {
    const targetQ = session.questions[targetIndex];
    if (targetQ && targetQ.form === "serie" && session.lockedSeriesIds[targetQ.id]) {
      return false;
    }
    if (usesSectionLocks(session)) {
      // Nur der erste noch offene Abschnitt ist erreichbar: abgeschlossene sind gesperrt,
      // spätere erst nach „Abschnitt abschließen“.
      const sections = getSections(session);
      const open = sections.find((s) => !session.closedSections?.[s.key]);
      if (!open || targetIndex < open.start || targetIndex >= open.end) return false;
    }
  }
  return true;
}

export function recordAnswer(session, questionId, value) {
  if (session.finished) {
    return { session, changed: false, reason: "Sitzung ist bereits abgeschlossen (Eingabe gesperrt)." };
  }
  const q = session.questions.find((item) => item.id === questionId);
  if (!q) return { session, changed: false, reason: "Frage nicht in dieser Sitzung." };

  if (session.modus === "simulation" && q.form === "serie" && session.lockedSeriesIds[questionId]) {
    return { session, changed: false, reason: "Bestätigte Serienfrage kann nicht mehr geändert werden." };
  }

  return {
    session: {
      ...session,
      answers: {
        ...session.answers,
        [questionId]: value
      }
    },
    changed: true
  };
}

/**
 * Im Lern- oder Schwächenmodus sofort auflösen; im Prüfungsmodus verboten!
 */
export function revealCurrentAnswer(session) {
  if (session.finished) {
    return { session, error: "Sitzung ist bereits beendet." };
  }
  if (session.modus === "simulation") {
    return { session, error: "Im Prüfungsmodus gibt es keine vorzeitige Auflösung." };
  }
  const q = getCurrentQuestion(session);
  if (!q) return { session, error: "Keine aktive Frage." };

  const ans = q.form === "reihenfolge"
    ? (session.answers[q.id] || session.orderLayouts[q.id])
    : session.answers[q.id];

  const evaluation = evaluateAnswer(q, ans);
  return {
    session: {
      ...session,
      answers: q.form === "reihenfolge" ? { ...session.answers, [q.id]: ans } : session.answers,
      revealed: {
        ...session.revealed,
        [q.id]: evaluation
      }
    },
    evaluation
  };
}

/**
 * Bestätigt eine Ja/Nein-Serienfrage und sperrt anschließend das Zurückgehen im Prüfungsmodus.
 * Nach der letzten Serienfrage geht es ohne Überprüfungsseite in den nächsten Abschnitt (#366).
 */
export function confirmSeriesAndAdvance(session) {
  if (session.finished) return session;
  const q = getCurrentQuestion(session);
  if (!q || q.form !== "serie") return session;

  const nextLocked = { ...session.lockedSeriesIds, [q.id]: true };
  if (usesSectionLocks(session)) {
    const info = getSectionInfo(session);
    if (info?.istLetzteImAbschnitt) {
      // Serienfragen einer Fallstudie enden mit der Überprüfungsseite der Fallstudie (#403)
      if (info.section.typ !== "serie") return { ...session, lockedSeriesIds: nextLocked, reviewMode: true };
      return closeCurrentSection({ ...session, lockedSeriesIds: nextLocked }).session;
    }
  }
  const nextIndex = Math.min(session.questions.length - 1, session.currentIndex + 1);
  return {
    ...session,
    lockedSeriesIds: nextLocked,
    currentIndex: nextIndex
  };
}

export function toggleFlag(session, questionId) {
  if (session.finished) return session;
  const next = { ...session.flagged };
  if (next[questionId]) delete next[questionId];
  else next[questionId] = true;
  return { ...session, flagged: next };
}

export function navigateTo(session, targetIndex) {
  if (!canNavigateTo(session, targetIndex)) {
    return { session, moved: false };
  }
  return {
    session: {
      ...session,
      currentIndex: targetIndex,
      reviewMode: false
    },
    moved: true
  };
}

/**
 * Verarbeitet einen Zeit-Tick (in Sekunden).
 * Bei Ablauf der Prüfungszeit schließt die Sitzung automatisch und sperrt alle Eingaben.
 */
export function tickTimer(session, deltaSec = 1, previousSimulationRuns = []) {
  if (session.finished || deltaSec <= 0) return session;
  const q = getCurrentQuestion(session);
  const durationsSec = { ...session.durationsSec };
  if (q && !session.reviewMode) {
    durationsSec[q.id] = (durationsSec[q.id] || 0) + deltaSec;
  }

  let next = {
    ...session,
    durationsSec,
    totalDurationSec: session.totalDurationSec + deltaSec,
    learnDurationSec: session.learnDurationSec + (session.learnOpen ? deltaSec : 0),
    caseStudyDurationSec:
      session.caseStudyDurationSec + (q && (q.fallstudieId || q.form === "fallstudie") && !session.reviewMode ? deltaSec : 0)
  };

  if (session.modus === "simulation" && typeof session.remainingSec === "number") {
    const rem = Math.max(0, session.remainingSec - deltaSec);
    next.remainingSec = rem;
    if (rem === 0) {
      next = finishSession(next, { timedOut: true, previousSimulationRuns });
    }
  }

  return next;
}

export function isQuestionAnswered(session, question) {
  const ans = session.answers[question.id];
  if (ans === undefined || ans === null) return false;
  if (question.form === "einzel" || question.form === "serie") {
    return typeof ans === "string" && ans.length > 0;
  }
  if (question.form === "mehrfach" || question.form === "fallstudie") {
    if (Array.isArray(ans)) return ans.length > 0;
    return typeof ans === "string" && ans.length > 0;
  }
  if (question.form === "raster") {
    return (
      typeof ans === "object" &&
      question.aussagen.every((a) => typeof ans[a.id] === "boolean")
    );
  }
  if (question.form === "dropdown") {
    return (
      typeof ans === "object" &&
      question.luecken.every((l) => typeof ans[l.id] === "string" && ans[l.id].length > 0)
    );
  }
  if (question.form === "zuordnung") {
    return (
      typeof ans === "object" &&
      question.zuordnungZiele.every((z) => typeof ans[z.id] === "string" && ans[z.id].length > 0)
    );
  }
  if (question.form === "reihenfolge") {
    if (!Array.isArray(ans) || ans.length !== question.schritte.length) return false;
    const expectedIds = new Set(question.schritte.map((s) => s.id));
    const uniqueAns = new Set(ans);
    return uniqueAns.size === expectedIds.size && ans.every((id) => expectedIds.has(id));
  }
  if (question.form === "selbsttest") {
    return ans === "gewusst" || ans === "nicht_gewusst";
  }
  return false;
}

export function getReviewOverview(session, { nurAktuellerAbschnitt = false } = {}) {
  const sections = getSections(session);
  const current = nurAktuellerAbschnitt ? getSectionInfo(session) : null;
  return session.questions
    .map((q, idx) => {
      const section = sections.find((s) => idx >= s.start && idx < s.end);
      const sectionClosed = Boolean(usesSectionLocks(session) && section && session.closedSections?.[section.key]);
      return {
        index: idx,
        nummer: idx + 1,
        id: q.id,
        form: q.form,
        bereich: q.bereich,
        abschnitt: section ? section.key : null,
        fallstudieId: q.fallstudieId || null,
        beantwortet: isQuestionAnswered(session, q),
        markiert: Boolean(session.flagged[q.id]),
        gesperrt: Boolean(
          (session.modus === "simulation" && q.form === "serie" && session.lockedSeriesIds[q.id]) || sectionClosed
        )
      };
    })
    .filter((item) => !current || item.abschnitt === current.section.key);
}

export function finishSession(session, { timedOut = false, previousSimulationRuns = [] } = {}) {
  if (session.finished) return session;

  const summary = computeRunSummary({
    modus: session.modus,
    pruefung: session.pruefung,
    questions: session.questions,
    answers: session.answers,
    durationsSec: session.durationsSec,
    seenBeforeIds: new Set(session.seenBeforeIds),
    totalDurationSec: session.totalDurationSec,
    learnDurationSec: session.learnDurationSec,
    caseStudyDurationSec: session.caseStudyDurationSec,
    timedOut,
    previousSimulationRuns
  });

  return {
    ...session,
    finished: true,
    timedOut: Boolean(timedOut),
    learnOpen: false,
    reviewMode: false,
    summary
  };
}
