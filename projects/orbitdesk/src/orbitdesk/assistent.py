"""Ablauf des Wechselassistenten (Baustein K4): „Thema X: alter Chat → neuer Chat" ohne Tippen.

Reihenfolge nach G8: erst gibt der **alte** Master ab, dann wird die Rolle gesetzt, dann wird dem
**neuen** Master zugestellt. Zwei Einstiege, beide ohne Oberfläche:

* `uebergeben(...)` legt den Vorgang an (Write-ahead, Vorzustand = Profil und wörtlicher Markentext),
  schickt dem alten Chat den Abgabe-Auftrag und ruft danach einmal `fortsetzen` auf.
* `fortsetzen(id)` ist der **idempotente Takt** (später von Leiste/Fenster alle paar Sekunden gerufen):
  Frist prüfen (10 min), Rolle setzen, neuen Chat benachrichtigen. Mehrfaches Aufrufen sendet nie doppelt.

Regeln, die den Ablauf tragen:

* **Transporte laufen nie unter der Themensperre und nie unter der Dateisperre.** Gesperrt wird nur,
  um zu prüfen und die Phase zu setzen (`postfach.abholen` und `quittieren` warten nur
  `THEMENSPERRE_FRIST`; Codex darf nach G8d quittieren, bevor der Rückgabewert da ist).
* **Write-ahead und Vergleich-und-Setzen:** vor jedem Senden steht die Phase `abgabe_sende` bzw. `sende`
  auf der Platte (`phase_gewinnen`); wer den Wechsel verliert, sendet nicht. Ein Absturz dazwischen heißt
  „unklar" – es wird **nie** automatisch neu gesendet.
* **Zustellwege:** Codex über `codex.exe queue --thread <Kennung> --message <Text>` (Argumentliste, keine
  Shell); Claude, Hermes und Antigravity über das Postfach (`postfach.einlegen`). Der Text besteht aus festen
  Satzbausteinen (`postfach.TEXTE`) – keine Chat-Kennung, kein Titel, kein Dateiinhalt.
* **Kennungen** der Chats liegen nur in `assistent.json` (lokal, G9); Protokoll (`protokoll.py`),
  Meldungen und CLI-Ausgaben nennen sie nie.
* Ein Transport gilt nur als **fehlgeschlagen**, wenn der Kindprozess nachweislich nicht gestartet ist
  (`START_FEHLER`, `codex.exe` nicht gefunden); Rückgabewert ≠ 0, Zeitüberschreitung oder jede andere
  Ausnahme gelten konservativ als **unklar**.

Noch nicht Teil dieses Bausteins: Ruhenachweis aus dem Statusregister (G8b, P3/P6), Empfang im
Claude-/Hermes-Chat (P3a/P6) und die Oberfläche (P5).
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from . import assistent_vorgaenge as av
from . import aktivierung, besitz, codex_daemon, codex_senden, modi, paare, postfach, protokoll, vorgaenge, zustand
from .assistent_vorgaenge import AssistentFehler
from .codex_senden import Transport
from .signale import _iso

ABGABE_FRIST = timedelta(minutes=10)
ABGABE_WEG = {"ok": "abgabe_angefragt", "fehler": "abgabe_fehler", "unklar": "abgabe_unklar"}
NEU_WEG = {"ok": "gesendet", "fehler": "fehler", "unklar": "unklar",
           vorgaenge.WARTET_AUF_WECKUNG: vorgaenge.WARTET_AUF_WECKUNG}
NEU_FEHLER = {"fehler": "Zustellung nicht gestartet", "unklar": "Zustellung unklar – nicht erneut gesendet",
              vorgaenge.WARTET_AUF_WECKUNG: vorgaenge.WECKUNG_WARTET}
_NACH_ABGABE = ("abgegeben", "abgabe_uebersprungen")   # Abgabe erledigt, Rolle noch nicht gesetzt

__all__ = ["ABGABE_FRIST", "AssistentFehler", "ChatRef", "fortsetzen", "uebergeben"]


@dataclass(frozen=True)
class ChatRef:
    """Ein Chat: Werkzeug (`claude|codex|hermes|agy`) und Kennung nach G6-Muster `^[A-Za-z0-9_-]{1,80}$`.

    Die Fehlermeldungen nennen die Kennung nie.
    """
    werkzeug: str
    kennung: str

    def __post_init__(self) -> None:
        if not isinstance(self.werkzeug, str) or self.werkzeug not in modi.ZIEL_ROLLEN:
            raise AssistentFehler(f"Chat-Werkzeug unzulässig (erlaubt: {', '.join(modi.ZIEL_ROLLEN)})")
        if not isinstance(self.kennung, str) or modi.VORGANG_ID_MUSTER.fullmatch(self.kennung) is None:
            raise AssistentFehler(f"Chat-Kennung unzulässig (erlaubt: {modi.VORGANG_ID_MUSTER.pattern})")

    def als_dict(self) -> dict:
        return {"werkzeug": self.werkzeug, "kennung": self.kennung}

    @staticmethod
    def aus_dict(roh: dict | None) -> "ChatRef | None":
        """Referenz aus der gespeicherten Form (bereits von `assistent_vorgaenge.chat_dict` geprüft)."""
        return None if roh is None else ChatRef(roh["werkzeug"], roh["kennung"])


# --- Transporte ----------------------------------------------------------------------

def _codex_senden(kennung: str, text: str, transport: Transport | None, *, resume: bool = False,
                  weckphase: bool = False) -> str:
    """Nachricht per `codex.exe queue` senden → `ok` | `fehler` (nachweislich nicht gestartet) | `unklar`.

    Läuft immer außerhalb von Themen- und Dateisperre. `--resume` wird immer angehängt (gewünscht: dass
    Codex nach jeder Übergabe autonom weiterarbeitet); `resume` bleibt nur aus Kompatibilitätsgründen und ist
    wirkungslos. `ok` heißt nur „Queue hat angenommen“. Ohne Test-Transport wird vorher der lokale
    Codex-Daemon sichergestellt (ein Fehlschlag blockiert den Versand nie).
    """
    programm = codex_senden.programm()
    if programm is None:
        return "fehler"
    liste = [programm, codex_senden.QUEUE, "--thread", kennung, "--message", text, "--resume"]
    if transport is None:
        codex_daemon.sicherstellen(programm)
    try:
        rc = (transport or codex_senden._transport)(liste, codex_senden.TIMEOUT_SEKUNDEN)
    except codex_senden.ResumeFehlgeschlagen:
        return vorgaenge.WARTET_AUF_WECKUNG if weckphase else "unklar"
    except codex_senden.START_FEHLER:
        return "fehler"
    except Exception:  # noqa: BLE001 - alles nach dem Start gilt konservativ als unklar
        return "unklar"
    return "ok" if rc == 0 else "unklar"


def _postfach_legen(ref: ChatRef, vorgang_id: str, thema: str, art: str) -> bool:
    """Nachricht ins Postfach legen; `False` bei jeder Ausnahme (Datei nicht geschrieben)."""
    try:
        postfach.einlegen(ref.werkzeug, ref.kennung, vorgang_id, thema, art, paare.laufend_bilden(thema))
    except Exception:  # noqa: BLE001
        return False
    return True


# --- Hilfen --------------------------------------------------------------------------

def _os_ursache(fehler: BaseException) -> BaseException | None:
    """Erste `OSError`/`SperrFehler` in der Ausnahmekette (`__cause__`/`__context__`), auch die Ausnahme selbst."""
    gesehen: set[int] = set()
    aktuell: BaseException | None = fehler
    while aktuell is not None and id(aktuell) not in gesehen and len(gesehen) < 20:
        if isinstance(aktuell, (OSError, zustand.SperrFehler)):
            return aktuell
        gesehen.add(id(aktuell))
        aktuell = aktuell.__cause__ or aktuell.__context__
    return None


def _assistentfehler(fehler: BaseException, *, vorspann: str = "") -> AssistentFehler:
    """`AssistentFehler` aus einer fremden Ausnahme – **nie** mit deren Text (er kann Pfade enthalten).

    * Steckt ein `OSError` in der Kette: fester Text mit der Fehlerklasse ("Besitz- oder Datendatei nicht
      lesbar (PermissionError)"); ein `SperrFehler`: "Sperre gerade belegt (SperrFehler)".
    * Sonst nur die Klasse (`vorspann (ModusFehler)`). Lesbare Prüftexte („Thema unbekannt …") erzeugt
      `uebergeben` selbst, bevor fremder Code läuft (Positivliste statt Pfadfilter).
    Die Ursache bleibt über `from fehler` an der Kette.
    """
    ursache = _os_ursache(fehler)
    if ursache is not None:
        if isinstance(ursache, zustand.SperrFehler):
            text = f"Sperre gerade belegt ({type(ursache).__name__})"
        else:
            text = f"Besitz- oder Datendatei nicht lesbar ({type(ursache).__name__})"
        return AssistentFehler(f"{vorspann}: {text}" if vorspann else text)
    return AssistentFehler(f"{vorspann or 'Fehler'} ({type(fehler).__name__})")


def _markentext(thema: str, repo: Path | None, *, ohne_paar: bool = False) -> str:
    _, master_datei = modi._paar_pruefen(thema, repo, ohne_paar=ohne_paar)
    return modi._besitz_text_lesen(master_datei)


def _laeuft(vorgang: av.Vorgang) -> bool:
    """Ein Vorgang blockiert einen neuen Wechsel nur, solange die Rolle nicht gesetzt ist oder gesendet wird."""
    return vorgang.phase in av.WECHSEL_BLOCKIEREND


def _aware(zeit: datetime) -> datetime:
    return zeit if zeit.tzinfo else zeit.replace(tzinfo=timezone.utc)


AUTOMATIK_PUNKT_GRUND = "Übergabepunkt fehlt, ist abgelaufen oder verändert – Transport blockiert"


def _automatik_punkt_ok(vorgang: av.Vorgang, repo: Path | None, jetzt: datetime,
                        git: Callable[[Path, list[str]], str] | None) -> bool:
    """Gesicherter Übergabepunkt eines automatischen Vorgangs noch gültig? (lesend, wirft nie)

    Frisch gelesener HEAD, Kopfzeit, Hash und Alter (≤ 2 h, gegen `jetzt`) müssen zum gespeicherten Nachweis passen;
    die Kopfzeit muss strikt **vor** dem gespeicherten Reservierungszeitpunkt `abgabe_seit` liegen.
    """
    from .abgabe_nachweis import passt, pruefen
    try:
        vor = datetime.fromisoformat(str(vorgang.abgabe_seit).replace("Z", "+00:00"))
        gespeichert = vorgang.abgabe_nachweis if isinstance(vorgang.abgabe_nachweis, dict) else {}
        ab = None   # Ausnahme „toter Vorbesitzer“ nur mit gespeichertem Nachweis `ausnahme_alter: true` + gültiger Zeit
        if gespeichert.get("ausnahme_alter") is True:
            ab = _iso(gespeichert.get("besitz_zeit"))
            if ab is None:
                return False
        return passt(vorgang, pruefen(vorgang.thema, vorgang, repo, jetzt, git=git, vorab=True, vor=vor, ohne_paar=True,
                                      ohne_altersgrenze_ab=ab))
    except Exception:  # noqa: BLE001 - nicht prüfbar heißt: nicht senden
        return False


AUTOMATIK_ZIEL_GRUND = "Zielchat nicht mehr aktiv oder neu zugeordnet – Transport blockiert"
_HERMES_POSTFACH_HINWEIS = (
    "OrbitDesk: Neue Uebergabenachricht liegt im lokalen Postfach bereit. "
    "Bitte Postfach pruefen und uebernehmen."
)


def _automatik_ziel_ok(vorgang: av.Vorgang) -> bool:
    """Prüft den gebundenen Zielchat für alle 4 Harnesses (`claude|codex|agy|hermes`, #106/#209)."""
    try:
        nach = vorgang.nach_chat
        if not isinstance(nach, dict) or nach.get("werkzeug") != vorgang.ziel:
            return False
        kennung = nach.get("kennung")
        if not isinstance(kennung, str) or not kennung:
            return False
        if vorgang.ziel == "codex":
            from .kaskade import ziel_chat_fuer

            return ziel_chat_fuer(vorgang.thema, "codex") == nach
        from . import chat_zuordnung
        zuordnung = chat_zuordnung.zuordnung_lesen()
        return zuordnung.get(f"{vorgang.ziel}:{kennung}") == vorgang.thema
    except Exception:  # noqa: BLE001 - nicht prüfbar: kein Versand
        return False


def _hermes_wecken(
    kennung: str,
    thema: str,
    *,
    hermes_transport: Callable[[list[str]], int] | None = None,
) -> str:
    """Nicht-blockierender Weck-Impuls für einen gebundenen Hermes-Chat (ohne Geheimnisse/Inhalte)."""
    import os
    import subprocess
    from . import chat_nachricht

    exe = chat_nachricht.hermes_programm()
    if not exe and hermes_transport is None:
        return "kein_cli"
    befehl = [exe or "hermes", "chat", "--resume", kennung, "-q", _HERMES_POSTFACH_HINWEIS]
    if hermes_transport is not None:
        try:
            rc = hermes_transport(befehl)
        except Exception:  # noqa: BLE001
            return "ausnahme"
        return "ok" if rc == 0 else f"exit_{rc}"
    try:
        kwargs: dict[str, object] = {
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen(befehl, **kwargs)  # noqa: S603
        return "ok"
    except OSError:
        return "startfehler"


def _automatik_blockieren(vorgang: av.Vorgang, grund: str = AUTOMATIK_PUNKT_GRUND) -> av.Vorgang:
    """Sichtbaren Grund am Vorgang festhalten (einmalig); Phase und Besitz bleiben unverändert."""
    if vorgang.fehler == grund:
        return vorgang

    def setzen(alt: list[av.Vorgang]) -> list[av.Vorgang]:
        return [replace(v, fehler=grund) if v.id == vorgang.id and v.phase == vorgang.phase else v
                for v in alt]

    av.aendern(setzen)
    phase = "automatik_punkt_blockiert" if grund == AUTOMATIK_PUNKT_GRUND else "automatik_ziel_blockiert"
    protokoll.schreiben(vorgang.id, vorgang.thema, phase, vorgang.phase)
    return replace(vorgang, fehler=grund)


def _frist_abgelaufen(vorgang: av.Vorgang, jetzt: datetime) -> bool:
    """Frist ab `abgabe_seit` (ersatzweise `zeit`); eine nicht lesbare Zeit gilt als **nicht** abgelaufen."""
    try:
        beginn = datetime.fromisoformat(vorgang.abgabe_seit or vorgang.zeit)
    except ValueError:
        return False
    return _aware(jetzt) - _aware(beginn) >= ABGABE_FRIST


def _echte_uhr() -> datetime:
    return datetime.now(timezone.utc)


def _uhr_fuer(jetzt: datetime | None, uhr: Callable[[], datetime] | None = None) -> Callable[[], datetime]:
    """Uhr für Phasenwechsel **nach** einem Transport (Versand, Zustellung, Abgabe).

    Ausdrücklich übergeben: diese Uhr. Sonst gilt ein vom Aufrufer eingespeistes `jetzt` fest (Tests bleiben
    deterministisch); ohne eingespeistes `jetzt` ist es die echte Uhr. So trägt `Vorgang.zeit` – Grundlage der
    Kaskaden-Abkühlzeit – das Ende des Transports statt eines vor dem Transport ermittelten Werts.
    """
    if uhr is not None:
        return uhr
    if jetzt is None:
        return _echte_uhr
    return lambda: jetzt


# --- Einstieg 1: übergeben ------------------------------------------------------------

def uebergeben(thema: str, ziel: str, *, von_chat: ChatRef | None = None, nach_chat: ChatRef | None = None,
               repo: Path | None = None, jetzt: datetime | None = None,
               transport: Transport | None = None, agy_transport: Callable[[list[str], dict[str, str], int], tuple[int, str]] | None = None,
               hermes_transport: Callable[[list[str]], int] | None = None,
               abgabe_modus: str = "frist",
               git: Callable[[Path, list[str]], str] | None = None,
               uhr: Callable[[], datetime] | None = None) -> av.Vorgang:
    """Einen Wechsel starten: Vorgang anlegen, dem alten Chat den Abgabe-Auftrag schicken, einmal fortsetzen.

    Alle Prüfungen laufen vor jeder Nebenwirkung; ein Fehler (`AssistentFehler`) ändert nichts.
    Ohne `von_chat` wird die Abgabe sofort übersprungen („kein alter Chat gewählt"), ohne `nach_chat`
    bleibt der Vorgang nach dem Rollensetzen auf `rolle_gesetzt` (Zustellung später nachholbar).
    `uhr` liefert die Zeit für Phasenwechsel nach einem Transport (siehe `_uhr_fuer`).
    """
    uhr = _uhr_fuer(jetzt, uhr)
    jetzt = jetzt or datetime.now(timezone.utc)
    if abgabe_modus not in ("frist", "warten"):
        raise AssistentFehler("Abgabemodus unzulässig")
    if abgabe_modus == "warten" and (von_chat is None or nach_chat is None):
        raise AssistentFehler("Geprüftes Abwarten benötigt alten und neuen Chat")
    try:
        paare.thema_pruefen(thema)
    except paare.PaarFehler as fehler:   # die ungeprüfte Eingabe nie wiederholen (R6/1)
        raise AssistentFehler(f"Thema unzulässig (erlaubt: {paare.THEMA_MUSTER.pattern})") from fehler
    try:
        bekannt = any(p.thema == thema for p in paare.lesen())
    except Exception as fehler:  # noqa: BLE001 - Lesefehler nie mit Text (Pfad) weitergeben
        raise _assistentfehler(fehler, vorspann="Paare nicht lesbar") from fehler
    if not bekannt:
        raise AssistentFehler(f"Thema unbekannt (kein vorhandenes Paar): {thema}")
    if not isinstance(ziel, str) or ziel not in modi.ZIEL_ROLLEN:
        raise AssistentFehler(f"Zielrolle unzulässig (erlaubt: {', '.join(modi.ZIEL_ROLLEN)})")
    for name, ref in (("alter", von_chat), ("neuer", nach_chat)):
        if ref is not None and not isinstance(ref, ChatRef):
            raise AssistentFehler(f"Der {name} Chat ist keine Chat-Referenz")
    if nach_chat is not None and nach_chat.werkzeug != ziel:
        raise AssistentFehler("Der neue Chat gehört nicht zur Zielrolle")
    if von_chat is not None and von_chat == nach_chat:
        raise AssistentFehler("Alter und neuer Chat sind derselbe")

    try:
        with zustand.thema_sperre(thema) as frei:         # nicht blockierend: belegt = sofort melden
            if not frei:
                raise AssistentFehler("Thema gerade belegt")
            vorgang = _anlegen(thema, ziel, von_chat, nach_chat, repo, jetzt, abgabe_modus)
    except (modi.ModusFehler, zustand.SperrFehler, OSError) as fehler:
        raise _assistentfehler(fehler, vorspann="Wechsel nicht gestartet") from fehler

    # Ab hier ohne Sperre: Transporte laufen nie unter Themen- oder Dateisperre. Jede Ausnahme, die von hier an
    # entweicht (z. B. ein OSError aus `abgabe_ergebnis`), wird zu einem bereinigten `AssistentFehler`. Bleibt dabei
    # `abgabe_sende` stehen, ist das richtig: die Wiederaufnahme macht daraus `abgabe_unklar`, nie neu senden.
    try:
        laufend = paare.laufend_bilden(thema)
        if von_chat is None:
            protokoll.schreiben(vorgang.id, thema, "abgabe_uebersprungen", "kein alter Chat gewählt")
        else:
            _abgabe_senden(vorgang, von_chat, laufend, transport)
        try:
            return fortsetzen(vorgang.id, repo=repo, jetzt=jetzt, transport=transport, agy_transport=agy_transport,
                              hermes_transport=hermes_transport, git=git, uhr=uhr)
        except AssistentFehler as fehler:
            # Der Vorgang steht; `masterwechsel fortsetzen` zeigt den Fehler erneut und macht weiter.
            # Nur die Fehlerklasse ins Protokoll: Ausnahmetexte können Pfade enthalten.
            protokoll.schreiben(vorgang.id, thema, "fortsetzen_fehlgeschlagen",
                                type(fehler.__cause__ or fehler).__name__)
            return av.finden(vorgang.id) or vorgang
    except AssistentFehler:
        raise
    except Exception as fehler:  # noqa: BLE001 - nach dem Anlegen verlässt nur ein bereinigter AssistentFehler die Funktion
        raise _assistentfehler(fehler, vorspann="Wechsel nicht abgeschlossen") from fehler


def _anlegen(thema: str, ziel: str, von_chat: ChatRef | None, nach_chat: ChatRef | None,
             repo: Path | None, jetzt: datetime, abgabe_modus: str = "frist") -> av.Vorgang:
    """Unter gehaltener Themensperre: prüfen, `vorbereitet` mit Vorzustand anlegen, Abgabe beginnen/überspringen."""
    if any(v.thema == thema and _laeuft(v) for v in av.lesen_geprueft()):
        raise AssistentFehler("Wechsel läuft bereits")
    profil = modi.profil(thema)
    text = _markentext(thema, repo)
    alt = besitz.besitzer(text)
    if alt not in modi.ZIEL_ROLLEN:
        # Nur bekannte Wörter nennen; `besitzer` liefert sonst das erste Wort des Dateiinhalts (R5/1).
        anzeige = alt if alt == besitz.RESERVIERT else "unbekannt"
        raise AssistentFehler(f"Thema ist gerade nicht übergebbar (Besitz: {anzeige})")
    if von_chat is not None and von_chat.werkzeug != alt:
        raise AssistentFehler(f"Der alte Chat gehört nicht zum aktuellen Master ({alt})")
    vorgang = av.Vorgang(
        av.neue_id(jetzt), thema, ziel, alt, "vorbereitet", jetzt.isoformat(),
        {"master": profil.master, "worker": profil.worker, "modell": profil.modell}, text,
        von_chat=None if von_chat is None else von_chat.als_dict(),
        nach_chat=None if nach_chat is None else nach_chat.als_dict(),
        abgabe_modus=abgabe_modus)
    av.aendern(lambda liste: [*liste, vorgang])
    protokoll.schreiben(vorgang.id, thema, "angelegt", f"{alt} -> {ziel}")
    if von_chat is None:
        neu = av.abgabe_ueberspringen(vorgang.id, "kein alter Chat gewählt")
    else:
        neu = av.abgabe_beginnen(vorgang.id)
    return neu or vorgang


def _abgabe_senden(vorgang: av.Vorgang, ref: ChatRef, laufend: str, transport: Transport | None) -> None:
    """Abgabe-Auftrag an den alten Chat (Phase ist bereits `abgabe_sende`), Ergebnis über `abgabe_ergebnis`."""
    protokoll.schreiben(vorgang.id, vorgang.thema, "abgabe_zustellweg", ref.werkzeug)
    if ref.werkzeug == "codex":
        text = postfach.text("abgabe_auftrag", vorgang.thema, laufend, vorgang.id,
                             abgabe_modus=vorgang.abgabe_modus)
        ergebnis = ABGABE_WEG[_codex_senden(ref.kennung, text, transport)]
    else:
        ok = _postfach_legen(ref, vorgang.id, vorgang.thema, "abgabe_auftrag")
        ergebnis = ABGABE_WEG["ok" if ok else "fehler"]
    av.abgabe_ergebnis(vorgang.id, ergebnis)
    protokoll.schreiben(vorgang.id, vorgang.thema, "abgabe_ergebnis", ergebnis)


# --- Einstieg 2: fortsetzen (idempotenter Takt) ---------------------------------------

def fortsetzen(vorgang_id: str, *, repo: Path | None = None, jetzt: datetime | None = None,
               transport: Transport | None = None,
               agy_transport: Callable[[list[str], dict[str, str], int], tuple[int, str]] | None = None,
               hermes_transport: Callable[[list[str]], int] | None = None,
               git: Callable[[Path, list[str]], str] | None = None,
               uhr: Callable[[], datetime] | None = None) -> av.Vorgang:
    """Einen Vorgang so weit bringen, wie es jetzt sicher geht; mehrfaches Aufrufen sendet nie doppelt.

    1. Frist: offene Abgabe älter als `ABGABE_FRIST` → übersprungen; der Gewinner dieses Wechsels
        schickt dem alten Chat die Info (ein Fehler dabei hält nichts auf).
    2. Abgabe erledigt (`abgegeben`/`abgabe_uebersprungen`): Marke noch wie im Vorzustand → Rolle setzen,
        sonst `verworfen` („Stand geändert").
    3. `rolle_gesetzt` mit neuem Chat: `sende` (Write-ahead) → Zustellung → `gesendet` | `im_postfach` |
        `fehler` | `unklar`. Ohne neuen Chat bleibt es bei `rolle_gesetzt`.

    Alle anderen Phasen bleiben unverändert. Unbekannte ID: `AssistentFehler`.
    `uhr` liefert die Zeit für Phasenwechsel nach dem Transport (siehe `_uhr_fuer`).
    """
    uhr = _uhr_fuer(jetzt, uhr)
    try:
        modi.vorgang_id_pruefen(vorgang_id)
    except modi.ModusFehler as fehler:   # die ungeprüfte Eingabe nie wiederholen (R6/1)
        raise AssistentFehler(f"Vorgangskennung unzulässig (erlaubt: {modi.VORGANG_ID_MUSTER.pattern})") from fehler
    jetzt = jetzt or datetime.now(timezone.utc)
    try:
        vorgang = av.finden(vorgang_id)
        if vorgang is None:
            raise AssistentFehler(f"Vorgang unbekannt: {vorgang_id}")
        vorgang = _frist(vorgang, repo=repo, jetzt=jetzt, transport=transport)
        vorgang = _rolle_setzen(vorgang, repo=repo, jetzt=jetzt, transport=transport, git=git)
        vorgang = _zustellen(vorgang, repo=repo, jetzt=jetzt, transport=transport, agy_transport=agy_transport,
                             hermes_transport=hermes_transport, git=git, uhr=uhr)
        if vorgang.ziel == "codex":
            if vorgang.automatik_id and vorgang.phase in av.AUTOMATIK_BESTAETIGBAR:
                vorgang = av.automatik_bestaetigen(vorgang.id, repo) or vorgang
            if (vorgang.phase in vorgaenge.WECKPHASEN
                    and vorgaenge.weckfrist_abgelaufen(vorgang.zustellung_seit or vorgang.zeit, jetzt)):
                vorgang = av.phase_wechseln(
                    vorgang.id, (vorgang.phase,), "unklar", jetzt=jetzt, fehler=vorgaenge.WECKUNG_UNBESTAETIGT,
                ) or av.finden(vorgang.id) or vorgang
    except AssistentFehler:
        raise
    except Exception as fehler:  # noqa: BLE001
        # Eine nicht geschriebene Phase gilt nicht als gewonnen (Vergleich-und-Setzen): es wurde nichts gesendet,
        # der nächste Takt versucht es erneut. Die Meldung nennt nur die Fehlerart (keine Pfade).
        raise _assistentfehler(fehler, vorspann="Vorgang gerade nicht bearbeitbar") from fehler
    return vorgang


def _frist(vorgang: av.Vorgang, *, repo: Path | None, jetzt: datetime, transport: Transport | None) -> av.Vorgang:
    """Frist abgelaufen -> nur die Phase `abgabe_uebersprungen`. Die Info an den alten Chat geht **nicht** hier raus,
    sondern erst, wenn `_rolle_setzen` die Rolle wirklich gesetzt hat (sonst hörte der alte Master "du führst nicht
    mehr", obwohl er noch Master ist)."""
    if vorgang.abgabe_modus != "frist" or vorgang.phase not in av.ABGABE_FRISTBAR or not _frist_abgelaufen(vorgang, jetzt):
        return vorgang
    neu, gewonnen = av.phase_gewinnen(vorgang.id, av.ABGABE_FRISTBAR, "abgabe_uebersprungen",
                                      jetzt=jetzt, abgabe="uebersprungen", fehler="Frist abgelaufen")
    if gewonnen:
        protokoll.schreiben(vorgang.id, vorgang.thema, "abgabe_uebersprungen", "Frist abgelaufen")
    return neu or vorgang              # nicht gewonnen: zwischenzeitlich quittiert oder von einem anderen Takt erledigt


def _info_entfaellt(vorgang: av.Vorgang, repo: Path | None) -> str | None:
    """Grund (fester Text), warum die Info nicht mehr gilt, sonst `None`.

    Nach einem schnellen Rückwechsel führt der alte Master das Thema vielleicht wieder: die Info ginge dann an den
    falschen Empfänger. Sie wird nur gesendet, solange der Vorgang nicht verworfen ist und die Marke noch genau
    diesen Wechsel trägt (`<Ziel> … assistent <Thema> <Vorgang>`). Nicht lesbar = im Zweifel nicht senden.
    """
    try:
        aktuell = av.finden(vorgang.id)
        if aktuell is None or aktuell.phase == "verworfen":
            return "Vorgang verworfen"
        text = _markentext(vorgang.thema, repo)
    except Exception:  # noqa: BLE001
        return "Marke nicht lesbar"
    if besitz.assistent_marke(text) != (vorgang.ziel, vorgang.thema, vorgang.id):
        return "Marke gehört nicht mehr zu diesem Vorgang"
    return None


def _info_senden(vorgang: av.Vorgang, ref: ChatRef, transport: Transport | None, repo: Path | None = None) -> None:
    """Dem alten Chat sagen, dass er das Thema nicht mehr führt; nur der Gewinner des Rollensetzens ruft das."""
    grund = _info_entfaellt(vorgang, repo)
    if grund is not None:
        protokoll.schreiben(vorgang.id, vorgang.thema, "info_entfallen", grund)
        return
    laufend = paare.laufend_bilden(vorgang.thema)
    try:
        if ref.werkzeug == "codex":
            text = postfach.text("abgabe_info", vorgang.thema, laufend, vorgang.id)
            ok = _codex_senden(ref.kennung, text, transport) == "ok"
        else:
            # Der Aufrufer soll die Themensperre halten (postfach.info_statt_auftrag); ohne sie ist der
            # Ablauf trotzdem sicher (Abholer prüfen die Datei erneut), also läuft er auch bei belegter Sperre.
            with zustand.thema_sperre(vorgang.thema, blockierend=True, frist=av.THEMENSPERRE_FRIST):
                postfach.info_statt_auftrag(ref.werkzeug, ref.kennung, vorgang.id, vorgang.thema, laufend)
            ok = True
    except Exception:  # noqa: BLE001 - die Info hält den Ablauf nie auf
        ok = False
    protokoll.schreiben(vorgang.id, vorgang.thema, "info_gesendet" if ok else "info_fehlgeschlagen", ref.werkzeug)


def _rolle_setzen(vorgang: av.Vorgang, *, repo: Path | None, jetzt: datetime,
                  transport: Transport | None, git: Callable[[Path, list[str]], str] | None = None) -> av.Vorgang:
    if vorgang.phase not in _NACH_ABGABE:
        return vorgang
    info_an: ChatRef | None = None
    try:
        with zustand.thema_sperre(vorgang.thema, blockierend=True, frist=av.THEMENSPERRE_FRIST) as frei:
            if not frei:
                return vorgang          # Thema belegt: der nächste Takt versucht es erneut
            aktuell = av.finden(vorgang.id)
            if aktuell is None or aktuell.phase not in _NACH_ABGABE:
                return aktuell or vorgang
            if any(v.thema == aktuell.thema and v.id != aktuell.id and v.phase == "sende" for v in av.lesen_geprueft()):
                return aktuell          # die Nachricht eines anderen Vorgangs geht gerade raus: Marke nicht wechseln
            text = _markentext(aktuell.thema, repo, ohne_paar=bool(aktuell.automatik_id))
            schon_gesetzt = besitz.assistent_marke(text) == (aktuell.ziel, aktuell.thema, aktuell.id)
            eigene_zwischenmarke = (modi.ist_zwischenmarke(text, aktuell.thema)
                                    and text.split()[3] == aktuell.ziel)
            if aktuell.abgabe_modus == "warten" and aktuell.phase == "abgabe_uebersprungen" and not schon_gesetzt:
                return aktuell
            if aktuell.abgabe_modus == "warten" and not schon_gesetzt:
                from .abgabe_nachweis import NachweisFehler, passt, pruefen
                try:
                    nachweis = pruefen(aktuell.thema, aktuell, repo, jetzt, git=git)
                    if not passt(aktuell, nachweis):
                        raise NachweisFehler("Nachweis stimmt nicht mehr mit dem aktuellen Übergabestand überein")
                except Exception as fehler:
                    grund = "Abgabe offen – geprüfter Übergabestand hat sich geändert oder ist nicht prüfbar"
                    if aktuell.fehler != grund:
                        def fehler_setzen(alt: list[av.Vorgang]) -> list[av.Vorgang]:
                            return [replace(v, fehler=grund) if v.id == aktuell.id and v.phase == "abgegeben" and v.fehler != grund else v for v in alt]
                        av.aendern(fehler_setzen)
                        protokoll.schreiben(aktuell.id, aktuell.thema, "abgabe_pruefung_offen", "Stand erneut prüfen")
                    return replace(aktuell, fehler=grund)
            if not schon_gesetzt and not eigene_zwischenmarke and text != aktuell.vorzustand_marke.strip():
                neu, gewonnen = av.phase_gewinnen(aktuell.id, _NACH_ABGABE, "verworfen", jetzt=jetzt, fehler="Stand geändert")
                if gewonnen:
                    protokoll.schreiben(aktuell.id, aktuell.thema, "verworfen", "Stand geändert")
                return neu or aktuell
            if aktuell.automatik_id and not _automatik_ziel_ok(aktuell):
                return _automatik_blockieren(aktuell, AUTOMATIK_ZIEL_GRUND)
            if aktuell.automatik_id and not _automatik_punkt_ok(aktuell, repo, jetzt, git):
                return _automatik_blockieren(aktuell)   # Besitz stimmt, aber der gesicherte Punkt nicht mehr
            if not schon_gesetzt:       # sonst ist ein früherer Lauf nach dem Rollensetzen abgebrochen
                from . import chat_inspektor
                kontingent_behalten = bool(
                    aktuell.automatik_id
                    and aktuell.vorzustand_profil.get("master") == modi.KONTINGENT
                    and not chat_inspektor.ist_sensibles_thema(aktuell.thema)
                )
                modi.master_uebergeben_gesperrt(
                    aktuell.thema, aktuell.ziel, vorgang_id=aktuell.id, repo=repo,
                    kontingent_behalten=kontingent_behalten, ohne_paar=bool(aktuell.automatik_id),
                )
            neu, gewonnen = av.phase_gewinnen(aktuell.id, _NACH_ABGABE, "rolle_gesetzt", jetzt=jetzt)
            if gewonnen:
                protokoll.schreiben(aktuell.id, aktuell.thema, "rolle_gesetzt", aktuell.ziel)
                if neu is not None and neu.abgabe == "uebersprungen":
                    info_an = ChatRef.aus_dict(neu.von_chat)     # ohne alten Chat gibt es nichts zu sagen
            if neu is not None and neu.phase not in (*_NACH_ABGABE, "verworfen"):
                _ueberholte_verwerfen(neu)
            ergebnis = neu or aktuell
    except (modi.ModusFehler, zustand.SperrFehler, OSError) as fehler:
        raise _assistentfehler(fehler, vorspann="Rolle nicht gesetzt") from fehler
    # Erst jetzt, außerhalb der Themensperre und nur für den Gewinner: die Info an den alten Chat. Stürzt das
    # Programm hier ab, geht sie verloren (nie nachsenden); bei einem Fehler steht nur das Protokoll.
    if info_an is not None:
        _info_senden(ergebnis, info_an, transport, repo)
    return ergebnis


def _ueberholte_verwerfen(neu: av.Vorgang) -> None:
    """Unter gehaltener Themensperre: alle anderen Vorgänge des Themas, deren Rolle schon gesetzt war, verwerfen.

    Die Marke gehört jetzt `neu`; ältere Vorgänge (Phasen `av.UEBERHOLBAR`) sind nach G3 ungültig, ihre
    Postfachdateien werden beim Abholen verworfen. Ein einziger `av.aendern`-Schritt, danach je ein Protokolleintrag.
    """
    jetzt = datetime.now(timezone.utc).isoformat()
    verworfen: list[av.Vorgang] = []

    def aendere(alt: list[av.Vorgang]) -> list[av.Vorgang]:
        ergebnis = []
        for v in alt:
            if v.thema == neu.thema and v.id != neu.id and v.phase in av.UEBERHOLBAR:
                v = replace(v, phase="verworfen", fehler="überholt", zeit=jetzt)
                verworfen.append(v)
            ergebnis.append(v)
        return ergebnis

    av.aendern(aendere)
    for v in verworfen:
        protokoll.schreiben(v.id, v.thema, "verworfen", "überholt")


def _zustellen(vorgang: av.Vorgang, *, repo: Path | None, jetzt: datetime,
               transport: Transport | None,
               agy_transport: Callable[[list[str], dict[str, str], int], tuple[int, str]] | None = None,
               hermes_transport: Callable[[list[str]], int] | None = None,
               git: Callable[[Path, list[str]], str] | None = None,
               uhr: Callable[[], datetime] | None = None) -> av.Vorgang:
    uhr = uhr or _uhr_fuer(jetzt)
    ref = ChatRef.aus_dict(vorgang.nach_chat)
    if vorgang.phase != "rolle_gesetzt" or ref is None:
        return vorgang                  # ohne neuen Chat später nachholbar ("Zustellung nachholen")
    # Markenprüfung und `sende`-Gewinn gehören unter dieselbe Themensperre: sonst könnte ein zweiter Wechsel
    # dazwischen seine Marke schreiben und der alte Vorgang schickte einen veralteten Übernahmeauftrag.
    # Der Transport selbst läuft weiter außerhalb jeder Sperre.
    try:
        with zustand.thema_sperre(vorgang.thema, blockierend=True, frist=av.THEMENSPERRE_FRIST) as frei:
            if not frei:
                return vorgang          # belegt: der nächste Takt versucht es erneut
            aktuell = av.finden(vorgang.id)
            if aktuell is None or aktuell.phase != "rolle_gesetzt":
                return aktuell or vorgang
            ohne_paar = bool(aktuell.automatik_id)
            grund = av.marke_pruefen(aktuell.thema, aktuell.id, rolle=aktuell.ziel, repo=repo, ohne_paar=ohne_paar)
            if grund is not None:       # ein späterer Wechsel hat überholt: dem neuen Chat nichts mehr sagen
                grund = "Marke gehört nicht mehr zu diesem Vorgang"   # fester Text: die Prüfung zitiert Dateiinhalt
                neu, gewonnen = av.phase_gewinnen(aktuell.id, ("rolle_gesetzt",), "verworfen", jetzt=jetzt, fehler=grund)
                if gewonnen:
                    protokoll.schreiben(aktuell.id, aktuell.thema, "verworfen", grund)
                return neu or aktuell
            if aktuell.automatik_id and not _automatik_ziel_ok(aktuell):
                return _automatik_blockieren(aktuell, AUTOMATIK_ZIEL_GRUND)
            if aktuell.automatik_id and not _automatik_punkt_ok(aktuell, repo, jetzt, git):
                return _automatik_blockieren(aktuell)   # nichts gesendet; `rolle_gesetzt` bleibt, Grund sichtbar
            from . import zusammenhang          # #279: gemeinsame Zustellstelle aller Übergaben, auch der von Hand
            if not zusammenhang.vor_zustellung(aktuell.thema, aktuell.ziel, repo):
                return aktuell          # nichts gesendet, der nächste Takt oder „Zustellung nachholen“ versucht es erneut
            beleg: dict[str, object] = {}
            if aktuell.automatik_id:
                # Unveränderlicher Versandbeleg im selben atomaren Übergang (nur Versandabsicht, kein Zustellnachweis).
                paar, _ = modi._paar_pruefen(aktuell.thema, repo, ohne_paar=True)
                uebergabe_pfad = paar.laufend if paar is not None else paare.laufend_bilden(aktuell.thema)
                zeit = uhr()
                beleg = {"zustellung_seit": zeit.isoformat(),
                         "versandbeleg": av.versandbeleg_bilden(aktuell, uebergabe_pfad,
                                                                _markentext(aktuell.thema, repo, ohne_paar=True), zeit)}
            sende, gewonnen = av.phase_gewinnen(aktuell.id, ("rolle_gesetzt",), "sende", jetzt=jetzt, **beleg)
    except (modi.ModusFehler, zustand.SperrFehler, OSError) as fehler:
        raise _assistentfehler(fehler, vorspann="Marke nicht prüfbar") from fehler
    if not gewonnen or sende is None:
        return sende or vorgang         # ein anderer Takt hat gewonnen: er sendet, wir nicht
    protokoll.schreiben(vorgang.id, vorgang.thema, "neu_zustellweg", ref.werkzeug)
    laufend = paare.laufend_bilden(vorgang.thema)
    text = postfach.text("neu", vorgang.thema, laufend, vorgang.id, sende.abgabe == "uebersprungen",
                         automatik=bool(sende.automatik_id and ref.werkzeug == "codex"))
    # Restfenster: Seit dem Freigeben der Themensperre kann ein anderer Wechsel die Marke geändert haben. Ein
    # Transport unter der Sperre bleibt verboten (G8d), deshalb hier außerhalb der Sperre noch einmal prüfen. Ein
    # Rest bleibt grundsätzlich (auch nach dem Senden kann jemand wechseln); die Gültigkeit erzwingt die Quittung.
    try:
        veraltet = av.marke_pruefen(vorgang.thema, vorgang.id, rolle=vorgang.ziel, repo=repo,
                                    ohne_paar=bool(sende.automatik_id))
        lesbar = True
    except Exception:  # noqa: BLE001 - nicht prüfbar: im Zweifel nichts senden
        veraltet, lesbar = None, False
    if veraltet is not None or not lesbar:
        phase, felder = ("verworfen", {"fehler": "Marke gehört nicht mehr zu diesem Vorgang"}) if lesbar \
            else ("fehler", {"fehler": NEU_FEHLER["fehler"]})
        neu = av.phase_wechseln(vorgang.id, ("sende",), phase, jetzt=jetzt, **felder)
        protokoll.schreiben(vorgang.id, vorgang.thema, "neu_entfallen", phase)
        return neu or sende
    if sende.automatik_id and not _automatik_ziel_ok(sende):
        neu = av.phase_wechseln(vorgang.id, ("sende",), "verworfen", jetzt=jetzt, fehler=AUTOMATIK_ZIEL_GRUND)
        protokoll.schreiben(vorgang.id, vorgang.thema, "neu_entfallen", "verworfen")
        return neu or sende
    weck_hinweis: str | None = None
    if ref.werkzeug == "codex":
        aktivierung.anlegen(sende, text)
        erg = _codex_senden(ref.kennung, text, transport, resume=bool(sende.automatik_id), weckphase=True)
    else:
        erg = "ok" if _postfach_legen(ref, vorgang.id, vorgang.thema, "neu") else "fehler"
        if erg == "ok" and ref.werkzeug == "agy":
            try:
                from . import agy_senden
                weck_erg = agy_senden.nachricht_senden(
                    ref.kennung, text, titel=f"OrbitDesk: {vorgang.thema}", lauf=agy_transport
                )
                protokoll.schreiben(vorgang.id, vorgang.thema, "weckversuch", f"agy:{weck_erg}")
                if weck_erg != "ok":
                    weck_hinweis = f"Chat-Wecken: {weck_erg} (Postfach bereit)"
            except Exception:  # noqa: BLE001 - Postfach liegt bereits sicher bereit
                protokoll.schreiben(vorgang.id, vorgang.thema, "weckversuch", "agy:ausnahme")
                weck_hinweis = "Chat-Wecken: ausnahme (Postfach bereit)"
        elif erg == "ok" and ref.werkzeug == "claude":
            try:
                from . import chat_nachricht
                if chat_nachricht.hat_claude_watch(ref.kennung):
                    chat_nachricht._wecke_claude_signal(ref.kennung, jetzt.isoformat(timespec="seconds"))
                    protokoll.schreiben(vorgang.id, vorgang.thema, "weckversuch", "claude:signal")
            except Exception:  # noqa: BLE001 - Postfach liegt bereits sicher bereit
                protokoll.schreiben(vorgang.id, vorgang.thema, "weckversuch", "claude:ausnahme")
        elif erg == "ok" and ref.werkzeug == "hermes":
            weck_erg = _hermes_wecken(ref.kennung, vorgang.thema, hermes_transport=hermes_transport)
            protokoll.schreiben(vorgang.id, vorgang.thema, "weckversuch", f"hermes:{weck_erg}")
            if weck_erg != "ok":
                weck_hinweis = f"Hermes-Wecken: {weck_erg} (Postfach bereit)"
    phase = "im_postfach" if erg == "ok" and ref.werkzeug != "codex" else NEU_WEG[erg]
    if erg != "ok":
        felder = {"fehler": NEU_FEHLER[erg]}
    elif weck_hinweis is not None:
        felder = {"fehler": weck_hinweis}
    else:
        felder = {}
    # Vergleich-und-Setzen nur aus `sende`: hat der neue Chat schon quittiert/abgeholt, bleibt dessen Phase.
    # Zeit **nach** dem Transport: sonst verkürzt die Transportdauer die Kaskaden-Abkühlzeit.
    ende = uhr()
    if ref.werkzeug == "codex" and (erg == "ok" or phase == vorgaenge.WARTET_AUF_WECKUNG):
        aktivierung.queue_bestaetigen(sende, ende)
    if phase == vorgaenge.WARTET_AUF_WECKUNG and vorgaenge.weckfrist_abgelaufen(
            sende.zustellung_seit or sende.zeit, ende):
        phase, felder = "unklar", {"fehler": vorgaenge.WECKUNG_UNBESTAETIGT}
    neu, gewonnen = av.phase_gewinnen(vorgang.id, ("sende",), phase, jetzt=ende, **felder)
    if gewonnen:
        protokoll.schreiben(vorgang.id, vorgang.thema, "neu_ergebnis", phase)
    return neu or sende


def thema_vollstaendig_loeschen(thema: str, repo: Path | None = None, *, auch_sensibel: bool = False) -> tuple[bool, str]:
    """Löscht ein Thema vollständig aus OrbitDesk (Paare, Profil, Besitzdatei, Goal).

    Sensible Themen nur mit `auch_sensibel` (Befehl `thema-loeschen`), nie über Hauptfenster oder Orbi (#402).
    """
    from . import chat_inspektor, paare, modi, ziele
    if not auch_sensibel and chat_inspektor.ist_sensibles_thema(thema):
        return False, "Sensible Projekte lassen sich nur mit `masterwechsel thema-loeschen` löschen."
    try:
        thema_clean = paare.thema_pruefen(thema)
    except paare.PaarFehler as err:
        return False, str(err)

    ziel_datei = ziele.ziel_pfad(thema_clean)
    hatte_goal = ziel_datei.is_file()
    if hatte_goal:
        ok_goal = ziele.goal_loeschen(thema_clean)
        if not ok_goal:
            return False, f"Goal für '{thema_clean}' konnte nicht gelöscht werden (Dateifehler)."

    paar_weg = paare.thema_entfernen(thema_clean)
    profil_weg = modi.thema_entfernen(thema_clean, repo=repo)

    if not (paar_weg or profil_weg or hatte_goal):
        return False, f"Thema '{thema_clean}' war nicht vorhanden."
    return True, f"Thema '{thema_clean}' wurde vollständig gelöscht."


def thema_umbenennen(altes_thema: str, neues_thema: str, repo: Path | None = None) -> tuple[bool, str]:
    """Benennt ein Thema in allen 16 aktiven Speichern von OrbitDesk atomar und rückstandslos um."""
    import logging
    import json
    from . import (
        alle,
        arbeitsweise,
        assistent_vorgaenge,
        auftraege,
        automatik,
        chat_zuordnung,
        kosten_budget,
        limit_waechter,
        matrix_konfiguration,
        modi,
        paare,
        postfach,
        protokoll,
        pruefer_wahl,
        signale,
        vorgaenge,
        wartet,
        ziele,
    )

    logger = logging.getLogger(__name__)

    alt_norm = altes_thema.strip().lower().replace("_", "-")
    neu_norm = neues_thema.strip().lower().replace("_", "-")

    try:
        alt_clean = paare.thema_pruefen(alt_norm)
        neu_clean = paare.thema_pruefen(neu_norm)
    except paare.PaarFehler as err:
        return False, str(err)

    if alt_clean == neu_clean:
        return False, f"Altes und neues Thema sind identisch ({alt_clean})."

    # 1. paare.json
    try:
        paare.thema_umbenennen(alt_clean, neu_clean)
    except paare.PaarFehler as err:
        return False, f"Paar-Migration fehlgeschlagen: {err}"

    # 2. themenmodi.json & Besitzdatei
    modi.thema_umbenennen(alt_clean, neu_clean, repo=repo)

    # 3. ziele/<thema>.json
    alt_ziel = ziele.ziel_pfad(alt_clean)
    neu_ziel = ziele.ziel_pfad(neu_clean)
    if alt_ziel.is_file():
        try:
            import dataclasses
            ziel_obj = ziele.goal_lesen(alt_clean)
            if ziel_obj:
                ziel_neu = dataclasses.replace(ziel_obj, thema=neu_clean)
                ziele.goal_speichern(ziel_neu)
            alt_ziel.unlink(missing_ok=True)
        except Exception as err:
            logger.warning("Goal-Migration von %s nach %s fehlgeschlagen: %s", alt_clean, neu_clean, err)

    # 4. projekte.json
    try:
        p_datei = chat_zuordnung.projekte_datei()
        if p_datei.is_file():
            roh_p = json.loads(p_datei.read_text(encoding="utf-8"))
            if isinstance(roh_p, list):
                geaendert = False
                for item in roh_p:
                    if isinstance(item, dict) and item.get("thema") == alt_clean:
                        item["thema"] = neu_clean
                        geaendert = True
                if geaendert:
                    signale._atomar_schreiben(p_datei, json.dumps(roh_p, ensure_ascii=False, indent=2))
    except Exception as err:
        logger.warning("projekte.json Migration fehlgeschlagen: %s", err)

    # 5. zuordnung.json
    try:
        z_datei = chat_zuordnung.zuordnung_datei()
        if z_datei.is_file():
            roh_z = json.loads(z_datei.read_text(encoding="utf-8"))
            if isinstance(roh_z, dict):
                geaendert = False
                for k, v in list(roh_z.items()):
                    if v == alt_clean:
                        roh_z[k] = neu_clean
                        geaendert = True
                if geaendert:
                    signale._atomar_schreiben(z_datei, json.dumps(roh_z, ensure_ascii=False, indent=2))
    except Exception as err:
        logger.warning("zuordnung.json Migration fehlgeschlagen: %s", err)

    # 6. arbeitsweise.json
    try:
        a_datei = arbeitsweise.datei()
        if a_datei.is_file():
            roh_a = json.loads(a_datei.read_text(encoding="utf-8"))
            if isinstance(roh_a, dict) and isinstance(roh_a.get("themen"), dict):
                if alt_clean in roh_a["themen"]:
                    roh_a["themen"][neu_clean] = roh_a["themen"].pop(alt_clean)
                    signale._atomar_schreiben(a_datei, json.dumps(roh_a, ensure_ascii=False, indent=2))
    except Exception as err:
        logger.warning("arbeitsweise.json Migration fehlgeschlagen: %s", err)

    # 7. pruefer.json
    try:
        pr_datei = pruefer_wahl.datei()
        if pr_datei.is_file():
            roh_pr = json.loads(pr_datei.read_text(encoding="utf-8"))
            if isinstance(roh_pr, dict) and isinstance(roh_pr.get("themen"), dict):
                if alt_clean in roh_pr["themen"]:
                    roh_pr["themen"][neu_clean] = roh_pr["themen"].pop(alt_clean)
                    signale._atomar_schreiben(pr_datei, json.dumps(roh_pr, ensure_ascii=False, indent=2))
    except Exception as err:
        logger.warning("pruefer.json Migration fehlgeschlagen: %s", err)

    # 8. wartet/<thema>.json
    try:
        w_alt = wartet.datei(alt_clean)
        w_neu = wartet.datei(neu_clean)
        if w_alt.is_file():
            w_neu.parent.mkdir(parents=True, exist_ok=True)
            w_alt.rename(w_neu)
    except Exception as err:
        logger.warning("wartet/<thema>.json Migration fehlgeschlagen: %s", err)

    # 9. kosten/<thema>.json & _historie.jsonl
    try:
        k_alt = kosten_budget.kosten_datei(alt_clean)
        k_neu = kosten_budget.kosten_datei(neu_clean)
        if k_alt.is_file():
            k_neu.parent.mkdir(parents=True, exist_ok=True)
            k_alt.rename(k_neu)
        j_alt = kosten_budget.kosten_ordner() / f"{alt_clean}_historie.jsonl"
        j_neu = kosten_budget.kosten_ordner() / f"{neu_clean}_historie.jsonl"
        if j_alt.is_file():
            j_neu.parent.mkdir(parents=True, exist_ok=True)
            j_alt.rename(j_neu)
    except Exception as err:
        logger.warning("kosten/<thema> Migration fehlgeschlagen: %s", err)

    # 10. matrix-konfiguration.json
    try:
        m_datei = matrix_konfiguration.matrix_datei()
        if m_datei.is_file():
            roh_m = json.loads(m_datei.read_text(encoding="utf-8"))
            if isinstance(roh_m, dict) and isinstance(roh_m.get("themen"), dict):
                if alt_clean in roh_m["themen"]:
                    roh_m["themen"][neu_clean] = roh_m["themen"].pop(alt_clean)
                    signale._atomar_schreiben(m_datei, json.dumps(roh_m, ensure_ascii=False, indent=2))
    except Exception as err:
        logger.warning("matrix-konfiguration.json Migration fehlgeschlagen: %s", err)

    # 11. alle-vorher.json
    try:
        av_datei = alle.merkdatei()
        if av_datei.is_file():
            roh_av = json.loads(av_datei.read_text(encoding="utf-8"))
            if isinstance(roh_av, dict) and isinstance(roh_av.get("themen"), dict):
                if alt_clean in roh_av["themen"]:
                    roh_av["themen"][neu_clean] = roh_av["themen"].pop(alt_clean)
                    signale._atomar_schreiben(av_datei, json.dumps(roh_av, ensure_ascii=False, indent=2))
    except Exception as err:
        logger.warning("alle-vorher.json Migration fehlgeschlagen: %s", err)

    # 12. auftraege/
    try:
        a_wurzel = auftraege.wurzel()
        if a_wurzel.is_dir():
            for pfad in a_wurzel.glob("**/*.json"):
                try:
                    inhalt_a = json.loads(pfad.read_text(encoding="utf-8"))
                    if isinstance(inhalt_a, dict) and inhalt_a.get("thema") == alt_clean:
                        inhalt_a["thema"] = neu_clean
                        signale._atomar_schreiben(pfad, json.dumps(inhalt_a, ensure_ascii=False, indent=2))
                except Exception:
                    continue
    except Exception as err:
        logger.warning("auftraege/ Migration fehlgeschlagen: %s", err)

    # 13. postfach/
    try:
        pf_wurzel = signale.daten_ordner() / "postfach"
        if pf_wurzel.is_dir():
            for pfad in pf_wurzel.glob("**/*.json"):
                try:
                    inhalt_pf = json.loads(pfad.read_text(encoding="utf-8"))
                    if isinstance(inhalt_pf, dict) and inhalt_pf.get("thema") == alt_clean:
                        inhalt_pf["thema"] = neu_clean
                        inhalt_pf["laufend"] = paare.laufend_bilden(neu_clean)
                        signale._atomar_schreiben(pfad, json.dumps(inhalt_pf, ensure_ascii=False, indent=2))
                except Exception:
                    continue
    except Exception as err:
        logger.warning("postfach/ Migration fehlgeschlagen: %s", err)

    # 14. wartende_tasks.json
    try:
        tasks = limit_waechter.wartende_tasks_lesen()
        geaendert_t = False
        for t in tasks:
            if t.get("thema") == alt_clean:
                t["thema"] = neu_clean
                geaendert_t = True
        if geaendert_t:
            limit_waechter.wartende_tasks_schreiben(tasks)
    except Exception as err:
        logger.warning("wartende_tasks.json Migration fehlgeschlagen: %s", err)

    # 15. vorgaenge.json, assistent.json, automatik_ausgeloest.json
    try:
        # vorgaenge.json
        vg_datei = vorgaenge.datei()
        if vg_datei.is_file():
            roh_vg = json.loads(vg_datei.read_text(encoding="utf-8"))
            if isinstance(roh_vg, list):
                g_vg = False
                for item in roh_vg:
                    if isinstance(item, dict) and item.get("thema") == alt_clean:
                        item["thema"] = neu_clean
                        g_vg = True
                if g_vg:
                    signale._atomar_schreiben(vg_datei, json.dumps(roh_vg, ensure_ascii=False, indent=2))

        # assistent.json
        as_datei = assistent_vorgaenge.datei()
        if as_datei.is_file():
            roh_as = json.loads(as_datei.read_text(encoding="utf-8"))
            if isinstance(roh_as, list):
                g_as = False
                for item in roh_as:
                    if isinstance(item, dict) and item.get("thema") == alt_clean:
                        item["thema"] = neu_clean
                        g_as = True
                if g_as:
                    signale._atomar_schreiben(as_datei, json.dumps(roh_as, ensure_ascii=False, indent=2))

        # automatik_ausgeloest.json
        auto_datei = automatik.ausgeloest_datei()
        if auto_datei.is_file():
            roh_auto = json.loads(auto_datei.read_text(encoding="utf-8"))
            if isinstance(roh_auto, dict):
                neue_auto = {}
                for k, v in roh_auto.items():
                    if k.startswith(f"{alt_clean}@"):
                        neue_k = f"{neu_clean}@" + k.split("@", 1)[1]
                        neue_auto[neue_k] = v
                    else:
                        neue_auto[k] = v
                signale._atomar_schreiben(auto_datei, json.dumps(neue_auto, ensure_ascii=False, indent=2))
    except Exception as err:
        logger.warning("Vorgangs- und Automatik-Migration fehlgeschlagen: %s", err)

    # 16. .hermes/uebergabe/laufend/<alt>.md und .master
    try:
        basis_repo = repo or Path(".")
        alt_md = basis_repo / ".hermes" / "uebergabe" / "laufend" / f"{alt_clean}.md"
        neu_md = basis_repo / ".hermes" / "uebergabe" / "laufend" / f"{neu_clean}.md"
        if alt_md.is_file():
            neu_md.parent.mkdir(parents=True, exist_ok=True)
            alt_md.rename(neu_md)

        alt_mst = basis_repo / ".hermes" / "uebergabe" / "laufend" / f"{alt_clean}.master"
        neu_mst = basis_repo / ".hermes" / "uebergabe" / "laufend" / f"{neu_clean}.master"
        if alt_mst.is_file():
            neu_mst.parent.mkdir(parents=True, exist_ok=True)
            alt_mst.rename(neu_mst)
    except Exception as err:
        logger.warning("Übergabe-Dateien Migration fehlgeschlagen: %s", err)

    # Audit-Protokoll schreiben
    try:
        protokoll.schreiben(f"rename-{alt_clean}-{neu_clean}", neu_clean, "thema_umbenannt", f"von {alt_clean}")
    except Exception:
        pass

    return True, f"Thema '{alt_clean}' wurde erfolgreich in '{neu_clean}' umbenannt."

