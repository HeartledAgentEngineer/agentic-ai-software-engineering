"""Claude-Empfang per Hook (P3a, v0.5.0): `python -m orbitdesk.claude_hook`.

Claude Code ruft das Modul als Command-Hook auf und gibt das Ereignis als JSON auf stdin (höchstens 1 MB
werden gelesen; ausgewertet werden nur `hook_event_name`, `session_id`, `stop_hook_active` und `error`, nichts sonst – auch
`cwd` nicht).

* `UserPromptSubmit`, `PostToolUse`: Status `arbeitet` melden (`status.py`, gedrosselt), dann die Nachrichten
  der Sitzung abholen – erst die Wechselnachrichten des Postfachs, danach die Aufträge (`auftraege.py`). Liegen
  zuzustellende Nachrichten vor, steht auf stdout genau ein JSON
  `{"hookSpecificOutput": {"hookEventName": <Ereignis>, "additionalContext": <Text>}}`; der Text ist die feste
  Einleitung plus die festen Texte, je Zeile einer. Ohne Nachricht gibt es **keine** Ausgabe.
* `Stop`: Status `ruht`. Wechselnachrichten des Postfachs werden bei `Stop` nie zugestellt. Ausnahme (v0.5.1): Liegt
  ein **Auftrag** vor und ist `stop_hook_active` nicht `true`, steht auf stdout `{"decision": "block", "reason":
  <Text>}` – Claude arbeitet dann sofort am Auftrag weiter, statt bis zur nächsten Nutzernachricht zu ruhen; der
  Status bleibt `arbeitet`. `stop_hook_active` verhindert eine Schleife.
* `StopFailure` mit `error` = `rate_limit` (#545): Status `ruht` mit Ereignis `LimitErreicht`. Mehr nicht: Die Leiste misst
  daraufhin sofort nach, und erst die Messung entscheidet über einen Wechsel. Der Fehlertext wird nicht gelesen.
* `SessionStart`: den Weckpfad `wake.json` der Sitzung über `watchPaths` anmelden.
* `CwdChanged`: denselben Weckpfad neu anmelden, nichts zustellen. Claude Code verwirft die `watchPaths` bei jedem
  Verzeichniswechsel; ohne Neuanmeldung startet `FileChanged` danach nicht mehr (#323).
* `FileChanged`: eine ruhende Sitzung mit Exit 2 wecken, wenn etwas vorliegt.
* Alle anderen Ereignisse: nichts tun.

Ausgabe vor Zustellung: Der Hook ruft `postfach.vormerken` auf (prüft, verschiebt nichts), schreibt und leert die
Ausgabe und ruft **erst danach** `postfach.bestaetigen` auf (Datei nach `erledigt/`, Vorgang vermerken). Scheitert
die Ausgabe oder stürzt der Hook dazwischen ab, bleibt die Nachricht liegen und kommt beim nächsten Ereignis noch
einmal – lieber doppelt als verloren; gültig bleibt sie nur über die Quittung (G5). Wird sie zwischen Ausgabe
und Bestätigung ungültig (Master gewechselt), steht sie im Chat, `bestaetigen` verwirft sie aber und setzt den
Vorgang nicht auf `im_chat`; die Quittung scheitert dann, und der Text sagt „beginne keinen Schritt“.

Chat-Rückmeldungen (`chat_nachricht`) werden seit #425 zuerst beansprucht (`unterwegs/`), dann ausgegeben, dann bestätigt.
So geben zwei gleichzeitige Hooks einen Auftrag nur einmal aus. Bricht der Hook dazwischen ab, wird der Anspruch nach
`ANSPRUCH_FRIST` frei und das nächste Ereignis bringt den Auftrag.

Robustheit (K3): jeder Fehler (kaputtes JSON, fehlende oder unzulässige Sitzungskennung nach dem Muster aus G6,
belegte Sperre, `OSError`, Importfehler, jede andere Ausnahme) endet mit Rückgabewert 0 ohne Ausgabe – der Hook
darf den Chat nie blockieren. Das Prozessende (`python -m`) ist hart (`os._exit(0)`), damit ein geschlossenes stdout nicht beim Interpreter-Ende Meldung und Exit 120 erzeugt. Auf Modulebene wird nur die Standardbibliothek importiert; alle Pakete-Module
(`modi`, `status`, `postfach`) werden innerhalb des Fehlerschutzes geladen. Auf stderr wird nichts geschrieben.
Schneller Pfad: Existiert der Postfachordner der Sitzung nicht, wird nichts weiter gelesen.

Laufzeit-Obergrenze: Sperren werden nur kurz abgewartet (`SPERRFRIST`, 0,3 s) und das Vormerken hat ein
Zeitbudget (`VORMERK_BUDGET`, 0,6 s) sowie das Bestätigen ein eigenes (`BESTAETIGEN_BUDGET`, 0,4 s). Ist eine
Sperre belegt oder das Budget erreicht, bleiben Dateien liegen und kommen beim nächsten Ereignis.

Die Kennung der Sitzung steht nie in der Ausgabe; die Postfachtexte enthalten nur Thema, Vorgangs-ID und den
repo-relativen Pfad der laufenden Übergabe.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime
from typing import Callable

MAX_EINGABE = 1_000_000          # höchstens 1 MB stdin
EREIGNISSE = ("UserPromptSubmit", "PostToolUse", "Stop")
EINLEITUNG = "Nachricht von OrbitDesk:"
WERKZEUG = "claude"
FILE_CHANGED_HINWEIS = "OrbitDesk: Technischen Vorbereitungsauftrag aus dem lokalen Signal fortsetzen.\n"
SPERRFRIST = 0.3                 # Sekunden je Sperre (Themensperre, Dateisperre)
VORMERK_BUDGET = 0.6             # Sekunden für das Vormerken (danach keine weitere Datei)
BESTAETIGEN_BUDGET = 0.4         # Sekunden für das Bestätigen nach der Ausgabe


def _lesen(eingabe: bytes) -> tuple[str, str] | None:
    """`(Ereignis, Sitzungskennung)` aus dem Hook-JSON; `None`, wenn etwas fehlt oder unzulässig ist."""
    gelesen = _lesen_voll(eingabe)
    return (gelesen[0], gelesen[1]) if gelesen else None


def _lesen_voll(eingabe: bytes) -> tuple[str, str, bool] | None:
    """`(Ereignis, Sitzungskennung, stop_hook_active)`; nur ein echtes `true` zählt als aktiv."""
    from . import modi

    if len(eingabe) > MAX_EINGABE:
        return None
    roh = json.loads(eingabe.decode("utf-8"))
    if not isinstance(roh, dict):
        return None
    ereignis, kennung = roh.get("hook_event_name"), roh.get("session_id")
    if ereignis not in EREIGNISSE or not isinstance(kennung, str) \
            or modi.VORGANG_ID_MUSTER.fullmatch(kennung) is None:
        return None
    return ereignis, kennung, roh.get("stop_hook_active") is True


def _ausgeben(text: str) -> None:
    sys.stdout.write(text)         # reines ASCII (json.dumps escaped), unabhängig von der Konsolenkodierung
    sys.stdout.flush()


def _fehlerkanal(text: str) -> None:
    """Als UTF-8. Mit der Windows-Kodierung kamen Umlaute beim Weckruf kaputt im Chat an (#425)."""
    roh = getattr(sys.stderr, "buffer", None)
    if roh is None:
        sys.stderr.write(text)
    else:
        sys.stderr.flush()
        roh.write(text.encode("utf-8"))
        roh.flush()
    sys.stderr.flush()


def _hook_event(eingabe: bytes) -> str | None:
    """Hook-Ereignisname für SessionStart/CwdChanged/FileChanged; ungültige oder zu große JSON-Daten ablehnen."""
    if len(eingabe) > MAX_EINGABE:
        return None
    roh = json.loads(eingabe.decode("utf-8"))
    if not isinstance(roh, dict):
        return None
    return roh.get("hook_event_name") if isinstance(roh.get("hook_event_name"), str) else None


def verarbeiten(eingabe: bytes, jetzt: datetime | None = None,
                ausgabe: Callable[[str], None] | None = None) -> int | None:
    """Ereignis verarbeiten; normale Hook-JSON-Ausgabe höchstens einmal; Exit 2 nur bei Claim."""
    try:
        event = _hook_event(eingabe)
        if event == "SessionStart":
            from . import chat_nachricht, claude_vorlauf_registrierung
            paket = claude_vorlauf_registrierung.registrieren(eingabe)
            if paket is None:
                paket = chat_nachricht.claude_watch_registrieren(eingabe)
            if paket is not None:
                (ausgabe or _ausgeben)(json.dumps(paket, ensure_ascii=True))
            return None
        if event == "StopFailure":
            from . import modi, status
            roh = json.loads(eingabe.decode("utf-8"))
            sitzung = roh.get("session_id")
            if roh.get("error") == "rate_limit" and isinstance(sitzung, str) and modi.VORGANG_ID_MUSTER.fullmatch(sitzung):
                status.schreiben(WERKZEUG, sitzung, status.RUHT, status.LIMIT_EREIGNIS, jetzt)
            return None
        if event == "CwdChanged":
            from . import chat_nachricht
            paket = chat_nachricht.claude_watch_registrieren(eingabe)
            if paket is not None:
                (ausgabe or _ausgeben)(json.dumps(paket, ensure_ascii=True))
            return None
        if event == "FileChanged":
            from . import chat_nachricht, claude_vorlauf
            auftrag_id = claude_vorlauf.weckanspruch(eingabe)
            if auftrag_id:
                sys.stderr.write(FILE_CHANGED_HINWEIS)
                sys.stderr.flush()
                try:
                    roh = json.loads(eingabe.decode("utf-8"))
                    sitzung = roh.get("session_id") if isinstance(roh, dict) else None
                    if isinstance(sitzung, str):
                        claude_vorlauf.quittieren(sitzung, auftrag_id)
                except Exception:
                    pass
                return 2
            nachrichten = chat_nachricht.file_changed_vormerken(eingabe)
            if nachrichten:
                sitzung = nachrichten[0]["sitzung_id"]
                nachrichten = chat_nachricht.beanspruchen(sitzung, nachrichten)
            if nachrichten:
                try:
                    _fehlerkanal(chat_nachricht.formatiere_hinweis(nachrichten) + "\n")
                except BaseException:
                    chat_nachricht.freigeben(sitzung, nachrichten)
                    raise
                try:
                    chat_nachricht.bestaetigen(sitzung, nachrichten)
                except Exception:
                    pass
                return 2
            # Postfach-Wechselnachrichten bei FileChanged-Wecksignal zustellen (4-Harness-Kaskade, #106/#209)
            from . import modi, postfach
            roh = json.loads(eingabe.decode("utf-8"))
            sitzung = roh.get("session_id") if isinstance(roh, dict) else None
            if isinstance(sitzung, str) and modi.VORGANG_ID_MUSTER.fullmatch(sitzung):
                vorgemerkt = _postfach_vormerken(sitzung)
                if vorgemerkt:
                    ausgabe_text = "\n".join([EINLEITUNG, *(v.nachricht.text for v in vorgemerkt)]) + "\n"
                    _fehlerkanal(ausgabe_text)
                    try:
                        postfach.bestaetigen(vorgemerkt, frist=SPERRFRIST, bis=time.monotonic() + BESTAETIGEN_BUDGET)
                    except Exception:
                        pass
                    return 2
            return None
        gelesen = _lesen_voll(eingabe)
        if gelesen is None:
            return None
        ereignis, kennung, stop_aktiv = gelesen
        if ereignis == "Stop":
            weiter = not stop_aktiv and _auftrag_bei_stop(kennung, ausgabe or _ausgeben)
            from . import status
            status.schreiben(WERKZEUG, kennung, status.ARBEITET if weiter else status.RUHT, ereignis, jetzt)
            return None
        try:
            from . import status
            status.schreiben(WERKZEUG, kennung, status.ARBEITET, ereignis, jetzt)
        except Exception:         # ein Statusfehler darf die Zustellung nicht verhindern
            pass
        _empfangen(ereignis, kennung, ausgabe or _ausgeben)
    except Exception:             # K3: nie den Chat blockieren, nichts ausgeben
        return None
    return None


def _empfangen(ereignis: str, kennung: str, ausgabe: Callable[[str], None]) -> None:
    vorgemerkt = _postfach_vormerken(kennung)
    auftraege_vorgemerkt = _auftraege_vormerken(kennung)
    nachrichten = _nachrichten_vormerken(kennung)
    if not vorgemerkt and not auftraege_vorgemerkt and not nachrichten:
        return
    zeilen = [EINLEITUNG, *(v.nachricht.text for v in vorgemerkt), *(a.text for a in auftraege_vorgemerkt)]
    if nachrichten:
        from . import chat_nachricht
        hinweis = chat_nachricht.formatiere_hinweis(nachrichten)
        if hinweis:
            zeilen.append(hinweis)
    kontext = "\n".join(zeilen)
    _ausgeben_oder_freigeben(ausgabe, {"hookSpecificOutput": {"hookEventName": ereignis, "additionalContext": kontext}},
                             kennung, nachrichten)
    # Erst nach erfolgreicher Ausgabe zustellen (Datei verschieben, Vorgang vermerken).
    if vorgemerkt:
        from . import postfach
        postfach.bestaetigen(vorgemerkt, frist=SPERRFRIST, bis=time.monotonic() + BESTAETIGEN_BUDGET)
    if auftraege_vorgemerkt:
        from . import auftraege
        auftraege.bestaetigen(auftraege_vorgemerkt)
    if nachrichten:
        from . import chat_nachricht
        chat_nachricht.bestaetigen(kennung, nachrichten)


def _ausgeben_oder_freigeben(ausgabe: Callable[[str], None], paket: dict, kennung: str, nachrichten: list) -> None:
    try:
        ausgabe(json.dumps(paket))
    except BaseException:
        if nachrichten:
            from . import chat_nachricht
            chat_nachricht.freigeben(kennung, nachrichten)
        raise


def _nachrichten_vormerken(kennung: str) -> list:
    """Chat-Rückmeldungen, die dieser Hook allein ausgeben darf (`chat_nachricht.beanspruchen`)."""
    try:
        from . import chat_nachricht
        return chat_nachricht.beanspruchen(kennung, chat_nachricht.vormerken(WERKZEUG, kennung))
    except Exception:
        return []


def _postfach_vormerken(kennung: str) -> list:
    from . import postfach        # erst nach dem schnellen Pfad laden (spart Importzeit ohne Postfach)

    if not postfach.ordner(WERKZEUG, kennung).is_dir():
        return []
    return postfach.vormerken(WERKZEUG, kennung, frist=SPERRFRIST, bis=time.monotonic() + VORMERK_BUDGET)


def _auftraege_vormerken(kennung: str) -> list:
    """Aufträge der Sitzung (`auftraege.py`); ein Fehler hier verhindert die Postfachzustellung nicht."""
    try:
        from . import auftraege

        if not auftraege.ordner(kennung).is_dir():
            return []
        return auftraege.vormerken(kennung, auftraege.basis())
    except Exception:
        return []


def _auftrag_bei_stop(kennung: str, ausgabe: Callable[[str], None]) -> bool:
    """Liegt ein Auftrag oder eine Rückmeldung vor: `decision: block` ausgeben, dann zustellen; `True` = Claude arbeitet weiter."""
    vorgemerkt = _auftraege_vormerken(kennung)
    nachrichten = _nachrichten_vormerken(kennung)
    if not vorgemerkt and not nachrichten:
        return False
    zeilen = [EINLEITUNG, *(a.text for a in vorgemerkt)]
    if nachrichten:
        from . import chat_nachricht
        hinweis = chat_nachricht.formatiere_hinweis(nachrichten)
        if hinweis:
            zeilen.append(hinweis)
    kontext = "\n".join(zeilen)
    _ausgeben_oder_freigeben(ausgabe, {"decision": "block", "reason": kontext}, kennung, nachrichten)
    if vorgemerkt:
        from . import auftraege
        auftraege.bestaetigen(vorgemerkt)
    if nachrichten:
        from . import chat_nachricht
        chat_nachricht.bestaetigen(kennung, nachrichten)
    return True


def main(eingabe: bytes | None = None) -> int:
    """Einstieg für `python -m`; Rückgabewert immer 0."""
    try:
        if eingabe is None:
            eingabe = sys.stdin.buffer.read(MAX_EINGABE + 1)
        return verarbeiten(eingabe) or 0
    except Exception:
        return 0


if __name__ == "__main__":
    _rueckgabe = main()
    try:
        sys.stdout.flush()
    except Exception:
        pass
    try:
        sys.stderr.flush()
    except Exception:
        pass
    # Hartes Ende: Scheiterte `flush()` (stdout geschlossen), versucht der Interpreter beim normalen Beenden
    # erneut zu leeren – das ergäbe eine stderr-Meldung und Exit 120. `os._exit` umgeht das; der Hook endet immer mit 0.
    os._exit(_rueckgabe)
