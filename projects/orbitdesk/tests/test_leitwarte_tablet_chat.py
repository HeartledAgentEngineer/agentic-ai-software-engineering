"""#531: „Kanban + Chat“ gibt dem Chat am Tablet im Querformat eine eigene Spalte."""
import re

from orbitdesk import leitwarte_ui


def test_chat_hat_im_querformat_eine_eigene_spalte():
    html = leitwarte_ui.render_html()
    block = re.search(r"@media \(min-width:900px\) and \(max-height:820px\) \{(.*?)\n    \}", html, re.S)
    assert block, "Regel für das Querformat fehlt"
    regeln = block[1]
    assert "#fokus:not(.hidden) { display:grid;" in regeln      # geschlossen muss die Ansicht verborgen bleiben
    assert re.search(r"#mitlesen \{ grid-column:2; grid-row:1 / 3;", regeln)
    assert re.search(r"#fokus-inhalt \{ grid-column:1;", regeln)
    assert html.index("#mitlesen { flex:0 1 52vh") < block.start()      # die Regel muss nach der Grundform stehen
