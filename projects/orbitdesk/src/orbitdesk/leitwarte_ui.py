"""OrbitDesk Web: Glaspult im Vordergrund vor Hangar & Orbit (#109, Plan vom 16.12.2026).

`/leitwarte` liefert das HTML-Gerüst, `/leitwarte.js` das Skript (CSP `script-src 'self'`, keine
Inline-Skripte, kein CDN). Daten kommen aus `/api/board` (Bearer-Token aus `sessionStorage`).
Alle Texte werden per `textContent` gesetzt, Links nur mit `https://github.com/`-Adressen.

Umsetzung nach `.hermes/plans/2026-12-16_orbitdesk-zielbild-fotorealistisch.md`:
* **Leitregel (Abschnitt 2):** Reine Software-Engineering-/GitHub-Sprache in allen Beschriftungen:
  `Kontingente (5h / Woche / API-Kosten)`, `Offene Issues`, `Harness`, `Orbi (Superagent)`,
  `In Arbeit · Worktrees`, `Pull Requests · CI-Pipeline`, `Gemergt · Worktree aufräumen`.
* **Kontingente 1:1 aus der alten App (Abschnitt 7):** Alle Fenster je Abo-Harness (`5h` + `Woche`
  bei Claude Code und Codex; `Gemini 5h`, `Gemini Woche`, `GPT/Claude 5h` usw. bei Antigravity)
  sowie `Hermes · API-Kosten` (USD, Budget, Tokens, Warnung/Stopp je Projekt & Modell aus `kosten_budget`).
* **Pult-Aufteilung frontal mittig unten (Abschnitt 5, 5a, 6):**
  Links `Projekte & Offene Issues`, Mitte `Orbi (Superagent)` mit Sprach-Wellenform, Live-Anruf und
  Logs, rechts `In Arbeit · Worktrees`, `Pull Requests · CI-Pipeline` und `Gemergt · Worktree aufräumen`,
  dazu Hover-Kurzinfo, Kondensstreifen und schließbare Detailkarte (`✕` / `Esc`) sowie feste Legende.
"""
from __future__ import annotations


ANMELDETEXT = "Bearer-Token (aus <code>masterwechsel web --token-anzeigen</code>):"


def render_html() -> str:
    """Seite mit Namen „OrbitDesk <Version>“ (die Weboberfläche heißt wie das Programm)."""
    from . import __version__
    from .hermes_kosten import ZEITRAUM_NAMEN
    knoepfe = "".join(f'<button type="button" data-zeitraum="{z}" aria-pressed="{"true" if z == "woche" else "false"}">{name}</button>'
                      for z, name in ZEITRAUM_NAMEN.items())
    return _SEITE.replace("__VERSION__", __version__).replace("__ANMELDETEXT__", ANMELDETEXT).replace("__ZEITRAEUME__", knoepfe)


_SEITE = """<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>OrbitDesk __VERSION__</title>
  <link rel="icon" href="/orbitdesk.ico" sizes="any">
  <style>
    :root {
      --text:#e9f4ff; --muted:#8eb4d6;
      --glas:rgba(8,22,38,.74); --glas-karte:rgba(6,17,31,.70);
      --rand:rgba(110,205,255,.42); --rand-weich:rgba(110,205,255,.20);
      --glanz:rgba(90,195,255,.22);
      --claude:#f0905f; --codex:#46d17a; --agy:#5fb0ff; --hermes:#b98cf5;
      --andere:#8b97a8; --warn:#f5b942; --rot:#ff6b6b;
      --akzent1:#f2a65a; --akzent2:#9f8cf0; --akzent3:#5fb0ff;
    }
    * { box-sizing:border-box; }
    html, body {
      margin:0; height:100%; color:var(--text); background:#030711;
      font-family:"Segoe UI", system-ui, sans-serif; overflow:hidden;
      font-size:clamp(14px, 0.55vw + 6.8px, 18.5px);
    }
    .hidden { display:none !important; }
    #orbit { position:fixed; inset:0; width:100%; height:100%; z-index:0; }
    /* Kontingente in den oberen Ecken ueber der Hallendecke (#186) */
    #leiste-links, #leiste-rechts { position:fixed; top:8px; z-index:6; width:min(420px, 28vw);
      display:flex; flex-direction:column; gap:6px; pointer-events:none; }
    #leiste-links { left:12px; }
    #leiste-rechts { right:54px; align-items:flex-end; }
    #steuerung-knopf { position:fixed; top:8px; right:10px; z-index:7; width:36px; height:36px; font-size:1.15rem; line-height:1;
      color:var(--text); background:rgba(8,18,34,.72); border:1px solid var(--rand); border-radius:10px; cursor:pointer; }
    #fragen-knopf { position:fixed; top:50px; right:10px; z-index:7; width:36px; height:36px; padding:0; font-size:.84rem; font-weight:700; cursor:pointer;
      color:#ffe7b0; background:rgba(60,42,8,.85); border:1px solid var(--warn); border-radius:9px; }
    .verw { display:flex; flex-direction:column; gap:9px; font-size:.86rem; }
    .verw label { display:flex; flex-direction:column; gap:3px; color:var(--muted); font-size:.78rem; }
    .verw input, .verw select, .verw textarea { font:inherit; font-size:.86rem; background:#0b1a2e; color:#e6eefc;
      border:1px solid var(--rand); border-radius:6px; padding:5px 8px; max-width:100%; }
    .verw textarea { min-height:70px; resize:vertical; }
    .verlauf-zeile { display:flex; flex-direction:column; padding:5px 0; border-top:1px solid var(--rand-weich); overflow-wrap:anywhere; }
    .verlauf-zeile a { color:inherit; }
    .verw-karte { border:1px solid var(--rand-weich); border-radius:9px; padding:8px 10px; white-space:pre-line; }
    #steuerung-knopf:hover, #steuerung-knopf:focus-visible { background:rgba(110,205,255,.2); }
    /* Schmale Leiste: Projektzeile und Reiter entfallen (#186) */
    #baum, #orbi .reiter { display:none !important; }
    #orbi-log { display:none !important; }
    /* Projekt-Fokus (#160): Projekt gross, alles andere tritt zurueck */
    #fokus { position:fixed; inset:26px 26px 96px; z-index:20; border-radius:22px; padding:20px 26px 26px;
             display:flex; flex-direction:column; gap:14px; overflow:hidden; }
    #fokus.glas { background:rgba(5,15,29,.96); }      /* Text darunter schien durch (#393) */
    #fokus-kopf { display:flex; justify-content:space-between; align-items:flex-start; gap:16px; }
    #fokus-name { font-size:1.55rem; font-weight:700; letter-spacing:.02em; }
    #fokus-unter { color:var(--muted); font-size:.85rem; margin-top:4px; }
    #fokus-zu { font:inherit; font-size:.78rem; color:var(--text); background:rgba(110,205,255,.14);
                border:1px solid var(--rand); border-radius:999px; padding:6px 14px; cursor:pointer; }
    #fokus-inhalt { flex:1; min-height:150px; overflow:auto; }
    .fokus-raster { display:grid; grid-template-columns:repeat(4, minmax(0,1fr)); gap:14px; align-items:start; }
    @media (max-width:900px) { .fokus-raster { grid-template-columns:repeat(2, minmax(0,1fr)); } }
    .fokus-stufe { font-size:.76rem; font-weight:700; margin:6px 0 0; }
    .fokus-stufe.bereit { color:var(--ok); } .fokus-stufe.loesen { color:var(--warn); } .fokus-stufe.laeuft { color:#8fc4ff; }
    .fokus-karte[draggable="true"] { cursor:grab; }
    .fokus-spalte { display:flex; flex-direction:column; gap:8px; }
    .fokus-spalte h3 { font-size:.72rem; text-transform:uppercase; letter-spacing:.09em; color:var(--muted); margin:0 0 2px; }
    .fokus-karte { border:1px solid var(--rand-weich); border-left:3px solid var(--rand); border-radius:12px;
                   background:var(--glas-karte); padding:9px 11px; }
    .fokus-karte-titel { font-size:.84rem; font-weight:600; line-height:1.3; }
    .fokus-karte-text { font-size:.72rem; color:var(--muted); margin-top:3px; }
    .fokus-leer { color:var(--muted); font-size:.85rem; }
    /* Terminal im Projekt-Fokus (#162) */
    /* #360: laufender Chat, #371: mit Nachrichtenfeld */
    #mitlesen { flex:0 1 52vh; min-height:0; display:flex; flex-direction:column; gap:6px;
      border-top:1px solid var(--rand-weich); padding-top:10px; }
    #mitlesen-kopf { font-size:.78rem; color:var(--muted); overflow-wrap:anywhere; }
    #mitlesen-kopf b { color:var(--text); }
    .ml-auftrag { padding:5px 8px; margin-top:5px; border-left:3px solid currentColor; background:#0b1c2a; }
    .ml-auftrag.eingereiht { color:#8dd3ff; }
    .ml-auftrag.wartet_auf_weckung, .ml-auftrag.unklar { color:var(--warn); }
    .ml-auftrag.begonnen, .ml-auftrag.angekommen { color:var(--ok); }
    #mitlesen-liste { flex:1; min-height:0; overflow:auto; background:#04080f; border:1px solid var(--rand-weich);
      border-radius:10px; padding:10px 12px; font-size:.8rem; line-height:1.45; }
    .ml { white-space:pre-wrap; overflow-wrap:anywhere; margin:0 0 9px; padding-left:10px; border-left:2px solid var(--rand-weich); }
    .ml.nutzer { border-left-color:#ffca81; }
    .ml.agent { border-left-color:#6ecdff; }
    .ml.werkzeug { color:var(--muted); font-size:.72rem; }
    .ml.gedanke { border-left-color:#a78bfa; color:var(--muted); font-size:.74rem; }
    .ml.gedanke summary { cursor:pointer; }
    .ml b { display:block; font-size:.68rem; color:var(--muted); font-weight:600; }
    #chat-senden { display:flex; gap:8px; align-items:flex-end; }
    #chat-text { flex:1; min-width:0; resize:none; font:inherit; font-size:.84rem; line-height:1.4; color:var(--text);
      background:#04080f; border:1px solid var(--rand); border-radius:10px; padding:8px 11px; }
    #chat-text:focus-visible { outline:2px solid #6ecdff; outline-offset:1px; }
    #chat-los, #terminal-auf { font:inherit; font-size:.8rem; color:var(--text); background:rgba(110,205,255,.16);
      border:1px solid var(--rand); border-radius:10px; padding:9px 16px; cursor:pointer; }
    #chat-los:disabled { opacity:.5; cursor:default; }
    #chat-status { min-height:1.2em; font-size:.74rem; color:var(--muted); }
    #chat-status.warn { color:#ffca81; }
    #terminal-auf { align-self:flex-start; font-size:.72rem; padding:4px 10px; background:none; color:var(--muted); }
    #terminal-bereich:not(.auf) { display:none; }
    #terminal-bereich:not(.offen) #terminal-ausgabe, #terminal-bereich:not(.offen) #terminal-eingabe { display:none; }
    #terminal-bereich { border-top:1px solid var(--rand-weich); padding-top:10px; display:flex; flex-direction:column; gap:8px; }
    #terminal-kopf { display:flex; align-items:center; gap:10px; font-size:.78rem; }
    #terminal-kopf select, #terminal-kopf button { font:inherit; color:var(--text); background:rgba(110,205,255,.12);
      border:1px solid var(--rand); border-radius:8px; padding:4px 8px; }
    #terminal-status { color:var(--muted); font-size:.72rem; margin-left:auto; }
    #terminal-ausgabe { margin:0; height:26vh; overflow:auto; background:#04080f; border:1px solid var(--rand-weich);
      border-radius:10px; padding:10px 12px; font-family:Consolas,"Cascadia Mono",monospace; font-size:12px;
      line-height:1.45; color:#d7e9ff; white-space:pre-wrap; }
    #terminal-eingabe { width:100%; font-family:Consolas,"Cascadia Mono",monospace; font-size:13px;
      background:#04080f; color:#d7e9ff; border:1px solid var(--rand); border-radius:8px; padding:8px 10px; }
    #konsole { transition:opacity .25s ease, filter .25s ease, transform .25s ease; }
    body.fokus #konsole { opacity:.12; filter:blur(3px); transform:scale(.985); pointer-events:none; }
    /* 3D-Ebene (#154): liegt zwischen Hintergrund (#orbit, z 0) und Glas-Pult (z >= 2). */
    #orbit3d { position:fixed; inset:0; width:100%; height:100%; z-index:1; pointer-events:none; }

    /* Schwebende Hover-Kurzinfo am Mauszeiger (Shuttle / Kondensstreifen) */
    #kurzinfo {
      position:fixed; z-index:8; pointer-events:none; max-width:380px;
      padding:7px 10px; border-radius:9px; background:rgba(5,15,28,.92);
      border:1px solid var(--rand); box-shadow:0 8px 24px rgba(0,0,0,.65);
      font-size:.73rem; line-height:1.38;
    }
    #kurzinfo button { pointer-events:auto; margin:7px 0 4px; min-height:38px; }
    #kurzinfo b { color:#fff; display:block; margin-bottom:2px; }
    #kurzinfo .worum { margin-bottom:5px; }
    #kurzinfo .commit { padding-left:8px; border-left:2px solid #6ecdff; margin:2px 0; font-variant-numeric:tabular-nums; }
    #kurzinfo .leise { color:var(--muted); }
    .commits { margin-top:9px; max-height:34vh; overflow:auto; }
    .commits summary { cursor:pointer; padding:3px 0; }
    .commits .datei { padding-left:18px; color:var(--muted); font-size:.72rem; overflow-wrap:anywhere; }

    /* Bühne oben (freies Orbit-Panorama + Start-/Landebucht), großes Glaspult unten */
    #ui {
      position:fixed; inset:0; z-index:1; pointer-events:none;
      display:grid; grid-template-rows:clamp(290px, 45vh, 560px) minmax(0,1fr); padding:6px 1.2vw 8px;
    }
    #hangar-buehne {
      position:relative; width:100%; height:100%; pointer-events:none;
      display:grid; grid-template-columns:16% 68% 16%;
    }
    /* #273: Buchten und Fenster geben nur die Flugbahn vor. Die Texte stehen frei: oben zwischen den
       Kontingentkarten, unten im Rand neben dem Pult (--pult-rand misst pultRandMessen). */
    #fenster {
      display:flex; align-items:flex-start; justify-content:space-between; gap:12px;
      padding:6px 20%; font-size:.67rem; letter-spacing:.18em; text-transform:uppercase;
      color:rgba(200,232,255,.78); text-shadow:0 1px 4px #000; text-align:center;
    }
    .station {
      position:fixed; bottom:24vh; width:var(--pult-rand, 0px); padding:0 8px; box-sizing:border-box;
      font-size:.66rem; letter-spacing:.14em; line-height:1.5; text-transform:uppercase; text-align:center;
      color:rgba(200,232,255,.78); text-shadow:0 1px 4px #000;
    }
    #station-start { left:0; }
    #station-lande { right:0; }
    body.pult-breit .station { display:none; }

    /* Frontales Glaspult („Bildschirm im Bildschirm“) groß & skaliert für FHD und QHD */
    #pult-griff { height:8px; margin:-6px auto 2px; width:min(320px, 40%); cursor:ns-resize; border-radius:6px;
      background:linear-gradient(90deg, transparent, rgba(140,220,255,.45), transparent); }
    #konsole {
      pointer-events:auto; position:relative; width:min(1560px, calc(100vw - 300px)); margin:0 auto; min-height:0;
      display:grid; grid-template-rows:auto auto minmax(0,1fr) auto; gap:7px;
      padding:10px 14px 8px; border-radius:16px;
      background:linear-gradient(180deg, rgba(9,24,44,.60) 0%, rgba(5,14,28,.72) 100%);
      border:1px solid var(--rand);
      box-shadow:0 -2px 30px var(--glanz), 0 18px 44px rgba(0,0,0,.78), inset 0 1px 0 rgba(205,240,255,.30);
      backdrop-filter:blur(11px);
    }
    .sparen #konsole { backdrop-filter:none; background:rgba(6,17,33,.9); }
    .glas { background:var(--glas); border:1px solid var(--rand-weich); border-radius:11px; }
    /* #348: Griffe an beiden Raendern ziehen das ganze Pult breiter oder schmaler; es bleibt mittig. */
    #ui { grid-template-columns:minmax(0,1fr); }   /* Spalte waechst nicht mit: gemerkte Breite bleibt im Fenster */
    #konsole { max-width:100%; box-sizing:border-box; }
    /* #352: Das Pult steht unten fest - Ziehen am oberen Griff gibt den Hangar frei. Minimiert bleiben die Überschriften. */
    #konsole { align-self:end; height:100%; max-height:94vh; }   /* gemerkte Höhe: Griff bleibt in kleinen Fenstern im Bild */
    /* #476: nie über die Kontingentkarten - --pult-max misst pultPlatzMessen. */
    #konsole { max-height:min(94vh, var(--pult-max, 94vh)); }
    #pult-griff { touch-action:none; }
    #konsole.klein { height:auto !important; }
    #konsole.klein #konsole-kern .glas > :not(.kappe):not(.spalte), #konsole.klein #spalte-gelandet > :not(.kappe),
    #konsole.klein #legende-unten, #konsole.klein .trenner::after { display:none !important; }
    #konsole.klein .kappe { margin:0; padding:0; border:0; }
    #konsole.klein .voice-box, #konsole.klein .kappe .reiter { display:none; }
    #konsole.klein #orbi { min-height:0 !important; }        /* sonst 320 px in schmalen Fenstern */
    #konsole.klein #detailkarte { top:auto; bottom:calc(100% + 34px); }
    #pult-griff:hover, #pult-griff:focus-visible { background:rgba(160,230,255,.9); outline:none; }
    #pult-knoepfe { position:absolute; right:16px; bottom:calc(100% + 1px); display:flex; gap:4px; z-index:4; }
    #pult-knoepfe button { padding:4px 11px; font-size:.78rem; border-radius:9px 9px 0 0; border:1px solid var(--rand);
      border-bottom:0; background:rgba(9,24,44,.86); color:#d7eeff; cursor:pointer; }
    #stand-neu { font-variant-numeric:tabular-nums; } #stand-neu.warn { color:var(--warn); } #stand-neu:disabled { cursor:default; opacity:.75; }
    #pult-klein, #pult-original { min-width:38px; font-size:.95rem !important; line-height:1; }
    #pult-knoepfe button:hover, #pult-knoepfe button:focus-visible { background:rgba(40,100,160,.95); }
    .pult-rand { position:absolute; top:16px; bottom:16px; width:12px; z-index:6; cursor:ew-resize; touch-action:none; }
    #pult-rand-links { left:-6px; }
    #pult-rand-rechts { right:-6px; }
    .pult-rand::after { content:""; position:absolute; left:4px; top:50%; width:4px; height:84px; transform:translateY(-50%);
      border-radius:4px; background:rgba(140,220,255,.45); }
    .pult-rand:hover::after, .pult-rand:active::after, .pult-rand:focus-visible::after { background:rgba(160,230,255,.95); }
    .pult-rand:focus { outline:none; }
    /* #194: schmaler Bildschirm - Pult wieder breiter, sonst bleibt keine Spalte uebrig. */
    @media (max-width: 980px) { #konsole { width:96vw; } }

    /* Kontingente (5h / Woche / API-Kosten) kompakt: schlanke Marke + Antigravity 2x breit im 2x2-Raster */
    #energie {
      display:flex; align-items:stretch; gap:8px; padding:5px 8px;
      background:rgba(5,15,28,.64); border:1px solid var(--rand-weich); border-radius:11px;
    }
    .marke {
      display:flex; flex-direction:column; justify-content:center; gap:3px; padding-right:8px;
      border-right:1px solid var(--rand-weich); flex:0 0 185px; max-width:195px;
    }
    .marke-kopf { display:flex; align-items:center; justify-content:space-between; gap:6px; }
    .marke h1 { margin:0; font-size:1.0rem; letter-spacing:.04em; color:#d7eeff; }
    .marke h1 span { display:none; }
    #stand { font-size:.76rem; color:var(--muted); line-height:1.25; }
    #fehler { color:var(--rot); font-size:.79rem; grid-row:2; display:flex; gap:8px; align-items:center; }
    #fehler:empty { display:none; }

    #leiste { display:grid; grid-template-columns:1fr 1fr 2fr 1fr; gap:8px; flex:1; min-width:0; }
    .kont {
      padding:5px 9px; border-radius:9px; background:rgba(8,24,44,.68);
      border:1px solid rgba(110,195,255,.22); display:flex; flex-direction:column; gap:3px; min-width:0;
    }
    .kont-balken-grid { display:grid; grid-template-columns:1fr 1fr; gap:4px 12px; }
    .kont-spalte { display:flex; flex-direction:column; gap:3px; min-width:0; }
    .kont-titel {
      display:flex; justify-content:space-between; align-items:center; gap:6px;
      font-size:.86rem; font-weight:700;
    }
    .kont-neu { font:inherit; font-size:.72rem; font-weight:400; color:var(--muted); background:rgba(120,180,240,.08);
      border:1px solid rgba(120,180,240,.28); padding:1px 8px; border-radius:6px; cursor:pointer; white-space:nowrap;
      pointer-events:auto; }   /* die Leiste selbst laesst Klicks zur Buehne durch */
    .kont-neu:hover, .kont-neu:focus-visible { color:var(--text); background:rgba(120,180,240,.16); }
    .kont-neu.alt { color:var(--warn); }
    .kont-neu:disabled { cursor:default; opacity:.75; }
    .kont-zeit { font-size:.72rem; color:var(--muted); font-weight:400; white-space:nowrap; }
    .fenster-zeile { display:flex; flex-direction:column; gap:2px; margin-top:1px; }
    .fenster-kopf { display:flex; justify-content:space-between; gap:6px; font-size:.78rem; }
    .fenster-name { color:#c9e4ff; font-weight:600; }
    .fenster-wert { color:var(--muted); font-variant-numeric:tabular-nums; }
    .balken { height:6px; border-radius:4px; background:rgba(255,255,255,.10); overflow:hidden; }
    .fuellung { height:100%; border-radius:4px; }
    .fenster-reset { font-size:.71rem; color:var(--muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
    .kont { pointer-events:auto; }      /* #507: die Leiste laesst Tipps zur Buehne durch, ihre Karten nicht */
    .kont.klickbar { cursor:pointer; } .kont.klickbar:hover { background:rgba(120,190,255,.10); }
    /* #507: Zeitspannen wie in der Hermes-Erweiterung: ein Knopf schaltet weiter, ▾ zeigt alle */
    .kosten-schalter { display:inline-flex; gap:2px; flex:none; }
    .kosten-schalter .kosten-weiter { border-radius:8px 3px 3px 8px; } .kosten-schalter .kosten-weiter:last-child { border-radius:8px; }
    .kosten-wahl { font:inherit; font-size:.92em; width:24px; appearance:none; text-align:center; cursor:pointer; color:transparent; padding:1px 0;
      border:1px solid rgba(110,205,255,.4); border-radius:3px 8px 8px 3px; background:linear-gradient(45deg,transparent 50%,#8dd3ff 50%) calc(50% - 2px) 55%/5px 5px no-repeat,
      linear-gradient(135deg,#8dd3ff 50%,transparent 50%) calc(50% + 3px) 55%/5px 5px no-repeat, rgba(110,205,255,.14); }
    .kosten-wahl option { color:#e4f2ff; background:#0b1c2f; }
    .kosten-reihe { display:flex; flex-wrap:wrap; align-items:center; gap:3px 8px; } .kosten-reihe .kont-zeit { flex:1 1 auto; } .kosten-reihe .kont-knopf { flex:none; }
    .kosten-zeit { display:flex; flex-wrap:wrap; align-items:center; gap:4px 8px; margin-top:5px; font-size:.76rem; }
    .kosten-zeit .kosten-weiter { padding:3px 10px; } .kosten-zeit .kosten-wahl { width:30px; } .kosten-zeit.eigen .kosten-weiter { background:#2f7fb5; border-color:#8dd3ff; }
    .kosten-chat { cursor:pointer; } .kosten-chat:hover { background:rgba(120,190,255,.08); }
    .kosten-auf { font:inherit; color:inherit; background:none; border:0; padding:0; text-align:left; cursor:pointer; overflow-wrap:anywhere; }
    .kosten-auf::before { content:"▸ "; color:#8dd3ff; } .kosten-auf[aria-expanded="true"]::before { content:"▾ "; }
    .kosten-chat .balken { margin-top:5px; max-width:260px; }
    .kosten-mehr > td { background:rgba(4,14,27,.55); } #kosten-liste .kosten-mehr th { position:static; background:none; }
    .kosten-projekte {
      max-height:54px; overflow:auto; display:flex; flex-direction:column; gap:2px;
      font-size:.75rem; color:var(--muted); border-top:1px solid rgba(120,190,255,.14); padding-top:3px;
    }
    .kosten-zeile { display:flex; justify-content:space-between; gap:6px; }
    .kosten-zeile.warn { color:var(--warn); font-weight:600; }
    .kosten-zeile.stopp { color:var(--rot); font-weight:700; }

    /* Kompakte Projekt-Auswahl als Dropdown (keine Scrollleiste mehr) + Limit-Status daneben */
    #baum {
      display:flex; align-items:center; justify-content:space-between; gap:10px; padding:4px 10px;
      background:rgba(5,15,28,.52); border-radius:9px; border:1px solid rgba(110,195,255,.16);
    }
    .baum-links { display:flex; align-items:center; gap:8px; min-width:0; }
    .baum-label { font-size:.78rem; letter-spacing:.10em; text-transform:uppercase; color:var(--muted); font-weight:700; white-space:nowrap; }
    #projekt-wahl {
      min-width:250px; max-width:440px; padding:4px 10px; border-radius:8px; font:inherit; font-size:.84rem;
      background:rgba(10,28,50,.92); color:var(--text); border:1px solid var(--rand); cursor:pointer;
    }
    #aeste { display:none; }

    /* Pult-Aufteilung (3 luftige Spalten): Links Offene Issues | Mitte Orbi (extra breit) | Rechts Angekommen & Schaufensterrepo */
    #konsole-kern {
      display:grid; grid-template-columns:1.05fr 1.45fr 1.05fr; gap:10px; min-height:0;
    }
    /* #194: Regler fuer das Spaltenverhaeltnis + schlanke Scrollbalken im Superagent-Look */
    /* #194: Spalten wie Tabellenspalten am Trenner ziehen (Fenster im Fenster) */
    /* Feste Zeile: Die ausgeblendete Kopfzeile verschob den Kern sonst aus der Zeile, die den Platz fuellt (#273). */
    #konsole-kern { display:flex; gap:0; min-height:0; }
    #konsole-kern { grid-row:3; } #legende-unten { grid-row:4; }
    #konsole-kern > .glas, #konsole-kern > .spalte { flex:1 1 0; min-width:0; }
    .trenner { flex:0 0 14px; cursor:col-resize; position:relative; align-self:stretch; z-index:5;
      touch-action:none; }
    .trenner::after { content:""; position:absolute; left:5px; top:4%; bottom:4%; width:3px;
      background:rgba(140,220,255,.30); border-radius:3px; }
    .trenner:hover::after, .trenner:active::after { background:rgba(160,230,255,.75); width:4px; left:4px; }
    #energie { display:none !important; }
    .mini-ecke { position:absolute; top:8px; right:12px; z-index:6; pointer-events:auto; }
    *::-webkit-scrollbar { width:8px; height:8px; }
    *::-webkit-scrollbar-track { background:rgba(10,24,44,.5); border-radius:6px; }
    *::-webkit-scrollbar-thumb { background:linear-gradient(180deg, rgba(120,200,255,.55), rgba(90,160,220,.35));
      border-radius:6px; border:1px solid rgba(140,220,255,.25); }
    *::-webkit-scrollbar-thumb:hover { background:rgba(150,220,255,.7); }
    .kappe {
      display:flex; align-items:center; justify-content:space-between; gap:8px;
      margin:0 0 6px; padding-bottom:5px; border-bottom:1px solid rgba(120,190,255,.22);
      font-size:.80rem; letter-spacing:.08em; text-transform:uppercase; color:#c8e6ff; font-weight:700;
    }
    .kappe-links { display:flex; align-items:center; gap:7px; }
    .kappe-links::before { content:""; width:16px; height:6px; border-radius:3px; background:var(--akzent1); display:inline-block; }
    .kappe .reiter { display:flex; flex-wrap:wrap; gap:5px; } .kappe .reiter button { text-transform:none; letter-spacing:normal; }
    .kappe.b .kappe-links::before { background:var(--akzent2); }
    .kappe.c .kappe-links::before { background:var(--akzent3); }

    #nachtrag { background:#0b1c2f; color:#e4f2ff; border:1px solid #488ebc; border-radius:14px;
      padding:20px; width:min(440px, calc(100vw - 54px)); overflow-wrap:anywhere; }
    /* #375: Hermes-Kosten je Chat */
    .kont-knopf { font:inherit; font-size:.72rem; color:var(--text); background:rgba(110,205,255,.12); cursor:pointer;
      border:1px solid var(--rand); border-radius:8px; padding:3px 9px; align-self:flex-start; }
    #kosten-fenster { background:#0b1c2f; color:#e4f2ff; border:1px solid #488ebc; border-radius:14px; padding:20px 22px;
      width:min(980px, 92vw); max-height:86vh; }
    #kosten-fenster[open] { display:flex; flex-direction:column; gap:12px; }
    #kosten-fenster::backdrop { background:rgba(0,6,14,.72); }
    #kosten-kopf { display:flex; flex-wrap:wrap; gap:10px; align-items:center; }
    #kosten-kopf strong { font-size:1.1rem; margin-right:auto; }
    #kosten-kopf > select, #kosten-kopf > button { font:inherit; font-size:.82rem; color:#e4f2ff; background:#12304b;
      border:1px solid #488ebc; border-radius:9px; padding:7px 11px; }
    #kosten-kopf option { background:#0b1c2f; }
    .kosten-weiter { font:inherit; font-size:.92em; color:var(--text); background:rgba(110,205,255,.14); border:1px solid rgba(110,205,255,.4);
      border-radius:999px; padding:1px 9px; cursor:pointer; white-space:nowrap; }
    #kosten-mehr-zeigen { font:inherit; font-size:.82rem; color:#e4f2ff; background:#12304b; border:1px solid #488ebc; border-radius:8px; margin:10px; padding:8px 14px; cursor:pointer; }
    #kosten-summe { font-size:.86rem; color:#bcd8ef; }
    #kosten-liste { flex:1; min-height:0; overflow:auto; }
    #kosten-liste table { width:100%; border-collapse:collapse; font-size:.82rem; }
    #kosten-liste th { position:sticky; top:0; background:#0b1c2f; text-align:left; color:#8dd3ff; font-weight:600; }
    #kosten-liste th, #kosten-liste td { padding:7px 9px; border-bottom:1px solid rgba(110,195,255,.16); }
    #kosten-liste td:first-child { overflow-wrap:anywhere; }
    #kosten-liste .zahl { text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }
    #nachtrag::backdrop { background:rgba(0,6,14,.72); }
    #nachtrag-ziel { margin:16px 0 4px; color:#8dd3ff; font-weight:600; }
    #nachtrag-branch, #nachtrag-status { color:#bcd8ef; font-size:.86rem; line-height:1.45; }
    #nachtrag label { display:block; margin:18px 0 6px; font-size:.88rem; }
    #nachtrag label[hidden] { display:none; }
    #nachtrag-text { width:100%; box-sizing:border-box; padding:10px; font:inherit; line-height:1.45;
      resize:vertical; background:#071524; color:white; border:1px solid #427697; border-radius:7px; }
    #nachtrag-text:read-only { border-color:#4bc69a; }
    #nachtrag footer { display:flex; flex-wrap:wrap; gap:8px; justify-content:flex-end; }
    #nachtrag button { font:inherit; font-size:.85rem; padding:8px 12px; color:#e4f2ff;
      background:#183753; border:1px solid #427697; border-radius:7px; cursor:pointer; }
    #nachtrag button:disabled { opacity:.55; cursor:default; }
    #nachtrag-ok:not(:disabled) { background:#12639c; border-color:#62bcff; }
    #zuordnen-dialog { color:#e4f2ff; background:#0b1c2f; border:1px solid #488ebc;
      border-radius:14px; padding:20px; width:min(360px, calc(100vw - 54px)); }
    #zuordnen-dialog::backdrop { background:rgba(0,6,14,.68); }
    #zuordnen-dialog p { line-height:1.45; color:#bcd8ef; font-size:.9rem; }
    #zuordnen-wahl { width:100%; padding:8px; background:#112d48; color:white; border:1px solid #427697; border-radius:6px; }
    #zuordnen-dialog form { display:flex; gap:8px; justify-content:flex-end; margin-top:16px; }
    .issue-zahlen { display:flex; flex-wrap:wrap; gap:2px 6px; align-items:center; justify-content:flex-end;
      color:#bcd8ef; font-size:.74rem; font-weight:500; letter-spacing:normal; text-transform:none; }
    #issue-ohne { font-size:inherit; padding:1px 7px; color:#ffca81; } #issue-ohne[hidden] { display:none; }
    #issue-ohne[aria-pressed="true"] { background:#64411f; color:white; }
    .starthinweis { color:var(--muted); font-size:.76rem; line-height:1.35; margin-top:5px; }
    .sperrgrund { color:#ffca81; font-size:.8rem; margin-top:5px; }
    #auftraege-panel { padding:9px 10px; display:flex; flex-direction:column; min-height:0; }
    #dock {
      padding:9px 10px; display:flex; flex-direction:column; gap:8px; min-height:0;
    }
    /* #344: Orbit-Listen als großes Fenster über dem Pult (unter der Detailkarte, z 6). Am unteren Pultrand
       verankert, wächst nach oben bis knapp unter die Kontingentleisten (enden je nach Breite bei 120–135 px). */
    #orbitlisten { position:absolute; z-index:5; left:50%; bottom:8px; transform:translateX(-50%);
      width:min(1180px, calc(100% - 40px)); height:min(720px, calc(100vh - 165px)); min-width:300px; min-height:240px;
      max-width:calc(100% - 16px); max-height:calc(100vh - 165px); resize:both; overflow:hidden; box-sizing:border-box;
      display:flex; flex-direction:column; gap:8px; padding:10px 12px; border-radius:14px;
      background:rgba(6,18,34,.97); border:1px solid var(--rand); box-shadow:0 18px 44px rgba(0,0,0,.8); }
    #orbitlisten.max { left:8px; transform:none; width:calc(100% - 16px) !important;
      height:calc(100vh - 165px) !important; resize:none; }
    .ol-kopf { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
    .ol-kopf strong { font-size:.84rem; letter-spacing:.07em; text-transform:uppercase; color:#d7eeff; }
    .ol-knoepfe { margin-left:auto; display:flex; gap:6px; }
    .ol-reiter { display:none; gap:4px; }
    .ol-reiter button[aria-selected="true"] { background:rgba(110,205,255,.24); border-color:var(--rand); }
    .ol-raster { --ol-links:50%; flex:1; min-height:0; display:grid;
      grid-template-columns:minmax(180px, var(--ol-links)) 12px minmax(180px, 1fr); }
    .ol-raster .spalte { resize:none; overflow:hidden; min-width:0; }
    .ol-raster .liste { flex:1; min-height:0; overflow:auto; }
    #ol-trenner { cursor:col-resize; position:relative; touch-action:none; }
    #ol-trenner::after { content:""; position:absolute; top:0; bottom:0; left:5px; width:2px; border-radius:2px;
      background:rgba(120,190,255,.35); }
    #ol-trenner:hover::after, #ol-trenner:focus-visible::after { background:rgba(160,230,255,.85); width:4px; left:4px; }
    #orbitlisten.schmal .ol-reiter { display:flex; }
    #orbitlisten.schmal .ol-raster { grid-template-columns:minmax(0, 1fr); }
    #orbitlisten.schmal #ol-trenner { display:none; }
    #orbitlisten.schmal[data-reiter="flug"] #ol-schild,
    #orbitlisten.schmal[data-reiter="schild"] #ol-flug { display:none; }
    #schaufenster-box {
      padding:6px 8px; border-radius:9px; background:rgba(12,32,58,.68);
      border:1px solid rgba(95,176,255,.32); display:flex; flex-direction:column; gap:4px;
    }
    #schaufenster-box .sf-titel { font-size:.74rem; font-weight:700; color:#d7eeff; display:flex; justify-content:space-between; gap:6px; }
    #schaufenster-box .sf-text { font-size:.78rem; color:var(--muted); line-height:1.35; }
    .spalte { display:flex; flex-direction:column; min-height:0; flex:1; overflow:auto; }
    .liste { overflow:auto; display:flex; flex-direction:column; gap:7px; padding-right:3px; flex:1; min-height:0; }
    .karte {
      padding:8px 10px; border-radius:9px; background:var(--glas-karte); cursor:pointer;
      border:1px solid rgba(115,195,255,.22); border-left:3px solid var(--andere); font-size:.86rem;
    }
    .karte:hover { border-color:rgba(140,215,255,.48); }
    .karte-kopf { display:flex; justify-content:space-between; align-items:flex-start; gap:6px; }
    .karte .titel { font-weight:600; color:#eef7ff; line-height:1.32; }
    .pill {
      font-size:.68rem; padding:2px 7px; border-radius:999px; letter-spacing:.04em;
      text-transform:uppercase; font-weight:700; white-space:nowrap;
      background:rgba(70,209,122,.18); color:#7ef0a9; border:1px solid rgba(70,209,122,.45);
    }
    .pill.warn { background:rgba(245,185,66,.18); color:#ffd275; border-color:rgba(245,185,66,.45); }
    .pill.rot { background:rgba(255,107,107,.2); color:#ff9e9e; border-color:rgba(255,107,107,.5); }
    .pill.ruht { background:rgba(148,163,184,.16); color:#c3cfdd; border-color:rgba(148,163,184,.4); }
    .pill.blau { background:rgba(95,176,255,.18); color:#9fd2ff; border-color:rgba(95,176,255,.45); }
    .karte .unter { color:var(--muted); font-size:.78rem; margin-top:3px; }
    .karte a { color:#9fd2ff; font-size:.78rem; display:inline-block; margin-top:3px; text-decoration:none; }
    .karte a:hover { text-decoration:underline; }
    .karte.leuchtet { box-shadow:0 0 0 2px #fff, 0 0 18px rgba(130,210,255,.55); }
    #ticker { position:fixed; top:0; left:calc(min(420px, 28vw) + 20px); right:calc(min(420px, 28vw) + 20px); z-index:40; height:28px; overflow:hidden; pointer-events:none;
              background:linear-gradient(90deg, rgba(10,20,40,.0), rgba(14,30,60,.92) 12%, rgba(14,30,60,.92) 88%,
              rgba(10,20,40,0)); border-bottom:1px solid rgba(120,170,230,.35); }
    #ticker span { position:absolute; white-space:nowrap; top:4px; font-size:.86rem; color:#e9f4ff;
                   animation:ticker-lauf 16s linear 1; }
    @keyframes ticker-lauf { from { transform:translateX(100vw); } to { transform:translateX(-100%); } }
    .landereihe { font-size:.78rem; color:var(--muted); border:1px dashed rgba(120,170,230,.35); border-radius:6px;
                  padding:5px 7px; margin:0 0 6px; }
    .landereihe b { color:#cfe3ff; }
    .leer { color:var(--muted); font-size:.84rem; font-style:italic; padding:4px 2px; }
    .gruppe { font-size:.76rem; letter-spacing:.09em; text-transform:uppercase; color:var(--akzent1); margin-top:4px; font-weight:700; }
    .gruppe.projekt { display:flex; flex-wrap:wrap; align-items:center; gap:2px 7px; padding:5px 7px; border-radius:8px; cursor:pointer; }
    .gruppe.projekt:hover, .gruppe.projekt:focus-visible { background:rgba(110,205,255,.1); }
    .gruppe .griff { cursor:grab; opacity:.55; letter-spacing:0; }
    .gruppe .codexziel button { min-height:32px; margin-left:4px; }
    .gruppe .anstoss summary { cursor:pointer; min-height:24px; } .gruppe .anstoss div { margin:2px 0 4px 14px; color:#d8e6ff; }
    .gruppe .warum { flex-basis:100%; text-transform:none; letter-spacing:0; font-weight:500; color:#ffca81; }
    .gruppe .arbeitet { margin-left:auto; text-transform:none; letter-spacing:0; font-weight:500; color:var(--muted); }
    #sp-auftraege .ziel-davor { box-shadow:0 -3px 0 0 var(--akzent1); }
    #sp-auftraege .ziel-danach { box-shadow:0 3px 0 0 var(--akzent1); }
    #sp-auftraege .gezogen { opacity:.45; }
    #issue-ueberblick { color:var(--muted); }

    /* Startleiste & Knöpfe */
    .folge { display:flex; gap:5px; align-items:center; justify-content:flex-end; color:var(--muted); font-size:.72rem; }
    .folge button { line-height:1; padding:4px 8px; }
    .folge button:disabled { opacity:.35; cursor:default; }
    .projektstart { padding:0 7px 6px; }
    .folgeauto { font-size:.78rem; padding:4px 10px; margin:6px 6px 0 0; }
    .start { display:flex; gap:6px; margin-top:6px; flex-wrap:wrap; }
    .start select {
      flex:1; min-width:0; font-size:.80rem; padding:4px 6px; border-radius:6px; color:inherit;
      background:rgba(4,14,28,.88); border:1px solid var(--rand);
    }
    .start button { font-size:.80rem; padding:4px 10px; }
    button {
      padding:6px 11px; border-radius:8px; border:1px solid var(--rand);
      background:rgba(24,62,108,.52); color:var(--text); cursor:pointer; font:inherit; font-size:.84rem;
    }
    button:hover { background:rgba(45,102,168,.65); }
    button.an { background:rgba(95,176,255,.35); }
    .mini-knopf { padding:3px 8px; font-size:.76rem; border-radius:6px; }

    /* Mitte: Orbi (Superagent) mit Sprach-Wellenform, Live-Anruf, Chat & Logs */
    #orbi { padding:9px 10px; display:flex; flex-direction:column; min-height:0; gap:6px; }
    .voice-box { display:flex; align-items:center; gap:6px; flex:1 1 130px; min-width:0; justify-content:flex-end; }
    .voice-box:not(:has(#anruf.an)) #wellenform { display:none; }      /* die Welle gehört zum Anruf */
    .voice-box #vorlesen { font-size:.72rem; padding:3px 8px; letter-spacing:normal; text-transform:none; white-space:nowrap; }
    #vorlesen.an { background:rgba(95,176,255,.3); border-color:#8cc8ff; }
    #diktat { min-width:44px; font-variant-numeric:tabular-nums; }
    #diktat.an { background:rgba(215,58,58,.9); color:#fff; border-color:#ffb0b0; }
    .voice-box #anruf { font-size:.72rem; padding:3px 8px; letter-spacing:normal; text-transform:none; }
    #wellenform { flex:1 1 30px; width:30px; min-width:0; max-width:120px; height:18px; display:block; }
    #orbi-brain { flex:0 1 118px; min-width:0; font:inherit; font-size:.68rem; background:rgba(8,18,34,.72);
      color:var(--text); border:1px solid var(--rand-weich); border-radius:7px; padding:2px 5px; }
    #orbi .kappe { font-size:.72rem; }
    /* #481: alles in einer Zeile; der Abruf meldet sich nur, wenn etwas nicht stimmt (eigene Zeile darunter) */
    #orbi .kappe.orbi-kopf { flex-wrap:wrap; justify-content:flex-start; gap:5px 8px; }
    .orbi-mitte { display:flex; gap:6px; text-transform:none; letter-spacing:normal; }
    .orbi-kopf #signal-abruf { flex-basis:100%; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .orbi-kopf #signal-abruf:not(.warn) { display:none; }
    #orbi { container-type:inline-size; }
    .orbi-kopf .kappe-links { white-space:nowrap; }
    @container (max-width: 330px) { .orbi-kopf .kappe-links::before { display:none; } }
    #signal-abruf { margin-left:auto; color:#98c4da; font-size:.69rem; font-weight:500;
      letter-spacing:normal; text-transform:none; font-variant-numeric:tabular-nums; }
    #chatstand { font-size:.75rem; color:#b8d9f8; padding:4px 9px; max-height:3.6em;
      overflow:auto; background:#0b1c2a; border-bottom:1px solid #26445c; flex:none; }
    #chatstand .aktiv { color:#7ee6c3; }
    #signal-abruf.warn { color:var(--warn); }
    #orbi .kappe-links { font-size:.72rem; letter-spacing:.05em; }
    #orbi .schnell button { font-size:.66rem; padding:2px 6px; }
    #anruf {
      font-weight:700; letter-spacing:.04em; font-size:.84rem; white-space:nowrap;
      background:linear-gradient(90deg, rgba(226,138,52,.88), rgba(245,175,78,.88));
      color:#0c1320; border:1px solid rgba(255,210,130,.75);
    }
    #anruf.an {
      background:linear-gradient(90deg, rgba(215,58,58,.9), rgba(245,98,98,.9));
      color:#fff; border-color:#ffb0b0;
    }
    .anruf-stand {
      font-size:.82rem; padding:5px 9px; border-radius:7px;
      background:rgba(90,200,140,.14); border-left:3px solid #6fdc9c;
    }
    .anruf-stand.spricht { background:rgba(95,176,255,.16); border-left-color:#5fb0ff; }
    #orbi .reiter { display:flex; gap:6px; }
    #orbi .reiter button { flex:1; padding:4px 9px; font-size:.82rem; }
    .schnell { display:flex; gap:5px; overflow-x:auto; scrollbar-width:none; flex:none; }      /* eine Zeile, seitlich wischen */
    .schnell::-webkit-scrollbar { display:none; } .schnell button { flex:none; white-space:nowrap; }
    .schnell button { font-size:.77rem; padding:3px 9px; }
    #orbi-liste, #orbi-log {
      flex:1; overflow:auto; font-size:.88rem; display:flex; flex-direction:column; gap:6px; min-height:0;
    }
    .blase { padding:7px 10px; border-radius:9px; max-width:96%; white-space:pre-wrap; word-break:break-word; line-height:1.38; }
    .blase .zeit { display:block; font-size:.73rem; color:var(--muted); margin-bottom:2px; }
    .blase.ich { align-self:flex-end; background:rgba(40,100,180,.58); }
    .blase.orbi { align-self:flex-start; background:rgba(255,255,255,.08); border:1px solid rgba(120,190,255,.16); }
    .blase.hinweis { border-left:3px solid var(--warn); }
    .blase.wechsel { border-left:3px solid var(--akzent2); background:rgba(159,140,240,.13); font-size:.83rem; }
    .blase a { display:block; margin-top:4px; color:#9fd2ff; }
    .weg { font-size:.75rem; color:var(--muted); margin-top:3px; }
    .quellen { margin-top:5px; font-size:.78rem; color:var(--muted); } .quellen summary { cursor:pointer; color:#9fd2ff; }
    .quellen b { display:block; margin-top:6px; color:var(--text); } .quellen button { font-size:.76rem; padding:2px 8px; margin-top:3px; }
    .trace { font-size:.78rem; color:var(--muted); border-bottom:1px solid rgba(120,190,255,.16); padding:4px 0; }
    .trace b { color:var(--text); font-weight:600; }
    #orbi form { display:flex; gap:6px; }
    #orbi-text {
      flex:1; padding:7px 10px; border-radius:8px; border:1px solid var(--rand);
      background:rgba(4,14,28,.82); color:var(--text); font:inherit; font-size:.88rem; min-width:0;
    }

    /* Schließbare Detailkarte im Pult (Abschnitt 5 / Schritt 2: Klick auf Shuttle oder Karte, ✕ / Esc) */
    #detailkarte {
      position:absolute; right:16px; bottom:10px; z-index:6; width:min(460px, 90vw);
      max-height:calc(100vh - 150px); overflow:auto; overscroll-behavior:contain;
      padding:14px 16px; border-radius:12px; background:rgba(6,18,34,.96);
      border:1px solid var(--rand); box-shadow:0 14px 36px rgba(0,0,0,.78);
    }
    .detail-kopf { display:flex; justify-content:space-between; align-items:flex-start; gap:8px; margin-bottom:6px; }
    .detail-titel { font-weight:700; font-size:.98rem; color:#fff; }
    /* #437: Beschreibung lesen und ändern */
    #detailkarte.breit { width:min(720px, 94vw); }
    #detailkarte.neben { left:var(--neben-links); right:auto; width:var(--neben-breite); }
    .beschr { margin-top:10px; padding-top:8px; border-top:1px solid rgba(120,190,255,.22); font-size:.88rem; line-height:1.5; }
    .beschr > b, .beschr label { display:block; font-size:.74rem; letter-spacing:.04em; color:#8fb8dc; margin-top:8px; }
    .beschr h4 { margin:12px 0 4px; font-size:.95rem; color:#eaf5ff; }
    .beschr p { margin:5px 0; overflow-wrap:anywhere; white-space:pre-line; }
    .beschr a { color:#9fd2ff; }
    .beschr ul, .beschr ol { margin:4px 0; padding-left:20px; }
    .beschr li { margin:2px 0; overflow-wrap:anywhere; }
    .beschr li.haken { list-style:none; margin-left:-18px; }
    .beschr li.fertig { color:var(--muted); }
    .beschr code, .beschr pre { font-family:Consolas,monospace; font-size:.82rem; background:rgba(120,190,255,.1); border-radius:5px; padding:1px 4px; }
    .beschr pre { padding:8px; overflow:auto; white-space:pre; }
    .beschr blockquote { margin:6px 0; padding-left:10px; border-left:3px solid rgba(120,190,255,.4); color:var(--muted); }
    .beschr input, .beschr textarea { width:100%; box-sizing:border-box; font:inherit; color:var(--text); background:rgba(4,14,27,.9);
      border:1px solid var(--rand); border-radius:8px; padding:7px 9px; }
    .beschr textarea { min-height:240px; resize:vertical; line-height:1.45; }
    .beschr .fremd { border:1px solid var(--warn); border-radius:8px; padding:8px 10px; margin:8px 0; }
    #detailkarte > .detail-kopf { position:sticky; top:-14px; z-index:1; margin-top:-14px; padding:14px 0 6px; background:rgb(6,18,34); }
    .kurz { margin:2px 0 8px; font-size:.88rem; line-height:1.42; }
    .kurz b { display:block; margin-top:8px; font-size:.74rem; letter-spacing:.04em; color:#8fb8dc; }
    .kurz ul { list-style:none; margin:2px 0 0; padding:0; }
    .kurz li.fertig { color:var(--muted); }
    .issue-zeit { margin-top:3px; font-size:.74rem; color:#8fb0cc; }
    .worum { margin-top:3px; font-size:.8rem; line-height:1.35; color:#cfe3f5; }
    .detail-zeile { font-size:.86rem; color:var(--muted); margin:5px 0; line-height:1.38; }
    .chatwahl { display:flex; flex-wrap:wrap; gap:7px; align-items:center; padding:10px;
      margin-top:10px; background:#0b1c2a; border:1px solid #335575; border-radius:9px; }
    .chatwahl span { width:100%; font-size:.8rem; color:#b8d9f8; }
    .chatwahl select { max-width:100%; flex:1; padding:6px; background:#142c42; color:#eff6fc; }
    .detail-aktionen { display:flex; gap:7px; flex-wrap:wrap; margin-top:10px; }

    /* #111, #393: Einstellungen und Limit-Frage */
    #limit-frage { grid-row:1; display:flex; gap:8px; align-items:center; flex-wrap:wrap; margin:0; padding:3px 9px;
      border-radius:8px; border:1px solid var(--warn); background:rgba(245,185,66,.12); font-size:.79rem; }
    #einst-projekte { scroll-margin-top:56px; outline:none; }
    #limit-frage > span, #fehler > span { flex:1 1 auto; min-width:0; }
    #limit-frage .hinweis-zu, #fehler .hinweis-zu { flex:0 0 auto; margin-left:auto; }
    #limit-frage.info { border-color:var(--rand); background:rgba(80,160,255,.08); color:var(--muted); }
    #detailkarte.steuerung { width:min(740px, 94vw); max-height:72vh; }
    .steuer-zeile { display:flex; gap:8px; align-items:center; justify-content:space-between; font-size:.86rem;
      padding:5px 0; border-bottom:1px solid rgba(120,160,220,.12); }
    .steuer-zeile select, .steuer-thema select { font-size:.82rem; background:#0b1a2e; color:#e6eefc;
      border:1px solid var(--rand); border-radius:6px; padding:2px 6px; }
    .steuer-thema { display:grid; grid-template-columns:1.1fr 1fr 1fr 1fr .7fr; gap:6px; align-items:center;
      font-size:.84rem; padding:5px 0; border-bottom:1px solid rgba(120,160,220,.10); }
    .steuer-thema.kopf { color:var(--muted); font-size:.76rem; text-transform:uppercase; letter-spacing:.04em; }
    .steuer-thema .akt { grid-column:1 / -1; color:var(--muted); font-size:.76rem; }
    .steuer-zeile input { font:inherit; font-size:.82rem; background:#0b1a2e; color:#e6eefc; border:1px solid var(--rand);
      border-radius:6px; padding:3px 7px; width:170px; }
    .steuer-zeile span > select, .steuer-zeile span > button { margin-left:6px; }
    .einst-abschnitt { margin:14px 0 2px; font-size:.95rem; font-weight:700; }
    .einst-hilfe { display:block; color:var(--muted); font-size:.76rem; }
    .einst-projekt { border:1px solid var(--rand-weich); border-radius:9px; margin:5px 0; padding:6px 10px; font-size:.84rem; }
    .einst-projekt summary, .wartende-prs summary { cursor:pointer; }
    .wartende-prs summary { padding:8px 2px; color:var(--muted); font-size:.82rem; }
    .einst-projekt summary b { margin-right:8px; }
    .einst-projekt summary span { color:var(--muted); font-size:.78rem; }
    .programm-folge { padding:4px 0; }
    .programm-folge .mini-knopf:disabled { opacity:.75; cursor:default; }
    .einst-felder { display:flex; flex-wrap:wrap; gap:8px 16px; padding:8px 0 4px; }
    .einst-felder label { display:flex; flex-direction:column; gap:2px; font-size:.74rem; color:var(--muted); }
    .einst-felder select { font-size:.82rem; background:#0b1a2e; color:#e6eefc; border:1px solid var(--rand); border-radius:6px;
      padding:3px 6px; max-width:230px; }
    #steuer-frage, #fokus-frage { white-space:pre-line; margin:8px 0; padding:9px; border-radius:8px; border:1px solid var(--warn);
      background:rgba(245,185,66,.08); font-size:.85rem; }

    /* Feste Harness-Legende unten am Pult (Abschnitt 4a) */
    #legende-unten {
      display:flex; justify-content:space-between; align-items:center; gap:12px;
      padding:2px 6px 0; font-size:.78rem; color:var(--muted);
    }
    .leg-punkte { display:flex; gap:14px; flex-wrap:wrap; }
    .leg-punkt { display:inline-flex; align-items:center; gap:5px; }
    .leg-punkt i { width:8px; height:8px; border-radius:50%; display:inline-block; }

    #anmelden {
      position:fixed; z-index:10; inset:0; margin:auto; width:350px; height:190px; padding:18px;
      background:rgba(8,22,40,.94);
    }
    #anmelden input {
      width:100%; padding:9px; margin:10px 0; border-radius:8px; border:1px solid var(--rand);
      background:rgba(4,14,30,.9); color:var(--text);
    }

    @media (max-width: 1180px) {
      #ui { grid-template-rows:24vh minmax(0,1fr); overflow:auto; }
      #leiste { grid-template-columns:repeat(2, minmax(150px, 1fr)); }
      #konsole-kern { grid-template-columns:1fr; overflow:auto; }
      #dock { grid-template-columns:1fr; }
      #orbi { min-height:320px; }
    }
    /* #481: Tablet und niedrige Fenster - flacher Streifen auf dem Hangarrahmen, er ragt nicht in den Orbit.
       Tippen auf eine Karte zeigt Reset und Hinweise (.offen). */
    @media (max-height:820px), (max-width:1180px) {
      #leiste-links, #leiste-rechts { top:5px; gap:5px; align-items:stretch; width:calc((100vw - 71px) * .57); }
      #leiste-links { left:8px; width:calc((100vw - 71px) * .43); }
      #leiste-links > .kont, #leiste-rechts > .kont { box-sizing:border-box; width:auto; min-width:0; padding:2px 7px 3px; gap:1px; cursor:pointer; }
      #leiste-links .kont-titel, #leiste-rechts .kont-titel { font-size:.76rem; line-height:1.25; white-space:nowrap; }
      #leiste-links .kont-neu { font-size:.64rem; padding:0 5px; } #leiste-rechts .kont-neu { font-size:.64rem; padding:0 5px; }
      .kont-balken-grid { gap:1px 10px; } .kont-spalte { gap:1px; }
      .fenster-zeile { display:flex; flex-flow:row wrap; align-items:center; gap:0 6px; line-height:1.25; }
      .fenster-kopf { display:contents; font-size:.68rem; }
      .fenster-name, .fenster-wert { font-size:.68rem; white-space:nowrap; }
      .fenster-zeile .balken { flex:1 1 20px; height:4px; } .fenster-wert { order:2; } .fenster-reset { order:3; }
      .wert-lang { display:none; }
      #leiste-rechts .kont-zeit { font-size:.66rem; line-height:1.3; overflow:hidden; text-overflow:ellipsis; }
      .kont:not(.offen) > .fenster-reset:not(:nth-child(2)), .kont:not(.offen) .fenster-zeile .fenster-reset,
      .kont:not(.offen) > .kont-knopf, .kont:not(.offen) > .kosten-projekte { display:none; }
      .kosten-schalter button, .kosten-schalter select { padding-top:0; padding-bottom:0; } .kosten-reihe .kont-knopf { padding:1px 9px; margin:0; }
      .kont.offen { z-index:2; background:rgba(8,24,44,.96); } .kont.offen .fenster-reset { flex-basis:100%; white-space:normal; }
      #fenster { padding-top:60px; }
      /* Pult: volle Breite, schmale Ränder, keine Legende - der Platz gehört Aufgaben und Chat */
      #konsole { width:calc(100vw - 20px); padding:6px 8px 7px; gap:3px; }
      #konsole-kern > .glas { padding:6px 8px; } #legende-unten { display:none; }
      #orbi { min-height:0; gap:4px; }
      #konsole-kern .kappe { font-size:.7rem; letter-spacing:.04em; margin-bottom:2px; padding-bottom:4px; }
      #konsole-kern .kappe-links::before { width:8px; }
      #konsole-kern .kappe button, #konsole-kern .kappe select { font-size:.66rem; padding:2px 6px; }
      .orbi-kopf .voice-box { flex-basis:100px; gap:5px; }
      #orbi-form input, #orbi-form button { padding-top:5px; padding-bottom:5px; }
    }
    @media (min-width:981px) and (max-height:820px), (min-width:981px) and (max-width:1180px) {
      #ui { grid-template-rows:50vh minmax(0,1fr); overflow:hidden; }     /* die obere Haelfte gehoert dem Orbit */
      #leiste-links, #leiste-rechts { flex-direction:row; align-items:flex-start; }
      #leiste-links > .kont, #leiste-rechts > .kont { flex:1 1 0; }
      #leiste-rechts > .kont:first-child { flex-grow:1.5; }
    }
    /* Tablet quer: Kanban links, Chat rechts über die volle Höhe. Untereinander blieben dem Chattext 24 Pixel. */
    @media (min-width:900px) and (max-height:820px) {
      #fokus { inset:14px; padding:14px 18px; }
      #fokus:not(.hidden) { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); grid-template-rows:auto minmax(0,1fr) auto; gap:8px 18px; }
      #fokus-kopf { grid-column:1; } #fokus-wer { max-height:36vh; overflow:auto; }
      #fokus-inhalt { grid-column:1; grid-row:2 / 4; min-height:0; }
      .fokus-raster { grid-template-columns:repeat(2, minmax(0,1fr)); }
      #mitlesen { grid-column:2; grid-row:1 / 3; border-top:0; padding-top:0; }
      #terminal-auf { grid-column:2; grid-row:3; justify-self:start; }
      #terminal-bereich { grid-column:1 / -1; }
    }
    @media (max-height:820px) { #chat-text { height:44px; } }
    @media (max-width:980px) { #fenster { padding-top:112px; } }
  </style>
</head>
<body>
  <canvas id="orbit3d" aria-hidden="true"></canvas>
  <canvas id="orbit" aria-hidden="true"></canvas>
  <div id="leiste-links" aria-label="Kontingente links oben"></div>
  <div id="leiste-rechts" aria-label="Kontingente rechts oben"></div>
  <button id="steuerung-knopf" type="button" aria-label="Einstellungen" title="Einstellungen">⚙</button>
  <button id="fragen-knopf" type="button" class="hidden"></button>
  <div id="kurzinfo" class="hidden" role="tooltip"></div>
  <section id="fokus" class="glas hidden" role="dialog" aria-label="Projekt-Fokus">
    <header id="fokus-kopf">
      <div>
        <div id="fokus-name"></div>
        <div id="fokus-unter"></div>
        <div id="fokus-wer"></div>
      </div>
      <button id="fokus-zu" type="button">Zurück · Esc</button>
    </header>
    <div id="fokus-inhalt"></div>
    <div id="mitlesen" aria-label="Laufender Chat">
      <div id="mitlesen-kopf" role="status"></div>
      <div id="mitlesen-liste" tabindex="0"></div>
      <form id="chat-senden" class="hidden">
        <textarea id="chat-text" rows="2" maxlength="2000" placeholder="Nachricht an diesen Chat …"
                  aria-label="Nachricht an diesen Chat" title="Enter sendet, Umschalt+Enter macht eine neue Zeile"></textarea>
        <button id="chat-los" type="submit" disabled>Senden</button>
      </form>
      <div id="chat-status" role="status"></div>
    </div>
    <button id="terminal-auf" type="button" aria-expanded="false" aria-controls="terminal-bereich">Terminal öffnen</button>
    <div id="terminal-bereich">
      <div id="terminal-kopf">
        <select id="terminal-wahl" aria-label="Programm waehlen">
          <option value="powershell">PowerShell</option>
          <option value="claude">Claude Code</option>
          <option value="codex">Codex</option>
          <option value="agy">Antigravity</option>
          <option value="hermes">Hermes</option>
        </select>
        <button id="terminal-start" type="button">Start</button>
        <button id="terminal-stop" type="button" disabled>Stop</button>
        <span id="terminal-status"></span>
      </div>
      <pre id="terminal-ausgabe" aria-live="polite"></pre>
      <input id="terminal-eingabe" type="text" autocomplete="off" spellcheck="false"
             placeholder="Befehl / Nachricht und Enter" aria-label="Terminal-Eingabe">
    </div>
  </section>

  <div id="ui">
    <div id="hangar-buehne">
      <div id="bucht-start"></div>
      <div id="fenster"><span>Branches in Arbeit</span><span>Pull Requests · CI-Pipeline</span></div>
      <div id="bucht-lande"></div>
    </div>
    <div id="ticker" class="hidden" role="status" aria-live="polite"></div>
    <div id="station-start" class="station">Worktree-<wbr>Start</div>
    <div id="station-lande" class="station">Merge · main</div>

    <div id="konsole">
      <div id="pult-griff" role="separator" aria-orientation="horizontal" tabindex="0" aria-label="Pulthöhe ziehen"
           title="Ziehen ändert die Höhe, ganz nach unten minimiert, Doppelklick setzt zurück"></div>
      <div id="pult-knoepfe">
        <button type="button" id="stand-neu" title="GitHub, Arbeitsordner, Branches und Chats jetzt neu lesen">↻ Aktualisieren</button>
        <button type="button" id="texte-toggle" aria-pressed="false" title="Textkästen an den Shuttles aus- oder einblenden">Texte ausblenden</button>
        <button type="button" id="demo-knopf" aria-pressed="false" title="Zum Spaß: ein Demo-Shuttle startet, fliegt eine Runde mit Loopings und landet. Es ist nur im Bild.">▶ Demo</button>
        <button type="button" id="gelandet-toggle" aria-expanded="true" aria-controls="dock"
                title="Die Spalte „Angekommen“ ein- oder ausblenden">Angekommen ausblenden</button>
        <button type="button" id="pult-klein" aria-expanded="true" aria-controls="konsole-kern"
                aria-label="Minimieren" title="Minimieren: nur die Überschriften zeigen">─</button>
        <button type="button" id="pult-original" aria-label="Vergrößern" title="Vergrößern: Pult bis unter die Kontingente">□</button>
      </div>
      <div id="pult-rand-links" class="pult-rand" role="separator" aria-orientation="vertical" tabindex="0"
           aria-label="Pultbreite am linken Rand ziehen" title="Ziehen ändert die Breite des ganzen Pults, Doppelklick setzt zurück"></div>
      <div id="pult-rand-rechts" class="pult-rand" role="separator" aria-orientation="vertical" tabindex="0"
           aria-label="Pultbreite am rechten Rand ziehen" title="Ziehen ändert die Breite des ganzen Pults, Doppelklick setzt zurück"></div>
      <header id="energie">
        <div class="marke">
          <div class="marke-kopf">
            <h1><span id="hangar-zahl">Hangar</span> <span class="marke-sub">Kontingente &amp; Kosten</span></h1>
          </div>
          <div id="stand">lädt … </div>
        </div>
        <div id="leiste-hidden" class="hidden" aria-hidden="true"></div>
      </header>

      <nav id="baum" aria-label="Projekte">
        <div class="baum-links">
          <span class="baum-label">Projekt</span>
          <select id="projekt-wahl" aria-label="Projekt auswählen"></select>
          <div id="aeste"></div>
        </div>
      </nav>
      <!-- #387: außerhalb der ausgeblendeten Kopf- und Projektzeile, sonst sieht diese Meldungen niemand. -->
      <div id="limit-frage" class="hidden" role="status"></div>
      <div id="fehler" role="status"></div>

      <div id="konsole-kern">
        <section id="auftraege-panel" class="glas">
          <div class="kappe"><span class="kappe-links">Was noch kommt</span>
            <span class="issue-zahlen"><span id="issue-gesamt" aria-live="polite">lädt …</span>
              <span id="issue-ueberblick"></span>
              <button type="button" id="issue-ohne" hidden>Ohne Projekt</button></span></div>
          <div id="sp-auftraege" class="liste"></div>
        </section>

        <aside id="orbi" class="glas" aria-label="Orbi (Superagent)">
          <div class="kappe b orbi-kopf"><span class="kappe-links">Orbi</span>
            <span class="orbi-mitte">
              <button id="laufend-toggle" class="mini-knopf" type="button" aria-haspopup="dialog" aria-expanded="false"
                      aria-controls="orbitlisten" title="Alles Angefangene als Liste öffnen">In Arbeit (0)</button>
            </span>
            <span class="voice-box">
              <canvas id="wellenform" width="240" height="36" aria-hidden="true"></canvas>
              <button id="anruf" type="button" title="Live-Anruf über Mikrofon und Lautsprecher am PC (Telefonmodus)">📞 Anruf</button>
              <button id="vorlesen" type="button" aria-pressed="false" title="Antworten und neue Meldungen vorlesen">🔈 Vorlesen</button>
              <label class="hidden" for="orbi-brain">Gehirn</label>
              <select id="orbi-brain" aria-label="Harness fuer Orbi"></select>
            </span>
            <span id="signal-abruf"></span></div>
          <div id="chatstand" class="hidden" aria-label="Chats außerhalb des Orbits"></div>
          <div id="anruf-stand" class="anruf-stand hidden" role="status" aria-live="polite"></div>
          <div class="reiter">
            <button id="reiter-chat" type="button" class="an">Chat &amp; Meldungen</button>
            <button id="reiter-log" type="button">Flug- &amp; Werkzeug-Log</button>
          </div>
          <div id="schnell" class="schnell">
            <button type="button" data-frage="Was machen alle gerade?">Was machen alle?</button>
            <button type="button" data-frage="Welche Chats arbeiten gerade?">Welche Arbeiten laufen?</button>
            <button type="button" data-frage="Wer hat noch Kontingent?">Wer hat Kontingent?</button>
            <button type="button" data-frage="Welche Chats warten auf mich?">Was wartet auf mich?</button>
            <button type="button" data-frage="Alle wartenden Shuttles fortsetzen" title="Zeigt erst eine Vorschau">Wartende fortsetzen …</button>
          </div>
          <div id="orbi-liste"></div>
          <div id="orbi-log" class="hidden"></div>
          <form id="orbi-form">
            <input id="orbi-text" autocomplete="off" maxlength="2000" placeholder="Orbi fragen oder beauftragen …">
            <button id="diktat" type="button" title="Sprechen, dann prüfen und senden" aria-label="Nachricht sprechen">🎙</button>
            <button type="submit">Senden</button>
          </form>
        </aside>

        <main id="dock" class="glas">
          <section id="spalte-gelandet" class="spalte">
            <div class="kappe">
              <span class="kappe-links">Angekommen</span>
              <span class="reiter" role="tablist" aria-label="Gemergte Aufgaben">
                <button id="ge-offen" type="button" role="tab" aria-selected="true" aria-controls="sp-gelandet" class="an mini-knopf" title="Noch aufzuräumen: Arbeitsordner oder Branch liegt noch auf diesem PC">Aufräumen</button>
                <button id="ge-fertig" type="button" role="tab" aria-selected="false" aria-controls="sp-gelandet" class="mini-knopf">Erledigt</button>
              </span>
            </div>
            <div id="sp-gelandet" class="liste"></div>
          </section>
          <section id="schaufenster-box" aria-label="Schaufensterrepo" class="hidden">
            <div class="sf-titel">
              <span>📦 Schaufensterrepo</span>
              <span id="sf-stand" class="pill blau">bereit</span>
            </div>
            <div id="sf-text" class="sf-text">Geprüfte Änderungen aus dem Lab für das englische Schaufensterrepo (agentic-ai-software-engineering) übernehmen.</div>
            <button id="sf-update" type="button">🚀 Schaufensterrepo-Update vorbereiten</button>
          </section>
        </main>
      </div>

      <section id="orbitlisten" class="glas hidden" role="dialog" aria-modal="false" aria-labelledby="orbitlisten-titel"
               data-reiter="flug">
        <div class="ol-kopf">
          <strong id="orbitlisten-titel">In Arbeit</strong>
          <span class="ol-reiter" role="tablist" aria-label="Liste wählen">
            <button type="button" id="ol-reiter-flug" class="mini-knopf" role="tab" aria-selected="true"
                    aria-controls="ol-flug">Angefangen</button>
            <button type="button" id="ol-reiter-schild" class="mini-knopf" role="tab" aria-selected="false"
                    aria-controls="ol-schild">Vor der Landung</button>
          </span>
          <span class="ol-knoepfe">
            <button type="button" id="ol-max" class="mini-knopf" aria-pressed="false">Maximieren</button>
            <button type="button" id="ol-zu" class="mini-knopf" aria-label="Liste schließen">✕ Schließen</button>
          </span>
        </div>
        <div id="dock-laufend" class="ol-raster">
          <section class="spalte" id="ol-flug" role="tabpanel" aria-labelledby="ol-reiter-flug">
            <div class="kappe b"><span class="kappe-links">Angefangen · noch kein Pull Request</span></div>
            <div id="sp-flug" class="liste"></div>
          </section>
          <div id="ol-trenner" role="separator" aria-orientation="vertical" aria-label="Spaltenbreite ziehen"
               aria-valuemin="20" aria-valuemax="80" aria-valuenow="50" tabindex="0"
               title="Ziehen oder Pfeiltasten ändern die Breite, Doppelklick setzt zurück"></div>
          <section class="spalte" id="ol-schild" role="tabpanel" aria-labelledby="ol-reiter-schild">
            <div class="kappe c"><span class="kappe-links">Vor der Landung · Pull Request offen</span></div>
            <div id="sp-schild" class="liste"></div>
          </section>
        </div>
      </section>

      <div id="detailkarte" class="hidden" role="dialog" aria-label="Details">
        <div class="detail-kopf">
          <div id="detail-titel" class="detail-titel"></div>
          <button id="detail-zu" class="mini-knopf" type="button" title="Schließen (Esc)">✕</button>
        </div>
        <div id="detail-inhalt"></div>
        <div id="detail-aktionen" class="detail-aktionen"></div>
      </div>

      <footer id="legende-unten">
        <div class="leg-punkte">
          <span class="leg-punkt"><i style="background:var(--claude)"></i>Claude Code</span>
          <span class="leg-punkt"><i style="background:var(--codex)"></i>Codex</span>
          <span class="leg-punkt"><i style="background:var(--agy)"></i>Antigravity</span>
          <span class="leg-punkt"><i style="background:var(--hermes)"></i>Hermes (API)</span>
        </div>
        <span>Hover auf Shuttle/Flugbahn = Kurzinfo · Klick = Detailkarte (Esc schließt)</span>
      </footer>
    </div>
  </div>

  <div id="anmelden" class="glas hidden">
    <div>__ANMELDETEXT__</div>
    <input id="token" type="password" autocomplete="off">
    <button id="token-ok" type="button">Verbinden</button>
  </div>
  <dialog id="nachtrag" aria-labelledby="nachtrag-titel">
    <strong id="nachtrag-titel">Nachtrag über Orbi</strong>
    <div id="nachtrag-ziel"></div>
    <div id="nachtrag-branch"></div>
    <label for="nachtrag-text">Frage oder ergänzendes Kriterium</label>
    <textarea id="nachtrag-text" rows="5" maxlength="2000" autocomplete="off"></textarea>
    <p id="nachtrag-status" role="status"></p>
    <footer><button type="button" id="nachtrag-ende">Abbrechen</button>
      <button type="button" id="nachtrag-zurueck" hidden>Bearbeiten</button>
      <button type="button" id="nachtrag-ok">Ziel prüfen</button></footer>
  </dialog>
  <dialog id="kosten-fenster" aria-labelledby="kosten-titel">
    <div id="kosten-kopf"><strong id="kosten-titel">Hermes-Kosten je Chat</strong>
      <span id="kosten-zeitwahl"></span>
      <div id="kosten-zeitraum" hidden>
        __ZEITRAEUME__</div>
      <select id="kosten-ordnung" aria-label="Sortierung"><option value="usd">Teuerste zuerst</option>
        <option value="zuletzt">Neueste zuerst</option></select>
      <button type="button" id="kosten-zu">Schließen</button></div>
    <div id="kosten-summe" role="status"></div>
    <div id="kosten-liste" tabindex="0" aria-label="Kosten je Chat"></div>
    <small>Der Knopf unter jedem Chat dreht nur dessen Zeitspanne. Euro: mit 5,5 % Servicegebühr und 19 % Umsatzsteuer, zum Tageskurs der Europäischen Zentralbank. Dollar: reine Nutzung. Abgerechnete Aufrufe zählen mit dem echten Betrag, die übrigen sind geschätzt. Sensible Chats stehen nur als Summe da.</small>
  </dialog>
  <dialog id="zuordnen-dialog" aria-labelledby="zuordnen-titel">
    <strong id="zuordnen-titel">Projekt zuordnen</strong>
    <p id="zuordnen-hinweis"></p>
    <select id="zuordnen-wahl" aria-label="Projekt wählen"></select>
    <form method="dialog"><button>Abbrechen</button><button type="button" id="zuordnen-ok">Speichern</button></form>
  </dialog>
  <script src="/three.min.js"></script>
  <script src="/leitwarte.js?v=20261222A"></script>
</body>
</html>
"""


def render_js() -> str:
    return r"""(function () {
  "use strict";
  var themenListe = [];
  var TOKEN_KEY = "orbitdesk_mobile_token";
  var FARBE = { claude: "#f0905f", codex: "#46d17a", agy: "#5fb0ff", hermes: "#b98cf5" };
  var NAME = { claude: "Claude Code", codex: "Codex", agy: "Antigravity", hermes: "Hermes" };
  var REIHE = ["claude", "codex", "agy", "hermes"];
  // Sichtbarer Harness-Wechsel (#124): Antrieb runter → Farbwechsel → Antrieb hoch, dazu Ticker
  var UEBERGABE_MS = { runter: 1600, wechsel: 1400, hoch: 1800 };
  var LAUFENDE_ENTSCHEIDUNGEN = { angelegt: 1, kaskade_ausgeloest: 1, gesendet: 1 };
  var masterVorher = {}, uebergaben = {}, wechselLaeuft = {}, tickerUhr = null;
  function uebergabenErkennen(b, jetzt) {
    var limit = {};
    (b.kontingente || []).forEach(function (k) {
      if (String(k.zustand || "").toUpperCase() === "LIMIT") { limit[harnessSchluessel(k.name || k.harness)] = true; }
    });
    var neu = [];
    (b.themen || []).forEach(function (t) {
      var nach = harnessSchluessel(t.master), von = masterVorher[t.thema];
      if (von && nach && von !== nach) {
        uebergaben[t.thema] = { von: von, nach: nach, start: jetzt };
        neu.push("⚡ " + t.thema + ": " + NAME[von] + (limit[von] ? " im Limit – Batterie leer" : " gibt ab") +
          " → Übergabe an " + NAME[nach] + " · neue Energie geladen, Antrieb fährt hoch");
      }
      if (nach) { masterVorher[t.thema] = nach; }
    });
    var letzte = {};
    (b.wechsel || []).forEach(function (w) { if (w.thema) { letzte[w.thema] = w.entscheidung; } });
    var vorher = wechselLaeuft;
    wechselLaeuft = {};
    Object.keys(letzte).forEach(function (th) {
      if (LAUFENDE_ENTSCHEIDUNGEN[letzte[th]]) {
        wechselLaeuft[th] = true;
        if (!vorher[th] && !ersterTicker) { neu.push("⏳ " + th + ": Übergabe läuft (" + letzte[th] + ") – Shuttle wartet auf neue Energie"); }
      }
    });
    ersterTicker = false;
    if (neu.length) { tickerZeigen(neu.join("   ·   ")); }
  }
  var ersterTicker = true;
  function tickerZeigen(text) {
    var t = el("ticker"); leeren(t); knoten("span", text, t); t.classList.remove("hidden");
    if (tickerUhr) { clearTimeout(tickerUhr); }
    tickerUhr = setTimeout(function () { t.classList.add("hidden"); leeren(t); }, 16500);
  }
  function mischFarbe(a, b, t) {
    function teile(h) { return [1, 3, 5].map(function (i) { return parseInt(h.substr(i, 2), 16); }); }
    var x = teile(a), y = teile(b);
    return "rgb(" + x.map(function (v, i) { return Math.round(v + (y[i] - v) * t); }).join(",") + ")";
  }
  // Liefert {farbe, antrieb (0..1.4)} für ein Shuttle während einer Übergabe, sonst null
  function uebergabeZustand(projekt, jetzt) {
    var th = themaZu(projekt), name = th ? th.thema : "", u = uebergaben[name];
    if (u) {
      var d = jetzt - u.start, r = UEBERGABE_MS.runter, w = UEBERGABE_MS.wechsel, h = UEBERGABE_MS.hoch;
      if (d < 0 || d > r + w + h) { delete uebergaben[name]; }
      else if (d < r) { return { farbe: farbe(u.von), antrieb: 1 - d / r }; }
      else if (d < r + w) { return { farbe: mischFarbe(farbe(u.von), farbe(u.nach), (d - r) / w), antrieb: 0.05 }; }
      else { return { farbe: farbe(u.nach), antrieb: 1.4 * Math.min(1, (d - r - w) / h) }; }
    }
    if (name && wechselLaeuft[name]) { return { farbe: null, antrieb: 0.25 + 0.6 * Math.abs(Math.sin(jetzt / 260)) }; }
    return null;
  }
  var board = null, filter = "", hervor = null, gelandetReiter = "offen";
  var anrufAktiv = false, anrufSpricht = false;

  function el(id) { return document.getElementById(id); }
  function token() { try { return localStorage.getItem(TOKEN_KEY) || sessionStorage.getItem(TOKEN_KEY) || ""; } catch (e) { return ""; } }
  function tokenMerken(wert) { try { localStorage.setItem(TOKEN_KEY, wert); } catch (e) {} try { sessionStorage.setItem(TOKEN_KEY, wert); } catch (e2) {} }
  // #199: Pulthöhe ziehen. #352: unter PULT_KLEIN_AB rastet das Pult auf die Überschriften ein.
  var PULT_KLEIN_AB = 170, pultBreiteZurueck = null;
  // #426: Symbole wie unter Windows. Gezeigt wird, was der Klick bewirkt: Strich, ein Quadrat, zwei versetzte Quadrate.
  function pultVeraendert() {
    var k = el("konsole");
    return k.classList.contains("klein") || !!k.style.height || !!k.style.width;
  }
  function pultSymbole() {
    var klein = el("konsole").classList.contains("klein"), zurueck = pultVeraendert();
    function setzen(id, zeichen, name, hilfe) {
      var b = el(id); b.textContent = zeichen; b.setAttribute("aria-label", name); b.title = name + ": " + hilfe;
    }
    setzen("pult-klein", klein ? "□" : "─", klein ? "Vergrößern" : "Minimieren",
      klein ? "Pult wieder öffnen" : "nur die Überschriften zeigen");
    setzen("pult-original", zurueck ? "❐" : "□", zurueck ? "Originalgröße" : "Vergrößern",
      zurueck ? "Höhe und Breite zurücksetzen" : "Pult bis unter die Kontingente");
  }
  function pultKleinSetzen(an) {
    var k = el("konsole"), knopf = el("pult-klein");
    if (!k || !knopf) { return; }
    k.classList.toggle("klein", an);
    knopf.setAttribute("aria-expanded", String(!an));
    pultSymbole();
    try { if (an) { localStorage.setItem("orbitdesk_pult_klein", "1"); } else { localStorage.removeItem("orbitdesk_pult_klein"); } }
    catch (e) {}
  }
  function pultHoeheSetzen(px, vorher) {
    var k = el("konsole");
    if (!k) { return; }
    if (px < PULT_KLEIN_AB) {
      if (vorher !== undefined) { pultHoeheMerken(vorher); }   // Wiederherstellen führt zur Größe vor dem Zug
      pultKleinSetzen(true); return;
    }
    pultKleinSetzen(false);
    pultHoeheMerken(Math.round(Math.min(window.innerHeight * 0.94, px)) + "px");
  }
  function pultHoeheMerken(wert) {
    el("konsole").style.height = wert;
    try { if (wert) { localStorage.setItem("orbitdesk_pult_hoehe", String(parseInt(wert, 10))); }
          else { localStorage.removeItem("orbitdesk_pult_hoehe"); } } catch (e) {}
    pultSymbole();
  }
  (function pultGriffDrahten() {
    var griff = el("pult-griff"), k = el("konsole");
    if (!griff || !k) { return; }
    try {
      var alt = parseInt(localStorage.getItem("orbitdesk_pult_hoehe") || "", 10);
      if (alt > 0) { k.style.height = Math.max(PULT_KLEIN_AB, alt) + "px"; }
      if (localStorage.getItem("orbitdesk_pult_klein") === "1") { pultKleinSetzen(true); }
    } catch (e) {}
    var zieht = false, startY = 0, startH = 0, vorher = "";
    griff.addEventListener("mousedown", function (ev) {
      zieht = true; startY = ev.clientY; startH = k.getBoundingClientRect().height; vorher = k.style.height;
      ev.preventDefault(); griff.focus();
    });
    window.addEventListener("mousemove", function (ev) {
      if (zieht) { pultHoeheSetzen(startH - (ev.clientY - startY), vorher); }
    });
    window.addEventListener("mouseup", function () { zieht = false; });
    griff.addEventListener("keydown", function (ev) {
      var schritt = ev.key === "ArrowUp" ? 40 : ev.key === "ArrowDown" ? -40 : 0;
      if (!schritt) { return; }
      ev.preventDefault();
      if (k.classList.contains("klein")) { if (schritt > 0) { pultKleinSetzen(false); } return; }
      pultHoeheSetzen(k.getBoundingClientRect().height + schritt, k.style.height);
    });
    griff.addEventListener("dblclick", function () { pultKleinSetzen(false); pultHoeheMerken(""); });
    el("pult-klein").addEventListener("click", function () { pultKleinSetzen(!k.classList.contains("klein")); });
    el("pult-original").addEventListener("click", function () {
      if (!pultVeraendert()) { pultHoeheSetzen(window.innerHeight - 170); return; }      // Kontingentkarten bleiben frei
      pultKleinSetzen(false); pultHoeheMerken("");
      if (pultBreiteZurueck) { pultBreiteZurueck(); }
    });
  })();
  // #348: Breite des ganzen Pults. Es steht mittig, deshalb zaehlt der Zug an einem Rand doppelt.
  var PULT_MIN = 640;
  function pultBreiteBegrenzen(px, platz) {
    return Math.round(Math.max(Math.min(PULT_MIN, platz), Math.min(platz, px)));
  }
  (function pultBreiteDrahten() {
    var k = el("konsole"), raender = [[el("pult-rand-links"), -1], [el("pult-rand-rechts"), 1]];
    if (!k || !raender[0][0] || !raender[1][0]) { return; }
    function platz() {
      var stil = getComputedStyle(k.parentElement);
      return k.parentElement.clientWidth - parseFloat(stil.paddingLeft) - parseFloat(stil.paddingRight);
    }
    function melden() {
      var p = platz();
      raender.forEach(function (r) {
        r[0].setAttribute("aria-valuemin", String(Math.round(Math.min(PULT_MIN, p))));
        r[0].setAttribute("aria-valuemax", String(Math.round(p)));
        r[0].setAttribute("aria-valuenow", String(Math.round(k.getBoundingClientRect().width)));
      });
      pultSymbole();
    }
    function setzen(px) {
      var breite = pultBreiteBegrenzen(px, platz());
      k.style.width = breite + "px";
      try { localStorage.setItem("orbitdesk_pult_breite", String(breite)); } catch (e) {}
      melden();
    }
    try {
      var alt = parseInt(localStorage.getItem("orbitdesk_pult_breite") || "", 10);
      if (alt > 0) { k.style.width = Math.max(PULT_MIN, alt) + "px"; }   // max-width:100% begrenzt auf kleineren Fenstern
    } catch (e) {}
    pultBreiteZurueck = function () {
      k.style.width = "";
      try { localStorage.removeItem("orbitdesk_pult_breite"); } catch (e) {}
      melden();
    };
    raender.forEach(function (r) {
      var griff = r[0], richtung = r[1], startX = null, startB = 0;
      griff.addEventListener("pointerdown", function (ev) {
        if (ev.button) { return; }
        startX = ev.clientX; startB = k.getBoundingClientRect().width;
        try { griff.setPointerCapture(ev.pointerId); } catch (e) {}
        ev.preventDefault(); griff.focus();
      });
      griff.addEventListener("pointermove", function (ev) {
        if (startX !== null) { setzen(startB + (ev.clientX - startX) * 2 * richtung); }
      });
      ["pointerup", "pointercancel", "lostpointercapture"].forEach(function (art) {
        griff.addEventListener(art, function () { startX = null; });
      });
      griff.addEventListener("keydown", function (ev) {
        var schritt = ev.key === "ArrowRight" ? 40 : ev.key === "ArrowLeft" ? -40 : 0;
        if (!schritt) { return; }
        ev.preventDefault(); setzen(k.getBoundingClientRect().width + schritt * richtung);
      });
      griff.addEventListener("dblclick", pultBreiteZurueck);
    });
    window.addEventListener("resize", melden);
    melden();
  })();
  function knoten(tag, text, eltern, klasse) {
    var n = document.createElement(tag);
    if (text !== undefined && text !== null) { n.textContent = text; }
    if (klasse) { n.className = klasse; }
    if (eltern) { eltern.appendChild(n); }
    return n;
  }
  function leeren(n) { while (n.firstChild) { n.removeChild(n.firstChild); } }
  function hash(text) {
    var h = 2166136261; text = String(text);
    for (var i = 0; i < text.length; i++) { h ^= text.charCodeAt(i); h = Math.imul(h, 16777619); }
    return (h >>> 0) / 4294967295;
  }
  function harnessSchluessel(master) {
    var m = String(master || "").toLowerCase(), best = "", pos = 1e9;
    [["claude", "claude"], ["codex", "codex"], ["antigravity", "agy"], ["agy", "agy"], ["hermes", "hermes"]]
      .forEach(function (p) { var i = m.indexOf(p[0]); if (i >= 0 && i < pos) { pos = i; best = p[1]; } });
    return best;
  }
  function farbe(schluessel) { return FARBE[schluessel] || "#8b97a8"; }
  function uhrzeit(iso) {
    var t = iso ? new Date(iso) : new Date();
    return isNaN(t) ? "" : t.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
  }
  function datum(iso) {
    var t = new Date(iso);
    return isNaN(t) ? String(iso || "") : t.toLocaleString("de-DE", { day: "2-digit", month: "2-digit",
      hour: "2-digit", minute: "2-digit" });
  }
  function usd(wert) {
    var z = typeof wert === "number" && isFinite(wert) ? wert : 0;
    return "$" + z.toFixed(2);
  }
  function passt(projekt, kandidat) {
    projekt = String(projekt || ""); kandidat = String(kandidat || "");
    return !!projekt && !!kandidat && (projekt === kandidat || projekt.indexOf(kandidat) === 0 ||
      kandidat.indexOf(projekt) === 0);
  }
  function themaZu(projekt) {
    var themen = (board && board.themen) || [];
    for (var i = 0; i < themen.length; i++) { if (passt(projekt, themen[i].thema)) { return themen[i]; } }
    return null;
  }
  function harnessVon(projekt) { var t = themaZu(projekt); return t ? harnessSchluessel(t.master) : ""; }
  // Was der Chat am Shuttle gerade tut (#120): nur Werkzeug-Art, nie Inhalte
  // Symbol + Klartext (#153/#164): Emoji nur, wo es eines gibt; sonst nur der Text.
  var TAETIG_ICON = { suchen: "🔎", schreiben: "⌨", planen: "🗺", testen: "🧪", befehl: "💻",
                      recherche: "🌐", delegieren: "🤝", auswerten: "📥", wartet: "⏸", denkt: "💭", werkzeug: "🛠" };
  function taetigWort(a) {
    if (!a || !a.text) { return ""; }
    var text = a.text.charAt(0).toUpperCase() + a.text.slice(1);
    var symbol = TAETIG_ICON[a.art];
    return symbol ? symbol + " " + text : text;
  }
  function projektKey(name) {
    var key = String(name || "").trim().toLowerCase();
    return key === "personal-ai" || key === "personal_ai_agent" ? "personal-ai-agent" : key;
  }
  function belegung(projekt) {
    var liste = (board && board.belegungen) || {};
    var key = projektKey(projekt);
    return Object.prototype.hasOwnProperty.call(liste,key) ? liste[key] : null;
  }
  function taetigkeitVon(projekt, worktree) {
    var a = belegung(projekt);
    if (board && board.stand_alter_s > 60) { return null; }
    if (a) {
      return a.status === "aktiv" && (!worktree || a.worktree === worktree) ? a : null;
    }
    var treffer = ((board && board.aktivitaet) || []).filter(function(e) {
      return !e.worker && projektKey(e.thema) === projektKey(projekt) && (!worktree || e.worktree === worktree);
    });
    return treffer.length === 1 ? treffer[0] : null;
  }
  function signalZeit(a) {
    var zeit = Date.parse(a && a.zeit);
    if (!Number.isFinite(zeit)) { return "Zeit unbekannt"; }
    var d = new Date(zeit);
    return (d.toDateString() === new Date().toDateString() ? "" : d.toLocaleDateString("de-DE") + " ") +
      d.toLocaleTimeString("de-DE", {hour:"2-digit", minute:"2-digit", second:"2-digit"});
  }
  function taetigText(a) {
    if (!a) { return ""; }
    var seit = a.art === "wartet" && a.wartet_seit ? " seit " + signalZeit({zeit:a.wartet_seit}) : "";
    return (a.quelle ? "Chat " + a.quelle + " · " : "") + taetigWort(a) + seit + " (" + (NAME[harnessSchluessel(a.harness)] || a.harness) + ") · Signal " + signalZeit(a);
  }
  function zeitKurz(iso) {
    var d = new Date(iso);
    if (!iso || isNaN(d)) { return ""; }
    return (d.toDateString() === new Date().toDateString() ? "" :
      d.toLocaleDateString("de-DE", {day:"2-digit", month:"2-digit"}) + " ") +
      d.toLocaleTimeString("de-DE", {hour:"2-digit", minute:"2-digit"});
  }
  function vorZeit(iso) {
    var s = Math.max(0, (Date.now() - Date.parse(iso)) / 1000);
    if (!iso || isNaN(s)) { return ""; }
    if (s < 60) { return "gerade eben"; }
    if (s < 3600) { return "vor " + Math.floor(s / 60) + " Min."; }
    if (s < 86400) { return "vor " + Math.floor(s / 3600) + " Std."; }
    var tage = Math.floor(s / 86400);
    return "vor " + tage + (tage === 1 ? " Tag" : " Tagen");
  }
  // #369, #444: Was sich getan hat, in Klartext. Ist nichts geändert oder nichts gemessen, steht nichts da.
  function gitStand(w) {
    if (!w || !Number.isInteger(w.ungesichert) || !Number.isInteger(w.ungepusht)) { return ""; }
    var teile = [];
    if (w.ungesichert) { teile.push(w.ungesichert + (w.ungesichert === 1 ? " Datei" : " Dateien") + " geändert"); }
    var commits = Math.max(w.eigene || 0, w.ungepusht);
    if (commits) {
      teile.push(commits + (commits === 1 ? " Commit" : " Commits") + (!w.ungepusht ? "" :
        w.ungepusht === commits ? ", nur auf dem PC" : ", " + w.ungepusht + " nur auf dem PC"));
    }
    if (w.ungesichert && Date.now() - Date.parse(w.geaendert) > 86400000) { teile.push("zuletzt " + vorZeit(w.geaendert)); }
    return teile.join(" · ") + (teile.length && w.git_zeit ? " (Stand " + zeitKurz(w.git_zeit) + ")" : "");
  }
  // #343: letzter eindeutig zugeordneter Hauptchat je Projekt, Issue und Arbeitszweig - nie als aktiv
  function letzterChatBeleg(w) {
    var a = belegung(w.projekt);
    return (a && a.branch === w.branch && a.worktree === w.name && a.zuletzt) || null;
  }
  // #369: „Belegt“ gibt es nicht. Entweder arbeitet jemand daran, oder die Arbeit treibt und zeigt, warum.
  function arbeitsLage(w) {
    var z = board && letzterChatBeleg(w);
    if (!board || board.stand_alter_s > 60) {     // #444: Der letzte Stand bleibt mit seiner Zeit stehen, bis der neue da ist.
      var seit = board ? new Date(Date.now() - board.stand_alter_s * 1000).toISOString() : "";
      return { wort: "STAND ALT", art: "warn", text: (z ? "zuletzt " + (NAME[harnessSchluessel(z.harness)] || z.harness) + " " + vorZeit(z.zeit) + " · " : "") +
        (seit ? "Stand " + vorZeit(seit) : "Stand wird geladen") };
    }
    var a = belegung(w.projekt), eigen = a && a.branch === w.branch && a.worktree === w.name;
    if (eigen && (a.status === "wechsel" || a.status === "mehrdeutig")) {
      return { wort: "PRÜFT", art: "warn", text: a.status === "wechsel" ? "Projekt wechselt gerade" : "mehrere Chats, Zuordnung offen" };
    }
    var ta = taetigkeitVon(w.projekt, w.name);
    var frei = (board.weiterfrei || {})[w.projekt], ueber = (board.uebergaben || {})[w.projekt];      // #279
    var plus = ueber && ueber.stufe !== "arbeitet" ? " · " + ueber.text : frei ? " · " + frei.text : "";
    if (ta) {
      var h = harnessSchluessel(ta.harness);
      if (ohneTreibstoff(h)) { return { wort: "IM LIMIT", art: "rot", text: (NAME[h] || ta.harness) + " ist im Limit" + plus }; }
      return { wort: ta.art === "wartet" ? "WARTET AUF DICH" : "ARBEITET", art: ta.art === "wartet" ? "warn" : "blau", text: taetigText(ta) };
    }
    if (brauchtNutzer(w)) { return { wort: "WARTET AUF DICH", art: "warn", text: "braucht deine Entscheidung" }; }
    if (!z) { return { wort: "TREIBT", art: "ruht", text: "treibt · niemand arbeitet daran" + plus }; }
    var letzter = harnessSchluessel(z.harness), name = NAME[letzter] || z.harness;
    return { wort: "TREIBT", art: "ruht", text: "treibt · " + (ohneTreibstoff(letzter) ? name + " ist im Limit" :
      "zuletzt " + name + (z.quelle ? " · Chat " + z.quelle : "") + " · " + vorZeit(z.zeit)) + plus };
  }
  function brauchtNutzer(w) {      // #632: Orbi hat die Frage nicht selbst beantwortet
    var a = (board.anstoesse || {})[w.projekt];
    return a && a.phase === "nutzer" ? a : null;
  }
  // #526: Dieselbe Lage in ganzen Sätzen: was passiert, was als Nächstes kommt, ob du etwas tun musst.
  function lageSatz(w) {
    var lage = arbeitsLage(w).wort, pr = prVon(w), ta = taetigkeitVon(w.projekt, w.name), wer = ta ? NAME[harnessSchluessel(ta.harness)] || ta.harness : "";
    var extra = [(board.uebergaben || {})[w.projekt], (board.weiterfrei || {})[w.projekt]]
      .map(function (x) { return (x && x.satz) || ""; }).filter(Boolean)[0] || "";
    if (lage === "STAND ALT") { return "OrbitDesk hat gerade keinen frischen Stand. Die Anzeige aktualisiert sich von allein."; }
    if (lage === "PRÜFT") { return "OrbitDesk ordnet gerade zu, welcher Chat daran arbeitet. Du musst nichts tun."; }
    if (lage === "IM LIMIT") { return wer + " hat sein Kontingent aufgebraucht. " + (extra || "Du kannst warten oder die Aufgabe an ein anderes Programm geben."); }
    if (lage === "WARTET AUF DICH" && !ta) {
      var offen = brauchtNutzer(w);
      return offen.text + (offen.frage ? " Frage: " + offen.frage : "") + " Antworte bitte im Chat.";
    }
    if (lage === "WARTET AUF DICH") { return wer + " hat eine Frage oder braucht deine Zustimmung. Antworte bitte im Chat."; }
    if (lage === "ARBEITET") { return wer + " arbeitet daran. Du musst nichts tun."; }
    if (extra) { return extra; }
    if (!pr) { return "Gerade arbeitet niemand daran. Die Arbeit ist angefangen und bleibt liegen, bis der Chat weitermacht."; }
    if (pr.merge === "gelandet") { return "Die Arbeit ist fertig und schon im Hauptstand. Es fehlt nur noch das Aufräumen."; }
    if (pr.entwurf || pr.merge === "entwurf") { return "Die Arbeit ist noch als Entwurf markiert. Gerade arbeitet niemand daran."; }
    if (pr.merge === "konflikt") { return "Dieselbe Stelle wurde auch im Hauptstand geändert. Der Projektchat muss beides zusammenführen."; }
    if (pr.ci === "rot") { return "Eine Prüfung auf GitHub ist fehlgeschlagen. Der Projektchat muss sie reparieren."; }
    if (pr.ci === "laeuft") { return "GitHub prüft die Arbeit gerade. Du musst nichts tun."; }
    if (pr.freigabe_fehlt) { return "Auf GitHub fehlt noch eine Freigabe."; }
    if (pr.merge === "nachziehen") { return "Der Hauptstand hat sich geändert. Der Projektchat muss ihn übernehmen, danach prüft GitHub neu."; }
    if (pr.merge === "blockiert") { return "Eine vorgeschriebene Prüfung auf GitHub ist noch nicht gelaufen."; }
    if (pr.merge === "bereit" && pr.ci === "gruen") { return "Alles ist geprüft und darf landen. Das macht der Projektchat."; }
    return "GitHub hat den Stand noch nicht gemeldet. OrbitDesk fragt gleich noch einmal nach.";
  }
  // Ein leerer Orbit nennt den Grund und die nächste Aufgabe.
  function leerSatz(b) {
    if (!b || b.stand_alter_s > 60) { return "Der Stand wird geladen."; }
    var folge = b.reihenfolge || {}, p = Object.keys(folge).filter(function (n) { return (folge[n] || []).length; })[0];
    return "Keine Aufgabe ist gestartet" + (p ? ". Als Nächstes steht #" + folge[p][0] + " in " + p + " an." : ", und in der Warteschlange steht nichts.");
  }
  function ohneTreibstoff(harness) {
    return ((board && board.kontingente) || []).some(function (k) { return k.harness === harness && k.zustand === "LIMIT"; });
  }
  function issueProjekt(is) {
    return kartenStatus(is, board).projekt;
  }

  // --- Kontingente (5h / Woche / API-Kosten): 1:1 aus der alten App (Abschnitt 7) ----------------
  // #373: Alter der Messung und Knopf in einem - an jeder Karte, gemessen werden immer alle Abos.
  var messLaeuft = false;
  function messAlterText(stand) {
    var s = Math.max(0, (Date.now() - Date.parse(stand)) / 1000);
    if (!stand || isNaN(s)) { return "ohne Zeit"; }
    return s < 60 ? "gerade eben" : s < 3600 ? "vor " + Math.floor(s / 60) + " min" : "vor " + Math.floor(s / 3600) + " h";
  }
  function messKnopfZeigen(k) {
    var stand = k.dataset.stand, alt = !!stand && Date.now() - Date.parse(stand) > 5 * 60000;
    k.textContent = messLaeuft ? "misst …" : messAlterText(stand) + " · ↻ Aktualisieren";
    k.disabled = messLaeuft;
    k.classList.toggle("alt", alt && !messLaeuft);
  }
  function messKnoepfe() { document.querySelectorAll(".kont-neu").forEach(messKnopfZeigen); }
  function messKnopf(kopf, abo) {
    var k = knoten("button", undefined, kopf, "kont-neu");
    k.type = "button";
    k.dataset.stand = abo.stand || "";
    k.title = (abo.gemessen ? abo.gemessen + " · " : "") + "Klick misst alle Kontingente jetzt";
    k.setAttribute("aria-label", "Kontingente jetzt aktualisieren");
    k.addEventListener("click", kontingenteMessen);
    messKnopfZeigen(k);
  }
  function kontingenteMessen() {
    if (messLaeuft) { return; }
    messLaeuft = true; messKnoepfe();
    fetch("/api/kontingente/messen", { method: "POST", headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" }, body: "{}" })
      .then(function (r) { if (!r.ok) { throw new Error("HTTP " + r.status); } return r.json(); })
      .then(function (d) {
        messLaeuft = false;
        if (board) {
          board.abos = d.abos; board.kontingente = d.kontingente;
          energieZeigen(board.kontingente, board.abos, board.kosten);
        }
      })
      .catch(function () {
        messLaeuft = false; messKnoepfe();
        tickerZeigen("Messung gerade nicht möglich, die Karten zeigen den letzten Stand.");
      });
  }
  if (typeof document !== "undefined") { setInterval(messKnoepfe, 15000); }
  var karteOffen = {};
  function aboKarteZeichnen(eltern, abo) {
    var box = knoten("div", undefined, eltern, "kont");
    box.style.borderLeft = "3px solid " + farbe(abo.harness);
    var kopf = knoten("div", undefined, box, "kont-titel");
    knoten("span", abo.name || NAME[abo.harness] || abo.harness, kopf);
    messKnopf(kopf, abo);
    // #481: Im flachen Streifen zeigt ein Tippen Reset und Hinweise; die Karten entstehen bei jedem Abruf neu.
    box.classList.toggle("offen", !!karteOffen[abo.harness]);
    box.addEventListener("click", function (ev) {
      if (ev.target.closest("button")) { return; }
      karteOffen[abo.harness] = !karteOffen[abo.harness]; box.classList.toggle("offen", karteOffen[abo.harness]);
    });
    if (abo.fehler) {
      knoten("div", abo.fehler, box, "fenster-reset");
      return;
    }
    function balkenZeile(ziel, b) {
      var z = knoten("div", undefined, ziel, "fenster-zeile");
      var fk = knoten("div", undefined, z, "fenster-kopf");
      knoten("span", b.fenster, fk, "fenster-name");
      var wert = b.text || (b.bekannt ? b.prozent + " %" : "unbekannt"), lang = / verbraucht$/.test(wert);
      var wf = knoten("span", lang ? wert.slice(0, -11) : wert, fk, "fenster-wert");
      if (lang) { knoten("span", " verbraucht", wf, "wert-lang"); }
      var bar = knoten("div", undefined, z, "balken");
      var fill = knoten("div", undefined, bar, "fuellung");
      var pct = typeof b.prozent === "number" ? Math.max(0, Math.min(100, b.prozent)) : 0;
      fill.style.width = (b.bekannt ? Math.max(pct, 2) : 0) + "%";
      fill.style.background = b.farbe || farbe(abo.harness);
      if (b.reset) { knoten("div", b.reset, z, "fenster-reset"); }
    }
    var alleBalken = (abo.balken || []).filter(function (b) { return b.bekannt !== false; });   // #373: ohne Wert kein Balken
    if (!alleBalken.length) { knoten("div", "Noch keine Messung", box, "fenster-reset"); }
    // #194: Ist das Wochenlimit voll, sind die 5h-Balken sinnlos - ausblenden und einmal sagen, warum.
    // #595: Antigravity zählt Gemini und GPT/Claude getrennt, also gilt das je Gruppe.
    function gruppe(b) { return abo.harness !== "agy" ? "" : /gpt|claude/i.test(String(b.fenster || "")) ? "GPT/Claude" : "Gemini"; }
    var wocheVoll = alleBalken.filter(function (b) {
      return /woche/i.test(String(b.fenster || "")) && typeof b.prozent === "number" && b.prozent >= 100;
    });
    wocheVoll.forEach(function (v) {
      var hw = knoten("div", (gruppe(v) ? gruppe(v) + ": " : "") + "Wochenlimit aufgebraucht" + (v.reset ? " · " + v.reset : ""),
                      box, "fenster-reset");
      hw.style.color = "var(--warn)";
      alleBalken = alleBalken.filter(function (b) { return gruppe(b) !== gruppe(v) || !/5\s*h/i.test(String(b.fenster || "")); });
    });
    if (abo.harness === "agy" || alleBalken.length > 2) {
      // Antigravity doppelt breit: links Gemini 5h & Woche (2 Balken), rechts GPT/Claude 5h & Woche (2 Balken)
      var grid = knoten("div", undefined, box, "kont-balken-grid");
      var links = knoten("div", undefined, grid, "kont-spalte");
      var rechts = knoten("div", undefined, grid, "kont-spalte");
      alleBalken.forEach(function (b, idx) {
        var istRechts = abo.harness === "agy" ? gruppe(b) !== "Gemini" : idx >= Math.ceil(alleBalken.length / 2);
        balkenZeile(istRechts ? rechts : links, b);
      });
    } else {
      alleBalken.forEach(function (b) { balkenZeile(box, b); });
    }
    if (abo.messfehler) {
      var mf = knoten("div", abo.messfehler, box, "fenster-reset");
      mf.style.color = "var(--warn)";
    }
  }

  function menge(tokens) {
    return tokens >= 1e6 ? (tokens / 1e6).toFixed(1).replace(".", ",") + " Mio. Tok" : Math.round(tokens / 1000) + "k Tok";
  }
  var kostenStand = null, kostenLauf = 0;
  // #493: Karte und Liste zeigen denselben Zeitraum, die Wahl bleibt gespeichert. Namen und Reihenfolge stehen an den Knöpfen.
  var kostenOffen = {}, kostenZeitraum = "woche", kostenKurs = null, kostenSeite = 100, kostenZeilen = 100;
  function kostenKnoepfe() { return Array.prototype.slice.call(el("kosten-zeitraum").querySelectorAll("button[data-zeitraum]")); }
  function kostenZeitraumSetzen(name) {
    kostenZeitraum = name;
    try { localStorage.setItem("orbitdesk_kostenzeitraum", name); } catch (e) {}
    kostenKnoepfe().forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.zeitraum === name)); });
  }
  function kostenZeitZeigen(fokus) {      // #524: eine Auswahl statt neunzehn Knöpfen
    var platz = el("kosten-zeitwahl"); leeren(platz);
    zeitSchalter(platz, kostenZeitraum, kostenStufen(), "alle Hermes-Chats", function (name, wo) {
      kostenZeitraumSetzen(name); kostenZeitZeigen(wo);
      kostenLaden(); energieZeigen(board && board.kontingente, board && board.abos, board && board.kosten);
    }, true);
    var ziel = fokus && platz.querySelector(fokus); if (ziel) { ziel.focus({ preventScroll: true }); }
  }
  (function () {
    var wahl = null;
    try { wahl = localStorage.getItem("orbitdesk_kostenzeitraum"); } catch (e) {}
    if (kostenKnoepfe().some(function (b) { return b.dataset.zeitraum === wahl; })) { kostenZeitraumSetzen(wahl); }
  })();
  // #524: Euro ist, was wirklich bezahlt wird: Guthaben = Nutzung / 0,945, dazu 5,5 % Gebühr, darauf 19 % Umsatzsteuer. Dollar ist die reine Nutzung.
  var KOSTEN_AUFSCHLAG = 1.055 * 1.19 / 0.945;
  function euro(wert) {      // ohne Kurs bleibt es bei Dollar
    if (!kostenKurs || !(kostenKurs.wert > 0)) { return wert > 0 && wert < 0.01 ? "< $0.01" : usd(wert); }
    var e = wert * KOSTEN_AUFSCHLAG / kostenKurs.wert;
    return e > 0 && e < 0.01 ? "< 0,01 €" : e.toLocaleString("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " €";
  }
  function euroUndDollar(wert) { return euro(wert) + (kostenKurs ? " (" + usd(wert) + ")" : ""); }
  function kostenBetrag(wert) { return wert === null || wert === undefined ? "unbekannt" : euro(wert); }
  function kostenModelle(eltern, c, anteil) {
    knoten("div", anteil, eltern, "kont-zeit");
    if (!c.je_modell) {       // älterer Webserver ohne Aufschlüsselung (#429)
      knoten("div", "Modelle: " + ((c.modelle || []).join(", ") || "unbekannt"), eltern, "kont-zeit"); return;
    }
    var tab = knoten("table", undefined, eltern), kopf = knoten("tr", undefined, knoten("thead", undefined, tab)), rumpf = knoten("tbody", undefined, tab);
    ["Modell", "Eingabe neu", "Zwischenspeicher", "Ausgabe", "Aufrufe", "Summe"].forEach(function (t, i) { knoten("th", t, kopf, i ? "zahl" : ""); });
    (c.je_modell || []).forEach(function (m) {
      var z = knoten("tr", undefined, rumpf);
      knoten("td", m.modell || "unbekannt", z);
      var neu = typeof m.eingabe === "number" && typeof m.zwischenspeicher === "number" ? m.eingabe - m.zwischenspeicher : m.eingabe;
      [[neu, m.usd_eingabe], [m.zwischenspeicher, m.usd_zwischenspeicher], [m.ausgabe, m.usd_ausgabe]].forEach(function (w) {
        var feld = knoten("td", w[0] === null || w[0] === undefined ? "unbekannt" : (m.lueckenhaft ? "mind. " : "") + menge(w[0]), z, "zahl");
        if (typeof w[1] === "number") { knoten("div", euro(w[1]), feld, "kont-zeit"); }
      });
      knoten("td", String(m.aufrufe), z, "zahl"); knoten("td", kostenBetrag(m.usd), z, "zahl");
    });
  }
  // #507: Ein Klick schaltet zur nächsten Zeitspanne. Mit wahl steht daneben ▾ mit allen Zeitspannen.
  function zeitSchalter(eltern, jetzt, auswahl, fuer, setzen, wahl) {
    var teil = knoten("span", undefined, eltern, "kosten-schalter"), stelle = Math.max(0, auswahl.findIndex(function (z) { return z.id === jetzt; }));
    var naechster = auswahl[(stelle + 1) % auswahl.length], weiter = knoten("button", auswahl[stelle].name, teil, "kosten-weiter");
    weiter.type = "button"; weiter.title = "Klick: " + naechster.name;
    weiter.setAttribute("aria-label", "Zeitspanne für " + fuer + ": " + auswahl[stelle].name + ". Klick zeigt " + naechster.name + ".");
    weiter.addEventListener("click", function (ev) { ev.stopPropagation(); setzen(naechster.id, ".kosten-weiter"); });
    if (wahl) {
      var liste = knoten("select", undefined, teil, "kosten-wahl");
      liste.title = "Alle Zeitspannen"; liste.setAttribute("aria-label", "Alle Zeitspannen für " + fuer);
      auswahl.forEach(function (z) { knoten("option", z.name, liste).value = z.id; });
      liste.value = auswahl[stelle].id;
      liste.addEventListener("click", function (ev) { ev.stopPropagation(); });
      liste.addEventListener("focus", function () { kostenWahlSeit = Date.now(); });
      liste.addEventListener("change", function () { kostenWahlSeit = 0; setzen(liste.value, ".kosten-wahl"); });
    }
    return teil;
  }
  var kostenWahlSeit = 0, kostenEinzeln = {}, kostenJeChat = {};
  // Eine offene Auswahl darf das nächste Neuzeichnen der Karten nicht zuklappen, höchstens 20 Sekunden lang.
  function kostenWahlOffen() {
    var a = document.activeElement;
    return !!(a && a.classList && a.classList.contains("kosten-wahl") && a.closest(".kont") && Date.now() - kostenWahlSeit < 20000);
  }
  function kostenStufen() { return kostenKnoepfe().map(function (b) { return { id: b.dataset.zeitraum, name: b.textContent }; }); }
  function kostenEinzelnLaden(kennung) {      // alle Zeitspannen eines Chats auf einmal, danach dreht der Knopf ohne Warten
    if (!kostenEinzeln[kennung]) {
      kostenEinzeln[kennung] = fetch("/api/hermes/kosten?chat=" + kennung, { headers: { Authorization: "Bearer " + token() } })
        .then(function (r) { if (!r.ok) { throw new Error(String(r.status)); } return r.json(); }).then(function (d) { return d.zeitraeume; });
      kostenEinzeln[kennung].catch(function () { delete kostenEinzeln[kennung]; });
    }
    return kostenEinzeln[kennung];
  }
  function kostenListeZeichnen() {
    var d = kostenStand, liste = el("kosten-liste");
    leeren(liste);
    if (!d || !d.chats.length) { return; }
    var tab = knoten("table", undefined, liste), zeile = knoten("tr", undefined, knoten("thead", undefined, tab));
    ["Chat", "Zuletzt", "Aufrufe", "Verbrauch", "Kosten"].forEach(function (t, i) { knoten("th", t, zeile, i > 1 ? "zahl" : ""); });
    var rumpf = knoten("tbody", undefined, tab), nach = el("kosten-ordnung").value;
    if (d.vorher > 0) {      // #524: Lücke zwischen den bekannten Chats und dem Stand des Schlüssels
      var frueher = knoten("tr", undefined, rumpf, "kosten-vorher"), was = knoten("td", "Vor der Messung", frueher);
      knoten("div", "Bei OpenRouter abgerechnet, keinem Chat mehr zuzuordnen", was, "kont-zeit");
      for (var v = 0; v < 3; v++) { knoten("td", "–", frueher, v ? "zahl" : ""); }
      knoten("td", euro(d.vorher), frueher, "zahl").title = usd(d.vorher);
    }
    d.chats.slice().sort(function (a, b) {
      return nach === "zuletzt" ? new Date(b.zuletzt) - new Date(a.zuletzt) : b.usd - a.usd || new Date(b.zuletzt) - new Date(a.zuletzt);
    }).slice(0, kostenZeilen).forEach(function (c) {
      var z = knoten("tr", undefined, rumpf, "kosten-chat"), schluessel = c.titel + "|" + c.zuletzt;
      // #429: Klick auf die Zeile oder den Knopf klappt die Aufschlüsselung je Modell auf
      var erste = knoten("td", undefined, z), auf = knoten("button", c.titel, erste, "kosten-auf");
      auf.type = "button";
      var teil = d.summe.tokens > 0 ? Math.min(1, c.tokens / d.summe.tokens) : 0;
      var balken = knoten("div", undefined, erste, "balken"), voll = knoten("div", undefined, balken, "fuellung");
      voll.style.width = (teil * 100).toFixed(1) + "%"; voll.style.background = farbe("hermes");
      balken.title = (teil < 0.01 && teil > 0 ? "unter 1" : Math.round(teil * 100)) + " % des Verbrauchs in diesem Zeitraum";
      var zeitPlatz = knoten("div", undefined, erste, "kosten-zeit"), felder = [];
      var mehr = knoten("tr", undefined, rumpf, "kosten-mehr");
      var platz = knoten("td", undefined, mehr); platz.colSpan = 5;
      var werte = c, lauf = 0;
      function werteZeigen() {
        felder[0].textContent = werte.aufrufe ? String(werte.aufrufe) : "–"; felder[1].textContent = werte.aufrufe ? menge(werte.tokens) : "–";
        felder[2].textContent = !werte.aufrufe ? (werte === c ? "nicht erfasst" : "nichts verbraucht") : werte.ohne_preis === werte.aufrufe ? "kein Preis" : euro(werte.usd);
        felder[2].title = werte.aufrufe ? usd(werte.usd) : "";
      }
      function zeitZeigen(fokus) {
        if (!c.kennung) { return; }      // älterer Webserver ohne Einzelabfrage
        leeren(zeitPlatz); zeitPlatz.classList.toggle("eigen", !!kostenJeChat[c.kennung]);
        zeitSchalter(zeitPlatz, kostenJeChat[c.kennung] || d.zeitraum, kostenStufen(), c.titel, zeitStellen, !mehr.hidden);
        var ziel = fokus && zeitPlatz.querySelector(fokus); if (ziel) { ziel.focus({ preventScroll: true }); }
      }
      function zeitStellen(zeitraum, fokus) {
        var dieser = ++lauf;
        if (zeitraum === d.zeitraum) { delete kostenJeChat[c.kennung]; } else { kostenJeChat[c.kennung] = zeitraum; }
        zeitZeigen(fokus);
        if (zeitraum === d.zeitraum) { werte = c; fertig(); return; }
        felder[2].textContent = "…";
        kostenEinzelnLaden(c.kennung).then(function (alle) { if (dieser === lauf) { werte = alle[zeitraum]; fertig(); } })
          .catch(function () { if (dieser === lauf) { felder.forEach(function (f) { f.textContent = "–"; }); felder[2].textContent = "nicht erreichbar"; } });
      }
      function fertig() {
        werteZeigen(); balken.hidden = werte !== c; leeren(platz); if (!mehr.hidden) { stellen(true); }
      }
      function stellen(offen) {
        if (offen && !platz.firstChild) {      // erst beim Aufklappen, sonst wird die lange Liste am Tablet träge
          if (werte.aufrufe) { kostenModelle(platz, werte, werte === c ? balken.title : ""); }
          else { knoten("div", werte === c ? "Hermes hat für diesen Chat keinen Modellaufruf protokolliert." : "In dieser Zeitspanne kein Modellaufruf.", platz, "kont-zeit"); }
        }
        kostenOffen[schluessel] = offen; mehr.hidden = !offen; auf.setAttribute("aria-expanded", String(offen)); }
      z.addEventListener("click", function () { stellen(mehr.hidden); zeitZeigen(); });
      stellen(!!kostenOffen[schluessel]);
      knoten("td", datum(c.zuletzt), z);
      for (var i = 0; i < 3; i++) { felder.push(knoten("td", "", z, "zahl")); }
      werteZeigen();
      if (c.kennung && kostenJeChat[c.kennung]) { zeitStellen(kostenJeChat[c.kennung]); } else { zeitZeigen(); }
    });
    if (d.chats.length > kostenZeilen) {
      var weiter = knoten("button", "Weitere zeigen (" + kostenZeilen + " von " + d.chats.length + ")", liste);
      weiter.type = "button"; weiter.id = "kosten-mehr-zeigen";
      weiter.addEventListener("click", function () {
        var hoch = liste.scrollTop;
        kostenZeilen += kostenSeite; kostenListeZeichnen(); liste.scrollTop = hoch;
      });
    }
  }
  async function kostenLaden() {
    var lauf = ++kostenLauf, kopf = el("kosten-summe");
    kostenStand = null; kostenEinzeln = {}; kostenJeChat = {}; kostenZeilen = kostenSeite; leeren(el("kosten-liste")); kopf.textContent = "Wird gelesen …";
    try {
      var r = await fetch("/api/hermes/kosten?zeitraum=" + kostenZeitraum, { headers: { Authorization: "Bearer " + token() } });
      var d = await r.json();
      if (lauf !== kostenLauf) { return; }
      if ("kurs" in d) { kostenKurs = d.kurs; }
      if (!r.ok || !d.summe) { kopf.textContent = d.fehler || d.grund || "Kosten nicht lesbar."; return; }
      var teile = ["Summe " + euroUndDollar(d.summe.usd), menge(d.summe.tokens), d.summe.aufrufe + " Aufrufe", d.chats.length + " Chats"];
      if (d.sensibel && d.sensibel.anzahl) { teile.push("davon sensibel " + euro(d.sensibel.usd) + " in " + d.sensibel.anzahl + " Chats"); }
      if (d.summe.ohne_preis) { teile.push(d.summe.ohne_preis + " Aufrufe ohne bekannten Preis"); }
      if (d.weitere) { teile.push(d.weitere + " weitere Chats nicht gezeigt"); }
      if (d.hinweis) { teile.push(d.hinweis); }
      if (d.vorher > 0) { teile.push("davon vor der Messung " + euro(d.vorher)); }
      if (d.abgleich) {      // #533
        var ab = d.abgleich, wann = new Date(ab.zeit).toLocaleString("de-DE", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
        teile.push("OpenRouter hat bis " + wann + " " + euro(ab.usd) + " abgerechnet");
        if (ab.offen >= 0.005) { teile.push("davon noch keinem Chat zugeordnet " + euro(ab.offen)); }
        else if (ab.offen <= -0.005) { teile.push("die Schätzung liegt " + euro(-ab.offen) + " darüber"); }
      }
      if (d.seit) { teile.push("Aufrufe einzeln erfasst seit " + d.seit.split("-").reverse().join(".")); }
      teile.push(kostenKurs ? "Kurs vom " + kostenKurs.datum.split("-").reverse().join(".") + ": 1 € = " + usd(kostenKurs.wert).replace(/\d+\.\d+/, kostenKurs.wert.toFixed(4)) : "kein aktueller Eurokurs, deshalb Dollar");
      kopf.textContent = teile.join(" · ");
      kostenStand = d; kostenListeZeichnen();
    } catch (e) { if (lauf === kostenLauf) { kopf.textContent = "Kosten gerade nicht erreichbar."; } }
  }
  function kostenOeffnen() { if (!el("kosten-fenster").open) { el("kosten-fenster").showModal(); } kostenZeitZeigen(); kostenLaden(); }
  el("kosten-zu").addEventListener("click", function () { el("kosten-fenster").close(); });
  el("kosten-ordnung").addEventListener("change", kostenListeZeichnen);

  function kostenKarteZeichnen(eltern, kosten, hermesStand) {
    var box = knoten("div", undefined, eltern, "kont");
    box.style.borderLeft = "3px solid " + farbe("hermes");
    var kopf = knoten("div", undefined, box, "kont-titel");
    knoten("span", "Hermes · API-Kosten", kopf);
    var h = kosten && kosten.hermes;   // #375: vollständig aus dem Hermes-Protokoll
    if (h) {
      if (kosten.kurs !== undefined) { kostenKurs = kosten.kurs; }
      var knoepfe = kostenKnoepfe().filter(function (b) { return h[b.dataset.zeitraum]; });
      var stelle = Math.max(0, knoepfe.findIndex(function (b) { return b.dataset.zeitraum === kostenZeitraum; }));
      var gewaehlt = knoepfe[stelle], s = h[gewaehlt.dataset.zeitraum];
      zeitSchalter(kopf, gewaehlt.dataset.zeitraum, knoepfe.map(function (b) { return { id: b.dataset.zeitraum, name: b.textContent }; }), "alle Hermes-Chats", function (zeitraum, fokus) {
        kostenZeitraumSetzen(zeitraum);
        energieZeigen(board.kontingente, board.abos, board.kosten);
        var neu = document.querySelector(".kont " + fokus); if (neu) { neu.focus({ preventScroll: true }); }
        kostenWahlSeit = 0;
      }, true);
      var reihe = knoten("div", undefined, box, "kosten-reihe");
      knoten("div", euroUndDollar(s.usd) + " · " + menge(s.tokens) + " · " + s.aufrufe + " Aufrufe", reihe, "kont-zeit");
      var auf = knoten("button", "Alle Chats ›", reihe, "kont-knopf");
      auf.type = "button"; box.classList.add("klickbar"); box.title = "Klick zeigt alle Chats mit Modell, Verbrauch und Kosten";
      box.addEventListener("click", kostenOeffnen);      // die ganze Karte, der Knopf ist der Weg für die Tastatur
    } else {
      knoten("div", "Kostenprotokoll von Hermes nicht gefunden", box, "kont-zeit");
    }

    var proj = (kosten && kosten.je_projekt) || [];
    var pBox = knoten("div", undefined, box, "kosten-projekte");
    if (!proj.length) {
      var stTxt = hermesStand && hermesStand.zustand === "FREI"
        ? "Hermes bereit · noch keine API-Kosten gebucht"
        : "Keine Projektdaten in kosten_budget";
      knoten("div", stTxt, pBox);
      return;
    }
    proj.forEach(function (pr) {
      var cls = "kosten-zeile" + (pr.stopp ? " stopp" : pr.warnung ? " warn" : "");
      var z = knoten("div", undefined, pBox, cls);
      knoten("span", pr.thema, z);
      knoten("span", usd(pr.kosten_usd) + " / " + usd(pr.budget_usd), z);
    });
  }

  function energieZeigen(kontingente, abos, kosten) {
    // #186: Kontingente stehen in den oberen Ecken - links Claude/Codex, rechts Antigravity/Hermes.
    if (kostenWahlOffen()) { return; }
    var links = el("leiste-links"), rechts = el("leiste-rechts");
    if (links) { leeren(links); }
    if (rechts) { leeren(rechts); }
    function zielFuer(name) {
      var s = String(name || "").toLowerCase();
      // #194: rechts oben Antigravity, darunter Hermes (Kosten).
      return (s.indexOf("hermes") >= 0 || s.indexOf("agy") >= 0 || s.indexOf("antigravity") >= 0) ? rechts : links;
    }
    var nach = {}; (kontingente || []).forEach(function (k) { nach[k.harness] = k; });
    if (abos && abos.length) {
      // #194: Die Abo-Karten tragen je nach Quelle `master` oder `harness`/`name` - sonst landeten
      // alle drei links und Antigravity stand weiter in der linken Ecke.
      abos.forEach(function (abo) {
        var ziel = zielFuer(abo.master || abo.harness || abo.name);
        if (ziel) { aboKarteZeichnen(ziel, abo); }
      });
      if (rechts) { kostenKarteZeichnen(rechts, kosten || {}, nach.hermes); }
      return;
    }
    REIHE.forEach(function (h) {
      var l = zielFuer(h); if (!l) { return; }
      var k = nach[h] || { zustand: "UNBEKANNT" }, box = knoten("div", undefined, l, "kont");
      box.style.borderLeft = "3px solid " + farbe(h);
      var kopf = knoten("div", undefined, box, "kont-titel");
      knoten("b", NAME[h], kopf);
      var prozent = typeof k.prozent === "number" ? Math.round(k.prozent) : null;
      knoten("span", prozent === null ? "?" : prozent + " %", kopf, "kont-zeit");
      var balken = knoten("div", undefined, box, "balken"), f = knoten("div", undefined, balken, "fuellung");
      f.style.width = (prozent === null ? 100 : Math.max(3, Math.min(100, prozent))) + "%";
      f.style.background = k.zustand === "LIMIT" ? "var(--rot)" : prozent === null ? "rgba(255,255,255,.18)" :
        prozent >= 80 ? "var(--warn)" : farbe(h);
      var unter = k.zustand === "LIMIT" ? "Limit" : k.zustand === "FREI" ? "frei" : "Messung fehlt";
      if (k.reset) { unter += " · Reset " + datum(k.reset); }
      knoten("div", unter, box, "fenster-reset").title = k.grund || "";
    });
  }

  // --- Projekte-Filterleiste ---------------------------------------------------------------------
  function projekte() {
    var p = Object.create(null), liste = [];
    function dazu(name, art) {
      if (!name) { return; }
      if (!p[name]) { p[name] = { name: name, wt: 0, pr: 0 }; liste.push(p[name]); }
      if (art) { p[name][art] += 1; }
    }
    ((board && board.themen) || []).forEach(function (t) { dazu(projektKey(t.thema)); });
    Object.keys((board && board.issue_stand && board.issue_stand.projekte) || {}).forEach(function (p) { dazu(p); });
    ((board && board.worktrees) || []).forEach(function (w) { if (w.branch && w.branch !== "main" && w.branch !== "detached") { dazu(projektKey(w.projekt), "wt"); } });
    ((board && board.prs) || []).forEach(function (pr) { dazu(projektKey(pr.projekt), "pr"); });
    return liste;
  }
  function baumZeigen() {
    var wahl = el("projekt-wahl");
    if (wahl) {
      leeren(wahl);
      var liste = projekte();
      var optAlle = knoten("option", "Alle Projekte (" + liste.length + ")", wahl);
      optAlle.value = "";
      liste.forEach(function (p) {
        var h = harnessVon(p.name);
        var txt = p.name + " · " + (((board.issue_stand || {}).projekte || {})[p.name] || 0) + " Issues · " + p.wt + " WT · " + p.pr + " PR" + (h ? " · " + NAME[h] : "");
        var opt = knoten("option", txt, wahl);
        opt.value = p.name;
      });
      wahl.value = filter || "";
    }
    var a = el("aeste");
    if (a) { leeren(a); }
  }
  if (el("projekt-wahl")) {
    el("projekt-wahl").addEventListener("change", function (ev) {
      nurUngeklaert = false;
      filter = ev.target.value || "";
      zeigen();
    });
  }
  // --- #344: Orbit-Listen als großes Fenster (Worktrees | Pull Requests) ----------------------------
  var listenAusloeser = null;
  function listenOffen() { return !el("orbitlisten").classList.contains("hidden"); }
  function listenSchmal() {
    var ol = el("orbitlisten");
    if (ol && listenOffen()) { ol.classList.toggle("schmal", ol.clientWidth < 720); }
  }
  function listenReiter(welcher) {
    el("orbitlisten").setAttribute("data-reiter", welcher);
    el("ol-reiter-flug").setAttribute("aria-selected", String(welcher === "flug"));
    el("ol-reiter-schild").setAttribute("aria-selected", String(welcher === "schild"));
  }
  function listenBreite(prozent) {
    var p = Math.max(20, Math.min(80, Math.round(prozent)));
    el("dock-laufend").style.setProperty("--ol-links", p + "%");
    el("ol-trenner").setAttribute("aria-valuenow", String(p));
    try { localStorage.setItem("orbitdesk_ol_links", String(p)); } catch (_) {}
  }
  function listenOeffnen() {
    listenAusloeser = document.activeElement;
    el("orbitlisten").classList.remove("hidden");
    el("laufend-toggle").setAttribute("aria-expanded", "true");
    listenSchmal();
    el("ol-zu").focus();
  }
  function listenSchliessen() {
    el("orbitlisten").classList.add("hidden");
    el("laufend-toggle").setAttribute("aria-expanded", "false");
    var zurueck = listenAusloeser && document.contains(listenAusloeser) ? listenAusloeser : el("laufend-toggle");
    listenAusloeser = null;
    if (zurueck && zurueck.focus) { zurueck.focus(); }
  }
  if (el("orbitlisten")) {
    el("laufend-toggle").addEventListener("click", function () {
      if (listenOffen()) { listenSchliessen(); } else { listenOeffnen(); }
    });
    el("ol-zu").addEventListener("click", listenSchliessen);
    el("ol-max").addEventListener("click", function () {
      var gross = el("orbitlisten").classList.toggle("max");
      el("ol-max").setAttribute("aria-pressed", String(gross));
      el("ol-max").textContent = gross ? "Verkleinern" : "Maximieren";
      listenSchmal();
    });
    el("ol-reiter-flug").addEventListener("click", function () { listenReiter("flug"); });
    el("ol-reiter-schild").addEventListener("click", function () { listenReiter("schild"); });
    try {
      var gemerkt = parseFloat(localStorage.getItem("orbitdesk_ol_links"));
      if (gemerkt) { listenBreite(gemerkt); }
    } catch (_) {}
    var trenner = el("ol-trenner");
    trenner.addEventListener("pointerdown", function (e) {
      e.preventDefault();
      trenner.setPointerCapture(e.pointerId);
      function ziehen(ev) {
        var r = el("dock-laufend").getBoundingClientRect();
        if (r.width > 0) { listenBreite((ev.clientX - r.left) / r.width * 100); }
      }
      function los() {
        trenner.removeEventListener("pointermove", ziehen);
        trenner.removeEventListener("pointerup", los);
        trenner.removeEventListener("pointercancel", los);
      }
      trenner.addEventListener("pointermove", ziehen);
      trenner.addEventListener("pointerup", los);
      trenner.addEventListener("pointercancel", los);
    });
    trenner.addEventListener("keydown", function (e) {
      var jetzt = parseFloat(trenner.getAttribute("aria-valuenow")) || 50;
      if (e.key === "ArrowLeft") { e.preventDefault(); listenBreite(jetzt - 5); }
      if (e.key === "ArrowRight") { e.preventDefault(); listenBreite(jetzt + 5); }
    });
    trenner.addEventListener("dblclick", function () { listenBreite(50); });
    if (typeof ResizeObserver !== "undefined") { new ResizeObserver(listenSchmal).observe(el("orbitlisten")); }
    window.addEventListener("resize", listenSchmal);
  }
  if (el("sf-update")) {
    el("sf-update").addEventListener("click", function () {
      var ziel = filter ? " für das Projekt " + filter : "";
      fragen("Bitte prüfe, welche gemergten Lab-Änderungen" + ziel + " bereit für das Schaufensterrepo (agentic-ai-software-engineering) sind, und erstelle einen kurzen Plan vor der Übernahme.");
    });
  }

  // --- Schließbare Detailkarte im Pult (Abschnitt 5 / Schritt 2) ---------------------------------
  var nachtragLauf = 0;
  function nachtragSchluessel(z) {
    return "orbi.beleg." + JSON.stringify([z.thema,z.issue,z.branch,z.worktree,z.harness]);
  }
  function belegJetzt(z) {
    // Erst beim Klick lesen: Die Detailkarte kann vor dem letzten Versand gezeichnet worden sein (#341).
    try { return sessionStorage.getItem(nachtragSchluessel(z)); } catch (_) { return null; }
  }
  function nachtragOeffnen(ziel, beleg) {
    var dlg = el("nachtrag"), text = el("nachtrag-text"), status = el("nachtrag-status");
    var weiter = el("nachtrag-ok"), zurueck = el("nachtrag-zurueck"), ende = el("nachtrag-ende");
    var freigabe = "", fertig = false, wartet = false;
    function anzeigen(z) {
      el("nachtrag-ziel").textContent = z.thema + " · #" + z.issue + " · " + NAME[z.harness] + " · Hauptchat";
      el("nachtrag-branch").textContent = z.branch + " · " + z.worktree;
    }
    function eingabe() {
      freigabe = ""; text.readOnly = false; zurueck.hidden = true;
      weiter.textContent = "Ziel prüfen"; weiter.disabled = !text.value.trim();
      status.textContent = "Nur technische Ergänzungen. Bitte keine privaten Daten eingeben.";
    }
    var lauf = ++nachtragLauf;
    async function verfolgen(id) {
      if (!dlg.open || lauf !== nachtragLauf) return;
      var erneut = true;
      try {
        var r = await fetch("/api/orbi/nachtrag/status", {
          method:"POST", headers:{Authorization:"Bearer " + token(), "Content-Type":"application/json"},
          body:JSON.stringify({beleg:id})
        });
        var d = await r.json();
        if (!dlg.open || lauf !== nachtragLauf) return;
        if (r.status === 409) {
          status.textContent = d.fehler || "Nachweis nicht verfügbar."; return;
        }
        if (!r.ok || !d.zeit || !d.meldung) throw Error();
        var uhr = new Date(d.zeit).toLocaleTimeString("de-DE");
        var zeile = uhr + " · " + d.meldung;
        if (status.textContent !== zeile) status.textContent = zeile;
        erneut = d.status !== "umgesetzt";
      } catch (_) {
        if (lauf === nachtragLauf) status.textContent = "Status nicht erreichbar. Kein erneuter Versand.";
      }
      if (erneut && dlg.open && lauf === nachtragLauf) setTimeout(function () { verfolgen(id); }, 4000);
    }
    function ergebnis(meldung, id) {
      fertig = true;
      status.textContent = meldung + " Ob der Chat sie gelesen und umgesetzt hat, steht gleich hier.";
      if (id) {
        try { sessionStorage.setItem(nachtragSchluessel(ziel), id); } catch (_) {}
        verfolgen(id);
      }
      ende.textContent = "Schließen"; weiter.hidden = true; zurueck.hidden = true;
    }
    anzeigen(ziel);
    text.value = ""; weiter.hidden = false; ende.textContent = "Abbrechen";
    text.hidden = !!beleg;
    dlg.querySelector("label").hidden = !!beleg;
    el("nachtrag-titel").textContent = beleg ? "Letzter Nachtrag" : "Nachtrag über Orbi";
    eingabe();
    text.oninput = function () { if (!text.readOnly) weiter.disabled = !text.value.trim(); };
    zurueck.onclick = function () { eingabe(); text.focus(); };
    ende.onclick = function () { if (!wartet) dlg.close(); };
    dlg.oncancel = function (e) { if (wartet) e.preventDefault(); };
    dlg.onclose = function () {
      // Ein verzögertes close darf einen inzwischen neu geöffneten Entwurf nicht leeren.
      if (!dlg.open) { freigabe = ""; text.value = ""; }
    };
    weiter.onclick = async function () {
      if (wartet || fertig || !text.value.trim()) return;
      var senden = !!freigabe;
      wartet = true; text.readOnly = true; weiter.disabled = ende.disabled = zurueck.disabled = true;
      status.textContent = senden ? "Ziel erneut prüfen und senden …" : "Aktiven Hauptchat prüfen …";
      var body = senden ? {freigabe:freigabe, text:text.value} : {ziel:ziel, text:text.value};
      try {
        var r = await fetch("/api/orbi/nachtrag/" + (senden ? "freigeben" : "vorschau"), {
          method:"POST", headers:{Authorization:"Bearer " + token(), "Content-Type":"application/json"},
          body:JSON.stringify(body)
        });
        var d = await r.json();
        if (!r.ok) {
          if (senden && r.status !== 409) throw Error();
          eingabe(); status.textContent = d.fehler || "Ziel nicht prüfbar.";
        } else if (senden) {
          ergebnis(d.meldung || "Ob die Nachricht ankam, ist unklar. Sieh bitte erst im Chat nach, bevor du sie noch einmal schickst.", d.beleg);
        } else {
          if (!d.freigabe || !d.ziel) throw Error();
          anzeigen(d.ziel); freigabe = d.freigabe;
          status.textContent = "Ziel geprüft. Freigabe gilt 90 Sekunden für diesen Text.";
          weiter.textContent = "Einmal senden"; zurueck.hidden = false;
        }
      } catch (_) {
        if (senden) ergebnis("Ob die Nachricht ankam, ist unklar. Sieh bitte erst im Chat nach, bevor du sie noch einmal schickst.");
        else { eingabe(); status.textContent = "Zielprüfung nicht erreichbar."; }
      } finally {
        wartet = false; ende.disabled = zurueck.disabled = false;
        weiter.disabled = fertig || !text.value.trim();
      }
    };
    dlg.showModal();
    if (beleg) { ergebnis("Nachweis wird geprüft.", beleg); ende.focus(); }
    else text.focus();
  }
  function auftragChatWahl(inh, akt, flug) {
    if (!flug || !flug.issue || !flug.worktree || !flug.branch || board.stand_alter_s > 60 || board.signal_fehler ||
        !["127.0.0.1", "localhost", "[::1]"].includes(location.hostname)) return;
    var ziel = {thema:flug.thema, issue:flug.issue, branch:flug.branch, worktree:flug.worktree};
    var zugeordnet = flug.zugeordnet;
    var kandidaten = (flug.chat_kandidaten || []);
    if (!zugeordnet && !kandidaten.length) return;
    var box = knoten("div", undefined, inh, "chatwahl");
    if (zugeordnet) {
      var lage = zugeordnet.aktiv ? (zugeordnet.text || "aktiv") : ("ruht" + (zugeordnet.zeit ? " · " + signalZeit(zugeordnet) : ""));
      knoten("span", "Zugeordneter Chat · " + (NAME[harnessSchluessel(zugeordnet.harness)] || zugeordnet.harness) +
        " · " + lage + (zugeordnet.abweichend ? " · abweichender Startordner" : ""), box);
      if (zugeordnet.oeffnen) {
        var oeffnen = knoten("button", "Originalchat öffnen", akt);
        oeffnen.type = "button";
        oeffnen.onclick = async function () {
          oeffnen.disabled = true;
          try {
            var r = await fetch("/api/auftrag/chat/oeffnen", {method:"POST",
              headers:{Authorization:"Bearer " + token(), "Content-Type":"application/json"},
              body:JSON.stringify({ziel:ziel})});
            var d = await r.json();
            if (!r.ok || !d.id) throw Error(d.fehler || "Originalchat nicht geöffnet.");
            detailZeigen(null);
            fokusZeigen(flug.thema, d.programm);
            terminalVerbinden(d.id, d.programm);
          } catch (e) {
            oeffnen.disabled = false;
            meldung.textContent = e.message || "Originalchat nicht geöffnet.";
          }
        };
      }
      var loesenBtn = knoten("button", "Zuordnung lösen", box);
      loesenBtn.type = "button";
      var meldung = knoten("span", "Widerrufbar · Aktivität nur aus belegter Messung", box);
      loesenBtn.onclick = async function () {
        loesenBtn.disabled = true;
        try {
          var r = await fetch("/api/auftrag/chat", {method:"POST",
            headers:{Authorization:"Bearer " + token(), "Content-Type":"application/json"},
            body:JSON.stringify({ziel:ziel, loesen:true})});
          if (!r.ok) throw Error();
          if (box.isConnected) detailZeigen(null);
          await signaleLaden();
        } catch (e) { loesenBtn.disabled = false; meldung.textContent = "Zuordnung nicht gelöst. Bitte Karte neu öffnen."; }
      };
      return;
    }
    knoten("span", "Aktiven Chat diesem Arbeitsauftrag (#" + flug.issue + ") zuordnen", box);
    var wahl = knoten("select", undefined, box);
    wahl.setAttribute("aria-label", "Chat für Arbeitsauftrag auswählen");
    knoten("option", "Chat auswählen …", wahl).value = "";
    kandidaten.forEach(function (k) {
      var zeitText = k.zeit ? signalZeit(k) : "ohne Zeit";
      var text = (NAME[harnessSchluessel(k.harness)] || k.harness) + " · " + (k.aktiv ? (k.text || "aktiv") : "ruht") +
        " · " + zeitText + (k.abweichend ? " · abweichender Startordner" : "");
      knoten("option", text, wahl).value = k.id;
    });
    var bindenBtn = knoten("button", "Chat zuordnen", box);
    bindenBtn.type = "button"; bindenBtn.disabled = true;
    wahl.onchange = function () { bindenBtn.disabled = !wahl.value; };
    var hinweis = knoten("span", "Explizit & widerrufbar · keine automatische Bindung bei Mehrdeutigkeit", box);
    bindenBtn.onclick = async function () {
      if (!wahl.value) return;
      bindenBtn.disabled = true;
      try {
        var r = await fetch("/api/auftrag/chat", {method:"POST",
          headers:{Authorization:"Bearer " + token(), "Content-Type":"application/json"},
          body:JSON.stringify({ziel:ziel, chat_id:wahl.value})});
        var d = await r.json();
        if (!r.ok) throw Error(d.fehler || "Zuordnung nicht gespeichert.");
        if (box.isConnected) detailZeigen(null);
        await signaleLaden();
      } catch (e) { bindenBtn.disabled = false; hinweis.textContent = e.message || "Zuordnung nicht gespeichert."; }
    };
  }
  function chatWahl(inh, flug) {
    if (!flug.issue || board.stand_alter_s > 60 || board.signal_fehler ||
        !["127.0.0.1", "localhost", "[::1]"].includes(location.hostname)) return;
    var frei = (board.chatstand || []).filter(function (a) { return a.waehlbar; });
    if (!flug.quelle && (!frei.length || flug.status !== "unbekannt")) return;
    var box = knoten("div", undefined, inh, "chatwahl");
    var ziel = {thema:flug.thema, branch:flug.branch, worktree:flug.worktree, issue:flug.issue};
    knoten("span", flug.quelle ? "Angezeigt · " + flug.quelle + " · " + flug.harness :
      "Laufenden Chat bei #" + flug.issue + " anzeigen · keine Steuerrechte", box);
    var wahl, knopf;
    if (!flug.quelle) {
      wahl = knoten("select", undefined, box);
      wahl.setAttribute("aria-label", "Aktiven Chat auswählen");
      knoten("option", "Chat auswählen …", wahl).value = "";
      frei.forEach(function (a, i) {
        knoten("option", a.thema + " · " + a.harness + " · " + signalZeit(a), wahl).value = String(i);
      });
      wahl.onchange = function () { knopf.disabled = wahl.value === ""; };
    }
    knopf = knoten("button", flug.quelle ? "Zuordnung lösen" : "Chat anzeigen", box);
    knopf.type = "button"; knopf.disabled = !flug.quelle;
    var meldung = knoten("span", "Bis zum Laufende, Wechsel oder Neustart · höchstens 1 Stunde", box);
    knopf.onclick = async function () {
      var daten = {ziel:ziel};
      if (flug.quelle) daten.loesen = true;
      else {
        var a = frei[wahl.value];
        if (!a) return;
        Object.assign(daten, {quelle:a.thema, harness:a.harness, zeit:a.angebot_seit});
      }
      knopf.disabled = true;
      try {
        var r = await fetch("/api/anzeige/chat", {method:"POST",
          headers:{Authorization:"Bearer " + token(), "Content-Type":"application/json"},
          body:JSON.stringify(daten)});
        if (!r.ok) throw Error();
        if (box.isConnected) detailZeigen(null);
        await signaleLaden();
      } catch (e) { meldung.textContent = "Zuordnung nicht bestätigt. Bitte Karte neu öffnen."; }
    };
  }
  function issueNr(nr) {
    return ((board && board.issues) || []).filter(function (i) { return i.nummer === nr; })[0] || null;
  }
  // #395: Überblick statt Überschrift. Ziel und Plan stehen in der GitHub-Aufgabe, der Stand kommt aus Git und Chat.
  function danach(projekt, nr) {
    var liste = wartend(projekt), begonnen = begonneneIssues(board || {});
    liste = liste.filter(function (n) { return n === nr || !begonnen[n]; });
    var folge = issueNr(liste[liste.indexOf(nr) + 1]);
    return folge ? "#" + folge.nummer + " " + kurzTitel(folge.titel) : "";
  }
  function kurzZeigen(eltern, issue, projekt, jetzt) {
    var box = knoten("div", undefined, eltern, "kurz"), k = issue.kurz || {};
    function zeile(frage, text) { if (text) { knoten("b", frage, box); knoten("div", text, box); } }
    if (!issue.kurz) { knoten("div", "Für diese Aufgabe gibt es noch keine Kurzfassung.", box); }
    zeile("Worum geht es?", k.worum);
    zeile("Was hast du davon?", k.davon);
    zeile("Wie funktioniert es?", k.wie);
    function haken(frage, punkte, wort) {
      if (!punkte || !punkte.length) { return; }
      knoten("b", frage + " · " + punkte.filter(function (s) { return s.fertig; }).length + " von " + punkte.length + " " + wort, box);
      var liste = knoten("ul", undefined, box);
      punkte.forEach(function (s) { knoten("li", (s.fertig ? "✓ " : "○ ") + s.text, liste, s.fertig ? "fertig" : ""); });
    }
    haken("Plan", k.plan, "erledigt");
    haken("Testkriterien", k.test, "belegt");
    zeile("Jetzt gerade", jetzt);
    zeile("Danach", danach(projekt, issue.nummer));
  }
  // #532: Wann ein Issue angelegt und zuletzt bearbeitet wurde. Fehlt eine Zeit, steht nichts da.
  function tagKurz(iso, jetzt) {
    var d = new Date(iso), heute = jetzt || new Date();
    if (!iso || isNaN(d)) { return ""; }
    var gestern = new Date(heute.getFullYear(), heute.getMonth(), heute.getDate() - 1);
    var uhr = d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
    if (d.toDateString() === heute.toDateString()) { return "heute " + uhr; }
    if (d.toDateString() === gestern.toDateString()) { return "gestern " + uhr; }
    return d.toLocaleDateString("de-DE", d.getFullYear() === heute.getFullYear() ? { day: "2-digit", month: "2-digit" } :
      { day: "2-digit", month: "2-digit", year: "numeric" });
  }
  function issueZeiten(issue, jetzt) {
    var an = tagKurz(issue.erstellt, jetzt), neu = tagKurz(issue.aktualisiert, jetzt);
    var gleich = Math.abs(Date.parse(issue.aktualisiert) - Date.parse(issue.erstellt)) < 60000;     // nur angelegt, nie angefasst
    return [an ? "angelegt " + an : "", neu && !(an && gleich) ? "bearbeitet " + neu : ""].filter(Boolean).join(" · ");
  }
  function issueZeitVoll(issue) {
    function voll(iso) { return new Date(iso).toLocaleString("de-DE", { dateStyle: "medium", timeStyle: "short" }); }
    return [["Angelegt: ", issue.erstellt], ["Zuletzt bearbeitet: ", issue.aktualisiert]].filter(function (z) { return z[1] && !isNaN(Date.parse(z[1])); })
      .map(function (z) { return z[0] + voll(z[1]); });
  }
  function issueZeitZeigen(k, issue) {
    var text = issueZeiten(issue);
    if (text) { knoten("div", text, k, "issue-zeit").title = issueZeitVoll(issue).join("\n"); }
  }
  function worumZeigen(k, issue) {
    if (issue && issue.kurz && issue.kurz.worum) {
      k.insertBefore(knoten("div", issue.kurz.worum, null, "worum"), k.children[1] || null);
    }
  }
  // #451: das laufende Protokoll der Aufgabe, lokal gelesen
  async function commitsZeigen(eltern, ordner) {
    var box = knoten("div", undefined, eltern, "commits");
    knoten("b", "Commits", box);
    var hinweis = knoten("div", "werden gelesen …", box, "detail-zeile"), d;
    try {
      var r = await fetch("/api/commits?ordner=" + encodeURIComponent(ordner), { headers: { Authorization: "Bearer " + token() } });
      d = await r.json();
      if (!r.ok) { d = { commits: [], grund: d.fehler }; }
    } catch (e) { d = { commits: [], grund: "Die Commits ließen sich gerade nicht lesen." }; }
    if (!box.isConnected) { return; }
    hinweis.textContent = d.grund || (d.ordner ? "Dateien unter " + d.ordner : "");
    d.commits.forEach(function (c) {
      var z = knoten("details", undefined, box);
      knoten("summary", zeitKurz(c.zeit) + " · " + commitText(c.betreff) + " (" + c.dateien_anzahl + (c.dateien_anzahl === 1 ? " Datei)" : " Dateien)"), z);
      c.dateien.forEach(function (name) { knoten("div", name, z, "datei"); });
      if (c.dateien_anzahl > c.dateien.length) { knoten("div", "und " + (c.dateien_anzahl - c.dateien.length) + " weitere", z, "datei"); }
    });
    if (d.mehr) { knoten("div", "Ältere Commits stehen auf GitHub.", box, "detail-zeile"); }
  }
  // #437: Text von GitHub als Seite. Es entstehen nur feste Bausteine mit reinem Text, nie HTML aus dem Text.
  function textTeile(eltern, text) {
    var muster = /`([^`\n]+)`|\*\*([^*\n]+)\*\*|\[([^\]\n]+)\]\((https:\/\/[^\s)]+)\)|(https:\/\/[^\s<>)]+)/g, ab = 0, m;
    while ((m = muster.exec(text))) {
      if (m.index > ab) { knoten("span", text.slice(ab, m.index), eltern); }
      if (m[1]) { knoten("code", m[1], eltern); }
      else if (m[2]) { knoten("strong", m[2], eltern); }
      else {
        var a = knoten("a", m[3] || m[5], eltern);
        a.href = m[4] || m[5]; a.target = "_blank"; a.rel = "noopener noreferrer"; a.title = a.href;
      }
      ab = muster.lastIndex;
    }
    if (ab < text.length) { knoten("span", text.slice(ab), eltern); }
  }
  function textBauen(eltern, text) {
    var liste = null, art = "", absatz = [], code = null;
    function absatzZu() { if (absatz.length) { textTeile(knoten("p", undefined, eltern), absatz.join("\n")); absatz = []; } }
    function zu() { absatzZu(); liste = null; art = ""; }
    String(text || "").replace(/<!--[\s\S]*?-->/g, "").split("\n").forEach(function (z) {
      var m;
      if (/^\s*```/.test(z)) {
        if (code) { knoten("pre", code.join("\n"), eltern); code = null; } else { zu(); code = []; }
      } else if (code) { code.push(z); }
      else if (!z.trim()) { zu(); }
      else if ((m = /^#{1,6}\s+(.*)$/.exec(z))) { zu(); textTeile(knoten("h4", undefined, eltern), m[1]); }
      else if ((m = /^>\s?(.*)$/.exec(z))) { zu(); textTeile(knoten("blockquote", undefined, eltern), m[1]); }
      else if ((m = /^\s*(?:([-*+])|\d+[.)])\s+(.*)$/.exec(z))) {
        absatzZu();
        if (!liste || art !== (m[1] ? "ul" : "ol")) { art = m[1] ? "ul" : "ol"; liste = knoten(art, undefined, eltern); }
        var haken = /^\[([ xX])\]\s+(.*)$/.exec(m[2]), fertig = haken && haken[1] !== " ";
        var li = knoten("li", undefined, liste, haken ? "haken" + (fertig ? " fertig" : "") : "");
        textTeile(li, haken ? (fertig ? "☑ " : "☐ ") + haken[2] : m[2]);
      } else if (liste && /^\s+/.test(z)) { textTeile(liste.lastChild, " " + z.trim()); }      // Fortsetzung eines Punkts
      else { liste = null; absatz.push(z.trim()); }
    });
    if (code) { knoten("pre", code.join("\n"), eltern); }
    zu();
  }
  var beschrEntwurf = {};      // Angefangenes übersteht das Schließen der Karte, gespeichert wird nur auf Klick
  async function beschreibungZeigen(eltern, ziel) {
    var box = knoten("div", undefined, eltern, "beschr"), schluessel = ziel.art + "-" + ziel.nummer, d;
    var name = (ziel.art === "pr" ? "Pull Request #" : "Issue #") + ziel.nummer;
    knoten("b", "Beschreibung · " + name, box);
    var hinweis = knoten("div", "wird von GitHub gelesen …", box, "detail-zeile");
    function kopfzeilen() { return { Authorization: "Bearer " + token(), "Content-Type": "application/json" }; }
    try {
      var r = await fetch("/api/beschreibung?art=" + ziel.art + "&nummer=" + ziel.nummer, { headers: kopfzeilen() });
      d = await r.json();
      if (!r.ok) { throw new Error(d.fehler); }
    } catch (e) { if (box.isConnected) { hinweis.textContent = e.message || "Die Beschreibung ließ sich gerade nicht lesen."; } return; }
    if (!box.isConnected) { return; }
    function lesen(meldung) {
      leeren(box); knoten("b", "Beschreibung · " + name, box);
      if (meldung) { knoten("div", meldung, box, "detail-zeile"); }
      knoten("p", undefined, box).appendChild(knoten("strong", d.titel));
      if (d.text.trim()) { textBauen(box, d.text); } else { knoten("div", "Noch keine Beschreibung.", box, "detail-zeile"); }
      var leiste = knoten("div", undefined, box, "detail-aktionen");
      steuerKnopf(leiste, beschrEntwurf[schluessel] ? "Entwurf weiterschreiben" : "Bearbeiten", function () { bearbeiten(null); });
      if (d.url) { var a = knoten("a", "Auf GitHub öffnen ↗", leiste); a.href = d.url; a.target = "_blank"; a.rel = "noopener"; }
    }
    function bearbeiten(fremd) {
      var e = beschrEntwurf[schluessel] || (beschrEntwurf[schluessel] = { titel: d.titel, text: d.text, fassung: d.fassung });
      leeren(box); knoten("b", "Beschreibung ändern · " + name, box);
      if (fremd) {
        var f = knoten("div", undefined, box, "fremd");
        knoten("strong", "Auf GitHub steht inzwischen ein anderer Text. Es wurde nichts überschrieben.", f);
        knoten("p", undefined, f).appendChild(knoten("strong", fremd.titel));
        textBauen(f, fremd.text);
        var wahl = knoten("div", undefined, f, "detail-aktionen");
        steuerKnopf(wahl, "Text von GitHub nehmen", function () { delete beschrEntwurf[schluessel]; d = fremd; lesen("Dein Entwurf ist verworfen."); });
        steuerKnopf(wahl, "Meinen Text behalten und darüber speichern", function () { e.fassung = fremd.fassung; senden(); });
        knoten("b", "Dein Text", box);
      }
      var tl = knoten("label", "Titel", box), ti = knoten("input", undefined, tl), xl = knoten("label", "Beschreibung", box), tx = knoten("textarea", undefined, xl);
      ti.maxLength = 200; ti.value = e.titel; tx.value = e.text;
      ti.addEventListener("input", function () { e.titel = ti.value; });
      tx.addEventListener("input", function () { e.text = tx.value; });
      var stand = knoten("div", "Das Repo ist öffentlich: Gespeichertes kann jeder lesen.", box, "detail-zeile"); stand.setAttribute("role", "status");
      var leiste = knoten("div", undefined, box, "detail-aktionen"), ok = steuerKnopf(leiste, "Auf GitHub speichern", senden);
      steuerKnopf(leiste, "Abbrechen", function () { delete beschrEntwurf[schluessel]; lesen(""); });
      tx.focus();
      async function senden() {
        ok.disabled = true; stand.textContent = "Wird gespeichert …";
        try {
          var r = await fetch("/api/beschreibung", { method: "POST", headers: kopfzeilen(),
            body: JSON.stringify({ art: ziel.art, nummer: ziel.nummer, titel: e.titel, text: e.text, fassung: e.fassung }) });
          var x = await r.json();
          if (r.status === 409 && x.stand) { if (box.isConnected) { bearbeiten(x.stand); } return; }
          if (!r.ok) { throw new Error(x.fehler || "Nicht gespeichert."); }
          delete beschrEntwurf[schluessel]; d = x;
          if (box.isConnected) { lesen("Auf GitHub gespeichert."); }
          laden();
        } catch (err) { ok.disabled = false; stand.textContent = err.message || "Nicht gespeichert."; stand.classList.add("einst-warnung"); }
      }
    }
    lesen("");
  }
  function detailZeigen(daten) {
    el("detailkarte").classList.remove("steuerung", "neben");
    el("detailkarte").classList.toggle("breit", !!(daten && daten.beschreibung));
    if (!daten) { el("detailkarte").classList.add("hidden"); return; }
    el("detail-titel").textContent = daten.titel || "";
    var inh = el("detail-inhalt"), akt = el("detail-aktionen");
    leeren(inh); leeren(akt);
    if (daten.issue) {
      kurzZeigen(inh, daten.issue, daten.wartet || daten.thema, typeof daten.jetzt === "function" ? daten.jetzt() : daten.jetzt);
      if (daten.wartet) { sortierKnopf(inh, daten.wartet, daten.issue.nummer, function () { detailZeigen(daten); }); }
    }
    (daten.zeilen || []).forEach(function (z) { if (z) { knoten("div", z, inh, "detail-zeile"); } });
    if (daten.entwurf) {      // #439: diktiert, aber noch nicht bestätigt
      var vor = knoten("div", undefined, inh, "beschr"), rahmen = knoten("div", undefined, vor, "fremd");
      knoten("strong", "Vorschlag, noch nicht gespeichert. Sag „ja“ oder „nein“.", rahmen);
      knoten("p", undefined, rahmen).appendChild(knoten("strong", daten.entwurf.titel));
      textBauen(rahmen, daten.entwurf.text);
    }
    if (daten.beschreibung) { beschreibungZeigen(inh, daten.beschreibung); }
    if (daten.commitsVon && !daten.gelandet) { commitsZeigen(inh, daten.commitsVon); }
    if (daten.imLimit) {
      var warn = knoten("div", "⚠ Harness im Limit – das Shuttle treibt farblos im Orbit. Du kannst sofort ein anderes Harness übernehmen lassen oder die Automatik aktivieren.", inh, "detail-zeile");
      warn.style.color = "var(--warn)";
      warn.style.fontWeight = "600";
      var ueBtn = knoten("button", "⇄ Manuell übergeben", akt);
      ueBtn.type = "button";
      ueBtn.addEventListener("click", function () { steuerAktion("uebergabe", null, null); });
      if (daten.thema) {      // #279: auf das eigene Programm warten
        var wartetSchon = ((board.weiterfrei || {})[daten.thema] || {}).phase === "offen";
        steuerKnopf(akt, wartetSchon ? "Nicht mehr warten" : "Weiter, sobald frei …", function () { steuerAktion("weiter_frei", daten.thema, !wartetSchon); });
      }
      var autoBtn = knoten("button", "⚙ Automatik bei Limit einstellen", akt);
      autoBtn.type = "button";
      autoBtn.addEventListener("click", function () { steuerungOeffnen(); });
    }
    if (daten.landung) {
      var ansehen = knoten("button", "▶ Landung ansehen", akt);
      ansehen.type = "button";
      ansehen.addEventListener("click", function () {
        detailZeigen(null);
        if (startRuhe()) { tickerZeigen("Die Bewegung der Shuttles ist ausgeschaltet"); return; }
        landungZeigen(daten.landung);
      });
    }
    if (daten.runde) {
      var runde = knoten("button", "↻ Runde drehen", akt);
      runde.type = "button";
      runde.addEventListener("click", function () {
        detailZeigen(null);
        var sh = shuttles.filter(function (s) { return s.kennung === daten.runde; })[0];
        if (!orbitRunde(sh)) { tickerZeigen(bewegungRuhig() ? "Die Bewegung der Shuttles ist ausgeschaltet" : "Das Shuttle fliegt gerade schon"); }
      });
    }
    if (daten.gelandet && daten.worktree) {
      var aufBtn = knoten("button", "🧹 Worktree aufräumen & nächste Runde", akt);
      aufBtn.type = "button";
      aufBtn.addEventListener("click", function () {
        detailZeigen(null);
        fragen("Bitte prüfe und räume den gemergten Worktree " + daten.worktree + " auf und zeige das nächste offene Issue für " + (daten.thema || "das Projekt") + ".");
      });
    }
    if (daten.nummer) {
      var statusBtn = knoten("button", "Orbi nach Status fragen", akt);
      statusBtn.type = "button";
      statusBtn.addEventListener("click", function () {
        detailZeigen(null);
        fragen("Status #" + daten.nummer);
      });
      var schliessen = knoten("button", "Issue schließen", akt);
      schliessen.type = "button";
      schliessen.addEventListener("click", function () {
        if (window.confirm("Issue #" + daten.nummer + " wirklich schließen?")) {
          detailZeigen(null); issueAktion(daten.nummer, "schliessen");
        }
      });
      var umbenennen = knoten("button", "Umbenennen", akt);
      umbenennen.type = "button";
      umbenennen.addEventListener("click", function () {
        var neu = window.prompt("Neuer Titel für #" + daten.nummer, daten.titel || "");
        if (neu && neu.trim().length >= 3) { detailZeigen(null); issueAktion(daten.nummer, "titel", neu.trim()); }
      });
      // Nur ohne eindeutiges Projekt: Ein GitHub-Etikett legt es fest, da gäbe es nichts zu wählen (#594).
      if (!(daten.issue && issueProjekt(daten.issue))) {
        var zuordnen = knoten("button", "Projekt zuordnen", akt);
        zuordnen.type = "button";
        zuordnen.addEventListener("click", function () { projektDialog(daten.nummer, daten.thema); });
      }
    }
    var flug = daten.thema && belegung(daten.thema);
    if (flug && !daten.gelandet && (daten.nummer ? daten.nummer === flug.issue : daten.worktree === flug.worktree)) {
      auftragChatWahl(inh, akt, flug);
      chatWahl(inh, flug);
      if (flug.erkannt) {      // #444: im Arbeitsordner erkannt, aber noch nicht verbunden
        var fremd = flug.erkannt.quelle;
        knoten("div", "Ein Chat in " + (NAME[harnessSchluessel(flug.erkannt.harness)] || flug.erkannt.harness) + " schreibt in diesem Arbeitsordner" +
          (fremd ? ". Er gehört zum Projekt " + fremd + "." : ", ist aber nicht mit dem Projekt verbunden."), inh, "unter");
        if (!fremd) { steuerKnopf(akt, "Diesen Chat verbinden …", function () { steuerAktion("chat_verbinden", daten.thema, flug.erkannt.id); }); }
      }
      if (flug.status !== "aktiv") {      // #428: Orbi zeigt erst eine Vorschau, ungesicherte Dateien bleiben unberührt
        ["claude", "codex", "agy"].forEach(function (h) {
          steuerKnopf(akt, "In " + (h === "claude" ? "Claude" : NAME[h]) + " fortführen …", function () {
            detailZeigen(null); pultKleinSetzen(false); fragen(daten.thema + " in " + (h === "claude" ? "Claude" : NAME[h]) + " fortführen");
          });
        });
      }
      ["codex", "claude", "agy"].forEach(function (h) {
        var z = {thema:flug.thema, issue:flug.issue, branch:flug.branch, worktree:flug.worktree, harness:h};
        var id = belegJetzt(z);
        if (!id) return;
        var ansehen = knoten("button", "Letzter Nachtrag · " + NAME[h], akt);
        ansehen.type = "button";
        ansehen.onclick = function () { nachtragOeffnen(z, belegJetzt(z) || id); };
      });
    }
    if (flug && !flug.nur_anzeige && flug.status === "aktiv" && flug.issue && board.stand_alter_s <= 60 &&
        !daten.gelandet && !daten.imLimit &&
        (daten.nummer ? daten.nummer === flug.issue : daten.worktree === flug.worktree) &&
        ["codex", "claude", "agy"].includes(harnessSchluessel(flug.harness))) {
      var ziel = {thema:flug.thema, issue:flug.issue, branch:flug.branch,
                  worktree:flug.worktree, harness:harnessSchluessel(flug.harness)};
      var nachtrag = knoten("button", "Nachtrag an Hauptchat", akt);
      nachtrag.type = "button";
      nachtrag.addEventListener("click", function () { nachtragOeffnen(ziel); });
    }
    if (daten.sessionId && daten.harness) {
      var chatRun = knoten("button", "Chat fortsetzen (Terminal)", akt);
      chatRun.type = "button";
      chatRun.addEventListener("click", function () {
        detailZeigen(null);
        fokusZeigen(daten.thema);
        terminalMitResume(daten.harness, daten.sessionId);
      });
    }
    if (daten.thema) {
      var fokusBtn = knoten("button", "Kanban + Chat öffnen", akt);
      fokusBtn.type = "button";
      fokusBtn.addEventListener("click", function () { detailZeigen(null); fokusZeigen(daten.thema, daten.harness); });
      var chatBtn = knoten("button", "Chat / Status zu " + daten.thema + " abfragen", akt);
      chatBtn.type = "button";
      chatBtn.addEventListener("click", function () {
        detailZeigen(null);
        fragen("Wie ist der Stand bei " + daten.thema + "?");
      });
    }
    if (daten.url && !daten.beschreibung) {      // sonst steht der Link unter der Beschreibung
      var a = knoten("a", "Auf GitHub öffnen ↗", akt);
      a.href = daten.url; a.target = "_blank"; a.rel = "noopener";
      a.style.color = "#9fd2ff"; a.style.fontSize = ".74rem"; a.style.alignSelf = "center";
    }
    el("detailkarte").classList.remove("hidden");
  }
  el("detail-zu").addEventListener("click", function () { detailZeigen(null); });
  window.addEventListener("keydown", function (e) {
    if (e.key !== "Escape" || el("nachtrag").open || el("kosten-fenster").open) { return; }
    if (fokusProjekt) { fokusSchliessen(); return; }
    // #344: nur die oberste Ebene – erst die Detailkarte (z 6), dann die Orbit-Listen (z 5)
    if (!el("detailkarte").classList.contains("hidden")) { detailZeigen(null); return; }
    if (listenOffen()) { listenSchliessen(); }
  });

  // --- Projekt-Fokus (#160): Projekt gross auf dem Desk, die Spalten treten zurueck ---------------
  var fokusProjekt = "";
  function fokusKarte(eltern, titel, text, randfarbe) {
    var k = knoten("div", undefined, eltern, "fokus-karte");
    knoten("div", titel, k, "fokus-karte-titel");
    if (text) { knoten("div", text, k, "fokus-karte-text"); }
    if (randfarbe) { k.style.borderLeftColor = randfarbe; }
    return k;
  }
  function fokusBauen(projekt) {
    if (!board || !projekt || ziehen) { return; }      // nicht unter der Maus neu zeichnen
    var thema = themaZu(projekt) || {};
    el("fokus-name").textContent = projekt;
    var wt = (board.worktrees || []).filter(function (w) { return w.projekt === projekt && inArbeit(w); });
    var begonnen = begonneneIssues(board);
    var prs = (board.prs || []).filter(function (p) {
      return projektKey(p.projekt) === projektKey(projekt) || wt.some(function (w) { return w.branch === p.branch; });
    });
    var unter = [];
    if (thema.master) { unter.push("Harness: " + (NAME[harnessSchluessel(thema.master)] || thema.master)); }
    unter.push(wt.length + " in Arbeit", prs.length + " Pull Request(s)");
    var offen = (board.issues || []).filter(function (is) {
      return issueProjekt(is) === projektKey(projekt) && !begonnen[is.nummer];
    }).map(function (is) { return { i: is, p: projektKey(projekt) }; }).sort(function (a, b) { return position(a) - position(b); });
    unter.push(offen.length + " kommen noch");
    el("fokus-unter").textContent = unter.join(" · ");
    var kern = el("fokus-inhalt"); leeren(kern);
    var raster = knoten("div", undefined, kern, "fokus-raster");
    var sp1 = knoten("section", undefined, raster, "fokus-spalte");
    knoten("h3", "Was noch kommt", sp1);
    var vorgemerkt = (board.folgestarts || {})[projektKey(projekt)], fest = vorgemerkt && vorgemerkt.ziel && !(vorgemerkt.auto && vorgemerkt.phase === "offen");
    offen.forEach(function (e) {      // #438: dieselbe Reihenfolge wie in der Warteschlange und bei Orbi
      var k = fokusKarte(sp1, "#" + e.i.nummer + " " + e.i.titel, "");
      issueZeitZeigen(k, e.i);
      if (fest) { return; }
      sortierKnopf(k, e.p, e.i.nummer);
      if (wartend(e.p).indexOf(e.i.nummer) >= 0 && wartend(e.p).length > 1) { ziehbar(k, "aufgabe", e.i.nummer, e.p); }
    });
    var sp2 = knoten("section", undefined, raster, "fokus-spalte");
    knoten("h3", "In Arbeit", sp2);
    wt.filter(function (w) { return !prVon(w); }).forEach(function (w) {      // mit Pull Request steht es rechts daneben
      fokusKarte(sp2, arbeitName(w), arbeitsLage(w).text + " · " + wasFehlt(w), farbe(harnessVon(projekt)));
    });
    var sp3 = knoten("section", undefined, raster, "fokus-spalte");
    knoten("h3", "Pull Requests · CI", sp3);
    PR_STUFEN.forEach(function (st) {
      var teil = prs.filter(function (p) { return prStufe(p) === st[0]; });
      if (!teil.length) { return; }
      knoten("div", st[1] + " · " + teil.length, sp3, "fokus-stufe " + st[0]);
      teil.forEach(function (p) {
        var w = wt.filter(function (x) { return x.branch === p.branch; })[0];
        fokusKarte(sp3, aufgabeNr(p) + " " + p.titel.replace(/\s*\(#\d+\)$/, ""),
          [w ? arbeitsLage(w).text : "", CI_TEXT[p.ci] || "ohne Prüfung", mergePhase(p)].filter(Boolean).join(" · "));
      });
    });
    var sp4 = knoten("section", undefined, raster, "fokus-spalte");
    knoten("h3", "Abgeschlossen", sp4);
    var fertig = (board.gelandet || []).filter(function (p) { return projektKey(p.projekt) === projektKey(projekt); })
      .sort(function (a, b) { return String(b.gemergt || "").localeCompare(String(a.gemergt || "")); });
    fertig.slice(0, 15).forEach(function (p) {
      fokusKarte(sp4, aufgabeNr(p) + " " + p.titel.replace(/\s*\(#\d+\)$/, ""), "gemergt " + datum(p.gemergt));
    });
    if (fertig.length > 15) { knoten("div", "und " + (fertig.length - 15) + " ältere", sp4, "fokus-leer"); }
    if (!kern.querySelector(".fokus-karte")) { knoten("div", "Für dieses Projekt liegt gerade nichts vor.", kern, "fokus-leer"); }
  }
  function fokusZeigen(projekt, harness) {
    if (!projekt) { return; }
    fokusProjekt = projekt;
    fokusBauen(projekt);
    el("fokus").classList.remove("hidden");
    document.body.classList.add("fokus");
    // #360: den laufenden Chat mitlesen. Eine zweite Sitzung oeffnet nur „Chat fortsetzen (Terminal)“.
    mitlesenStart(projekt, harness);
    fokusWer(projekt);
  }
  // --- Laufenden Chat mitlesen (#360): nur Lesen, nur solange die Detailansicht offen ist ---------
  var mitlesenLauf = 0, mitlesenMarke = "", mitlesenZiel = null, chatSendet = false;
  var MITLESEN_ROLLE = { nutzer: "Du", agent: "Agent", werkzeug: "Werkzeuge" };
  var MITLESEN_STATUS = { rechnet: "arbeitet", bereit: "wartet auf Eingabe", inaktiv: "ruht" };
  function chatZeit(wert) {
    var d = new Date(wert);
    return !wert || isNaN(d) ? "" : d.toLocaleString("de-DE", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  }
  function mitlesenZeigen(d) {
    var kopf = el("mitlesen-kopf"), liste = el("mitlesen-liste");
    leeren(kopf);
    if (mitlesenZiel && mitlesenZiel.sitzung !== d.sitzung) {
      chatStatus("");
      chatQuittung = null;
    }
    mitlesenZiel = d.sitzung ? { thema: d.thema, harness: d.harness, sitzung: d.sitzung } : null;
    el("chat-senden").classList.toggle("hidden", !mitlesenZiel);
    if (!d.sitzung) { kopf.textContent = d.grund || d.fehler || "Kein Chat gefunden."; leeren(liste); return; }
    knoten("b", (NAME[d.harness] || d.harness) + " · " + (MITLESEN_STATUS[d.status] || "Zustand unbekannt"), kopf);
    kopf.appendChild(document.createTextNode(" · Sitzung " + d.sitzung + " · zuletzt " + (chatZeit(d.zeit) || "unbekannt")));
    if (chatQuittung && (chatQuittung.sid !== d.sitzung ||
        (d.auftrag && Date.parse(d.auftrag.zeit) >= Date.parse(chatQuittung.zeit)))) {
      chatQuittung = null;
      if (!chatSendet) chatStatus("");
    }
    var a = d.auftrag;      // #425: eingereiht, abgeholt und begonnen sind drei verschiedene Dinge
    if (a && a.meldung) { knoten("div", "Letzte Nachricht" + (chatZeit(a.zeit) ? " · " + chatZeit(a.zeit) : "") + ": " + a.meldung, kopf,
      "ml-auftrag " + a.status); }
    if (d.unveraendert) { return; }
    var unten = liste.scrollHeight - liste.scrollTop - liste.clientHeight < 40 || !mitlesenMarke;
    // #436: Aufgeklapptes und die gelesene Stelle überstehen das Nachladen. Der erste sichtbare Beitrag ist der Anker.
    var offen = {}, anker = null, versatz = 0, schon = {};
    Array.prototype.forEach.call(liste.children, function (z) {
      if (z.open) { offen[z.dataset.id] = true; }
      if (!anker && z.offsetTop + z.offsetHeight > liste.scrollTop) { anker = z.dataset.id; versatz = z.offsetTop - liste.scrollTop; }
    });
    leeren(liste);
    d.beitraege.forEach(function (b) {
      var id = b.zeit + "|" + b.rolle; schon[id] = (schon[id] || 0) + 1; id += "|" + schon[id];
      if (b.rolle === "gedanke") {
        var g = knoten("details", undefined, liste, "ml gedanke");
        g.dataset.id = id; g.open = !!offen[id];
        knoten("summary", "Gedanken" + (chatZeit(b.zeit) ? " · " + chatZeit(b.zeit) : ""), g);
        g.appendChild(document.createTextNode(b.text));
        return;
      }
      var z = knoten("div", undefined, liste, "ml " + b.rolle);
      z.dataset.id = id;
      knoten("b", (MITLESEN_ROLLE[b.rolle] || b.rolle) + (chatZeit(b.zeit) ? " · " + chatZeit(b.zeit) : ""), z);
      z.appendChild(document.createTextNode(b.text));
    });
    if (!d.beitraege.length) { liste.textContent = "Noch kein lesbarer Beitrag."; }
    mitlesenMarke = d.marke;
    if (unten) { liste.scrollTop = liste.scrollHeight; }
    else {
      Array.prototype.some.call(liste.children, function (z) {
        if (z.dataset.id !== anker) { return false; }
        liste.scrollTop = z.offsetTop - versatz;
        return true;
      });
    }
  }
  // #371: Enter sendet an die gezeigte Sitzung; der Server prüft sie erneut. Kein automatischer zweiter Versuch.
  var chatQuittung = null;
  function chatStatus(text, warn) {
    el("chat-status").textContent = text;
    el("chat-status").classList.toggle("warn", !!warn);
  }
  function chatKnopf() { el("chat-los").disabled = chatSendet || !el("chat-text").value.trim(); }
  async function chatSenden() {
    var feld = el("chat-text"), text = feld.value, ziel = mitlesenZiel, lauf = mitlesenLauf;
    if (chatSendet || !ziel || !text.trim()) { return; }
    chatQuittung = null;
    chatSendet = true; feld.readOnly = true; chatKnopf();
    chatStatus("Wird gesendet …");
    var meldung, gut = false;
    try {
      var r = await fetch("/api/chat/senden", { method: "POST",
        headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" },
        body: JSON.stringify({ thema: ziel.thema, harness: ziel.harness, sitzung: ziel.sitzung, text: text }) });
      var d = await r.json();
      gut = r.ok && d.ok; meldung = d.meldung || d.fehler || "Nicht gesendet.";
    } catch (e) {
      meldung = "Verbindung unterbrochen. Bitte im Chat nachsehen, bevor du erneut sendest.";
    }
    chatSendet = false; feld.readOnly = false;
    if (lauf === mitlesenLauf && mitlesenZiel && ziel.sitzung === mitlesenZiel.sitzung) {
      if (gut) { feld.value = ""; }
      chatQuittung = d && d.zeit ? { sid: ziel.sitzung, zeit: d.zeit } : null;
      chatStatus(meldung, !gut || (d && d.status === "wartet_auf_weckung"));
    }
    chatKnopf();
  }
  el("chat-senden").addEventListener("submit", function (e) { e.preventDefault(); chatSenden(); });
  el("chat-text").addEventListener("input", chatKnopf);
  el("chat-text").addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!e.repeat) { chatSenden(); } }
  });
  function terminalZeigen(auf) {
    el("terminal-bereich").classList.toggle("auf", auf);
    el("terminal-auf").textContent = auf ? "Terminal ausblenden" : "Terminal öffnen";
    el("terminal-auf").setAttribute("aria-expanded", String(auf));
  }
  el("terminal-auf").addEventListener("click", function () { terminalZeigen(!el("terminal-bereich").classList.contains("auf")); });
  async function mitlesenStart(projekt, harness) {
    var lauf = ++mitlesenLauf, takt = 4000;
    mitlesenZiel = null; el("chat-text").value = ""; el("chat-senden").classList.add("hidden");
    chatQuittung = null; chatStatus(""); chatKnopf();
    mitlesenMarke = "";
    el("mitlesen-kopf").textContent = "Chat wird geladen …";
    leeren(el("mitlesen-liste"));
    while (lauf === mitlesenLauf) {
      if (!document.hidden) {
        try {
          var r = await fetch("/api/chat/mitlesen?thema=" + encodeURIComponent(projekt) + "&harness=" +
            encodeURIComponent(harness || "") + "&marke=" + encodeURIComponent(mitlesenMarke),
            { headers: { Authorization: "Bearer " + token() } });
          var d = await r.json();
          if (lauf !== mitlesenLauf) { return; }
          takt = d.status === "rechnet" ? 1500 : 4000;     // #436: arbeitet der Chat, zügig nachladen
          if (r.ok) { mitlesenZeigen(d); } else { el("mitlesen-kopf").textContent = d.fehler || "Chat nicht lesbar."; }
        } catch (e) {
          if (lauf === mitlesenLauf) { el("mitlesen-kopf").textContent = "Verbindung unterbrochen – neuer Versuch …"; }
        }
      }
      await new Promise(function (weiter) { setTimeout(weiter, takt); });
    }
  }
  function mitlesenStop() { ++mitlesenLauf; }
  function fokusSchliessen() {
    terminalStoppen();
    mitlesenStop();
    el("terminal-bereich").classList.remove("offen");
    terminalZeigen(false);
    fokusProjekt = "";
    el("fokus").classList.add("hidden");
    document.body.classList.remove("fokus");
  }
  el("fokus-zu").addEventListener("click", function () { fokusSchliessen(); });

  // --- Terminal im Projekt-Fokus (#162): echte CLI im Pult, nur auf Klick -------------------------
  var terminalId = "", terminalSeit = 0, terminalTakt = null, terminalGeneration = 0, terminalLiest = false;
  function terminalZiel(ta) {
    if (!ta || ta.nur_anzeige) return "";
    if (harnessSchluessel(ta.harness) !== "codex") return ta.session_id || "";
    if (ta.status !== "aktiv" || !ta.thema || !ta.worktree || !ta.branch) return "";
    return { thema: ta.thema, worktree: ta.worktree, branch: ta.branch };
  }
  function terminalStatus(text) { el("terminal-status").textContent = text || ""; }
  function terminalMeldung(programm, daten) {
    if (daten.fehler) return `${programm}: Fehler – ${daten.fehler}`;
    if (daten.laeuft) {
      return `${programm}: ${daten.ausgabe ? "läuft" : "startet"}`;
    }
    return `${programm}: beendet${daten.exitcode != null ? ` (Exitcode ${daten.exitcode})` : ""}`;
  }
  function terminalPost(url, daten) {
    return fetch(url, {
      method: "POST",
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" },
      body: JSON.stringify(daten)
    }).then(function (r) { return r.json(); });
  }
  async function terminalHolen() {
    if (!terminalId || terminalLiest) return;
    var id = terminalId;
    terminalLiest = true;
    try {
      var r = await fetch("/api/terminal/" + terminalId + "?seit=" + terminalSeit,
        { headers: { Authorization: "Bearer " + token() } });
      var d = await r.json();
      if (terminalId !== id) return;
      if (d.fehler && !d.id) { terminalBeenden(d.fehler); return; }
      var aus = el("terminal-ausgabe");
      if (typeof d.bild === "string" || (d.zeilen && d.zeilen.length)) {
        if (typeof d.bild === "string") aus.textContent = d.bild;
        else aus.textContent = (aus.textContent + d.zeilen.map(function (z) { return z.text + "\n"; }).join("")).slice(-200000);
        aus.scrollTop = aus.scrollHeight;
        terminalSeit = Math.max(0, d.naechste - 1);
      }
      var meldung = terminalMeldung(d.programm, d);
      if (d.laeuft === false && d.fertig !== false) terminalBeenden(meldung);
      else terminalStatus(meldung);
    } catch (e) {
      if (terminalId === id) terminalStatus("Verbindung unterbrochen – neuer Versuch …");
    } finally { terminalLiest = false; }
  }
  function terminalBeenden(grund) {
    if (terminalTakt) { clearInterval(terminalTakt); terminalTakt = null; }
    terminalId = ""; terminalSeit = 0;
    el("terminal-stop").disabled = true;
    el("terminal-wahl").disabled = el("terminal-start").disabled = false;
    terminalStatus(grund || "");
  }
  function terminalVerbinden(id, programm) {
    if (!id) return;
    if (terminalTakt) { clearInterval(terminalTakt); terminalTakt = null; }
    var wahl = el("terminal-wahl");
    if (programm) wahl.value = programm;
    terminalZeigen(true);
    el("terminal-bereich").classList.add("offen");
    el("terminal-wahl").disabled = el("terminal-start").disabled = true;
    el("terminal-ausgabe").textContent = "";
    el("terminal-eingabe").value = "";
    terminalId = id; terminalSeit = 0;
    el("terminal-stop").disabled = false;
    terminalStatus((programm || wahl.value) + ": Originalchat verbunden …");
    terminalTakt = setInterval(terminalHolen, 700);
    terminalHolen();
  }
  function terminalMitResume(harness, id) {
    if (!id || el("terminal-start").disabled) return;
    var wahl = el("terminal-wahl");
    wahl.value = harness;
    var bereich = el("terminal-bereich");
    if (bereich && bereich.scrollIntoView) bereich.scrollIntoView({ block: "nearest", behavior: "smooth" });
    terminalStarten(id);
  }
  async function terminalStarten(resumeId) {
    if (el("terminal-start").disabled) return;
    var programm = el("terminal-wahl").value, generation = ++terminalGeneration;
    terminalZeigen(true);
    el("terminal-bereich").classList.add("offen");
    el("terminal-wahl").disabled = el("terminal-start").disabled = true;
    el("terminal-ausgabe").textContent = "";
    el("terminal-eingabe").value = "";
    terminalStatus(programm + ": startet …");
    var ziel = typeof resumeId === "object" ? { programm: programm, arbeit: resumeId } :
      resumeId ? { programm: programm, resume: resumeId } : { programm: programm };
    try {
      var d = await terminalPost("/api/terminal/start", ziel);
      if (generation !== terminalGeneration) {
        if (d.id) await terminalPost("/api/terminal/" + d.id + "/stop", {});
        return;
      }
      if (!d.id) { terminalBeenden(d.fehler || "Start fehlgeschlagen"); return; }
      terminalId = d.id; terminalSeit = 0;
      el("terminal-stop").disabled = false;
      terminalTakt = setInterval(terminalHolen, 700);
      terminalHolen();
    } catch (e) {
      if (generation === terminalGeneration) terminalBeenden("Start fehlgeschlagen");
    }
  }
  async function terminalSenden(taste) {
    var feld = el("terminal-eingabe"), text = taste ? "" : feld.value, id = terminalId;
    if (!id || (!text && !taste)) return;
    try {
      var d = await terminalPost("/api/terminal/" + id + "/input", {text: text, taste: taste || ""});
      if (id !== terminalId) return;
      if (!d.ok) { terminalStatus(d.fehler || "Eingabe nicht gesendet"); return; }
      if (!taste && feld.value === text) feld.value = "";
      terminalHolen();
    } catch (e) { if (id === terminalId) terminalStatus("Eingabe nicht gesendet"); }
  }
  async function terminalStoppen() {
    var id = terminalId;
    ++terminalGeneration;
    if (!id) { terminalBeenden(""); return; }
    try {
      var d = await terminalPost("/api/terminal/" + id + "/stop", {});
      if (id !== terminalId) return;
      if (d.ok) terminalBeenden("beendet");
      else terminalStatus(d.fehler || "Stop nicht bestätigt");
    } catch (e) { if (id === terminalId) terminalStatus("Stop nicht bestätigt"); }
  }
  el("terminal-start").addEventListener("click", function () { terminalStarten(); });
  el("terminal-stop").addEventListener("click", function () { terminalStoppen(); });
  el("terminal-eingabe").addEventListener("keydown", function (e) {
    if (!terminalId || e.isComposing) return;
    var codex = el("terminal-wahl").value === "codex", taste = "";
    if (e.key === "Enter") {
      if (e.repeat) return;
      if (!this.value && codex) taste = "Enter";
    } else if (codex && !this.value && ["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Escape"].includes(e.key)) {
      taste = e.key;
    } else if (codex && e.ctrlKey && e.key === "c" && !this.value && !window.getSelection().toString()) {
      taste = "Ctrl+C";
    } else return;
    e.preventDefault(); e.stopPropagation(); terminalSenden(taste);
  });

  // --- Steuerung (#111): dieselben Aktionen wie Tk-Übersicht/Tray, erst Rückfrage, dann „Ja“ ----------
  var steuer = null, limitAbgelehnt = {};
  var steuerRuheBis = 0;   // #387: nach einer bestätigten Änderung liefert der Server noch kurz den vorgehaltenen alten Stand
  function steuerAbrufen(danach) {
    if (steuer && Date.now() < steuerRuheBis) { if (danach) { danach(); } return; }
    fetch("/api/steuerung", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (d && !(steuer && Date.now() < steuerRuheBis)) { steuer = d; limitFrage(); }
        if (danach) { danach(); }
      })
      .catch(function () { /* Steuerung bleibt beim letzten Stand */ });
  }
  function steuerFrageFeld() {   // im Projekt-Fokus erscheint die Rückfrage dort, sonst in den Einstellungen
    if (!el("fokus").classList.contains("hidden")) { return el("fokus-frage"); }
    if (!steuerKarteOffen()) { steuerungOeffnen(); }
    return el("steuer-frage");
  }
  function steuerNeuZeigen() {
    if (!el("fokus").classList.contains("hidden")) { fokusWer(fokusProjekt); }
    else if (verwSicht && steuerKarteOffen()) { leeren(el("steuer-frage")); el("steuer-frage").classList.add("hidden"); }   // Eingaben bleiben
    else if (steuerKarteOffen()) { steuerungOeffnen(); }
  }
  function steuerFertig(titel, y, art, thema, wert) {
    var text = y.ok ? y.d.text : (y.d.fehler || "Nicht möglich.");
    if (y.ok && y.d.ok) { verwSicht = ""; }
    if (y.ok && y.d.ok) { steuerRuheBis = Date.now() + 14500; steuerLokal(art, thema, wert); }   // Server erneuert im Hintergrund
    steuerNeuZeigen();
    var f = steuerFrageFeld();     // Das Ergebnis steht dort, wo gerade geklickt wurde, und zusätzlich im Verlauf
    if (f) { leeren(f); f.classList.remove("hidden"); knoten("div", text, f); steuerKnopf(f, "OK", steuerNeuZeigen); }
    blase("⚙ " + titel + (art === "tablet_schluessel" && y.ok ? ": angelegt." : ": " + text), "orbi hinweis");      // der Schlüssel bleibt aus dem Verlauf
    limitFrage();
    setTimeout(function () { steuerAbrufen(); }, 15000);
    laden();
  }
  function steuerPost(daten) {
    return fetch("/api/steuerung", { method: "POST", body: JSON.stringify(daten),
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); });
  }
  function steuerAktion(art, thema, wert) {
    var daten = { art: art, thema: thema, wert: wert };
    steuerPost(daten).then(function (x) {
      if (x.ok && x.d.wartet === false) { steuerFertig(x.d.titel, x, art, thema, wert); return; }
      var f = steuerFrageFeld();
      if (!f) { return; }
      leeren(f); f.classList.remove("hidden");
      f.scrollIntoView({ block: "nearest" });
      if (!x.ok) { knoten("div", x.d.fehler || "Nicht möglich.", f); steuerKnopf(f, "OK", steuerNeuZeigen); return; }
      knoten("div", x.d.frage || "", f);
      steuerKnopf(f, "✅ Ja", function () {
        daten.bestaetigt = true;
        steuerPost(daten).then(function (y) { steuerFertig(x.d.titel, y, art, thema, wert); });
      });
      steuerKnopf(f, "✖ Nein", steuerNeuZeigen);
    }).catch(function (err) { blase("Einstellungen: " + err.message, "orbi hinweis"); });
  }
  function steuerLokal(art, thema, wert) {
    // bestätigte Änderung sofort zeigen, bis der vorgehaltene Stand im Hintergrund erneuert ist
    if (!steuer) { return; }
    if (["master", "auto", "alle"].indexOf(art) >= 0) {     // die Auskunft „bei Limit“ stimmt bis zum neuen Stand nicht mehr
      (steuer.themen || []).forEach(function (t) { if (!thema || t.thema === thema) { t.aussicht = null; } });
    }
    if (art === "automatik") { steuer.automatik = wert; }
    else if (art === "rueckweg") { steuer.kaskade_rueckweg = wert; }
    else if (art === "schwelle") { steuer.schwelle = wert; }
    else if (art === "weg") { steuer.automatik_weg = wert; }
    else if (art === "standard_master") { steuer.standard_master = wert; }
    else if (art === "tablet") { steuer.tablet.umfang = wert; }
    else if (art === "tablet_geraet") { steuer.tablet.geraet = wert; }
    else if (art === "tablet_schluessel") { steuer.tablet.schluessel = true; }
    else if (["stimme", "hinweise", "sensibel", "master_folgt"].indexOf(art) >= 0) { if (steuer.orbi) { steuer.orbi[art] = wert; } }
    else if (art === "projekt_loeschen") { steuer.themen = (steuer.themen || []).filter(function (t) { return t.thema !== thema; }); }
    else if (art === "modell") {
      (steuer.themen || []).forEach(function (t) { if (t.thema === thema) { t.modell_wert = wert; } });
    }
    else {
      var feld = { master: "master_wert", ausfuehrer: "worker_wert", pruefer: "pruefer_wert", auto: "paar_aktiv", arbeitsweise: "arbeitsweise",
        weiter: "weiter", programme: "programme" }[art];
      (steuer.themen || []).forEach(function (t) { if (feld && t.thema === thema) { t[feld] = wert; } });
    }
  }
  function steuerKnopf(eltern, text, fn) {
    var b = knoten("button", text, eltern, "mini-knopf"); b.type = "button"; b.style.marginRight = "6px";
    b.addEventListener("click", fn);
    return b;
  }
  function steuerKarteOffen() {
    return el("detailkarte").classList.contains("steuerung") && !el("detailkarte").classList.contains("hidden");
  }
  function auswahl(eltern, optionen, aktuell, fn) {
    var s = knoten("select", undefined, eltern);
    optionen.forEach(function (o) {
      var opt = knoten("option", o.text, s); opt.value = String(o.wert);
      if (String(o.wert) === String(aktuell)) { opt.selected = true; }
    });
    s.addEventListener("change", function () { fn(s.value); });
    return s;
  }
  // #393: Alle Einstellungen in normalen Worten; dieselben Aktionen wie bisher, erst Rückfrage, dann „Ja“.
  function einstAbschnitt(eltern, text) { return knoten("div", text, eltern, "einst-abschnitt"); }
  function einstZeile(eltern, text, hilfe) {
    var z = knoten("div", undefined, eltern, "steuer-zeile"), links = knoten("span", text, z);
    if (hilfe) { knoten("span", hilfe, links, "einst-hilfe"); }
    return z;
  }
  function einstSchalter(eltern, text, hilfe, wert, art) {
    var z = einstZeile(eltern, text, hilfe);
    if (typeof wert !== "boolean") { knoten("span", "gerade nicht lesbar", z); return; }
    auswahl(z, [{ wert: true, text: "an" }, { wert: false, text: "aus" }], wert, function (v) { steuerAktion(art, null, v === "true"); })
      .setAttribute("aria-label", text);
  }
  function einstWahl(liste, automatik) {
    return (liste || []).map(function (o) { return { wert: o.wert, text: o.wert === automatik ? "automatisch" : o.text }; });
  }
  function einstLimitText(t) {
    if (!t.aussicht) { return "bei Limit: nicht prüfbar"; }
    return "bei Limit: " + (t.aussicht.wechselt ? "wechselt zu " + (NAME[t.aussicht.ziel] || t.aussicht.ziel) : "bleibt stehen, " + t.aussicht.grund);
  }
  function programmFolge(eltern, t) {        // #200: Wer springt bei Limit zuerst ein?
    var z = knoten("div", undefined, eltern, "programm-folge"), fehlen = REIHE.filter(function (h) { return t.programme.indexOf(h) < 0; });
    knoten("span", "Bei Limit springt ein, von links nach rechts:", z, "einst-hilfe");
    t.programme.forEach(function (h, i) {
      var b = steuerKnopf(z, (i + 1) + ". " + NAME[h] + (i ? " ◂" : ""), function () {
        var neu = t.programme.slice(); neu.splice(i, 1); neu.splice(i - 1, 0, h);
        steuerAktion("programme", t.thema, neu);
      });
      b.disabled = i === 0; b.title = i ? NAME[h] + " einen Platz nach vorn" : NAME[h] + " steht vorn";
    });
    fehlen.forEach(function (h) {
      steuerKnopf(z, "+ " + NAME[h], function () { steuerAktion("programme", t.thema, t.programme.concat(h)); });
    });
    if (t.master_wert !== "kontingent") { knoten("span", "Gilt nur, wenn „Zuständig“ auf automatisch steht.", z, "einst-hilfe"); }
  }
  function einstFelder(eltern, t) {
    var d = steuer, felder = knoten("div", undefined, eltern, "einst-felder");
    function feld(text, optionen, aktuell, art, um) {
      var l = knoten("label", text, felder);
      auswahl(l, optionen, aktuell, function (v) { steuerAktion(art, t.thema, um ? um(v) : v); });
    }
    if ((d.wechsel_themen || []).indexOf(t.thema) >= 0) { knoten("span", "Eine Übergabe läuft gerade. Danach kannst du wieder ändern.", felder); return; }
    feld("Zuständig", einstWahl(d.wahl.master, "kontingent"), t.master_wert, "master");
    feld("Setzt um", einstWahl(d.wahl.ausfuehrer, "workflow"), t.worker_wert, "ausfuehrer");
    if ((t.modelle || []).length) {
      feld("Modell", t.modelle.map(function (m) { return { wert: m.wert === null ? "" : m.wert, text: m.text }; }),
        t.modell_wert === null ? "" : t.modell_wert, "modell", function (v) { return v === "" ? null : v; });
    }
    feld("Prüft", einstWahl(d.wahl.pruefer, "automatisch"), t.pruefer_wert, "pruefer");
    if (t.arbeitsweise) { feld("Arbeitsweise", d.wahl.arbeitsweise, t.arbeitsweise, "arbeitsweise"); }
    if (typeof t.paar_aktiv === "boolean") {
      feld("Wechselt bei Limit", [{ wert: true, text: "ja" }, { wert: false, text: "nein" }], t.paar_aktiv, "auto", function (v) { return v === "true"; });
    }
    if (typeof t.weiter === "boolean") {      // #200
      feld("Nach einer Aufgabe die nächste starten", [{ wert: true, text: "ja" }, { wert: false, text: "nein" }], t.weiter, "weiter", function (v) { return v === "true"; });
    }
    if (typeof t.anstoss === "boolean") {      // #632
      feld("Orbi antwortet, wenn der Chat stehen bleibt", [{ wert: true, text: "ja" }, { wert: false, text: "nein" }], t.anstoss, "anstoss", function (v) { return v === "true"; });
    }
    var zielHier = Object.values((board && board.codexziele) || {}).filter(function (z) { return z.thema === t.thema && z.knopf; })[0];
    if (zielHier) {      // #593: auch für Projekte ohne wartende Aufgaben
      var zielZeile = knoten("div", zielHier.text + " ", eltern, "detail-zeile");
      steuerKnopf(zielZeile, "Ziel fortsetzen", function () { steuerAktion("zielstart", t.thema, true); });
    }
    if (typeof t.zielweiter === "boolean") {      // #593
      feld("Codex-Ziel nach dem Limit selbst fortsetzen", [{ wert: true, text: "ja" }, { wert: false, text: "nein" }], t.zielweiter, "zielweiter", function (v) { return v === "true"; });
    }
    if (typeof t.landen === "boolean") {      // #432
      feld("Pull Requests zu Ende bringen", [{ wert: true, text: "ja" }, { wert: false, text: "nein" }], t.landen, "landen", function (v) { return v === "true"; });
    }
    if ((t.programme || []).length) { programmFolge(eltern, t); }
  }
  function fokusWer(projekt) {      // im Projekt-Fokus: wer ist zuständig, und hier umstellen
    var ziel = el("fokus-wer"); leeren(ziel);
    var frage = knoten("div", undefined, ziel); frage.id = "fokus-frage"; frage.classList.add("hidden");
    if (!steuer) { steuerAbrufen(function () { if (steuer && fokusProjekt === projekt) { fokusWer(projekt); } }); return; }
    var name = (themaZu(projekt) || {}).thema || projekt;
    var t = (steuer.themen || []).filter(function (x) { return x.thema === name; })[0];
    if (!t) { return; }
    einstFelder(ziel, t);
    knoten("span", einstLimitText(t), ziel, "einst-hilfe");
  }
  function steuerungOeffnen() {
    if (!steuer) { steuerAbrufen(function () { if (steuer) { steuerungOeffnen(); } }); return; }
    var d = steuer, kartei = el("detailkarte"), inh = el("detail-inhalt"), akt = el("detail-aktionen"), warOffen = steuerKarteOffen();
    var stelle = warOffen ? kartei.scrollTop : 0, offeneProjekte = {};
    Array.prototype.forEach.call(warOffen ? inh.querySelectorAll("details[open]") : [], function (x) { offeneProjekte[x.dataset.thema] = true; });
    verwSicht = "";
    el("detail-titel").textContent = "Einstellungen"; kartei.classList.remove("breit");
    leeren(inh); leeren(akt);
    kartei.classList.add("steuerung");
    var frage = knoten("div", undefined, inh); frage.id = "steuer-frage"; frage.classList.add("hidden");
    if (!d.schreiben) { knoten("div", d.schreib_hinweis || "Nur Anzeige.", inh, "detail-zeile"); }
    (d.warnungen || []).forEach(function (w) { knoten("div", "⚠ " + w, inh, "detail-zeile einst-warnung"); });

    einstAbschnitt(inh, "Wenn ein Abo im Limit ist");
    einstSchalter(inh, "Automatisch wechseln", "OrbitDesk gibt die Arbeit an das nächste freie Programm.", d.automatik, "automatik");
    einstSchalter(inh, "Danach zurückwechseln", "Sobald das frühere Programm wieder frei ist.", d.kaskade_rueckweg, "rueckweg");
    einstSchalter(inh, "Letzte Wünsche aus dem Chat mitgeben", "Bei jeder Übergabe gehen Aufgabe, Plan und Stand mit. Ist das an, auch die letzten drei Wünsche und die letzte Antwort, geprüft auf Persönliches.", d.chat_zusammenhang, "chat_zusammenhang");
    auswahl(einstZeile(inh, "Ein Abo gilt als voll ab"), (d.schwellen || []).map(function (w) { return { wert: w, text: w + " %" }; }), d.schwelle,
      function (v) { steuerAktion("schwelle", null, Number(v)); }).setAttribute("aria-label", "Ein Abo gilt als voll ab");
    if ((d.wege || []).length) {
      auswahl(einstZeile(inh, "Wohin gewechselt wird"), d.wege.map(function (w) {
        return { wert: w.wert, text: w.wert === "alt" ? "direkt an Codex (früherer Weg)" : "zum ersten freien Programm" }; }), d.automatik_weg,
        function (v) { steuerAktion("weg", null, v); }).setAttribute("aria-label", "Wohin gewechselt wird");
    }
    var geprueft = (d.themen || []).filter(function (t) { return t.aussicht; });
    var bereit = geprueft.filter(function (t) { return t.aussicht.wechselt; }).length;
    knoten("div", !geprueft.length ? "Welche Projekte wechseln würden, ist gerade nicht prüfbar." :
      bereit + " von " + geprueft.length + " Projekten " + (d.automatik ? "wechseln" : "könnten wechseln") +
      ". Der Grund steht unten beim Projekt.", inh, "detail-zeile");
    var alle = knoten("span", undefined, einstZeile(inh, "Alle Projekte auf einmal", "Zuständig ist dann immer das erste freie Programm."));
    steuerKnopf(alle, "Automatisch für alle", function () { steuerAktion("alle", null, "kontingent"); });
    steuerKnopf(alle, "Wie vorher", function () { steuerAktion("alle", null, "zurueck"); });
    // #125: Übergabe von Hand und offene Übergaben
    steuerKnopf(einstZeile(inh, "Übergabe von Hand", "Projekt, Ziel und Chats selbst wählen, laufende Übergaben ansehen."), "Öffnen",
      function () { verwOeffnen("uebergabe"); });
    (d.vorgaenge || []).forEach(function (v) {
      steuerKnopf(einstZeile(inh, "Offene Übergabe: " + v.thema, v.phase), "Weiterführen", function () { steuerAktion("fortsetzen", null, v.id); });
    });

    var projekte = einstAbschnitt(inh, "Wer arbeitet woran"); projekte.id = "einst-projekte"; projekte.tabIndex = -1;
    (d.themen || []).forEach(function (t) {
      var p = knoten("details", undefined, inh, "einst-projekt"); p.dataset.thema = t.thema; p.open = !!offeneProjekte[t.thema];
      var kopf = knoten("summary", undefined, p);
      knoten("b", t.thema, kopf);
      knoten("span", (t.master_wert === "kontingent" ? "automatisch" : t.master) + " · " + einstLimitText(t), kopf);
      einstFelder(p, t);
      if (t.aktivitaet) { knoten("span", t.aktivitaet, p, "einst-hilfe"); }
      if (typeof t.weiter === "boolean") { steuerKnopf(p, "Ziel bearbeiten", function () { verwOeffnen("ziel", t.thema); }); }   // nicht bei sensiblen Projekten
      if (typeof t.weiter === "boolean") { steuerKnopf(p, "Projekt löschen", function () { steuerAktion("projekt_loeschen", t.thema, null); }); }
    });
    var gleich = projektfolge();
    auswahl(einstZeile(inh, "Projekte gleichzeitig", "So viele arbeiten höchstens nebeneinander, damit der PC flüssig bleibt."),
      [1, 2, 3, 4, 5].map(function (n) { return { wert: n, text: "höchstens " + n }; }), gleich.grenze,
      function (v) { folgeSenden("/api/projekt/folge", { grenze: Number(v) }, "projektfolge"); }).setAttribute("aria-label", "Projekte gleichzeitig");
    if ((d.standard_wahl || []).length) {
      auswahl(einstZeile(inh, "Standard für alle anderen Projekte"), d.standard_wahl, d.standard_master,
        function (v) { steuerAktion("standard_master", null, v); }).setAttribute("aria-label", "Standard für alle anderen Projekte");
    }
    var neu = knoten("span", undefined, einstZeile(inh, "Neues Projekt"));
    var neuName = knoten("input", undefined, neu); neuName.id = "thema-neu"; neuName.placeholder = "name-mit-bindestrich";
    neuName.maxLength = 80;
    var neuMaster = auswahl(neu, einstWahl(d.wahl.master, "kontingent"), "claude", function () {});
    steuerKnopf(neu, "Anlegen", function () {
      steuerAktion("thema_anlegen", null, { thema: neuName.value.trim(), master: neuMaster.value });
    });
    steuerKnopf(einstZeile(inh, "Projekt aus einem Chat", "Chats finden, die noch zu keinem Projekt gehören."), "Suchen", function () { verwOeffnen("chats"); });

    steuerKnopf(einstZeile(inh, "Verlauf", "Erledigte Aufgaben, Pull Requests, Branches und was wann aufgeräumt wurde."), "Öffnen", function () { verwOeffnen("verlauf"); });

    if (d.orbi) {
      einstAbschnitt(inh, "Orbi");
      auswahl(einstZeile(inh, "Stimme"), d.orbi.stimmen, d.orbi.stimme, function (v) { steuerAktion("stimme", null, v); }).setAttribute("aria-label", "Stimme");
      auswahl(einstZeile(inh, "Hinweise", "Zum Beispiel, wenn ein Chat fertig ist oder ein Limit naht."), d.orbi.hinweis_wahl, d.orbi.hinweise,
        function (v) { steuerAktion("hinweise", null, v); }).setAttribute("aria-label", "Hinweise");
      einstSchalter(inh, "Nur über Hermes antworten", "Für Gespräche über persönliche Dinge.", d.orbi.sensibel, "sensibel");
      einstSchalter(inh, "Zuständigkeit folgt dem Chat", "Arbeitest du in einem anderen Programm weiter, wird dieses zuständig.", d.orbi.master_folgt, "master_folgt");
      steuerKnopf(einstZeile(inh, "Letzten Wechsel dadurch zurücknehmen"), "Zurücknehmen", function () { steuerAktion("master_folgt_zurueck", null, null); });
    }

    if (d.tablet && /^(127\.0\.0\.1|localhost)$/.test(location.hostname)) {      // #488: schalten kann nur der PC
      einstAbschnitt(inh, "Tablet");
      auswahl(einstZeile(inh, "Zugang vom Tablet", "Startet mit OrbitDesk. „Aus“ sperrt sofort."), d.tablet.wahl, d.tablet.umfang,
        function (v) { steuerAktion("tablet", null, v); }).setAttribute("aria-label", "Zugang vom Tablet");
      var geraet = knoten("span", undefined, einstZeile(inh, "Adresse des Tablets", "Steht in der Tailscale-App auf dem Tablet, etwa 100.x.y.z."));
      var geraetFeld = knoten("input", undefined, geraet); geraetFeld.value = d.tablet.geraet; geraetFeld.maxLength = 15;
      geraetFeld.setAttribute("aria-label", "Adresse des Tablets");
      steuerKnopf(geraet, "Speichern", function () { steuerAktion("tablet_geraet", null, geraetFeld.value.trim()); });
      steuerKnopf(einstZeile(inh, "Schlüssel", d.tablet.schluessel ? "Ist angelegt. Ein neuer macht ihn ungültig." : "Fehlt noch, ohne ihn kommt das Tablet nicht hinein."),
        "Neuen anlegen", function () { steuerAktion("tablet_schluessel", null, null); });
    }

    einstAbschnitt(inh, "Darstellung");
    anzeigeWaehlen(inh);

    einstAbschnitt(inh, "Programme und OrbitDesk");
    steuerKnopf(einstZeile(inh, "Claude", "Nur nötig, wenn die Messung eine Anmeldung verlangt."), "Anmelden", function () { steuerAktion("anmelden", null, null); });
    steuerKnopf(einstZeile(inh, "Modelle der Programme", "Wird auch von selbst abgeglichen."), "Jetzt abgleichen", function () { steuerAktion("modelle", null, null); });
    steuerKnopf(einstZeile(inh, "OrbitDesk", "Symbol, Messungen und automatischer Wechsel."), "Beenden", function () { steuerAktion("beenden", null, null); });
    kartei.classList.remove("hidden");
    kartei.scrollTop = stelle;
  }
  // #402: Seiten aus den früheren Fenstern: Übergabe von Hand, Projektziel, neue Chats
  var verwSicht = "";
  function verwOeffnen(teil, thema) {
    var kartei = el("detailkarte"), inh = el("detail-inhalt");
    verwSicht = teil + "|" + (thema || "");
    var meine = verwSicht;
    el("detail-titel").textContent = { uebergabe: "Übergabe von Hand", ziel: "Ziel von " + thema, chats: "Projekt aus einem Chat", verlauf: "Verlauf" }[teil];
    leeren(inh); leeren(el("detail-aktionen"));
    kartei.classList.add("steuerung"); kartei.classList.remove("hidden"); kartei.scrollTop = 0;
    steuerKnopf(inh, "← Einstellungen", steuerungOeffnen);
    var frage = knoten("div", undefined, inh); frage.id = "steuer-frage"; frage.classList.add("hidden");
    var platz = knoten("div", "Wird geladen …", inh, "verw");
    fetch("/api/verwaltung?teil=" + teil + "&thema=" + encodeURIComponent(thema || ""), { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (x) {
        if (verwSicht !== meine || !platz.isConnected) { return; }
        leeren(platz);
        if (!x.ok) { platz.textContent = x.d.fehler || "Nicht lesbar."; return; }
        ({ uebergabe: verwUebergabe, ziel: verwZiel, chats: verwChats, verlauf: verwVerlauf })[teil](platz, x.d);
      })
      .catch(function () { if (platz.isConnected) { platz.textContent = "OrbitDesk antwortet nicht. Bitte noch einmal öffnen."; } });
  }
  function verwFeld(eltern, text, tag) { return knoten(tag || "input", undefined, knoten("label", text, eltern)); }
  function verwUebergabe(platz, d) {
    var wahl = { thema: "", ziel: "", von: null, nach: null, art: "frist" };
    var form = knoten("div", undefined, platz, "verw");
    function chatListe(programm, ohne) {
      return [{ wert: "?", text: "bitte wählen" }].concat(d.chats.filter(function (c) { return c.programm === programm; })
        .map(function (c) { return { wert: c.id, text: c.text }; }), [{ wert: "", text: ohne }]);
    }
    function vorschlag(programm) {
      var c = d.chats.filter(function (c) { return c.programm === programm && c.vorschlag === wahl.thema; })[0];
      return c ? c.id : null;
    }
    function bauen() {
      leeren(form);
      var p = d.projekte.filter(function (x) { return x.thema === wahl.thema; })[0];
      auswahl(knoten("label", "Projekt", form), [{ wert: "", text: "bitte wählen" }].concat(d.projekte.map(function (x) { return { wert: x.thema, text: x.thema + " (jetzt " + x.name + ")" }; })),
        wahl.thema, function (v) { wahl.thema = v; wahl.ziel = ""; wahl.von = wahl.nach = null; var q = d.projekte.filter(function (x) { return x.thema === v; })[0]; if (q) { wahl.von = vorschlag(q.von); } bauen(); });
      if (!p) { return; }
      if (!p.von) { knoten("div", "Dieses Projekt lässt sich gerade nicht übergeben: Die Zuständigkeit ist unklar oder wechselt gerade.", form); return; }
      auswahl(knoten("label", "Übergeben an", form), [{ wert: "", text: "bitte wählen" }].concat(d.ziele.filter(function (z) { return z.wert !== p.von; })), wahl.ziel,
        function (v) { wahl.ziel = v; wahl.nach = v ? vorschlag(v) : null; bauen(); });
      if (!wahl.ziel) { return; }
      auswahl(knoten("label", "Bisheriger Chat", form), chatListe(p.von, "ohne alten Chat"), wahl.von === null ? "?" : wahl.von, function (v) { wahl.von = v === "?" ? null : v; });
      auswahl(knoten("label", "Neuer Chat", form), chatListe(wahl.ziel, "ohne neuen Chat, nur die Zuständigkeit wechselt"), wahl.nach === null ? "?" : wahl.nach, function (v) { wahl.nach = v === "?" ? null : v; });
      auswahl(knoten("label", "Wann", form), [{ wert: "frist", text: "gleich, der alte Chat bekommt kurz Zeit" }, { wert: "warten", text: "erst wenn der alte Chat fertig ist" }], wahl.art, function (v) { wahl.art = v; });
      steuerKnopf(knoten("div", undefined, form), "Übergeben …", function () { steuerAktion("uebergeben", wahl.thema, { ziel: wahl.ziel, von: wahl.von, nach: wahl.nach, art: wahl.art }); });
    }
    bauen();
    (d.hinweise || []).forEach(function (h) { knoten("div", h, platz, "einst-hilfe"); });
    einstAbschnitt(platz, "Übergaben");
    if (!d.vorgaenge.length) { knoten("div", "Noch keine.", platz, "einst-hilfe"); }
    d.vorgaenge.forEach(function (v) {
      var k = knoten("div", undefined, platz, "verw-karte");
      knoten("b", v.thema + ": " + v.richtung, k); knoten("div", v.phase + (v.hinweis ? " · " + v.hinweis : ""), k, "einst-hilfe");
      if (v.offen) { steuerKnopf(k, "Weiterführen", function () { steuerAktion("fortsetzen", null, v.id); }); }
      if (v.abbrechbar) { steuerKnopf(k, "Abbrechen", function () { steuerAktion("abbrechen", null, v.id); }); }
      if (v.text) {
        var b = steuerKnopf(k, "Nachricht kopieren", function () {
          navigator.clipboard.writeText(v.text).then(function () { b.textContent = "Kopiert"; }, function () { b.textContent = "Nicht kopiert"; });
        });
      }
    });
  }
  function verwZiel(platz, d) {
    var titel = verwFeld(platz, "Überschrift"), ziel = verwFeld(platz, "Was soll am Ende da sein?", "textarea");
    var abnahme = verwFeld(platz, "Fertig ist es, wenn … (eine Zeile je Punkt)", "textarea");
    var fest = verwFeld(platz, "Entschieden ist … (eine Zeile je Punkt)", "textarea"), schritt = verwFeld(platz, "Nächster Schritt");
    titel.value = d.titel; ziel.value = d.ziel; abnahme.value = d.abnahme.join("\n"); fest.value = d.entscheidungen.join("\n"); schritt.value = d.schritt;
    function zeilen(f) { return f.value.split("\n").map(function (z) { return z.replace(/^\s*[-*]\s+/, "").trim(); }).filter(Boolean); }
    var akt = knoten("div", undefined, platz);
    steuerKnopf(akt, "Speichern …", function () {
      steuerAktion("ziel", d.thema, { titel: titel.value, ziel: ziel.value, abnahme: zeilen(abnahme), entscheidungen: zeilen(fest), schritt: schritt.value, revision: d.revision });
    });
    if (d.revision !== null) { steuerKnopf(akt, "Ziel löschen …", function () { steuerAktion("ziel_loeschen", d.thema, null); }); }
  }
  function verwChats(platz, d) {
    if (!d.chats.length) { platz.textContent = "Alle gefundenen Chats gehören schon zu einem Projekt."; return; }
    d.chats.forEach(function (c) {
      var k = knoten("div", undefined, platz, "verw-karte");
      knoten("b", c.titel, k); knoten("div", c.quelle + " · wird zum Projekt " + c.thema, k, "einst-hilfe");
      steuerKnopf(k, "Übernehmen …", function () { steuerAktion("chat_uebernehmen", null, c.id); });
    });
  }
  // #421: Was erledigt und aufgeräumt ist (früher GitHub-Fenster)
  function verwVerlauf(platz, d) {
    var LUECKE = { aufgaben: "Aufgaben", prs: "Pull Requests", lokal: "Branches auf dem PC", github: "Branches auf GitHub", baeume: "Arbeitsbäume",
      bestand: "Branches", aufgeraeumt: "Aufgeräumtes" };
    if (d.fehler.length) { knoten("div", "Gerade nicht lesbar: " + d.fehler.map(function (f) { return LUECKE[f] || f; }).join(", ") + ".", platz, "einst-warnung"); }
    function liste(titel, eintraege, zeile, offen) {
      var p = knoten("details", undefined, platz, "einst-projekt"), kopf = knoten("summary", undefined, p);
      p.open = !!offen;
      knoten("b", titel, kopf); knoten("span", String(eintraege.length), kopf);
      eintraege.forEach(function (e) {
        var z = zeile(e), r = knoten("div", undefined, p, "verlauf-zeile");
        var t = knoten(e.url ? "a" : "span", z[0], r);
        if (e.url) { t.href = e.url; t.target = "_blank"; t.rel = "noopener"; }
        knoten("span", z[1], r, "einst-hilfe");
      });
    }
    function mit(teile) { return teile.filter(Boolean).join(" · "); }
    liste("Erledigte Aufgaben", d.aufgaben, function (e) { return ["#" + e.nummer + " " + e.titel, mit([e.projekt, datum(e.zeit)])]; }, true);
    liste("Pull Requests", d.prs, function (e) { return ["#" + e.nummer + " " + e.titel, mit([e.gemergt ? "gemergt" : "ohne Merge geschlossen", datum(e.zeit)])]; });
    liste("Branches", d.branches, function (e) { return [e.name, mit([e.pc && "auf dem PC", e.github && "auf GitHub", e.baum && "Arbeitsbaum " + e.baum])]; });
    liste("Aufgeräumt", d.aufgeraeumt, function (e) { return [e.name, mit([e.art, e.branch, "bemerkt " + datum(e.zeit)])]; });
  }
  // #402: Fragen, die ein Agent an dich stellt (früher Reiter „Entscheidungen“)
  var fragenKarten = [];
  function fragenLaden(danach) {
    if (!token()) { return; }
    fetch("/api/entscheidungen", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (!d) { return; }
        fragenKarten = d.karten || [];
        var k = el("fragen-knopf"), n = fragenKarten.length;
        k.textContent = "?" + n; k.title = n === 1 ? "1 Frage an dich" : n + " Fragen an dich"; k.setAttribute("aria-label", k.title); k.classList.toggle("hidden", !n);
        if (typeof danach === "function") { danach(); }
      })
      .catch(function () { /* beim nächsten Takt wieder */ });
  }
  function fragenZeigen(meldung) {
    detailZeigen(null);
    var inh = el("detail-inhalt"), k = fragenKarten[0]; leeren(inh); leeren(el("detail-aktionen"));
    el("detail-titel").textContent = k ? "Frage zu " + k.thema : "Alles beantwortet";
    el("detailkarte").classList.remove("hidden");
    var platz = knoten("div", undefined, inh, "verw");
    if (meldung) { knoten("div", meldung, platz, "verw-karte"); }
    if (!k) { return; }
    [["Was", k.was], ["Warum", k.warum], ["Was bleibt", k.unveraendert], ["Risiko", k.risiko], ["Vorschlag", k.vorschlag]].forEach(function (z) {
      if (z[1]) { var b = knoten("div", undefined, platz); knoten("b", z[0] + ": ", b); knoten("span", z[1], b); }
    });
    if (k.kontext_ref) {
      if (k.kontext_link_sicher) { var a = knoten("a", "Dazu auf GitHub", platz); a.href = k.kontext_ref; a.target = "_blank"; a.rel = "noopener"; }
      else { knoten("span", k.kontext_ref, platz, "einst-hilfe"); }
    }
    var feld = verwFeld(platz, "Anmerkung (nötig bei „Anders“)", "textarea"), akt = knoten("div", undefined, platz);
    function senden(weg, daten) {
      Array.prototype.forEach.call(akt.children, function (b) { b.disabled = true; });
      fetch("/api/entscheidungen/" + encodeURIComponent(k.karte_id) + "/" + weg, { method: "POST", body: JSON.stringify(daten),
        headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" } })
        .then(function (r) { return r.json().then(function (d) { return r.ok ? (weg === "spaeter" ? "Die Frage kommt später wieder." : "Antwort gespeichert.") : d.fehler || "Nicht gespeichert."; }); })
        .catch(function () { return "Nicht gespeichert, OrbitDesk antwortet nicht."; })
        .then(function (text) { fragenLaden(function () { fragenZeigen(text); }); });
    }
    steuerKnopf(akt, "✅ Ja", function () { senden("antworten", { entscheidung: "ja", feedback: feld.value }); });
    steuerKnopf(akt, "✖ Nein", function () { senden("antworten", { entscheidung: "nein", feedback: feld.value }); });
    steuerKnopf(akt, "Anders", function () {
      if (!feld.value.trim()) { feld.focus(); return; }
      senden("antworten", { entscheidung: "anders", feedback: feld.value });
    });
    steuerKnopf(akt, "Später", function () { senden("spaeter", {}); });
  }
  el("fragen-knopf").addEventListener("click", function () { fragenLaden(function () { fragenZeigen(""); }); });
  el("steuerung-knopf").addEventListener("click", function () {
    if (!el("fokus").classList.contains("hidden")) { fokusSchliessen(); }
    if (steuerKarteOffen()) { el("detail-zu").click(); return; }
    steuerAbrufen(steuerungOeffnen);
  });

  // #426, #565: × an Hinweiszeilen. Weggeklickt bleibt ein Hinweis weg, bis bestätigte Entwarnung oder ein neues
  // Limitfenster eintritt; Messlücken (UNBEKANNT / leere Messung / Teilantwort) und reine Uhrzeitänderungen setzen nichts zurück.
  var hinweisZu = {};
  try { hinweisZu = JSON.parse(localStorage.getItem("orbitdesk_hinweis_zu") || "{}") || {}; } catch (e) {}
  function hinweisLage(text) { return String(text).replace(/[0-9]+/g, "0"); }
  function hinweisMerken(art, lage) {
    if (lage) { hinweisZu[art] = lage; } else if (art in hinweisZu) { delete hinweisZu[art]; } else { return; }
    try { localStorage.setItem("orbitdesk_hinweis_zu", JSON.stringify(hinweisZu)); } catch (e) {}
  }
  function limitFenster(reset) {
    var ms = Date.parse(String(reset || ""));
    return isNaN(ms) ? "" : String(Math.round(ms / 900000));   // 15-Min-Raster gegen kleine Uhrzeit-Schwankungen
  }
  function limitGemerkt() {
    var roh = hinweisZu.limit;
    if (!roh) { return null; }
    if (typeof roh === "string") { return { lage: roh, harnesse: [], fenster: {} }; }
    if (typeof roh === "object" && typeof roh.lage === "string") {
      return { lage: roh.lage, harnesse: Array.isArray(roh.harnesse) ? roh.harnesse : [],
               fenster: roh.fenster && typeof roh.fenster === "object" ? roh.fenster : {} };
    }
    return null;
  }
  function limitEntwarnungBestaetigt(kontingente, gemerkt) {
    if (!gemerkt || !gemerkt.harnesse.length || !kontingente.length) { return false; }
    var staende = {};
    kontingente.forEach(function (k) {
      if (k && k.harness) { staende[k.harness] = String(k.zustand || "").toUpperCase(); }
    });
    return gemerkt.harnesse.every(function (h) {
      var z = staende[h];
      return !!z && z !== "LIMIT" && z !== "UNBEKANNT";
    });
  }
  function limitNeuesFenster(limitListe, gemerkt) {
    if (!gemerkt) { return true; }
    return limitListe.some(function (k) {
      var neu = limitFenster(k.reset), alt = gemerkt.fenster[k.harness] || "";
      return !!neu && !!alt && neu !== alt;
    });
  }
  function limitDauerhafteSperre(grundText) {
    return /kein Chat|nicht verbunden|fester Master|fest gewählt|Auto-Freigabe aus|bleibt immer bei Hermes/i.test(String(grundText || ""));
  }
  function limitLageSchluessel(limitListe, wirkung, automatik) {
    var h = limitListe.map(function (k) { return k.harness; }).sort().join(",");
    // #565: Bekannte dauerhafte Sperrgründe gehören in die Projektsteuerung; handlungsrelevante Änderungen bleiben unterscheidbar.
    var relevant = (wirkung.liste || []).map(function (zeile) {
      return limitDauerhafteSperre(zeile) ? zeile.split(":")[0] + ":sperre" : zeile;
    }).sort().join("|");
    return hinweisLage(h + "|" + relevant + "|" + (automatik === true));
  }
  function hinweisKnopf(eltern, fn) {
    var b = knoten("button", "×", eltern, "mini-knopf hinweis-zu");
    b.type = "button"; b.title = "Hinweis schließen"; b.setAttribute("aria-label", "Hinweis schließen");
    b.addEventListener("click", fn);
  }
  // Ohne `lage` ist es die Antwort auf einen Klick, die immer erscheint; mit `lage` ein Hinweis, der sich wiederholt.
  function fehlerZeigen(text, lage) {
    var z = el("fehler");
    if (lage && !text) { hinweisMerken("quelle", ""); }
    leeren(z);
    if (!text || (lage && hinweisZu.quelle === hinweisLage(text))) { return; }
    knoten("span", text, z);
    hinweisKnopf(z, function () { if (lage) { hinweisMerken("quelle", hinweisLage(text)); } leeren(z); });
  }
  // „Selbst wählen“ (#426): Ein offenes Projektfenster lag über den Einstellungen, der Klick schien wirkungslos.
  function selbstWaehlen() {
    if (!el("fokus").classList.contains("hidden")) { fokusSchliessen(); }
    steuerungOeffnen();
    var ziel = el("einst-projekte");
    if (ziel) { ziel.scrollIntoView({ block: "start" }); ziel.focus({ preventScroll: true }); }
  }

  // #387: Was die Automatik bei diesem Limit wirklich bewirkt; Auskunft je Thema kommt vom Server (kaskade.wechsel_aussicht).
  function limitWirkung(automatik, themen, limit) {
    var frage = automatik ? "" : " Automatisch weitermachen?";
    var bekannt = themen.filter(function (t) { return t.aussicht; });
    if (!bekannt.length) { return { text: "Welche Projekte weiterlaufen, ist gerade nicht prüfbar." + frage, liste: [], bleibt: 0, pruefbar: false }; }
    var betroffen = bekannt.filter(function (t) { return limit.indexOf(t.aussicht.von) >= 0; });
    if (!betroffen.length) { return { text: "Kein Projekt ist betroffen." + frage, liste: [], bleibt: 0, pruefbar: true }; }
    function gruppen(liste, schluessel) {      // gleiche Fortsetzung oder gleicher Grund: ein Satz für alle
      var folge = [], nach = {};
      liste.forEach(function (t) {
        var s = schluessel(t);
        if (!nach[s]) { nach[s] = []; folge.push(s); }
        nach[s].push(t.thema);
      });
      return folge.map(function (s) { return { was: s, namen: nach[s] }; });
    }
    function reihe(namen) {
      if (namen.length > 3) { return namen.slice(0, 3).join(", ") + " und " + (namen.length - 3) + " weitere"; }
      return namen.length > 1 ? namen.slice(0, -1).join(", ") + " und " + namen[namen.length - 1] : namen[0];
    }
    function grund(t) { return t.aussicht.grund.replace(/fester Master (.+?)(?= · |$)/, "$1 ist fest gewählt"); }
    var geht = betroffen.filter(function (t) { return t.aussicht.wechselt; });
    var bleibt = betroffen.filter(function (t) { return !t.aussicht.wechselt; });
    var saetze = gruppen(geht, function (t) { return NAME[t.aussicht.ziel] || t.aussicht.ziel; }).map(function (g) {
      return reihe(g.namen) + (automatik ? (g.namen.length > 1 ? " machen" : " macht") : (g.namen.length > 1 ? " könnten" : " könnte")) +
        " mit " + g.was + " weiter" + (automatik ? "." : "machen.");
    }).concat(gruppen(bleibt, grund).map(function (g) {
      return reihe(g.namen) + (g.namen.length > 1 ? " bleiben" : " bleibt") + " stehen: " + g.was + ".";
    }));
    return {
      text: saetze.join(" ") + frage,
      bleibt: bleibt.length,
      pruefbar: true,
      liste: betroffen.map(function (t) {
        return t.thema + ": " + (t.aussicht.wechselt ? "macht mit " + (NAME[t.aussicht.ziel] || t.aussicht.ziel) + " weiter" : "bleibt stehen, " + grund(t));
      })
    };
  }
  function limitFrage() {
    var z = el("limit-frage");
    leeren(z); z.classList.add("hidden"); z.classList.remove("info");
    if (!steuer || !board) { return; }
    var kontingente = board.kontingente || [];
    var limit = kontingente.filter(function (k) { return String(k.zustand || "").toUpperCase() === "LIMIT"; });
    var gemerkt = limitGemerkt();
    if (!limit.length) {
      // #565: Nur bestätigte Entwarnung aller geschlossenen Limit-Harnesses setzt zurück, nie Messlücken/Teilantworten.
      if (limitEntwarnungBestaetigt(kontingente, gemerkt)) { hinweisMerken("limit", ""); }
      return;
    }
    var namen = limit.map(function (k) { return (NAME[k.harness] || k.harness) + (k.reset ? " (frei ab " + uhrzeit(k.reset) + ")" : ""); });
    var wirkung = limitWirkung(steuer.automatik === true, steuer.themen || [], limit.map(function (k) { return k.harness; }));
    var text = namen.join(", ") + (namen.length > 1 ? " sind" : " ist") + " im Limit. " + wirkung.text;
    var harnesse = limit.map(function (k) { return k.harness; }).sort();
    var lage = limitLageSchluessel(limit, wirkung, steuer.automatik === true);
    var neuesFenster = limitNeuesFenster(limit, gemerkt);
    if (gemerkt && !neuesFenster) {
      var alleBekannt = harnesse.every(function (h) { return gemerkt.harnesse.indexOf(h) >= 0; });
      // Bei Teilantwort (Steuerungs-Aussicht kurz leer) oder identischem Sachverhalt/Fenster geschlossen lassen.
      if (gemerkt.lage === lage || (!wirkung.pruefbar && alleBekannt)) { return; }
    }
    function zu() {
      var fenster = {};
      limit.forEach(function (k) { fenster[k.harness] = limitFenster(k.reset); });
      hinweisMerken("limit", { lage: lage, harnesse: harnesse, fenster: fenster });
      limitFrage();
    }
    z.title = wirkung.liste.join("\n");
    if (steuer.automatik === true) {
      if (!wirkung.bleibt) { z.classList.add("info"); }
      z.classList.remove("hidden");
      knoten("span", text, z);
      steuerKnopf(z, "Selbst wählen", selbstWaehlen);
      hinweisKnopf(z, zu);
      return;
    }
    var schluessel = limit.map(function (k) { return k.harness; }).sort().join(",");
    if (limitAbgelehnt[schluessel]) { return; }
    z.classList.remove("hidden");
    knoten("span", text, z);
    steuerKnopf(z, "Ja, Automatik an", function () { steuerAktion("automatik", null, true); });
    steuerKnopf(z, "Nein, selbst wählen", function () { limitAbgelehnt[schluessel] = true; limitFrage(); selbstWaehlen(); });
    hinweisKnopf(z, zu);
  }

  // --- Karten & Spalten in GitHub-Sprache --------------------------------------------------------
  function karte(liste, titel, unter, url, harness, kennung, pillText, pillArt, detailDaten) {
    var k = knoten("div", undefined, liste, "karte");
    if (harness !== undefined) { k.style.borderLeftColor = farbe(harness); }
    var kopf = knoten("div", undefined, k, "karte-kopf");
    knoten("div", titel, kopf, "titel");
    if (pillText) { knoten("span", pillText, kopf, "pill" + (pillArt ? " " + pillArt : "")); }
    if (unter) { knoten("div", unter, k, "unter"); }
    if (url) {
      var a = knoten("a", "auf GitHub öffnen ↗", k);
      a.href = url; a.target = "_blank"; a.rel = "noopener";
      a.addEventListener("click", function (ev) { ev.stopPropagation(); });
    }
    if (kennung) { k.dataset.kennung = kennung; if (hervor === kennung) { k.classList.add("leuchtet"); } }
    if (detailDaten) {
      k.detailDaten = detailDaten;
      k.addEventListener("click", function (ev) {
        if (ev.target && ev.target.closest && ev.target.closest(".start, a, button, select")) { return; }
        hervor = kennung || null;
        detailZeigen(detailDaten);
      });
    }
    return k;
  }

  // --- #103 / #107: Issue starten – Harness wählen, Orbi bereitet vor, „ja“ schickt ab -----------
  var startWahl = {};
  function treibstoffText(h) {
    var k = ((board && board.kontingente) || []).filter(function (x) { return x.harness === h; })[0];
    if (!k) { return NAME[h]; }
    if (k.zustand === "LIMIT") { return NAME[h] + " · Limit"; }
    return NAME[h] + (k.prozent !== null && k.prozent !== undefined ? " · " + Math.round(k.prozent) + " %" : "");
  }
  function kartenStatus(issue, daten) {
    var stand = (daten || {}).issue_stand;
    return (stand && stand.karten && stand.karten[issue.nummer]) ||
      { projekt: "", thema: "", grund: "Projektstatus fehlt", startklar: false };
  }
  function projektDialog(nummer, thema) {
    var issue = (board.issues || []).find(function(i) { return i.nummer === nummer; });
    if (!issue) { return; }
    var dlg = el("zuordnen-dialog"), wahl = el("zuordnen-wahl"), speichern = el("zuordnen-ok");
    var labels = (issue.labels || []).filter(function(l) { return /^projekt:/i.test(l); });
    el("zuordnen-titel").textContent = "#" + nummer + " · Projekt zuordnen";
    el("zuordnen-hinweis").textContent = labels.length > 1 ?
      "Mehrere Projekt-Labels auf GitHub. Bitte dort klären." : labels.length ?
      "GitHub legt das Projekt fest. Die lokale Auswahl kann zurückgesetzt werden." :
      "Nur in OrbitDesk speichern. Der Auftrag startet erst nach deiner Bestätigung.";
    leeren(wahl);
    knoten("option", "Projekt wählen …", wahl).value = "";
    var namen = new Set(themenListe.map(projektKey));
    (board.worktrees || []).forEach(function(w) {
      if (/^wt-[a-z0-9][a-z0-9_-]*$/i.test(w.name) && !w.branch) { namen.add(projektKey(w.name.slice(3))); }
    });
    if (!labels.length) {
      Array.from(namen).sort().forEach(function(name) { knoten("option", name, wahl).value = name; });
    }
    knoten("option", "Lokale Zuordnung entfernen", wahl).value = "-";
    wahl.value = !labels.length && thema ? projektKey(thema) : "";
    speichern.disabled = !wahl.value;
    wahl.onchange = function() { speichern.disabled = !wahl.value; };
    speichern.onclick = function() {
      if (!wahl.value) { return; }
      dlg.close(); detailZeigen(null);
      if (wahl.value === "-") { issueAktion(nummer, "thema_weg"); }
      else { issueAktion(nummer, "thema", wahl.value); }
    };
    dlg.showModal();
  }
  var nurUngeklaert = false;
  el("issue-ohne").addEventListener("click", function () {
    nurUngeklaert = !nurUngeklaert;
    filter = ""; zeigen();
  });
  // #594: Ein Start je Projekt, nicht an jeder Aufgabe. Es startet die oberste startbare; Ziehen oder die Pfeile ändern die Reihenfolge.
  function projektStart(l, p, eigene, daten) {
    var k = knoten("div", undefined, l, "projektstart"), pf = projektfolge();
    var stand = eigene.map(function (e) { return { i: e.i, s: kartenStatus(e.i, daten) }; });
    var frei = stand.filter(function (x) { return x.s.startklar; })[0];
    if (frei) {
      knoten("div", "Als Nächstes: #" + frei.i.nummer + " " + kurzTitel(frei.i.titel), k, "starthinweis");
      if (frei.s.hinweis) { knoten("div", frei.s.hinweis, k, "starthinweis"); }
      startLeiste(k, frei.i.nummer, p);
    } else if (stand.length) { knoten("div", stand[0].s.grund, k, "sperrgrund"); }
    var kanban = knoten("button", "Kanban + Chat", k, "folgeauto"); kanban.type = "button";
    kanban.addEventListener("click", function () { fokusZeigen((stand[0] && stand[0].s.thema) || p); });
    if (!Array.isArray(pf.weiter)) { return; }      // Stand nicht lesbar: kein Schalter, statt etwas Falsches zu zeigen
    var an = pf.weiter.indexOf(p) >= 0, knopf = knoten("button", "↻ Automatik " + (an ? "an" : "aus"), k, "folgeauto" + (an ? " an" : ""));
    knopf.type = "button"; knopf.setAttribute("aria-pressed", String(an));
    knopf.setAttribute("aria-label", "Warteschlange von " + p + " von allein abarbeiten");
    knopf.title = "An: Nach jedem Merge startet die oberste Aufgabe von allein. Das verbraucht Kontingent. Die erste startest du selbst.";
    knopf.addEventListener("click", function () {
      var vorher = projektfolge(), rest = (vorher.weiter || []).filter(function (x) { return x !== p; });
      board.projektfolge = Object.assign({}, vorher, { weiter: an ? rest : rest.concat(p) });
      dockZeigen();
      folgeSenden("/api/projekt/folge", { projekt: p, weiter: !an }, "projektfolge", vorher);
    });
  }
  function startLeiste(k, nummer, p) {
    var zeile = knoten("div", undefined, k, "start");
    var wahl = knoten("select", undefined, zeile);
    wahl.setAttribute("aria-label", "Harness für #" + nummer);
    var auto = knoten("option", "⚡ Automatisch (Kapazität)", wahl); auto.value = "auto";
    REIHE.forEach(function (h) { var o = knoten("option", treibstoffText(h), wahl); o.value = h; });
    wahl.value = startWahl[p] || "auto";
    wahl.addEventListener("change", function () { startWahl[p] = wahl.value; });
    var los = knoten("button", "🚀 Starten", zeile); los.type = "button";
    los.addEventListener("click", function () { auftragStarten(nummer, wahl.value); });
  }
  function wartend(projekt) {
    var liste = (board.reihenfolge || {})[projektKey(projekt)];
    return Array.isArray(liste) ? liste : [];
  }
  function position(e) {
    var aktiv = belegung(e.p);
    if (aktiv && aktiv.issue === e.i.nummer) { return -1; }
    var rang = wartend(e.p).indexOf(e.i.nummer);
    return rang < 0 ? 1000000 + e.i.nummer : rang;
  }
  function sortierKnopf(k, projekt, nr, fertig) {
    var liste = wartend(projekt), index = liste.indexOf(nr);
    if (index < 0 || liste.length < 2) { return; }
    var zeile = knoten("div", undefined, k, "folge");
    knoten("span", (index + 1) + " / " + liste.length, zeile);
    [-1, 1].forEach(function(d) {
      var btn = knoten("button", d < 0 ? "↑" : "↓", zeile);
      btn.type = "button";
      btn.title = "#" + nr + (d < 0 ? " nach oben" : " nach unten");
      btn.setAttribute("aria-label", btn.title);
      btn.dataset.folge = nr + (d < 0 ? "hoch" : "runter");
      btn.disabled = index + d < 0 || index + d >= liste.length;
      btn.addEventListener("click", function() {
        var i = Math.min(index, index + d), raum = k.closest && k.closest("#fokus-inhalt, #sp-auftraege");
        btn.disabled = true;
        var lauf = folgeBeginn("reihenfolge");
        fetch("/api/issue/folge", {method:"POST", headers:{Authorization:"Bearer " + token(),
          "Content-Type":"application/json"}, body:JSON.stringify({vorher:liste[i], nachher:liste[i+1]})})
          .then(function(r) { return r.json().then(function(x) {
            if (!r.ok || !x.reihenfolge) { throw new Error(x.fehler || "Sortierung nicht gespeichert"); }
            folgeEnde("reihenfolge", lauf, x.reihenfolge); lauf = 0;
            dockZeigen();
            if (fertig) { fertig(); }
            if (raum) {      // mit der Tastatur mehrmals hintereinander verschieben
              var wieder = raum.querySelector('[data-folge="' + btn.dataset.folge + '"]');
              if (wieder && wieder.disabled) { wieder = raum.querySelector('[data-folge="' + nr + (d < 0 ? "runter" : "hoch") + '"]'); }
              if (wieder) { wieder.focus(); }
            }
          }); })
          .catch(function(err) { if (lauf) { folgeEnde("reihenfolge", lauf); } btn.disabled = false; fehlerZeigen(err.message); });
      });
    });
  }
  // --- #200: Projekte und Aufgaben ziehen, Projekte einklappen ------------------------------------
  var ziehen = null;           // { art: "projekt" | "aufgabe", wert, projekt }; solange zeichnet die Liste nicht neu
  function projektfolge() { return (board && board.projektfolge) || { folge: [], zu: [], grenze: 3, arbeiten: 0 }; }
  function projektRang(p) { var i = projektfolge().folge.indexOf(p); return i < 0 ? 1000000 : i; }
  // #528: Der letzte Klick gilt, bis der Server ihn bestätigt hat. Ein Board, das vor oder während der Änderung abgerufen wurde
  // oder dem die Einstellung fehlt, lässt die Liste stehen, statt alles auf- oder zuzuklappen.
  var folgeLauf = { projektfolge: 0, reihenfolge: 0 }, folgeOffen = { projektfolge: 0, reihenfolge: 0 };
  function folgeBeginn(feld) { folgeOffen[feld] += 1; folgeLauf[feld] += 1; return folgeLauf[feld]; }
  function folgeEnde(feld, nr, wert) {
    folgeOffen[feld] -= 1;
    if (nr === folgeLauf[feld] && wert) { board[feld] = wert; }      // eine überholte Antwort ändert nichts mehr
  }
  function folgeBewahren(neu, alt, seit) {
    Object.keys(folgeLauf).forEach(function (feld) {
      if (alt && alt[feld] && (!neu[feld] || folgeOffen[feld] || folgeLauf[feld] !== seit[feld])) { neu[feld] = alt[feld]; }
    });
    return neu;
  }
  function folgeSenden(pfad, daten, feld, vorher) {
    var nr = folgeBeginn(feld);
    return fetch(pfad, { method: "POST", body: JSON.stringify(daten),
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" } })
      .then(function (r) { return r.json().then(function (x) {
        if (!r.ok || !x[feld]) { throw new Error(x.fehler || "Nicht gespeichert"); }
        folgeEnde(feld, nr, x[feld]); dockZeigen();
      }); })
      .catch(function (err) { folgeEnde(feld, nr, vorher); fehlerZeigen(err.message); dockZeigen(); });
  }
  function anStelle(liste, wert, ziel, danach) {     // neue Reihenfolge, wenn wert vor oder hinter ziel landet
    var rest = liste.filter(function (x) { return x !== wert; }), i = rest.indexOf(ziel);
    if (i < 0) { return liste; }
    rest.splice(danach ? i + 1 : i, 0, wert);
    return rest;
  }
  function sichtbareProjekte() {
    return Array.prototype.map.call(el("sp-auftraege").querySelectorAll(".gruppe.projekt"), function (g) { return g.dataset.projekt; });
  }
  // #438: Früher zählte nur die untere Hälfte einer Projektüberschrift. Über den Aufgaben eines Projekts sprang das gezogene
  // Projekt zurück. Jetzt nimmt das ganze Projekt an, und die Richtung entscheidet: nach unten dahinter, nach oben davor.
  function ziehbar(k, art, wert, projekt) {
    k.draggable = true;
    nimmtAn(k, art, wert, projekt);
    k.addEventListener("dragstart", function (ev) {
      ziehen = { art: art, wert: wert, projekt: projekt };
      ev.dataTransfer.effectAllowed = "move"; ev.dataTransfer.setData("text/plain", String(wert));
      k.classList.add("gezogen"); ev.stopPropagation();
    });
    k.addEventListener("dragend", function () { ziehen = null; dockZeigen(); });
  }
  function nimmtAn(k, art, wert, projekt) {
    function passtZiel() { return ziehen && ziehen.art === art && ziehen.wert !== wert && (art === "projekt" || ziehen.projekt === projekt); }
    function unten() {
      var liste = art === "projekt" ? sichtbareProjekte() : wartend(projekt);
      return liste.indexOf(ziehen.wert) < liste.indexOf(wert);
    }
    function saubern() { k.classList.remove("ziel-davor", "ziel-danach"); }
    k.addEventListener("dragleave", saubern);
    k.addEventListener("dragover", function (ev) {
      if (!passtZiel()) { return; }
      ev.preventDefault(); saubern(); k.classList.add(unten() ? "ziel-danach" : "ziel-davor");
    });
    k.addEventListener("drop", function (ev) {
      if (!passtZiel()) { return; }
      ev.preventDefault();
      var quelle = ziehen.wert, danach = unten(); ziehen = null;
      if (art === "projekt") { projekteOrdnen(anStelle(sichtbareProjekte(), quelle, wert, danach)); return; }
      var neu = anStelle(wartend(projekt), quelle, wert, danach), nach = neu[neu.indexOf(quelle) + 1];
      folgeSenden("/api/issue/folge", { nummer: quelle, vor: nach === undefined ? null : nach }, "reihenfolge");
    });
  }
  function projekteOrdnen(liste) {
    var vorher = projektfolge();
    board.projektfolge = Object.assign({}, vorher, { folge: liste });    // sofort zeigen, Server bestätigt
    dockZeigen();
    return folgeSenden("/api/projekt/folge", { folge: liste }, "projektfolge", vorher);
  }
  var anstossOffen = {};      // bleibt beim Auffrischen aufgeklappt
  function projektKopf(l, p, anzahl) {
    var zu = projektfolge().zu.indexOf(p) >= 0, a = belegung(p), g = knoten("div", undefined, l, "gruppe projekt");
    g.dataset.projekt = p; g.tabIndex = 0; g.setAttribute("role", "button"); g.setAttribute("aria-expanded", String(!zu));
    g.title = "Klick klappt ein oder auf. Ziehen oder Alt + Pfeiltaste ändert die Reihenfolge.";
    knoten("span", "⠿", g, "griff"); knoten("span", (zu ? "▸ " : "▾ ") + p + " · " + anzahl, g);
    if (a && a.status === "aktiv" && a.harness) { knoten("span", (NAME[a.harness] || a.harness) + " arbeitet", g, "arbeitet"); }
    var wartet = ((board && board.chat_wartet) || {})[p];      // #597
    if (wartet) { knoten("div", wartet.satz || wartet.text, g, "warum"); }
    var anstoss = ((board && board.anstoesse) || {})[p];      // #632: Orbi hat geantwortet oder braucht den Nutzer
    if (anstoss) {
      var kasten = knoten("details", undefined, g, "warum anstoss");
      kasten.open = !!anstossOffen[p];
      kasten.addEventListener("toggle", function () { anstossOffen[p] = kasten.open; });
      knoten("summary", anstoss.text + " " + datum(new Date(anstoss.zeit * 1000).toISOString()), kasten);
      if (anstoss.frage) { knoten("div", "Frage: " + anstoss.frage, kasten); }
      if (anstoss.antwort) { knoten("div", "Orbi: " + anstoss.antwort, kasten); }
      ["click", "keydown"].forEach(function (art) { kasten.addEventListener(art, function (ev) { ev.stopPropagation(); }); });
    }
    var zielStand = ((board && board.codexziele) || {})[p];      // #593
    if (zielStand) {
      var zz = knoten("div", zielStand.text + " ", g, "warum codexziel");
      if (zielStand.knopf) {
        var zk = knoten("button", "Ziel fortsetzen", zz);
        zk.type = "button";
        zk.addEventListener("click", function (ev) { ev.stopPropagation(); steuerAktion("zielstart", zielStand.thema, true); });
        zk.addEventListener("keydown", function (ev) { ev.stopPropagation(); });
      }
    }
    if ((projektfolge().weiter || []).indexOf(p) >= 0) {
      var f = ((board && board.folgestarts) || {})[p], laeuft = a && a.status === "aktiv" && a.harness;
      if (f && f.auto && !laeuft) { knoten("div", "Nächste Aufgabe: " + (f.satz || f.text), g, "warum"); }
    }
    function klappen() {
      var stand = projektfolge(), rest = stand.zu.filter(function (x) { return x !== p; });
      board.projektfolge = Object.assign({}, stand, { zu: zu ? rest : rest.concat(p) });
      dockZeigen();
      folgeSenden("/api/projekt/folge", { projekt: p, zu: !zu }, "projektfolge", stand);
    }
    g.addEventListener("click", klappen);
    g.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); klappen(); return; }
      if (!ev.altKey || (ev.key !== "ArrowUp" && ev.key !== "ArrowDown")) { return; }
      ev.preventDefault();
      var liste = sichtbareProjekte(), ziel = liste[liste.indexOf(p) + (ev.key === "ArrowUp" ? -1 : 1)];
      if (!ziel) { return; }
      projekteOrdnen(anStelle(liste, p, ziel, ev.key === "ArrowDown"));
      var neu = el("sp-auftraege").querySelector('[data-projekt="' + p + '"]'); if (neu) { neu.focus(); }
    });
    ziehbar(g, "projekt", p, p);
    return zu;
  }
  function issueAktion(nummer, aktion, wert) {
    var warte = blase("…", "orbi");
    fetch("/api/issue/aktion", { method: "POST", body: JSON.stringify({ nummer: nummer, aktion: aktion, wert: wert || "" }),
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (warte && warte.parentNode) { warte.parentNode.removeChild(warte); }
        blase(d && d.ok ? ("✓ " + d.text) : ("Fehler: " + ((d && d.fehler) || "unbekannt")), "orbi");
        laden();
      })
      .catch(function (err) {
        if (warte && warte.parentNode) { warte.parentNode.removeChild(warte); }
        blase("Fehler: " + err.message, "orbi");
      });
  }
  function auftragStarten(nummer, harness) {
    reiter(false);
    blase("🚀 Starte Issue #" + nummer + " · " + (harness === "auto" ? "automatisch" : NAME[harness]), "ich");
    var warte = blase("…", "orbi");
    fetch("/api/orbi/starten", { method: "POST", body: JSON.stringify({ issue: nummer, harness: harness }),
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (x) {
        el("orbi-liste").removeChild(warte);
        if (!x.ok) { blase("Start: " + (x.d.fehler || "nicht möglich"), "orbi hinweis"); return; }
        var b = blase(x.d.antwort || "(keine Antwort)", "orbi", "Issue · " + (x.d.thema || ""));
        if (x.d.wartet) { gezeigterVorschlag = x.d.vorschlag || ""; bestaetigen(b, "", x.d.vorschlag); }
      })
      .catch(function (err) { warte.lastChild.textContent = "Fehler: " + err.message; });
  }
  function bestaetigen(b, wort, vorschlag) {
    Array.prototype.forEach.call(document.querySelectorAll("#orbi-liste .orbi-ja"), function (alt) { alt.remove(); });   // nur die letzte Frage gilt
    var zeile = knoten("div", undefined, b, "start orbi-ja");
    var ja = knoten("button", "✅ Ja, " + (wort || "starten"), zeile), nein = knoten("button", "✖ Nein", zeile);
    ja.type = nein.type = "button";
    function weg(text) { b.removeChild(zeile); fragen(text, vorschlag); }
    ja.addEventListener("click", function () { weg("ja"); });
    nein.addEventListener("click", function () { weg("nein"); });
    el("orbi-liste").scrollTop = el("orbi-liste").scrollHeight;
  }
  function spalte(id, eintraege, bauen, leerText) {
    var l = el(id); leeren(l);
    if (!eintraege.length) { knoten("div", leerText, l, "leer"); return; }
    eintraege.forEach(function (e) { bauen(l, e); });
  }
  function sichtbar(projekt) { return !filter || passt(filter, projekt); }
  // #369: Eine Aufgabe steht genau einmal da. Angefangenes fliegt und steht unter „In Arbeit“, links nur, was noch kommt.
  function angefangen(w) {
    if (!w.branch || w.branch === "main" || w.branch === "detached") { return false; }
    return !!(prVon(w) || issueVon(w) || w.ungesichert > 0 || w.eigene > 0);
  }
  function inArbeit(w) { return angefangen(w) && (zustandVon(w) !== "gelandet" || w.ungesichert > 0); }
  function begonneneIssues(b) {
    var nummern = {};
    (b.worktrees || []).filter(angefangen).concat(b.prs || []).forEach(function (e) {
      var m = /-(\d+)$/.exec(String(e.branch || ""));
      if (m) { nummern[m[1]] = true; }
    });
    return nummern;
  }
  function arbeitName(w) {
    var is = issueVon(w), pr = prVon(w), projekt = w.projekt || "";
    var zweig = String(w.branch || "").replace(/^[^/]*\//, "").replace(/-\d+$/, "");
    if (projekt && zweig.toLowerCase().indexOf(projekt.toLowerCase() + "-") === 0) { zweig = zweig.slice(projekt.length + 1); }
    return (projekt ? projekt + " · " : "") + (is ? "#" + is.nummer + " " + kurzTitel(is.titel) :
      pr ? aufgabeNr(pr) + " " + kurzTitel(pr.titel) : zweig.replace(/-/g, " "));
  }
  function kurzTitel(titel) { return String(titel || "").replace(/^[\w-]+ v\d[\d.]*:\s*/i, ""); }
  function wasFehlt(w) {
    var pr = prVon(w), git = gitStand(w);
    return [git, pr ? "Pull Request · " + (CI_TEXT[pr.ci] || "ohne Prüfung") + " · " + mergePhase(pr, taetigkeitVon(w.projekt, w.name)) :
      w.eigene === 0 && w.ungesichert === 0 ? "noch nichts geändert" : ""].filter(Boolean).join(" · ");
  }
  var CI_TEXT = { gruen: "CI grün", rot: "CI rot · Nacharbeit nötig", laeuft: "CI läuft" };
  // #438: Dieselbe Stufe für Shuttle und Projektansicht. „Bereit“ heißt: Prüfung bestanden, und zwar gegen das heutige main (#466).
  var PR_STUFEN = [["loesen", "Etwas zu lösen"], ["laeuft", "Prüfung läuft"], ["bereit", "Bereit zum Merge"]];
  function prStufe(pr) {
    if (pr.ci === "rot" || pr.entwurf || pr.freigabe_fehlt || pr.merge === "konflikt" || pr.merge === "entwurf") { return "loesen"; }
    if (pr.ci !== "gruen") { return "laeuft"; }
    if (pr.merge === "blockiert" || pr.merge === "nachziehen") { return "loesen"; }
    return pr.merge === "bereit" ? "bereit" : "laeuft";
  }
  // #343: GitHub-Phase getrennt von CI und Chat. Nur ein belegter Zustand bekommt einen Namen, sonst „offen“.
  // Gelandet wird erst nach nachgewiesenem Merge (board.gelandet), nie wegen grüner CI.
  function mergePhase(pr, taetig) {
    if (!pr) { return ""; }
    if (taetig && taetig.art === "wartet") { return "Eingabe nötig"; }
    if (pr.entwurf || pr.merge === "entwurf") { return "Entwurf"; }
    if (pr.merge === "gelandet") { return "Schon in main"; }
    return { konflikt: "Konflikt lösen", nachziehen: "Branch aktualisieren" }[pr.merge] ||
      (pr.freigabe_fehlt ? "Freigabe fehlt" : pr.merge === "bereit" && pr.ci === "gruen" ? "Wartet auf Merge" : "Merge-Status offen");
  }
  // Landewarteschlange (#121): nur einer landet zugleich, weil main strikt geschützt ist
  var MERGE_TEXT = { bereit: "mergebar", nachziehen: "main fehlt (nachziehen)", blockiert: "Pflicht-Checks fehlen",
                     konflikt: "Konflikt", entwurf: "Entwurf", gelandet: "schon in main", unbekannt: "wird geprüft" };
  function landePlatz(nummer) {
    var r = (board && board.landereihe) || [];
    for (var i = 0; i < r.length; i++) { if (r[i].nummer === nummer) { return r[i]; } }
    return null;
  }

  // #357: Eine Zahl nur nennen, wenn sie bekannt ist. Ein alter Stand trägt seine Uhrzeit, sonst steht der Grund da.
  function issueKopf(stand, anzahl, jetzt) {
    if (!stand.verfuegbar && !anzahl) {
      return { gesamt: "Stand unbekannt", ohne: "", leer: stand.hinweis || "Issue-Liste wird geladen" };
    }
    var text = String(stand.gesamt), zeit = stand.stand_zeit ? new Date(stand.stand_zeit) : null;
    if (!stand.verfuegbar) {
      text += zeit && !isNaN(zeit) ? " · Stand von " +
        (zeit.toDateString() === jetzt.toDateString() ? "" : zeit.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit" }) + " ") +
        zeit.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" }) : " · älterer Stand";
    }
    return { gesamt: text, ohne: (stand.ohne || 0) + " ohne Projekt", leer: "Nichts in der Warteschlange" };
  }

  // #444: Eine Aufgabe, eine Nummer. Gezeigt wird die Aufgabe am Ende des Branchnamens; ohne sie bleibt der Pull Request.
  function aufgabeNr(p) {
    var m = /-(\d+)$/.exec((p && p.branch) || "");
    return m ? "#" + m[1] : "Pull Request " + (p ? p.nummer : "");
  }
  function reiheNr(r) {
    return aufgabeNr(((board && board.prs) || []).filter(function (p) { return p.nummer === r.nummer; })[0] || r);
  }
  function prKennung(p) {        // dieselbe Kennung wie das Shuttle, damit beide zusammen aufleuchten
    var w = ((board && board.worktrees) || []).filter(function (e) { return e.branch === p.branch; })[0];
    return (w ? "w" + w.name : "lpr-" + p.nummer + "-" + p.branch).replace(/"/g, "");
  }
  // Eine Auskunft für Karte und Shuttle: nur Zeilen, die etwas sagen.
  function arbeitDetail(w) {
    var ta = taetigkeitVon(w.projekt, w.name), h = ta ? harnessSchluessel(ta.harness) : "", pr = prVon(w), z = zustandVon(w);
    var issue = issueVon(w), lage = arbeitsLage(w).text, fehlt = wasFehlt(w);
    return {
      titel: arbeitName(w), issue: issue, jetzt: lage + " · " + fehlt,
      beschreibung: issue ? { art: "issue", nummer: issue.nummer } : pr ? { art: "pr", nummer: pr.nummer } : null,
      zeilen: [lageSatz(w)].concat(issue ? [] : ["Lage: " + lage, "Stand: " + fehlt]).concat("Branch: " + (w.branch || "–"))
        .concat(/^(pr|landung)-\d+$/.test(w.name) ? [] : ["Arbeitsordner: " + w.name], issue ? issueZeitVoll(issue) : []),
      harness: h, sessionId: terminalZiel(ta), thema: w.projekt, worktree: w.name, imLimit: ohneTreibstoff(h),
      commitsVon: /^(pr|landung)-\d+$/.test(w.name) ? "" : w.name,
      gelandet: z === "gelandet", url: pr ? pr.url : ""
    };
  }

  function dockZeigen() {
    if (ziehen) { return; }      // #200: nicht unter der Maus neu zeichnen
    if (fokusProjekt) { fokusBauen(fokusProjekt); }
    var b = board || {};
    var stand = b.issue_stand || {}, zahlen = stand.projekte || {};
    var ohne = el("issue-ohne");
    if (!stand.ohne) { nurUngeklaert = false; }
    var begonnen = begonneneIssues(b), wartet = (b.issues || []).filter(function (i) { return !begonnen[i.nummer]; });
    var laufend = (b.issues || []).length - wartet.length;
    var kopf = issueKopf(Object.assign({}, stand, { gesamt: stand.gesamt - laufend }), (b.issues || []).length, new Date());
    el("issue-gesamt").textContent = kopf.gesamt;
    el("issue-gesamt").title = stand.hinweis || "So viele Aufgaben kommen noch";
    ohne.hidden = !kopf.ohne || !stand.ohne;      // „0 ohne Projekt“ sagt nichts
    ohne.textContent = nurUngeklaert ? "Alle anzeigen" : kopf.ohne;
    ohne.title = "Fehlende oder widersprüchliche Projektzuordnungen";
    ohne.disabled = !stand.ohne;
    ohne.setAttribute("aria-pressed", String(nurUngeklaert));
    var issues = wartet.filter(function (i) {
      return nurUngeklaert ? !issueProjekt(i) : !filter || issueProjekt(i) === projektKey(filter);
    });
    var flug = (b.worktrees || []).filter(function (w) { return inArbeit(w) && !prVon(w) && sichtbar(w.projekt); })
      .sort(function (x, y) { return Number(!taetigkeitVon(x.projekt, x.name)) - Number(!taetigkeitVon(y.projekt, y.name)); });
    var schild = (b.prs || []).filter(function (p) { return sichtbar(p.projekt); });
    var gelandet = (b.gelandet || []).filter(function (p) { return sichtbar(p.projekt); });
    issues = issues.map(function (i) { return { i: i, p: issueProjekt(i) }; })
      .sort(function (a, b) { return Number(!a.p) - Number(!b.p) || projektRang(a.p) - projektRang(b.p) || a.p.localeCompare(b.p) || position(a) - position(b); });
    var fliegt = fliegendeBranches();      // #424: Was nicht fliegt, wartet gebündelt darunter
    var startend = schild.filter(function (p) { return fliegt[p.branch]; }), wartendePrs = schild.filter(function (p) { return !fliegt[p.branch]; });
    var gruppe = null, zugeklappt = false, pf = projektfolge();
    var fliegen = flug.filter(function (w) { return fliegt[w.branch]; }).length + startend.length;
    var projekte = Object.keys(issues.reduce(function (m, e) { if (e.p) { m[e.p] = 1; } return m; }, {})).length;
    el("issue-ueberblick").textContent = "in " + projekte + (projekte === 1 ? " Projekt" : " Projekten");
    el("issue-ueberblick").title = fliegen +
      (fliegen === 1 ? " Shuttle fliegt" : " Shuttles fliegen") + " · " + pf.arbeiten + " von höchstens " + pf.grenze + " arbeiten";
    spalte("sp-auftraege", issues, function (l, e) {
      if (e.p !== gruppe) {
        gruppe = e.p;
        zugeklappt = false;
        if (e.p) {
          zugeklappt = projektKopf(l, e.p, zahlen[e.p] - (b.issues || []).filter(function (i) {
            return begonnen[i.nummer] && issueProjekt(i) === e.p; }).length);
          projektStart(l, e.p, issues.filter(function (x) { return x.p === e.p; }), b);
        } else { knoten("div", "Ohne Projekt · " + stand.ohne, l, "gruppe"); }
      }
      if (zugeklappt) { return; }
      var status = kartenStatus(e.i, b), thema = status.thema;
      var vorgemerkt = (b.folgestarts || {})[projektKey(thema || e.p)];
      if (vorgemerkt && (vorgemerkt.ueberholt || vorgemerkt.auto && vorgemerkt.phase === "offen")) { vorgemerkt = null; }     // wartet nur oder ist überholt (#594): Start von Hand bleibt möglich
      var platz = belegung(thema || e.p);
      var badge = vorgemerkt && vorgemerkt.ziel === e.i.nummer ? "RESERVIERT" :
        !e.p ? "ZUORDNEN" : status.startklar && !issues.some(function (x) {      // #594: genau die, die der Projektkopf startet
          return x.p === e.p && position(x) < position(e) && kartenStatus(x.i, b).startklar; }) ? "ALS NÄCHSTES" : "WARTESCHLANGE";
      var warteliste = wartend(e.p), rang = warteliste.indexOf(e.i.nummer);
      var vorgaenger = rang > 0 ? warteliste[rang - 1] : platz && platz.issue;
      var info = platz ? (vorgaenger ? "Nach #" + vorgaenger : "Nach der laufenden Arbeit") : (e.i.labels || []).join(", ");
      var k = karte(l, "#" + e.i.nummer + " " + e.i.titel, info, e.i.url,
        "", "i" + e.i.nummer, badge, status.startklar ? "blau" : "warn", {
          titel: "Issue #" + e.i.nummer + " · " + e.i.titel,
          zeilen: ["Projekt: " + (e.p || "nicht zugeordnet"), "Labels: " + ((e.i.labels || []).join(", ") || "keine")]
            .concat(issueZeitVoll(e.i), thema && taetigkeitVon(thema) ? ["Tätigkeit im Thema: " + taetigText(taetigkeitVon(thema))] : []),
          thema: thema || "", url: e.i.url, nummer: e.i.nummer, issue: e.i, beschreibung: { art: "issue", nummer: e.i.nummer }, wartet: e.p, jetzt: function () {
            var liste = wartend(e.p), stelle = liste.indexOf(e.i.nummer), davor = stelle > 0 ? liste[stelle - 1] : platz && platz.issue;
            return "Wartet" + (stelle >= 0 ? " auf Platz " + (stelle + 1) + " von " + liste.length : "") + (davor ? ", nach #" + davor : "");
          }
        });
      worumZeigen(k, e.i);
      issueZeitZeigen(k, e.i);
      if (e.p) { nimmtAn(k, "projekt", e.p, e.p); }
      if (!(vorgemerkt && vorgemerkt.ziel)) {
        sortierKnopf(k, e.p, e.i.nummer);
        if (e.p && rang >= 0 && warteliste.length > 1) { ziehbar(k, "aufgabe", e.i.nummer, e.p); }
      }
      // #594: Gestartet wird am Projektkopf. An der Aufgabe steht nur ein Grund, den der Kopf nicht schon nennt.
      var kopfGrund = e.p ? kartenStatus(issues.filter(function (x) { return x.p === e.p; })[0].i, b).grund : "Ohne Projekt";
      if (!status.startklar && status.grund !== kopfGrund) { knoten("div", status.grund, k, "sperrgrund"); }
      if (!e.p) {
        var zu = knoten("button", "Projekt zuordnen", k);
        zu.type = "button";
        zu.addEventListener("click", function () { projektDialog(e.i.nummer, ""); });
      }
    }, kopf.leer);
    spalte("sp-flug", flug, function (l, w) {
      var k = karte(l, arbeitName(w), " ", "", "", "w" + w.name, "…", "", arbeitDetail(w));
      k.signalZeigen = function () {
        var lage = arbeitsLage(w), a = belegung(w.projekt), daten = arbeitDetail(w);
        k.style.borderLeftColor = farbe(daten.harness);
        Object.keys(daten).forEach(function (f) { k.detailDaten[f] = daten[f]; });
        var pill = k.querySelector(".pill");
        pill.textContent = lage.wort; pill.className = "pill " + lage.art;
        k.querySelector(".unter").textContent = lage.text + " · " + wasFehlt(w);
        k.querySelectorAll(".helfer").forEach(function (zeile) { zeile.remove(); });
        ((a && a.branch === w.branch && a.worker) || []).forEach(function (h, n) {
          knoten("div", "↳ Helfer " + (n + 1) + " · " + taetigText(h), k, "unter helfer");
        });
      };
      k.signalZeigen();
      worumZeigen(k, issueVon(w));
      var folge = wartend(w.projekt);
      if (folge.length) { knoten("div", "Als Nächstes · #" + folge[0], k, "unter"); }
      if (!fliegt[w.branch]) { knoten("div", "Fliegt nicht mit: Im Projekt läuft schon etwas anderes", k, "unter"); }
    }, "gerade nichts angefangen");
    if (el("laufend-toggle")) {
      el("laufend-toggle").textContent = "In Arbeit (" + (flug.length + startend.length) + ")";
    }
    if (el("sf-stand")) {
      el("sf-stand").textContent = gelandet.length + " gemergt";
    }
    function prKarte(l, p) {
      var lp = landePlatz(p.nummer);
      var ciArt = lp && lp.platz === 1 && !lp.alt ? "blau" : p.merge === "konflikt" ? "rot" : p.ci === "gruen" && !p.entwurf ? "" : p.ci === "rot" ? "rot" : "warn";
      var ciPill = p.merge === "gelandet" ? "GELANDET" : lp && lp.alt ? "STAND ALT" : lp ? "LANDEN " + lp.platz :
        p.merge === "konflikt" ? "KONFLIKT" : p.entwurf ? "ENTWURF" : p.landung && p.landung.stand.indexOf("Pflichtprüfung fehlt") >= 0 ? "PRÜFUNG FEHLT" : p.ci === "gruen" ? "CI GRÜN" : p.ci === "rot" ? "CI ROT" : "CI LÄUFT";
      var arbeit = ((b.worktrees || []).filter(function (w) { return w.branch === p.branch; })[0]) ||
        { name: "pr-" + p.nummer, branch: p.branch, projekt: p.projekt }, zuIssue = issueVon(arbeit);
      var kp = karte(l, aufgabeNr(p) + " " + p.titel.replace(/\s*\(#\d+\)$/, ""), (p.entwurf ? "Draft · " : "") + p.branch +
        (CI_TEXT[p.ci] ? " · " + CI_TEXT[p.ci] : "") + (lp ? " · " + lp.hinweis : ""), p.url, harnessVon(p.projekt),
        prKennung(p), ciPill, ciArt, {
          titel: "PR #" + p.nummer + " · " + p.titel,
          zeilen: [lageSatz(arbeit), "Branch: " + p.branch, "Projekt: " + (p.projekt || "–"), "CI-Stand: " + (CI_TEXT[p.ci] || "keine Prüfung"),
                   "Merge-Zustand: " + (MERGE_TEXT[p.merge] || "wird geprüft"),
                   lp ? "Landereihe: Platz " + lp.platz + " · " + lp.hinweis : p.merge === "gelandet" ? "Landereihe: schon in main" : "Landereihe: noch nicht"]
            .concat(p.landung ? ["Stand: " + p.landung.stand.join(", "), "Nächster Schritt: " + p.landung.schritt] : []),
          thema: p.projekt, url: p.url, issue: zuIssue, beschreibung: { art: "pr", nummer: p.nummer },
          jetzt: function () { return arbeitsLage(arbeit).text + " · " + wasFehlt(arbeit); }
        });
      worumZeigen(kp, zuIssue);
      var wache = (b.landungen || {})[p.nummer];      // #432: was OrbitDesk dafür getan hat
      if (wache) { knoten("div", wache.satz || wache.text, kp, "unter"); }
      if (!fliegt[p.branch]) { knoten("div", "Wartet · " + parkGrund(p), kp, "unter"); }
    }
    var warOffen = !!el("sp-schild").querySelector("details.wartende-prs[open]");
    spalte("sp-schild", startend, prKarte, "gerade nichts vor der Landung");
    if (wartendePrs.length) {
      var ablage = knoten("details", undefined, el("sp-schild"), "wartende-prs");
      ablage.open = warOffen;
      knoten("summary", "Wartende Pull Requests (" + wartendePrs.length + ") · fliegen nicht", ablage);
      wartendePrs.forEach(function (p) { prKarte(ablage, p); });
    }
    var reihe = ((b.landereihe) || []).filter(function (r) { return sichtbar(r.projekt); });
    var gesperrt = schild.filter(function (p) { return p.landung && !p.landung.frei && p.merge !== "gelandet"; });
    if (reihe.length || gesperrt.length) {
      var lr = el("sp-schild"), streifen = knoten("div", undefined, null, "landereihe");
      knoten("b", "🛬 Landereihe ", streifen);
      knoten("span", reihe.length ? reihe.map(function (r) { return r.platz + ". " + reiheNr(r) + " " + r.hinweis; }).join(" → ") +
        " · nacheinander, weil main strikt geschützt ist" : "niemand ist landebereit", streifen);
      if (gesperrt.length) {
        knoten("b", "Noch nicht landebereit", knoten("div", undefined, streifen));
        gesperrt.forEach(function (p) {
          knoten("div", aufgabeNr(p) + " " + p.landung.stand.join(", ") + " → " + p.landung.schritt, streifen);
        });
      }
      knoten("div", "OrbitDesk führt nicht selbst zusammen. Das macht der Chat des Projekts, auch bei grüner Prüfung. Ist „Pull Requests zu Ende bringen“ an, weckt OrbitDesk ihn dafür.", streifen, "unter");
      lr.insertBefore(streifen, lr.firstChild);
    }
    // #426: „Noch aufzuräumen“ heißt, Arbeitsordner oder Branch liegen noch auf diesem PC (`aufzuraeumen` vom Server).
    var geOffen = gelandet.filter(function (p) { return p.aufzuraeumen; }), geFertig = gelandet.filter(function (p) { return !p.aufzuraeumen; });
    [["ge-offen", "Aufräumen", geOffen, "offen"], ["ge-fertig", "Erledigt", geFertig, "fertig"]].forEach(function (r) {
      var an = gelandetReiter === r[3], knopf = el(r[0]);
      knopf.textContent = r[1] + " (" + r[2].length + ")";
      knopf.classList.toggle("an", an); knopf.setAttribute("aria-selected", String(an));
    });
    spalte("sp-gelandet", gelandetReiter === "offen" ? geOffen : geFertig, function (l, p) {
      karte(l, aufgabeNr(p) + " " + p.titel.replace(/\s*\(#\d+\)$/, ""), "gemergt " + datum(p.gemergt), p.url, harnessVon(p.projekt),
        "g" + p.nummer, "MERGED", "", {
          titel: "Gemergt: PR #" + p.nummer + " · " + p.titel,
          zeilen: ["Branch: " + p.branch, "Gemergt am: " + datum(p.gemergt),
                   p.aufzuraeumen ? "Arbeitsordner oder Branch liegt noch auf diesem PC." : "Arbeitsordner und Branch sind aufgeräumt."],
          thema: p.projekt, worktree: p.aufzuraeumen ? p.branch : "", gelandet: true, url: p.url, landung: p.nummer,
          beschreibung: { art: "pr", nummer: p.nummer }
        });
    }, gelandetReiter === "offen" ? "Alles aufgeräumt." : "noch keine gemergten PRs");
    // #562: Aufräumen zeigt ausschließlich verbleibende Branches/Arbeitsordner.
    // Folgeaufträge erscheinen getrennt unter „In Arbeit“ (versand/quittiert/überholt) bzw. „Warteschlange“ (offen).
    folgestartsZeigen(b);
  }
  function folgestartsZeigen(b) {
    Object.keys((b && b.folgestarts) || {}).forEach(function (name) {
      if (!sichtbar(name)) { return; }
      var f = b.folgestarts[name];
      if (!f) { return; }
      var aktiv = f.phase === "versand" || f.phase === "quittiert" || !!f.ueberholt;
      var zielSpalte = el(aktiv ? "sp-flug" : "sp-auftraege");
      if (!zielSpalte) { return; }
      var leer = zielSpalte.querySelector(".leer");
      if (leer) { leer.remove(); }
      var zeile = knoten("div", undefined, null, "landereihe folgestart-eintrag" + (f.ueberholt ? " warn" : ""));
      var quelle = "PR #" + f.pr + (f.issue ? " (#" + f.issue + ")" : "");
      var ziel = f.ziel ? "#" + f.ziel : "nächste offene Aufgabe";
      knoten("b", "Folgeauftrag · " + name + " · " + quelle + " → " + ziel, zeile);
      var meta = [];
      if (f.zeit) { meta.push("Stand " + datum(f.zeit)); }
      meta.push(f.empfang_bestaetigt ? ("Empfang bestätigt" + (f.empfang_zeit ? " " + datum(f.empfang_zeit) : "")) : "Empfang unbestätigt");
      meta.push(f.arbeitsbeginn ? "Arbeitsbeginn beobachtet" : "Arbeitsbeginn offen");
      if (f.ueberholt) {
        meta.push("ungeklärt/überholt" + (f.aktives_issue ? " · aktiv #" + f.aktives_issue : ""));
      }
      knoten("div", meta.join(" · "), zeile, "unter");
      knoten("div", f.satz || f.text || "", zeile, "unter");
      zielSpalte.insertBefore(zeile, zielSpalte.firstChild);
    });
  }

  [["ge-offen", "offen"], ["ge-fertig", "fertig"]].forEach(function (r) {
    el(r[0]).addEventListener("click", function () { gelandetReiter = r[1]; dockZeigen(); });
  });

  function zeigen() {
    if (!board) { return; }
    baumZeigen(); dockZeigen(); shuttlesBauen();
  }
  function signalZeitZeigen(b) {
    var chats = el("chatstand");
    if (chats) {
      leeren(chats);
      var listen = (b.chatstand || []).filter(function (a) {
        return !a.ruht || (Date.now() - Date.parse(a.zeit) < 3600000);
      });
      listen.forEach(function (a) {
        knoten("div", a.thema + " · " + a.harness + " · " + (a.ruht ? "Lauf beendet" : a.text)
          + " · " + signalZeit(a), chats, a.ruht ? "" : "aktiv");
      });
      chats.classList.toggle("hidden", !listen.length);
    }
    var feld = el("signal-abruf");
    if (!feld) return;
    var alt = b.stand_alter_s > 60;
    feld.textContent = b.signal_fehler ? "Abruf unvollständig" :
      b.signal_wechsel ? "Projektwechsel · Stand folgt" :
      alt ? "Projektstand veraltet" : b.signal_abruf ? "Abruf " + signalZeit({zeit:b.signal_abruf}) : "";
    feld.classList.toggle("warn", !!b.signal_fehler || alt);
    feld.title = "Lokale Aktivität · " + (b.signal_abruf ? signalZeit({zeit:b.signal_abruf}) : "unbekannt") +
      " · Projektstand vor " + Math.round(b.stand_alter_s || 0) + " s" +
      "\nAbstände: Tätigkeit jede Sekunde, Chat-Erkennung alle 10 s, Dateien und Commits etwa alle 20 s, GitHub jede Minute";
  }

  function signaleAnzeigen(d) {
    if (d.technik && d.belegungen) { d.belegungen = Object.assign({}, d.belegungen, d.technik.belegungen); }
    var alt = board.belegungen || {}, neu = {};
    var wechsel = Object.keys(d.belegungen || {}).some(function (name) { return !alt[name]; });
    Object.keys(alt).forEach(function (name) {
      var a = alt[name], b = (d.belegungen || {})[name];
      if (!b || b.branch !== a.branch || b.worktree !== a.worktree || b.issue !== a.issue) {
        // Nur das vollständige Board enthält die neuen Karten und deren Startberechtigungen.
        wechsel = !!d.belegungen || wechsel;
        b = Object.assign({}, a, {status:wechsel ? "wechsel" : "unbekannt", harness:"", art:"",
          text:"", zeit:"", wartet_seit:"", worker:[]});
      }
      neu[name] = b;
    });
    board.stand_alter_s = Math.max(board.stand_alter_s || 0, d.stand_alter_s || 0);
    board.chatstand = d.chatstand || [];
    board.signal_abruf = d.signal_abruf;
    board.signal_fehler = !!d.signal_fehler;
    board.signal_wechsel = wechsel;
    signalZeitZeigen(board);
    if (JSON.stringify(alt) === JSON.stringify(neu) && board.stand_alter_s <= 60) return;
    board.belegungen = neu;
    board.aktivitaet = [];  // keine Ersatzzuordnung aus dem älteren Board
    shuttles.forEach(function (sh) {
      if (!sh.worktreeVorhanden) return;
      sh.taetig = taetigkeitVon(sh.projekt, sh.name);
      sh.harness = sh.taetig ? harnessSchluessel(sh.taetig.harness) : "";
    });
    document.querySelectorAll(".karte[data-kennung]").forEach(function (k) {
      if (k.signalZeigen) k.signalZeigen();
    });
    if (fokusProjekt) fokusBauen(fokusProjekt);
  }

  var boardLaedt = false;
  async function signaleLaden() {
    var basis = board;
    if (!basis || !basis.signal_abruf || boardLaedt || !token()) return;
    var controller = new AbortController(), frist = setTimeout(function () { controller.abort(); }, 6000);
    try {
      var r = await fetch("/api/aktivitaet", {headers:{Authorization:"Bearer " + token()},
        cache:"no-store", signal:controller.signal});
      if (!r.ok) throw Error("Keine Aktivität");
      var d = await r.json();
      if (board === basis && !boardLaedt) signaleAnzeigen(d);
    } catch (e) {
      if (board === basis && !boardLaedt) signaleAnzeigen({signal_fehler:true, signal_abruf:basis.signal_abruf});
    } finally { clearTimeout(frist); }
  }

  function aktivTakt(abruf, ms) {
    var timer, aktiv = false, nachholen = false;
    async function pruefen() {
      clearTimeout(timer);
      if (document.hidden) return;
      if (aktiv) { nachholen = true; return; }
      aktiv = true;
      try { await abruf(); }
      finally {
        aktiv = false;
        if (!document.hidden) timer = setTimeout(pruefen, nachholen ? 0 : ms);
        nachholen = false;
      }
    }
    document.addEventListener("visibilitychange", function () {
      clearTimeout(timer);
      if (!document.hidden) pruefen();
    });
    pruefen();
  }

  // #434: Der Knopf zeigt die Uhrzeit des Stands und liest auf Klick alles neu. Er ändert nichts.
  var standNeuLaeuft = false;
  function githubFehlt(b) { return (b.fehler || []).some(function (f) { return /^(issues|prs|gelandet):/.test(f); }); }
  function standKnopfZeigen() {
    var k = el("stand-neu"), zeit = board ? uhrzeit(new Date(Date.now() - (board.stand_alter_s || 0) * 1000).toISOString()) : "";
    var fehlt = !!board && githubFehlt(board);
    k.disabled = standNeuLaeuft;
    k.textContent = standNeuLaeuft ? "↻ liest neu …" : zeit ? "↻ Stand " + zeit + (fehlt ? " · ohne GitHub" : "") : "↻ Aktualisieren";
    k.classList.toggle("warn", fehlt && !standNeuLaeuft);
  }
  function standNeu() {
    if (standNeuLaeuft) { return; }
    standNeuLaeuft = true; standKnopfZeigen();
    var seit = Object.assign({}, folgeLauf);
    fetch("/api/board/neu", { method: "POST", headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" }, body: "{}" })
      .then(function (r) { return r.json().then(function (d) { if (!r.ok) { throw new Error(d.fehler || "HTTP " + r.status); } return d; }); })
      .then(function (d) {
        standNeuLaeuft = false; boardUebernehmen(folgeBewahren(d, board, seit));
        if (!d.neu_gelesen) { fehlerZeigen("Neu lesen ist gescheitert, angezeigt wird der letzte Stand."); }
        else if (githubFehlt(d)) { fehlerZeigen("GitHub antwortet nicht. Arbeitsordner, Branches und Chats sind neu gelesen, Issues und Pull Requests zeigen den letzten Stand."); }
      })
      .catch(function (err) { standNeuLaeuft = false; standKnopfZeigen(); fehlerZeigen("Neu lesen ist gescheitert (" + err.message + ")."); });
  }
  el("stand-neu").addEventListener("click", standNeu);

  // #529: Von sonst gesperrten Projekten kommt nur ein technischer Auszug, getrennt unter `technik`. Erst hier wird er sichtbar.
  function technikEinfuegen(b) {
    var t = b.technik;
    if (!t) { return b; }
    ["worktrees", "prs", "gelandet"].forEach(function (feld) {
      var dazu = (t[feld] || []).map(function (e) { return Object.assign({}, e, { technik: true }); });
      b[feld] = (b[feld] || []).concat(dazu);
      b.sensibel_anzahl = Math.max(0, (b.sensibel_anzahl || 0) - dazu.length);
    });
    b.gelandet.sort(function (x, y) { return String(y.gemergt || "").localeCompare(String(x.gemergt || "")); });
    b.belegungen = Object.assign({}, b.belegungen, t.belegungen);
    delete b.technik;
    return b;
  }
  function boardUebernehmen(b) {
    technikEinfuegen(b);
    board = b;
    signalZeitZeigen(b); standKnopfZeigen(); ladenPlanen(b.stand_alter_s || 0);
    // #235: bekannte Projekte fuer die Zuordnung im Detail
    themenListe = (b.themen || []).map(function (t) { return t.thema || t.name || String(t); }).filter(Boolean);
    energieZeigen(b.kontingente || [], b.abos || [], b.kosten || {});
    var alter = typeof b.stand_alter_s === "number" ? " · Stand vor " + Math.round(b.stand_alter_s) + " s" : "";
    var ghAbruf = b.github_abruf ? " · GitHub " + datum(b.github_abruf) : "";
    el("stand").firstChild.textContent = (b.worktrees || []).length + " Worktrees · " + (b.prs || []).length +
      " PRs · " + (b.issues || []).length + " Issues" + (b.sensibel_anzahl ? " · " + b.sensibel_anzahl +
      " sensibel ausgeblendet" : "") + alter + ghAbruf + " ";
    var hinweis = (b.issue_stand || {}).hinweis || "";
    var quellen = (b.fehler || []).filter(function (f) { return !hinweis || !/^(issues|prs):/.test(f); });
    fehlerZeigen([hinweis, quellen.length ? "Quelle fehlt: " + quellen.join(", ") : ""].filter(Boolean).join(" · "), true);
    wechselMelden(b.wechsel || []);
    uebergabenErkennen(b, performance.now());
    zeigen();
    steuerAbrufen();
  }

  // #372: Der Titel verrät dem Starter, ob dieses Fenster angemeldet ist. Nur dann holt er es nach vorn.
  var titelAngemeldet = document.title;
  function anmeldungZeigen(noetig) {
    if (noetig) { el("anmelden").classList.remove("hidden"); document.title = "OrbitDesk – Anmeldung nötig"; }
    else { el("anmelden").classList.add("hidden"); document.title = titelAngemeldet; }
  }
  // #434: Ein Abruf bekam immer den Stand des vorigen, denn der Server erneuert erst danach im Hintergrund. So wurde der Stand
  // regelmäßig über 60 s alt. Jetzt fragt die Seite, sobald er 30 s alt ist, und holt das Ergebnis kurz darauf ab.
  var ladenUhr = null, ladenKurz = 0;
  function ladenPlanen(alter) {
    clearTimeout(ladenUhr);
    ladenKurz = alter > 20 ? ladenKurz + 1 : 0;
    ladenUhr = setTimeout(laden, alter > 20 && ladenKurz <= 6 ? 5000 : Math.max(5, 30 - (alter > 20 ? 0 : alter)) * 1000);
  }
  document.addEventListener("visibilitychange", function () { if (!document.hidden && board) { laden(); } });
  function laden() {
    if (!token()) { anmeldungZeigen(true); return; }
    if (boardLaedt) return;
    boardLaedt = true;
    var seit = Object.assign({}, folgeLauf);
    fetch("/api/board", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) {
        if (r.status === 401) { anmeldungZeigen(true); throw new Error("401"); }
        return r.json();
      })
      .then(function (b) { boardUebernehmen(folgeBewahren(b, board, seit)); })
      .catch(function (err) { ladenPlanen(0); fehlerZeigen("Laden fehlgeschlagen (" + err.message + ")", true); })
      .finally(function () { boardLaedt = false; });
  }

  // --- Hangar- & Orbit-Darstellung im Hintergrund (mit Kondensstreifen & Hover-Kurzinfo) ---------
  var cv = el("orbit"), cx = cv.getContext("2d"), shuttles = [], letztes = 0, start = performance.now();
  var hangarBild = new Image(), hangarFotoBereit = false;
  hangarBild.onload = function () { hangarFotoBereit = hangarBild.naturalWidth > 0; };
  hangarBild.src = "/assets/hangar.jpg";
  var wfCv = el("wellenform"), wfCx = wfCv.getContext("2d");
  var maus = { x: -1, y: -1, cx: 0, cy: 0 }, ersterBau = true;
  function prVon(w) { return ((board && board.prs) || []).filter(function (p) { return p.branch === w.branch; })[0]; }
  function zustandVon(w) {
    var b = board || {};
    if ((b.gelandet || []).some(function (p) { return p.branch === w.branch; })) { return "gelandet"; }
    if (prVon(w)) { return "schild"; }
    return "orbit";
  }
  // --- Zustandsmaschine (#168, Spec Abschnitt 5): deterministisch, nur vorwaerts ------------------
  // #299: Der Arbeitsbaum bleibt, jeder Aufgabenbranch hat einen eigenen Flug.
  function flugKennung(w) {
    return JSON.stringify([w.name, w.branch]);
  }
  var KRAN_MS = 6000, KRAN_DAUER = 2600, kranFertig = {};
  // Eine Landung gilt erst als gezeigt, wenn sie im sichtbaren Fenster bis zum Ende lief. Der Arbeitsplatz ist nach dem
  // Merge sofort frei, GitHub meldet den Merge aber erst bis zu zwei Minuten später: So lange wartet das Shuttle.
  var WARTE_AUF_MERGE = 180000, LANDUNG_FRISCH = 12 * 3600000, landungenGesehen = null, landungWunsch = null;
  function landungenLaden() {
    if (landungenGesehen) { return; }
    try { landungenGesehen = JSON.parse(localStorage.getItem("orbitdesk_landungen")); } catch (e) { landungenGesehen = null; }
    if (Array.isArray(landungenGesehen)) { return; }
    landungenGesehen = ((board && board.gelandet) || []).map(function (p) { return p.nummer; });   // Altbestand nicht nachspielen
    landungenSichern();
  }
  function landungenSichern() {
    try { localStorage.setItem("orbitdesk_landungen", JSON.stringify(landungenGesehen.slice(-80))); } catch (e) {}
  }
  function landungOffen(p) {
    landungenLaden();
    return p.nummer === landungWunsch ||
      (Date.now() - Date.parse(p.gemergt) < LANDUNG_FRISCH && landungenGesehen.indexOf(p.nummer) < 0);
  }
  function landungGezeigt(sh) {
    if (!sh.pr || !sh.pr.gemergt || (typeof document !== "undefined" && document.hidden)) { return; }
    landungenLaden();
    if (landungWunsch === sh.pr.nummer) { landungWunsch = null; }
    if (landungenGesehen.indexOf(sh.pr.nummer) < 0) { landungenGesehen.push(sh.pr.nummer); landungenSichern(); }
  }
  function naechsteLandung(fluege) {
    if (fluege.some(function (w) { return sichtbar(w.projekt) && zustandVon(w) === "gelandet" && !kranFertig[flugKennung(w)]; })) { return null; }
    return (board.gelandet || []).filter(function (p) { return sichtbar(p.projekt) && landungOffen(p); }).sort(function (a, b) {
      return (b.nummer === landungWunsch) - (a.nummer === landungWunsch) || Date.parse(a.gemergt) - Date.parse(b.gemergt);
    })[0] || null;
  }
  function landungZeigen(nummer) {
    landungWunsch = nummer;
    shuttles = shuttles.filter(function (sh) { return !(sh.zustand === "gelandet" && sh.pr); });
    kranFertig = {};
    shuttlesBauen();
  }
  var ZUSTAND_TEXT = { LOADING_LEFT: "Startet · Beladen", IN_ORBIT: "Im Orbit",
                       APPROACH_RIGHT: "Anflug · PR/CI", UNLOADING_RIGHT: "Gelandet · entlaedt",
                       CRANE_EXIT: "Abflug nach hinten rechts" };
  function zustandWeiter(s, jetzt) {
    var vorher = s.state;
    if (s.zustand === "gelandet") {
      if (s.fort < 0.999) { s.state = "APPROACH_RIGHT"; return s.state; }
      if (s.state !== "UNLOADING_RIGHT" && s.state !== "CRANE_EXIT") { s.state = "UNLOADING_RIGHT"; s.stateSeit = jetzt; }
      if (s.state === "UNLOADING_RIGHT" && jetzt - s.stateSeit >= KRAN_MS) { s.state = "CRANE_EXIT"; s.stateSeit = jetzt; }
    } else if (s.pr) {
      if (s.state !== "APPROACH_RIGHT") { s.state = "APPROACH_RIGHT"; s.stateSeit = jetzt; }
    } else if (s.fort < FELD_AUS) {
      if (s.state !== "LOADING_LEFT") { s.state = "LOADING_LEFT"; s.stateSeit = jetzt; }
    } else if (s.state !== "IN_ORBIT") {
      s.state = "IN_ORBIT"; s.stateSeit = jetzt;
    }
    return s.state;
  }
  // #431, #558: Der Pull Request wartet vor dem Schild. Erst frische bestandene Prüfung + Mergefreigabe öffnet es;
  // #603: Wer einmal im Hangar ist, bleibt drin. Fällt die Freigabe dort weg, gleitet es auf einen Warteplatz und die Plakette
  // nennt den Grund. Nur im Anflug kehrt es um. Ein veralteter oder ungelesener Stand ist nie ein Grund umzukehren.
  var IM_HANGAR = 0.98, DRINNEN = 0.96;
  // #435: Rechts landet immer nur eins. Wer am weitesten ist, bleibt dran; weitere gemergte warten vor dem Schild oder schwebend.
  function rampenSchiff(alle) {
    return alle.filter(function (sh) { return sh.zustand === "gelandet" && !kranFertig[flugKennung(sh)]; })
      .sort(function (a, b) { return b.fort - a.fort || (a.pr ? a.pr.nummer : 0) - (b.pr ? b.pr.nummer : 0); })[0] || null;
  }
  function schwebt(sh) { return sh.zustand === "schild" && sh.fort >= FELD_EIN && !sh.rueckkehr; }
  function imHangar(sh) { return schwebt(sh) && sh.fort >= DRINNEN; }      // erst jetzt ist es auch mit gültiger Freigabe drinnen
  function pruefungBestanden(sh) {
    if (!sh || sh.zustand !== "schild" || !sh.pr || prStufe(sh.pr) !== "bereit") { return false; }
    if (sh.pr.landung && sh.pr.landung.frei === false) { return false; }
    if (standVeraltetFuerEinflug(sh)) { return false; }
    if (sh.freigabeCommit && sh.pr.pr_commit !== sh.freigabeCommit) { return false; }
    if (sh.warteAufAbruf && (typeof board === "undefined" || !board || sh.warteAufAbruf === board.github_abruf)) { return false; }
    return true;
  }
  function standVeraltetFuerEinflug(sh) {
    if (sh && sh.veraltet) { return true; }
    if (typeof board !== "undefined" && board) {
      if ((board.stand_alter_s || 0) > 60) { return true; }
      if ("github_abruf" in board) {
        var alter = Date.now() - Date.parse(board.github_abruf);
        if (!Number.isFinite(alter) || alter > 90000 || alter < -5000 || !sh.pr.pr_commit) { return true; }
      }
      if ((board.fehler || []).some(function (f) { return /^prs:/.test(String(f)); })) { return true; }
    }
    return false;
  }
  function freigabeWeg(sh) {      // belegter Grund, nicht bloß fehlende Daten
    if (pruefungBestanden(sh) || !sh.pr || standVeraltetFuerEinflug(sh)) { return false; }
    return !(sh.pr.ci === "gruen" && (!sh.pr.merge || sh.pr.merge === "unbekannt") && !sh.pr.entwurf && !sh.pr.freigabe_fehlt &&
             (!sh.freigabeCommit || sh.pr.pr_commit === sh.freigabeCommit));      // GitHub rechnet nach jedem Merge neu
  }
  function freigabeGrund(sh) {
    if (!sh || !sh.pr) { return "Stand offen"; }
    if (standVeraltetFuerEinflug(sh)) { return "Stand veraltet"; }
    if (sh.freigabeCommit && sh.pr.pr_commit && sh.pr.pr_commit !== sh.freigabeCommit) { return "neuer Commit"; }
    if (sh.ci === "rot" || sh.pr.ci === "rot") { return "Prüfung fehlgeschlagen"; }
    if (sh.pr.merge === "konflikt") { return "Konflikt mit main"; }
    if (sh.pr.merge === "nachziehen") { return "main ist weiter, neue Prüfung nötig"; }
    if (sh.pr.entwurf || sh.pr.merge === "entwurf") { return "Entwurf"; }
    if (sh.pr.freigabe_fehlt) { return "Freigabe fehlt"; }
    if (sh.pr.ci === "laeuft") { return "Prüfung läuft erneut"; }
    if (sh.pr.merge === "blockiert") { return "Pflichtprüfung fehlt"; }
    if (sh.pr.landung && sh.pr.landung.frei === false) { return "Freigabe fehlt"; }
    return "Prüfung läuft erneut";
  }
  // #546: Warteplätze links vom Landeplatz. Dorthin gleitet, wer lange auf den Merge wartet oder im Weg ist, weil ein anderes aufsetzt.
  // `seite` ist die sichtbare Lage: 0 über dem Landeplatz, 1 und 2 auf den Warteplätzen. Nach dem Merge geht es zurück auf 0.
  var WARTET_LANGE = 20000, WARTEPLAETZE = 2;
  function warteplaetze(alle, jetzt) {
    var rampe = rampenSchiff(alle), landet = !!rampe && rampe.fort >= FELD_EIN;
    alle.forEach(function (sh) {
      var o = sh.orbit;
      if (!o) { return; }
      if (!schwebt(sh)) { o.warteplatz = 0; }
      if (!imHangar(sh)) { o.drinSeit = null; } else if (o.drinSeit == null) { o.drinSeit = jetzt; }
      if (schwebt(sh) && !o.warteplatz && (landet || imHangar(sh) && (freigabeWeg(sh) || jetzt - o.drinSeit >= WARTET_LANGE))) {
        for (var n = 1; n <= WARTEPLAETZE && !o.warteplatz; n++) {
          if (!alle.some(function (x) { return x.orbit && x.orbit.warteplatz === n; })) { o.warteplatz = n; }
        }
      }
      var ziel = o.warteplatz || 0, weg = ziel - (o.seite || 0), dt = Math.max(0, Math.min(50, jetzt - (o.seiteZeit || jetzt)));
      o.seiteZeit = jetzt;
      o.seite = startRuhe() || Math.abs(weg) < 0.004 ? ziel : (o.seite || 0) + weg * (1 - Math.exp(-dt / 700));
    });
  }
  function rampeRegeln(alle, jetzt) {
    // #558: Unmittelbar vor/während Einflug Freigabe gegen aktuellen PR, Commit und Standalter prüfen.
    alle.forEach(function (sh) {
      if (sh.zustand !== "schild" || !sh.pr) { sh.rueckkehr = false; sh.freigabeCommit = ""; sh.warteAufAbruf = ""; return; }
      if (schwebt(sh)) {
        if (sh.pr.pr_commit && sh.freigabeCommit && sh.pr.pr_commit !== sh.freigabeCommit && !standVeraltetFuerEinflug(sh)) {
          sh.warteAufAbruf = typeof board !== "undefined" && board ? board.github_abruf : "";      // die grüne Prüfung gehört noch zum alten Commit
          sh.freigabeCommit = sh.pr.pr_commit; sh.freigabeGrund = "neuer Commit, wird neu geprüft";
        } else if (pruefungBestanden(sh)) {
          sh.freigabeCommit = sh.pr.pr_commit || ""; sh.freigabeGrund = ""; sh.warteAufAbruf = "";
        } else if (freigabeWeg(sh) && !(sh.freigabeGrund && sh.pr.ci !== "rot" && prStufe(sh.pr) !== "loesen")) {
          sh.freigabeGrund = freigabeGrund(sh);
        }
      } else if (sh.freigabeCommit && !sh.rueckkehr && !freigabeWeg(sh)) {
        // Anflug läuft weiter
      } else if ((sh.fort >= FELD_EIN || sh.freigabeCommit) && !pruefungBestanden(sh)) {
        if (!sh.rueckkehr) {
          sh.rueckkehr = true;
          sh.freigabeGrund = freigabeGrund(sh);
          if (sh.freigabeGrund === "neuer Commit" && typeof board !== "undefined" && board) {
            sh.warteAufAbruf = board.github_abruf;
          }
        }
        sh.freigabeCommit = "";
        if (sh.orbit) { sh.orbit.warteplatz = 0; sh.orbit.drinSeit = null; }
      } else if (sh.rueckkehr && sh.fort <= sh.ziel + 0.0005 && sh.fort < FELD_EIN && !(sh.orbit && sh.orbit.kehre)) {
        sh.rueckkehr = false;
        if (!sh.warteAufAbruf) { sh.freigabeGrund = ""; }
      }
    });
    warteplaetze(alle, jetzt);
    var wartend = alle.filter(function (sh) { return schwebt(sh) && sh.orbit && sh.orbit.warteplatz; }).length;
    var belegt = wartend >= WARTEPLAETZE || alle.some(function (sh) { return (schwebt(sh) && !(sh.orbit && sh.orbit.warteplatz)) || (sh.zustand === "gelandet" && sh.pr && !kranFertig[flugKennung(sh)]); });
    var dran = belegt ? null : alle.filter(function (sh) {
      return (pruefungBestanden(sh) || sh.freigabeCommit && !freigabeWeg(sh)) && !schwebt(sh) && !sh.rueckkehr && !(sh.orbit && (sh.orbit.wartePlatz || sh.orbit.kehre));
    }).sort(function (a, b) {
      function platz(sh) { var l = landePlatz(sh.pr.nummer); return l ? l.platz : 999; }
      return platz(a) - platz(b) || a.pr.nummer - b.pr.nummer;
    })[0] || null;
    if (dran) {
      dran.warteAufAbruf = "";
      dran.freigabeCommit = dran.pr.pr_commit || "";
      dran.freigabeGrund = "";
      dran.rueckkehr = false;
    }
    alle.forEach(function (sh) {
      if (sh === dran || schwebt(sh)) { sh.ziel = IM_HANGAR; }
    });
    // Vor dem Schild hat jeder seinen eigenen Platz. Wer zurückgerufen wurde, kehrt ruhig auf seinen Außenplatz zurück.
    alle.filter(function (sh) {
      return sh.zustand === "schild" && !!sh.pr && sh !== dran && !schwebt(sh) && sh.startZeit == null &&
        !(sh.orbit && (sh.orbit.wartePlatz || sh.orbit.kehre));
    }).sort(function (a, b) { return b.fort - a.fort || a.pr.nummer - b.pr.nummer; }).forEach(function (sh, i) {
      sh.ziel = Math.max(0.66, 0.86 - i * 0.04);
      if (sh.rueckkehr && sh.fort > sh.ziel + 0.01 && typeof kehreNeu === "function" && !startRuhe() && sh.orbit && !sh.orbit.kehre) {
        kehreNeu(sh.orbit, sh.fort, sh.ziel, 0, false);
      }
    });
    alle.forEach(function (sh) {
      if (sh.state === "CRANE_EXIT" && jetzt - sh.stateSeit >= KRAN_DAUER && !kranFertig[flugKennung(sh)]) {
        kranFertig[flugKennung(sh)] = true;
        landungGezeigt(sh);
      }
    });
  }
  function issueVon(w) {
    // Der Branch endet auf -<Nummer>, das Issue muss offen sein.
    var m = /-(\d+)$/.exec(String(w.branch || ""));
    if (!m) { return null; }
    var nr = parseInt(m[1], 10), liste = (board && board.issues) || [];
    for (var i = 0; i < liste.length; i++) {
      var k = liste[i] || {}, wert = k.nummer !== undefined ? k.nummer : k.number;
      if (parseInt(wert || 0, 10) === nr) { return liste[i]; }
    }
    return null;
  }
  function hangarZeigen() {
    // #194, #369: was arbeitet und was treibt.
    var ziel = el("hangar-zahl");
    if (!ziel) { return; }
    var arbeit = shuttles.filter(function (s) { return s.taetig; }).length;
    if (!shuttles.length) { ziel.textContent = "Hangar · " + leerSatz(board); return; }
    ziel.textContent = "Hangar · " + shuttles.length + " in Arbeit" +
      (shuttles.length > arbeit ? " · davon " + (shuttles.length - arbeit) + " ohne laufenden Chat" : "");
  }
  // #276: Heckansicht. Die Luke zum Laderaum und die Paneele sind nur aus der Nähe sichtbar.
  function heckDetails(cx, nah) {
    cx.save();
    cx.globalAlpha *= Math.max(0, Math.min(1, nah));
    cx.strokeStyle = "#18232c";
    cx.lineWidth = 0.65;
    cx.beginPath();
    cx.roundRect(-16, -10, 32, 20, 2);
    cx.stroke();
    cx.fillStyle = "#34434d";
    cx.fillRect(-14, -7, 9, 8);
    cx.fillStyle = "#111b23";
    for (let i = 0; i < 4; i++) cx.fillRect(-13, -6 + i * 1.8, 7, 0.8);
    cx.fillStyle = "#e9a43b";
    for (let i = 0; i < 7; i++) cx.fillRect(-14 + i * 4, 7, 2.5, 1.5);
    cx.fillStyle = "#c8d6dc";
    cx.font = "bold 4px monospace";
    cx.textAlign = "center";
    cx.textBaseline = "middle";
    cx.fillText("OD-07", 5, -2);
    cx.restore();
  }
  // #443: Das Shuttle leuchtet in der Farbe des Programms, das gerade daran arbeitet. Wartet es, bleibt es dunkel.
  function lichtFarbe(s) {
    if (!s || !s.harness || (!s.bereit && ohneTreibstoff(s.harness)) || (s.taetig && s.taetig.art === "wartet")) { return ""; }
    return farbe(s.harness) || "";
  }
  function shuttleModell(THREE, nah) {
    // #443, Form A: +X ist der Bug. Beide Detailstufen teilen dieselben Formen und Düsenachsen.
    const gruppe = new THREE.Group(); let ziel = gruppe; const zeichnen = nah && typeof document !== "undefined" && !!document.createElement;
    const material = (color, metalness, roughness, extra = {}) => new THREE.MeshStandardMaterial({
      color, metalness, roughness, side: THREE.DoubleSide, ...extra
    });
    const lack = material(0xd9dcdb, 0.25, 0.42), gondelLack = material(0xc3cad0, 0.3, 0.42);
    const stahl = material(0x8f9aa6, nah ? 0.85 : 0.35, 0.34), naht = material(0x202a34, 0.45, 0.5), dunkel = material(0x11181f, 0.4, 0.6);
    const glas = material(0x07121e, 0.55, 0.1), rot = material(0xa8262c, 0.16, 0.42);
    const plasma = material(0x10161c, 0.1, 0.5, { emissive: 0x00b8e6, emissiveIntensity: 1, toneMapped: false });
    plasma.name = "Licht";
    function mesh(geo, mat, name, x, y, z) {
      const m = new THREE.Mesh(geo, mat);
      m.name = name || ""; m.position.set(x || 0, y || 0, z || 0);
      ziel.add(m);
      return m;
    }
    const box = (x, y, z, a, b, c, mat) => mesh(new THREE.BoxGeometry(a, b, c), mat, "", x, y, z);
    // Körper aus Stationen [x, Mitte y, halbe Höhe, halbe Breite, Kantigkeit], dazwischen weich und ohne Überschwingen.
    function form(st) {
      function wert(x) {
        let i = 0; while (i < st.length - 2 && x > st[i+1][0]) { i++; }
        const a = st[i], b = st[i+1], u = Math.max(0, Math.min(1, (x - a[0]) / (b[0] - a[0])));
        const davor = st[Math.max(0, i-1)], danach = st[Math.min(st.length-1, i+2)], u2 = u*u, u3 = u2*u, h = b[0] - a[0];
        return [1,2,3,4].map(k => {
          const d = (b[k]-a[k]) / h, grenze = 3 * Math.abs(d);
          let m0 = d, m1 = d;
          if (i) { const e = (a[k]-davor[k]) / (a[0]-davor[0]); m0 = d*e <= 0 ? 0 : (d+e)/2; }
          if (i < st.length-2) { const e = (danach[k]-b[k]) / (danach[0]-b[0]); m1 = d*e <= 0 ? 0 : (d+e)/2; }
          m0 = Math.max(-grenze, Math.min(grenze, m0)); m1 = Math.max(-grenze, Math.min(grenze, m1));
          return (2*u3-3*u2+1)*a[k] + (u3-2*u2+u)*h*m0 + (3*u2-2*u3)*b[k] + (u3-u2)*h*m1;
        });
      }
      function punkt(x, w, ab = 0) {      // w: 0 oben, 0.25 rechts, 0.5 unten
        const [y, hoch, breit, n] = wert(x), s = Math.sin(w*2*Math.PI), c = Math.cos(w*2*Math.PI);
        return [x, y + Math.sign(c)*Math.pow(Math.abs(c), 2/n)*(hoch+ab), Math.sign(s)*Math.pow(Math.abs(s), 2/n)*(breit+ab)];
      }
      function strahl(x, u, ab) {      // Punkt in einer Richtung statt nach Winkel, dadurch auch auf dem Dach gleichmäßig
        const [y, hoch, breit, n] = wert(x), s = Math.sin(u*2*Math.PI), c = Math.cos(u*2*Math.PI), r = Math.pow(Math.pow(Math.abs(s),n)+Math.pow(Math.abs(c),n), -1/n);
        return [x, y + c*r*(hoch+ab), s*r*(breit+ab)];
      }
      // #501: Der Lack folgt der echten Länge um den Rumpf. Nach dem Winkel verteilt, zog er sich auf dem Dach zu Streifen.
      const weg = [0], mitte = (st[0][0] + st[1][0]) / 2;
      for (let i=1; i<=720; i++) { const a = punkt(mitte, (i-1)/720), b = punkt(mitte, i/720); weg.push(weg[i-1] + Math.hypot(b[1]-a[1], b[2]-a[2])); }
      const lauf = w => { const k = Math.max(0, Math.min(720, w*720)), i = Math.min(719, Math.floor(k)); return (weg[i] + (weg[i+1]-weg[i])*(k-i)) / weg[720]; };
      return { von: st[0][0], bis: st[st.length-1][0], punkt, strahl, lauf };
    }
    function geometrie(p, uv, idx) {
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
      g.setIndex(idx); g.computeVertexNormals();
      return g;
    }
    function netz(f, x0, x1, w0, w1, nx, nw, ab, decken) {
      const p = [], uv = [], idx = [];
      for (let i=0; i<=nx; i++) {
        for (let j=0; j<=nw; j++) {
          const x = x0+(x1-x0)*i/nx, w = w0+(w1-w0)*j/nw;
          p.push(...f.punkt(x, w, ab)); uv.push((x-f.von)/(f.bis-f.von), f.lauf(w));
          if (i < nx && j < nw) { const a = i*(nw+1)+j, b = a+nw+1; idx.push(a,b,a+1, b,b+1,a+1); }
        }
      }
      for (const [x, heck] of decken ? [[x0,true],[x1,false]].slice(decken === "bug" ? 1 : 0) : []) {
        const mitte = p.length/3, o = f.punkt(x,0), u = f.punkt(x,0.5);
        p.push(x,(o[1]+u[1])/2,0); uv.push((x-f.von)/(f.bis-f.von),0);
        for (let j=0; j<nw; j++) {
          p.push(...f.punkt(x,j/nw)); uv.push((x-f.von)/(f.bis-f.von),j/nw);
          const a = mitte+1+j, b = mitte+1+(j+1)%nw; heck ? idx.push(mitte,b,a) : idx.push(mitte,a,b);
        }
      }
      return geometrie(p, uv, idx);
    }
    const haut = (f, nx, nw, mat, name, z, decken = true) => mesh(netz(f, f.von, f.bis, 0, 1, nx, nw, 0, decken), mat, name, 0, 0, z);
    const fleck = (f, x0, x1, w0, w1, ab, mat, name, z) => mesh(netz(f, x0, x1, w0, w1, nah ? 20 : 8, nah ? 20 : 6, ab), mat, name, 0, 0, z);
    const ring = (x, y, z, r, d, mat) => mesh(new THREE.TorusGeometry(r, d, nah ? 14 : 6, nah ? 44 : 14).rotateY(Math.PI/2), mat, "", x, y, z);
    const scheibe = (x, y, z, r0, r1, mat, name) => mesh(new THREE.RingGeometry(r0, r1, nah ? 44 : 14).rotateY(-Math.PI/2), mat, name, x, y, z);

    // #492: Unter dem Rumpf liegt ein schmaler Unterboden, an dem die Träger der Gondeln sitzen. #501: Die Gondeln schließen unten mit ihm ab.
    const rumpf = form([[-0.94,0.105,0.225,0.45,7],[-0.80,0.11,0.25,0.485,8],[0.05,0.11,0.25,0.485,8],[0.32,0.085,0.225,0.475,5],
      [0.62,-0.035,0.195,0.43,3.6],[0.82,-0.115,0.135,0.345,3],[0.93,-0.15,0.085,0.245,2.7],[0.985,-0.163,0.045,0.13,2.4],[1,-0.166,0.004,0.012,2.2]]);      // #501: Bug von oben gesehen rund
    const boden = form([[-0.90,-0.20,0.08,0.33,6],[-0.82,-0.21,0.09,0.355,6],[0.45,-0.21,0.09,0.355,6],[0.72,-0.19,0.07,0.32,5],[0.80,-0.18,0.04,0.28,4]]);
    const gondel = form([[-0.98,DUESE_Y,0.100,0.125,3.6],[-0.90,DUESE_Y,0.115,0.145,3.6],[-0.20,DUESE_Y,0.115,0.145,3.6],
      [0.30,DUESE_Y,0.095,0.12,3.2],[0.56,DUESE_Y,0.05,0.065,2.6],[0.64,DUESE_Y,0.01,0.012,2]]);
    haut(rumpf, nah ? 72 : 22, nah ? 96 : 40, lack, "Kabine", 0, nah ? "bug" : true);
    haut(boden, nah ? 30 : 8, nah ? 48 : 20, stahl, "Unterboden");
    // #501: Eine Scheibe aus einem Stück. Zu den Seiten läuft sie nach hinten, so sieht man vom Steuer auch nach rechts und links.
    // #505: u ist die Blickrichtung aus der Rumpfmitte, 0 nach oben, 0.125 zur Dachkante, 0.25 waagerecht zur Seite.
    const kanzel = { von:-0.94, bis:1, lauf:u => u, punkt:(x, u, ab) => rumpf.strahl(x - 0.24*Math.pow(Math.abs(u)/0.2, 2.4), u, ab) };
    const scheibeVorn = (x0, x1, u, ab, mat, name) => mesh(netz(kanzel, x0, x1, -u, u, nah ? 36 : 12, nah ? 96 : 32, ab), mat, name);
    scheibeVorn(0.265, 0.825, 0.207, 0.006, naht, "Dichtung"); scheibeVorn(0.285, 0.805, 0.200, 0.011, glas, "Frontglas");
    for (const s of [-1,1]) {
      const w = a => s > 0 ? a : 1-a, z = s*DUESE_Z;
      fleck(rumpf, -0.36, -0.12, w(0.17), w(0.209), 0.005, glas);
      haut(gondel, nah ? 44 : 14, nah ? 44 : 20, gondelLack, "Gondel", z);
      fleck(gondel, -0.72, 0.18, w(nah ? 0.225 : 0.205), w(nah ? 0.245 : 0.265), 0.004, plasma, "", z);      // #523: im Orbit breiter, sonst geht die Farbe unter
      scheibe(-0.986, DUESE_Y, z, 0, DUESE_R, dunkel, "Duese"); scheibe(-0.992, DUESE_Y, z, DUESE_R*0.1, DUESE_R*0.93, plasma, "Plasmaduese");
      ring(-0.986, DUESE_Y, z, DUESE_R*1.02, DUESE_R*0.13, stahl);
      for (const x of [-0.60, 0.06]) {      // zwei Träger je Gondel, waagerecht aus dem Unterboden
        box(x, -0.205, s*0.44, 0.22, 0.075, 0.24, stahl); box(x, -0.205, s*0.44, 0.26, 0.035, 0.22, naht);
      }
    }
    box(-0.42, 0.372, 0, 0.62, 0.03, 0.52, naht);
    if (!nah) { box(-0.938, 0.08, 0, 0.02, 0.40, 0.63, dunkel); box(-0.944, 0.08, 0, 0.02, 0.37, 0.585, stahl); }
    if (!nah) { buendeln(); return gruppe; }

    // --- Nahansicht -------------------------------------------------------------------------------------------------
    const tuer = material(0xb9c1c8, 0.45, 0.42), warn = material(0xe0a02c, 0.2, 0.5), warm = material(0x20160c, 0.1, 0.6, { emissive: 0xffb35c, emissiveIntensity: 0.55 });
    const signalRot = material(0x3a0808, 0.1, 0.4, { emissive: 0xff2a1c, emissiveIntensity: 1.3 });
    // #523: Positionslichter wie am Flugzeug: links rot, rechts grün. Das Grün geht ins Blaue, damit es niemand für die Farbe von Codex hält.
    function positionslicht(s) {
      const ton = s > 0 ? 0x00ffb0 : 0xff2412, x = 0.05, y = 0.075, z = s*0.485;
      const stelle = (geo, mat, name, ab) => mesh(geo.rotateX(s*Math.PI/2), mat, name, x, y, z + s*ab);
      stelle(new THREE.CylinderGeometry(0.029,0.035,0.012,28), stahl, "Lampenfassung", 0.004);
      stelle(new THREE.CylinderGeometry(0.023,0.023,0.004,28), dunkel, "", 0.011);
      stelle(new THREE.SphereGeometry(0.0095,14,10), new THREE.MeshBasicMaterial({ color:s > 0 ? 0xd8fff0 : 0xffe0d8, toneMapped:false }), "Lampenkern", 0.018);
      stelle(new THREE.SphereGeometry(0.0225,24,12,0,Math.PI*2,0,Math.PI/2), material(ton, 0, 0.08, { emissive: ton, emissiveIntensity: 0.55, transparent: true, opacity: 0.62, depthWrite: false }),
        s > 0 ? "Positionslicht rechts" : "Positionslicht links", 0.012);
      if (zeichnen) { gruppe.add(lichtschein(THREE, ton, 0.17, 0.75, x, y, z + s*0.034)); }
    }
    // Abgerundetes Rechteck in der Heckebene. platte zieht es nach hinten (-X) auf, Löcher sind echte Öffnungen.
    function rechteckForm(f, z, y, b, h, r) {
      const l = b/2, u = h/2;
      f.moveTo(z+r-l,y-u); f.lineTo(z+l-r,y-u); f.quadraticCurveTo(z+l,y-u,z+l,y+r-u); f.lineTo(z+l,y+u-r); f.quadraticCurveTo(z+l,y+u,z+l-r,y+u);
      f.lineTo(z+r-l,y+u); f.quadraticCurveTo(z-l,y+u,z-l,y+u-r); f.lineTo(z-l,y+r-u); f.quadraticCurveTo(z-l,y-u,z+r-l,y-u);
      return f;
    }
    // #501: Eine gerundete Kante fängt das Licht, dadurch wirkt das Teil als Körper.
    function platte(f, x, tiefe, mat, loecher, kante = 0) {
      for (const l of loecher || []) { f.holes.push(rechteckForm(new THREE.Path(), ...l)); }
      return mesh(new THREE.ExtrudeGeometry(f, { depth:tiefe-kante, bevelEnabled:kante > 0, bevelThickness:kante, bevelSize:kante, bevelOffset:-kante,
        bevelSegments:4, curveSegments:8 }).rotateY(-Math.PI/2), mat, "", x, 0, 0);
    }
    // #501: Rückwand und Klappe tragen gemalte Fugen und weiche Schatten. Ein Einheitsmaß entspricht der ganzen Bildkante.
    function bemalen(m, name, hoehe, malen) {
      m.name = name;
      if (!zeichnen) { return; }
      const c = document.createElement("canvas"), x = c.getContext("2d"), p = m.geometry.attributes.position, uv = [];
      c.width = c.height = 1024;
      for (let i=0; i<p.count; i++) { uv.push(p.getZ(i)+0.5, p.getY(i)+hoehe+0.45); }
      m.geometry.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
      const g = x.createLinearGradient(0,110,0,620); g.addColorStop(0,"#d5dbe0"); g.addColorStop(0.55,"#bac3cb"); g.addColorStop(1,"#8e99a4");
      x.fillStyle = g; x.fillRect(0,0,1024,1024);
      malen(x, (z, y, b, h) => [(z-b/2+0.5)*1024, (1-(y+h/2+0.45))*1024, b*1024, h*1024]);
      const t = new THREE.CanvasTexture(c); t.anisotropy = 8; if (THREE.SRGBColorSpace) { t.colorSpace = THREE.SRGBColorSpace; }
      m.material = m.material.clone(); m.material.color.set(0xffffff); m.material.map = t;
    }
    function fuge(x, r, rund) {      // dunkle Fuge mit heller Unterkante
      for (const [ton, ab] of [["rgba(255,255,255,.55)",2.5],["rgba(28,40,52,.75)",0]]) { x.strokeStyle = ton; x.lineWidth = 2.5; x.beginPath(); x.roundRect(r[0], r[1]+ab, r[2], r[3], rund); x.stroke(); }
    }
    function schatten(x, r, rund, weite) {
      x.save(); x.shadowColor = "rgba(18,28,38,.75)"; x.shadowBlur = weite; x.shadowOffsetY = weite*0.3; x.fillStyle = "#5c6872"; x.beginPath(); x.roundRect(...r, rund); x.fill(); x.restore();
    }
    const flaeche = (...m) => rechteckForm(new THREE.Shape(), ...m);
    const walze = (x, y, z, r, lang, mat) => mesh(new THREE.CylinderGeometry(r, r, lang, 18), mat, "", x, y, z);
    // #492: Rückwand mit Türöffnung und zwei Schächten für die Leuchten, dahinter ein beleuchteter Laderaum.
    const TUER = [0, 0.0825, 0.60, 0.385, 0.035], SCHACHT = [0.10, 0.068, 0.27, 0.022], wand = material(0xb4bcc2, 0.35, 0.45);
    const innen = material(0x34424f, 0.2, 0.6, { emissive: 0x1c2c3c, emissiveIntensity: 0.5 }), lampe = material(0xffffff, 0, 0.5, { emissive: 0xffdfb0, emissiveIntensity: 1.6 });
    const umriss = new THREE.Shape(Array.from({ length:96 }, (_, i) => { const p = rumpf.punkt(-0.94, i/96); return new THREE.Vector2(p[2], p[1]); }));
    bemalen(platte(umriss, -0.910, 0.035, wand, [TUER, [-0.387, ...SCHACHT], [0.387, ...SCHACHT]], 0.012), "Rueckwand", 0, (x, r) => {
      for (const s of [-1,1]) { fuge(x, r(s*0.387, 0.10, 0.10, 0.315), 14); schatten(x, r(s*0.387, ...SCHACHT.slice(0,3)), 22, 16); fuge(x, r(s*0.17, 0.307, 0.32, 0.022), 5); }
      schatten(x, r(0, 0.0825, 0.645, 0.43), 50, 26);
    });
    platte(flaeche(0, 0.0825, 0.645, 0.43, 0.05), -0.943, 0.014, naht, [TUER], 0.006);      // Türrahmen
    platte(flaeche(0, -0.215, 0.50, 0.10, 0.03), -0.900, 0.010, naht, [], 0.004);      // Lüftung im Unterboden
    for (let i=0; i<4; i++) { box(-0.914, -0.182-i*0.022, 0, 0.012, 0.008, 0.44, stahl); }
    box(-0.66, -0.115, 0, 0.52, 0.012, 0.62, naht); box(-0.66, 0.28, 0, 0.52, 0.012, 0.62, innen); box(-0.40, 0.08, 0, 0.012, 0.40, 0.62, innen);
    // #503: Laderaum als kleines Forschungsschiff. Links Labor, in der Mitte die Krankenstation, rechts Rechnerplatz, davor Kisten wie in der Halle.
    const oliv = material(0x2e3334, 0.45, 0.5), rahmen = material(0xa9c0d4, 0.45, 0.35), lichtWarm = material(0x20140a, 0, 0.5, { emissive: 0xffa84d, emissiveIntensity: 2.4 });
    const lichtKalt = material(0x0a1820, 0, 0.5, { emissive: 0x8fd8ff, emissiveIntensity: 2.4 });
    for (const s of [-1,1]) {      // Lichtleisten oben, Wandrippen, leuchtende Säulen in den hinteren Ecken
      box(-0.66, 0.270, s*0.17, 0.46, 0.008, 0.035, lampe);
      for (const x of [-0.82,-0.68,-0.54]) { box(x, 0.09, s*0.294, 0.03, 0.36, 0.014, rahmen); }
    }
    for (const s of [-1,1]) { box(-0.410, 0.09, s*0.098, 0.012, 0.35, 0.012, rahmen); }      // Holme zwischen den drei Plätzen
    // Bildschirm mit gezeichnetem Inhalt. Ohne Zeichenfläche bleibt eine leuchtende Scheibe.
    function schirm(x, y, z, b, h, malen) {
      box(x+0.007, y, z, 0.010, h+0.014, b+0.014, dunkel);
      const mat = new THREE.MeshBasicMaterial({ color:0x2a6f94, toneMapped:false });
      if (zeichnen) {
        const c = document.createElement("canvas"), k = c.getContext("2d"); c.width = 256; c.height = Math.round(256*h/b);
        k.fillStyle = "#061a28"; k.fillRect(0,0,c.width,c.height); malen(k, c.width, c.height);
        mat.map = new THREE.CanvasTexture(c); mat.color.set(0xffffff); if (THREE.SRGBColorSpace) { mat.map.colorSpace = THREE.SRGBColorSpace; }
      }
      mesh(new THREE.PlaneGeometry(b,h).rotateY(-Math.PI/2), mat, "Anzeige", x, y, z);
    }
    function kurve(k, b, h, ton, hoehe, takt) {
      k.strokeStyle = ton; k.lineWidth = 7; k.beginPath();
      for (let i=0; i<=40; i++) { k.lineTo(b*(0.08+0.84*i/40), h*hoehe - h*0.17*Math.sin(i*takt)*Math.cos(i*0.21)); }
      k.stroke();
    }
    // #508: Krankenstation in der Mitte: Liege aus einem Guss auf schmalem Sockel, Scannerring unter der Decke, breite Wandanzeige mit Körperscan.
    const schale = material(0xcfd8de, 0.25, 0.3), polster = material(0x0d1219, 0, 0.9), dunkelglas = material(0x05090e, 0.2, 0.12), wandDunkel = material(0x141b24, 0.1, 0.8);
    const glimm = f => new THREE.MeshBasicMaterial({ color:f, toneMapped:false }), eis = glimm(0x4fc3ff), bernstein = glimm(0xff9a3c);
    box(-0.412, 0.085, 0, 0.012, 0.380, 0.184, wandDunkel);
    function laengs(punkte, breite, mat, fase, z) {      // Seitenriss in x/y, quer über die Breite gezogen
      const form = new THREE.Shape(); form.moveTo(...punkte[0]); form.splineThru(punkte.slice(1).map(p => new THREE.Vector2(...p))); form.closePath();
      return mesh(new THREE.ExtrudeGeometry(form, { depth:breite-2*fase, bevelEnabled:true, bevelThickness:fase, bevelSize:fase, bevelSegments:2, curveSegments:5 }).translate(0,0,(z || 0)-breite/2+fase), mat);
    }
    // #511: verstellbare Liege. Jeder Teil hängt an seinem Gelenk, liegeStellen dreht sie von flach nach aufgerichtet.
    function gelenkteil(name, eltern, x, y, bauen) {
      const g = new THREE.Group(), davor = ziel; g.name = name; g.position.set(x, y, 0); eltern.add(g); ziel = g; bauen(g); buendeln(); ziel = davor; return g;
    }
    const graphit = material(0x1b232d, 0.55, 0.28), schein = new THREE.MeshBasicMaterial({ color:0x4fc3ff, transparent:true, opacity:0.13, side:THREE.DoubleSide, depthWrite:false, toneMapped:false });
    // Teil der Liege: dünne helle Schale, dunkles Polster fast bündig, Lichtlinie an beiden Kanten, leuchtende Fuge zum nächsten Teil.
    function segment(x0, x1, breite, kontur) {
      const v = Math.sign(x1-x0), l = Math.abs(x1-x0), an = punkte => (v > 0 ? punkte : punkte.slice()).map(([u,y]) => [x0+v*u*l, y]);
      laengs(an([[0.03,-0.004],[0.05,-0.012],[0.5,-0.016],[0.94,-0.011],[0.98,-0.004]]), breite, schale, 0.003);
      laengs(an([[0.03,-0.004],...kontur,[0.97,-0.004]]), breite-0.022, polster, 0.002);
      for (const s of [-1,1]) {
        laengs(an([[0.06,-0.005],[0.20,0.008],[0.80,0.008],[0.94,-0.005]]), 0.009, graphit, 0.002, s*(breite/2-0.0045));      // hochgezogene Flanke
        box(x0+v*l*0.5, 0.0118, s*(breite/2-0.0045), l*0.62, 0.0018, 0.0030, eis);
      }
      box(x0, -0.007, 0, 0.004, 0.006, breite-0.020, eis);
    }
    const teller = (r, h, x, y, mat) => walze(x, y, 0, r, h, mat);
    teller(0.060, 0.008, -0.552, -0.101, graphit); teller(0.050, 0.003, -0.552, -0.0955, eis); teller(0.046, 0.006, -0.552, -0.092, graphit); teller(0.019, 0.040, -0.552, -0.074, graphit);
    gelenkteil("Liege", gruppe, -0.526, -0.030, liege => {
      teller(0.013, 0.046, -0.026, -0.036, stahl); teller(0.021, 0.004, -0.026, -0.026, eis); teller(0.028, 0.008, -0.026, -0.020, graphit);      // Hubsäule
      segment(-0.004, -0.064, 0.132, [[0.12,0.004],[0.5,0.000],[0.88,0.004]]);
      for (const s of [-1,1]) {      // schwebende Bedienflächen aus Glas statt Armlehnen
        const glasflaeche = laengs([[-0.072,0.026],[-0.060,0.031],[-0.020,0.030],[0.004,0.034],[0.006,0.030],[-0.020,0.026]], 0.022, dunkelglas, 0.0015, s*0.080); glasflaeche.name = "Bedienflaeche";
        laengs([[-0.034,-0.010],[-0.040,0.008],[-0.030,0.028],[-0.022,0.028],[-0.028,0.008],[-0.018,-0.010]], 0.005, graphit, 0.001, s*0.0725);
        [eis, bernstein, eis, eis].forEach((mat, i) => box(-0.058+i*0.013, 0.0338, s*0.080, 0.009, 0.0012, i%2 ? 0.008 : 0.014, mat));
        box(-0.0755, 0.0285, s*0.080, 0.0015, 0.0025, 0.018, s > 0 ? bernstein : eis);
      }
      box(-0.030, -0.020, 0, 0.014, 0.006, 0.196, graphit);
      for (const s of [-1,1]) { box(-0.074, -0.016, s*0.098, 0.128, 0.006, 0.008, graphit); box(-0.074, -0.016, s*0.1025, 0.120, 0.002, 0.0015, eis); }      // Schienen für den Scanbogen
      gelenkteil("Lehne", liege, 0, 0, lehne => {
        segment(0.004, 0.072, 0.132, [[0.10,0.005],[0.32,0.009],[0.62,0.004],[0.90,0.006]]);      // Lendenwölbung
        gelenkteil("Kopfstuetze", lehne, 0.076, 0, () => { segment(0.002, 0.030, 0.092, [[0.15,0.009],[0.5,0.004],[0.85,0.009]]); });
      });
      gelenkteil("Beinteil", liege, -0.068, 0, () => {
        segment(-0.004, -0.088, 0.124, [[0.12,0.006],[0.45,0.002],[0.90,0.003]]); box(-0.0925, -0.007, 0, 0.0015, 0.004, 0.090, eis);
      });
      gelenkteil("Scanbogen", liege, -0.120, -0.006, () => {
        const bogen = (r, d, mat) => mesh(new THREE.TorusGeometry(r, d, 8, 40, Math.PI).rotateY(Math.PI/2), mat);
        bogen(0.098, 0.0042, graphit); bogen(0.0935, 0.0016, eis); mesh(new THREE.CircleGeometry(0.092, 32, 0, Math.PI).rotateY(Math.PI/2), schein, "Scanfeld");
        for (const s of [-1,1]) { box(0, -0.004, s*0.098, 0.020, 0.010, 0.012, graphit); box(0, -0.004, s*0.1045, 0.012, 0.003, 0.002, bernstein); }
      });
    });
    const scannerRing = (r, d, y, mat) => mesh(new THREE.TorusGeometry(r, d, 10, 40).rotateX(Math.PI/2).scale(1.25,1,1), mat, "Scannerring", -0.545, y, 0);
    scannerRing(0.074, 0.010, 0.236, dunkel); scannerRing(0.074, 0.004, 0.226, eis); walze(-0.545, 0.258, 0, 0.012, 0.040, dunkel); box(-0.545, 0.240, 0, 0.016, 0.008, 0.140, dunkel);
    box(-0.424, 0.118, 0, 0.008, 0.170, 0.186, dunkelglas); for (const y of [0.030, 0.206]) { box(-0.430, y, 0, 0.006, 0.004, 0.170, bernstein); }
    schirm(-0.432, 0.118, 0, 0.170, 0.150, (k,b,h) => {
      k.fillStyle = "#03080e"; k.fillRect(0,0,b,h);
      const feld = (x,y,w,o,ton) => { k.fillStyle = ton; k.beginPath(); if (k.roundRect) { k.roundRect(b*x,h*y,b*w,h*o,h*0.02); } else { k.rect(b*x,h*y,b*w,h*o); } k.fill(); };
      ["#e8965a","#7f9fe0","#b9a2e6","#e8965a"].forEach((ton,i) => { feld(0.03,0.05+i*0.235,0.10,0.20,ton); });
      const x = b*0.42, mitte = k.createRadialGradient(x,h*0.5,h*0.05,x,h*0.5,h*0.5);
      mitte.addColorStop(0,"rgba(60,150,220,.45)"); mitte.addColorStop(1,"rgba(60,150,220,0)"); k.fillStyle = mitte; k.fillRect(b*0.14,0,b*0.55,h);
      const halb = [[0.026,0.235],[0.030,0.265],[0.090,0.295],[0.108,0.34],[0.118,0.45],[0.128,0.565],[0.112,0.565],[0.092,0.45],[0.080,0.375],[0.066,0.47],[0.074,0.55],[0.068,0.72],[0.052,0.93],[0.026,0.93],[0.024,0.74],[0.008,0.58]];
      k.beginPath();      // Körperscan: Umriss aus einer Hälfte, die andere gespiegelt
      halb.forEach(([dx,y]) => k.lineTo(x+b*dx,h*y)); halb.slice().reverse().forEach(([dx,y]) => k.lineTo(x-b*dx,h*y)); k.closePath();
      k.moveTo(x+b*0.036,h*0.165); k.ellipse(x,h*0.165,b*0.036,h*0.060,0,0,7);
      k.fillStyle = "rgba(88,214,240,.34)"; k.fill(); k.strokeStyle = "#7be4fa"; k.lineWidth = 2.5; k.lineJoin = "round"; k.stroke();
      k.strokeStyle = "rgba(140,190,255,.55)"; k.lineWidth = 1.5; for (const y of [0.30,0.44,0.58,0.72,0.86]) { k.beginPath(); k.ellipse(x,h*y,b*0.17,h*0.028,0,0,7); k.stroke(); }
      k.fillStyle = "#ffd08a"; k.beginPath(); k.arc(x+b*0.016,h*0.35,b*0.014,0,7); k.fill();
      k.strokeStyle = "#ff9a3c"; k.lineWidth = 3.5; k.beginPath(); k.ellipse(x,h*0.44,b*0.20,h*0.034,0,0,7); k.stroke();
      for (let i=0; i<7; i++) { feld(0.70,0.06+i*0.13,0.10+0.16*Math.abs(Math.sin(i*1.7+0.6)),0.07,["#58d6f0","#7f9fe0","#e8965a"][i%3]); }
    });
    // #515: Labor und Rechnerplatz im selben Stil: schwebende dunkle Pulte mit Glasfläche und Lichtkante, Wände abgedunkelt.
    const probe = [0x2fe0c4, 0xa77bff, 0xff9a3c].map(glimm), klar = new THREE.MeshBasicMaterial({ color:0x6fe9ff, transparent:true, opacity:0.20, depthWrite:false, toneMapped:false });
    const kugel = (x, y, z, r, mat, name) => mesh(new THREE.SphereGeometry(r, name ? 20 : 8, name ? 14 : 6), mat, name, x, y, z);
    for (const s of [-1,1]) {
      box(-0.412, 0.085, s*0.198, 0.012, 0.380, 0.186, wandDunkel); box(-0.66, 0.08, s*0.299, 0.50, 0.39, 0.003, wandDunkel); box(-0.420, 0.085, s*0.291, 0.010, 0.34, 0.004, eis);
      laengs([[-0.550,-0.002],[-0.538,0.009],[-0.480,0.011],[-0.416,0.011],[-0.416,-0.006],[-0.490,-0.013]], 0.180, graphit, 0.003, s*0.198);
      box(-0.448, -0.056, s*0.198, 0.060, 0.092, 0.150, wandDunkel); box(-0.480, -0.056, s*0.198, 0.003, 0.070, 0.004, eis);
      box(-0.5545, -0.002, s*0.198, 0.0015, 0.003, 0.168, eis); box(-0.420, 0.040, s*0.198, 0.004, 0.003, 0.165, bernstein);
    }
    // Labor: Probenkammer mit Doppelstrang, leuchtende Proben, Analysering am Schwenkarm, Molekülanzeige.
    box(-0.490, 0.0150, -0.198, 0.080, 0.002, 0.150, dunkelglas);
    walze(-0.482, 0.022, -0.252, 0.027, 0.012, graphit); walze(-0.482, 0.029, -0.252, 0.0235, 0.002, eis); walze(-0.482, 0.110, -0.252, 0.026, 0.010, graphit);
    walze(-0.482, 0.067, -0.252, 0.021, 0.076, klar).name = "Probenkammer";
    for (let i=0; i<11; i++) { for (const k of [0,1]) { const w = i*0.62 + k*Math.PI; kugel(-0.482+0.010*Math.cos(w), 0.036+i*0.0062, -0.252+0.010*Math.sin(w), 0.0030, probe[k]); } }
    box(-0.505, 0.019, -0.192, 0.026, 0.008, 0.062, graphit); probe.forEach((mat, i) => { walze(-0.505, 0.032, -0.210+i*0.018, 0.0052, 0.022, mat); });
    walze(-0.450, 0.050, -0.136, 0.0045, 0.072, stahl); box(-0.474, 0.084, -0.136, 0.054, 0.006, 0.008, graphit);
    for (const [r, d, y, mat] of [[0.020,0.0042,0.080,graphit],[0.0172,0.0014,0.0765,eis]]) { mesh(new THREE.TorusGeometry(r, d, 8, 28).rotateX(Math.PI/2), mat, "", -0.500, y, -0.136); }
    walze(-0.500, 0.017, -0.136, 0.017, 0.003, eis); walze(-0.500, 0.0185, -0.136, 0.014, 0.003, graphit); kugel(-0.500, 0.034, -0.136, 0.0065, probe[1]);
    const feldMalen = (k, b, h, x, y, w, o, ton) => { k.fillStyle = ton; k.beginPath(); if (k.roundRect) { k.roundRect(b*x,h*y,b*w,h*o,h*0.02); } else { k.rect(b*x,h*y,b*w,h*o); } k.fill(); };
    const toene = ["#e8965a","#7f9fe0","#b9a2e6","#58d6f0"];
    schirm(-0.432, 0.142, -0.198, 0.160, 0.135, (k,b,h) => {
      k.fillStyle = "#03080e"; k.fillRect(0,0,b,h); [0,1,2].forEach(i => { feldMalen(k,b,h,0.03,0.05+i*0.31,0.09,0.28,toene[(i+1)%4]); });
      const s = b*0.075, m = []; for (const [q,r] of [[0,0],[1,0],[0,1],[-1,1],[-1,0],[0,-1],[1,-1]]) { m.push([b*0.42+s*1.73*(q+r/2), h*0.36+s*1.5*r]); }
      k.lineWidth = 3; m.forEach(([x,y], n) => { k.strokeStyle = n ? "rgba(88,214,240,.75)" : "#ffb45c"; k.beginPath(); for (let i=0; i<=6; i++) { const w = Math.PI/6+i*Math.PI/3; k.lineTo(x+s*Math.cos(w), y+s*Math.sin(w)); } k.stroke();
        for (let i=0; i<6; i++) { const w = Math.PI/6+i*Math.PI/3; k.fillStyle = (i+n)%3 ? "#7be4fa" : "#c5a8ff"; k.beginPath(); k.arc(x+s*Math.cos(w), y+s*Math.sin(w), b*0.011, 0, 7); k.fill(); } });
      for (let i=0; i<6; i++) { feldMalen(k,b,h,0.74,0.06+i*0.10,0.08+0.14*Math.abs(Math.sin(i*2.1+0.8)),0.055,toene[(i+3)%4]); }
      k.strokeStyle = "#46e6d2"; k.lineWidth = 4; k.beginPath(); for (let i=0; i<=50; i++) { k.lineTo(b*(0.17+0.78*i/50), h*0.85 - h*0.07*Math.sin(i*0.5)*Math.cos(i*0.17)); } k.stroke();
    });
    // Rechnerplatz: Sternkarte, geneigte Bedienfläche mit Farbfeldern, Hologramm, Sitz in der Form der Liege.
    const pult = box(-0.508, 0.025, 0.182, 0.072, 0.004, 0.130, dunkelglas); pult.rotation.z = 0.32;
    for (let r=0; r<3; r++) { for (let i=0; i<6; i++) { const f = box(-0.532+r*0.022, 0.0195+r*0.0073, 0.130+i*0.0205, 0.015, 0.0015, i%3 ? 0.014 : 0.017, [eis, probe[1], bernstein][(i+r*2)%3]); f.rotation.z = 0.32; } }
    schirm(-0.432, 0.142, 0.198, 0.160, 0.135, (k,b,h) => {
      k.fillStyle = "#03080e"; k.fillRect(0,0,b,h);
      const v = k.createRadialGradient(b*0.42,h*0.46,0,b*0.42,h*0.46,h*0.5); v.addColorStop(0,"rgba(120,90,220,.55)"); v.addColorStop(0.5,"rgba(40,90,190,.28)"); v.addColorStop(1,"rgba(0,0,0,0)"); k.fillStyle = v; k.fillRect(0,0,b,h);
      for (let i=0; i<70; i++) { k.fillStyle = i%7 ? "rgba(200,225,255,.8)" : "#ffd08a"; const g = i%7 ? 1.6 : 3; k.fillRect(b*(0.05+0.72*((i*0.618)%1)), h*(0.05+0.80*((i*0.377)%1)), g, g); }
      k.lineWidth = 2.5; [[0.10,0.05],[0.19,0.10],[0.28,0.15]].forEach(([x,y], i) => { k.strokeStyle = ["#7be4fa","#7f9fe0","#b9a2e6"][i]; k.beginPath(); k.ellipse(b*0.42,h*0.46,b*x,h*y*1.5,-0.25,0,7); k.stroke(); });
      k.fillStyle = "#ffe2a8"; k.beginPath(); k.arc(b*0.42,h*0.46,b*0.028,0,7); k.fill(); k.fillStyle = "#58d6f0"; k.beginPath(); k.arc(b*0.60,h*0.36,b*0.018,0,7); k.fill();
      k.strokeStyle = "#ff9a3c"; k.lineWidth = 3; k.beginPath(); k.moveTo(b*0.12,h*0.80); k.quadraticCurveTo(b*0.28,h*0.62,b*0.60,h*0.36); k.stroke(); k.strokeRect(b*0.565,h*0.31,b*0.07,h*0.10);
      for (let i=0; i<7; i++) { feldMalen(k,b,h,0.82,0.05+i*0.13,0.14,0.105,toene[(i*3)%4]); } feldMalen(k,b,h,0.04,0.91,0.50,0.045,"#7f9fe0"); feldMalen(k,b,h,0.56,0.91,0.22,0.045,"#e8965a");
    });
    walze(-0.478, 0.019, 0.266, 0.019, 0.006, graphit); walze(-0.478, 0.0225, 0.266, 0.015, 0.002, eis); kugel(-0.478, 0.060, 0.266, 0.020, klar, "Hologramm"); kugel(-0.478, 0.060, 0.266, 0.008, probe[2]);
    for (const n of [0.35, -0.6]) { mesh(new THREE.TorusGeometry(0.0235, 0.0009, 5, 30).rotateX(Math.PI/2+n), eis, "", -0.478, 0.060, 0.266); }
    laengs([[-0.606,-0.034],[-0.619,0.000],[-0.614,0.040],[-0.622,0.074],[-0.630,0.072],[-0.624,0.038],[-0.630,-0.002],[-0.615,-0.042]], 0.080, schale, 0.003, 0.190);
    laengs([[-0.6165,-0.022],[-0.6275,0.000],[-0.6225,0.038],[-0.6285,0.060],[-0.6335,0.058],[-0.6285,0.036],[-0.6345,-0.002],[-0.6245,-0.024]], 0.056, graphit, 0.002, 0.190);
    for (const s of [-1,1]) { box(-0.6305, 0.020, 0.190+s*0.033, 0.002, 0.056, 0.002, eis); }
    laengs([[-0.614,-0.040],[-0.570,-0.034],[-0.538,-0.040],[-0.550,-0.050],[-0.608,-0.052]], 0.080, polster, 0.003, 0.190);
    walze(-0.580, -0.076, 0.190, 0.009, 0.050, stahl); walze(-0.580, -0.101, 0.190, 0.034, 0.007, graphit); walze(-0.580, -0.0965, 0.190, 0.026, 0.002, eis);
    // Kiste wie im Hangarbild: dunkler Korpus mit schrägen Oberkanten, helle Rahmen an beiden Enden, warme Lichtlinie, Füße.
    function kiste(x, z, lang, b, h) {
      const u = -0.099, f = 0.024, quer = (m, r) => { const l = b/2-r, o = u+h-r; return new THREE.Shape([[z-l,u+r],[z+l,u+r],[z+l,o-f],[z+l-f,o],[z-l+f,o],[z-l,o-f]].map(p => new THREE.Vector2(...p))); };
      platte(quer(0, 0.004), x, lang, oliv, [], 0.003); platte(quer(0, 0), x-0.012, 0.030, rahmen, [], 0.004); platte(quer(0, 0), x-lang+0.036, 0.030, rahmen, [], 0.004);
      platte(quer(0, 0.018), x-lang+0.002, 0.007, oliv, [], 0.002); box(x-lang-0.007, u+h*0.52, z, 0.006, 0.010, b*0.36, dunkel); box(x-lang-0.007, u+h*0.76, z+b*0.24, 0.005, 0.008, 0.014, lichtWarm);
      box(x-lang/2, u+h-0.001, z, lang-0.09, 0.006, 0.010, lichtWarm);
      for (const s of [-1,1]) { for (const q of [0.03, lang-0.03]) { box(x-q, u-0.004, z+s*(b/2-0.018), 0.028, 0.012, 0.022, stahl); } }
    }
    kiste(-0.640, -0.222, 0.20, 0.135, 0.092); kiste(-0.640, 0.224, 0.20, 0.135, 0.092);
    for (const s of [-1,1]) {
      box(-0.66, 0.08, s*0.306, 0.52, 0.40, 0.012, innen);
      box(-0.908, 0.10, s*0.387, 0.01, 0.29, 0.08, dunkel);      // Schachtboden
      walze(-0.920, 0.185, s*0.387, 0.018, 0.06, signalRot); walze(-0.920, 0.055, s*0.387, 0.013, 0.13, plasma);
      for (const y of [0.225, 0.137, -0.022]) { walze(-0.920, y, s*0.387, 0.021, 0.012, stahl); }
    }
    // Heckklappe: eigenes Teil, dreht um die Scharniere an der Unterkante und wird zur Rampe.
    const klappe = new THREE.Group(); klappe.name = "Klappe"; klappe.position.set(-0.932, -0.105, 0); gruppe.add(klappe); ziel = klappe;
    bemalen(platte(flaeche(0, 0.188, 0.584, 0.366, 0.03), 0.013, 0.026, tuer, [[0, 0.285, 0.43, 0.085, 0.025], [0, 0.045, 0.16, 0.026, 0.010]], 0.007), "Tuerblatt", -0.105, (x, r) => {
      schatten(x, r(0, 0.18, 0.43, 0.085), 25, 18); schatten(x, r(0, 0.045, 0.42, 0.105), 18, 14); schatten(x, r(0, -0.06, 0.16, 0.026), 10, 10);
      for (const s of [-1,1]) { fuge(x, r(s*0.252, 0.083, 0.035, 0.30), 10); }
    });
    platte(flaeche(0, 0.15, 0.42, 0.105, 0.018), -0.010, 0.012, tuer, [], 0.006);      // erhabenes Feld mit der Kennung
    box(0.004, 0.285, 0, 0.006, 0.10, 0.45, glas); box(0.006, 0.045, 0, 0.006, 0.04, 0.18, dunkel); box(-0.004, 0.045, 0, 0.008, 0.008, 0.13, stahl);
    box(0.016, 0.188, 0, 0.006, 0.374, 0.598, naht);      // Dichtung bis an den Türrahmen
    for (let i=0; i<9; i++) { if (i < 6 || i > 7) { box(0.021, 0.035+i*0.038, 0, 0.008, 0.010, 0.46, stahl); } }      // Trittleisten der Rampe
    for (const s of [-1,1]) {
      box(0.021, 0.188, s*0.268, 0.008, 0.35, 0.014, warn);
    }
    for (const z of [-0.2,0,0.2]) { walze(0, 0, z, 0.014, 0.10, stahl).rotation.x = Math.PI/2; }
    if (zeichnen) {
      const c = document.createElement("canvas"), x = c.getContext("2d");
      c.width = 512; c.height = 128; x.font = "700 92px Bahnschrift, Arial"; x.textAlign = "center"; x.textBaseline = "middle";
      x.fillStyle = "#26333f"; x.fillText("OD-07", 256, 68);
      mesh(new THREE.PlaneGeometry(0.252,0.063).rotateY(-Math.PI/2), new THREE.MeshBasicMaterial({ map:new THREE.CanvasTexture(c),
        transparent:true, depthWrite:false }), "Schrift", -0.0235, 0.15, 0);
    }
    buendeln();
    // #513: Zweites Rampenstück, steckt geschlossen im Türblatt und fährt bis auf den Hallenboden aus.
    const auszug = new THREE.Group(); auszug.name = "Auszug"; klappe.add(auszug); ziel = auszug;
    box(0.010, 0.190, 0, 0.005, 0.340, 0.500, tuer);
    for (let i=0; i<9; i++) { box(0.0125, 0.048+i*0.034, 0, 0.004, 0.010, 0.42, stahl); }
    for (const s of [-1,1]) { box(0.0125, 0.190, s*0.240, 0.003, 0.336, 0.012, warn); }
    box(0.010, 0.359, 0, 0.007, 0.010, 0.500, stahl); buendeln(); ziel = gruppe;
    if (zeichnen) {      // Schatten unter der Rampe, liegt auf dem Hallenboden
      const c = document.createElement("canvas"), x = c.getContext("2d"), v = x.createRadialGradient(64,64,0,64,64,64); c.width = c.height = 128;
      v.addColorStop(0,"rgba(0,5,12,.85)"); v.addColorStop(0.6,"rgba(0,5,12,.5)"); v.addColorStop(1,"rgba(0,5,12,0)"); x.fillStyle = v; x.fillRect(0,0,128,128);
      mesh(new THREE.PlaneGeometry(1.0,0.86).rotateX(-Math.PI/2), new THREE.MeshBasicMaterial({ map:new THREE.CanvasTexture(c), transparent:true, depthWrite:false, toneMapped:false }), "Rampenschatten", -1.22, 0, 0).visible = false;
    }
    for (const s of [-1,1]) { mesh(new THREE.CylinderGeometry(0.007,0.007,1,10), stahl, "Stange", 0, 0, s*0.283); }
    klappeStellen(THREE, gruppe, 0);
    for (let i=0; i<8; i++) { box(-0.66+i*0.07, 0.391, 0, 0.035, 0.012, 0.44, stahl); }
    mesh(new THREE.CylinderGeometry(0.004,0.006,0.16,8), stahl, "", -0.05, 0.44, 0.2);
    mesh(new THREE.SphereGeometry(0.05,20,10,0,7,0,1.57), stahl, "", 0.02, 0.355, -0.18);
    for (const s of [-1,1]) {
      const w = a => s > 0 ? a : 1-a, z = s*DUESE_Z;
      fleck(rumpf, 0.86, 0.91, w(0.17), w(0.215), 0.006, warm);
      positionslicht(s);
      ring(-0.996, DUESE_Y, z, DUESE_R*0.68, DUESE_R*0.035, dunkel); ring(-0.996, DUESE_Y, z, DUESE_R*0.42, DUESE_R*0.035, dunkel);
      scheibe(-1.002, DUESE_Y, z, 0, DUESE_R*0.17, stahl);
      for (const q of [-1,1]) { box(-0.996, DUESE_Y, z, 0.010, DUESE_R*1.9, DUESE_R*0.05, dunkel).rotation.x = q*0.78; }
      for (let i=0; i<6; i++) { box(-0.62+i*0.05, 0.10, s*0.487, 0.028, 0.10, 0.006, naht); }      // Kühlrippen, keine Tür
      fleck(rumpf, -0.88, 0.62, w(0.262), w(0.274), 0.002, rot); fleck(rumpf, -0.88, 0.62, w(0.279), w(0.283), 0.002, rot);
    }
    if (zeichnen) {
      lackieren(lack, 1024, 11, "#d9dcdb", "#b4bec6", [0,0.09,0.24,0.40,0.545,0.70,0.85,1],
        [0,0.065,0.145,0.185,0.25,0.315,0.355,0.435,0.5,0.565,0.645,0.685,0.75,0.815,0.855,0.935,1]);
      lackieren(gondelLack, 512, 23, "#c3cad0", "#9aa6b0", [0,0.12,0.36,0.6,0.8,1], [0,0.11,0.17,0.33,0.39,0.5,0.61,0.67,0.83,0.89,1]);
    }
    buendeln();
    return gruppe;

    // Lack mit Platten, Fugen, Nieten und Einsatzspuren. #501: Helle Kanten ersetzen das Relief; es wurde auf dem Tablet zu dunklen Zacken.
    function lackieren(mat, n, saat, grund, zweit, quer, laengs) {
      let r; const wuerfel = () => { r = r * 16807 % 2147483647; return r / 2147483647; };
      {
        const c = document.createElement("canvas"), x = c.getContext("2d");
        c.width = c.height = n; r = saat;
        x.scale(n/2048, n/2048); x.fillStyle = grund; x.fillRect(0,0,2048,2048);
        for (let i=0; i<quer.length-1; i++) {
          for (let j=0; j<laengs.length-1; j++) {
            const teilen = wuerfel() < 0.45, mitte = quer[i]+(quer[i+1]-quer[i])*(0.35+0.3*wuerfel());
            for (const [a,b] of teilen ? [[quer[i],mitte],[mitte,quer[i+1]]] : [[quer[i],quer[i+1]]]) {
              const z = wuerfel(), l = a*2048, o = (1-laengs[j+1])*2048, w = (b-a)*2048, h = (laengs[j+1]-laengs[j])*2048;
              x.fillStyle = z > 0.86 ? zweit : (z > 0.5 ? "rgba(255,255,255," : "rgba(20,34,48,") + (0.1*Math.abs(z-0.5)).toFixed(3)+")"; x.fillRect(l,o,w,h);
              x.lineWidth = 4; x.strokeStyle = "rgba(255,255,255,.6)"; x.strokeRect(l+4,o+4,w-8,h-8); x.strokeStyle = "rgba(28,40,52,.7)"; x.strokeRect(l,o,w,h);
              x.fillStyle = "rgba(40,54,68,.4)";
              if (z > 0.35) { for (let k=0; k<=5; k++) { x.fillRect(l+10+(w-24)*k/5,o+9,5,5); x.fillRect(l+10+(w-24)*k/5,o+h-14,5,5); } }
              if (z < 0.2) { for (let k=0; k<5; k++) { x.fillRect(l+w*0.3,o+h*0.3+k*9,w*0.4,4); } }
            }
          }
        }
        for (let k=0; k<220; k++) {      // Schlieren nach hinten, dichter am Heck
          const l = Math.pow(wuerfel(),1.7)*2048, o = wuerfel()*2048, w = 30+wuerfel()*180, g = x.createLinearGradient(l,0,l-w,0);
          g.addColorStop(0,"rgba(52,44,38,"+(0.05+0.12*wuerfel()).toFixed(3)+")"); g.addColorStop(1,"rgba(52,44,38,0)");
          x.fillStyle = g; x.fillRect(l-w,o,w,2+wuerfel()*5);
        }
        const t = new THREE.CanvasTexture(c); t.anisotropy = 8;
        if (THREE.SRGBColorSpace) { t.colorSpace = THREE.SRGBColorSpace; }
        mat.color.set(0xffffff); mat.map = t;
      }
    }
    // Nur unbenannte Teile: pro Material ein Zeichenauftrag.
    function buendeln() {
      const pakete = new Map();
      for (const m of ziel.children) { if (!m.name) { pakete.set(m.material, (pakete.get(m.material) || []).concat(m)); } }
      for (const [mat, teile] of pakete) {
        const pos = [], nor = [], v = new THREE.Vector3(), nm = new THREE.Matrix3();
        for (const teil of teile) {
          teil.updateMatrix(); nm.getNormalMatrix(teil.matrix);
          const g = teil.geometry, folge = g.index ? g.index.array : Array.from({ length:g.attributes.position.count }, (_, i) => i);
          for (const i of folge) {
            v.fromBufferAttribute(g.attributes.position,i).applyMatrix4(teil.matrix); pos.push(v.x,v.y,v.z);
            v.fromBufferAttribute(g.attributes.normal,i).applyMatrix3(nm).normalize(); nor.push(v.x,v.y,v.z);
          }
          ziel.remove(teil); g.dispose();
        }
        const g = new THREE.BufferGeometry();
        g.setAttribute("position", new THREE.Float32BufferAttribute(pos,3)); g.setAttribute("normal", new THREE.Float32BufferAttribute(nor,3));
        mesh(g, mat, "Details");
      }
    }
  }
  // #513: Hallenboden in Modelleinheiten unter der Modellmitte, passend zu hangarPlatz. Zum Laden senkt sich das Shuttle ab.
  var HALLENBODEN = -0.458, SENKUNG = -0.09, AUSZUG = 0.29;
  // #492: auf = 0 geschlossen, 1 als Rampe unten. Die beiden Stangen halten die Klappe am Türrahmen.
  // #513: hoehe = Wippen des schwebenden Shuttles. Die Rampenkante bleibt auf dem Boden, nur der Winkel am Scharnier gleicht aus.
  function klappeStellen(THREE, modell, auf, hoehe) {
    var klappe = modell.getObjectByName("Klappe");
    if (!klappe) { return; }
    modell.position.y = SENKUNG * auf + (hoehe || 0);
    var vor = 0.364 + AUSZUG, unten = 0.0065, tief = HALLENBODEN - modell.position.y - klappe.position.y;      // Kante: vor in der Länge, unten in der Dicke
    klappe.rotation.z = (Math.atan2(unten, vor) + Math.acos(Math.max(-1, tief / Math.hypot(unten, vor)))) * Math.min(1, auf / 0.7);
    var raus = Math.max(0, Math.min(1, (auf - 0.45) / 0.55)), schatten = modell.getObjectByName("Rampenschatten");
    modell.getObjectByName("Auszug").position.y = AUSZUG * raus * raus * (3 - 2*raus);
    if (schatten) { schatten.visible = auf > 0.4; schatten.position.y = HALLENBODEN - modell.position.y + 0.002; schatten.material.opacity = Math.max(0, (auf - 0.4) / 0.6); }
    klappe.updateMatrix();
    liegeStellen(modell, Math.max(0, Math.min(1, (auf-0.35)/0.65)));
    modell.children.forEach(function (m) {
      if (m.name !== "Stange") { return; }
      var oben = new THREE.Vector3(-0.90, 0.20, m.position.z), weg = new THREE.Vector3(0.02, 0.23, m.position.z).applyMatrix4(klappe.matrix).sub(oben);
      m.scale.y = weg.length();
      m.position.copy(oben).addScaledVector(weg, 0.5);
      m.quaternion.setFromUnitVectors(new THREE.Vector3(0,1,0), weg.normalize());
    });
  }
  // #511: hoch = 0 flach, 1 aufgerichtet: Lehne hoch, Kopfstütze gegengeneigt, Beine tiefer, Säule ausgefahren, Scanbogen über dem Körper.
  function liegeStellen(modell, hoch) {
    var u = hoch*hoch*(3-2*hoch), liege = modell.getObjectByName("Liege");
    if (!liege) { return; }
    liege.position.y = -0.030 + 0.016*u;
    [["Lehne",0.92],["Kopfstuetze",-0.38],["Beinteil",0.42]].forEach(function (t) { modell.getObjectByName(t[0]).rotation.z = t[1]*u; });
    modell.getObjectByName("Scanbogen").position.x = -0.120 + 0.092*u;
  }
  var DUESE_Y = -0.185, DUESE_Z = 0.66, DUESE_R = 0.10;      // Düsenachsen beider Detailstufen

  function lichtSetzen(mat, ton) {
    mat.color.set("#10161c"); mat.emissive.set(ton || "#000000"); mat.emissiveIntensity = ton ? 1 : 0;
  }
  // Eigene Kamera für die Halle. Ruhende Ansichten nur einmal pro Seite rendern.
  var hangarModell = null;
  function duesenPositionen(kamera, breite) {
    return [-DUESE_Z, DUESE_Z].map(function(z) {
      var ndc = new THREE.Vector3(-1, DUESE_Y, z).project(kamera);
      return {x:ndc.x * breite * 0.525, y:-ndc.y * breite * 0.2953};
    });
  }
  // Leuchtflächen der Halle spiegeln sich im Lack. Einmal berechnet; ohne sie bleibt es bei den Strahlern.
  function hallenSpiegelung(renderer) {
    try {
      var halle = new THREE.Scene(); halle.background = new THREE.Color(0x2b2622);
      [[0,6,0,8,0.2,8,0xffe2bd,5],[6,2,4,0.3,5,5,0xa9d2ff,3.5],[-7,2,-3,0.3,4,6,0xffc58c,3],[0,-5,0,12,0.2,12,0x30241c,1]].forEach(function (f) {
        var m = new THREE.Mesh(new THREE.BoxGeometry(f[3],f[4],f[5]), new THREE.MeshBasicMaterial({color:new THREE.Color(f[6]).multiplyScalar(f[7])}));
        m.position.set(f[0],f[1],f[2]); halle.add(m);
      });
      return new THREE.PMREMGenerator(renderer).fromScene(halle,0.03).texture;
    } catch (e) { return null; }
  }
  function hangarHolen() {
    if (!szene3d || hangarModell === false) { return null; }
    if (!hangarModell) {
      var renderer;
      try {
        renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
      } catch (e) { hangarModell = false; return null; }
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 0.62;
      renderer.setSize(1024, 576, false);
      var halle = new THREE.Scene(), kamera = new THREE.OrthographicCamera(-1.05,1.05,0.591,-0.591,0.1,20);
      halle.add(shuttleModell(THREE,true));
      halle.environment = hallenSpiegelung(renderer);
      halle.add(new THREE.HemisphereLight(0xdfeeff,0x3a2c22,0.5));
      function strahler(f, staerke, x, y, z) {
        var l = new THREE.DirectionalLight(f,staerke);
        l.position.set(x,y,z); halle.add(l);
      }
      strahler(0xffe6c8,2.4,-3,5,-2);
      strahler(0xb9dcff,1.6,4,3,3);
      strahler(0xffb07a,0.7,-4,0.5,3);
      hangarModell = {renderer:renderer, halle:halle, kamera:kamera, park:{}, lichter:new Set(), ton:null};
      halle.traverse(function (m) { if (m.material && m.material.name === "Licht") { hangarModell.lichter.add(m.material); } });
    }
    return hangarModell;
  }
  function hangarLicht(h, ton) {
    ton = ton || "";
    if (h.ton !== ton) { h.ton = ton; h.lichter.forEach(function (m) { lichtSetzen(m, ton); }); }
  }
  // Schubglut: heller Kern, außen die Programmfarbe. Ohne Programm ein neutrales Weißblau.
  function glut(x, y, r, ton) {
    var licht = cx.createRadialGradient(x,y,0,x,y,r), f = ton || "#9fc4d8";
    licht.addColorStop(0,"#f4ffff"); licht.addColorStop(0.35,f); licht.addColorStop(1,/^#[0-9a-f]{6}$/i.test(f) ? f + "00" : "rgba(0,0,0,0)");
    return licht;
  }
  // #370: Das Shuttle in beliebiger Lage. sicht = Drehung des Modells, wie der Betrachter es sieht.
  var LAGE_ZOOM = 0.5;
  function lageAnsicht(sicht, ton) {
    var h = hangarHolen();
    if (!h) { return null; }
    hangarLicht(h, ton);
    h.kamera.quaternion.copy(sicht).invert();
    h.kamera.position.set(0,0,5).applyQuaternion(h.kamera.quaternion);
    h.kamera.zoom = LAGE_ZOOM; h.kamera.updateProjectionMatrix();
    h.renderer.render(h.halle,h.kamera);
    return h.renderer.domElement;
  }
  // einheit = Bildpunkte je Modelleinheit; so passen großes und kleines Modell genau aufeinander.
  function lageMalen(x, y, einheit, sicht, schub, ton) {
    var bild = lageAnsicht(sicht, ton);
    if (!bild) { return; }
    var weite = einheit * 2.1 / LAGE_ZOOM, hoch = weite * 0.5625, h = hangarModell;
    cx.drawImage(bild, x - weite/2, y - hoch/2, weite, hoch);
    if (!(schub > 0)) { return; }
    cx.save(); cx.globalAlpha *= schub;
    [-DUESE_Z,DUESE_Z].forEach(function (z) {
      var n = new THREE.Vector3(-1,DUESE_Y,z).project(h.kamera), r = einheit * 0.26;
      var xD = x + n.x * weite/2, yD = y - n.y * hoch/2;
      cx.fillStyle = glut(xD,yD,r,ton); cx.fillRect(xD-r,yD-r,2*r,2*r);
    });
    cx.restore();
  }
  function hangarAnsicht(vorne, distanz, ton) {
    var h = hangarHolen(), index = (vorne ? "v" : "h") + (ton || "");
    if (!h) { return null; }
    hangarLicht(h, ton);
    if (distanz === 0 && h.park[index]) { return h.park[index]; }
    h.kamera.position.set(vorne ? 5 : -5, 0.75 + 0.45*distanz, (vorne ? -1 : 1)*(0.55 + 1.8*distanz));
    h.kamera.lookAt(0,0,0);
    // Bei schräger Sicht bleiben auch die äußeren Gondeln im Bild.
    h.kamera.zoom = 0.895 - 0.13 * distanz;
    h.kamera.updateProjectionMatrix();
    h.renderer.render(h.halle,h.kamera);
    if (distanz !== 0) { return h.renderer.domElement; }
    var bild = document.createElement("canvas");
    bild.width=1024; bild.height=576;
    bild.getContext("2d").drawImage(h.renderer.domElement,0,0);
    h.park[index]=bild;
    return bild;
  }
  function shuttleHeck(x, y, breite, nah, schub, neigung) {
    shuttleRumpf(x,y,breite,nah,schub,neigung,false);
  }
  function shuttleRumpf(x, y, breite, nah, schub, neigung, vorne, ton) {
    cx.save();
    cx.translate(x, y); cx.rotate(neigung);
    var ansicht = hangarAnsicht(vorne, 1 - nah, ton);
    if (ansicht) {
      cx.drawImage(ansicht,-breite*0.525,-breite*0.2953,breite*1.05,breite*0.5906);
      if (!vorne && schub > 0) {
        cx.globalAlpha *= schub;
        duesenPositionen(hangarModell.kamera, breite).forEach(function (punkt) {
          var xD = punkt.x, yD = punkt.y;
          cx.fillStyle=glut(xD,yD,breite*0.14,ton); cx.fillRect(xD-breite*0.15,yD-breite*0.15,breite*0.3,breite*0.3);
        });
      }
      cx.restore(); return;
    }
    cx.scale(breite / 144, breite / 144);
    function metall(y1, y2, farben) {
      var g = cx.createLinearGradient(0, y1, 0, y2);
      farben.forEach(function (f, i) { g.addColorStop(i / (farben.length - 1), f); });
      return g;
    }
    function flaeche(p, f, rand) {
      cx.beginPath(); cx.moveTo(p[0], p[1]);
      for (var j = 2; j < p.length; j += 2) { cx.lineTo(p[j], p[j+1]); }
      cx.closePath(); cx.fillStyle = f; cx.fill();
      if (rand) { cx.strokeStyle = rand; cx.lineWidth = 0.8; cx.stroke(); }
    }
    function rund(x, y, w, h, r, f) {
      cx.fillStyle = f; cx.beginPath(); cx.roundRect(x, y, w, h, r); cx.fill();
    }
    var weiss = metall(-22, 16, ["#64849c","#f4fbff","#92abba","#52677c","#19283b"]);
    var silber = metall(-10, 12, ["#ffffff","#b4c9d6","#516579","#182736"]);
    var dunkel = "#0a192a";
    [-1, 1].forEach(function (seite) {
      cx.save(); cx.scale(seite, 1);
      flaeche([15,1, 37,2, 55,-13, 61,-7, 44,12, 21,14], silber, dunkel);
      flaeche([30,5, 39,5, 54,-7, 41,9, 29,10], "#344958");
      // Zurückgesetzte Gondel mit keramischer Verkleidung und gekühltem Auslass.
      flaeche([39,-11, 45,-19, 61,-22, 69,-14, 71,-4, 66,3, 43,3], weiss, dunkel);
      rund(39,-14,33,18,8,silber); rund(40,-12,31,15,7,dunkel);
      if (vorne) {
        rund(41,-11,29,13,6,metall(-11,2,["#f0ffff","#65bada","#153b54","#081625"]));
        rund(43,-8,25,2,1,"#a3faff");
        rund(63,-16,3,2,1,seite<0?"#62ffcb":"#ff6746");
        cx.restore(); return;
      }
      rund(42,-10,27,11,5,"#11689c");
      cx.shadowColor = "#1cbfff"; cx.shadowBlur = 7 + schub * 10;
      rund(43,-9,25,9,4,"#3ddaff"); rund(44,-7,23,5,2,"#eaffff");
      cx.shadowBlur = 0;
      if (nah > 0) {
        cx.save(); cx.globalAlpha *= nah;
        for(var i=0;i<6;i++) { rund(46+i*3.6,-9,0.65,9,0.3,"#1d87b5"); }
        rund(49,-17,13,1,0.5,"#4f6176");
        rund(65,-15,3,1.8,0.8,seite<0?"#ff6746":"#62ffcb");
        cx.restore();
      }
      cx.restore();
    });
    flaeche([-35,5,-29,-12,-15,-23,15,-23,29,-12,35,5,25,16,-25,16],weiss,dunkel);
    if (vorne) {
      flaeche([-31,1,-17,-20,17,-20,31,1,19,6,-19,6],dunkel,"#142639");
      var glas = metall(-18,3,["#467697","#162f49","#061728","#23779c"]);
      [-1,1].forEach(function(seite) {
        cx.save(); cx.scale(seite,1);
        flaeche([1,-18,16,-18,27,0,1,3],glas,"#649db5");
        flaeche([4,-17,12,-17,20,0,16,0],"rgba(190,237,255,.15)");
        flaeche([0,5,31,0,24,15,0,18],silber,dunkel);
        rund(21,5,6,2,1,"#edffff"); rund(10,12,10,1,0.5,"#22435e");
        cx.restore();
      });
      rund(-7,7,14,4,2,dunkel); rund(-5,8,10,1,0.5,"#7bdcff");
      cx.restore(); return;
    }
    flaeche([-23,-14,-13,-21,13,-21,23,-14], "#1d3148");
    rund(-12,-19,24,2,1,"#86deff");
    flaeche([-32,4,-25,-10,25,-10,32,4,23,17,-23,17],silber,"#142639");
    rund(-20,-12,40,28,5,dunkel);
    rund(-18,-10,36,24,3,metall(-10,13,["#899daa","#435768","#293748"]));
    cx.save(); cx.translate(0,2); heckDetails(cx, nah); cx.restore();
    [-1,1].forEach(function (seite) {
      cx.save(); cx.scale(seite,1);
      rund(22,-5,6,14,2,dunkel);
      rund(23,-4,4,11,1,"#74eaff");
      rund(21,10,5,1.5,0.6,"#ffab40");
      cx.restore();
    });
    // Lichtkegel der beiden Impulstriebwerke, ohne Kufen oder Fahrwerk.
    if (schub > 0) {
      cx.globalCompositeOperation = "lighter";
      [-55,55].forEach(function (a) {
        var g = cx.createRadialGradient(a,-5,0,a,-5,24);
        g.addColorStop(0,"rgba(145,245,255," + schub + ")");
        g.addColorStop(1,"rgba(0,90,255,0)");
        cx.fillStyle=g; cx.fillRect(a-24,-29,48,48);
      });
    }
    cx.restore();
  }

  function startRuhe() {
    return bewegungFaktor() === 0 || (typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches);
  }

  // #491: Das Hangarbild (16:9) füllt die Breite, oben bündig. Seine Schienen laufen in der Mitte auf 37,9 % der Höhe zusammen.
  function hallenBild() {
    var breit = Math.max(cv.width, cv.height * 16 / 9);
    return {x: (cv.width - breit) / 2, b: breit, h: breit * 9 / 16};
  }
  function hangarPlatz(b, dpr, rechts) {
    var bild = hallenBild(), breite = Math.min(cv.width * 0.335, bild.b * 0.22);
    var rand = breite * 0.8;
    var boden = bild.h * 0.56;      // #491: steht auf dem Boden des Hangarbilds, auf jedem Bildformat an derselben Stelle
    return {x: rechts ? cv.width - rand : rand, y: boden - breite * 0.205, boden: boden, breite: breite};
  }
  function hangarSchatten(x, boden, breite, a) {
      cx.save(); cx.globalAlpha = a; cx.translate(x,boden); cx.scale(1,0.19);
      var g = cx.createRadialGradient(0,0,0,0,0,breite*0.52);
      g.addColorStop(0,"rgba(0,6,14,.92)"); g.addColorStop(0.65,"rgba(0,6,14,.58)"); g.addColorStop(1,"rgba(0,6,14,0)");
      cx.fillStyle=g; cx.fillRect(-breite,-breite,2*breite,2*breite);
      cx.restore();
    }
  function orbitUebergang(b, s, fort, dpr) {
      var ziel = bahnPunkt(b,s,fort);
      if (szene3d) {
        var kurve = szene3dBahnKurve(s.bahn, Math.round(b.w/dpr) / Math.max(1,Math.round(b.h/dpr)));
        var ndc = szene3dWeltPunkt(kurve, s, (fort - FELD_AUS)/(FELD_EIN - FELD_AUS), 0).project(szene3d.kamera);
        ziel.x = b.x + (ndc.x + 1) * b.w / 2;
        ziel.y = b.y + (1 - ndc.y) * b.h / 2;
      }
      return ziel;
  }
  // Wo, wie groß und in welcher Lage das kleine Modell im Orbit erscheint.
  function orbitAnschluss(b, s, fort, dpr) {
    var kamera = szene3d.kamera, t = (fort - FELD_AUS)/(FELD_EIN - FELD_AUS);
    var kurve = szene3dBahnKurve(s.bahn || 0, Math.round(b.w/dpr) / Math.max(1,Math.round(b.h/dpr)));
    var ort = szene3dWeltPunkt(kurve, s, t, 0), richtung = kurve.getTangent(t).normalize();
    function bild(p) { var n = p.clone().project(kamera); return {x: b.x + (n.x + 1) * b.w/2, y: b.y + (1 - n.y) * b.h/2}; }
    var ziel = bild(ort), davor = bild(ort.clone().addScaledVector(richtung, -0.1)), lang = Math.hypot(ziel.x-davor.x, ziel.y-davor.y) || 1;
    var blick = new THREE.PerspectiveCamera();
    blick.position.copy(kamera.position); blick.lookAt(ort);
    return {x: ziel.x, y: ziel.y, richtung: richtung, kurs: {x: (ziel.x-davor.x)/lang, y: (ziel.y-davor.y)/lang},
            einheit: MODELL_KLEIN * b.h / (2 * Math.tan(kamera.fov * Math.PI/360) * (kamera.position.z - ort.z)),
            sicht: blick.quaternion.clone().invert().multiply(orbitLage(orbitKurs(richtung), Math.asin(Math.max(-1, Math.min(1, richtung.y))), 0))};
  }
  // #491: Große Shuttles stehen und fliegen im Raum des Hangarbilds. Der Betrachter ist im Ursprung und schaut nach -z zum Fenster,
  // die Plätze liegen eine Einheit vor ihm. Der Bug zeigt immer entlang der Bahn, deshalb driftet nichts zur Seite.
  function raumMitte() { var bild = hallenBild(); return {x: bild.x + bild.b / 2, y: bild.h * 0.379, f: bild.b * 0.65}; }
  function raumOrt(x, y, tiefe) {
    var m = raumMitte();
    return new THREE.Vector3((x - m.x) / m.f * tiefe, -(y - m.y) / m.f * tiefe, -tiefe);
  }
  function raumBlick(ort) {
    var blick = new THREE.PerspectiveCamera();
    blick.lookAt(ort);
    return blick.quaternion;
  }
  function raumBild(platz, ort, richtung, rolle) {      // rolle: 1 wie im Orbit zur Seite geneigt, 0 waagerecht
    var m = raumMitte(), tiefe = -ort.z, r = richtung.clone().normalize(), nick = Math.asin(Math.max(-1, Math.min(1, r.y)));
    return {x: m.x + ort.x / tiefe * m.f, y: m.y - ort.y / tiefe * m.f, einheit: platz.breite * PARK_EINHEIT / tiefe, tiefe: tiefe,
            boden: m.y + (platz.boden - m.y) / tiefe, ort: ort,
            lage: orbitLage(orbitKurs(r), nick, -1.05 * Math.cos(orbitKurs(r)) * (1 - rolle))};
  }
  function raumAnschluss(platz, anschluss) {
    var weit = platz.breite * PARK_EINHEIT / anschluss.einheit, ort = raumOrt(anschluss.x, anschluss.y, weit);
    return {weit: weit, ort: ort, lage: raumBlick(ort).clone().multiply(anschluss.sicht)};
  }
  // Kamera mit dem Fluchtpunkt des Hangarbilds, nur auf den Ausschnitt um das Shuttle gerichtet. Gerechnet wird in Modelleinheiten.
  function raumKamera(flug) {
    var m = raumMitte(), einheit = flug.einheit * flug.tiefe / m.f, fern = flug.tiefe / einheit, um = flug.lage.clone().invert();
    var halb = 1.5 * m.f / Math.max(0.5, fern - 1.3), k = raumKamera.k || (raumKamera.k = new THREE.PerspectiveCamera());
    var x0 = Math.max(0, flug.x - halb), x1 = Math.min(cv.width, flug.x + halb);
    var y0 = Math.max(0, flug.y - halb * 0.8), y1 = Math.min(cv.height, flug.y + halb * 0.8);
    if (x1 - x0 < 1 || y1 - y0 < 1) { return null; }
    var nah = Math.max(0.05, fern - 2.5), z = nah / m.f;
    k.position.copy(flug.ort).multiplyScalar(-1 / einheit).applyQuaternion(um);
    k.quaternion.copy(um);
    k.projectionMatrix.makePerspective((x0 - m.x) * z, (x1 - m.x) * z, (m.y - y0) * z, (m.y - y1) * z, nah, fern + 3);
    k.projectionMatrixInverse.copy(k.projectionMatrix).invert();
    k.updateMatrixWorld();
    return {kamera: k, x: x0, y: y0, b: x1 - x0, h: y1 - y0};
  }
  // merken: ein stehendes Shuttle wird nur einmal gerechnet.
  function raumMalen(flug, versatz, schub, ton, merken, klappe, hoehe) {
    var h = hangarHolen(), a = raumKamera(flug);
    if (!h || !a) { return; }
    var index = merken ? merken + (ton || "") : "", passt = [flug.x, flug.y, flug.einheit, cv.width, cv.height].join(), bild = index && h.park[index];
    if (!bild || bild.passt !== passt) {
      hangarLicht(h, ton);
      if (klappe) { klappeStellen(THREE, h.halle.children[0], klappe, hoehe); }
      h.renderer.render(h.halle, a.kamera);
      if (klappe) { klappeStellen(THREE, h.halle.children[0], 0); }      // jede andere Ansicht zeigt sie geschlossen
      bild = h.renderer.domElement;
      if (index) {
        bild = document.createElement("canvas"); bild.width = 1024; bild.height = 576; bild.passt = passt;
        bild.getContext("2d").drawImage(h.renderer.domElement, 0, 0);
        h.park[index] = bild;
      }
    }
    cx.drawImage(bild, a.x, a.y + versatz, a.b, a.h);
    if (!(schub > 0)) { return; }
    cx.save(); cx.globalAlpha *= schub;
    [-DUESE_Z,DUESE_Z].forEach(function (z) {
      var n = new THREE.Vector3(-1,DUESE_Y,z).project(a.kamera), r = flug.einheit * 0.26;
      var xD = a.x + (n.x + 1) * a.b / 2, yD = a.y + versatz + (1 - n.y) * a.h / 2;
      if (Math.abs(n.z) > 1) { return; }
      cx.fillStyle = glut(xD,yD,r,ton); cx.fillRect(xD-r,yD-r,2*r,2*r);
    });
    cx.restore();
  }
  function parkFlug(platz) { return raumBild(platz, raumOrt(platz.x, platz.y, 1), new THREE.Vector3(0,0,-1), 0); }
  // Geradeaus zum Fenster hinaus, dann in einer Kurve genau auf Ort, Größe und Lage des kleinen Modells. t: 0 bis 1.
  function startFlug(platz, anschluss, t) {
    var ziel = raumAnschluss(platz, anschluss), von = raumOrt(platz.x, platz.y, 1);
    var quer = anschluss.richtung.clone(); quer.z = Math.min(0, quer.z);      // kommt am Ende nicht noch einmal auf uns zu
    var hinaus = von.clone().add(new THREE.Vector3(0, 0, -0.3 * ziel.weit));
    var bahn = new THREE.CubicBezierCurve3(von, hinaus, ziel.ort.clone().addScaledVector(quer, -0.12 * ziel.weit), ziel.ort);
    if (t <= 0) { return parkFlug(platz); }
    var u = Math.min(1, t * t * (2.2 - 1.2 * t)), f = raumBild(platz, bahn.getPoint(u), bahn.getTangent(u), weich((t - 0.3) / 0.7));
    f.lage.slerp(ziel.lage, weich((t - 0.5) / 0.5));
    return f;
  }
  // Vom Ende der Umlaufbahn in einer Kurve herein, das letzte Stück geradeaus auf uns zu; der Abflug geht genauso weiter,
  // rechts an uns vorbei nach hinten. t: Anflug 0 bis 1, abfahrt: 0 bis 1.
  // #546: Ein Warteplatz liegt links und etwas tiefer im Hangar, damit Landeplatz und Startplatz frei bleiben.
  function warteVersatz(b, dpr, park, seite) {
    var links = hangarPlatz(b,dpr,false), raum = (park.x - links.x) / park.breite - 0.95;
    WARTEPLAETZE = raum >= 1.3 ? 2 : 1;      // im Hochformat ist nur Platz für eins
    var schritt = Math.max(0.6, Math.min(0.98, raum / WARTEPLAETZE));
    return {x: schritt * park.breite * seite, tiefe: 1 + 0.25 * Math.min(1, seite)};
  }
  function landeFlug(platz, anschluss, t, abfahrt, warte) {
    var vorn = new THREE.Vector3(0,0,1), ziel = raumOrt(platz.x, platz.y, 1);
    if (abfahrt > 0) { return raumBild(platz, ziel.addScaledVector(vorn, 0.9 * abfahrt * abfahrt), vorn, 0); }
    var start = raumAnschluss(platz, anschluss);
    var bahn = new THREE.CubicBezierCurve3(start.ort, start.ort.clone().addScaledVector(anschluss.richtung, start.weit * 0.12),
                                           ziel.clone().addScaledVector(vorn, -2.2), ziel);
    var u = 1 - Math.pow(1 - Math.max(0, Math.min(1, t)), 2.4), ort = bahn.getPoint(u);
    if (warte && warte.x > 0) { ort.add(raumOrt(platz.x - warte.x, platz.y, warte.tiefe)).sub(ziel); }
    var f = raumBild(platz, ort, bahn.getTangent(u), 1 - weich(t / 0.45));
    f.lage = start.lage.slerp(f.lage, weich(t / 0.12));
    return f;
  }
  // #435: Hinter dem Betrachter liegt der Parkplatz. Von dort fliegt das nächste Shuttle links an uns vorbei geradeaus nach vorn
  // auf den Startplatz; deshalb ist es am Anfang größer und außerhalb des Bildes.
  function andockFlug(platz, t) {
    var a = 1 - Math.pow(1 - Math.max(0, Math.min(1, t)), 2), ort = raumOrt(platz.x, platz.y, 1);
    ort.z = -0.1 - 0.9 * a;
    var f = raumBild(platz, ort, new THREE.Vector3(0,0,-1), 0);
    f.anteil = a;
    return f;
  }
  // #492: Nach dem Andocken geht die Klappe auf, vor dem Abflug wieder zu.
  function klappeAuf(jetzt) {
    var auf = weich((jetzt - parkSeit - (parkSeit ? ANDOCK_DAUER : 0)) / KLAPPE_DAUER);
    shuttles.forEach(function (s) { if (s.startZeit != null) { auf = Math.min(auf, weich((s.startZeit - jetzt) / KLAPPE_DAUER)); } });
    return auf;
  }
  function klappeBewegt(jetzt) { return parkSeit > 0 && jetzt - parkSeit < ANDOCK_DAUER + KLAPPE_DAUER; }
  function dockt(jetzt) { return parkSeit > 0 && jetzt - parkSeit < ANDOCK_DAUER; }
  function ladeshuttleZeichnen(b, dpr, jetzt) {
    if (!hangarHolen()) { ladeshuttleFlach(b, dpr, jetzt); return; }
    var platz = hangarPlatz(b,dpr,false), belegt = false, ruhe = startRuhe();
    shuttles.forEach(function (s) {
      if (s.abflug != null && s.abflug > 0) {
        belegt = true; parkSeit = jetzt;
        var f = startFlug(platz, orbitAnschluss(b,s,0.22,dpr), s.abflug);
        hangarSchatten(platz.x,platz.boden,platz.breite,1 - weich(s.abflug * 3));
        raumMalen(f, 0, Math.min(0.85, s.abflug * 5), lichtFarbe(s));
        s.px = f.x; s.py = f.y;
      } else if (s.ankunft && jetzt - s.ankunft < 300 && s.fort > FELD_AUS && s.fort < FELD_EIN) {
        // Kurz nachblenden: Licht und Farbe des großen Modells gehen weich in das kleine über.
        var an = orbitAnschluss(b,s,s.fort,dpr);
        cx.save(); cx.globalAlpha = 1 - (jetzt - s.ankunft) / 300;
        lageMalen(s.px, s.py, an.einheit, an.sicht, 0.85, lichtFarbe(s));
        cx.restore();
      }
    });
    if (belegt) { return; }
    if (!ruhe && dockt(jetzt)) {
      var d = andockFlug(platz, (jetzt - parkSeit) / ANDOCK_DAUER);
      hangarSchatten(d.x,d.boden,platz.breite / d.tiefe,d.anteil);
      raumMalen(d, 0, 0.35 * (1 - d.anteil));
      return;
    }
    hangarSchatten(platz.x,platz.boden,platz.breite,1);
    // #513: Wippen in neun Stufen. Jede wird einmal gerechnet und gemerkt, ein Schritt ist etwa ein halber Bildpunkt.
    var auf = klappeAuf(jetzt), stufe = ruhe ? 0 : Math.round(4 * Math.sin(jetzt/900) * Math.max(0, Math.min(1, (jetzt - parkSeit - ANDOCK_DAUER - KLAPPE_DAUER) / 1500)));
    raumMalen(parkFlug(platz), 0, 0, "", auf === 1 ? "offen" + stufe : auf === 0 ? "start" : "", auf, 0.004 * stufe * auf);
  }
  // Ersatz ohne WebGL: gezeichnetes Heck mit Überblendung.
  function ladeshuttleFlach(b, dpr, jetzt) {
    var k = b.dock || rechteck("konsole");
    var {x,y,boden,breite} = hangarPlatz(b,dpr,false);
    var ruhe = startRuhe(), belegt = false;
    function schatten(a) { hangarSchatten(x,boden,breite,a); }
    shuttles.forEach(function (s) {
      if (s.abflug == null) { return; }
      var t = s.abflug;
      if (t <= 0) { return; }
      belegt = true;
      var ziel = orbitUebergang(b,s,0.22,dpr);
      var weg = weich((t - 0.38) / 0.62), distanz = weich((t - 0.12) / 0.88);
      var ende = Math.min(breite * 0.45, (szene3d ? 36 : 63) * dpr);
      var groesse = breite / (1 + (breite / ende - 1) * distanz);
      var frei = Math.min(y, k.y - breite * 0.29);
      var px = x + (ziel.x - x) * weg;
      var py = y + (frei - y) * weich(t / 0.42) + (ziel.y - frei) * weg;
      parkSeit = jetzt;
      schatten(1 - weich(t * 3));
      cx.save(); cx.globalAlpha = 1 - s.orbitAnteil;
      shuttleHeck(px,py,groesse,1-weich(t*1.6),Math.sin(Math.PI*t),0.16*Math.sin(Math.PI*weg));
      cx.restore();
      s.px = px; s.py = py;
    });
    if (!belegt) {
      cx.save();
      if (parkSeit && !ruhe) { cx.globalAlpha = weich((jetzt - parkSeit) / 600); }
      schatten(cx.globalAlpha);
      shuttleHeck(x,y+(ruhe ? 0 : 1.4*dpr*Math.sin(jetzt/820)),breite,1,0,0);
      cx.restore();
    }
  }

  function shuttlesBauen() {
    var neu = [], jeProjekt = {}, namen = {}, aktuell = new Set();
    var fluege = ((board && board.worktrees) || []).slice();
    fluege.forEach(function (w) { namen[flugKennung(w)] = true; });
    // Bei zeitgleichem Aufräumen den laufenden Anflug bis zum Kranende erhalten.
    shuttles.forEach(function (alt) {
      if (namen[flugKennung(alt)] || kranFertig[flugKennung(alt)]) { return; }
      if (zustandVon(alt) === "gelandet" || prVon(alt)) {
        if (alt.worktreeVorhanden) { alt.ohneBaum = performance.now(); }      // #424: gerade aufgeräumt, der Merge wird gleich gemeldet
        delete alt.vermisst; fluege.push(alt); return;
      }
      if (alt.zustand === "gelandet") { return; }
      alt.vermisst = alt.vermisst || performance.now();
      if (performance.now() - alt.vermisst < WARTE_AUF_MERGE) { fluege.push(alt); }
    });
    var landung = ((board && board.gelandet) || []).length ? naechsteLandung(fluege) : null;
    if (landung) {
      var flug = { name: "landung-" + landung.nummer, branch: landung.branch, projekt: landung.projekt, landung: landung.nummer };
      delete kranFertig[flugKennung(flug)];      // Verdeckt gelaufen: noch einmal von vorn
      shuttles = shuttles.filter(function (sh) { return flugKennung(sh) !== flugKennung(flug); });
      fluege.push(flug);
    }
    fluege = fluege.concat(externeFluege(fluege));      // #369: auch ohne Arbeitsordner auf diesem PC
    var vorhanden = new Set(fluege.map(flugKennung));
    Object.keys(kranFertig).forEach(function (k) { if (!vorhanden.has(k)) { delete kranFertig[k]; } });
    fluege = fluegeWaehlen(fluege);
    fluege.forEach(function (w) {
      if (!w.branch || w.branch === "main" || w.branch === "detached" || kranFertig[flugKennung(w)]) { return; }
      var pr = (!w.landung && prVon(w)) || ((board && board.gelandet) || []).find(function (eintrag) {
        return w.landung ? eintrag.nummer === w.landung : eintrag.branch === w.branch;
      });
      if (!w.vermisst) {                             // Wartet auf die Merge-Meldung: war schon belegt.
        if (!pr && !angefangen(w)) { return; }      // #369: Alles Angefangene fliegt, sonst nichts.
      }
      aktuell.add(flugKennung(w));
      if (!sichtbar(w.projekt)) { return; }
      var z = zustandVon(w), n = jeProjekt[w.projekt] = (jeProjekt[w.projekt] || 0) + 1;
      var taet = taetigkeitVon(w.projekt, w.name);
      // #194: nur eine belegte Aktivitaet faerbt das Shuttle. Ohne Beleg bleibt es neutral,
      // statt die Projektrolle (z. B. Claude) zu behaupten.
      var aktiverHarness = (taet && harnessSchluessel(taet.harness)) || "";
      neu.push({
        commits: w.commits, git: w.landung ? "" : gitStand(w), vermisst: w.vermisst, ohneBaum: w.ohneBaum, landung: w.landung,
        ungesichert: w.ungesichert, ungepusht: w.ungepusht, eigene: w.eigene, git_zeit: w.git_zeit,
        worktreeVorhanden: !!namen[flugKennung(w)],
        kennung: (namen[flugKennung(w)] ? "w" + w.name : "l" + w.name + "-" + w.branch).replace(/"/g, ""), name: w.name, branch: w.branch || "detached", projekt: w.projekt || "",
        harness: aktiverHarness, zustand: z, ci: pr ? pr.ci : "", pr: pr || null, taetig: taet,
        ziel: z === "gelandet" ? 1 : w.vermisst ? w.ziel : z !== "schild" ? 0.25 + ((hash(w.name) + (n - 1) * 0.37) % 1) * 0.5 :
              pr && landePlatz(pr.nummer) ? Math.max(0.8, 0.87 - (landePlatz(pr.nummer).platz - 1) * 0.025) :
              pr && pr.ci === "gruen" ? 0.86 : 0.8,
        bahn: (hash(w.projekt || w.name) + (n - 1) * 0.09) % 1, phase: hash(w.name + "p") * 6.28,
        state: "", stateSeit: 0, orbit: null
      });
    });
    var vorher = new Map(shuttles.map(function (sh) { return [flugKennung(sh), sh]; }));
    neu.forEach(function (n) {
      var flug = flugKennung(n), alt = vorher.get(flug);
      var anflug = !alt && n.zustand === "gelandet" && n.pr && landungOffen(n.pr);
      n.fort = alt ? alt.fort : anflug ? 0.3 : n.ziel;
      if (n.pr && n.zustand === "gelandet" && (alt ? alt.zustand !== "gelandet" : anflug)) { tickerZeigen("Landung: #" + n.pr.nummer + " " + n.pr.titel); }
      if (alt && n.zustand === "schild" && alt.pr && n.pr && alt.pr.nummer === n.pr.nummer) {
        n.freigabeCommit = alt.freigabeCommit;
        n.warteAufAbruf = alt.warteAufAbruf;
        n.freigabeGrund = alt.freigabeGrund;
        n.rueckkehr = alt.rueckkehr;
      }
      if (alt) { n.startZeit = alt.startZeit; }
      else if (!ersterBau && !bekannt.has(flug) && n.zustand !== "gelandet" && !startRuhe()) {
        n.startZeit = Math.max(performance.now() + KLAPPE_DAUER, startFrei);      // erst die Klappe zu
        startFrei = n.startZeit + START_DAUER + ANDOCK_DAUER;
        n.fort = 0;
      }
      if (alt) { n.state = alt.state; n.stateSeit = alt.stateSeit; n.orbit = alt.orbit; }
      if (!n.orbit) {
        n.orbit = orbitNeu(n.bahn, n.fort, flug);
        if (n.zustand === "orbit" && n.orbit.wunsch !== undefined && n.startZeit == null) { n.fort = n.orbit.wunsch; }
      }
      // #342: Der angeklickte Platz gilt auch nach dem Neuladen des Boards, bis ein Pull Request den Anflug uebernimmt.
      if ((n.zustand === "orbit" || n.zustand === "schild" && n.orbit.wartePlatz) && n.orbit.wunsch !== undefined) { n.ziel = n.orbit.wunsch; }
    });
    bekannt = aktuell;
    shuttles = neu;
    hangarZeigen();
    ersterBau = false;
  }
  // #424: Pro Projekt fliegt höchstens ein Auftrag. Eine PR-Liste allein ist keine laufende Arbeit.
  var EXTERN_FRISCH = 12 * 3600000;
  function externBelegt(p) {      // Arbeit ohne Ordner auf diesem PC (Cloud, Handy): nur mit frischem, landefähigem Pull Request
    return !!p && !p.entwurf && ["entwurf", "konflikt", "gelandet"].indexOf(p.merge) < 0 &&
      !/^dependabot\//.test(p.branch || "") && Date.now() - Date.parse(p.aktualisiert) < EXTERN_FRISCH;
  }
  function fluegeWaehlen(fluege) {
    var lokal = {}, beste = {};
    ((board && board.worktrees) || []).forEach(function (w) { lokal[flugKennung(w)] = true; });
    function frei(w) { return w.landung || w.vermisst || zustandVon(w) === "gelandet"; }      // Landungen enden von selbst
    fluege.forEach(function (w) {
      if (frei(w)) { return; }
      var kennung = flugKennung(w);
      var geradeWeg = w.ohneBaum && performance.now() - w.ohneBaum < WARTE_AUF_MERGE;
      var rang = !lokal[kennung] ? (geradeWeg || externBelegt(prVon(w)) ? 1 : 0) : !angefangen(w) ? 0 : taetigkeitVon(w.projekt, w.name) ? 3 : 2;
      if (!rang) { return; }
      if (shuttles.some(function (s) { return flugKennung(s) === kennung; })) { rang += 0.5; }      // Neuladen tauscht nicht
      var platz = projektKey(w.projekt) || kennung;
      if (!beste[platz] || rang > beste[platz].rang) { beste[platz] = { rang: rang, w: w }; }
    });
    var gewaehlt = Object.keys(beste).map(function (k) { return beste[k].w; });
    return fluege.filter(function (w) { return frei(w) || gewaehlt.indexOf(w) >= 0; });
  }
  function externeFluege(fluege) {
    return ((board && board.prs) || []).filter(function (p) {
      return p.branch && zustandVon(p) !== "gelandet" && !fluege.some(function (w) { return w.branch === p.branch; });
    }).map(function (p) { return { name: "pr-" + p.nummer, branch: p.branch, projekt: p.projekt }; });
  }
  function fliegendeBranches() {
    var alle = ((board && board.worktrees) || []).slice(), an = {};
    fluegeWaehlen(alle.concat(externeFluege(alle))).forEach(function (w) { if (zustandVon(w) !== "gelandet") { an[w.branch] = true; } });
    return an;
  }
  function parkGrund(p) {
    var g = [/^dependabot\//.test(p.branch || "") && "Automatisches Update", (p.entwurf || p.merge === "entwurf") && "Entwurf",
      p.merge === "konflikt" && "Konflikt mit main", p.merge === "nachziehen" && "main fehlt", p.ci === "rot" && "Prüfung rot"].filter(Boolean);
    if (!g.length) { g.push(externBelegt(p) ? "Im Projekt läuft gerade etwas anderes" : "Niemand arbeitet daran"); }
    return g.concat("zuletzt geändert " + (datum(p.aktualisiert) || "unbekannt")).join(" · ");
  }
  // --- Orbit-Physik (#170, Spec Abschnitt 7): Vorwaerts-Heading, Banking, HOLDING_LOOP & REPOSITION_LOOP ---
  function bewegungWahl() {
    try { return localStorage.getItem("orbitdesk_bewegung") || "langsam"; }
    catch (e) { return (typeof window === "undefined") ? "normal" : "langsam"; }
  }
  function bewegungFaktor() {
    // #194: Shuttles stehen still, ausser Robin laesst sie bewegen.
    var w = bewegungWahl();
    return w === "aus" ? 0 : (w === "langsam" ? 0.3 : 1);
  }
  // #345: Sparmodus. „automatisch“ spart nur, solange du in einem anderen Programm arbeitest.
  function sparWahl() {
    try { return localStorage.getItem("orbitdesk_sparen") || "auto"; } catch (e) { return "auto"; }
  }
  function pixelDichte() {
    var dichte = window.devicePixelRatio || 1;
    return sparWahl() === "an" ? Math.min(dichte, 1) : dichte;
  }
  function bildAbstand(schnell, wahl, imVordergrund, steht) {
    // Millisekunden zwischen zwei Bildern. Start, Landung, Maus und Anruf gelten als schnell.
    if (schnell) { return wahl === "an" ? 33 : 16; }
    if (wahl === "aus") { return 33; }
    if (steht) { return 250; }
    return wahl === "an" || !imVordergrund ? 100 : 50;
  }
  function sparAnwenden() { document.documentElement.classList.toggle("sparen", sparWahl() === "an"); }
  function anzeigeWaehlen(inh) {
    function zeile(text, optionen, schluessel, aktuell, danach) {
      var z = knoten("div", undefined, inh, "steuer-zeile");
      knoten("span", text, z);
      auswahl(z, optionen, aktuell, function (v) {
        try { localStorage.setItem(schluessel, v); } catch (e) {}
        if (danach) { danach(); }
      }).setAttribute("aria-label", text);
    }
    zeile("Bewegung der Shuttles", [{ wert: "aus", text: "aus" }, { wert: "langsam", text: "langsam" }, { wert: "normal", text: "normal" }],
      "orbitdesk_bewegung", bewegungWahl());
    zeile("Sparmodus (weniger Last für den PC)", [{ wert: "auto", text: "automatisch" }, { wert: "an", text: "an" }, { wert: "aus", text: "aus" }],
      "orbitdesk_sparen", sparWahl(), sparAnwenden);
  }
  if (typeof document !== "undefined") { layoutRegler(); }
  if (typeof document !== "undefined") { orbiBrainLaden(); }
  function orbiBrainLaden() {
    // #198: Auswahl, welcher Harness Orbis Gehirn ist
    var wahl = el("orbi-brain");
    if (!wahl) { return; }
    // #391: Reihenfolge der Automatik. Die ersten drei laufen über das Abo, Hermes kostet wenige Cent.
    var namen = { "": "Automatik (erstes freies)", claude: "Claude · Opus 5.6", codex: "Codex · GPT 6.3 Astra",
                  antigravity: "Antigravity · Gemini", hermes: "Hermes · DeepSeek (wenige Cent)" };
    Object.keys(namen).forEach(function (schluessel) {
      var opt = document.createElement("option");
      opt.value = schluessel; opt.textContent = namen[schluessel];
      wahl.appendChild(opt);
    });
    fetch("/api/orbi/brain", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        var modus = (d && d.modus && d.modus !== "auto") ? d.modus : "";
        if (!(modus in namen)) {      // frühere Einstellung bleibt sichtbar, bis er neu wählt
          var alt = document.createElement("option");
          alt.value = modus; alt.textContent = "Bisher: " + modus; wahl.appendChild(alt);
        }
        wahl.value = modus;
      })
      .catch(function () {});
    wahl.addEventListener("change", function () {
      fetch("/api/orbi/brain", {
        method: "POST",
        headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" },
        body: JSON.stringify({ modus: wahl.value || "auto" })
      }).catch(function () {});
    });
  }
  function layoutRegler() {
    var kern = el("konsole-kern");
    if (!kern) { return; }
    var spalten = [], griffe = [], rechtsZu = false, knopf = el("gelandet-toggle");
    try { rechtsZu = localStorage.getItem("orbitdesk_rechts_zu") === "1"; } catch (e0) {}
    Array.prototype.forEach.call(kern.children, function (k) {
      if (String(k.className || "").indexOf("trenner") < 0) { spalten.push(k); }
    });
    if (spalten.length < 2) { return; }
    var breiten = [];
    try {
      var gespeichert = JSON.parse(localStorage.getItem("orbitdesk_spalten") || "null");
      if (gespeichert && gespeichert.length === spalten.length) { breiten = gespeichert; }
    } catch (e) {}
    if (!breiten.length) { breiten = spalten.map(function () { return 100 / spalten.length; }); }
    function anwenden() {
      // #194: Trenner (je 14 px) liegen im selben Flex-Fluss - ohne Abzug laeuft die letzte Spalte
      // ueber den Pultrand hinaus ("nur der Vordergrund bewegt sich").
      // #426: Ist die rechte Spalte zu, teilen sich die übrigen ihren Platz im bisherigen Verhältnis; ihre Breite bleibt gemerkt.
      var letzte = spalten.length - 1 - (rechtsZu ? 1 : 0), voll = sichtbarerAnteil();
      spalten.forEach(function (sp, i) {
        var abzug = i < letzte ? 14 : 0;
        sp.style.display = i > letzte ? "none" : "";
        sp.style.flex = "0 0 calc(" + (breiten[i] * 100 / voll).toFixed(2) + "% - " + abzug + "px)";
      });
      griffe.forEach(function (g) { g.teil.style.display = g.i < letzte ? "" : "none"; });
      knopf.textContent = rechtsZu ? "Angekommen einblenden" : "Angekommen ausblenden";
      knopf.setAttribute("aria-expanded", String(!rechtsZu));
      try { localStorage.setItem("orbitdesk_spalten", JSON.stringify(breiten)); } catch (e2) {}
    }
    function sichtbarerAnteil() {
      return breiten.reduce(function (s, b, i) { return s + (rechtsZu && i === breiten.length - 1 ? 0 : b); }, 0) || 100;
    }
    function trennerNach(i) {
      var griff = document.createElement("div");
      griffe.push({ i: i, teil: griff });
      griff.className = "trenner";
      griff.setAttribute("role", "separator");
      griff.title = "Ziehen: Breite aendern";
      griff.addEventListener("mousedown", function (ev) {
        ev.preventDefault();
        var startX = ev.clientX, start = breiten.slice(), gesamt = kern.getBoundingClientRect().width || 1;
        function bewegen(e2) {
          var d = (e2.clientX - startX) / gesamt * sichtbarerAnteil();
          var a = start[i] + d, b = start[i + 1] - d, summe = start[i] + start[i + 1];
          if (a < 10) { a = 10; b = summe - 10; }
          if (b < 10) { b = 10; a = summe - 10; }
          breiten[i] = a; breiten[i + 1] = b; anwenden();
        }
        function los() {
          window.removeEventListener("mousemove", bewegen);
          window.removeEventListener("mouseup", los);
        }
        window.addEventListener("mousemove", bewegen);
        window.addEventListener("mouseup", los);
      });
      kern.insertBefore(griff, spalten[i + 1]);
    }
    for (var i = spalten.length - 2; i >= 0; i--) { trennerNach(i); }
    anwenden();
    knopf.addEventListener("click", function () {      // derselbe Knopf öffnet und schließt, der Fokus bleibt also stehen
      rechtsZu = !rechtsZu;
      try { if (rechtsZu) { localStorage.setItem("orbitdesk_rechts_zu", "1"); } else { localStorage.removeItem("orbitdesk_rechts_zu"); } } catch (e3) {}
      anwenden();
    });
  }
  // #368: Angeklickte Plätze (Lage und Höhe der Bahn) je Shuttle, damit sie auch ein Neuladen überstehen.
  function plaetzeLesen() {
    try { return JSON.parse(localStorage.getItem("orbitdesk_plaetze") || "{}") || {}; } catch (e) { return {}; }
  }
  function platzMerken(kennung, o) {
    try {
      var alle = plaetzeLesen();
      delete alle[kennung];
      alle[kennung] = { p: o.wunsch, h: o.hochZiel === null ? o.hoch : o.hochZiel, q: o.querZiel === null ? o.quer : o.querZiel };
      Object.keys(alle).slice(0, -40).forEach(function (k) { delete alle[k]; });
      localStorage.setItem("orbitdesk_plaetze", JSON.stringify(alle));
    } catch (e) {}
  }
  var BAHN_ACHSEN = ["hoch", "quer"];
  function orbitNeu(laneIndex, progress, kennung) {
    var p = Math.max(0, Math.min(1, progress || 0));
    var o = { laneIndex: laneIndex || 0, progress: p, targetProgress: null, maneuver: "CRUISE",
              kehre: null, vel: 0, tiefe: 0,
              hoch: 0, hochZiel: null, hochVel: 0, quer: 0, querZiel: null, querVel: 0 };   // Verschiebung der ganzen Bahn (#368)
    var platz = kennung ? plaetzeLesen()[kennung] : null;
    if (platz && isFinite(platz.p) && isFinite(platz.h) && platz.p !== null) {
      o.wunsch = Math.max(0.14, Math.min(0.84, platz.p)); o.hoch = Number(platz.h); o.quer = Number(platz.q) || 0;
    }
    return o;
  }
  // #342: Anflug als kritisch gedaempfte Feder - weich anfahren und abbremsen, Geschwindigkeit bleibt bei
  // erneutem Klick erhalten (kein Sprung). Exakte Loesung, daher stabil fuer jede Schrittweite.
  var ANFLUG_OMEGA = 2.6, TIEFE_VOLL = 0.12;
  function federSchritt(x, v, ziel, omega, dt) {
    var d = x - ziel, e = Math.exp(-omega * dt), c = v + omega * d;
    return { x: ziel + (d + c * dt) * e, v: (v - omega * c * dt) * e };
  }
  function bewegungRuhig() {
    return bewegungFaktor() === 0 ||
      (typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches);
  }
  // #423: Nach links geht es nur über eine Kehre: Halbkreis in die Tiefe, unten zurück, Halbkreis wieder nach vorn.
  // Der Flug endet mit der Nase nach rechts, das Schiff dreht also nie im Stand. Längen in Bahnanteilen.
  var KEHRE_RADIUS = 0.055, KEHRE_TEMPO = 0.15, STRECKE_TEMPO = 0.5, KEHRE_SCHUB = 0.6, KEHRE_BREMSE = 0.15;
  function kehreNeu(o, von, nach, tempo, flach) {
    o.kehre = { von: von, nach: nach, rechts: 0, q: 0, v: tempo || 0, flach: !!flach, rest: 0, restAb: 0, danach: null };
    o.maneuver = flach ? "HOLDING_LOOP" : "REPOSITION_LOOP";
  }
  function kehreTeile(k) {      // Ende des ersten Halbkreises, der Strecke nach links, des zweiten Halbkreises und des Flugs
    var A = Math.PI * KEHRE_RADIUS, B = A + Math.max(0, k.von - k.nach);
    return { A: A, B: B, C: B + A, L: B + A + k.rechts };
  }
  function kehreTiefe(k, q) {
    var T = kehreTeile(k), e = 0.45 * T.C, hub = k.flach ? 0 : Math.min(1, (k.von - k.nach) / TIEFE_VOLL);
    return q >= T.C ? 0 : hub * weich(q / e) * weich((T.C - q) / e);
  }
  function kehreLage(k, q) {      // p: Platz auf der Bahn, dx/dz: seitlicher Versatz und Tiefe des Bogens, gier: Kurs (0 = rechts)
    var T = kehreTeile(k), R = KEHRE_RADIUS, w, l;
    if (q < T.A) { w = q / R; l = { p: k.von, dx: R * Math.sin(w), dz: R * (1 - Math.cos(w)), gier: w }; }
    else if (q < T.B) { l = { p: k.von - (q - T.A), dx: 0, dz: 2 * R, gier: Math.PI }; }
    else if (q < T.C) { w = (q - T.B) / R; l = { p: k.nach, dx: -R * Math.sin(w), dz: R * (1 + Math.cos(w)), gier: Math.PI + w }; }
    else { l = { p: k.nach + (q - T.C), dx: 0, dz: 0, gier: 2 * Math.PI }; }
    l.tiefe = kehreTiefe(k, q) + (k.rest && q < T.C ? k.rest * (1 - weich(2 * (q - k.restAb) / (T.C - k.restAb))) : 0);
    return l;
  }
  function kehreUmlenken(o, ziel) {      // Neues Ziel mitten im Flug: Ort, Kurs und Tempo bleiben, nur der Weg danach ändert sich
    var k = o.kehre, T = kehreTeile(k), jetzt = kehreLage(k, k.q);
    if (k.q < T.B) {
      k.nach = Math.min(jetzt.p, ziel); k.rechts = Math.max(0, ziel - k.nach); k.flach = false; k.danach = null;
      k.rest = 0; k.rest = jetzt.tiefe - kehreTiefe(k, k.q); k.restAb = k.q;
      o.maneuver = "REPOSITION_LOOP";
    } else if (k.q < T.C) {
      k.danach = ziel < k.nach - 0.015 ? ziel : null;
      k.rechts = k.danach === null ? Math.max(0, ziel - k.nach) : 0;
    } else if (ziel >= jetzt.p) { k.rechts = ziel - k.nach; }
    else { kehreNeu(o, jetzt.p, ziel, k.v); }
  }
  function kehreSchritt(s, dt) {
    var o = s.orbit, k = o.kehre, T = kehreTeile(k), vz = KEHRE_TEMPO, alt = o.progress;
    if (k.q > T.A && k.q < T.B) { vz = Math.sqrt(vz * vz + 2 * KEHRE_SCHUB * Math.min(k.q - T.A, T.B - k.q)); }
    else if (k.q > T.C) { vz = Math.sqrt(vz * vz + 2 * KEHRE_SCHUB * (k.q - T.C)); }
    vz = Math.min(vz, STRECKE_TEMPO, k.danach === null ? Math.sqrt(2 * KEHRE_BREMSE * Math.max(0, T.L - k.q)) : STRECKE_TEMPO);
    k.v = k.v > vz ? Math.max(vz, k.v - 1.5 * dt) : Math.min(vz, k.v + KEHRE_SCHUB * dt);
    k.q += Math.max(k.v, 0.01) * dt;
    if (k.q >= T.L - 0.0002) {
      if (k.danach !== null) { kehreNeu(o, k.nach, k.danach, k.v); return; }
      orbitAnkommen(s, k.nach + k.rechts);
      return;
    }
    var l = kehreLage(k, k.q);
    o.progress = l.p; o.tiefe = l.tiefe; o.vel = (l.p - alt) / dt;
    s.fort = l.p; s.ziel = o.targetProgress !== null ? o.targetProgress : l.p;
  }
  function orbitAnkommen(s, p) {
    var o = s.orbit;
    o.kehre = null; o.progress = p; s.fort = p; s.ziel = p;
    o.targetProgress = null; o.maneuver = "CRUISE"; o.vel = 0; o.tiefe = 0;
  }
  function orbitZielSetzen(s, zielProgress, hoch, quer) {
    if (!s) { return null; }
    if (!s.orbit) { s.orbit = orbitNeu(s.bahn || 0, s.fort || 0.4); }
    var ziel = Math.max(0.14, Math.min(0.84, zielProgress));
    var o = s.orbit;
    o.targetProgress = ziel; o.wunsch = ziel;   // wunsch bleibt nach der Ankunft: siehe shuttlesBauen
    o.wartePlatz = !!s.pr;                      // #423: auch ein wartender Pull Request behält den gewählten Platz
    if (hoch !== undefined) { o.hochZiel = hoch; o.querZiel = quer || 0; }
    if (bewegungRuhig()) { orbitSofort(s); return o; }      // Bewegung reduziert: ohne Flug direkt an den Zielpunkt
    if (o.kehre && o.kehre.q > 0) { kehreUmlenken(o, ziel); return o; }
    if (ziel < o.progress - 0.015) { kehreNeu(o, o.progress, ziel, Math.max(0, o.vel || 0)); return o; }
    o.kehre = null; o.maneuver = "CRUISE";
    // Faehrt das Schiff schon schnell auf das neue Ziel zu, bremst die Feder entsprechend kraeftiger,
    // damit es nicht ueber den Punkt hinausschwingt (kritisch gedaempft bleibt monoton, wenn |v| <= omega*Weg).
    var weg = Math.abs(o.progress - ziel), aufZiel = (ziel - o.progress) * (o.vel || 0) > 0;
    o.omega = aufZiel && weg > 1e-6 ? Math.max(ANFLUG_OMEGA, Math.abs(o.vel) / weg) : ANFLUG_OMEGA;
    return o;
  }
  function orbitSofort(s) {
    var o = s.orbit, k = o.kehre;
    orbitAnkommen(s, o.targetProgress !== null ? o.targetProgress : k ? k.nach + k.rechts : o.progress);
    BAHN_ACHSEN.forEach(function (a) { if (o[a + "Ziel"] !== null) { o[a] = o[a + "Ziel"]; o[a + "Ziel"] = null; o[a + "Vel"] = 0; } });
  }
  // #368: Eine Runde fliegt ein Shuttle nur über „Runde drehen“ in seiner Karte, nie von allein.
  function orbitRunde(s) {
    if (!s || !s.orbit || s.state !== "IN_ORBIT" || bewegungRuhig() || orbitAnflugAktiv(s.orbit)) { return false; }
    kehreNeu(s.orbit, s.orbit.progress, s.orbit.progress, 0, true);      // #423: ein waagerechter Kreis in die Tiefe
    return true;
  }
  function orbitAnflugAktiv(o) { return !!o && (o.hochZiel != null || o.querZiel != null || orbitLaengsAktiv(o)); }
  function orbitLaengsAktiv(o) { return !!o && (!!o.kehre || o.targetProgress !== null || Math.abs(o.vel || 0) > 0.0005); }
  function orbitSchritt(s, dtS, imLimit) {
    if (!s) { return; }
    if (!s.orbit) { s.orbit = orbitNeu(s.bahn || 0, s.fort || 0); }
    var o = s.orbit;
    if (!orbitAnflugAktiv(o)) { o.maneuver = "CRUISE"; o.progress = s.fort; return; }
    if (bewegungRuhig()) { orbitSofort(s); return; }
    var dt = Math.max(0.001, Math.min(0.1, dtS || 0.033)) * bewegungFaktor();
    BAHN_ACHSEN.forEach(function (a) {
      var ziel = o[a + "Ziel"];
      if (ziel == null) { return; }
      var f = federSchritt(o[a], o[a + "Vel"], ziel, ANFLUG_OMEGA, dt), da = Math.abs(ziel - f.x) < 0.002 && Math.abs(f.v) < 0.01;
      o[a] = da ? ziel : f.x; o[a + "Vel"] = da ? 0 : f.v; o[a + "Ziel"] = da ? null : ziel;
    });
    if (o.kehre) { kehreSchritt(s, dt); return; }
    if (!orbitLaengsAktiv(o)) { o.progress = s.fort; return; }
    var zielP = o.targetProgress !== null ? o.targetProgress : o.progress;
    var fp = federSchritt(o.progress, o.vel || 0, zielP, o.omega || ANFLUG_OMEGA, dt);
    o.progress = fp.x; o.vel = fp.v; s.fort = o.progress; s.ziel = zielP;
    if (Math.abs(zielP - o.progress) < 0.002 && Math.abs(o.vel) < 0.01) { orbitAnkommen(s, zielP); }
  }
  function orbitBanking(s) {      // Schräglage in die Kurve, am Anfang und Ende der Kurve null
    var k = s && s.orbit && s.orbit.kehre;
    return k ? -0.3 * Math.abs(Math.sin(kehreLage(k, k.q).gier)) * Math.min(1, k.v / KEHRE_TEMPO) : 0;
  }
  // ende orbitPhysik
  // #273: freier Rand neben dem Pult. Unter 96 px passt kein Text mehr, dann entfällt er.
  function pultRandMessen() {
    var rand = Math.max(0, Math.round(el("konsole").getBoundingClientRect().left));
    document.body.classList.toggle("pult-breit", rand < 96);
    document.body.style.setProperty("--pult-rand", rand + "px");
  }
  if (window.ResizeObserver) {
    var randWache = new ResizeObserver(pultRandMessen);
    randWache.observe(el("konsole")); randWache.observe(el("ui"));
  }
  pultRandMessen();
  // #476: So hoch darf das Pult werden, ohne die Karten darüber zu verdecken. 34 px brauchen seine Knöpfe.
  function pultPlatz(pult, karten) {
    var unten = 0;
    karten.forEach(function (r) {
      if (r.height > 0 && r.right > pult.left && r.left < pult.right) { unten = Math.max(unten, r.bottom); }
    });
    return Math.max(PULT_KLEIN_AB, Math.floor(pult.bottom - unten - 34));
  }
  function pultPlatzMessen() {
    var karten = Array.prototype.map.call(document.querySelectorAll("#leiste-links .kont:not(.offen), #leiste-rechts .kont:not(.offen)"),
      function (k) { return k.getBoundingClientRect(); });
    el("konsole").style.setProperty("--pult-max", pultPlatz(el("konsole").getBoundingClientRect(), karten) + "px");
  }
  if (window.ResizeObserver) {
    var platzWache = new ResizeObserver(pultPlatzMessen);
    ["konsole", "ui", "leiste-links", "leiste-rechts"].forEach(function (id) { platzWache.observe(el(id)); });
  }
  pultPlatzMessen();
  // #481: Griff und Trenner hören auf die Maus. Der Finger zieht sie über dieselben Ereignisse.
  (function fingerZiehen() {
    var aktiv = null;
    function maus(ziel, art, ev) {
      ziel.dispatchEvent(new MouseEvent(art, { bubbles: true, cancelable: true, clientX: ev.clientX, clientY: ev.clientY, button: 0 }));
    }
    document.addEventListener("pointerdown", function (ev) {
      var griff = ev.pointerType !== "mouse" && ev.target.closest && ev.target.closest("#pult-griff, .trenner");
      if (griff && aktiv === null) { aktiv = ev.pointerId; maus(griff, "mousedown", ev); }
    });
    window.addEventListener("pointermove", function (ev) { if (ev.pointerId === aktiv) { maus(window, "mousemove", ev); } });
    ["pointerup", "pointercancel"].forEach(function (art) {
      window.addEventListener(art, function (ev) { if (ev.pointerId === aktiv) { aktiv = null; maus(window, "mouseup", ev); } });
    });
  })();
  function rechteck(id) {
    var r = el(id).getBoundingClientRect(), dpr = pixelDichte();
    return { x: r.left * dpr, y: r.top * dpr, w: r.width * dpr, h: r.height * dpr };
  }
  function bereich() {
    var o = rechteck("fenster"), a = rechteck("bucht-start"), z = rechteck("bucht-lande"), d = rechteck("konsole");
    if (o.w < 50 || a.w < 10) {
      a = { x: 0, y: o.y + o.h * 0.7, w: o.w * 0.15, h: o.h * 0.3 }; z = { x: o.x + o.w * 0.85, y: a.y, w: a.w, h: a.h };
    }
    return { x: o.x, y: o.y, w: o.w, h: o.h, start: a, lande: z, dock: d };
  }
  function weich(t) { t = Math.max(0, Math.min(1, t)); return t * t * (3 - 2 * t); }
  function mische(p, q, t) { return { x: p.x + (q.x - p.x) * t, y: p.y + (q.y - p.y) * t }; }
  var FELD_AUS = 0.12, FELD_EIN = 0.88;
  function catmullPunkt(P, t) {
    // Catmull-Rom durch alle Wegpunkte; t in [0,1] ueber die ganze Punktkette.
    var nSeg = P.length - 1;
    var u = Math.max(0, Math.min(0.9999, t)) * nSeg;
    var iSeg = Math.floor(u), tK = u - iSeg;
    var q0 = P[Math.max(0, iSeg - 1)], q1 = P[iSeg],
        q2 = P[Math.min(nSeg, iSeg + 1)], q3 = P[Math.min(nSeg, iSeg + 2)];
    var t2 = tK * tK, t3 = t2 * tK;
    return {
      x: 0.5 * ((2 * q1.x) + (-q0.x + q2.x) * tK + (2 * q0.x - 5 * q1.x + 4 * q2.x - q3.x) * t2 +
                (-q0.x + 3 * q1.x - 3 * q2.x + q3.x) * t3),
      y: 0.5 * ((2 * q1.y) + (-q0.y + q2.y) * tK + (2 * q0.y - 5 * q1.y + 4 * q2.y - q3.y) * t2 +
                (-q0.y + 3 * q1.y - 3 * q2.y + q3.y) * t3)
    };
  }
  function bahnPunkt(b, s, fort) {
    var A = { x: b.start.x + b.start.w * 0.5, y: b.start.y + b.start.h * 0.68 };
    var D = { x: b.lande.x + b.lande.w * 0.5, y: b.lande.y + b.lande.h * 0.68 };
    var B = { x: b.x + b.w * 0.14, y: b.y + b.h * 0.88 }, C = { x: b.x + b.w * 0.86, y: b.y + b.h * 0.88 };
    var hoehe = b.y + b.h * (0.16 + 0.54 * s.bahn);
    var L0 = { x: b.x + b.w * 0.08, y: hoehe }, L1 = { x: b.x + b.w * 0.92, y: hoehe };
    // #194: durchgehend gerundete Bahn (Catmull-Rom durch alle Wegpunkte) - keine Ecken mehr.
    // #194: Bahn nach Robins Beschreibung - links aus dem Hangar, Linkskurve, schmale Rechtskurve,
    // fast gerade ueber das Fenster, am rechten Rand leicht hinaus, Rechts- dann Linkskurve in die Bucht.
    var laneY = b.y + b.h * Math.max(0.08, Math.min(0.80, 0.30 + 0.22 * s.bahn - ((s.orbit && s.orbit.hoch) || 0) * 0.41));
    var L0 = { x: b.x + b.w * 0.30, y: laneY }, L1 = { x: b.x + b.w * 0.70, y: laneY };
    // #194: Bahn nach Robins Beschreibung - links aus dem Hangar, Linkskurve, schmale Rechtskurve,
    // fast gerade ueber das Fenster, am rechten Rand leicht hinaus, Rechts- dann Linkskurve in die Bucht.
    var B1 = { x: b.x + b.w * 0.085, y: b.y + b.h * 0.80 };
    var B2 = { x: b.x + b.w * 0.13, y: laneY + b.h * 0.10 };
    var C1 = { x: b.x + b.w * 0.86, y: laneY + b.h * 0.05 };
    var C2 = { x: b.x + b.w * 0.94, y: laneY + b.h * 0.19 };
    var C3 = { x: b.x + b.w * 0.97, y: laneY + b.h * 0.36 };
    var P = [A, B1, B2, L0, L1, C1, C2, C3, D];
    // #240: Rueckweg - im Kreis am Ziel vorbei, unten nach links, links wieder hoch zum Start.
    if (fort > 1) {
      var R0 = { x: b.x + b.w * 0.88, y: b.y + b.h * 1.04 };
      var R1 = { x: b.x + b.w * 0.55, y: b.y + b.h * 1.02 };
      var R2 = { x: b.x + b.w * 0.10, y: b.y + b.h * 0.985 };
      var pr = catmullPunkt([D, R0, R1, R2, A], Math.min(fort, 2) - 1);
      pr.gr = 0.56; pr.draussen = true;
      return pr;
    }
    var p = catmullPunkt(P, fort);
    var gr = 0.64;
    if (fort <= FELD_AUS) { gr = 1.6 - 0.8 * (fort / FELD_AUS); }
    else if (fort > FELD_EIN) { gr = 0.86 + 0.7 * ((fort - FELD_EIN) / (1 - FELD_EIN)); }
    p.gr = gr; p.draussen = fort > FELD_AUS && fort < FELD_EIN;
    return p;
  }

  var blitz = 0;
  var bekannt = new Set(), startFrei = 0, parkSeit = 0;
  // #370: Flug vom Dock in den Orbit, danach dockt das nächste Shuttle an. Erst dann ist der nächste Start frei.
  var START_DAUER = 2800, ANDOCK_DAUER = 2600, KLAPPE_DAUER = 2000, PARK_EINHEIT = 0.895 / 2;
  var probe = /[?&]probeflug\b/.test(location.search) ?
    { kennung: "probe", name: "wt-probeflug", branch: "feat/orbitdesk-probe", projekt: "orbitdesk",
      harness: "claude", zustand: "orbit", state: "IN_ORBIT", ci: "", fort: 0, bahn: 0.44, phase: 1,
      orbit: null, taetig: { art: "schreiben", text: "Codet Feature …", harness: "claude" } } : null;
  var probeFest = (/[?&]probeflug=([0-9.]+)/.exec(location.search) || [0, -1])[1] * 1;
  function hallePolygon(punkte, stil) {
    cx.fillStyle = stil; cx.beginPath(); cx.moveTo(punkte[0][0], punkte[0][1]);
    for (var i = 1; i < punkte.length; i++) { cx.lineTo(punkte[i][0], punkte[i][1]); }
    cx.closePath(); cx.fill();
  }
  function weltraumZeichnen(b, w, h) {
    cx.fillStyle = "#02050c"; cx.fillRect(0, 0, w, h);
    var px = b.x + b.w * 0.55, py = b.y + b.h * 2.35, pr = b.h * 1.75;
    var atm = cx.createRadialGradient(px, py, pr * 0.96, px, py, pr * 1.12);
    atm.addColorStop(0, "rgba(100,185,255,.68)"); atm.addColorStop(1, "rgba(90,170,255,0)");
    cx.fillStyle = atm; cx.beginPath(); cx.arc(px, py, pr * 1.12, 0, 7); cx.fill();
    var pl = cx.createRadialGradient(px - pr * 0.25, py - pr * 0.55, pr * 0.2, px, py, pr);
    pl.addColorStop(0, "#316da3"); pl.addColorStop(0.6, "#133252"); pl.addColorStop(1, "#050d18");
    cx.fillStyle = pl; cx.beginPath(); cx.arc(px, py, pr, 0, 7); cx.fill();
  }
  function halleZeichnen(b, w, h, dpr, jetzt, betrieb) {
    var o = { l: b.x, r: b.x + b.w, o: b.y, u: b.y + b.h };
    var decke = cx.createLinearGradient(0, 0, 0, o.o);
    decke.addColorStop(0, "#0b1322"); decke.addColorStop(1, "#162338");
    hallePolygon([[0, 0], [w, 0], [o.r, o.o], [o.l, o.o]], decke);
    var wandL = cx.createLinearGradient(0, 0, o.l, 0);
    wandL.addColorStop(0, "#070c17"); wandL.addColorStop(1, "#182640");
    hallePolygon([[0, 0], [o.l, o.o], [o.l, o.u], [0, h]], wandL);
    var wandR = cx.createLinearGradient(w, 0, o.r, 0);
    wandR.addColorStop(0, "#070c17"); wandR.addColorStop(1, "#182640");
    hallePolygon([[w, 0], [o.r, o.o], [o.r, o.u], [w, h]], wandR);
    var boden = cx.createLinearGradient(0, o.u, 0, h);
    boden.addColorStop(0, "#1b2a44"); boden.addColorStop(1, "#0a1220");
    hallePolygon([[o.l, o.u], [o.r, o.u], [w, h], [0, h]], boden);
    cx.strokeStyle = "rgba(130,180,240,.13)"; cx.lineWidth = 1.5 * dpr;
    [0.22, 0.48, 0.74].forEach(function (f) {
      var xl = o.l * f, xr = w - (w - o.r) * f, yo = o.o * f, yu = h - (h - o.u) * f;
      cx.beginPath(); cx.moveTo(xl, yo); cx.lineTo(xl, yu); cx.lineTo(xr, yu); cx.lineTo(xr, yo); cx.lineTo(xl, yo); cx.stroke();
    });
    var mitte = (o.l + o.r) / 2;
    [-1, 1].forEach(function (seite) {
      for (var n = 0; n < 12; n++) {
        var f = n / 12, x = w / 2 + seite * w * 0.34 * (1 - f) + (mitte - w / 2) * f + seite * (o.r - o.l) * 0.34 * f;
        var y = h - (h - o.u) * f;
        var an = betrieb ? Math.max(0, Math.sin((f * 12 - jetzt / 90) * 0.7)) : 0.28;
        cx.fillStyle = "rgba(95,180,255," + (0.16 + 0.72 * an) + ")";
        cx.beginPath(); cx.arc(x, y, (2.4 - 1.4 * f) * dpr, 0, 7); cx.fill();
      }
    });
  }
  function feldZeichnen(b, dpr, jetzt) {
    var a = 0.05 + 0.025 * Math.sin(jetzt / 700) + blitz * 0.24;
    cx.fillStyle = "rgba(110,185,255," + a + ")"; cx.fillRect(b.x, b.y, b.w, b.h);
    var rand = cx.createLinearGradient(b.x, 0, b.x + b.w, 0);
    rand.addColorStop(0, "rgba(140,205,255,.82)"); rand.addColorStop(0.5, "rgba(140,205,255,.22)");
    rand.addColorStop(1, "rgba(140,205,255,.82)");
    cx.strokeStyle = rand; cx.lineWidth = 2.5 * dpr; cx.strokeRect(b.x, b.y, b.w, b.h);
    blitz *= 0.92;
  }
  function pultZeichnen(b, h, dpr) {
    var d = b.dock; if (!d || d.w < 10) { return; }
    var oben = d.y + d.h - 6 * dpr;
    var g = cx.createLinearGradient(0, oben, 0, h);
    g.addColorStop(0, "#182742"); g.addColorStop(1, "#050a14");
    hallePolygon([[d.x - 28 * dpr, oben], [d.x + d.w + 28 * dpr, oben], [d.x + d.w + 96 * dpr, h], [d.x - 96 * dpr, h]], g);
    cx.strokeStyle = "rgba(110,205,255,.45)"; cx.lineWidth = 1.8 * dpr;
    cx.beginPath(); cx.moveTo(d.x - 28 * dpr, oben); cx.lineTo(d.x + d.w + 28 * dpr, oben); cx.stroke();
  }
  function kondensstreifenZeichnen(b, s, dpr, istHover) {
    if (s.abflug != null || szene3d) { return; }
    var imLimit = !s.bereit && ohneTreibstoff(s.harness);
    var f = imLimit ? "#7b8798" : farbe(s.harness);
    cx.strokeStyle = f;
    cx.globalAlpha = imLimit ? (istHover ? 0.34 : 0.12) : (istHover ? 0.56 : 0.24);
    cx.lineWidth = (istHover ? 2.4 : 1.2) * dpr;
    // #194: gestrichelte Gesamtbahn nur bei Hover zeigen - sonst liegen lauter Linien im Bild.
    if (istHover) {
      cx.setLineDash([4 * dpr, 6 * dpr]);
      cx.beginPath();
      for (var k = 0; k <= 30; k++) {
        var q = bahnPunkt(b, s, 0.12 + 0.76 * k / 30);
        if (k === 0) { cx.moveTo(q.x, q.y); } else { cx.lineTo(q.x, q.y); }
      }
      cx.stroke();
      cx.setLineDash([]);
    }
    cx.globalAlpha = 1;
  }
  // #343: Plakette trennt Chat (aktiv / zuletzt / keiner) und GitHub-Phase; auch ohne Farbe eindeutig.
  function plakettenStand(s, imLimit) {
    var aktiv = s.taetig && s.fort < 0.999 ? s.taetig : null, z = aktiv ? null : letzterChatBeleg(s);
    var gelandet = s.zustand === "gelandet";
    var agent = aktiv ? (NAME[harnessSchluessel(aktiv.harness)] || aktiv.harness) : "";
    var chat = imLimit ? "⚠ " + (NAME[s.harness] || "Harness") + " im Limit · öffnen für Übergabe" :
      aktiv ? taetigWort(aktiv) + " · " + vorZeit(aktiv.zeit) : gelandet ? "" : arbeitsLage(s).text;
    var github;
    if (s.zustand === "gelandet") {
      github = s.fort < 0.999 ? "Gemergt · im Landeanflug" : s.worktreeVorhanden ? "✓ Gelandet · Worktree aufräumen" : "✓ Gelandet";
    } else if (s.pr) {
      var ciText = s.ci === "gruen" ? "CI grün" : s.ci === "rot" ? "CI rot" : s.ci === "laeuft" ? "CI läuft" : "ohne CI";
      // #444: eine Aufgabe, eine Nummer. #431, #558: Freigabe und tatsächlicher Zustand bleiben getrennt.
      var widerrufen = s.rueckkehr || (!schwebt(s) && s.warteAufAbruf && board && s.warteAufAbruf === board.github_abruf);
      github = widerrufen ? "Freigabe zurückgenommen · " + (s.freigabeGrund || freigabeGrund(s)) :
        schwebt(s) && !imHangar(s) ? "Fliegt in den Hangar" :
        schwebt(s) && !pruefungBestanden(s) ? "Im Hangar · " + (freigabeWeg(s) ? s.freigabeGrund || freigabeGrund(s) : "Stand wird aktualisiert") :
        imHangar(s) ? "Im Hangar · " + mergePhase(s.pr, aktiv) :
        s.ci === "laeuft" ? "Darf ich landen? · Prüfung läuft" :
        s.ci === "gruen" && s.pr.merge === "nachziehen" && !s.pr.entwurf ? "Darf ich landen? · Branch aktualisieren" :
        standVeraltetFuerEinflug(s) ? "Vor dem Schild · Stand veraltet" :
        "Pull Request · " + ciText + " · " + mergePhase(s.pr, aktiv);
    } else {
      github = s.vermisst ? "Arbeitsplatz frei · Merge wird geprüft" :
        s.eigene === 0 && s.ungesichert === 0 ? "Noch nichts geändert" : "";
    }
    return { agent: agent, chat: chat, github: github, historisch: !!z,
             randHarness: aktiv ? s.harness : z ? harnessSchluessel(z.harness) : "" };
  }
  function plakettenAuswahl(alle) {
    if (texteAus) { alle.forEach(function (s) { s.plakette = null; }); return []; }      // auch keine unsichtbaren Klickflächen
    var kandidaten = alle.filter(function (s) { return s.abflug == null && !s.bereit && s.px != null && s.py != null; });
    kandidaten.sort(function (a, b) {
      function rang(s) {
        var r = 0;
        if (hoverShuttle === s || hervor === s.kennung) { r += 1000; }
        if (s.taetig && s.fort < 0.999) { r += 300; }
        if (ohneTreibstoff(s.harness)) { r += 200; }
        if (s.pr) { r += 120; }
        if (s.fort > FELD_AUS && s.fort < FELD_EIN) { r += 60; }
        return r;
      }
      return rang(b) - rang(a);
    });
    return kandidaten.slice(0, 8);
  }
  // #369: Erst nach oben, dann unter das Shuttle, dann zur Seite, bis nichts verdeckt wird.
  function plakettenPlatz(x, y, unten, breite, hoehe, bild, rand, andere) {
    function frei(px, py) {
      return !andere.some(function (r) { return !(px + breite < r.x || px > r.x + r.w || py + hoehe < r.y || py > r.y + r.h); });
    }
    for (var stufe = 0; stufe < 9; stufe++) {
      var seite = Math.ceil(stufe / 2) * (stufe % 2 ? 1 : -1) * breite * 0.6;
      var px = Math.max(rand, Math.min(bild - breite - rand, x + seite));
      for (var py = y; py >= rand; py -= hoehe + rand * 0.6) { if (frei(px, py)) { return { x: px, y: py }; } }
      if (frei(px, rand)) { return { x: px, y: rand }; }
      if (frei(px, unten)) { return { x: px, y: unten }; }
    }
    return { x: x, y: y };
  }
  // Kontingent-Karten und Pult liegen über der Zeichnung: dort wäre eine Plakette unsichtbar. Shuttles bleiben frei (#368).
  function plakettenHindernisse(dpr, alle) {
    var schiffe = (alle || []).filter(function (s) { return s.px > 0 && imAktivenOrbit(s); }).map(function (s) {
      return { x: s.px - 20 * dpr, y: s.py - 11 * dpr, w: 40 * dpr, h: 22 * dpr };
    });
    return schiffe.concat(Array.prototype.map.call(document.querySelectorAll("#leiste-links .kont, #leiste-rechts .kont, #konsole"), function (k) {
      var r = k.getBoundingClientRect();
      return { x: r.left * dpr, y: r.top * dpr, w: r.width * dpr, h: r.height * dpr };
    }));
  }
  function funkspruchPlakette(s, dpr, w, belegt) {
    if (s.state === "CRANE_EXIT") { return; }
    var imLimit = !s.bereit && ohneTreibstoff(s.harness);
    var st = plakettenStand(s, imLimit);
    // Aktiv: volle Harness-Farbe. Historisch: nur dezenter, gestrichelter Rand. Ohne Zuordnung: neutral.
    var farbeRand = imLimit ? "#f5b942" : st.randHarness ? farbe(st.randHarness) : "#6b7a8c";
    var issue = issueVon(s);
    var kopf = (issue ? "#" + issue.nummer + " " : "") + (s.projekt || s.name) + (st.agent ? " · " + st.agent : "");
    var zeilen = [st.chat, st.github, s.worktreeVorhanden && s.git].filter(Boolean);
    var f1 = Math.round(11 * dpr), f2 = Math.round(10 * dpr);
    cx.font = "700 " + f1 + "px Segoe UI, sans-serif";
    var w1 = cx.measureText(kopf).width;
    cx.font = "500 " + f2 + "px Segoe UI, sans-serif";
    var w2 = Math.max.apply(null, zeilen.map(function (z) { return cx.measureText(z).width; }));
    var padX = 9 * dpr, bw = Math.min(260 * dpr, Math.max(w1, w2) + padX * 2 + 10 * dpr);
    var bh = (19 + 13 * zeilen.length) * dpr;
    var bx = Math.max(8 * dpr, Math.min(w - bw - 8 * dpr, s.px - bw * 0.5));
    var dach = s.py - (s.heckHoehe || 12 * dpr);
    var by = Math.max(8 * dpr, dach - bh - 12 * dpr);
    var platz = plakettenPlatz(bx, by, s.py + (s.heckHoehe || 12 * dpr) + 12 * dpr, bw, bh, w, 8 * dpr, belegt);
    bx = platz.x; by = platz.y;
    belegt.push({ x: bx, y: by, w: bw, h: bh });
    s.plakette = { x: bx, y: by, w: bw, h: bh };  // fuer Hover: Plakette zeigen, was das Symbol bedeutet
    // Feine Funk-Linie von Plakette zum Shuttle
    cx.save();
    cx.strokeStyle = farbeRand; cx.globalAlpha = imLimit ? 0.8 : 0.6; cx.lineWidth = 1.2 * dpr;
    var darunter = by > s.py;
    cx.beginPath(); cx.moveTo(bx + bw * 0.5, darunter ? by : by + bh);
    cx.lineTo(s.px, darunter ? 2 * s.py - dach : dach); cx.stroke();
    // Abgerundete halbtransparente Plakette
    var rad = 7 * dpr;
    cx.globalAlpha = 0.90;
    cx.fillStyle = imLimit ? "rgba(28, 22, 12, 0.90)" : "rgba(6, 17, 32, 0.86)";
    cx.beginPath();
    cx.moveTo(bx + rad, by); cx.lineTo(bx + bw - rad, by); cx.quadraticCurveTo(bx + bw, by, bx + bw, by + rad);
    cx.lineTo(bx + bw, by + bh - rad); cx.quadraticCurveTo(bx + bw, by + bh, bx + bw - rad, by + bh);
    cx.lineTo(bx + rad, by + bh); cx.quadraticCurveTo(bx, by + bh, bx, by + bh - rad);
    cx.lineTo(bx, by + rad); cx.quadraticCurveTo(bx, by, bx + rad, by);
    cx.closePath(); cx.fill();
    if (st.historisch && !imLimit) { cx.setLineDash([3 * dpr, 3 * dpr]); cx.globalAlpha = 0.55; }
    cx.strokeStyle = farbeRand; cx.lineWidth = (hoverShuttle === s ? 2.0 : 1.2) * dpr; cx.stroke();
    cx.setLineDash([]);
    // Harness-Leuchtpunkt links: voll nur bei belegter Aktivität, sonst hohler Ring
    cx.globalAlpha = 1;
    cx.beginPath(); cx.arc(bx + 8 * dpr, by + 10.5 * dpr, 3.2 * dpr, 0, 7);
    if (st.randHarness && !st.historisch) { cx.fillStyle = farbeRand; cx.fill(); }
    else { cx.strokeStyle = farbeRand; cx.lineWidth = 1.2 * dpr; cx.stroke(); }
    cx.fillStyle = "#eef7ff"; cx.font = "700 " + f1 + "px Segoe UI, sans-serif";
    cx.fillText(kopf.slice(0, 32), bx + 15 * dpr, by + 13.5 * dpr);
    cx.font = "500 " + f2 + "px Segoe UI, sans-serif";
    zeilen.forEach(function (text, n) {
      cx.fillStyle = text === s.git || (imLimit && text === st.chat) ? "#ffd275" : text === st.chat ? "#b8d9f8" : "#cfe3f5";
      cx.fillText(text, bx + 8 * dpr, by + (26.5 + 12.7 * n) * dpr, bw - 16 * dpr);
    });
    cx.restore();
  }
  function shuttleZeichnen(p, s, t, dpr, winkel, istHover) {
    var ue = s.bereit ? null : uebergabeZustand(s.projekt, t);
    var imLimit = !s.bereit && ohneTreibstoff(s.harness);
    var f = s.bereit ? "#8b97a8" : imLimit ? "#94a3b8" : (ue && ue.farbe) || farbe(s.harness);
    var skal = Math.max(1.0, Math.min(cv.width, cv.height) / (860 * dpr));
    var g = 1.45 * dpr * p.gr * skal;
    var antrieb = imLimit ? 0 : (ue ? ue.antrieb : 1);
    cx.save(); cx.translate(p.x, p.y);
    // #194: Nase zeigt immer in Flugrichtung; nach links nur senkrecht spiegeln (nie auf dem Kopf,
    // nie waagerecht gespiegelt - das liess das Shuttle rueckwaerts wirken).
    if (Math.abs(winkel) > Math.PI * 0.5) {
      cx.rotate(winkel);
      cx.scale(1, -1);
    } else {
      cx.rotate(winkel);
    }
    var basis = cx.globalAlpha;
    if (!s.bereit && !imLimit) {
      // Rückwärtiger Strahl im lokalen Koordinatensystem, auch auf der Rückbahn.
      var schweif = cx.createLinearGradient(-57*g,0,-13.2*g,0);
      schweif.addColorStop(0,"transparent"); schweif.addColorStop(1,f);
      cx.fillStyle = schweif;
      [-1,1].forEach(function(seite) {
        var dy = seite * 8.4*g;
        cx.beginPath(); cx.moveTo(-57*g,dy); cx.lineTo(-13.2*g,dy-1.6*g);
        cx.lineTo(-13.2*g,dy+1.6*g); cx.closePath(); cx.fill();
      });
      // Harness-Aura + Antriebsglühen (leuchtet in Harness-Farbe)
      var aura = cx.createRadialGradient(0, 0, 4 * g, 0, 0, 36 * g);
      aura.addColorStop(0, f); aura.addColorStop(1, "rgba(0,0,0,0)");
      cx.globalAlpha = basis * (istHover ? 0.42 : 0.22) * Math.max(0.25, antrieb);
      cx.fillStyle = aura; cx.beginPath(); cx.arc(0, 0, 36 * g, 0, 7); cx.fill();
      var gl = 22 * g * (0.6 + 0.4 * antrieb);
      var glut = cx.createRadialGradient(-20 * g, 0, 0, -20 * g, 0, gl);
      glut.addColorStop(0, f); glut.addColorStop(1, "rgba(0,0,0,0)");
      cx.globalAlpha = basis * Math.min(1, (s.zustand === "gelandet" ? 0.18 : 0.72 + 0.25 * Math.sin(t / 120 + s.phase)) * antrieb);
      cx.fillStyle = glut; cx.beginPath(); cx.arc(-20 * g, 0, gl, 0, 7); cx.fill(); cx.globalAlpha = basis;
    }
    {
      if (imLimit) { cx.filter = "grayscale(1) brightness(0.74)"; }
      // Star-Trek-Anmutung (#194): runder Rumpf mit zwei Plasma-Gondeln an Pylonen
      var rumpf = imLimit ? "#7c8796" : "#dce7f5";
      cx.fillStyle = rumpf;
      cx.beginPath(); cx.ellipse(0, 0, 12 * g, 4.6 * g, 0, 0, 7); cx.fill();
      cx.beginPath(); cx.moveTo(12.5 * g, 0); cx.lineTo(6 * g, -3.4 * g); cx.lineTo(6 * g, 3.4 * g); cx.closePath(); cx.fill();
      cx.strokeStyle = rumpf; cx.lineWidth = 1.8 * g;
      cx.beginPath(); cx.moveTo(-2 * g, -2.8 * g); cx.lineTo(-6 * g, -7.4 * g); cx.stroke();
      cx.beginPath(); cx.moveTo(-2 * g, 2.8 * g); cx.lineTo(-6 * g, 7.4 * g); cx.stroke();
      [-8.4, 8.4].forEach(function (gy) {
        cx.fillStyle = imLimit ? "#5f6977" : "#c3d2e6";
        cx.beginPath(); cx.ellipse(-7 * g, gy * g, 7.4 * g, 2.4 * g, 0, 0, 7); cx.fill();
        cx.fillStyle = f;
        // Triebwerksaustritt zeigt nach HINTEN (-x) - das Shuttle fliegt nach rechts.
        cx.beginPath(); cx.ellipse(-13.2 * g, gy * g, 2.2 * g, 2.2 * g, 0, 0, 7); cx.fill();
      });
      if (istHover || hervor === s.kennung) {
        cx.strokeStyle = imLimit ? "#f5b942" : f; cx.lineWidth = 2.2 * dpr;
        cx.beginPath(); cx.ellipse(-1 * g, 0, 13.5 * g, 11 * g, 0, 0, 7); cx.stroke();
      }
    }
    cx.restore();
    if (imLimit && Math.sin(t / 320) > 0) {
      cx.strokeStyle = "rgba(245,185,66,.85)"; cx.lineWidth = 1.6 * dpr;
      cx.setLineDash([4 * dpr, 4 * dpr]);
      cx.beginPath(); cx.arc(p.x, p.y, 24 * dpr * p.gr, 0, 7); cx.stroke();
      cx.setLineDash([]);
    }
  }
  function wellenformZeichnen(jetzt) {
    var w = wfCv.width, h = wfCv.height, mitte = h * 0.5;
    wfCx.clearRect(0, 0, w, h);
    var n = 32, st = w / n;
    for (var i = 0; i < n; i++) {
      var fenster = Math.sin((i / n) * Math.PI);
      var amp = anrufAktiv
        ? (0.24 + 0.72 * Math.abs(Math.sin(jetzt / (anrufSpricht ? 85 : 170) + i * 0.55))) * fenster
        : (0.10 + 0.13 * Math.sin(jetzt / 520 + i * 0.4)) * fenster;
      var bh = Math.max(2, amp * h * 0.88);
      wfCx.fillStyle = anrufSpricht ? "rgba(95,190,255,0.9)" : "rgba(245,172,72,0.88)";
      wfCx.fillRect(i * st + 1, mitte - bh * 0.5, Math.max(2, st - 2.5), bh);
    }
  }

  // #451: Nur, was nicht schon auf der Plakette steht. Tätigkeit, Programm und Dateizahl stehen dort.
  function commitText(betreff) { return String(betreff || "").replace(/^\w+(\([^)]*\))?!?:\s*/, ""); }
  function kurzinfoZeilen(s, issue) {
    var zeilen = [];
    if (issue && issue.kurz && issue.kurz.worum) { zeilen.push(["worum", issue.kurz.worum]); }
    if (s.zustand !== "gelandet" && !s.ohneBaum && Number.isInteger(s.eigene)) {
      (s.commits || []).forEach(function (c) { zeilen.push(["commit", zeitKurz(c.zeit) + "  " + commitText(c.betreff)]); });
      if (!s.eigene) { zeilen.push(["commit", "Noch keine Commits."]); }
      else if (s.ungesichert) {
        zeilen.push(["leise", "Seitdem " + s.ungesichert + (s.ungesichert === 1 ? " Datei" : " Dateien") + " geändert."]);
      }
    }
    if (s.pr) {
      var hl = landePlatz(s.pr.nummer);
      zeilen.push(["leise", "Pull Request " + s.pr.nummer + (hl ? " · 🛬 Landereihe Platz " + hl.platz + " · " + hl.hinweis : "")]);
    }
    return zeilen;
  }
  var hoverShuttle = null;
  // #494: Der erste Klick oder Tipp markiert nur und lässt die kleine Karte stehen, der zweite auf dasselbe Shuttle öffnet alles.
  var markiert = null, karteFuer = null;
  var karteZu = false;      // #602: Wer das markierte Shuttle fliegen lässt, will es sehen. Erneutes Antippen zeigt die Karte wieder.
  function markiertesShuttle() {
    return markiert ? shuttles.filter(function (s) { return s.kennung === markiert && (imAktivenOrbit(s) || schwebt(s)); })[0] || null : null;
  }
  function kurzinfoAktualisieren() {
    var box = el("kurzinfo"), s = hoverShuttle || (karteZu ? null : markiertesShuttle());
    karteFuer = s;
    if (!s) { box.classList.add("hidden"); return; }
    leeren(box);
    knoten("b", arbeitName(s), box);
    if (texteAus) {
      var st = plakettenStand(s, !s.bereit && ohneTreibstoff(s.harness));
      [st.agent, st.chat, st.github, s.worktreeVorhanden && s.git].filter(Boolean).forEach(function (t) { knoten("div", t, box); });
    }
    kurzinfoZeilen(s, issueVon(s)).forEach(function (z) { knoten("div", z[1], box, z[0]); });
    if (s.kennung === markiert && s.projekt) {      // #602: nur an der stehenden Karte, unter der Maus wandert sie mit
      var hin = knoten("button", "Kanban + Chat", box); hin.type = "button";
      hin.addEventListener("click", function (ev) {
        ev.stopPropagation();
        hoverShuttle = null; markiert = null; kurzinfoAktualisieren();
        fokusZeigen(s.projekt, arbeitDetail(s).harness);
      });
    }
    knoten("div", s.kennung === markiert ? "Nochmal antippen öffnet alles" : "Antippen markiert", box, "leise");
    box.classList.remove("hidden");
    kurzinfoSetzen();
  }
  // Unter dem Zeiger steht die Karte an der Maus, sonst neben dem markierten Shuttle. Sie bleibt immer ganz im Bild.
  function kurzinfoSetzen() {
    var box = el("kurzinfo"), dpr = pixelDichte(), beiMaus = !!hoverShuttle && hoverShuttle.kennung !== markiert;
    if (!karteFuer) { return; }
    var x = beiMaus ? maus.cx : karteFuer.px / dpr, y = beiMaus ? maus.cy : karteFuer.py / dpr, ab = beiMaus ? 14 : schwebt(karteFuer) ? 90 : 34;
    var links = x + ab + box.offsetWidth > innerWidth - 8 ? x - ab - box.offsetWidth : x + ab;
    box.style.left = Math.max(8, links) + "px";
    box.style.top = Math.max(8, Math.min(innerHeight - box.offsetHeight - 8, y - 18)) + "px";
  }
  function ziehZeichnen(dpr) {      // #602: Linie zum Ziel, solange gezogen wird
    var s = orbitZiehen, w = ziehWeg;
    if (!s || !w || !w.weit || s.px == null) { return; }
    var geht = !!orbitZielPunkt(w.x, w.y, s), x = w.x * dpr, y = w.y * dpr;
    cx.save();
    cx.strokeStyle = geht ? "#8fe3ff" : "#ff9c8f"; cx.lineWidth = 2 * dpr; cx.globalAlpha = 0.9;
    cx.setLineDash([7 * dpr, 6 * dpr]);
    cx.beginPath(); cx.moveTo(s.px, s.py); cx.lineTo(x, y); cx.stroke();
    cx.setLineDash([]);
    cx.beginPath(); cx.arc(x, y, 24 * dpr, 0, Math.PI * 2); cx.stroke();
    cx.beginPath(); cx.arc(x, y, 4 * dpr, 0, Math.PI * 2); cx.stroke();
    cx.restore();
  }
  function markierungZeichnen(jetzt, dpr) {
    ziehZeichnen(dpr);
    var s = markiertesShuttle();
    if (markiert && !s && !hoverShuttle && karteFuer) { kurzinfoAktualisieren(); }      // gelandet oder verschwunden
    if (!s || s.px == null) { return; }
    var r = (schwebt(s) ? 105 : 25) * dpr;
    cx.save();
    cx.strokeStyle = "#bfe6ff"; cx.lineWidth = 1.8 * dpr; cx.globalAlpha = 0.85;
    for (var i = 0; i < 4; i++) { cx.beginPath(); cx.arc(s.px, s.py, r, i * Math.PI / 2 + 0.45, (i + 1) * Math.PI / 2 - 0.45); cx.stroke(); }
    cx.restore();
    if (karteFuer === s) { kurzinfoSetzen(); }
  }

  // #494: Wer nur die Shuttles sehen will, blendet die Textkästen aus. Die Karte des markierten Shuttles bleibt.
  var texteAus = false;
  try { texteAus = localStorage.getItem("orbitdesk_texte_aus") === "1"; } catch (e) {}
  function texteStellen(aus) {
    texteAus = aus;
    try { if (aus) { localStorage.setItem("orbitdesk_texte_aus", "1"); } else { localStorage.removeItem("orbitdesk_texte_aus"); } } catch (e) {}
    el("texte-toggle").textContent = aus ? "Texte einblenden" : "Texte ausblenden";
    el("texte-toggle").setAttribute("aria-pressed", String(aus));
  }
  texteStellen(texteAus);
  el("texte-toggle").addEventListener("click", function () { texteStellen(!texteAus); kurzinfoAktualisieren(); });

  // --- 3D-Ebene (#154, Schritt 5): Three.js lokal; ohne WebGL bleibt die 2D-Szene unveraendert ---
  var szene3d = null, szene3dRect = null;
  function szene3dBauen() {
    if (!window.THREE || !window.WebGLRenderingContext) { return null; }
    var cv3 = el("orbit3d");
    if (!cv3) { return null; }
    var renderer;
    try {
      renderer = new THREE.WebGLRenderer({ canvas: cv3, alpha: true, antialias: sparWahl() !== "an" });
    } catch (e) { return null; }
    renderer.setClearColor(0x000000, 0);
    renderer.shadowMap.enabled = false;
    var szene = new THREE.Scene();
    var kamera = new THREE.PerspectiveCamera(38, 1, 0.1, 50);
    kamera.position.z = 2.9;
    szene.add(new THREE.AmbientLight(0x93b7d6, 0.85));
    var licht = new THREE.DirectionalLight(0xdcefff, 1.15);
    licht.position.set(-1.5, 2.5, 3); szene.add(licht);
    return {
      renderer: renderer, szene: szene, kamera: kamera, ringe: {}, kurven: {}, teile: {}
    };
  }
  function szene3dBahnKurve(bahn, aspekt) {
    var schluessel = (bahn || 0).toFixed(2) + ":" + aspekt.toFixed(2);
    if (szene3d.kurven[schluessel]) { return szene3d.kurven[schluessel]; }
    var yBasis = (0.5 - (bahn || 0)) * 0.78;
    var zBasis = -0.35 - (1 - (bahn || 0)) * 0.65;
    var span = aspekt * 0.94;
    var pts = [];
    for (var i = 0; i <= 8; i++) {
      var u = i / 8;
      var x = -span + u * span * 2;
      var bogen = Math.sin(u * Math.PI);
      pts.push(new THREE.Vector3(x, yBasis + bogen * 0.24, zBasis - (1 - bogen) * 0.35));
    }
    var kurve = new THREE.CatmullRomCurve3(pts);
    szene3d.kurven[schluessel] = kurve;
    return kurve;
  }
  // #368: Grenzen für verschobene Bahnen als Anteil der Bildhöhe (-1 unten, 1 oben): Fensterrand und Pult.
  var BAHN_OBEN = 0.82, BAHN_UNTEN = -0.72, BAHN_SEITE = 0.93;
  function szene3dHalb(z) { return Math.tan(szene3d.kamera.fov * Math.PI / 360) * (szene3d.kamera.position.z - z); }
  function szene3dWeltPunkt(kurve, s, tOrbit) {
    var t = Math.max(0.001, Math.min(0.999, tOrbit));
    var p = kurve.getPoint(t).clone();
    var o = s && s.orbit;
    if (o && (o.hoch || o.quer)) {
      var halb = szene3dHalb(p.z), seite = BAHN_SEITE * halb * szene3d.kamera.aspect;
      if (o.quer) { p.x = Math.max(-seite, Math.min(seite, p.x + o.quer)); }
      p.y = Math.max(BAHN_UNTEN * halb, Math.min(BAHN_OBEN * halb, p.y + (o.hoch || 0)));
    }
    return p;
  }
  function szene3dFarbwert(schluessel) { return new THREE.Color(farbe(schluessel) || "#8b97a8"); }
  var MODELL_KLEIN = 0.105;
  function orbitKurs(richtung) { return Math.atan2(-richtung.z, richtung.x); }
  function orbitLage(gier, nick, neigung) {
    // #423: Kurs, Steigen und Neigung getrennt. Der kürzeste Weg zwischen zwei Richtungen ging bei Gegenkurs über das Dach.
    // Rechts wie links ist die Oberseite zu sehen; quer dazu liegt das Schiff waagerecht.
    return new THREE.Quaternion().setFromEuler(new THREE.Euler(1.05 * Math.cos(gier) + neigung, gier, nick, "YZX"));
  }
  // Weicher Lichtschein, der immer zum Betrachter zeigt. Alle teilen sich ein gemaltes Bild.
  function lichtschein(THREE, ton, weite, kraft, x, y, z) {
    if (!lichtschein.bild && typeof document !== "undefined" && document.createElement) {
      var c = document.createElement("canvas"), k = c.getContext("2d"), v = k.createRadialGradient(64,64,0,64,64,64);
      c.width = c.height = 128;
      [[0,1],[0.12,0.62],[0.3,0.26],[0.6,0.07],[1,0]].forEach(function (p) { v.addColorStop(p[0], "rgba(255,255,255," + p[1] + ")"); });
      k.fillStyle = v; k.fillRect(0,0,128,128); lichtschein.bild = new THREE.CanvasTexture(c);
    }
    var schein = new THREE.Sprite(new THREE.SpriteMaterial({ map:lichtschein.bild || null, color:ton, opacity:kraft, transparent:true, depthWrite:false, blending:THREE.AdditiveBlending, toneMapped:false }));
    schein.name = "Lichtschein"; schein.scale.setScalar(weite); schein.position.set(x, y, z);
    return schein;
  }
  // #523: Licht im Orbit in satter Programmfarbe. Der helle Ton der Schilder wirkt an so kleinen Lichtern fast weiß.
  function lichtTon(ton) {
    var f = new THREE.Color(ton || "#8b97a8"), h = {};
    if (ton) { f.getHSL(h); f.setHSL(h.h, 1, 0.5); }
    return f;
  }
  function szene3dTeil(s) {
    var teil = szene3d.teile[s.kennung];
    if (teil) { return teil; }
    var gruppe = new THREE.Group();
    var farbwert = szene3dFarbwert(s.harness);
    var modell = shuttleModell(THREE,false);
    gruppe.add(modell);
    var duese = new THREE.ShaderMaterial({
      uniforms:{ton:{value:farbwert.clone()},staerke:{value:1}},
      transparent:true, depthWrite:false, blending:THREE.AdditiveBlending, side:THREE.DoubleSide,
      vertexShader:"varying float v; void main(){v=uv.y;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}",
      fragmentShader:"uniform vec3 ton;uniform float staerke;varying float v;void main(){float a=pow(1.-v,2.);gl_FragColor=vec4(mix(ton,vec3(1.),a*a*.35),min(1.,a*1.35)*staerke);}"
    });
    // Die lokale +X-Achse zeigt zur Nase. Die beiden Kegel enden nur hinter dem Heck.
    [-DUESE_Z,DUESE_Z].forEach(function(z) {
      var strahl = new THREE.Mesh(new THREE.ConeGeometry(DUESE_R,1.6,12,1,true),duese);
      strahl.rotation.z = Math.PI/2;
      strahl.position.set(-1.8,DUESE_Y,z);
      gruppe.add(strahl);
    });
    // #523: Schein an Düse und Gondel, damit die Programmfarbe auch aus der Ferne zu erkennen ist.
    var scheine = [];
    [-DUESE_Z,DUESE_Z].forEach(function (z) {
      [[-1.15,1.7,1],[-0.5,1.3,0.6],[0.15,1.0,0.4]].forEach(function (p) {
        var schein = lichtschein(THREE, farbwert, p[1], p[2], p[0], DUESE_Y, z + Math.sign(z)*0.16);
        gruppe.add(schein); scheine.push({mat:schein.material, kraft:p[2]});
      });
    });
    szene3d.szene.add(gruppe);
    var oberflaechen = new Set();
    modell.traverse(function(m) { if (m.material) { oberflaechen.add(m.material); } });
    var materialien = Array.from(oberflaechen, function(m) {
      return {mat:m, farbe:m.color.clone(), leuchten:m.emissiveIntensity};
    });
    teil = { gruppe:gruppe, duese:duese, scheine:scheine, materialien:materialien, grau:false };
    szene3d.teile[s.kennung] = teil;
    return teil;
  }
  // #342: tiefster Punkt des unteren Rueckflug-Bogens - unter allen sichtbaren regulaeren Bahnen,
  // aber ueber dem unteren Rand der Flugflaeche (Horizont, darunter liegen die Panels).
  var BOGEN_RAND_NDC = -0.80, BOGEN_ABSTAND_NDC = 0.10;
  function szene3dBogenBoden(p, t, aspekt, bahnen) {
    var kam = szene3d.kamera, halb = Math.tan(kam.fov * Math.PI / 360), ndcMin = 1;
    bahnen.forEach(function (b) {
      ndcMin = Math.min(ndcMin, szene3dWeltPunkt(szene3dBahnKurve(b.bahn || 0, aspekt), b, t).project(kam).y);
    });
    var ndcZiel = Math.max(BOGEN_RAND_NDC, ndcMin - BOGEN_ABSTAND_NDC);
    return ndcZiel * halb * (kam.position.z - p.z);
  }
  function szene3dBogen(p, t, aspekt, bahnen, anteil) {
    if (anteil > 0) { p.y -= anteil * Math.max(0, p.y - szene3dBogenBoden(p, t, aspekt, bahnen)); }
    return p;
  }
  function szene3dFlugPunkt(kurve, s, lage, aspekt, bahnen) {
    var spanne = FELD_EIN - FELD_AUS, t = Math.max(0, Math.min(1, (lage.p - FELD_AUS) / spanne)), welt = 1.88 * aspekt / spanne;
    var p = szene3dWeltPunkt(kurve, s, t);
    p.x += lage.dx * welt; p.z -= lage.dz * welt;
    return szene3dBogen(p, t, aspekt, bahnen, lage.tiefe);
  }
  function szene3dRueckbahn(teil, s, kurve, aspekt, bahnen) {
    // Dezente gestrichelte Vorschau des unteren Bogens bis zum Zielpunkt
    var o = s.orbit, zeigen = !!o && !!o.kehre && !o.kehre.flach;
    if (!zeigen) { if (teil.rueckbahn) { teil.rueckbahn.visible = false; } return; }
    if (!teil.rueckbahn) {
      var geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(65 * 3), 3));
      teil.rueckbahn = new THREE.Line(geo, new THREE.LineDashedMaterial({
        color: farbe(s.harness) || "#8b97a8", dashSize: 0.035, gapSize: 0.03,
        transparent: true, opacity: 0.24, depthWrite: false }));
      szene3d.szene.add(teil.rueckbahn);
    }
    var k = o.kehre, ende = kehreTeile(k).L;
    var pos = teil.rueckbahn.geometry.attributes.position;
    for (var i = 0; i <= 64; i++) {
      var q = szene3dFlugPunkt(kurve, s, kehreLage(k, k.q + (ende - k.q) * i / 64), aspekt, bahnen);
      pos.setXYZ(i, q.x, q.y, q.z);
    }
    pos.needsUpdate = true;
    teil.rueckbahn.computeLineDistances();
    teil.rueckbahn.visible = true;
  }
  // #423: Der Rahmen ist eine Grenze. 2D-Bild und 3D-Bild werden an derselben Kante abgeschnitten.
  function fensterKante(fb) {
    var ein = fb.w * 0.07;
    return [[ein, 0], [fb.w - ein, 0], [fb.w, fb.h * 0.72], [fb.w - ein * 0.45, fb.h], [ein * 0.45, fb.h], [0, fb.h * 0.72]];
  }
  function szene3dZeichnen(jetzt, fb, alle, dpr) {
    var cv3 = el("orbit3d");
    var breite = Math.max(1, Math.round(fb.w / dpr)), hoehe = Math.max(1, Math.round(fb.h / dpr));
    var links = Math.round(fb.x / dpr), oben = Math.round(fb.y / dpr);
    if (!szene3dRect || szene3dRect.foto !== hangarFotoBereit || szene3dRect.dpr !== dpr || szene3dRect.w !== breite || szene3dRect.h !== hoehe || szene3dRect.x !== links || szene3dRect.y !== oben) {
      cv3.style.left = links + "px"; cv3.style.top = oben + "px";
      cv3.style.width = breite + "px"; cv3.style.height = hoehe + "px";
      cv3.style.clipPath = hangarFotoBereit ? "polygon(" + fensterKante(fb).map(function (p) {
        return (p[0] / dpr).toFixed(1) + "px " + (p[1] / dpr).toFixed(1) + "px"; }).join(",") + ")" : "none";
      szene3d.renderer.setPixelRatio(Math.min(dpr, 1.5)); szene3d.renderer.setSize(breite, hoehe, false);
      szene3d.kamera.aspect = breite / hoehe; szene3d.kamera.updateProjectionMatrix();
      szene3dRect = { x: links, y: oben, w: breite, h: hoehe, dpr: dpr, foto: hangarFotoBereit };
    }
    var aspekt = breite / hoehe, sichtbar = {}, bahnen = [];
    alle.forEach(function (s) {
      if (s.fort > FELD_AUS && s.fort < FELD_EIN) { bahnen.push(s); }
    });
    alle.forEach(function (s) {
      var imFenster = s.fort > FELD_AUS && s.fort < FELD_EIN && s.abflug == null;    // im Start zeigt es das große Modell
      if (!imFenster) { return; }
      var teil = szene3dTeil(s);
      teil.gruppe.scale.setScalar(MODELL_KLEIN);
      sichtbar[s.kennung] = true;
      var imLimit = !s.bereit && ohneTreibstoff(s.harness), ton = lichtFarbe(s);
      var kurve = szene3dBahnKurve(s.bahn || 0, aspekt);
      var tOrbit = Math.max(0, Math.min(1, (s.fort - FELD_AUS) / (FELD_EIN - FELD_AUS)));
      var o = s.orbit;
      var dtZ = teil.zeit ? Math.min(0.1, Math.max(0.001, (jetzt - teil.zeit) / 1000)) : 0.033;
      teil.zeit = jetzt;
      // #423: Der Kurs folgt der geflogenen Bahn, nicht der Differenz zweier Bilder. Ohne Kehre zeigt die Nase nach rechts.
      var lage = o && o.kehre ? kehreLage(o.kehre, o.kehre.q) : { p: s.fort, dx: 0, dz: 0, gier: 0, tiefe: 0 };
      var pBasis = szene3dFlugPunkt(kurve, s, lage, aspekt, bahnen);
      var bewegt = teil.zuletzt ? pBasis.clone().sub(teil.zuletzt) : null, tempo = bewegt ? bewegt.length() / dtZ : 0;
      teil.zuletzt = pBasis.clone();
      var tangente = kurve.getTangent(Math.max(0.001, Math.min(0.999, tOrbit))).normalize();
      // Steigen und Sinken höchstens schräg (#368); in Ruhe liegt das Shuttle waagerecht, auch weit außen (#602).
      var fahrt = Math.min(1, tempo / 0.9);      // wird schon beim Bremsen waagerecht, nicht erst nach der Ankunft
      teil.fahrt = teil.fahrt === undefined ? fahrt : teil.fahrt + (fahrt - teil.fahrt) * (1 - Math.exp(-dtZ * 5));
      var steigen = tempo > 0.02 ? Math.max(-0.6, Math.min(0.6, Math.atan2(bewegt.y, Math.hypot(bewegt.x, bewegt.z)))) : 0;
      var nickZiel = steigen * fahrt;
      teil.nick = teil.nick === undefined ? nickZiel : teil.nick + (nickZiel - teil.nick) * (1 - Math.exp(-dtZ * 5));
      teil.gruppe.quaternion.copy(orbitLage(lage.gier + orbitKurs(tangente) * teil.fahrt, teil.nick, orbitBanking(s)));
      var pNow = pBasis.clone();
      if (!bewegungRuhig()) { pNow.y += Math.sin(jetzt / (imLimit ? 1300 : 900) + s.phase) * 0.008; }   // Grundschweben nur in der Hoehe
      teil.gruppe.position.copy(pNow);
      szene3dRueckbahn(teil, s, kurve, aspekt, bahnen);
      if (teil.grau !== imLimit || teil.ton !== ton) {
        teil.grau = imLimit; teil.ton = ton;
        teil.materialien.forEach(function(m) {
          m.mat.color.copy(m.farbe);
          if (imLimit) { m.mat.color.setHSL(0,0,m.mat.color.getHSL({}).l * 0.6); }
          m.mat.emissiveIntensity = imLimit ? 0 : m.leuchten;
          if (m.mat.name === "Licht" && !imLimit) { lichtSetzen(m.mat, ton && lichtTon(ton)); }
        });
      }
      var licht = lichtTon(ton);
      teil.duese.uniforms.ton.value.copy(licht);
      var schubZiel = !ton ? 0 : (hoverShuttle === s ? 1 : 0.9);           // ruhiger Antrieb ohne Flackern
      teil.schub = (imLimit || teil.schub === undefined) ? schubZiel : teil.schub + (schubZiel - teil.schub) * Math.min(1, dtZ * 5);
      teil.duese.uniforms.staerke.value = teil.schub;
      teil.scheine.forEach(function (l) { l.mat.color.copy(licht); l.mat.opacity = l.kraft * teil.schub; });
      var ndc = pNow.clone().project(szene3d.kamera);
      s.px = fb.x + (ndc.x * 0.5 + 0.5) * fb.w;
      s.py = fb.y + (1 - (ndc.y * 0.5 + 0.5)) * fb.h;
    });
    Object.keys(szene3d.teile).forEach(function (k) {
      if (!sichtbar[k]) {
        var weg = szene3d.teile[k];
        szene3d.szene.remove(weg.gruppe);
        if (weg.rueckbahn) { szene3d.szene.remove(weg.rueckbahn); weg.rueckbahn.geometry.dispose(); weg.rueckbahn.material.dispose(); }
        weg.gruppe.traverse(function (o) {
          if (o.geometry) { o.geometry.dispose(); }
          if (o.material) { o.material.dispose(); }
        });
        delete szene3d.teile[k];
      }
    });
    // Die zarte Bahnlinie gehört zum Shuttle und wandert mit seiner Höhe.
    alle.forEach(function (s) {
      if (!sichtbar[s.kennung]) { return; }
      var stand = [(s.bahn || 0).toFixed(2), aspekt.toFixed(2), ((s.orbit && s.orbit.hoch) || 0).toFixed(3), ((s.orbit && s.orbit.quer) || 0).toFixed(3)].join(":");
      var linie = szene3d.ringe[s.kennung];
      if (linie && linie.stand === stand) { return; }
      if (!linie) {
        linie = new THREE.Line(new THREE.BufferGeometry(),
          new THREE.LineBasicMaterial({ color: 0x5a7288, transparent: true, opacity: 0.10 }));
        linie.frustumCulled = false;
        szene3d.szene.add(linie); szene3d.ringe[s.kennung] = linie;
      }
      var kurve = szene3dBahnKurve(s.bahn || 0, aspekt), punkte = [];
      for (var i = 0; i <= 64; i++) { punkte.push(szene3dWeltPunkt(kurve, s, i / 64)); }
      linie.geometry.setFromPoints(punkte); linie.stand = stand;
    });
    Object.keys(szene3d.ringe).forEach(function (k) {
      if (sichtbar[k]) { return; }
      var linie = szene3d.ringe[k];
      szene3d.szene.remove(linie); linie.geometry.dispose(); linie.material.dispose();
      delete szene3d.ringe[k];
    });
    szene3d.renderer.render(szene3d.szene, szene3d.kamera);
  }
  // #368: Wohin gehört das Shuttle, damit es genau unter der Maus steht? fort = Lage auf der Bahn, hoch = Verschiebung der Bahn.
  function orbitZielPunkt(clientX, clientY, s) {
    var r = szene3d && szene3dRect && szene3dRect.w > 10 && szene3dRect.h > 10 ? szene3dRect : null, bahn = (s && s.bahn) || 0;
    var f = r || (function (k) { return { x: k.left, y: k.top, w: k.width, h: k.height }; })(el("fenster").getBoundingClientRect());
    var rx = (clientX - f.x) / Math.max(1, f.w), ry = (clientY - f.y) / Math.max(1, f.h);
    if (rx < 0 || rx > 1 || ry < 0 || ry > 1) { return null; }
    if (!r) {
      return { fort: Math.max(0.14, Math.min(0.84, FELD_AUS + rx * (FELD_EIN - FELD_AUS))),
               hoch: (0.30 + 0.22 * bahn - Math.max(0.08, Math.min(0.80, ry))) / 0.41 };
    }
    var aspekt = r.w / r.h, kurve = szene3dBahnKurve(bahn, aspekt), spanne = FELD_EIN - FELD_AUS;
    var t0 = (0.14 - FELD_AUS) / spanne, t1 = (0.84 - FELD_AUS) / spanne, q;
    for (var i = 0; i < 24; i++) {
      q = kurve.getPoint((t0 + t1) / 2);
      if (q.x / (szene3dHalb(q.z) * aspekt) < rx * 2 - 1) { t0 = (t0 + t1) / 2; } else { t1 = (t0 + t1) / 2; }
    }
    var quer = Math.max(-BAHN_SEITE, Math.min(BAHN_SEITE, rx * 2 - 1)) * szene3dHalb(q.z) * aspekt - q.x;
    return { fort: FELD_AUS + (t0 + t1) / 2 * spanne, quer: Math.abs(quer) < 0.005 ? 0 : quer,      // nur jenseits der Bahnenden
             hoch: Math.max(BAHN_UNTEN, Math.min(BAHN_OBEN, 1 - 2 * ry)) * szene3dHalb(q.z) - q.y };
  }
  function orbitZielAuswahl() {
    var alle = probe ? shuttles.concat([probe]) : shuttles;
    if (hervor) {
      var gewaehlt = alle.filter(function (s) { return s.kennung === hervor; })[0];
      if (gewaehlt) { return gewaehlt.kennung === "probe" || imAktivenOrbit(gewaehlt) ? gewaehlt : null; }
    }
    return probe || null;      // #423: Ohne Auswahl fliegt nichts
  }
  szene3d = szene3dBauen();

  // #517: Schauflug. Das Demo-Shuttle nutzt Start, Kehre und Landung der echten, steht aber nur während des Zeichnens in der Liste.
  // Zähler, Klicks, Listen und Server sehen es deshalb nie.
  var demo = null, DEMO_FLUG = [[0.66, 0.30], "kreis", [0.20, -0.22], [0.52, 0.12], "kreis", [0.30, 0.34], [0.80, 0]];
  function demoStarten(jetzt) {
    if (demo) { demoEnde("Demo beendet"); return; }
    if (startRuhe()) { tickerZeigen("Demo braucht Bewegung: bitte in den Einstellungen einschalten"); return; }
    demo = { kennung: "demo", name: "demo", branch: "demo", projekt: "", harness: "", taetig: null, pr: null, ci: "", bereit: true, zustand: "orbit",
             state: "", stateSeit: 0, fort: 0, ziel: 0.22, bahn: 0.44, phase: 1, orbit: orbitNeu(0.44, 0), schritt: 0, uhr: jetzt,
             startZeit: Math.max(jetzt + KLAPPE_DAUER, startFrei) };
    startFrei = demo.startZeit + START_DAUER + ANDOCK_DAUER;
    delete kranFertig[flugKennung(demo)];
    demoKnopf(); tickerZeigen("Demo: Start, Rundflug und Landung");
  }
  function demoEnde(text) {
    demo = null; demoKnopf();
    if (text) { tickerZeigen(text); }
  }
  function demoKnopf() {
    el("demo-knopf").textContent = demo ? "■ Demo beenden" : "▶ Demo";
    el("demo-knopf").setAttribute("aria-pressed", String(!!demo));
  }
  function demoWeiter(jetzt) {      // nächste Figur, sobald die letzte ausgeflogen ist
    // Der Schauflug läuft immer in vollem Tempo: Was die Einstellung „langsam“ wegnimmt, kommt hier dazu.
    var faktor = bewegungFaktor(), rest = Math.min(1, Math.max(0, (jetzt - demo.uhr) / 1000)) * (1 - faktor);
    demo.uhr = jetzt;
    for (; faktor > 0 && rest > 0.0001 && demo.startZeit == null && orbitAnflugAktiv(demo.orbit); rest -= 0.1 * faktor) { orbitSchritt(demo, Math.min(0.1, rest / faktor), false); }
    if (kranFertig[flugKennung(demo)]) { delete kranFertig[flugKennung(demo)]; demoEnde("Demo gelandet"); return; }
    if (demo.startZeit != null || demo.zustand === "gelandet" || orbitAnflugAktiv(demo.orbit)) { return; }
    var figur = DEMO_FLUG[demo.schritt++];
    if (!figur) { demo.zustand = "gelandet"; }
    else if (figur === "kreis") { kehreNeu(demo.orbit, demo.fort, demo.fort, 0, true); }
    else { orbitZielSetzen(demo, figur[0], figur[1], 0); }
  }
  el("demo-knopf").addEventListener("click", function () { demoStarten(performance.now()); });

  // Nur was sich wirklich bewegt, braucht viele Bilder. Ein Pull Request, der auf CI oder Merge wartet, gehört nicht dazu:
  // Er hielt die Seite sonst dauerhaft auf höchster Bildrate (#345).
  function inBewegung(sh, jetzt) {
    if (sh.startZeit != null || (orbitAnflugAktiv(sh.orbit) && !bewegungRuhig())) { return true; }
    if (sh.zustand === "gelandet") { return !kranFertig[flugKennung(sh)]; }
    if (sh.pr && Math.abs(sh.ziel - sh.fort) > 0.002) { return true; }      // #431, #558: rückt vor oder verlässt Platz
    return sh.state === "APPROACH_RIGHT" && jetzt - (sh.stateSeit || 0) < 8000;
  }
  var zeichenPause = 16;
  function zeichnen(jetzt) {
    // #345: Bei langen Abständen schläft die Schleife, statt 60-mal je Sekunde nur nachzusehen.
    if (zeichenPause > 60 && !document.hidden) { setTimeout(function () { requestAnimationFrame(zeichnen); }, zeichenPause - 20); }
    else { requestAnimationFrame(zeichnen); }
    if (document.hidden) { return; }
    if (demo) { demoWeiter(jetzt); }
    var echte = shuttles;
    if (demo) { shuttles = echte.concat([demo]); }
    try { bildZeichnen(jetzt); } finally { shuttles = echte; }
  }
  function bildZeichnen(jetzt) {
    // Adaptives Frame-Pacing (#169, #345): Abstände in bildAbstand, bei Interaktion, Flug oder Landung 60 FPS.
    var schnell = anrufAktiv || (jetzt - (maus.bewegt || 0) < 1200) || klappeBewegt(jetzt) || shuttles.some(function (sh) { return inBewegung(sh, jetzt); }) ||
      (!!probe && orbitAnflugAktiv(probe.orbit));   // #342: Anflug fluessig mit 60 FPS, Ruhe bleibt bei 30
    var dtS = Math.min(0.1, Math.max(0.008, (jetzt - (letztes || jetzt)) / 1000));
    var echtS = Math.min(1, Math.max(0, (jetzt - (letztes || jetzt)) / 1000));   // Landung in echter Zeit, auch bei wenigen Bildern
    zeichenPause = bildAbstand(schnell, sparWahl(), document.hasFocus(), bewegungRuhig());
    if (jetzt - letztes < zeichenPause - (zeichenPause > 60 ? 20 : 0)) { return; }
    letztes = jetzt;
    wellenformZeichnen(jetzt);

    var dpr = pixelDichte();
    if (cv.width !== Math.round(innerWidth * dpr) || cv.height !== Math.round(innerHeight * dpr)) {
      cv.width = Math.round(innerWidth * dpr); cv.height = Math.round(innerHeight * dpr);
    }
    var w = cv.width, h = cv.height, b = bereich();
    var betrieb = false, alle = shuttles;
    if (probe) {
      var vorher = probe.fort;
      if (orbitAnflugAktiv(probe.orbit)) {
        orbitSchritt(probe, dtS, false);
      } else {
        probe.fort = probeFest >= 0 ? probeFest : ((jetzt - start) / 26000) % 1;
        orbitSchritt(probe, dtS, false);
      }
      if (probe.fort < vorher) { vorher = 0; }
      if ((vorher < FELD_AUS) !== (probe.fort < FELD_AUS) || (vorher < FELD_EIN) !== (probe.fort < FELD_EIN)) { blitz = 1; }
      if (probe.fort < FELD_AUS || probe.fort > FELD_EIN) { betrieb = true; }
      alle = shuttles.concat([probe]);
    }
    alle.forEach(function (sh) { if (sh.kennung !== "probe") { zustandWeiter(sh, jetzt); } });
    rampeRegeln(alle, jetzt);
    var rampe = rampenSchiff(alle);
    shuttles.forEach(function (sh) {
      var leer = sh.zustand !== "gelandet" && ohneTreibstoff(sh.harness);
      sh.abflug = null; sh.orbitAnteil = 1;
      if (sh.startZeit != null) {
        var t = (jetzt - sh.startZeit) / START_DAUER;
        if (startRuhe() || leer || sh.zustand === "gelandet" || t >= 1) {
          sh.fort = (startRuhe() || leer || t > 2) ? sh.ziel : 0.22;
          sh.startZeit = null;
          if (t >= 1 && t < 1.5) { sh.ankunft = jetzt; }
        } else {
          sh.abflug = Math.max(0, t);
          sh.orbitAnteil = weich((t - 0.78) / 0.22);
          sh.fort = 0.22 * weich(t / 0.76);
          sh.orbit.progress = sh.fort;
          return;
        }
      }
      // #423, #558: Vorwärts im Orbit; bei zurückgenommener Landefreigabe ruhig zurück vor das Schild.
      var ziel = sh.zustand === "gelandet" ? 1 : Math.max(sh.ziel, sh.rueckkehr ? 0 : Math.min(sh.fort, IM_HANGAR));
      var vorher = sh.fort;
      if (sh.orbit && sh.orbit.kehre) { orbitSchritt(sh, dtS, leer); }      // auch vor der Landung erst zu Ende fliegen
      else if (sh.zustand === "gelandet") {
        var bis = sh === rampe && !(sh.orbit && sh.orbit.seite > 0.05) ? 1 : Math.max(sh.fort, 0.86);      // #546: erst zurück über den Platz, dann aufsetzen
        sh.fort = startRuhe() ? 1 : Math.min(bis, sh.fort + echtS * (sh.fort < FELD_EIN ? 0.1 : 0.055));
      } else if (orbitAnflugAktiv(sh.orbit)) {
        orbitSchritt(sh, dtS, leer);
      } else {
        // #240: laufende Arbeit kreist weiter - am Ziel in den Kreis, unten zurueck nach links, wieder hoch.
        var kreist = !sh.bereit && sh.zustand !== "gelandet" && sh.ci !== "rot" && !leer;
        if (kreist && sh.fort > 0.999) {
          sh.fort += dtS * 0.18 * bewegungFaktor();
          if (sh.fort >= 2) { sh.fort = 0.01; }
        } else if (startRuhe() && sh.pr) { sh.fort = ziel; }
        else if (!leer || sh.pr) {      // Vorrücken und Rückkehr vor das Schild gelten auch im Limit
          if (ziel < sh.fort) {
            sh.fort += Math.max((ziel - sh.fort) * (1 - Math.exp(-echtS * 1.6)), -echtS * 0.08);
          } else {
            sh.fort += Math.min((ziel - sh.fort) * (1 - Math.exp(-echtS * 1.2)), echtS * 0.055);
          }
          if (Math.abs(ziel - sh.fort) < 0.0005) { sh.fort = ziel; }
        }
        orbitSchritt(sh, dtS, leer);
      }
      if ((vorher < FELD_AUS) !== (sh.fort < FELD_AUS) || (vorher < FELD_EIN) !== (sh.fort < FELD_EIN)) { blitz = 1; }
      if ((sh.fort < FELD_AUS || sh.fort > FELD_EIN) && Math.abs(ziel - sh.fort) > 0.002) { betrieb = true; }
    });

    if (hangarFotoBereit) {
      var sk = Math.max(w / hangarBild.naturalWidth, h / hangarBild.naturalHeight);
      var dw = hangarBild.naturalWidth * sk, dh = hangarBild.naturalHeight * sk;
      var gx = (w - dw) * 0.5, gy = 0;
      cx.drawImage(hangarBild, gx, gy, dw, dh);
      var maxUnten = b.dock && b.dock.y > 120 * dpr ? b.dock.y - 6 * dpr : h * 0.45;
      var fbY = Math.max(10 * dpr, gy + dh * 0.08);
      var fbH = Math.max(110 * dpr, Math.min(dh * 0.39, maxUnten - fbY));
      var fb = {
        x: gx + dw * 0.16, y: fbY, w: dw * 0.68, h: fbH,
        start: { x: Math.max(8 * dpr, gx + dw * 0.015), y: fbY + fbH * 0.42, w: dw * 0.135, h: fbH * 0.54 },
        lande: { x: Math.min(w - dw * 0.145, gx + dw * 0.85), y: fbY + fbH * 0.42, w: dw * 0.135, h: fbH * 0.54 },
        dock: b.dock
      };
      cx.save();
      cx.beginPath();
      fensterKante(fb).forEach(function (p, i) { cx[i ? "lineTo" : "moveTo"](fb.x + p[0], fb.y + p[1]); });
      cx.closePath(); cx.clip();
      var sa = 0.025 + 0.018 * Math.sin(jetzt / 800) + blitz * 0.22;
      cx.fillStyle = "rgba(105,195,255," + sa.toFixed(3) + ")"; cx.fillRect(fb.x, fb.y, fb.w, fb.h);
      alle.forEach(function (sh) { kondensstreifenZeichnen(fb, sh, dpr, hoverShuttle === sh); });
      alle.forEach(function (sh) { if (sh.fort > FELD_AUS && sh.fort < FELD_EIN && !szene3d) { shuttleMalen(sh, fb, jetzt, dpr); } });
      cx.restore();
      blitz *= 0.91;
      var gelandetF = 0;
      alle.forEach(function (sh) {
        if (sh.fort <= FELD_AUS || sh.fort >= FELD_EIN) {
          if (sh.fort >= 0.999) { sh.platz = gelandetF++; }
          shuttleMalen(sh, fb, jetzt, dpr);
        }
      });
      var belegtF = plakettenHindernisse(dpr, alle);
      plakettenAuswahl(alle).forEach(function (sh) { funkspruchPlakette(sh, dpr, w, belegtF); });
    } else {
      weltraumZeichnen(b, w, h);
      // Flugbahnen bleiben im Panoramafenster (#185): Start und Landung an den Fensterkanten,
      // nicht in der Halle. Die DOM-Buchten bleiben fuer die Beschriftung bestehen.
      b.start = { x: b.x + b.w * 0.01, y: b.y + b.h * 0.30, w: b.w * 0.12, h: b.h * 0.66 };
      b.lande = { x: b.x + b.w * 0.87, y: b.y + b.h * 0.30, w: b.w * 0.12, h: b.h * 0.66 };
      cx.save(); cx.beginPath(); cx.rect(b.x, b.y, b.w, b.h); cx.clip();
      alle.forEach(function (sh) { kondensstreifenZeichnen(b, sh, dpr, hoverShuttle === sh); });
      alle.forEach(function (sh) { if (sh.fort > FELD_AUS && sh.fort < FELD_EIN && !szene3d) { shuttleMalen(sh, b, jetzt, dpr); } });
      cx.restore();
      halleZeichnen(b, w, h, dpr, jetzt, betrieb);
      feldZeichnen(b, dpr, jetzt);

      var gelandetN = 0;
      alle.forEach(function (sh) {
        if (sh.fort <= FELD_AUS || sh.fort >= FELD_EIN) {
          if (sh.fort >= 0.999) { sh.platz = gelandetN++; }
          shuttleMalen(sh, b, jetzt, dpr);
        }
      });
      pultZeichnen(b, h, dpr);
      var belegtN = plakettenHindernisse(dpr, alle);
      plakettenAuswahl(alle).forEach(function (sh) { funkspruchPlakette(sh, dpr, w, belegtN); });
    }
    if (szene3d) { szene3dZeichnen(jetzt, fb || b, alle, dpr); }
    ladeshuttleZeichnen(fb || b, dpr, jetzt);
    markierungZeichnen(jetzt, dpr);
  }
  function imAktivenOrbit(sh) {
    return sh.zustand !== "gelandet" && sh.abflug == null &&
      sh.fort > FELD_AUS && sh.fort < FELD_EIN;
  }
  function shuttleGetroffen(sh, x, y, dpr) {
    return (imAktivenOrbit(sh) || schwebt(sh)) && sh.px != null && sh.py != null &&
      Math.hypot(sh.px - x, sh.py - y) < (schwebt(sh) ? 120 : 26) * dpr;
  }
  function shuttleMalen(s, b, jetzt, dpr) {
    var p = bahnPunkt(b, s, s.fort), p2 = bahnPunkt(b, s, Math.min(s.fort + 0.01, 1));
    var imLimit = !s.bereit && ohneTreibstoff(s.harness);
    // #194: im Hangar steht kein Shuttle - sichtbar erst knapp hinter der Fensterkante.
    if (s.state !== "CRANE_EXIT" && s.fort <= FELD_AUS + 0.001) { s.px = -9999; s.py = -9999; return; }
    if ((s.zustand === "gelandet" || s.zustand === "schild") && s.fort >= FELD_EIN) {
      var park = hangarPlatz(b,dpr,true);
      var start = orbitUebergang(b,s,FELD_EIN,dpr);
      var t = (s.fort - FELD_EIN) / (1 - FELD_EIN);
      var anflug = weich(t), abfahrt = 0;
      if (s.state === "CRANE_EXIT") {
        abfahrt = startRuhe() ? 1 : Math.min(1, Math.max(0, (jetzt - s.stateSeit) / KRAN_DAUER));
      }
      var breite = park.breite, fern = Math.min(breite * 0.45, (szene3d ? 36 : 63) * dpr);
      var groesse = breite / (1 + (breite / fern - 1) * (1 - anflug));
      var naehe = abfahrt * abfahrt;
      groesse *= 1 + 1.6 * naehe;      // #435: fliegt an uns vorbei nach hinten rechts, ohne Anheben
      s.heckHoehe = groesse * 0.18;
      s.px = start.x + (park.x - start.x) * weich(t / 0.72) + breite * 2.5 * naehe;
      s.py = start.y + (park.y - start.y) * weich((t - 0.18) / 0.82) + breite * 0.14 * naehe;
      if (s.zustand === "schild" && !startRuhe()) { s.py += Math.sin(jetzt / 1100 + s.phase) * 2 * dpr; }      // schwebt über dem Platz
      var warte = warteVersatz(b, dpr, park, (s.orbit && s.orbit.seite) || 0);
      s.px -= warte.x; groesse /= warte.tiefe;
      var flug = szene3d && hangarHolen() ? landeFlug(park, orbitAnschluss(b,s,FELD_EIN,dpr), t, abfahrt, warte) : null, boden = park.boden, versatz = 0;
      if (flug) {
        versatz = s.zustand === "schild" && !startRuhe() ? Math.sin(jetzt / 1100 + s.phase) * 2 * dpr : 0;
        groesse = breite / flug.tiefe; boden = flug.boden;
        s.heckHoehe = groesse * 0.18; s.px = flug.x; s.py = flug.y + versatz;
      }
      hangarSchatten(s.px,boden,groesse,(s.zustand === "schild" ? 0.35 * weich((t-0.3)/0.3) : weich((t-0.7)/0.3))*(1-weich(abfahrt)));
      if (flug) { raumMalen(flug, versatz, 0, lichtFarbe(s), t >= 1 && !abfahrt ? "lande" : ""); }
      else { shuttleRumpf(s.px,s.py,groesse,weich((t-0.5)*2),0,0,true,lichtFarbe(s)); }
      return;
    }
    if (s.fort > FELD_AUS && s.fort < FELD_EIN) {
      p.y += Math.sin(jetzt / (imLimit ? 1350 : 700) + s.phase) * (imLimit ? 5.0 : 2.5) * dpr;
    }
    // #194: Flugrichtung aus dem Unterschied zweier Bahnpunkte - gilt auch auf dem Rueckweg (fort 1..2).
    var vorne = bahnPunkt(b, s, Math.min(s.fort + 0.01, 2));
    var hinten = bahnPunkt(b, s, Math.max(0, s.fort - 0.01));
    var ddx = vorne.x - hinten.x, ddy = vorne.y - hinten.y;
    if (s.letzterPunkt && Math.hypot(p.x-s.letzterPunkt.x,p.y-s.letzterPunkt.y) > 0.01) {
      ddx = p.x-s.letzterPunkt.x; ddy = p.y-s.letzterPunkt.y;
    }
    s.letzterPunkt = {x:p.x,y:p.y};
    var winkel = (Math.abs(ddx) + Math.abs(ddy) < 0.001) ? 0 : Math.atan2(ddy, ddx);
    if (s.abflug != null) { cx.globalAlpha = s.orbitAnteil; }
    shuttleZeichnen(p, s, jetzt, dpr, winkel, hoverShuttle === s);
    cx.globalAlpha = 1;
    s.px = p.x; s.py = p.y;
  }

  var orbitZiehen = null;      // #423: gegriffenes Shuttle; es fliegt erst nach dem Loslassen
  var ziehWeg = null;          // #602: { x0, y0, x, y, weit } in Bildschirmpunkten, für Finger und Maus
  function hinfliegen(sh, x, y) {
    var ziel = sh && orbitZielPunkt(x, y, sh);
    if (!ziel) { return false; }
    maus.bewegt = performance.now();
    orbitZielSetzen(sh, ziel.fort, ziel.hoch, ziel.quer);
    platzMerken(flugKennung(sh), sh.orbit);
    if (sh.kennung !== "probe") { hervor = markiert = sh.kennung; }
    karteZu = true; hoverShuttle = null; kurzinfoAktualisieren();      // freie Sicht auf den Flug
    if (!el("detailkarte").classList.contains("steuerung")) { detailZeigen(null); }
    return true;
  }
  function ziehStart(x, y) {
    var dpr = pixelDichte();
    orbitZiehen = shuttles.filter(function (sh) { return imAktivenOrbit(sh) && shuttleGetroffen(sh, x * dpr, y * dpr, dpr); })[0] || null;
    ziehWeg = orbitZiehen ? { x0: x, y0: y, x: x, y: y, weit: false } : null;
  }
  function ziehBewegen(x, y) {
    if (!ziehWeg) { return; }
    ziehWeg.x = x; ziehWeg.y = y; maus.bewegt = performance.now();
    if (!ziehWeg.weit && Math.hypot(x - ziehWeg.x0, y - ziehWeg.y0) > 12) {
      ziehWeg.weit = true; karteZu = true; hoverShuttle = null; kurzinfoAktualisieren();
    }
  }
  // Ein Wisch erzeugt im Browser keinen Klick. Ein kurzes Tippen läuft weiter über den Klick.
  window.addEventListener("touchstart", function (e) {
    orbitZiehen = null; ziehWeg = null;
    if (e.touches.length !== 1 || (e.target && e.target.closest && e.target.closest("#konsole, #anmelden, #nachtrag, #kurzinfo"))) { return; }
    ziehStart(e.touches[0].clientX, e.touches[0].clientY);
  }, { passive: true });
  window.addEventListener("touchmove", function (e) {
    if (!ziehWeg) { return; }
    if (e.touches.length !== 1) { orbitZiehen = null; ziehWeg = null; return; }
    if (e.cancelable) { e.preventDefault(); }      // sonst rollt die Seite unter dem Finger
    ziehBewegen(e.touches[0].clientX, e.touches[0].clientY);
  }, { passive: false });
  window.addEventListener("touchend", function (e) {
    var sh = orbitZiehen, weg = ziehWeg; orbitZiehen = null; ziehWeg = null;
    if (!sh || !weg || !weg.weit) { return; }
    if (e.cancelable) { e.preventDefault(); }
    hinfliegen(sh, weg.x, weg.y); dockZeigen();
  }, { passive: false });
  window.addEventListener("touchcancel", function () { orbitZiehen = null; ziehWeg = null; });
  window.addEventListener("mousedown", function (e) {
    if (e.target && e.target.closest && e.target.closest("#konsole, #anmelden, #nachtrag, #kurzinfo")) { return; }
    ziehStart(e.clientX, e.clientY);
  });
  window.addEventListener("mousemove", function (e) {
    if (ziehWeg && e.buttons === 0) { orbitZiehen = null; ziehWeg = null; }      // außerhalb des Fensters losgelassen
    if (ziehWeg) { ziehBewegen(e.clientX, e.clientY); if (ziehWeg.weit) { return; } }
    if (e.target && e.target.closest && e.target.closest("#kurzinfo")) { return; }      // #602: nicht unter dem Finger neu bauen
    var dpr = pixelDichte();
    maus.x = e.clientX * dpr; maus.y = e.clientY * dpr; maus.cx = e.clientX; maus.cy = e.clientY;
    maus.bewegt = performance.now();
    if (e.target && e.target.closest && e.target.closest("#konsole, #anmelden, #nachtrag")) {
      hoverShuttle = null;
    } else {
      var treffer = null;
      shuttles.forEach(function (sh) { if (shuttleGetroffen(sh, maus.x, maus.y, dpr)) { treffer = sh; } });
      if (!treffer) {
        shuttles.forEach(function (sh) {
          var p = sh.plakette;
          if (!p || !(imAktivenOrbit(sh) || schwebt(sh))) { return; }
          if (maus.x >= p.x && maus.x <= p.x + p.w && maus.y >= p.y && maus.y <= p.y + p.h) { treffer = sh; }
        });
      }
      hoverShuttle = treffer;
    }
    kurzinfoAktualisieren();
  });
  window.addEventListener("click", function (e) {
    if (e.target && e.target.closest && e.target.closest("#konsole, #anmelden, #nachtrag")) { return; }
    var dpr = pixelDichte(), x = e.clientX * dpr, y = e.clientY * dpr, treffer = null;
    shuttles.forEach(function (sh) { if (shuttleGetroffen(sh, x, y, dpr)) { treffer = sh; } });
    var gegriffen = orbitZiehen, gezogen = !!ziehWeg && ziehWeg.weit; orbitZiehen = null; ziehWeg = null;
    if (gezogen && gegriffen) { hinfliegen(gegriffen, e.clientX, e.clientY); dockZeigen(); return; }      // auch über einem anderen Shuttle
    if (!treffer) {
      if (hinfliegen(gegriffen || orbitZielAuswahl(), e.clientX, e.clientY)) { return; }
    }
    var zweiter = !!treffer && markiert === treffer.kennung && !karteZu;
    karteZu = false;
    hervor = markiert = treffer ? treffer.kennung : null;
    dockZeigen();
    if (!zweiter) { kurzinfoAktualisieren(); return; }
    if (treffer) {
      hoverShuttle = null; markiert = null; kurzinfoAktualisieren();      // #451: verdeckt sonst die Karte
      var daten = arbeitDetail(treffer);
      if (treffer.zustand === "gelandet") { daten.issue = null; daten.zeilen = daten.zeilen.filter(function (z) { return !/^(Lage|Es fehlt):/.test(z); }); }
      daten.zeilen.push("Zustand: " + (imHangar(treffer) ? "Im Hangar · setzt nach dem Merge auf" : schwebt(treffer) ? "Fliegt in den Hangar" : ZUSTAND_TEXT[treffer.state] || "-"));
      daten.gelandet = treffer.zustand === "gelandet" && treffer.fort >= 0.999 && treffer.worktreeVorhanden;
      if (treffer.pr) { daten.url = treffer.pr.url; }
      if (treffer.state === "IN_ORBIT" && !ohneTreibstoff(treffer.harness)) { daten.runde = treffer.kennung; }
      detailZeigen(daten);
      var k = document.querySelector('[data-kennung="' + treffer.kennung.replace(/"/g, "") + '"]');
      if (k) { k.scrollIntoView({ block: "nearest", behavior: "smooth" }); }
    }
  });

  // --- Orbi (Superagent) -------------------------------------------------------------------------
  var WEG_TEXT = { lokal: "lokal gelesen", planer: "Planer", bestaetigung: "Bestätigung", sperre: "Datenschutz-Sperre",
                   llm: "Sprachmodell" };
  function blase(text, wer, info, zeitIso) {
    var b = knoten("div", undefined, el("orbi-liste"), "blase " + wer);
    knoten("span", uhrzeit(zeitIso), b, "zeit");
    b.appendChild(document.createTextNode(text));
    if (info) { knoten("div", info, b, "weg"); }
    el("orbi-liste").scrollTop = el("orbi-liste").scrollHeight;
    return b;
  }
  function wegInfo(d) {
    if (d.weg === "lokal" && ["orbitstatus", "ueberblick", "fortsetzen", "durchgang", "bedienen"].indexOf(d.intent) >= 0) return "Direkt aus der Leitwarte";
    var teile = [d.antwortgeber, d.ersatz, "Weg: " + (WEG_TEXT[d.weg] || d.weg || "?") + (d.intent && d.intent !== "-" ? " (" + d.intent + ")" : "")];
    (d.schritte || []).forEach(function (s) { teile.push("Werkzeug " + s.werkzeug + (s.ergebnis ? ": " + s.ergebnis : "")); });
    return teile.filter(Boolean).join(" · ");
  }
  // #430: worauf sich die Antwort stützt. Der Chatbeitrag kommt erst auf Klick, über denselben Weg wie das Mitlesen.
  function quellenZeigen(b, quellen) {
    if (!quellen || !quellen.length) { return; }
    var auf = knoten("details", undefined, b, "quellen");
    knoten("summary", "Quellen (" + quellen.length + ")", auf);
    quellen.forEach(function (q) {
      knoten("b", q.titel, auf);
      (q.zeilen || []).forEach(function (z) { knoten("div", z, auf); });
      if (q.url) { var a = knoten("a", "auf GitHub öffnen", auf); a.href = q.url; a.target = "_blank"; a.rel = "noopener"; }
      if (!q.chat) { return; }
      var platz = knoten("div", undefined, auf), k = knoten("button", "Letzten Beitrag zeigen", platz);
      k.type = "button";
      k.addEventListener("click", async function () {
        k.disabled = true;
        try {
          var r = await fetch("/api/chat/mitlesen?thema=" + encodeURIComponent(q.chat), { headers: { Authorization: "Bearer " + token() } });
          var d = await r.json(), letzter = (d.beitraege || []).filter(function (x) { return x.rolle === "agent"; }).pop();
          leeren(platz);
          platz.textContent = letzter ? letzter.text.slice(0, 600) + (letzter.text.length > 600 ? " …" : "") : d.grund || d.fehler || "Kein Beitrag lesbar.";
        } catch (e) { k.disabled = false; k.textContent = "Nicht erreichbar, noch einmal"; }
      });
    });
  }
  // #430: Das Gespräch bleibt nach dem Neuladen der Seite stehen (letzte zehn Wechsel seit dem Start von OrbitDesk).
  var verlaufGeladen = false, verlaufTexte = {};
  async function verlaufLaden() {
    if (!token() || verlaufGeladen) { return; }
    verlaufGeladen = true;
    try {
      var r = await fetch("/api/orbi/verlauf", { headers: { Authorization: "Bearer " + token() } });
      if (!r.ok) { verlaufGeladen = false; return; }
      var d = await r.json(), liste = el("orbi-liste"), erste = liste.firstChild;
      (d.verlauf || []).forEach(function (e) {
        verlaufTexte[e.aeusserung] = verlaufTexte[e.antwort] = true;
        [blase(e.aeusserung, "ich", "", e.zeit), e.antwort && blase(e.antwort, "orbi", "", e.zeit)].forEach(function (b) {
          if (b && erste) { liste.insertBefore(b, erste); }
        });
      });
    } catch (e) { verlaufGeladen = false; }
  }
  var wechselGesehen = {}, ersterWechsel = true;
  function wechselMelden(liste) {
    var neu = liste.filter(function (w) {
      var k = w.zeit + "|" + w.thema + "|" + w.entscheidung + "|" + w.vorgang;
      if (wechselGesehen[k]) { return false; }
      wechselGesehen[k] = true; return true;
    });
    if (ersterWechsel) { neu = neu.slice(-5); ersterWechsel = false; }
    neu.forEach(function (w) {
      blase("⇄ " + w.thema + " · " + w.entscheidung + (w.grund ? " · " + w.grund : ""), "orbi wechsel", "", w.zeit);
    });
  }
  function logLaden() {
    fetch("/api/orbi/verlauf", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        var log = el("orbi-log"); leeren(log);
        (d.traces || []).slice().reverse().forEach(function (t) {
          var z = knoten("div", undefined, log, "trace");
          knoten("b", datum(t.zeit) + " ", z);
          z.appendChild(document.createTextNode([t.quelle, (t.brain_provider || "-") + "/" + (t.brain_modell || "-"),
            "Ergebnis " + (t.ergebnis || "-"), t.erkanntes_werkzeug ? "Werkzeug " + t.erkanntes_werkzeug : "",
            t.brain_ms != null ? "Denken " + t.brain_ms + " ms" : "", "Zeichen " + (t.zeichen_eingabe || 0) + "→" +
            (t.zeichen_ausgabe || 0)].filter(Boolean).join(" · ")));
        });
        if (!(d.traces || []).length) { knoten("div", "Noch keine Einträge.", log); }
      })
      .catch(function () {});
  }
  function reiter(log) {
    el("orbi-liste").classList.toggle("hidden", log); el("orbi-log").classList.toggle("hidden", !log);
    el("reiter-chat").classList.toggle("an", !log); el("reiter-log").classList.toggle("an", log);
    if (log) { logLaden(); }
  }
  var gesehen = {};
  var hinweiseLaeuft = false, hinweiseBekannt = false;
  function hinweiseLaden() {
    if (!token() || hinweiseLaeuft) { return; }   // #357: gestapelte Abfragen hielten Orbis Fragen auf
    hinweiseLaeuft = true;
    fetch("/api/orbi/hinweise", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.ok ? r.json() : { hinweise: [] }; })
      .then(function (d) {
        var neue = [];
        (d.hinweise || []).slice().reverse().forEach(function (h) {
          if (gesehen[h.kennung]) { return; }
          gesehen[h.kennung] = true;
          neue.push(h.text);
          var b = blase(h.text, "orbi hinweis", "Hinweis · " + h.art);
          if (h.link) {
            var a = knoten("a", "auf GitHub öffnen", b); a.href = h.link; a.target = "_blank"; a.rel = "noopener";
          }
        });
        if (hinweiseBekannt) {      // beim Laden der Seite Altes nicht vorlesen
          neue.slice(-3).forEach(function (t) { vorlesen(t); });
          if (neue.length > 3) { vorlesen("Dazu " + (neue.length - 3) + " weitere Meldungen."); }
        }
        hinweiseBekannt = true;
      })
      .catch(function () {})
      .then(function () { hinweiseLaeuft = false; });
  }
  el("reiter-chat").addEventListener("click", function () { reiter(false); });
  el("reiter-log").addEventListener("click", function () { reiter(true); });
  Array.prototype.forEach.call(document.querySelectorAll("#schnell button"), function (k) {
    k.addEventListener("click", function () { fragen(k.dataset.frage); });
  });
  el("orbi-form").addEventListener("submit", function (e) {
    e.preventDefault();
    var text = el("orbi-text").value.trim();
    if (!text) { return; }
    el("orbi-text").value = "";
    fragen(text);
  });
  // #475: „ja“ gilt nur dem Vorschlag, den dieses Gerät zuletzt gezeigt hat, nicht einem neueren vom anderen Gerät.
  var gezeigterVorschlag = "";
  function fragen(text, vorschlag) {
    reiter(false);
    vorschlag = vorschlag || gezeigterVorschlag;
    if (/^(ja|nein)\b/i.test(text)) {
      gezeigterVorschlag = ""; document.querySelectorAll("#orbi-liste .orbi-ja").forEach(function (alt) { alt.remove(); }); }      // auch getippt beantwortet
    blase(text, "ich");
    var warte = blase("…", "orbi");
    var geduld = setTimeout(function () { warte.lastChild.textContent = "Orbi arbeitet noch …"; }, 10000);
    fetch("/api/orbi/frage", { method: "POST", body: JSON.stringify({ text: text, vorschlag: vorschlag || "keiner" }),
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (x) {
        clearTimeout(geduld);
        if (x.ok && x.d.vorschlag) { gezeigterVorschlag = x.d.vorschlag; }
        el("orbi-liste").removeChild(warte);
        if (!x.ok) { blase("Fehler: " + (x.d.fehler || "unbekannt"), "orbi"); return; }
        var antwort = blase(x.d.antwort || "(keine Antwort)", "orbi", wegInfo(x.d));
        vorlesen(x.d.antwort, true);
        quellenZeigen(antwort, x.d.quellen);
        orbiZeigen(x.d.zeigen, true);
        if (x.d.wartet) { bestaetigen(antwort, x.d.intent === "bedienen" ? "machen" : x.d.zeigen && "speichern", x.d.vorschlag); }      // #428: erst die Vorschau, dann ein Klick
        if (!el("orbi-log").classList.contains("hidden")) { logLaden(); }
        // #301: Bei erfolgloser Erneuerung keinen zweiten externen Abruf auslösen.
        if (x.d.board_veraltet) { signaleLaden(); } else { laden(); }
      })
      .catch(function (err) { clearTimeout(geduld); warte.lastChild.textContent = "Fehler: " + err.message; });
  }
  el("token-ok").addEventListener("click", function () {
    tokenMerken(el("token").value.trim());
    anmeldungZeigen(false); laden(); verlaufLaden(); hinweiseLaden();
  });

  // Einmal-Code aus dem Fragment gegen das Token tauschen (#94), Fragment sofort weg
  function anmeldungAusCode(weiter) {
    var m = /[#&]code=([0-9a-f]{32})/.exec(location.hash || "");
    if (!m) { weiter(); return; }
    try { history.replaceState(null, "", location.pathname); } catch (e) {}
    fetch("/api/anmelden", { method: "POST", body: JSON.stringify({ code: m[1] }),
      headers: { "Content-Type": "application/json" } })
      .then(function (r) { return r.ok ? r.json() : {}; })
      .then(function (d) {
        if (d.token) { tokenMerken(d.token); }
        weiter();
      })
      .catch(function () { weiter(); });
  }

  // --- Live-Anruf (#101): Mikrofon und Lautsprecher am PC, Telefonmodus im Sprachagenten --------
  var ANRUF_TEXT = { verbinden: "📞 Verbinde …", verbunden: "🟢 Verbunden", hoeren: "🟢 Orbi hört zu",
                     denken: "💭 Orbi denkt nach", sprechen: "🔊 Orbi spricht – hört sich dabei nicht selbst",
                     unterbrochen: "✋ Unterbrochen – Orbi hört zu", aufgelegt: "Anruf beendet", bereit: "" };
  var anrufAb = 0, anrufTakt = null, orbiZeigtNr = 0;
  // #439: Worüber Orbi spricht, steht auf dem Bildschirm. Gleiche Nummer heißt: schon gezeigt.
  function nebenOrbi() {      // Gespräch und „Ja“ bleiben frei: die Karte steht rechts neben Orbi
    var k = el("detailkarte"), eltern = k.offsetParent, orbi = el("orbi-liste").getBoundingClientRect();
    if (!eltern || !orbi.width) { return; }
    var rahmen = eltern.getBoundingClientRect(), links = orbi.right + 14, breite = Math.min(560, window.innerWidth - links - 12);
    if (breite < 260) { return; }
    k.classList.add("neben");
    k.style.setProperty("--neben-links", Math.round(links - rahmen.left - eltern.clientLeft) + "px");
    k.style.setProperty("--neben-breite", Math.round(breite) + "px");
  }
  // #475: Orbi öffnet eine Ansicht auf genau dem Gerät, das gefragt hat. Es sind dieselben Wege wie beim Klick.
  function ansichtZeigen(name, zeitraum) {
    function druecken(id) {
      if (!el(id) || !el(id).offsetParent) { blase("Das geht nur am PC selbst.", "orbi"); return; }
      el(id).click();
    }
    function spalteRechts(auf) { if ((el("gelandet-toggle").getAttribute("aria-expanded") === "true") !== auf) { el("gelandet-toggle").click(); } }
    function pult(klein) { if (el("konsole").classList.contains("klein") !== klein) { el("pult-klein").click(); } }
    function allesZu() {
      if (el("kosten-fenster").open) { el("kosten-fenster").close(); }
      if (listenOffen()) { listenSchliessen(); }
      if (!el("fokus").classList.contains("hidden")) { fokusSchliessen(); }
      detailZeigen(null);
    }
    if (/^(kosten|in_arbeit|landeplatz|einstellungen|fragen|zu)$/.test(name)) { allesZu(); }
    if (name === "kosten") {
      if (zeitraum) { kostenZeitraumSetzen(zeitraum); energieZeigen(board && board.kontingente, board && board.abos, board && board.kosten); }
      kostenOeffnen();
    }
    if (name === "in_arbeit" || name === "landeplatz") { listenOeffnen(); listenReiter(name === "in_arbeit" ? "flug" : "schild"); }
    if (name === "einstellungen") { steuerAbrufen(steuerungOeffnen); }
    if (name === "fragen") { el("fragen-knopf").click(); }
    if (name === "aufraeumen" || name === "erledigt") { pult(false); spalteRechts(true); el(name === "erledigt" ? "ge-fertig" : "ge-offen").click(); }
    if (name === "protokoll" || name === "gespraech") { pult(false); reiter(name === "protokoll"); }
    if (name === "terminal") { if (!el("terminal-bereich").classList.contains("auf")) { druecken("terminal-auf"); } }
    if (name === "texte_aus" || name === "texte_an") { texteStellen(name === "texte_aus"); kurzinfoAktualisieren(); }
    if (name === "angekommen_aus" || name === "angekommen_an") { spalteRechts(name === "angekommen_an"); }
    if (name === "pult_klein" || name === "pult_gross") { pult(name === "pult_klein"); }
    if (name === "neu_lesen") { standNeu(); }
    if (name === "messen") { kontingenteMessen(); }
  }
  function orbiZeigen(z, antwort) {
    if (!z || (!antwort && z.nr === orbiZeigtNr)) { return; }
    if (!antwort) { orbiZeigtNr = z.nr; }      // die Nummer zählt nur der Anruf
    if (z.art === "zu") { detailZeigen(null); return; }
    if (z.art === "projekt") { fokusZeigen(z.projekt); return; }
    if (z.art === "ansicht") { ansichtZeigen(z.ansicht, z.zeitraum); return; }
    detailZeigen({ titel: (z.art === "pr" ? "Pull Request #" : "Issue #") + z.nummer + (z.projekt ? " · " + z.projekt : ""),
                   entwurf: z.entwurf, beschreibung: z.entwurf ? null : { art: z.art, nummer: z.nummer } });
    nebenOrbi();
  }
  function anrufZeigen(d) {
    var an = !!d.aktiv, st = el("anruf-stand");
    anrufAktiv = an;
    anrufSpricht = d.zustand === "sprechen";
    el("anruf").classList.toggle("an", an);
    el("anruf").textContent = an ? "🔴 Auflegen" : "📞 Anruf";
    st.classList.toggle("hidden", !an && d.zustand !== "aufgelegt");
    st.classList.toggle("spricht", d.zustand === "sprechen");
    st.textContent = (ANRUF_TEXT[d.zustand] || d.zustand || "") + (d.info && !ANRUF_TEXT[d.zustand] ? " · " + d.info : "");
    (d.zeilen || []).forEach(function (z) {
      anrufAb = Math.max(anrufAb, z.nr);
      if (verlaufTexte[z.text]) { delete verlaufTexte[z.text]; return; }      // steht nach dem Neuladen schon im Verlauf
      blase(z.text, z.wer === "du" ? "ich" : "orbi", z.wer === "du" ? "🎙 gesprochen" : "🔊 Anruf", z.zeit);
    });
    if (an) { orbiZeigen(d.zeigen); }
    if (an && !anrufTakt) { anrufTakt = setInterval(anrufAbholen, 1000); }
    if (!an && anrufTakt) { clearInterval(anrufTakt); anrufTakt = null; laden(); }
  }
  function anrufAbholen() {
    fetch("/api/orbi/anruf?ab=" + anrufAb, { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) { if (d) { anrufZeigen(d); } })
      .catch(function () {});
  }
  el("anruf").addEventListener("click", function () {
    reiter(false);
    var aktion = el("anruf").classList.contains("an") ? "ende" : "start";
    fetch("/api/orbi/anruf", { method: "POST", body: JSON.stringify({ aktion: aktion }),
      headers: { Authorization: "Bearer " + token(), "Content-Type": "application/json" } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (x) {
        if (!x.ok) { blase("Anruf: " + (x.d.fehler || "nicht möglich"), "orbi hinweis"); return; }
        anrufZeigen(x.d);
      })
      .catch(function (err) { blase("Anruf: " + err.message, "orbi hinweis"); });
  });

  // --- Vorlesen (#525): mit der Stimme des Geräts, ohne Internet und ohne Kosten ---------------------
  var vorlesenAn = false;
  try { vorlesenAn = localStorage.getItem("orbitdesk-vorlesen") === "1"; } catch (e) {}
  function sprechbar(text) {
    return String(text || "").replace(/https?:\/\/\S+/g, "").replace(/#(\d+)/g, "Nummer $1")
      .replace(/[*_`>|]|[\u2190-\u2BFF\uFE0F]|[\uD83C-\uD83E][\uDC00-\uDFFF]/g, " ").replace(/\s*\n+\s*/g, ". ").replace(/([.!?:])\s*\./g, "$1").replace(/\s+/g, " ").trim();
  }
  function vorlesen(text, statt) {      // satzweise, sonst brechen manche Browser lange Texte ab
    if (!vorlesenAn || anrufAktiv || diktat || !window.speechSynthesis) { return; }
    if (statt) { speechSynthesis.cancel(); }
    var rein = sprechbar(text), saetze = rein.slice(0, 900).match(/[^.!?]+[.!?]*/g) || [];
    if (rein.length > 900) { if (saetze.length > 1) { saetze.pop(); } saetze.push("Den Rest liest du auf dem Bildschirm."); }
    var stimme = speechSynthesis.getVoices().filter(function (v) { return /^de/i.test(v.lang); }).sort(function (a, b) { return b.localService - a.localService; })[0];
    saetze.forEach(function (satz) {
      var s = new SpeechSynthesisUtterance(satz.trim());
      s.lang = "de-DE";
      if (stimme) { s.voice = stimme; }
      speechSynthesis.speak(s);
    });
  }
  function vorlesenZeigen() {
    var k = el("vorlesen");
    k.classList.toggle("hidden", !window.speechSynthesis);
    k.classList.toggle("an", vorlesenAn);
    k.setAttribute("aria-pressed", String(vorlesenAn));
    k.textContent = vorlesenAn ? "🔊 Vorlesen an" : "🔈 Vorlesen";
  }
  el("vorlesen").addEventListener("click", function () {
    vorlesenAn = !vorlesenAn;
    try { localStorage.setItem("orbitdesk-vorlesen", vorlesenAn ? "1" : "0"); } catch (e) {}
    vorlesenZeigen();
    if (vorlesenAn) { fragen("Was machen alle Projekte?"); } else { speechSynthesis.cancel(); }      // zuerst, was gerade ansteht
  });
  vorlesenZeigen();
  if (!/^(127\.0\.0\.1|localhost)$/.test(location.hostname)) { el("anruf").classList.add("hidden"); }      // der Anruf nutzt das Mikrofon des PCs

  // --- Sprechen statt tippen (#525): aufnehmen, in Text umwandeln, prüfen. Gesendet wird nur von Hand. ---
  var diktat = null, DIKTAT_S = 60;
  function diktatKnopf(text, an) { el("diktat").textContent = text; el("diktat").classList.toggle("an", !!an); }
  function diktatMelden(text) { blase("🎙 " + text, "orbi hinweis"); }
  async function diktatStarten() {
    if (!navigator.mediaDevices || !window.MediaRecorder) { diktatMelden("Das Mikrofon gibt der Browser nur über die gesicherte Adresse frei."); return; }
    var lauf = diktat = { teile: [], abbruch: false };
    if (window.speechSynthesis) { speechSynthesis.cancel(); }
    diktatKnopf("…");
    try { lauf.strom = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } }); }
    catch (e) {
      diktat = null; diktatKnopf("🎙");
      diktatMelden(e.name === "NotAllowedError" ? "Das Mikrofon ist gesperrt. Erlaube es neben der Adresse im Browser." : "Kein Mikrofon gefunden.");
      return;
    }
    lauf.geraet = new MediaRecorder(lauf.strom);
    lauf.geraet.ondataavailable = function (e) { if (e.data.size) { lauf.teile.push(e.data); } };
    lauf.geraet.onstop = function () { diktatFertig(lauf); };
    lauf.start = Date.now();
    lauf.geraet.start();
    diktatKnopf("⏹ 0", true);
    lauf.takt = setInterval(function () {
      var s = Math.floor((Date.now() - lauf.start) / 1000);
      diktatKnopf("⏹ " + s, true);
      if (s >= DIKTAT_S) { diktatStoppen(); }
    }, 250);
  }
  function diktatStoppen() {
    if (!diktat || !diktat.geraet || diktat.geraet.state === "inactive") { return; }
    clearInterval(diktat.takt);
    diktat.geraet.stop();
    diktat.strom.getTracks().forEach(function (t) { t.stop(); });
  }
  async function alsWav(blob) {      // 16 kHz, ein Kanal, 16 Bit: klein genug und überall lesbar
    var raum = new (window.AudioContext || window.webkitAudioContext)(), ton;
    try { ton = await raum.decodeAudioData(await blob.arrayBuffer()); } finally { raum.close(); }
    var um = new OfflineAudioContext(1, Math.max(1, Math.ceil(Math.min(ton.duration, DIKTAT_S) * 16000)), 16000), q = um.createBufferSource();
    q.buffer = ton; q.connect(um.destination); q.start();
    var werte = (await um.startRendering()).getChannelData(0), d = new DataView(new ArrayBuffer(44 + werte.length * 2));
    function wort(ort, t) { for (var i = 0; i < t.length; i++) { d.setUint8(ort + i, t.charCodeAt(i)); } }
    wort(0, "RIFF"); d.setUint32(4, 36 + werte.length * 2, true); wort(8, "WAVEfmt "); d.setUint32(16, 16, true); d.setUint16(20, 1, true); d.setUint16(22, 1, true);
    d.setUint32(24, 16000, true); d.setUint32(28, 32000, true); d.setUint16(32, 2, true); d.setUint16(34, 16, true); wort(36, "data"); d.setUint32(40, werte.length * 2, true);
    for (var i = 0; i < werte.length; i++) { d.setInt16(44 + i * 2, Math.max(-1, Math.min(1, werte[i])) * 32767, true); }
    return d.buffer;
  }
  async function diktatFertig(lauf) {
    diktatKnopf("…");
    try {
      var wav = await alsWav(new Blob(lauf.teile, { type: lauf.geraet.mimeType }));
      lauf.teile = [];
      var r = await fetch("/api/orbi/diktat", { method: "POST", body: wav, headers: { Authorization: "Bearer " + token(), "Content-Type": "audio/wav" } });
      var d = await r.json(), feld = el("orbi-text");
      if (!r.ok) { diktatMelden(d.fehler || "Die Umwandlung hat nicht geklappt."); }
      else { feld.value = (feld.value.trim() + " " + d.text).trim().slice(0, 2000); feld.focus(); }
    } catch (e) { diktatMelden("Die Aufnahme ließ sich nicht umwandeln."); }
    diktat = null; diktatKnopf("🎙");
  }
  el("diktat").addEventListener("click", function () { if (!diktat) { diktatStarten(); } else { diktatStoppen(); } });

  // Auto-Reload nach Server-Neustart (#179): prüft start_id über /api/version, unterbricht nie laufenden Anruf
  var serverStartId = "";
  function versionPruefen() {
    if (!token()) { return; }
    fetch("/api/version", { headers: { Authorization: "Bearer " + token() } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (!d || !d.start_id) { return; }
        if (!serverStartId) { serverStartId = d.start_id; return; }
        if (d.start_id !== serverStartId && !anrufAktiv && !diktat) { location.reload(); }
      })
      .catch(function () {});
  }

  energieZeigen([], [], {});
  anmeldungAusCode(function () { anmeldungZeigen(false); laden(); verlaufLaden().then(anrufAbholen); hinweiseLaden(); versionPruefen(); fragenLaden(); });
  aktivTakt(signaleLaden, 4000);
  setInterval(hinweiseLaden, 60000);
  setInterval(fragenLaden, 60000);
  setInterval(versionPruefen, 15000);
  sparAnwenden();
  requestAnimationFrame(zeichnen);
})();
"""
