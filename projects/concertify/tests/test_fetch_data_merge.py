"""
tests/test_fetch_data_merge.py
==============================
Sichert ab, dass die Konzertsuche gefundene Konzerte ZUSAMMENFUEHRT statt die
bestehende Liste zu ersetzen. Vorher ersetzte fetch_data.main() hamburg_artists
und rip_artists komplett -> ein Lauf mit engem Datumsfilter (z. B. Juni 2027),
der nichts fand, loeschte die gesamte Konzertliste.
"""
from fetch_data import merge_concert_group, build_merged_concert_data


def test_leerer_lauf_behaelt_bestehende_konzerte():
    # DER Datenverlust-Fall: Lauf findet nichts -> bestehende MUESSEN bleiben.
    existing = {"Metallica": {"dates": ["2027-05-01"], "venue": "Arena", "city": "Hamburg"}}
    assert merge_concert_group(existing, {}) == existing


def test_neue_konzerte_werden_hinzugefuegt():
    existing = {"Metallica": {"dates": ["2027-05-01"], "venue": "Arena"}}
    neu = {"Slipknot": {"dates": ["2027-06-10"], "venue": "Stadtpark"}}
    out = merge_concert_group(existing, neu)
    assert set(out) == {"Metallica", "Slipknot"}
    assert out["Metallica"]["dates"] == ["2027-05-01"]   # unveraendert erhalten
    assert out["Slipknot"]["dates"] == ["2027-06-10"]


def test_gleicher_kuenstler_vereint_daten_und_venues():
    existing = {"Tool": {"dates": ["2027-05-01"],
                         "venues": {"2027-05-01": "Halle A"}, "venue": "Halle A"}}
    neu = {"Tool": {"dates": ["2027-06-10"],
                    "venues": {"2027-06-10": "Halle B"}, "venue": "Halle B"}}
    out = merge_concert_group(existing, neu)
    assert out["Tool"]["dates"] == ["2027-05-01", "2027-06-10"]   # Vereinigung
    assert out["Tool"]["venues"] == {"2027-05-01": "Halle A", "2027-06-10": "Halle B"}


def test_doppelte_daten_nicht_doppelt():
    existing = {"Tool": {"dates": ["2027-05-01"]}}
    neu = {"Tool": {"dates": ["2027-05-01", "2027-06-10"]}}
    out = merge_concert_group(existing, neu)
    assert out["Tool"]["dates"] == ["2027-05-01", "2027-06-10"]


def test_existing_wird_nicht_mutiert():
    existing = {"Tool": {"dates": ["2027-05-01"]}}
    neu = {"Tool": {"dates": ["2027-06-10"]}}
    merge_concert_group(existing, neu)
    assert existing["Tool"]["dates"] == ["2027-05-01"]   # Original unberuehrt


def test_build_bewahrt_concert_history_und_support_acts():
    # DER zweite Datenverlust: die Backups (concert_history) lagen in derselben
    # Datei und wurden beim Suchlauf mitgeloescht. Muessen jetzt erhalten bleiben.
    existing = {
        "hamburg_artists": {"Alt": {"dates": ["2027-05-01"]}},
        "rip_artists": {},
        "setlist_data": {"Alt": {"setlist_titles": ["S1"]}},
        "concert_history": [{"playlist_id": "pl1", "artists": {"Alt": {"songs": ["S1"]}}}],
        "support_acts": {"Alt": {"2027-05-01": ["Vorband"]}},
    }
    out = build_merged_concert_data(existing, {}, {"Neu": {"dates": ["2027-06-05"]}}, "2027-06-05")
    assert out["concert_history"] == existing["concert_history"]   # Backups bleiben!
    assert out["support_acts"] == existing["support_acts"]
    assert out["setlist_data"] == existing["setlist_data"]
    assert out["hamburg_artists"] == {"Alt": {"dates": ["2027-05-01"]}}  # nicht geloescht
    assert "Neu" in out["rip_artists"]                                   # neu ergaenzt
    assert out["last_updated"] == "2027-06-05"


def test_build_leerer_lauf_aendert_nur_datum():
    existing = {"hamburg_artists": {"A": {"dates": ["2027-05-01"]}},
                "rip_artists": {"B": {"dates": ["2027-06-05"]}},
                "concert_history": [{"playlist_id": "x"}]}
    out = build_merged_concert_data(existing, {}, {}, "2027-07-01")
    assert out["hamburg_artists"] == {"A": {"dates": ["2027-05-01"]}}
    assert out["rip_artists"] == {"B": {"dates": ["2027-06-05"]}}
    assert out["concert_history"] == [{"playlist_id": "x"}]
