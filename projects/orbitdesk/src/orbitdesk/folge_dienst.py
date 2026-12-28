"""Ein Folgeauftrag pro lokal belegter Prüfung. Kein Versand aus einem HTTP-Lesezugriff."""
from __future__ import annotations

import argparse
import json
import re
import threading
import time
from datetime import datetime
from pathlib import Path

from . import anzeige, besitz, chat_inspektor, chat_nachricht, claude_wecken, folgestart as fs, kaskade, leitwarte_aktivitaet
from . import leitwarte_bindung as bindung, leitwarte_daten as ld, modi, paare, projekt_folge

BEGINN_FRIST = 600.0      # so lange darf ein Chat nach der Quittung brauchen, bis er sichtbar arbeitet


def mergebeleg(repo, r, run=ld._ausfuehren):
    nummer = str(r["pr"])
    felder = "number,state,headRefOid,headRefName,baseRefName,mergeCommit,isCrossRepository,closingIssuesReferences"
    pr = json.loads(run(["gh", "pr", "view", nummer, "--json", felder], repo))
    if pr["state"] != "MERGED":
        raise fs.Warten("Wartet auf Merge")
    branch = pr["headRefName"]
    merge = (pr.get("mergeCommit") or {}).get("oid", "")
    if (pr["number"] != r["pr"] or pr["headRefOid"] != r["stand"] or pr["isCrossRepository"] is not False
            or pr["baseRefName"] != "main" or not re.fullmatch("[0-9a-f]{40}", merge)
            or not branch.endswith(f"-{r['issue']}") or bindung.projekt(ld.projekt_aus_branch(branch)) != r["projekt"]
            or [i["number"] for i in pr["closingIssuesReferences"]] != [r["issue"]]):
        raise fs.Warten("Merge passt nicht zum Prüfbeleg")
    checks = json.loads(run(["gh", "pr", "checks", nummer, "--required", "--json", "state"], repo))
    if not checks or any(c.get("state") != "SUCCESS" for c in checks):
        raise fs.Warten("Pflichtprüfungen nicht bestätigt")
    return branch, merge


def abraeumen(repo: Path, wt: Path, r: dict, branch: str, merge: str, run=ld._ausfuehren):
    """Nur den stehenden, sauberen Arbeitsbaum lösen. Nie reset, löschen oder überschreiben."""
    def git(*args, cwd=wt):
        return run(["git", *args], cwd).strip()

    if (not wt.name.startswith("wt-") or bindung.projekt(wt.name[3:]) != r["projekt"] or wt.resolve() == repo.resolve()
            or Path(git("rev-parse", "--show-toplevel")).resolve() != wt.resolve()
            or git("rev-parse", "--path-format=absolute", "--git-common-dir") !=
            git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=repo)):
        raise fs.Warten("Arbeitskopie nicht eindeutig")
    def sauber():
        if git("status", "--porcelain", "--untracked-files=all"):
            raise fs.Warten("Offene Änderungen oder Konflikte")
        gitdir = Path(git("rev-parse", "--absolute-git-dir"))
        if any((gitdir / name).exists() for name in
               ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-apply", "rebase-merge", "BISECT_LOG")):
            raise fs.Warten("Git-Vorgang noch offen")
    sauber()
    git("fetch", "--no-tags", "origin", "refs/heads/main:refs/remotes/origin/main", cwd=repo)
    main = git("rev-parse", "origin/main")
    git("merge-base", "--is-ancestor", merge, main)
    akt = git("branch", "--show-current")
    kopf = git("rev-parse", "HEAD")
    if akt:
        if akt != branch or kopf != r["stand"]:
            raise fs.Warten("Arbeitskopie inzwischen anders belegt")
    else:
        git("merge-base", "--is-ancestor", kopf, main)
    if akt or kopf != main:
        sauber()
        git("switch", "--no-overwrite-ignore", "--detach", main)
    sauber()
    if git("branch", "--show-current") or git("rev-parse", "HEAD") != main:
        raise fs.Warten("Arbeitskopie nicht auf Hauptstand")
    return main


def _chat(projekt):
    """Thema des Chats zu einem Projekt, auch wenn er anders heißt (#594)."""
    try:
        return bindung.chat_thema(projekt, sorted(modi.lesen())) or projekt
    except Exception:  # noqa: BLE001 - Themenliste nicht lesbar: unter dem Projektnamen weiter prüfen
        return projekt


def _ordner(projekt, baeume):
    """Der eine stehende Arbeitsordner. Sein Name darf eine bekannte Kurzform sein, etwa wt-personal-ai (#594)."""
    namen = [w["name"] for w in baeume if w["name"].startswith("wt-") and bindung.projekt(w["name"][3:]) == projekt]
    if len(namen) != 1 or any(bindung.projekt(w["projekt"] or "") == projekt and w["name"] != namen[0] for w in baeume):
        raise fs.Warten("Mehrere Arbeitskopien" if baeume else "Arbeitsordner fehlt")
    return Path.home() / ".cisim" / namen[0]


def _bindung(repo, thema, freigegeben=False):
    # #200, #432: Der Schalter je Projekt ist eine eigene Freigabe. Der Wechsel bei Limit muss dafür nicht an sein.
    auto = freigegeben or fs.automatisch(thema)
    thema = _chat(thema)
    if chat_inspektor.ist_sensibles_thema(thema) or not (auto or anzeige.automatik_an()):
        raise fs.Warten("Automatik nicht freigegeben")
    paar = [p for p in (paare.lesen() if auto else paare.aktive()) if p.thema == thema]
    if len(paar) != 1 and not (auto and not paar):
        raise fs.Warten("Projekt-Automatik nicht freigegeben")
    marke = besitz.lesen(besitz.pfad(repo, paar[0].laufend if paar else paare.laufend_bilden(thema)))
    agent = besitz.besitzer(marke)
    if not marke or agent not in ("codex", "claude", "agy", "hermes"):
        raise fs.Warten("Zuständigkeit nicht bestätigt")
    ziel = chat_inspektor.gebundene_sitzung(thema, harness=agent)
    if not ziel or ziel[0] != agent:
        raise fs.Warten("Zielchat nicht eindeutig")
    return ziel


def _bereit(ziel, thema):
    st = chat_inspektor.agent_ausfuehrungs_status(*ziel, thema=thema)
    if ziel[0] == "claude" and not st.get("aktiv") and st.get("status") != "bereit":
        # #597: Nach fünf Minuten Ruhe gilt ein Claude-Chat als inaktiv. Ruht oder schläft er nur, kann er den Auftrag trotzdem bekommen.
        lage = claude_wecken.lage(ziel[1])
        if lage in ("ruht", "beendet"):
            return
        if lage == "wartet":
            raise fs.Warten("Chat wartet auf dich")
    if st.get("aktiv") or st.get("status") != "bereit":
        raise fs.Warten("Zielchat noch nicht bereit")


def _frei(agent, thema):
    """Nur mit frischer Messung: Ein volles oder nicht messbares Programm bekommt keinen neuen Auftrag."""
    stand = kaskade.alle_verfuegbarkeiten(thema=thema).get(agent)
    if stand is None or stand.zustand != kaskade.FREI:
        raise fs.Warten(f"{anzeige.MASTER_NAMEN.get(agent, agent)} " + (
            "ist im Limit" if stand is not None and stand.zustand == kaskade.LIMIT else "ist gerade nicht messbar"))


def nach_merge(repo, run=ld._ausfuehren) -> list[str]:
    """#200: Für jedes freigegebene Projekt den neuesten Merge seit dem Einschalten vormerken."""
    freigaben = projekt_folge.weiter()
    if not freigaben:
        return []
    felder = "number,headRefName,headRefOid,mergedAt,isCrossRepository,closingIssuesReferences"
    prs = json.loads(run(["gh", "pr", "list", "--state", "merged", "--base", "main", "--limit", "30", "--json", felder], repo))
    neu = []
    for projekt, seit in freigaben.items():
        if chat_inspektor.ist_sensibles_thema(projekt):
            continue
        eigene = [p for p in prs if bindung.projekt(ld.projekt_aus_branch(p["headRefName"])) == projekt and p["isCrossRepository"] is False
                  and datetime.fromisoformat(p["mergedAt"].replace("Z", "+00:00")) >= datetime.fromisoformat(seit)]
        if not eigene:
            continue
        p = max(eigene, key=lambda p: p["mergedAt"])
        issues = [i["number"] for i in p["closingIssuesReferences"]]
        if len(issues) == 1 and p["headRefName"].endswith(f"-{issues[0]}") and fs.automatisch_vormerken(
                projekt, p["number"], issues[0], p["headRefOid"]):
            neu.append(projekt)
    return neu


def _stand(repo, r):
    thema = r["projekt"]
    ziel = _bindung(repo, thema)
    baeume = ld.worktrees_lesen(repo)
    aktiv = leitwarte_aktivitaet.worktree_zuordnen(leitwarte_aktivitaet.aktivitaeten(), {w["name"] for w in baeume})
    if r["phase"] == "quittiert":
        if fs.bindungsbeleg(ziel) != r["empfang"]:
            raise fs.Warten("Chatbindung geändert · Arbeitsbeginn unbestätigt")
        if not chat_inspektor.agent_ausfuehrungs_status(*ziel, thema=thema).get("aktiv"):
            zu_lange = bool(r["empfang_zeit"]) and time.time() - datetime.fromisoformat(r["empfang_zeit"]).timestamp() > BEGINN_FRIST
            raise fs.Warten("Angenommen, aber nicht begonnen · der Chat wartet vermutlich auf dich" if zu_lange
                            else "Quittiert · wartet auf Arbeitsbeginn")
        aktiv = [a for a in aktiv if chat_inspektor._HARNESS_KANONISCH.get(a["harness"].lower()) == ziel[0]]
        return dict(worktrees=baeume, aktivitaet=aktiv,
                    issues=[dict(nummer=r["ziel"], labels=["projekt:" + thema])])
    if r.get("erlaubt") == fs.ALLE:
        _frei(ziel[0], thema)
    branch, merge = mergebeleg(repo, r)
    if any(bindung.chat_projekt(a["thema"]) == thema for a in aktiv):
        raise fs.Warten("Arbeitsphase noch aktiv")
    _bereit(ziel, thema)
    wt = _ordner(thema, baeume)
    # #594: Etiketten schreiben den Projektnamen auch mit Unterstrich, deshalb hier vergleichen und nicht bei GitHub filtern.
    alle = json.loads(ld._ausfuehren(["gh", "issue", "list", "--state", "open", "--limit", "500", "--json", "number,labels"], repo))
    issues = [i for i in alle if any(l["name"].lower().startswith("projekt:") and bindung.projekt(l["name"][8:].lower()) == thema
                                     for l in i["labels"])]
    if len(alle) >= 500 or any(i["number"] == r["issue"] for i in issues):
        raise fs.Warten("Issue-Liste nicht abgeschlossen")
    r["hauptstand"] = abraeumen(repo, wt, r, branch, merge)
    r["bindung"] = ziel
    return dict(worktrees=ld.worktrees_lesen(repo), aktivitaet=aktiv,
                issues=[dict(nummer=i["number"], labels=[l["name"] for l in i["labels"]]) for i in issues],
                gelandet=[dict(nummer=r["pr"], projekt=thema, branch=branch)])


def _quittung(projekt, pr, nr) -> str:
    """Steht so in genau einem Auftrag und erkennt ihn wieder."""
    return f"quittieren {projekt} {pr} {nr}."


def _vor_dem_senden(repo, r):
    """Letzte Prüfung nach der Reservierung. Hier ist noch nichts verschickt, deshalb gibt jeder Abbruch den Auftrag wieder frei (#630)."""
    thema = r["projekt"]
    try:
        ziel = _bindung(repo, thema)
        if ziel != r["bindung"]:
            raise fs.Warten("Zuständigkeit hat gerade gewechselt")
        _bereit(ziel, thema)
        wt = _ordner(thema, ld.worktrees_lesen(repo))
        if (ld._ausfuehren(["git", "status", "--porcelain"], wt).strip()
                or ld._ausfuehren(["git", "branch", "--show-current"], wt).strip()
                or ld._ausfuehren(["git", "rev-parse", "HEAD"], wt).strip() != r["hauptstand"]):
            raise fs.Warten("Arbeitskopie oder Chat noch belegt")
        return ziel, wt
    except fs.Warten as exc:
        raise fs.NichtGesendet(str(exc)) from None
    except Exception:  # noqa: BLE001 - keine privaten Fehlertexte
        raise fs.NichtGesendet("Prüfung fehlgeschlagen · nächster Versuch folgt") from None


def _senden(repo, r, nr):
    thema = r["projekt"]
    ziel, wt = _vor_dem_senden(repo, r)
    text = (f"OrbitDesk Folgeauftrag nach PR #{r['pr']}. Prüfe die Zuständigkeit für {thema} und Issue #{nr}. "
            f"Quittiere bei gültiger Bindung im OrbitDesk-Paket mit "
            f"python -m orbitdesk.folge_dienst {_quittung(thema, r['pr'], nr)} "
            f"Nur bei erfolgreicher Quittung Issue #{nr} gemäß AGENTS.md im bestehenden {wt.name} bearbeiten. "
            f"Der Branch muss mit -{nr} enden. Keine zweite Arbeitskopie. "
            "Das Programm-Etikett am Issue (etwa claude-pc) ist keine Belegung: Es zählt die Quittung, passe das Etikett selbst an. "
            "Stoppe nur, wenn die Quittung scheitert, ein fremder Branch im Ordner liegt oder Arbeit verloren ginge. "
            "Sonst nicht nachfragen, sondern beginnen und Offenes ins Issue schreiben.")
    versand = chat_nachricht.senden(*ziel, _chat(thema), text, hintergrund=True, als_user=ziel[0] == "agy")
    return versand.status if versand.ok else "fehler"


def _weckung(repo, r) -> str:
    """#425, #562: Vor jedem Weck-Check Zuordnung und Belegung prüfen; keinen Doppelstart bei fremdem Issue auslösen."""
    baeume = ld.worktrees_lesen(repo)
    aktives_issue, branch = fs._aktives_issue_im_baum(r["projekt"], {"worktrees": baeume})
    if branch and aktives_issue != r.get("ziel"):
        return "Überholt · anderes Issue im Arbeitsordner"
    ziel = _bindung(repo, r["projekt"])
    if ziel[0] != "claude" or fs.bindungsbeleg(ziel) != r["empfang"]:
        return ""
    # #630: Nur dieser Auftrag zählt. Das „abgeholt“ einer anderen Nachricht sagt über ihn nichts.
    stand = chat_nachricht.nachricht_stand(ziel[1], enthaelt=_quittung(r["projekt"], r["pr"], r["ziel"]))
    return stand["meldung"] if stand.get("status") in ("wartet_auf_weckung", "abgeholt") else ""


def _auf_main(repo: Path) -> bool:
    return ld._ausfuehren(["git", "branch", "--show-current"], repo).strip() == "main"


def beobachten(stop: threading.Event):
    """Eigener Takt im Webprozess. Ohne explizite Freigabe kein GitHub- oder Agentenaufruf."""
    while not stop.wait(30):
        try:
            from . import codex_ziel, landung, weiter_wenn_frei      # erst hier, weil sie die Prüfungen dieses Moduls benutzen
            try:
                codex_ziel.takt(ld.repo_wurzel(), darf=lambda: _auf_main(ld.repo_wurzel()))      # der Knopf braucht auch ohne Automatik Daten
            except Exception:
                pass      # Ziele nicht lesbar: der letzte Stand bleibt stehen
            if not fs.status() and not projekt_folge.weiter() and not projekt_folge.landen() \
                    and not weiter_wenn_frei.offen():
                continue
            repo = ld.repo_wurzel()
            if not _auf_main(repo):
                continue
            try:
                nach_merge(repo)
            except Exception:
                pass      # GitHub nicht erreichbar: bereits Vorgemerktes läuft trotzdem weiter
            try:
                landung.takt(repo)
            except Exception:
                pass      # Ein Fehler in der Landung hält die Folgeaufträge nicht auf
            try:
                weiter_wenn_frei.takt(repo)
            except Exception:
                pass
            fs.takt(lambda r: _stand(repo, r), lambda r, nr: _senden(repo, r, nr),
                    lambda r: _weckung(repo, r), lambda _r: {"worktrees": ld.worktrees_lesen(repo)})
        except Exception:
            continue  # Keine privaten Fehlertexte und keine Wiederholung reservierter Sendungen.


def main():
    parser = argparse.ArgumentParser(description="Lokaler OrbitDesk-Folgestart")
    sub = parser.add_subparsers(dest="aktion", required=True)
    for name in ("vormerken", "quittieren"):
        p = sub.add_parser(name)
        p.add_argument("projekt")
        p.add_argument("pr", type=int)
        if name == "quittieren":
            p.add_argument("ziel", type=int)
        else:
            p.add_argument("issue", type=int)
            p.add_argument("--stand", required=True)
            p.add_argument("--autoren", nargs="+", required=True)
            p.add_argument("--pruefer", required=True)
            p.add_argument("--urteil", choices=["FREI"], required=True)
            p.add_argument("--erlaubt", type=int, nargs="+", required=True)
    args = vars(parser.parse_args())
    args["projekt"] = bindung.projekt(args["projekt"])
    fn = fs.quittieren if args.pop("aktion") == "quittieren" else fs.vormerken
    try:
        if fn is fs.quittieren:
            args["empfang"] = _bindung(ld.repo_wurzel(), args["projekt"])
        ok = fn(**args)
    except (ValueError, fs.Warten):
        ok = False
    print("Bestätigt" if ok else "Nicht übernommen")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
