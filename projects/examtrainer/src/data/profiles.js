/**
 * Zertifizierungsprofile, offizielle Prüfungsbereiche und Metadaten.
 * Alle Zahlen für Lernstände entstehen ausschließlich aus echten Nutzerläufen —
 * niemals aus statischen Designbeispielen.
 */

export const PROFILES = Object.freeze({
  "AI-103": {
    code: "AI-103",
    tag: "Aktiv",
    title: "Designing and Implementing a Microsoft Azure AI Solution",
    subtitle: "Microsoft Certified: Azure AI Engineer Associate (AI-103)",
    status: "Startprofil mit KI-erstellten Übungsfragen",
    defaultExamMinutes: 100, // reine Prüfungszeit laut Microsoft Learn
    examQuestionRange: [40, 60], // je Simulation zufällig, wenn keine Zahl eingetragen ist
    passScoreApprox: 700,
    readinessTargetScore: 850,
    readinessConsecutiveRuns: 2,
    studyGuideUrl: "https://learn.microsoft.com/en-us/credentials/certifications/resources/study-guides/ai-103",
    domains: [
      {
        id: "plan-manage",
        name: "Plan and manage an Azure AI solution",
        gewicht: "25–30 %",
        kurz: "Planen & Verwalten"
      },
      {
        id: "genai-agents",
        name: "Implement generative AI and agentic solutions",
        gewicht: "30–35 %",
        kurz: "GenAI & Foundry Agents"
      },
      {
        id: "computer-vision",
        name: "Implement computer vision solutions",
        gewicht: "10–15 %",
        kurz: "Computer Vision"
      },
      {
        id: "text-analysis",
        name: "Implement text analysis solutions",
        gewicht: "10–15 %",
        kurz: "Language & Speech"
      },
      {
        id: "info-extraction",
        name: "Implement information extraction solutions",
        gewicht: "10–15 %",
        kurz: "Informationsextraktion"
      }
    ]
  },
  "AI-200": {
    code: "AI-200",
    tag: "Importierbar",
    title: "Azure AI Architecture & Advanced Systems",
    subtitle: "Erweiterungsprofil — bereit für validierte JSON-Fragenpakete",
    status: "Leeres Profil (noch kein Fragenpaket importiert)",
    defaultExamMinutes: 100,
    examQuestionRange: [40, 60],
    passScoreApprox: 700,
    readinessTargetScore: 850,
    readinessConsecutiveRuns: 2,
    studyGuideUrl: "https://learn.microsoft.com/en-us/credentials/certifications/",
    domains: []
  },
  "AI-300": {
    code: "AI-300",
    tag: "Importierbar",
    title: "Enterprise AI Operations & Governance",
    subtitle: "Erweiterungsprofil — bereit für validierte JSON-Fragenpakete",
    status: "Leeres Profil (noch kein Fragenpaket importiert)",
    defaultExamMinutes: 100,
    examQuestionRange: [40, 60],
    passScoreApprox: 700,
    readinessTargetScore: 850,
    readinessConsecutiveRuns: 2,
    studyGuideUrl: "https://learn.microsoft.com/en-us/credentials/certifications/",
    domains: []
  }
});

export const FORM_META = Object.freeze({
  einzel: {
    id: "einzel",
    label: "Einzelauswahl",
    labelEn: "Single Choice",
    kurz: "Genau eine richtige Option im Szenario",
    trainingTipp: "Nach der Auflösung leuchten die entscheidenden Signalwörter im Szenario auf."
  },
  mehrfach: {
    id: "mehrfach",
    label: "Mehrfachauswahl",
    labelEn: "Multi-Select",
    kurz: "Mehrere Antworten wählen; Teil-Treffer werden sichtbar gemacht",
    trainingTipp: "Jede Anforderung im Szenario exakt einer Option zuordnen — verhindert halbe Treffer."
  },
  raster: {
    id: "raster",
    label: "Ja/Nein-Raster",
    labelEn: "Yes/No Matrix",
    kurz: "Mehrere Aussagen in einer Tabelle einzeln mit Ja oder Nein bewerten",
    trainingTipp: "Jede Zeile wird einzeln gewertet und einzeln begründet."
  },
  serie: {
    id: "serie",
    label: "Ja/Nein-Serie",
    labelEn: "Yes/No Series (No Back)",
    kurz: "Gleiches Szenario, wechselnde Lösung — nach Bestätigung kein Zurück",
    trainingTipp: "Im Prüfungsmodus sperrt die App das Zurückgehen genau wie im Testcenter."
  },
  dropdown: {
    id: "dropdown",
    label: "Dropdown & Code-Lücke",
    labelEn: "Code / Config Dropdown",
    kurz: "CLI-, Docker-, REST- oder SDK-Parameter präzise vervollständigen",
    trainingTipp: "Die Auflösung begründet jede Lücke einzeln inklusive typischer Parameterfallen."
  },
  zuordnung: {
    id: "zuordnung",
    label: "Zuordnung",
    labelEn: "Drag & Drop / Matching",
    kurz: "Dienste oder Schritte den passenden Anforderungen zuordnen",
    trainingTipp: "Am PC per Ziehen, am Smartphone bequem durch Antippen von Quelle und Ziel."
  },
  reihenfolge: {
    id: "reihenfolge",
    label: "Reihenfolge",
    labelEn: "Build List / Ordering",
    kurz: "Arbeitsschritte in die technisch korrekte Abfolge bringen",
    trainingTipp: "Die Auflösung markiert exakt den ersten Schritt, ab dem deine Reihenfolge kippt."
  },
  fallstudie: {
    id: "fallstudie",
    label: "Fallstudie",
    labelEn: "Case Study",
    kurz: "Mehrschichtiges Firmenszenario mit Reitern und verknüpften Fragen",
    trainingTipp: "Übersicht, Bestehende Umgebung und Anforderungen getrennt lesen; eigene Zeitmessung."
  },
  selbsttest: {
    id: "selbsttest",
    label: "Selbsttest (Hotspot / Bild)",
    labelEn: "Self-Check (Hotspot / Image)",
    kurz: "Interaktive Aufgabe mit Bild-/Lückentext-Lösung zur Selbstprüfung",
    trainingTipp: "Erst selbst lösen, dann Lösungsbild und Erklärung einblenden und ehrlich bewerten."
  }
});

export const FEHLERMUSTER_META = Object.freeze({
  halbe_treffer: {
    id: "halbe_treffer",
    label: "Halbe Treffer bei Mehrfachauswahl",
    tipp: "Szenario in Einzelanforderungen zerlegen und 1:1 gegen jede Option prüfen."
  },
  signalwort: {
    id: "signalwort",
    label: "Dienstwahl über Signalwörter",
    tipp: "Schlüsselbegriffe (z. B. ‚Echtzeit‘, ‚eigene PDFs‘, ‚ohne Training‘) zuerst markieren."
  },
  reihenfolge_syntax: {
    id: "reihenfolge_syntax",
    label: "Reihenfolge und Syntax",
    tipp: "Abhängigkeiten vorab klären: Ressource → Berechtigung → Aufruf → Auswertung."
  },
  parameterwissen: {
    id: "parameterwissen",
    label: "Parameter- und Konfigurationswissen",
    tipp: "Typische CLI-, Container- und SDK-Parameter gezielt in Code-Lücken üben."
  },
  architektur_grenzen: {
    id: "architektur_grenzen",
    label: "Architektur- und Dienstgrenzen",
    tipp: "Prüfen, welche Aufgabe ein Dienst gerade NICHT übernimmt (Köder ausschließen)."
  }
});

export const MASTERY_LEVELS = Object.freeze([
  { level: 0, label: "Noch nicht geübt", desc: "Keine verwerteten Antworten in diesem Bereich." },
  { level: 1, label: "Stufe 1 · Erkannt", desc: "Erste Aufgaben gelöst, Grundlagen sichtbar." },
  { level: 2, label: "Stufe 2 · Begründet", desc: "Mindestens 70 % Trefferquote und Köder verstanden." },
  { level: 3, label: "Stufe 3 · Erklärbar", desc: "Hohe Trefferquote plus eigene Trainer-Stufe-Erklärung." },
  { level: 4, label: "Stufe 4 · Sicher", desc: "Stabile Trefferquote ≥ 85 % über mehrere neue Varianten." }
]);

export const VALID_EXAMS = Object.freeze(Object.keys(PROFILES));
export const VALID_FORMS = Object.freeze([
  "einzel",
  "mehrfach",
  "raster",
  "serie",
  "dropdown",
  "zuordnung",
  "reihenfolge",
  "fallstudie"
]);
export const VALID_DIFFICULTIES = Object.freeze(["leicht", "mittel", "schwer"]);
export const VALID_ERROR_PATTERNS = Object.freeze(Object.keys(FEHLERMUSTER_META));
