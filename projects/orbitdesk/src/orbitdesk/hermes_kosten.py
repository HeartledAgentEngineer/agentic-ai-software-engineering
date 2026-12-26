"""Hermes-Kosten vollständig aus dem lokalen Aufruf-Protokoll (#375).

Hermes schreibt jeden Modellaufruf mit Chat-Kennung, Modell und Tokens in `kosten/api_calls.jsonl` (siehe
`docs/betrieb/kosten-protokoll.md`). Hier werden daraus Summen je Zeitraum und je Chat, gerechnet wie im vorhandenen
Auswerter: Tokens mal Preisliste, also eine **Schätzung**. Gelesen werden nur Zahlen, Modell, Zeit und der Chattitel,
nie Chatinhalte. Sensible Chats erscheinen nur als gemeinsame Summe. Ist die Sitzungsdatenbank nicht lesbar, wird kein
Chat einzeln gezeigt, weil sich die Einstufung dann nicht prüfen lässt.

Das Protokoll wächst nur am Ende. Deshalb wird ab der letzten Stelle weitergelesen und nur verdichtet im Speicher gehalten.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import threading
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from . import chat_discovery, chat_inspektor, signale

PREIS_URL = "https://openrouter.ai/api/v1/models"   # öffentliche Preisliste, Abruf ohne Schlüssel
PREISE_ALTER_S = 24 * 3600
KURS_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"   # Tageskurs der EZB, frei und ohne Schlüssel
KURS_ALTER_TAGE = 14      # älter zählt nicht mehr: dann nur Dollar
# #493: eigene Wünsche und alles, was Hermes (7, 30, 90 Tage) und OpenRouter (Stunde, Tag, Monat, Jahr) anbieten
# #507: Reihenfolge wie in der Hermes-Erweiterung: erst rückwirkend ab jetzt, dann nach Kalender, zuletzt alles
ZEITRAUM_NAMEN = {"min15": "15 Minuten", "min30": "30 Minuten", "stunde": "Letzte Stunde", "std3": "3 Stunden", "h24": "24 Stunden",
                  "h48": "48 Stunden", "woche": "7 Tage", "tage30": "30 Tage", "tage90": "90 Tage", "jahr_roll": "1 Jahr",
                  "heute": "Heute", "gestern": "Gestern", "diese_woche": "Diese Woche", "letzte_woche": "Letzte Woche",
                  "monat": "Dieser Monat", "letzter_monat": "Letzter Monat", "jahr": "Dieses Jahr", "letztes_jahr": "Letztes Jahr",
                  "gesamt": "Gesamt"}
ZEITRAEUME = tuple(ZEITRAUM_NAMEN)
CHATS_MAX = 3000
_EIMER_S = 300      # verdichtet auf 5 Minuten; Tages- und Stundengrenzen liegen immer auf einem Eimer
_FELDER = (("input_tokens", "prompt"), ("cache_read_tokens", "cache_read"), ("cache_write_tokens", "cache_write"),
           ("output_tokens", "completion"))


def _zahl(wert: Any) -> int:
    return int(wert) if isinstance(wert, (int, float)) and wert > 0 else 0


def _online_holen(url: str) -> dict[str, Any]:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=20) as antwort:
        return json.load(antwort)


def grenzen(zeitraum: str, jetzt: datetime) -> tuple[float, float]:
    """Beginn (einschließlich) und Ende (ausschließlich) in Sekunden. Tage beginnen um Mitternacht Ortszeit, auch bei Zeitumstellung."""
    def tag(d: date) -> float:
        return datetime(d.year, d.month, d.day).timestamp()
    heute, ende = jetzt.date(), float("inf")
    montag, erster = heute - timedelta(days=heute.weekday()), heute.replace(day=1)
    rollend = {"min15": 0.25, "min30": 0.5, "stunde": 1, "std3": 3, "h24": 24, "h48": 48}
    if zeitraum in rollend:
        return (jetzt.timestamp() - rollend[zeitraum] * 3600) // _EIMER_S * _EIMER_S, ende
    return {"heute": (tag(heute), ende), "gestern": (tag(heute - timedelta(days=1)), tag(heute)),
            "woche": (tag(heute - timedelta(days=6)), ende), "diese_woche": (tag(montag), ende),
            "letzte_woche": (tag(montag - timedelta(days=7)), tag(montag)), "tage30": (tag(heute - timedelta(days=29)), ende),
            "monat": (tag(erster), ende), "letzter_monat": (tag((erster - timedelta(days=1)).replace(day=1)), tag(erster)),
            "tage90": (tag(heute - timedelta(days=89)), ende), "jahr_roll": (tag(heute - timedelta(days=364)), ende),
            "jahr": (tag(date(heute.year, 1, 1)), ende),
            "letztes_jahr": (tag(date(heute.year - 1, 1, 1)), tag(date(heute.year, 1, 1)))}.get(zeitraum, (0.0, ende))


def _kurs_holen(url: str) -> str:
    with urllib.request.urlopen(url, timeout=20) as antwort:  # noqa: S310 - feste Adresse
        return antwort.read(200_000).decode("utf-8", "replace")


class Kosten:
    def __init__(self, log: Path, preise: Path, db: Path, *, eigene_preise: Path, kurs_datei: Path | None = None,
                 uhr: Callable[[], datetime] = lambda: datetime.now().astimezone()) -> None:
        self.log, self.preise_datei, self.db, self.eigene_preise, self.uhr = log, preise, db, eigene_preise, uhr
        self.kurs_datei = kurs_datei or eigene_preise.with_name("eurokurs.json")
        self._sperre = threading.Lock()
        self._leeren()

    def _leeren(self) -> None:
        self._stelle, self._datei = 0, 0
        self._summen: tuple[Any, dict[str, dict[str, Any]]] | None = None
        # (Beginn der 5 Minuten, Chat, Modell) -> [Tokens je Feld ..., Aufrufe, letzter Zeitstempel, Aufrufe ohne Angabe je Feld ...]
        self._werte: dict[tuple[int, str, str], list[float]] = {}

    def _nachlesen(self) -> bool:
        """Neue vollständige Zeilen verdichten. False, wenn es kein Protokoll gibt."""
        try:
            stand = self.log.stat()
            groesse = stand.st_size
            if groesse < self._stelle or stand.st_ino != self._datei:      # neu begonnen oder ersetzt
                self._leeren()
                self._datei = stand.st_ino
            if groesse == self._stelle:
                return True
            with self.log.open("rb") as f:
                f.seek(self._stelle)
                for roh in f:
                    if not roh.endswith(b"\n"):
                        break                      # wird gerade geschrieben
                    self._stelle += len(roh)
                    self._zeile(roh)
            return True
        except OSError:
            return False

    def _zeile(self, roh: bytes) -> None:
        try:
            z = json.loads(roh)
            if not isinstance(z, dict) or z.get("art") not in ("aufruf", "nebenaufruf"):
                return
            ts = float(z.get("ts") or 0)
            eimer = int(ts // _EIMER_S) * _EIMER_S
        except (ValueError, TypeError, OverflowError, OSError):
            return
        schluessel = (eimer, str(z.get("session_id") or ""), str(z.get("model") or z.get("model_gewuenscht") or ""))
        w = self._werte.setdefault(schluessel, [0, 0, 0, 0, 0, 0.0, 0, 0, 0, 0])
        for i, (feld, _preis) in enumerate(_FELDER):
            w[i] += _zahl(z.get(feld))
            w[6 + i] += not isinstance(z.get(feld), (int, float))
        w[4] += 1
        w[5] = max(w[5], ts)

    @staticmethod
    def _preisliste(datei: Path) -> tuple[float, dict[str, dict[str, float]]]:
        try:
            d = json.loads(datei.read_text(encoding="utf-8"))
            return float(d.get("geholt") or 0), dict(d.get("preise") or {})
        except (OSError, ValueError, TypeError, AttributeError):
            return 0.0, {}

    def _preise(self) -> dict[str, dict[str, float]]:
        """Die neuere der beiden Listen: die von Hermes oder die selbst geholte."""
        return max(self._preisliste(self.preise_datei), self._preisliste(self.eigene_preise), key=lambda p: p[0] if p[1] else -1)[1]

    def preise_auffrischen(self, holen: Callable[[str], dict[str, Any]] = _online_holen) -> bool:
        """Preisliste selbst holen, wenn beide Listen älter als ein Tag sind. Fehler lassen die alte stehen."""
        stand = max(self._preisliste(self.preise_datei)[0], self._preisliste(self.eigene_preise)[0])
        if self.uhr().timestamp() - stand < PREISE_ALTER_S:
            return False
        try:
            neu = {}
            for m in holen(PREIS_URL).get("data", []):
                p = m.get("pricing") or {}
                ein = float(p.get("prompt") or 0)
                neu[str(m["id"])] = {"prompt": ein, "completion": float(p.get("completion") or 0),
                                     "cache_read": float(p.get("input_cache_read") or ein),
                                     "cache_write": float(p.get("input_cache_write") or 0)}
            if not neu:
                return False
            signale._atomar_schreiben(self.eigene_preise, json.dumps({"geholt": self.uhr().timestamp(), "preise": neu}))
            return True
        except Exception:  # noqa: BLE001 - offline oder geänderte Antwort: alte Preise gelten weiter
            return False

    def kurs(self) -> dict[str, Any] | None:
        """Dollar je Euro mit Datum. None ohne brauchbaren Kurs: dann bleibt es bei Dollar, geraten wird nicht."""
        try:
            d = json.loads(self.kurs_datei.read_text(encoding="utf-8"))
            wert, vom = float(d["wert"]), date.fromisoformat(d["datum"])
        except (OSError, ValueError, TypeError, KeyError):
            return None
        if not 0.2 < wert < 5 or (self.uhr().date() - vom).days > KURS_ALTER_TAGE:
            return None
        return {"wert": wert, "datum": vom.isoformat()}

    def kurs_auffrischen(self, holen: Callable[[str], str] = _kurs_holen) -> bool:
        """Kurs holen, solange der von heute fehlt. Am Wochenende und an Feiertagen bleibt der letzte stehen."""
        stand = self.kurs()
        if stand and stand["datum"] == self.uhr().date().isoformat():
            return False
        try:
            text = holen(KURS_URL)
            vom = re.search(r"time=['\"](\d{4}-\d\d-\d\d)['\"]", text)
            wert = re.search(r"currency=['\"]USD['\"]\s+rate=['\"]([\d.]+)['\"]", text)
            if not vom or not wert or not 0.2 < float(wert[1]) < 5:
                return False
            signale._atomar_schreiben(self.kurs_datei, json.dumps({"wert": float(wert[1]), "datum": vom[1]}))
            return True
        except Exception:  # noqa: BLE001 - offline oder geänderte Antwort: der alte Kurs gilt weiter
            return False

    def _je_chat(self, zeitraum: str, preise: dict[str, dict[str, float]], nur: str | None = None) -> dict[str, dict[str, Any]]:
        (ab, bis), chats = grenzen(zeitraum, self.uhr()), {}
        for (eimer, sid, modell), w in self._werte.items():
            if not ab <= eimer < bis or (nur is not None and sid != nur):
                continue
            c = chats.setdefault(sid, {"usd": 0.0, "tokens": 0, "aufrufe": 0, "ohne_preis": 0, "zuletzt": 0.0, "modelle": {}})
            preis = preise.get(modell)
            if preis:
                c["usd"] += sum(w[i] * float(preis.get(p) or 0) for i, (_f, p) in enumerate(_FELDER))
            else:
                c["ohne_preis"] += int(w[4])
            c["tokens"] += int(sum(w[:4]))
            c["aufrufe"] += int(w[4])
            c["zuletzt"] = max(c["zuletzt"], w[5])
            m = c["modelle"].setdefault(modell, [0] * 9)
            for ziel, feld in enumerate((0, 1, 2, 3, 4, 6, 7, 8, 9)):
                m[ziel] += w[feld]
        return chats

    @staticmethod
    def _aufschluesselung(modelle: dict[str, list[int]], preise: dict[str, dict[str, float]]) -> list[dict[str, Any]]:
        """Je Modell, teuerstes zuerst (#429). Ein Wert, den das Protokoll bei keinem Aufruf nennt, ist `None`, nie 0."""
        zeilen = []
        for name, m in modelle.items():
            tokens, aufrufe, fehlt = m[:4], m[4], m[5:]
            preis = preise.get(name)

            def wert(*felder: int) -> int | None:
                return None if any(fehlt[f] >= aufrufe for f in felder) else int(sum(tokens[f] for f in felder))
            zeilen.append({"modell": name, "aufrufe": int(aufrufe), "eingabe": wert(0, 1, 2), "zwischenspeicher": wert(1),
                           "ausgabe": wert(3), "lueckenhaft": any(0 < f < aufrufe for f in fehlt),
                           "usd": round(sum(tokens[i] * float(preis.get(p) or 0) for i, (_f, p) in enumerate(_FELDER)), 6) if preis else None})
        return sorted(zeilen, key=lambda z: (-(z["usd"] or 0), -z["aufrufe"]))

    @staticmethod
    def _summe(chats: Any) -> dict[str, Any]:
        s = {"usd": 0.0, "tokens": 0, "aufrufe": 0, "ohne_preis": 0}
        for c in chats:
            for k in s:
                s[k] += c[k]
        return dict(s, usd=round(s["usd"], 6))

    def summen(self) -> dict[str, dict[str, Any]] | None:
        """Summe je Zeitraum; None, wenn kein Protokoll lesbar ist (kein Messwert statt 0)."""
        with self._sperre:
            if not self._nachlesen():
                return None
            preise, jetzt = self._preise(), self.uhr()
            stand = (self._stelle, int(jetzt.timestamp() // _EIMER_S), hash(json.dumps(preise, sort_keys=True)))
            if not self._summen or self._summen[0] != stand:      # das Board fragt oft, gerechnet wird nur bei Neuem
                self._summen = (stand, self._alle_summen(preise, jetzt))
            return {z: dict(s) for z, s in self._summen[1].items()}

    def _alle_summen(self, preise: dict[str, dict[str, float]], jetzt: datetime) -> dict[str, dict[str, Any]]:
        fenster = [(grenzen(z, jetzt), {"usd": 0.0, "tokens": 0, "aufrufe": 0, "ohne_preis": 0}) for z in ZEITRAEUME]
        for (eimer, _sid, modell), w in self._werte.items():
            preis = preise.get(modell)
            betrag = sum(w[i] * float(preis.get(p) or 0) for i, (_f, p) in enumerate(_FELDER)) if preis else 0.0
            for (ab, bis), s in fenster:
                if ab <= eimer < bis:
                    s["usd"] += betrag
                    s["tokens"] += int(sum(w[:4]))
                    s["aufrufe"] += int(w[4])
                    s["ohne_preis"] += 0 if preis else int(w[4])
        return {z: dict(s, usd=round(s["usd"], 6)) for z, (_g, s) in zip(ZEITRAEUME, fenster)}

    def _titel(self) -> dict[str, tuple[str, str, str, float]] | None:
        """Kennung -> (Titel, Herkunft, Elternchat, zuletzt benutzt); None, wenn die Datenbank nicht lesbar ist."""
        if not self.db.is_file():
            return None
        try:
            con = sqlite3.connect(f"{self.db.as_uri()}?mode=ro", uri=True, timeout=5)
            try:
                spalten = {r[1] for r in con.execute("pragma table_info(sessions)")}
                if "parent_session_id" not in spalten:      # Unterchats nicht prüfbar: keinen Chat einzeln zeigen
                    return None
                zeit = [s for s in ("last_activity_at", "started_at") if s in spalten]
                zuletzt = f"coalesce({', '.join(zeit)}, 0)" if zeit else "0"
                return {str(i): (str(t or ""), str(q or ""), str(e or ""), float(z) if isinstance(z, (int, float)) else 0.0)
                        for i, t, q, e, z in con.execute(f"select id, title, source, parent_session_id, {zuletzt} from sessions")}
            finally:
                con.close()
        except sqlite3.Error:
            return None

    @staticmethod
    def _sensibel(sid: str, titel: dict[str, tuple[str, str, str, float]]) -> bool:
        gesehen: set[str] = set()
        while sid in titel and sid not in gesehen:      # auch Unterchats eines sensiblen Chats
            gesehen.add(sid)
            if chat_inspektor._ist_sensibler_kontext(titel[sid][0]):
                return True
            eltern = titel[sid][2]
            if eltern and eltern not in titel:      # Elternchat gelöscht: Einstufung nicht mehr prüfbar
                return True
            sid = eltern
        return False

    @staticmethod
    def kennung(sid: str) -> str:
        """Kurzer Schlüssel für die Einzelabfrage; die Sitzungskennung selbst verlässt den Dienst nicht."""
        return hashlib.sha256(sid.encode("utf-8")).hexdigest()[:12]

    def einzeln(self, kennung: str) -> dict[str, Any] | None:
        """Ein Chat über alle Zeiträume (#507). None bei unbekannten und sensiblen Chats, der Grund bleibt offen."""
        with self._sperre:
            if not self._nachlesen():
                return None
            preise, titel = self._preise(), self._titel()
            if titel is None:
                return None
            sid = next((s for s in {s for _e, s, _m in self._werte} | set(titel) if self.kennung(s) == kennung), None)
            if sid is None or self._sensibel(sid, titel):
                return None
            leer = {"usd": 0.0, "tokens": 0, "aufrufe": 0, "ohne_preis": 0, "modelle": {}}
            stand = {z: self._je_chat(z, preise, sid).get(sid, leer) for z in ZEITRAEUME}
        return {"kennung": kennung, "zeitraeume": {z: {"usd": round(c["usd"], 6), "tokens": c["tokens"], "aufrufe": c["aufrufe"], "ohne_preis": c["ohne_preis"],
                                                       "je_modell": self._aufschluesselung(c["modelle"], preise)} for z, c in stand.items()}}

    def chats(self, zeitraum: str) -> dict[str, Any]:
        """Alle Chats eines Zeitraums, teuerste zuerst; sensible nur als Summe. Chats ohne protokollierten Aufruf stehen ohne Betrag dabei."""
        zeitraum = zeitraum if zeitraum in ZEITRAEUME else "woche"
        leer = {"zeitraum": zeitraum, "summe": None, "sensibel": None, "chats": [], "hinweis": "", "grund": "",
                "kurs": self.kurs(), "seit": ""}
        with self._sperre:
            if not self._nachlesen():
                return dict(leer, grund="Kein Kostenprotokoll von Hermes gefunden.")
            preise = self._preise()
            je_chat = self._je_chat(zeitraum, preise)
            erster = min((e for e, _s, _m in self._werte), default=0)
        ab, bis = grenzen(zeitraum, self.uhr())
        if erster and ab < erster:      # davor hat Hermes keine Aufrufe mitgeschrieben
            leer["seit"] = datetime.fromtimestamp(erster).date().isoformat()
        summe, titel = self._summe(je_chat.values()), self._titel()
        if titel is None:
            return dict(leer, summe=summe, hinweis="Chatliste von Hermes gerade nicht lesbar. Es wird nur die Summe gezeigt.")
        for sid, (_t, _q, _e, zuletzt) in titel.items():
            if sid not in je_chat and zuletzt and ab <= zuletzt < bis:
                je_chat[sid] = {"usd": 0.0, "tokens": 0, "aufrufe": 0, "ohne_preis": 0, "zuletzt": zuletzt, "modelle": {}}
        verborgen = {sid for sid in je_chat if self._sensibel(sid, titel)}
        offen = sorted(((sid, c) for sid, c in je_chat.items() if sid not in verborgen),
                       key=lambda p: (-round(p[1]["usd"], 6), -p[1]["zuletzt"]))
        liste = [{"titel": (titel[sid][0] or "Ohne Titel")[:120] if sid in titel else "Gelöschter Chat",
                  "kennung": self.kennung(sid), "herkunft": titel[sid][1] if sid in titel else "", "usd": round(c["usd"], 6), "tokens": c["tokens"],
                  "aufrufe": c["aufrufe"], "ohne_preis": c["ohne_preis"], "modelle": sorted(m for m in c["modelle"] if m)[:4],
                  "je_modell": self._aufschluesselung(c["modelle"], preise),
                  "zuletzt": datetime.fromtimestamp(c["zuletzt"]).astimezone().isoformat(timespec="minutes")}
                 for sid, c in offen[:CHATS_MAX]]
        return dict(leer, summe=summe, chats=liste, weitere=max(0, len(offen) - CHATS_MAX),
                    sensibel=dict(self._summe(je_chat[sid] for sid in verborgen), anzahl=len(verborgen)))


_standard: Kosten | None = None


def standard() -> Kosten:
    """Gemeinsame Instanz, damit das Protokoll nur einmal vollständig gelesen wird."""
    global _standard
    if _standard is None:
        ordner = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "hermes" / "kosten"
        _standard = Kosten(ordner / "api_calls.jsonl", ordner / "preise.json", chat_discovery.hermes_db_pfad(),
                           eigene_preise=signale.daten_ordner() / "hermes_preise.json")
    return _standard


def preise_pflegen(stop: threading.Event) -> None:
    """Dienst des Webservers: hält Preisliste und Eurokurs aktuell, auch ohne laufendes Hermes-Gateway."""
    while not stop.is_set():
        standard().preise_auffrischen()
        standard().kurs_auffrischen()
        stop.wait(3600)
