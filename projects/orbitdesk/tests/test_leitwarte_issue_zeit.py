"""#532: Angelegt und zuletzt bearbeitet stehen an jedem Issue."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from orbitdesk import leitwarte_daten as ld, leitwarte_ui


def test_zeiten_kommen_von_github():
    ld._cache.clear()
    befehle = []

    def lauf(befehl, _cwd):
        befehle.append(" ".join(befehl))
        return json.dumps([{"number": 1, "title": "Eins", "createdAt": "2026-12-01T10:00:00Z", "updatedAt": "2026-12-02T10:00:00Z"}])
    (issue,) = ld.issues_lesen(Path("/zeiten"), lauf)
    ld._cache.clear()
    assert (issue["erstellt"], issue["aktualisiert"]) == ("2026-12-01T10:00:00Z", "2026-12-02T10:00:00Z")
    assert "createdAt" in befehle[0]


def test_kurze_angabe():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()
    code = js[js.index("  function tagKurz("):js.index("  function issueZeitZeigen(")] + """
var j = new Date(2027, 0, 1, 9, 30), z = function () { return new Date(...arguments).toISOString(); };
var t = function (a, b) { return issueZeiten({ erstellt: a, aktualisiert: b }, j); };
console.log(JSON.stringify([t(z(2027, 0, 1, 8, 5), z(2027, 0, 1, 8, 5, 20)), t(z(2026, 11, 31, 23, 10), z(2027, 0, 1, 9, 0)),
  t(z(2026, 11, 24, 7, 0), z(2026, 11, 30, 7, 0)), t("", ""), t("kaputt", undefined), t("", z(2027, 0, 1, 9, 0)),
  issueZeitVoll({ erstellt: "", aktualisiert: "kaputt" }).length]));"""
    r = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-500:]
    assert json.loads(r.stdout) == ["angelegt heute 08:05", "angelegt gestern 23:10 · bearbeitet heute 09:00",
                                    "angelegt 24.12.2026 · bearbeitet 30.12.2026", "", "", "bearbeitet heute 09:00", 0]
