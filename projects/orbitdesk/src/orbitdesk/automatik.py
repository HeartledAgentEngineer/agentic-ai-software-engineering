"""Automatische Übergabe Claude → Codex: Entscheidung und Ablauf.

**Entscheidung** (`faellige`, rein): Nur wenn die Automatik an ist, die Claude-Messung frisch
(≤ 10 min) und im Limit ist **und** Codex gemessen frei ist, entsteht je Paar und Limitfenster
genau ein Auftrag. Kennung ist `<thema>@<Rücksetzzeit des auslösenden Fensters>` – eine bereits
vorhandene Kennung (egal in welcher Phase) wird nie erneut gesendet.

**Ablauf** (`lauf`, je Thema unter der Themensperre):

1. Kopfzeile der laufenden Übergabe prüfen (`Übergabebereit: ja`, Zeit ≤ 2 h, HEAD-Kurzform als
   exakter Präfix der aktuellen HEAD). Sonst kein Vorgang, Status „wartet auf Übergabepunkt".
2. Eine verwaiste eigene Reservierung (`reserviert <lauf-id> <Zeit>`, zu der **kein** dauerhafter
   Vorgang existiert) wird zurückgesetzt – der Vorgänger war vor dem Versand beendet. Eine eigene
   Modus-Zwischenmarke (`reserviert modus <thema> <ziel> <Zeit>`) wird niemals so gedeutet.
3. Reservieren (`reserviert <lauf-id> <Zeit>`), 30 s warten, **danach** Kopfzeile erneut lesen:
   nur wenn weiterhin `ja`, HEAD passend und der Kopfzeilen-Zeitstempel **älter als die
   Reservierung** ist, wird gesendet. Sonst zurück auf `claude <Zeit>`, kein Vorgang.
4. Unmittelbar vor dem Senden prüfen, dass die Besitzdatei noch genau die eigene Reservierung
   trägt; sonst Abbruch ohne Vorgang.

Die **globale** Zustandssperre wird nie während der 30-Sekunden-Wartezeit gehalten.

**Zwei Wege für den Versand** (Einstellung `automatik_weg`, Standard `alt`; K7 „bis zum Nachweis parallel“):

* `alt`: `sender` (`codex_senden.senden`) schreibt den Vorgang in `vorgaenge.json` und stellt zu.
* `assistent`: nach **allen** Schutzschritten geht die Reservierung zurück auf `claude <Zeit>` (Vorzustand), dann
  legt `assistent_vorgaenge.automatik_anlegen` – **unter der Themensperre, in einem Austausch von
  `assistent.json`** – genau einen bereits fortsetzbaren Vorgang (Phase `abgabe_uebersprungen`) mit Feld
  `automatik_id` (`<thema>@<reset>`), Codex-Ziel, exakter Besitzzeile und Fingerabdruck des gesicherten
  Übergabepunkts an (höchstens ein Vorgang je Paar und Limitfenster). Danach – **außerhalb der Themensperre** –
  setzt `assistent.fortsetzen` ihn fort (ohne alten Chat); fällt der Prozess zwischendurch aus, macht der
  Tray-Takt mit dem gespeicherten Vorgang weiter. Stürzt er vor der Anlage ab, bleibt der Kandidat im
  Fenster. Der Transport nutzt `queue … --resume`; Exit 0 heißt nur „In Warteschlange · Bestätigung offen“.
  Der alte Merker `automatik_ausgeloest.json` wird weiter gelesen (gesperrt), aber nicht mehr geschrieben.
"""
from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable
from collections.abc import Collection, Mapping

from . import (abgabe_nachweis, ack, anzeige, assistent, besitz, chat_inspektor, codex_senden, modi, paare, protokoll, rollen,
               signale, uebergabe, vorgaenge, zustand)
from . import assistent_vorgaenge as av
from .auftrag import Auftrag

FRIST_KOPFZEILE = timedelta(hours=2)
FRIST_MESSUNG = timedelta(minutes=10)
FRIST_BESTAETIGUNG = timedelta(minutes=15)
WARTE_SEKUNDEN = 30

KOPFZEILE = re.compile(r"Übergabebereit: (ja|nein) · ([^·]+?) · ([0-9A-Fa-f]{7,12})\s*$")
KOPF_PRAEFIX = "Übergabebereit:"
_HEX_KURZ = re.compile(r"[0-9a-fA-F]{7,12}")
_HEX_VOLL = re.compile(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}")
_BRANCH_PROJEKTE_REL = Path(".githooks") / "branch-projekte.txt"
_STEUERZEILEN_ERLAUBT = frozenset({"@projektgebunden", "@uebergreifend", "@immer"})

STATUS_AUS = "Automatik aus"
STATUS_CLAUDE_MESSUNG = "Aktuelle Claude-Messung fehlt"
STATUS_CODEX_MESSUNG = "Aktuelle Codex-Messung fehlt"
STATUS_KEIN_LIMIT = "Claude nicht im Limit"
STATUS_UEBERGABEPUNKT = "wartet auf Übergabepunkt"
STATUS_VERALTET = "Übergabepunkt veraltet – Kopfzeile erneuern"
STATUS_CLAUDE_HOERT = "Claude arbeitet – später"
STATUS_RESERVIERT = "Übergabe läuft (Reservierung offen) – bitte prüfen"
STATUS_CODEX_MASTER = "Codex hat übernommen"
STATUS_UNKLAR = "Zustellung unklar – Besitz bleibt Codex, bitte prüfen"
STATUS_IN_WARTESCHLANGE = "In Warteschlange · Bestätigung offen"   # Exit 0 = nur Queue-Annahme; Übernahme erst per ACK


@dataclass(frozen=True)
class Messung:
    claude: signale.Kontingent
    codex: signale.Kontingent


@dataclass(frozen=True)
class Stand:
    thema: str
    status: str
    phase: str | None = None


# --- Kopfzeile und HEAD -------------------------------------------------------

def kopf_hash(repo: Path, git: Callable[[Path, list[str]], str] | None = None) -> str:
    """Aktueller HEAD als voller Hash; leer, wenn Git nicht lesbar ist."""
    try:
        return (git or uebergabe._git)(repo, ["rev-parse", "HEAD"]).strip()
    except (uebergabe.GitFehler, OSError):
        return ""


def kopfzeile_lesen(pfad: Path) -> tuple[str, datetime, str] | None:
    """Erste Zeile der laufenden Übergabe als (Bereitschaft, Zeit, HEAD-Kurzform) – sonst None.

    Gelesen wird **nur die erste Zeile**; der restliche Dateiinhalt wird nie ausgewertet.
    """
    try:
        with pfad.open(encoding="utf-8", errors="replace") as f:
            zeile = f.readline().rstrip("\n\r")
    except OSError:
        return None
    treffer = KOPFZEILE.match(zeile)
    if treffer is None:
        return None
    zeit = signale._iso(treffer.group(2).strip())
    if zeit is None:
        return None
    return treffer.group(1), zeit, treffer.group(3)


def head_passt(kurzform: str, head: str) -> bool:
    """Die Kurzform (7–12 Hexzeichen) muss exakter Präfix des aktuellen HEAD sein."""
    if not 7 <= len(kurzform) <= 12 or not head:
        return False
    return head.lower().startswith(kurzform.lower())


def thema_pfade(repo: Path | str, thema: str) -> tuple[str, ...] | None:
    """Liest die Projektpfade eines Themas (inkl. `@immer`) aus `.githooks/branch-projekte.txt`.

    Fail-closed: Bei fehlender/unlesbarer Datei, unbekannten `@`-Steuerzeilen, kaputten Zeilen
    ohne Pfad, fehlendem oder mehrdeutigem Thementreffer wird strikt `None` zurückgegeben.
    """
    ziel = thema.strip().lower()
    if not ziel:
        return None
    datei = Path(repo) / _BRANCH_PROJEKTE_REL
    try:
        inhalt = datei.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    immer_pfade: list[str] = []
    treffer: list[tuple[str, ...]] = []
    for roh in inhalt.splitlines():
        zeile = roh.split("#", 1)[0].strip()
        if not zeile:
            continue
        teile = zeile.split()
        if teile[0].startswith("@"):
            if teile[0] not in _STEUERZEILEN_ERLAUBT or len(teile) < 2:
                return None
            if teile[0] == "@immer":
                immer_pfade.extend(teile[1:])
            continue
        if len(teile) < 2:
            return None
        roh_namen = teile[0].split("|")
        if any(not n.strip() for n in roh_namen):
            return None
        namen = [n.strip().lower() for n in roh_namen]
        if ziel in namen:
            treffer.append(tuple(teile[1:]))
    if len(treffer) != 1:
        return None
    return tuple(dict.fromkeys((*treffer[0], *immer_pfade)))


def kopf_commit_passt(
    kurzform: str,
    head: str,
    *,
    thema: str | None = None,
    repo: Path | str | None = None,
    git: Callable[[Path, list[str]], str] | None = None,
    sauber_pflicht: bool = False,
) -> str | None:
    """Prüft, ob `kurzform` zum aktuellen Stand passt, und liefert den verifizierten Commit-Hash.

    `sauber_pflicht=True` (nur für die Ausnahme „toter Vorbesitzer“): die Prüfung des getrackten Arbeitsbaums in den
    Themenpfaden läuft **auch** beim exakten Präfix-Schnellpfad; ist sie nicht leer oder nicht prüfbar, gibt es `None`.

    Schnellpfad: Ist `kurzform` exakter Präfix von `head`, wird `head` direkt zurückgegeben.
    Monorepo-Fallback (fail-closed): Hat `thema` in `.githooks/branch-projekte.txt` eine eindeutige
    Zuordnung, ist `kurzform` eindeutiger Vorfahre von `head` und gab es zwischen `kurzform` und
    `head` sowie im getrackten Arbeitsbaum keine Änderungen in den Projekt- oder `@immer`-Pfaden,
    wird der volle Commit-Hash `kopf_voll` zurückgegeben – sonst `None`.
    """
    if head_passt(kurzform, head):
        if not sauber_pflicht:
            return head
        if thema is None or repo is None:
            return None
        pfade_s = thema_pfade(Path(repo), thema)
        if not pfade_s:
            return None
        try:
            if (git or uebergabe._git)(Path(repo), ["status", "--porcelain", "--untracked-files=no", "--",
                                                    *[f":(literal){p}" for p in pfade_s]]).strip():
                return None
        except (uebergabe.GitFehler, OSError):
            return None
        return head
    if thema is None or repo is None:
        return None
    if _HEX_KURZ.fullmatch(kurzform) is None or _HEX_VOLL.fullmatch(head) is None:
        return None
    wurzel = Path(repo)
    pfade = thema_pfade(wurzel, thema)
    if not pfade:
        return None
    git_fn = git or uebergabe._git
    specs = [f":(literal){pfad}" for pfad in pfade]
    try:
        kopf_voll = git_fn(wurzel, ["rev-parse", "--verify", "--quiet", f"{kurzform}^{{commit}}"]).strip()
        if _HEX_VOLL.fullmatch(kopf_voll) is None or not kopf_voll.lower().startswith(kurzform.lower()):
            return None
        basis = git_fn(wurzel, ["merge-base", kopf_voll, head]).strip()
        if basis.lower() != kopf_voll.lower():
            return None
        geaendert = git_fn(wurzel, ["diff", "--name-only", f"{kopf_voll}..{head}", "--", *specs]).strip()
        if geaendert:
            return None
        schmutzig = git_fn(wurzel, ["status", "--porcelain", "--untracked-files=no", "--", *specs]).strip()
        if schmutzig:
            return None
    except (uebergabe.GitFehler, OSError):
        return None
    return kopf_voll


def uebergabepunkt(pfad: Path, head: str, jetzt: datetime,
                   vor: datetime | None = None, *,
                   thema: str | None = None,
                   repo: Path | str | None = None,
                   git: Callable[[Path, list[str]], str] | None = None,
                   ohne_altersgrenze_ab: datetime | None = None) -> tuple[bool, str]:
    """Ist der Übergabepunkt gültig? `vor` verlangt zusätzlich einen Zeitstempel älter als diese Zeit.

    `ohne_altersgrenze_ab` (Ausnahme „toter Vorbesitzer“): ersetzt bei einer Kopfzeile **älter als 2 h** (und nur dann)
    die 2-h-Grenze durch die Bedingung, dass sie jünger als der Besitzbeginn ist; dazu muss der Themenpfad-Arbeitsbaum dann auch beim exakten Treffer sauber sein.
    """
    kopf = kopfzeile_lesen(pfad)
    if kopf is None:
        return False, STATUS_VERALTET
    bereit, zeit, kurz = kopf
    if bereit != "ja":
        return False, STATUS_UEBERGABEPUNKT
    if zeit > jetzt:
        # Eine Kopfzeile aus der Zukunft ist nie ein gültiger Punkt (R1/5: schon vor Chat-Anlage/Reservierung)
        return False, STATUS_VERALTET
    ausnahme = jetzt - zeit > FRIST_KOPFZEILE
    if ausnahme:
        # Nur hier greift die Ausnahme: Kopfzeile aus der Besitzphase
        if ohne_altersgrenze_ab is None or zeit <= ohne_altersgrenze_ab:
            return False, STATUS_VERALTET
    if vor is not None and zeit >= vor:
        return False, STATUS_VERALTET
    if kopf_commit_passt(kurz, head, thema=thema, repo=repo, git=git,
                         sauber_pflicht=ausnahme) is None:
        return False, STATUS_VERALTET
    return True, ""


# --- Ausgelöste Kennungen (Weg „assistent“) -------------------------------------

def ausgeloest_datei() -> Path:
    return signale.daten_ordner() / "automatik_ausgeloest.json"


def _ausgeloest_roh(datei: Path) -> dict[str, str]:
    """Kennung -> Zeit des Vermerks; fehlende, kaputte oder fremd geformte Datei ergibt leer."""
    try:
        roh = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    kennungen = roh.get("kennungen") if isinstance(roh, dict) else None
    if not isinstance(kennungen, dict):
        return {}
    return {k: v for k, v in kennungen.items() if isinstance(k, str) and isinstance(v, str)}


def ausgeloest_lesen(datei: Path | None = None) -> frozenset[str]:
    """Alle bereits ausgelösten Kennungen `<thema>@<reset>` (nur lesen, wirft nie)."""
    return frozenset(_ausgeloest_roh(datei or ausgeloest_datei()))


def ausgeloest_vermerken(kennung: str, jetzt: datetime, datei: Path | None = None) -> None:
    """Kennung dauerhaft und atomar vermerken (kurz unter der globalen Zustandssperre).

    Wirft `OSError`/`zustand.SperrFehler`, wenn der Vermerk nicht sicher steht – dann wird nichts ausgelöst.
    """
    datei = datei or ausgeloest_datei()
    with zustand.sperre():
        kennungen = _ausgeloest_roh(datei)
        kennungen[kennung] = jetzt.isoformat()
        signale._atomar_schreiben(datei, json.dumps({"version": 1, "kennungen": kennungen},
                                                    ensure_ascii=False, indent=2))


# --- Entscheidung -------------------------------------------------------------

def _gueltiges_fenster(f: signale.Fenster | None, jetzt: datetime) -> signale.Fenster | None:
    """Das Fenster, wenn es gemessen, im Bereich 0–100, nicht zurückgesetzt und Reset in der Zukunft liegt.

    Ausnahme (API-Form 16.10.2026): gemessene 0 % ohne Rücksetzzeit (Fenster nicht aktiv) ist gültig.
    """
    if f is None or f.prozent is None or f.zurueckgesetzt:
        return None
    if not 0 <= f.prozent <= 100:   # ungültige Messung zählt als unbekannt, nie als Freiheit
        return None
    if f.prozent == 0 and f.reset is None:
        return f
    if f.reset is None or f.reset <= jetzt:
        return None
    return f


def _messung_frisch(stand: datetime | None, jetzt: datetime) -> bool:
    return stand is not None and timedelta(0) <= jetzt - stand <= FRIST_MESSUNG


def _claude_im_limit(claude: signale.Kontingent, schwelle: int, jetzt: datetime):
    """(im Limit?, auslösendes Fenster) – nur bei frischer Messung und beiden gültigen Fenstern."""
    if claude.fehler or not _messung_frisch(claude.stand, jetzt):
        return False, None
    fuenf = _gueltiges_fenster(claude.fenster_nach_name("5h"), jetzt)
    woche = _gueltiges_fenster(claude.fenster_nach_name("Woche"), jetzt)
    if fuenf is None or woche is None:
        return False, None
    if fuenf.prozent >= schwelle:
        return True, fuenf
    if woche.prozent >= schwelle:
        return True, woche
    return False, None


def _codex_frei(codex: signale.Kontingent, schwelle: int, jetzt: datetime) -> bool:
    """Codex gemessen frei: beide Fenster endlich unter der Schwelle, Reset in der Zukunft, frisch."""
    if codex.fehler or not _messung_frisch(codex.stand, jetzt):
        return False
    for name in ("5h", "Woche"):
        f = _gueltiges_fenster(codex.fenster_nach_name(name), jetzt)
        if f is None or f.prozent >= schwelle:
            return False
    return True


def vorlauf_fenster(messung: Messung, schwelle: int, jetzt: datetime,
                    vorlauf: int = 5) -> tuple[str, ...]:
    """Gültige Claude-Fenster im Vorlaufbereich vor der Wechselschwelle.

    Das ist nur eine Entscheidung auf Basis bereits gelesener Messwerte. Es löst weder
    eine Messung noch einen Auftrag aus; Zuordnung, Profil und Besitz muss der Aufrufer
    unmittelbar vor einer Ablage gesondert prüfen.
    """
    if not isinstance(vorlauf, int) or vorlauf <= 0 or not 0 < schwelle <= 100:
        return ()
    claude = messung.claude
    if claude.fehler or not _messung_frisch(claude.stand, jetzt):
        return ()
    fenster = [_gueltiges_fenster(claude.fenster_nach_name(n), jetzt) for n in ("5h", "Woche")]
    if any(f is None for f in fenster) or not _codex_frei(messung.codex, schwelle, jetzt):
        return ()
    untergrenze = max(0, schwelle - vorlauf)
    if any(f is None or f.prozent >= 100 for f in fenster):
        return ()
    return tuple(f.name for f in fenster if f is not None and f.prozent >= untergrenze)


def _warum_nichts(messung: Messung, schwelle: int, jetzt: datetime) -> str:
    im_limit, _ = _claude_im_limit(messung.claude, schwelle, jetzt)
    if not im_limit:
        return STATUS_KEIN_LIMIT if _messung_frisch(messung.claude.stand, jetzt) else STATUS_CLAUDE_MESSUNG
    if not _codex_frei(messung.codex, schwelle, jetzt):
        return STATUS_CODEX_MESSUNG
    return "kein fälliges Paar"


def faellige(paare_liste: list[paare.Paar], messung: Messung, schwelle: int, an: bool,
             vorgangsliste: list[vorgaenge.Vorgang], jetzt: datetime,
             lauf_id: str = "",
             modus_mapping: Mapping[str, modi.Profil | str] | None = None,
             ausgeloest: Collection[str] = ()) -> list[Auftrag]:
    """Reine Entscheidung: welche Paare jetzt übergeben werden (je Paar und Fenster höchstens einer).

    `ausgeloest` sind Kennungen, die der Weg „assistent“ schon vermerkt hat; sie zählen wie bekannte Vorgänge.
    """
    if not an:
        return []
    im_limit, ausloeser = _claude_im_limit(messung.claude, schwelle, jetzt)
    if not im_limit or ausloeser is None or not _codex_frei(messung.codex, schwelle, jetzt):
        return []
    lage = rollen.lage(messung.claude, messung.codex, schwelle)
    if lage is None:
        return []
    fuenf = _gueltiges_fenster(messung.claude.fenster_nach_name("5h"), jetzt)
    woche = _gueltiges_fenster(messung.claude.fenster_nach_name("Woche"), jetzt)
    if fuenf is None or woche is None:
        return []
    bekannt = {v.id for v in vorgangsliste} | set(ausgeloest)
    modus_mapping = modus_mapping or {}
    auftraege: list[Auftrag] = []
    for paar in paare_liste:
        # Jede feste Masterrolle bleibt ausgenommen – die Workerauswahl ändert daran nichts.
        if (not paar.aktiv
                or modi.als_profil(modus_mapping.get(paar.thema, modi.KONTINGENT)).master != modi.KONTINGENT):
            continue
        # Sensible Themen bleiben auch im alten Pfad bei Hermes (R137 Punkt 7).
        if chat_inspektor.ist_sensibles_thema(paar.thema):
            continue
        kennung = f"{paar.thema}@{int(ausloeser.reset.timestamp())}"
        if kennung in bekannt:
            continue
        auftraege.append(Auftrag(paar.thema, lauf_id, kennung, paar.codex_thread, paar.laufend,
                                 paar.master_datei, float(fuenf.prozent), float(woche.prozent),
                                 ausloeser.reset, lage))
    return auftraege


# --- Anzeige ------------------------------------------------------------------

def _uhrzeit(iso: str) -> str:
    zeit = signale._iso(iso)
    return zeit.astimezone().strftime("%H:%M") if zeit else "?"


def _letzter(vorgangsliste: list[vorgaenge.Vorgang], thema: str) -> vorgaenge.Vorgang | None:
    eigene = [v for v in vorgangsliste if v.thema == thema]
    return max(eigene, key=lambda v: v.zeit) if eigene else None


WEG_HINWEIS = "über Wechselassistent"


def status_zeile(paar: paare.Paar, vorgangsliste: list[vorgaenge.Vorgang],
                 jetzt: datetime | None = None, weg: str = anzeige.WEG_ALT) -> str:
    """Status eines Paares für das Menü: `bereit` / `gesendet 12:03` / `bestätigt` / `Fehler` / `unklar`.

    Beim Weg „assistent“ nennt die Zeile ihn („… · über Wechselassistent“); die Vorgänge selbst zeigt das Fenster.
    """
    status = _status_alt(paar, vorgangsliste, jetzt)
    return f"{status} · {WEG_HINWEIS}" if weg == anzeige.WEG_ASSISTENT else status


def _status_alt(paar: paare.Paar, vorgangsliste: list[vorgaenge.Vorgang], jetzt: datetime | None) -> str:
    v = _letzter(vorgangsliste, paar.thema)
    if v is None or v.phase in ("entwertet", "fehler"):
        return "Fehler" if v is not None and v.phase == "fehler" else "bereit"
    if v.phase == "bestaetigt":
        return "bestätigt"
    if v.phase == "gesendet":
        jetzt = jetzt or datetime.now(timezone.utc)
        alt = signale._iso(v.zeit)
        if alt is not None and jetzt - alt > FRIST_BESTAETIGUNG:
            return "keine Bestätigung"
        return f"gesendet {_uhrzeit(v.zeit)}"
    if v.phase == vorgaenge.WARTET_AUF_WECKUNG:
        return vorgaenge.WECKUNG_WARTET
    if v.phase == "unklar" and v.fehler == vorgaenge.WECKUNG_UNBESTAETIGT:
        return vorgaenge.WECKUNG_UNBESTAETIGT
    return "unklar"


def menue_zeilen(paare_liste: list[paare.Paar], vorgangsliste: list[vorgaenge.Vorgang],
                 jetzt: datetime | None = None, weg: str = anzeige.WEG_ALT) -> list[str]:
    """Eine Zeile je Paar mit Status; unklare Zustellungen werden ausdrücklich benannt."""
    zeilen = [f"{p.thema}: {status_zeile(p, vorgangsliste, jetzt, weg)}" for p in paare_liste]
    if any(v.phase in ("sende", "unklar") for v in vorgangsliste):
        zeilen.append(STATUS_UNKLAR)
    return zeilen


# --- Ablauf -------------------------------------------------------------------

def _neue_lauf_id() -> str:
    return uuid.uuid4().hex


def _thema_aus_master(master: Path) -> str:
    """Thema aus dem Dateinamen `<thema>.master`; sonst leer (nie ein gültiges Thema)."""
    name = master.name
    return name[: -len(".master")] if name.endswith(".master") else ""


def _reservierung_aufloesen(master: Path, jetzt: datetime, thema: str | None = None) -> str:
    """Eine verwaiste eigene Reservierung freigeben, wenn für ihre Lauf-ID kein Vorgang existiert.

    Eine eigene Modus-Zwischenmarke (`reserviert modus …`) bleibt **unangetastet**: sie ist keine
    Übergabe-Reservierung und wird hier nie wiederaufgenommen (F2 Punkt 2).
    """
    text = besitz.lesen(master)
    if modi.ist_zwischenmarke(text, thema if thema is not None else _thema_aus_master(master)):
        return text
    teile = text.split()
    if not teile or teile[0] != besitz.RESERVIERT or len(teile) < 2:
        return text
    alte = teile[1]
    try:
        dauert = any(v.lauf_id == alte and v.phase in (*vorgaenge.OFFEN, "bestaetigt")
                     for v in vorgaenge.lesen_streng())
    except Exception:  # noqa: BLE001 - Vorgangsliste nicht prüfbar: fail-closed, nie freigeben
        return text
    if dauert:
        return text   # möglicher Versand: nie automatisch freigeben
    # v0.3.2: Vorzustand aus der Reservierungszeile (`… vorzustand codex <alte-id>`) exakt
    # wiederherstellen; ohne Zusatz gilt das Bestandsverhalten (claude … wiederaufnahme).
    if "vorzustand" in teile:
        neu = " ".join(teile[teile.index("vorzustand") + 1:])   # wörtlicher Vorzustand
    else:
        neu = besitz.zeile(besitz.CLAUDE, jetzt.isoformat(), "wiederaufnahme", alte)
    besitz.vergleiche_und_schreibe(master, text, neu)
    return besitz.lesen(master)


def _head_lesen(repo: Path, git, head: str | Callable[[], str] | None) -> Callable[[], str]:
    """Eine Funktion, die den HEAD **jeweils frisch** liefert (fester Wert nur für Tests)."""
    if callable(head):
        return head
    if head is not None:
        return lambda: head
    return lambda: kopf_hash(repo, git)


def _ein_thema(auftrag: Auftrag, *, repo: Path, jetzt: datetime, warte: Callable[[float], None],
               head_lesen: Callable[[], str], sender, git, frist: float,
               weg: str = anzeige.WEG_ALT, uebergeber=None, uhr=None) -> Stand:
    master = besitz.pfad(repo, auftrag.laufend)
    laufend_datei = repo / auftrag.laufend
    ausloesen: Auftrag | None = None   # nur beim Weg „assistent“: nach dem Verlassen der Themensperre übergeben
    with zustand.thema_sperre(auftrag.thema, frist=frist) as frei:
        if not frei:
            return Stand(auftrag.thema, "übersprungen – Sperre belegt")

        try:
            fuehrt = modi.fuehrt(auftrag.thema, repo=repo, laufend=auftrag.laufend)
        except modi.ModusFehler as fehler:
            return Stand(auftrag.thema, f"Modusstatus fehlerhaft – kein Versand ({fehler})")
        if fuehrt is not None:
            return Stand(auftrag.thema, f"{fuehrt} führt – Codex nur Ausführer")

        bereit, status = uebergabepunkt(
            laufend_datei, head_lesen(), jetzt, thema=auftrag.thema, repo=repo, git=git,
        )
        if not bereit:
            return Stand(auftrag.thema, status)

        text = _reservierung_aufloesen(master, jetzt, thema=auftrag.thema)
        if besitz.besitzer(text) == besitz.RESERVIERT:
            return Stand(auftrag.thema, STATUS_RESERVIERT)
        if besitz.besitzer(text) != besitz.CLAUDE:
            return Stand(auftrag.thema, STATUS_CODEX_MASTER)

        lauf_id = auftrag.lauf_id or _neue_lauf_id()
        a = replace(auftrag, lauf_id=lauf_id)
        reservierung = besitz.zeile(besitz.RESERVIERT, lauf_id, jetzt.isoformat())
        besitz.schreiben(master, reservierung)

        warte(WARTE_SEKUNDEN)

        # HEAD **nach** der Wartezeit frisch ermitteln: ein Commit während der Wartezeit blockiert den Versand.
        bereit, status = uebergabepunkt(
            laufend_datei, head_lesen(), jetzt, vor=jetzt, thema=auftrag.thema, repo=repo, git=git,
        )
        if not bereit:
            besitz.vergleiche_und_schreibe(master, reservierung, besitz.zeile(besitz.CLAUDE, jetzt.isoformat()))
            return Stand(auftrag.thema, STATUS_CLAUDE_HOERT if status == STATUS_UEBERGABEPUNKT else status)

        if besitz.lesen(master) != reservierung:
            return Stand(auftrag.thema, "Reservierung ersetzt – kein Versand")

        if weg == anzeige.WEG_ASSISTENT:
            zurueck = text
            try:
                # Gesicherter Punkt: vor der Reservierung geschrieben, frischer HEAD, Hash als Fingerabdruck.
                nachweis = abgabe_nachweis.pruefen(auftrag.thema, None, repo, jetzt, git=git, vorab=True,
                                                   vor=jetzt, head=head_lesen())
            except abgabe_nachweis.NachweisFehler:
                besitz.vergleiche_und_schreibe(master, reservierung, zurueck)   # nichts angelegt: Fenster bleibt frei
                return Stand(auftrag.thema, STATUS_VERALTET)
            # Vorzustand für den Assistenten: die Reservierung gibt den vorherigen Besitz frei – **vor** der
            # Vorgangsanlage. Ein Absturz dazwischen lässt Besitz frei und keinen Vermerk zurück (Kandidat bleibt).
            if not besitz.vergleiche_und_schreibe(master, reservierung, zurueck):
                return Stand(auftrag.thema, "Reservierung ersetzt – kein Versand")
            try:
                # Genau ein Austausch von assistent.json: Kennungs- und Themenprüfung + Anlage unter der Dateisperre.
                angelegt = av.automatik_anlegen(auftrag.thema, a.id, {"werkzeug": "codex", "kennung": a.codex_thread},
                                                zurueck, nachweis.als_dict(), jetzt)
            except (OSError, ValueError, zustand.SperrFehler, assistent.AssistentFehler):
                return Stand(auftrag.thema, "Vermerk nicht möglich – kein Wechsel", "fehler")
            if angelegt is None:
                return Stand(auftrag.thema, "Vorgang oder Kennung existiert bereits – kein zweiter Versand")
            ausloesen = angelegt
        else:
            try:
                ergebnis = sender(a, repo, master, reservierung, jetzt, git=git)
            except Exception as fehler:  # noqa: BLE001 - Absturz nach „sende“ bleibt unklar, kein zweiter Versand
                return Stand(auftrag.thema, f"{STATUS_UNKLAR} ({fehler})", "sende")
            if ergebnis.phase == "gesendet":
                return Stand(auftrag.thema, "gesendet", "gesendet")
            if ergebnis.phase == vorgaenge.WARTET_AUF_WECKUNG:
                return Stand(auftrag.thema, vorgaenge.WECKUNG_WARTET, ergebnis.phase)
            if ergebnis.phase == "unklar":
                meldung = ergebnis.meldung if ergebnis.meldung == vorgaenge.WECKUNG_UNBESTAETIGT else STATUS_UNKLAR
                return Stand(auftrag.thema, meldung, "unklar")
            if ergebnis.phase == "doppelt":
                return Stand(auftrag.thema, "Vorgang existiert bereits", "sende")
            return Stand(auftrag.thema, f"Fehler: {ergebnis.meldung}", "fehler")

    # Hier ist die Themensperre frei: `assistent.fortsetzen` nimmt sie selbst und sendet den Codex-Transport nie
    # unter einer Sperre. Der Vorgang steht dauerhaft in assistent.json; auch der Tray-Takt setzt ihn fort.
    if ausloesen is None:   # nicht erreichbar (jeder andere Pfad kehrt oben zurück); fail-closed
        return Stand(auftrag.thema, "kein Versand")
    return _assistent_ausloesen(ausloesen, repo, uebergeber or assistent.fortsetzen, jetzt, git, uhr)


def _assistent_ausloesen(vorgang: av.Vorgang, repo: Path, fortsetzer, jetzt: datetime, git, uhr=None) -> Stand:
    """Gespeicherten Automatikvorgang einmal fortsetzen; jeder Fehler wird zu einem festen Text.

    `fortsetzer(vorgang_id, repo=…, jetzt=…, git=…)` ist `assistent.fortsetzen` (Attrappe nur für Tests). Scheitert
    der Aufruf, bleibt der Vorgang stehen und der Tray-Takt macht dort weiter – es gibt keinen zweiten Versuch hier.
    """
    protokoll.schreiben(vorgang.id, vorgang.thema, "automatik_ausgeloest", "wechselassistent")
    try:
        # `uhr` (Zeit nach dem Transport) nur weiterreichen, wenn gesetzt: Test-Attrappen kennen den Parameter nicht.
        weiter = fortsetzer(vorgang.id, repo=repo, jetzt=jetzt, git=git, **({} if uhr is None else {"uhr": uhr}))
    except Exception as fehler:  # noqa: BLE001 - nie fremder Text (kann Pfade/Kennungen enthalten), nur die Klasse
        klasse = type(fehler.__cause__ or fehler).__name__
        protokoll.schreiben("", vorgang.thema, "automatik_nicht_gestartet", klasse)
        return Stand(vorgang.thema, f"Wechsel nicht gestartet ({klasse})", "fehler")
    from .fenster_modell import phase_kurz   # spät: fenster_modell importiert dieses Modul
    if weiter.fehler in (assistent.AUTOMATIK_PUNKT_GRUND, assistent.AUTOMATIK_ZIEL_GRUND):
        return Stand(vorgang.thema, f"Wechselassistent: {weiter.fehler}", weiter.phase)
    text = phase_kurz(weiter.phase)
    if weiter.phase == "gesendet":
        text = STATUS_IN_WARTESCHLANGE
    elif weiter.phase == vorgaenge.WARTET_AUF_WECKUNG:
        text = vorgaenge.WECKUNG_WARTET
    elif weiter.phase == "unklar" and weiter.fehler == vorgaenge.WECKUNG_UNBESTAETIGT:
        text = vorgaenge.WECKUNG_UNBESTAETIGT
    return Stand(vorgang.thema, f"Wechselassistent: {text}", weiter.phase)


def lauf(jetzt: datetime | None = None, *, repo: Path | None = None, sender=None,
         warte: Callable[[float], None] | None = None, head: str | Callable[[], str] | None = None,
         git=None,
         trocken: bool = False, paare_liste: list[paare.Paar] | None = None,
         messung: Messung | None = None, schwelle: int | None = None, an: bool | None = None,
         vorgangsliste: list[vorgaenge.Vorgang] | None = None, lauf_id: str = "",
         frist: float = zustand.FRIST_SEKUNDEN,
         modus_mapping: Mapping[str, modi.Profil | str] | None = None,
         weg: str | None = None, uebergeber=None) -> list[Stand]:
    """Einen Automatiklauf ausführen (oder trocken nur zeigen) und je Thema einen Stand zurückgeben.

    `head` darf ein fester Wert oder eine Funktion sein; als Funktion wird der HEAD **vor der
    Reservierung und noch einmal nach der Wartezeit** frisch ermittelt (Standard: `git rev-parse HEAD`).
    `weg` (`alt`|`assistent`, Standard aus `einstellungen.json`, Unbekanntes gilt als `alt`) wählt den Versandweg;
    `uebergeber` ersetzt `assistent.uebergeben` (nur für Tests).
    """
    uhr = assistent._uhr_fuer(jetzt) if jetzt is None else None   # eingespeistes `jetzt` bleibt fest (Tests)
    jetzt = jetzt or datetime.now(timezone.utc)
    schwelle = anzeige.schwelle() if schwelle is None else schwelle
    an = anzeige.automatik_an() if an is None else an
    if not an:
        return [Stand("", STATUS_AUS)]
    if messung is None:
        messung = Messung(signale.claude_lesen(jetzt=jetzt), signale.codex_lesen(jetzt=jetzt))
    liste = paare.aktive() if paare_liste is None else paare_liste
    vorgangsliste = vorgaenge.lesen() if vorgangsliste is None else vorgangsliste
    if modus_mapping is None:
        try:
            modus_mapping = modi.lesen()
        except modi.ModusFehler as fehler:
            return [Stand("", f"Modusstatus fehlerhaft – kein Versand ({fehler})")]
    weg = anzeige.automatik_weg() if weg is None else weg
    if weg not in anzeige.AUTOMATIK_WEGE:
        weg = anzeige.WEG_ALT
    # Bereits vergebene Kennungen: Altmerker plus automatisch angelegte Vorgänge in assistent.json (jede Phase).
    vergeben = ausgeloest_lesen() | {v.automatik_id for v in av.lesen() if v.automatik_id}
    auftraege = faellige(liste, messung, schwelle, an, vorgangsliste, jetzt, lauf_id, modus_mapping,
                         ausgeloest=vergeben)
    if not auftraege:
        return [Stand("", _warum_nichts(messung, schwelle, jetzt))]
    if trocken:
        return [Stand(a.thema, "bereit (trocken)", a.id) for a in auftraege]
    repo = repo or uebergabe.repo_wurzel()
    head_lesen = _head_lesen(repo, git, head)
    warte = warte or time.sleep
    return [_ein_thema(a, repo=repo, jetzt=jetzt, warte=warte, head_lesen=head_lesen,
                       sender=sender or codex_senden.senden, git=git, frist=frist, weg=weg, uebergeber=uebergeber, uhr=uhr)
            for a in auftraege]


# --- Bestätigungen ------------------------------------------------------------

def bestaetigungen_pruefen(jetzt: datetime | None = None, *, ordner: Path | None = None,
                           repo: Path | None = None, vorgangsliste: list[vorgaenge.Vorgang] | None = None,
                           paare_liste: list[paare.Paar] | None = None) -> list[Stand]:
    """Offene Vorgänge gegen die Assistentenantworten prüfen und `bestaetigt` setzen.

    Bestätigt wird nur, wenn der Vorgang noch `gesendet`/`unklar` ist **und** die Besitzdatei
    weiterhin genau `codex <id>` enthält – beides wird unter der Themensperre erneut geprüft.
    Ohne prüfbaren Besitz (kein auflösbares Repo) gibt es keine Bestätigung (fail-closed).
    Mit der Bestätigung wird – im **selben gesperrten Abschnitt** – der globale Master auf Codex
    gesetzt, damit ein gleichzeitiger Rückwechsel nicht danach überschrieben werden kann.
    """
    jetzt = jetzt or datetime.now(timezone.utc)
    liste = paare.lesen() if paare_liste is None else paare_liste
    if vorgangsliste is None:
        vorgangsliste = vorgaenge.weckfristen_pruefen(vorgaenge.lesen(), jetzt)
    if repo is None:
        try:
            repo = uebergabe.repo_wurzel()
        except uebergabe.UebergabeFehler:
            repo = None
    if repo is None:
        return []  # Ohne geprüftes Repo weder Besitzdatei lesen noch ACK annehmen.
    ergebnisse: list[Stand] = []
    for v in vorgangsliste:
        if v.phase not in vorgaenge.OFFEN:
            continue
        paar = next((p for p in liste if p.thema == v.thema), None)
        if paar is None:
            continue
        try:
            fuehrt = modi.fuehrt(v.thema, repo=repo, laufend=paar.laufend)
        except modi.ModusFehler as fehler:
            ergebnisse.append(Stand(v.thema, f"Modusstatus fehlerhaft – ACK ignoriert ({fehler})", "fehler"))
            continue
        if fuehrt is not None:
            ergebnisse.append(Stand(v.thema, f"{fuehrt} führt – später ACK ignoriert", "entwertet"))
            continue
        seit = signale._iso(v.zeit)
        if seit is None or not ack.pruefen(v.id, paar.codex_thread, seit, ordner):
            continue
        if _bestaetigen(v, paar, repo):
            ergebnisse.append(Stand(v.thema, "bestätigt", "bestaetigt"))
    return ergebnisse


def _bestaetigen(v: vorgaenge.Vorgang, paar: paare.Paar, repo: Path | None) -> bool:
    """Bestätigen – **fail-closed**, atomar und **vollständig unter der Themensperre**.

    Ohne prüfbaren Besitz (kein auflösbares Repo) oder wenn der Vorgang zwischenzeitlich
    entwertet wurde, gibt es **keine** Bestätigung. Unter derselben Themensperre werden
    Besitz (`<thema>.master` genau `codex <id>`), die **frische** Phase und das Setzen des
    globalen Masters geprüft bzw. ausgeführt – ein Rückwechsel (derselbe Themensperren-Weg)
    läuft also entweder **komplett davor** (dann keine Bestätigung) oder **komplett danach**
    (dann bleibt er der letzte Wille). Der globale Master kann den Nutzerwunsch nicht mehr
    nachträglich überschreiben.

    **Sperrreihenfolge:** Themensperre zuerst, darin kurz die globale Zustandssperre – je
    Schreibvorgang einzeln, nie verschachtelt.

    **Teilschritte bei Absturz** (zwischen den beiden Schreibvorgängen gibt es keine
    Transaktion). Die Reihenfolge ist bewusst „globaler Master, dann Phase":

    * Absturz nach dem Master-Schreiben, vor dem Phasenschreiben: Der Vorgang bleibt
      `gesendet`/`unklar`. Der nächste Lauf findet ihn weiterhin offen und bestätigt erneut
      (idempotent) – **nichts blockiert**.
    * Umgekehrt (Phase zuerst) bliebe der Vorgang `bestaetigt`, während der globale Master nie
      gesetzt würde; ein erneuter Lauf überspränge ihn (Phase nicht mehr offen), der Zustand
      wäre dauerhaft widersprüchlich und nur manuell zu heilen. Deshalb diese Reihenfolge.
    """
    if repo is None:
        return False
    with zustand.thema_sperre(paar.thema, blockierend=True, frist=zustand.FRIST_SEKUNDEN) as frei:
        if not frei:
            return False
        try:
            if modi.geschuetzt(paar.thema, repo=repo, laufend=paar.laufend):
                return False
        except modi.ModusFehler:
            return False
        text = besitz.lesen(besitz.pfad(repo, paar.laufend))
        teile = text.split()
        if besitz.besitzer(text) != besitz.CODEX or len(teile) < 2 or teile[1] != v.id:
            return False   # Besitz inzwischen gewechselt (z. B. Rückwechsel) – ACK nur protokolliert
        try:
            offen = next((x for x in vorgaenge.lesen_streng() if x.id == v.id), None)
        except (OSError, ValueError):
            return False   # Vorgangsliste nicht prüfbar: weder Master setzen noch bestätigen (kein halber Zustand)
        if offen is None or offen.phase not in vorgaenge.OFFEN:
            return False   # entwertet oder schon anders entschieden
        _master_codex()    # zuerst: ein Abbruch danach läßt den Vorgang offen und heilt sich
        try:
            return _phase_bestaetigen(v.id)
        except (OSError, ValueError, zustand.SperrFehler) as fehler:
            # Liste zwischen Vorabprüfung und Schreiben unlesbar geworden: Master bleibt (das ACK war gültig),
            # der Vorgang bleibt offen und heilt sich beim nächsten Takt.
            protokoll.schreiben(v.id, v.thema, "ack_nicht_bestaetigt", type(fehler).__name__)
            return False


def _phase_bestaetigen(vorgangs_id: str) -> bool:
    """Phase auf `bestaetigt` setzen – nur bei weiterhin offenem Vorgang (zweite Sicherung)."""
    jetzt = datetime.now(timezone.utc).isoformat()
    bestaetigt: list[bool] = []

    def aenderung(alt: list[vorgaenge.Vorgang]) -> list[vorgaenge.Vorgang]:
        ziel = next((x for x in alt if x.id == vorgangs_id), None)
        if ziel is None or ziel.phase not in vorgaenge.OFFEN:
            return alt   # entwertet oder schon anders entschieden: nichts schreiben
        bestaetigt.append(True)
        return [replace(x, phase="bestaetigt", zeit=jetzt) if x.id == vorgangs_id else x for x in alt]

    vorgaenge.aendern(aenderung)
    return bool(bestaetigt)


def _master_codex() -> None:
    """Globalen Master auf Codex setzen, sobald mindestens ein Paar bestätigt ist."""
    gesetzt = datetime.now(timezone.utc).isoformat()
    zustand.aendern(lambda z: replace(z, master="codex", seit=gesetzt) if z.master != "codex" else z)
