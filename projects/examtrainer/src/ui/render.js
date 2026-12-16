import { erkennungsHinweis } from "../domain/antwort-erkennung.js";
import { summarizeBewertungen, tiefeLabel } from "../domain/erklaerbilanz.js";
import {
  PROFILES,
  FORM_META,
  FEHLERMUSTER_META,
  MASTERY_LEVELS,
  VALID_EXAMS
} from "../data/profiles.js";
import {
  getCurrentQuestion,
  getReviewOverview,
  canNavigateTo,
  getSections,
  getSectionInfo,
  usesSectionLocks,
  isQuestionAnswered
} from "../domain/session.js";
import {
  computeDomainMastery,
  getDomainsForProfile
} from "../domain/storage.js";

export function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/** Erlaubt nur https-Links; alles andere (javascript:, data:, http: ...) wird zu "#". */
export function safeUrl(url) {
  const u = typeof url === "string" ? url.trim() : "";
  return /^https:\/\/[^\s"'<>`]+$/i.test(u) ? u : "#";
}

/** Erlaubt nur lokale Paket-Bildpfade unter /api/packs/<id>/assets/<datei>. */
export function safeAssetUrl(url) {
  const u = typeof url === "string" ? url.trim() : "";
  return /^\/api\/packs\/[a-z0-9._%-]+\/assets\/(?:images\/)?[a-zA-Z0-9._-]+\.(png|jpg|jpeg|webp|gif)$/i.test(u)
    ? u
    : "";
}

function n(v) {
  const x = Number(v);
  return Number.isFinite(x) ? x : 0;
}

export function formatDuration(totalSec) {
  const sec = Math.max(0, Math.floor(Number(totalSec) || 0));
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  const pad = (n) => String(n).padStart(2, "0");
  return h > 0 ? `${h}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`;
}

function highlightSignalWords(rawText, words = []) {
  const source = String(rawText ?? "");
  if (!Array.isArray(words) || words.length === 0) return escapeHtml(source);
  const cleaned = [...new Set(words.filter((w) => typeof w === "string" && w.trim().length > 0))]
    .sort((a, b) => b.length - a.length);
  if (cleaned.length === 0) return escapeHtml(source);

  const pattern = new RegExp(
    cleaned.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|"),
    "gi"
  );
  let out = "";
  let lastIdx = 0;
  for (const match of source.matchAll(pattern)) {
    const idx = match.index ?? 0;
    out += escapeHtml(source.slice(lastIdx, idx));
    out += `<mark class="signal-mark">${escapeHtml(match[0])}</mark>`;
    lastIdx = idx + match[0].length;
  }
  out += escapeHtml(source.slice(lastIdx));
  return out;
}

function renderFormattedStem(rawText, signalWords = []) {
  const source = String(rawText ?? "").replace(/\r\n/g, "\n");
  const lines = source.split("\n");
  const blocks = [];
  let i = 0;

  const fmtInline = (txt) =>
    highlightSignalWords(txt, signalWords)
      .replace(/`([^`\n]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^\n]+?)\*\*/g, "<strong>$1</strong>");

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    // Fenced code block ```
    if (trimmed.startsWith("```")) {
      const codeLines = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        codeLines.push(lines[i]);
        i += 1;
      }
      if (i < lines.length) i += 1;
      blocks.push(`<pre class="stem-code"><code>${escapeHtml(codeLines.join("\n"))}</code></pre>`);
      continue;
    }

    // Sichere Markdown-Überschriften: nur # bis ### mit folgendem Leerraum.
    const headingMatch = /^(#{1,3})\s+(.+)$/.exec(trimmed);
    if (headingMatch) {
      const level = headingMatch[1].length;
      blocks.push(`<h${level}>${fmtInline(headingMatch[2])}</h${level}>`);
      i += 1;
      continue;
    }

    // Markdown table: | a | b |
    if (trimmed.startsWith("|") && trimmed.endsWith("|") && i + 1 < lines.length && /^\|[\s:|-]+\|$/.test(lines[i + 1].trim())) {
      const parseRow = (r) =>
        r
          .trim()
          .slice(1, -1)
          .split("|")
          .map((c) => c.trim());
      const headers = parseRow(trimmed);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].trim().startsWith("|") && lines[i].trim().endsWith("|")) {
        rows.push(parseRow(lines[i]));
        i += 1;
      }
      blocks.push(
        `<div class="stem-table-wrap"><table class="stem-table"><thead><tr>${headers
          .map((h) => `<th>${fmtInline(h)}</th>`)
          .join("")}</tr></thead><tbody>${rows
          .map((r) => `<tr>${r.map((c) => `<td>${fmtInline(c)}</td>`).join("")}</tr>`)
          .join("")}</tbody></table></div>`
      );
      continue;
    }

    // Unordered bullet list (- , * , • )
    if (/^[-*•]\s+/.test(trimmed)) {
      const items = [];
      while (i < lines.length && /^[-*•]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-*•]\s+/, ""));
        i += 1;
      }
      blocks.push(`<ul class="stem-list">${items.map((it) => `<li>${fmtInline(it)}</li>`).join("")}</ul>`);
      continue;
    }

    // Ordered list (1. , 2) )
    if (/^\d+[.)]\s+/.test(trimmed)) {
      const items = [];
      while (i < lines.length && /^\d+[.)]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+[.)]\s+/, ""));
        i += 1;
      }
      blocks.push(`<ol class="stem-list">${items.map((it) => `<li>${fmtInline(it)}</li>`).join("")}</ol>`);
      continue;
    }

    // Normal paragraph (stops before blank line, list, table, or code fence)
    const paraLines = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !lines[i].trim().startsWith("```") &&
      !/^#{1,3}\s+.+$/.test(lines[i].trim()) &&
      !/^[-*•]\s+/.test(lines[i].trim()) &&
      !/^\d+[.)]\s+/.test(lines[i].trim()) &&
      !(lines[i].trim().startsWith("|") && lines[i].trim().endsWith("|"))
    ) {
      paraLines.push(lines[i].trim());
      i += 1;
    }
    blocks.push(`<p class="stem-p">${paraLines.map((pl) => fmtInline(pl)).join("<br>")}</p>`);
  }

  return blocks.join("");
}

function t(bi, lang) {
  if (!bi) return "";
  if (typeof bi === "string") return bi;
  return bi[lang] || bi.de || bi.en || "";
}

function normalizeForDedup(str) {
  return String(str || "")
    .replace(/^\s*(?:erklärung|explanation)\s*:\s*/i, "")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}

function isDuplicateOfGlobalExplanation(itemText, globalText) {
  const a = normalizeForDedup(itemText);
  if (!a) return true;
  const b = normalizeForDedup(globalText);
  if (!b) return false;
  return a === b || (a.length >= 60 && b.includes(a)) || (b.length >= 60 && a.includes(b));
}

function cleanFieldLabel(label) {
  return String(label || "").trim().replace(/:+\s*$/, "");
}

function renderStructuredExplanation(rawText) {
  const cleaned = String(rawText || "")
    .replace(/^\s*(?:erklärung|explanation)\s*:\s*/i, "")
    .trim();
  if (!cleaned) return "";

  const lines = cleaned.split(/\r?\n/);
  const bodyLines = [];
  const refUrls = [];
  let inRefs = false;

  for (const rawLine of lines) {
    const trimmed = rawLine.trim();
    if (/^(?:referenzen|references|quellen|sources)\s*:\s*$/i.test(trimmed)) {
      inRefs = true;
      continue;
    }
    const inlineRefMatch = /^(?:referenzen|references|quellen|sources)\s*:\s*(https?:\/\/\S+)/i.exec(trimmed);
    if (inlineRefMatch) {
      inRefs = true;
      const u = safeUrl(inlineRefMatch[1]);
      if (u) refUrls.push(u);
      continue;
    }
    if (inRefs && /^https?:\/\/\S+$/i.test(trimmed)) {
      const u = safeUrl(trimmed);
      if (u) refUrls.push(u);
      continue;
    }
    if (/^https?:\/\/\S+$/i.test(trimmed)) {
      const u = safeUrl(trimmed);
      if (u) {
        refUrls.push(u);
        continue;
      }
    }
    inRefs = false;
    // Strukturierte Abschnitte wie "Feld 1: string", "Box 2: ...", "Aussage 1: ..." klar hervorheben
    if (/^(?:feld|box|lücke|aussage|schritt|option|ziel)\s*\d+\s*:/i.test(trimmed)) {
      bodyLines.push(`__HEADING__${trimmed}`);
    } else {
      bodyLines.push(rawLine);
    }
  }

  const htmlParts = [];
  let paraBuf = [];
  const flushPara = () => {
    if (!paraBuf.length) return;
    htmlParts.push(renderFormattedStem(paraBuf.join("\n"), [], false));
    paraBuf = [];
  };

  for (const line of bodyLines) {
    if (line.startsWith("__HEADING__")) {
      flushPara();
      const heading = line.slice("__HEADING__".length);
      htmlParts.push(`<div class="expl-heading" style="font-weight:700;margin-top:8px;margin-bottom:2px;">${escapeHtml(heading)}</div>`);
    } else {
      paraBuf.push(line);
    }
  }
  flushPara();

  if (refUrls.length > 0) {
    const uniqueRefs = [...new Set(refUrls)];
    htmlParts.push(
      `<div class="small muted" style="margin-top:8px;"><strong>Referenz:</strong> ${uniqueRefs
        .map((u) => `<a href="${escapeHtml(u)}" target="_blank" rel="noopener noreferrer">${escapeHtml(u)}</a>`)
        .join(" · ")}</div>`
    );
  }

  return htmlParts.join("");
}

function computeReadinessSummary(profileState) {
  const sims = profileState?.simulationRuns || [];
  let streak = 0;
  for (let i = sims.length - 1; i >= 0; i -= 1) {
    if (sims[i].qualifiziertFuerReife) streak += 1;
    else break;
  }
  return {
    streak,
    simCount: sims.length,
    learnCount: (profileState?.learningRuns || []).length
  };
}

function aggregateErrorPatterns(profileState) {
  const totals = {};
  const runs = [...(profileState?.learningRuns || []), ...(profileState?.simulationRuns || [])];
  for (const run of runs) {
    for (const [key, val] of Object.entries(run.fehlermuster || {})) {
      totals[key] = (totals[key] || 0) + val;
    }
  }
  // Auch direkt geübte Einzelfragen im Lernmodus berücksichtigen, falls noch kein Lauf abgeschlossen wurde
  if (Object.keys(totals).length === 0) {
    for (const entry of Object.values(profileState?.questionHistory || {})) {
      if (entry.letzterStatus && entry.letzterStatus !== "richtig") {
        for (const p of entry.fehlermuster || []) {
          totals[p] = (totals[p] || 0) + 1;
        }
      }
    }
  }
  return Object.entries(totals).sort((a, b) => b[1] - a[1]);
}

export function renderApp(rawCtx) {
  // Unbekanntes/fehlendes aktives Profil: auf das erste gültige Profil zurückfallen.
  const ctx =
    rawCtx.state && rawCtx.state.profiles && rawCtx.state.profiles[rawCtx.state.activeExam]
      ? rawCtx
      : { ...rawCtx, state: { ...rawCtx.state, activeExam: VALID_EXAMS[0] } };
  const {
    state,
    view,
    session,
    allQuestions,
    activeQuestions,
    weakQuestions,
    caseStudiesMap,
    lastSummary,
    ui
  } = ctx;

  const examCode = state.activeExam;
  const profileDef = PROFILES[examCode] || PROFILES[VALID_EXAMS[0]];
  const profileState = state.profiles[examCode];
  const lang = state.language;

  let mainHtml = "";
  if (view === "session" && session) {
    mainHtml = renderSessionView(ctx);
  } else if (view === "trainer") {
    mainHtml = renderTrainerView(ctx);
  } else if (view === "formen") {
    mainHtml = renderFormsView(ctx);
  } else if (view === "auswertung") {
    mainHtml = renderEvaluationView(ctx);
  } else if (view === "hermes") {
    mainHtml = renderHermesView(ctx);
  } else {
    mainHtml = renderHomeView(ctx);
  }

  return `
    <header class="topbar">
      <div class="topbar-inner">
        <button id="btn-brand-home" class="brand-btn" data-action="nav" data-view="home" type="button">
          <span class="brand-mark" aria-hidden="true">ET</span>
          <span>ExamTrainer</span>
        </button>

        <nav class="main-nav" aria-label="Hauptnavigation">
          <button id="nav-home" class="nav-btn ${view === "home" ? "active" : ""}" data-action="nav" data-view="home" type="button">Startseite</button>
          <button id="nav-formen" class="nav-btn ${view === "formen" ? "active" : ""}" data-action="nav" data-view="formen" type="button">Aufgabenformen</button>
          <button id="nav-auswertung" class="nav-btn ${view === "auswertung" ? "active" : ""}" data-action="nav" data-view="auswertung" type="button">Auswertung</button>
          <button id="nav-hermes" class="nav-btn ${view === "hermes" ? "active" : ""}" data-action="nav" data-view="hermes" type="button">Fragen &amp; Daten</button>
        </nav>

        <div class="topbar-tools">
          <select id="select-header-exam" class="pill-select" aria-label="Zertifizierung wählen">
            ${VALID_EXAMS.map((code) => `<option value="${code}" ${code === examCode ? "selected" : ""}>${code}</option>`).join("")}
          </select>
          <button id="btn-toggle-lang" class="icon-toggle" data-action="toggle-lang" type="button" title="Sprache der Fragen umschalten">
            ${lang === "de" ? "DE / EN" : "EN / DE"}
          </button>
          <button id="btn-toggle-theme" class="icon-toggle" data-action="toggle-theme" type="button" title="Hell-/Dunkelmodus umschalten">
            ${state.theme === "dark" ? "Hell" : "Dunkel"}
          </button>
        </div>
      </div>
    </header>

    <main id="main-content" class="main-content">
      ${ui.flash ? renderFlash(ui.flash) : ""}
      ${mainHtml}
    </main>

    <footer class="app-footer">
      <div class="footer-inner">
        <span>ExamTrainer (${escapeHtml(profileDef.code)}) · 100 % lokal im Browser · Keine Telemetrie, keine Cloud-Pflicht</span>
        <span>KI-erstellte Übungsaufgaben auf Basis von Microsoft Learn – keine echten Prüfungsfragen</span>
      </div>
    </footer>
  `;
}

function renderFlash(flash) {
  const cls =
    flash.type === "error"
      ? "callout-danger"
      : flash.type === "success"
        ? "callout-success"
        : "callout-primary";
  return `
    <div id="flash-banner" class="callout ${cls}" role="status" style="margin-top:0;margin-bottom:16px;display:flex;justify-content:space-between;align-items:center;gap:12px;">
      <div>${escapeHtml(flash.message)}</div>
      <button class="btn btn-sm" data-action="dismiss-flash" type="button">Schließen</button>
    </div>
  `;
}

function renderHomeView(ctx) {
  const { state, allQuestions, activeQuestions, weakQuestions, ui } = ctx;
  const examCode = state.activeExam;
  const profileDef = PROFILES[examCode] || PROFILES[VALID_EXAMS[0]];
  const profileState = state.profiles[examCode];
  const mastery = computeDomainMastery(state, examCode, allQuestions);
  const readiness = computeReadinessSummary(profileState);
  const errorPatterns = aggregateErrorPatterns(profileState);
  const domains = getDomainsForProfile(state, examCode);

  const historyValues = Object.values(profileState.questionHistory || {});
  const seenCount = historyValues.filter((h) => (h.versuche || 0) > 0).length;
  const lockedCount = historyValues.filter((h) => h.gemeldetGesperrt).length;
  const trainerCount = Object.keys(profileState.trainerNotes || {}).length;
  const isEmptyPool = activeQuestions.length === 0;

  const simDefaultQuestions = Math.min(Math.max(1, ui.simCount || profileDef.defaultExamQuestions), Math.max(1, activeQuestions.length));
  const simDefaultMinutes = ui.simMinutes || 35;

  return `
    <section class="hero-card" aria-label="Zertifizierungsübersicht">
      <div>
        <div class="cert-pills" role="group" aria-label="Zertifizierungsprofil wechseln">
          ${VALID_EXAMS.map((code) => {
            const p = PROFILES[code];
            const isActive = code === examCode;
            return `
              <button id="btn-cert-${code}" class="cert-pill ${isActive ? "active" : ""}" data-action="select-exam" data-exam="${code}" type="button">
                <span>${code}</span>
                <span class="tag-chip">${p.tag}</span>
              </button>
            `;
          }).join("")}
        </div>
        <h1 class="hero-title">${escapeHtml(profileDef.code)} · ${escapeHtml(profileDef.title)}</h1>
        <p class="hero-desc">
          Üben auf Deutsch, jederzeit umschaltbar auf Englisch wie im Testcenter. Die Aufgaben sind mit KI aus Lernmaterialien erstellt,
          erklären alle Antwortoptionen inklusive Ködern und verweisen auf die offizielle Microsoft-Learn-Dokumentation.
        </p>
      </div>

      <div class="goal-box">
        <div class="goal-kicker">Ziel für den Prüfungstag</div>
        <div class="goal-big">2 × hintereinander ≥ 850</div>
        <div class="goal-meta">
          Aktuelle Serie: <strong>${readiness.streak} von 2</strong> qualifizierten Simulationen
          (interne Näherung, nicht offizielle Microsoft-Skala; ≥ 60 % neue Fragen erforderlich).
        </div>
        <div class="inline-controls" style="margin-top:10px;">
          <span class="badge badge-primary">Simulationen: ${readiness.simCount}</span>
          <span class="badge">Lernläufe: ${readiness.learnCount}</span>
        </div>
      </div>
    </section>

    ${renderSavedSessionBanner(profileState)}

    ${renderPortfolioBar(ctx)}

    ${
      isEmptyPool
        ? `
      <section class="callout callout-warning" aria-label="Leeres Zertifizierungsprofil">
        <h2 style="font-size:17px;margin-bottom:6px;">Profil ${escapeHtml(examCode)} enthält noch keine Fragen</h2>
        <p class="small" style="margin:0 0 12px;">
          Für ${escapeHtml(examCode)} werden bewusst keine statischen Beispielzahlen angezeigt.
          Importiere ein validiertes JSON-Fragenpaket (z. B. von Hermes) unter <strong>Fragen &amp; Daten</strong> —
          die App übernimmt Bereiche und Fragen automatisch ohne Codeänderung.
        </p>
        <button id="btn-empty-goto-import" class="btn btn-primary" data-action="nav" data-view="hermes" type="button">
          Fragenpaket für ${escapeHtml(examCode)} importieren
        </button>
      </section>
    `
        : ""
    }

    <section class="stack-md" style="margin-top:20px;" aria-label="Übungsmodi">
      <div class="card-header" style="margin-bottom:6px;">
        <div>
          <h2 class="card-title">Wie willst du üben?</h2>
          <p class="card-sub">Vier klar getrennte Modi für Aufbauwissen, Prüfungssimulation, Fehlerabbau und freies Erklären.</p>
        </div>
        <div class="badge">${activeQuestions.length} aktive Fragen · ${seenCount} bereits geübt</div>
      </div>

      <div class="grid-4">
        <article class="mode-card">
          <div>
            <div class="mode-icon" aria-hidden="true">⏱</div>
            <h3>Prüfungssimulation</h3>
            <p class="mode-desc">
              Wie im Testcenter: Countdown läuft, keine Auflösung vor Abgabe, Markieren &amp; Überprüfen,
              Ja/Nein-Serien ohne Zurück, Fallstudien und Learn-Nachschlagezeit.
            </p>
            <div class="inline-controls" style="margin-top:12px;">
              <label class="field-label" style="flex:1 1 80px;">
                <span>Dauer (Min.)</span>
                <input id="input-sim-minutes" class="input" type="number" min="1" max="180" value="${n(simDefaultMinutes)}">
              </label>
              <label class="field-label" style="flex:1 1 80px;">
                <span>Fragen</span>
                <input id="input-sim-count" class="input" type="number" min="1" max="${Math.max(1, activeQuestions.length)}" value="${n(simDefaultQuestions)}">
              </label>
            </div>
            <label class="field-label" style="margin-top:8px;">
              <span>Reihenfolge</span>
              <select id="select-sim-order" class="select">
                <option value="zufall" ${(ui.simOrder || "zufall") === "zufall" ? "selected" : ""}>Zufällig (Random)</option>
                <option value="sammlung" ${ui.simOrder === "sammlung" ? "selected" : ""}>Reihenfolge der Sammlung</option>
                <option value="ungeuebt" ${ui.simOrder === "ungeuebt" ? "selected" : ""}>Ungeübte zuerst</option>
              </select>
            </label>
          </div>
          <button id="btn-start-simulation" class="btn btn-primary" data-action="start-simulation" type="button" ${isEmptyPool ? "disabled" : ""}>
            Simulation starten
          </button>
        </article>

        <article class="mode-card">
          <div>
            <div class="mode-icon" aria-hidden="true">✓</div>
            <h3>Lernmodus</h3>
            <p class="mode-desc">
              Sofortige Auflösung nach jeder Aufgabe: Signalwörter im Szenario, Anforderung → Option,
              Begründung jedes Köders, Merksatz und Microsoft-Learn-Quelle.
            </p>
            <div class="stack-sm" style="margin-top:12px;">
              <label class="field-label">
                <span>Bereich filtern</span>
                <select id="select-learn-domain" class="select">
                  <option value="">Alle Prüfungsbereiche</option>
                  ${domains.map((d) => `<option value="${escapeHtml(d.name)}" ${ui.learnDomain === d.name ? "selected" : ""}>${escapeHtml(d.name)}</option>`).join("")}
                </select>
              </label>
              <div class="inline-controls">
                <label class="field-label" style="flex:1.3 1 110px;">
                  <span>Reihenfolge</span>
                  <select id="select-learn-order" class="select">
                    <option value="sammlung" ${(ui.learnOrder || "sammlung") === "sammlung" ? "selected" : ""}>Sammlung (1, 2, 3…)</option>
                    <option value="zufall" ${ui.learnOrder === "zufall" ? "selected" : ""}>Zufällig (Random)</option>
                    <option value="ungeuebt" ${ui.learnOrder === "ungeuebt" ? "selected" : ""}>Ungeübte zuerst</option>
                  </select>
                </label>
                <label class="field-label" style="flex:0.7 1 70px;">
                  <span>Anzahl</span>
                  <select id="select-learn-count" class="select">
                    <option value="0" ${!ui.learnCount ? "selected" : ""}>Alle</option>
                    <option value="10" ${ui.learnCount === 10 ? "selected" : ""}>10</option>
                    <option value="20" ${ui.learnCount === 20 ? "selected" : ""}>20</option>
                    <option value="50" ${ui.learnCount === 50 ? "selected" : ""}>50</option>
                    <option value="100" ${ui.learnCount === 100 ? "selected" : ""}>100</option>
                  </select>
                </label>
              </div>
            </div>
          </div>
          <button id="btn-start-learn" class="btn btn-primary" data-action="start-learn" type="button" ${isEmptyPool ? "disabled" : ""}>
            Lernmodus starten
          </button>
        </article>

        <article class="mode-card">
          <div>
            <div class="mode-icon" aria-hidden="true">↺</div>
            <h3>Schwächen-Training</h3>
            <p class="mode-desc">
              Gezielte Wiederholung falscher und teilgelöster Lernziele. Bevorzugt neue Varianten
              derselben Kompetenz statt bloßem Wiedererkennen.
            </p>
            <div style="margin-top:12px;">
              <span class="badge ${weakQuestions.length > 0 ? "badge-warning" : ""}">
                ${weakQuestions.length > 0 ? `${weakQuestions.length} fällige Aufgaben / Varianten` : "Noch keine offenen Schwächen"}
              </span>
            </div>
          </div>
          <button id="btn-start-weakness" class="btn" data-action="start-weakness" type="button" ${weakQuestions.length === 0 ? "disabled" : ""}>
            Schwächen trainieren
          </button>
        </article>

        <article class="mode-card">
          <div>
            <div class="mode-icon" aria-hidden="true">✎</div>
            <h3>Trainer-Stufe</h3>
            <p class="mode-desc">
              Erkläre ein Teilziel in eigenen Worten und prüfe deine Erklärung gegen Kernpunkte.
              Gespeicherte Erklärungen bleiben lokal.
            </p>
            <div style="margin-top:12px;">
              <span class="badge badge-success">${trainerCount} eigene Erklärungen gespeichert</span>
            </div>
          </div>
          <button id="btn-open-trainer" class="btn" data-action="nav" data-view="trainer" type="button" ${isEmptyPool ? "disabled" : ""}>
            Trainer-Stufe öffnen
          </button>
        </article>
      </div>
    </section>

    <div class="grid-2" style="margin-top:20px;">
      <section class="card" aria-label="Prüfungsbereiche und Beherrschung">
        <div class="card-header">
          <div>
            <h2 class="card-title">Prüfungsbereiche und Beherrschung</h2>
            <p class="card-sub">Gewichte aus dem offiziellen Study Guide · Fortschritt ausschließlich aus deinen echten Läufen.</p>
          </div>
        </div>
        ${
          mastery.length === 0
            ? `<p class="muted small">Noch keine Bereiche hinterlegt. Importiere ein Fragenpaket für ${escapeHtml(examCode)}.</p>`
            : mastery
                .map(
                  (d) => `
              <div class="domain-row">
                <div class="domain-head">
                  <span class="domain-name">${escapeHtml(d.name)}</span>
                  <span class="domain-meta">${escapeHtml(d.gewicht)} · Stufe ${d.level}/4 (${d.versuche > 0 ? `${d.quote} %` : "0 Versuche"})</span>
                </div>
                <div class="bar-track" aria-label="${escapeHtml(d.name)} ${d.quote} Prozent">
                  <div class="bar-fill ${d.quote >= 80 ? "success" : d.quote >= 55 ? "warning" : ""}" style="width:${d.versuche > 0 ? Math.max(4, d.quote) : 0}%"></div>
                </div>
                <div class="domain-meta" style="margin-top:4px;">
                  Pool: ${d.fragenImPool} Fragen · Geübt: ${d.geuebteFragen} · ${escapeHtml(MASTERY_LEVELS[d.level].label)}
                </div>
              </div>
            `
                )
                .join("")
        }
      </section>

      <div class="stack-md">
        <section class="card" aria-label="Deine Fehlermuster">
          <div class="card-header">
            <div>
              <h2 class="card-title">Deine Fehlermuster</h2>
              <p class="card-sub">Automatisch erkannt aus deinen bisherigen falschen und teilgelösten Aufgaben.</p>
            </div>
          </div>
          ${
            errorPatterns.length === 0
              ? `<p class="muted small">Noch keine Fehlermuster erfasst. Sobald Aufgaben falsch oder nur teilweise gelöst werden, erscheinen hier deine häufigsten Stolpersteine.</p>`
              : `
                <div class="stack-sm">
                  ${errorPatterns
                    .map(([key, count]) => {
                      const meta = FEHLERMUSTER_META[key] || { label: key, tipp: "" };
                      return `
                        <div class="callout" style="margin-top:0;padding:10px 12px;">
                          <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;">
                            <strong>${escapeHtml(meta.label)}</strong>
                            <span class="badge badge-warning">${n(count)}×</span>
                          </div>
                          ${meta.tipp ? `<div class="small muted" style="margin-top:4px;">${escapeHtml(meta.tipp)}</div>` : ""}
                        </div>
                      `;
                    })
                    .join("")}
                </div>
              `
          }
        </section>

        <section class="card" aria-label="Fragenpool-Status">
          <div class="card-header">
            <div>
              <h2 class="card-title">Fragenpool (${escapeHtml(examCode)})</h2>
              <p class="card-sub">Nur freigegebene, KI-erstellte Aufgaben mit belegter Microsoft-Learn-Quelle.</p>
            </div>
          </div>
          <div class="kpi-grid">
            <div class="kpi-box">
              <div class="kpi-label">Freigegeben aktiv</div>
              <div class="kpi-val">${activeQuestions.length}</div>
            </div>
            <div class="kpi-box">
              <div class="kpi-label">Bereits geübt</div>
              <div class="kpi-val">${seenCount}</div>
            </div>
            <div class="kpi-box">
              <div class="kpi-label">Gemeldet / gesperrt</div>
              <div class="kpi-val">${lockedCount}</div>
            </div>
          </div>
          <div style="margin-top:12px;">
            <button id="btn-home-hermes" class="btn btn-sm" data-action="nav" data-view="hermes" type="button">
              Fragen &amp; Daten öffnen
            </button>
          </div>
        </section>
      </div>
    </div>
  `;
}

function sectionTitle(section, caseStudiesMap, lang) {
  if (section.typ !== "fallstudie") return "Eigenständige Fragen";
  const cs = caseStudiesMap?.get?.(section.fallstudieId);
  return cs ? t(cs.titel, lang) || "Fallstudie" : "Fallstudie";
}

/**
 * Abschnittsleiste wie im Testcenter (#403): Eigenständige Fragen | Fallstudie … | Überprüfen.
 * Erscheint nur, wenn die Sitzung eine Fallstudie enthält.
 */
function renderSectionBar(session, caseStudiesMap, lang) {
  const sections = getSections(session);
  if (!sections.some((s) => s.typ === "fallstudie")) return "";
  const locks = usesSectionLocks(session);
  const info = getSectionInfo(session);
  const items = sections.map((sec, i) => {
    const qs = session.questions.slice(sec.start, sec.end);
    const answered = qs.filter((q) => isQuestionAnswered(session, q)).length;
    const closed = locks && Boolean(session.closedSections?.[sec.key]);
    const active = info && info.sectionIndex === i && !session.reviewMode;
    return `<span class="section-chip ${active ? "active" : ""} ${closed ? "closed" : ""} ${sec.typ === "fallstudie" ? "case" : ""}" title="${closed ? "Abgeschlossen – kein Zurück" : ""}">
        ${closed ? "🔒 " : ""}${escapeHtml(sectionTitle(sec, caseStudiesMap, lang))} <span class="section-count">(${answered}/${qs.length})</span>
      </span>`;
  });
  items.push(`<span class="section-chip review ${session.reviewMode ? "active" : ""}">Überprüfen</span>`);
  return `<nav id="section-bar" class="section-bar" aria-label="Prüfungsabschnitte">${items.join('<span class="section-sep" aria-hidden="true">›</span>')}</nav>`;
}

function renderSessionView(ctx) {
  const { state, session, caseStudiesMap, ui } = ctx;
  const lang = state.language;
  const q = getCurrentQuestion(session);
  if (!q) {
    return `
      <div class="stack-md">
        <section class="card">
          <h1 class="card-title">Keine Frage verfügbar</h1>
          <p class="muted">Diese Sitzung enthält keine anzeigbare Frage.</p>
          <button class="btn btn-primary" data-action="nav" data-view="home" type="button">Zur Startseite</button>
        </section>
      </div>
    `;
  }
  const isSim = session.modus === "simulation";
  const revealedMap = session.revealed || {};
  const flaggedMap = session.flagged || {};
  const isRevealed = !isSim && Boolean(revealedMap[q.id]);
  const evalResult = isRevealed ? revealedMap[q.id] : null;
  const isFlagged = Boolean(flaggedMap[q.id]);

  const timerClass =
    isSim && session.remainingSec <= 120
      ? "critical"
      : isSim && session.remainingSec <= 600
        ? "warn"
        : "";

  const modeTitle =
    session.modus === "simulation"
      ? "Prüfungssimulation"
      : session.modus === "schwaechen"
        ? "Schwächen-Training"
        : "Lernmodus";

  if (session.reviewMode) {
    return renderReviewScreen(ctx, timerClass);
  }

  const cs = q.fallstudieId ? caseStudiesMap.get(q.fallstudieId) : null;
  const canBack = canNavigateTo(session, session.currentIndex - 1);
  const sectionInfo = getSectionInfo(session);
  // Im Prüfungsmodus mit Abschnitten endet jeder Abschnitt mit seiner eigenen Überprüfungsseite (#403)
  const isLast = usesSectionLocks(session)
    ? Boolean(sectionInfo?.istLetzteImAbschnitt)
    : session.currentIndex === session.questions.length - 1;
  const caseProgress =
    sectionInfo && sectionInfo.section.typ === "fallstudie"
      ? `<span id="case-progress" class="badge badge-case">${escapeHtml(sectionTitle(sectionInfo.section, caseStudiesMap, lang))} · Frage ${sectionInfo.position} von ${sectionInfo.anzahl}</span>`
      : "";
  const isSeriesSim = isSim && q.form === "serie";
  const seriesAnswered = isSeriesSim && Boolean(session.answers[q.id]);
  const nextLabel = !isSim && ui.autoRevealOnNext && !isRevealed ? "Auflösen →" : "Weiter →";

  return `
    <div class="session-bar session-bar-stacked">
      <div class="session-bar-row">
        <div class="inline-controls">
          <span class="badge badge-primary">${escapeHtml(session.pruefung)} · ${modeTitle}</span>
          <strong id="session-progress">Frage ${session.currentIndex + 1} von ${session.questions.length}</strong>
          ${caseProgress}
          <span class="badge">${escapeHtml(FORM_META[q.form]?.label || q.form)}</span>
        </div>

        <div class="inline-controls">
          ${
            isSim
              ? `
                <button id="btn-toggle-learn" class="btn btn-sm ${session.learnOpen ? "btn-primary" : ""}" data-action="toggle-learn" type="button">
                  Microsoft Learn (${formatDuration(session.learnDurationSec)})
                </button>
                <span id="exam-timer" class="timer-pill ${timerClass}" aria-live="polite">
                  ⏱ ${formatDuration(session.remainingSec)}
                </span>
              `
              : `
                <label class="inline-toggle" title="Wenn aktiv, löst „Weiter“ eine noch offene Frage zuerst auf; ein weiterer Klick geht zur nächsten Frage.">
                  <input id="chk-auto-reveal-next" type="checkbox" ${ui.autoRevealOnNext ? "checked" : ""}>
                  <span>Weiter = auflösen</span>
                </label>
              `
          }
          <button id="btn-flag-question" class="btn btn-sm ${isFlagged ? "btn-warning" : ""}" data-action="toggle-flag" type="button">
            ${isFlagged ? "⚑ Markiert" : "⚐ Markieren"}
          </button>
          <button id="btn-pause-session" class="btn btn-sm" data-action="pause-session" type="button" title="Fortschritt speichern, Timer pausieren und zur Startseite zurückkehren">
            ⏸ Pausieren
          </button>
        </div>
      </div>

      <div class="session-bar-row-2">
        <div class="session-bar-spacer" aria-hidden="true"></div>
        <div class="inline-controls session-bar-center">
          <select id="select-an-chat-target" class="pill-select" aria-label="Ziel-Chat für Frage an KI" ${ui.anChatSending ? "disabled" : ""}>
            <option value="agy" ${(ui.anChatTarget || "agy") === "agy" ? "selected" : ""}>Antigravity (AGY)</option>
            <option value="claude" ${ui.anChatTarget === "claude" ? "selected" : ""}>Claude</option>
            <option value="codex" ${ui.anChatTarget === "codex" ? "selected" : ""}>Codex</option>
            <option value="hermes" ${ui.anChatTarget === "hermes" ? "selected" : ""}>Hermes</option>
          </select>
          <button id="btn-send-an-chat" class="btn btn-sm btn-primary" data-action="send-an-chat" type="button" ${ui.anChatSending ? "disabled" : ""} title="Aktuelle Frage spoilerfrei an den gebundenen Weiterbildungs-Chat senden">
            ${ui.anChatSending ? "Sende…" : "Frage an KI"}
          </button>
        </div>
        <div class="inline-controls session-bar-right">
          <button id="btn-prev-top" class="btn btn-sm" data-action="prev-question" type="button" ${!canBack ? "disabled" : ""} title="Vorherige Frage">
            ← Zurück
          </button>
          ${
            isSeriesSim
              ? `
                <button id="btn-next-top" class="btn btn-sm btn-primary" data-action="series-confirm" type="button" ${!seriesAnswered ? "disabled" : ""}>
                  ${isLast ? "Bestätigen" : "Bestätigen →"}
                </button>
              `
              : isLast
                ? `
                  <button id="btn-next-top" class="btn btn-sm btn-primary" data-action="${isSim ? "open-review" : "finish-session"}" type="button">
                    ${isSim ? "Übersicht →" : "Auswerten →"}
                  </button>
                `
                : `
                  <button id="btn-next-top" class="btn btn-sm btn-primary" data-action="next-question" type="button" title="${!isSim && ui.autoRevealOnNext && !isRevealed ? "Erst auflösen, beim nächsten Klick weiter" : "Nächste Frage"}">
                    ${nextLabel}
                  </button>
                `
          }
        </div>
      </div>
    </div>

    ${renderSectionBar(session, caseStudiesMap, lang)}

    ${
      ui.anChatStatus && (!ui.anChatStatus.questionId || ui.anChatStatus.questionId === q.id)
        ? `
          <div id="an-chat-status" class="callout ${ui.anChatStatus.ok ? "callout-success" : ui.anChatStatus.status === "nicht_bestaetigt" || ui.anChatStatus.status === "gesperrt" ? "callout-warning" : "callout-danger"}" role="status" style="margin-top:0;margin-bottom:12px;display:flex;justify-content:space-between;align-items:center;gap:12px;">
            <div><strong>Frage an KI (${escapeHtml(ui.anChatStatus.status || "Status")}):</strong> ${escapeHtml(ui.anChatStatus.text || "")}</div>
            <button class="btn btn-sm" data-action="dismiss-an-chat-status" type="button">Schließen</button>
          </div>
        `
        : ""
    }

    ${
      isSim
        ? `<div class="small muted" style="margin-bottom:10px;">Keine Auflösung bis zum Prüfungsabschluss · Zeit für Microsoft Learn läuft mit.</div>`
        : ""
    }

    ${
      isSeriesSim
        ? `
          <div class="callout callout-warning" style="margin-top:0;margin-bottom:14px;">
            <strong>Ja/Nein-Serie (${escapeHtml(q.seriePosition || 1)} von ${escapeHtml(q.serieGesamt || "?")}):</strong>
            Nach „Bestätigen &amp; Weiter“ können Sie im Prüfungsmodus nicht mehr zu dieser Frage zurückkehren.
          </div>
        `
        : ""
    }

    <div class="session-layout ${session.learnOpen ? "with-learn" : ""}">
      <article class="card">
        ${cs ? renderCaseStudyPanel(cs, session, lang) : ""}

        <div class="question-stem">${renderFormattedStem(
          t(q.text, lang),
          isRevealed ? q.signalwoerter?.[lang] || q.signalwoerter?.de || [] : []
        )}</div>

        ${renderQuestionImages(q.bilder)}

        <div class="question-ask">${escapeHtml(t(q.frage, lang))}</div>
        ${q.hinweis ? `<div class="small muted">${escapeHtml(t(q.hinweis, lang))}</div>` : ""}

        ${renderQuestionInput(q, session, lang, isRevealed, evalResult, ui)}

        ${isSim ? "" : renderLoesungswegPanel(q, ui, isRevealed)}

        ${isRevealed ? renderResolutionPanel(q, evalResult, lang, ui) : ""}

        <div class="session-actions">
          <div class="inline-controls">
            ${
              !isSim
                ? `
                  <button id="btn-reveal" class="btn btn-primary" data-action="reveal" type="button" ${isRevealed ? "disabled" : ""}>
                    Auflösen
                  </button>
                  <button id="btn-retry-question" class="btn" data-action="retry-question" type="button" ${!isRevealed ? "disabled" : ""}>
                    Neu versuchen
                  </button>
                `
                : `
                  <button id="btn-open-review" class="btn" data-action="open-review" type="button">
                    Überprüfen (${usesSectionLocks(session) && sectionInfo ? sectionInfo.anzahl : session.questions.length})
                  </button>
                `
            }
          </div>

          <div class="inline-controls">
            <button id="btn-prev" class="btn" data-action="prev-question" type="button" ${!canBack ? "disabled" : ""}>
              Zurück
            </button>
            ${
              isSeriesSim
                ? `
                  <button id="btn-series-confirm" class="btn btn-primary" data-action="series-confirm" type="button" ${!seriesAnswered ? "disabled" : ""}>
                    ${isLast ? "Bestätigen & Zur Übersicht" : "Bestätigen & Weiter (kein Zurück)"}
                  </button>
                `
                : isLast
                  ? `
                    <button id="btn-finish-session" class="btn btn-primary" data-action="${isSim ? "open-review" : "finish-session"}" type="button">
                      ${isSim ? "Zur Überprüfungsseite" : "Lauf abschließen & auswerten"}
                    </button>
                  `
                  : `
                    <button id="btn-next" class="btn btn-primary" data-action="next-question" type="button">
                      ${nextLabel}
                    </button>
                  `
            }
          </div>
        </div>
      </article>

      ${session.learnOpen ? renderLearnDrawer(q, session) : ""}
    </div>
  `;
}

function renderCaseStudyPanel(cs, session, lang) {
  const tab = session.activeCaseTab || "uebersicht";
  const body =
    tab === "umgebung"
      ? t(cs.umgebung, lang)
      : tab === "anforderungen"
        ? t(cs.anforderungen, lang)
        : t(cs.uebersicht, lang);

  return `
    <section class="case-panel" aria-label="Fallstudien-Informationen">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
        <strong>${escapeHtml(t(cs.titel, lang))}</strong>
        <span class="badge">Fallstudien-Zeit: ${formatDuration(session.caseStudyDurationSec)}</span>
      </div>
      <div class="case-tabs" role="tablist">
        <button class="case-tab ${tab === "uebersicht" ? "active" : ""}" data-action="case-tab" data-tab="uebersicht" type="button">Übersicht</button>
        <button class="case-tab ${tab === "umgebung" ? "active" : ""}" data-action="case-tab" data-tab="umgebung" type="button">Bestehende Umgebung</button>
        <button class="case-tab ${tab === "anforderungen" ? "active" : ""}" data-action="case-tab" data-tab="anforderungen" type="button">Anforderungen</button>
      </div>
      <div class="case-body">${renderFormattedStem(body, [], false)}</div>
    </section>
  `;
}

function renderLearnDrawer(q, session) {
  const searchQuery = encodeURIComponent(`Azure AI ${q.teilziel}`);
  const learnSearchUrl = `https://learn.microsoft.com/en-us/search/?terms=${searchQuery}`;
  return `
    <aside class="learn-panel" aria-label="Microsoft Learn Nachschlage-Panel">
      <div class="card-header" style="margin-bottom:8px;">
        <div>
          <h3 style="font-size:16px;">Microsoft Learn (Prüfungszugang)</h3>
          <p class="small muted">Zeit in Learn wird gemessen: <strong>${formatDuration(session.learnDurationSec)}</strong></p>
        </div>
        <button class="btn btn-sm" data-action="toggle-learn" type="button">Schließen</button>
      </div>
      <p class="small muted">
        Wie in der echten Prüfung darfst du in Microsoft Learn nachschlagen — die Prüfungszeit läuft dabei weiter
        und die genutzte Learn-Zeit wird in der Auswertung separat angezeigt.
      </p>
      <div class="stack-sm" style="margin-top:10px;">
        <a class="btn btn-primary btn-sm" href="${learnSearchUrl}" target="_blank" rel="noopener noreferrer">
          Suche in Microsoft Learn öffnen ↗
        </a>
        <a class="btn btn-sm" href="https://learn.microsoft.com/en-us/azure/ai-foundry/" target="_blank" rel="noopener noreferrer">
          Azure AI Foundry Doku ↗
        </a>
        <a class="btn btn-sm" href="https://learn.microsoft.com/en-us/azure/ai-services/" target="_blank" rel="noopener noreferrer">
          Azure AI Services Übersicht ↗
        </a>
      </div>
    </aside>
  `;
}

function renderQuestionInput(q, session, lang, isRevealed, evalResult, ui) {
  const ans = session.answers[q.id];
  const disabled = session.finished || isRevealed;

  if (q.form === "einzel" || q.form === "serie" || (q.form === "fallstudie" && q.optionen.filter((o) => o.richtig).length === 1)) {
    return `
      <div class="option-list" role="radiogroup" aria-label="Antwortoptionen">
        ${q.optionen
          .map((opt) => {
            const selected = ans === opt.key;
            let cls = selected ? "selected" : "";
            if (isRevealed) {
              if (opt.richtig) cls = "correct";
              else if (selected && !opt.richtig) cls = "wrong";
            }
            return `
              <button
                id="opt-${escapeHtml(q.id)}-${escapeHtml(opt.key)}"
                class="option-item ${cls}"
                data-action="choose-single"
                data-key="${escapeHtml(opt.key)}"
                type="button"
                ${disabled ? "disabled" : ""}
              >
                <span class="option-key">${escapeHtml(opt.key)}</span>
                <span class="option-body">
                  <span>${escapeHtml(opt[lang] || opt.de)}</span>
                  ${
                    isRevealed
                      ? `<div class="option-explain"><strong>${opt.richtig ? "✓ Korrekt:" : "✗ Köder:"}</strong> ${escapeHtml(t(opt.erklaerung, lang))}</div>`
                      : ""
                  }
                </span>
              </button>
            `;
          })
          .join("")}
      </div>
    `;
  }

  if (q.form === "mehrfach" || q.form === "fallstudie") {
    const selectedArr = Array.isArray(ans) ? ans : [];
    const targetCount = Number.isInteger(q.auswahlAnzahl)
      ? q.auswahlAnzahl
      : q.optionen.filter((o) => o.richtig).length;
    return `
      <div class="small muted" style="margin-top:6px;">
        <strong>${escapeHtml(selectedArr.length)} von ${escapeHtml(targetCount)} gewählt</strong> · Jede richtige Auswahl zählt; falsche Zusatzauswahl mindert die Punktzahl.
      </div>
      <div class="option-list" role="group" aria-label="Mehrfachauswahl">
        ${q.optionen
          .map((opt) => {
            const selected = selectedArr.includes(opt.key);
            let cls = selected ? "selected" : "";
            if (isRevealed) {
              if (opt.richtig) cls = "correct";
              else if (selected && !opt.richtig) cls = "wrong";
            }
            return `
              <button
                id="opt-${escapeHtml(q.id)}-${escapeHtml(opt.key)}"
                class="option-item ${cls}"
                data-action="toggle-multi"
                data-key="${escapeHtml(opt.key)}"
                type="button"
                ${disabled ? "disabled" : ""}
              >
                <span class="option-key">${selected ? "☑" : "☐"}</span>
                <span class="option-body">
                  <span><strong>${escapeHtml(opt.key)}.</strong> ${escapeHtml(opt[lang] || opt.de)}</span>
                  ${
                    isRevealed
                      ? `<div class="option-explain"><strong>${opt.richtig ? "✓ Gehört zur Lösung:" : "✗ Köder:"}</strong> ${escapeHtml(t(opt.erklaerung, lang))}</div>`
                      : ""
                  }
                </span>
              </button>
            `;
          })
          .join("")}
      </div>
    `;
  }

  if (q.form === "raster") {
    const map = ans && typeof ans === "object" ? ans : {};
    return `
      <div class="raster-list">
        ${q.aussagen
          .map((a) => {
            const val = map[a.id];
            const rowEval = evalResult?.details?.zeilen?.find((z) => z.id === a.id);
            return `
              <div class="raster-row" style="${isRevealed ? `border-color:${rowEval?.ok ? "var(--success)" : "var(--danger)"};` : ""}">
                <div class="raster-top">
                  <div class="raster-text">${escapeHtml(a[lang] || a.de)}</div>
                  <div class="yn-group" role="group" aria-label="Ja oder Nein">
                    <button
                      id="raster-${escapeHtml(a.id)}-yes"
                      class="yn-btn ${val === true ? "selected" : ""}"
                      data-action="choose-raster"
                      data-stmt="${escapeHtml(a.id)}"
                      data-val="true"
                      type="button"
                      ${disabled ? "disabled" : ""}
                    >Ja</button>
                    <button
                      id="raster-${escapeHtml(a.id)}-no"
                      class="yn-btn ${val === false ? "selected" : ""}"
                      data-action="choose-raster"
                      data-stmt="${escapeHtml(a.id)}"
                      data-val="false"
                      type="button"
                      ${disabled ? "disabled" : ""}
                    >Nein</button>
                  </div>
                </div>
                ${
                  isRevealed
                    ? (() => {
                        const rowExpl = t(a.erklaerung, lang);
                        const showExpl = !isDuplicateOfGlobalExplanation(rowExpl, q.erklaerungText);
                        return `<div class="small muted"><strong>${rowEval?.ok ? "✓ Richtig" : `✗ Falsch (Korrekt: ${a.richtig ? "Ja" : "Nein"})`}</strong>${showExpl ? `: ${escapeHtml(rowExpl)}` : ""}</div>`;
                      })()
                    : ""
                }
              </div>
            `;
          })
          .join("")}
      </div>
    `;
  }

  if (q.form === "dropdown") {
    const map = ans && typeof ans === "object" ? ans : {};
    let renderedCode = escapeHtml(q.codeVorlage);
    q.luecken.forEach((l, idx) => {
      const selected = map[l.id] || "";
      const gapEval = evalResult?.details?.luecken?.find((g) => g.id === l.id);
      const cls = isRevealed ? (gapEval?.ok ? "ok" : "bad") : "";
      const selectHtml = `
        <select
          id="gap-${escapeHtml(l.id)}"
          class="code-select ${cls}"
          data-action="choose-gap"
          data-gap="${escapeHtml(l.id)}"
          aria-label="${escapeHtml(t(l.label, lang))}"
          ${disabled ? "disabled" : ""}
        >
          <option value="">-- wählen --</option>
          ${l.optionen
            .map(
              (o) => `<option value="${escapeHtml(o)}" ${selected === o ? "selected" : ""}>${escapeHtml(o)}</option>`
            )
            .join("")}
        </select>
      `;
      renderedCode = renderedCode.replaceAll(`{{${idx}}}`, selectHtml);
    });

    return `
      <div class="code-box">${renderedCode}</div>
      ${
        isRevealed
          ? `
            <div class="stack-sm" style="margin-top:12px;">
              ${q.luecken
                .map((l) => {
                  const gapEval = evalResult?.details?.luecken?.find((g) => g.id === l.id);
                  const gapExpl = t(l.erklaerung, lang);
                  const showGapExpl = !isDuplicateOfGlobalExplanation(gapExpl, q.erklaerungText);
                  const labelText = cleanFieldLabel(t(l.label, lang));
                  return `
                    <div class="callout ${gapEval?.ok ? "callout-success" : "callout-danger"}" style="margin-top:0;padding:8px 12px;">
                      <strong>${escapeHtml(labelText)}:</strong>
                      Korrekt: <code>${escapeHtml(l.richtig)}</code>
                      ${gapEval?.ok ? " (✓ richtig)" : ` (deine Wahl: ${escapeHtml(gapEval?.gewaehlt || "leer")})`}
                      ${showGapExpl ? `<div class="small" style="margin-top:4px;">${escapeHtml(gapExpl)}</div>` : ""}
                    </div>
                  `;
                })
                .join("")}
            </div>
          `
          : ""
      }
    `;
  }

  if (q.form === "zuordnung") {
    const map = ans && typeof ans === "object" ? ans : {};
    const pickedSourceId = ui.pickedSourceId || null;
    const sourceById = new Map(q.zuordnungQuellen.map((s) => [s.id, s]));

    return `
      <p class="small muted" style="margin-top:6px;">
        Am PC ziehen oder am Smartphone einfach links einen Dienst antippen und danach rechts auf das passende Ziel tippen.
      </p>
      <div class="match-grid">
        <div class="stack-sm" aria-label="Verfügbare Quellen">
          <div class="small" style="font-weight:700;">1. Dienst / Option wählen</div>
          ${q.zuordnungQuellen
            .map(
              (s) => `
              <button
                id="match-src-${escapeHtml(s.id)}"
                class="match-source ${pickedSourceId === s.id ? "picked" : ""}"
                draggable="${!disabled}"
                data-action="pick-match-source"
                data-source-id="${escapeHtml(s.id)}"
                type="button"
                ${disabled ? "disabled" : ""}
              >
                ${escapeHtml(s[lang] || s.de)}
              </button>
            `
            )
            .join("")}
        </div>

        <div class="stack-sm" aria-label="Ziele für die Zuordnung">
          <div class="small" style="font-weight:700;">2. Ziel-Anforderung zuordnen</div>
          ${q.zuordnungZiele
            .map((z) => {
              const assignedId = map[z.id];
              const assigned = assignedId ? sourceById.get(assignedId) : null;
              const zEval = evalResult?.details?.ziele?.find((item) => item.zielId === z.id);
              const correctSrc = sourceById.get(z.richtigQuelleId);
              return `
                <div
                  class="match-target ${pickedSourceId && !disabled ? "ready-drop" : ""}"
                  data-drop-target="${escapeHtml(z.id)}"
                  style="${isRevealed ? `border-style:solid;border-color:${zEval?.ok ? "var(--success)" : "var(--danger)"};` : ""}"
                >
                  <div class="small" style="font-weight:600;">${escapeHtml(z[lang] || z.de)}</div>
                  <button
                    id="match-tgt-${escapeHtml(z.id)}"
                    class="match-slot-btn"
                    data-action="assign-match-target"
                    data-target-id="${escapeHtml(z.id)}"
                    type="button"
                    ${disabled ? "disabled" : ""}
                  >
                    <span>${assigned ? escapeHtml(assigned[lang] || assigned.de) : "Hier antippen oder ablegen …"}</span>
                    ${assigned && !disabled ? '<span class="small muted">Ändern</span>' : ""}
                  </button>
                  ${
                    isRevealed
                      ? (() => {
                          const zExpl = t(z.erklaerung, lang);
                          const showZExpl = !isDuplicateOfGlobalExplanation(zExpl, q.erklaerungText);
                          return `<div class="small muted"><strong>${zEval?.ok ? "✓ Richtig" : `✗ Korrekt: ${escapeHtml(correctSrc ? correctSrc[lang] || correctSrc.de : z.richtigQuelleId)}`}</strong>${showZExpl ? ` — ${escapeHtml(zExpl)}` : ""}</div>`;
                        })()
                      : ""
                  }
                </div>
              `;
            })
            .join("")}
        </div>
      </div>
    `;
  }

  if (q.form === "reihenfolge") {
    const orderIds = Array.isArray(ans) && ans.length === q.schritte.length
      ? ans
      : (session.orderLayouts || {})[q.id] || q.schritte.map((s) => s.id);
    const stepById = new Map(q.schritte.map((s) => [s.id, s]));

    return `
      <p class="small muted" style="margin-top:6px;">
        Nutze ↑ / ↓ (oder Drag &amp; Drop), um die Schritte in die korrekte Reihenfolge zu bringen.
      </p>
      <div class="order-list">
        ${orderIds
          .map((sid, idx) => {
            const step = stepById.get(sid);
            const posEval = evalResult?.details?.positionen?.[idx];
            const cls = isRevealed ? (posEval?.ok ? "ok" : "bad") : "";
            return `
              <div class="order-item ${cls}" draggable="${!disabled}" data-order-index="${idx}">
                <span class="order-num">${idx + 1}</span>
                <div class="order-text">${escapeHtml(step ? step[lang] || step.de : sid)}</div>
                <div class="order-controls">
                  <button
                    id="order-up-${idx}"
                    class="btn btn-sm"
                    data-action="order-move"
                    data-index="${idx}"
                    data-dir="-1"
                    type="button"
                    aria-label="Schritt ${idx + 1} nach oben"
                    ${disabled || idx === 0 ? "disabled" : ""}
                  >↑</button>
                  <button
                    id="order-down-${idx}"
                    class="btn btn-sm"
                    data-action="order-move"
                    data-index="${idx}"
                    data-dir="1"
                    type="button"
                    aria-label="Schritt ${idx + 1} nach unten"
                    ${disabled || idx === orderIds.length - 1 ? "disabled" : ""}
                  >↓</button>
                </div>
              </div>
            `;
          })
          .join("")}
      </div>
      ${
        isRevealed
          ? `
            <div class="callout ${evalResult.vollstaendigRichtig ? "callout-success" : "callout-warning"}" style="margin-top:12px;">
              <strong>Soll-Reihenfolge &amp; Begründung:</strong>
              ${
                evalResult.details.kipppunktIndex >= 0
                  ? `<div class="small" style="margin:4px 0 8px;"><strong>Kipppunkt:</strong> Deine Reihenfolge weicht ab <strong>Schritt ${evalResult.details.kipppunktIndex + 1}</strong> ab.</div>`
                  : ""
              }
              <ol class="small" style="margin:6px 0 0;padding-left:18px;">
                ${q.schritte
                  .map(
                    (s) =>
                      `<li style="margin-bottom:5px;"><strong>${escapeHtml(s[lang] || s.de)}</strong> — ${escapeHtml(t(s.erklaerung, lang))}</li>`
                  )
                  .join("")}
              </ol>
            </div>
          `
          : ""
      }
    `;
  }

  if (q.form === "selbsttest") {
    const val = typeof ans === "string" ? ans : null;
    return `
      <div class="callout" style="margin-top:12px;">
        <p class="small" style="margin:0;">
          <strong>Selbstprüfung (${escapeHtml((q.originalInteraction || "hotspot").toUpperCase())}):</strong>
          Löse die Aufgabe zunächst gedanklich oder auf Papier und klicke dann auf <strong>Auflösen</strong>, um das Lösungsbild und die Erklärung einzublenden.
        </p>
        ${
          isRevealed
            ? `
              <div class="inline-controls" style="margin-top:12px;">
                <button id="btn-self-knew" class="btn btn-sm ${val === "gewusst" ? "btn-primary" : ""}" data-action="self-rate" data-val="gewusst" type="button">
                  ✓ Gewusst
                </button>
                <button id="btn-self-missed" class="btn btn-sm ${val === "nicht_gewusst" ? "btn-warning" : ""}" data-action="self-rate" data-val="nicht_gewusst" type="button">
                  ✗ Nicht gewusst (in Wiederholung)
                </button>
              </div>
            `
            : ""
        }
      </div>
    `;
  }

  return "";
}

function renderSavedSessionBanner(profileState) {
  const saved = profileState?.activeSession;
  if (!saved || !Array.isArray(saved.questionIds) || saved.questionIds.length === 0) return "";
  const modeLabel =
    saved.modus === "simulation"
      ? "Prüfungssimulation"
      : saved.modus === "schwaechen"
        ? "Schwächen-Training"
        : "Lernmodus";
  const answeredCount = Object.keys(saved.answers || {}).length;
  return `
    <section id="saved-session-banner" class="callout callout-primary" style="margin-top:16px;display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap;" aria-label="Gespeicherte laufende Sitzung">
      <div>
        <strong>Pausierte Sitzung vorhanden: ${modeLabel} (${escapeHtml(saved.pruefung)})</strong>
        <div class="small" style="margin-top:4px;">
          Frage ${n(saved.currentIndex) + 1} von ${n(saved.questionIds.length)} ·
          ${answeredCount} beantwortet
          ${typeof saved.remainingSec === "number" ? ` · Restzeit: ${formatDuration(saved.remainingSec)}` : ""}
        </div>
      </div>
      <div class="inline-controls">
        <button id="btn-resume-session" class="btn btn-primary btn-sm" data-action="resume-session" type="button">
          ▶ Sitzung fortsetzen
        </button>
        <button id="btn-discard-session" class="btn btn-sm" data-action="discard-session" type="button">
          Verwerfen
        </button>
      </div>
    </section>
  `;
}

function renderPortfolioBar(ctx) {
  const packs = Array.isArray(ctx.availablePacks) ? ctx.availablePacks : [];
  if (packs.length === 0) return "";
  return `
    <section class="card" style="margin-top:16px;" aria-label="Fragenportfolio auswählen">
      <div class="card-header" style="margin-bottom:6px;">
        <div>
          <h2 class="card-title" style="font-size:16px;">Aktives Fragenportfolio (${escapeHtml(ctx.state.activeExam)})</h2>
          <p class="card-sub">Wähle aus, welche Fragenpakete im Lernmodus und in der Simulation aktiv sind.</p>
        </div>
        <button class="btn btn-sm" data-action="nav" data-view="hermes" type="button">Pakete importieren / löschen</button>
      </div>
      <div class="portfolio-list">
        ${packs
          .map(
            (p) => `
            <button
              id="btn-portfolio-${escapeHtml(p.paketId)}"
              class="portfolio-chip ${p.aktiv ? "active" : ""}"
              data-action="toggle-portfolio-pack"
              data-pack-id="${escapeHtml(p.paketId)}"
              type="button"
              aria-pressed="${p.aktiv ? "true" : "false"}"
            >
              <span>${p.aktiv ? "☑" : "☐"}</span>
              <span>${escapeHtml(p.titel)}</span>
              <span class="badge">${n(p.anzahlFragen)} Fragen</span>
            </button>
          `
          )
          .join("")}
      </div>
    </section>
  `;
}

function renderQuestionImages(bilder) {
  if (!Array.isArray(bilder) || bilder.length === 0) return "";
  const valid = bilder.map((u) => safeAssetUrl(u)).filter(Boolean);
  if (valid.length === 0) return "";
  return `
    <div class="question-images">
      ${valid
        .map(
          (src, idx) =>
            `<img class="question-img" src="${escapeHtml(src)}" alt="Aufgaben-Abbildung ${idx + 1}" loading="lazy">`
        )
        .join("")}
    </div>
  `;
}

const ZIEL_NAMEN = { agy: "Antigravity", claude: "Claude", codex: "Codex", hermes: "Hermes" };

function formatUhrzeit(iso) {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
}

function renderBewertungEintrag(e) {
  if (e.status !== "bewertet" || !e.bewertung) {
    return `
      <div class="callout loesungsweg-offen" style="margin-top:8px;">
        ⏳ Wartet auf die Bewertung von ${escapeHtml(ZIEL_NAMEN[e.ziel] || e.ziel)} (eingereicht ${escapeHtml(formatUhrzeit(e.erstelltAm))}).
        <details style="margin-top:6px;"><summary class="small">Deine Erklärung</summary><div class="small" style="white-space:pre-wrap;">${escapeHtml(e.begruendung)}</div></details>
      </div>`;
  }
  const b = e.bewertung;
  const klasse = b.urteil === "richtig" ? "callout-success" : b.urteil === "teilweise" ? "callout-warning" : "callout-danger";
  const urteilText = b.urteil === "richtig" ? "✓ Richtig erklärt" : b.urteil === "teilweise" ? "◐ Teilweise richtig" : "✗ Fehler in der Erklärung";
  return `
    <div class="callout ${klasse} loesungsweg-bewertung" style="margin-top:8px;">
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
        <strong>${urteilText}</strong>
        <span class="badge">Tiefe ${escapeHtml(b.tiefe)}/4 · ${escapeHtml(tiefeLabel(b.tiefe))}</span>
        <span class="badge">${escapeHtml(b.thema)}</span>
        <span class="small muted">${escapeHtml(ZIEL_NAMEN[e.ziel] || e.ziel)} · ${escapeHtml(formatUhrzeit(b.bewertetAm))}</span>
      </div>
      <div class="small" style="white-space:pre-wrap;margin-top:6px;">${escapeHtml(b.feedback)}</div>
      ${
        b.luecken && b.luecken.length
          ? `<div class="small" style="margin-top:6px;"><strong>Nacharbeiten:</strong><ul style="margin:4px 0 0 18px;">${b.luecken.map((l) => `<li>${escapeHtml(l)}</li>`).join("")}</ul></div>`
          : ""
      }
      <details style="margin-top:6px;"><summary class="small">Deine Erklärung</summary><div class="small" style="white-space:pre-wrap;">${escapeHtml(e.begruendung)}</div></details>
    </div>`;
}

function renderLoesungswegPanel(q, ui, isRevealed) {
  const eintraege = (ui.bewertungen || [])
    .filter((e) => e.questionId === q.id)
    .sort((a, b) => String(b.erstelltAm).localeCompare(String(a.erstelltAm)));
  const zielName = ZIEL_NAMEN[ui.anChatTarget] || "Antigravity";
  const sperre = ui.loesungswegSending || ui.anChatSending;

  if (isRevealed) {
    // #83: nach dem Auflösen die neueste Erklärung offen, frühere Versuche eingeklappt.
    if (eintraege.length === 0) return "";
    const [neueste, ...fruehere] = eintraege;
    return `
    <section id="loesungsweg-panel" class="card loesungsweg-panel" aria-label="Bewertung deines Lösungswegs" style="margin-top:14px;padding:14px;">
      <h3 style="font-size:15px;margin:0 0 4px;">Dein Lösungsweg</h3>
      ${renderBewertungEintrag(neueste)}
      ${
        fruehere.length
          ? `<details id="loesungsweg-frueher" style="margin-top:8px;"><summary class="small">Frühere Erklärungen (${fruehere.length})</summary>${fruehere
              .slice(0, 5)
              .map(renderBewertungEintrag)
              .join("")}</details>`
          : ""
      }
    </section>`;
  }

  // Offene Frage: frühere Erklärungen bleiben verborgen, bis aufgelöst ist (Neu versuchen = frischer Versuch).
  const entwurf = (ui.loesungsweg || {})[q.id] || "";
  return `
    <section id="loesungsweg-panel" class="card loesungsweg-panel" aria-label="Lösungsweg erklären" style="margin-top:14px;padding:14px;">
      <h3 style="font-size:15px;margin:0 0 4px;">Dein Lösungsweg</h3>
      <p class="small muted" style="margin:0 0 8px;">
        Erkläre, welche Antwort du nimmst und warum die anderen nicht passen. Tippen oder mit typeFREE diktieren.
        Beim Einreichen wird die genannte Antwort angekreuzt, die Frage aufgelöst und die oben gewählte KI bewertet Richtigkeit und Wissenstiefe.
      </p>
      <textarea id="input-loesungsweg" class="input" data-qid="${escapeHtml(q.id)}" rows="4" maxlength="4000" style="width:100%;resize:vertical;" placeholder="Antwort B – Signalwort … deshalb … Option C scheidet aus, weil …" ${sperre ? "disabled" : ""}>${escapeHtml(entwurf)}</textarea>
      <div id="loesungsweg-erkannt" class="small muted" style="margin-top:4px;min-height:1.2em;" aria-live="polite">${escapeHtml(erkennungsHinweis(q, entwurf))}</div>
      <div class="inline-controls" style="margin-top:8px;">
        <button id="btn-submit-loesungsweg" class="btn btn-primary btn-sm" data-action="submit-loesungsweg" type="button" ${sperre ? "disabled" : ""}>
          ${ui.loesungswegSending ? "Sende…" : `Einreichen &amp; auflösen → ${escapeHtml(zielName)}`}
        </button>
      </div>
    </section>
  `;
}

function renderErklaerBilanz(ui, examCode) {
  const bilanz = summarizeBewertungen(ui.bewertungen || [], examCode);
  if (bilanz.anzahl === 0) {
    return `
      <section class="card" id="erklaer-bilanz">
        <h2 class="card-title">Erklär-Bilanz (${escapeHtml(examCode)})</h2>
        <p class="muted small">Noch keine bewerteten Lösungswege. Erkläre im Lernmodus unter einer Frage deinen Lösungsweg und reiche ihn ein.</p>
      </section>`;
  }
  return `
    <section class="card" id="erklaer-bilanz">
      <h2 class="card-title">Erklär-Bilanz (${escapeHtml(examCode)})</h2>
      <p class="card-sub">${bilanz.anzahl} Fragen mit bewertetem Lösungsweg (je Frage zählt die neueste Bewertung). Schwächste Themen zuerst. Die Themen sind eine eigene Gruppierung, keine offizielle Microsoft-Gliederung.</p>
      ${bilanz.themen
        .map(
          (t) => `
          <div class="domain-row">
            <div class="domain-head">
              <span class="domain-name">${escapeHtml(t.thema)}</span>
              <span class="domain-meta">${t.richtig} ✓ · ${t.teilweise} ◐ · ${t.falsch} ✗ · Ø Tiefe ${escapeHtml(t.tiefeSchnitt)}/4</span>
            </div>
            <div class="bar-track">
              <div class="bar-fill ${t.quote >= 80 ? "success" : t.quote >= 60 ? "warning" : "danger"}" style="width:${t.quote}%"></div>
            </div>
          </div>`
        )
        .join("")}
      ${
        bilanz.nacharbeiten.length
          ? `<h3 style="font-size:15px;margin:14px 0 6px;">Gezielt nacharbeiten</h3>
             <ul class="small" style="margin:0 0 0 18px;">
               ${bilanz.nacharbeiten
                 .map((n) => `<li><code>${escapeHtml(n.questionId)}</code> · ${escapeHtml(n.thema)} · ${escapeHtml(n.urteil)}, Tiefe ${escapeHtml(n.tiefe)}/4${n.luecken.length ? ` – ${escapeHtml(n.luecken.join("; "))}` : ""}</li>`)
                 .join("")}
             </ul>`
          : ""
      }
    </section>`;
}

function renderResolutionPanel(q, evalResult, lang, ui) {
  const verdictClass =
    evalResult.status === "richtig"
      ? "callout-success"
      : evalResult.status === "teilweise"
        ? "callout-warning"
        : "callout-danger";

  const verdictLabel =
    evalResult.status === "richtig"
      ? "Vollständig richtig"
      : evalResult.status === "teilweise"
        ? "Teil-Treffer — nicht vollständig gelöst"
        : "Falsch / offen";

  return `
    <section id="resolution-panel" class="stack-sm" style="margin-top:16px;" aria-label="Auflösung und Begründung">
      <div class="callout ${verdictClass}">
        <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;align-items:center;">
          <strong>${verdictLabel}</strong>
          <span class="badge">${evalResult.erreichtePunkte} / ${evalResult.maxPunkte} Punkte</span>
        </div>
        <div class="small" style="margin-top:4px;">${escapeHtml(evalResult.zusammenfassung)}</div>
      </div>

      ${
        Array.isArray(q.konfliktAntworten) && q.konfliktAntworten.length > 0
          ? `
            <div class="callout callout-warning">
              <strong>Strittige Lösung:</strong> Quellen nennen unterschiedliche Antworten (${escapeHtml(q.konfliktAntworten.join(" / "))}). Bitte über KI-Agent oder Microsoft Learn gegenprüfen.
            </div>
          `
          : ""
      }

      ${
        safeAssetUrl(q.loesungBild)
          ? `
            <div class="callout">
              <strong>Lösungs-Abbildung:</strong>
              <div class="question-images" style="margin-bottom:0;">
                <img class="question-img" src="${escapeHtml(safeAssetUrl(q.loesungBild))}" alt="Lösungs-Abbildung" loading="lazy">
              </div>
            </div>
          `
          : ""
      }

      ${
        Array.isArray(q.loesungBlanks) && q.loesungBlanks.length > 0
          ? `
            <div class="callout">
              <strong>Lückentext-Antworten (in Reihenfolge):</strong>
              <ol class="small" style="margin:6px 0 0;padding-left:18px;">
                ${q.loesungBlanks.map((b) => `<li><code>${escapeHtml(b)}</code></li>`).join("")}
              </ol>
            </div>
          `
          : ""
      }

      ${
        q.erklaerungText
          ? `
            <div class="callout">
              <strong>Erklärung${q.loesungQuelle && q.loesungQuelle !== "verified" ? ` (${escapeHtml(q.loesungQuelle === "community" ? "Community-Mehrheit" : q.loesungQuelle)})` : ""}:</strong>
              <div class="small" style="margin-top:6px;">${renderStructuredExplanation(q.erklaerungText)}</div>
            </div>
          `
          : ""
      }

      ${
        Array.isArray(q.comments) && q.comments.length > 0
          ? `
            <details class="callout">
              <summary style="cursor:pointer;font-weight:600;">Community-Hinweise anzeigen (${q.comments.length})</summary>
              <div class="stack-sm" style="margin-top:10px;">
                ${q.comments
                  .map(
                    (c) => `
                    <div class="small" style="padding-top:6px;border-top:1px solid var(--border);">
                      <strong>${escapeHtml(c.user || "Community")}</strong>${c.answer ? ` · Antwort: <code>${escapeHtml(c.answer)}</code>` : ""}${n(c.upvotes) > 0 ? ` · ▲ ${n(c.upvotes)}` : ""}
                      <div style="margin-top:3px;white-space:pre-line;">${escapeHtml(c.text)}</div>
                    </div>
                  `
                  )
                  .join("")}
              </div>
            </details>
          `
          : ""
      }

      ${
        Array.isArray(q.anforderungen) && q.anforderungen.length > 0
          ? `
            <div class="callout">
              <strong>Jede Anforderung bekommt genau eine Option</strong>
              <table class="req-table">
                <thead>
                  <tr><th>Anforderung im Szenario</th><th>Passende Option</th></tr>
                </thead>
                <tbody>
                  ${q.anforderungen
                    .map(
                      (row) => `
                      <tr>
                        <td>${escapeHtml(t(row.anforderung, lang))}</td>
                        <td><strong>${escapeHtml(t(row.loesung, lang))}</strong></td>
                      </tr>
                    `
                    )
                    .join("")}
                </tbody>
              </table>
            </div>
          `
          : ""
      }

      <div class="callout callout-primary">
        <strong>Merksatz:</strong> ${escapeHtml(t(q.merksatz, lang))}
      </div>
    </section>
  `;
}

function renderReviewScreen(ctx, timerClass) {
  const { session, ui, caseStudiesMap, state } = ctx;
  const lang = state?.language || "de";
  const locks = usesSectionLocks(session);
  const sectionInfo = locks ? getSectionInfo(session) : null;
  const allSectionsClosed = locks && getSections(session).every((s) => session.closedSections?.[s.key]);
  // Testcenter: Überprüfung je Abschnitt; nach dem letzten Abschnitt bleibt nur der Abschluss (#403)
  const perSection = locks && sectionInfo && !allSectionsClosed;
  const showCloseSection = perSection && !sectionInfo.istLetzterAbschnitt;
  const overview = getReviewOverview(session, { nurAktuellerAbschnitt: perSection });
  const filter = ui.reviewFilter || "all";
  const filtered = overview.filter((item) => {
    if (filter === "flagged") return item.markiert;
    if (filter === "open") return !item.beantwortet;
    return true;
  });
  const answeredCount = overview.filter((i) => i.beantwortet).length;
  const flaggedCount = overview.filter((i) => i.markiert).length;

  return `
    <div class="session-bar">
      <div class="inline-controls">
        <span class="badge badge-primary">${escapeHtml(session.pruefung)} · Überprüfungsseite${perSection ? ` · ${escapeHtml(sectionTitle(sectionInfo.section, caseStudiesMap, lang))}` : ""}</span>
        <strong>${answeredCount} von ${overview.length} beantwortet</strong>
        <span class="badge badge-warning">⚑ ${flaggedCount} markiert</span>
      </div>
      <span id="exam-timer" class="timer-pill ${timerClass}">⏱ ${formatDuration(session.remainingSec)}</span>
    </div>

    ${renderSectionBar(session, caseStudiesMap, lang)}

    <section class="card">
      <div class="card-header">
        <div>
          <h2 class="card-title">${showCloseSection ? "Abschnitt überprüfen" : "Vor dem Abschluss überprüfen"}</h2>
          <p class="card-sub">
            Springe direkt zu offenen oder markierten Aufgaben. Bestätigte Ja/Nein-Serienfragen sind wie im Testcenter gesperrt (🔒).
            ${showCloseSection ? "<br><strong>Nach „Abschnitt abschließen“ können Sie nicht mehr zu diesem Abschnitt zurückkehren.</strong>" : ""}
          </p>
        </div>
        <div class="inline-controls">
          <button class="btn btn-sm ${filter === "all" ? "btn-primary" : ""}" data-action="review-filter" data-filter="all" type="button">Alle (${overview.length})</button>
          <button class="btn btn-sm ${filter === "open" ? "btn-primary" : ""}" data-action="review-filter" data-filter="open" type="button">Offen (${overview.length - answeredCount})</button>
          <button class="btn btn-sm ${filter === "flagged" ? "btn-primary" : ""}" data-action="review-filter" data-filter="flagged" type="button">Markiert (${flaggedCount})</button>
        </div>
      </div>

      <div class="review-grid">
        ${filtered
          .map(
            (item) => `
            <button
              id="review-tile-${item.nummer}"
              class="review-tile ${item.beantwortet ? "answered" : ""} ${item.markiert ? "flagged" : ""} ${item.gesperrt ? "locked" : ""}"
              data-action="jump-question"
              data-index="${item.index}"
              type="button"
              ${item.gesperrt ? "disabled" : ""}
              title="Frage ${item.nummer} (${item.beantwortet ? "beantwortet" : "offen"})"
            >
              <span>${item.nummer}</span>
              <span style="font-size:11px;">${item.gesperrt ? "🔒" : item.markiert ? "⚑" : item.beantwortet ? "✓" : "–"}</span>
            </button>
          `
          )
          .join("")}
      </div>

      <div class="session-actions">
        ${allSectionsClosed ? "" : `<button id="btn-back-to-exam" class="btn" data-action="close-review" type="button">Zurück zur Frage</button>`}
        ${
          showCloseSection
            ? `<button id="btn-close-section" class="btn btn-warning" data-action="close-section" type="button">
                Abschnitt abschließen – kein Zurück →
              </button>`
            : `<button id="btn-submit-exam" class="btn btn-primary" data-action="finish-session" type="button">
                Prüfung jetzt abschließen &amp; auswerten
              </button>`
        }
      </div>
    </section>
  `;
}

function renderTrainerView(ctx) {
  const { state, activeQuestions, ui } = ctx;
  const examCode = state.activeExam;
  const profileState = state.profiles[examCode];
  const lang = state.language;

  if (activeQuestions.length === 0) {
    return `
      <section class="card">
        <h2 class="card-title">Trainer-Stufe (${escapeHtml(examCode)})</h2>
        <p class="muted">Für dieses Profil sind noch keine Fragen importiert.</p>
        <button class="btn btn-primary" data-action="nav" data-view="hermes" type="button">Zu Fragen &amp; Daten</button>
      </section>
    `;
  }

  const selectedId = ui.trainerQuestionId && activeQuestions.some((q) => q.id === ui.trainerQuestionId)
    ? ui.trainerQuestionId
    : activeQuestions[0].id;
  const q = activeQuestions.find((item) => item.id === selectedId);
  const existingNote = profileState.trainerNotes?.[q.id] || { erklaerung: "", abgehakteKernpunkte: [] };
  const kernpunkte = Array.isArray(q.trainerKernpunkte) && q.trainerKernpunkte.length > 0
    ? q.trainerKernpunkte
    : [{ de: t(q.merksatz, "de"), en: t(q.merksatz, "en") }];

  return `
    <section class="card">
      <div class="card-header">
        <div>
          <h1 class="card-title">Trainer-Stufe — Selbst erklären statt wiedererkennen</h1>
          <p class="card-sub">
            Erkläre das Teilziel in eigenen Worten. Nach dem Speichern fließt dein Nachweis in Beherrschungsstufe 3/4 ein
            und bleibt lokal gespeichert.
          </p>
        </div>
        <button class="btn btn-sm" data-action="nav" data-view="home" type="button">Zur Startseite</button>
      </div>

      <label class="field-label" style="margin-bottom:14px;">
        <span>Thema / Teilziel auswählen</span>
        <select id="select-trainer-question" class="select">
          ${activeQuestions
            .map((item) => {
              const done = (profileState.trainerNotes || {})[item.id] ? "✓ " : "";
              return `<option value="${escapeHtml(item.id)}" ${item.id === q.id ? "selected" : ""}>${done}${escapeHtml(item.bereich)} — ${escapeHtml(item.teilziel)} (${escapeHtml(item.id)})</option>`;
            })
            .join("")}
        </select>
      </label>

      <div class="callout" style="margin-top:0;">
        <div class="small muted">${escapeHtml(q.bereich)} · Teilziel: <strong>${escapeHtml(q.teilziel)}</strong></div>
        <p style="margin:8px 0 0;">${escapeHtml(t(q.text, lang))}</p>
      </div>

      <div class="stack-md" style="margin-top:14px;">
        <label class="field-label">
          <span>Deine eigene Erklärung (Warum diese Architektur / warum sind Alternativen falsch?)</span>
          <textarea id="input-trainer-text" class="textarea" placeholder="Erkläre den Zusammenhang so, als würdest du ihn einem Kollegen beibringen...">${escapeHtml(existingNote?.erklaerung || "")}</textarea>
        </label>

        <div>
          <strong class="small">Selbstprüfung gegen Kernpunkte:</strong>
          <div class="stack-sm" style="margin-top:8px;">
            ${kernpunkte
              .map((kp, idx) => {
                const checked = (existingNote.abgehakteKernpunkte || []).includes(idx);
                return `
                  <label style="display:flex;gap:8px;align-items:flex-start;cursor:pointer;">
                    <input type="checkbox" class="trainer-check" data-kp-index="${idx}" ${checked ? "checked" : ""}>
                    <span class="small">${escapeHtml(t(kp, lang))}</span>
                  </label>
                `;
              })
              .join("")}
          </div>
        </div>

        <div class="inline-controls">
          <button id="btn-save-trainer" class="btn btn-primary" data-action="save-trainer" data-qid="${escapeHtml(q.id)}" type="button">
            Erklärung lokal speichern
          </button>
        </div>
      </div>
    </section>
  `;
}

function renderFormsView(ctx) {
  const { state, activeQuestions } = ctx;
  const counts = {};
  for (const q of activeQuestions) {
    counts[q.form] = (counts[q.form] || 0) + 1;
  }

  return `
    <section class="card">
      <div class="card-header">
        <div>
          <h1 class="card-title">Aufgabenformen in ${escapeHtml(state.activeExam)}</h1>
          <p class="card-sub">
            Alle acht prüfungsrelevanten Aufgabenformen werden nativ am PC und am Smartphone unterstützt —
            inklusive Teilpunkte-Erkennung, Kipppunkt-Analyse und Ja/Nein-Serien ohne Zurück.
          </p>
        </div>
        <button class="btn btn-sm" data-action="nav" data-view="home" type="button">Zur Startseite</button>
      </div>

      <div class="grid-2">
        ${Object.values(FORM_META)
          .map((fm) => {
            const c = counts[fm.id] || 0;
            return `
              <article class="mode-card">
                <div>
                  <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
                    <h3>${escapeHtml(fm.label)}</h3>
                    <span class="badge ${c > 0 ? "badge-primary" : ""}">${c} im Pool</span>
                  </div>
                  <div class="small muted" style="margin-top:2px;">${escapeHtml(fm.labelEn)}</div>
                  <p class="mode-desc">${escapeHtml(fm.kurz)}</p>
                  <div class="callout" style="padding:9px 11px;margin-top:10px;font-size:12.5px;">
                    <strong>Training:</strong> ${escapeHtml(fm.trainingTipp)}
                  </div>
                </div>
                <button
                  id="btn-practice-form-${escapeHtml(fm.id)}"
                  class="btn btn-sm"
                  data-action="practice-form"
                  data-form="${escapeHtml(fm.id)}"
                  type="button"
                  ${c === 0 ? "disabled" : ""}
                >
                  Diese Form im Lernmodus üben
                </button>
              </article>
            `;
          })
          .join("")}
      </div>
    </section>
  `;
}

function renderEvaluationView(ctx) {
  const { state, allQuestions, lastSummary, ui } = ctx;
  const examCode = state.activeExam;
  const profileState = state.profiles[examCode];
  const lang = state.language;
  const qById = new Map(allQuestions.map((q) => [q.id, q]));

  const summary = lastSummary && lastSummary.pruefung === examCode ? lastSummary : null;
  const simRuns = profileState.simulationRuns || [];
  const learnRuns = profileState.learningRuns || [];

  return `
    <div class="stack-md">
      ${renderErklaerBilanz(ui, examCode)}
      ${
        summary
          ? renderSummaryReport(summary, qById, lang, ui)
          : `
            <section class="card">
              <h1 class="card-title">Auswertung (${escapeHtml(examCode)})</h1>
              <p class="muted" style="margin-top:6px;">
                Noch kein aktueller Lauf in dieser Sitzung abgeschlossen. Starte eine Prüfungssimulation oder einen Lernlauf —
                danach erscheint hier der vollständige Ergebnisbericht.
              </p>
              <button class="btn btn-primary" data-action="nav" data-view="home" type="button">Zur Startseite</button>
            </section>
          `
      }

      <div class="grid-2">
        <section class="card">
          <div class="card-header">
            <div>
              <h2 class="card-title">Prüfungssimulationen (getrennt gewertet)</h2>
              <p class="card-sub">Nur zeitgesteuerte Simulationen zählen für die Prüfungsreife.</p>
            </div>
            <span class="badge badge-primary">${simRuns.length} Läufe</span>
          </div>
          ${renderRunHistoryTable(simRuns, true)}
        </section>

        <section class="card">
          <div class="card-header">
            <div>
              <h2 class="card-title">Lernmodus &amp; Schwächen-Läufe</h2>
              <p class="card-sub">Übungsläufe mit sofortiger Auflösung — getrennt von Prüfungen ausgewertet.</p>
            </div>
            <span class="badge">${learnRuns.length} Läufe</span>
          </div>
          ${renderRunHistoryTable(learnRuns, false)}
        </section>
      </div>
    </div>
  `;
}

function renderSummaryReport(summary, qById, lang, ui) {
  const wrongItems = summary.einzelergebnisse.filter((item) => !item.bewertung.vollstaendigRichtig);
  const scoreClass =
    summary.interneSkala1000 >= 850
      ? "success"
      : summary.interneSkala1000 >= 700
        ? "warning"
        : "danger";

  return `
    <section class="card" id="run-summary-card">
      <div class="card-header">
        <div>
          <span class="badge badge-primary">${escapeHtml(summary.pruefung)} · ${
            summary.modus === "simulation" ? "Prüfungssimulation" : summary.modus === "schwaechen" ? "Schwächen-Training" : "Lernmodus"
          }</span>
          <h1 class="card-title" style="margin-top:6px;">Ergebnisübersicht</h1>
          ${
            summary.zeitAbgelaufen
              ? `<div class="badge badge-danger" style="margin-top:6px;">Prüfungszeit abgelaufen — automatisch abgeschlossen &amp; Eingabe gesperrt</div>`
              : ""
          }
        </div>
        <button class="btn btn-sm" data-action="nav" data-view="home" type="button">Zur Startseite</button>
      </div>

      <div class="score-hero">
        <div class="callout" style="margin-top:0;">
          <div class="small muted">Interne Näherungsskala (0–1.000 · Richtwert 700)</div>
          <div class="score-number">${summary.interneSkala1000} <span style="font-size:18px;font-weight:500;color:var(--ink-secondary);">/ 1.000</span></div>
          <div class="bar-track" style="margin:10px 0;">
            <div class="bar-fill ${scoreClass}" style="width:${Math.min(100, Math.round(summary.interneSkala1000 / 10))}%"></div>
            <div class="bar-threshold" style="left:70%;" title="Richtwert 700"></div>
          </div>
          <div class="small">
            <strong>Rohpunkte:</strong> ${summary.rohpunkte} von ${summary.maxPunkte} (${summary.prozent} %) ·
            Vollständig richtig: ${summary.vollstaendigRichtig} · Teil-Treffer: ${summary.teilweiseRichtig} · Falsch: ${summary.falsch}
          </div>
          <div class="small muted" style="margin-top:6px;">
            <strong>Hinweis:</strong> ${escapeHtml(summary.skalenHinweis)}
          </div>
        </div>

        <div class="stack-sm">
          <div class="callout ${summary.pruefungsreife.status === "reif" ? "callout-success" : "callout-primary"}" style="margin-top:0;">
            <strong>Prüfungsreife: ${
              summary.pruefungsreife.status === "reif"
                ? "Nachgewiesen"
                : summary.pruefungsreife.status === "noch_nicht"
                  ? "Noch nicht erreicht"
                  : "Nur über Simulationen"
            }</strong>
            <div class="small" style="margin-top:4px;">${escapeHtml(summary.pruefungsreife.hinweis)}</div>
          </div>

          <div class="kpi-grid">
            <div class="kpi-box">
              <div class="kpi-label">Neue Fragen (${summary.neueFragen.anzahl})</div>
              <div class="kpi-val">${summary.neueFragen.prozent !== null ? `${summary.neueFragen.prozent} %` : "—"}</div>
            </div>
            <div class="kpi-box">
              <div class="kpi-label">Bereits geübt (${summary.wiederholteFragen.anzahl})</div>
              <div class="kpi-val">${summary.wiederholteFragen.prozent !== null ? `${summary.wiederholteFragen.prozent} %` : "—"}</div>
            </div>
          </div>
        </div>
      </div>

      <div class="grid-2" style="margin-top:18px;">
        <div>
          <h3 style="font-size:16px;margin-bottom:8px;">Anteil je Kompetenzbereich</h3>
          ${summary.bereiche
            .map(
              (b) => `
              <div class="domain-row">
                <div class="domain-head">
                  <span class="domain-name">${escapeHtml(b.bereich)}</span>
                  <span class="domain-meta">${b.punkte}/${b.maxPunkte} Pkt. (${b.prozent} %)</span>
                </div>
                <div class="bar-track">
                  <div class="bar-fill ${b.prozent >= 80 ? "success" : b.prozent >= 60 ? "warning" : "danger"}" style="width:${b.prozent}%"></div>
                </div>
              </div>
            `
            )
            .join("")}
        </div>

        <div>
          <h3 style="font-size:16px;margin-bottom:8px;">Zeit &amp; Aufgabenformen</h3>
          <div class="kpi-grid" style="margin-bottom:10px;">
            <div class="kpi-box">
              <div class="kpi-label">Gesamtzeit</div>
              <div class="kpi-val">${formatDuration(summary.gesamtDauerSekunden)}</div>
            </div>
            <div class="kpi-box">
              <div class="kpi-label">Fallstudie</div>
              <div class="kpi-val">${formatDuration(summary.fallstudienDauerSekunden)}</div>
            </div>
            <div class="kpi-box">
              <div class="kpi-label">Microsoft Learn</div>
              <div class="kpi-val">${formatDuration(summary.learnDauerSekunden)}</div>
            </div>
          </div>
          <div class="stack-sm">
            ${summary.aufgabenformen
              .map(
                (f) => `
                <div class="small" style="display:flex;justify-content:space-between;gap:8px;padding:6px 0;border-bottom:1px solid var(--border);">
                  <span><strong>${escapeHtml(FORM_META[f.form]?.label || f.form)}</strong> (${f.fragen}×)</span>
                  <span>${f.prozent} % · Ø ${formatDuration(f.durchschnittSekunden)}</span>
                </div>
              `
              )
              .join("")}
          </div>
          ${
            summary.langsamsteForm
              ? `<div class="small muted" style="margin-top:6px;">Langsamste Aufgabenform: <strong>${escapeHtml(FORM_META[summary.langsamsteForm.form]?.label || summary.langsamsteForm.form)}</strong> (Ø ${formatDuration(summary.langsamsteForm.durchschnittSekunden)} je Aufgabe).</div>`
              : ""
          }
        </div>
      </div>

      ${
        Object.keys(summary.fehlermuster || {}).length > 0
          ? `
            <div style="margin-top:16px;">
              <h3 style="font-size:16px;margin-bottom:8px;">Fehlermuster in diesem Lauf</h3>
              <div class="inline-controls">
                ${Object.entries(summary.fehlermuster)
                  .map(([k, count]) => `<span class="badge badge-warning">${escapeHtml(FEHLERMUSTER_META[k]?.label || k)}: ${count}×</span>`)
                  .join("")}
              </div>
            </div>
          `
          : ""
      }

      ${
        wrongItems.length > 0
          ? `
            <div style="margin-top:18px;padding-top:14px;border-top:1px solid var(--border);">
              <button id="btn-toggle-wrong-review" class="btn btn-primary" data-action="toggle-wrong-review" type="button">
                ${ui.showWrongReview ? "Fehler-Auflösung ausblenden" : `${wrongItems.length} falsche / teilgelöste Fragen jetzt durchgehen`}
              </button>
              ${
                ui.showWrongReview
                  ? `
                    <div class="stack-md" style="margin-top:14px;">
                      ${wrongItems
                        .map((item) => {
                          const q = qById.get(item.frageId);
                          if (!q) return "";
                          return `
                            <article class="callout callout-danger" style="margin-top:0;">
                              <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;">
                                <strong>${escapeHtml(q.id)} · ${escapeHtml(q.teilziel)}</strong>
                                <span class="badge">${item.bewertung.erreichtePunkte}/${item.bewertung.maxPunkte} Pkt.</span>
                              </div>
                              <p class="small" style="margin:6px 0;">${escapeHtml(t(q.text, lang))}</p>
                              <div class="small"><strong>Bewertung:</strong> ${escapeHtml(item.bewertung.zusammenfassung)}</div>
                              <div class="small" style="margin-top:6px;"><strong>Merksatz:</strong> ${escapeHtml(t(q.merksatz, lang))}</div>
                              ${
                                q.quellen?.[0]
                                  ? `<div class="small" style="margin-top:4px;">Quelle: <a href="${escapeHtml(safeUrl(q.quellen[0].url))}" target="_blank" rel="noopener noreferrer">${escapeHtml(q.quellen[0].titel)} ↗</a></div>`
                                  : ""
                              }
                            </article>
                          `;
                        })
                        .join("")}
                    </div>
                  `
                  : ""
              }
            </div>
          `
          : `<div class="callout callout-success">Alle Aufgaben in diesem Lauf wurden vollständig richtig gelöst.</div>`
      }
    </section>
  `;
}

function renderRunHistoryTable(runs, isSim) {
  const validRuns = Array.isArray(runs) ? runs.filter((r) => r && typeof r === "object") : [];
  if (validRuns.length === 0) {
    return `<p class="muted small">Noch keine ${isSim ? "Prüfungssimulationen" : "Lernläufe"} gespeichert.</p>`;
  }
  const latest = [...validRuns].reverse().slice(0, 8);
  return `
    <table class="req-table">
      <thead>
        <tr>
          <th>Datum</th>
          <th>Punkte</th>
          <th>Neu-Anteil</th>
          <th>${isSim ? "Intern" : "Modus"}</th>
        </tr>
      </thead>
      <tbody>
        ${latest
          .map(
            (r) => `
            <tr>
              <td>${escapeHtml(r.abgeschlossenAm ? new Date(r.abgeschlossenAm).toLocaleDateString("de-DE") : "—")}</td>
              <td>${n(r.rohpunkte)}/${n(r.maxPunkte)} (${n(r.prozent)} %)</td>
              <td>${n(r.anteilNeueFragen)} %</td>
              <td>${isSim ? `${n(r.interneSkala1000)}/1000${r.qualifiziertFuerReife ? " ✓" : ""}` : escapeHtml(r.modus)}</td>
            </tr>
          `
          )
          .join("")}
      </tbody>
    </table>
  `;
}

function renderHermesView(ctx) {
  const { state, ui } = ctx;
  const examCode = state.activeExam;
  const profileState = state.profiles[examCode];
  const reportedIds = Object.entries(profileState.questionHistory || {})
    .filter(([, h]) => Boolean(h && h.gemeldetGesperrt))
    .map(([id, h]) => ({ id, meldungen: Array.isArray(h.meldungen) ? h.meldungen : [] }));

  return `
    <div class="stack-md">
      <section class="card">
        <div class="card-header">
          <div>
            <h1 class="card-title">Fragen &amp; Daten: Pakete und KI-Agenten-API</h1>
            <p class="card-sub">
              Importiere lokale Hermes-Ordner (inkl. Bilder &amp; SHA-256-Prüfung) oder JSON-Pakete, lösche einzelne Pakete
              und greife über die lokale API direkt aus Antigravity, Claude Code oder Codex auf deine aktuelle Frage zu.
            </p>
          </div>
          <button class="btn btn-sm" data-action="nav" data-view="home" type="button">Zur Startseite</button>
        </div>

        <div class="callout callout-primary" style="margin-top:0;">
          <strong>Lokale KI-Agenten-API (aktiv auf diesem Rechner):</strong>
          <div class="small" style="margin-top:6px;">
            Jeder KI-Agent (Antigravity, Claude Code, Codex, Hermes) kann deine gerade geöffnete Übungsfrage live abrufen — ohne separates Chatfenster:
          </div>
          <div class="inline-controls" style="margin-top:8px;">
            <code>GET http://127.0.0.1:4173/api/current.md</code>
            <code>GET http://127.0.0.1:4173/api/current</code>
            <code>GET http://127.0.0.1:4173/api/status</code>
          </div>
          <div class="small muted" style="margin-top:6px;">
            Im Prüfungsmodus werden Lösungen über die API automatisch ausgeblendet (kein Spoiler), solange die Frage nicht aufgelöst wurde.
          </div>
        </div>
      </section>

      <div class="grid-2">
        <section class="card" aria-label="Hermes-Ordner lokal importieren">
          <h2 class="card-title">Lokalen Hermes-Paket-Ordner importieren (v2)</h2>
          <p class="card-sub">
            Lädt <code>fragen_paket.json</code>, relative <code>images/</code> und prüft <code>uebergabe.json</code> per SHA-256.
            Das Paket wird ausschließlich lokal unter <code>~/.examtrainer/packs/</code> (außerhalb von Git) gespeichert.
          </p>
          <div class="stack-sm" style="margin-top:12px;">
            <label class="field-label">
              <span>Lokaler Ordnerpfad des Hermes-Pakets</span>
              <input id="input-hermes-dir" class="input" type="text" value="${escapeHtml(ui.hermesDirPath || "C:\\Users\\<user>\\ai-103-lernen\\paket")}" placeholder="C:\Users\<user>\ai-103-lernen\paket">
            </label>
            <div class="inline-controls">
              <button id="btn-import-hermes-dir" class="btn btn-primary" data-action="import-hermes-dir" type="button" ${ui.importingDir ? "disabled" : ""}>
                ${ui.importingDir ? "Importiere & prüfe SHA-256 …" : "Hermes-Ordner prüfen & importieren"}
              </button>
            </div>
          </div>
        </section>

        <section class="card" aria-label="Installierte Fragenpakete verwalten">
          <h2 class="card-title">Installierte Pakete (${escapeHtml(examCode)}) — Portfolio &amp; Löschen</h2>
          <p class="card-sub">Aktiviere/deaktiviere Pakete für dein Trainingsportfolio oder lösche importierte Pakete vollständig.</p>
          <div class="stack-sm" style="margin-top:12px;">
            ${
              (ctx.availablePacks || []).length === 0
                ? `<p class="muted small">Noch keine Pakete für ${escapeHtml(examCode)} vorhanden.</p>`
                : (ctx.availablePacks || [])
                    .map(
                      (p) => `
                      <div class="callout" style="margin-top:0;padding:10px 12px;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
                        <div>
                          <strong>${escapeHtml(p.titel)}</strong>
                          <div class="small muted">
                            ID: <code>${escapeHtml(p.paketId)}</code> · ${n(p.anzahlFragen)} Fragen
                            ${n(p.imageCount) > 0 ? ` · ${n(p.imageCount)} Bilder` : ""}
                            ${p.sha256Verified ? " · SHA-256 ✓" : ""}
                          </div>
                        </div>
                        <div class="inline-controls">
                          <button class="btn btn-sm ${p.aktiv ? "btn-primary" : ""}" data-action="toggle-portfolio-pack" data-pack-id="${escapeHtml(p.paketId)}" type="button">
                            ${p.aktiv ? "Im Portfolio ✓" : "Abgewählt"}
                          </button>
                          ${
                            p.loeschbar
                              ? `<button id="btn-delete-pack-${escapeHtml(p.paketId)}" class="btn btn-danger btn-sm" data-action="delete-pack" data-pack-id="${escapeHtml(p.paketId)}" data-pack-source="${escapeHtml(p.quelle)}" type="button">Löschen</button>`
                              : `<span class="badge">Integriert</span>`
                          }
                        </div>
                      </div>
                    `
                    )
                    .join("")
            }
          </div>
        </section>
      </div>

      <div class="grid-2">
        <section class="card" aria-label="Fragenpaket importieren">
          <h2 class="card-title">JSON-Fragenpaket importieren</h2>
          <p class="card-sub">
            Ungültige Dateien oder doppelte IDs werden verständlich abgelehnt; bestehende Fragen und dein Lernstand bleiben unangetastet.
          </p>

          <div class="stack-sm" style="margin-top:12px;">
            <label class="field-label">
              <span>JSON-Datei wählen</span>
              <input id="input-pack-file" class="input" type="file" accept=".json,application/json">
            </label>

            <label class="field-label">
              <span>Oder JSON direkt einfügen</span>
              <textarea id="input-pack-json" class="textarea textarea-mono" placeholder='{"schemaVersion":"1.0","paketId":"ai200-basis-01","pruefung":"AI-200", ...}'>${escapeHtml(ui.importText || "")}</textarea>
            </label>

            <label class="field-label">
              <span>Umgang mit bereits vorhandenen Fragen-IDs</span>
              <select id="select-dup-policy" class="select">
                <option value="reject" ${ui.dupPolicy !== "skip" ? "selected" : ""}>Import bei doppelter ID sicher ablehnen (Standard)</option>
                <option value="skip" ${ui.dupPolicy === "skip" ? "selected" : ""}>Doppelte IDs überspringen, nur neue Fragen übernehmen</option>
              </select>
            </label>

            <div class="inline-controls">
              <button id="btn-import-pack" class="btn btn-primary" data-action="import-pack" type="button">
                Fragenpaket prüfen &amp; importieren
              </button>
              <button id="btn-load-sample-ai200" class="btn btn-sm" data-action="load-sample-ai200" type="button">
                Gültiges AI-200 Beispiel einfügen
              </button>
            </div>

            ${
              ui.importErrors && ui.importErrors.length > 0
                ? `
                  <div id="import-error-box" class="callout callout-danger" role="alert">
                    <strong>Import abgelehnt — bestehende Daten unverändert:</strong>
                    <ul class="small" style="margin:6px 0 0;padding-left:18px;">
                      ${ui.importErrors.map((e) => `<li>${escapeHtml(e)}</li>`).join("")}
                    </ul>
                  </div>
                `
                : ""
            }
          </div>
        </section>

        <div class="stack-md">
          <section class="card" aria-label="Lernstand sichern und wiederherstellen">
            <h2 class="card-title">Lernstand exportieren / importieren</h2>
            <p class="card-sub">
              Dein Fortschritt liegt ausschließlich im lokalen Browser-Speicher (<code>localStorage</code>) und lässt sich jederzeit als JSON sichern.
            </p>
            <div class="inline-controls" style="margin-top:12px;">
              <button id="btn-export-backup" class="btn btn-primary" data-action="export-backup" type="button">
                Lernstand als JSON exportieren
              </button>
              <label class="btn" for="input-backup-file" style="cursor:pointer;">
                Lernstand-Backup laden
                <input id="input-backup-file" type="file" accept=".json,application/json" style="display:none;">
              </label>
            </div>
            <div style="margin-top:12px;">
              <button id="btn-reset-profile" class="btn btn-danger btn-sm" data-action="reset-profile" type="button">
                Lernstand für ${escapeHtml(examCode)} zurücksetzen
              </button>
            </div>
          </section>

          <section class="card" aria-label="Gemeldete Fragen">
            <h2 class="card-title">Gemeldete Fragen (${escapeHtml(examCode)})</h2>
            <p class="card-sub">
              Fragen, die du als fehlerhaft gemeldet hast, bleiben lokal gesperrt, bis du sie entsperrst (${(profileState.flaggedForHermes || []).length} gemeldet).
            </p>
            ${
              reportedIds.length > 0
                ? `
                  <div class="stack-sm" style="margin-top:12px;">
                    <strong class="small">Aktuell lokal gesperrte Fragen:</strong>
                    ${reportedIds
                      .map(
                        (r) => `
                        <div class="callout" style="margin-top:0;padding:8px 10px;display:flex;justify-content:space-between;align-items:center;gap:8px;">
                          <span class="small"><code>${escapeHtml(r.id)}</code> (${r.meldungen.length} Meldung)</span>
                          <button class="btn btn-sm" data-action="unlock-question" data-qid="${escapeHtml(r.id)}" type="button">Entsperren</button>
                        </div>
                      `
                      )
                      .join("")}
                  </div>
                `
                : ""
            }
          </section>
        </div>
      </div>
    </div>
  `;
}
