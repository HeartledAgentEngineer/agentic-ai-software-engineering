"""Ein Nachtrag an genau einen belegten Hauptchat. Keine eigene Nachrichtenablage."""
from __future__ import annotations

import hashlib
import re
import secrets
import threading
from time import monotonic

from .nachtrag_beleg import Beleg, zeit
from . import besitz, chat_inspektor, chat_nachricht, leitwarte_bindung, modi, zustand

_PROGRAMME = {"Codex": "codex", "Claude": "claude", "Claude Code": "claude", "Antigravity": "agy"}
_GEWECHSELT = "Der aktive Hauptchat ist nicht mehr eindeutig. Bitte Ziel und Rollen neu prüfen."


class Gesperrt(Exception):
    """Nur feste, für die Anzeige geeignete Meldungen."""


def _rolle(thema: str) -> tuple[str, str]:
    _, pfad = modi._paar_pruefen(thema, None, ohne_paar=True)
    marke = modi._besitz_text_lesen(pfad)
    profil = modi.profil(thema)
    wer = besitz.besitzer(marke)
    if not marke or profil.master not in (wer, modi.KONTINGENT):
        raise Gesperrt(_GEWECHSELT)
    return wer, marke


def _pruefen(stand, ziel: dict) -> tuple[str, str]:
    thema, h = ziel["thema"], ziel["harness"]
    if chat_inspektor.ist_sensibles_thema(thema) or h not in _PROGRAMME.values():
        raise Gesperrt(_GEWECHSELT)
    board = stand()
    if (board.get("stand_alter_s", 0) > 60 or board.get("signal_fehler")
            or any(str(f).split(":")[0] in {"issues", "worktrees", "aktivitaet"} for f in board.get("fehler", []))):
        raise Gesperrt("Der Stand ist unvollständig oder veraltet. Bitte zuerst die Leitwarte aktualisieren.")
    platz = leitwarte_bindung.belegungen(board).get(thema)
    if (not platz or platz.get("nur_anzeige") or platz["status"] != "aktiv" or _PROGRAMME.get(platz["harness"]) != h
            or any(not platz[k] or platz[k] != ziel[k] for k in ("issue", "worktree", "branch"))
            or any(w.get("gesperrt") for w in board["worktrees"] if w["name"] == ziel["worktree"])
            or any(p.get("branch") == ziel["branch"] for p in board.get("gelandet", []))):
        raise Gesperrt(_GEWECHSELT)
    wer, marke = _rolle(thema)
    chats = chat_inspektor.gebundene_sitzungen()
    treffer = [sid for t, programm, sid in chats if t == thema and programm == h]
    if wer != h or len(treffer) != 1 or not re.fullmatch(r"[a-zA-Z0-9_-]{4,80}", treffer[0]):
        raise Gesperrt(_GEWECHSELT)
    sid = treffer[0]
    if any(t != thema and p == h and s == sid for t, p, s in chats):
        raise Gesperrt(_GEWECHSELT)
    live = chat_inspektor.agent_ausfuehrungs_status(h, sid, thema=thema)
    if not live.get("aktiv") and live.get("status") != "rechnet":
        raise Gesperrt(_GEWECHSELT)
    return sid, marke


def _inhalt(text: str) -> bytes:
    if not isinstance(text, str) or not text.strip() or len(text) > 2000 or "\0" in text:
        raise Gesperrt("Bitte einen Nachtrag mit höchstens 2.000 Zeichen eingeben.")
    return hashlib.sha256(text.encode("utf-8")).digest()


def versandstand(ok: bool, status: str) -> dict:
    if ok and status == "zugestellt":
        return {"status": "zugestellt", "meldung": "Die Nachricht ist im Chat angekommen."}
    if ok and status in ("eingereiht", "wartet_auf_sitzungsaktivitaet"):
        return {"status": "wartet", "meldung": "Die Nachricht liegt für den Chat bereit. Er hat sie noch nicht gelesen."}
    return {"status": "unklar", "meldung": "Ob die Nachricht ankam, ist unklar. Sieh bitte erst im Chat nach, bevor du sie noch einmal schickst."}


class Nachtraege:
    """Kurzlebige Einmalfreigaben. Der Wortlaut bleibt bis zum Versand im Browser."""

    def __init__(self):
        self._offen = {}
        self._belege = {}
        self._sperre = threading.Lock()

    def vorschau(self, stand, ziel: dict, text: str) -> dict:
        if (not isinstance(ziel, dict) or set(ziel) != {"thema", "harness", "worktree", "branch", "issue"}
                or type(ziel["issue"]) is not int or ziel["issue"] < 1
                or not all(isinstance(ziel[k], str) for k in ("thema", "harness", "branch", "worktree"))
                or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", ziel["thema"])):
            raise Gesperrt(_GEWECHSELT)
        inhalt = _inhalt(text)
        bindung = _pruefen(stand, ziel)
        code = secrets.token_urlsafe(24)
        with self._sperre:
            jetzt = monotonic()
            self._offen = {k: v for k, v in self._offen.items() if v[0] > jetzt}
            if len(self._offen) >= 64:
                raise Gesperrt("Zu viele offene Vorschauen. Bitte kurz warten.")
            self._offen[code] = (jetzt + 90, dict(ziel), bindung, inhalt)
        return {"ziel": ziel, "freigabe": code}

    def freigeben(self, stand, code: str, text: str) -> dict:
        with self._sperre:
            eintrag = self._offen.pop(code, None) if isinstance(code, str) else None
        if not eintrag or eintrag[0] <= monotonic() or eintrag[3] != _inhalt(text):
            raise Gesperrt("Freigabe fehlt, ist verbraucht oder abgelaufen. Bitte Ziel neu prüfen.")
        frist, ziel, bindung, _ = eintrag
        thema = ziel["thema"]
        with zustand.thema_sperre(thema) as frei:
            if not frei or _pruefen(stand, ziel) != bindung or monotonic() >= frist:
                raise Gesperrt(_GEWECHSELT)
            kennung = secrets.token_hex(12)
            code = secrets.token_urlsafe(24)
            beleg = Beleg(ziel, bindung, kennung, monotonic() + 3600)
            hinweis = (f"ORBI-REF {kennung}\nNachtrag zu Issue #{ziel['issue']}\n{text}\n\n"
                       "Rückmeldung für Orbi bei Annahme als erste eigene Antwortzeile "
                       "(höchstens die gespiegelte Herkunftszeile davor):\n"
                       f"ORBI-ACK {kennung}\n"
                       "Erst nach überprüfter Umsetzung in einer weiteren Antwort als erste Zeile:\n"
                       f"ORBI-DONE {kennung}")
            try:
                erg = chat_nachricht.senden(ziel["harness"], bindung[0], thema, hinweis, praefix="Orbi")
                ergebnis = versandstand(erg.ok, erg.status)
                beleg.nid = getattr(erg, "nachricht_id", "")
            except Exception:
                ergebnis = versandstand(False, "unklar")
            beleg.status, beleg.zeit = ergebnis["status"], zeit()
            with self._sperre:
                self._belege = {k: v for k, v in self._belege.items() if v.bis > monotonic()}
                if len(self._belege) >= 64:
                    self._belege.pop(next(iter(self._belege)))
                self._belege[code] = beleg
            return dict(ergebnis, beleg=code, zeit=beleg.zeit)

    def status(self, code: str) -> dict:
        """Beleg bleibt nach Ende der Arbeit abrufbar, aber nie nach einem Rollenwechsel."""
        with self._sperre:
            b = self._belege.get(code) if isinstance(code, str) else None
            if not b or b.bis <= monotonic():
                raise Gesperrt("Nachweis abgelaufen oder unbekannt.")
            thema, h = b.ziel["thema"], b.ziel["harness"]
            sid, marke = b.bindung
            try:
                if chat_inspektor.ist_sensibles_thema(thema) or _rolle(thema) != (h, marke):
                    raise Gesperrt(_GEWECHSELT)
                chats = chat_inspektor.gebundene_sitzungen()
                if ([s for t, p, s in chats if t == thema and p == h] != [sid] or
                        any(t != thema and p == h and s == sid for t, p, s in chats)):
                    raise Gesperrt(_GEWECHSELT)
            except Gesperrt:
                del self._belege[code]
                raise
            try:
                b.lesen()
            except OSError:
                raise Gesperrt("Rückmeldung derzeit nicht lesbar.") from None
            meldung = {
                "wartet": "Die Nachricht liegt für den Chat bereit. Er hat sie noch nicht gelesen.",
                "unklar": "Ob die Nachricht ankam, ist unklar. Sieh bitte erst im Chat nach, bevor du sie noch einmal schickst.",
                "zugestellt": "Zugestellt. Bestätigung steht aus.",
                "bestaetigt": "Der Chat hat die Nachricht gelesen. Umgesetzt ist sie noch nicht.",
                "umgesetzt": "Der Chat meldet, dass er es umgesetzt hat. Geprüft und gelandet ist es damit noch nicht.",
            }[b.status]
            return dict(status=b.status, zeit=b.zeit, meldung=meldung)
