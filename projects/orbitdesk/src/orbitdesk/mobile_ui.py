"""Mobile-First Touch-Wisch-Oberfläche für OrbitDesk (Meilenstein M4b).

Liefert vollständig lokal eingebettetes Dark-Mode HTML/CSS (`render_html`) und
ausgelagertes Vanilla-JS (`render_js` für `/app.js`) – null externe CDNs, voll kompatibel
mit `Content-Security-Policy: script-src 'self'`.

Sicherheitsgrenzen:
- Alle Kartendaten und Statusfelder werden strikt über `textContent` und DOM-Knoten gerendert
  (niemals `innerHTML` mit Nutzdaten → kein DOM-XSS).
- Klickbare Kontext-Links entstehen ausschließlich bei `karte.kontext_link_sicher === true`
  UND `https://github.com/`-Präfix mit `rel="noopener noreferrer"`.
- Das Bearer-Token verbleibt ausschließlich im `sessionStorage` der aktuellen Browser-Sitzung.
"""
from __future__ import annotations


def render_html() -> str:
    """Erzeugt das mobile-first Dark-Mode HTML-Grundgerüst (ohne Inline-Skripte)."""
    return """<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>OrbitDesk Mobile · Decision Deck</title>
  <style>
    :root {
      --bg: #1f1e1d; --card: #262624; --surface: #30302e; --border: #3d3d3a;
      --text: #ececec; --muted: #a3a3a0; --ok: #2ea043; --no: #f85149;
      --edit: #3b82f6; --later: #8b949e; --warn: #d29922;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0; background: var(--bg); color: var(--text);
      font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
      min-height: 100dvh; display: flex; flex-direction: column;
    }
    header {
      padding: 12px 16px; background: var(--card); border-bottom: 1px solid var(--border);
      display: flex; align-items: center; justify-content: space-between; gap: 8px;
    }
    header h1 { margin: 0; font-size: 1rem; font-weight: 600; }
    .pill {
      padding: 3px 10px; border-radius: 999px; font-size: 0.78rem;
      background: var(--surface); color: var(--muted);
    }
    main { flex: 1; padding: 14px 16px 82px; max-width: 560px; width: 100%; margin: 0 auto; }
    .panel { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 16px; }
    .hidden { display: none !important; }
    input, textarea {
      width: 100%; padding: 10px 12px; border-radius: 10px; border: 1px solid var(--border);
      background: var(--surface); color: var(--text); font: inherit;
    }
    button {
      border: 1px solid var(--border); border-radius: 10px; padding: 11px 14px;
      background: var(--surface); color: var(--text); font: inherit; font-weight: 600; cursor: pointer;
    }
    button.primary { background: var(--edit); border-color: var(--edit); color: #fff; }
    button.ok { background: var(--ok); border-color: var(--ok); color: #fff; }
    button.no { background: var(--no); border-color: var(--no); color: #fff; }
    .swipe-stage { position: relative; min-height: 360px; }
    .swipe-card {
      position: relative; background: var(--card); border: 1px solid var(--border);
      border-radius: 16px; padding: 16px; touch-action: none; user-select: none;
      transition: transform 0.18s ease-out;
    }
    .swipe-card.dragging { transition: none; }
    .swipe-badge {
      position: absolute; top: 14px; right: 14px; padding: 6px 12px; border-radius: 8px;
      font-weight: 700; font-size: 0.9rem; opacity: 0; pointer-events: none;
    }
    .meta-row { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 10px; }
    .risk-badge { padding: 3px 8px; border-radius: 6px; font-size: 0.78rem; font-weight: 700; color: #fff; }
    .field-label { font-size: 0.78rem; color: var(--muted); margin: 10px 0 2px; text-transform: uppercase; letter-spacing: .04em; }
    .field-val { margin: 0; line-height: 1.4; white-space: pre-wrap; word-break: break-word; }
    .kontext-wrap { margin-top: 12px; font-size: 0.85rem; color: var(--muted); }
    .kontext-wrap a { color: #58a6ff; text-decoration: underline; }
    .actions { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-top: 14px; }
    .status-bar { margin-top: 10px; font-size: 0.85rem; color: var(--muted); min-height: 1.2em; }
    .list-item { padding: 10px 0; border-bottom: 1px solid var(--border); }
    .list-item:last-child { border-bottom: none; }
    nav.bottom-nav {
      position: fixed; left: 0; right: 0; bottom: 0; background: var(--card);
      border-top: 1px solid var(--border); display: grid; grid-template-columns: 1fr 1fr;
      padding: 8px 12px; gap: 8px;
    }
    nav.bottom-nav button.active { background: var(--edit); border-color: var(--edit); color: #fff; }
    .modal-backdrop {
      position: fixed; inset: 0; background: rgba(0,0,0,.65);
      display: flex; align-items: center; justify-content: center; padding: 16px; z-index: 50;
    }
    .modal-box { width: 100%; max-width: 440px; }
    .modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 10px; }
  </style>
  <script src="/app.js" defer></script>
</head>
<body>
  <header>
    <h1>OrbitDesk · Leitwarte</h1>
    <span id="hdr-lage" class="pill">Nicht verbunden</span>
  </header>

  <main>
    <section id="auth-view" class="panel">
      <h2 style="margin-top:0;font-size:1.05rem;">Mit lokalem Token verbinden</h2>
      <p style="color:var(--muted);font-size:0.9rem;">
        Gib dein OrbitDesk Bearer-Token ein (aus <code>masterwechsel web --token-anzeigen</code>).
        Es wird nur in dieser Browser-Sitzung (<code>sessionStorage</code>) gehalten.
      </p>
      <input id="token-input" type="password" autocomplete="off" placeholder="Bearer-Token einfügen …">
      <div style="margin-top:10px;display:flex;gap:8px;">
        <button id="token-save" class="primary" style="flex:1;">Verbinden</button>
      </div>
      <div id="auth-error" class="status-bar"></div>
    </section>

    <section id="cards-view" class="hidden">
      <div class="swipe-stage">
        <div id="swipe-card" class="swipe-card hidden">
          <div id="swipe-badge" class="swipe-badge"></div>
          <div class="meta-row">
            <strong id="card-meta"></strong>
            <span id="card-risk" class="risk-badge"></span>
          </div>
          <div class="field-label">Was</div>
          <p id="card-was" class="field-val"></p>
          <div class="field-label">Warum</div>
          <p id="card-warum" class="field-val"></p>
          <div class="field-label">Was bleibt unverändert</div>
          <p id="card-unv" class="field-val"></p>
          <div class="field-label">Vorschlag</div>
          <p id="card-vor" class="field-val"></p>
          <div id="card-kontext" class="kontext-wrap"></div>
        </div>
        <div id="empty-card" class="panel hidden" style="text-align:center;padding:36px 16px;color:var(--muted);">
          Alles entschieden — aktuell keine offenen Agenten-Fragen.
        </div>
      </div>

      <div id="card-actions" class="actions hidden">
        <button id="btn-ja" class="ok" title="Shortcut: J">✓ Ja</button>
        <button id="btn-nein" class="no" title="Shortcut: N">✗ Nein</button>
        <button id="btn-anders" class="primary" title="Shortcut: A">✎ Anders</button>
        <button id="btn-spaeter" title="Shortcut: S">⏭ Später</button>
      </div>
      <div id="deck-status" class="status-bar"></div>
    </section>

    <section id="status-view" class="panel hidden">
      <h2 style="margin-top:0;font-size:1.05rem;">Kontingente &amp; Themen</h2>
      <div id="status-quotas"></div>
      <div id="status-topics" style="margin-top:12px;"></div>
      <div id="status-privacy" class="status-bar"></div>
    </section>
  </main>

  <nav id="bottom-nav" class="bottom-nav hidden">
    <button id="tab-cards" class="active">Karten (0)</button>
    <button id="tab-status">Übersicht</button>
  </nav>

  <div id="anders-modal" class="modal-backdrop hidden">
    <div class="panel modal-box">
      <h3 style="margin-top:0;font-size:1rem;">Anders entscheiden – Rückmeldung</h3>
      <textarea id="anders-input" rows="4" placeholder="Kurze Anweisung für den Agenten …"></textarea>
      <div class="modal-actions">
        <button id="anders-cancel">Abbrechen</button>
        <button id="anders-submit" class="primary">Senden</button>
      </div>
    </div>
  </div>
</body>
</html>
"""


def render_js() -> str:
    """Erzeugt das ausgelagerte Vanilla-JS für `/app.js` (strikt `textContent`, echtes Pointer-Dragging)."""
    return r"""(function () {
  "use strict";

  var TOKEN_KEY = "orbitdesk_mobile_token";
  var RISK_COLORS = { Keins: "#2ea043", Gering: "#3fb950", Mittel: "#d29922", Hoch: "#f85149" };

  function readToken() {
    try { return sessionStorage.getItem(TOKEN_KEY) || ""; } catch (_e) { return ""; }
  }
  function writeToken(v) {
    try { sessionStorage.setItem(TOKEN_KEY, v); } catch (_e) {}
  }
  function clearToken() {
    try { sessionStorage.removeItem(TOKEN_KEY); } catch (_e) {}
  }

  var state = {
    token: readToken(),
    karten: [],
    status: null,
    activeTab: "cards",
    dragging: false,
    modalOpen: false,
    busy: false
  };

  function el(id) { return document.getElementById(id); }

  function apiHeaders(isPost) {
    var h = { Authorization: "Bearer " + state.token };
    if (isPost) { h["Content-Type"] = "application/json"; }
    return h;
  }

  function clearNode(node) {
    while (node.firstChild) { node.removeChild(node.firstChild); }
  }

  function showAuth(msg) {
    el("auth-view").classList.remove("hidden");
    el("cards-view").classList.add("hidden");
    el("status-view").classList.add("hidden");
    el("bottom-nav").classList.add("hidden");
    el("hdr-lage").textContent = "Nicht verbunden";
    el("auth-error").textContent = msg || "";
  }

  function showApp() {
    el("auth-view").classList.add("hidden");
    el("bottom-nav").classList.remove("hidden");
    switchTab(state.activeTab);
  }

  function switchTab(tab) {
    state.activeTab = tab;
    el("cards-view").classList.toggle("hidden", tab !== "cards");
    el("status-view").classList.toggle("hidden", tab !== "status");
    el("tab-cards").classList.toggle("active", tab === "cards");
    el("tab-status").classList.toggle("active", tab === "status");
  }

  function renderCard() {
    var count = state.karten.length;
    el("tab-cards").textContent = "Karten (" + count + ")";
    var cardEl = el("swipe-card");
    var emptyEl = el("empty-card");
    var actEl = el("card-actions");

    if (count === 0) {
      cardEl.classList.add("hidden");
      actEl.classList.add("hidden");
      emptyEl.classList.remove("hidden");
      return;
    }
    var k = state.karten[0];
    emptyEl.classList.add("hidden");
    cardEl.classList.remove("hidden");
    actEl.classList.remove("hidden");
    cardEl.style.transform = "";
    el("swipe-badge").style.opacity = "0";

    var sender = k.absender_werkzeug ? " · " + k.absender_werkzeug : "";
    el("card-meta").textContent = k.thema + " · " + k.kategorie + sender;
    var riskEl = el("card-risk");
    riskEl.textContent = "Risiko: " + k.risiko;
    riskEl.style.background = RISK_COLORS[k.risiko] || "#30363d";

    el("card-was").textContent = k.was || "";
    el("card-warum").textContent = k.warum || "";
    el("card-unv").textContent = k.unveraendert || "";
    el("card-vor").textContent = k.vorschlag || "";

    var kontextEl = el("card-kontext");
    clearNode(kontextEl);
    var ref = typeof k.kontext_ref === "string" ? k.kontext_ref.trim() : "";
    if (ref) {
      if (k.kontext_link_sicher === true && /^https:\/\/github\.com\//.test(ref)) {
        var link = document.createElement("a");
        link.href = ref;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = "GitHub-Kontext öffnen: " + ref;
        kontextEl.appendChild(link);
      } else {
        kontextEl.textContent = "Kontext: " + ref;
      }
    }
  }

  function renderStatus() {
    var st = state.status;
    if (!st) { return; }
    el("hdr-lage").textContent = (st.lage || "Status") + " · Offen: " + (st.offene_entscheidungen || 0);

    var qNode = el("status-quotas");
    clearNode(qNode);
    (Array.isArray(st.kontingente) ? st.kontingente : []).forEach(function (k) {
      var row = document.createElement("div");
      row.className = "list-item";
      var title = document.createElement("strong");
      title.textContent = k.name + ": ";
      row.appendChild(title);
      var fenster = Array.isArray(k.fenster) ? k.fenster : [];
      var parts = fenster.filter(function (f) { return f.bekannt; }).map(function (f) {
        return f.name + " " + Math.round(f.prozent) + "%";
      });
      var info = document.createElement("span");
      info.textContent = parts.length ? parts.join(" · ") : (k.fehler || "unbekannt");
      row.appendChild(info);
      qNode.appendChild(row);
    });

    var tNode = el("status-topics");
    clearNode(tNode);
    (Array.isArray(st.themen) ? st.themen : []).forEach(function (t) {
      var row = document.createElement("div");
      row.className = "list-item";
      var title = document.createElement("strong");
      title.textContent = t.thema;
      row.appendChild(title);
      var detail = document.createElement("div");
      detail.style.color = "var(--muted)";
      detail.style.fontSize = "0.85rem";
      detail.textContent = "Master: " + t.master + " · Besitz: " + t.besitz + " · " + (t.aktivitaet || "ruhig");
      row.appendChild(detail);
      tNode.appendChild(row);
    });

    var ds = st.datenschutz_hinweise_anzahl || 0;
    el("status-privacy").textContent = ds > 0 ? ("Datenschutz: " + ds + " Hinweis(e) lokal prüfen") : "";
  }

  function refreshAll() {
    if (!state.token || state.dragging || state.modalOpen || state.busy) { return Promise.resolve(); }
    return Promise.all([
      fetch("/api/entscheidungen", { headers: apiHeaders(false) }),
      fetch("/api/status", { headers: apiHeaders(false) })
    ]).then(function (res) {
      if (res[0].status === 401 || res[1].status === 401) {
        clearToken();
        state.token = "";
        showAuth("Token abgelehnt (401) – bitte prüfen.");
        return;
      }
      return Promise.all([res[0].json(), res[1].json()]).then(function (data) {
        state.karten = (data[0] && Array.isArray(data[0].karten)) ? data[0].karten : [];
        state.status = data[1] || null;
        showApp();
        renderCard();
        renderStatus();
      });
    }).catch(function () {
      el("deck-status").textContent = "Verbindung unterbrochen – versuche erneut …";
    });
  }

  function sendDecision(aktion, feedback) {
    if (state.busy || state.karten.length === 0) { return; }
    var k = state.karten[0];
    state.busy = true;
    var url = aktion === "spaeter"
      ? "/api/entscheidungen/" + encodeURIComponent(k.karte_id) + "/spaeter"
      : "/api/entscheidungen/" + encodeURIComponent(k.karte_id) + "/antworten";
    var payload = aktion === "spaeter" ? {} : { entscheidung: aktion, feedback: feedback || "" };

    fetch(url, {
      method: "POST",
      headers: apiHeaders(true),
      body: JSON.stringify(payload)
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (d) { return { ok: r.ok, data: d }; });
    }).then(function (res) {
      if (!res.ok) {
        el("deck-status").textContent = (res.data && res.data.fehler) || "Fehler beim Speichern.";
      } else {
        el("deck-status").textContent = k.thema + ": " + aktion + " gespeichert.";
      }
      state.busy = false;
      refreshAll();
    }).catch(function () {
      state.busy = false;
      el("deck-status").textContent = "Netzwerkfehler beim Speichern.";
    });
  }

  function openAndersModal() {
    if (state.busy || state.karten.length === 0) { return; }
    state.modalOpen = true;
    el("anders-input").value = "";
    el("anders-modal").classList.remove("hidden");
    el("anders-input").focus();
  }

  function closeAndersModal() {
    state.modalOpen = false;
    el("anders-modal").classList.add("hidden");
  }

  function bindSwipe() {
    var card = el("swipe-card");
    var badge = el("swipe-badge");
    var startX = 0, startY = 0, dx = 0, dy = 0, pid = null;

    card.addEventListener("pointerdown", function (e) {
      if (e.target && e.target.tagName === "A") { return; }
      pid = e.pointerId;
      startX = e.clientX;
      startY = e.clientY;
      dx = 0; dy = 0;
      state.dragging = true;
      card.classList.add("dragging");
      try { card.setPointerCapture(pid); } catch (_e) {}
    });

    card.addEventListener("pointermove", function (e) {
      if (!state.dragging || e.pointerId !== pid) { return; }
      dx = e.clientX - startX;
      dy = e.clientY - startY;
      card.style.transform = "translate(" + dx + "px," + dy + "px) rotate(" + (dx * 0.04) + "deg)";
      if (Math.abs(dx) > Math.abs(dy) && Math.abs(dx) > 28) {
        badge.textContent = dx > 0 ? "✓ JA" : "✗ NEIN";
        badge.style.background = dx > 0 ? "#2ea043" : "#f85149";
        badge.style.opacity = "1";
      } else if (Math.abs(dy) > 28) {
        badge.textContent = dy < 0 ? "✎ ANDERS" : "⏭ SPÄTER";
        badge.style.background = dy < 0 ? "#3b82f6" : "#8b949e";
        badge.style.opacity = "1";
      } else {
        badge.style.opacity = "0";
      }
    });

    function finishDrag() {
      if (!state.dragging) { return; }
      state.dragging = false;
      card.classList.remove("dragging");
      card.style.transform = "";
      badge.style.opacity = "0";
      if (Math.abs(dx) > Math.abs(dy) && Math.abs(dx) > 85) {
        sendDecision(dx > 0 ? "ja" : "nein", "");
      } else if (Math.abs(dy) > 85) {
        if (dy < 0) { openAndersModal(); } else { sendDecision("spaeter", ""); }
      }
    }

    card.addEventListener("pointerup", finishDrag);
    card.addEventListener("pointercancel", finishDrag);
  }

  document.addEventListener("DOMContentLoaded", function () {
    el("token-save").addEventListener("click", function () {
      var tok = (el("token-input").value || "").trim();
      if (!tok) { el("auth-error").textContent = "Bitte Token eingeben."; return; }
      state.token = tok;
      writeToken(tok);
      refreshAll();
    });
    el("tab-cards").addEventListener("click", function () { switchTab("cards"); });
    el("tab-status").addEventListener("click", function () { switchTab("status"); });
    el("btn-ja").addEventListener("click", function () { sendDecision("ja", ""); });
    el("btn-nein").addEventListener("click", function () { sendDecision("nein", ""); });
    el("btn-anders").addEventListener("click", openAndersModal);
    el("btn-spaeter").addEventListener("click", function () { sendDecision("spaeter", ""); });
    el("anders-cancel").addEventListener("click", closeAndersModal);
    el("anders-submit").addEventListener("click", function () {
      var txt = (el("anders-input").value || "").trim();
      if (!txt) { return; }
      closeAndersModal();
      sendDecision("anders", txt);
    });
    document.addEventListener("keydown", function (e) {
      if (!state.token || state.modalOpen || state.activeTab !== "cards") { return; }
      var tag = e.target && e.target.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA") { return; }
      var k = (e.key || "").toLowerCase();
      if (k === "j") { sendDecision("ja", ""); }
      else if (k === "n") { sendDecision("nein", ""); }
      else if (k === "a") { openAndersModal(); }
      else if (k === "s") { sendDecision("spaeter", ""); }
    });
    bindSwipe();
    if (state.token) { refreshAll(); } else { showAuth(""); }
    setInterval(refreshAll, 10000);
  });
})();
"""
