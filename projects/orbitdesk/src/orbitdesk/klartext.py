"""Statusmeldungen in ganzen Sätzen (#526).

Gespeichert bleiben die kurzen Meldungen, denn Abläufe und ältere Einträge hängen daran. Übersetzt wird erst beim Anzeigen.
Jeder Satz sagt, was gerade passiert, worauf gewartet wird und ob der Nutzer etwas tun muss. Ein Test sammelt alle
Wartegründe aus dem Quelltext und verlangt für jeden einen Eintrag.
"""
from __future__ import annotations

import re
from typing import Any

NICHTS = "Du musst nichts tun."
_P = r"(?P<p>Claude|Codex|Antigravity|Hermes|[\w -]{1,30}?)"

_ROH: tuple[tuple[str, str], ...] = (
    # Nächste Aufgabe (folgestart, folge_dienst)
    ("Wartet auf Merge", f"Die laufende Aufgabe ist noch nicht im Hauptstand. Danach startet die nächste von allein. {NICHTS}"),
    ("Prüft den nächsten Start", f"OrbitDesk sieht nach, ob die nächste Aufgabe starten kann. {NICHTS}"),
    ("Versand ungeklärt", "Der Auftrag ging hinaus, aber es ist nicht belegt, dass er ankam. Sieh bitte im Chat nach, bevor du ihn noch einmal schickst."),
    ("Versand noch nicht bestätigt", f"Die Nachricht an den Chat ist unterwegs. {NICHTS}"),
    ("wartet auf Quittung", "Der Chat hat den Auftrag noch nicht bestätigt."),
    ("Zugestellt", "Der Auftrag ist im Chat angekommen."),
    ("Eingereiht", "Der Auftrag liegt für den Chat bereit."),
    ("Wartet auf Weckung", "Der Auftrag liegt bereit, aber der Chat schläft. Öffne ihn und schreib eine kurze Zeile, dann holt er ihn ab."),
    ("Angenommen, aber nicht begonnen", "Der Chat hat den Auftrag angenommen, arbeitet aber seit mindestens zehn Minuten nicht."),
    ("der Chat wartet vermutlich auf dich", "Öffne ihn, wahrscheinlich steht dort eine Frage an dich."),
    ("Zuständigkeit hat gerade gewechselt", f"Ein anderes Programm hat das Projekt übernommen. OrbitDesk versucht es gleich mit ihm. {NICHTS}"),
    ("nächster Versuch folgt", f"OrbitDesk versucht es gleich noch einmal. {NICHTS}"),
    ("Quittiert", "Der Chat hat den Auftrag angenommen und liest sich ein."),
    ("Chat wartet auf dich", "Der Claude-Chat dieses Projekts wartet auf eine Freigabe oder Antwort von dir. Bis dahin geht es dort nicht weiter."),
    ("wartet auf Arbeitsbeginn", f"Gleich fängt er an. {NICHTS}"),
    ("Arbeitsbeginn beobachtet", "Der Chat arbeitet an der neuen Aufgabe."),
    ("Überholt", "Dieser frühere Folgeauftrag ist ungeklärt oder überholt."),
    ("anderes Issue im Arbeitsordner", "Im Arbeitsordner läuft inzwischen eine andere Aufgabe. OrbitDesk weckt den alten Auftrag nicht erneut."),
    ("Durch neueren Merge erledigt", "Das hat sich erledigt, weil inzwischen eine neuere Aufgabe fertig wurde."),
    ("Ausgeschaltet", "Der automatische Start ist ausgeschaltet."),
    ("Stand unvollständig oder veraltet", f"OrbitDesk hat gerade keinen frischen Stand und versucht es gleich noch einmal. {NICHTS}"),
    ("Arbeitskopie oder Chat noch belegt", f"Im Projekt wird noch gearbeitet. Danach geht es weiter. {NICHTS}"),
    ("Arbeitsphase noch aktiv", f"Der Chat arbeitet noch an der vorigen Aufgabe. Danach geht es weiter. {NICHTS}"),
    ("Es arbeiten schon genug Projekte gleichzeitig", f"Es arbeiten schon so viele Projekte, wie du erlaubt hast. Sobald eines fertig ist, geht es hier weiter. {NICHTS}"),
    ("Keine Folgeaufgabe offen", "In diesem Projekt gibt es keine weitere offene Aufgabe."),
    ("Nächste Aufgabe nicht freigegeben", "Die nächste Aufgabe ist nicht freigegeben. Starte sie von Hand, wenn sie an der Reihe sein soll."),
    ("Prüfung fehlgeschlagen", "Beim Nachsehen ging etwas schief."),
    ("kein weiterer Start", "OrbitDesk startet deshalb nichts von allein."),
    ("Merge passt nicht zum Prüfbeleg", "Der gelandete Stand passt nicht zu dem, was geprüft wurde. OrbitDesk startet deshalb nichts von allein. Bitte im Projektchat nachsehen."),
    ("Pflichtprüfungen nicht bestätigt", f"GitHub hat noch nicht alle Prüfungen als bestanden gemeldet. {NICHTS}"),
    ("Arbeitskopie nicht eindeutig", "OrbitDesk findet nicht genau einen Arbeitsordner für das Projekt. Der Projektchat muss aufräumen."),
    ("Mehrere Arbeitskopien", "Das Projekt hat mehrere Arbeitsordner. Der Projektchat muss aufräumen, bis nur einer übrig ist."),
    ("Offene Änderungen oder Konflikte", "Im Arbeitsordner liegen noch ungesicherte Änderungen. Der Projektchat muss sie erst sichern."),
    ("Git-Vorgang noch offen", "Im Arbeitsordner ist ein Zusammenführen noch nicht abgeschlossen. Der Projektchat muss es beenden."),
    ("Arbeitskopie inzwischen anders belegt", f"Im Arbeitsordner läuft inzwischen eine andere Aufgabe. Danach geht es weiter. {NICHTS}"),
    ("Arbeitskopie nicht auf Hauptstand", "Der Arbeitsordner steht noch nicht auf dem neuesten Hauptstand. Der Projektchat muss ihn freigeben."),
    ("Automatik nicht freigegeben", "Die Automatik ist ausgeschaltet. Einschalten kannst du sie in den Einstellungen."),
    ("Projekt-Automatik nicht freigegeben", "Für dieses Projekt ist die Automatik ausgeschaltet. Einschalten kannst du sie im Projekt."),
    ("Zuständigkeit nicht bestätigt", "Es ist nicht belegt, welches Programm für das Projekt zuständig ist. Lege es in der Steuerung fest."),
    ("Zielchat nicht eindeutig", "OrbitDesk weiß nicht, welcher Chat gemeint ist. Verbinde den richtigen Chat mit dem Projekt."),
    ("Zielchat noch nicht bereit", f"Der Chat ist gerade beschäftigt. OrbitDesk versucht es gleich noch einmal. {NICHTS}"),
    ("Chatbindung geändert", "Inzwischen ist ein anderer Chat mit dem Projekt verbunden."),
    ("Arbeitsbeginn unbestätigt", "Ob der Auftrag begonnen wurde, ist nicht belegt. Sieh bitte im Chat nach."),
    ("Issue-Liste nicht abgeschlossen", f"GitHub führt die fertige Aufgabe noch als offen. OrbitDesk versucht es gleich noch einmal. {NICHTS}"),
    # Codex-Ziele nach einem Limit (codex_ziel)
    ("Kein Codex-Ziel, das am Limit steht", "In diesem Projekt wartet kein Codex-Ziel darauf, fortgesetzt zu werden."),
    ("Das Ziel wird gerade schon fortgesetzt", "Der letzte Versuch läuft noch. Nach zwei Minuten kannst du es noch einmal versuchen."),
    ("Das Projekt führt gerade ein anderes Programm oder ein anderer Chat", "Das Projekt führt gerade ein anderes Programm oder ein anderer Chat. Das Ziel bleibt deshalb stehen."),
    ("Codex arbeitet gerade oder ist noch nicht zur Ruhe gekommen", f"Codex arbeitet gerade noch. OrbitDesk stört nicht und versucht es später. {NICHTS}"),
    ("Das Ziel hat sich inzwischen geändert", f"Das Ziel wurde inzwischen geändert. OrbitDesk liest es neu. {NICHTS}"),
    ("Für dieses Limit gab es schon einen Versuch", "OrbitDesk hat es nach diesem Limit schon einmal versucht. Im Projekt kannst du das Ziel selbst fortsetzen."),
    ("Das Projekt hat gerade das Programm gewechselt", "Das Projekt hat gerade das Programm gewechselt. Das Ziel bleibt deshalb stehen."),
    ("Codex hat das Ziel nicht wieder aktiviert", "Codex hat das Ziel nicht wieder eingeschaltet. Sieh bitte im Chat nach."),
    ("Das Projekt hat gerade das Programm gewechselt, der Chat wurde nicht geweckt", "Das Projekt hat gerade das Programm gewechselt. Der Codex-Chat wurde deshalb nicht geweckt."),
    ("Das Ziel ist aktiv, aber der Chat ist nicht aufgewacht", "Das Ziel ist eingeschaltet, aber der Codex-Chat schläft noch. Versuch es in zwei Minuten noch einmal oder öffne den Chat."),
    # Pull Requests zu Ende bringen (landung)
    ("Ein anderer Pull Request landet gerade", f"Es landet immer nur eine Aufgabe zugleich, und gerade ist eine andere dran. {NICHTS}"),
    ("Dieser Chat hat die Nachricht schon bekommen", f"Der Chat weiß Bescheid und ist am Zug. {NICHTS}"),
    ("Hermes ist zuständig und kostet Geld je Nachricht", "Zuständig ist Hermes, und dort kostet jede Nachricht Geld. OrbitDesk schreibt deshalb nicht von allein."),
    ("bitte dort selbst anstoßen", "Stoß die Aufgabe bitte selbst in Hermes an."),
    ("Der Chat arbeitet gerade", f"Der Chat arbeitet gerade. OrbitDesk stört ihn nicht und meldet sich danach. {NICHTS}"),
    ("Zustand des Chats ist unklar", f"OrbitDesk erkennt gerade nicht, ob der Chat arbeitet, und versucht es gleich noch einmal. {NICHTS}"),
    ("Stand hat sich gerade geändert", f"Eben kam eine neue Änderung dazu. OrbitDesk prüft neu. {NICHTS}"),
    ("GitHub antwortet nicht", f"GitHub antwortet gerade nicht. OrbitDesk versucht es gleich noch einmal. {NICHTS}"),
    ("Liste der Pull Requests ist nicht vollständig", f"GitHub hat die Liste nicht vollständig geliefert. OrbitDesk versucht es gleich noch einmal. {NICHTS}"),
    ("Prüfung grün", "Alle Prüfungen auf GitHub sind bestanden."),
    ("Prüfung rot", "Eine Prüfung auf GitHub ist fehlgeschlagen und muss repariert werden."),
    ("main fehlt", "Der Hauptstand hat sich geändert. Die Aufgabe muss ihn übernehmen und wird dann neu geprüft."),
    ("Konflikt mit main", "Dieselbe Stelle wurde auch im Hauptstand geändert. Der Projektchat muss beides zusammenführen."),
    ("Entwurf", "Die Aufgabe ist noch als Entwurf markiert und landet deshalb nicht."),
    ("Freigabe fehlt", "Auf GitHub fehlt noch eine Freigabe."),
    ("Pflichtprüfung fehlt", "Eine vorgeschriebene Prüfung auf GitHub ist noch nicht gelaufen."),
    ("keine Prüfung gefunden", "Auf GitHub ist noch keine Prüfung gelaufen."),
    ("Chat wird gleich geweckt", f"OrbitDesk sagt gleich dem Projektchat Bescheid. {NICHTS}"),
    ("nur angezeigt", "OrbitDesk zeigt das nur an und schreibt niemandem."),
    ("Neuer zuständiger Chat", "Ein anderer Chat ist jetzt für das Projekt zuständig."),
    ("wird gleich geweckt", f"OrbitDesk sagt ihm gleich Bescheid. {NICHTS}"),
    ("Chat meldet sich nicht", "Der Projektchat hat Bescheid bekommen, aber seit einer halben Stunde nichts getan. Öffne ihn bitte und sieh nach."),
    ("bitte im Chat nachsehen", "Sieh bitte im Chat nach."),
    ("Stand gerade nicht lesbar", f"OrbitDesk kann den Stand gerade nicht lesen und versucht es gleich noch einmal. {NICHTS}"),
    ("Automatisches Update", "GitHub schlägt ein Update für ein benutztes Paket vor."),
    ("bitte auf GitHub nachsehen, ob die Aufgabe da ist", "Ob daraus eine Aufgabe wurde, ist nicht belegt. Sieh bitte auf GitHub nach."),
    # Weitermachen nach einem Limit (weiter_wenn_frei, zusammenhang)
    ("Warten abgelaufen", "OrbitDesk hat lange genug gewartet und macht nicht mehr von allein weiter. Starte den Chat bitte selbst."),
    ("ein anderer Chat hat übernommen", "Inzwischen hat ein anderer Chat übernommen."),
    ("Übergabe wartet", "Die Übergabe an ein anderes Programm ist noch nicht möglich."),
    ("Für dieses Projekt schreibt OrbitDesk keine Notiz", "Für dieses Projekt übergibt OrbitDesk nicht von allein."),
    ("Kein frisches Limit gemessen", f"Es ist nicht belegt, dass das bisherige Programm wirklich am Limit ist. {NICHTS}"),
    ("Quellchat nicht eindeutig", "OrbitDesk weiß nicht, aus welchem Chat übergeben werden soll. Verbinde den richtigen Chat mit dem Projekt."),
    ("Besitz geändert", f"Inzwischen ist ein anderes Programm zuständig. {NICHTS}"),
    ("Commit nicht lesbar", f"Der gesicherte Stand ließ sich nicht lesen. OrbitDesk versucht es noch einmal. {NICHTS}"),
    ("Während des Sammelns hat sich etwas geändert", f"Im Projekt wurde eben noch gearbeitet. OrbitDesk versucht es noch einmal. {NICHTS}"),
    ("Die Notiz wurde gerade geändert", f"Die Übergabenotiz wurde eben noch geändert. OrbitDesk versucht es noch einmal. {NICHTS}"),
    ("Der alte Chat war eben noch aktiv", f"Der bisherige Chat hat eben noch gearbeitet. OrbitDesk wartet, bis er ruht. {NICHTS}"),
    ("Der alte Chat meldet noch Arbeit", f"Der bisherige Chat arbeitet noch. OrbitDesk wartet, bis er ruht. {NICHTS}"),
    ("Im Arbeitsordner wurde eben noch geschrieben", f"Im Arbeitsordner wurde eben noch gespeichert. OrbitDesk wartet, bis dort Ruhe ist. {NICHTS}"),
    ("Arbeitsordner gerade nicht lesbar", f"Der Arbeitsordner ließ sich gerade nicht lesen. OrbitDesk versucht es noch einmal. {NICHTS}"),
    ("Mehrere Arbeitsordner", "Das Projekt hat mehrere Arbeitsordner. Der Projektchat muss aufräumen, bis nur einer übrig ist."),
    ("Sensibles Thema", "Dieses Projekt enthält persönliche Daten und wird nicht übergeben."),
    ("Hermes hat kein Abo-Limit", "Hermes läuft ohne Abo und hat deshalb kein Limit, auf das man warten müsste."),
)
_MUSTER: tuple[tuple[str, str], ...] = (
    (rf"{_P} ist im Limit", "{p} hat sein Kontingent aufgebraucht. Es geht weiter, sobald es wieder frei ist."),
    (rf"{_P} ist gerade nicht messbar", "Das Kontingent von {p} ist gerade nicht bekannt. OrbitDesk startet erst nach einer frischen Messung."),
    (rf"{_P} ist gerade nicht im Limit", "{p} hat noch Kontingent. Du kannst den Chat sofort weiterarbeiten lassen."),
    (rf"{_P} ist informiert", f"Der Projektchat in {{p}} weiß Bescheid und kümmert sich darum. {NICHTS}"),
    (rf"Versand an {_P} nicht bestätigt", "Ob die Nachricht bei {p} ankam, ist nicht belegt."),
    (rf"macht weiter, sobald {_P} frei ist", f"Sobald {{p}} wieder Kontingent hat, geht es von allein weiter. {NICHTS}"),
    (rf"{_P} ist frei, Versand noch nicht bestätigt", f"{{p}} hat wieder Kontingent, und die Nachricht ist unterwegs. {NICHTS}"),
    (rf"{_P} ist wieder frei und geweckt", f"{{p}} hat wieder Kontingent und wurde angestoßen. {NICHTS}"),
    (rf"{_P} arbeitet schon wieder", f"{{p}} arbeitet schon wieder. {NICHTS}"),
    (rf"{_P} ist frei, aber der Chat ist gerade nicht klar erkennbar",
     f"{{p}} hat wieder Kontingent, aber OrbitDesk erkennt den Zustand des Chats noch nicht. Es versucht es gleich noch einmal. {NICHTS}"),
    (rf"Wecken von {_P} nicht bestätigt", "Ob {p} die Nachricht bekommen hat, ist nicht belegt."),
    (rf"Übergabe an {_P}: vorbereitet", f"OrbitDesk bereitet die Übergabe an {{p}} vor. {NICHTS}"),
    (rf"Übergabe an {_P}: eingereiht", "Die Übergabe liegt für {p} bereit, wurde aber noch nicht abgeholt."),
    (rf"Übergabe an {_P}: zugestellt", "Die Übergabe ist bei {p} angekommen, aber noch nicht bestätigt."),
    (rf"Übergabe an {_P}: angenommen", f"{{p}} hat übernommen und fängt gleich an. {NICHTS}"),
    (rf"Übergabe an {_P}: arbeitet", f"{{p}} hat übernommen und arbeitet. {NICHTS}"),
    (rf"Übergabe an {_P}: klemmt", "Die Übergabe an {p} hat nicht geklappt. Sieh bitte in der Steuerung nach."),
    (r"Aufgabe #(?P<p>\d+) in der Warteschlange", "Daraus wurde Aufgabe #{p}, sie wartet in der Warteschlange."),
)
SAETZE = {kurz.lower(): satz for kurz, satz in _ROH}


def _teil(text: str) -> str:
    kurz = text.strip().rstrip(".")
    if treffer := SAETZE.get(kurz.lower()):
        return treffer
    for muster, satz in _MUSTER:
        if m := re.fullmatch(muster, kurz):
            return satz.format(p=m["p"])
    return ""


def bekannt(text: str) -> bool:
    return bool(_teil(text))


def satz(text: Any) -> str:
    """Die kurze Meldung als Erklärung. Teile ohne Eintrag bleiben wörtlich stehen, damit nichts verloren geht."""
    roh = str(text or "").strip()
    if ganz := _teil(roh):
        return ganz
    saetze: list[str] = []
    for stueck in re.split(r" · |(?<=Übergabe wartet): |(?<!Übergabe )\bwartet: ", roh):
        stueck = stueck.strip(" ·")
        if not stueck:
            continue
        neu = _teil(stueck) or stueck[:1].upper() + stueck[1:].rstrip(".") + "."
        if neu not in saetze:
            saetze.append(neu)
    ende = [s for s in saetze if s.endswith(NICHTS)]
    if len(ende) > 1 or (ende and saetze[-1] is not ende[-1]):      # der Hinweis steht einmal, und nur wenn er für alles gilt
        saetze = [s.removesuffix(NICHTS).strip() for s in saetze]
        if all(not re.search(r"\b(?:bitte|Öffne|Sieh)\b", s) for s in saetze):
            saetze.append(NICHTS)
    return " ".join(saetze)


def ergaenzen(eintraege: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Zu jeder Meldung im Board den ganzen Satz. Das kurze Feld bleibt für Abläufe und Schilder unverändert."""
    return {k: {**e, "satz": satz(e["text"])} if e.get("text") else e for k, e in eintraege.items()}
