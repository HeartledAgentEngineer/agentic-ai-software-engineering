"""#564: Explizite, widerrufbare Zuordnung eines aktiven Chats zu einem Arbeitsauftrag.

Ermöglicht die Zuordnung eines Codex- oder Claude-Chats (auch bei abweichendem Startordner) zu
genau einem laufenden Arbeitsauftrag `(thema, issue, branch, worktree)`.

Schutzgrenzen:
- Keine Aktivität aus dem Besitz allein: Aktivität kommt ausschließlich aus belegter Live-Messung.
- Keine automatische Bindung bei Mehrdeutigkeit oder abweichendem Startordner.
- Keine Chattexte, privaten Pfade, Schlüssel oder echten Sitzungskennungen im technischen Board;
  die Oberfläche sieht nur den undurchsichtigen 16-Zeichen-Verweis (`chat_erkennung.kennung`).
- Andere sensible Themen außerhalb von `leitwarte_technik.NUR_TECHNIK` bleiben vollständig gesperrt.
- Das Öffnen des zugeordneten Originalchats erfolgt serverseitig nur am autorisierten PC.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import chat_erkennung, chat_inspektor, leitwarte_aktivitaet as la, leitwarte_bindung as lb, leitwarte_technik as lt, signale, zustand
from .entscheidungen import atomar_schreiben

_HARNESS_ERLAUBT = frozenset({"Codex", "Claude", "Antigravity"})
_ID_RE = re.compile(r"^[0-9a-f]{16}$")
_UUID_RE = re.compile(r"^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$", re.I)
_TEXTE = {**la.TEXTE, "werkzeug": "nutzt ein Werkzeug", "arbeitet": "arbeitet",
          "lesen": "liest Dateien", "review": "prüft", "pausiert": "pausiert", "beendet": "beendet"}
MAX_KANDIDATEN = 8


class AuftragChatFehler(Exception):
    """Zuordnung nicht eindeutig, ungültig oder nicht zulässig."""


def _datei() -> Path:
    return signale.daten_ordner() / "auftrag_chat.json"


def _thema_erlaubt(thema: str) -> bool:
    norm = lb.projekt(thema)
    if not norm or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", norm):
        return False
    if chat_inspektor.ist_sensibles_thema(norm) and not lt.erlaubt(norm):
        return False
    return True


def _zeit(wert: Any) -> str:
    try:
        dt = datetime.fromisoformat(str(wert))
        return dt.isoformat() if dt.tzinfo else dt.replace(tzinfo=timezone.utc).isoformat()
    except (ValueError, TypeError):
        return ""


def _ziel_pruefen(ziel: Any) -> dict[str, Any]:
    if not isinstance(ziel, dict) or set(ziel) != {"thema", "issue", "branch", "worktree"}:
        raise AuftragChatFehler("Arbeitsauftrag unvollständig.")
    thema = lb.projekt(ziel.get("thema"))
    if not _thema_erlaubt(thema):
        raise AuftragChatFehler("Dieses Projekt darf hier keinen Chat zuordnen.")
    branch = str(ziel.get("branch") or "").strip()
    worktree = str(ziel.get("worktree") or "").strip()
    issue = ziel.get("issue")
    if not branch or branch in ("main", "detached") or not worktree.startswith("wt-"):
        raise AuftragChatFehler("Arbeitszweig oder Arbeitsordner ungültig.")
    if type(issue) is not int or issue <= 0:
        raise AuftragChatFehler("Issue-Nummer fehlt oder ist ungültig.")
    return {"thema": thema, "issue": issue, "branch": branch, "worktree": worktree}


def _lesen_roh() -> dict[str, dict[str, Any]]:
    try:
        daten = json.loads(_datei().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(daten, dict):
        return {}
    sauber: dict[str, dict[str, Any]] = {}
    for key, eintrag in daten.items():
        if not isinstance(eintrag, dict):
            continue
        try:
            ziel = _ziel_pruefen({k: eintrag.get(k) for k in ("thema", "issue", "branch", "worktree")})
        except AuftragChatFehler:
            continue
        harness = str(eintrag.get("harness") or "")
        sitzung = str(eintrag.get("sitzung") or "")
        cid = str(eintrag.get("id") or "")
        if harness not in _HARNESS_ERLAUBT or not _UUID_RE.fullmatch(sitzung) or not _ID_RE.fullmatch(cid):
            continue
        if chat_erkennung.kennung(harness, sitzung) != cid:
            continue
        sauber[ziel["thema"]] = {**ziel, "harness": harness, "sitzung": sitzung, "id": cid,
                                 "gesetzt": _zeit(eintrag.get("gesetzt"))}
    return sauber


def _schreiben(daten: dict[str, dict[str, Any]]) -> None:
    atomar_schreiben(_datei(), json.dumps(daten, ensure_ascii=False, indent=2) + "\n")


def laden() -> dict[str, dict[str, Any]]:
    """Aktuelle explizite Zuordnungen (nur intern auf dem Server nutzen)."""
    return _lesen_roh()


def _kandidat_erlaubt_fuer(k: dict[str, Any], thema: str, worktree: str) -> bool:
    harness = str(k.get("harness") or "")
    sitzung = str(k.get("sitzung") or "")
    if harness not in _HARNESS_ERLAUBT or not _UUID_RE.fullmatch(sitzung):
        return False
    k_thema = lb.projekt(k.get("thema") or "")
    if k_thema:
        if chat_inspektor.ist_sensibles_thema(k_thema) and not lt.erlaubt(k_thema):
            return False
        if k_thema != thema:
            return False
    else:
        # Unverbundene Chats für sensible NUR_TECHNIK-Projekte nur zulassen, wenn sie technisch passen oder leer sind,
        # niemals wenn sie in einem anderen fremden Projekt-Worktree arbeiten.
        k_wt = str(k.get("worktree") or "")
        if k_wt and k_wt != worktree and chat_erkennung._ordner_projekt(k_wt) not in ("", thema):
            return False
    return True


def _kandidat_oeffentlich(k: dict[str, Any], worktree: str) -> dict[str, Any]:
    art = k.get("art") if k.get("art") in _TEXTE else "arbeitet"
    start_wt = str(k.get("start_worktree") or "")
    k_wt = str(k.get("worktree") or "")
    abweichend = (start_wt != worktree) if start_wt else (k_wt != worktree)
    aktiv = bool(k.get("aktiv"))
    return {
        "id": str(k.get("id") or chat_erkennung.kennung(str(k["harness"]), str(k["sitzung"]))),
        "harness": str(k["harness"]),
        "aktiv": aktiv,
        "ruht": not aktiv,
        "zeit": _zeit(k.get("zeit") or k.get("geschrieben")),
        "art": art if aktiv else "beendet",
        "text": _TEXTE[art] if aktiv else "ruht",
        "abweichend": abweichend,
    }


def _platz_passt(platz: dict[str, Any], eintrag: dict[str, Any]) -> bool:
    return (
        lb.projekt(platz.get("thema") or "") == eintrag["thema"]
        and platz.get("worktree") == eintrag["worktree"]
        and platz.get("branch") == eintrag["branch"]
        and platz.get("issue") == eintrag["issue"]
    )


def zuordnen(ziel: dict[str, Any], chat_id: str, *, kandidaten: list[dict[str, Any]],
             plaetze: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Explizite Zuordnung eines Kandidaten-Chats zum laufenden Arbeitsauftrag speichern."""
    sauber_ziel = _ziel_pruefen(ziel)
    if not isinstance(chat_id, str) or not _ID_RE.fullmatch(chat_id):
        raise AuftragChatFehler("Ungültige Chat-Auswahl.")
    thema = sauber_ziel["thema"]
    platz = plaetze.get(thema)
    if not isinstance(platz, dict) or not _platz_passt(platz, sauber_ziel):
        raise AuftragChatFehler("Arbeitsauftrag ist nicht mehr aktuell. Karte neu öffnen.")
    treffer = [k for k in kandidaten
               if str(k.get("id") or chat_erkennung.kennung(str(k.get("harness") or ""), str(k.get("sitzung") or ""))) == chat_id
               and _kandidat_erlaubt_fuer(k, thema, sauber_ziel["worktree"])]
    if len(treffer) != 1:
        raise AuftragChatFehler("Gewählter Chat ist nicht mehr eindeutig verfügbar.")
    k = treffer[0]
    jetzt = datetime.now(timezone.utc).isoformat(timespec="seconds")
    neu = {**sauber_ziel, "harness": str(k["harness"]), "sitzung": str(k["sitzung"]), "id": chat_id, "gesetzt": jetzt}
    with zustand.sperre():
        bestand = _lesen_roh()
        for fremd_thema, eintrag in bestand.items():
            if fremd_thema != thema and eintrag["harness"] == neu["harness"] and eintrag["sitzung"] == neu["sitzung"]:
                raise AuftragChatFehler(f"Dieser Chat ist bereits dem Auftrag {fremd_thema} zugeordnet.")
        bestand[thema] = neu
        _schreiben(bestand)
    return _kandidat_oeffentlich(k, sauber_ziel["worktree"])


def loesen(ziel: dict[str, Any]) -> bool:
    """Explizite Zuordnung für diesen Arbeitsauftrag widerrufen."""
    sauber_ziel = _ziel_pruefen(ziel)
    thema = sauber_ziel["thema"]
    with zustand.sperre():
        bestand = _lesen_roh()
        alt = bestand.get(thema)
        if not alt or any(alt[k] != sauber_ziel[k] for k in ("issue", "branch", "worktree")):
            return False
        del bestand[thema]
        _schreiben(bestand)
    return True


def _live_stand_fuer_eintrag(eintrag: dict[str, Any], kandidaten: list[dict[str, Any]]) -> dict[str, Any] | None:
    for k in kandidaten:
        if k.get("harness") == eintrag["harness"] and k.get("sitzung") == eintrag["sitzung"]:
            return k
    h_kurz = {"antigravity": "agy"}.get(eintrag["harness"].lower(), eintrag["harness"].lower())
    sid = eintrag["sitzung"]
    if h_kurz == "agy":
        stand = chat_inspektor.agent_ausfuehrungs_status("agy", sid, thema=eintrag["thema"])
        laeuft = bool(stand.get("aktiv") or stand.get("status") == "rechnet")
        zeit = _zeit(str(stand.get("zeit") or "").replace(" ", "T"))
        if not laeuft and not zeit:
            return None
        return {
            "id": eintrag["id"],
            "harness": "Antigravity",
            "sitzung": sid,
            "thema": eintrag["thema"],
            "worktree": eintrag["worktree"],
            "start_worktree": eintrag["worktree"],
            "aktiv": laeuft,
            "geschrieben": "",
            "zeit": zeit,
            "art": "arbeitet",
        }
    datei = la.protokoll_finden(h_kurz, sid)
    if datei is None:
        return None
    stand = chat_inspektor.agent_ausfuehrungs_status(h_kurz, sid, thema=eintrag["thema"])
    laeuft = bool(stand.get("aktiv") or stand.get("status") == "rechnet")
    taetigkeit = (la.letzte_taetigkeit(datei) if laeuft else None) or {"art": "arbeitet"}
    try:
        iso_mtime = datetime.fromtimestamp(datei.stat().st_mtime, timezone.utc).isoformat()
    except OSError:
        iso_mtime = ""
    cwd = la.arbeitsordner(datei)
    return {
        "id": eintrag["id"],
        "harness": eintrag["harness"],
        "sitzung": sid,
        "thema": eintrag["thema"],
        "worktree": "",
        "start_worktree": chat_erkennung._einziger(cwd) if cwd else "",
        "aktiv": laeuft,
        "geschrieben": "",
        "zeit": str(stand.get("zeit") or iso_mtime),
        **taetigkeit,
    }


def anwenden(plaetze: dict[str, dict[str, Any]], kandidaten: list[dict[str, Any]], *,
             gelandet_branches: set[str] | None = None, veraltet: bool = False) -> None:
    """Explizite Zuordnungen und sichere technische Kandidaten in `plaetze` eintragen.

    Räumt ungültige/abgeschlossene Zuordnungen automatisch auf. Keine Aktivität aus Besitz allein.
    """
    gelandet = gelandet_branches or set()
    bestand = _lesen_roh()
    entfernen: list[str] = []

    for thema, eintrag in list(bestand.items()):
        platz = plaetze.get(thema)
        if platz is None:
            continue
        if not _platz_passt(platz, eintrag) or eintrag["branch"] in gelandet:
            entfernen.append(thema)
            continue
        live = _live_stand_fuer_eintrag(eintrag, kandidaten)
        if live is None:
            entfernen.append(thema)
            continue
        info = _kandidat_oeffentlich(live, platz["worktree"])
        info["oeffnen"] = info["harness"] in ("Codex", "Claude")
        platz["zugeordnet"] = info
        if veraltet:
            continue
        if info["aktiv"] and info["zeit"]:
            platz.update(status="aktiv", harness=info["harness"], zeit=info["zeit"], art=info["art"],
                         text=info["text"], wartet_seit=_zeit(live.get("wartet_seit")))
        else:
            # Ruhende Sitzung: niemals Aktivität aus Zuordnung oder Besitz ableiten.
            if platz.get("status") != "aktiv" and info["zeit"]:
                platz["zuletzt"] = {"harness": info["harness"], "zeit": info["zeit"], "ruht": True}

    if entfernen:
        with zustand.sperre():
            aktuell = _lesen_roh()
            geaendert = False
            for thema in entfernen:
                if thema in aktuell and aktuell[thema] == bestand.get(thema):
                    del aktuell[thema]
                    geaendert = True
            if geaendert:
                _schreiben(aktuell)

    belegte_ids = {e["id"] for t, e in bestand.items() if t not in entfernen}
    for thema, platz in plaetze.items():
        if not _thema_erlaubt(thema) or platz.get("zugeordnet") or not platz.get("issue") or not platz.get("worktree"):
            continue
        if platz.get("status") not in ("unbekannt", "mehrdeutig"):
            continue
        liste = []
        gesehen: set[str] = set()
        for k in kandidaten:
            if not _kandidat_erlaubt_fuer(k, thema, platz["worktree"]):
                continue
            info = _kandidat_oeffentlich(k, platz["worktree"])
            if info["id"] in belegte_ids or info["id"] in gesehen:
                continue
            gesehen.add(info["id"])
            liste.append(info)
            if len(liste) >= MAX_KANDIDATEN:
                break
        if liste:
            platz["chat_kandidaten"] = liste


def original_chat_sitzung(ziel: dict[str, Any], baeume_lokal: list[dict[str, Any]]) -> tuple[str, str, str]:
    """Serverseitige Auflösung für das Öffnen des zugeordneten Originalchats am autorisierten PC.

    Liefert `(programm, sitzung_uuid, worktree_pfad)` oder wirft `AuftragChatFehler`.
    """
    sauber = _ziel_pruefen(ziel)
    eintrag = _lesen_roh().get(sauber["thema"])
    if not eintrag or any(eintrag[k] != sauber[k] for k in ("issue", "branch", "worktree")):
        raise AuftragChatFehler("Diesem Arbeitsauftrag ist kein Originalchat zugeordnet.")
    treffer = [w.get("pfad", "") for w in baeume_lokal
               if w.get("name") == sauber["worktree"] and w.get("branch") == sauber["branch"]
               and not w.get("gesperrt")]
    if len(treffer) != 1 or not treffer[0] or not Path(treffer[0]).is_dir():
        raise AuftragChatFehler("Arbeitskopie ist nicht mehr eindeutig verfügbar.")
    if eintrag["harness"] not in ("Codex", "Claude"):
        raise AuftragChatFehler(f"{eintrag['harness']}-Chats werden direkt in ihrer App geöffnet.")
    return eintrag["harness"].lower(), eintrag["sitzung"], treffer[0]
