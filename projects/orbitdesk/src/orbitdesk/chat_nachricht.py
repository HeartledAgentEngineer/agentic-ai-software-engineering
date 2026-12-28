"""Rollenneutraler Chat-Nachrichtenkanal für Orbi 2.0 (ohne Besitz-/Masterwechsel).

Dieses Modul stellt freie Antworten/Rückdelegationen direkt an gebundene Chats zu,
OHNE `.master`, `themenmodi.json`, `vorgaenge.json`, `postfach.py` oder `codex_senden.senden`
zu berühren.

Für `claude` nutzt es unter `<daten_ordner>/chat_nachrichten/claude/<sitzung_id>/`:
- `<id>.json`: offene Rückmeldung (`art="rueckmeldung"`, `id`, `thema`, `sitzung_id`, `nachricht`, `zeit`)
- `unterwegs/<id>.<ms>.<pid>.json`: von genau einem Hook beansprucht, Ausgabe läuft (#425)
- `erledigt/<id>.json`: ausgegebene Rückmeldung; die Dateizeit ist die Abholzeit
- `nachricht_watch.json`: eigene SessionStart-Watch-Marke (getrennt von `registrierung.json`)
"""
from __future__ import annotations

import itertools
import json
import os
import re
import shutil
import sqlite3
import subprocess
import time
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import ack, agy_senden, auftraege, chat_discovery, chat_inspektor, chat_zuordnung, claude_vorlauf, codex_daemon, codex_senden, modi, signale, zustand

MAX_EINGABE = 1_000_000
ERLEDIGT = "erledigt"
UNTERWEGS = "unterwegs"
ANSPRUCH_FRIST = 30.0       # danach gilt ein Hook, der beansprucht, aber nicht ausgegeben hat, als abgebrochen
SPERRE_FRIST = 2.0            # Sekunden Warten auf einen gleichzeitigen Hook
WECK_FRIST = 60.0           # ohne Abholung danach „wartet auf Weckung“
ANMELDUNG_ALT = 24 * 3600.0
STAND_HOECHSTALTER = 24 * 3600.0
WATCH_MARKER = "nachricht_watch.json"
TIMEOUT_SEKUNDEN = 60
MAX_HOPS = 12

HARNESS_ANZEIGE: dict[str, str] = {
    "agy": "Antigravity",
    "antigravity": "Antigravity",
    "codex": "Codex",
    "claude": "Claude",
    "hermes": "Hermes",
}
_KONTROLL_RE = re.compile(r"[\x00-\x1f\x7f]")
_KETTE_ZEILE_RE = re.compile(r"^\s*Kette:\s*(.+)$", re.MULTILINE)
_HOP_TRENNER_RE = re.compile(r"\s*(?:→|->)\s*")

Transport = Callable[[list[str], int], int]
AgyFn = Callable[..., str]


@dataclass(frozen=True)
class SendeErgebnis:
    ok: bool
    status: str       # u.a. zugestellt, eingereiht, wartet_auf_weckung, wartet_auf_sitzungsaktivitaet, gesperrt, fehler
    harness: str
    sitzung_id: str
    meldung: str
    nachricht_id: str = ""


def _sauber_hop(wert: str) -> str:
    sauber = _KONTROLL_RE.sub("", (wert or "").strip())
    return sauber[:48]


def kurz_id(kennung: str | None) -> str:
    """Kürzt eine Sitzungskennung datensicher auf max. 4 alphanumerische Zeichen plus `…`."""
    if not isinstance(kennung, str):
        return ""
    alnum = re.sub(r"[^A-Za-z0-9]", "", kennung)
    if not alnum:
        return ""
    return f"{alnum[:4]}…"


def harness_anzeige(name: str | None) -> str:
    if not isinstance(name, str) or not name.strip():
        return "OrbitDesk"
    klein = name.strip().lower()
    return HARNESS_ANZEIGE.get(klein, _sauber_hop(name))


def hops_extrahieren(nachricht: str) -> list[str]:
    """Liest eine bestehende `Kette: A → B → C`-Zeile aus einer Nachricht aus (für Mehrfach-Übergaben)."""
    if not isinstance(nachricht, str) or not nachricht:
        return []
    m = _KETTE_ZEILE_RE.search(nachricht)
    if not m:
        return []
    teile = [_sauber_hop(t) for t in _HOP_TRENNER_RE.split(m.group(1))]
    return [t for t in teile if t][:MAX_HOPS]


def herkunft_kopfzeile(
    *,
    praefix: str = "OrbitDesk",
    quelle_harness: str | None = None,
    quelle_kennung: str | None = None,
    quelle_thema: str | None = None,
    ziel_harness: str,
    ziel_thema: str,
    hops: Sequence[str] = (),
    zeit: str | None = None,
) -> str:
    """Erzeugt das einheitliche Herkunfts-Präfix (`:<Quelle>`) samt lückenloser Hop-Kette ohne sensible Daten."""
    p_sauber = _sauber_hop(praefix).lstrip(":") or "OrbitDesk"
    quelle_name = harness_anzeige(quelle_harness) if quelle_harness else p_sauber
    kid = kurz_id(quelle_kennung)
    if kid:
        quelle_text = f"{quelle_name} ({kid})"
    elif quelle_thema:
        quelle_text = f"{quelle_name} ({_sauber_hop(quelle_thema)})"
    else:
        quelle_text = quelle_name

    ziel_name = harness_anzeige(ziel_harness)
    ziel_thema_s = _sauber_hop(ziel_thema)
    zeit_s = _sauber_hop(zeit) if zeit else datetime.now(timezone.utc).isoformat(timespec="seconds")

    kette: list[str] = []
    for eintrag in (*hops, quelle_name, ziel_name):
        hop_s = _sauber_hop(eintrag)
        if not hop_s:
            continue
        if not kette or kette[-1].lower() != hop_s.lower():
            kette.append(hop_s)
    if len(kette) > MAX_HOPS:
        kette = kette[-MAX_HOPS:]

    return (
        f":{p_sauber} | Von: {quelle_text} | An: {ziel_name} ({ziel_thema_s}) | Zeit: {zeit_s}\n"
        f"Kette: {' → '.join(kette)}\n"
        f"Hinweis: Bitte spiegle diese Herkunft sichtbar in der Kopfzeile deiner Antwort."
    )


def nachricht_mit_herkunft(
    nachricht: str,
    *,
    praefix: str = "OrbitDesk",
    quelle_harness: str | None = None,
    quelle_kennung: str | None = None,
    quelle_thema: str | None = None,
    ziel_harness: str,
    ziel_thema: str,
    hops: Sequence[str] = (),
    zeit: str | None = None,
) -> str:
    """Stellt einer Delegationsnachricht das Herkunfts-Präfix + Hop-Kette voran (reicht bestehende Hops weiter)."""
    bestehende = list(hops) if hops else hops_extrahieren(nachricht)
    kopf = herkunft_kopfzeile(
        praefix=praefix,
        quelle_harness=quelle_harness,
        quelle_kennung=quelle_kennung,
        quelle_thema=quelle_thema,
        ziel_harness=ziel_harness,
        ziel_thema=ziel_thema,
        hops=bestehende,
        zeit=zeit,
    )
    return f"{kopf}\n\n{(nachricht or '').strip()}"


def wurzel() -> Path:
    return signale.daten_ordner() / "chat_nachrichten"


def _sitzung_ordner(harness: str, sitzung_id: str) -> Path:
    if not isinstance(sitzung_id, str) or modi.VORGANG_ID_MUSTER.fullmatch(sitzung_id) is None:
        raise ValueError(f"Sitzungskennung unzulässig: {sitzung_id!r}")
    basis = (wurzel() / harness).resolve()
    ziel = (basis / sitzung_id).resolve()
    if not ziel.is_relative_to(basis):
        raise ValueError("Ungültiger Nachrichtenpfad")
    return ziel


def watch_pfad(sitzung_id: str) -> Path:
    return _sitzung_ordner("claude", sitzung_id) / WATCH_MARKER


def hat_claude_watch(sitzung_id: str) -> bool:
    """True, wenn die Claude-Sitzung über `nachricht_watch.json` oder `registrierung.json` überwacht wird."""
    try:
        if watch_pfad(sitzung_id).is_file():
            return True
        reg = auftraege.ordner(sitzung_id) / "registrierung.json"
        return reg.is_file()
    except (OSError, ValueError):
        return False


def claude_watch_registrieren(
    eingabe: bytes,
    *,
    zuordnung: dict[str, str] | None = None,
) -> dict[str, Any] | None:
    """Rollen- und automatik-unabhängige Watch-Registrierung (SessionStart, CwdChanged) für gebundene Claude-Chats."""
    try:
        if len(eingabe) > MAX_EINGABE:
            return None
        ereignis = json.loads(eingabe.decode("utf-8"))
        if not isinstance(ereignis, dict) or ereignis.get("hook_event_name") not in ("SessionStart", "CwdChanged"):
            return None
        sitzung = ereignis.get("session_id")
        if not isinstance(sitzung, str) or modi.VORGANG_ID_MUSTER.fullmatch(sitzung) is None:
            return None
        zmap = zuordnung if zuordnung is not None else chat_zuordnung.zuordnung_lesen()
        thema = zmap.get(f"claude:{sitzung}")
        if not isinstance(thema, str) or not thema.strip():
            return None

        signal = claude_vorlauf.signalpfad(sitzung)
        signal.parent.mkdir(parents=True, exist_ok=True)
        if not signal.exists():
            signale._atomar_schreiben(
                signal,
                json.dumps({"version": 1, "sitzung": sitzung, "registered": True}, separators=(",", ":")),
            )
        ordner = _sitzung_ordner("claude", sitzung)
        ordner.mkdir(parents=True, exist_ok=True)
        absolut = str(signal.resolve(strict=False))
        signale._atomar_schreiben(
            ordner / WATCH_MARKER,
            json.dumps(
                {
                    "sitzung": sitzung,
                    "thema": thema,
                    "signal_path": absolut,
                    "zeit": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                },
                ensure_ascii=False,
                separators=(",", ":"),
            ),
        )
        return {
            "hookSpecificOutput": {
                "hookEventName": ereignis["hook_event_name"],
                "watchPaths": [absolut],
            }
        }
    except Exception:
        return None


def _pfad_gleich(a: str | Path, b: str | Path) -> bool:
    pa = os.path.normcase(os.path.normpath(str(Path(a).resolve(strict=False))))
    pb = os.path.normcase(os.path.normpath(str(Path(b).resolve(strict=False))))
    return pa == pb


def _verwaist(ordner: Path) -> list[Path]:
    """Ansprüche, deren Hook vor der Ausgabe abgebrochen ist. Ohne sie ginge der Auftrag still verloren."""
    alt = []
    for datei in sorted((ordner / UNTERWEGS).glob("*.json")):
        teile = datei.name.split(".")
        if len(teile) == 4 and teile[1].isdigit() and time.time() - int(teile[1]) / 1000 >= ANSPRUCH_FRIST:
            alt.append(datei)
    return alt


def _verschieben(quelle: Path, ziel: Path) -> bool:
    """Atomar umbenennen; ein kurz gesperrtes Ziel (Virenscanner) bekommt drei Versuche."""
    for versuch in range(3):
        try:
            os.replace(quelle, ziel)
            return True
        except FileNotFoundError:
            return False
        except OSError:
            time.sleep(0.02 * (versuch + 1))
    return False


@contextmanager
def _anspruch_sperre(ordner: Path) -> Iterator[bool]:
    """Betriebssystem-Sperre je Sitzung; endet ein Prozess, ist sie frei. `False`, wenn sie `SPERRE_FRIST` lang belegt blieb.

    Umbenennen allein ist keine Sperre: Unter Windows gelingt `os.replace` zwei gleichzeitigen Aufrufern an derselben Datei.
    """
    (ordner / UNTERWEGS).mkdir(parents=True, exist_ok=True)
    fd = os.open(ordner / UNTERWEGS / "anspruch.lock", os.O_RDWR | os.O_CREAT, 0o666)
    try:
        ende = time.monotonic() + SPERRE_FRIST
        while not zustand._versuchen(fd):
            if time.monotonic() >= ende:
                yield False
                return
            time.sleep(0.01)
        try:
            yield True
        finally:
            zustand._freigeben(fd)
    finally:
        os.close(fd)


def beanspruchen(sitzung_id: str, eintraege: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Vor der Ausgabe: Von mehreren gleichzeitigen Hooks bekommt genau einer den Auftrag (#425)."""
    if not eintraege:
        return []
    ordner = _sitzung_ordner("claude", sitzung_id)
    meine = []
    with _anspruch_sperre(ordner) as frei:
        if not frei:
            return []                             # bleibt offen, das nächste Ereignis holt ihn
        verwaist = {d.name.split(".")[0]: d for d in _verwaist(ordner)}
        for eintrag in eintraege:
            nid = str(eintrag.get("id") or "")
            if modi.VORGANG_ID_MUSTER.fullmatch(nid) is None or "." in nid:
                continue
            ziel = ordner / UNTERWEGS / f"{nid}.{int(time.time() * 1000)}.{os.getpid()}.json"
            if _verschieben(ordner / f"{nid}.json", ziel) or (nid in verwaist and _verschieben(verwaist[nid], ziel)):
                meine.append(dict(eintrag, _anspruch=str(ziel)))
    return meine


def freigeben(sitzung_id: str, eintraege: list[dict[str, Any]]) -> None:
    """Ausgabe gescheitert: sofort wieder offen, damit das nächste Ereignis den Auftrag bringt."""
    ordner = _sitzung_ordner("claude", sitzung_id)
    for eintrag in eintraege:
        if eintrag.get("_anspruch"):
            _verschieben(Path(eintrag["_anspruch"]), ordner / f"{eintrag['id']}.json")


def vormerken(harness: str, sitzung_id: str) -> list[dict[str, Any]]:
    """Liest offene Rückmeldungen ohne sie zu verschieben."""
    if harness != "claude":
        return []
    try:
        ordner = _sitzung_ordner("claude", sitzung_id)
    except ValueError:
        return []
    if not ordner.is_dir():
        return []
    treffer: list[dict[str, Any]] = []
    for datei in [*sorted(ordner.glob("*.json")), *_verwaist(ordner)]:
        if datei.name == WATCH_MARKER:
            continue
        try:
            roh = json.loads(datei.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (
            isinstance(roh, dict)
            and roh.get("art") == "rueckmeldung"
            and roh.get("sitzung_id") == sitzung_id
            and isinstance(roh.get("nachricht"), str)
            and roh.get("nachricht", "").strip()
        ):
            eintrag = dict(roh)
            eintrag.setdefault("id", datei.name.split(".")[0])
            treffer.append(eintrag)
    return treffer


def file_changed_vormerken(eingabe: bytes) -> list[dict[str, Any]]:
    """Prüft ein FileChanged-Ereignis rollen- und automatik-unabhängig auf offene Rückmeldungen."""
    try:
        if len(eingabe) > MAX_EINGABE:
            return []
        roh = json.loads(eingabe.decode("utf-8"))
        if not isinstance(roh, dict) or roh.get("hook_event_name") != "FileChanged":
            return []
        sitzung = roh.get("session_id")
        dateipfad = roh.get("file_path")
        if not isinstance(sitzung, str) or not isinstance(dateipfad, str) or not dateipfad.strip():
            return []
        if not _pfad_gleich(dateipfad, claude_vorlauf.signalpfad(sitzung)):
            return []
        return vormerken("claude", sitzung)
    except Exception:
        return []


def bestaetigen(sitzung_id: str, eintraege: list[dict[str, Any]]) -> int:
    """Verschiebt ausgegebene Rückmeldungen atomar nach `erledigt/`."""
    if not eintraege:
        return 0
    try:
        ordner = _sitzung_ordner("claude", sitzung_id)
    except ValueError:
        return 0
    ziel_ordner = ordner / ERLEDIGT
    ziel_ordner.mkdir(parents=True, exist_ok=True)
    verschoben = 0
    for eintrag in eintraege:
        nid = str(eintrag.get("id") or "").strip()
        if not nid or modi.VORGANG_ID_MUSTER.fullmatch(nid) is None:
            continue
        quelle = Path(eintrag["_anspruch"]) if eintrag.get("_anspruch") else ordner / f"{nid}.json"
        if not _verschieben(quelle, ziel_ordner / f"{nid}.json"):
            continue
        verschoben += 1
        try:
            os.utime(ziel_ordner / f"{nid}.json")
        except OSError:
            pass
    return verschoben


def weckdiagnose(sitzung_id: str, thema: str, *, zuordnung: dict[str, str] | None = None) -> str:
    """Warum ein Auftrag liegen bleiben kann. Nur feste Sätze, keine Kennung und kein Pfad."""
    gebunden = (zuordnung if zuordnung is not None else chat_zuordnung.zuordnung_lesen()).get(f"claude:{sitzung_id}")
    if not gebunden or chat_inspektor._normalisiere_thema(gebunden) != chat_inspektor._normalisiere_thema(thema):
        return "Der Chat ist diesem Projekt nicht mehr zugeordnet."
    try:
        anmeldung = json.loads(watch_pfad(sitzung_id).read_text(encoding="utf-8"))
        seit = datetime.fromisoformat(anmeldung["zeit"])
        pfad = anmeldung["signal_path"]
    except (OSError, ValueError, KeyError, TypeError):
        if hat_claude_watch(sitzung_id):
            return "Der Weckruf ist unterwegs nicht angekommen."
        return "Die Sitzung ist nicht für den Weckruf angemeldet. Das geschieht beim Öffnen des Chats."
    if not isinstance(pfad, str) or not _pfad_gleich(pfad, claude_vorlauf.signalpfad(sitzung_id)):
        return "Die Anmeldung für den Weckruf zeigt auf eine alte Stelle. Den Chat neu öffnen meldet ihn neu an."
    if (datetime.now(timezone.utc) - seit.astimezone(timezone.utc)).total_seconds() > ANMELDUNG_ALT:
        return "Die Anmeldung für den Weckruf ist älter als einen Tag. Den Chat neu öffnen meldet ihn neu an."
    return "Angemeldet ist der Chat, der Weckruf kam aber nicht an. Vielleicht ist das Programm geschlossen."


_BEGONNEN: set[str] = set()


def _arbeit_begonnen(nid: str, protokoll: Path | None) -> bool:
    """Belegt nur, was im Protokoll steht: Der Auftrag kam an, und danach kam eine Antwort oder ein Werkzeugschritt."""
    if nid in _BEGONNEN:
        return True
    if protokoll is None:
        return False
    antwort = False
    try:
        for roh in itertools.islice(chat_inspektor._zeilen_rueckwaerts(protokoll), 600):
            if nid not in roh and (antwort or '"assistant"' not in roh):
                continue
            try:
                art = json.loads(roh).get("type")
            except (ValueError, AttributeError):
                continue
            if art == "assistant":
                antwort = True
            elif art in ("attachment", "user") and nid in roh:      # Warteschlange und Technikzeilen belegen keinen Empfang
                if antwort:
                    _BEGONNEN.add(nid)
                return antwort
    except OSError:
        pass
    return False


def nachricht_stand(sitzung_id: str, nachricht_id: str = "", *, protokoll: Path | None = None,
                    zuordnung: dict[str, str] | None = None, enthaelt: str = "") -> dict[str, str]:
    """Eingereiht, abgeholt oder begonnen, jeweils nur mit Beleg (#425). Ohne Kennung zählt der neueste Auftrag,
    mit `enthaelt` nur einer, in dessen Text das vorkommt (#630)."""
    try:
        ordner = _sitzung_ordner("claude", sitzung_id)
    except ValueError:
        return {}
    neueste: tuple[float, str, Path, dict[str, Any]] | None = None
    for lage in ("", UNTERWEGS, ERLEDIGT):
        for datei in (ordner / lage).glob("*.json"):
            nid = datei.name.split(".")[0]
            if datei.name == WATCH_MARKER or (nachricht_id and nid != nachricht_id):
                continue
            try:
                info = datei.stat()
                if not nachricht_id and time.time() - info.st_mtime > STAND_HOECHSTALTER:
                    continue
                roh = json.loads(datei.read_text(encoding="utf-8"))
                gesendet = datetime.fromisoformat(roh["zeit"]).timestamp()
                if enthaelt and enthaelt not in roh["nachricht"]:
                    continue
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue
            if neueste is None or gesendet >= neueste[0]:
                neueste = (gesendet, lage, datei, roh)
    if neueste is None:
        return {}
    gesendet, lage, datei, roh = neueste
    nid, wann = datei.name.split(".")[0], gesendet
    if lage == ERLEDIGT:
        try:
            wann = max(gesendet, datei.stat().st_mtime)
        except OSError:
            pass
        begonnen = _arbeit_begonnen(nid, protokoll)
        status, meldung = ("begonnen", "Abgeholt, danach hat der Chat weitergearbeitet.") if begonnen else (
            "abgeholt", "Vom Chat abgeholt. Dass er daran arbeitet, ist noch nicht belegt.")
    elif time.time() - gesendet < WECK_FRIST:
        status, meldung = "eingereiht", "Eingereiht, noch nicht abgeholt."
    else:
        from . import claude_wecken      # erst hier, das Modul braucht dieses
        status, grund = claude_wecken.stand(sitzung_id, nid) or ("wartet_auf_weckung", "")
        meldung = grund if status == "eingereiht" else ("Wartet auf Weckung. " + (grund or weckdiagnose(sitzung_id, str(roh.get("thema") or ""), zuordnung=zuordnung))
                   + " Eine Zeile von dir in diesem Chat holt den Auftrag ab. Bitte nicht noch einmal senden.")
    return {"id": nid, "status": status, "meldung": meldung,
            "zeit": datetime.fromtimestamp(wann, timezone.utc).isoformat(timespec="seconds")}


def ist_zugestellt(sitzung_id: str, nachricht_id: str) -> bool:
    """True, wenn die Nachricht nach `erledigt/` verschoben wurde."""
    try:
        if modi.VORGANG_ID_MUSTER.fullmatch(nachricht_id) is None:
            return False
        return (_sitzung_ordner("claude", sitzung_id) / ERLEDIGT / f"{nachricht_id}.json").is_file()
    except ValueError:
        return False


def formatiere_hinweis(eintraege: list[dict[str, Any]]) -> str:
    """Formatiert offene Rückmeldungen lesbar für Hook-Ausgaben (`stderr`, `additionalContext`, `reason`)."""
    zeilen: list[str] = []
    for e in eintraege:
        thema = str(e.get("thema") or "").strip()
        nachricht = str(e.get("nachricht") or "").strip()
        if thema and nachricht:
            zeilen.append(f"Rückmeldung zu {thema}: {nachricht}")
        elif nachricht:
            zeilen.append(nachricht)
        if nachricht and e.get("id"):
            zeilen.append(f"[OrbitDesk-Auftrag {e['id']}]")       # daran erkennt `nachricht_stand` den Beginn im Protokoll
    return "\n".join(zeilen)


def hermes_programm() -> str | None:
    if eigen := os.environ.get("PRUEFKREIS_HERMES"):
        return eigen
    for name in ("hermes.exe", "hermes"):
        kandidat = Path(os.environ.get("LOCALAPPDATA", "")) / "hermes" / "bin" / name
        if kandidat.is_file():
            return str(kandidat)
    return shutil.which("hermes")


def _standard_transport(liste: list[str], timeout: int) -> int:
    return subprocess.run(liste, capture_output=True, text=True, timeout=timeout).returncode


def _wecke_claude_signal(sitzung_id: str, zeit: str) -> None:
    """Schreibt das FileChanged-Wecksignal in `wake.json`, ohne laufende Vorlauf-Aufträge zu zerstören."""
    signal = claude_vorlauf.signalpfad(sitzung_id)
    signal.parent.mkdir(parents=True, exist_ok=True)
    if signal.exists():
        try:
            roh = json.loads(signal.read_text(encoding="utf-8"))
            if (
                isinstance(roh, dict)
                and set(roh) == claude_vorlauf.DATEI_FELDER
                and roh.get("status") == "abgelegt"
            ):
                # Bestehenden Vorlauf-Auftrag inhaltlich unverändert lassen, Schreibereignis trotzdem auslösen.
                signale._atomar_schreiben(signal, json.dumps(roh, ensure_ascii=False, sort_keys=True))
                return
        except (OSError, ValueError):
            pass
    signale._atomar_schreiben(
        signal,
        json.dumps({"version": 1, "sitzung": sitzung_id, "registered": True, "zeit": zeit}, separators=(",", ":")),
    )


def _hermes_auftrag_starten(befehl: Sequence[str]) -> None:
    """Startet den Hermes-Lauf abgekoppelt, damit der Aufrufer nicht auf die Antwort wartet."""
    log = signale.daten_ordner() / "chat_nachrichten" / "hermes-auftraege.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    zusatz: dict[str, Any] = {}
    if os.name == "nt":
        zusatz["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW
    else:
        zusatz["start_new_session"] = True
    with open(log, "ab") as ausgabe:
        subprocess.Popen(  # noqa: S603 - feste Befehlsliste, kein Shell-Aufruf
            list(befehl),
            stdin=subprocess.DEVNULL,
            stdout=ausgabe,
            stderr=ausgabe,
            close_fds=True,
            **zusatz,
        )


def _hermes_letzte_id(sitzung_id: str, db_pfad: Path | None = None) -> int | None:
    """Liest die höchste bestehende Nachrichten-ID einer Hermes-Sitzung (nur `MAX(id)`, kein Inhalt)."""
    pfad = db_pfad or chat_discovery.hermes_db_pfad()
    if not pfad.is_file():
        return None
    try:
        con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
        try:
            cur = con.cursor()
            cur.execute("SELECT COALESCE(MAX(id), 0) FROM messages WHERE session_id = ?", (sitzung_id,))
            row = cur.fetchone()
            return int(row[0]) if row is not None and row[0] is not None else 0
        finally:
            con.close()
    except Exception:
        return None


def _hermes_nachricht_bestaetigt(
    sitzung_id: str,
    nachricht: str,
    *,
    nach_id: int,
    db_pfad: Path | None = None,
) -> bool:
    """Prüft in SQLite per `id > nach_id AND role = 'user' AND TRIM(content) = ?`, ob genau diese Nachricht ankam."""
    erwartet = (nachricht or "").strip()
    if not erwartet:
        return False
    pfad = db_pfad or chat_discovery.hermes_db_pfad()
    if not pfad.is_file():
        return False
    try:
        con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
        try:
            cur = con.cursor()
            cur.execute(
                "SELECT COUNT(*) FROM messages WHERE session_id = ? AND id > ? AND role = 'user' AND TRIM(content) = ?",
                (sitzung_id, nach_id, erwartet),
            )
            row = cur.fetchone()
            return bool(row and int(row[0]) > 0)
        finally:
            con.close()
    except Exception:
        return False


def _rollout_nutzertext(obj: dict[str, Any]) -> str:
    nutz = obj.get("payload") if isinstance(obj.get("payload"), dict) else {}
    if nutz.get("type") == "message" and nutz.get("role") == "user":
        return ack._text(nutz.get("content"))
    if obj.get("type") == "event_msg" and nutz.get("type") == "user_message":
        return ack._text(nutz.get("message")) or ack._text(nutz.get("content"))
    if obj.get("role") == "user":
        return ack._text(obj.get("content"))
    return ""


def codex_rollout_pruefen(
    thread_id: str,
    nachricht: str,
    *,
    seit: datetime | None = None,
    ordner: Path | None = None,
) -> bool:
    """Prüft nachlaufend, ob genau `nachricht` ab `seit` eingegangen ist UND ein Assistenten-Turn danach vorliegt."""
    erwartet = (nachricht or "").strip()
    if not erwartet or not isinstance(seit, datetime) or seit.tzinfo is None or seit.utcoffset() is None:
        return False
    ziel_thread = chat_inspektor._codex_thread_aufloesen(thread_id)
    dateien = ack.rollout_dateien(ziel_thread, ordner)
    if not dateien and ordner is not None and ordner.is_dir():
        direkt = ordner / f"{thread_id}.jsonl"
        if direkt.is_file():
            dateien = [direkt]
    seit_utc = seit.astimezone(timezone.utc)

    def rollout_zeit(obj: dict[str, Any]) -> datetime | None:
        roh = obj.get("timestamp")
        if not isinstance(roh, str) or not roh.strip():
            return None
        try:
            zeit = datetime.fromisoformat(roh.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        if zeit.tzinfo is None or zeit.utcoffset() is None:
            return None
        zeit = zeit.astimezone(timezone.utc)
        if zeit < seit_utc:
            return None
        return zeit

    for datei in dateien:
        try:
            lines = datei.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        nachricht_gesehen = False
        user_ts: datetime | None = None
        for raw in lines:
            raw = raw.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(obj, dict):
                continue
            ts = rollout_zeit(obj)
            user_txt = _rollout_nutzertext(obj).strip()
            if user_txt:
                # Jeder Nutzereintrag beendet einen offenen Kandidaten; nur ein
                # gültig datierter, exakt passender Eintrag kann neu beginnen.
                if ts is not None and user_txt == erwartet:
                    nachricht_gesehen = True
                    user_ts = ts
                else:
                    nachricht_gesehen = False
                    user_ts = None
                continue
            if nachricht_gesehen:
                if ts is None or user_ts is None or ts <= user_ts:
                    continue
                antw = ack._antwort_text(obj)
                if not antw and obj.get("role") == "assistant":
                    antw = ack._text(obj.get("content"))
                if antw:
                    return True
    return False


def senden(
    harness: str,
    sitzung_id: str,
    thema: str,
    nachricht: str,
    *,
    transport: Transport | None = None,
    agy_fn: AgyFn | None = None,
    hermes_db: Path | None = None,
    codex_ordner: Path | None = None,
    praefix: str | None = None,
    quelle_harness: str | None = None,
    quelle_kennung: str | None = None,
    hops: Sequence[str] | None = None,
    als_user: bool = False,
    hintergrund: bool = False,
    codex_beleg: Callable[[str], None] | None = None,
) -> SendeErgebnis:
    """Sendet eine freie Rückmeldung/Antwort rollenneutral an die gebundene Chat-Sitzung.

    `hintergrund=True` startet nur bei Hermes den Lauf abgekoppelt und meldet sofort
    `eingereiht`; alle anderen Wege bleiben unverändert.
    """
    h_kan = chat_inspektor._HARNESS_KANONISCH.get((harness or "").strip().lower(), (harness or "").strip().lower())
    thema_sauber = chat_inspektor._normalisiere_thema(thema)
    text = (nachricht or "").strip()
    if chat_inspektor.ist_sensibles_thema(thema_sauber):
        return SendeErgebnis(
            False,
            "gesperrt",
            h_kan or harness,
            sitzung_id,
            f"Thema {thema_sauber} ist sensibel; Rückdelegation bleibt exklusiv bei Hermes.",
        )
    if not text:
        return SendeErgebnis(False, "fehler", h_kan, sitzung_id, "Die Nachricht darf nicht leer sein.")
    if h_kan not in ("agy", "codex", "claude", "hermes"):
        return SendeErgebnis(False, "fehler", h_kan, sitzung_id, f"Unbekannter Ziel-Harness: {harness!r}.")
    if not isinstance(sitzung_id, str) or modi.VORGANG_ID_MUSTER.fullmatch(sitzung_id) is None:
        return SendeErgebnis(False, "fehler", h_kan, sitzung_id, "Die gebundene Sitzungskennung ist ungültig.")

    zeit_dt = datetime.now(timezone.utc)
    zeit = zeit_dt.isoformat(timespec="seconds")

    if praefix is not None or quelle_harness is not None or hops is not None:
        text = nachricht_mit_herkunft(
            text,
            praefix=praefix or "OrbitDesk",
            quelle_harness=quelle_harness,
            quelle_kennung=quelle_kennung,
            quelle_thema=thema_sauber,
            ziel_harness=h_kan,
            ziel_thema=thema_sauber,
            hops=tuple(hops or ()),
            zeit=zeit,
        )

    if h_kan == "agy":
        sender = agy_fn or agy_senden.nachricht_senden
        if als_user:
            status = sender(sitzung_id, text, titel=thema_sauber, als_user=True)
        else:
            status = sender(sitzung_id, text, titel=thema_sauber)
        if status == "ok":
            return SendeErgebnis(True, "zugestellt", "agy", sitzung_id, f"Nachricht an Antigravity ({thema_sauber}) zugestellt.")
        return SendeErgebnis(False, "fehler", "agy", sitzung_id, f"Antigravity-Zustellung fehlgeschlagen ({status}).")

    if h_kan == "codex":
        exe = codex_senden.programm() if transport is None else (codex_senden.programm() or "codex.exe")
        if not exe:
            return SendeErgebnis(False, "fehler", "codex", sitzung_id, "Codex-Programm nicht gefunden.")
        befehl = [exe, "queue", "--thread", sitzung_id, "--message", text, "--resume"]
        if transport is None:
            codex_daemon.sicherstellen(exe)
        try:
            if codex_beleg:
                codex_beleg(text)
            rc = (transport or codex_senden._transport)(befehl, TIMEOUT_SEKUNDEN)
        except codex_senden.ResumeFehlgeschlagen:
            return SendeErgebnis(True, "wartet_auf_weckung", "codex", sitzung_id,
                                 "Eingereiht, aber Codex konnte den Chat nicht aufwecken.")
        except Exception as err:
            return SendeErgebnis(False, "fehler", "codex", sitzung_id, f"Codex-Zustellung fehlgeschlagen ({type(err).__name__}).")
        if rc == 0:
            # Chat + Kanban prüft den Eingang beim Nachladen, ohne hier das ganze Archiv zu lesen.
            if not codex_beleg and codex_rollout_pruefen(sitzung_id, text, seit=zeit_dt, ordner=codex_ordner):
                return SendeErgebnis(
                    True,
                    "zugestellt",
                    "codex",
                    sitzung_id,
                    f"Nachricht an Codex ({thema_sauber}) zugestellt und im Rollout bestätigt.",
                )
            return SendeErgebnis(True, "eingereiht", "codex", sitzung_id, f"Nachricht für Codex ({thema_sauber}) eingereiht.")
        return SendeErgebnis(False, "fehler", "codex", sitzung_id, f"Codex-Queue lieferte Exit {rc}.")

    if h_kan == "hermes":
        exe = hermes_programm() if transport is None else (hermes_programm() or "hermes")
        if not exe:
            return SendeErgebnis(False, "fehler", "hermes", sitzung_id, "Hermes-Programm nicht gefunden.")
        vorher_id = _hermes_letzte_id(sitzung_id, db_pfad=hermes_db)
        befehl = [exe, "chat", "--resume", sitzung_id, "-q", text]
        if hintergrund:
            try:
                _hermes_auftrag_starten(befehl)
            except Exception as err:  # noqa: BLE001 - klare Diagnose statt Absturz
                return SendeErgebnis(
                    False,
                    "fehler",
                    "hermes",
                    sitzung_id,
                    f"Hermes-Auftrag konnte nicht gestartet werden ({type(err).__name__}).",
                )
            return SendeErgebnis(
                True,
                "eingereiht",
                "hermes",
                sitzung_id,
                f"Hermes-Auftrag für {thema_sauber} gestartet; die Antwort entsteht im Zielchat.",
            )
        try:
            rc = (transport or _standard_transport)(befehl, TIMEOUT_SEKUNDEN)
        except Exception as err:
            return SendeErgebnis(False, "fehler", "hermes", sitzung_id, f"Hermes-Zustellung fehlgeschlagen ({type(err).__name__}).")
        if rc == 0:
            if vorher_id is not None and _hermes_nachricht_bestaetigt(
                sitzung_id, text, nach_id=vorher_id, db_pfad=hermes_db
            ):
                return SendeErgebnis(
                    True,
                    "zugestellt",
                    "hermes",
                    sitzung_id,
                    f"Nachricht an Hermes ({thema_sauber}) zugestellt und in der Sitzungsdatenbank bestätigt.",
                )
            return SendeErgebnis(
                True,
                "eingereiht",
                "hermes",
                sitzung_id,
                f"Hermes-CLI endete mit Exit 0, neuer Sitzungseintrag für {thema_sauber} steht noch aus.",
            )
        return SendeErgebnis(False, "fehler", "hermes", sitzung_id, f"Hermes endete mit Exit {rc}.")

    # Claude: atomare Rückmeldungsdatei unter chat_nachrichten/claude/<sitzung_id>/<id>.json
    nid = "msg-" + uuid.uuid4().hex[:12]
    ordner = _sitzung_ordner("claude", sitzung_id)
    ordner.mkdir(parents=True, exist_ok=True)
    eintrag = {
        "art": "rueckmeldung",
        "id": nid,
        "thema": thema_sauber,
        "sitzung_id": sitzung_id,
        "nachricht": text,
        "zeit": zeit,
    }
    signale._atomar_schreiben(ordner / f"{nid}.json", json.dumps(eintrag, ensure_ascii=False, indent=2))
    if hat_claude_watch(sitzung_id):
        _wecke_claude_signal(sitzung_id, zeit)
        return SendeErgebnis(
            True,
            "eingereiht",
            "claude",
            sitzung_id,
            f"Rückmeldung für Claude ({thema_sauber}) eingereiht und Wecksignal ausgelöst.",
            nachricht_id=nid,
        )
    return SendeErgebnis(
        True,
        "wartet_auf_sitzungsaktivitaet",
        "claude",
        sitzung_id,
        f"Rückmeldung für Claude ({thema_sauber}) abgelegt; wartet auf Sitzungsaktivität (Alt-Sitzung ohne FileChanged-Watch).",
        nachricht_id=nid,
    )
