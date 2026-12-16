"""Flask-Routen fuer Setlist-Snapshots."""

from flask import Blueprint, jsonify, request


def create_snapshots_bp(
    get_service,
    load_data,
    save_data,
    get_env,
    spotify_get_json,
    resolve_uris_via_discography,
) -> Blueprint:
    """Erstellt Snapshot-Routen mit zur Aufrufzeit gebundenen Abhaengigkeiten."""
    bp = Blueprint("snapshots", __name__)

    @bp.route("/snapshots/create", methods=["POST"])
    def snapshots_create():
        """Speichert den aktuellen Setlist-Zustand eines Kuenstlers als benannten Snapshot."""
        data   = request.get_json(force=True) or {}
        artist = data.get("artist", "").strip()
        name   = data.get("name", "").strip()
        if not artist or not name:
            return jsonify({"ok": False, "error": "missing fields"})

        cd    = load_data()
        entry = cd.get("setlist_data", {}).get(artist)
        if entry is None:
            titles = data.get("titles", [])
            entry = {
                "setlist_titles": titles,
                "scores": {t: 1.0 for t in titles},
                "badges": {t: "setlist" for t in titles},
                "spotify_uris": {},
            }
        else:
            entry = dict(entry)

        # Metadaten (Band, Ort, Datum, Festival, Buehne, Slot-Zeiten) uebernehmen
        meta_keys = ("venue", "city", "date", "festival", "stage", "day", "start", "end")
        for k in meta_keys:
            if data.get(k):
                entry[k] = data[k]

        # Falls nicht im Request uebergeben, aus concert_data.json ableiten
        hh_acts = cd.get("hamburg_artists", {})
        rip_acts = cd.get("rip_artists", {})
        found_act = None
        if isinstance(hh_acts, dict):
            found_act = next((v for k, v in hh_acts.items() if k.lower() == artist.lower()), None)
        elif isinstance(hh_acts, list):
            found_act = next((a for a in hh_acts if a.get("name", "").lower() == artist.lower()), None)

        if not found_act:
            if isinstance(rip_acts, dict):
                found_act = next((v for k, v in rip_acts.items() if k.lower() == artist.lower()), None)
            elif isinstance(rip_acts, list):
                found_act = next((a for a in rip_acts if a.get("name", "").lower() == artist.lower()), None)

        if found_act:
            if not entry.get("venue") and found_act.get("venue"):
                entry["venue"] = found_act["venue"]
            if not entry.get("date") and found_act.get("date"):
                entry["date"] = found_act["date"]
            if not entry.get("festival") and found_act.get("festival"):
                entry["festival"] = found_act["festival"]
            if not entry.get("stage") and found_act.get("stage"):
                entry["stage"] = found_act["stage"]
            if not entry.get("day") and found_act.get("day"):
                entry["day"] = found_act["day"]
            if not entry.get("city"):
                entry["city"] = found_act.get("cities", {}).get(entry.get("date", ""), "") or found_act.get("city", "")

        sid, err = get_service().create_snapshot(artist, name, entry)
        if err:
            return jsonify({"ok": False, "error": err})
        return jsonify({"ok": True, "id": sid})

    @bp.route("/snapshots/list", methods=["GET"])
    def snapshots_list():
        """Listet Snapshots eines Kuenstlers oder alle Snapshots."""
        artist = request.args.get("artist", "").strip()
        enriched = request.args.get("enriched", "1") == "1"
        if not artist or request.args.get("all") == "1":
            return jsonify({"ok": True, "snapshots": get_service().list_all_snapshots()})
        return jsonify({"ok": True, "snapshots": get_service().list_snapshots(artist, enriched=enriched)})

    @bp.route("/snapshots/is_saved", methods=["GET"])
    def snapshots_is_saved():
        """Prueft, ob die aktuelle Songliste eines Kuenstlers bereits gesichert ist."""
        artist = request.args.get("artist", "").strip()
        if not artist:
            return jsonify({"ok": False, "error": "missing artist", "saved": False})
        cd = load_data()
        titles = cd.get("setlist_data", {}).get(artist, {}).get("setlist_titles", [])
        saved  = get_service().is_current_saved(artist, titles)
        return jsonify({"ok": True, "saved": saved})

    @bp.route("/snapshots/restore", methods=["POST"])
    def snapshots_restore():
        """Stellt einen Snapshot wieder her (ueberschreibt setlist_data[artist])."""
        data = request.get_json(force=True) or {}
        sid  = data.get("id")
        if sid is None:
            return jsonify({"ok": False, "error": "missing id"})

        artist, payload, err = get_service().get_restore_payload(int(sid))
        if err:
            return jsonify({"ok": False, "error": err})

        cd = load_data()
        cd.setdefault("setlist_data", {}).setdefault(artist, {})
        from services.snapshot_service import apply_snapshot_payload
        apply_snapshot_payload(cd["setlist_data"][artist], payload)
        save_data(cd)
        return jsonify({"ok": True, "artist": artist})

    @bp.route("/snapshots/rename", methods=["POST"])
    def snapshots_rename():
        """Benennt einen Snapshot um."""
        data = request.get_json(force=True) or {}
        sid  = data.get("id")
        name = data.get("name", "").strip()
        if sid is None or not name:
            return jsonify({"ok": False, "error": "missing fields"})
        ok = get_service().rename_snapshot(int(sid), name)
        return jsonify({"ok": ok})

    @bp.route("/snapshots/delete", methods=["POST"])
    def snapshots_delete():
        """Loescht einen Snapshot."""
        data = request.get_json(force=True) or {}
        sid  = data.get("id")
        if sid is None:
            return jsonify({"ok": False, "error": "missing id"})
        ok = get_service().delete_snapshot(int(sid))
        return jsonify({"ok": ok})

    @bp.route("/snapshots/export_playlist", methods=["POST"])
    def snapshots_export_playlist():
        """Erstellt aus einem Snapshot eine eigenstaendige Spotify-Playlist."""
        data = request.get_json(force=True) or {}
        sid = data.get("id")
        if sid is None:
            return jsonify({"ok": False, "error": "missing id"})

        snap = get_service()._repo.get(int(sid))
        if not snap:
            return jsonify({"ok": False, "error": "unknown snapshot"})

        artist = snap["artist"]
        name = data.get("name", "").strip() or snap["name"]
        payload = snap.get("payload", {})
        titles = payload.get("setlist_titles", [])
        if not titles:
            return jsonify({"ok": False, "error": "Keine Songs im Schnappschuss"})

        uris_map = payload.get("spotify_uris", {})
        track_uris = [uris_map[t] for t in titles if t in uris_map and uris_map[t]]

        env = get_env()
        missing = [t for t in titles if not uris_map.get(t)]
        if missing:
            still_missing = []
            for t in missing:
                data_res = spotify_get_json(
                    env, "search", {"q": f'track:"{t}" artist:"{artist}"', "type": "track", "limit": 1}
                )
                items = (data_res or {}).get("tracks", {}).get("items", [])
                if items:
                    track_uris.append(items[0]["uri"])
                else:
                    still_missing.append(t)
            # Rest ueber die Alben des Kuenstlers (funktioniert auch bei Suchsperre)
            if still_missing:
                for _t, _uri in resolve_uris_via_discography(env, artist, still_missing).items():
                    track_uris.append(_uri)

        if not track_uris:
            return jsonify({"ok": False, "error": "Keine Spotify-Tracks gefunden"})

        try:
            from spotify_client import SpotifyClient
            spotify = SpotifyClient(
                client_id=env.get("SPOTIFY_CLIENT_ID", ""),
                client_secret=env.get("SPOTIFY_CLIENT_SECRET", ""),
                redirect_uri=env.get("SPOTIFY_REDIRECT_URI", "http://127.0.0.1:8888/callback"),
            )
            desc_parts = [f"Setlist von {artist}"]
            if payload.get("festival"):
                desc_parts.append(f"beim {payload['festival']}")
            if payload.get("venue"):
                desc_parts.append(f"in {payload['venue']}")
            if payload.get("date"):
                d = payload["date"]
                if len(d) >= 10:
                    desc_parts.append(f"am {d[8:10]}.{d[5:7]}.{d[0:4]}")
                else:
                    desc_parts.append(f"am {d}")
            if payload.get("stage"):
                desc_parts.append(f"· Stage: {payload['stage']}")
            description = " ".join(desc_parts) + ". Erstellt mit Concertify."

            playlist_id, created = spotify.get_or_create_playlist(name)
            spotify.update_playlist(playlist_id, track_uris, description=description[:300])
            return jsonify({
                "ok": True,
                "playlist_id": playlist_id,
                "name": name,
                "tracks_count": len(track_uris),
                "url": f"https://open.spotify.com/playlist/{playlist_id}",
            })
        except Exception as e:
            return jsonify({"ok": False, "error": str(e)})

    return bp
