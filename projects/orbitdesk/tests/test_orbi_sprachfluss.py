"""Tests für Orbis Sprachfluss (v0.7.1, Stufe S1): zuverlässig zuhören, schneller antworten.

Alles mit Attrappen: STT, TTS, Wiedergabe, Modell, `sounddevice` und httpx sind ersetzt. Es läuft kein echtes Audio,
kein Mikrofon, kein Netz (`ORBITDESK_DATEN` zeigt per conftest auf einen leeren Temp-Ordner; die Logdatei
`orbi.log` landet dort). Die Turn-Erkennung wird mit virtueller Zeit geprüft: ein Chunk sind 20 ms.
"""
from __future__ import annotations

import asyncio
import json
import struct
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from orbitdesk import chat_inspektor, orbi_log, orbi_sitzung, paare, sprach_agent, sprach_zentrale

Z = sprach_agent.LiveAnrufZustand


def pcm(pegel: float) -> bytes:
    """Ein 20-ms-Chunk (320 Samples) mit konstantem Wert: RMS == Betrag, also Pegel == wert / 8000."""
    return struct.pack("<320h", *[int(round(pegel * 8000))] * 320)


def neue_pipeline(loop, **kw):
    engine = MagicMock(spec=sprach_agent.KlausVoiceEngine)
    engine.ist_am_sprechen.return_value = False
    pipeline = sprach_agent.FullDuplexVoicePipeline(loop=loop, klaus_engine_inst=engine, kontext_cache=False, **kw)
    pipeline.zustand = Z.HOEREN
    pipeline._aktiv = True
    return pipeline


def einspeisen(pipeline, folge) -> int | None:
    """Speist eine Pegelfolge ein und liefert den 1-basierten Index des Chunks, bei dem die Aufnahme abgegeben wurde."""
    for i, pegel in enumerate(folge, 1):
        vorher = pipeline.stt_queue.qsize()
        pipeline._chunk_verarbeiten(pcm(pegel))
        if pipeline.stt_queue.qsize() > vorher:
            return i
    return None


@pytest.fixture
def loop():
    schleife = asyncio.new_event_loop()
    yield schleife
    schleife.close()


# ── Teil A.1/A.2: adaptiver Ruhepegel, Pausentoleranz, Höchstdauer ────────────────────────────────────────

def test_rauschen_beispiel_a_abgabe_nach_45_chunks(loop):
    p = neue_pipeline(loop)
    abgabe = einspeisen(p, [0.0205] * 100 + [0.1] * 50 + [0.0205] * 200)       # RMS 164 schon vor der Sprache
    assert abgabe is not None
    assert abs((abgabe - 150) - 45) <= 2
    assert abs(p.ruhepegel - 0.0205) < 1e-9


def test_rauschen_beispiel_b_abgabe_nach_etwa_115_chunks(loop):
    p = neue_pipeline(loop)
    abgabe = einspeisen(p, [0.005] * 100 + [0.1] * 50 + [0.0205] * 300)        # Raum still, dann plötzlich Rauschen
    assert abgabe is not None
    assert abs((abgabe - 150) - 115) <= 2


def test_ruhe_rms_40_abgabe_nach_900_ms(loop):
    p = neue_pipeline(loop)
    abgabe = einspeisen(p, [0.005] * 100 + [0.1] * 50 + [0.005] * 100)
    assert abgabe is not None
    assert abs((abgabe - 150) - 45) <= 1                                          # 900 ms = 45 Chunks


def test_hoechstdauer_120_sekunden_dauersprache(loop):
    p = neue_pipeline(loop)
    abgabe = einspeisen(p, [0.0] * 25 + [0.1] * 7000)
    assert abgabe == 25 + 6000                                                    # 6000 Chunks = 120 s, dann Abgabe


def test_sprachbeginn_braucht_drei_aufeinanderfolgende_chunks(loop):
    p = neue_pipeline(loop)
    einspeisen(p, [0.0] * 25)
    einspeisen(p, [0.1, 0.1, 0.0, 0.1, 0.1, 0.0])
    assert p._aktuelle_aufnahme_chunks == []
    einspeisen(p, [0.1, 0.1, 0.1])
    assert len(p._aktuelle_aufnahme_chunks) == 3


def test_eichung_nimmt_den_pegel_der_begruessung_nicht_mit(loop):
    p = neue_pipeline(loop, barge_in_threshold=1.0)
    p.klaus_engine.ist_am_sprechen.return_value = True
    p.begruessung_beginnt()
    einspeisen(p, [0.1] * 100)                                                    # Begrüßung spielt mit Pegel 0,1
    assert len(p._historie) == 0 and p._ruhe_eichung is None
    p.klaus_engine.ist_am_sprechen.return_value = False
    einspeisen(p, [0.005] * 30)                                                   # danach Raumstille
    assert len(p._historie) == 30
    assert abs(p.ruhepegel - 0.005) < 1e-9                                        # aus der Raumstille, nicht aus der Begrüßung


# ── Szene mit laufenden Loops (Attrappen für STT, TTS, Wiedergabe, Modell) ───────────────────────────────────

class Szene:
    def __init__(self, tmp_path: Path, monkeypatch, texte=(), verhalten=None, **kw) -> None:
        self.loop = asyncio.new_event_loop()
        self.zeit = [1000.0]
        self.texte = list(texte)
        self.aufrufe: list[dict] = []
        self.verhalten = verhalten
        self.freigabe = threading.Event()          # gibt blockierte Läufe frei
        self.abspiel_frei = threading.Event()      # blockierte Wiedergabe
        self.abspiel_frei.set()
        self.erzeugen_frei = threading.Event()     # blockierte TTS-Erzeugung der Antwortsätze
        self.erzeugen_frei.set()
        self.stt_frei = threading.Event()
        self.stt_frei.set()
        self.stopp = threading.Event()
        self.spielt = threading.Event()
        self.erzeugt: list[str] = []
        self.abgespielt = 0
        self.stt_aufrufe = 0
        self.zustaende: list[str] = []
        self.transkripte: list[tuple[str, str]] = []
        self.pcm_datei = tmp_path / "satz.pcm"
        self.pcm_datei.write_bytes(bytes(2000))

        engine = MagicMock(spec=sprach_agent.KlausVoiceEngine)
        engine.ist_am_sprechen.return_value = False
        engine.pcm_verfuegbar.return_value = True
        engine.pcm_erzeugen.side_effect = self._pcm_erzeugen
        engine.pcm_abspielen.side_effect = self._pcm_abspielen
        engine.stoppen.side_effect = self.stopp.set
        self.engine = engine
        kw.setdefault("fokus_thema", "orbitdesk")
        self.p = sprach_agent.FullDuplexVoicePipeline(
            loop=self.loop, klaus_engine_inst=engine, kontext_cache=False, uhr=lambda: self.zeit[0],
            on_zustand_wechsel=lambda z, i: self.zustaende.append(z),
            on_transkript=lambda wer, text: self.transkripte.append((wer, text)), **kw)
        monkeypatch.setattr(sprach_agent, "transkribiere_wav_bytes", self.transkribiere)
        monkeypatch.setattr(orbi_sitzung, "antworten", self.antworten)

    # --- Attrappen -------------------------------------------------------------------------------
    def transkribiere(self, wav: bytes, **_kw) -> str:
        self.stt_aufrufe += 1
        self.stt_frei.wait(10)
        return self.texte.pop(0) if self.texte else ""

    def _pcm_erzeugen(self, text: str):
        self.erzeugt.append(text)
        if text not in sprach_agent.QUITTUNGEN:
            self.erzeugen_frei.wait(10)
        return self.pcm_datei

    def _pcm_abspielen(self, pfad) -> bool:
        self.abgespielt += 1
        self.stopp.clear()
        self.spielt.set()
        ende = time.monotonic() + 10
        while time.monotonic() < ende and not (self.abspiel_frei.is_set() or self.stopp.is_set()):
            time.sleep(0.01)
        return True

    def antworten(self, text, on_sentence, cancel=None, **kw):
        eintrag = {"text": text, "lauf": kw.get("lauf"), "ersetzt": kw.get("ersetzt"), "cancel": cancel, "abgebrochen": None}
        self.aufrufe.append(eintrag)
        if self.verhalten:
            self.verhalten(self, eintrag, on_sentence)
        else:
            self.blockieren(eintrag)
        return ""

    def blockieren(self, eintrag) -> None:
        ende = time.monotonic() + 10
        while time.monotonic() < ende and not self.freigabe.is_set() and not eintrag["cancel"].is_set():
            time.sleep(0.01)
        eintrag["abgebrochen"] = eintrag["cancel"].is_set()

    # --- Bedienung -------------------------------------------------------------------------------
    def start(self) -> None:
        self.p.start()

    def kalibrieren(self) -> None:
        for _ in range(25):
            self.p._chunk_verarbeiten(pcm(0.0))

    def sprich(self, laut: int = 50, still: int = 75) -> None:
        for _ in range(laut):
            self.p._chunk_verarbeiten(pcm(0.1))
        for _ in range(still):
            self.p._chunk_verarbeiten(pcm(0.0))

    async def warte(self, bedingung, timeout: float = 5.0) -> None:
        ende = time.monotonic() + timeout
        while not bedingung():
            if time.monotonic() > ende:
                raise AssertionError("Bedingung nicht erreicht")
            await asyncio.sleep(0.01)

    def laufen(self, ablauf) -> None:
        self.loop.run_until_complete(asyncio.wait_for(ablauf(), 20))

    def close(self) -> None:
        for ereignis in (self.freigabe, self.abspiel_frei, self.erzeugen_frei, self.stt_frei, self.stopp):
            ereignis.set()
        try:
            self.p.stop()
            self.loop.run_until_complete(asyncio.sleep(0.05))
            for t in asyncio.all_tasks(self.loop):
                t.cancel()
            self.loop.run_until_complete(asyncio.sleep(0.05))
        finally:
            self.loop.close()


@pytest.fixture
def szene(tmp_path, monkeypatch):
    erzeugte: list[Szene] = []

    def bauen(texte=(), verhalten=None, **kw) -> Szene:
        s = Szene(tmp_path, monkeypatch, texte, verhalten, **kw)
        erzeugte.append(s)
        return s

    yield bauen
    for s in erzeugte:
        s.close()


# ── Teil A.3/A.4/A.6: Zuhören in DENKEN, Zusammenführen, Serialisierung ──────────────────────────────────────

def test_monolog_drei_teile_waehrend_denken_sind_eine_aeusserung(szene):
    s = szene(texte=["Teil eins", "Teil zwei", "Teil drei"])
    s.p.trigger_barge_in = MagicMock(wraps=s.p.trigger_barge_in)

    async def ablauf():
        s.start()
        s.kalibrieren()
        s.sprich()                                                        # Teil 1 (1,5 s Pause > 900 ms)
        await s.warte(lambda: len(s.aufrufe) == 1)
        assert s.p.zustand == Z.DENKEN
        s.sprich()                                                        # Teil 2 während DENKEN
        await s.warte(lambda: len(s.aufrufe) == 2)
        s.sprich()                                                        # Teil 3 während DENKEN
        await s.warte(lambda: len(s.aufrufe) == 3)
        s.freigabe.set()
        await s.warte(lambda: s.p._letzter.ende.done())

    s.laufen(ablauf)
    assert [a["text"] for a in s.aufrufe] == ["Teil eins", "Teil eins Teil zwei", "Teil eins Teil zwei Teil drei"]
    assert s.aufrufe[0]["ersetzt"] is None
    assert s.aufrufe[1]["ersetzt"] is s.aufrufe[0]["lauf"] and s.aufrufe[2]["ersetzt"] is s.aufrufe[1]["lauf"]
    assert [a["abgebrochen"] for a in s.aufrufe] == [True, True, False]       # interrupt_event wurde direkt gesetzt
    # Zusammenführen ruft trigger_barge_in nicht auf, der Zustand wird nie UNTERBROCHEN
    s.p.trigger_barge_in.assert_not_called()
    assert Z.UNTERBROCHEN not in s.zustaende


def test_pipeline_uebergibt_lauf_und_cancel_an_die_sitzung(szene):
    s = szene()

    async def ablauf():
        s.start()
        await s.p.text_input_queue.put("Frage eins")
        await s.warte(lambda: len(s.aufrufe) == 1)
        s.freigabe.set()

    s.laufen(ablauf)
    (aufruf,) = s.aufrufe
    assert isinstance(aufruf["lauf"], orbi_sitzung.Lauf) and aufruf["ersetzt"] is None
    assert aufruf["cancel"] is s.p.interrupt_event                              # cancel bleibt interrupt_event


def test_zwei_fragen_ohne_zusammenfuehren_laufen_nacheinander(szene):
    s = szene()

    async def ablauf():
        s.start()
        await s.p.text_input_queue.put("Frage eins")
        await s.warte(lambda: len(s.aufrufe) == 1)
        s.p._fenster_offen = False                                            # Orbi hat schon begonnen zu antworten
        await s.p.text_input_queue.put("Frage zwei")
        await asyncio.sleep(0.2)
        assert len(s.aufrufe) == 1                                            # der zweite Lauf wartet auf das Ende des ersten
        assert not s.p.interrupt_event.is_set()
        s.freigabe.set()
        await s.warte(lambda: len(s.aufrufe) == 2)

    s.laufen(ablauf)
    assert [a["text"] for a in s.aufrufe] == ["Frage eins", "Frage zwei"]
    assert s.aufrufe[1]["ersetzt"] is None


def test_zweiter_teil_nach_beginn_der_sprachausgabe_wird_nicht_zusammengefuehrt(szene):
    def verhalten(s, e, on_sentence):
        if e["text"] == "Frage":
            on_sentence("Antwort eins.")
        else:
            s.blockieren(e)

    s = szene(verhalten=verhalten)
    s.abspiel_frei.clear()

    async def ablauf():
        s.start()
        await s.p.text_input_queue.put("Frage")
        await s.warte(lambda: s.spielt.is_set())                              # Orbi spricht den ersten Satz
        assert s.p._fenster_offen is False and s.p.zustand == Z.SPRECHEN
        await s.p.text_input_queue.put("zweiter Teil")
        await s.warte(lambda: len(s.aufrufe) == 2)
        s.freigabe.set()
        s.abspiel_frei.set()

    s.laufen(ablauf)
    assert [a["text"] for a in s.aufrufe] == ["Frage", "zweiter Teil"]
    assert s.aufrufe[1]["ersetzt"] is None


def test_fortsetzung_endete_vor_sprechbeginn_wird_noch_zusammengefuehrt(szene):
    """STT-Latenz-Rennen: Die Fortsetzung endete VOR dem ersten Antwortsatz, ihr Text kommt erst danach an —
    sie zählt trotzdem als dieselbe Äußerung (Robins „Wortfetzen“ werden zusammengeführt)."""
    def verhalten(s, e, on_sentence):
        if e["text"] == "Teil eins":
            s.satz_frei.wait(10)
            on_sentence("Antwort eins.")
        s.blockieren(e)

    s = szene(verhalten=verhalten, texte=["Teil eins", "Teil zwei"])
    s.satz_frei = threading.Event()

    async def ablauf():
        s.start()
        s.kalibrieren()
        s.sprich()                                                            # Teil 1 (1,5 s Pause > 900 ms)
        await s.warte(lambda: len(s.aufrufe) == 1)
        assert s.p._fenster_offen is True
        s.stt_frei.clear()                                                    # Teil 2: Text kommt erst nach dem Sprechbeginn an
        s.sprich()
        s.zeit[0] += 0.5                                                      # Abgabe der Fortsetzung liegt vor dem ersten Antwortsatz
        s.satz_frei.set()                                                     # Orbi beginnt zu sprechen
        await s.warte(lambda: s.p._fenster_offen is False)
        s.stt_frei.set()
        await s.warte(lambda: len(s.aufrufe) == 2, timeout=12)
        s.freigabe.set()

    s.laufen(ablauf)
    assert [a["text"] for a in s.aufrufe] == ["Teil eins", "Teil eins Teil zwei"]
    assert s.aufrufe[1]["ersetzt"] is s.aufrufe[0]["lauf"]
    assert s.aufrufe[0]["abgebrochen"] is True                                # Zusammenführen setzt interrupt_event direkt


def test_zusammenfuehren_stoppt_die_ueberholte_wiedergabe(szene):
    """Beginnt die Wiedergabe vor dem Eintreffen der Fortsetzung, verstummt der überholte Satz beim
    Zusammenführen sofort — Robin hört die Antwort nicht zweimal."""
    def verhalten(s, e, on_sentence):
        if e["text"] == "Teil eins":
            s.satz_frei.wait(10)
            on_sentence("Antwort eins.")
        elif e["text"] == "Teil eins Teil zwei":
            s.stopp_beim_zusammenfuehren = s.stopp.is_set()
        s.blockieren(e)

    s = szene(verhalten=verhalten, texte=["Teil eins", "Teil zwei"])
    s.satz_frei = threading.Event()
    s.abspiel_frei.clear()                                                    # Wiedergabe läuft und blockiert -> Zustand bleibt SPRECHEN

    async def ablauf():
        s.start()
        s.kalibrieren()
        s.sprich()
        await s.warte(lambda: len(s.aufrufe) == 1)
        s.stt_frei.clear()
        s.sprich()
        s.zeit[0] += 0.5
        s.satz_frei.set()
        await s.warte(lambda: s.p._fenster_offen is False)
        s.stt_frei.set()
        await s.warte(lambda: len(s.aufrufe) == 2, timeout=12)
        s.freigabe.set()
        s.abspiel_frei.set()

    s.laufen(ablauf)
    assert [a["text"] for a in s.aufrufe] == ["Teil eins", "Teil eins Teil zwei"]
    assert s.stopp_beim_zusammenfuehren is True                               # der laufende, überholte Satz wurde gestoppt


def test_bestaetigung_steht_allein_und_laufender_plan_wird_nicht_abgebrochen(szene):
    s = szene()

    async def ablauf():
        s.start()
        await s.p.text_input_queue.put("ja")                                  # läuft als Bestätigung des ausstehenden Plans
        await s.warte(lambda: len(s.aufrufe) == 1)
        await s.p.text_input_queue.put("und noch etwas")
        await asyncio.sleep(0.2)
        assert len(s.aufrufe) == 1 and not s.p.interrupt_event.is_set()       # `ja` wird nie mit Folgesprache verschmolzen
        s.freigabe.set()
        await s.warte(lambda: len(s.aufrufe) == 2)

    s.laufen(ablauf)
    assert s.aufrufe[0]["abgebrochen"] is False and s.aufrufe[1]["ersetzt"] is None
    assert s.aufrufe[1]["text"] == "und noch etwas"


def test_bestaetigter_plan_laeuft_weiter_neue_sprache_bricht_ihn_nicht_ab(szene):
    def verhalten(s, e, on_sentence):
        if e["text"] == "Mach das":
            e["lauf"].ausgefuehrt = True                                      # so setzt die Sitzung es im JA-Zweig
        s.blockieren(e)

    s = szene(verhalten=verhalten)

    async def ablauf():
        s.start()
        await s.p.text_input_queue.put("Mach das")
        await s.warte(lambda: len(s.aufrufe) == 1)
        await s.p.text_input_queue.put("Noch ein Gedanke")
        await asyncio.sleep(0.2)
        assert len(s.aufrufe) == 1 and not s.p.interrupt_event.is_set()
        s.freigabe.set()
        await s.warte(lambda: len(s.aufrufe) == 2)

    s.laufen(ablauf)
    assert s.aufrufe[0]["abgebrochen"] is False
    assert s.aufrufe[1]["text"] == "Noch ein Gedanke" and s.aufrufe[1]["ersetzt"] is None


def test_stt_blockiert_5_sekunden_sprache_wird_trotzdem_in_echtzeit_erkannt(szene):
    s = szene(texte=["Erster Teil", "Zweiter Teil"])
    s.stt_frei.clear()                                                        # die STT-Attrappe blockiert

    async def ablauf():
        s.start()
        for _ in range(25):
            s.p.mic_queue.put_nowait(pcm(0.0))
        await s.warte(lambda: s.p.mic_queue.empty() and len(s.p._historie) == 25)
        for chunk in [pcm(0.1)] * 50 + [pcm(0.0)] * 50:
            s.p.mic_queue.put_nowait(chunk)
        await s.warte(lambda: s.stt_aufrufe == 1)                             # Aufnahme 1 steckt in der blockierten STT
        # nun spricht Robin weiter, während die STT noch hängt
        for _ in range(5):
            s.p.mic_queue.put_nowait(pcm(0.1))
        await s.warte(lambda: s.p.mic_queue.empty())
        assert s.p._aktuelle_aufnahme_chunks                                  # VAD-Beginn innerhalb von <= 5 Chunks
        assert s.p.mic_queue.qsize() < 200
        for chunk in [pcm(0.1)] * 45 + [pcm(0.0)] * 45:
            s.p.mic_queue.put_nowait(chunk)
            if s.p.mic_queue.qsize() > 100:
                await asyncio.sleep(0.01)
        await s.warte(lambda: s.p.stt_queue.qsize() == 1)                     # Aufnahme 2 wartet, nichts ging verloren
        assert s.p.mic_queue.qsize() < 200
        s.stt_frei.set()
        s.freigabe.set()
        await s.warte(lambda: len(s.aufrufe) >= 1)

    s.laufen(ablauf)


# ── Teil B.5: Sofortquittung ─────────────────────────────────────────────────────────────────────────────────

def _quittungen_bereit(s: Szene) -> bool:
    return len(s.p._quittungen) == len(sprach_agent.QUITTUNGEN)


def test_quittung_nach_2_sekunden_einmal_mikrofon_ignoriert_danach_wird_verbunden(szene):
    s = szene(texte=["Wie ist die Lage", "und die Quoten"])

    async def ablauf():
        s.start()
        await s.warte(lambda: _quittungen_bereit(s))
        s.kalibrieren()
        s.sprich()
        await s.warte(lambda: len(s.aufrufe) == 1)
        s.zeit[0] += 1.0                                                      # erst 1,0 s nach der Abgabe: noch keine Quittung
        await asyncio.sleep(0.3)
        assert s.p._quittung_idx == 0
        s.abspiel_frei.clear()
        s.zeit[0] += 1.5                                                      # jetzt > 2,0 s
        await s.warte(lambda: s.p._quittung_aktiv)
        verlauf_vorher = len(s.p._historie)
        for _ in range(12):                                                   # laute Sprache während der Quittung ...
            s.p._chunk_verarbeiten(pcm(0.3))
        assert s.p._aktuelle_aufnahme_chunks == [] and len(s.p._historie) == verlauf_vorher   # ... wird ignoriert
        assert s.p.zustand == Z.DENKEN and not s.p.interrupt_event.is_set()
        s.abspiel_frei.set()
        await s.warte(lambda: not s.p._quittung_aktiv)
        s.zeit[0] += 5.0                                                      # höchstens eine Quittung je Äußerung
        await asyncio.sleep(0.3)
        s.sprich()                                                            # Sprache nach der Quittung, vor dem ersten Satz
        await s.warte(lambda: len(s.aufrufe) == 2)
        s.freigabe.set()

    s.laufen(ablauf)
    assert s.p._quittung_idx == 1
    assert s.aufrufe[1]["text"] == "Wie ist die Lage und die Quoten"          # die Quittung schließt das Fenster nicht
    assert s.aufrufe[1]["ersetzt"] is s.aufrufe[0]["lauf"]


def test_keine_quittung_bei_bestaetigung_und_nicht_nach_einem_satz(szene):
    def verhalten(s, e, on_sentence):
        if e["text"] == "Gib mir den Stand":
            on_sentence("Hier ist der Stand.")                                # erster Satz kommt vor Ablauf der 2,0 s
        s.blockieren(e)

    s = szene(texte=["ja"], verhalten=verhalten)
    s.abspiel_frei.clear()

    async def ablauf():
        s.start()
        await s.warte(lambda: _quittungen_bereit(s))
        s.kalibrieren()
        s.sprich()                                                            # wird zu "ja"
        await s.warte(lambda: len(s.aufrufe) == 1)
        s.zeit[0] += 3.0
        await asyncio.sleep(0.4)
        assert s.p._quittung_idx == 0                                         # nie nach ja/nein
        s.p._offene_abgabe = None
        s.p._fenster_offen = False
        s.freigabe.set()
        await s.warte(lambda: s.p._letzter.ende.done())
        s.freigabe.clear()
        s.texte.append("Gib mir den Stand")
        s.sprich()
        await s.warte(lambda: len(s.aufrufe) == 2)
        await s.warte(lambda: s.p._letzter.saetze == 1)
        s.zeit[0] += 3.0
        await asyncio.sleep(0.4)
        assert s.p._quittung_idx == 0                                         # nie, nachdem schon ein Satz kam
        s.freigabe.set()
        s.abspiel_frei.set()

    s.laufen(ablauf)


# ── Teil B.3/B.4, C.1: Wiedergabe, Vorziehen, Anzeige ───────────────────────────────────────────────────────

def _zwei_saetze(s, e, on_sentence):
    on_sentence("Satz eins.")
    on_sentence("Satz zwei.")


def test_vorziehen_tts_fuer_satz_zwei_startet_waehrend_satz_eins_spielt(szene):
    s = szene(verhalten=_zwei_saetze)
    s.abspiel_frei.clear()

    async def ablauf():
        s.start()
        await s.warte(lambda: _quittungen_bereit(s))
        await s.p.text_input_queue.put("Frage")
        await s.warte(lambda: s.spielt.is_set() and "Satz zwei." in s.erzeugt)
        assert not s.abspiel_frei.is_set()                                    # Satz 1 spielt noch, Satz 2 wird/ist erzeugt
        s.abspiel_frei.set()
        await s.warte(lambda: s.abgespielt >= 2)

    s.laufen(ablauf)
    assert s.erzeugt.index("Satz zwei.") >= 0


def test_anzeige_erst_bei_wiedergabebeginn_und_nicht_gesprochener_text_bleibt_weg(szene):
    s = szene(verhalten=_zwei_saetze)
    s.abspiel_frei.clear()
    s.erzeugen_frei.clear()                                                   # die Erzeugung der Antwortsätze hängt

    async def ablauf():
        s.start()
        await s.p.text_input_queue.put("Frage")
        await s.warte(lambda: len(s.aufrufe) == 1)
        await asyncio.sleep(0.3)
        assert [t for t in s.transkripte if t[0] == "Klaus"] == []            # noch kein Ton, also auch kein Text
        s.erzeugen_frei.set()
        await s.warte(lambda: ("Klaus", "Satz eins.") in s.transkripte and s.spielt.is_set())   # Wiedergabe von Satz 1 beginnt
        assert ("Klaus", "Satz zwei.") not in s.transkripte
        s.p.trigger_barge_in()                                                # Barge-In während Satz 1 spielt
        await s.warte(lambda: ("Klaus", "Satz eins. (unterbrochen)") in s.transkripte)
        await asyncio.sleep(0.1)

    s.laufen(ablauf)
    assert ("Klaus", "Satz zwei.") not in s.transkripte                        # ungesprochener Text erscheint nie
    assert s.p.zustand == Z.UNTERBROCHEN


# ── Teil C.2: Log ───────────────────────────────────────────────────────────────────────────────────────────

def test_log_enthaelt_zeitstempel_und_laengen_aber_keine_texte(szene, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "attrappe-schluessel-xyz")

    def verhalten(s, e, on_sentence):
        on_sentence("GEHEIMANTWORT eins.")

    s = szene(texte=["GEHEIMTRANSKRIPT"], verhalten=verhalten)

    async def ablauf():
        s.start()
        await s.warte(lambda: _quittungen_bereit(s))
        s.kalibrieren()
        s.sprich()
        await s.warte(lambda: s.abgespielt >= 1)
        await asyncio.sleep(0.1)

    s.laufen(ablauf)
    inhalt = orbi_log.pfad().read_text(encoding="utf-8")
    for stufe in ("satzende", "stt_fertig", "erster_satz", "tts_fertig", "ton_startet"):
        assert stufe in inhalt
    assert "dauer_s=" in inhalt and "zeichen=" in inhalt
    assert "GEHEIM" not in inhalt and "attrappe-schluessel" not in inhalt


def test_log_laesst_nur_zahlen_und_kennwoerter_zu():
    orbi_log.ereignis("test", text="Ein ganzer Satz mit Leerzeichen", n=3, t=0.5, ok=True, klasse="TimeoutError")
    zeile = orbi_log.pfad().read_text(encoding="utf-8").strip().splitlines()[-1]
    assert "text=?" in zeile and "n=3" in zeile and "t=0.500" in zeile and "ok=1" in zeile and "klasse=TimeoutError" in zeile
    assert "Ein ganzer Satz" not in zeile
    assert orbi_log._handler.maxBytes == 1_000_000 and orbi_log._handler.backupCount == 3   # Rotation 1 MB x 3


def test_logpfad_folgt_dem_datenordner(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "eigene-daten"))
    orbi_log.ereignis("test", n=1)
    assert (tmp_path / "eigene-daten" / "orbi.log").exists()


# ── Teil B.3: PCM-Weg ───────────────────────────────────────────────────────────────────────────────────────

class StromAttrappe:
    instanzen: list["StromAttrappe"] = []

    def __init__(self, **kw) -> None:
        self.kw = kw
        self.geschrieben: list[bytes] = []
        self.active = False
        self.starts = 0
        self.aborts = 0
        self.latency = 0.0
        self.beim_schreiben = None
        StromAttrappe.instanzen.append(self)

    def start(self):
        self.active = True
        self.starts += 1

    def stop(self):
        self.active = False

    def close(self):
        pass

    def abort(self):
        self.active = False
        self.aborts += 1

    def write(self, daten):
        if not self.active:
            raise RuntimeError("Stream is stopped")
        self.geschrieben.append(bytes(daten))
        if self.beim_schreiben:
            self.beim_schreiben(len(self.geschrieben))


@pytest.fixture
def strom(monkeypatch):
    StromAttrappe.instanzen = []
    monkeypatch.setattr(sprach_agent, "sd", SimpleNamespace(RawOutputStream=StromAttrappe))
    return StromAttrappe


def test_pcm_wiedergabe_schreibt_bytes_in_den_offenen_strom(strom):
    engine = sprach_agent.KlausVoiceEngine()
    assert engine.ausgabe_oeffnen() and engine.pcm_verfuegbar()
    s = strom.instanzen[0]
    assert s.kw == {"samplerate": 24000, "channels": 1, "dtype": "int16"} and s.active
    daten = bytes(range(256)) * 188                                        # 48128 Bytes
    assert engine.pcm_abspielen(daten) is True
    assert b"".join(s.geschrieben) == daten and len(s.geschrieben) > 1
    assert not engine.ist_am_sprechen()


def test_barge_in_leert_den_pcm_puffer_sofort_und_der_strom_bleibt_nutzbar(strom):
    engine = sprach_agent.KlausVoiceEngine()
    engine.ausgabe_oeffnen()
    s = strom.instanzen[0]
    s.beim_schreiben = lambda n: engine.stoppen() if n == 3 else None
    daten = bytes(48000)
    assert engine.pcm_abspielen(daten) is True
    assert len(s.geschrieben) == 3                                          # danach wurde nichts mehr geschrieben
    assert s.aborts == 1 and s.starts == 2 and s.active                     # Puffer verworfen, Strom für den nächsten Satz neu gestartet
    assert not engine.ist_am_sprechen()
    s.beim_schreiben = None
    assert engine.pcm_abspielen(bytes(4800)) is True and len(s.geschrieben) > 3


def test_ohne_sounddevice_gibt_es_den_mp3_rueckfall(loop, monkeypatch):
    monkeypatch.setattr(sprach_agent, "sd", None)
    engine = sprach_agent.KlausVoiceEngine()
    assert engine.ausgabe_oeffnen() is False and engine.pcm_verfuegbar() is False
    mock = MagicMock(spec=sprach_agent.KlausVoiceEngine)
    mock.pcm_verfuegbar.return_value = False
    mock.mp3_erzeugen.return_value = Path("satz.mp3")
    p = sprach_agent.FullDuplexVoicePipeline(loop=loop, klaus_engine_inst=mock, kontext_cache=False)
    assert p._audio_erzeugen_sync("Hallo.") == ("mp3", Path("satz.mp3"))
    mock.pcm_erzeugen.assert_not_called()
    p._abspielen(("mp3", Path("satz.mp3")))
    mock.abspielen_mp3.assert_called_once_with(Path("satz.mp3"), False)
    mock.pcm_abspielen.assert_not_called()


def test_pcm_ausfall_schaltet_auf_mp3_um(loop):
    mock = MagicMock(spec=sprach_agent.KlausVoiceEngine)
    mock.pcm_verfuegbar.return_value = True
    mock.pcm_erzeugen.return_value = None                                  # PCM geht nicht (z. B. HTTP-Fehler)
    mock.mp3_erzeugen.return_value = Path("satz.mp3")
    p = sprach_agent.FullDuplexVoicePipeline(loop=loop, klaus_engine_inst=mock, kontext_cache=False)
    assert p._audio_erzeugen_sync("Eins.")[0] == "mp3" and p._audio_erzeugen_sync("Zwei.")[0] == "mp3"
    assert p._pcm_aus is True
    p._audio_erzeugen_sync("Drei.")
    assert mock.pcm_erzeugen.call_count == 2                                # danach wird PCM nicht mehr versucht


def test_pcm_erzeugen_fragt_pcm_an_und_nutzt_den_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(sprach_agent, "audio_cache_ordner", lambda: tmp_path)
    monkeypatch.setenv("OPENROUTER_TTS_KEY", "attrappe")
    anfragen = []

    class Antwort:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return bytes([1, 2]) * 400

    def urlopen(req, timeout=None):
        anfragen.append(json.loads(req.data.decode("utf-8")))
        return Antwort()

    monkeypatch.setattr(sprach_agent.urllib.request, "urlopen", urlopen)
    engine = sprach_agent.KlausVoiceEngine()
    pfad = engine.pcm_erzeugen("Hallo Robin.")
    assert pfad is not None and pfad.suffix == ".pcm" and pfad.stat().st_size == 800
    assert anfragen[0]["response_format"] == "pcm"
    assert anfragen[0]["model"] == sprach_agent.KLAUS_MODELL
    assert anfragen[0]["voice"] == sprach_agent.KLAUS_STIMME
    assert anfragen[0]["provider"] == {"zdr": True}
    assert engine.pcm_erzeugen("Hallo Robin.") == pfad and len(anfragen) == 1     # Cache, kein zweiter Aufruf

    def kaputt(req, timeout=None):
        raise OSError("Netz weg")

    monkeypatch.setattr(sprach_agent.urllib.request, "urlopen", kaputt)
    assert engine.pcm_erzeugen("Anderer Satz.") is None and "PCM" in engine.letzter_fehler


# ── Teil B.1: STT ───────────────────────────────────────────────────────────────────────────────────────────

class _SttAntwort:
    def __init__(self, code: int, text: str = "") -> None:
        self.status_code = code
        self._text = text

    def json(self):
        return {"text": self._text}


class _SttClient:
    modelle: list[str] = []
    zeitlimits: list = []
    antworten: list = []

    def __init__(self, timeout=None, **k) -> None:
        _SttClient.zeitlimits.append(timeout)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def post(self, url, headers=None, data=None, files=None):
        _SttClient.modelle.append(data["model"])
        antwort = _SttClient.antworten.pop(0)
        if isinstance(antwort, Exception):
            raise antwort
        return antwort


@pytest.fixture
def stt(monkeypatch):
    _SttClient.modelle, _SttClient.zeitlimits, _SttClient.antworten = [], [], []
    monkeypatch.setenv("OPENROUTER_API_KEY", "attrappe")
    monkeypatch.setattr(sprach_agent, "httpx", SimpleNamespace(Client=_SttClient))
    return _SttClient


WAV = b"x" * 200


def test_stt_leeres_ergebnis_ist_stille_ohne_whisper(stt):
    stt.antworten = [_SttAntwort(200, "")]
    assert sprach_agent.transkribiere_wav_bytes(WAV, fokus_thema="orbitdesk") == ""
    assert stt.modelle == ["microsoft/mai-transcribe-2"] and stt.zeitlimits == [8.0]


def test_stt_text_kommt_ohne_zweitversuch(stt):
    stt.antworten = [_SttAntwort(200, " Hallo ")]
    assert sprach_agent.transkribiere_wav_bytes(WAV, fokus_thema="orbitdesk") == "Hallo"
    assert stt.modelle == ["microsoft/mai-transcribe-2"]


def test_stt_http_fehler_und_zeitueberschreitung_loesen_whisper_aus(stt):
    stt.antworten = [_SttAntwort(500), _SttAntwort(200, "Hallo")]
    assert sprach_agent.transkribiere_wav_bytes(WAV, fokus_thema="orbitdesk") == "Hallo"
    assert stt.modelle == ["microsoft/mai-transcribe-2", "openai/whisper-large-v3-turbo"]
    assert sprach_agent.STT_LETZTER_FEHLER == "HTTP500"
    stt.modelle.clear()
    stt.antworten = [TimeoutError("zu langsam"), _SttAntwort(200, "Nochmal")]
    assert sprach_agent.transkribiere_wav_bytes(WAV, fokus_thema="orbitdesk") == "Nochmal"
    assert stt.modelle == ["microsoft/mai-transcribe-2", "openai/whisper-large-v3-turbo"]


# ── Teil B.2: Kontext-Cache ─────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def kontext(monkeypatch):
    aufrufe = {"lage": 0}

    def lage():
        aufrufe["lage"] += 1
        return f"Lage Nummer {aufrufe['lage']}"

    monkeypatch.setattr(sprach_zentrale, "was_laeuft_wo", lage)
    monkeypatch.setattr(sprach_zentrale, "offene_pruefungen_und_blocker", lambda: "")
    monkeypatch.setattr(chat_inspektor, "aktive_chats_aller_harnesse", lambda *a, **k: [])
    monkeypatch.setattr(chat_inspektor, "wer_rechnet_gerade", lambda *a, **k: [])
    monkeypatch.setattr(paare, "lesen", lambda *a, **k: [])
    monkeypatch.setattr(sprach_agent.signale, "alle_limits_lesen", lambda *a, **k: [])
    uhr = [100.0]
    monkeypatch.setattr(sprach_agent, "_kontext_uhr", lambda: uhr[0])
    return SimpleNamespace(aufrufe=aufrufe, uhr=uhr)


def test_kontext_enthaelt_aktuelle_verbraeuche(kontext, monkeypatch):
    """Der Frage-Weg bekommt die echten Verbraeuche mit — sonst raet Orbi „Zeig mir die Kontingente"."""
    monkeypatch.setattr(sprach_agent.signale, "alle_limits_lesen", lambda *a, **k: [
        SimpleNamespace(titel="Antigravity",
                        fenster=[SimpleNamespace(name="Gemini 5h", prozent=19.2),
                                 SimpleNamespace(name="Gemini Woche", prozent=100.0)],
                        details={}),
    ])
    text = sprach_agent.kontext_bauen()
    assert "Gemini 5h 19 %" in text
    assert "Gemini Woche 100 %" in text


def test_kontext_cache_wird_genutzt_ohne_neuen_aufruf(kontext):
    sprach_agent.kontext_cache_aktivieren(True)
    erster = sprach_agent.kontext_aktualisieren()
    assert kontext.aufrufe["lage"] == 1 and "Lage Nummer 1" in erster
    assert sprach_agent.kontext_holen() == erster and kontext.aufrufe["lage"] == 1     # kein was_laeuft_wo-Aufruf


def test_kontext_aelter_als_60_sekunden_wird_synchron_neu_erzeugt(kontext):
    sprach_agent.kontext_cache_aktivieren(True)
    sprach_agent.kontext_aktualisieren()
    kontext.uhr[0] += 59.0
    sprach_agent.kontext_holen()
    assert kontext.aufrufe["lage"] == 1
    kontext.uhr[0] += 2.0                                                   # 61 s
    neu = sprach_agent.kontext_holen()
    assert kontext.aufrufe["lage"] == 2 and "Lage Nummer 2" in neu


def test_kontext_ohne_aktiven_cache_ist_immer_synchron(kontext):
    sprach_agent.kontext_holen()
    sprach_agent.kontext_holen()
    assert kontext.aufrufe["lage"] == 2


def test_kontext_wird_nach_ausgefuehrtem_plan_neu_erzeugt(kontext, monkeypatch):
    class SofortThread:
        def __init__(self, target=None, daemon=None, **k):
            self.target = target

        def start(self):
            self.target()

    monkeypatch.setattr(sprach_agent.threading, "Thread", SofortThread)
    sprach_agent.kontext_cache_aktivieren(True)
    sprach_agent.kontext_aktualisieren()
    sprach_agent.kontext_neu_anstossen()                                    # nach einem ausgeführten Plan
    assert kontext.aufrufe["lage"] == 2
    assert sprach_agent.kontext_holen().count("Lage Nummer 2") == 1 and kontext.aufrufe["lage"] == 2


def test_frage_nutzt_den_kontext_cache(kontext, monkeypatch):
    sprach_agent.kontext_cache_aktivieren(True)
    sprach_agent.kontext_aktualisieren()
    monkeypatch.setenv("OPENROUTER_API_KEY", "attrappe")
    payloads = []

    class Stream:
        status_code = 200

        def iter_lines(self):
            return ['data: {"choices":[{"delta":{"content":"Alles klar. "}}]}', "data: [DONE]"]

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class Client:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def stream(self, methode, url, headers=None, json=None):
            payloads.append(json)
            return Stream()

    monkeypatch.setattr(sprach_agent, "httpx", SimpleNamespace(Client=Client))
    gesagt = []
    sprach_agent.stream_openrouter_antwort("Wie schätzt du das Ganze ein?", gesagt.append)
    assert kontext.aufrufe["lage"] == 1                                     # der Kontext kam aus dem Cache
    assert "Lage Nummer 1" in payloads[0]["messages"][0]["content"] and gesagt


# ── Teil C.3: Version ───────────────────────────────────────────────────────────────────────────────────────

def test_version_steht_im_fenstertitel():
    from orbitdesk import __version__, leitwarte_ui
    assert __version__ == "0.11.22"
    assert f"<title>OrbitDesk {__version__}" in leitwarte_ui.render_html()
