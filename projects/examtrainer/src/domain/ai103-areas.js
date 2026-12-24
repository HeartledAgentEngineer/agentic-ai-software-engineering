import { PROFILES } from "../data/profiles.js";

const domains = PROFILES["AI-103"].domains;
const aliases = new Map([
  ["Sprachmodelle und Agenten", 1], ["Generative und agentische Lösungen", 1],
  ["Informationsextraktion und Grounding", 4], ["Suche und Wissensgewinnung", 4],
  ["Verantwortungsvolle KI und Sicherheit", 0], ["Vision und multimodale Extraktion", 2]
]);

// Fachliche Merkmale haben Vorrang vor den breiten Sammelkategorien.
const rules = [
  [4, /modellwahl layout|use your data|prebuilt-layout/i],
  [3, /immersive reader/i],
  [2, /extract, classify, generate/i],
  [0, /authent|identit|credential|sicherheit|security|content safety|moderation|schweregrad|prompt shield|monitoring|überwach|observability|diagnos|tracing|telemetr|application insights|rolle |rbac|zugriff|private endpoint|virtual network|quota|kontingent|tpm|modellversion|deployment type|bereitstellungstyp|global standard|responsible ai|verantwortungsvoll|safety|compliance|key vault|query key|entra id|netzwerk|cognitiveservices account|guardrail/i],
  [3, /speech|sprache.zu.text|sprach.erkennung|spracherkennung|stimmung|sentiment|opinion mining|azure language|language service|sprachdienst|translation|übersetz|sprachidentifikation|textanalyse|named entity|conversational language|\b(clu|mlid|ssml|wer|ner)\b/i],
  [4, /ai search|azure\/search\/|indizier|indexer|indexierung|search index|suchindex|hybrid.?suche|vector search|vektorsuche|semantic rank|wildcard|query.syntax|wissensgewinnung|chunk|skillset|document intelligence|rechnun|receipt|beleg|layout.modell|formular|dokumentenextraktion|dokumentanalys/i],
  [2, /bildgenerierung|image.generation|image.variation|inpainting|sora|video|bildbearbeitung|vision|bildanalyse|bilderkennung|produktbild|objekterkennung|object detection|alttext|visuell|multimodal|image_url|bildmodell|image.generierung/i],
  [4, /content understanding|informationsextraktion|schlüssel.wert|key.value|\brag\b|retrieval/i],
  [1, /agent|prompt|tool.call|tool_choice|modell|model |gpt|orchestr|workflow|evaluat|evaluier|temperature|generativ|embedding|llm|inferenz|fine.tun|chat completion|structured output/i]
];

function infer(q) {
  const hint = String(q.kompetenz || "");
  const urls = (q.quellen || []).map(s => s?.url || "").join(" ");
  const text = [q.frage?.de, q.text?.de, q.frage?.en, q.text?.en].join(" ");
  for (const value of [hint, q.signalwoerter?.de?.join(" "), text, urls.replaceAll("-", " ")]) {
    const found = rules.find(([, re]) => re.test(value || ""));
    if (found) return found[0];
  }
  return aliases.get(q.bereich);
}

function keywords(q, lang) {
  const text = [q.text?.[lang], q.frage?.[lang]].join(" ");
  const terms = text.match(/[\p{L}\d_-]{4,}/gu) || [];
  const key = [q.kompetenz, q.merksatz?.[lang], q.teilziel].join(" ").toLowerCase();
  const ignore = /^(diese|einer|eine[nms]?|einem|über|ihrer?|ihnen|ihre[nms]|sich|werden|welche[rsnm]?|müssen|sollten|antwort\w*|verwend\w*|azure|microsoft|foundry|lösung|projekt|haben|dokumente|dass|durch|oder|wird|sind|soll|auch|with|this|that|your|from|what|which|must|using|should|need|each|have|ausführen|richtige|teil|können|dazu|einen|damit|dabei|möchten|unter|folgende\w*)$/i;
  const rank = word => (/^(kein|nicht|ausschließlich|minimi|ohne|only|never|platzhalter|diagnose|strukturierte|vertrauliche|sichtbare|etikett|zustand)/i.test(word) ? 100 : 0)
    + (key.includes(word.toLowerCase()) ? 40 : 0) + Math.min(word.length, 24);
  return [...new Set(terms.filter(w => !ignore.test(w) && !/^\d+$/.test(w)))].sort((a,b) => rank(b)-rank(a)).slice(0, 3);
}

export function enrichAI103(q) {
  if (domains.some(d => d.name === q.bereich)) return q;
  const legacy = q.bereich === "AI-103 Fragenpool" || aliases.has(q.bereich);
  if (!legacy && q.bereich) return q;
  const index = infer(q);
  const next = { ...q, lernhilfeAbgeleitet: legacy };
  if (index != null) {
    next.bereich = domains[index].name;
    next.bereichAbgeleitet = true;
  }
  if (!legacy) return next;
  next.signalwoerter = { ...q.signalwoerter };
  for (const lang of ["de","en"]) {
    if (!next.signalwoerter[lang]?.length) next.signalwoerter[lang] = keywords(q, lang);
  }
  return next;
}
