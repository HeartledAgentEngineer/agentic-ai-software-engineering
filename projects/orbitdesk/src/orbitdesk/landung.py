"""Vom grünen Pull Request bis zum Merge (#432): OrbitDesk wacht und weckt, der Chat des Projekts führt zusammen.

Läuft im Takt von `folge_dienst`, ohne Sprachmodell. Gemeldet wird je Pull Request, Commit und Zustand genau einmal: Die
Zeile ist vor dem Versand reserviert und wird danach nie blind wiederholt, auch nicht nach einem Neustart. Geweckt wird
nur bei grüner Prüfung, roter Prüfung und fehlendem main. Alles andere zeigt OrbitDesk nur an. Dieses Modul führt nie
selbst einen Merge aus und wechselt nie das Programm; das macht weiterhin nur die Kaskade.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Callable

from . import chat_inspektor, chat_nachricht, folge_dienst as fd, folgestart as fs, issue_anlegen, leitwarte_daten as ld
from . import leitwarte_bindung as bindung, projekt_folge

SCHEMA = """CREATE TABLE IF NOT EXISTS landung (
    pr INTEGER, stand TEXT, zustand TEXT, projekt TEXT, phase TEXT, text TEXT, empfang TEXT DEFAULT '', nid TEXT DEFAULT '',
    gesehen REAL, gesendet REAL DEFAULT 0, versuche INTEGER DEFAULT 0, jetzt INTEGER DEFAULT 1,
    PRIMARY KEY (pr, stand, zustand))"""
WECKEN = ("gruen", "rot", "main_fehlt")
LANDEN = ("gruen", "main_fehlt")      # immer nur einer zugleich, weil main strikt geschützt ist
RUHE_S = 120.0                        # ein Chat, der selbst auf die Prüfung wartet, macht oft schon weiter
FRIST_S = 1800.0                      # so lange gilt ein Landeplatz, danach heißt keine Regung: der Chat schweigt
ANZEIGE = {"gruen": "Prüfung grün", "rot": "Prüfung rot", "main_fehlt": "main fehlt", "konflikt": "Konflikt mit main",
           "entwurf": "Entwurf", "freigabe_fehlt": "Freigabe fehlt", "pflicht_fehlt": "Pflichtprüfung fehlt",
           "keine_pruefung": "keine Prüfung gefunden"}


def _tabelle(db) -> None:
    db.execute(SCHEMA)


def _zeilen(wo: str = "1=1", werte: tuple = ()) -> list[dict[str, Any]]:
    with fs._db() as db:
        _tabelle(db)
        return [dict(z) for z in db.execute(f"SELECT * FROM landung WHERE {wo}", werte)]


def _setzen(z: dict[str, Any], **felder: Any) -> bool:
    """Ändert genau diese Zeile, aber nur aus der Phase heraus, in der sie gelesen wurde."""
    with fs._db() as db:
        return bool(db.execute(f"UPDATE landung SET {', '.join(f'{k}=?' for k in felder)} WHERE pr=? AND stand=? AND zustand=? AND phase=?",
                               (*felder.values(), z["pr"], z["stand"], z["zustand"], z["phase"])).rowcount)


def _reservieren(z: dict[str, Any], beleg: str, offene: set[int], jetzt: float) -> bool:
    """Landeplatz und Versand in einer Transaktion: Zwei gleichzeitige Takte geben nie zwei Landungen frei."""
    with fs._db() as db:
        if z["zustand"] in LANDEN and offene & {r[0] for r in db.execute(
                "SELECT pr FROM landung WHERE gesendet>? AND zustand IN ('gruen','main_fehlt') AND pr!=?", (jetzt - FRIST_S, z["pr"]))}:
            raise fs.Warten("Ein anderer Pull Request landet gerade")
        # Commit vor dem externen Aufruf: Auch nach einem Absturz geht dieselbe Nachricht nie ein zweites Mal hinaus.
        return bool(db.execute("""UPDATE landung SET phase='versand',empfang=trim(empfang||' '||?),gesendet=?,versuche=versuche+1,
                                  text='Versand noch nicht bestätigt' WHERE pr=? AND stand=? AND zustand=? AND phase='offen'""",
                               (beleg, jetzt, z["pr"], z["stand"], z["zustand"])).rowcount)


def zuruecknehmen(projekt: str) -> None:
    """Schalter aus: Was noch nicht versandt ist, entfällt. Versandtes bleibt als Beleg stehen."""
    with fs._db() as db:
        _tabelle(db)
        db.execute("DELETE FROM landung WHERE projekt=? AND phase IN ('offen','gemeldet') AND zustand!='aufgabe' AND versuche=0", (projekt,))


def projekt_von(p: dict[str, Any]) -> str:
    return bindung.projekt(ld.projekt_aus_branch(p.get("branch", "")))


def _erlaubt(p: dict[str, Any], freigaben: dict[str, str]) -> bool:
    projekt = projekt_von(p)
    return (projekt in freigaben and p.get("fremd") is False and p.get("ziel") == "main"
            and bool(re.fullmatch("[0-9a-f]{40}", str(p.get("oid") or "")))
            and not chat_inspektor.ist_sensibles_thema(projekt) and not ld._sensibel(ld.projekt_aus_branch(p.get("branch", ""))))


def erfassen(prs: list[dict[str, Any]], freigaben: dict[str, str], jetzt: float) -> None:
    """Hält den Zustand jedes freigegebenen Pull Requests fest. Ein schon bekannter Zustand entsteht nie neu."""
    with fs._db() as db:
        _tabelle(db)
        offen = {p["nummer"] for p in prs}
        for (pr,) in db.execute("SELECT DISTINCT pr FROM landung WHERE jetzt=1").fetchall():
            if pr not in offen:
                db.execute("DELETE FROM landung WHERE pr=? AND phase='offen' AND versuche=0", (pr,))
                db.execute("UPDATE landung SET jetzt=0 WHERE pr=?", (pr,))
        for p in prs:
            if not _erlaubt(p, freigaben):
                continue
            zustand = ld.landezustand(p)
            if zustand == "unbekannt":
                continue                                  # GitHub rechnet noch: nichts daraus schließen
            schluessel = (p["nummer"], p["oid"], zustand)
            db.execute("DELETE FROM landung WHERE pr=? AND phase='offen' AND versuche=0 AND NOT (stand=? AND zustand=?)", schluessel)
            db.execute("UPDATE landung SET jetzt=(stand=? AND zustand=?) WHERE pr=?", (p["oid"], zustand, p["nummer"]))
            if zustand in ANZEIGE:
                phase = "offen" if zustand in WECKEN else "gemeldet"
                db.execute("INSERT OR IGNORE INTO landung (pr,stand,zustand,projekt,phase,text,gesehen) VALUES (?,?,?,?,?,?,?)",
                           (*schluessel, projekt_von(p), phase,
                            ANZEIGE[zustand] + (" · Chat wird gleich geweckt" if phase == "offen" else " · nur angezeigt"), jetzt))


def nachricht(z: dict[str, Any], branch: str) -> str:
    """Fester Text aus Nummern und Commit. Titel und Beschreibung von GitHub kommen nie hinein."""
    pr, thema, stand = z["pr"], z["projekt"], z["stand"]
    treffer = re.search(r"-(\d+)$", branch)
    issue = treffer[1] if treffer else ""
    kopf = (f"OrbitDesk zu PR #{pr}" + (f" (Issue #{issue})" if issue else "") + f", Projekt {thema}, Commit {stand}. "
            "Prüfe zuerst mit der Besitzdatei, ob du zuständig bist. ")
    ende = (" Einen Entwurf, einen Konflikt oder einen Pull Request ohne nötige Freigabe nie zusammenführen. "
            "Bei einem anders belegten Arbeitsbaum oder wenn etwas unklar ist: anhalten und melden.")
    if z["zustand"] == "rot":
        return kopf + "Die Prüfung auf GitHub ist fehlgeschlagen. Suche die Ursache, behebe sie im selben Branch und lade neu hoch." + ende
    if z["zustand"] == "main_fehlt":
        return kopf + (f"Dem Branch fehlt main. Hole main mit: gh pr update-branch {pr} . Danach nicht warten, "
                       "OrbitDesk meldet sich, sobald die Prüfung fertig ist.") + ende
    return kopf + ("Die Prüfung ist grün. Stelle fest, ob die Gegenprüfung nach der Risikostufe in AGENTS.md vorliegt. Nur dann "
                   f"zusammenführen mit: gh pr merge {pr} --merge --match-head-commit {stand} . Danach den Hauptordner aktualisieren"
                   + (f" und python werkzeuge/auftrag.py fertig {thema} {issue} ausführen." if issue else ".")) + ende


def _frisch(repo: Path, pr: int, run: Callable[[list[str], Path], str]) -> dict[str, Any]:
    roh = json.loads(run(["gh", "pr", "view", str(pr), "--json", ld.PR_FELDER + ",state"], repo))
    return {**ld.pr_eintrag(roh), "offen": roh.get("state") == "OPEN"}


def wecken(repo: Path, z: dict[str, Any], freigaben: dict[str, str], offene: set[int], jetzt: float, run=ld._ausfuehren) -> bool:
    """Genau eine Nachricht an den gebundenen Chat. `Warten` nennt den Grund, dann wurde nichts gesendet."""
    thema = z["projekt"]
    ziel = fd._bindung(repo, thema, freigegeben=True)
    beleg = fs.bindungsbeleg(ziel)
    if beleg in z["empfang"].split():
        raise fs.Warten("Dieser Chat hat die Nachricht schon bekommen")
    if ziel[0] == "hermes":
        raise fs.Warten("Hermes ist zuständig und kostet Geld je Nachricht · bitte dort selbst anstoßen")
    fd._frei(ziel[0], thema)
    chat = chat_inspektor.agent_ausfuehrungs_status(*ziel, thema=thema)
    if chat.get("aktiv"):
        raise fs.Warten("Der Chat arbeitet gerade")
    if chat.get("status") not in ("bereit", "inaktiv"):
        raise fs.Warten("Zustand des Chats ist unklar")
    p = _frisch(repo, z["pr"], run)
    if not (p["offen"] and _erlaubt(p, freigaben) and p["oid"] == z["stand"] and ld.landezustand(p) == z["zustand"]):
        raise fs.Warten("Stand hat sich gerade geändert")
    if not _reservieren(z, beleg, offene, jetzt):
        return False
    z = {**z, "phase": "versand"}
    name = fd.anzeige.MASTER_NAMEN.get(ziel[0], ziel[0])
    try:
        ergebnis = chat_nachricht.senden(*ziel, fd._chat(thema), nachricht(z, p["branch"]), hintergrund=True, als_user=ziel[0] == "agy")
    except Exception:  # noqa: BLE001 - ob etwas ankam, ist offen; nicht wiederholen
        ergebnis = None
    if ergebnis is not None and ergebnis.ok:
        _setzen(z, phase="gesendet", nid=str(getattr(ergebnis, "nachricht_id", "") or ""), text=f"{ANZEIGE[z['zustand']]} · {name} ist informiert")
    else:
        _setzen(z, phase="ungeklaert", text=f"Versand an {name} nicht bestätigt · bitte im Chat nachsehen")
    return True


def nachsehen(repo: Path, z: dict[str, Any], jetzt: float) -> None:
    """Eine halbe Stunde ohne Regung sichtbar machen. Einen zweiten Versuch bekommt nur ein anderer, neu zuständiger Chat."""
    if jetzt - z["gesendet"] < FRIST_S:
        return
    if z["phase"] == "versand":
        _setzen(z, phase="ungeklaert", text="Versand ungeklärt · bitte im Chat nachsehen")
        return
    try:
        ziel = fd._bindung(repo, z["projekt"], freigegeben=True)
    except fs.Warten as grund:
        _setzen(z, text=f"Chat meldet sich nicht · {grund}", phase="schweigt")
        return
    if fs.bindungsbeleg(ziel) not in z["empfang"].split():
        if z["versuche"] < 2:
            _setzen(z, phase="offen", text="Neuer zuständiger Chat · wird gleich geweckt", gesehen=jetzt)
        return
    if z["phase"] == "schweigt" or chat_inspektor.agent_ausfuehrungs_status(*ziel, thema=z["projekt"]).get("aktiv"):
        return
    beleg = chat_nachricht.nachricht_stand(ziel[1], z["nid"]).get("meldung", "") if ziel[0] == "claude" and z["nid"] else ""
    _setzen(z, phase="schweigt", text="Chat meldet sich nicht" + (f" · {beleg}" if beleg else ""))


def _update_projekt(repo: Path, branch: str) -> str:
    """Projekt eines automatischen Updates aus dem Ordner im Branchnamen, nur wenn genau eines passt."""
    treffer = set()
    for zeile in (repo / ".githooks" / "branch-projekte.txt").read_text(encoding="utf-8").splitlines():
        teile = zeile.split("#", 1)[0].split()
        if len(teile) > 1 and not teile[0].startswith("@") and any(t.endswith("/") and f"/{t}" in f"{branch}/" for t in teile[1:]):
            treffer.add(bindung.projekt(teile[0].split("|")[0]))
    return treffer.pop() if len(treffer) == 1 else ""


def updates(repo: Path, prs: list[dict[str, Any]], freigaben: dict[str, str], jetzt: float,
            anlegen: Callable[..., tuple[int, str]] = issue_anlegen.anlegen) -> None:
    """Automatische Updates haben keinen Chat. Sie kommen genau einmal als Aufgabe in die Warteschlange ihres Projekts."""
    for p in prs:
        if p.get("autor") != "app/dependabot" or p.get("fremd") is not False or p.get("ziel") != "main":
            continue
        projekt = _update_projekt(repo, p["branch"])
        if projekt and (projekt not in freigaben or chat_inspektor.ist_sensibles_thema(projekt)):
            continue
        z = {"pr": p["nummer"], "stand": "", "zustand": "aufgabe", "phase": "versand"}
        with fs._db() as db:
            _tabelle(db)
            neu = db.execute("INSERT OR IGNORE INTO landung (pr,stand,zustand,projekt,phase,text,gesehen,gesendet) VALUES (?,?,?,?,?,?,?,?)",
                             (p["nummer"], "", "aufgabe", projekt, "versand" if projekt else "gemeldet",
                              "Aufgabe wird angelegt" if projekt else "Automatisches Update ohne Projekt · bitte selbst entscheiden",
                              jetzt, jetzt)).rowcount
        if not neu or not projekt:
            continue
        try:
            nummer, _ = anlegen(projekt, f"Automatisches Update aus PR {p['nummer']} übernehmen",
                                f"GitHub schlägt in PR {p['nummer']} neue Versionen vor. Eigenen Branch mit der Nummer dieser Aufgabe anlegen, "
                                "die Änderung übernehmen, testen und als eigenen Pull Request hochladen. Danach den automatischen Pull Request "
                                "schließen. Ist er schon geschlossen, diese Aufgabe schließen.",
                                repo=repo, herkunft="Von OrbitDesk")
            _setzen(z, phase="gemeldet", text=f"Automatisches Update · Aufgabe #{nummer} in der Warteschlange")
        except issue_anlegen.Abgelehnt as grund:
            _setzen(z, phase="gemeldet", text=f"Automatisches Update · keine Aufgabe angelegt: {grund}")
        except Exception:  # noqa: BLE001 - ob GitHub sie angelegt hat, ist offen; nicht wiederholen
            _setzen(z, phase="ungeklaert", text="Automatisches Update · bitte auf GitHub nachsehen, ob die Aufgabe da ist")


def _alt(*_: Any) -> None:
    raise fs.Warten("GitHub antwortet nicht")


def takt(repo: Path, uhr: Callable[[], float] = time.time, prs_fn=None, run=ld._ausfuehren) -> None:
    """Ein Durchgang. Ohne eingeschaltetes Projekt kein Abruf und keine Nachricht."""
    freigaben = projekt_folge.landen()
    if not freigaben:
        return
    jetzt = uhr()
    prs = prs_fn() if prs_fn else ld.prs_lesen(repo, bei_alt=_alt)
    if len(prs) >= ld.GH_LIMIT:
        raise fs.Warten("Liste der Pull Requests ist nicht vollständig")      # sonst zählt ein fehlender als gemergt
    erfassen(prs, freigaben, jetzt)
    updates(repo, prs, freigaben, jetzt)
    for z in _zeilen("jetzt=1 AND zustand!='aufgabe' AND phase IN ('versand','gesendet','schweigt')"):
        nachsehen(repo, z, jetzt)
    offene = {p["nummer"] for p in prs}
    zeilen = _zeilen("jetzt=1 AND phase='offen' AND gesehen<=?", (jetzt - RUHE_S,))
    for z in sorted(zeilen, key=lambda z: (z["zustand"] != "rot", z["zustand"] != "gruen", z["pr"])):
        if z["projekt"] not in freigaben:
            continue
        try:
            wecken(repo, z, freigaben, offene, jetzt, run)
        except fs.Warten as grund:
            _setzen(z, text=f"{ANZEIGE[z['zustand']]} · wartet: {grund}")
        except Exception:  # noqa: BLE001 - keine privaten Fehlertexte; vor der Reservierung ging nichts hinaus
            _setzen(z, text=f"{ANZEIGE[z['zustand']]} · Stand gerade nicht lesbar")


def status() -> dict[str, dict[str, Any]]:
    """Für Board und Orbi: was OrbitDesk je offenem Pull Request zuletzt getan hat. Ohne Schalter leer."""
    freigaben = projekt_folge.landen()
    if not freigaben:
        return {}
    return {str(z["pr"]): {k: z[k] for k in ("projekt", "zustand", "phase", "text")} for z in _zeilen("jetzt=1")
            if (z["projekt"] in freigaben or not z["projekt"]) and not chat_inspektor.ist_sensibles_thema(z["projekt"])}
