/**
 * Bewertungs- und Auswertungs-Engine für alle 8 Aufgabenformen.
 * Deterministisch, seiteneffektfrei, vollständig durch Unit- und Abnahmetests prüfbar.
 */

export function evaluateAnswer(question, userAnswer) {
  const form = question.form;

  if (form === "einzel" || form === "serie") {
    const correctOpt = Array.isArray(question.optionen) ? question.optionen.find((o) => o && o.richtig) : null;
    const chosen = typeof userAnswer === "string" ? userAnswer : null;
    const isCorrect = Boolean(chosen && correctOpt && chosen === correctOpt.key);
    return {
      status: isCorrect ? "richtig" : "falsch",
      vollstaendigRichtig: isCorrect,
      teilweiseRichtig: false,
      unbeantwortet: !chosen,
      erreichtePunkte: isCorrect ? 1 : 0,
      maxPunkte: 1,
      zusammenfassung: !chosen
        ? "Nicht beantwortet."
        : isCorrect
          ? `Richtig (${chosen}).`
          : `Falsch gewählt (${chosen}). Korrekt ist ${correctOpt ? correctOpt.key : "unbekannt"}.`,
      details: {
        gewaehlt: chosen,
        korrekt: correctOpt ? correctOpt.key : null
      }
    };
  }

  if (form === "mehrfach" || (form === "fallstudie" && question.optionen.filter((o) => o.richtig).length > 1)) {
    const correctKeys = new Set(question.optionen.filter((o) => o.richtig).map((o) => o.key));
    const chosenArr = Array.isArray(userAnswer) ? [...new Set(userAnswer)] : [];
    const chosenSet = new Set(chosenArr);

    let richtigGewaehlt = 0;
    let falschGewaehlt = 0;
    for (const k of chosenSet) {
      if (correctKeys.has(k)) richtigGewaehlt += 1;
      else falschGewaehlt += 1;
    }
    const verpasst = [...correctKeys].filter((k) => !chosenSet.has(k));
    const maxPunkte = correctKeys.size;
    // Abzug für falsche Zusatz-Auswahl verhindert Punktesammeln durch „alles ankreuzen“
    const erreichtePunkte = Math.max(0, richtigGewaehlt - falschGewaehlt);
    const vollstaendigRichtig = richtigGewaehlt === maxPunkte && falschGewaehlt === 0;
    const unbeantwortet = chosenArr.length === 0;
    const teilweiseRichtig = !vollstaendigRichtig && !unbeantwortet && richtigGewaehlt > 0;

    let status = "falsch";
    if (vollstaendigRichtig) status = "richtig";
    else if (teilweiseRichtig) status = "teilweise";

    const zusammenfassung = unbeantwortet
      ? `Nicht beantwortet (0 von ${maxPunkte} richtigen Optionen).`
      : vollstaendigRichtig
        ? `Vollständig richtig (${richtigGewaehlt} von ${maxPunkte}).`
        : `Nicht vollständig gelöst: ${richtigGewaehlt} von ${maxPunkte} richtig, ${falschGewaehlt} falsch gewählt (${erreichtePunkte}/${maxPunkte} Punkte).`;

    return {
      status,
      vollstaendigRichtig,
      teilweiseRichtig,
      unbeantwortet,
      erreichtePunkte,
      maxPunkte,
      zusammenfassung,
      details: {
        gewaehlt: chosenArr,
        korrekt: [...correctKeys],
        richtigGewaehlt,
        falschGewaehlt,
        verpasst
      }
    };
  }

  if (form === "fallstudie") {
    // Fallstudie mit genau 1 richtiger Option
    return evaluateAnswer({ ...question, form: "einzel" }, userAnswer);
  }

  if (form === "raster") {
    const map = userAnswer && typeof userAnswer === "object" ? userAnswer : {};
    const maxPunkte = question.aussagen.length;
    let richtig = 0;
    let beantwortet = 0;
    const zeilen = question.aussagen.map((a) => {
      const val = map[a.id];
      const hasAnswer = typeof val === "boolean";
      if (hasAnswer) beantwortet += 1;
      const ok = hasAnswer && val === a.richtig;
      if (ok) richtig += 1;
      return { id: a.id, gewaehlt: hasAnswer ? val : null, korrekt: a.richtig, ok };
    });

    const unbeantwortet = beantwortet === 0;
    const vollstaendigRichtig = richtig === maxPunkte;
    const teilweiseRichtig = !vollstaendigRichtig && richtig > 0;
    const status = vollstaendigRichtig ? "richtig" : teilweiseRichtig ? "teilweise" : "falsch";

    return {
      status,
      vollstaendigRichtig,
      teilweiseRichtig,
      unbeantwortet,
      erreichtePunkte: richtig,
      maxPunkte,
      zusammenfassung: unbeantwortet
        ? `Nicht beantwortet (0 von ${maxPunkte} Zeilen).`
        : vollstaendigRichtig
          ? `Alle ${maxPunkte} Aussagen richtig bewertet.`
          : `Nicht vollständig gelöst: ${richtig} von ${maxPunkte} Aussagen richtig.`,
      details: { zeilen }
    };
  }

  if (form === "dropdown") {
    const map = userAnswer && typeof userAnswer === "object" ? userAnswer : {};
    const maxPunkte = question.luecken.length;
    let richtig = 0;
    let beantwortet = 0;
    const luecken = question.luecken.map((l) => {
      const val = typeof map[l.id] === "string" && map[l.id].length > 0 ? map[l.id] : null;
      if (val) beantwortet += 1;
      const ok = val === l.richtig;
      if (ok) richtig += 1;
      return { id: l.id, gewaehlt: val, korrekt: l.richtig, ok };
    });

    const unbeantwortet = beantwortet === 0;
    const vollstaendigRichtig = richtig === maxPunkte;
    const teilweiseRichtig = !vollstaendigRichtig && richtig > 0;
    const status = vollstaendigRichtig ? "richtig" : teilweiseRichtig ? "teilweise" : "falsch";

    return {
      status,
      vollstaendigRichtig,
      teilweiseRichtig,
      unbeantwortet,
      erreichtePunkte: richtig,
      maxPunkte,
      zusammenfassung: unbeantwortet
        ? `Nicht beantwortet (0 von ${maxPunkte} Lücken).`
        : vollstaendigRichtig
          ? `Alle ${maxPunkte} Code-/Parameterlücken richtig.`
          : `Nicht vollständig gelöst: ${richtig} von ${maxPunkte} Lücken richtig.`,
      details: { luecken }
    };
  }

  if (form === "zuordnung") {
    const map = userAnswer && typeof userAnswer === "object" ? userAnswer : {};
    const maxPunkte = question.zuordnungZiele.length;
    let richtig = 0;
    let beantwortet = 0;
    const ziele = question.zuordnungZiele.map((z) => {
      const val = typeof map[z.id] === "string" && map[z.id].length > 0 ? map[z.id] : null;
      if (val) beantwortet += 1;
      const ok = val === z.richtigQuelleId;
      if (ok) richtig += 1;
      return { zielId: z.id, gewaehltQuelleId: val, korrektQuelleId: z.richtigQuelleId, ok };
    });

    const unbeantwortet = beantwortet === 0;
    const vollstaendigRichtig = richtig === maxPunkte;
    const teilweiseRichtig = !vollstaendigRichtig && richtig > 0;
    const status = vollstaendigRichtig ? "richtig" : teilweiseRichtig ? "teilweise" : "falsch";

    return {
      status,
      vollstaendigRichtig,
      teilweiseRichtig,
      unbeantwortet,
      erreichtePunkte: richtig,
      maxPunkte,
      zusammenfassung: unbeantwortet
        ? `Nicht beantwortet (0 von ${maxPunkte} Zuordnungen).`
        : vollstaendigRichtig
          ? `Alle ${maxPunkte} Zuordnungen richtig.`
          : `Nicht vollständig gelöst: ${richtig} von ${maxPunkte} Zuordnungen richtig.`,
      details: { ziele }
    };
  }

  if (form === "reihenfolge") {
    const expectedIds = question.schritte.map((s) => s.id);
    const chosenIds = Array.isArray(userAnswer) ? userAnswer : [];
    const maxPunkte = expectedIds.length;
    const unbeantwortet = chosenIds.length === 0;

    let richtig = 0;
    let kipppunktIndex = -1;
    const positionen = expectedIds.map((expId, idx) => {
      const actualId = chosenIds[idx] ?? null;
      const ok = actualId === expId;
      if (ok) {
        richtig += 1;
      } else if (kipppunktIndex === -1) {
        kipppunktIndex = idx;
      }
      return { position: idx + 1, erwartetId: expId, gewaehltId: actualId, ok };
    });

    const vollstaendigRichtig = !unbeantwortet && chosenIds.length === maxPunkte && richtig === maxPunkte;
    const teilweiseRichtig = !vollstaendigRichtig && !unbeantwortet && richtig > 0;
    const status = vollstaendigRichtig ? "richtig" : teilweiseRichtig ? "teilweise" : "falsch";

    return {
      status,
      vollstaendigRichtig,
      teilweiseRichtig,
      unbeantwortet,
      erreichtePunkte: richtig,
      maxPunkte,
      zusammenfassung: unbeantwortet
        ? "Reihenfolge nicht festgelegt."
        : vollstaendigRichtig
          ? `Reihenfolge vollständig richtig (${maxPunkte} von ${maxPunkte} Schritten).`
          : kipppunktIndex >= 0
            ? `Nicht vollständig gelöst (${richtig} von ${maxPunkte} Positionen richtig; Reihenfolge kippt ab Schritt ${kipppunktIndex + 1}).`
            : `Nicht vollständig gelöst (${chosenIds.length} statt ${maxPunkte} Schritte angegeben).`,
      details: {
        positionen,
        kipppunktIndex,
        erwartet: expectedIds,
        gewaehlt: chosenIds
      }
    };
  }

  if (form === "selbsttest") {
    const val = typeof userAnswer === "string" ? userAnswer : null;
    if (val === "gewusst") {
      return {
        status: "richtig",
        vollstaendigRichtig: true,
        teilweiseRichtig: false,
        unbeantwortet: false,
        erreichtePunkte: 1,
        maxPunkte: 1,
        zusammenfassung: "Als gewusst bewertet (Selbstprüfung).",
        details: { selbstbewertung: "gewusst" }
      };
    }
    if (val === "nicht_gewusst") {
      return {
        status: "falsch",
        vollstaendigRichtig: false,
        teilweiseRichtig: false,
        unbeantwortet: false,
        erreichtePunkte: 0,
        maxPunkte: 1,
        zusammenfassung: "Als nicht gewusst markiert — erscheint in der Wiederholung.",
        details: { selbstbewertung: "nicht_gewusst" }
      };
    }
    return {
      status: "falsch",
      vollstaendigRichtig: false,
      teilweiseRichtig: false,
      unbeantwortet: true,
      erreichtePunkte: 0,
      maxPunkte: 1,
      zusammenfassung: "Lösung eingeblendet — bitte unten mit ‚Gewusst‘ oder ‚Nicht gewusst‘ bewerten.",
      details: { selbstbewertung: null }
    };
  }

  throw new Error(`Unbekannte Aufgabenform: ${form}`);
}

/**
 * Berechnet den vollständigen Ergebnisbericht für einen abgeschlossenen Lauf
 * (getrennt für Lernmodus, Schwächen-Training und Prüfungssimulation).
 */
export function computeRunSummary({
  modus,
  pruefung,
  questions,
  answers,
  durationsSec = {},
  seenBeforeIds = new Set(),
  totalDurationSec = 0,
  learnDurationSec = 0,
  caseStudyDurationSec = 0,
  timedOut = false,
  previousSimulationRuns = []
}) {
  let rawPoints = 0;
  let maxPoints = 0;
  let fullCorrectCount = 0;
  let partialCount = 0;
  let wrongCount = 0;
  let unansweredCount = 0;

  const byDomain = new Map();
  const byForm = new Map();
  const errorPatterns = {};
  const itemResults = [];

  const newStats = { anzahl: 0, richtig: 0, punkte: 0, maxPunkte: 0 };
  const repeatStats = { anzahl: 0, richtig: 0, punkte: 0, maxPunkte: 0 };

  for (const q of questions) {
    const evalResult = evaluateAnswer(q, answers[q.id]);
    const dur = Math.max(0, Number(durationsSec[q.id] || 0));
    const wasSeenBefore = seenBeforeIds.has(q.id);

    rawPoints += evalResult.erreichtePunkte;
    maxPoints += evalResult.maxPunkte;

    if (evalResult.vollstaendigRichtig) fullCorrectCount += 1;
    else if (evalResult.teilweiseRichtig) partialCount += 1;
    else wrongCount += 1;
    if (evalResult.unbeantwortet) unansweredCount += 1;

    // Neu vs. Wiederholt getrennt erfassen
    const bucket = wasSeenBefore ? repeatStats : newStats;
    bucket.anzahl += 1;
    if (evalResult.vollstaendigRichtig) bucket.richtig += 1;
    bucket.punkte += evalResult.erreichtePunkte;
    bucket.maxPunkte += evalResult.maxPunkte;

    // Bereichs-Auswertung
    if (!byDomain.has(q.bereich)) {
      byDomain.set(q.bereich, {
        bereich: q.bereich,
        fragen: 0,
        richtig: 0,
        punkte: 0,
        maxPunkte: 0
      });
    }
    const dom = byDomain.get(q.bereich);
    dom.fragen += 1;
    if (evalResult.vollstaendigRichtig) dom.richtig += 1;
    dom.punkte += evalResult.erreichtePunkte;
    dom.maxPunkte += evalResult.maxPunkte;

    // Aufgabenform + Zeit
    if (!byForm.has(q.form)) {
      byForm.set(q.form, {
        form: q.form,
        fragen: 0,
        richtig: 0,
        punkte: 0,
        maxPunkte: 0,
        gesamtSekunden: 0
      });
    }
    const fm = byForm.get(q.form);
    fm.fragen += 1;
    if (evalResult.vollstaendigRichtig) fm.richtig += 1;
    fm.punkte += evalResult.erreichtePunkte;
    fm.maxPunkte += evalResult.maxPunkte;
    fm.gesamtSekunden += dur;

    // Fehlermuster nur bei nicht vollständig gelösten Fragen zählen
    if (!evalResult.vollstaendigRichtig) {
      const patterns = new Set(Array.isArray(q.fehlermuster) ? q.fehlermuster : []);
      if (evalResult.teilweiseRichtig && (q.form === "mehrfach" || q.form === "raster")) {
        patterns.add("halbe_treffer");
      }
      if (q.form === "reihenfolge" || q.form === "dropdown") {
        patterns.add("reihenfolge_syntax");
      }
      if (patterns.size === 0) {
        patterns.add("signalwort");
      }
      for (const p of patterns) {
        errorPatterns[p] = (errorPatterns[p] || 0) + 1;
      }
    }

    itemResults.push({
      frageId: q.id,
      bereich: q.bereich,
      kompetenz: q.kompetenz,
      form: q.form,
      warBereitsGeuebt: wasSeenBefore,
      dauerSekunden: dur,
      bewertung: evalResult
    });
  }

  const prozent = maxPoints > 0 ? Math.round((rawPoints / maxPoints) * 100) : 0;
  // Interne, ausdrücklich nicht offizielle 0–1000-Näherung
  const interneSkala1000 = maxPoints > 0 ? Math.round((rawPoints / maxPoints) * 1000) : 0;

  const bereiche = [...byDomain.values()].map((d) => ({
    ...d,
    prozent: d.maxPunkte > 0 ? Math.round((d.punkte / d.maxPunkte) * 100) : 0
  }));

  const aufgabenformen = [...byForm.values()].map((f) => ({
    ...f,
    prozent: f.maxPunkte > 0 ? Math.round((f.punkte / f.maxPunkte) * 100) : 0,
    durchschnittSekunden: f.fragen > 0 ? Math.round(f.gesamtSekunden / f.fragen) : 0
  }));

  const langsamsteForm = aufgabenformen.length > 0
    ? [...aufgabenformen].sort((a, b) => b.durchschnittSekunden - a.durchschnittSekunden)[0]
    : null;

  const neuProzent = newStats.maxPunkte > 0 ? Math.round((newStats.punkte / newStats.maxPunkte) * 100) : null;
  const wiederholtProzent = repeatStats.maxPunkte > 0 ? Math.round((repeatStats.punkte / repeatStats.maxPunkte) * 100) : null;
  const anteilNeueFragen = questions.length > 0 ? newStats.anzahl / questions.length : 0;

  // Prüfungsreife nur über echte Prüfungssimulationen UND mit überwiegend neuen Fragen (>= 60 %)
  let pruefungsreife = {
    status: "nicht_anwendbar",
    qualifiziertDieserLauf: false,
    erfuellteLaeufeInFolge: 0,
    benoetigteLaeufeInFolge: 2,
    hinweis: "Prüfungsreife wird ausschließlich über zeitgesteuerte Prüfungssimulationen bewertet."
  };

  if (modus === "simulation") {
    const genugNeueFragen = anteilNeueFragen >= 0.6;
    const scoreReicht = interneSkala1000 >= 850;
    const qualifiziertDieserLauf = scoreReicht && genugNeueFragen;

    const history = [
      ...previousSimulationRuns.map((r) =>
        Boolean(r && (r.qualifiziertFuerReife ?? r.qualifiziertDieserLauf ?? r.pruefungsreife?.qualifiziertDieserLauf))
      ),
      qualifiziertDieserLauf
    ];
    let streak = 0;
    for (let i = history.length - 1; i >= 0; i -= 1) {
      if (history[i]) streak += 1;
      else break;
    }

    let hinweis;
    if (streak >= 2) {
      hinweis = "2 Simulationen in Folge mit mindestens 850 (interner Richtwert) und hohem Anteil neuer Fragen erreicht.";
    } else if (scoreReicht && !genugNeueFragen) {
      hinweis = "Hohe Punktzahl, aber überwiegend bereits geübte Fragen — zählt nicht als Nachweis echter Prüfungsreife.";
    } else {
      hinweis = `${streak} von 2 qualifizierten Simulationen in Folge (Ziel: ≥ 850 interne Punkte bei ≥ 60 % neuen Fragen).`;
    }

    pruefungsreife = {
      status: streak >= 2 ? "reif" : "noch_nicht",
      qualifiziertDieserLauf,
      erfuellteLaeufeInFolge: streak,
      benoetigteLaeufeInFolge: 2,
      hinweis
    };
  }

  return {
    modus,
    pruefung,
    abgeschlossenAm: new Date().toISOString(),
    zeitAbgelaufen: Boolean(timedOut),
    anzahlFragen: questions.length,
    vollstaendigRichtig: fullCorrectCount,
    teilweiseRichtig: partialCount,
    falsch: wrongCount,
    unbeantwortet: unansweredCount,
    rohpunkte: rawPoints,
    maxPunkte: maxPoints,
    prozent,
    interneSkala1000,
    istOffizielleMicrosoftSkala: false,
    skalenHinweis:
      "Interne Näherung (Rohpunkte / Maximalpunkte × 1.000). Keine offizielle Microsoft-Punkteskala.",
    gesamtDauerSekunden: Math.max(0, Math.round(totalDurationSec)),
    learnDauerSekunden: Math.max(0, Math.round(learnDurationSec)),
    fallstudienDauerSekunden: Math.max(0, Math.round(caseStudyDurationSec)),
    neueFragen: {
      ...newStats,
      prozent: neuProzent
    },
    wiederholteFragen: {
      ...repeatStats,
      prozent: wiederholtProzent
    },
    anteilNeueFragen: Math.round(anteilNeueFragen * 100),
    bereiche,
    aufgabenformen,
    langsamsteForm,
    fehlermuster: errorPatterns,
    pruefungsreife,
    einzelergebnisse: itemResults
  };
}
