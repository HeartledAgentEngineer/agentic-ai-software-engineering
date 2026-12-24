import { refreshProgress } from "./progress.js";
import { mountReader } from "./readfree.js";
import { STARTER_PACKS_BY_EXAM } from "../data/ai103-starter.js";
import {
  loadState,
  saveState,
  normalizeState,
  getQuestionsForProfile,
  getAvailablePacksForProfile,
  getCaseStudiesForProfile,
  importQuestionPackIntoState,
  togglePackInPortfolio,
  deleteV1PackFromState,
  saveActiveSessionToState,
  recordSinglePracticeResult,
  recordCompletedRun,
  reportQuestionForHermes,
  unlockReportedQuestion,
  saveTrainerExplanation,
  exportBackupJson,
  importBackupJson,
  exportHermesFeedbackJson
} from "../domain/storage.js";
import { detectPackFormat } from "../domain/hermes-v2.js";
import { erkenneSerien, waehlePruefungsfragen, zufaelligeFragenzahl } from "../domain/pruefungsbloecke.js";
import { PROFILES } from "../data/profiles.js";
import { erkenneAntwort, erkennungsHinweis, hatAntwort } from "../domain/antwort-erkennung.js";
import {
  createSession,
  orderQuestions,
  serializeSession,
  rehydrateSession,
  getCurrentQuestion,
  recordAnswer,
  revealCurrentAnswer,
  confirmSeriesAndAdvance,
  toggleFlag,
  navigateTo,
  tickTimer,
  finishSession,
  closeCurrentSection,
  selectWrongFromRecentRuns
} from "../domain/session.js";
import { evaluateAnswer } from "../domain/scoring.js";
import { renderApp } from "./render.js";

const SAMPLE_AI200_PACK = {
  schemaVersion: "1.0",
  paketId: "ai200-beispiel-2026-12",
  titel: "AI-200 Beispielpaket (Import-Test)",
  pruefung: "AI-200",
  erstelltAm: "2026-12-07T14:00:00Z",
  bereiche: [
    {
      id: "ai200-arch",
      name: "Design Enterprise AI Architectures",
      gewicht: "30–35 %"
    }
  ],
  fragen: [
    {
      id: "ai200-arch-0001",
      pruefung: "AI-200",
      bereich: "Design Enterprise AI Architectures",
      teilziel: "Isolate AI workloads with private networking",
      kompetenz: "ai200-private-networking",
      schwierigkeit: "mittel",
      form: "einzel",
      fehlermuster: ["signalwort"],
      text: {
        de: "Eine regulierte Bank betreibt Azure AI Foundry in einem Hub-and-Spoke-Netzwerk. Jeglicher Datenverkehr zu Modell-Endpunkten darf das öffentliche Internet nicht passieren.",
        en: "A regulated bank operates Azure AI Foundry inside a hub-and-spoke network. All traffic to model endpoints must never traverse the public internet."
      },
      frage: {
        de: "Welche Netzwerkkomponente stellt privaten Zugriff über das Microsoft-Backbone sicher?",
        en: "Which networking component ensures private access over the Microsoft backbone?"
      },
      signalwoerter: {
        de: ["öffentliche Internet nicht passieren"],
        en: ["never traverse the public internet"]
      },
      optionen: [
        {
          key: "A",
          de: "Azure Private Endpoint mit privater DNS-Zone und deaktiviertem öffentlichem Netzwerkzugriff",
          en: "Azure Private Endpoint with Private DNS Zone and public network access disabled",
          richtig: true,
          erklaerung: {
            de: "Richtig: Private Endpoint vergibt eine private VNet-IP und trennt den Endpunkt vollständig vom öffentlichen Internet.",
            en: "Correct: Private Endpoint assigns a private VNet IP and isolates the endpoint from the public internet."
          }
        },
        {
          key: "B",
          de: "CORS-Freigabe für alle Ursprünge (*)",
          en: "CORS wildcard rule (*)",
          richtig: false,
          erklaerung: {
            de: "Köder: CORS regelt Browser-Anfragen, schützt aber keinen Netzwerkpfad gegen öffentlichen Internet-Traffic.",
            en: "Distractor: CORS governs browser origins and does not provide private network isolation."
          }
        }
      ],
      merksatz: {
        de: "Kein Traffic über das öffentliche Internet → Azure Private Endpoint + Private DNS Zone + Public Access aus.",
        en: "No traffic over public internet → Azure Private Endpoint + Private DNS Zone + Public Access disabled."
      },
      quellen: [
        {
          titel: "Configure Private Link for Azure AI Foundry",
          url: "https://learn.microsoft.com/en-us/azure/ai-foundry/how-to/configure-private-link",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: {
        status: "freigegeben",
        herkunft: "ki-erstellt",
        erstellerModell: "ExamTrainer-Beispiel",
        prueferModell: "Gegenpruefung-Beispiel",
        prueferFamilie: "unabhaengig",
        geprueftAm: "2026-12-07",
        befund: "Beispielpaket für Profil-Import"
      }
    }
  ]
};

function downloadJsonFile(filename, jsonString) {
  const blob = new Blob([jsonString], { type: "application/json;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export class ExamTrainerApp {
  constructor(rootEl, storage = window.localStorage) {
    this.rootEl = rootEl;
    this.storage = storage;
    this.state = loadState(storage);
    this.view = "home";
    this.session = null;
    this.lastSummary = null;
    this.timerHandle = null;
    this.serverPacks = [];
    this.serverPacksReady = false;
    this.ui = {
      flash: null,
      learnDomain: "",
      learnSearch: "",
      learnOrder: "sammlung",
      learnCount: 0,
      simMinutes: null, // null = Voreinstellung des Prüfungsprofils
      simCount: null, // null = je Prüfung zufällig innerhalb der Spanne des Profils
      simOrder: "zufall",
      pickedSourceId: null,
      reviewFilter: "all",
      showReportForm: false,
      showWrongReview: false,
      trainerQuestionId: null,
      trainerFilter: "nachbessern",
      importText: "",
      dupPolicy: "reject",
      importErrors: [],
      hermesDirPath: "C:\\Users\\<user>\\ai-103-lernen\\paket",
      importingDir: false,
      // Zuletzt gewaehltes Ziel merken: nach einem Neustart nicht auf Antigravity zurueckspringen.
      anChatTarget: (() => {
        try {
          return localStorage.getItem("examtrainer_an_chat_target") || "agy";
        } catch {
          return "agy";
        }
      })(),
      anChatSending: false,
      anChatStatus: null,
      loesungsweg: {},
      loesungswegSending: false,
      rueckfrage: {},
      rueckfrageSending: false,
      voiceState: "idle", // "idle" | "recording" | "transcribing"
      voiceTarget: null, // "loesungsweg" | "rueckfrage"
      bewertungen: [],
      autoRevealOnNext: this.storage?.getItem?.("examtrainer_auto_reveal_next") === "1"
    };

    this.mediaRecorder = null;
    this.mediaStream = null;
    this.audioChunks = [];
    this.serverStateReady = false;
    this.statePushTimer = null;
    this.applyTheme();
    this.bindEvents();
    this.render();
    this.loadServerPacks();
    this.bewertungsPoll = null;
    this.loadBewertungen();
    this.syncServerState();
  }

  /** Holt die Lösungsweg-Bewertungen (#9) und fragt nach, solange eine offen ist. */
  async loadBewertungen() {
    try {
      const res = await fetch(`/api/bewertungen?exam=${encodeURIComponent(this.state.activeExam)}`);
      if (!res.ok) throw new Error("Status nicht verfügbar");
      const data = await res.json();
      const liste = Array.isArray(data.bewertungen) ? data.bewertungen : [];
      // Statusimpulse dürfen eine laufende Eingabe nicht durch erneutes Rendern unterbrechen.
      const content = entries => JSON.stringify(entries, (key, value) =>
        key === "phase" || key === "signalAm" ? undefined : value);
      const changed = content(liste) !== content(this.ui.bewertungen);
      this.ui.bewertungen = liste;
      // „Gesendet, Antwort erscheint hier“ ist erledigt, sobald die Antwort da ist.
      const flash = this.ui.flash;
      if (changed && flash?.ort && flash.type === "success" && !liste.some((e) => e.questionId === flash.questionId && e.status === "offen")) this.ui.flash = null;
      if (changed) this.render();
      refreshProgress(this.rootEl, liste);
      const offen = liste.some((e) => e.status === "offen" && Date.now() - Date.parse(e.erstelltAm) < 60 * 60 * 1000);
      if (offen && !this.bewertungsPoll) {
        this.bewertungsPoll = setInterval(() => this.loadBewertungen(), 4000);
      } else if (!offen && this.bewertungsPoll) {
        clearInterval(this.bewertungsPoll);
        this.bewertungsPoll = null;
      }
    } catch {
      refreshProgress(this.rootEl, this.ui.bewertungen, true);
    }
  }

  async submitLoesungsweg() {
    if (this.ui.loesungswegSending || this.ui.anChatSending || !this.session) return;
    const q = getCurrentQuestion(this.session);
    if (!q) return;
    const begruendung = String(this.ui.loesungsweg[q.id] || "").trim();
    if (begruendung.length < 15) {
      this.setFlash("error", "Erkläre deinen Lösungsweg in mindestens 15 Zeichen.", "eingabe", q.id);
      this.render();
      return;
    }
    if (this.session.revealed?.[q.id]) return;
    // Eine bereits angeklickte Auswahl hat immer Vorrang und wird niemals überschrieben.
    const bereitsGewaehlt = hatAntwort(q, this.session.answers[q.id]);
    const erkannt = !bereitsGewaehlt ? erkenneAntwort(q, begruendung) : null;
    if (erkannt) {
      const rec = recordAnswer(this.session, q.id, erkannt.antwort);
      if (rec.changed !== false) this.session = rec.session;
    }
    if (!hatAntwort(q, this.session.answers[q.id])) {
      this.setFlash("error", "Keine Antwort erkannt. Nenne sie im Lösungsweg (z. B. „Antwort B“ oder „Ja, Nein, Ja“) oder klicke sie an.", "eingabe", q.id);
      this.render();
      return;
    }
    const allowedTargets = new Set(["agy", "claude", "codex", "hermes"]);
    const ziel = allowedTargets.has(this.ui.anChatTarget) ? this.ui.anChatTarget : "agy";
    this.ui.loesungswegSending = true;
    this.ui.anChatStatus = null;
    this.ui.flash = null;
    this.render();
    try {
      const sync = await this.syncAgentContext();
      if (!sync.ok || !sync.snapshotToken) {
        this.ui.anChatStatus = { ok: false, status: "fehler", ort: "eingabe", questionId: q.id, text: "Lokaler Server nicht erreichbar (ExamTrainer über http://127.0.0.1:4173 öffnen)." };
        return;
      }
      const res = await fetch("/api/an-chat", {
        method: "POST",
        headers: { "Content-Type": "application/json", "If-Match": sync.snapshotToken },
        body: JSON.stringify({ ziel, begruendung })
      });
      const data = await res.json().catch(() => ({}));
      if (data.ok) {
        delete this.ui.loesungsweg[q.id];
        // Einreichen = Auflösen (#83)
        const aktuell = getCurrentQuestion(this.session);
        if (aktuell && aktuell.id === q.id && !this.session.revealed?.[q.id]) {
          const rev = revealCurrentAnswer(this.session);
          if (!rev.error) {
            this.session = rev.session;
            this.state = recordSinglePracticeResult(this.state, this.session.pruefung, q, rev.evaluation);
            this.persist();
          }
        }
        const erkanntText = erkannt ? `Erkannt: ${erkannt.anzeige}. ` : "";
        this.setFlash("success", `${erkanntText}Aufgelöst und an ${ziel} gesendet. Die Bewertung erscheint hier, sobald die KI sie zurückschreibt.`, "eingabe", q.id);
        await this.loadBewertungen();
      } else {
        this.ui.anChatStatus = {
          ok: false,
          status: typeof data.status === "string" ? data.status : "fehler",
          ort: "eingabe", questionId: q.id,
          text: (typeof data.error === "string" && data.error) || "Versand fehlgeschlagen."
        };
      }
    } catch {
      this.ui.anChatStatus = { ok: false, status: "nicht_bestaetigt", ort: "eingabe", questionId: q.id, text: "Zustellung nicht bestätigt (Verbindungsfehler). Prüfe zuerst den Zielchat." };
    } finally {
      this.ui.loesungswegSending = false;
      this.render();
    }
  }

  async submitRueckfrage() {
    if (this.ui.rueckfrageSending || this.ui.loesungswegSending || this.ui.anChatSending || !this.session) return;
    const q = getCurrentQuestion(this.session);
    if (!q || this.session.modus === "simulation") return;
    const rueckfrage = String(this.ui.rueckfrage[q.id] || "").trim();
    if (rueckfrage.length < 5) {
      this.setFlash("error", "Formuliere deine Rückfrage bitte in mindestens 5 Zeichen.", "eingabe", q.id);
      this.render();
      return;
    }
    const allowedTargets = new Set(["agy", "claude", "codex", "hermes"]);
    const ziel = allowedTargets.has(this.ui.anChatTarget) ? this.ui.anChatTarget : "agy";
    this.ui.rueckfrageSending = true;
    this.ui.anChatStatus = null;
    this.ui.flash = null;
    this.render();
    try {
      const sync = await this.syncAgentContext();
      if (!sync.ok || !sync.snapshotToken) {
        this.ui.anChatStatus = {
          ok: false,
          status: "fehler",
          ort: "eingabe", questionId: q.id,
          text: "Lokaler Server nicht erreichbar oder Origin nicht erlaubt."
        };
        return;
      }
      const res = await fetch("/api/an-chat", {
        method: "POST",
        headers: { "Content-Type": "application/json", "If-Match": sync.snapshotToken },
        body: JSON.stringify({ ziel, rueckfrage })
      });
      const data = await res.json().catch(() => ({}));
      if (data.ok) {
        delete this.ui.rueckfrage[q.id];
        this.setFlash("success", `Rückfrage an ${ziel} gesendet. Die Antwort erscheint hier, sobald die KI sie zurückschreibt.`, "eingabe", q.id);
        await this.loadBewertungen();
      } else {
        this.ui.anChatStatus = {
          ok: false,
          status: typeof data.status === "string" ? data.status : "fehler",
          ort: "eingabe", questionId: q.id,
          text: (typeof data.error === "string" && data.error) || "Rückfrage konnte nicht gesendet werden."
        };
      }
    } catch {
      this.ui.anChatStatus = {
        ok: false,
        status: "nicht_bestaetigt",
        ort: "eingabe", questionId: q.id,
        text: "Zustellung der Rückfrage nicht bestätigt (Verbindungsfehler)."
      };
    } finally {
      this.ui.rueckfrageSending = false;
      this.render();
    }
  }

  stopMediaTracks() {
    if (this.mediaStream) {
      for (const track of this.mediaStream.getTracks()) {
        try {
          track.stop();
        } catch {
          // ignore
        }
      }
      this.mediaStream = null;
    }
  }

  async toggleVoiceRecording(targetField) {
    if (!this.session) return;
    const q = getCurrentQuestion(this.session);
    if (!q) return;

    // Laufende Aufnahme stoppen -> Transkription starten
    if (this.ui.voiceState === "recording" && this.mediaRecorder) {
      try {
        this.mediaRecorder.stop();
      } catch {
        this.stopMediaTracks();
        this.ui.voiceState = "idle";
        this.ui.voiceTarget = null;
        this.render();
      }
      return;
    }

    if (this.ui.voiceState === "transcribing") return;

    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      this.setFlash("error", "Mikrofon-Aufnahme ist in diesem Browser nicht verfügbar (bitte über https://…ts.net oder 127.0.0.1 öffnen).", "eingabe", q.id);
      this.render();
      return;
    }

    const qid = q.id;
    const field = targetField === "rueckfrage" ? "rueckfrage" : "loesungsweg";

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      this.mediaStream = stream;
      const preferredMimes = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus", "audio/ogg"];
      const mimeType = preferredMimes.find((m) => MediaRecorder.isTypeSupported(m)) || "";
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      this.mediaRecorder = recorder;
      this.audioChunks = [];

      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) this.audioChunks.push(ev.data);
      };

      recorder.onstop = async () => {
        this.stopMediaTracks();
        this.mediaRecorder = null;
        const blobType = recorder.mimeType || mimeType || "audio/webm";
        const blob = new Blob(this.audioChunks, { type: blobType });
        this.audioChunks = [];
        if (blob.size < 100) {
          this.ui.voiceState = "idle";
          this.ui.voiceTarget = null;
          this.setFlash("error", "Aufnahme war zu kurz.", "eingabe", q.id);
          this.render();
          return;
        }
        this.ui.voiceState = "transcribing";
        this.render();
        try {
          const lang = this.state.language === "en" ? "en" : "de";
          const res = await fetch(`/api/transkribieren?lang=${encodeURIComponent(lang)}`, {
            method: "POST",
            headers: { "Content-Type": blobType.split(";")[0] || "audio/webm" },
            body: blob
          });
          const data = await res.json().catch(() => ({}));
          if (res.ok && data.ok && typeof data.text === "string" && data.text.trim()) {
            const store = field === "rueckfrage" ? this.ui.rueckfrage : this.ui.loesungsweg;
            const prev = String(store[qid] || "").trim();
            store[qid] = prev ? `${prev} ${data.text.trim()}` : data.text.trim();
            this.ui.flash = null;
          } else {
            this.setFlash("error", data.error || "Sprachtranskription fehlgeschlagen.", "eingabe", q.id);
          }
        } catch {
          this.setFlash("error", "Transkriptions-Endpunkt nicht erreichbar.", "eingabe", q.id);
        } finally {
          this.ui.voiceState = "idle";
          this.ui.voiceTarget = null;
          this.render();
        }
      };

      recorder.start();
      this.ui.voiceState = "recording";
      this.ui.voiceTarget = field;
      this.ui.flash = null;
      this.render();
    } catch {
      this.stopMediaTracks();
      this.ui.voiceState = "idle";
      this.ui.voiceTarget = null;
      this.setFlash("error", "Mikrofonzugriff wurde verweigert oder kein Mikrofon gefunden.", "eingabe", q.id);
      this.render();
    }
  }

  async loadServerPacks() {
    this.serverPacksReady = false;
    try {
      const listRes = await fetch("/api/packs");
      if (!listRes.ok) return;
      let vollstaendig = true;
      const listData = await listRes.json();
      const metas = Array.isArray(listData.packs) ? listData.packs : [];
      const loaded = [];
      for (const m of metas) {
        if (!m?.paketId) continue;
        const r = await fetch(`/api/packs/${encodeURIComponent(m.paketId)}`);
        if (!r.ok) {
          vollstaendig = false;
          continue;
        }
        const d = await r.json();
        if (d.ok && d.meta && Array.isArray(d.questions)) {
          loaded.push({
            meta: d.meta,
            bereiche: d.bereiche || [],
            fallstudien: d.fallstudien || [],
            questions: erkenneSerien(d.questions)
          });
        } else {
          vollstaendig = false;
        }
      }
      this.serverPacks = loaded;
      this.serverPacksReady = vollstaendig;
      this.render();
    } catch {
      // Offline / ohne lokalen Server: still ignorieren
    }
  }

  getCaseStudiesMap(examCode) {
    const map = getCaseStudiesForProfile(this.state, examCode, STARTER_PACKS_BY_EXAM);
    for (const pack of this.serverPacks || []) {
      if (pack?.meta?.pruefung && pack.meta.pruefung !== examCode) continue;
      for (const cs of pack.fallstudien || []) {
        if (cs && cs.id) map.set(cs.id, cs);
      }
    }
    return map;
  }

  async syncAgentContext() {
    try {
      const examCode = this.state.activeExam;
      const q = this.session ? getCurrentQuestion(this.session) : null;
      const csMap = this.getCaseStudiesMap(examCode);
      const cs = q && q.fallstudieId ? csMap.get(q.fallstudieId) || null : null;
      const isRevealed = Boolean(this.session && q && this.session.revealed?.[q.id]);
      const ans = this.session && q ? this.session.answers?.[q.id] : null;
      const visibleOrder =
        this.session && q && q.form === "reihenfolge" && Array.isArray(q.schritte)
          ? Array.isArray(ans) && ans.length === q.schritte.length
            ? ans
            : (this.session.orderLayouts || {})[q.id] || []
          : [];
      const payload = {
        view: this.view,
        activeExam: examCode,
        language: this.state.language,
        modus: this.session ? this.session.modus : null,
        questionIndex: this.session ? this.session.currentIndex : 0,
        totalQuestions: this.session ? this.session.questions.length : 0,
        revealed: isRevealed,
        userAnswer: ans ?? null,
        evaluation: this.session && q ? (this.session.revealed?.[q.id] ?? null) : null,
        caseStudy: cs,
        visibleOrder,
        question: q || null
      };
      const res = await fetch("/api/current", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      if (!res.ok) return { ok: false, snapshotToken: null };
      const data = await res.json();
      return { ok: Boolean(data?.ok), snapshotToken: typeof data?.snapshotToken === "string" ? data.snapshotToken : null };
    } catch {
      return { ok: false, snapshotToken: null };
    }
  }

  async sendCurrentQuestionToChat() {
    if (this.ui.anChatSending || !this.session) return;
    const q = getCurrentQuestion(this.session);
    if (!q) return;
    const allowedTargets = new Set(["agy", "claude", "codex", "hermes"]);
    const ziel = allowedTargets.has(this.ui.anChatTarget) ? this.ui.anChatTarget : "agy";

    this.ui.anChatSending = true;
    this.ui.anChatStatus = null;
    this.render();

    try {
      const sync = await this.syncAgentContext();
      if (!sync.ok || !sync.snapshotToken) {
        this.ui.anChatStatus = {
          ok: false,
          status: "fehler",
          questionId: q.id,
          text: "Lokaler Server nicht erreichbar oder kein gültiger Origin-Beleg (ExamTrainer über http://127.0.0.1:4173 öffnen)."
        };
        return;
      }

      const res = await fetch("/api/an-chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "If-Match": sync.snapshotToken
        },
        body: JSON.stringify({ ziel })
      });
      const data = await res.json().catch(() => ({}));
      const status = typeof data.status === "string" ? data.status : res.ok ? "zugestellt" : "fehler";
      const text =
        (typeof data.message === "string" && data.message) ||
        (typeof data.error === "string" && data.error) ||
        (res.ok ? `An ${ziel} gesendet (${status}).` : "Versand fehlgeschlagen.");
      this.ui.anChatStatus = {
        ok: Boolean(data.ok),
        status,
        questionId: q.id,
        text
      };
    } catch {
      this.ui.anChatStatus = {
        ok: false,
        status: "nicht_bestaetigt",
        questionId: q.id,
        text: "Zustellung nicht bestätigt (Verbindungsfehler). Prüfe zuerst den Zielchat; es wird nicht automatisch erneut gesendet."
      };
    } finally {
      this.ui.anChatSending = false;
      this.render();
    }
  }

  applyTheme() {
    document.documentElement.setAttribute("data-theme", this.state.theme);
  }

  stateHasProgress(st) {
    if (!st || typeof st !== "object" || !st.profiles) return false;
    return Object.values(st.profiles).some(
      (p) =>
        p &&
        (Object.keys(p.questionHistory || {}).length > 0 ||
          (p.learningRuns || []).length > 0 ||
          (p.simulationRuns || []).length > 0 ||
          Object.keys(p.trainerNotes || {}).length > 0 ||
          Boolean(p.activeSession))
    );
  }

  async pushServerState() {
    try {
      const res = await fetch("/api/state", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ state: this.state })
      });
      if (res.ok) {
        const data = await res.json().catch(() => ({}));
        if (data?.updatedAt) {
          try {
            this.storage?.setItem?.("examtrainer_state_synced_at", data.updatedAt);
          } catch {
            // ignore
          }
        }
      }
    } catch {
      // Offline / ohne lokalen Server
    }
  }

  scheduleServerStatePush() {
    if (!this.serverStateReady && !this.stateHasProgress(this.state)) return;
    if (this.statePushTimer) clearTimeout(this.statePushTimer);
    this.statePushTimer = setTimeout(() => {
      this.statePushTimer = null;
      this.pushServerState();
    }, 300);
  }

  async syncServerState() {
    try {
      const res = await fetch("/api/state");
      if (!res.ok) {
        this.serverStateReady = true;
        return;
      }
      const data = await res.json();
      const serverState = data?.ok && data.state && typeof data.state === "object" ? data.state : null;
      const serverUpdatedAt = typeof data?.updatedAt === "string" ? data.updatedAt : "";
      const localSyncedAt = this.storage?.getItem?.("examtrainer_state_synced_at") || "";
      const localHas = this.stateHasProgress(this.state);
      const serverHas = this.stateHasProgress(serverState);

      if (serverHas && (!localHas || (serverUpdatedAt && (!localSyncedAt || serverUpdatedAt > localSyncedAt)))) {
        this.state = normalizeState(serverState);
        saveState(this.storage, this.state);
        if (serverUpdatedAt) {
          try {
            this.storage?.setItem?.("examtrainer_state_synced_at", serverUpdatedAt);
          } catch {
            // ignore
          }
        }
        this.applyTheme();
        this.serverStateReady = true;
        this.render();
        return;
      }

      this.serverStateReady = true;
      if (localHas && (!serverHas || !serverUpdatedAt)) {
        await this.pushServerState();
      }
    } catch {
      this.serverStateReady = true;
    }
  }

  persist() {
    const ok = saveState(this.storage, this.state);
    if (!ok) {
      this.setFlash("error", "Lernstand konnte nicht im Browser gespeichert werden (localStorage voll oder gesperrt).");
    }
    this.scheduleServerStatePush();
    return ok;
  }

  /** Ohne ort oben auf der Seite, mit ort beim auslösenden Knopf dieser Frage (#328). */
  setFlash(type, message, ort = null, questionId = null) {
    this.ui.flash = { type, message, ort, questionId };
  }

  /** Neue Meldung am Knopf ins Bild holen, aber nur, wenn sie außerhalb liegt. */
  zeigeNeueMeldung() {
    const meldungen = [this.ui.flash, this.ui.anChatStatus].filter((m) => m?.ort);
    const neu = meldungen.some((m) => !this.gezeigteMeldungen?.includes(m));
    this.gezeigteMeldungen = meldungen;
    if (neu) document.querySelector("[data-meldung]")?.scrollIntoView({ block: "nearest" });
  }

  getAllQuestions(examCode = this.state.activeExam, { respectPortfolio = true } = {}) {
    return getQuestionsForProfile(this.state, examCode, STARTER_PACKS_BY_EXAM, {
      serverPacks: this.serverPacks,
      respectPortfolio
    });
  }

  getActiveQuestions(examCode = this.state.activeExam) {
    const profile = this.state.profiles[examCode];
    const history = profile?.questionHistory || {};
    return this.getAllQuestions(examCode, { respectPortfolio: true }).filter((q) => !history[q.id]?.gemeldetGesperrt);
  }

  /** Falsche Fragen der letzten Durchläufe, auch aus inzwischen ausgeschalteten Sammlungen (#333). */
  getWrongQuestions(examCode = this.state.activeExam) {
    return selectWrongFromRecentRuns(
      this.getAllQuestions(examCode, { respectPortfolio: false }),
      this.state.profiles[examCode]
    );
  }

  stopTimer() {
    if (this.timerHandle !== null) {
      clearInterval(this.timerHandle);
      this.timerHandle = null;
    }
  }

  persistSessionSnapshot() {
    if (!this.session || this.session.finished) return;
    const snap = serializeSession(this.session);
    this.state = saveActiveSessionToState(this.state, this.session.pruefung, snap);
    this.persist();
  }

  /**
   * Setzt die gespeicherte Sitzung fort. Lokale Pakete kommen nach dem Neuladen später an:
   * Fehlen Fragen, wird erst geladen, statt die Liste zu kürzen und so zu speichern (#358).
   */
  async resumeSavedSession() {
    if (this.resuming) return;
    this.resuming = true;
    try {
      const examCode = this.state.activeExam;
      const fehlende = () => {
        const vorhanden = new Set(this.getAllQuestions(examCode, { respectPortfolio: false }).map((q) => q.id));
        return (this.state.profiles[examCode]?.activeSession?.questionIds || []).filter((id) => !vorhanden.has(id)).length;
      };
      if (fehlende() > 0 && !this.serverPacksReady) await this.loadServerPacks();
      if (this.session || this.state.activeExam !== examCode) return;

      const saved = this.state.profiles[examCode]?.activeSession;
      const fehlt = fehlende();
      if (fehlt > 0 && !this.serverPacksReady) {
        this.setFlash("error", `${fehlt} von ${saved.questionIds.length} Fragen sind gerade nicht geladen. Dein Durchlauf bleibt gespeichert. Lade die Seite neu und klicke dann wieder auf „Fortsetzen“.`);
        this.render();
        return;
      }
      const restored = rehydrateSession(saved, this.getAllQuestions(examCode, { respectPortfolio: false }));
      if (!restored) {
        this.state = saveActiveSessionToState(this.state, examCode, null);
        this.persist();
        this.setFlash("error", "Gespeicherte Sitzung konnte nicht wiederhergestellt werden (Fragenpaket eventuell gelöscht).");
        this.render();
        return;
      }
      this.session = restored;
      this.ui.pickedSourceId = null;
      this.ui.showReportForm = false;
      this.ui.flash = null;
      this.view = "session";
      this.startTimer();
      this.render();
    } finally {
      this.resuming = false;
    }
  }

  pauseCurrentSession() {
    if (this.session && !this.session.finished) {
      this.stopTimer();
      this.persistSessionSnapshot();
      this.session = null;
    }
  }

  startTimer() {
    this.stopTimer();
    let lastTick = Date.now();
    let lastSave = lastTick;
    this.timerHandle = setInterval(() => {
      if (!this.session || this.session.finished) {
        this.stopTimer();
        return;
      }
      const now = Date.now();
      const elapsed = Math.floor((now - lastTick) / 1000);
      if (elapsed < 1) return;
      lastTick += elapsed * 1000;
      const delta = this.session.remainingSec === null ? elapsed : Math.min(elapsed, this.session.remainingSec);
      const prevSims = this.state.profiles[this.session.pruefung]?.simulationRuns || [];
      this.session = tickTimer(this.session, delta, prevSims);

      if (this.session.finished && this.session.summary) {
        this.completeAndPersistSession();
        this.render();
        return;
      }

      if (now - lastSave >= 5000) {
        this.persistSessionSnapshot();
        lastSave = now;
      }

      // Leichtgewichtiges Timer-Update ohne Fokusverlust in Formularen
      const learnEl = document.getElementById("learn-elapsed");
      if (learnEl) learnEl.textContent = `${this.session.learnDurationSec} s`;
      const timerEl = document.getElementById("exam-timer");
      if (timerEl && this.session.modus === "simulation") {
        const sec = this.session.remainingSec;
        const m = Math.floor((sec % 3600) / 60);
        const h = Math.floor(sec / 3600);
        const s = sec % 60;
        const pad = (n) => String(n).padStart(2, "0");
        timerEl.textContent = `⏱ ${h > 0 ? `${h}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`}`;
        timerEl.classList.toggle("warn", sec <= 600 && sec > 120);
        timerEl.classList.toggle("critical", sec <= 120);
      }
    }, 1000);
  }

  completeAndPersistSession() {
    this.stopTimer();
    if (!this.session || !this.session.summary) return;
    const qById = Object.fromEntries(this.session.questions.map((q) => [q.id, q]));
    this.state = recordCompletedRun(this.state, this.session.summary, qById, this.session);
    this.state = saveActiveSessionToState(this.state, this.session.pruefung, null);
    this.persist();
    this.lastSummary = this.session.summary;
    this.ui.showWrongReview = false;
    this.ui.selectedRunId = null;
    this.view = "auswertung";
  }

  startNewSession(modus, { domainFilter = "", formFilter = "", count = null, durationMinutes = 35, orderMode = "sammlung", repeatQuestions = null } = {}) {
    const examCode = this.state.activeExam;
    const profileState = this.state.profiles[examCode];
    let pool = this.getActiveQuestions(examCode);

    if (modus === "simulation") {
      // Fragen ohne hinterlegte Lösung oder reine Selbsttest-Bildfragen im Prüfungsmodus nicht automatisch werten
      pool = pool.filter((q) => q.hatLoesung !== false && q.form !== "selbsttest");
    }
    if (domainFilter) pool = pool.filter((q) => q.bereich === domainFilter);
    if (formFilter) pool = pool.filter((q) => q.form === formFilter);
    pool = orderQuestions(pool, orderMode, { questionHistory: profileState.questionHistory || {} });
    if (modus === "simulation") {
      pool = waehlePruefungsfragen(pool, count); // Fallstudien und Ja/Nein-Fälle nur vollständig (#366)
    } else if (count && count > 0 && pool.length > count) {
      pool = pool.slice(0, count);
    }

    if (repeatQuestions) pool = repeatQuestions;
    if (pool.length === 0) {
      this.setFlash("error", "Keine passenden aktiven Fragen für diese Auswahl gefunden.");
      this.render();
      return;
    }

    const seenBeforeIds = new Set(
      Object.entries(profileState.questionHistory || {})
        .filter(([, h]) => (h.versuche || 0) > 0)
        .map(([id]) => id)
    );

    this.session = createSession({
      modus,
      pruefung: examCode,
      questions: pool,
      durationMinutes,
      seenBeforeIds,
      orderMode,
      // Wie im Testcenter liegt die Fallstudie in der Simulation mal vor, mal nach den Einzelfragen (#403)
      caseStudyPosition: (repeatQuestions ? Boolean(pool[0].fallstudieId) : modus === "simulation" && Math.random() < 0.5)
        ? "anfang" : "ende"
    });
    this.persistSessionSnapshot();
    this.ui.pickedSourceId = null;
    this.ui.showReportForm = false;
    this.ui.flash = null;
    this.view = "session";
    this.startTimer();
    this.render();
  }

  startCustomPracticeSession(pool) {
    const examCode = this.state.activeExam;
    const profileState = this.state.profiles[examCode];
    const seenBeforeIds = new Set(
      Object.entries(profileState.questionHistory || {})
        .filter(([, h]) => (h.versuche || 0) > 0)
        .map(([id]) => id)
    );
    this.session = createSession({
      modus: "lernmodus",
      pruefung: examCode,
      questions: pool,
      durationMinutes: 0,
      seenBeforeIds,
      orderMode: "sammlung"
    });
    this.persistSessionSnapshot();
    this.ui.pickedSourceId = null;
    this.ui.showReportForm = false;
    this.ui.flash = null;
    this.view = "session";
    this.startTimer();
    this.render();
  }

  render() {
    const examCode = this.state.activeExam;
    const allQuestions = this.getAllQuestions(examCode, { respectPortfolio: true });
    const activeQuestions = this.getActiveQuestions(examCode);
    const availablePacks = getAvailablePacksForProfile(
      this.state,
      examCode,
      STARTER_PACKS_BY_EXAM,
      this.serverPacks
    );
    const wrongQuestions = this.getWrongQuestions(examCode);
    const caseStudiesMap = this.getCaseStudiesMap(examCode);

    const fokus = typeof document !== "undefined" ? document.activeElement : null;
    const fokusId = ["input-loesungsweg", "input-rueckfrage", "input-learn-search"].includes(fokus?.id) ? fokus.id : null;
    const auswahl = fokusId ? [fokus.selectionStart, fokus.selectionEnd, fokus.scrollTop] : null;
    this.rootEl.innerHTML = renderApp({
      state: this.state,
      view: this.view,
      session: this.session,
      allQuestions,
      reviewQuestions: ["home", "auswertung"].includes(this.view) ? this.getAllQuestions(examCode, { respectPortfolio: false }) : allQuestions,
      activeQuestions,
      availablePacks,
      wrongQuestions,
      caseStudiesMap,
      lastSummary: this.lastSummary,
      ui: this.ui
    });
    mountReader(this.rootEl);
    if (fokusId) {
      const el = document.getElementById(fokusId);
      if (el) {
        el.focus();
        try { el.setSelectionRange(auswahl[0], auswahl[1]); el.scrollTop = auswahl[2]; } catch { /* kein Textfeld */ }
      }
    }
    this.zeigeNeueMeldung();
    this.syncAgentContext();
  }

  bindEvents() {
    this.rootEl.addEventListener("click", (event) => {
      const target = event.target.closest("[data-action]");
      if (!target) return;
      const action = target.dataset.action;
      this.handleAction(action, target);
    });

    this.rootEl.addEventListener("change", (event) => {
      const el = event.target;
      if (el.id === "select-header-exam") {
        this.switchExam(el.value);
      } else if (el.id === "select-learn-domain") {
        this.ui.learnDomain = el.value;
      } else if (el.id === "select-learn-order") {
        this.ui.learnOrder = el.value;
      } else if (el.id === "select-learn-count") {
        this.ui.learnCount = Math.max(0, Number(el.value) || 0);
      } else if (el.id === "select-sim-order") {
        this.ui.simOrder = el.value;
      } else if (el.id === "input-sim-minutes") {
        this.ui.simMinutes = Math.max(1, Number(el.value) || PROFILES[this.state.activeExam].defaultExamMinutes);
      } else if (el.id === "input-sim-count") {
        this.ui.simCount = Number(el.value) >= 1 ? Number(el.value) : null;
      } else if (el.id === "select-trainer-question") {
        this.ui.trainerQuestionId = el.value;
        this.render();
      } else if (el.id === "select-dup-policy") {
        this.ui.dupPolicy = el.value;
      } else if (el.id === "select-an-chat-target") {
        const val = String(el.value || "").toLowerCase();
        if (val === "agy" || val === "claude" || val === "codex" || val === "hermes") {
          this.ui.anChatTarget = val;
          // Auswahl merken, damit ein Neustart nicht wieder auf Antigravity springt.
          try {
            localStorage.setItem("examtrainer_an_chat_target", val);
          } catch {
            // Speichern nicht möglich (privater Modus): Auswahl gilt nur für diese Sitzung.
          }
        }
      } else if (el.id === "chk-auto-reveal-next") {
        this.ui.autoRevealOnNext = Boolean(el.checked);
        try {
          this.storage?.setItem?.("examtrainer_auto_reveal_next", this.ui.autoRevealOnNext ? "1" : "0");
        } catch {
          // ignore storage quota errors
        }
        this.render();
      } else if (el.dataset.action === "choose-gap" && this.session) {
        const q = getCurrentQuestion(this.session);
        const current = { ...(this.session.answers[q.id] || {}) };
        current[el.dataset.gap] = el.value;
        this.session = recordAnswer(this.session, q.id, current).session;
      } else if (el.id === "input-pack-file" && el.files?.[0]) {
        this.readFileAsText(el.files[0], (text) => {
          this.ui.importText = text;
          this.render();
        });
      } else if (el.id === "input-backup-file" && el.files?.[0]) {
        this.readFileAsText(el.files[0], (text) => {
          const res = importBackupJson(this.state, text);
          if (!res.ok) {
            this.setFlash("error", res.error);
          } else {
            this.stopTimer();
            this.session = null;
            this.lastSummary = null;
            this.state = res.state;
            this.persist();
            this.mediaRecorder = null;
    this.mediaStream = null;
    this.audioChunks = [];
    this.applyTheme();
            this.view = "home";
            this.setFlash("success", "Lernstand-Backup erfolgreich wiederhergestellt.");
          }
          this.render();
        });
      }
    });

    this.rootEl.addEventListener("submit", (event) => {
      const form = event.target;
      if (form.id !== "learn-search-form") return;
      const search = form.elements.namedItem("terms");
      const query = search.value.trim();
      if (!query) {
        event.preventDefault();
        search.focus();
        return;
      }
      search.value = query;
      this.ui.learnSearch = query;
      if (event.submitter?.id === "btn-learn-search-tab") return;
      event.preventDefault();
      const url = new URL(form.action);
      url.searchParams.set("terms", query);
      window.open(url.href, "_blank", "popup,noopener,noreferrer,width=900,height=780");
    });

    this.rootEl.addEventListener("input", (event) => {
      if (event.target.id === "input-learn-search") {
        this.ui.learnSearch = event.target.value;
      } else if (event.target.id === "input-pack-json") {
        this.ui.importText = event.target.value;
      } else if (event.target.id === "input-hermes-dir") {
        this.ui.hermesDirPath = event.target.value;
      } else if (event.target.id === "input-loesungsweg" && event.target.dataset.qid) {
        this.ui.loesungsweg[event.target.dataset.qid] = event.target.value;
        const hinweisEl = this.rootEl.querySelector("#loesungsweg-erkannt");
        const frage = this.session ? getCurrentQuestion(this.session) : null;
        if (hinweisEl && frage && frage.id === event.target.dataset.qid) {
          hinweisEl.textContent = erkennungsHinweis(frage, event.target.value, hatAntwort(frage, this.session.answers[frage.id]));
        }
      } else if (event.target.id === "input-rueckfrage" && event.target.dataset.qid) {
        this.ui.rueckfrage[event.target.dataset.qid] = event.target.value;
      }
    });

    this.rootEl.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        if (event.target.id === "input-loesungsweg") {
          event.preventDefault();
          this.submitLoesungsweg();
        } else if (event.target.id === "input-rueckfrage") {
          event.preventDefault();
          this.submitRueckfrage();
        }
      }
    });

    // Drag & Drop für Zuordnung & Reihenfolge (Desktop)
    this.rootEl.addEventListener("dragstart", (event) => {
      const srcBtn = event.target.closest("[data-source-id]");
      if (srcBtn) {
        event.dataTransfer.setData("text/plain", `match:${srcBtn.dataset.sourceId}`);
        this.ui.pickedSourceId = srcBtn.dataset.sourceId;
        return;
      }
      const orderItem = event.target.closest("[data-order-index]");
      if (orderItem) {
        event.dataTransfer.setData("text/plain", `order:${orderItem.dataset.orderIndex}`);
      }
    });

    this.rootEl.addEventListener("dragover", (event) => {
      if (event.target.closest("[data-drop-target]") || event.target.closest("[data-order-index]")) {
        event.preventDefault();
      }
    });

    this.rootEl.addEventListener("drop", (event) => {
      if (!this.session || this.session.finished) return;
      const payload = event.dataTransfer.getData("text/plain") || "";
      const dropTarget = event.target.closest("[data-drop-target]");
      if (dropTarget && payload.startsWith("match:")) {
        event.preventDefault();
        const sourceId = payload.slice(6);
        this.assignMatch(dropTarget.dataset.dropTarget, sourceId);
        return;
      }
      const orderTarget = event.target.closest("[data-order-index]");
      if (orderTarget && payload.startsWith("order:")) {
        event.preventDefault();
        const fromIdx = Number(payload.slice(6));
        const toIdx = Number(orderTarget.dataset.orderIndex);
        this.reorderStep(fromIdx, toIdx);
      }
    });
  }

  readFileAsText(file, onLoad) {
    const reader = new FileReader();
    reader.onload = () => onLoad(String(reader.result || ""));
    reader.onerror = () => {
      this.setFlash("error", "Datei konnte nicht gelesen werden.");
      this.render();
    };
    reader.readAsText(file, "utf-8");
  }

  switchExam(code) {
    if (this.state.activeExam === code) return;
    this.pauseCurrentSession();
    this.state = { ...this.state, activeExam: code };
    this.ui.bewertungen = [];
    this.loadBewertungen();
    this.ui.learnDomain = "";
    this.ui.trainerQuestionId = null;
    this.ui.flash = null;
    this.persist();
    this.view = "home";
    this.render();
  }

  assignMatch(targetId, sourceId) {
    const q = getCurrentQuestion(this.session);
    if (!q || q.form !== "zuordnung") return;
    const current = { ...(this.session.answers[q.id] || {}) };
    current[targetId] = sourceId;
    this.session = recordAnswer(this.session, q.id, current).session;
    this.ui.pickedSourceId = null;
    this.render();
  }

  reorderStep(fromIdx, toIdx) {
    const q = getCurrentQuestion(this.session);
    if (!q || q.form !== "reihenfolge") return;
    const arr = [...(this.session.answers[q.id] || this.session.orderLayouts[q.id] || q.schritte.map((s) => s.id))];
    if (fromIdx < 0 || toIdx < 0 || fromIdx >= arr.length || toIdx >= arr.length || fromIdx === toIdx) return;
    const [moved] = arr.splice(fromIdx, 1);
    arr.splice(toIdx, 0, moved);
    this.session = recordAnswer(this.session, q.id, arr).session;
    this.render();
  }

  handleAction(action, el) {
    switch (action) {
      case "nav": {
        const targetView = el.dataset.view || "home";
        if (this.view === "session" && this.session && !this.session.finished) {
          this.pauseCurrentSession();
        }
        if (this.session?.postExamReview) this.session = null;
        this.view = targetView;
        this.ui.flash = null;
        this.render();
        break;
      }
      case "pause-session":
        this.pauseCurrentSession();
        this.view = "home";
        this.setFlash("success", "Sitzung pausiert und gespeichert — du kannst sie jederzeit auf der Startseite fortsetzen.");
        this.render();
        break;
      case "resume-session":
        this.resumeSavedSession();
        break;
      case "discard-session":
        this.stopTimer();
        this.session = null;
        this.state = saveActiveSessionToState(this.state, this.state.activeExam, null);
        this.persist();
        this.setFlash("success", "Gespeicherte Sitzung verworfen.");
        this.render();
        break;
      case "dismiss-flash":
        this.ui.flash = null;
        this.render();
        break;
      case "select-exam":
        this.switchExam(el.dataset.exam);
        break;
      case "toggle-lang":
        this.state = { ...this.state, language: this.state.language === "de" ? "en" : "de" };
        this.persist();
        this.render();
        break;
      case "toggle-theme":
        this.state = { ...this.state, theme: this.state.theme === "dark" ? "light" : "dark" };
        this.persist();
        this.mediaRecorder = null;
    this.mediaStream = null;
    this.audioChunks = [];
    this.applyTheme();
        this.render();
        break;
      case "start-simulation": {
        const minInput = document.getElementById("input-sim-minutes");
        const cntInput = document.getElementById("input-sim-count");
        const ordInput = document.getElementById("select-sim-order");
        const vorgabe = PROFILES[this.state.activeExam];
        const mins = Math.max(1, Number(minInput?.value || this.ui.simMinutes) || vorgabe.defaultExamMinutes);
        const eingabe = Number(cntInput ? cntInput.value : this.ui.simCount);
        const festeZahl = eingabe >= 1 ? eingabe : null;
        const cnt = festeZahl ?? zufaelligeFragenzahl(vorgabe.examQuestionRange);
        const ord = ordInput?.value || this.ui.simOrder || "zufall";
        this.ui.simMinutes = mins;
        this.ui.simCount = festeZahl;
        this.ui.simOrder = ord;
        this.startNewSession("simulation", { count: cnt, durationMinutes: mins, orderMode: ord });
        break;
      }
      case "start-learn": {
        const ordInput = document.getElementById("select-learn-order");
        const cntInput = document.getElementById("select-learn-count");
        const ord = ordInput?.value || this.ui.learnOrder || "sammlung";
        const cnt = Math.max(0, Number(cntInput?.value ?? this.ui.learnCount) || 0);
        this.ui.learnOrder = ord;
        this.ui.learnCount = cnt;
        this.startNewSession("lernmodus", {
          domainFilter: this.ui.learnDomain,
          orderMode: ord,
          count: cnt > 0 ? cnt : null
        });
        break;
      }
      case "start-wrong": {
        const falsche = this.getWrongQuestions();
        if (falsche.length > 0) this.startNewSession("schwaechen", { repeatQuestions: falsche });
        break;
      }
      case "practice-form":
        this.startNewSession("lernmodus", { formFilter: el.dataset.form });
        break;
      case "choose-single": {
        if (!this.session) break;
        const q = getCurrentQuestion(this.session);
        this.session = recordAnswer(this.session, q.id, el.dataset.key).session;
        this.render();
        break;
      }
      case "toggle-multi": {
        if (!this.session) break;
        const q = getCurrentQuestion(this.session);
        const cur = Array.isArray(this.session.answers[q.id]) ? [...this.session.answers[q.id]] : [];
        const key = el.dataset.key;
        const idx = cur.indexOf(key);
        // Wie im Testcenter: die Zahl der Ankreuzungen ist begrenzt ("Wählen Sie zwei").
        // Dadurch ist Alles-Ankreuzen nicht möglich und es braucht keinen Punktabzug.
        const grenze = Number.isInteger(q.auswahlAnzahl)
          ? q.auswahlAnzahl
          : (q.optionen || []).filter((o) => o && o.richtig).length;
        if (idx >= 0) cur.splice(idx, 1);
        else if (cur.length < grenze) cur.push(key);
        else break; // Grenze erreicht: weitere Auswahl wird nicht übernommen
        this.session = recordAnswer(this.session, q.id, cur).session;
        this.render();
        break;
      }
      case "choose-raster": {
        if (!this.session) break;
        const q = getCurrentQuestion(this.session);
        const cur = { ...(this.session.answers[q.id] || {}) };
        cur[el.dataset.stmt] = el.dataset.val === "true";
        this.session = recordAnswer(this.session, q.id, cur).session;
        this.render();
        break;
      }
      case "pick-match-source":
        this.ui.pickedSourceId =
          this.ui.pickedSourceId === el.dataset.sourceId ? null : el.dataset.sourceId;
        this.render();
        break;
      case "assign-match-target": {
        if (!this.session) break;
        const targetId = el.dataset.targetId;
        if (this.ui.pickedSourceId) {
          this.assignMatch(targetId, this.ui.pickedSourceId);
        } else {
          // Klick ohne ausgewählte Quelle leert den Slot
          const q = getCurrentQuestion(this.session);
          const cur = { ...(this.session.answers[q.id] || {}) };
          delete cur[targetId];
          this.session = recordAnswer(this.session, q.id, cur).session;
          this.render();
        }
        break;
      }
      case "order-move": {
        const idx = Number(el.dataset.index);
        const dir = Number(el.dataset.dir);
        this.reorderStep(idx, idx + dir);
        break;
      }
      case "case-tab":
        if (this.session) {
          this.session = { ...this.session, activeCaseTab: el.dataset.tab };
          this.render();
        }
        break;
      case "toggle-learn":
        if (this.session) {
          this.session = { ...this.session, learnOpen: !this.session.learnOpen };
          this.render();
          if (this.session.learnOpen) this.rootEl.querySelector("#input-learn-search")?.focus();
        }
        break;
      case "toggle-flag":
        if (this.session) {
          const q = getCurrentQuestion(this.session);
          this.session = toggleFlag(this.session, q.id);
          this.render();
        }
        break;
      case "reveal": {
        if (!this.session) break;
        const res = revealCurrentAnswer(this.session);
        if (res.error) {
          this.setFlash("error", res.error, "aktionen", getCurrentQuestion(this.session)?.id);
        } else {
          this.session = res.session;
          const q = getCurrentQuestion(this.session);
          this.state = recordSinglePracticeResult(this.state, this.session.pruefung, q, res.evaluation);
          this.persist();
        }
        this.render();
        break;
      }
      case "retry-question": {
        if (!this.session || this.session.modus === "simulation") break;
        const q = getCurrentQuestion(this.session);
        const nextRev = { ...this.session.revealed };
        delete nextRev[q.id];
        const nextAns = { ...this.session.answers };
        delete nextAns[q.id];
        this.session = { ...this.session, revealed: nextRev, answers: nextAns };
        this.ui.showReportForm = false;
        // #83: frischer Versuch – Entwurf und Statusmeldung weg; frühere Bewertungen erst nach dem Auflösen wieder zeigen.
        delete this.ui.loesungsweg[q.id];
        if (this.ui.anChatStatus?.questionId === q.id) this.ui.anChatStatus = null;
        if (this.ui.flash?.ort) this.ui.flash = null;
        this.render();
        break;
      }
      case "prev-question":
        if (this.session) {
          this.session = navigateTo(this.session, this.session.currentIndex - 1).session;
          this.persistSessionSnapshot();
          this.ui.showReportForm = false;
          this.ui.pickedSourceId = null;
          this.render();
        }
        break;
      case "next-question":
        if (this.session) {
          const q = getCurrentQuestion(this.session);
          const isRevealed = Boolean(q && this.session.revealed?.[q.id]);
          if (this.ui.autoRevealOnNext && this.session.modus !== "simulation" && q && !isRevealed) {
            const res = revealCurrentAnswer(this.session);
            if (!res.error) {
              this.session = res.session;
              this.state = recordSinglePracticeResult(this.state, this.session.pruefung, q, res.evaluation);
              this.persist();
              this.persistSessionSnapshot();
              this.render();
              break;
            }
          }
          this.session = navigateTo(this.session, this.session.currentIndex + 1).session;
          this.persistSessionSnapshot();
          this.ui.showReportForm = false;
          this.ui.pickedSourceId = null;
          this.render();
        }
        break;
      case "series-confirm": {
        if (!this.session) break;
        const wasLast = this.session.currentIndex === this.session.questions.length - 1;
        this.session = confirmSeriesAndAdvance(this.session);
        if (wasLast) {
          this.session = { ...this.session, reviewMode: true, learnOpen: false };
        }
        this.persistSessionSnapshot(); // Sperre sofort sichern, damit Neuladen kein Zurück erlaubt
        this.ui.reviewFilter = "all";
        this.render();
        break;
      }
      case "open-review":
        // Ja/Nein-Fälle haben im Prüfungsmodus wie im Testcenter keine Überprüfungsseite
        if (this.session && !(this.session.modus === "simulation" && getCurrentQuestion(this.session)?.form === "serie")) {
          this.session = { ...this.session, reviewMode: true, learnOpen: false };
          this.render();
        }
        break;
      case "close-review":
        if (this.session) {
          this.session = { ...this.session, reviewMode: false };
          this.render();
        }
        break;
      case "close-section": {
        if (!this.session) break;
        const ok = typeof window === "undefined" || typeof window.confirm !== "function"
          ? true
          : window.confirm("Abschnitt abschließen? Danach können Sie nicht mehr zu den Fragen dieses Abschnitts zurückkehren.");
        if (!ok) break;
        const res = closeCurrentSection(this.session);
        this.session = res.session;
        this.ui.reviewFilter = "all";
        this.persistSessionSnapshot();
        this.render();
        break;
      }
      case "review-filter":
        this.ui.reviewFilter = el.dataset.filter;
        this.render();
        break;
      case "jump-question":
        if (this.session) {
          this.session = navigateTo(this.session, Number(el.dataset.index)).session;
          this.render();
        }
        break;
      case "finish-session": {
        if (!this.session) break;
        const prevSims = this.state.profiles[this.session.pruefung]?.simulationRuns || [];
        this.session = finishSession(this.session, { timedOut: false, previousSimulationRuns: prevSims });
        this.completeAndPersistSession();
        this.render();
        break;
      }
      case "open-run": {
        this.ui.selectedRunId = el.dataset.run;
        this.ui.flash = null;
        this.render();
        break;
      }
      case "practice-run-wrong": {
        // Falsche und teilweise richtige Fragen eines Versuchs neu beantworten, mit Auflösung und Rückfragen
        if (this.view !== "auswertung" || (this.session && !this.session.finished)) break;
        const profile = this.state.profiles[this.state.activeExam];
        const run = [...profile.simulationRuns, ...profile.learningRuns].find((item) => item.id === el.dataset.run);
        const vorhanden = new Map(this.getAllQuestions(this.state.activeExam, { respectPortfolio: false }).map((q) => [q.id, q]));
        const falsche = (run?.versuchsdaten?.fragen || [])
          .filter((item) => !item.richtig)
          .map((item) => vorhanden.get(item.id))
          .filter(Boolean);
        if (profile.activeSession || falsche.length === 0) {
          this.setFlash("error", profile.activeSession
            ? "Schließe zuerst die gespeicherte laufende Sitzung ab."
            : "Die falschen Fragen dieses Versuchs sind gerade nicht verfügbar.");
          this.render();
          break;
        }
        this.startNewSession("lernmodus", { repeatQuestions: falsche });
        break;
      }
      case "review-run-question":
      case "repeat-run": {
        if (this.view !== "auswertung" || (this.session && !this.session.finished)) break;
        const examCode = this.state.activeExam;
        const profile = this.state.profiles[examCode];
        const run = [...profile.simulationRuns, ...profile.learningRuns].find((item) => item.id === el.dataset.run);
        if (!run?.versuchsdaten) break;
        if (action === "repeat-run") {
          if (run.modus !== "simulation") break;
          const questions = new Map(this.getActiveQuestions(examCode)
            .filter((question) => question.hatLoesung !== false && question.form !== "selbsttest")
            .map((question) => [question.id, question]));
          const repeatQuestions = run.versuchsdaten.fragen.map((item) => questions.get(item.id));
          if (profile.activeSession || repeatQuestions.some((question) => !question)) {
            this.setFlash("error", profile.activeSession
              ? "Schließe zuerst die gespeicherte laufende Sitzung ab."
              : "Mindestens eine Frage dieses Versuchs ist im aktiven Fragenpool nicht verfügbar.");
            this.render();
            break;
          }
          this.startNewSession("simulation", {
            repeatQuestions, durationMinutes: run.versuchsdaten.zeitlimitSekunden / 60
          });
          break;
        }
        const item = run.versuchsdaten.fragen.find((entry) => entry.id === el.dataset.question);
        const question = this.getAllQuestions(examCode, { respectPortfolio: false }).find((entry) => entry.id === item?.id);
        if (!question) break;
        const session = createSession({ modus: "lernmodus", pruefung: examCode, questions: [question] });
        this.session = {
          ...session,
          finished: true,
          postExamReview: true,
          answers: { [question.id]: item.antwort },
          revealed: { [question.id]: evaluateAnswer(question, item.antwort) }
        };
        this.ui.selectedRunId = run.id;
        this.ui.anChatStatus = null;
        this.view = "session";
        this.render();
        break;
      }
      case "toggle-wrong-review":
        this.ui.showWrongReview = !this.ui.showWrongReview;
        this.render();
        break;
      case "toggle-report-form":
        this.ui.showReportForm = !this.ui.showReportForm;
        this.render();
        break;
      case "submit-report": {
        if (!this.session) break;
        const q = getCurrentQuestion(this.session);
        const grund = document.getElementById("select-report-reason")?.value || "unklare_formulierung";
        const notiz = document.getElementById("input-report-note")?.value || "";
        this.state = reportQuestionForHermes(this.state, this.session.pruefung, q.id, { grund, notiz });
        this.persist();
        this.ui.showReportForm = false;
        this.setFlash("success", `Frage ${q.id} wurde gemeldet und lokal gesperrt.`);
        this.render();
        break;
      }
      case "unlock-question":
        this.state = unlockReportedQuestion(this.state, this.state.activeExam, el.dataset.qid);
        this.persist();
        this.setFlash("success", `Frage ${el.dataset.qid} wurde wieder entsperrt.`);
        this.render();
        break;
      case "trainer-filter": {
        const f = el.dataset.filter;
        if (f === "nachbessern" || f === "alle" || f === "sicher") {
          this.ui.trainerFilter = f;
          this.render();
        }
        break;
      }
      case "train-trainer-single": {
        const qid = el.dataset.qid;
        const pool = this.getActiveQuestions().filter((item) => item.id === qid);
        if (pool.length === 0) {
          this.setFlash("error", "Diese Frage ist im aktuellen Portfolio nicht aktiv.");
          this.render();
          break;
        }
        this.startCustomPracticeSession(pool);
        break;
      }
      case "train-trainer-questions":
      case "train-trainer-topic": {
        const examCode = this.state.activeExam;
        const topic = el.dataset.topic || "";
        const bewertet = (this.ui.bewertungen || [])
          .filter((e) => e && e.status === "bewertet" && e.bewertung && (!e.exam || e.exam === examCode))
          .sort((a, b) => String(a.bewertung.bewertetAm || "").localeCompare(String(b.bewertung.bewertetAm || "")));
        const neueste = new Map();
        for (const e of bewertet) if (e.questionId) neueste.set(e.questionId, e);
        const filtered = [...neueste.values()]
          .filter((e) =>
            topic
              ? (e.bewertung.thema || "Sonstiges") === topic
              : e.bewertung.urteil !== "richtig" || e.bewertung.tiefe <= 2
          )
          .sort((a, b) => a.bewertung.tiefe - b.bewertung.tiefe);
        const qMap = new Map(this.getActiveQuestions().map((q) => [q.id, q]));
        const pool = filtered.map((e) => qMap.get(e.questionId)).filter(Boolean);
        if (pool.length === 0) {
          this.setFlash("error", "Keine passenden Fragen im aktiven Portfolio gefunden.");
          this.render();
          break;
        }
        this.startCustomPracticeSession(pool);
        break;
      }
      case "save-trainer": {
        const qid = el.dataset.qid;
        const q = this.getActiveQuestions().find((item) => item.id === qid);
        if (!q) break;
        const text = document.getElementById("input-trainer-text")?.value || "";
        if (text.trim().length < 20) {
          this.setFlash("error", "Bitte formuliere mindestens einen kurzen eigenen Erklärsatz (≥ 20 Zeichen).");
          this.render();
          return;
        }
        const checked = [...this.rootEl.querySelectorAll(".trainer-check:checked")].map((c) =>
          Number(c.dataset.kpIndex)
        );
        this.state = saveTrainerExplanation(this.state, this.state.activeExam, q, {
          erklaerung: text,
          abgehakteKernpunkte: checked
        });
        this.persist();
        this.setFlash("success", `Trainer-Erklärung für ${q.id} gespeichert (fließt in Stufe 3/4 ein).`);
        this.render();
        break;
      }
      case "load-sample-ai200":
        this.ui.importText = JSON.stringify(SAMPLE_AI200_PACK, null, 2);
        this.ui.importErrors = [];
        this.render();
        break;
      case "toggle-portfolio-pack": {
        const packId = el.dataset.packId;
        this.state = togglePackInPortfolio(this.state, this.state.activeExam, packId);
        this.persist();
        this.render();
        break;
      }
      case "self-rate": {
        if (!this.session) break;
        const q = getCurrentQuestion(this.session);
        if (!q || q.form !== "selbsttest") break;
        const val = el.dataset.val === "gewusst" ? "gewusst" : "nicht_gewusst";
        this.session = recordAnswer(this.session, q.id, val).session;
        const rev = revealCurrentAnswer(this.session);
        if (!rev.error) {
          this.session = rev.session;
          this.state = recordSinglePracticeResult(this.state, this.session.pruefung, q, rev.evaluation);
          this.persist();
        }
        this.render();
        break;
      }
      case "send-an-chat": {
        this.sendCurrentQuestionToChat();
        break;
      }
      case "submit-loesungsweg": {
        this.submitLoesungsweg();
        break;
      }
      case "submit-rueckfrage": {
        this.submitRueckfrage();
        break;
      }
      case "toggle-voice": {
        this.toggleVoiceRecording(el.dataset.voiceTarget || "loesungsweg");
        break;
      }
      case "dismiss-an-chat-status": {
        const warBlockiert = this.ui.anChatStatus && this.ui.anChatStatus.ok === false;
        this.ui.anChatStatus = null;
        this.render();
        if (warBlockiert) {
          // Schließen heißt: Zielchat geprüft. Der Server gibt den Knopf wieder frei.
          fetch("/api/an-chat/freigeben", { method: "POST" }).catch(() => {});
        }
        break;
      }
      case "copy-agent-context": {
        const origin = window.location.origin || "http://127.0.0.1:4173";
        fetch("/api/current.md")
          .then((r) => (r.ok ? r.text() : ""))
          .then(async (md) => {
            const text = md
              ? `${md}\n---\nLive-API: ${origin}/api/current.md`
              : `Live-API: ${origin}/api/current.md`;
            if (navigator.clipboard?.writeText) {
              await navigator.clipboard.writeText(text);
              this.setFlash("success", "Frage-Kontext + API-Link in die Zwischenablage kopiert — einfach in Antigravity, Claude Code oder Codex einfügen.");
            } else {
              this.setFlash("success", `Live-API erreichbar unter ${origin}/api/current.md`);
            }
            this.render();
          })
          .catch(() => {
            this.setFlash("error", "Konnte Kontext nicht kopieren. Live-API: http://127.0.0.1:4173/api/current.md");
            this.render();
          });
        break;
      }
      case "refresh-current-question": {
        if (!this.session) break;
        const q = getCurrentQuestion(this.session);
        if (!q || !q.paketId || q.paketId.startsWith("starter:")) {
          this.setFlash("success", "Frage ist bereits auf dem aktuellen Stand.");
          this.render();
          break;
        }
        this.loadServerPacks().then(() => {
          if (!this.session) return;
          const freshPool = this.getAllQuestions(this.session.pruefung, { respectPortfolio: false });
          const freshQ = freshPool.find((item) => item.id === q.id);
          if (freshQ) {
            const nextQuestions = this.session.questions.map((item) => (item.id === freshQ.id ? freshQ : item));
            this.session = { ...this.session, questions: nextQuestions };
            this.persistSessionSnapshot();
            this.setFlash("success", "Frage aus lokalem Cache aktualisiert.");
          }
          this.render();
        });
        break;
      }
      case "import-hermes-dir": {
        const inputEl = document.getElementById("input-hermes-dir");
        const dirPath = (inputEl ? inputEl.value : this.ui.hermesDirPath || "").trim();
        this.ui.hermesDirPath = dirPath;
        this.ui.importingDir = true;
        this.ui.importErrors = [];
        this.render();

        fetch("/api/packs/import-dir", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ dirPath })
        })
          .then((r) => r.json())
          .then(async (data) => {
            this.ui.importingDir = false;
            if (!data.ok) {
              this.ui.importErrors = Array.isArray(data.errors) ? data.errors : [data.error || "Import fehlgeschlagen."];
              this.setFlash("error", "Ordner-Import abgelehnt. Details stehen unter dem Formular.");
            } else {
              await this.loadServerPacks();
              this.setFlash(
                "success",
                `Paket „${data.meta.titel}“ lokal importiert (${data.meta.anzahlFragen} Fragen, ${data.meta.imageCount} Bilder${
                  data.meta.sha256Verified ? `, SHA-256 geprüft: ${data.meta.sha256CheckedFiles} Dateien` : ""
                }).`
              );
            }
            this.render();
          })
          .catch((err) => {
            this.ui.importingDir = false;
            this.setFlash("error", `Lokaler Server nicht erreichbar: ${err.message}`);
            this.render();
          });
        break;
      }
      case "delete-pack": {
        const packId = el.dataset.packId;
        const source = el.dataset.packSource;
        if (!packId) break;
        if (!window.confirm(`Fragenpaket „${packId}“ wirklich vollständig löschen?`)) {
          return;
        }
        this.stopTimer();
        this.session = null;
        if (source === "server-lokal") {
          fetch(`/api/packs/${encodeURIComponent(packId)}`, { method: "DELETE" })
            .then((r) => r.json())
            .then(async (data) => {
              if (!data.ok) {
                this.setFlash("error", data.error || "Paket konnte nicht gelöscht werden.");
              } else {
                await this.loadServerPacks();
                this.setFlash("success", `Lokales Paket „${packId}“ gelöscht.`);
              }
              this.render();
            })
            .catch(() => {
              this.setFlash("error", "Fehler beim Löschen über den lokalen Server.");
              this.render();
            });
        } else {
          this.state = deleteV1PackFromState(this.state, this.state.activeExam, packId);
          this.persist();
          this.setFlash("success", `Paket „${packId}“ gelöscht.`);
          this.render();
        }
        break;
      }
      case "import-pack": {
        const textarea = document.getElementById("input-pack-json");
        const raw = textarea ? textarea.value : this.ui.importText;
        this.ui.importText = raw;

        // Automatische Erkennung: Hermes-v2-JSON direkt an lokalen Server-Store leiten
        let parsedPreview = null;
        try {
          parsedPreview = JSON.parse(raw);
        } catch {
          parsedPreview = null;
        }
        if (parsedPreview && detectPackFormat(parsedPreview) === "hermes-v2") {
          fetch("/api/packs/import-json", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ pack: parsedPreview, exam: this.state.activeExam })
          })
            .then((r) => r.json())
            .then(async (data) => {
              if (!data.ok) {
                this.ui.importErrors = data.errors || [data.error || "Import fehlgeschlagen."];
                this.setFlash("error", "Hermes-v2-Import abgelehnt.");
              } else {
                this.ui.importErrors = [];
                this.ui.importText = "";
                await this.loadServerPacks();
                this.setFlash("success", `Hermes-v2-Paket mit ${data.questionsCount} Fragen lokal importiert.`);
              }
              this.render();
            })
            .catch(() => {
              this.setFlash("error", "Lokaler Server für Hermes-v2-Import nicht erreichbar.");
              this.render();
            });
          break;
        }

        const res = importQuestionPackIntoState(this.state, raw, {
          starterPacksByExam: STARTER_PACKS_BY_EXAM,
          duplicatePolicy: this.ui.dupPolicy,
          requireApproved: true
        });
        if (!res.ok) {
          this.ui.importErrors = res.errors;
          this.setFlash("error", `Import abgelehnt (${res.errors.length} Befund${res.errors.length === 1 ? "" : "e"}). Bestehende Daten unverändert.`);
        } else {
          this.state = res.state;
          this.persist();
          this.ui.importErrors = [];
          this.ui.importText = "";
          this.setFlash(
            "success",
            `${res.importedCount} freigegebene Frage(n) erfolgreich in Profil ${res.examCode} importiert${
              res.skippedCount > 0 ? ` (${res.skippedCount} Duplikat(e) übersprungen)` : ""
            }.`
          );
        }
        this.render();
        break;
      }
      case "export-backup":
        downloadJsonFile(`examtrainer-backup-${new Date().toISOString().slice(0, 10)}.json`, exportBackupJson(this.state));
        this.setFlash("success", "Lernstand-Backup als JSON heruntergeladen.");
        this.render();
        break;
      case "export-hermes":
        downloadJsonFile(
          `examtrainer-hermes-rueckkanal-${this.state.activeExam.toLowerCase()}-${new Date().toISOString().slice(0, 10)}.json`,
          exportHermesFeedbackJson(this.state, this.state.activeExam)
        );
        this.setFlash("success", `Hermes-Rückkanal-Paket für ${this.state.activeExam} heruntergeladen.`);
        this.render();
        break;
      case "reset-profile": {
        const exam = this.state.activeExam;
        if (!window.confirm(`Lernstand (Antwortverlauf, Läufe, Trainer-Notizen) für ${exam} wirklich löschen? Importierte Fragen bleiben erhalten.`)) {
          return;
        }
        this.stopTimer();
        this.session = null;
        const prev = this.state.profiles[exam];
        this.state = {
          ...this.state,
          profiles: {
            ...this.state.profiles,
            [exam]: {
              ...prev,
              questionHistory: {},
              learningRuns: [],
              simulationRuns: [],
              trainerNotes: {},
              flaggedForHermes: []
            }
          }
        };
        this.lastSummary = null;
        this.persist();
        this.setFlash("success", `Lernstand für ${exam} zurückgesetzt.`);
        this.render();
        break;
      }
      default:
        break;
    }
  }
}

const mountEl = document.getElementById("app");
if (mountEl) {
  window.__examTrainerApp = new ExamTrainerApp(mountEl, window.localStorage);
}
