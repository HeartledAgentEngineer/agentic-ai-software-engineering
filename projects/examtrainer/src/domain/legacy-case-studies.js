const LEGACY_INSTRUCTIONS = {
  de: new Set([
    "Wähle alle passenden Antworten (Mehrfachauswahl).",
    "Entscheide, ob die vorgeschlagene Lösung die Anforderung erfüllt.",
    "HOTSPOT: Löse die Aufgabe für dich selbst (siehe Bild/Text) und vergleiche anschließend mit der Lösung.",
    "Zuordnung (Drag & Drop): Ordne die Elemente gedanklich/notiert zu und prüfe gegen die Lösung.",
    "Reihenfolge: Lege die Schrittfolge für dich fest und vergleiche anschließend mit der Lösung.",
    "Wähle die beste Antwortoption."
  ]),
  en: new Set([
    "Select all correct options (multi-select).",
    "Decide whether the proposed solution meets the goal.",
    "HOTSPOT: Solve the task yourself using the prompt/image, then compare with the solution.",
    "Drag & Drop: Match the items yourself, then compare with the solution.",
    "Ordering: Determine the sequence yourself, then compare with the solution.",
    "Select the best answer option."
  ])
};

const FORM_INSTRUCTIONS = {
  einzel: { de: "Wähle die beste Antwortoption.", en: "Select the best answer option." },
  mehrfach: { de: "Wähle alle passenden Antworten.", en: "Select all that apply." },
  fallstudie: { de: "Beantworte die Frage zur Fallstudie.", en: "Answer the case study question." },
  raster: { de: "Bewerte jede Aussage mit Ja oder Nein.", en: "Mark each statement Yes or No." },
  serie: { de: "Entscheide für jede Aussage, ob sie zutrifft.", en: "Decide whether each statement is true." },
  dropdown: { de: "Wähle für jede Lücke die passende Option.", en: "Choose the appropriate option for each gap." },
  zuordnung: { de: "Ordne jede Quelle dem passenden Ziel zu.", en: "Match each source to the appropriate target." },
  reihenfolge: { de: "Bringe die Schritte in die richtige Reihenfolge.", en: "Put the steps in the correct order." },
  selbsttest: { de: "Löse die Aufgabe selbst und prüfe sie mit der Lösung.", en: "Solve the task yourself, then check it against the solution." }
};

const LEGACY_SUBHEADINGS = new Set([
  "unternehmensinformationen", "company information", "company overview",
  "identitätsumgebung", "identitaetsumgebung", "identity environment",
  "generative umgebung", "generative environment", "project1", "project 1", "project2", "project 2",
  "datenumgebung", "data environment", "problembeschreibungen", "problem descriptions", "problem statements",
  "geplante änderungen", "geplante aenderungen", "planned changes",
  "technische anforderungen", "technical requirements", "sicherheitsanforderungen", "security requirements",
  "geschäftsanforderungen", "geschaeftsanforderungen", "business requirements"
]);

function normalizedWhitespace(value) {
  return String(value || "").replace(/\r\n?/g, "\n").split("\n").map((line) => line.trim()).join("\n").trim();
}

function localeText(value, locale) {
  if (typeof value === "string") return value;
  if (!value || typeof value !== "object" || Array.isArray(value)) return "";
  return typeof value[locale] === "string" ? value[locale] : "";
}

function replaceGenericInstruction(question) {
  if (!question || typeof question !== "object" || Array.isArray(question)) return question;
  const prompt = FORM_INSTRUCTIONS[question.form];
  if (!prompt) return question;
  if (typeof question.frage === "string") {
    if (isLegacyInstruction("de", question.frage)) question.frage = prompt.de;
    else if (isLegacyInstruction("en", question.frage)) question.frage = prompt.en;
    return question;
  }
  if (!question.frage || typeof question.frage !== "object" || Array.isArray(question.frage)) return question;
  for (const locale of ["de", "en"]) {
    if (typeof question.frage[locale] === "string" && isLegacyInstruction(locale, question.frage[locale])) {
      question.frage[locale] = prompt[locale];
    }
  }
  return question;
}

function isLegacyInstruction(locale, value) {
  if (LEGACY_INSTRUCTIONS[locale].has(value)) return true;
  if (locale === "de") return /^Wähle alle passenden Antworten \((?:\d+ Optionen|Mehrfachauswahl)\)\.$/.test(value);
  return /^Select all correct options \((?:choose \d+|multi-select)\)\.$/.test(value);
}

function parseTitle(line) {
  const text = String(line || "").trim();
  const candidate = /^(?:fallstudie|case\s+study)\b/i.test(text);
  const match = /^(?:fallstudie|case\s+study)\s+(\d{1,20})\s*[:\-–—]\s*(.*?)\s*$/i.exec(text);
  if (!match) return { candidate, valid: false };
  if (!match[2]) return { candidate: true, valid: false };
  return { candidate: true, valid: true, number: match[1].replace(/^0+(?=\d)/, ""), title: text };
}

function findHotspotBoundary(lines) {
  let inFence = false;
  for (let i = 0; i < lines.length; i += 1) {
    const trimmed = lines[i].trim();
    if (/^```/.test(trimmed)) {
      inFence = !inFence;
      continue;
    }
    if (!inFence && /^(?:hotspot[\s-]*question|hotspot[\s-]*frage|frage\s+zum\s+hotspot)(?:\s+\d+)?(?:\s*:\s*.*)?$/i.test(trimmed)) return i;
  }
  return -1;
}

function splitCaseTabs(lines) {
  const tabs = { overview: [], environment: [], requirements: [] };
  let current = "overview";
  let inFence = false;
  for (const line of lines) {
    const trimmed = line.trim();
    if (/^```/.test(trimmed)) {
      tabs[current].push(line);
      inFence = !inFence;
      continue;
    }
    if (!inFence) {
      const heading = trimmed.replace(/^#{1,3}\s+/, "").replace(/\s*:?\s*$/, "").toLocaleLowerCase();
      if (["overview", "übersicht", "uebersicht", "überblick", "ueberblick"].includes(heading)) { current = "overview"; continue; }
      if (["environment", "existing environment", "umgebung", "bestehende umgebung"].includes(heading)) { current = "environment"; continue; }
      if (["requirements", "anforderungen", "anforderung"].includes(heading)) { current = "requirements"; continue; }
      const exactLegacyLabel = trimmed.replace(/\s*:\s*$/, "").toLocaleLowerCase();
      if (!trimmed.startsWith("#") && LEGACY_SUBHEADINGS.has(exactLegacyLabel)) {
        tabs[current].push(`### ${trimmed.replace(/\s*:\s*$/, "")}`);
        continue;
      }
    }
    tabs[current].push(line);
  }
  return Object.fromEntries(Object.entries(tabs).map(([key, value]) => [key, value.join("\n").replace(/\n+$/, "").trim()]));
}

function parseMember(question) {
  const locales = ["de", "en"].map((locale) => ({ locale, text: localeText(question.text, locale) })).filter((item) => item.text.trim());
  const titleResults = locales.map(({ locale, text }) => {
    const lines = text.replace(/\r\n?/g, "\n").split("\n");
    return { locale, lines, title: parseTitle(lines[0]) };
  });
  if (!titleResults.some((item) => item.title.candidate)) return null;
  const numbers = [...new Set(titleResults.filter((item) => item.title.valid).map((item) => item.title.number))];
  const validTitles = titleResults.length > 0 && titleResults.every((item) => item.title.valid) && numbers.length === 1;
  const member = { question, numbers, valid: validTitles, locales: {}, titles: {} };
  for (const item of titleResults) {
    member.titles[item.locale] = item.title.title || "";
    const boundary = item.title.valid ? findHotspotBoundary(item.lines) : -1;
    if (boundary < 1) {
      member.valid = false;
      continue;
    }
    const preamble = item.lines.slice(1, boundary);
    member.locales[item.locale] = {
      normalizedPreamble: normalizedWhitespace(preamble.join("\n")),
      tabs: splitCaseTabs(preamble),
      suffix: item.lines.slice(boundary).join("\n")
    };
  }
  return member;
}

function packPrefix(packId, questions) {
  const raw = typeof packId === "string" && packId.trim() ? packId : questions.find((q) => q && typeof q.paketId === "string")?.paketId;
  const cleaned = String(raw || "pack").toLowerCase().replace(/[^a-z0-9._-]+/g, "-").replace(/^[-._]+|[-._]+$/g, "");
  return cleaned || "pack";
}

function packHash(value) {
  let hash = 0xcbf29ce484222325n;
  for (const char of value) {
    hash ^= BigInt(char.charCodeAt(0));
    hash = BigInt.asUintN(64, hash * 0x100000001b3n);
  }
  return hash.toString(36);
}

function toBi(map) {
  const de = map.de || "";
  const en = map.en || "";
  return { de: de || en, en: en || de };
}

/**
 * Reconstruct legacy case-study panels in-memory. Never mutates the normalized pack or persists changes.
 */
export function normalizeLegacyCaseStudies(packId, rawQuestions, rawCaseStudies = []) {
  const questions = structuredClone(Array.isArray(rawQuestions) ? rawQuestions : []);
  const fallstudien = structuredClone(Array.isArray(rawCaseStudies) ? rawCaseStudies : []);
  for (const question of questions) replaceGenericInstruction(question);

  const membersByNumber = new Map();
  for (const question of questions) {
    if (!question || typeof question !== "object" || Array.isArray(question) || question.fallstudieId) continue;
    const member = parseMember(question);
    if (!member) continue;
    const groupNumbers = member.numbers.length ? member.numbers : ["__invalid__"];
    for (const number of groupNumbers) {
      if (!membersByNumber.has(number)) membersByNumber.set(number, []);
      membersByNumber.get(number).push(member);
    }
  }

  const prefix = packPrefix(packId, questions);
  for (const [number, members] of membersByNumber) {
    if (number === "__invalid__" || members.some((member) => !member.valid)) continue;
    let conflict = false;
    for (const locale of ["de", "en"]) {
      const present = members.filter((member) => member.locales[locale]);
      if (present.length > 1 && present.some((member) => member.locales[locale].normalizedPreamble !== present[0].locales[locale].normalizedPreamble)) conflict = true;
      if (present.length > 1 && present.some((member) => normalizedWhitespace(member.titles[locale]) !== normalizedWhitespace(present[0].titles[locale]))) conflict = true;
    }
    if (conflict) continue;

    const first = members[0];
    const title = {};
    const overview = {};
    const environment = {};
    const requirements = {};
    for (const locale of ["de", "en"]) {
      title[locale] = first.titles[locale] || "";
      overview[locale] = first.locales[locale]?.tabs.overview || "";
      environment[locale] = first.locales[locale]?.tabs.environment || "";
      requirements[locale] = first.locales[locale]?.tabs.requirements || "";
    }
    const tail = `-case-${number}`;
    const maxPrefixLength = 64 - "legacy-".length - tail.length;
    let safePrefix = prefix;
    if (safePrefix.length > maxPrefixLength) {
      const hash = packHash(safePrefix);
      const visibleLength = Math.max(1, maxPrefixLength - hash.length - 1);
      safePrefix = `${safePrefix.slice(0, visibleLength)}-${hash}`;
    }
    const baseId = `legacy-${safePrefix}${tail}`;
    let id = baseId;
    let suffix = 2;
    while (fallstudien.some((study) => study && typeof study.id === "string" && study.id === id)) id = `${baseId}-${suffix++}`;
    const caseStudy = {
      id,
      titel: toBi(title),
      uebersicht: toBi(overview),
      umgebung: toBi(environment),
      anforderungen: toBi(requirements)
    };
    fallstudien.push(caseStudy);
    for (const member of members) {
      member.question.fallstudieId = id;
      if (member.question.text && typeof member.question.text === "object" && !Array.isArray(member.question.text)) {
        for (const locale of ["de", "en"]) {
          if (member.locales[locale]) member.question.text[locale] = member.locales[locale].suffix;
        }
      } else {
        member.question.text = member.locales.de?.suffix || member.locales.en?.suffix || "";
      }
    }
  }
  return { questions, fallstudien };
}
