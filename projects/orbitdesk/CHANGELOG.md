## Unveröffentlicht

## [0.11.52] - 2026-12-28

### Neu
- Ein Codex-Ziel, das am Limit stehen geblieben ist, läuft von allein weiter (#593), sobald Codex frei ist und das Projekt noch Codex
  gehört. Je Limit gibt es einen Versuch. Abschaltbar je Projekt.
- Der Stand des Ziels steht am Projekt, mit dem Knopf „Ziel fortsetzen“, auch auf dem Tablet.

## [0.11.51] - 2026-12-28

### Neu
- Orbi hält autonome Chats in Gang (#632). Steht ein Chat mitten in einer Aufgabe eine Minute still, liest Orbi die letzte Antwort,
  beantwortet die Frage an Stelle des Nutzers oder stößt ihn an. Frage und Antwort stehen am Projekt.
- Löschen, Geld, Zugangsdaten, Veröffentlichen, Versand, persönliche Daten, SPS und Regeln entscheidet weiter nur der Nutzer.
- Gilt, wo die nächste Aufgabe von allein startet, und ist je Projekt abschaltbar. Ohne sichtbaren Fortschritt ist nach zwei Anstößen Schluss.
- Bei Antigravity beantwortet Orbi nur Fragen, weil dort nicht erkennbar ist, ob du selbst angehalten hast.

## [0.11.50] - 2026-12-28

### Behoben
- Die Automatik blieb trotz voller Warteschlange stehen (#630):
  - Eine Übergabe im Postfach weckt einen geschlossenen Claude-Chat jetzt genauso wie ein Auftrag. Ist der Chat offen und
    hat den Weckruf verpasst, ruft OrbitDesk ihn alle fünf Minuten erneut.
  - Bricht ein Folgeauftrag vor dem Senden ab, etwa weil der Chat gerade noch schreibt, wird er wieder frei und später
    erneut versucht. Nach dem Senden wird weiterhin nie blind wiederholt.
  - „Vom Chat abgeholt“ gilt nur noch für den aktuellen Auftrag, nicht für einen älteren.
  - Das Programm-Etikett am Issue hält kein Programm mehr auf. Der Auftragstext sagt, dass die Quittung zählt.
  - Hat ein Chat einen Auftrag angenommen, arbeitet aber nach zehn Minuten nicht, steht am Projekt, dass er vermutlich auf dich wartet.

## [0.11.49] - 2026-12-28

- #597: Beendete Claude-Chats werden geweckt. Liegt ein Auftrag im Postfach und läuft der Chat nicht mehr, setzt OrbitDesk ihn unter
  derselben Kennung im Hintergrund fort, je Auftrag höchstens einmal. Ruht er danach zehn Minuten, wird er wieder beendet.
- #597: Die Automatik blieb bei „Zielchat noch nicht bereit“ stehen, sobald ein Claude-Chat länger als fünf Minuten ruhte. Jetzt
  entscheidet die Prozessliste von Claude Code.
- #597: Wartet ein Claude-Chat auf eine Freigabe oder Antwort, steht das am Projektkopf.

## [0.11.48] - 2026-12-28

- #605: Kurztest vor dem Commit. Lokal laufen Grundtest, geänderte Testdateien und gleichnamige Tests geänderter Module. Nach zwei
  Minuten beginnt kein weiterer Test mehr, die Browserprobe mit Chrome läuft nur auf GitHub. Die volle Suite bleibt dort Pflicht.

## [0.11.47] - 2026-12-28

- #602: Ein Shuttle lässt sich mit Finger oder Maus greifen und ziehen. Beim Loslassen fliegt es dorthin, eine Linie zeigt das Ziel.
- #602: Beim Losfliegen schließt die Infokarte. Erneutes Antippen zeigt sie wieder. Auf der Karte führt „Kanban + Chat“ direkt zum Projekt.
- #602: Shuttles stehen im Orbit waagerecht, auch weit außen. Bisher übernahmen sie im Stand die Schräge der Bahn.
- #603: Wer einmal im Hangar ist, bleibt drin. Bei neuem Commit, erneuter Prüfung oder rotem Test gleitet das Shuttle auf einen Warteplatz und die Plakette nennt den Grund. Veraltete oder nicht lesbare Daten sind kein Grund mehr umzukehren.

## [0.11.46] - 2026-12-28

- #594: „Was noch kommt“ startet je Projekt statt an jeder Aufgabe. Am Projektkopf stehen die nächste Aufgabe, die
  Programmwahl mit „🚀 Starten“, „Kanban + Chat“ und der Schalter „↻ Automatik“ für die Warteschlange. Geht der Start nicht,
  steht dort der Grund. Nach dem „ja“ gelten Zuständigkeit und Kontingent wie beim Fortsetzen. Fehlt der Chat, wird ein neuer
  angelegt, fehlt das Thema, ebenso. Überholte Folgeaufträge sperren nichts mehr und wecken nie wieder.
- #594: Chatnamen `weiterbildung` und `readfree-mobile` gehören zu ihren Projekten `examtrainer` und `readfree`. Die
  Automatik erkennt Etiketten mit Unterstrich (`projekt:personal_ai_agent`) und den Ordner `wt-personal-ai`.
- #594: „Projekt zuordnen“ erscheint nur noch bei Aufgaben ohne eindeutiges Projekt.
- #594: Ein gestarteter Chat legt zuerst den Branch an und liest sich danach ein, damit das Shuttle sofort fliegt.
- #595: Ein volles Wochenlimit blendet bei Antigravity nur die 5-Stunden-Anzeige der eigenen Gruppe aus.
- #596: Welche Projekte sensibel sind, bestimmt allein die Einstellung `sensible_themen`, auch als leere Liste. Ohne lesbare
  Einstellung gilt weiter `personal-ai-agent` als gesperrt.

## [0.11.45] - 2026-12-27

- #585: Chat + Kanban zeigt den letzten Codex-Versand je Projekt und Sitzung auch nach erneutem Öffnen.
  Warteschlange, fehlgeschlagene Weckung und belegter Eingang sind getrennt. Der Eingang ist keine
  Arbeitsbestätigung. Keine automatische Wiederholung. Der Webserver hält bis zum Neustart höchstens
  64 Quittungen im Speicher, ohne eine weitere Kopie der Nachricht anzulegen.

## [0.11.44] - 2026-12-27

- #558: Vor und während des Einflugs prüft OrbitDesk die Landefreigabe erneut gegen PR-Status, geprüften Commit
  (`pr_commit`) und Standalter (`github_abruf` getrennt vom Boardalter). Bei erneuter Prüfung, roter CI, neuem Commit,
  Konflikt, fehlender Freigabe oder veraltetem Stand wird die Freigabe zurückgenommen, `imHangar` liefert `false`, der
  Platz wird freigegeben und das Shuttle kehrt ruhig vor das Schild zurück (auch im technischen Auszug für
  `personal-ai-agent`).

## [0.11.43] - 2026-12-27

- #562: Der Reiter „Aufräumen“ zeigt ausschließlich lokal verbliebene Branches/Arbeitsordner und bei Zähler 0 wieder
  den Leertext „Alles aufgeräumt.“. Unbestätigte und wartende Folgeaufträge erscheinen getrennt unter „In Arbeit“ bzw.
  „Warteschlange“ mit Quelle, Ziel, Zeit, bestätigtem Empfang und Arbeitsbeginn. Belegt inzwischen ein anderes Issue
  den einzigen Arbeitsbaum, wird der alte Folgeauftrag als ungeklärt/überholt ausgewiesen und nicht erneut geweckt.

## [0.11.42] - 2026-12-27

- #565: Geschlossene Limithinweise in der gelben Pultzeile (`limitFrage`) bleiben bei Messlücken (`UNBEKANNT`, leere
  Messung), Teilantworten, Neuladen und kleinen Uhrzeitänderungen ruhig. Erst eine bestätigte Entwarnung aller
  betroffenen Harnesses, ein nachweislich neues Limitfenster, ein zusätzliches Harness im Limit oder eine neue
  handlungsrelevante Änderung zeigt den Hinweis wieder an.

## [0.11.41] - 2026-12-27

- #473: OrbitDesk erkennt jetzt auch laufende Antigravity-Chats (inkl. technischem Auszug für `personal-ai-agent`,
  sodass dort aktive Antigravity-Läufe ohne Transkriptinhalt am Shuttle erscheinen) sowie gebundene Hermes-Chats
  (ausschließlich Zustand und Zuordnung, niemals Titel oder Inhalte). Unverbundene Antigravity-Chats lassen sich
  ebenfalls verbinden, und eindeutig arbeitende neue Codex-Chats werden sauber erkannt.

## [0.11.40] - 2026-12-27

- #564: Aktive Codex- oder Claude-Chats mit abweichendem Startordner lassen sich explizit und widerrufbar genau einem
  laufenden Arbeitsauftrag zuordnen (auch im technischen Auszug für `personal-ai-agent`). Aktivität kommt nur aus
  belegter Messung (nie aus dem Besitz allein), bei Mehrdeutigkeit gibt es keine automatische Bindung, und am
  autorisierten PC lässt sich der zugeordnete Originalchat öffnen, ohne dass Sitzungskennungen, Pfade oder Chattexte
  das technische Board erreichen. Zudem verdrängen Codex-Subagenten nicht mehr die 25 jüngsten Hauptchats in der
  Ordnererkennung.

## [0.11.39] - 2026-12-27

- #547: Antigravity nutzt beide Kontingentgruppen getrennt (Gemini und GPT/Claude). Ist die Gemini-Gruppe voll und
  GPT/Claude frei (und automatische Chatanlage aktiv), legt die Kaskade einen neuen Antigravity-Chat mit Claude Sonnet
  an, merkt sich das Modell je Chat, tauscht die Zuordnung atomar (mit Rücktausch bei Abbruch) und wechselt nach dem
  Gemini-Reset wieder zurück. Gebundene Claude-Chats erscheinen als „Antigravity (Claude)“.

## [0.11.38] - 2026-12-26

- #523: Die Positionslichter am Shuttle sind richtige Lampen mit Fassung, Glaskuppel und Schein, links rot, rechts blaugrün. Im Orbit leuchten Düsen und
  Gondeln deutlich kräftiger in der Farbe des Programms.

## [0.11.37] - 2026-12-26

- #533: Die Hermes-Kosten gleichen sich laufend mit OpenRouter ab. Unter „Gesamt“ steht, was abgerechnet und was noch keinem Chat zugeordnet ist.

## [0.11.36] - 2026-12-26

- #521: „Was ist heute in allen Chats passiert?“ – Orbi fasst je Projekt zusammen. Der Text eines Chats geht nur an das Programm, aus dem er stammt.
- #521: Sicherheit: Vorgelesener Text steht nicht mehr im PowerShell-Befehl der Windows-Stimme. Ein Anführungszeichen konnte dort Befehle auslösen.
- #521: „Haben wir schon mal über … gesprochen?“ – Orbi durchsucht die zugeordneten Chats auf dem PC, ohne Modell, und nennt Projekt und Uhrzeit.

## [0.11.35] - 2026-12-26

- #522: Orbi antwortet über Codex deutlich schneller: im Median nach 4,2 statt 7,9 Sekunden, die erste Frage nach 3,7 statt 14,7 (zehn feste Fragen, erfundene Daten). Modell und Denkstufe bleiben.

## [0.11.34] - 2026-12-26

- #551: Der Tablet-Zugang bricht nicht mehr kurz ab, wenn gerade eine Einstellung gespeichert wird. Eine kurz gesperrte Datei wird erneut gelesen.
- #551: Lässt sich die Einstellungsdatei beim Speichern nicht lesen, bricht das Speichern ab. Bisher wären dabei alle übrigen Einstellungen verloren gegangen.

## [0.11.33] - 2026-12-26

- #545: Meldet Claude Code „Limit erreicht“, misst OrbitDesk sofort nach und übergibt danach. Bisher waren mindestens fünf Minuten Ruhe nötig.
- #545: Das übernehmende Programm sagt in seiner ersten Antwort, wo der alte Chat stehen geblieben ist.

## [0.11.32] - 2026-12-26

- #546: Wer im Hangar länger auf den Merge wartet, gleitet nach links auf einen Warteplatz statt unter die Decke. Der Landeplatz bleibt frei.

## [0.11.31] - 2026-12-26

- #525: Nachricht an Orbi sprechen, auch vom Tablet: aufnehmen, Text prüfen, senden. Die Aufnahme wird nicht gespeichert.
- #525: Schalter „Vorlesen“: liest Antworten und neue Meldungen mit der Stimme des Geräts vor.

## [0.11.30] - 2026-12-26

- #520: Orbi kennt alle Projekte und offenen Issues, auch ohne laufende Arbeit. „Schreib bei 474 dazu …“ geht per Nummer, gespeichert wird erst nach „ja“.
- #520: „Was macht ShotReader?“ bricht nicht mehr mit einem Fehler ab.

## [0.11.29] - 2026-12-26

- #526: Statusmeldungen sagen in ganzen Sätzen, was passiert und ob du etwas tun musst. Ein leerer Hangar nennt die nächste Aufgabe.

## [0.11.28] - 2026-12-26

- #539: Beim Personal AI Agent erscheinen auch die Commits mit Betreff und Dateien. Chats und App-Daten bleiben gesperrt.

## [0.11.27] - 2026-12-26

- #532: An jedem Issue steht, wann es angelegt und zuletzt bearbeitet wurde. Die Detailkarte nennt das volle Datum.

## [0.11.26] - 2026-12-26

- #529: Die Arbeit am Personal AI Agent erscheint in der Leitwarte: Arbeitsordner, Branch, Issue, Pull Request, Gelandetes sowie Programm, Zeit und
  Tätigkeitsart des Chats. Chattitel, Chattexte, Commit-Texte, Mitlesen, Nachrichten, Start und Kosten je Chat bleiben gesperrt.

## [0.11.25] - 2026-12-26

- #528: „Was noch kommt“ klappt nicht mehr von allein um. Der letzte Klick gilt, bis er gespeichert ist, auch bei der Reihenfolge.

## [0.11.24] - 2026-12-26

- #531: „Kanban + Chat“ ist am Tablet lesbar: Im Querformat stehen Kanban und Chat nebeneinander, der Chat bekommt die volle Höhe.

## [0.11.23] - 2026-12-26

- #524: Die Hermes-Kosten zählen auch die Zeit vor dem 06.10.2026, als das Aufruf-Protokoll begann. Ältere Chats stehen einzeln da, der Rest bis zum
  gespeicherten Stand des Hermes-Schlüssels als Zeile „Vor der Messung“. Abgerechnete Aufrufe zählen mit dem echten Betrag.
- #524: Euro-Beträge enthalten Servicegebühr und Umsatzsteuer. Je Modell stehen Tokens und Kosten für Eingabe, Zwischenspeicher und Ausgabe.
- #524: Der Zeitraum ist im Kostenfenster eine Auswahlliste mit Weiterschalten statt vieler Knöpfe.

## [0.11.22] - 2026-12-25

- #517: Knopf „Demo“ am Pult: Ein Demo-Shuttle startet, fliegt eine Runde mit Loopings und landet. Es ist nur im Bild, zählt nirgends mit
  und sendet nichts. Ein zweiter Klick bricht ab.

## [0.11.21] - 2026-12-25

- #515: Labor und Rechnerplatz im Shuttle passen zur Krankenstation: dunkle Pulte mit Lichtkanten, Probenkammer mit Doppelstrang, Molekülanzeige,
  Sternkarte, Hologramm und Sitz in der Form der Liege.

## [0.11.20] - 2026-12-25

- #513: Die Laderampe reicht bis auf den Hallenboden. Das Shuttle senkt sich zum Laden ab, aus der Klappe fährt ein zweites Stück aus.
  Wippt das Shuttle, bleibt die Rampenkante am Boden.

## [0.11.19] - 2026-12-25

- #511: Die Liege der Krankenstation ist verstellbar: Kopfstütze, Rückenlehne, Beinteil und Hubsäule stellen sich beim Öffnen der Heckklappe ein.
  Ein Scanbogen fährt mit. Dazu leuchtende Fugen, Lendenwölbung und gläserne Bedienflächen.

## [0.11.18] - 2026-12-25

- #508: Krankenstation im Shuttle neu gestaltet: geschwungene Liege mit Lichtkanten, Scannerring unter der Decke, Wandanzeige mit Körperscan.

## [0.11.17] - 2026-12-25

- #507: Die Hermes-Karte hat auch auf dem Tablet den Knopf „Alle Chats“. Zeitspannen wechseln wie in der Hermes-Erweiterung: Ein Klick schaltet
  weiter, ▾ zeigt alle. In der Liste dreht jeder Chat seine eigene Zeitspanne. Neu sind 15 und 30 Minuten, 3 Stunden und 1 Jahr.
- #507: Behoben: Tipps auf die Karten oben gingen zur Shuttle-Bühne durch, die Hermes-Karte öffnete deshalb keine Liste.

## [0.11.16] - 2026-12-25

- #505: Die Frontscheibe des Shuttles reicht weiter nach vorne und bis auf beide Seitenwände. Im Laderaum steht zwischen Labor und Rechnerplatz
  eine Krankenstation mit Liege, Scannerbogen und Pulsanzeige.

## [0.11.15] - 2026-12-25

- #503: Der Laderaum des Shuttles ist ein kleines Forschungsschiff: links Labortisch mit Proben, Mikroskop und Probenkammer, rechts Rechnerplatz
  mit zwei Bildschirmen, Pult und Sitz. Davor stehen links und rechts Transportkisten wie in der Halle.

## [0.11.14] - 2026-12-25

- #501: Das Shuttle hat einen runden Bug und eine gebogene Frontscheibe aus einem Stück, die bis um die Ecken reicht. Die Gondeln sitzen
  höher und schließen unten mit dem Rumpf ab. Am Heck haben Rückwand, Klappe und Kennungsfeld gerundete Kanten und weiche Schatten; die
  verzerrten Streifen auf dem Dach und die dunklen Zacken im Lack sind weg.

## [0.11.13] - 2026-12-25

- #488: Der Tablet-Zugang startet mit OrbitDesk und steht in den Einstellungen: aus, nur ansehen, ansehen und bedienen, Gerät und neuer Schlüssel.
  „Aus“ sperrt sofort. Schalten geht nur am PC.

## [0.11.12] - 2026-12-25

- #475: Orbi bedient OrbitDesk. Ansichten öffnen sich auf dem Gerät, das gefragt hat; Automatik, Schwelle, Programmwechsel, nächste Aufgabe,
  Pull Requests, Reihenfolgen und die Grenze für gleichzeitige Projekte stellt Orbi nach „Ja“. Feste Sätze brauchen kein Sprachmodell.

## [0.11.11] - 2026-12-25

- #492: Neues Heck am großen Shuttle: beleuchteter Laderaum, Klappe mit Scharnieren als Rampe, Leuchten in Schächten statt aufgesetzter
  Rechtecke. Der Rumpf endet über den Gondeln, je zwei Träger verbinden sie. Die Klappe öffnet nach dem Andocken und schließt vor dem Abflug;
  ein Start beginnt dadurch 1,3 Sekunden später.

## [0.11.10] - 2026-12-25

- #494: Ein Klick oder Tipp auf ein Shuttle markiert es nur und zeigt die kleine Karte, erst der zweite öffnet das große Fenster. Ein Knopf am
  Pult blendet die Textkästen im Orbit aus. Die Triebwerksstrahlen zeigen die Farbe des arbeitenden Programms kräftiger.

## [0.11.9] - 2026-12-25

- #493: Die Hermes-Kosten lassen sich nach 15 Zeiträumen ansehen, von der letzten Stunde bis gesamt. Ein Knopf an der Karte schaltet Betrag und
  Tokens weiter, die Wahl gilt auch in der Liste und bleibt gespeichert. Beträge stehen in Euro zum Tageskurs der Europäischen Zentralbank.
  Die Liste zeigt alle Chats statt höchstens 500, auch solche ohne protokollierten Aufruf, und nennt den Beginn der Erfassung.

## [0.11.8] - 2026-12-25

- #491: Große Shuttles stehen und fliegen im Raum des Hangarbilds: gleicher Fluchtpunkt wie die Schienen, parallel zur Landebahn, nach vorn
  schmaler. Landung, Abflug, Andocken von hinten und Start gehen geradeaus entlang der Nase statt seitlich zu driften. Vor dem Merge
  wartet das Shuttle dicht über der Landeposition; erst wenn GitHub den Merge meldet, setzt es auf und fliegt nach hinten weg.

## [0.11.7] - 2026-12-25

- #481: OrbitDesk auf einem Tablet oder Handy ansehen (`masterwechsel tablet start|schluessel|sperren`). Ein eigener Dienst lässt nur
  das eingetragene Gerät aus dem privaten Tailscale-Netz zu, nur mit eigenem Schlüssel und zunächst nur zum Lesen. Mit `--steuern` gehen dort auch Orbi, Chats, Steuerung und Aufgaben.
  Die Hermes-Kosten je Chat sind auch dort lesbar; den Zeitraum wechselt jetzt ein Knopfdruck (Heute, 7 Tage, Dieser Monat, Gesamt).
  Die Konsole braucht weniger Platz: eine Kopfzeile je Spalte, „ohne Projekt“ nur wenn es welche gibt, Schnellfragen in einer Zeile zum Wischen.
  Die Karte einer Aufgabe zeigt auch, wie es funktioniert, und die Testkriterien; die ganze Beschreibung ist auch am Tablet lesbar.
- #476: Das Pult reicht höchstens bis unter die Kontingentkarten, auch vergrößert. Auf dem Tablet und in niedrigen Fenstern
  sind die Karten ein flacher Streifen auf dem Hangarrahmen, ein Tippen zeigt Reset und Hinweise. Griff und Spaltentrenner lassen sich mit dem Finger ziehen.

- #323: Ein ruhender Claude-Chat wird auch nach einem Verzeichniswechsel
  wieder geweckt. `claude_hook.py` meldet den Weckpfad bei `CwdChanged`
  neu an. Dafür muss `CwdChanged` in den Claude-Einstellungen
  eingetragen sein (siehe README).
- #440: Vor dem Commit laufen nur noch die zur Änderung passenden Tests und ein kurzer Grundtest
  (`scripts/testbereiche.py --passend`). Die volle Suite prüft GitHub vor jedem Merge.

## [0.11.0] - 2026-12-24

- #212: Das Python-Modul heißt `orbitdesk` statt `master_schalter`. Startdateien, Hook, Paketbau und Tests sind umgestellt. Der alte Modulname
  leitet weiter, damit eingetragene Hooks, installierte Befehle und andere Projekte weiterlaufen. Umgebungsvariablen heißen `ORBITDESK_…`,
  die alten `MASTER_SCHALTER_…` wirken weiter. Nach einem Pull startet auch das Taskleisten-Symbol neu, nicht nur der Webserver.
  `neustart.ps1` rief eine Datei auf, die es nicht mehr gibt, und startet jetzt `orbitdesk.ps1`. Der Datenordner bleibt `~/.master-schalter`:
  Andere Projekte schreiben noch dort hinein, eine Kopie ergäbe zwei verschiedene Stände.

## [0.10.112] - 2026-12-24

- #269: Orbi-Verlauf für das Handy. Neues Werkzeug `orbitdesk_orbi_verlauf` (MCP über HTTP mit Token) liefert denselben Verlauf wie am PC,
  Nachricht für Nachricht mit Kennung, Rolle, Zeit und Fortsetzungsmarke. Statusantworten, vorgelesene Chats und sensible Themen gehen ohne
  Text hinaus. `orbitdesk_orbi` und `orbitdesk_auftrag_starten` nehmen eine `anfrage_id` an: Eine Wiederholung nach einem Verbindungsabbruch
  wirkt nur einmal. Auch die direkte Antwort von `orbitdesk_orbi` enthält keine vorgelesenen Chats und keine Fehlergründe mehr. `orbitdesk_board` antwortet im Webserver sofort aus dem vorgehaltenen Stand und nennt Abrufzeit und Gelandetes. Der Verlauf bleibt im Arbeitsspeicher.

## [0.10.111] - 2026-12-24

- #279: Übergabe bei Limit mit Zusammenhang. Konnte das alte Programm keine Notiz mehr schreiben, ergänzt OrbitDesk sie selbst mit Aufgabe,
  Plan, Branch, Stand der Dateien, Pull Request und Ziel. Dafür müssen ein frisch gemessenes Limit, ein eindeutiger Chat und fünf Minuten
  Ruhe belegt sein. Der übrige Text der Notiz bleibt stehen. „In X fortführen“ gibt denselben Zusammenhang mit.
  Neuer Schalter „Letzte Wünsche aus dem Chat mitgeben“, Vorgabe aus: Ein Filter hält bei Persönlichem, Schlüsseln oder Pfaden den ganzen
  Chatteil zurück. Hermes und sensible Projekte sind immer ausgenommen. Am Shuttle gibt es „Weiter, sobald frei“, und die Stufen
  vorbereitet, eingereiht, zugestellt, angenommen und arbeitet stehen dabei. Der Antigravity-Startauftrag nennt nicht mehr pauschal Codex als Quelle.

## [0.10.110] - 2026-12-24

- #432: Neuer Schalter je Projekt „Pull Requests zu Ende bringen“, Vorgabe nein. Ist er an, weckt OrbitDesk den verbundenen Chat,
  sobald die Prüfung grün oder rot ist oder main fehlt. Je Pull Request, Commit und Zustand geht genau eine Nachricht hinaus, auch nach
  einem Neustart. Zusammenführen macht der Chat, gebunden an den geprüften Commit. Im Limit wartet OrbitDesk. Meldet sich der Chat eine
  halbe Stunde nicht, steht das an der Karte und Orbi sagt es. Entwurf, Konflikt, fehlende Freigabe und sensible Projekte wecken nie.
  Automatische Updates werden einmal als Aufgabe ihres Projekts angelegt. Orbi meldet Pull Requests je Zustand nur noch einmal.

## [0.10.109] - 2026-12-24

- #443: Neue Form des Shuttles (Entwurf A). Die Gondeln sitzen tief und dicht am Rumpf, der Einstieg ist hinten, die Seitentür ist weg.
  Dazu geteilte Frontscheibe, Rumpfplatten mit Fugen und Nieten, Positionslichter, Schubringe, Einsatzspuren und Spiegelungen der
  Halle im Lack. Großes und kleines Modell entstehen aus denselben Formen.

## [0.10.108] - 2026-12-24

- #449: Orbi gibt Nachrichten bis 2000 Zeichen an Chats weiter (vorher 500). Die Vorschau nennt bei gekürztem Text die volle Länge.
  Ist eine Nachricht trotzdem zu lang, nennt Orbi Länge und Grenze und schlägt Issue-Nummer plus kurzen Auftrag vor.

## [0.10.107] - 2026-12-24

- #443 (Teil 1): Triebwerke und Lichter des Shuttles leuchten in der Farbe des Programms, das gerade daran arbeitet, im Orbit, beim
  Start und im Hangar. Wartet ein Shuttle, treibt es oder ist das Programm im Limit, bleibt es dunkel.

## [0.10.106] - 2026-12-24

- #439: „Geh die Issues von OrbitDesk mit mir durch“: Orbi liest vor, zeigt es auf dem Bildschirm und fragt „Passt das so?“.
  Titel, Text und Reihenfolge ändert man per Diktat, gespeichert wird erst nach „Ja“. „Was macht der Chat von …?“ fasst den
  Stand und die letzten Sätze zusammen, ohne den Agenten zu stören.

## [0.10.105] - 2026-12-24

- #428: „Alle wartenden Shuttles fortsetzen“ oder „ShotReader in Claude fortführen“, gesprochen, getippt oder am Shuttle geklickt.
  Orbi zeigt erst eine Vorschau mit Ziel, Kontingent und Gründen und startet nach einem „Ja“. Vor jedem Start wird neu geprüft,
  doppelt startet nichts. Fehlt ein Chat, legt Orbi ihn nach derselben Bestätigung an.

## [0.10.104] - 2026-12-24

- #466: Schild und Flugbild beim Landen stimmen überein. Wer den Branch erst aktualisieren muss, wartet draußen. „Im Hangar“
  steht erst da, wenn das Shuttle groß und sichtbar drinnen über dem Platz schwebt.

## [0.10.103] - 2026-12-24

- #430: Orbi beantwortet „Was machen alle gerade?“, „Was macht der Chat von Projekt X?“, Fragen zur Landereihe, zu gemergten
  Pull Requests und zu den Hermes-Kosten direkt aus der Leitwarte. Die Quellen lassen sich aufklappen. „Was hatte ich vorhin
  gesagt?“ geht jetzt auch, und das Gespräch bleibt nach dem Neuladen der Seite stehen.

## [0.10.102] - 2026-12-24

- #429: Klick auf die Karte „Hermes · API-Kosten“ öffnet die Chats. Jeder Chat zeigt seinen Anteil als Balken und lässt sich
  aufklappen: je Modell Eingabe, Zwischenspeicher, Ausgabe, Aufrufe und geschätzte Kosten. Fehlendes heißt „unbekannt“.

## [0.10.101] - 2026-12-24

- #427: In der Landereihe stehen nur noch Pull Requests, die wirklich landen dürfen. Entwürfe, Konflikte, fehlende
  Freigaben und Prüfungen stehen darunter, jeweils mit dem nächsten Schritt. Orbi kennt dieselben Angaben.

## [0.10.100] - 2026-12-24

- #425: Nachrichten an einen Claude-Chat zeigen, ob sie eingereiht, abgeholt oder nachweislich begonnen sind. Nach 60
  Sekunden ohne Abholung steht „Wartet auf Weckung“ mit dem Grund da. Zwei gleichzeitige Hooks geben einen Auftrag nur
  noch einmal aus, und Umlaute kommen beim Weckruf richtig an.

## [0.10.99] - 2026-12-24

- #438: Projektansicht mit sortierbarem „Was noch kommt“, getrennten Stufen für Pull Requests und eigener Spalte
  „Abgeschlossen“. Behoben: Ein gezogenes Projekt sprang zurück, wenn es über den Aufgaben eines anderen losgelassen
  wurde, und Projekte ohne wartende Aufgabe verloren beim Sortieren ihren Platz.

## [0.10.98] - 2026-12-24

- #437: Karten und Shuttles zeigen die Beschreibung von Issue oder Pull Request, Titel und Text lassen sich dort ändern.
  Gespeichert wird nur auf Klick und nie über eine fremde Änderung hinweg.

## [0.10.97] - 2026-12-24

- #434: Knopf „↻ Stand …“ am Pult liest GitHub und den lokalen Stand auf einen Klick neu. Er ändert nichts.
- #434: „Projektstand veraltet“ erschien, weil jeder Abruf den Stand des vorigen bekam. Die Seite holt das Ergebnis jetzt ab.

## [0.10.96] - 2026-12-24

- #426: „Angekommen“ lässt sich ganz einklappen, die Breite bleibt gemerkt. Zwei Reiter trennen „Noch aufzuräumen“ und „Erledigt“.
- #426: Pultknöpfe als Windows-Symbole, × an Hinweiszeilen, Limit-Hinweis in Alltagssprache mit Projektnamen und Grund.
- #426: „Selbst wählen“ schließt ein offenes Projektfenster, das die Einstellungen verdeckte, und springt zu den Projekten.

## [0.10.95] - 2026-12-24

- #435: Hinter dem Betrachter liegt ein unsichtbarer Parkplatz. Das nächste Shuttle schwebt von links hinten an uns vorbei auf
  den Startplatz. Nach dem Entladen fliegt es an uns vorbei nach hinten rechts. Das Anheben am Ende entfällt.
- #435: Werden zwei Aufgaben gleichzeitig gemergt, landen sie nacheinander.

## [0.10.94] - 2026-12-24

- #431: Der Flug zeigt die Schritte auf GitHub. Pull Request: Das Shuttle fragt „Darf ich landen?“ und wartet vor dem Schild.
  Prüfung bestanden: Es fliegt durch das Schild und schwebt über dem Platz. Merge: Es setzt auf und wird entladen.
- #431: Wird nach dem Nachziehen von main noch einmal geprüft, bleibt es im Hangar, und die Plakette sagt es. Vor dem Schild
  hat jedes wartende Shuttle seinen eigenen Platz. Es wird weiterhin nichts von allein gemergt.

## [0.10.93] - 2026-12-24

- #451: Fährt man über ein Shuttle, stehen dort die letzten drei Commits mit Uhrzeit und wie viele Dateien seitdem geändert
  sind. Tätigkeit und Programm stehen nur noch auf der Plakette.
- #451: Ein Klick auf das Shuttle zeigt alle Commits der Aufgabe, aufklappbar mit ihren Dateien. Gelesen wird auf dem PC,
  ohne GitHub. Sensible Projekte bleiben ausgenommen.

## [0.10.92] - 2026-12-24

- #436: Der Projekt-Chat zeigt auch Nachrichten, die du Claude Code schreibst, während es arbeitet. Claude speichert sie an
  anderer Stelle als normale Nachrichten, deshalb fehlten sie. Automatische Meldungen bleiben ausgeblendet.
- #436: Gedanken des Agenten erscheinen eingeklappt (Claude Code, bei Codex die Zusammenfassung).
- #436: Arbeitet der Chat, lädt die Ansicht alle 1,5 statt 4 Sekunden nach. Aufgeklapptes und die gelesene Stelle bleiben.

## [0.10.91] - 2026-12-24

- #444: OrbitDesk erkennt selbst, welcher Claude- oder Codex-Chat in einem Arbeitsordner (`wt-<projekt>`) schreibt, und zeigt
  ihn am Shuttle. Lesen oder Erwähnen eines Ordners zählt nicht. Bisher erschienen nur Chats, die von Hand verbunden waren.
- #444: Ein erkannter Chat ist zuerst nur Anzeige. „Diesen Chat verbinden …“ in der Karte des Shuttles verbindet ihn nach
  Rückfrage mit dem Projekt; erst dann sind Schreiben und automatischer Wechsel möglich.
- #444: Plakette kürzer: „12 Dateien geändert · 3 Commits“, die Tätigkeit mit Alter („vor 2 Min.“), bei liegen gebliebener
  Arbeit seit wann. „Noch kein Pull Request“ entfällt. Ein alter Stand bleibt mit seiner Zeit stehen.
- #444: Karten und Landereihe nennen die Nummer der Aufgabe statt der des Pull Requests.
- #444: Eine langsame Antwort von GitHub hält Dateien, Commits und Chats nicht mehr auf. Die Listen werden im Hintergrund
  erneuert, bis zu 3 Minuten gilt so lange der letzte Stand.

## [0.10.90] - 2026-12-24

- #423: Wartende Shuttles halten ihren Platz. Bei roter Prüfung pendelten sie bisher ständig hin und her. Von allein geht es
  nur noch vorwärts, zurück nur auf einen Klick.
- #423: Nach links fliegt ein Shuttle eine waagerechte Kehre: Halbkreis in die Tiefe, unten zurück, Halbkreis nach vorn. Das
  Dach bleibt oben, die Nase folgt der Kurve, am Ziel dreht sich nichts nach. „Runde drehen“ ist jetzt ein solcher Kreis.
- #423: Ein Klick in die Flugfläche bewegt nur noch das ausgewählte Shuttle. Beim Ziehen fliegt es nach dem Loslassen los.
- #423: Der Fensterrahmen ist eine Grenze. Fliegt ein Shuttle an den Rand, verschwindet es hinter der Wand. Bisher wurde das
  3D-Bild nicht am Rahmen abgeschnitten und lag davor.

## [0.10.89] - 2026-12-24

- #424: Pro Projekt fliegt höchstens ein Shuttle. Bisher flog jeder offene Pull Request, auch wochenalte mit Konflikt und
  automatische Updates, und sah aus wie laufende Arbeit. Ohne Arbeitsordner auf dem PC fliegt einer jetzt nur, wenn er in den
  letzten 12 Stunden geändert wurde und weder Entwurf noch Konflikt ist. Alle übrigen stehen in „In Arbeit“ unter „Wartende
  Pull Requests“ mit Grund und Link.

## [0.10.88] - 2026-12-23

- #421: In den Einstellungen gibt es die Seite „Verlauf“: erledigte Aufgaben, geschlossene Pull Requests, alle Branches und was
  wann aufgeräumt wurde. Das zeigte bis v0.10.82 das GitHub-Fenster und fehlte seitdem. Der vorhandene Aufräumverlauf läuft
  weiter und merkt sich jetzt 500 statt 100 Einträge.

## [0.10.87] - 2026-12-23

- #419: Orbis Stände-Bericht nennt den Verbrauch je Anbieter wieder; bisher standen dort nur Striche. Wählt Orbi ein Programm
  aus, heißt es jetzt „Claude frei (52 % verbraucht)“ statt „Claude frei 52 %“.

## [0.10.86] - 2026-12-23

- #417: „Synchronisiere die Stände“ nennt jetzt wirklich, wer für welches Projekt zuständig ist und wie viele neue Chats es
  gibt. Bisher stand dort immer „keine“ und „0 neu“. Sensible Projekte werden in dieser Zeile nur gezählt.
- Ein neuer Test findet Aufrufe eigener Funktionen, die es nicht gibt, im ganzen Paket.

## [0.10.85] - 2026-12-23

- #409: Alle Tests laufen auch unter Linux und sind dort in der CI Pflicht. Tests für Taskleiste, eigene Konsolenfenster und den
  Ordner der Codex-App überspringen sich dort. Am Programm selbst ändert sich nichts.

## [0.10.84] - 2026-12-23

- #412: Das Programm-Paket `orbitdesk.exe` startet OrbitDesk wieder. Bisher lehnte es den eigenen Aufruf für den Webserver ab,
  die 3D-Datei, das Symbol und Orbis Texte fehlten, und das Symbol in der Taskleiste verschwand gleich wieder.
- Issue-Tafel und Arbeitsbäume beachten jetzt auch `MASTER_SCHALTER_REPO`. Das Paket braucht diese Angabe, weil es in keinem
  Repo liegt.
- Die CI baut das Paket bei jeder Änderung, startet es und prüft es von außen. Ein Release bekommt genau diese Datei.

## [0.10.83] - 2026-12-23

- #402: Die alten Fenster sind weg: Übersicht, Wechselfenster, GitHub-Tafel und das ungenutzte Rechtsklick-Menü samt Code.
  `masterwechsel fenster`, `master-schalter` und `orbitdesk.ps1` öffnen jetzt das Hauptfenster.
- Neu in den Einstellungen: Warnungen stehen oben, etwa wenn ein sensibles Projekt nicht auf Hermes steht (nur die Anzahl).
- Sensible Projekte löscht nur noch der Befehl `masterwechsel thema-loeschen THEMA --ja`, nicht mehr Orbi.
- #129: Die Tests öffnen keine Tk-Fenster mehr. Deren Reste hielten unter Last einzelne Serverfäden je etwa eine Sekunde an
  und ließen Tests mit Zeitgrenze zufällig scheitern. `scripts/testbereiche.py --alle` lässt die vier Testbereiche
  gleichzeitig laufen (gut 9 statt 14 Minuten).

## [0.10.82] - 2026-12-23

- #402, erster Teil: Was es bisher nur in den alten Fenstern gab, steht jetzt im Hauptfenster unter dem Zahnrad: Übergabe
  von Hand mit altem und neuem Chat, laufende Übergaben weiterführen oder abbrechen, Projektziel bearbeiten, Projekt aus einem
  Chat anlegen, Projekt löschen, Orbis Stimme und Hinweise. Geändert wird erst nach „Ja“, nur Stimme und Hinweise sofort.
- Stellt ein Agent dir eine Frage, erscheint unter dem Zahnrad ein Knopf mit der Anzahl. Dort antwortest du mit Ja, Nein,
  Anders oder Später.
- „Hinweise: aus“ und „anzeigen und vorlesen“ wirken jetzt auch im Hauptfenster. Während eines Anrufs wird nichts vorgelesen.
- Chattitel und Zieltexte dieser Seiten gibt der Server nur an den PC selbst. Sensible Projekte fehlen darin; ihre Ziele
  lassen sich weiter mit `masterwechsel goal-setzen` ändern.

## [0.10.81] - 2026-12-23

- #346: OrbitDesk Web läuft auch unter Linux. Claude Code, Codex und Antigravity werden dort im Suchpfad gefunden; unter
  Windows bleibt die Erkennung unverändert. Taskleisten-Symbol, Fensterkacheln und Orbis Mikrofon bleiben Windows vorbehalten.
- Die CI startet den Webserver bei jeder Änderung unter Linux und prüft von außen Seite, Anmeldesperre, Thema, Ziel und ein
  echt installiertes Codex (`scripts/web_probe.py`). Die übrigen Tests laufen dort mit, zählen aber noch nicht als Hürde.

## [0.10.80] - 2026-12-23

- #368: Ein Klick in die freie Flugfläche setzt das Shuttle genau dorthin, auch höher, tiefer und bis an die Seiten.
  Die ganze Flugbahn verschiebt sich parallel mit. Der Platz bleibt auch nach dem Neuladen und Neustart erhalten.
- Kein Shuttle dreht mehr von allein eine Runde. In der Karte eines Shuttles gibt es dafür „↻ Runde drehen“.
- Schilder weichen den Shuttles aus und stehen darunter, wenn oben kein Platz ist.

## [0.10.79] - 2026-12-23

- #392: Orbi legt aus einer erzählten Idee eine GitHub-Aufgabe an, zum Beispiel „mir ist zu OrbitDesk etwas eingefallen“.
  Orbi liest Projekt, Titel und Beschreibung vollständig vor und legt erst nach „ja“ an. Fehlt das Projekt, fragt Orbi.
- Vor dem Vorlesen und vor dem Anlegen läuft dieselbe Prüfung auf persönliche Daten wie vor jedem Commit. Bei einem Fund,
  bei einem sensiblen Projekt oder wenn die Prüfung nicht läuft, wird nichts angelegt.
- Die Aufgabe bekommt das Projekt-Label, die nächste freie Version im Titel und eine Kurzfassung. Gleichnamige offene
  Aufgaben werden nicht doppelt angelegt.

## [0.10.78] - 2026-12-23

- #200, zweiter Teil: Je Projekt lässt sich einschalten, dass nach einer fertigen Aufgabe die nächste startet. Vorgabe ist
  aus. Nach dem Merge bekommt der verbundene Chat die oberste wartende Aufgabe, jeder Pull Request löst das höchstens
  einmal aus. Es braucht eine frische Messung, einen eindeutigen freien Chat und Platz unter „Projekte gleichzeitig“.
- Der Projektname zeigt, ob das Projekt von allein weitermacht und worauf es gerade wartet. Ein Start von Hand bleibt
  möglich, solange noch nichts verschickt ist. Sensible Projekte starten nie von allein.
- Je Projekt ist einstellbar, in welcher Reihenfolge die Programme bei Limit einspringen.

## [0.10.77] - 2026-12-23

- #200, erster Teil: Projekte und Aufgaben in „Was noch kommt“ lassen sich mit der Maus ziehen. Eine Aufgabe bleibt dabei
  in ihrem Projekt. Projekte gehen auch mit Alt + Pfeiltaste, Aufgaben weiter mit den Pfeilknöpfen.
- Ein Klick auf den Projektnamen klappt das Projekt ein oder auf. Reihenfolge und Einklappen bleiben gespeichert
  (`projekt_folge.py`, lokal neben der Reihenfolge der Aufgaben).
- Neue Einstellung „Projekte gleichzeitig“ (1 bis 5, Vorgabe 3): Arbeiten schon so viele Projekte, startet kein weiteres,
  und die Karte nennt den Grund. Laufende Arbeit wird nie angehalten.
- Über der Liste steht, wie viele Projekte warten, wie viele Shuttles fliegen und wie viele Projekte gerade arbeiten.

## [0.10.75] - 2026-12-23

- #393: Das Zahnrad oben rechts öffnet alle Einstellungen in normalen Worten. „⚙ Steuerung“, „Lage“ und „Kaskaden-Rückweg“
  entfallen in der Anzeige.
- Je Projekt steht eine Zeile: wer zuständig ist und was bei Limit passiert. Umstellen geht dort und direkt in der
  Projektansicht.
- Das Rechtsklick-Menü des Taskleistensymbols entfällt, der Linksklick öffnet OrbitDesk. Anmelden bei Claude, Modelle
  abgleichen, Standard-Programm, Arbeitsweise und Beenden sind in die Einstellungen umgezogen. Das Fenster gibt sie über
  `leiste_auftrag.py` an das Symbol; antwortet es nicht, steht das da.
- „Argon“ ist aus Modellauswahl und Vorlagen entfernt; gespeicherte alte Einträge werden als „Gemini“ gelesen.
- Projektansicht: Der Hintergrund scheint nicht mehr durch den Text. Die Programmwahl bei Orbi ist breiter.

## [0.10.74] - 2026-12-23

- #391: Orbi antwortet wahlweise mit Claude (Opus 5.6), Codex (GPT 6.3 Astra, Denkstufe hoch), Antigravity (Gemini) oder
  Hermes (DeepSeek V4.1 Flash). Die Automatik nimmt das erste freie in dieser Reihenfolge und wechselt weiter, wenn eines
  nicht antwortet. Ein fest gewähltes Programm wird nie still ersetzt; Orbi nennt den Grund.
- Claude, Codex und Antigravity laufen über die Abo-Anmeldung, nicht mehr über API-Schlüssel. Sie starten beim Abheben
  und bleiben während des Gesprächs offen (`orbi_harness.py`), ohne Werkzeuge oder nur lesend.
- Behoben: Die feste Wahl „Codex“ oder „Antigravity“ wirkte bei Fragen nicht, Orbi nahm still OpenRouter.
- Orbi erzählt den Stand einer Aufgabe: Ziel, Plan, was gerade läuft, Wartegrund und was danach kommt
  (`orbi_aufgabe.py`). Was nicht belegt ist, nennt Orbi so. Ohne Modell antwortet die Leitwarte selbst.
- Unter jeder Antwort steht, welches Programm und Modell geantwortet hat.
- `sounddevice` wird erst bei Anruf oder Sprachausgabe geladen, nicht mehr beim Serverstart.

## [0.10.73] - 2026-12-23

- #370: Der Start ist ein durchgehender Kurvenflug vom Dock in den Orbit. Ort, Größe und Lage enden genau beim kleinen
  Shuttle; es gibt keinen Moment mehr mit zwei Shuttles oder einem Sprung.
- Runde, flachere Gondeln mit gerader Achse und schmaler Leuchtlinie, bei großen und kleinen Shuttles gleich.
- Das nächste Shuttle schwebt von links hinten ans Dock. Ein weiterer Start wartet, bis es angedockt hat.
- Ohne WebGL bleibt die gezeichnete Ersatzansicht mit Überblendung.

## [0.10.72] - 2026-12-23

- #345, behoben: Ein offener Pull Request hielt die Leitwarte dauerhaft auf höchster Bildrate, auch wenn sein Shuttle nur
  auf CI oder Merge wartete. Viele Bilder gibt es jetzt nur noch bei Start, Flug, Landung, Mausbewegung und Anruf.
- Neuer Sparmodus in der Steuerung. „automatisch“ (Standard): 20 Bilder je Sekunde in Ruhe, 10 solange ein anderes Programm
  vorn ist, 4 bei ausgeschalteter Bewegung. „an“: immer sparsam, geringere Auflösung, keine Unschärfe hinter dem Pult;
  die Kantenglättung entfällt nach dem Neuladen. „aus“: 30 Bilder wie bisher.
- Gemessen mit erfundenen Daten, integrierter Grafik und ausgelastetem PC: 1,8 Kerne vorher, 1,0 im Vordergrund, 0,8 im
  Hintergrund und mit „an“.
- „Bewegung der Shuttles“ (aus, langsam, normal) ist wieder wählbar, jetzt in der Steuerung. Seit 0.10.7 fehlte die Auswahl.

## [0.10.71] - 2026-12-23

- #395: Ein Klick auf eine Aufgabe, ein Shuttle oder einen Pull Request zeigt zuerst den Überblick: worum es geht, was
  es bringt, den Plan mit Haken, was gerade passiert und was danach kommt. In den Listen steht unter jeder Überschrift
  ein Satz dazu. Fehlt die Kurzfassung, steht das da.
- Wartende Aufgaben lassen sich direkt in der Karte vor- und zurückstellen. Ohne eigene Sortierung gilt die geplante
  Version im Titel statt der Aufgabennummer; das gilt auch für den Folgestart.
- Die Karte bleibt im Fenster und lässt sich scrollen. Bisher lagen Knöpfe unter dem Fensterrand.

## [0.10.70] - 2026-12-22

- #369: Alles Angefangene fliegt: Branch mit offenem Issue, geänderte Dateien, eigene Commits oder offener Pull Request,
  auch ohne Issue-Nummer oder ohne Arbeitsordner auf diesem PC. Leere und schon gemergte Branches fliegen nicht.
- Arbeitet niemand daran, steht am Shuttle „treibt“ mit Grund (zuletzt welcher Chat, oder im Limit) und was noch fehlt.
  „Belegt“, „Git-Stand unbekannt“ und der doppelte Programmname entfallen.
- Eine Aufgabe steht genau einmal da: links „Was noch kommt“, Angefangenes unter „In Arbeit“ (früher „Orbit-Listen“).
- Antwortet Git unter Last nicht rechtzeitig, gilt der letzte Stand mit Uhrzeit. Plaketten verdecken sich nicht mehr.

## [0.10.69] - 2026-12-22

- #373: Antigravity zeigt jetzt echte Wochenlimits für Gemini und GPT/Claude, gelesen aus derselben Quelle wie die
  Limit-Anzeige in Antigravity. Das Fenster „Argon Woche“ gibt es nicht mehr. Fenster ohne Messwert zeigen keinen Balken.
- Behoben: Weil der frühere Wochenwert ausblieb, galt Antigravity der Automatik als unbekannt und wurde bei einem Limit
  nie gewählt.
- Codex wird jede Minute gemessen statt alle fünf. Antigravity wartet nicht mehr, wenn Claude gerade pausiert.
- Jede Karte zeigt das Alter der Messung und misst auf Klick alle Abos neu. Claude bleibt dabei außen vor, solange der
  Wert frisch ist oder der Server die letzte Abfrage gerade abgelehnt hat.

## [0.10.68] - 2026-12-22

- #372: Ist ein angemeldetes OrbitDesk-Fenster offen, kommt es beim Start nach vorn. Ein zweites entsteht nur noch, wenn
  das offene Fenster eine Anmeldung braucht.
- Eigenes Symbol (Planet mit Umlaufbahn) in neun Größen von 16 bis 256 Bildpunkten für Fenster, Taskleiste und
  Verknüpfung. Bisher hatte die Seite keins.

## [0.10.67] - 2026-12-22

- #378: Antwortet GitHub nicht, nennt die Landereihe die Uhrzeit des alten Stands statt „darf landen“. Pull Requests, die
  laut örtlichem `origin/main` schon enthalten sind, verlassen die Reihe und zeigen „GELANDET“.
- „darf landen“ sagt jetzt, wer zusammenführt: der zuständige Chat, nicht OrbitDesk. Orbi nennt den vordersten Pull
  Request mit diesem Stand, statt ihn als „zuletzt“ zu bezeichnen.

## [0.10.66] - 2026-12-22

- #387: Der Limit-Hinweis nennt, wie viele betroffene Themen wechseln und wie viele stehen bleiben. „Selbst wählen“
  gibt es jetzt auch bei eingeschalteter Automatik.
- Die Steuerung zeigt je Thema, ob es bei Limit wechselt, wohin, oder warum nicht: fester Master, Auto-Freigabe aus,
  kein zweiter Chat. Die Auskunft kommt aus derselben Prüfung wie der echte Wechsel und ändert nichts.
- Behoben: Limit-Frage, Laufband (Landungen, Wechsel) und Fehlerzeile waren seit v0.10.7 unsichtbar, weil sie in
  ausgeblendeten Bereichen lagen. Nach „Ja, Automatik an“ fragt der Hinweis nicht mehr 15 Sekunden lang weiter.

## [0.10.65] - 2026-12-22

- #375: Die Hermes-Karte zeigt die API-Kosten für heute, 7 Tage und den laufenden Monat, direkt aus dem Protokoll von
  Hermes. **Kosten je Chat** öffnet eine Liste mit Zeitraum und Sortierung.
- Die Beträge sind eine Schätzung: Tokens mal Preisliste. Aufrufe ohne bekannten Preis werden gezählt und genannt.
- Sensible Chats erscheinen nur als gemeinsame Summe. Ist die Chatliste nicht lesbar, gibt es keine Einzelzeilen.
- Ist die Preisliste älter als ein Tag, holt der Webserver sie selbst, ohne Schlüssel. Das Hermes-Gateway ist dafür
  nicht nötig.

## [0.10.64] - 2026-12-22

- #381: Der Webserver durchsucht nicht mehr fortlaufend alle Chatordner. Er führt ein Verzeichnis und liest nur
  geänderte Ordner neu ein. Eine Aktivitätsmessung brauchte hier vorher rund 0,8 s Rechenzeit, jetzt rund 0,15 s.
  Neue Protokolle erscheinen weiterhin sofort.

## [0.10.63] - 2026-12-22

- #382: Landungen gehen nicht mehr verloren. Ist der Arbeitsplatz schon frei, der Merge aber noch nicht gemeldet,
  wartet das Shuttle bis zu drei Minuten („Arbeitsplatz frei · Merge wird geprüft“) und landet dann.
- Verpasste Landungen der letzten 12 Stunden werden nacheinander nachgeholt, auch nach dem Neuladen. Als gezeigt zählt
  eine Landung erst, wenn sie im sichtbaren Fenster zu Ende lief. Beim allerersten Start gilt der Altbestand als gezeigt.
- Das Laufband kündigt jede Landung an. An der MERGED-Karte spielt „Landung ansehen“ sie erneut ab.
- Die Landung läuft in echter Zeit. Auf einem ausgelasteten Rechner wurde sie bisher stark verlangsamt.

## [0.10.62] - 2026-12-22

- #371: Unter dem mitlaufenden Chat steht ein Nachrichtenfeld. Enter sendet an genau den gezeigten Chat,
  Umschalt+Enter macht eine neue Zeile. Darunter steht, ob die Nachricht angekommen oder eingereiht ist.
- Hat der Chat inzwischen gewechselt, wird nichts gesendet. Unklare Zustellung wird so benannt und nicht wiederholt.
  Sensible Themen haben kein Feld.
- Das Terminal liegt eingeklappt hinter „Terminal öffnen“.
- Behoben: Seit 0.10.60 erschien an Orbis Nachrichten Datum und Uhrzeit statt nur der Uhrzeit, ohne Zeitangabe nichts.

## [0.10.61] - 2026-12-22

- #367: Issues lassen sich auch starten, wenn die Liste nicht ganz aktuell ist. An der Karte und vor der Bestätigung
  steht dann ein Hinweis. Gesperrt bleibt der Start bei belegtem oder nicht prüfbarem Arbeitsplatz.
- Der Auftrag beginnt mit einer Bestandsprüfung: Ist das Issue noch offen, was ist erledigt? Erledigtes wird mit Beleg
  zum Schließen vorgeschlagen, sonst folgt nur die Restarbeit; Weitergehendes wird ein neues Issue.
- Automatische Folgeaufträge verlangen weiter einen frischen Stand.

## [0.10.60] - 2026-12-22

- #360: Shuttle anklicken, dann „Kanban + Chat öffnen“: Unter dem Kanban läuft der registrierte Chat des Projekts mit,
  samt Harness, Zustand, Sitzungs-ID und Zeit. Neue Beiträge kommen alle 4 Sekunden dazu. Es wird nur gelesen.
- Die Detailansicht öffnet keine zweite Sitzung mehr mit `--resume`. Das macht nur noch der eigene Knopf
  „Chat fortsetzen (Terminal)“. Das Terminal klappt erst beim Start auf.
- Von Werkzeugen erscheint nur der Name, nie Eingabe oder Ausgabe. Sensible Themen liefern keinen Inhalt.
- Fremdprüfung des Lesers: Listen oder Objekte statt Text werden nicht mehr angezeigt.

## [0.10.59] - 2026-12-22

- #273: „Branches in Arbeit“ und „Pull Requests · CI-Pipeline“ stehen frei zwischen den Kontingentkarten,
  „Worktree-Start“ und „Merge · main“ neben dem Pult statt hinter dem Shuttle. Bleiben neben dem Pult weniger als
  96 px, entfallen die beiden unteren Texte. Flugbahnen und Bühnenmaße sind unverändert.
- Das Pult füllt seine Höhe auch mit wenigen Issues. Die Legende steht wieder am unteren Rand.
- Browserprobe mit gefüllten Karten bei 1006, 1262, 1600 und 1902 px Breite.

## [0.10.58] - 2026-12-22

- #357: Orbis Fragen bleiben nicht mehr bei „…“ stehen. Ursache: Die Hinweise lasen bei jeder Abfrage ganze
  Sitzungsdateien (bis 330 MB) ein und stapelten sich, der Webserver lastete einen Prozessorkern aus. Der letzte
  Chatstand kommt jetzt vom Dateiende (gemessen 14,9 s → 2,3 s Rechenzeit), Hinweise laufen nie doppelt.
- Dauert eine Antwort länger als zehn Sekunden, steht „Orbi arbeitet noch …“ da.
- Antwortet GitHub nicht rechtzeitig, zeigt die Leitwarte die zuletzt gelesenen offenen Issues und Pull Requests auch
  nach einem Neustart, bei Issues mit Uhrzeit. Starten geht daraus nicht. Ohne gesicherten Stand steht der Grund da
  statt „0 ohne Projekt“.
- Nicht startbare Issues tragen „OFFEN“ statt „GESPERRT“. Das alte Wort las sich, als wäre die Arbeit erledigt.

## [0.10.57] - 2026-12-22

- #352: „Minimieren“ verkleinert das Pult auf seine Überschriften und gibt den Hangar frei. Derselbe Knopf stellt die
  vorige Größe wieder her, angefangener Text bei Orbi bleibt erhalten. Der Zustand wird im Browser gemerkt.
- „Originalgröße“ setzt Höhe und Breite des Pults auf den Standard zurück.
- Der obere Griff zieht das Pult jetzt von oben: Es steht unten fest. Bisher blieb die Oberkante stehen, und das Pult
  schrumpfte unten weg oder ragte dort aus dem Fenster. Ganz nach unten gezogen minimiert es sich. Pfeiltasten ändern
  die Höhe um 40 px.
- Browserprobe mit Mauszug, Neuladen und Fenstern von 1006 × 860 bis 1920 × 1040 px.

## [0.10.56] - 2026-12-22

- #343: Die Plakette am Shuttle trennt Chat und GitHub in eigene Zeilen. „nicht bestätigt · CI grün · bereit“ entfällt.
- GitHub-Phase nur bei belegtem Zustand: „Wartet auf Merge“, „Branch aktualisieren“, „Konflikt lösen“, „Freigabe
  fehlt“, „Entwurf“ oder „Eingabe nötig“, sonst „Merge-Status offen“. „Freigabe fehlt“ stützt sich auf GitHubs
  `reviewDecision`, weil `BLOCKED` auch bei laufenden Checks gemeldet wird.
- Der letzte eindeutig zugeordnete Hauptchat steht mit Agent und Uhrzeit als „zuletzt …“ da, bei einem Chat aus einem
  anderen Thema mit dessen Namen. Er gilt nur für denselben Arbeitszweig und verleiht keine Steuerrechte.
- Ohne Farbe unterscheidbar: aktiv = voller Punkt und durchgezogener Rand, zuletzt = hohler Ring und gestrichelter
  Rand, keine Zuordnung = „ohne Chat“.
- Browserprobe mit fünf Schiffen, darunter grüne CI mit veraltetem Branch, laufende Checks sowie Chat- und Issue-Wechsel.

## [0.10.55] - 2026-12-22

- #342: Shuttles halten im Schweben ihre Lage. Das Auf und Ab zählt nicht mehr als Flugrichtung, deshalb kippt oder
  klappt die Nase im Stillstand nicht mehr um. Drehungen sind weich und in ihrer Geschwindigkeit begrenzt.
- Klick links vom Schiff in die freie Flugfläche: Es fliegt über einen unteren Bogen dorthin, unter den anderen
  Bahnen und über dem Horizont. Eine gestrichelte Linie zeigt den Weg und verschwindet nach der Ankunft. Anfahren und
  Abbremsen sind weich, auch bei einem erneuten Klick während des Flugs.
- Der angeklickte Platz bleibt erhalten. Bisher trieb das Schiff nach spätestens 30 Sekunden zurück, weil das
  Neuladen des Boards den Platz neu berechnete. Öffnet sich ein Pull Request, übernimmt wie bisher der Anflug.
- „Bewegung reduzieren“: Das Schiff steht sofort am Ziel, ohne Flug.
- Browserprobe mit drei Schiffen: Nur das gewählte bewegt sich, der Platz hält über 45 Sekunden. Die Bildrate
  im Flug ist nur über den Codetest abgesichert, nicht im Browser gemessen.

## [0.10.54] - 2026-12-22

- #348: Griffe am linken und rechten Rand ziehen das ganze Pult breiter oder schmaler. Es bleibt mittig, die Spalten
  behalten ihr Verhältnis. Die Breite wird im Browser gemerkt, Doppelklick stellt den Standard her, Pfeiltasten ändern
  sie um 40 px. Grenzen: mindestens 640 px (sofern das Fenster Platz bietet), höchstens Fensterbreite.
- Der Größengriff in der Spalte „Angekommen · Gemergt“ entfällt: Er verkleinerte nur die Spalte und ließ im Pult eine
  leere Fläche. Die Trennlinien zwischen den Spalten bleiben.
- Browserprobe mit Mauszug an beiden Rändern, Neuladen und Fensterbreiten 1006, 1348, 1600 und 1920 px. Dabei behoben:
  Eine gemerkte Breite über der Fensterbreite ragte aus dem Bild.

## [0.10.53] - 2026-12-22

- #344: „⚙ Steuerung“ und „Orbit-Listen“ sitzen fest in der Mitte der Orbi-Kopfzeile (Raster
  `1fr auto 1fr`), unabhängig von der Länge der Statusmeldung; ist die Orbi-Spalte schmaler als 330 px,
  rücken sie in eine eigene mittige Zeile unter Titel und Status. Wellenform, Anruf und Modellwahl bleiben frei.
- „Orbit-Listen“ öffnet ein großes Fenster über dem Pult: am unteren Pultrand verankert, wächst bis knapp unter
  die Kontingentleisten. Worktrees und Pull Requests mit CI je in einer breiten, getrennt scrollbaren Spalte;
  die Trennlinie lässt sich ziehen oder per Pfeiltasten verschieben (20–80 %, gemerkt, Doppelklick = Mitte).
  Unter 720 px Fensterbreite wechseln Reiter zwischen beiden Listen. Größe ziehen, Maximieren, Schließen und
  erneutes Öffnen; der Fokus kehrt zum Auslöser zurück. Escape schließt nur die oberste Ebene (Projekt-Fokus,
  dann Detailkarte, dann das Fenster). Zähler, Aktualisierung und Detailkarte bleiben unverändert.
- Die Spalte „Angekommen · Gemergt“ hat nur noch ihren eigenen Schalter „Gemergte aus-/einblenden“.
- Browsermessung mit 3 Worktrees, 11 PRs und langen Zweignamen bei 1006, 1162, 1348 und 1920 px: alle Kriterien
  erfüllt. Dabei behoben: Titel „Orbi“ wurde bei 1006 px auf 0 px gedrückt; maximiert reichte das Fenster bei
  1920 px in die Kontingentleisten.

## [0.10.52] - 2026-12-22

- #341: Bei einem Nachtrag zeigt der Dialog den letzten belegten Stand mit Uhrzeit.
  Orbi prüft bei geöffnetem Dialog alle vier Sekunden lokal die Antwort des Zielchats.
  Nur eine eigene erste Antwortzeile mit passender Kennung bestätigt den Nachtrag.
  Eine spätere Umsetzungsmeldung ist eine Aussage des Chats, kein Test- oder Mergebeleg.
  Davor darf genau die gespiegelte Herkunftszeile stehen, um die der Versandkopf bittet
  (Browserprobe: sonst blieb ein regelkonform antwortender Zielchat dauerhaft unbestätigt).
  Bei fehlender Kennung bleibt die Rückmeldung offen. Die Detailkarte bietet im selben
  Browser-Tab den letzten Nachweis je Ziel erneut an. Der Server hält bis zu 64 Belege
  für höchstens eine Stunde im Speicher, bis zum Neustart oder Bindungswechsel.
  Kein erneuter Versand und keine Modellabfragen durch die Statusanzeige.
  Der Knopf „Letzter Nachtrag“ liest den Beleg erst beim Klick (Browserprobe: eine vor dem Versand
  gezeichnete Detailkarte zeigte sonst den alten Beleg und überschrieb den neuen); im
  Wiederaufruf ist die Eingabezeile samt Beschriftung ausgeblendet.

## [0.10.51] - 2026-12-21

- #339: Am PC lässt sich in der Detailkarte eines belegten Issues ohne eindeutiges
  Signal ein laufender, registrierter Chat mit freiem Projekttisch für die Anzeige
  auswählen. „Chat anzeigen“ verknüpft nur die Anzeige, ohne Nachrichten oder
  Terminalrechte. „Zuordnung lösen“ entfernt die Anzeige. Eine Zuordnung endet
  bei fehlendem Signal, Wechsel, Neustart oder nach spätestens einer Stunde.
  Der gewählte Chat verschwindet währenddessen aus der Liste freier Chats.

## [0.10.50] - 2026-12-21

- #331: Große Codex-Kontextverdichtungen verdecken Start und Ende eines Laufs nicht mehr.
  Die Leitwarte zeigt registrierte Chats bei freiem Projekttisch im Orbi-Bereich. Ein beendeter
  Lauf bleibt dort eine Stunde lang sichtbar. Ein Chat ohne Auftrag löst keinen Shuttle-Flug aus.
- Arbeitszweige zeigen geänderte und neue Dateien als Anzahl sowie lokale Commits, die
  im letzten bekannten Stand von origin fehlen. Keine Netzwerkabfrage für diese Zählung.
  Die letzte eindeutige Beobachtung bleibt pro Flug im laufenden Server sichtbar.
  Bei eindeutigem ExamTrainer-Auftrag kann die Anzeige das Thema Weiterbildung zuordnen.
  Eine solche Zuordnung erlaubt weder Nachträge noch Terminalstarts.

## [0.10.49] - 2026-12-21

- #303: Über „Nachtrag an Hauptchat“ in der Issue- oder Flugkarte lässt sich
  eine technische Ergänzung für den aktiven Hauptchat in Codex, Claude Code
  oder Antigravity prüfen. „Einmal senden“ gilt für den geprüften Text und das
  angezeigte Ziel für 90 Sekunden. Bei Wechsel oder unklarer Bindung wird
  abgebrochen. Der Versandstatus belegt weder Bestätigung noch Umsetzung.

## [0.10.48] - 2026-12-21

- #301: Bei einem über 60 Sekunden alten Board wartet Orbi in Textchat
  und Live-Anruf bis zu acht Sekunden auf die laufende Aktualisierung und
  beantwortet die ursprüngliche Statusfrage mit dem neuen Stand. Bei Fehler
  oder Zeitüberschreitung nennt Orbi das Alter beim Abruf und den Grund.

## [0.10.47] - 2026-12-20

- #299: Im selben Arbeitsbaum startet für den nächsten Aufgabenbranch
  wieder ein eigenes Shuttle, auch während oder nach der vorigen Landung.
  Beim Aktualisieren bleiben Position und Flugphase desselben Branches erhalten.

## [0.10.46] - 2026-12-20

- #297: Die sichtbare Leitwarte prüft lokale Aktivität vier Sekunden
  nach dem letzten Abruf. Karten und fliegende Shuttles übernehmen
  Statusänderungen ohne Neustart. Orbi zeigt die Abrufzeit getrennt
  von der Ereigniszeit auf der Karte. GitHub behält seinen eigenen Takt.

## [0.10.45] - 2026-12-20

- #295: Orbi beantwortet die Schnellfragen nach laufenden und wartenden Chats
  sowie Fragen zum Issue oder Projekt aus dem Board. Das funktioniert in der
  Leitwarte per Text und im Live-Anruf. Lokale Statusantworten bleiben im Verlauf
  und werden aus späteren Modellnachrichten herausgehalten.

## [0.10.44] - 2026-12-20

- #277: Interaktive Windows-Konsole für Codex mit Status, Ausgabe und Exitcode.
  Aktives Shuttle und Arbeitskopie nutzen dieselbe registrierte Sitzung.
  Fehlt die eindeutige Bindung, öffnet sich kein Ersatzchat.

## [0.10.43] - 2026-12-20

- #292: Das OD-07 hat eine höhere Kabine, eine breite schräge Front mit
  dunklem Fensterband, seitliche Plasmagondeln und eine Einstiegsluke am Heck.
  Die Hangarkamera berücksichtigt die Breite der Gondeln bei schräger Ansicht.
  Feste Details sind nach Material gebündelt. Die Orbitansicht verwendet die
  gleichen Rumpfprofile ohne Nahdetails und Beschriftung.

## [0.10.42] - 2026-12-20

- #288: Die Leitwarte lädt alle offenen Issues. Board, Orbi und MCP nennen Gesamtzahl,
  Anzahl je Projekt und ungeklärte Zuordnungen. Die ungeklärten Karten lassen sich
  filtern und direkt einem Thema zuordnen. Titel ersetzen keine Projektzuordnung.
- Der Kartenstart benötigt ein eindeutiges Chat-Thema und eine freie, festgelegte
  Arbeitskopie. Vor dem Versand prüft Orbi den offenen GitHub-Status, die Zuordnung
  und die Git-Arbeitskopie erneut. Bei einem Ausfall bleibt der letzte bekannte
  Issue-Stand sichtbar, neue Kartenstarts bleiben gesperrt.

## [0.10.41] - 2026-12-20

- #289: Die Leitwarte zeichnet keine zusätzlichen Sternpunkte vor dem Hangar.
  Das feste Hintergrundbild, die Flugbahnen und der Schub der Shuttles bleiben erhalten.
  Auch die 2D-Ersatzansicht kommt ohne bewegtes Sternfeld aus.

## [0.10.40] - 2026-12-20

- #282: Die Leitwarte trennt Codex-Helfer mit belegter Elternsitzung vom Hauptchat.
  Der lokale Webdienst berücksichtigt explizit vorgemerkte [Folgeaufträge](https://github.com/HeartledAgentEngineer/agentic-ai-engineering-lab/blob/main/02_Softwareentwicklung_IT/OrbitDesk/docs/folgestart.md)
  nach unabhängiger Freigabe, erfolgreichen Pflichtprüfungen, Merge und sauberer
  Arbeitskopie. Reservierung, Eingang, Quittung und beobachteter Start sind getrennt.
  Kurzname und vollständiger Projektname teilen dieselbe Datenschutz- und Startsperre.

- #282: Die Leitwarte verbindet einen aktiven Projektbranch über seine Issue-Nummer und
  das Projektlabel mit der Aufgabenkarte. Eine eindeutige Chatzuordnung liefert
  Werkzeugfarbe und letzte Tätigkeit. Bei unklarer Zuordnung bleibt der Arbeitsbaum
  belegt. Blockierende Rückfragen zeigen den belegten Wartebeginn, Codex-Zwischenstände
  gelten nicht als Eingabeaufforderung. Die Suche nach dem Codex-Laufbeginn liest
  frische Protokolle blockweise bis maximal 64 MiB vom Ende.
- Wartende Issues desselben Projekts lassen sich per Pfeil tauschen. OrbitDesk speichert
  die Reihenfolge lokal in SQLite. Die aktive Karte bleibt an ihrem Platz. Beim Start
  aus einer Karte prüft Orbi die Arbeitskopien erneut vor dem Versand nach „Ja“.
  Das Umsortieren selbst startet keinen Auftrag.

## [0.10.39] - 2026-12-20

- #281: Ein gemeinsames Three.js-Modell zeigt Heckrampe, Cockpit und zwei seitliche
  Gondeln im Hangar und im Orbit. Die Nahansicht ergänzt Paneele, Leuchten und Streben.
  Im Flug zeigen die Düsen entgegen der Bewegung. Ohne WebGL bleibt die
  zweidimensionale Ansicht mit zwei rückwärtigen Strahlen verfügbar.

- #284: Der Live-Inspektor erkennt laufende Codex-Aufträge in datierten
  Sitzungsdateien über technische Start- und Endereignisse. Mehrdeutige,
  unvollständige oder veraltete Startsignale bleiben unbekannt. Das ältere
  JSON-Format bleibt auch bei einer fehlgeschlagenen Rollout-Suche nutzbar.

- #276: Nur aktive Flüge sind anklickbar. Die Arbeitskopie reicht ihre Sitzung an die Terminalansicht weiter.
- #276: Frontansicht beim Anflug, nach dem Entladen Abflug am rechten Bildrand vorbei. Die Konsole behält ihre ursprüngliche Höhe.
- #276: Auf beiden Seiten schwebt das Shuttle waagerecht mit rund einem Drittel der Hangarbreite.
  Beim Flug ins All schrumpft es perspektivisch.
- #276: Das Ladeshuttle schwebt links in Heckansicht ohne Fahrwerk. Beim Start
  verschwinden Nahdetails mit der Entfernung. Bildhangar und Ersatzansicht
  verwenden dieselbe Animation. Reduzierte Bewegung überspringt den Start.
- Eine grüne Prüfung allein ist keine Landung. Der bestätigte Merge löst den
  Anflug auch bei gleichzeitig entferntem Worktree aus.

## [0.10.31] - 2026-12-17

- **Startanimation (#194):** Entsteht ein neues Shuttle, waechst das Ladeshuttle auf dem Boden um 45 Prozent,
  hebt 46 px ab und loest sich in 1,6 s auf - danach fliegt das Shuttle im Fenster.

## [0.10.30] - 2026-12-17

- **Ladeshuttle auf dem Hangarboden (#194):** Das geparkte Schiff am Worktree-Start ist ersetzt durch ein
  Ladeshuttle in Seitenansicht: Rumpf mit Cockpit, offene Heckklappe, zwei Container, Fahrwerk, pulsierende
  Belade-Leuchte. Es steht links auf dem Boden, solange kein Shuttle im Hangar ist.

## [0.10.29] - 2026-12-17

- **Antigravity nach rechts (#194):** Die Abo-Karten trugen kein `master`-Feld, deshalb landeten alle drei links.
  `zielFuer` nimmt jetzt `master || harness || name` - Antigravity steht rechts ueber den Hermes-Kosten.
- **Spalten ohne Ueberlauf (#194):** Die Trenner (14 px) liegen im selben Flex-Fluss; jede Spalte bekommt ihren
  Abzug, sonst lief die rechte Spalte ueber den Pultrand ("nur der Vordergrund bewegt sich").
- **Kein Shuttle im Hangar (#194):** Sichtbarkeit beginnt knapp hinter der Fensterkante - das geparkte Schiff am
  Worktree-Start ist weg.

## [0.10.28] - 2026-12-17

- **Orbi-Gehrin nach Harness (#198):** Die Auswahl nennt jetzt die Harness-Routen statt Modellnamen:
  Antigravity (Gemini), Codex (gpt-6-sol), Hermes (DeepSeek), dazu die alten Profile.
- **Automatik nimmt das grosse Modell:** `AUTO_REIHENFOLGE` ist `codex, hermes, antigravity` - Orbi ist Master und
  soll nicht auf dem kostenlosen Gemini-Kontingent haengenbleiben.

## [0.10.27] - 2026-12-17

- **Flugrichtung (#194):** Die Richtung kam am Leg-Ende aus einem festen `Math.PI`; auf dem Rueckweg zeigte das
  Shuttle dadurch falsch. Jetzt wird sie aus zwei Bahnpunkten (`fort-0,01` und `fort+0,01`) berechnet - auf dem
  Hin- und Rueckweg korrekt, der Schweif liegt damit hinter dem Shuttle.
- **Schaufenster-Kasten (#193):** Der Kasten im Pult ist ausgeblendet; der Export sitzt jetzt im Projekt-Fokus.
- **Spalten ziehen (#194):** Der Trenner ist 14 px breit, durchgehend hoch, mit sichtbarem Griff und
  `touch-action:none` - damit er mit der Maus sicher zu fassen ist.

## [0.10.25] - 2026-12-17

- **Pult mittig und schmaler (#194):** Das Pult ist `min(1560px, 100vw - 300px)` breit und bleibt zentriert; links und
  rechts bleibt Platz, sodass das startende/parkende Shuttle und die Landung am Kran sichtbar bleiben, auch wenn das
  Fenster schmaler wird. Unter 980 px Breite nimmt das Pult wieder 96 vw, sonst bliebe keine Spalte uebrig.

## [0.10.24] - 2026-12-17

- **Orbi-Bereich kompakt (#186):** Gehirn-Auswahl und Anruf sitzen in einer Zeile, der eigene Gehirn-Kasten ist weg,
  Ueberschrift nur noch "Orbi", Schnellfragen und Kappe kleiner. Damit bleibt mehr Platz fuer den Chat.

## [0.10.23] - 2026-12-17

- **Kanban + Terminal aus dem Shuttle (#232):** Die Detailkarte hat "Kanban + Terminal oeffnen". Der Fokus zeigt
  offene Issues, Worktrees und PRs des Projekts, darunter das Terminal - bei belegter Sitzung startet es sofort mit
  \`--resume\`, sonst mit der CLI des Harness.

## [0.10.22] - 2026-12-17

- **Issue einem Projekt zuordnen (#235):** Die Detailkarte hat "Projekt zuordnen". Die Zuordnung liegt in
  `~/.master-schalter/issue-thema.json` (`issue_thema.py`) und hat Vorrang vor der Titel-/Label-Erkennung;
  `thema_weg` loescht sie wieder. Ein Issue ohne sprechenden Titel landet damit im richtigen Projekt.

## [0.10.21] - 2026-12-17

- **Dauerschleife (#240):** Laufende Arbeit kreist weiter - nach der Landung geht es im Kreis am Ziel vorbei, unten
  nach links und links wieder hoch zum Start; bei `fort` 2 beginnt die naechste Runde. Fertige Arbeit bleibt stehen.
- **Bahn:** Die Catmull-Rom-Rechnung liegt jetzt in `catmullPunkt`; der Rueckweg ist ein zweiter Bogen (D, R0, R1, R2, A)
  mit groesstem Richtungswechsel unter 20 Grad.

## [0.10.20] - 2026-12-17

- **Nase in Flugrichtung (#194):** Die waagerechte Spiegelung (\`scale(-1, 1)\`) liess das Shuttle rueckwaerts
  wirken; nach links wird jetzt nur senkrecht gespiegelt, die Nase zeigt immer in Flugrichtung.
- **Schweif hinter dem Shuttle (#194):** Der Kondensstreifen endet jetzt am Shuttle (bis 0,995 statt 0,88) und
  liegt damit hinter ihm, nicht davor.

## [0.10.19] - 2026-12-17

- **Issue-Aktionen im Pult (#235):** Die Detailkarte eines Issues hat "Issue schließen" (mit Rueckfrage) und
  "Umbenennen"; ausgefuehrt ueber \`POST /api/issue/aktion\` (gh ohne Konsolenfenster, Board wird danach erneuert).
- **Chat fortsetzen (#232, nachgezogen):** Der Sprung ins Terminal mit \`--resume\` war beim Merge 0.10.17 nicht
  mitgekommen; er ist hier wieder drin (terminal_backend.resume, Knopf in der Detailkarte).

## [0.10.18] - 2026-12-17

- **Start-Knopf fuer jedes Issue (#235):** Die Start-Leiste (Harness-Wahl + "Starten") haengt jetzt an jeder
  offenen Issue-Karte, nicht nur an Issues mit zugeordnetem Thema. Damit lassen sich Projekte auch dann starten,
  wenn das Issue noch keinem Thema zugeordnet ist.

## [0.10.17] - 2026-12-17

- **Chat aus dem Shuttle fortsetzen (#232):** Detailkarte eines Shuttles hat bei belegter Sitzung den Knopf
  "Chat fortsetzen (Terminal)"; er startet die CLI des Harness mit `--resume <kennung>` (Codex: `resume`).
- **Terminal-Backend:** geprueft Kennung `[A-Za-z0-9_.:-]{4,64}`, sonst Ablehnung.

## [0.10.16] - 2026-12-17

- **Shuttle fliegt vorwaerts (#194):** Die leuchtenden Gondelspitzen sassen vorne und liessen das Shuttle rueckwaerts
  wirken. Sie sitzen jetzt hinten (2D bei -13,2 g, 3D bei -0,105), der Rumpf zeigt mit der Nase in Flugrichtung,
  der Kondensstreifen bleibt hinter dem Shuttle.

## [0.10.15] - 2026-12-17

- **Hermes-Aktivitaet (#232):** Eine frische Kostenzeile (\`%LOCALAPPDATA%/hermes/kosten/api_calls.jsonl\`, juenger als
  15 Minuten) meldet Hermes als arbeitend ins Board. Damit ist sichtbar, dass hier gerechnet wird, auch wenn
  Claude- und Codex-Protokolle alt sind.

## [0.10.14] - 2026-12-17

- **Kein falsches Claude mehr (#194):** Ein Shuttle bekommt nur dann eine Harness-Farbe und ein Label, wenn eine
  Aktivitaet belegt ist. Ohne Beleg bleibt es neutral grau und heisst "Harness unbekannt" - statt die Projektrolle
  (Claude) zu behaupten, obwohl Hermes arbeitet.


- **Shuttle-Farbe folgt der Arbeit (#194):** Das Shuttle traegt die Farbe des Harness, der gerade wirklich arbeitet
  (aus der Aktivitaet), nicht die Rolle des Projekts - Hermes-Arbeit ist damit lila statt Claude-orange.
- **Keine Bahnlinien im Bild (#194):** Die gestrichelte Gesamtbahn erscheint nur noch beim Ueberfahren eines Shuttles.
- **Pult groesser ziehbar (#194):** Grenze von Fensterhoehe minus 80 px auf 94 Prozent der Fensterhoehe angehoben.
## [0.10.13] - 2026-12-17

- **Wochenlimit statt 5h-Balken (#194):** Ist das Wochenlimit eines Harness voll, verschwinden die 5h-Balken und
  die Karte sagt einmal "Wochenlimit aufgebraucht" mit Reset-Zeit.
- **Kein Shuttle im Hangar (#194):** Shuttles werden erst ab der Fensterkante gezeichnet; im Hangar schwebt keins mehr.

## [0.10.12] - 2026-12-17

- **Starter oeffnet die Web-Leitwarte (#208):** `orbitdesk.exe` und `--uebersicht` starten nicht mehr die alte
  Tk-Uebersicht, sondern die Web-Leitwarte (Server bei Bedarf, Fenster mit frischem Einmal-Code). Die Tk-Module
  bleiben vorerst im Baum, werden aber von keinem Startweg mehr geoeffnet.

## [0.10.11] - 2026-12-17

- **Orbi-Gehrin waehlbar (#198):** Im Orbi-Kasten gibt es eine Auswahl `Automatik / Gemini (Free) / Codex Luna /
  DeepSeek (OpenRouter)`; sie setzt `orbi_brain_modus` ueber die bestehende Einstellung.
- **Neue Route:** `GET/POST /api/orbi/brain` liefert bzw. setzt das Profil (Bearer geschuetzt); die Antwort nennt
  die verfuegbaren Profile.

## [0.10.10] - 2026-12-17

- **Spalten wie Tabellenspalten ziehen (#194):** Die drei Bloecke im Pult haben jetzt Trenner zum Ziehen mit der
  Maus (Fenster im Fenster); die Schieberegler-Zeile ist weg, der Stand bleibt gespeichert.
- **Orbit-Ringe dezenter (#194):** Die technischen Bahnlinien der 3D-Ebene sind grau und fast unsichtbar
  (Deckkraft 0,10 statt 0,28 in Harness-Farbe).
- **Farbe nach Arbeit:** Wenn keine Worktree-Aktivitaet vorliegt, wird die Projekt-Aktivitaet genommen.

## [0.10.9] - 2026-12-17

- **Bahn nach Robins Beschreibung (#194):** Start links im Hangar, links aus dem Fenster, Linkskurve,
  schmale Rechtskurve, fast gerade ueber das Fenster, am rechten Rand leicht hinaus, Rechts- dann Linkskurve
  in die Landebucht. Neun Kontrollpunkte, gemessener groesster Richtungswechsel unter 12 Grad.

## [0.10.6] - 2026-12-17

- **Shuttle im Star-Trek-Stil (#194):** Runder Rumpf mit Heck, zwei Plasma-Gondeln an Pylonen und leuchtender
  Spitze in Harness-Farbe - in der 2D-Ebene gezeichnet und als 3D-Modell (Kugel-Rumpf, zwei Zylinder-Gondeln).
## [0.10.8] - 2026-12-17

- **Pult aufgeraeumt (#194):** Die Kopfbar mit Steuerung, Bewegung und dem Stand-Text ist weg; der Steuerungsknopf
  sitzt klein in der Ecke des Pults.
- **Spaltenregler:** Drei Schieberegler (Links / Mitte / Rechts) stellen das Breitenverhaeltnis der drei Bereiche
  ein; der Stand bleibt gespeichert.
- **Scrollbalken** im Superagent-Look (schmal, blaeulich, runde Ecken).
- **Reihenfolge rechts:** Antigravity oben, darunter Hermes (API-Kosten).

## [0.10.5] - 2026-12-17

- **Gerundete Flugbahn (#194):** Die Bahn ist jetzt eine durchgehende Catmull-Rom-Kurve durch Start, Fensterkante,
  Orbit links, Orbit rechts, Fensterkante und Landung - keine Geradenstuecke und keine spitzen Winkel mehr.
  Ein Test misst den groessten Richtungswechsel entlang der Bahn (unter 12 Grad).

## [0.10.4] - 2026-12-17

- **Orbi kompakt (#194):** Wellenform des Anrufs fest auf 120x18 px bei doppelter Zeichenaufloesung (scharf statt
  gestreckt), Schaufenster-Kasten kleiner, Orbi-Ueberschriften und Schnellfragen kleiner - mehr Platz fuer den Chat.

## [0.10.3] - 2026-12-17

- **Kopfzeile (#194):** Statt der leeren Ueberschrift steht dort der Hangar-Stand - Arbeitsbaeume gesamt,
  in Arbeit und geparkt - direkt neben dem Steuerungsknopf.

## [0.10.2] - 2026-12-17

- **Bewegungsschalter (#194):** Auswahl `Bewegung: aus / langsam / normal` im Kopf der Leitwarte. Standard ist
  `langsam`; bei `aus` stehen die Shuttles still, und die kleinen Warteschleifen (HOLDING_LOOP) laufen nur bei `normal`.
- **Kartenverteilung (#194):** Claude, Codex und Antigravity stehen links oben, rechts oben nur noch Hermes (Kosten).

## [0.10.1] - 2026-12-17

- **Shuttle fliegt nur bei echter Arbeit (#197):** Ein Worktree erscheint nur dann als Shuttle im Orbit,
  wenn ein Pull Request oder ein offenes Issue dazu existiert (Issue-Nummer am Branch-Ende). Arbeitsbaeume
  ohne beides bleiben im Hangar - kein 'ungebunden im Orbit' mehr.

# Changelog

## 0.10.0 – 17.12.2026

- **Projektordner umbenannt:** `02_Softwareentwicklung_IT/master-schalter` → `02_Softwareentwicklung_IT/OrbitDesk`
  (#205). Pfade in Hooks (`.githooks`), CI (`.github/workflows/orbitdesk.yml`), Regeln, Doku und Tests
  nachgezogen; Alias-Starter `masterschalter.cmd`/`.ps1` entfernt (es gelten `orbitdesk.cmd`/`.ps1`,
  `neustart.cmd`/`.ps1`).
- **Verteilung heißt `orbitdesk`** (pyproject); das Python-Modul `master_schalter` bleibt vorerst —
  Umbenennung als eigenes Folge-Issue. Datenordner `~/.master-schalter` bleibt (Migration separat).


Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), Versionen nach
[SemVer](https://semver.org/lang/de/).

## [0.9.22] - 2026-12-17

- **Pult veraenderbar (#199):** Griff ueber dem Pult zieht die Hoehe (Doppelklick setzt zurueck, Wert bleibt gemerkt),
  Pult und Spalten sind durchlaessiger, Spaltenbreiten lassen sich am Rand ziehen.

## [0.9.21] - 2026-12-17

- **Token bleibt gemerkt (#209):** Die Leitwarte legt den Bearer-Token in `localStorage` ab (sessionStorage bleibt als
  Rueckfall). Ein neu geoeffnetes App-Fenster fragt nicht mehr nach dem Token, sondern laedt direkt.

## [0.9.20] - 2026-12-17

- **Orbi antwortet nur aus dem Faktensatz (#201):** Der Chat bekommt vor jeder Antwort den belegten Zustand
  als Systemzeile - Kontingente mit Alter, Zahlen aus dem Board, Landereihe, nicht lesbare Quellen, und die
  Anweisung, nichts zu erfinden. Lock-Dateien werden nur genannt, wenn sie live gezaehlt wurden.

## [0.9.19] - 2026-12-17

- **Keine Konsolenfenster mehr (#195):** gh und git starten mit CREATE_NO_WINDOW; Frist je Aufruf 12 s statt 30 s.
  Antwortet GitHub nicht, bleibt der zuletzt gecachte Stand stehen (ohne Stand wird der Fehler gemeldet).
- **Pult auf Fensterkante (#194):** Pultbreite 92 vw, das startende und landende Shuttle bleibt links und rechts sichtbar.
- **Hermes-Karte (#194):** zeigt zusaetzlich die Kosten der letzten 7 Tage aus der Kostenhistorie.

## [0.9.18] - 2026-12-16

- **Terminal im Projekt-Fokus (#161, #162):** Im großen Projektbild sitzt ein echtes Terminal mit Auswahl
  PowerShell, Claude Code, Codex, Antigravity oder Hermes; Start und Stop nur per Klick, Ausgabe wird
  gepoltt, Eingabe per Enter. Esc oder „Zurück" beendet die Sitzung.
- **Backend:** Kindprozesse nur aus fester Allowlist, frische Umgebung ohne Schlüssel der Eltern, höchstens
  drei Sitzungen, 200 KB Puffer je Sitzung, Leerlauf-Abbau nach fünf Minuten; alle Routen hinter Bearer
  und Loopback.
- **Layout und Flugbahnen (#185):** Das Pult ist so breit wie der Hangar; Start und Landung liegen an den
  Fensterkanten, sodass Shuttle und Kondensstreifen im Panoramafenster bleiben und nicht durch die Halle fliegen.

## [Unveröffentlicht]

## [0.9.17] - 2026-12-16

- **3D-Orbit-Physik & Raycaster-Interaktion (#170, Spec Abschnitt 7):**
  - Elliptische 3D-Orbit-Bahnen über `THREE.CatmullRomCurve3` (`progress` 0 links bis 1 rechts), striktes
    Vorwärts-Heading entlang der 3D-Bahntangente sowie Kurvenneigung (Banking).
  - Interaktives Entzerren per `THREE.Raycaster`-Klick oder Ziehen im Orbit (`targetProgress`): Ziel voraus
    beschleunigt sanft vorwärts (`CRUISE`), Ziel zurück fliegt eine geschwungene Vorwärts-Wendeschleife
    (`REPOSITION_LOOP`).
  - Ruhige autonome Warteschleifen (`HOLDING_LOOP`) nur in `IN_ORBIT`, brechen bei Klick oder Zustandswechsel
    sofort sauber ab. Verhaltens-Tests über Node.js in `tests/test_leitwarte_orbit_physik.py`.

## [0.9.16] - 2026-12-16

- **Auto-Update nach `git pull` auf `main` (#179):**
  - `mobile_server.py`: Neuer Bearer-geschützter Endpunkt `GET /api/version` liefert `{"version", "start_id"}`
    (eindeutige `start_id` pro Serverstart).
  - `leitwarte_ui.py`: Pollt `/api/version` im 15-s-Takt und lädt offene OrbitDesk-Fenster bei neuem Serverstart
    automatisch neu (unterbricht keinen aktiven Live-Anruf).
  - `.githooks/post-merge`: Startet nach `git pull` auf `main` im Hauptarbeitsbaum bei Änderungen unter
    `master-schalter/` den laufenden `cli web`-Server automatisch im Hintergrund neu (non-blocking, Exit 0).
  - Projektregel in `02_Softwareentwicklung_IT/master-schalter/CLAUDE_EXTENDS.md` + `CLAUDE.md` ergänzt.

## [0.9.15] - 2026-12-16

- **3D-Leitwarte, Projekt-Fokus, Zustandsmaschine & Performance-Guardrails (#153, #154, #160, #164, #168, #169, #176):**
  - Lokale Three.js-3D-Ebene (`/three.min.js`, MIT, ohne CDN) mit 3D-Orbit-Bahnen und Shuttle-Platzhaltern (`#154`).
  - Performance-Guardrails (`#169`): `setPixelRatio(Math.min(dpr, 1.5))`, `shadowMap.enabled = false`,
    adaptives Frame-Pacing (30 FPS ruhig, 60 FPS bei Interaktion oder Landung), Pause bei `document.hidden`
    und `.dispose()` beim Entfernen von 3D-Meshes.
  - Projekt-Fokus mit drei Spalten, `Esc` und Zurück (`#160`), deterministische Shuttle-Zustände und FIFO-Rampe (`#168`),
    Tätigkeits-Symbole mit Klartext & Terminal-Icon (`#153`, `#164`) sowie Ausblenden stehender Projekt-Arbeitsbäume
    ohne aktiven Feature-Branch (`#176`).

## [0.9.14] - 2026-12-16

- **Freies Orbit-Panorama, FHD/QHD-Skalierung, Shuttle-Funkspruch & aufgeräumtes Glaspult (#149):**
  - **Freies Orbit-Panorama:** Obere Bühne auf `45vh` mit bündigem Panoramafenster (`gy = 0`) über dem Glaspult,
    Startbucht links und Landebucht rechts, Richtungskorrektur der Shuttles (nie auf dem Kopf).
  - **FHD/QHD-Skalierung:** Glaspult bis `min(2480px, 97vw)` mit größerer, responsiver Schrift (`clamp(14px, 0.55vw + 6.8px, 18.5px)`).
  - **Status-Plaketten & Limit-Treiben:** Priorisierte Funkspruch-Plaketten direkt über Shuttles im Orbit (Projekt, Harness,
    Live-Tätigkeit); Shuttles im Harness-Limit treiben farblos/entsättigt mit direktem Übergabe- und Automatik-Knopf in der Detailkarte.
  - **Aufgeräumte Kopfleiste & Pult:** Schlanker linker Kopf, Antigravity doppelt breit im 2×2-Raster (Gemini/Argon links,
    GPT/Claude rechts), Projekt-Dropdown statt horizontaler Scrollleiste, rechter Bereich auf „Angekommen · Gemergt & Aufräumen“
    plus Schaufensterrepo-Update-Box fokussiert (laufende Worktrees/PRs bei Bedarf aufklappbar).

## [0.9.13] - 2026-12-16

- **Fotorealistischer Hangar-Hintergrund & Shuttle-Sprites lokal (#140):**
  - `mobile_server.py`: Zwei fest verdrahtete Asset-Routen (`/assets/hangar.jpg`, `/assets/shuttle.png`,
    CSP `img-src 'self'`, 5-MB-Grenze, kein freies Dateisystem-Serving) laden optionale lokale Bilder aus
    `~/.master-schalter/assets/`. Das öffentliche Repo bleibt frei von lizenzkritischen Binärdateien.
  - `leitwarte_ui.py`: Zeichnet die fotorealistische Hangarhalle (mit trapezförmigem Orbit-Ausschnitt,
    Sternen, CI-Plasmafeld und Kondensstreifen) sowie freigestellte Shuttle-Sprites inkl. Harness-Leuchtstreifen,
    Antriebs-Glow und Hover-Umrandung; fehlen die lokalen Bilder, greift automatisch die 2D-Hangar-Zeichnung.

- **Testleck `dummy_key/` behoben & Webserver-Neustart in `orbitdesk.cmd` (#138):**
  - `tests/test_sprach_agent.py` nutzt jetzt `patch.dict("os.environ", {"OPENROUTER_API_KEY": "dummy_key"})` statt
    pauschalem `os.environ.get`-Patch, sodass Tests keinen `dummy_key/`-Ordner mehr im Arbeitsverzeichnis anlegen.
  - `orbitdesk.cmd` beendet beim Neustart jetzt auch laufende `master_schalter.cli web`-Prozesse, damit immer
    die aktuelle Version auf Port 8765 startet.
  - `tests/test_mcp_http.py` isoliert `board_fn` und erhöht das HTTP-Timeout auf 15 s (stabil unter Hook-Last).

## [0.9.12] - 2026-12-16

- **Steuerung Teil 2 im Glaspult (#125):** `/api/steuerung` kennt zusätzlich `weg` (Weg der Limit-Automatik,
  `anzeige.automatik_weg_setzen`), `modell` (Ausführermodell je Thema über `uebersicht_modell.modell_aktion`, Liste
  aus `modell_liste`), `uebergabe` (öffnet den Wechselassistenten am PC über `uebersicht_modell.uebergabe_starten`),
  `fortsetzen` (offene Wechselvorgänge weiterführen wie `masterwechsel fortsetzen`) und `thema_anlegen`
  (`modi.thema_anlegen`, Namensregel aus `paare.THEMA_MUSTER`). Alles zweistufig und nur vom PC. Der Stand liefert
  `automatik_weg`, `wege`, die offenen Vorgänge (ID, Thema, Phase; sensible Themen ausgelassen) und je Thema die
  wählbaren Modelle. Die Steuerungskarte zeigt dafür Weg-Auswahl, „Wechselassistent öffnen“, „▶ fortsetzen“ je
  offenem Vorgang, „Neues Thema“ und eine Modell-Auswahl je Thema.

## [0.9.11] - 2026-12-16

- **Harness-Wechsel sichtbar (#124):** Ändert sich der Master eines Themas zwischen zwei Board-Ständen, fährt das
  Shuttle den Antrieb herunter (1,6 s), wechselt sanft von der alten zur neuen Harness-Farbe (1,4 s) und fährt mit
  größerem Antriebsleuchten wieder hoch (1,8 s). Ist der letzte Wechsel-Eintrag eines Themas noch offen (`angelegt`,
  `kaskade_ausgeloest`, `gesendet`), pulsiert das Shuttle. Ein Ticker-Banner oben meldet den Wechsel („⚡ thema:
  Claude Code im Limit – Batterie leer → Übergabe an Codex …“) bzw. die laufende Übergabe. Reines Frontend aus
  `/api/board` (`themen`, `wechsel`, `kontingente`); der erste Stand nach dem Laden animiert nicht.

## [0.9.10] - 2026-12-16

- **Einmal-Code-Anmeldung wirklich exklusiv (#134):** `leitwarte_start.code_einloesen` beanspruchte den Code per
  Umbenennung. Unter Windows benennt ein Faden, der `code.json` schon geöffnet hatte, dieselbe Datei nach einer
  fremden Umbenennung erneut um – sie wanderte von Name zu Name, und der letzte Halter konnte sie nicht lesen (0 statt
  1 erfolgreiche Anmeldung, gemessen in 10 von 300 Runden; „höchstens einmal“ war nicht garantiert). Jetzt läuft das
  Einlösen im Prozess unter einer Sperre nacheinander; die Umbenennung bleibt als Schutz gegen einen zweiten Prozess,
  und bei `PermissionError` (z. B. Virenscanner) wird kurz wiederholt. Neuer Test: 200 Runden × 8 Fäden, genau ein
  Gewinner je Runde (vorher rot).

## [0.9.9] - 2026-12-16

- **Landewarteschlange (#121):** `prs_lesen` holt zusätzlich GitHubs `mergeStateStatus` und liefert ihn als `merge`
  (bereit, nachziehen, blockiert, konflikt, entwurf, unbekannt). `leitwarte_daten.landereihe()` reiht CI-grüne
  PRs ohne Entwurf auf (mergebare zuerst, dann nach Nummer); `/api/board` liefert sie als `landereihe` mit Platz und
  Hinweis („darf landen“, „erst main nachziehen“, „wartet auf Platz 1; danach main nachziehen“ …). Das Glaspult
  zeigt den Streifen „🛬 Landereihe“ über den Pull Requests, die Plakette `LANDEN n`, Merge-Zustand und Platz in
  Detailkarte und Kurzinfo; die Shuttles stehen hintereinander vor der Landebucht.

## [0.9.8] - 2026-12-16

- **Agenten-Tätigkeit je Shuttle (#120):** Neues Modul `leitwarte_aktivitaet.py` liest für jeden rechnenden Chat
  (`chat_inspektor.wer_rechnet_gerade`) das Ende seines Sitzungsprotokolls (Claude Code, Codex; höchstens 256 KiB)
  und ordnet **nur den Werkzeugnamen** einer Tätigkeit zu: durchsucht Dateien, plant, schreibt Code, testet,
  führt Befehl aus, recherchiert, delegiert an Subagent, wertet Ergebnis aus, wartet auf dich. Bei Shell-Befehlen
  wird nur erkannt, ob es ein Testlauf ist; Befehlstexte und Inhalte werden nie ausgegeben, sensible Themen
  ausgelassen. `/api/board` liefert die Liste als `aktivitaet` (eigene Quelle, scheitert einzeln). Der
  Arbeitsordner der Sitzung (`cwd`, bei Codex aus `session_meta`) wird nur serverseitig genutzt, um den passenden
  Worktree zu bestimmen (`worktree`), und nie ausgeliefert. Das Glaspult zeigt die Tätigkeit am Shuttle genau dieses
  Worktrees (Symbol + Text unter dem Namen), in Kurzinfo und Worktree-Karte; die Issue-Detailkarte zeigt die
  Tätigkeit im Thema.

## [0.9.7] - 2026-12-16

- **Steuerung & Harness-Rotation im Glaspult (#111):** Neues Modul `leitwarte_steuerung.py` bindet die vorhandenen
  Schaltaktionen aus `uebersicht_modell` (Automatik, Kaskaden-Rückweg, „Alle nach Kontingent / wie vorher“, Master,
  Ausführer, Prüfer, Auto-Freigabe, Arbeitsweise) sowie `anzeige.schwelle_setzen` ans Web an – ohne eigene
  Schaltlogik. Ablauf zweistufig wie im Tk-Fenster: Anfrage liefert die Rückfrage, erst `bestaetigt: true` führt aus;
  Themen mit laufender Übergabe oder unprüfbarem Wechselregister sind gesperrt. Routen `GET /api/steuerung`
  (vorgehalten, nach jeder Aktion im Hintergrund erneuert) und `POST /api/steuerung` (nur vom PC selbst).
  Glaspult: Knopf „⚙ Steuerung“ mit Steuerkarte und Limit-Zeile „… im Limit. Automatisch wechseln? Ja / Nein“.
- **Früh abgewiesene POST-Anfragen sauber beantwortet (#111):** `mobile_server` liest ungelesene Inhalte vor einer
  Fehlerantwort (401/403/…); vorher setzte Windows die Verbindung gelegentlich zurück und der Aufrufer sah einen
  Abbruch statt der Antwort.

## [0.9.6] - 2026-12-16

- **Glaspult in GitHub-Sprache, vollständige 5h-/Wochen-Kontingente & Hermes-Kosten (#109):**
  - `leitwarte_daten.py` & `mobile_server.py`: `/api/board` liefert jetzt über `abos_lesen()` 1:1 alle Zeitfenster
    je Abo-Harness aus `uebersicht_modell.aufnehmen()` (`5h` + `Woche` bei Claude und Codex; `Gemini 5h`,
    `Argon Woche`, `GPT/Claude 5h` usw. bei Antigravity) sowie über `kosten_lesen()` die API-/Hermes-Kosten je
    Projekt und je Modell aus `kosten_budget` (sensible Themen aggregiert in `sensibel_usd`).
  - `leitwarte_ui.py`: Frontales Glaspult nach Zielbild-Plan vom 16.12.2026 mit reiner GitHub-Sprache
    (`Kontingente (5h / Woche / API-Kosten)`, `In Arbeit · Worktrees`, `Pull Requests · CI-Pipeline`,
    `Gemergt · Worktree aufräumen`, `Orbi (Superagent)`), Aufteilung Links Issues / Mitte Orbi mit Sprach-
    Wellenform & Logs / Rechts Worktrees-PRs-Gemergt, leuchtenden Kondensstreifen, Hover-Kurzinfo, schließbarer
    Detailkarte (`✕` / `Esc`) und fester Harness-Legende.
- **Entscheidungskarten in fester Reihenfolge (#112):** `entscheidungen.einreichen()` vergibt bei gleichem
  Zeitstempel (Uhr-Auflösung) wie `spaeter()` einen streng größeren Sortierschlüssel; vorher entschied die
  zufällige `karte_id`, der Test `test_spaeter_schiebt_ans_ende_und_bleibt_offen` flackerte.
- **Konkurrenztest ohne zu knappes Zeitlimit (#112):** `test_paare_konkurrenz` wartet bis zu 30 s statt 5 s auf
  den Kindprozess mit der Sperre; dessen Start mit Import braucht im Leerlauf ~2 s, unter Last mehr.

- **Startknopf nur bei Issues mit Orbi-Thema (#107):** `themaFuer()` in `leitwarte_ui.py` nutzt jetzt dieselbe
  Zuordnungsregel wie `leitwarte_orbi.thema_fuer_issue` (Board-Themen in Titel/Labels, längster Name zuerst). Die
  Startleiste erscheint damit nur bei Issues, die der Server tatsächlich einem gebundenen Thema zuordnen kann.

## [0.9.5] - 2026-12-16

- **Auftrag vom Handy starten (#105, W7):** Neues MCP-Werkzeug `orbitdesk_auftrag_starten {issue, harness}`
  (`harness` = `auto` | `claude` | `codex` | `agy` | `hermes`, Standard `auto`; `issue` auch als „#21“). Es nimmt
  denselben Weg wie „🚀 Starten“ in OrbitDesk Web (`leitwarte_orbi.starten` auf frischen Board-Daten): Orbi legt
  einen ausstehenden Plan an, gesendet wird erst, wenn danach `orbitdesk_orbi` mit „ja“ kommt. Über HTTP
  (`/api/mcp`) ist es in der Allowlist `FERN_ERLAUBT`, damit der Personal AI Agent am Handy Aufträge anstoßen
  kann. README: Die überholte Beschreibung des 3D-Kosmos ist durch die Hangar-Ansicht ersetzt.

## [0.9.4] - 2026-12-16

- **Auftrag aus der Karte starten (#103):** Jede Auftragskarte mit erkennbarem Thema (Themenname im Issue-Titel
  oder in den Labels, längster Name zuerst – wie auf der Seite) hat eine Treibstoffwahl (⚡ Automatisch oder
  Claude Code/Codex/Antigravity/Hermes, jeweils mit Kontingent bzw. „Limit“) und „🚀 Starten“. Die neue Route
  `POST /api/orbi/starten {"issue": <nr>, "harness": "auto"|"claude"|"codex"|"agy"|"hermes"}` baut daraus mit
  `leitwarte_orbi.starten` einen festen Schritt – `auftrag_delegieren` (Superagent-Router nach Kapazität) oder
  `chat_anweisen` an den gewählten Harness – und legt ihn über `orbi_sitzung.plan_vorschlagen` als ausstehenden
  Plan an (geprüft mit `orbi_planer.validieren`, kein Modellaufruf). Orbi liest den Plan vor; erst „✅ Ja,
  starten“ (= „ja“ im bestehenden Bestätigungsweg) schickt den Auftrag an den gebundenen Chat, „✖ Nein“
  verwirft ihn. Der Text an den Harness entsteht nur aus Board-Daten (Nummer, Titel, Link), nie aus Eingaben der
  Seite; Token und Origin werden geprüft, sensible Themen bleiben durch die bestehende Sperre bei Hermes.

## [0.9.3] - 2026-12-16

- **Live-Anruf mit Orbi in OrbitDesk Web (#101):** Der Knopf „📞 Anruf“ im Orbi-Bordcomputer startet und beendet
  denselben Live-Anruf wie bisher das Übersichtsfenster (`sprach_agent.JarvisLiveSession`): Mikrofon und Lautsprecher
  des PCs, Telefonmodus unverändert (Orbi hört sich nicht selbst). Eine Zustandszeile zeigt Verbinden, Hört zu,
  Denkt nach, Spricht; Gesprochenes erscheint als Blase mit Uhrzeit („🎙 gesprochen“ / „🔊 Anruf“). Neues Modul
  `leitwarte_anruf.Anruf` (eine Sitzung, letzte 40 Zeilen, Aufbau im eigenen Faden) und die Route
  `GET/POST /api/orbi/anruf` (`?ab=<nr>` holt nur neue Zeilen; `{"aktion": "start"|"ende"}`). Beide Routen
  verlangen das Token und antworten nur dem PC selbst (Loopback), weil sie dessen Mikrofon schalten; POST prüft
  zusätzlich Origin/Referer. Kein Browser-Mikrofon, keine neue Cloud-Spracherkennung.

## [0.9.2] - 2026-12-16

- **Hangar-Ansicht in OrbitDesk Web (#98, Zielbild aus dem Antigravity-Chat, eigenes Sci-Fi-Design):** Die
  Seite `/leitwarte` ist neu aufgebaut. Hintergrund (Canvas, gedrosselt auf ~30 Bilder/s, ruht bei verdecktem
  Fenster) ist eine Hangarhalle aus Sicht des Pults: Decke mit Lichtern, Wände, Boden mit Leitlichtern, hinten
  das Tor mit Plasma-Schutzfeld und Blick hinaus in den Orbit; unten links die Startrampe, unten rechts das
  Landedeck, unter der Glasscheibe das Pult. Jeder Worktree ist ein Shuttle (Leuchtstreifen und Triebwerk in der
  Farbe des Master-Harness seines Themas), eine Bahn je Projekt. Neue Worktrees durchlaufen die Startprozedur
  (Rampe → durch die Halle → durchs Feld hinaus), ohne PR fliegen sie im Orbit, mit PR am Plasmafeld, das
  zugleich der CI-Schild ist (CI läuft: wartet davor; rot: dreht eine Runde; grün: frei zur Landung); gemergt
  folgt die Landeprozedur aufs Landedeck, wo das Shuttle gedimmt parkt (noch aufräumen). Beim Durchflug blitzt
  das Feld auf, die Leitlichter laufen. Steht sein Harness im Limit, bleibt das Shuttle stehen und blinkt rot.
  Liegen offene Aufträge bereit, wartet ein graues Shuttle auf der Rampe. Beim ersten Laden steht jedes Shuttle
  sofort an seinem Ort. `/leitwarte?probeflug` zeigt einen Probeflug in Schleife (Start → Orbit → Schild →
  Landung), `?probeflug=0.05` hält ihn an einer Stelle an. Vorne die durchscheinende Anzeige: Energieleiste (Kontingente der vier Harnesses mit
  Prozent und Reset), Flotten-Baum (Filter), unten Mitte die Glasscheibe mit den Spalten Aufträge (nach Projekt
  gruppiert) → Im Flug → Schildcheck (mit CI-Stand) → Gelandet, rechts der Orbi-Bordcomputer mit Zeitstempeln,
  Hinweisen, Harness-Wechseln und drei Schnellknöpfen (laufende Missionen, Treibstoff, was wartet). Die
  Querleiste unten und der 3D-Kosmos entfallen.
- **Board-Daten dafür:** `leitwarte_daten.kontingente_lesen` (aus `kaskade.alle_verfuegbarkeiten`, Zustand in
  Großbuchstaben), `gelandet_lesen` (letzte 12 gemergte PRs, eigener Cache-Schlüssel), `ci_zustand` (aus
  `statusCheckRollup`: rot/laeuft/gruen) im Feld `ci` jedes PR. `board_daten(kontingent_fn=…, gelandet=True)`
  liefert `kontingente` und `gelandet`; der Webserver nutzt beides, ohne Angabe bleibt das Board wie bisher.
  Sensible Projekte bleiben auch bei `gelandet` außen vor.
- **Start nur mit der Weboberfläche:** `orbitdesk.cmd` startet den Tray und `python -m
  master_schalter.leitwarte_start` (öffnet OrbitDesk Web im App-Fenster) statt des alten Übersichtsfensters; das
  bleibt per Tray-Rechtsklick „Übersicht …“ erreichbar.

## [0.9.1] - 2026-12-16

- **Board sofort statt „lädt …“ (#96, 15.12.2026):** Gemessen brauchte jede `/api/board`-Anfrage rund 8 s
  (Themen-Status 5,7 s, `gh pr`/`gh issue` je ~1,4 s). Neu: `leitwarte_daten.Vorhalter` hält den letzten
  Datensatz im Server vor; jede Anfrage bekommt ihn sofort (Feld `stand_alter_s`), ein Stand älter als 20 s
  wird in einem Hintergrund-Faden erneuert (nie zwei Läufe zugleich, ein Fehler lässt den alten Stand stehen).
  `masterwechsel web` wärmt beim Start vor; nur der allererste Abruf wartet. Gilt nur für das echte Board —
  ein übergebenes `board_fn` (Tests) bleibt unverändert.

## [0.9.0] - 2026-12-15

- **OrbitDesk Web per Klick, im eigenen App-Fenster (15.12.2026, Übernahme aus dem Antigravity-Chat):** Neuer Knopf
  „🌐 OrbitDesk Web“ in der Übersicht; im Tray ist „🌐 OrbitDesk Web …“ jetzt der **Linksklick**, „Übersicht …“
  (altes Fenster) bleibt im Rechtsklick-Menü. `leitwarte_start.oeffnen` startet bei Bedarf den Webserver
  (`masterwechsel web`, Port 8765, Loopback) und öffnet `/leitwarte` in Edge oder Chrome mit `--app=` (eigenes
  Fenster ohne Adresszeile; sonst Standardbrowser). Anmeldung ohne Token-Abtippen: ein Einmal-Code (nur
  SHA-256-Hash im Datenordner, 60 s, jeder Einlöseversuch verbraucht ihn; das Einlösen beansprucht die Datei
  per atomarer Umbenennung, sodass gleichzeitige Anfragen ihn höchstens einmal einlösen) steht im Fragment `#code=…`; die Seite
  tauscht ihn per `POST /api/anmelden` (nur von 127.0.0.1/::1, Origin-Prüfung) gegen das Token und entfernt das
  Fragment sofort aus der Adresszeile. Die Seite heißt jetzt „OrbitDesk <Version>“.

- **Sichtbare Texte heißen OrbitDesk statt „Master-Schalter“ (15.12.2026):** Hook-Einleitung in Claude- und
  Antigravity-Chats jetzt „Nachricht von OrbitDesk:“ (`claude_hook.EINLEITUNG`, `agy_hook.EINLEITUNG`,
  `agy_senden`), dazu Hinweis- und Fenstertitel (`assistent`, `claude_hook.FILE_CHANGED_HINWEIS`, `rueckgabe`,
  `uebersicht`), Modul-Docstrings, `STATUS.md` und die Prüfkreis-Doku. Unverändert bleiben technische Namen:
  Ordner `master-schalter/`, Paket `master_schalter`, CLI `masterwechsel`, Skill-Namen, Datenordner
  `~/.master-schalter` und `MASTER_SCHALTER_DATEN`, Themen-ID `master-schalter` sowie die Verknüpfungen
  `Master-Schalter.lnk`/`Master-Schalter-Leiste.lnk`. Ältere Changelog-Einträge bleiben als Verlauf stehen.

- **Master folgt der aktiven Sitzung (Issue #265, Teil von #106):** Ist `master_folgt_sitzung` aktiv (Orbi-Menü
  „Master folgt Sitzung“, Standard aus), wird der Harness der jüngsten bestätigten „arbeitet“-Sitzung eines
  Themas automatisch Master. Nur Register-Belege binnen 5 Minuten zählen; mehrere verschiedene Werkzeuge gelten
  als unklar, sensible Themen bleiben bei Hermes, offene Wechselvorgänge blockieren. Der Wechsel läuft als ein
  `modi.master_setzen_wenn` unter der Themensperre, protokolliert (`master_folgt`) und merkt alt/neu samt
  Profil-Hash; „Letzten Automatikwechsel rückgängig“ setzt nur bei unverändertem Profil zurück. Takt: höchstens
  alle 60 s aus der Leiste.

- **Orbi proaktiv (W6, Issue #421, Teil von #383):** Neues Modul `orbi_proaktiv.py` sammelt Hinweise ohne Nachfrage:
  Harness im Limit (mit Rücksetzzeit), nahe der Kaskadenschwelle (15 Punkte darunter) oder Claude ohne frische
  Messung (dann übergibt die Kaskade nicht); gebundene Chats mit Rückfrage/„wartet auf dich“ vor reinen
  Fertig-Meldungen (sensible Themen nur ohne Inhalt, wie bisher in `sprach_zentrale.wartende_chats`); offene PRs, die
  keine Entwürfe sind (nur GitHub-Links). Höchstens 20, wichtigste zuerst, stabile `kennung` je Hinweis; eine
  scheiternde Quelle steht in `fehler`. Ausgabe über `GET /api/orbi/hinweise` (Bearer) und das MCP-Werkzeug
  `orbitdesk_hinweise` (Allowlist, #410). Die Leitwarte fragt alle 60 s ab, zeigt Neues als gelb markierte
  Orbi-Blase und zählt Ungelesenes am 💬-Knopf. Keine Sprachansage am PC.
- **Superagent-Router (W5, Issue #420, Teil von #383):** Neues Modul `superagent.py` wählt für einen Auftrag den
  Harness mit Kapazität: zuerst der fest gesetzte Master, dann die Kaskadenkette der Matrix; nur Harnesses mit
  Zustand `frei` (frische Messung, fail-closed wie die Kaskade) und einem an das Thema gebundenen Chat. Sensible
  Themen bleiben exklusiv bei Hermes. Neue Orbi-Werkzeuge: `delegieren_vorschau(thema)` (lesend: wohin ginge ein
  Auftrag und warum) und `auftrag_delegieren(thema, nachricht)` (ändernd, erst nach „ja“; die Wahl fällt bei der
  Ausführung). Über `orbitdesk_orbi` (MCP/HTTP, #410) auch vom Handy nutzbar.
- **Orbi-Stimmenwahl: Klaus (Standard), Sadaltager, Erinome (Issue #154):** Die Stimme kommt jetzt aus
  `einstellungen.json` (`orbi_stimme`) und ist im Menü `⚙ Werkzeuge ▾ ▸ Orbi-Einstellungen ▸ Stimme` wählbar.
  Klaus bleibt Standard und unverändert (`microsoft/mai-voice-2-flash`, `de-DE-Klaus:MAI-Voice-2`); Sadaltager
  und Erinome laufen über `google/gemini-3.8-flash-lite-tts` (PCM 24 kHz, 16 Bit, mono — derselbe Ausgabeweg).
  Beide TTS-Aufrufe tragen jetzt `provider: {"zdr": true}`; der Cache heißt `<stimme>_<hash>.pcm` bzw. `.mp3`.
  Der Personal AI Agent bleibt bei Klaus.
- **Aktivität je gebundenem Chat, auch für Codex (Issue #231, Teil von #106):** Die Übersicht nennt je Chat
  „arbeitet“, „ruht“ oder „unbekannt“ mit Uhrzeit. Claude und Antigravity liefern den Zustand über ihr
  Hook-Register; Codex hatte keine Quelle und stand als „gebunden“. Neu liest `codex_aktivitaet.py` die
  technischen Lebenszyklus-Ereignisse im Rollout des bestätigten Paars (`task_started`, `task_complete`,
  `turn_aborted`) — nur die letzten 2 MiB, ohne Chattexte. Ein `task_started` zählt nur fünf Minuten nach der
  letzten Dateiänderung als „arbeitet“; ein fehlendes Stop-Ereignis ist kein Ruhenachweis. Die Codex-Zeile
  kommt jetzt allein aus `paare.json` (die Chat-Zuordnung führt Codex nicht).

- **Statuskreis hält die Themensperre nicht mehr (Issue #417, Teil von #229):** Die Statussuche liest das Rollout
  des Zielchats jetzt ohne Themensperre; gespeichert wird nur, wenn Vorgang und Beleg seit dem Lesen unverändert
  sind (Vergleich-und-Setzen). Auch der ACK-Pfad (`ack.pruefen`) läuft außerhalb der Sperre (`_ack_beleg_holen`);
  unter der Sperre prüft `_automatik_beleg_ok` nur noch frische Zuordnung, Besitzmarke und die Übereinstimmung
  von Vorgang, Thread und Versandzeit. Gemessen bei 191,4 MiB: `ack.aktivierungszeiten` 18,8 s, `ack.pruefen`
  1,5 s — die Warteseite der Sperre gibt nach 1,0 s auf. Neuer synchronisierter Test
  `test_ack_suche_gibt_thema_waehrend_protokoll_laeuft_frei`; die zwei Abnahmetests zum Statuskreis laufen mit.

- **MCP über HTTP für Handy und Personal AI Agent (Issue #410, Teil von #350/#383):** Der MCP-Server ist zusätzlich
  als `POST /api/mcp` im geschützten Webserver erreichbar (JSON-RPC wie MCP Streamable HTTP, Bearer-Token,
  Host-Allowlist, Loopback/Tailscale; Notifications ohne `id` → `202`). Fernzugriff nur über die Allowlist
  `mcp_server.FERN_ERLAUBT`: status, goal_lesen, kosten_status, entscheidung_einreichen/status, ansage_sortieren,
  neu `orbitdesk_board` (Leitwarten-Daten) und `orbitdesk_orbi` (Orbi-Eingang, Pläne erst nach „ja“).
  `orbitdesk_chat_wecken` und `orbitdesk_goal_aktualisieren` bleiben dem lokalen stdio-Server vorbehalten; über
  HTTP zeigt `tools/list` nur die erlaubten Werkzeuge.
- **Orbi am PC: Telefonmodus, Orbi hört sich nicht mehr selbst (Issue #409, Epic #383 W4):** Gegenstück zu #377
  im Personal AI Agent. Laut `orbi.log` dauerte eine Äußerung 63 s mit 1040 Zeichen. `FullDuplexVoicePipeline`
  misst jetzt in den ersten 200 ms jeder Sprechphase (`ECHO_ANLAUF_CHUNKS`) das Echo der eigenen Stimme. Danach
  braucht ein Barge-In `max(barge_in_threshold, Median-Echo × 2)`, Pegel darunter fließen weiter in die Messung
  (höchstens 150 Chunks). Nach dem Sprechende und nach der Quittung startet 0,5 s lang keine neue Aufnahme
  (`ECHO_NACHLAUF_S`), eine laufende Aufnahme nach Barge-In läuft weiter. Die zwei Barge-In-Tests in
  `test_sprach_agent.py` speisen dafür zuerst die 200-ms-Messphase ein.

- **Leitwarte W3: Orbi-Seitenchat mit sichtbarem Log (Issue #407, Epic #383):** Knopf „💬 Orbi“ in `/leitwarte`
  öffnet einen Chat. `POST /api/orbi/frage` nutzt denselben Eingang wie Sprache und Übersicht
  (`orbi_sitzung.antworten`: Datenschutz-Sperre, lokale Lesebefehle, Planer nur nach „ja“). Unter jeder Antwort
  stehen Weg (lokal gelesen/Planer/Bestätigung/Sperre/Sprachmodell) und Werkzeugschritte, ohne Argumente. Der
  Reiter „Log“ zeigt über `GET /api/orbi/verlauf` die letzten 40 Orbi-Traces aller Wege (auch Sprache), mit
  Provider, Modell, Ergebnis, Werkzeug und Zeiten, ohne Wortlaut. Der Verlauf gilt je Webserver-Prozess. Neues
  Modul `leitwarte_orbi.py`, Bearer/Origin/8-KB-Schutz wie die übrigen POST-Routen. Die Legende steht jetzt unten
  rechts.

- **Leitwarte W2: 3D-Kosmos `/leitwarte` (Issue #402, Epic #383):** Neue Seite im geschützten Webserver
  (`leitwarte_ui.py`, Skript `/leitwarte.js`, CSP `script-src 'self'`, kein CDN, nur `textContent`). Eigene
  Canvas-3D-Projektion: Themen/Projekte als Planeten (Farbe = zuerst genannter Master-Harness), Worktrees und
  PRs als Monde (Entwürfe grau), offene Issues als Gürtel, Puls bei aktivem Thema. Ziehen dreht, Mausrad zoomt,
  Klick fliegt hin und zeigt Details (Master, Worktrees, PRs mit GitHub-Link, Harness-Wechsel des Themas);
  Leiste mit den letzten 25 Wechseln, Aktualisierung alle 30 s. `/api/board` liefert dafür jetzt `url` für PRs
  und Issues (nur `https://github.com/…`).
- Die mobile Statusroute liefert wieder die Themen und Kontingente der Desktop-Aufnahme. Der Personal AI Agent erhält die Aktivitäten für die Sprachausgabe. Geschützte Themen erscheinen nur in der Gesamtzahl.

- **Orbi bleibt nicht mehr stumm bei leerer Gemini-Antwort (Issue #387):** Laut `orbi_traces.jsonl` lieferte
  `gemini-4-hydrogen` im Frageweg nur `ergebnis=leer`; Orbi sagte „Ich schau nach.“ und schwieg dann.
  `orbi_brain.aufrufen` nimmt bei leerer Gemini-Antwort im selben Zug einmal die nächste Route (OpenAI bzw.
  OpenRouter) – ohne Kontingent-Sperre, `ersatz_grund` nennt „Gemini-Antwort leer“. Leere Antworten
  protokollieren `finish_reason` als Warnung, damit die Ursache auf Gemini-Seite belegbar wird.

- **Leitwarte W1: Datenquelle `/api/board` (Issue #384, Epic #383):** Neues Modul `leitwarte_daten.py`
  bündelt Themen, Worktrees (nur Ordnername, Branch, Projekt; nie der Pfad), offene PRs und Issues
  (`gh`, 60 s Cache) sowie die Harness-Wechsel je Thema aus `protokoll.jsonl` (Zeitachse: angelegt,
  kaskade_ausgeloest, rolle_gesetzt, gesendet, bestaetigt, verworfen; höchstens 200). Worktrees und PRs
  sensibler Projekte (auch Branch-Kürzel `personal-ai`) erscheinen nur als `sensibel_anzahl`. Fällt eine
  Quelle aus, steht sie in `fehler`, die übrigen Quellen kommen trotzdem. Route `/api/board` im
  `mobile_server` mit demselben Bearer-Schutz wie `/api/status`.
- Automatische Codex-Übergaben zeigen in Themenübersicht, Wechselmenü und Wechselfenster,
  ob die Nachricht eingereiht oder im Zielchat angekommen ist und ob Übernahme und Arbeitsbeginn
  belegt sind. Der Kreis für Arbeitsbeginn setzt ein passendes `START` nach dem `ACK` voraus.

- Codex-Übergaben mit gescheitertem Resume erscheinen als „Nachricht eingereiht · wartet auf Weckung“.
  Beide Automatikwege behalten den ursprünglichen Vorgang. Nach 60 Sekunden ohne Bestätigung erscheint
  „Weckung unbestätigt“. Eine passende späte Quittung bleibt bei unveränderter Besitzmarke wirksam.

- **Einheitliches Herkunfts-Präfix (`:OrbitDesk` / `:ExamTrainer`), Hop-Kette & `--as-user`-Fallback (Issue #324):**
  - `agy_senden.nachricht_senden` unterstützt jetzt optional `als_user=True` (inkl. `--model=...`) gemäß
    `language_server.exe agentapi send-message --help` (`--as-user` ist dort offiziell auf Sidecars beschränkt)
    mit automatischem Fallback auf den regulären `send-message`-Aufruf, falls kein Sidecar-Kontext vorliegt.
  - `chat_nachricht.py` ergänzt `kurz_id`, `hops_extrahieren`, `herkunft_kopfzeile` und `nachricht_mit_herkunft`
    (einheitliches Präfix `:<Quelle>`, gekürzte 4-Zeichen-ID, Ziel-Harness + Thema, Zeitstempel und lückenlose
    `Kette: ExamTrainer → Codex → Antigravity → …` ohne sensible Inhalte/Tokens) sowie optionale Integration in
    `chat_nachricht.senden(...)` über alle 4 Harnesses (`agy`, `codex`, `claude`, `hermes`).
  - Tests in `tests/test_hop_kette.py` und Zuordnung in `scripts/testbereiche.py`.
- **OrbitDesk-Übersicht: richtige Harness-Namen und kompakter Kopf (Issue #326, Teil a):**
  - Die Kontingent-Karten heißen **Claude Code**, **Codex** und **Antigravity** (`uebersicht.ABO_ANZEIGENAME`, getrennt vom
    internen Messdaten-Schlüssel `Claude`/`Codex`/`Gemini` in `ABOS_DEF`). „Argon“ erscheint nirgends mehr in der Anzeige:
    Die Messdaten-Fenster „Argon Woche“ zeigt die Karte als **„Gemini Woche“** (Kartenkopf: „Gemini Woche: OK/Limit/…“); die
    Karte hat damit vier statt fünf Zeilen, das bisherige optionale Messfenster „Gemini Woche“ entfällt dort. Die Balken
    werden nach Fenstername zugeordnet (`Fenster._balken_fuer`). In den Limit-Dialogen übersetzt `uebersicht.anzeige_text`
    „Argon …“ nur für die Anzeige (z. B. „Gemini-Wochenlimit“); Messdaten, JSON-Schlüssel, `signale.py`, `kaskade.py` und
    `automatik.py` bleiben unverändert.
  - `anzeige.MASTER_NAMEN`: `claude` heißt jetzt „Claude Code“ (Taskleisten-Menü, Master-Zeilen, Wechselmeldungen,
    `masterwechsel`-Ausgaben); im Dialog „Thema anlegen“ steht „Claude Code“ statt „Claude“ (gleiche gespeicherten Werte).
  - Die Kopfleiste über den Reitern enthält die Bedienelemente „Wächter:“, „Brain:“, „Fokus:“ und „🔒 Sensibel“ nicht mehr.
    Sie stehen im Menü `⚙ Werkzeuge ▾` ▸ **Orbi-Einstellungen**: „Proaktive Hinweise“ (Stumm/Banner/Voice), „Orbi-Modell“,
    „Nur ein Thema beobachten“ (Themenliste, folgt dem Snapshot) und „Sensibel-Modus (nur Hermes)“ – mit denselben Variablen,
    Handlern und `anzeige.*_lesen/setzen`-Funktionen wie zuvor.
  - Tests: neue Tests in `tests/test_uebersicht.py`; angepasst wurden `test_gemini_karte_zeigt_argon_ruecksetzzeit_oben_rechts`,
    `test_gemini_karte_ohne_ruecksetzzeit_schaetzt_nichts`, der frühere Fünf-Fenster-Test (jetzt vier Fenster, ohne „Argon“),
    `test_m2a_gemini_karte_blendet_unbekannte_wochenzeilen_aus_und_wieder_ein`, in `tests/test_leiste.py` vier Tests und in
    `tests/test_anzeige.py` zwei Tests („Claude“ → „Claude Code“) sowie `tests/test_limits_monitor.py` (unbekannte Zeile jetzt „GPT/Claude Woche“).
    Weil `anzeige.MASTER_NAMEN["claude"]` jetzt „Claude Code“ lautet, erwarten zusätzlich `tests/test_fenster.py` (1),
    `tests/test_fenster_modell.py` (5), `tests/test_pruefer_wahl.py` (1 Parameterfall) und `tests/test_uebersicht_auswahl.py`
    (1 Parameterfall) „Claude Code“. Noch offen (gespeicherte Werte, eigene Migration): „Argon (Antigravity)“ in der
    Matrix-Auswahl, Rotationstexte und „Argon-Status“ in Sprachberichten.
- **Toter Vorbesitzer blockiert die Kaskade nicht mehr (Issue #285, Schritt 1):**
  - `automatik.uebergabepunkt(..., ohne_altersgrenze_ab=)` und `abgabe_nachweis.pruefen(..., ohne_altersgrenze_ab=)`:
    Nur bei einer Kopfzeile älter als 2 h ersetzt der Parameter die 2-h-Grenze durch „Kopfzeit nach Besitzbeginn und nicht
    in der Zukunft“; sonst VERALTET. `bereit=ja`, `vor` und Commit-Prüfung bleiben. Neu: `kopf_commit_passt(..., sauber_pflicht=True)`
    prüft den getrackten Arbeitsbaum der Themenpfade auch beim exakten Präfix-Treffer (fail-closed ohne Thema/Repo).
  - Der Nachweis trägt bei genutzter Ausnahme `ausnahme_alter: true` und `besitz_zeit`; `assistent_vorgaenge` erlaubt
    beide Felder nur gemeinsam (`NACHWEIS_AUSNAHME_FELDER`), `assistent._automatik_punkt_ok` prüft mit dieser Ausnahme nur, wenn
    der gespeicherte Nachweis sie trägt.
  - Kaskade: `KaskadeKandidat.vorbesitzer_limit` (2a). `_kandidat_ausfuehren` prüft vor Vorabprüfung, Chatanlage und
    Reservierung frisch, ob der Besitzer weiter im Limit ist, liest den Besitzbeginn (`besitz.besitzzeit`) und reicht ihn an alle
    Übergabepunkt-/Nachweisprüfungen weiter; Protokollzeile `uebergabepunkt_alt`.
  - 2a ohne freies Ziel ergibt einen Blocker `kein_freies_ziel` (Grund je Harness), der nie ausgeführt wird.
  - `kaskade-pruefen --trocken` führt dieselbe Vorabprüfung aus und meldet „Vorprüfung ok (…)“ statt „bereit (…)“, bei
    genutzter Ausnahme mit Zusatz „Kopfzeile alt – Ausnahme toter Vorbesitzer“.
  - Angepasster Bestandstest: `test_kaskade_fehlende_oder_veraltete_messwerte_blockieren_fail_closed` erwartet bei
    Claude-Messung fehlt/veraltet (Codex im Limit) nun den sichtbaren Blocker statt einer leeren Liste.
  - `besitz.besitzzeit()` liest den Besitzbeginn streng: `<Rolle> <Zeit> …` (auch `codex <Zeit> assistent …` des
    Wechselassistenten), beim Alt-Format `codex <Vorgang-ID> <Zeit>` die dritte Spalte; Reservierung/unlesbar ergibt `None`.
  - Tests: neu `tests/test_toter_vorbesitzer.py`.
  - Nachbesserungen (Commit `46d06cb7`): Besitzphase wird unter der Sperre erneut geprüft (bei Änderung: „Besitz geändert (neue Besitzphase)“); frische Messungen nutzen aktuelle Uhr und Lauf-Schwelle (`_frisch_fuer(..., schwelle=, uhr=)`); `uebergabepunkt` weist Kopfzeilen aus der Zukunft ab. Neue Tests decken Neustart-Fortsetzung, neue Besitzphase, Uhr/Schwelle und Zukunftszeit ab.
- **Quittung des Zielchats steht im Protokoll (Issue #345):** `assistent_vorgaenge.quittieren(..., "neu")` schreibt bei
  Zielen außer Codex (Antigravity, Claude, Hermes) nach dem Setzen von `bestaetigt` die Zeile `bestaetigt` / „Quittung des
  Zielchats“ in `protokoll.jsonl`. Bisher stand dort nur `im_postfach`, obwohl der Vorgang bestätigt war (Befund: die
  automatischen Übergaben codex→agy vom 09.12.). Der Codex-Pfad protokolliert wie bisher „Zielchat-Beleg“.
  Test: `test_quittieren_neu_schreibt_bestaetigt_ins_protokoll` (hermes, agy, claude).
- **Orbi beantwortet „Welche Chats arbeiten gerade?“ richtig (Issue #327):**
  - Ruhigere Ansage sensibler Themen: Der proaktive Wächter meldet nur noch „<Thema> in <Harness> ist fertig und wartet
    auf dich.“ (`proaktiv_waechter._fertig_meldung`), ohne „wartet auf Rückmeldung in Hermes“; der Bericht „was hängt“
    (`sprach_zentrale`) entsprechend „<Thema> (<Harness>): wartet auf dich“. Inhalte sensibler Themen werden weiter nie
    gelesen; der Hinweis beim ausdrücklichen Vorlesen (`chat_inspektor._sensible_status_meldung`) bleibt. Angepasster
    Bestandstest: `test_proaktiv_waechter_einmal_pro_runde_kein_spam_und_voice_guard` erwartet die ruhige Meldung.
  - Ursache: `ChatVorschlag.thema` ist bei Claude-Sitzungen nur der bereinigte Statusdateiname (die Sitzungs-UUID), bei den
    übrigen Harnessen ein Slug des Chattitels; `chat_inspektor.wer_rechnet_gerade` gab ihn als `thema` weiter, sodass Orbi
    eine UUID als „Thema“ vorlas.
  - `wer_rechnet_gerade` liefert im Feld `thema` jetzt nur ein zugeordnetes Thema (`zuordnung.json`, Codex über `paare.json`,
    ersatzweise ein registriertes Thema); sonst `""`. Berichte (`welche_chats_arbeiten_bericht`, `wer_arbeitet_gerade_bericht`,
    `lage_bericht`, `was_laeuft_wo`) sagen dann „Claude Code ohne zugeordnetes Thema“. In diesen Anzeige- und Sprachtexten heißt
    der Harness „Claude Code“ (nicht „Claude“); das Feld `harness` der Datenstruktur bleibt „Claude“.
  - `orbi_sitzung.antworten` schreibt je Anfrage genau ein `orbi.log`-Ereignis `weg` (`art`, `intent`, `zeichen`; kein
    Wortlaut). Den Lesebefehl-Namen liefert die neue `sprach_agent.lesebefehl_name`; `ist_lokaler_lesebefehl` bleibt unverändert.
  - `sprach_agent.kontext_bauen` enthält zusätzlich je rechnendem bzw. in den letzten 24 Stunden aktivem Chat eine Zeile
    (Harness, Thema, Master, Alter; höchstens 12 Zeilen, ohne Titel und Kennung, Regel G9).
  - Tests: `tests/test_orbi_chats_aktiv.py`.

## [0.8.0] - 2026-12-09

- **Sichere MCP- & HTTP-Sortier-Brücke für Sprachansagen (M5b, Issue #316):**
  - `mcp_server.py` ergänzt genau ein neues Tool `orbitdesk_ansage_sortieren(text, als_karten=True)` (streng
    `erlaube_sensibel=False`, legt Vorschläge ins Decision Deck ab und führt niemals selbst Aktionen aus; ein
    Bestätigungs- oder Ausführungs-Tool im Agenten-MCP gibt es ausdrücklich nicht).
  - `mobile_server.py` ergänzt den geschützten Endpunkt `POST /api/ansage/sortieren` (mit Bearer-Auth, Host-/Origin-
    Prüfung und 8-KB-Limit) für die Personal-AI-/Handy-VPN-Brücke.
  - Tests in `tests/test_mcp_server.py` und `tests/test_mobile_server.py`.

- **Orbi Sprach-Sortierer & Multi-Harness-Verteiler (`orbi_sortierer.py`) (M5a, Issue #315):**
  - Neues Modul `orbi_sortierer.py`: zerlegt freie gemischte Sprachansagen (max. 4000 Zeichen, max. 10 Elemente)
    deterministisch (plus optional injizierbare, streng schema-validierte LLM-Vorsortierung) in `goal_setzen`,
    `auftrag_an_chat` oder `unklar` (Rückfrage statt Raten).
  - Sicherheits- und Datenschutzgrenzen (fail-closed): sensible Themen/Kontexte werden bei `erlaube_sensibel=False`
    (Standard) sofort abgelehnt (auch auf LLM-Ausgaben) und sonst hart an `hermes` gepinnt; `als_entscheidungskarten`
    legt Vorschläge im Decision Deck ab, ohne etwas auszuführen; `vorschlag_ausfuehren` bricht ohne ausdrückliche
    Freigabe (`bestaetigt=True`) immer ab.
  - Tests in `tests/test_orbi_sortierer.py` (automatisch im Bereich `orbi` über `test_orbi_*.py`).

- **Mobile-First Touch-Wisch-Oberfläche (`mobile_ui.py`) (M4b, Issue #313):**
  - Neues Modul `mobile_ui.py` (`render_html()` + `render_js()` über `/app.js`, null externe CDNs, voll kompatibel mit
    `Content-Security-Policy: script-src 'self'`): Dark-Mode Touch-Oberfläche mit Daumen-Navigation (**Karten (N)** &
    **Übersicht**), echtem Pointer-/Touch-Dragging (`touch-action: none`, Neigung & Overlay für `✓ JA`, `✗ NEIN`,
    `✎ ANDERS`, `⏭ SPÄTER`), Tap-Knöpfen, Tastenkürzeln (`J/N/A/S`) und Inline-Feedback-Modal.
  - Strenger XSS-Schutz: ausschließlich `textContent`/DOM-Knoten (kein `innerHTML`), doppelte Link-Prüfung
    (`kontext_link_sicher === true` + `https://github.com/`), Token nur in `sessionStorage`.
  - Anbindung als Standard-UI in `mobile_server.py` + HTML/JS-Sicherheits- & Integrationstests in `tests/test_mobile_server.py`.

- **Geschützter lokaler HTTP-API-Server (`mobile_server.py`) & CLI `masterwechsel web` (M4a, Issue #312):**
  - Neues Modul `mobile_server.py` auf Basis von `ThreadingHTTPServer` + eigenem `BaseHTTPRequestHandler` (kein
    Dateisystem-Serving, kein neues Paket): fest verdrahtete Routen `/`, `/app.js`, `/api/status`,
    `/api/entscheidungen`, `/api/entscheidungen/<id>/antworten` und `/api/entscheidungen/<id>/spaeter`.
  - Sicherheitsgrenzen (fail-closed): `host_pruefen` erlaubt ausschließlich Loopback (`127.0.0.1`, `::1`, `localhost`)
    oder private/VPN-Einzel-IPs (RFC 1918, Tailscale `100.64.0.0/10`, ULA) und lehnt `0.0.0.0`/`::`/öffentliche IPs ab;
    256-Bit-Bearer-Token (`mobile-token.json`, `0o600`, `hmac.compare_digest`), `Host`-Header-Allowlist, `Origin`/`Referer`-Check,
    `Content-Type: application/json`, 8-KB-Body-Limit (`413`), `^[a-f0-9]{32}$`-ID-Check (`400`), `409 Conflict` bei
    bereits entschiedener Karte, CSP `script-src 'self'` und strikter Ausschluss sensibler Themen.
  - Neuer CLI-Befehl `masterwechsel web [--host 127.0.0.1] [--port 8765] [--token-anzeigen]`.
  - Tests in `tests/test_mobile_server.py` und Zuordnung in `scripts/testbereiche.py`.

- **Desktop Decision-Deck-Reiter „Entscheidungen (N)“ (M3c, Issue #309):**
  - Neues Modul `entscheidungs_deck.py` (`EntscheidungsDeckPanel(ttk.Frame)`): stellt offene nicht-sensible
    Entscheidungskarten nacheinander nach dem Tinder-/Decision-Deck-Prinzip dar (`Thema`, `Kategorie`, farbcodierte
    `Risiko`-Pille, `Was`, `Warum`, `Unverändert`, `Vorschlag`, sicherer GitHub-Kontext-Link nur bei
    `kontext_ref_ist_sicherer_link(ref)`).
  - Aktionsknöpfe und Tastenkürzel: `✓ Ja [J]`, `✗ Nein [N]`, `✎ Anders … [A]` (mit Pflicht-Feedback-Dialog),
    `⏭ Später [S]` (schiebt Karte ans Stapelende, bleibt offen) sowie asynchrone Best-Effort-Rückmeldung an den
    Absender-Chat (`antwort_zustellen`) im Hintergrund-Thread.
  - Integration als 3. Haupt-Reiter **`Entscheidungen (N)`** mit Live-Zähler in `uebersicht.py` (`haupt_reiter`).
  - GUI-Tests in `tests/test_entscheidungs_deck.py` und aktualisierter Notebook-Test in `tests/test_uebersicht.py`.

- **Sichere MCP-Tools für Entscheidungskarten (M3b, Issue #308):**
  - `mcp_server.py` ergänzt genau zwei neue MCP-Tools: `orbitdesk_entscheidung_einreichen` (streng fail-closed mit
    `erlaube_sensibel=False`, gibt `karte_id` und einmaliges `abruf_token` zurück – niemals `abruf_token_hash`) und
    `orbitdesk_entscheidung_status(karte_id, abruf_token)` (konstantzeitige Token-Prüfung, bei ungültigem Token oder
    sensiblem Thema stets `{"gefunden": False}`).
  - Sicherheitsgrenze: ausdrücklich **kein** `antworten`- oder `spaeter`-Tool im Agenten-MCP.
  - Lifecycle- und Sicherheitstests in `tests/test_mcp_server.py`.

- **Entscheidungskarten-Speicher (`entscheidungen.py`) & sichere CLI (M3a, Issue #302):**
  - Neues Modul `entscheidungen.py` für strukturierte Entscheidungskarten (Tinder-/Decision-Deck-Prinzip:
    `Was`, `Warum`, `Unverändert`, `Risiko`, `Vorschlag`, optional `kontext_ref` und `absender_werkzeug`) mit
    atomarer Persistenz in `<daten_ordner>/entscheidungen.json` unter `zustand.sperre()`.
  - Sicherheits- und Datenschutzgrenzen (fail-closed): sensible Themen werden beim Einreichen (`erlaube_sensibel=False`)
    und Lesen (`inkl_sensibel=False`) standardmäßig ausgeschlossen; keine Chat-Kennungen in der JSON-Datei;
    256-Bit-`abruf_token` nur einmalig beim Einreichen zurückgegeben und ausschließlich als SHA-256-Hash gespeichert
    (`als_oeffentliches_dict()` schließt `abruf_token_hash` strikt aus); `kontext_ref_ist_sicherer_link` erlaubt
    klickbare Links nur für `https://github.com/...`; Geheimnis- und Steuerzeichen-Filter sowie Maximalgrenzen
    (20 offene Karten/Thema, 100 gesamt).
  - Neue CLI-Unterbefehle `masterwechsel entscheidung liste|einreichen|antworten|spaeter`: `einreichen` hat kein
    `--sensibel`-Flag; `antworten` und `spaeter` erfordern zwingend ein interaktives Terminal (TTY) plus
    ausdrückliche `j`/`ja`-Bestätigung (Non-TTY bricht mit Exit 1 ab).
  - Tests in `tests/test_entscheidungen.py` und Zuordnung in `scripts/testbereiche.py`.

- **Klartext-Übergabephasen & „Jetzt zu tun“-Aktionsstreifen mit Datenschutz-Zähler (M2c, Issue #300):**
  - `uebersicht_modell._themen_aktivitaet` übersetzt Übergabephasen in Klartext (`Übergabe im Postfach`,
    `Übergabe wird gesendet`, `Übergabe gesendet (Bestätigung offen)`, `Wartet auf Abgabe`, `Übergabe prüfen`;
    Fallback `Übergabe offen (<phase>)`).
  - Neuer kompakter „Jetzt zu tun“-Aktionsstreifen (`aktions_streifen`) oberhalb des Notebooks, der nur bei
    Handlungsbedarf erscheint (offene Übergaben, Wartemeldungen, neue Chats, aggregierter Datenschutz-Zähler
    `Datenschutz: N Hinweise` ohne Themennamen/Details) und Themen per 1-Klick sicher anspringt (`thema_anspringen`).

- **Haupt-Notebook mit eingebettetem „GitHub & Worktrees“-Reiter & G9-sicheren gebundenen Chats (M2b, Issue #298):**
  - `github_workflow_fenster.WorkflowPanel(ttk.Frame)` als wiederverwendbare Klasse herausgelöst; `WorkflowFenster`
    bleibt als dünner Toplevel-Wrapper 100 % abwärtskompatibel.
  - `uebersicht.Fenster` führt das Haupt-Notebook (`haupt_reiter`) mit den zwei Reitern **`Themen & Steuerung`** und
    **`GitHub & Worktrees`** ein; der GitHub-Reiter lädt beim ersten Öffnen asynchron im Hintergrund-Thread.
  - `uebersicht_modell.gebundene_chats_anzeige` liefert für das Themendetail strikt `(werkzeug_anzeige, zustand, zeit_text)`
    ohne jegliche Kennungszeichen, Chat-Titel oder Dateipfade.
  - `matrix_konfiguration.themen_einstellungen_lesen` nutzt jetzt einheitlich `STANDARD_ROTATION_TEXT`
    (`"Claude ➔ Codex ➔ Antigravity ➔ Hermes"`).

- **Aufgeräumte Grundansicht M2a: kompakte Gemini-Karte, Kaskaden-Rückweg-Status & `Werkzeuge ▾`-Menü (Issue #296):**
  - Die Gemini/Antigravity-Kontingentkarte behält alle 5 Fenster in `ABOS_DEF`, blendet aber unbekannte optionale
    Wochenzeilen (`Gemini Woche`, `GPT/Claude Woche` bei `bekannt=False`) per `_balken_zeile_sichtbar`
    (`.grid_remove()`/`.grid()`) aus und stellt das Layout bei bekannten Messwerten sauber wieder her.
  - Die Kopfleiste zeigt neben dem unveränderten Hauptschalter `Automatik` jetzt eine kompakte Status-Pille für den
    Kaskaden-Rückweg (`Rückweg: an/aus/unbekannt`, gespeist aus `uebersicht_modell.Uebersicht.kaskade_rueckweg`).
  - Die Werkzeugleiste (`zentrale_leiste`) wurde auf die Primäraktionen (`Neue Chats`, `Goals`, `Stände synchronisieren`,
    `Übernehmen`, `Zurücksetzen`) reduziert und bündelt die sekundären Dialoge in `⚙ Werkzeuge ▾` inkl.
    `Kaskaden-Rückweg umschalten …` (mit `frage`-Bestätigungsdialog, Standard Nein) und `Thema löschen …`.

- **Codex-Daemon sicherstellen, damit Übergaben an Codex wirklich starten (Issue #229):**
  - Neues Modul `codex_daemon.py`: `laeuft()` prüft per `codex app-server daemon version` (Rückgabewert 0 = läuft; jede
    Ausnahme = nein), `sicherstellen()` startet bei Bedarf `codex app-server daemon start` und prüft erneut. Wirft nie;
    ein gescheiterter Start blockiert den Versand nicht. Nach einem Erfolg wird prozessweit 60 s lang nicht erneut
    geprüft. Unter Windows läuft der Standardausführer mit `CREATE_NO_WINDOW`.
  - `assistent._codex_senden` hängt `--resume` jetzt **immer** an (Parameter `resume` bleibt, ist wirkungslos); damit
    sendet auch der manuelle Wechselassistent mit `--resume`. Angepasst: `test_argumentliste_mit_resume_nur_fuer_automatische_ziele` und `test_gluecksfall_codex_zu_claude`
    (prüft jetzt sieben Argumente samt `--resume`; auch der Abgabe-Auftrag an den alten Codex-Chat setzt ihn fort).
  - `assistent._codex_senden`, `codex_senden.senden` und `chat_nachricht.senden` (Codex) rufen vor dem echten Transport
    `codex_daemon.sicherstellen()` auf, aber nur ohne übergebenen Test-`transport`.
  - Leiste: `_codex_daemon_pruefen()` läuft im ersten Takt nach dem Start (sofort, über `_codex_takt_pruefen`) und danach alle 5 min im Codex-Takt; protokolliert nur bei
    Zustandswechsel („Codex-Daemon nicht erreichbar …“ / „Codex-Daemon läuft wieder“).
  - Tests: `tests/test_codex_daemon.py`; `tests/conftest.py` ersetzt den Standardausführer für alle Tests durch einen Fake.

- **Monorepo-fähiger Übergabepunkt – fremde Projekt-Commits invalidieren andere Themen nicht (Issue #281, Teil von #106):**
  - `automatik.thema_pfade` liest die Projekt- und `@immer`-Pfade eines Themas streng fail-closed aus
    `.githooks/branch-projekte.txt` (unbekannte `@`-Steuerzeilen, kaputte Zeilen oder mehrdeutige Treffer liefern `None`).
  - `automatik.kopf_commit_passt` prüft zuerst den exakten `HEAD`-Präfix und akzeptiert im Monorepo-Fallback einen
    eindeutigen Vorfahren (`git merge-base`) nur dann, wenn zwischen dem Übergabe-Commit und `HEAD` (`git diff --name-only`)
    sowie im getrackten Arbeitsbaum (`git status --porcelain --untracked-files=no`, mit `:(literal)`-Pathspecs) keine
    Datei der eigenen Projekt- oder `@immer`-Pfade geändert wurde.
  - `automatik.uebergabepunkt`, `abgabe_nachweis.pruefen` (speichert den verifizierten Commit-Hash `gepruefter_head`,
    sodass `abgabe_nachweis.passt()` auch über fremde Monorepo-Commits stabil bleibt) sowie die Aufrufer in
    `kaskade.py`, `automatik.py`, `claude_vorlauf.py`, `rueckgabe.py` und `leiste.py` nutzen die neue Prüfung
    vollständig abwärtskompatibel.

- **Kaskaden-CLI, erweitertes `profil --json` & Datenschutz-Hinweise (Issue #273, Teil von #106):**
  Neue CLI-Unterbefehle in `cli.py`: `masterwechsel kaskade-status [--thema <t>] [--json]` (strikt lesend, G9-frei
  ohne Chat-Kennungen/Titel/Pfade), `masterwechsel kaskade-pruefen [--trocken]` und
  `masterwechsel kaskade-rueckweg [an|aus]`. `masterwechsel profil <thema> --json` bleibt vollständig abwärtskompatibel
  und ergänzt die Felder `aktiver_master`, `kaskade_reihenfolge`, `aufgeloester_worker`,
  `aufgeloester_worker_modell` und `worker_grund`. Zudem geben `kurz.sammeln` (`masterwechsel status`) und
  `uebersicht_modell.aufnehmen` Befunde aus `kaskade.sensible_befunde(...)` sichtbar als Datenschutz-Hinweise aus.

- **Wechsel auf Master `kontingent` erhält aktiven Nicht-Hermes-Besitz (Issue #278, Teil von #106):**
  `modi._umschalten_gesperrt` überschreibt beim Umstellen eines Themas von festem `agy`, `codex` oder `claude` auf
  `master="kontingent"` die bestehende Besitzmarke (`<thema>.master`) nicht mehr mit `claude … modus-reset`, sondern
  erhält sie wörtlich. Dadurch behält die 4-Harness-Kaskade den echten aktiven Master-Besitzer im Blick. Manueller
  `hermes`-Besitz sowie unvollständige Zwischenmarken lösen beim Wechsel auf `kontingent` weiterhin gezielt den
  `modus-reset` auf `claude` aus, damit der manuelle Hermes-Schutz sauber aufgehoben wird.

- **Antigravity-Weckdienst selbstheilend bei veraltetem Server-Port & 45-s-Timeout (Issue #276, Teil von #106):**
  - `agy_senden.TIMEOUT_SEKUNDEN` wurde von 20 s auf 45 s erhöht, damit `agentapi send-message` und `new-conversation`
    unter normaler Windows-Last nicht vorzeitig abbrechen.
  - Neue Funktion `agy_senden.verbindung_auffrischen` ermittelt über `signale._antigravity_server_kandidaten` einen
    per `GetUserStatus` erreichbaren lokalen Language-Server (`127.0.0.1`) und aktualisiert `agy-server.json` atomar.
    `nachricht_senden` und `neues_gespraech` frischen bei fehlender Datei oder Verbindungs-/Ausführungsfehler (niemals
    bei Zeitüberschreitung `unklar`) genau einmal auf und wiederholen nur bei geänderter Adresse bzw. neuem Token.
  - `signale.gemini_messen` hält `agy-server.json` nach einer erfolgreichen Loopback-Messung best-effort aktuell.

- **Postfach vermerkt `im_chat` erst nach dem Verschieben nach `erledigt/` (Issue #233):**
  `postfach._zustellen` verschiebt die Postfachdatei jetzt zuerst nach `erledigt/` und schreibt erst danach
  `phase="im_chat"` bzw. `abgabe_zugestellt` samt Zeitstempel ins Wechselregister. Scheitert das Verschieben
  (`FileNotFoundError` oder sonstiger `OSError`), bleiben Phase und Zeitstempel unverändert (keine verfälschte
  Zeitbasis für den optionalen Rückweg). Scheitert das Vermerken danach (z. B. `SperrFehler`), wird die Datei
  best-effort wieder ins Postfach zurückgelegt.

- **Vier-Harness-Kaskade im Tray-Takt angebunden (Issue #261, Teil von #106):**
  `leiste.Leiste._automatik_ausfuehren` ruft im Automatik-Weg `assistent` jetzt einheitlich `kaskade.lauf()` statt
  `automatik.lauf()` und `agy_automatik.lauf()` auf; im selben Takt entsteht dadurch kein doppelter Übergabevorgang
  über die bisherigen Pfade. Der Altweg (`automatik_weg == alt`) bleibt abwärtskompatibel unverändert. Offene
  Alt-Vorgänge prüft weiterhin `automatik.bestaetigungen_pruefen()`. Fehler in der Automatikprüfung werden mit ihrer
  Fehlerklasse protokolliert und in der Leiste abgefangen. Neue Tests decken den Tray-Takt, künstliche Kontingente bei
  95 % (`codex → claude`), alle 12 zulässigen Richtungen zwischen den vier Harnesses, fehlende/veraltete Messwerte,
  manuell festgelegte Rollen sowie die Trennung von Queue-Annahme (`gesendet`), Bestätigung (`bestaetigt` per ACK) und
  Arbeitsstart (`Übergabebereit: nein` blockiert Folgeübergabe; eigener `START <id>`-Beleg folgt in `#229`) ab. Dabei
  wurde in der `README.md` auch die veraltete Altweg-Angabe zu `agy_automatik` (`kontingent` statt `kontingent oder
  codex`, im Code seit `#209`) codegenau bereinigt.

- **GitHub-Dialog hängt nicht mehr nach unerwartetem Ladefehler (Issue #230):** Der Ladefaden in
  `github_workflow_fenster.WorkflowFenster.neu_laden` fing nur `OSError`, `ValueError` und
  `UebergabeFehler`; jede andere Ausnahme beendete den Faden ohne Eintrag in der Antwortschlange, sodass
  „Aktualisieren“ dauerhaft gesperrt blieb. Jetzt fängt er jede `Exception` und legt weiterhin `None` in die
  Schlange, wodurch der Knopf freigegeben und die bestehende Fehlermeldung angezeigt wird. Ein Regressionstest
  (`test_github_dialog_gibt_nach_unerwartetem_ladefehler_frei`) hält das fest.

- **Sperrtest des Claude-Hooks ohne Lastwackeln (Issue #234):** Der bisherige Vergleich importierte weniger Paketmodule als der Hook und maß dadurch unterschiedliche Startkosten. Der Leerlauf lädt jetzt dieselben Paketmodule; ein Wächtertest prüft die Gleichheit der Importmengen.

- **Kaskade gehärtet (R137, Issue #209):**
  - Eine verwaiste eigene Reservierung (`reserviert <id> <Zeit> vorzustand …` ohne laufenden Vorgang) wird in
    `kaskade_faellige` auf den Vorbesitzer aufgelöst; sensible Themen werden dadurch wieder eingezogen. Mit laufendem
    Vorgang zur Lauf-ID, ohne `vorzustand` oder als Modus-Zwischenmarke bleibt das Thema übersprungen.
  - Eine unlesbare oder beschädigte Budgetdatei (`kosten_budget.budget_status_lesen`) gilt als Budgetstopp
    (`stopp_aktiv=True`). `kaskade.worker_aufloesen` fällt bei Hermes-Limit, Budgetstopp oder nicht prüfbarem Budget
    nicht mehr auf Hermes zurück, sondern liefert `worker=""` (fail-closed).
  - `kaskade._kandidat_ausfuehren` legt einen Antigravity-Chat erst unter der Themensperre an, nach einer frischen
    Zuordnungsprüfung; ein inzwischen gebundener Chat wird weiterverwendet. Das verhindert doppelte Chats bei
    parallelen Läufen.
  - `av.aktualisieren`, `av.phase_gewinnen` und `av.phase_wechseln` nehmen ein optionales `jetzt`; `assistent.py` reicht
    es an die Phasenwechsel durch. Der Rückweg-Cooldown (`_letzter_kaskaden_wechsel`) rechnet wieder über die
    Abschlusszeit `zeit` statt über die Anlagezeit `abgabe_seit`.
  - `automatik.faellige` (alter Pfad) schließt sensible Themen aus.

- **Kaskade: Codex-Einwände 3–6 (Issue #209):**
  - A: `vorgaenge.lesen_streng` liefert nur bei fehlender Datei `[]` und wirft bei unlesbarer Datei, kaputtem JSON,
    Nicht-Liste und ungültigen Einträgen. `kaskade._verwaister_vorbesitz` und `automatik._reservierung_aufloesen`
    nutzen sie und geben eine Reservierung bei nicht prüfbarer Vorgangsliste nie frei (fail-closed).
  - B: `kosten_budget.budget_status_lesen` wertet NaN/±inf bei Limit, Verbrauch oder Warnschwelle wie eine
    beschädigte Datei (`stopp_aktiv=True`). `kaskade.worker_aufloesen` wählt Hermes bei Budgetstopp oder Limit auch
    dann nicht, wenn ein übergebener Stand „frei“ meldet (weder als Master-Folger noch in der Kaskadenschleife).
  - C: `kaskade._kandidat_ausfuehren` legt die Kennung eines neu angelegten Antigravity-Chats vor `bestaetigen` atomar
    als ausstehende Anlage je Thema ab (`agy_anlage_<Hash>.json` im Datenordner) und entfernt sie nach der
    Bestätigung. Ein späterer Lauf bestätigt zuerst diese Kennung; scheitert das, steht Stand `fehler` mit klarem Text
    da und es entsteht kein weiterer Chat. Die Themensperre hält während der Anlage, begrenzt durch das Zeitlimit des
    Antigravity-Aufrufs.
  - D: `assistent.fortsetzen`/`uebergeben` nehmen eine injizierbare `uhr`; die Phase nach dem Transport
    (`gesendet`/`im_postfach`/`fehler`/`unklar`) erhält die Zeit nach dem Transport statt des vorher ermittelten
    `jetzt`. Ohne eingespeistes `jetzt` ist das die echte Uhr, mit eingespeistem bleibt es fest. Der Kaskaden- und
    Automatiklauf reichen die echte Uhr durch, solange `jetzt` nicht eingespeist ist.

- **Kaskade: Restlücken aus Codex-Runde 6 (Issue #209):**
  - `rueckgabe.rueckgabe` liest die Vorgangsliste für die Reservierungs- und die „bereits übergeben“-Prüfung mit
    `vorgaenge.lesen_streng`. Ist sie nicht prüfbar, wird eine Reservierung nicht überschrieben und nichts gesendet
    (Stand `fehler`); bleibt die Reservierung nach der Auflösung bestehen, wird ebenfalls nicht gesendet.
  - Antigravity-Chat-Anlage (`kaskade._kandidat_ausfuehren`): Der Vermerk „Anlage läuft“ (ohne Kennung) steht **vor**
    `chat_anlegen`; scheitert das Schreiben, wird nicht angelegt. Danach Kennung in den Vermerk, `bestaetigen`, Vermerk
    löschen. Vermerk mit Kennung: nur erneut bestätigen. Vermerk ohne Kennung oder unlesbar: keine Neuanlage, Stand
    `fehler` („Antigravity-Chat-Anlage unklar – bitte Zielchat in OrbitDesk zuordnen“). (Seit Runde 7: Liefert
    `chat_anlegen` keine Kennung, bleibt der Vermerk stehen, es gibt keine Neuanlage; aufgelöst wird über eine Zuordnung
    in OrbitDesk.) Eine bestehende Zuordnung (`ziel_chat_fuer`) wird vor allem anderen genutzt und
    löscht einen vorhandenen Vermerk.

- **Kaskade: Restbefunde aus Codex-Runde 7 (Issue #209):**
  - `vorgaenge.aendern` liest streng: Nur eine fehlende Datei gilt als leere Liste; beschädigte Datei, Nicht-Liste
    und ungültige Einträge werfen, und es wird nichts geschrieben. `rueckgabe` übersetzt das in einen Stand `fehler`
    (nichts gesendet), `codex_senden.senden` gibt die Reservierung zurück und meldet `fehler`.
  - Antigravity-Anlage: Liefert `chat_anlegen` keine Kennung (z. B. Zeitlimit), bleibt der Vermerk „Anlage läuft“
    stehen; Stand `fehler` („Antigravity-Chat-Anlage unklar – …“), der nächste Lauf legt nicht neu an. Ein Vermerk mit
    ungültigen UTF-8-Bytes gilt als „unklar“. Ein Fehler beim Löschen des Vermerks wird nur protokolliert und bricht den
    Lauf nicht ab.

- **Kaskade: Regression aus dem strengen `vorgaenge.aendern` (Issue #209, Runde 8):**
  - `wechsel._entwerten` (manueller Rückwechsel) prüft die Vorgangsliste mit `lesen_streng`, **bevor** die erste
    Besitzmarke geschrieben wird; nicht prüfbar ergibt `Ergebnis("fehler")` mit „Vorgangsliste nicht prüfbar –
    Rückwechsel nicht ausgeführt, nichts geändert“, globaler Master und Marken bleiben. Scheitert `aendern` später
    (Wettlauf), werden die bereits geschriebenen Marken per `vergleiche_und_schreibe` auf den Vorzustand zurückgesetzt.
  - `modi.setzen` prüft die Liste vor der Zwischenmarke (`ModusFehler` „Vorgangsliste nicht prüfbar; Arbeitsmodus wurde
    nicht geändert“); kommt der `ValueError` später, wird die frisch geschriebene Zwischenmarke zurückgesetzt und
    derselbe `ModusFehler` geworfen.
  - `automatik` (ACK-Bestätigung) prüft die Liste vor dem Setzen des Masters; nicht prüfbar heißt nicht bestätigen.
    Wird sie erst danach unlesbar, bleibt der Master auf Codex (das ACK war gültig), der Vorgang bleibt offen, es gibt
    einen Protokolleintrag und keinen Absturz.
  - Meldungen: Nur die Vorabprüfung ergibt „Vorgangsliste nicht prüfbar … nichts geändert“; ein späterer Fehler beim
    Entwerten (Besitzmarken, Vorgangsliste) meldet nach dem Rücksetzversuch „Rückwechsel unvollständig – bitte Besitz
    prüfen (<Fehlerklasse>)“. Fehler beim anschließenden Schreiben des globalen Zustands behalten ihre bisherigen
    Meldungen.
  - Grenze: Scheitert in `modi.setzen` nach einem späten Fehler auch das Zurückschreiben der Zwischenmarke, bleibt sie
    stehen, und die Umschaltung muss von Hand wiederholt werden.

- Die Übergabekaskade prüft Master-Regel und Sensibel-Einstufung erneut unter der Themensperre. Eine veraltete
  Auswahl löst keinen Wechsel aus und gibt eine eigene Reservierung wieder frei.

- Automatische Codex-Übergaben prüfen beim Versand und bei der Quittung denselben eindeutigen Zielchat. Profilthemen
  mit einer bestätigten Zuordnung können auch ohne Paar quittieren. Inaktive Paare und Mehrdeutigkeit sperren den Weg.

- **4-Harness-Übergabe-Kaskade – Kern, Profil-Erhalt & Weckwege (Issue #209, Teil von #106):** Neues Modul `kaskade.py` mit profilunabhängiger Erkennung und hartem Sicherheits-Einzug sensibler Themen nach `hermes` (`sensible_befunde`, `sensibel_einzug`), echter 4-Harness-Verfügbarkeitsprüfung (inkl. realer Antigravity-Messung aus `#141`, 429-Probes und Hermes-Budget), Vorwärts-Rotation über `matrix_konfiguration.kaskade_reihenfolge`, optionalem Rückweg (`kaskade_rueckweg` mit Hysterese `schwelle - 15` und 15-min-Cooldown) sowie dynamischer Worker-Auflösung (`worker_aufloesen`). `modi.master_uebergeben_gesperrt` (`kontingent_behalten=True`) und `assistent._rolle_setzen` erhalten `profil.master == "kontingent"` bei nicht-sensiblen Automatikwechseln; `assistent_vorgaenge`, `assistent`, `abgabe_nachweis`, `postfach` und `claude_hook` unterstützen alle vier Zielrollen samt Claude-`wake.json`/Postfach-Exit-2 und nicht-blockierendem Hermes-Wecken. `agy_automatik` schützt feste Codex-Master und sensible Themen.

- **Übersicht:** „Zur Themenliste“ schließt den gewählten Themeneditor. Vorgemerkte Änderungen bleiben erhalten.
  Der globale Automatik-Knopf steht als kleine neutrale Aktion neben der Statusanzeige.

- **Themenübersicht:** Aktivität und bestätigter Besitz stehen getrennt von der Master-Regel.
  Die Tabelle zeigt die Rollen samt Modellvorgaben und lokale GitHub-Issue-Zuordnungen.
  Die Einstellungen sind für das ausgewählte Thema unterhalb der Tabelle erreichbar.

- **GitHub-Workflow:** Lesende Tafel für Issues, Pull Requests, lokale und GitHub-Branches,
  registrierte Worktrees und beobachtete Abgänge. Die Übersicht aktualisiert sich im Hintergrund und
  trennt den Merge-Zeitpunkt von der ersten Beobachtung des Aufräumens.

### Geändert
- **Echte Antigravity-/Gemini-Kontingentmessung statt Schätzwerte (Issue #141):** `signale.gemini_messen` liest echte Modellkontingente (`remainingFraction`, `resetTime`) ausschließlich lesend über `127.0.0.1` vom lokalen Antigravity-Language-Server (`GetUserStatus`, Quelle `ANTIGRAVITY_LS_ADDRESS`/`agy-server.json`/`hub_*.json`). Die alte `step_count`-Schätzformel und feste Ersatzwerte (14 %/36 %/18 %/35 %) entfallen vollständig; ohne laufenden Server zeigt OrbitDesk ehrlich „unbekannt“ sowie ggf. den letzten echten Messwert mit Zeitstempel. CSRF-Token, Pfade und Kontodaten werden nie gespeichert oder geloggt; `uebersicht_modell.aufnehmen()` liest streng lesend (`auto_refresh=False`).
- **Bereichstests & parallele vollständige Windows-CI (Issue #176):** `scripts/testbereiche.py` teilt alle OrbitDesk-Testdateien vollständig und überschneidungsfrei auf vier Bereiche auf (`uebersicht_github`, `uebergaben`, `quoten`, `orbi`), prüfbar über `--pruefen` und ausführbar über `--run <bereich>` (`tests/test_bereichstests.py`). `.github/workflows/orbitdesk.yml` führt alle vier Bereiche parallel als Windows-Matrix aus; sowohl der Release-Bau (`needs: test`) als auch der Sammel-Check `OrbitDesk ok` bleiben bei jedem fehlgeschlagenen Bereich rot.
- **Orbi-Brain: Gemini-API (Free Tier) zuerst, OpenRouter bei Limit (#150):** `orbi_brain.waehle_brain("auto")` bevorzugt die Gemini-API, solange keine API-Sperre besteht. Die Antigravity-Anzeige („Gemini 5h"/„Gemini Woche") ist ein anderes Kontingent und gibt dafür nicht mehr den Ausschlag. `_http_aufrufen` ordnet Gemini-Fehler über die neue Ausnahme `KontingentErschoepft` ein (httpx- und urllib-Weg):
  - `429` mit Tageskennung (`PerDay`) → `tag`
  - übriges `429` → `minute`, Dauer aus `retryDelay`, sonst 60 s
  - `402` → `guthaben`

  `gemini_sperre_setzen`/`gemini_sperre_lesen` merken die Sperre atomar in `orbi_gemini_sperre.json`. Bei `tag` und `guthaben` gilt sie bis Mitternacht Pacific Time, die US-Sommerzeit wird ohne `tzdata` selbst gerechnet (`naechste_mitternacht_pacific`). `aufrufen` wechselt bei Kontingentfehler im selben Aufruf einmal auf die nächste Auto-Route, auch bei fest gewähltem `gemini_fast`. Das Ergebnis trägt dann `ersatz_fuer`/`ersatz_grund`. Ohne Ersatzschlüssel wird der Fehler wie bisher an den Aufrufer weitergereicht. Neue Tests: `tests/test_orbi_gemini_free_zuerst.py`. `test_orbi_eval_ai300.py` ist an die neue Router-Regel angepasst.
- **Orbi hört ohne gewähltes Thema zu (Issue #163):** `sprach_agent.stt_blockiert_grund` sperrt bei fehlendem Fokus bzw. „(alle)“ nicht mehr (Leitwarten-Modus, Entscheidung Robin 23.11.2026). Weiter gesperrt: Sensibel-Modus, sensibles Fokus-Thema, sensible Audio-Metadaten, sensibler Text. Grenze: Im Leitwarten-Modus wird Audio vor der Inhaltsprüfung erkannt; für Persönliches 🔒 Sensibel einschalten. Tests: `test_orbi_r114_datenschutz.py` (Leitwarten-Modus und verbleibende Sperren), `test_orbi_eval_ai300.py` (Fall 3 auf Sensibel-Modus + „(alle)“).
- **Taskleisten-Symbol mit drei Balken (Issue #140):** Claude, Codex und neu Gemini/Antigravity. Jeder Balken ist eine Oder-Anzeige (`symbol.anzeige_wert`): Wochenfenster an der Schwelle → Balken voll und rot, sonst der 5-Stunden-Verbrauch (gelb ab 80 %, rot ab Schwelle). `leiste._symbolwert` bildet den Wert je Abo; ohne Messwert oder bei Messfehler bleibt der Balken leer. Der Gemini-Balken nutzt `gemini_lesen` (in Issue #141 auf echte Language-Server-Messung umgestellt).

### Sicherheit & Behoben
- **Sensibilitätsprüfung fail-closed (`orbi_brain.aufrufen`):** Scheitert die Prüfung der Nachrichten auf sensible Themen selbst, entsteht jetzt eine `DatenschutzSperre` statt eines ungeprüften Netzaufrufs.
- **Leere `choices` (`_http_aufrufen`):** Eine Antwort ohne `choices` ergibt leeren Text statt eines `IndexError`.
- **CI:** Der OrbitDesk-Workflow installiert `httpx` mit, sonst scheitern die Sprach-Tests an `ModuleNotFoundError`.
- **Test:** `test_aktualisieren_liest_im_hintergrund_neu` schaltet die echte Messung ab; sie lief im eigenen Thread mit dem Laden um die Wette.

## [0.7.16] - 2026-11-21

### Hinzugefügt
- **Proaktiver Chat-Wächter („Blauer Punkt“) & UI-Steuerung:** Neues Modul `proaktiv_waechter.py` erkennt Zustandswechsel `rechnet -> bereit|inaktiv` gebundener Sitzungen genau einmal pro abgeschlossener Arbeitsrunde (ohne Wiederholungs-Spam). Über `anzeige.py` (`einstellungen.json`) und die Orbi-Leiste in `uebersicht.py` sind Proaktiv-Modus (`stumm | banner | voice`), Brain-Profil (`auto | gemini_fast | openai_luna | openrouter_deepseek`) sowie der manuelle Sensibel-Schalter (`🔒 Sensibel`) konfigurierbar; bei `voice` spricht Orbi nie in ein aktives Mikrofon hinein (`soll_sprechen`).
- **Sitzungsgenaue Chat-Inspektion über alle 4 Harnesses:** `chat_inspektor.py` ergänzt `extrahiere_codex_stand` (über `ack.rollout_dateien`), `extrahiere_claude_stand`, `gebundene_sitzungen`, `gebundene_sitzung` (eindeutig über `zuordnung.json` und `paare.json`, `None` bei Fehlen oder Mehrdeutigkeit) sowie `sitzung_letzter_stand`.
- **Austauschbares Tool-Brain (`orbi_brain.py`) & AI-300 GenAIOps (`orbi_trace.py`, `prompts/`, Evals):** `orbi_brain.py` routet Brain-Aufrufe zwischen STT und TTS kontingentabhängig (`gemini_fast` / `openai_luna` / `openrouter_deepseek`) oder fest gewählt und setzt bei OpenRouter stets `provider.data_collection = "deny"`. `orbi_trace.py` protokolliert pro Turn und proaktivem Event Latenzen (`stt_ms`, `brain_ms`, `tts_ttft_ms`), Provider/Modell, `prompt_version` und Ergebnis nach `orbi_traces.jsonl` ohne Rohtexte. `tts_ttft_ms` bleibt bei reiner Texteingabe leer. Versionierte Prompts liegen unter `src/master_schalter/prompts/orbi_brain_v1.md` und `orbi_speech_style_v1.md` (mit `pyproject.toml`-Package-Data); `tests/test_orbi_eval_ai300.py` ergänzt 25 Offline-Golden-Szenarien (Intent Resolution ≥ 95 %, Tool-Call Accuracy ≥ 95 %, Task Adherence = 100 %).
- **Rollenneutrale Chat-Rückdelegation (`chat_nachricht.py`) & Claude-Hooks:** Stellt freie Antworten über `agy_senden`, `codex queue --resume`, `hermes chat --resume` und `chat_nachrichten/claude/` zu, ohne `.master`, `themenmodi.json`, `vorgaenge.json` oder `postfach.py` zu verändern. Hermes bestätigt nur einen neuen passenden Nutzereintrag in der gebundenen Sitzung. Codex braucht den exakten Nachrichtentext und eine spätere, datierte Assistentenantwort. Ohne Zustellbeleg bleibt der Auftrag als eingereiht sichtbar. `claude_hook.py` ergänzt rollen- und automatik-unabhängige `SessionStart`-Watch-Registrierung (`nachricht_watch.json` / `watchPaths`), `FileChanged`-Rückmeldung (`stderr`, atomar nach `erledigt/`, Exit `2`) sowie `Stop`-/`_empfangen`-Zustellung; unregistrierte ruhende Alt-Sitzungen melden ehrlich `"wartet_auf_sitzungsaktivitaet"`. Neue Chat-Werkzeuge `offene_chats_fragen`, `chat_detail_lesen` und bestätigungspflichtiges `chat_anweisen` in `orbi_planer.py`, `sprach_zentrale.py` und `sprach_agent.py`.
- **`pruefkreis.py --modell gpt-6.2-sol`:** Unterstützung des CLI-Flags `--modell` sowie Weitergabe von `<modell>` aus `pruefer.json` (`codex:gpt-6.2-sol`) im Prüfwerkzeug `02_Softwareentwicklung_IT/personal_ai_agent/tools/pruefkreis/pruefkreis.py` samt Tests in `backend/tests/test_pruefkreis.py`.

### Sicherheit & Behoben
- **Lückenlose 6h-TTL für Antigravity-Proben (`signale.py`):** `_probe_frisch` verwirft veraltete `antigravity_probes.json`-Einträge älter als 6 Stunden (über `zeit` bzw. `mtime`-Fallback bei fehlendem/leerem `zeit`), damit wochenalte `429`-Sperren keine Live-Gemini-Quoten mehr überschreiben (`test_signale.py`).
- **Vor-STT- und Leseweg-Datenschutz (`AGENTS.md`):** `sprach_agent.stt_blockiert_grund` blockiert `transkribiere_wav_bytes` und `FullDuplexVoicePipeline._stt_loop` bei aktivem Sensibel-Modus, sensiblem Fokus-Thema (`personal-ai-agent`) oder fehlendem ausdrücklichem technischen Fokus bereits vor jeder OpenRouter-Audioübertragung (`DatenschutzSperre`). `ist_sensibles_thema` greift vor jeder Inhalts-/Gedanken-Extraktion in `sitzung_letzter_stand`, `chat_letzte_gedanken_und_stand`, `chat_inhalt_zusammenfassung`, `ProaktivWaechter` und `chat_anweisen`.

## [0.7.15] - 2026-11-20

### Hinzugefügt
- **Vollständige Prüfer-Auswahl (alle Harnesse & Modelle):** `pruefer_wahl.py`, `rollen_anzeige.py`, `kurz.py`, `cli.py`, `orbi_planer.py`, `uebersicht_modell.py` und `pruefkreis.py` unterstützen neben `Codex` und `Hermes` nun auch **Antigravity (`agy`)**, **Claude (`claude`)** sowie modellgebundene Prüferkennungen (`<provider>:<modell>` für `codex|agy|claude`, z. B. `agy:gemini-4-neon-high`, `codex:gpt-6-luna`, `claude:opus`). Hermes bleibt fest auf `DeepSeek V4.1 Flash`.
- **Antigravity-Modellkatalog & sichtbare Modell-Spalte:** `modi.AGY_MODELLE` schaltet alle 22 Antigravity-Modelle (Gemini 4 Argon/Neon/Hydrogen, Claude Opus/Sonnet 5.5, GPT-OSS 120B, Gemini 3.8 Flash) als Ausführer- und Prüfer-Modelle frei. Die Spalte `Modell` ist in `uebersicht_tabelle.py` wieder sichtbar eingeblendet.
- **Direktes Speichern von Tabellen-Entwürfen:** `✓ Übernehmen …` und `↺ Zurücksetzen` sind in der Kopfleiste (`uebersicht.py`) sichtbar eingebunden; zudem aktiviert die Zeilen-Aktionsspalte bei Änderungen an Prüfer, Ausführer, Modell, Arbeitsweise oder Auto-Freigabe direkt `Speichern …`.

### Behoben
- **Absturz- und Einfrierschutz der UI-Schleife:** `Fenster._abfragen()` in `uebersicht.py` plant den nächsten Takt in einem `finally:`-Block, sodass ein Einzelfehler beim Anwenden eines Snapshots das Übersichtsfenster nie mehr einfriert.

## [0.7.14] - 2026-11-20

### Hinzugefügt
- **Goal-Mitnahme bei automatischen Übergaben an Codex (`codex_senden`):** In `codex_senden.py` wird `thema=auftrag.thema` an `uebergabe.paket_bauen` übergeben. Dadurch wird das versionierte Goal (`ziele.goal_lesen`, sofern vorhanden und lesbar) im generierten Übergabepaket unter `## Goal & Fortschritt` eingebunden.
- **Symmetrische Sprachbedienung für Ziele und Goals:** `_RE_ZIEL_SETZEN`, `_RE_GOAL_LOESCHEN` und `_RE_NAECHSTER_SCHRITT` in `sprach_agent.py` unterstützen symmetrisch sowohl „Ziel“ als auch „Goal“, inklusive Case-Insensitivity und robuster Gruppenerkennung ohne Regex-Indexfehler.
- **Periodischer Wirklichkeitsabgleich im Leisten-Messtakt:** Der Leisten-Takt in `leiste.py` (`_wirklichkeit_takt_pruefen`, Standard 60 s) prüft über `sprach_zentrale.master_wirklichkeit()` die tatsächliche Chat-Aktivität gegen den registrierten Master und protokolliert Abweichungen (kein stiller Rollenwechsel ohne Nutzerfreigabe).

## [0.7.13] - 2026-11-20

### Hinzugefügt
- **Claude-Vorlauf vor dem Limit:** Lokaler, sitzungsgebundener Vorbereitungsauftrag mit einmaligem Wecksignal
  für eine registrierte ruhende Sitzung. Der reguläre Wechsel verlangt weiterhin einen geprüften Fortsetzungspunkt
  und den Beleg aus dem Codex-Zielchat.

### Geändert
- Tray, Wechselassistent, Startskript, Befehlszeilenhilfe und Status-Sprachausgaben verwenden den Namen OrbitDesk.

### Behoben
- **Automatik-Bestätigung an den Zielchat gebunden:** `masterwechsel quittieren <id> neu` bestätigt einen
  automatischen Vorgang nicht mehr allein wegen Phase und Marke. Beim atomaren Übergang nach `sende` speichert der
  Vorgang `zustellung_seit` und einen lokalen `versandbeleg` (ID, Thema, Übergabepfad, Thread, Besitzzeile, UTC-Zeit,
  Ziel; nie überschrieben). Tray-Takt (`fortsetzen`) und CLI nutzen einen gemeinsamen Pfad: unter der Themensperre
  müssen Beleg, aktives Paar, Besitzzeile und im Rollout des registrierten Threads eine Assistentenantwort ab
  Versandzeit mit exakt erster Zeile `ACK <id>` passen (`ack.pruefen(..., exakt=True)`; Direktpfad bleibt Präfix).
  Der automatische Zieltext verlangt dieses ACK statt eines CLI-Aufrufs. Der gespeicherte Übergabepunkt prüft zudem
  die Kopfzeit strikt vor `abgabe_seit`. Alte Daten und manuelle Quittungen bleiben lesbar. Tests, die bisher eine
  Quittung ohne Antwort fingierten, schreiben jetzt eine synthetische Rollout-Antwort.
- **Automatischer Empfängerstart absturzfest (Ausführungsauftrag A):** Beim Weg `assistent` ersetzt ein in
  `assistent.json` dauerhaft angelegter, fortsetzbarer Vorgang (neues optionales Feld `automatik_id`) den flüchtigen
  Fenstervermerk. Ein Prozessende vor der Anlage lässt den Kandidaten im Fenster, eines danach setzt der Tray-Takt fort;
  der gesicherte Übergabepunkt wird vor Rollenwechsel und Versand erneut geprüft. Der automatische Codex-Transport
  (Assistent und direkter Automatikweg) ruft `queue … --resume` auf; Exit 0 gilt nur als „In Warteschlange ·
  Bestätigung offen“. Manuelle und Legacy-Pfade bleiben unverändert.

## [0.7.12] – 12. November 2026

### Neu
- **OrbitDesk v0.7.12: Das Entscheidungsprotokoll ist sprechbar — „Was hast du zuletzt geändert?"**
  * Jede per Sprache bestätigte, ausgeführte Aktion landet jetzt zusätzlich im Entscheidungsprotokoll
    (`protokoll.jsonl`): fester Begriff `orbi_<werkzeug>`, Thema, Ergebnis (`ok` oder der bereinigte
    Fehlertext). Hook in `orbi_planer.ausfuehren` — das Protokoll kann den Lauf nie stören.
  * Neue lokale Frage: „Was hast du zuletzt geändert?" · „Was hast du für mich getan?" · „Zeig mir dein
    Protokoll" → die jüngsten Einträge in Klartext übersetzt, mit Alter und Grund (`protokoll_bericht`).
    Abgedeckt: Orbi-Aktionen (Master/Ziel/Rolle setzen, übergeben, umbenennen …) und die Wechselphasen
    des Assistenten (angelegt, gesendet, bestätigt, verworfen …). Nur feste Begriffe, keine Chat-Inhalte (G9).

## [0.7.11] – 12. November 2026

### Geändert
- **OrbitDesk v0.7.11: Der Sprachagent behauptet nicht mehr „alles ruhig".**
  * Natürliche Nachfragen werden jetzt lokal und belegt beantwortet (kein Modellaufruf): „was machen die
    (denn/genau/da)", „was (genau) passiert (denn) gerade", „woran arbeitet der/er (gerade)", „was passiert gerade".
  * Kein pauschales „alle warten auf eine Eingabe" mehr, wenn die jüngste Sitzung eben noch aktiv war:
    Chat-Bericht und „Wer arbeitet?" nennen die jüngste Sitzung mit Thema und Alter („war aber gerade eben
    aktiv", Frisch-Fenster 5 Minuten).
  * Modellkontext ehrlich: „Aktuell rechnet kein Agent in genau diesem Moment" + „Jüngste Aktivität: …"
    statt „alle im Leerlauf/bereit" (nur Thema/Quelle/Alter, nie Chat-Titel — G9).
  * Anlass: Robin sah den Personal AI Agent arbeiten und bekam auf „welche Chats arbeiten bei Hermes /
    was machen die genau" keine brauchbare Antwort.

## [0.7.10] – 12. November 2026

### Geändert
- **OrbitDesk v0.7.10: Claude-Messung erneuert sich selbst — kein `claude auth login` mehr nötig.**
  * `claude_messen.token_erneuern` (neu): Läuft der Access-Token ab, holt die Messung über den
    **Refresh-Token der Claude-Code-Anmeldung** selbst frische Tokens und schreibt sie atomar in
    `~/.claude/.credentials.json` zurück (nur die Token-Felder; alle übrigen Schlüssel bleiben erhalten) —
    dieselbe Anmeldung, die Claude Code selbst pflegt. Endpunkt und Kennung wurden aus dem installierten
    Claude-Code-Programm ausgelesen (`platform.claude.com/v1/oauth/token`, öffentliche Client-Kennung,
    CLI-Kennung als User-Agent — ohne sie blockt Cloudflare mit 403/1010; live belegt: saubere
    `invalid_grant`-Antwort auf einen absichtlich ungültigen Test-Token).
  * Reihenfolge: Selbst-Erneuerung zuerst, `claude auth status` (CLI) nur noch als Rückfall; Drossel
    (höchstens ein Versuch je 30 min über alle Prozesse) und Sperre unverändert. Rennt Claude Code
    parallel und rotiert den Token zuerst, gilt ein inzwischen frischer Datei-Token als Erfolg —
    es kann kein Login zerstört werden.
  * Hinweistexte entspannt: „Claude Code einmal öffnen“ statt „claude auth login ausführen“.

## [0.7.9] – 12. November 2026

### Hinzugefügt
- **OrbitDesk v0.7.9: Master-Wirklichkeitsabgleich — die Rolle folgt den registrierten Chats.**
  * `sprach_zentrale.master_wirklichkeit` / `master_wirklichkeit_bericht` (lesend): je Thema der gespeicherte
    Master gegen die jüngste Aktivität der registrierten Chats (Chat-Zuordnung + Chat-Inspektion; großzügiges
    Limit, damit auch ältere Registrierungen gefunden werden). Abweichungen werden mit Beleg genannt
    („Master ist X, registrierte Arbeit läuft aber bei Y (zuletzt aktiv vor …)"); Themen ohne registrierten
    Chat oder mit Master „kontingent" bleiben bewusst außen vor.
  * Neuer bestätigungspflichtiger Einzelschritt `master_abgleichen` („Gleiche die Master ab" / „Gleiche die
    Master an die Wirklichkeit an"): zieht nur eindeutige Abweichungen nach (`modi.master_setzen`), meldet
    sonst ehrlich „Nichts abzugleichen"; die Plan-Vorschau nennt die geplanten Wechsel. Der Erkenner steht
    bewusst VOR dem Sync-Zweig (`_RE_SYNC` trifft sonst das Wort „abgleich“).
  * Wechseldialog: neue Option **„Nur Rolle wechseln (ohne Übergabe)"** für Ziele, die bereits arbeiten;
    dazu ein Hinweis, wenn beim Ziel schon ein registrierter Chat aktiv ist
    (`sprach_zentrale.ziel_arbeitet_bereits`).
  * Sprachmuster: „Welcher Master passt zu den Chats?" (lokal), „Gleiche den Master ab", „Mach einen
    Master-Abgleich" (Schreibweg, case-tolerant).

## [0.7.8] – 12. November 2026

### Hinzugefügt
- **OrbitDesk v0.7.8: Sprach-Kommandozentrale — Lage, Themen, Wann-frei, Fehler, Neuigkeiten, Ziel setzen.**
  * `sprach_zentrale.lage_bericht` („Lage" / „Briefing" / „Überblick"): bündelt in wenigen Sätzen, wer rechnet,
    knappe oder volle Fenster mit Reset, gemeldete Messfehler, liegen gebliebene Sperren mit Alter und wartende Meldungen.
  * `sprach_zentrale.themen_bericht` („Welche Themen habe ich?"): alle Themen mit ihrem Master.
  * `sprach_zentrale.wann_frei_bericht` („Wann ist Codex/Claude/Gemini wieder frei?"): Fenster des genannten
    Harness mit Reset-Zeit und Restzeit; für Hermes die ehrliche Antwort „kein Abo-Fenster".
  * `sprach_zentrale.fehler_bericht` („Gibt es Fehler?"): gemeldete Messprobleme aus `messfehler.json`.
  * `sprach_zentrale.neuigkeiten_bericht` („Was ist neu?"): die letzten Commits mit deutschem Alter.
  * Neuer schreibender Einzelschritt `ziel_setzen` („Setze Ziel für <Thema> auf: …") — bestätigungspflichtig,
    erhält Status, nächsten Schritt und Wartegrund bestehender Goals; Validierung inkl. Längen-Grenze.
  * Erkennung erweitert: „was muss ich tun", „was liegt bei mir", „läuft alles", „letzte commits",
    „wann ist <Harness> wieder frei" u. a.; neue Befehle laufen lokal (G9). Vollständige Liste:
    `docs/sprachkommandos.md`.

## [0.7.7] – 12. November 2026

### Geändert
- **OrbitDesk v0.7.7: Codex-Sitzungen sichtbar; Limit- und Harness-Fragen belegt beantwortet.**
  * `chat_discovery.codex_chats_finden` findet die echten Codex-Sitzungen: verschachtelte
    `rollout-*.jsonl`-Ablagen unter `~/.codex/sessions/<Jahr>/<Monat>/<Tag>/`, neueste zuerst;
    sprechbare Kurznamen aus dem Subagenten-Pfad („Codex-Agent cv_fischer_layout") oder der ersten
    echten Nutzerzeile („Portfolio chat codex nun angelegt"); Instruktions-Vorspann („# AGENTS.md
    instructions …") wird übersprungen; die flache `*.json`-Alt-Ablage bleibt lesbar.
  * `sprach_zentrale.chat_haengt_bericht` (neu): beantwortet „Welcher Chat hängt bei ChatGPT/Codex?"
    mit (fast) vollen Kontingent-Fenstern und den jüngsten Chats des Harness samt Alter. Steht der
    neueste Chat still, während sein Fenster voll ist, wird das als Einordnung benannt
    („das passt zu einem ins Limit gelaufenen Chat") – als Einordnung, nicht als Behauptung.
  * Sprachmuster erweitert: „welche harnesse arbeiten", „welche harnisse arbeiten gerade",
    „welcher chat hängt bei chatgpt codex", „hängt ein chat im limit", „wer ist im limit".
  * Thema **master-schalter → orbitdesk** in allen 16 Speichern umbenannt (Paare, Vorgänge, Ziele,
    Sperren, Postfach, Übergabe-Dateien, Zuordnung …); `THEMEN_ORDNER` kennt `orbitdesk` →
    `02_Softwareentwicklung_IT/master-schalter`.
- **OrbitDesk v0.7.6: Orbi beantwortet „Welche Chats arbeiten?" und „Was hängt im Lock?" belegt.**
  * `sprach_zentrale.welche_chats_arbeiten_bericht`: nennt zuerst den/die wirklich rechnenden Agenten
    (`chat_inspektor.wer_rechnet_gerade`), dann je Harness den neuesten Chat mit Alter („zuletzt aktiv vor 10 Minuten")
    und die Zahl der Chats der letzten 24 Stunden. Kennungen (UUIDs) werden nie gesprochen. `aktive_chats_bericht`
    liefert seither diese Fassung (ersetzt „Neueste 3 Titel").
  * `sprach_zentrale.haengende_arbeiten_bericht`: meldet wartende Meldungen mit Alter und – neu – liegen gebliebene
    Sperrdateien („Sperrdatei automatik-master-schalter liegt seit 3 Tagen herum, ohne dass ein Prozess sie hält").
    Neu `zustand.sperre_gehalten(pfad)`: prüft per Sperrversuch, ob eine Sperrdatei noch gehalten wird (Sperrdateien
    bleiben nach Prozessende bewusst liegen). Frisches (unter 1 Tag) und Gehaltenes bleibt still. Belegte Lage am
    11.11.: sieben Automatik-Sperrdateien vom 6.–8. November und `claude-erneuerung.lock` vom 11.11.
  * Erkennung: `_RE_LESE_AKTIVE_CHATS` deckt natürliche Formulierungen ab („was arbeitet bei hermes", „wer arbeitet bei
    claude", „welche chats laufen gerade", „was macht hermes"); neu `_RE_LESE_SPERREN` („im lock", „was hängt gerade",
    „welche sperren liegen herum"). Beide laufen als lokale Lesebefehle (Chat-Titel gehen nie ans Modell, G9).
  * `was_laeuft_wo`: rechnende Agenten ohne registriertes Thema werden nicht mehr verschwiegen
    („Daneben rechnet gerade: Hermes im Thema …" statt überall „Keine aktive Arbeit gemeldet").
  * `kontext_bauen` trägt hängende Arbeiten/Sperren mit, damit auch freie Fragen belegt beantwortet werden.
  * Tests: `tests/test_sprach_zentrale.py` (5 neu), `tests/test_sprach_agent.py` (2 neu) – alle zuerst rot beobachtet
    (Funktionen fehlten, `ist_lokaler_lesebefehl("hängt da noch etwas im lock")` war falsch).
- **OrbitDesk v0.7.1 (Orbi Sprachfluss S1): Turn-Erkennung, Zuhören in DENKEN, Zusammenführen, STT, Wiedergabe.**
  * `sprach_agent.FullDuplexVoicePipeline`: adaptiver Ruhepegel (20-%-Quantil der letzten 150 Chunks, begrenzt auf 0,002 bis 0,05; Eichung = Median der ersten 25 Chunks nach der Begrüßung) statt fester Schwelle 0,015. Sprachbeginn: Pegel >= max(0,015, Ruhepegel x 2,5) über 3 Chunks in Folge; Stille: Pegel < max(0,010, Ruhepegel x 1,6). Abgabe der Äußerung nach 900 ms Stille (45 Chunks, vorher 1000 ms), spätestens nach 120 s.
  * `_mic_loop` wartet nie mehr auf die Transkription: Aufnahmen gehen als (Generation, WAV, Abgabe) in die neue `stt_queue`, `_stt_loop` transkribiert nacheinander. Die VAD läuft damit auch in DENKEN in Echtzeit (vorher wurde das Mikrofon dort verworfen).
  * `_text_input_loop`: höchstens ein Lauf gleichzeitig (der nächste wartet auf das Ende des vorigen). Beginnt neue Sprache, bevor Orbi den ersten Antwortsatz abspielt, werden beide Teile zu EINER Äußerung (Text = alt + Leerzeichen + neu) zusammengeführt; Bestätigungen (ja / ja löschen / nein ...) und ein bereits ausgeführter ändernder Plan werden nie verbunden. Zusammenführen setzt `interrupt_event` direkt (kein `trigger_barge_in`, kein Zustand UNTERBROCHEN, Queues bleiben, die Generation filtert alte Sätze).
  * `transkribiere_wav_bytes`: leeres Ergebnis bei HTTP 200 gilt als Stille (kein Zweitversuch mit Whisper); Whisper nur bei HTTP-Fehler oder Ausnahme (z. B. Zeitüberschreitung); Zeitlimit 8 s (vorher 10 s); Fehlerklasse in `STT_LETZTER_FEHLER`.
  * Wiedergabe im Programm: TTS mit `response_format: "pcm"` (24 kHz, mono, 16 bit, Cache `klaus_<hash>.pcm`), Ausgabe über ein während des Anrufs offenes `sounddevice.RawOutputStream`; Barge-In verwirft den Puffer sofort (`abort`, danach Neustart des Stroms). Ohne `sounddevice` oder bei PCM-Fehlern (zwei in Folge) gilt wie zuvor der MP3-/PowerShell-Weg bzw. die Windows-Stimme. Begrüßung und Recherche ohne Rückruf (`sprechen`) bleiben beim bisherigen Weg.
  * Die Audio-Erzeugung eines Antwortsatzes startet sofort, während der Satz davor noch spielt (Reihenfolge bleibt erhalten).
  * `kontext_bauen` aus `stream_openrouter_antwort` herausgelöst: Der Frage-Weg nutzt während des Anrufs einen Kontext-Cache (beim Start, danach alle 20 s im Hintergrund, sofort neu nach jedem ausgeführten ändernden Plan; älter als 60 s oder ungültig wird synchron erzeugt wie zuvor).
  * Anzeige: `on_transkript("Klaus", satz)` erst, wenn die Wiedergabe des Satzes beginnt; ein durch Barge-In unterbrochener Satz erscheint zusätzlich mit „(unterbrochen)“, nicht gesprochene Sätze erscheinen nie.
  * `orbi_sitzung.antworten(text, on_sentence, cancel=None, *, lauf=None, ersetzt=None) -> str`: Rückgabe bleibt der Sprechtext. Der Aufrufer legt das Lauf-Objekt mit `neuer_lauf()` an; `ersetzt=<voriger Lauf>` nimmt den vorigen Lauf zurück (Verlauf-Eintrag per Identität entfernt, ausstehender Plan auf den Schnappschuss vom Start des vorigen Laufs zurückgesetzt). Ein Lauf, der per „ja“/„ja, löschen“ einen ändernden Plan ausgeführt hat (`ausgefuehrt`), wird nie zurückgenommen. Verlauf-Schreibzugriffe laufen über eine Hilfsfunktion unter der Sitzungssperre, die bei einem verworfenen Lauf nichts schreibt. Der Planer prüft `cancel` direkt nach der Modellantwort; nach Barge-In/Rücknahme schreibt der laufende Lauf nichts mehr.
  * Alttests angepasst: `tests/test_sprach_agent.py::test_vad_wartet_50_stille_chunks` heißt jetzt `test_vad_wartet_45_stille_chunks` (45 statt 50 Stille-Chunks, 25 Chunks Eichung vorweg, 3 Laut-Chunks für den Sprachbeginn, Auslieferung über `_stt_loop`); `tests/test_orbi_sitzung.py::test_text_input_loop_ruft_orbi_sitzung_antworten`: nur die Attrappen-Signatur um `**kwargs` erweitert (die Pipeline übergibt `lauf=`/`ersetzt=`).
  * Tests: `tests/conftest.py` ersetzt `sprach_agent.sd` in allen Tests durch `None` (kein Mikrofon/Lautsprecher) und setzt Kontext-Cache und Orbi-Log zurück.
- **OrbitDesk v0.7.0 (Orbi O1): `befehl_verarbeiten` ändert nichts mehr.** Schreibende Zweige (Thema/Rollen/Goals/Sync/Übergabe/Löschen/neues Thema/Chat übernehmen) antworten „Dafür brauche ich deine Bestätigung.“; erkannt werden sie über `einzelschritt_erkennen` und laufen über den Planer.
  * `sprach_zentrale.thema_uebergeben`: kein Standardziel Hermes und kein `aktive[0]` mehr; leeres/unbekanntes Ziel oder Thema ergibt eine Rückfrage; die Antwort sagt nie „erfolgreich“.
  * `recherche_mit_ack`: Ist `on_ergebnis` gesetzt, ist es der einzige Ausgabekanal (kein direkter `klaus_engine.sprechen`-Aufruf, keine Doppelansage).
  * System-Prompt des Frage-Wegs: „Du hast in diesem Zug nichts ausgeführt …“ statt „Du bedienst direkt die OrbitDesk-Benutzeroberfläche“; der Fallback-Text entsteht erst im Fehlerfall.

### Behoben
- **OrbitDesk v0.7.5: Info-Zeile der Gemini-Karte bricht an der echten Kartenbreite um (kein Abschneiden mehr).**
  Die feste Umbruchbreite aus v0.7.4 (330 px) war breiter als der Platz, den die Karte für die Zeile hergibt
  (Messprobe am nachgebauten echten Fenster: 256 px verfügbar bei 1240 px Fensterbreite) — der Kartenrand kürzte die
  Rücksetzzeit weiterhin. Jetzt folgt die Umbruchbreite der tatsächlich verfügbaren Breite
  (`uebersicht.Fenster._info_umbrechen`, ausgelöst bei jeder Größenänderung von Karte und Beschriftung, mit Ruhezone
  gegen Endlosschleifen); die volle Zeile „gemessen 23:34 · Argon: Limit (100 %) · Reset in 6 T 11 h (18.11. 10:55)“
  ist damit bei jeder Fenstergröße komplett sichtbar.
  * Messprobe (nachgebautes echtes Fenster, sichtbar, außerhalb des Bildschirms) bei 1456/1240/1100/1000 px:
    Labelbreite = verfügbare Breite, nichts gekürzt; Umbruch auf 2–4 Zeilen je Breite.
- **OrbitDesk v0.7.4: Rücksetzzeit der Argon-Woche steht oben rechts in der Gemini-Karte — vollständig, nie abgeschnitten.**
  Die Info-Zeile der Gemini-Karte („gemessen 23:07 · Argon: Limit (100 %)“) trägt jetzt zusätzlich die Rücksetzzeit der
  Argon-Woche („· Reset in 6 T 11 h (18.11. 10:55)“) — derselbe Reset-Wert wie unter dem Fensterbalken, nichts geschätzt.
  Beim Prüfen am echten Fenster fiel auf: Die verlängerte Zeile endete am Kartenrand hart bei „· Reset in“ ohne Zeitangabe.
  Deshalb bricht die Zeile um (rechtsbündig; die passende Umbruchbreite kam in v0.7.5 dazu).
  * `uebersicht.Fenster`: Info-Label der Abo-Karten mit `wraplength` und `justify="right"`.
  * Tests: `tests/test_uebersicht.py::test_gemini_karte_zeigt_argon_ruecksetzzeit_oben_rechts`,
    `::test_gemini_karte_ohne_ruecksetzzeit_schaetzt_nichts`, `::test_gemini_info_zeile_bricht_um_statt_am_rand_abzuschneiden`
    (alle zuerst rot beobachtet: ohne Fix fehlt der Reset-Text bzw. ist `wraplength` leer).
- **OrbitDesk v0.7.3: Rücksetzzeiten der Antigravity-Fenster werden gelesen und angezeigt.** Die Gemini-Karte der Übersicht
  zeigte unter den fünf Balken nie „Reset in …“: `gemini_lesen` las die `resets_at`-Werte der eigenen Messdatei mit `_epoche`
  (nur Zahlen) — die Datei enthält aber ISO-Zeichenketten, der Reset kam als `None` an. Zusätzlich waren die geschriebenen
  Zeiten ein gleitender Platzhalter („jetzt + 3 h 30“ bzw. „jetzt + 5 T 2 h“), der bei jeder 60-s-Neumessung neu gesetzt wurde.
  Jetzt stammen die Rücksetzzeiten aus den echten Sitzungszeiten: jüngste gezählte Sitzung im Fenster + Fensterlänge
  (5 h bzw. 7 T, rollierend); ohne Sitzung im Fenster bleibt der Reset offen statt geschätzt.
  * `signale.gemini_messen`: jüngste gezählte Sitzung je Fenster (`juengste_5h`/`juengste_7d`) aus der Sitzungsdatenbank;
    `reset_5h`/`reset_woche` daraus abgeleitet (ISO).
  * `signale.gemini_lesen`: `resets_at` wird als Zahl **oder** ISO-Zeichenkette gelesen.
  * Tests: `tests/test_signale.py::test_gemini_lesen_liest_iso_ruecksetzzeit`, `::test_gemini_ruecksetzzeit_bleibt_stabil`
    (beide zuerst rot beobachtet: `reset=None`).
- **OrbitDesk v0.7.2 (Orbi Sprachfluss S2): Sprachsteuerung versteht, fuehrt zusammen und antwortet mit echten Zahlen.**
  * `orbi_sitzung._ZUSATZ_HANDLUNG`: gesprochene Kurzformen („mach“, „setz“, „stell“, „gib“, „schick“, „nimm“, „wechsle“,
    „synchronisier“ …) und Muster wie „als Master/Ausführer/Prüfer“, „gleich/um/raus/weiter/rüber“, „ab jetzt“,
    „nächster/nächsten Schritt“ zählen als Handlung. Beleg: 13 von 14 natürlichen Sprechweisen (u. a. „Mach den Master von
    typefree auf codex“) landeten vorher als Frage im Antwort-Weg und erreichten den Planer nie. Reine Fragen bleiben Fragen.
  * `sprach_agent._verbindung_erlaubt`: Das Zusammenführen von Wortfetzen hängt jetzt am ENDE der Sprache, nicht am Eintreffen
    des Textes. Beleg aus `orbi.log`: Äußerung 25 endete um 09:27:37.524, der erste Antwortsatz begann 09:27:38.350, ihr Text
    kam erst 09:27:38.947 — in der ganzen echten Sitzung gab es kein einziges `verbinden`-Ereignis. Neu gilt: endete die
    Sprache vor dem ersten Antwortsatz (`_zeit_ton_start`), wird sie noch zusammengeführt, auch wenn ihr Text danach ankommt.
    Beim Zusammenführen wird der überholte Antwortsatz sofort verstummt (`klaus_engine.stoppen`).
  * `sprach_agent.kontext_bauen`: Der Frage-Weg bekommt die gemessenen Kontingente mit („Aktuelle Kontingente (gemessen): …“).
    Abfragen wie „Zeig mir die Kontingente“ wurden vorher aus dem Modellwissen beantwortet, jetzt aus den echten Messwerten.
  * Tests: `tests/test_orbi_sprachfluss.py::test_fortsetzung_endete_vor_sprechbeginn_wird_noch_zusammengefuehrt`,
    `::test_zusammenfuehren_stoppt_die_ueberholte_wiedergabe`, `::test_kontext_enthaelt_aktuelle_verbraeuche`;
    `tests/test_orbi_sitzung.py::test_natuerliche_sprechweisen_landen_beim_planer` (rot beobachtet: 13 von 14 fielen durch).
- **OrbitDesk v0.7.0 (Orbi O1): Fehler des Sprachbefehl-Zweigs „Nächster Schritt“ und „Chat übernehmen“.** Der alte Zweig „Nächster Schritt“ rief eine nicht vorhandene Funktion (`ziele.goal_schreiben`) und schrieb in ein unveränderliches `Goal`; der Zweig „Chat übernehmen“ las die falsche Regex-Gruppe (nur das letzte Zeichen). Beides läuft jetzt über die Werkzeuge `goal_schritt_setzen` bzw. `chat_uebernehmen`.
- **OrbitDesk: Antigravity-Anzeige folgt der Gesamtlage (08.11.2026)**:
  * Belegte Lage: Der Antigravity-Zugang ist kontoweit im Limit (`RESOURCE_EXHAUSTED 429` bei `gemini-4-argon-low` **und** `claude-sonnet-5-5-low`; Ursache „AI credits balance is too low“). Die Karte zeigte zuvor für „GPT/Claude“ 18/35 % (aus der gestrigen Probes-Datei) und für „Gemini Woche“ ~26 % (Schritt-Heuristik) — beides falsch.
  * `signale.py`: Ist in `antigravity_probes.json` die Gesamtlage 429 (`antigravity.status`), gelten „Gemini Woche“, „Argon Woche“ und „GPT/Claude 5h/Woche“ als 100 % verbraucht; der Gemini-5h-Burst bleibt unverändert (Anzeigen-Vorgabe vom 08.11.2026).
  * `antigravity_probes.json`: Einträge `argon` und `gpt_claude` auf die Proben vom 08.11.2026 aktualisiert (beide 429), neuer Gesamteintrag `antigravity`.
  * Tests: `tests/test_signale.py::test_gemini_antigravity_gesamtlage_429_setzt_alle_fenster_auf_verbraucht` (rot beobachtet: „Gemini Woche“ 26,4 statt 100; grün mit der Regel).
- **OrbitDesk: MCP-stdio-Einstieg repariert (`masterwechsel mcp`, 08.11.2026)**:
  * `mcp_server.py`: fehlende zeilenbasierte JSON-RPC-Schleife `main()` ergänzt (eine JSON-RPC-Nachricht je Zeile; Antwort nur auf Requests mit `id`; `notifications/initialized` bleibt unbeantwortet; Parse-Fehler → `-32700`, ungültige Anfrage → `-32600`).
  * Belegter Fehler vorher: `masterwechsel mcp` brach sofort mit `AttributeError: module 'master_schalter.mcp_server' has no attribute 'main'` ab (`cli.py:729` rief eine nie implementierte Funktion auf; kein Test deckte den stdio-Einstieg ab).
  * Tests (`tests/test_mcp_server.py`): neu `test_mcp_cli_vertrag_main_existiert` und `test_mcp_main_stdio_roundtrip` (initialize → Notification ohne Antwort → tools/list → Parse-Fehler).
  * Live-Beleg 08.11.2026: echter Kindprozess `masterwechsel mcp` — initialize (`orbitdesk-mcp` 1.0.0), tools/list (5 Werkzeuge), `orbitdesk_status` (6 Themen), `orbitdesk_goal_lesen` und `orbitdesk_kosten_status` über stdio, Exit 0.

### Hinzugefügt
- **OrbitDesk v0.7.1 (Orbi Sprachfluss S1): Sofortquittung, Datei-Log, Version im Titel.**
  * Sofortquittung: Dauert es nach der Abgabe der Äußerung länger als 2,0 s bis zum ersten Antwortsatz, spielt Orbi eine kurze Quittung („Moment.“ oder „Ich schau nach.“, beim Anrufstart vorab erzeugt und aus dem Cache). Höchstens eine je Äußerung, nie bei Bestätigungen, nie nachdem schon ein Satz kam, nie während Robin weiterspricht; sie geht nicht in den Verlauf und schließt das Zusammenführungsfenster nicht. Während der Quittung wird das Mikrofon ignoriert.
  * Neues Modul `orbi_log.py`: `orbi.log` im Datenordner (`MASTER_SCHALTER_DATEN` beachtet; Rotation 1 MB x 3). Je Äußerung Zeitstempel je Stufe (`satzende`, `stt_fertig`, `erster_satz`, `tts_fertig`, `ton_startet`, `quittung`, `verbinden`, `fehler`) mit Sekunden, Zeichenzahlen und Fehlerklassen. Es werden nur Zahlen und kurze Kennwörter geschrieben, nie Transkripte, Antworttexte oder Schlüssel (alles andere wird zu `?`).
  * Die Version steht im Fenstertitel der Übersicht und im Titel des Sprachmodus-Dialogs („OrbitDesk 0.7.1 ...“, aus `__version__`).
  * Neue Tests `tests/test_orbi_sprachfluss.py` (Turn-Erkennung mit virtueller Zeit, Zusammenführen, Serialisierung, blockierende STT, Quittung, PCM-Weg, STT-Verhalten, Kontext-Cache, Anzeige, Log, Version) und Rücknahme-Tests in `tests/test_orbi_sitzung.py`.
- **OrbitDesk v0.7.0: Orbi als Co-Pilot, Stufe O1 (Gedächtnis, Mehrschritt-Aufträge, belegtes Anstoßen)**:
  * Neue Module `orbi_planer.py` (feste Werkzeugliste, `validieren`, `ausfuehren`, `partner_chat`) und `orbi_sitzung.py` (Verlauf der letzten 10 Wechsel nur im Speicher, Bestätigung, Handlungsweiche, der eine Eingang `antworten` für `_text_input_loop`, `eingabe_senden` und das Textfeld der Übersicht).
  * Änderungen laufen nur nach Bestätigung („ja“ u. ä.; Löschen nur nach „ja, löschen“; Verfall nach 5 Minuten und beim Auflegen). Das Modell schlägt nur Schritte vor; Themen werden exakt aufgelöst (kein Teilstring, kein Raten), Rollen über feste Namen (Antigravity → `agy`), Hermes nur bei ausdrücklicher Nennung. Beim ersten Fehler Abbruch, der Rest wird als „nicht ausgeführt“ genannt.
  * Ohne Modell (kein Schlüssel/Ausfall/ungültiges JSON) laufen die bisherigen Satzmuster nur als Einzelschritt durch dieselbe Prüfung und erst nach „ja“.
  * `thema_uebergeben(anstossen=true)` stößt nur den einen bestätigten Chat (Grund `bestätigt`/`Paar`) an; Rückmeldung je Vorgangsphase (`gesendet`, `im_postfach`, `rolle_gesetzt`, `fehler`/`unklar`). Der alte Chat wird nicht benachrichtigt (`von_chat=None`); `von` ist nur eine Vorbedingung.
  * Datenschutz: `provider.data_collection = deny` in allen Chat-Aufrufen von Orbi (Planer, Frage-Weg, `dynamische_sprachantwort`); keine Chat-Titel/Ordner/Kennungen im Modellkontext; „Inhalt des Chats“, „welche Chats“, „Gedanken von X“ und „neue Chats“ werden lokal vorgelesen (`ist_lokaler_lesebefehl`), ohne Modellaufruf.
- **OrbitDesk v0.6.8: Sprach-Übergabe an Hermes, VAD-Pausentoleranz, Entfernung Argon 5h & Minutentakt-Refresh**:
  * **Sprach-Übergabe an einen Master (`sprach_agent.py`, `sprach_zentrale.py`)**: Neue deterministische Sprachbefehle (*„übergebe an Hermes“*, *„mache die Übergabe an Hermes“*, *„übergebe Thema X an Hermes“*, *„mache die Übergabe“*) führen die Übergabe koordiniert über `assistent.uebergeben(thema, ziel)` aus (Default-Ziel Hermes; ohne Thema das erste aktive aus `paare.aktive()`; ohne aktives Thema ein Hinweistext).
  * **Ergonomische VAD-Pausentoleranz (`sprach_agent.py`)**: Stille-Zähler von 20 auf 50 Chunks (~1.000 ms) und Mindestaufnahme von 6.400 auf 12.800 Bytes (~400 ms) — Denkpausen schneiden die Spracheingabe nicht mehr ab.
  * **Argon 5h entfernt, echte Wochenberechnung (`signale.py`, `uebersicht.py`)**: Genau 5 Quotenbalken (Gemini 5h/Woche, Argon Woche, GPT/Claude 5h/Woche). Argon rechnet auf ungedeckten 7-Tage-Rohschritten (`steps_7d_raw`, Limit 1500, Initialwert 36.0); Probes-Kaskade (`used_percent_woche` → `used_percent` → `used_percent_5h`) samt 429-Erzwingung.
  * **Frische Messung beim Start & Minutentakt (`uebersicht.py`, `leiste.py`, `signale.py`)**: Beim Start der Übersicht und beim Klick auf „↻ Aktualisieren“ werden Gemini, Claude und Codex frisch im Hintergrund gemessen; der Cache-Refresh läuft alle 60 Sekunden.
- **OrbitDesk v0.6.7: Dynamische Fast-Brain Sprachausgabe (LLM-Veredelung aller Orbi-Befehle)**:
  * **Zwei-Stufen-Ausführung (`sprach_agent.py`)**:
    - Deterministische Aktionen (Themen-Umbenennung, Quoten, Status, Wer rechnet, Chat-Inhalt, etc.) werden weiterhin absolut präzise und atomar ausgeführt (`fakten = befehl_verarbeiten(prompt)`).
    - Neue Funktion `dynamische_sprachantwort()` und SSE-Streaming in `stream_openrouter_antwort()` verpacken die Faktenlage via Fast-Brain LLM (`deepseek/deepseek-v4.1-flash`) in 1–2 flüssige, sympathische und abwechslungsreiche Sprachantworten für Robin (Klaus TTS).
    - Deaktiviertes Reasoning (`"reasoning": {"enabled": False, "max_tokens": 0}`) für minimale Latenz (< 500 ms TTFT).
  * **Natürlicher, sympathischer Sprechstil (`EVERLAST_SPEECH_STYLE`)**:
    - Abkehr von roboterhafter Kälte hin zu partnerhafter, charmanter und empathischer Konversation mit variierenden Satzanfängen.
    - Striktes Verbot jeglicher Markdown-Formatierung (`*`, `#`, ```, `_`, `[]`) für nahtlose Sprachausgabe.
  * **100 % ausfallsichere Fallback-Garantie**:
    - Bei fehlendem API-Schlüssel, Netzwerkunterbrechung oder Timeout erfolgt ein sofortiger, eleganter Fallback auf die deterministischen Fakten ohne Latenz oder Crash.
  * **Voll-Duplex Integration**:
    - Sowohl die asynchrone 4-Queue Pipeline als auch synchrone Eingaben (`JarvisLiveSession.eingabe_senden()`) nutzen die dynamische Sprachveredelung.
- **OrbitDesk v0.6.6: Orbi Live-Aktivitätswächter, Themen-Umbenennung, Chat-Inspektion & Hermes-Schutzschalter**:
  * **Atomare Themen-Umbenennung (`assistent.py`, `modi.py`, `paare.py`)**:
    - Neue Funktion `thema_umbenennen(alt, neu)` migriert alle 16 aktiven Speicherbereiche (`paare.json`, `themenmodi.json`, `ziele/`, `projekte.json`, `zuordnung.json`, `arbeitsweise.json`, `pruefer.json`, `wartet/`, `kosten/`, `matrix-konfiguration.json`, `alle-vorher.json`, `auftraege/`, `postfach/`, `wartende_tasks.json`, offene Vorgänge und Übergabe-Dateien) atomar und rückstandslos inkl. Audit-Trail in `protokoll.jsonl`.
    - Sprachbefehle *„Benenne das Thema X um in Y“* in `sprach_agent.py` und `sprach_zentrale.py`.
  * **Echte Live-Erkennung aktiver Agenten (`chat_inspektor.py`)**:
    - Funktionen `agent_ausfuehrungs_status` und `wer_rechnet_gerade()` prüfen sekundengenau mtime, `USER_INPUT`, `PLANNER_RESPONSE` (Tool-Calls) in `transcript.jsonl` und Hermes `state.db`.
    - Sprachbefehle *„Wer rechnet gerade?“*, *„Welche Agenten führen aus?“*.
  * **Präzise Chat-Inhaltszusammenfassung (`chat_inspektor.py`, `sprach_zentrale.py`)**:
    - Funktion `chat_inhalt_zusammenfassung(thema)` fasst den letzten Nutzerauftrag und die letzte Modellaktion in 1–2 mundgerechten TTS-Sätzen zusammen (*„Inhalt dieses Chats“*).
  * **Autonome Themen-Delegation & Hermes-Schutzschalter (`sprach_agent.py`)**:
    - `neues_thema_anlegen_und_delegieren` delegiert große Aufgaben autonom an den besten freien Harness (Claude vor Codex vor Antigravity mit Gemini 3.8 Flash).
    - Hermes-Schutzschalter: Sind alle 3 Primär-Harnesse an der 95%-Schaltschwelle, stoppt Orbi und fragt Robin (Human-in-the-Loop; Hermes wird nie autonom geschaltet).
    - Orbis Fast-Brain System-Prompt um Leitwarten-Rolle, Thementabelle und Live-Aktivitäten geschärft.
- **OrbitDesk: Jarvis Live-Aktivität, Subagent-Recherche, 6 Quotenbalken & Kostenmanagement**:
  * **Thema `kosten-management` als vollwertiges Projekt**:
    - Registrierung in `paare.json` mit Nil-UUID und Übergabedatei `.hermes/uebergabe/laufend/kosten-management.md`.
    - Themen-Löschdialog (`uebersicht.py`) nutzt die Vereinigungsmenge aus `paare.json` und `themenmodi.json`, sodass auch Themen ohne aktiven Codex-Chat verwaltet und sauber entfernt werden können.
  * **UI-Entrümpelung & Status-Absicherung**:
    - Altes weißes Texteingabefeld, „Reden / Senden“- und „Stopp“-Knöpfe aus der Kopfleiste entfernt; Interaktion läuft rein über den prominenten Live-Anruf.
    - Status- und Pegel-Guards verhindern, dass nachlaufende Thread-Callbacks im aufgelegten Zustand die Anzeige auf „Klaus spricht …“ oder „Jarvis hört zu …“ verfälschen; verlässlicher Zustand „● Jarvis bereit“ bei Pegel 0 %.
  * **6 Quotenbalken für Gemini & Antigravity**:
    - Anzeige von genau 6 Balken: `Gemini 5h`, `Gemini Woche`, `Argon 5h`, `Argon Woche`, `GPT/Claude 5h`, `GPT/Claude Woche`.
    - Unterstützung von `antigravity_probes.json` im Live-Betrieb (Argon im 429-Limit, GPT/Claude aktiv) mit vollem dynamischem Fallback für synthetische Tests (`== 50.0 %` und `== 100.0 %`).
    - Schrittdeckelung (max. 30 Schritte/Sitzung im 5h-Fenster) verhindert Verfälschungen durch kumulative historische Konversationen.
  * **Projekt-Aktivität & Kontext-Abfragen per Sprache (`sprach_zentrale.py`, `sprach_agent.py`)**:
    - Abfragen wie *„Was waren die letzten Projekte?“* und *„Was wurde bei <thema> zuletzt bearbeitet und was ist da grad zu tun?“* liefern präzise Status-, Commit- und Goal-Daten.
    - Aliase und robuste Namensnormalisierung (z. B. *„personal ai agent“*, *„kostenmanagement“*, *„master-schalter“*).
  * **Asynchrone Subagenten-Recherche mit Audio-Rückmeldung**:
    - Sofortige gesprochene Quittung (*„Ich schaue kurz im Hintergrund nach und melde mich gleich bei dir mit dem Ergebnis.“*), gefolgt von Hintergrund-Ermittlung und Vorlesen des Ergebnisses.

- **OrbitDesk: Ausbau zur verlässlichen Multi-Agentic-Steuerzentrale**:
  * **Chat-Weck-Automatik & Refresh (`agy_senden.py`, `assistent.py`)**:
    - Automatischer Refresh veralteter oder abgelaufener Antigravity-Verbindungsdaten aus der Prozessumgebung in `agy-server.json`.
    - Differenzierte Weck-Statuscodes (`GEWECKT`, `POSTFACH_BEREIT`, `NICHT_ERREICHBAR`, `VERBINDUNG_FEHLT`, `FEHLER`).
    - Im Wechselassistenten wird das Weck-Ergebnis im Protokoll verzeichnet und bei Nichterreichbarkeit transparent als `Chat-Wecken: ... (Postfach bereit)` im Vorgang ausgewiesen, statt Weckfehler stumm zu verschlucken.
    - Vollständig abgesichert durch `tests/test_agy_senden.py` (8 Tests grün).
  * **Versioniertes Goal- & Fortschritts-Tracking (`ziele.py`, `uebergabe.py`)**:
    - Neues Modul `ziele.py` zur Verwaltung strukturierter, versionierter Goal-Objekte (`titel`, `zieltext`, `abnahmekriterien`, `entscheidungen`, `offene_aufgaben`, `belegter_fortschritt`, `naechster_schritt`, `status`, `gewuenschte_besetzung`, `tatsaechliche_zustaendigkeit`, `laufende_arbeit`, `wartegrung`).
    - Optimistic Locking / CAS (`ZielKonfliktFehler`) zur Vermeidung von Überschreibungen durch parallele Agenten.
    - Getrennter Nachweis für Zustellung (`zustellungs_nachweis` / delivered) und Annahme (`annahme_ack` / accepted), um doppelte Ausführung verlässlich auszuschließen.
    - Vollständige Handoff-Integration: `uebergabe.paket_bauen` übernimmt das versionierte Goal und den belegten Fortschritt in den Markdown-Abschnitt `## Goal & Fortschritt`.
    - Vollständig abgesichert durch `tests/test_ziele.py` (6 Tests grün).
  * **Budget-, Token- und Delegations-Schutz („Hamster-Einstellungen“, `kosten_budget.py`)**:
    - Präzise Kosten- und Token-Erfassung für Azure Foundry Luna, OpenRouter DeepSeek Flash, Sol, Opus und Sonnet.
    - Zwingende Delegationsregel (`DelegationsPflichtFehler`): Große Dokumenten-Scans, Datei-Durchsuchungen und Routineaufgaben (> 15.000 Tokens) dürfen nicht von teuren Modellen (GPT-6 Sol / GPT-6.1 Sol / Claude Opus) ausgeführt werden. Schützt wirksam vor 150-Euro-Token-Explosionen.
    - Projektweites Budget-Limit mit automatischer Warnung bei 80 % und Blockade bei Erreichen des Limits.
    - Vollständig abgesichert durch `tests/test_kosten_budget.py` (4 Tests grün).
  * **OrbitDesk MCP-Server (`mcp_server.py`)**:
    - Lokaler Standard-MCP-Server über JSON-RPC (`stdio`) zur nahtlosen Anbindung an den Personal AI Agent (Code-Chat und Werkzeuge).
    - Bereitgestellte Tools: `orbitdesk_status`, `orbitdesk_goal_lesen`, `orbitdesk_goal_aktualisieren`, `orbitdesk_chat_wecken`, `orbitdesk_kosten_status`.
    - Vollständig abgesichert durch `tests/test_mcp_server.py` (3 Tests grün).
  * **Sprachsteuerungs-Zentrale („Telefonagent“ / Voice-Rolls-Mode, `sprach_zentrale.py`)**:
    - Aggregiert den gesamten Leitwarten-Zustand für Text-to-Speech:
      - `was_laeuft_wo()`: Aktuelle Worker, laufende Arbeit und nächste Schritte.
      - `offene_pruefungen_und_blocker()`: Anstehende Prüfungen und Wartegründe.
      - `fragen_an_robin()`: Blocker oder Punkte, die Robins Entscheidung erfordern.
      - `thema_ansage(thema)`: Kompakte Einzelzusammenfassung.
    - Vollständig abgesichert durch `tests/test_sprach_zentrale.py` (4 Tests grün).
  * **OrbitDesk CLI-Befehle (`cli.py`, `tests/test_cli_orbitdesk.py`)**:
    - `masterwechsel goal THEMA [--json]`: Versioniertes Goal abfragen.
    - `masterwechsel goal-setzen THEMA [--titel ...] [--ziel ...] [--abnahme ...] [--schritt ...]`: Goal anlegen oder mutieren.
    - `masterwechsel kosten [THEMA] [--json]`: Budget- und Modellkosten einsehen.
    - `masterwechsel sprache [was-laeuft-wo|pruefungen|fragen|ansage] [THEMA]`: Direkte Sprachabfrage.
    - `masterwechsel mcp`: Startet den OrbitDesk MCP-Server über stdio.
    - Vollständig abgesichert durch `tests/test_cli_orbitdesk.py` (3 Tests grün).

  * **OrbitDesk Cockpit-Frontend & Dialoge (`uebersicht.py`, `uebersicht_tabelle.py`, `chat_discovery.py`)**:
    - `🎙 Sprachmodus`: Telefonagent-Dialog mit strukturierten Ansagen („Was läuft wo?“, „Offene Prüfungen“, „Fragen an Robin“) und Live-Vorlesefunktion (Windows SAPI5 / PowerShell TTS).
    - `🎯 Goals & Cockpit`: Interaktiver, versionierter Goal-Editor mit Optimistic Locking (CAS), Abnahmekriterien, Entscheidungsjournal und nächstem Schritt.
    - `🔍 Neue Chats (N)`: Automatische Erkennung aktiver Chats über alle 4 Harnesses (Antigravity SQLite, Codex JSON, Claude Code Sessions, Hermes SQLite `state.db`) mit Ein-Klick-Übernahme als neues Thema.
    - `💰 Budgets & Foundry/OpenRouter`: Live-Kostenübersicht für Azure Foundry (`gpt-6-luna`) und OpenRouter (`deepseek-v4.1-flash`) mit Budgetgrenzen und Delegationsschutz (> 15k Tokens an Luna/Flash).
    - `🌐 Hermes Status & Web`: Schneller Absprung und Erreichbarkeitsprüfung für das Hermes Status-Frontend (`http://127.0.0.1:8080/hermes_status.html`).
    - Desktop-Starter: Verknüpfung `OrbitDesk.lnk` und Skripte `OrbitDesk.cmd`, `orbitdesk.ps1` auf dem Windows-Desktop bereitgestellt.

### Behoben
- **Release-Bau:** Der Tag-Job installierte `-e .` ohne das Extra `leiste`. PyInstaller baute trotzdem mit Exit 0,
  aber ohne Pillow und pystray (Warnliste: `missing module named PIL`, `… pystray`; EXE 13,4 statt 20,9 MB).
  Jetzt `.[leiste]` und ein Prüfschritt, der genau diese Warnung zum Abbruch macht. Lokal nachgebaut am 19.11.;
  die EXE wurde nicht gestartet.
- **Direktübergabe im Pop-up (`_uebergabe_direkt_starten`)**:
  * Aufruf korrigiert: `self._im_hintergrund(aktion)` statt des blockierten `_ausfuehren`, Rückgabetyp `um.Ergebnis` statt `AktionErgebnis` und Attribut `vorgang.id` statt `vorgang.vorgang_id`.

### Hinzugefügt
- **Status- und Integritätsdokumentation (`STATUS.md`)**:
  * Zentrale Dokumentation der Light-Version mit Modulintegritätsübersicht (alle 52 Module fehlerfrei importierbar), Performance-Messwerten (~3 MB RAM, 0% CPU) und Start-Wegen.
- **Start- & Steuerungs-Skripte (`masterschalter.ps1`, `masterschalter.cmd`)**:
  * PowerShell-Skript `masterschalter.ps1` (und `masterschalter.cmd`) zum sauberen Starten, Prüfen und Neustarten der Komponenten (`master-schalter-gui.exe`, `master-leiste-gui.exe`).
  * Unterstützt Schalter: `-NurLeiste`, `-NurUebersicht`, `-Stop`, `-Status`.
  * `neustart.ps1` und `neustart.cmd` bleiben als Aliase erhalten.
  * Desktop-Verknüpfung `Master-Schalter.lnk` direkt auf Robins Windows-Desktop eingerichtet.
- **Windows Executables & Autostart (`pyproject.toml`, Autostart / `shell:startup`)**:
  * Eigenständige Windows-Executables unter `.venv/Scripts/`: `master-schalter-gui.exe` (Übersicht ohne Konsolenfenster), `master-leiste-gui.exe` (Taskleisten-Tray ohne Konsolenfenster), `master-schalter.exe`, `master-leiste.exe` und `masterwechsel.exe`.
  * Autostart-Verknüpfungen für Windows Login (`shell:startup`): `Master-Schalter.lnk` startet direkt die `master-schalter-gui.exe` und `Master-Schalter-Leiste.lnk` die `master-leiste-gui.exe`.
  * Entkoppeltes Skript `leiste_starten.cmd` auf Ausführung der `master-leiste-gui.exe` angepasst mit Prozess-Doppelstartschutz.
- **Dynamische Argon- & Gemini-Limit-Anzeige (`signale.py`, `uebersicht.py`)**:
  * Kontingentkarte liest den aktuellen Argon-Status dynamisch aus `gemini-kontingent.json` und zeigt `Argon: Limit (100 %)` bei verbrauchtem Kontingent bzw. `Argon: OK`.
  * Detailanzeige im Limit-Monitor unterscheidet präzise zwischen `Argon-Limit`, `Gemini 3.8 Flash (Master & Worker)` und `Gemini 2.5 Pro (Eingeschränkt / Ältere Generation)`.
- **Themen-Workflow & Master-Rotation konfigurierbar (`matrix_konfiguration.py`, `uebersicht.py`, `chat_discovery.py`)**:
  * Master-Rotationen (`Antigravity ➔ Hermes ➔ Codex`, `Integrative Maschine (Claude Opus 5.5 ➔ Argon ➔ Gemini 3.8 Flash)`, `Codex ➔ Antigravity ➔ Hermes`, `Hermes ➔ Antigravity ➔ Codex`, `Claude ➔ Codex ➔ Antigravity`, `Standard`) pro Thema frei einstell- und speicherbar (`mk.themen_einstellungen_schreiben`).
  * Neuer Konfigurationsbereich *Themen-Workflow & Master-Rotation* im Matrix-Dialog integriert: Beliebiges Thema auswählen, Rotation/Preset anpassen und mit einem Klick sichern.
  * *Neues Thema anlegen* belegt Prüfer, Ausführer und Master-Rotation automatisch gemäß dem gewählten oder erkannten Erst-Master vor und speichert die Konfiguration.
  * Chat-Erkennung (`chat_discovery.py`) um Claude-Code-Erkennung erweitert (`claude_chats_finden`): Prüft alle Institutionen (Antigravity, Codex, Claude) auf neue Chats, sofern sie nicht im Kontingent-Limit liegen.
- **Workflow- & Matrix-Profile mit Presets (`matrix_konfiguration.py`, `uebersicht.py`)**:
  * Vollständig konfigurierte Matrix mit Vorlagen:
    - `Standard (AGENTS.md)` (Kaskade Claude Opus -> GPT-6 Sol -> DeepSeek)
    - `Integrative Maschine (Claude Opus 5.5)` (Claude Opus 5.5 führt als Master, Gemini 3.8 Flash als Worker)
    - `Antigravity & Argon (Google AI)` (Argon als Master wenn verfügbar, Gemini 3.8 Flash als Worker)
    - `Gemini 3.8 Flash Fokus` (Gemini 3.8 Flash als Master und Worker)
    - `DeepSeek Notlauf (Budget)`
  * Tabellarische Zuordnung mit Dropdowns für jede Lage (Lage 1, 2A, 2B, 3) über alle 3 Rollen: Thinker (Master), Reviewer (Prüfer), Worker (Ausführer).
  * Antigravity-Rolle und bevorzugtes Modell frei konfigurierbar und persistent gespeichert.
- **Multi-Plattform Limit-Monitor & Detailanzeige (`limits_dialog_oeffnen`, `alle_limits_lesen`)**:
  * Neuer Button `📊 Limits & Verbräuche …` in der Kopfleiste.
  * Zeigt aufgeschlüsselte Kontingente, Rolling-Windows und Modellstatus aller 4 Plattformen:
    - Gemini / Antigravity: Argon-Limit (Agenten-Ausführung), Gemini 2.5 Pro (Thinker), Gemini 2.5 Flash (Worker), Flash Lite.
    - OpenAI ChatGPT Plus (Codex): 5h- und Wochenfenster, GPT-6 Sol / GPT-6 Luna.
    - Anthropic Claude Pro: 5h- und Wochenfenster, Claude Opus 5.5 / Claude Sonnet 5.5.
    - OpenRouter API: DeepSeek V4.1 Flash für Lagen 2A, 2B und 3.
- **Tabellen-Entstörung & Spaltenbereinigung (v0.5.0)**:
  * Gelbe Unterzeilen (`row.details`) vollständig aus der Tabelle entfernt: Jede Themenzeile ist ruhig und strikt einzeilig.
  * Spalte `Modell` aus der Tabelle entfernt: Tabelle ist übersichtlicher und bietet mehr Platz für die relevanten Spalten.
  * Veralteter oberer Sammelknopf `Übernehmen ...` entfernt (Steuerung erfolgt gezielt pro Thema via `Übergabe ...`).
  * Konkrete Anzeige in Dropdowns: `Prüfer` und `Ausführer` zeigen direkt das aufgelöste Modell (z. B. `Auto (Codex · App-Standard)`, `Workflow (Hermes · DeepSeek V4.1 Flash)`) statt nichtssagender Abstraktionen wie `Automatisch` oder `Workflow`.
- **Workflow- & Matrix-Konfigurator („Nach Kontingent“)** (`matrix_konfiguration.py`):
  * Neuer Button `⚙ Matrix & Workflow …` in der Kopfleiste.
  * Modaler Konfigurationsdialog zur Definition von „Nach Kontingent“ nach den 4 Nutzungslagen aus `AGENTS.md` (Lagen 1, 2A, 2B, 3).
  * Zuweisung von Thinker (Master), Reviewer (Prüfer), Worker (Ausführer) und Modellen sowie Gemini/Antigravity-Rolle.
  * Persistierung in `matrix-konfiguration.json` mit Fallback auf Standardwerte.
- **Automatische Chat-Erkennung für Themenneuanlage** (`chat_discovery.py`):
  * Durchsucht Antigravity (`conversation_summaries.db`), Claude und Codex nach neuen Chats.
  * Ignoriert Plattformen im Limit und filtert bereits registrierte Themen aus.
  * `+ Thema anlegen …` schlägt neu erkannte Chats automatisch vor und belegt Name und Erst-Master vor.
- **Erweiterte Kontingentanzeige**:
  * Anzeige von Argon-Status (`Argon: OK`) und Modell-Verfügbarkeiten in der Gemini/Antigravity-Karte.

- **Frontend-Redesign & Entrümpelung der Themenzeilen**:
  * Dropdowns im Dark-Theme mit hohem Kontrast (`Dunkel.TCombobox` mit dunklem Grund und weißer Schrift).
  * Zweizeiliger Detail-Fließtext unter jeder Zeile entfernt: Themenzeilen sind nun kompakt und einzeilig.
  * Farbenspiel modernisiert: Grelle Rostrot-Töne durch modernes Developer-Blau (`AKZENT_PRIMAR = "#3b82f6"`) ersetzt.
  * Veraltete Knöpfe unten (*Alle nach Kontingent*, *Alle wie vorher*, *Übergabe starten …*) und störende untere Boxen entfernt; die Tabelle nutzt nun die volle Fensterhöhe.
- **Direkte Übergabe pro Zeile & Pop-up-Dialog**:
  * Neue Spalte *Aktion*: Bei geändertem Master erscheint der Knopf *Übergabe …*.
  * Klick öffnet ein modales Pop-up mit den Optionen *„Jetzt aktuellen Master unterbrechen“* (Sofortübernahme) und *„In Warteschlange geben“* (`abgabe_modus="warten"`).
- **Gemini / Antigravity Kontingentanzeige**:
  * Dritte Karte für Gemini / Antigravity im Kontingentbereich (`signale.gemini_lesen`, `AKZENT_GEMINI = "#4285f4"`).
- **Neues Thema anlegen & Workflow-Vorgaben**:
  * Knopf *+ Thema anlegen …* in der Entwurfsleiste mit Dialog für automatische Workflow-Vorgaben und Master-Rotation.
- **Automatische Übergabe Codex → Antigravity bei Codex-Limit** (neu `agy_automatik.py`): erreicht Codex bei
  frischer Messung (≤ 10 min) im 5h- oder Wochenfenster die Schwelle und ist Claude nicht frei, gehen alle aktiven
  Paare, deren Besitzmarke `codex` trägt und deren Profil-Master `kontingent` oder `codex` ist, an `agy`. Fehlt in
  `zuordnung.json` ein bestätigtes `agy:<kennung>` für das Thema, legt `agy_senden.neues_gespraech` über
  `language_server.exe agentapi new-conversation --title="Thema: <thema>"` ein neues Antigravity-Gespräch an und
  bestätigt die Zuordnung. Danach wird `<thema>@codex:<reset>` in `automatik_ausgeloest.json` vermerkt (höchstens ein
  Versuch je Thema und Codex-Limitfenster; bei gescheiterter Chat-Anlage wird **nicht** vermerkt, der nächste Takt
  versucht es erneut) und `assistent.uebergeben(thema, "agy", von_chat=None, nach_chat=agy:<kennung>)` gestartet.
  Themen mit laufendem/blockierendem Wechselvorgang (`WECHSEL_BLOCKIEREND`) oder Modus-Zwischenmarke bleiben unberührt.
  Die Leiste ruft den Lauf im Automatiktakt nach `automatik.lauf()` auf (nur bei Hauptschalter an).
  Tests: `test_agy_automatik.py`.
- **Antigravity-Transport `agy_senden.py`**: `nachricht_senden` (`agentapi send-message`) weckt nach dem Einlegen der
  Übernahmenachricht ins Postfach zusätzlich das Ziel-Gespräch (`assistent._zustellen`, nur ohne Test-Transport; das
  Postfach bleibt der maßgebliche Weg, die Quittung erzwingt die Gültigkeit). Weil `leiste.py` außerhalb des
  Antigravity-Prozessbaums läuft, speichern `agy_hook` und `masterwechsel postfach agy …` die lokalen
  Verbindungsvariablen (`ANTIGRAVITY_LS_ADDRESS`, `ANTIGRAVITY_CSRF_TOKEN`, `ANTIGRAVITY_AGENTAPI_EXE`, …) in
  `agy-server.json` im Datenordner; sie werden nie ausgegeben oder protokolliert. Aufruf immer als Argumentliste
  ohne Shell (kein `agentapi.bat`).
- **Übersicht: „Übernehmen …“ ist angebunden** (`uebersicht_modell.entwurf_uebernehmen_aktion`,
  `uebersicht.Fenster.entwurf_uebernehmen`): aktiv nur bei offenen Entwürfen ohne Konflikt/Hinweis, schreibbarer
  Aufnahme und prüfbarem Wechselstatus; die Rückfrage listet jede Änderung, die Übernahme läuft im Hintergrund je
  Thema (`modi.master_setzen`, `pruefer_wahl.setzen`, `modi.worker_setzen`, `modi.modell_setzen`, `modi.vibe_setzen`,
  `paare.aktiv_setzen`); erfolgreich übernommene Themen verlieren ihren Entwurf, der Bericht nennt je Thema Erfolg
  oder Fehler.
- **Ausführer Antigravity in der Modellspalte**: `modell_liste` zeigt fest „Standard“ (gesperrt), der Entwurf lehnt
  eine Modellwahl mit „Antigravity verwendet den Standard des Werkzeugs“ ab.
- **Antigravity (agy) als vierte Themenrolle** (v0.6.0): `modi.MASTER_WERTE`, `WORKER_WERTE`, `ZIEL_ROLLEN`,
  `anzeige.MASTER_AUSWAHL`/`WORKER_AUSWAHL`, `kurz.MASTER_WERTE`, `chat_zuordnung.WERKZEUGE`, `postfach.ZIELE` und
  `status.WERKZEUGE` kennen `agy`; `besitz.AGY` ist die neue Besitzmarke. Zwei Stellen prüften den Besitz gegen
  eine feste Liste und wären sonst **rot** geworden: `modi._umschalten_gesperrt` (Übernahme bei Besitz `agy`) und
  `modi.geschuetzt`/`master_setzen_wenn`. Sammelbefehle (`alle kontingent`/`zurueck`) lassen wie bei Hermes auch
  eine Antigravity-Rolle stehen (`alle.GESCHUETZT`, Meldung `ausgelassen (Antigravity)`). Die Prüfer-Vorschau
  (`kurz.pruefer_text`) behandelt Antigravity als eigene Modellfamilie; Prüfer bleibt Codex.
  Tests: `test_modi.py`, `test_anzeige.py`, `test_leiste.py`, `test_uebersicht.py`, `test_alle.py`.
- **Chat-Register kennt Antigravity** (Quelle `agy`): liest `~/.gemini/<Ausprägung>/conversation_summaries.db`
  (`antigravity`, `antigravity-cli`, `antigravity-ide`), Tabelle `conversation_summaries`, ausschließlich die
  Spalten `conversation_id`, `title`, `last_modified_time`, `workspace_uris` (Reihenfolge, Arbeitsordner als
  Windows-Pfad aus `file://`-Adressen). Inhalts-Spalten werden nie angefasst (G9). Status wie bei den anderen
  Quellen: `ok`, `fehlt`, `schema unbekannt`, `nicht lesbar: <Klasse>`; eine unlesbare Ausprägung verdrängt eine
  lesbare nicht. Die Testumgebung (`conftest.py`) lenkt die Quelle automatisch auf Nichtvorhandenes um – kein Test
  liest echte Antigravity-Daten. Umgebungsvariable: `MASTER_SCHALTER_AGY_HEIM`. Tests: `test_chat_register.py`.
- **Antigravity-Empfang per Hook** (neu `agy_hook.py`, `python -m master_schalter.agy_hook EREIGNIS`): der
  Ereignisname kommt aus `sys.argv` (Antigravity legt ihn nicht auf stdin), gelesen werden nur `conversationId`
  und `invocationNum`. `SessionStart`/`PreInvocation`/`PostInvocation` melden `arbeitet` und spielen Postfach- und
  Auftragstexte als `injectSteps[].systemMessage.systemMessage` ein; `Stop` meldet `ruht` und antwortet bei
  vorliegender Nachricht `{"decision": "continue", "reason": …}`, sonst `{}` – **erst danach** wird bestätigt
  (Datei nach `erledigt/`). Weil Antigravity kein `stop_hook_active` kennt, zählt eine Schleifenbremse die
  Fortsetzungen je Gespräch (`AGY_STOP_MAX` 3, `agy-stop.json` im Datenordner, Rückstellung bei
  `invocationNum == 0`, Verfall nach 1 h); ohne sie liefe der Agent endlos. Jeder Fehler endet mit Rückgabe 0 ohne
  Ausgabe. Belegprobe: `<Arbeitsbereich>/.agents/hooks.json`. Tests: `test_agy_hook.py` (37).
- Hauptschalter Automatik im Leistenmenü (unter Themenzahl und Lage): „Hauptschalter Automatik: an“ mit Haken. Asymmetrisch
  sicher: Klick bei „an“ schaltet sofort aus (`anzeige.automatik_setzen(False)`, Menü wird aktualisiert); bei „aus“ steht
  „… aus – einschalten in der Übersicht …“ und der Klick öffnet nur die Übersicht (Ja/Nein-Rückfrage, Standard Nein) – das
  Menü ruft `automatik_setzen` nie mit `True` auf. Maßgeblich ist der frisch gelesene Zustand. Schreibfehler ⇒ Menüzeile
  „Automatik nicht geändert (<Klasse>)“ bis zur nächsten Aktualisierung, kein Absturz. Tests: `test_leiste.py`.
- Verwaiste „Prüfung läuft“-Meldung erkennen: `pruefkreis.wartet_melden` schreibt zusätzlich `"pid"`; `wartet.Meldung` hat
  `pid` (optional, kaputte Werte ⇒ keine pid), neu `wartet.lebt` (Windows: `OpenProcess`/`GetExitCodeProcess`, 87 ⇒ beendet,
  5/anderes ⇒ unbekannt; sonst `os.kill(pid, 0)`), `startzeit` (Windows `GetProcessTimes`) und `verwaist` (beendet oder
  nach der Meldung gestartet). Master-Status und Übersicht hängen „(verwaist – Prozess beendet; `warte THEMA --fertig`
  räumt auf)“ an; es wird nichts automatisch gelöscht. Tests: `test_wartet.py`, `test_pruefkreis.py`.
- Messzugang erneuert sich einmal selbst: Endet `claude_messen.messen` mit `anmeldung_abgelaufen` (Parameter
  `erneuern=True`), startet `claude_anmeldung.erneuern` genau einmal `claude auth status` (ohne Konsole, Ausgabe nach
  `DEVNULL`, 30 s Frist, Prozessbaum-Ende bei Timeout, wirft nie) und `messen` liest genau einmal neu. Gedrosselt auf einen
  Versuch je 30 min über alle Prozesse: Sperre `claude-erneuerung.lock`, Zeitstempel `claude-erneuerung.json` wird vor dem
  Start geschrieben, nicht schreibbar ⇒ kein Versuch (fail-closed), kaputt oder mehr als 30 min in der Zukunft ⇒ gilt
  als alt; die Uhrzeit wird erst unter der Sperre genommen, `taskkill` startet ohne Konsolenfenster (Codex-R1). Bleibt der Zugang
  abgelaufen: „Claude-Messzugang abgelaufen – automatische Erneuerung um HH:MM ohne Erfolg; …“. Wirksamkeit nicht belegt
  (README nennt die Erkennung). Tests: `test_claude_messen.py`, `test_claude_anmeldung.py` (u. a. zwei echte Unterprozesse);
  `conftest.py` ersetzt `claude_messen.cli_erneuern` automatisch, damit kein Test die echte CLI startet.
- Arbeitsweise je Thema (`protokoll` Standard | `vibe`): neues Modul `arbeitsweise.py`, Datei `arbeitsweise.json`
  (`{"version": 1, "themen": {thema: "vibe"}}`, streng gelesen, atomar geschrieben, nicht im Profilformat
  `themenmodi.json`). CLI `masterwechsel vibe THEMA an|aus` (nur von Hand; `modi.vibe_setzen` unter der Themensperre;
  Thema muss existieren; idempotent; nennt die Regel). `profil --json` ergänzt `arbeitsweise` und bei Vibe `vibe_regel`
  (bisherige Felder unverändert), `profil` (Text) zeigt dasselbe. Der Master-Status endet die Themenzeile bei Vibe auf
  „· VIBE“ (ungültige Datei: „· Arbeitsweise ?“ plus Hinweis). Übersichtsfenster: Spalte „Arbeitsweise“ und Umschalter
  mit Rückfrage (`uebersicht_modell.arbeitsweise_aktion`).
- Vorrang Vibe vor der Workerwahl: Vibe nur mit Ausführer Claude. `vibe an` und jedes Schreiben eines Profils mit anderem
  Ausführer bei Vibe werden abgelehnt (zentral in `modi._speichern` und vor der ersten Besitzmarke in
  `modi._umschalten_gesperrt`, damit auch `modus THEMA hermes-codex`, `master-setzen`, `alle` und der Wechselassistent
  geschützt sind). Ist `arbeitsweise.json` nicht lesbar, werden Profile mit anderem Ausführer als Claude fail-closed
  nicht geschrieben.
- Bei Vibe nennen Master-Status, Übersicht, `profil` und `master-setzen` „Prüfer Master-Kurzprüfung (Vibe, keine
  Codex-/Hermes-Gegenprüfung)“ statt des pruefkreis-Prüfers; der Worktree-Hinweis der Prüfer-Vorschau entfällt für Themen
  ohne Paar, weil diese immer im Hauptbaum schreiben (Codex-Ergebnisprüfung R1).

- `masterwechsel thema-anlegen THEMA [--master …]`: Thema ohne Codex-Paar (Profil plus Besitzdatei im Hauptarbeitsbaum,
  `modi.thema_anlegen`, `besitz.exklusiv_schreiben`); Reihenfolge Profil → Besitzdatei exklusiv, Wiederaufnahme einer halben
  Anlage („ergänzt“), Überschreibschutz für vorhandene Besitzdateien, Hauptbaum-Pflicht auch aus einem Git-Worktree.
- `modi._paar_pruefen(ohne_paar=True)`: Themen ohne Paar mit Profil gelten in `master_setzen`/`master_setzen_wenn` (damit
  `alle`), `worker_setzen`, `modell_setzen`, `fuehrt`/`geschuetzt` und `snapshot`; ihr Besitzpfad liegt immer im
  Hauptarbeitsbaum. Wechselassistent, Postfach, Automatik, `master_uebergeben_gesperrt` und `modus THEMA …` verlangen
  weiter ein Paar. Folge: `alle kontingent|zurueck` stellt jetzt auch Themen ohne Paar um (vorher „offen: Thema unbekannt“).

### Geändert
- **CI:** `orbitdesk.yml` testet die volle Suite (lokal 2107 Tests) statt sechs ausgewählter Dateien (29 Tests).
  Die Installation nimmt das Extra `leiste` mit (Pillow, pystray), ohne das 9 Testdateien nicht importierbar waren
  (nachdem #127 die Rollentabelle in `AGENTS.md` an `rollen.py` angeglichen hat).
- **CI:** `orbitdesk.yml` startet bei jedem Pull Request. Der Job `changes` entscheidet per `git diff`, ob die
  Windows-Tests nötig sind; der Sammel-Check `OrbitDesk ok` meldet immer ein Ergebnis und kann deshalb als
  Pflicht-Check für `main` dienen. Push auf `main` und Versions-Tags verhalten sich wie bisher.
- Der Master-Status zeigt Themen ohne Paar mit „· ohne Codex-Paar“ (vorher „kein Paar“) und liest ihren Besitz aus der
  Besitzdatei im Hauptarbeitsbaum (vorher „Besitz unbekannt“).
- Master-Status statt `kurz`: `masterwechsel status` gibt jetzt die Übersicht aus, die bisher `kurz` lieferte (Verbrauch, Lage,
  Matrix, Themen, Sitzungen, Wartet worauf); die alte Zwei-Zeilen-Ausgabe (nur beide Kontingente, `cli.master_zeile`) entfällt.
  `kurz` bleibt als stiller Alias mit gleicher Ausgabe (nicht mehr in der Hilfe). Kopfzeile jetzt „Master-Status · HH:MM · Lage …
  · Hauptschalter Automatik an|aus“ (vorher „Master-Schalter · … · Automatik an“). `warte` meldet „steht im Master-Status“.
  Das Modul `kurz.py` behält seinen Namen (intern). Der lokale Chat-Befehl `/master-status` (gitignoriert, `.claude/commands`)
  liegt außerhalb dieses Pakets.
- Symbol und Menü zeigen keinen globalen Master mehr: der weiße Punkt über dem Balken entfällt (`symbol.bild` ohne
  Parameter `master`; `symbol._farbe` heißt jetzt `symbol.farbe`). Der Tooltip lautet „Lage X · Claude n % ·
  Codex n % verbraucht“ (`anzeige.tooltip_symbol`, 5-Stunden-Fenster) statt „M <Name> L<Lage> | …“, der Menükopf nennt
  die Zahl der Themen je Masterart („Themen: 3 fest · 2 nach Kontingent“, `anzeige.themen_zeile`) statt „Master: …
  seit …“. `masterwechsel status`/`master` und `master.json` bleiben unverändert.
- Leiste: Linksklick (Menüeintrag „Übersicht …“ mit `default=True`) öffnet das Übersichtsfenster als eigenen Prozess
  statt der Benachrichtigung; `fenster_befehl(modul)` kennt `fenster` und `uebersicht`, der Prozessstart steckt in
  `uebersicht_modell.modul_starten`.
- `claude_messen.messen` und `codex_messen.messen` führen den Messfehler-Status nach (Wrapper um die bisherige
  Messung `_messen`); Verhalten, Rückgabe und Ausnahmen bleiben gleich. `kurz` kennt `thema_felder`, `repo_bestimmen`
  und nimmt in `_themen` ein vorgegebenes Repo an; `kurz.verbraucht` ist jetzt `anzeige.verbraucht`.
- CLI: Über Pipes schreiben jetzt alle Befehle außer `statuszeile` UTF-8 auf stdout und stderr, auch Hilfe und Argumentfehler (vorher nur
  `kurz`); `profil`/`master-setzen` kamen über `/master-status` mit verstümmelten Umlauten an.
- `master-setzen` und `profil` (Text) zeigen den Prüfer: „Jetzt: Prüfer …“ nach der pruefkreis-Regel,
  bei „Nach Kontingent“ den Hinweis „Prüfer folgt dem Besitzer“ (`kurz.pruefer_vorschau`); JSON unverändert.
- `kurz`: Jede Themenzeile nennt den Prüfer – dieselbe Regel wie `pruefkreis.py` (Prüfer ≠ Master-Familie):
  Master wie `pruefkreis` ihn liest (`<name>.master`, auch übergeordnetes Thema): Codex ⇒ „Prüfer Hermes (Master
  Codex)“, Claude/Hermes ⇒ „Prüfer Codex“, fehlende/unlesbare Datei ⇒ „Prüfer ? (pruefkreis braucht --master)“.
  Aus einem Git-Worktree liest `kurz` die Besitzdateien im Hauptarbeitsbaum (neu `uebergabe.haupt_wurzel`).
- `kurz`: Jede Limitzeile sagt ausdrücklich „… % verbraucht“ und nennt die Zeit bis zum Reset („Reset in 3 h 33 min,
  01:39“); Überschrift „Kontingent verbraucht:“, „Als Nächstes“ mit „(in …)“. Anlass: „67 %“ war mehrdeutig;
  zuerst „… % übrig“, auf Robins Wunsch (28.10.) nur noch der Verbrauch (`kurz.verbraucht` statt `kurz.rest`).
- Leiste: Eine gescheiterte Claude-Messung steht mit Fehlerart und ggf. HTTP-Code im Log, z. B.
  `Claude-Messung fehlgeschlagen: … [http, HTTP 503]`, `[netz]`, `[antwort]`, `[speichern]` oder eine der
  Anmeldearten `[anmeldung_…]` (vorher nur der
  allgemeine Text; die Ausfälle vom 27.10. 12:11–12:53 ließen sich so nicht mehr erklären). Keine Antwort- oder
  Zugangsdaten im Log; der Anzeigetext im Menü bleibt unverändert.

### Neu
- Übersichtsfenster (`uebersicht.py`, Modell `uebersicht_modell.py`): Kopf mit Uhrzeit, Lage und Hauptschalter
  Automatik, Kontingent als Fortschrittsbalken („n % verbraucht“, Statusfarbe wie das Symbol), Themen-Tabelle mit
  Master-Auswahl, „Alle nach Kontingent“ / „Alle wie vorher“ (Bericht im Textfeld), „Übergabe starten …“,
  „Aktualisieren“, unten „Wartet worauf“ und Sitzungen. Jede Änderung fragt vorher (Ja/Nein, Standard Nein). Eine
  Instanz (`uebersicht.lock`), Aktualisierung alle 5 s im Hintergrund-Thread. Lesen und Schreiben nutzen dasselbe
  `repo` (Hauptarbeitsbaum); Schreiben nur, wenn `repo/.git` ein Ordner ist, sonst „Hauptarbeitsbaum nicht gefunden –
  nur Anzeige“. Plan in vier Fassungen von Codex geprüft.
- Messfehler-Status `messfehler.json` im Datenordner (`signale.messfehler_setzen/_loeschen/_lesen`): Fehler ⇒ Eintrag
  mit Kategorie, festem Text, `seit` (bleibt in der Serie) und `zuletzt`; Erfolg ⇒ Eintrag der Quelle weg; keine
  Verfallsgrenze; Schreibfehler werden verschluckt. `kurz` und die Übersicht zeigen „Claude-Messung scheitert seit
  HH:MM (letzter Versuch HH:MM): …“. Lesen-Ändern-Schreiben unter der Sperre `messfehler.json.lock` (Codex-R1).
- Übersicht nach Codex-Ergebnisprüfung R1: nach einem Lesefehler stehen keine alten Balken mehr (alle „unbekannt“,
  Hinweis „keine aktuellen Messdaten“), Automatik ist „unbekannt“ und nicht umschaltbar; die Balkenfarbe kommt aus
  dem ungerundeten Wert wie beim Symbol (96,6 % bei Schwelle 97 bleibt gelb).
- `masterwechsel alle kontingent|zurueck` (`alle.py`): alle Themen auf einmal nach Kontingent und zurück auf die
  vorher gemerkten festen Rollen (Merkdatei `alle-vorher.json`, nach Abschluss archiviert statt gelöscht). Hermes
  (Master, Besitz, abgebrochener Wechsel) bleibt unberührt. Neu in `modi`: `master_setzen_wenn` – Prüfung, Merken
  und Umschalten unter derselben Themensperre. `kurz` zeigt den Merkstand. Plan in vier Fassungen von Codex geprüft.
- `masterwechsel warte THEMA TEXT…` / `warte THEMA --fertig` (`wartet.py`): „Wartet worauf“ je Thema;
  `kurz` zeigt die Meldungen (älteste zuerst, „seit“, > 24 h „(veraltet?)“) statt der festen Zeile
  „noch keine Statusquelle“; ohne Meldung „Wartet worauf: nichts gemeldet“.
- `masterwechsel kurz` (`kurz.py`): Kurzübersicht für den Chat bei Steuerung über Remote-Sitzungen. Zeigt
  Rest-Limits mit Reset und Messzeit, Matrixlage mit Planer/Prüfer/Ausführer, je Thema Master-Vorgabe,
  Besitzer, Ausführer und wirksame Automatik (aktives Paar + Master „kontingent“ + globale Automatik),
  die drei jüngsten Sitzungen (veraltetes „arbeitet“ markiert), den nächsten Reset im Limit und
  ausdrücklich „Wartet worauf: noch keine Statusquelle“. Nur lesend; über Pipes UTF-8.
- `kurz` zeigt je Sitzung das Thema, wenn die Zuordnung Chat → Thema bestätigt ist (`zuordnung.json`);
  sonst „Thema nicht zugeordnet“. Keine Vermutung aus Titel oder Ordner.
- Tests `tests/test_kurz.py` (13), u. a. Rest statt Verbrauch, Automatik-Bedingung, unlesbarer Besitz,
  nur-lesend-Nachweis und UTF-8 über eine Pipe (ohne die Umstellung rot).

## [0.5.1] – 2026-10-27

Aufträge an Claude, Claude-Anmeldung und P9 (Codex-Kontingent aktiv messen).

### Neu
- **Aufträge an Claude (v0.5.1):** `masterwechsel claude-auftrag` legt einen Auftrag für eine Claude-Code-Sitzung
  ab (Verweis auf eine `.hermes/`-Datei, gemeinsame Dateibasis im Hauptarbeitsbaum); `masterwechsel
  claude-sitzungen` zeigt die Sitzungen aus dem Statusregister. Der Claude-Hook stellt Aufträge bei
  `UserPromptSubmit`/`PostToolUse` und – neu – bei `Stop` per `decision: block` zu (nicht bei aktivem
  `stop_hook_active`). Eine vorhandene Ergebnisdatei desselben Auftrags (`…-ergebnis-<id>.md`) verhindert die erneute Zustellung. Wechselnachrichten des
  Postfachs bleiben unverändert.
- **Claude-Anmeldung:** Taskleistenaktion öffnet unter Windows `claude auth login --claudeai` in einer eigenen
  interaktiven Konsole. Exit 0 fordert nur eine neue Messung an; deren tatsächlicher Erfolg bleibt der Beleg
  für lesbare Kontingentwerte. `CLAUDE_CONFIG_DIR` wird geteilt; leer oder ungesetzt nutzt `~/.claude`.

### Geändert
- **Claude-Messfehler:** fehlender, defekter, abgelaufener und vom Server abgelehnter lokaler Messzugang haben
  getrennte sichere Meldungen; 429 bleibt als Statuscode erhalten. Ein Messfehler erneuert nie den Cachestand.
- **Native Kontingente:** eine fehlgeschlagene OAuth-Abfrage verhindert die bestehende Automatikprüfung nicht;
  deren eigene Frische- und Sicherheitsgates bleiben wirksam. Alte Kontingentstände sind im Menü als veraltet markiert.
- **Grenzen:** kein eigener Token-Refresh und keine Aussage über Claude-Desktop-Anmeldung oder Aboablauf. Der
  Autostart bleibt ein separates offenes Thema.

### Behoben
- **Automatik löste praktisch nie aus:** `automatik._codex_frei` verlangt eine Codex-Messung von höchstens
  10 Minuten, `signale.codex_lesen` las aber nur Sitzungsdateien (`rollout-*.jsonl`), die nur frisch sind, solange
  Codex arbeitet. Arbeitet Claude und Codex ruht, war die Messung veraltet.

### Neu (P9 Codex-Messung)
- `codex_messen.messen(programm=None, frist=20.0, jetzt=None)`: startet `codex.exe app-server` (Argumentliste,
  keine Shell, `stderr` verworfen, unter Windows ohne Konsolenfenster, Umgebung ohne API-/Token-Schlüssel),
  führt `initialize`, `initialized`, `account/rateLimits/read` aus und beendet den Prozess immer (Bereinigung
  aus `modelle`). Fenster werden nach `windowDurationMins` zugeordnet (300 → 5h, 10080 → Woche), `usedPercent`
  außerhalb 0–100 ist ein Fehler. Gespeichert werden nur Prozent, Rücksetzzeit und Messzeit
  (`codex-kontingent.json`, atomar), keine Kontofelder. Fehler: `Kontingent("Codex", fehler=…)` mit festem
  Text und Fehlerklasse, nie Text aus der Antwort.
- `signale.codex_schreiben` / `codex_messung_lesen` / `codex_datei`; `signale.codex_lesen` nimmt den neueren
  Stand aus Sitzungsdateien und aktiver Messung (Verhalten ohne Messdatei unverändert).
- CLI `masterwechsel codex-messen` („Codex-Kontingent aktualisiert.“ bzw. fester Fehlertext, Exit 1).
- Leiste: Codex wird im 60-s-Messtakt höchstens alle `CODEX_TAKT_SEKUNDEN` = 300 gemessen und zusätzlich vor
  `_automatik_anfordern`, wenn die frische Claude-Messung ≥ Schwelle ist und der Codex-Stand älter als
  `CODEX_VOR_ALTER_SEKUNDEN` = 120 s ist. Läuft im Messfaden; Fehler nur mit Fehlerklasse im Log.

### Behoben (Nachbesserung P9, Runde 1)
- **Bereinigung konnte unbegrenzt hängen:** `close()` auf dem gepufferten `stdout` blockiert, solange der Lesefaden
  darin liest (z. B. wenn der Kill nicht wirkte oder ein Kindprozess die Pipe nach dem Ende des Elternprozesses offen
  hielt). `codex_messen` schließt `stdout` nun nie, solange der Lesefaden lebt, und hat eine harte Zeitgrenze
  (Gnadenfrist + Kill-Wartezeit + Einsammelfrist); bei Scheitern der feste Fehler „Bereinigung fehlgeschlagen“.
  Dieselbe Absicherung in `modelle._bereinigen` (Modellkataloge): keine Strom-Schließung bei lebendem Lesefaden,
  stattdessen der bestehende `BereinigungsFehler`.
- Prozessbaum wird unter Windows über ein Jobobjekt beendet (Prozess angehalten gestartet, zugewiesen, fortgesetzt;
  `KILL_ON_JOB_CLOSE`), auch wenn der Elternprozess zuerst endet. `taskkill /T` findet Kinder eines schon beendeten
  Elternprozesses nicht. Rückfall ohne Job: `taskkill`/Prozessgruppe.
- Scheitert der Start des Lesefadens, wird der gestartete Prozess trotzdem beendet.
- Ein Ausweichdatensatz `rateLimitsByLimitId["codex"]` mit fremder `limitId` (z. B. `premium`) gilt nie als Codex-Messung.

### Behoben (Nachbesserung P9, Runde 2 – Prüfer Hermes)
- **Angehaltener Prozess konnte als Waise bleiben:** Scheiterte `OpenProcess` für den angehalten gestarteten Prozess,
  blieb das (leere) Jobobjekt aktiv; die Bereinigung beendete nur den Job und übersprang `taskkill`, der nie
  fortgesetzte Prozess lief weiter. Jetzt wird der Job in diesem Fall geschlossen, damit der Rückfall
  `taskkill /T /F` greift. Regressionstest `test_scheitert_openprocess_wird_der_angehaltene_prozess_trotzdem_beendet`
  (ohne die Korrektur rot).

### Tests (Nachbesserung)
- Test `test_claude_hook.py::test_belegte_globale_sperre_im_eigenen_prozess` vergleicht mit einem Leerlauf-Prozessstart
  (`dauer < leerlauf + 2 s`, bis zu drei frisch verglichene Versuche gegen Lastausreißer) statt mit fester
  Wanduhrzeit (war unter Volllast rot).
- Neue Tests: Bereinigung ohne wirkenden Kill, Elternprozess endet vor dem Enkel, Rückfall ohne Job, Fadenstart scheitert,
  fremde `limitId` im Ausweichdatensatz, Lesefaden-Hänger in `modelle`.

### Tests (P9)
- `tests/test_codex_messen.py` (Attrappenprogramm als Python-Skript, nie ein echtes `codex.exe`), Ergänzungen in
  `test_leiste.py` und `test_cli.py`. `tests/conftest.py`: automatische Absicherung, dass kein Test ein echtes
  `codex.exe` startet oder `~/.master-schalter` bzw. `~/.codex` liest.

## [0.5.0] – 2026-10-25

Wechselassistent, Bausteine P1/P2 (Vorgänge, Chatliste), P4 (Ablauf und Zustellung), P3a (Claude-Empfang per Hook),
P7a (Menü, Fenster, Einstellungen, Takt) und P8/K7 (Automatik wahlweise über den Assistenten). Gebaut auf Branch
`v0.5.0-wechselassistent`, auf `main` zusammengeführt. Noch offen: neue Sitzungen starten (S0b/S0c/P5),
Hermes-Empfang (P6), Kontingent-Wächter (P3b).

### Neu
- **Automatik über den Wechselassistenten (P8, K7):** Einstellung `automatik_weg` (`alt`|`assistent`, Standard
  `alt`; unbekannt oder kaputt gilt als `alt`) mit `anzeige.automatik_weg()` / `automatik_weg_setzen()`.
  `automatik.lauf(weg=…)`: Entscheidung und alle Schutzschritte bleiben unverändert; beim Weg `assistent` wird
  die Kennung `<thema>@<reset>` zuerst dauerhaft in `automatik_ausgeloest.json` vermerkt (höchstens ein Versuch je
  Paar und Limitfenster, `faellige(…, ausgeloest=…)` behandelt sie wie bekannte Vorgänge), die Reservierung geht
  auf `claude <Zeit>` zurück und **nach dem Verlassen der Themensperre** übergibt `assistent.uebergeben(thema,
  "codex", von_chat=None, nach_chat=<Paar-Chat>)`. Ergebnis als `Stand` (Phase des neuen Vorgangs, bei Fehler
  fester Text „Wechsel nicht gestartet (<Klasse>)"), Protokolleinträge `automatik_ausgeloest` /
  `automatik_nicht_gestartet` (mit Klartext im Fenster). Der alte Weg bleibt unverändert und parallel schaltbar.
  Leiste: „Einstellungen ▸ Automatik-Weg" (zwei Radiopunkte, Haken aus der Momentaufnahme); Menü- und Statuszeilen
  nennen bei `assistent` „· über Wechselassistent". CLI: `masterwechsel automatik-weg [alt|assistent]` (ohne
  Argument: anzeigen; ungültige Eingabe wird nicht wiederholt).
- **Wechselfenster (P7a, E7):** `fenster.py` (tkinter, Standardbibliothek) mit den Bereichen Themen, „Übergabe
  starten“ (Thema, Ziel, Von-Chat, Nach-Chat, Bestätigung per Ja/Nein mit Standard Nein), Vorgänge (Phase in
  Klartext, Zustellhinweis nach E8, „Jetzt weiter“, „Abbrechen“, „Text kopieren“ für Hermes) und Protokoll in
  Klartext. Start: `python -m master_schalter.fenster` oder `masterwechsel fenster`. Nur eine Instanz
  (`zustand.instanz_sperre("fenster")`, Sperrdatei `fenster.lock`); eine zweite beendet sich still. Alle 3 s
  liest ein Hintergrund-Thread neu, Aktionen laufen ebenfalls im Hintergrund, die Oberfläche bleibt im Tk-Thread.
  Ohne Vorschlag für das Thema bleiben die Chat-Felder leer, „Übergeben“ verlangt eine ausdrückliche Wahl.
  Ein abweichender Codex-Chat wird nach dem Anlegen als Paar gemerkt (`chat_zuordnung.bestaetigen`).
- **`fenster_modell.py`:** Ansichtsmodell ohne Oberfläche (Momentaufnahme `aufnehmen`, `chat_optionen`,
  `zustellhinweis`, `protokoll_klartext`, `hinweis_fuer`, die Aktionen `uebergabe_ausfuehren`/`weiter`/`abbrechen`);
  jede Quelle einzeln fehlertolerant, Fehlertexte nur Klassennamen oder feste Sätze.
- **`assistent_vorgaenge.abbrechen(id)`:** Abbruch von Hand nur vor `rolle_gesetzt` (`ABBRECHBAR` = die
  blockierenden Phasen ohne `sende`), unter der Themensperre, Vergleich-und-Setzen nach `verworfen`, Grund
  „von Hand abgebrochen“, Protokolleintrag; spätere Phasen werden abgelehnt, ohne etwas zu ändern.
- **Takt des Wechselassistenten in der Leiste:** eigener Faden alle 10 s (`ASSISTENT_TAKT_SEKUNDEN`), unabhängig
  vom 60-s-Messtakt, ruft `assistent.fortsetzen` für jeden offenen Vorgang; Fehler nur mit Klasse im Log, kein
  Absturz; Menü wird bei Phasenwechsel neu gebaut. Beim Start einmal `wiederaufnehmen()` (Log nur mit Zählern).
- **Windows-Hinweise:** je Vorgang und Ereignis genau einmal (Merker im Speicher): Abgabe länger als 2 min
  offen (mit Fristende), „Rolle jetzt bei <Ziel>“, „<Ziel> hat übernommen ✓“, „Wechsel braucht Blick ins Fenster“
  (`fehler`/`unklar`/`verworfen`, nicht bei Abbruch von Hand). Vorgänge, die länger als 15 min nicht geändert
  wurden, melden nichts.
- **`zustand.instanz_sperre(name)`:** nicht blockierende Einzelinstanz-Sperre im Datenordner.
- **`assistent.py`:** `uebergeben(thema, ziel, von_chat, nach_chat)` legt den Vorgang an
  (Write-ahead mit Vorzustand), schickt dem alten Chat den Abgabe-Auftrag und ruft einmal
  `fortsetzen` auf. `fortsetzen(vorgang)` ist der idempotente Takt: 10-Minuten-Frist
  (`ABGABE_FRIST`) mit Info an den alten Chat (nur der Gewinner des Überspringens sendet), Rolle
  setzen unter der Themensperre (Marke ≠ Vorzustand → `verworfen`, „Stand geändert“), danach die
  Nachricht an den neuen Chat (`sende` vor dem Transport). Zustellung an Codex über `codex.exe
  queue`, an Claude/Hermes über das Postfach; Transporte laufen nie unter Themen- oder Dateisperre.
  Doppelklick-Schutz (belegte Sperre, laufender Vorgang); eine übersprungene Abgabe ergibt einen
  Zusatzsatz im Text an den neuen Master.
- **Chat-Referenzen:** `ChatRef(werkzeug, kennung)`; `Vorgang` bekommt die optionalen Felder
  `von_chat` und `nach_chat` (alte Dateien ohne diese Felder lesen weiter). Kennungen stehen nur in
  `assistent.json`.
- **`protokoll.py`:** `protokoll.jsonl` (G10) mit den Entscheidungen des Ablaufs, ohne Kennungen,
  Titel oder Inhalte; `lesen(limit)` für das spätere Fenster.
- **CLI:** `uebergeben THEMA ZIEL [--von WERKZEUG:KENNUNG] [--nach WERKZEUG:KENNUNG]` und
  `fortsetzen [VORGANG]`; beide geben nur Vorgangs-ID, Thema und Phase aus.
- **Claude-Empfang per Hook (P3a):** `claude_hook.py`, aufrufbar als `python -m master_schalter.claude_hook`.
  `UserPromptSubmit` und `PostToolUse` melden `arbeitet` und merken mit `postfach.vormerken("claude",
  session_id)` Nachrichten vor; gibt es welche, steht genau ein JSON `hookSpecificOutput` mit
  `additionalContext` (feste Einleitung plus feste Postfachtexte) auf stdout, sonst keine Ausgabe. `Stop`
  setzt nur `ruht` und blockiert nie (kein `decision: block`). Jeder Fehler (kaputtes JSON, unzulässige
  Sitzungskennung, belegte Sperre, `OSError`, Importfehler) endet mit Exit 0 ohne Ausgabe; auf Modulebene
  steht nur die Standardbibliothek, stdin wird auf 1 MB begrenzt, nur `hook_event_name` und `session_id`
  werden ausgewertet. **Der Hook ist noch nicht in eine `settings.json` eingetragen.**
- **Ausgabe vor Zustellung (Postfach):** `postfach.abholen` besteht jetzt aus `vormerken` (prüft wie bisher,
  verschiebt nichts, liefert `Vorgemerkt`) und `bestaetigen` (liest unter der Themensperre erneut, übergeht
  geänderte Dateien und trifft mit `_entscheiden` wieder dieselbe Entscheidung wie früher `abholen`:
  zustellen, verwerfen mit Grund oder liegen lassen – wechselt der Master dazwischen, wird der Vorgang
  nicht `im_chat`; wurde die Nachricht schon ausgegeben, steht sie im Chat und die Quittung scheitert, der
  Text sagt dazu „beginne keinen Schritt“). Der Hook bestätigt erst nach erfolgreicher Ausgabe; scheitert sie, bleibt die
  Nachricht liegen und kommt beim nächsten Ereignis erneut (lieber doppelt als verloren, gültig nur über die
  Quittung, G5). `abholen` verhält sich unverändert. Das Prozessende des Hooks ist hart (`os._exit(0)` nach
  letztem `flush`), damit geschlossenes stdout nicht mit stderr-Meldung und Exit 120 endet.
- **Laufzeit-Obergrenze:** `vormerken`, `bestaetigen` und `abholen` haben die optionalen Parameter `frist`
  (Sperrfrist für Themensperre und `aendern`) und `bis` (Zeitbudget als `time.monotonic()`-Zeitpunkt; danach
  wird keine weitere Datei angefasst); eine belegte Sperre lässt die Datei liegen. Der Hook nutzt 0,3 s
  Sperrfrist, 0,6 s Budget zum Vormerken und 0,4 s zum Bestätigen.
- **Statusregister (K2):** `status.py` mit `status/<werkzeug>-<kennung>.json` (`zustand`, `zeit`,
  `ereignis`), atomar geschrieben; `arbeitet` höchstens einmal je 60 s, solange der Zustand gleich bleibt;
  `lesen(werkzeug, kennung)` liefert `(zustand, zeit)` oder `None` (= unbekannt) für den späteren
  Ruhenachweis.
- `assistent_vorgaenge.phase_gewinnen` meldet zusätzlich, ob der aufrufende Prozess den Phasenwechsel
  gemacht hat; `postfach.text()` baut die festen Nachrichtentexte (auch für die Codex-Queue).

### Geändert
- **Menü nach Plan E9:** oben „Übergabe starten …“, Zeilen offener Wechsel, „Aktualisieren“, „Einstellungen ▸“,
  „Beenden“. Unter „Einstellungen ▸“: „Wechsel-Schwelle“, „Modelle aktualisieren“ (mit Katalogzeilen),
  „Automatik je Thema“ (bisher „Chats übergeben“), „Arbeitsmodus je Thema“, „Standard-Master (übrige Themen)“
  (bisher „Master wechseln“). Das Verhalten dieser Punkte ist unverändert; die Statuszeilen der Automatik bleiben
  oben. Die bestehenden Tests wurden auf die neuen Stellen umgestellt (nichts abgeschwächt); die Zahl der beim
  Start angeforderten Fäden steigt um den Takt des Assistenten.
- `abgabe_ueberspringen` gilt jetzt auch aus `abgabe_fehler` (Frist nach nicht gestartetem Transport).
- **Blockade neuer Wechsel:** nur noch in den Phasen `av.WECHSEL_BLOCKIEREND` (Rolle noch nicht gesetzt
  oder `sende`); ab `rolle_gesetzt` blockiert ein Vorgang nicht mehr.
- **Überholt:** nach erfolgreichem Rollensetzen werden die anderen Vorgänge desselben Themas in den
  Phasen `av.UEBERHOLBAR` (`rolle_gesetzt`, `gesendet`, `im_postfach`, `im_chat`, `unklar`, `fehler`)
  mit einem `av.aendern`-Schritt auf `verworfen` / „überholt“ gesetzt, mit Protokolleintrag.
- **Protokoll ohne Fremdtexte:** Fehler beim Fortsetzen, Rollensetzen und Markenprüfen nennen nur die
  Fehlerklasse (Ursache an `__cause__`); der Verwerfungsgrund bei überholter Marke ist ein fester Text.
- `wiederaufnehmen`: `abgabe_fehler` erscheint als Status `abgabe_offen` mit Fristhinweis.
- **Zustellung unter der Themensperre (Ergebnisprüfung R1):** Markenprüfung und `rolle_gesetzt → sende`
  laufen gemeinsam unter `thema_sperre` (blockierend, kurze Frist; belegt = nichts tun, nächster Takt);
  der Transport bleibt außerhalb jeder Sperre. `_rolle_setzen` wartet, solange ein anderer Vorgang
  desselben Themas in `sende` steht.
- **Abgabe-Info erst nach dem Rollenwechsel:** die Frist setzt nur noch `abgabe_uebersprungen`; die Info
  an den alten Chat geht erst raus, wenn `_rolle_setzen` den Wechsel nach `rolle_gesetzt` gewonnen hat
  (nur bei übersprungener Abgabe mit `von_chat`; Codex außerhalb jeder Sperre). Bei Absturz dazwischen
  geht sie verloren, nie nachgesendet.
- **Restfenster vor dem Transport (R2):** `_zustellen` prüft die Marke direkt vor dem Senden (außerhalb der
  Sperre) noch einmal; passt sie nicht, `sende → verworfen` (Protokoll `neu_entfallen`), nichts gesendet
  (nicht lesbar: `fehler`). Ein Restfenster bleibt grundsätzlich – die Gültigkeit erzwingt die Quittung (G5).
  `postfach.TEXT_NEU` ergänzt: „Schlägt die Quittung fehl, beginne keinen Schritt – die Nachricht gilt dann
  nicht mehr.“
- **Abgabe-Info nach Rückwechsel (R2):** vor dem Senden wird geprüft, dass der Vorgang nicht `verworfen` ist
  und die Marke noch genau diesen Wechsel trägt; sonst Protokoll `info_entfallen`. `TEXT_ABGABE_INFO`
  ergänzt: „Maßgeblich ist die Besitzmarke; prüfe im Zweifel `masterwechsel profil {thema}`.“
- **Bereinigte Ausnahmen (R2):** Jede Ausnahme, die `uebergeben` oder `fortsetzen` verlässt, ist ein
  bereinigter `AssistentFehler` (auch aus `abgabe_ergebnis` und den Aufrufen nach dem Anlegen); bleibt dabei
  `abgabe_sende` stehen, macht `wiederaufnehmen` daraus `abgabe_unklar`.
- **Fehlermeldungen ohne Pfade:** Hilfsfunktion für alle `AssistentFehler` aus fremden Ausnahmen; mit
  `OSError` in der Kette steht nur ein fester Text mit Fehlerklasse (`SperrFehler`: „Sperre gerade
  belegt“). Fremde Ausnahmetexte werden nie übernommen (nur Fehlerklasse); „Thema unbekannt“ prüft `uebergeben` selbst (Prüfung R3/R4); ungeprüfte Eingaben (Thema, Vorgangs-ID)
  und `OSError`-Texte werden in Meldungen und CLI nie wiederholt (R6).
  `uebergeben ZIEL` und `quittieren ART` ohne argparse-`choices` (kein Echo der Eingabe); `quittieren` meldet
  Vorgangs-ID-Fehler, veraltete Marke und Datei-/Sperrfehler nur mit festem Text bzw. Fehlerklasse (R7).
  `modi.py` unverändert.

### Noch nicht gebaut
- Ruhenachweis (G8b, liest das Statusregister), Hook-Eintrag in `settings.json`, Empfang im Hermes-Chat (P6;
  bis dahin „Text kopieren“ im Fenster), Starten neuer Sitzungen (S0b/S0c/P5).

## [0.4.1] – 2026-10-21

### Behoben
- **Claude-Modellkatalog nach Claude-Code-Update:** Das npm-Paket ab 2.1.3xx enthält kein `cli.js`
  mehr, sondern das native `bin/claude.exe`. `claude_programm()` liefert jetzt das Aufrufpräfix
  `(node, cli.js)` **oder** `(claude.exe,)` (Suche zusätzlich in `%APPDATA%/npm/node_modules/@anthropic-ai/claude-code/bin/`
  und `~/.local/bin/`); vorher meldete der Katalog „Programm nicht gefunden". Echter Abruf am 21.10.
  mit 2.1.304: 5 Modelle.
  Liegt noch ein altes `cli.js` herum, aber kein Node, geht die Suche zum nativen Programm weiter.
- **Tests unabhängig von der Installation:** Die Fixture `daten` setzt feste Attrappenpfade für
  `MASTER_SCHALTER_CLAUDE_CLI`/`MASTER_SCHALTER_NODE`; 8 Tests hingen zuvor davon ab, dass auf dem
  Rechner ein `cli.js` liegt. Zwei neue Tests für das native Programm.

### Geändert
- Version 0.4.1 (`__init__.py`, `pyproject.toml`).

## [0.4.0] – 2026-10-20

Gebaut 16.10. auf Branch `v0.4.0-rollen-modelle`, am 20.10. mit 0.3.5 zusammengeführt;
die 0.3.5-Reparatur (Wechselsperre außerhalb des Traycallbacks) bleibt vollständig erhalten.

### Neu
- **Rollen und Ausführermodelle je Thema (Profil v2):** `themenmodi.json` speichert je Thema
  `master` (`kontingent|claude|codex|hermes`), `worker` (`workflow|claude|codex|hermes`) und
  `modell` (Kennung oder `null`; „Nach Workflow“ nur ohne festes Modell, Hermes genau
  `deepseek/deepseek-v4.1-flash`). Alle neun ausdrücklich gewählten Master-/Ausführer-Kombinationen
  sind setzbar; Version-1-Dateien werden **nur lesend** migriert (Migration beim ersten
  ausdrücklichen Schreibvorgang), kaputte Dateien werden strikt abgelehnt statt auf Automatik
  zurückzufallen. Neue öffentliche API `profil`, `master_setzen`, `worker_setzen`,
  `modell_setzen`; Worker-/Modellwechsel lassen Masterfeld und `.master`-Marke bytegleich,
  Modellwahlen werden gegen den erfolgreich ermittelten Katalog geprüft.
- **Dynamische Modellkataloge (`modelle.py`):** Codex meldet `models` über den reinen
  App-CLI-Metadatenaufruf `debug models` (nur `visibility=list`); Claude Code über die lokale
  Control-Initialisierung ohne Anmeldung und ohne Benutzerprompt (nur `value`/`displayName` der
  eigenen passenden `control_response`). Lokaler Metadatencache (`modelle.json`), TTL 24 h,
  Fristen 30 s je Abfrage und 65 s gesamt, feste Byte-/Zeilen-/Modellgrenzen, Single-Flight je
  Anbieter, verlustfreies Mergen unter kurzer globaler Sperre; bei Fehlern bleibt das letzte gute
  Ergebnis mit sichtbarem Fehlerstatus stehen. Keine Inferenz, keine API-/Fremdprovider-Schlüssel
  im Kindprozess, Bereinigung ausschließlich des eigenen Prozessbaums
  (`taskkill /PID <eigene PID> /T /F`, keine Namenssuche). Herkunft/Grenzen offiziell dokumentiert:
  https://learn.chatgpt.com/docs/cli/reference und https://learn.chatgpt.com/docs/app-server ;
  kein Kontokatalog-Versprechen.
- **Menü „Arbeitsmodus je Thema“:** je Thema getrennte Untermenüs **Master** (`Nach Kontingent`,
  `Claude Code`, `Codex`, `Hermes`), **Ausführer** (`Nach Workflow`, `Claude Code`, `Codex`,
  `Hermes`) und **Ausführermodell** (gemeldete Modelle des gewählten Ausführers; bei „Nach
  Workflow“ deaktivierter Hinweis; bei Hermes genau `DeepSeek V4.1 Flash`). Providerherkunft immer
  sichtbar (Codex-Modelle aus dem ChatGPT-Abo, Hermes über OpenRouter kostenpflichtig), neuer
  Menüpunkt **Modelle aktualisieren**; Menü und Häkchen ausschließlich aus dem Snapshot, Aktionen
  im Hintergrund mit nichtblockierender Themensperre, Katalogabgleich mit Single-Flight und
  Drossel (30 min). Gespeicherte, nicht bestätigte Modelle bleiben sichtbar und werden nie still
  ersetzt; veraltete/fehlerhafte Kataloge werden im Menü benannt, blockieren aber nichts.
- **CLI (bestehende Befehle unverändert):** `profil THEMA [--json]`, `master-setzen THEMA MASTER`,
  `worker-setzen THEMA WORKER`, `modell-setzen THEMA MODELL|standard`,
  `modelle [PROVIDER] [--aktualisieren] [--json]`. Die JSON-Ausgabe ist maschinenlesbar; Fehler
  liefern Exit 1 und eine klare Diagnose ohne rohe Werkzeugantworten. `profil THEMA --json` ist
  vor jedem **neuen** Workerauftrag die verbindliche Provider-/Modellvorgabe (README/AGENTS).

### Geändert
- Persönliches Themenprofil: Alter `hermes-codex`-Modus wird als `hermes/codex/gpt-6-luna`
  gedeutet; die bisherigen Befehle `modus` und `setzen` bleiben kompatibel. Feste Masterrollen
  bleiben vor Automatik, manueller Sammelrückgabe und alten ACKs geschützt (Paket B).
- Version 0.4.0 (`__init__.py`, `pyproject.toml`); README auf den neuen Stand (Bedienung,
  Rollenprofil, Katalogquellen und -grenzen, verbindliche Profilabfrage, Fahrplan).

### Behoben
- **NT-Pfadpräfix-Härtung:** Die Besitzpfadprüfung vergleicht jetzt komponentenweise und toleriert
  `\\?\`-Präfixe (Windows-Race), während ein echter Pfad außerhalb des Repositorys weiter ein
  Fehler bleibt.
- **Testlast:** Der Test „ungültige Protokollantwort bei laufendem Prozess“ nutzt bewusst
  großzügige, im Docstring begründete Zeitfenster (30 s Abfrage, 20 s Kill-Wartezeit), damit
  unter Rechnerlast deterministisch „Antwort ungültig“ gilt – Kill-Args, Kind-tot und
  Katalog-unverändert bleiben scharf. Der 429-Pausentest zählt ohne Rennen gegen den
  Bestätigungsfaden.
- **Testlast beim Zusammenführen (20.10.):** Zwei Bereinigungstests lasen die PID-Datei des
  hängenden Kindskripts sofort nach dem Lauf; unter Last war das Kind noch nicht gestartet
  (`FileNotFoundError`). Sie warten jetzt bis 20 s auf die Datei (`_pid_lesen`); Budget-, Fehler-
  und Lebendprüfung bleiben unverändert scharf.

## [0.3.5] – 2026-10-20

### Behoben
- Der Menücallback reserviert die Wechselsperre vor dem Start eines Hintergrundfadens, damit ein wartender Bestätigungsdialog den Traycallback nicht festhält. Direkte Wechselaufrufe nutzen dieselbe Sperre; parallele und reentrante Aufrufe werden übersprungen.
- Dialog- und Threadstartfehler melden sich sichtbar und geben die Sperre frei. Ein Dialogabbruch wechselt nichts; nur Ja führt den bisherigen Wechsel und bei Codex die bestehende Rückgabe aus.
- Tests prüfen Dialogflags und Ablauf mit Attrappen. Eine Bedienbarkeit des nativen Dialogs auf dem Desktop ist damit nicht nachgewiesen.

### Geändert
- Version 0.3.5 (`__init__.py`, `pyproject.toml`).

## [0.3.4] – 2026-10-16

### Neu
- **Arbeitsmodus je Thema:** `masterwechsel modus THEMA [kontingent|hermes-codex]` und Taskleisten-Untermenü mit cachierten Radiooptionen. Hermes-Modus bleibt unabhängig von Quoten geschützt; Moduswahl startet keine Sitzung und erzeugt kein ACK.
- **Fail-closed Themenbesitz:** Moduswechsel entwertet offene Vorgänge in definierter Reihenfolge, behandelt Teilschreibfehler idempotent und erhält Schutz über Hermes-Besitz oder gespeicherten Hermes-Modus. Automatik, verspätete ACKs, manuelle Rückgabe und globaler Claude-Rückwechsel respektieren den Schutz.
- **Codex-Code-Worker-Regel:** README und AGENTS dokumentieren den lokal verifizierten nativen Codex-App-CLI-Aufruf mit gpt-6-luna, vorhandener ChatGPT-Anmeldung und bereinigtem technischem Auftrag; keine API-/OpenRouter-Abrechnung.

### Geändert
- Teilfehlermeldungen nennen bereits entwertete Vorgänge und den erreichten Besitz-/Modusstand; ungültige CLI-Modi liefern eine einfache Fehlermeldung mit Exit 1.
- Taskleistenstatus trennt Standard-Master und Hermes-Themen. Menüaktionen sind nicht blockierend; Modus-/Besitz-Häkchen kommen ausschließlich aus dem Aktualisierungssnapshot.
- Version 0.3.4 (`__init__.py`, `pyproject.toml`).

## [0.3.3] – 2026-10-16

### Behoben
- **Claude-Messung versteht die neue API-Form:** Der Usage-Endpunkt liefert ein leeres 5h-Fenster
  seit dem 16.10.2026 als `utilization: 0.0, resets_at: null`. Die Validierung in
  `claude_messen._fenster` und `signale._claude_filtern`/`claude_lesen` akzeptiert die fehlende
  Rücksetzzeit jetzt **nur bei 0 %** (Fenster nicht aktiv) und liest sie als „0 % / kein Reset
  geplant"; fehlende Rücksetzzeit bei Verbrauch > 0 bleibt ungültig (alte Werte bleiben stehen).
  Zuvor verwarf die Prüfung jede Antwort dieser Form und die Anzeige blieb stumm auf dem letzten
  Stand. Anzeige/Tooltip überspringen den Reset-Text, wenn keine Zeit bekannt ist. Die
  Lage-Bewertung (`rollen._bewerten`) zählt ein gemessenes 0 % ohne Rücksetzzeit als **frei**;
  fehlende Rücksetzzeit **mit** Verbrauch bleibt weiter „unbekannt".

### Geändert
- Prüfer-/Subagenten-Rolle: `gpt-6-luna` abgelöst (Input-Preis 5x), `delegation.model` =
  `deepseek/deepseek-v4.1-flash`.

## [0.3.2] – 2026-10-16

### Neu
- **Rückgabe an Codex** (`rueckgabe.py`, `dialog.py`): Bestätigungsdialog vor jedem Wechsel im Menü
  (Standard **Nein**); nach bestätigtem Wechsel auf Codex erhält jedes aktive Paar eine
  Übergabenachricht in seinen Codex-Chat (Verweis auf die laufende Übergabedatei, Grenzen-Kurzliste,
  `ACK <Kennung>`-Bitte). CLI `rueckgabe [THEMA …] [--ja] [--erneut] [--hinweis]`; ohne `--ja` nur
  Trockenlauf (schreibt und sendet nichts).
- **Kennungen** `rueckgabe-<thema>-<yyyymmddHHMMSS>-<4Hex>` (fester Aufbau, präfixfrei — der
  `ACK`-Vergleich bleibt eindeutig); `lauf_id` = Kennung; `--erneut` erzeugt immer eine frische Kennung.
- **Kopfzeilen-Übernahme:** Nur der bestätigte manuelle Weg zieht die Kopfzeile auf `ja · jetzt · HEAD`
  (die Nachricht nennt es); „nein"/fehlend/ungültig bleibt fail-closed und schreibfrei. Der Vorzustand
  steht dauerhaft in der Reservierungszeile (`… vorzustand codex <alte-id>`); die Waisen-Auflösung
  stellt ihn exakt wieder her (mit Tests) — ein spätes ACK bleibt möglich.
- **Abbruch-/Fehlerregeln:** Jeder Abbruch nach der Reservierung und vor dem Transportstart stellt den
  Vorzustand exakt wieder her (nie eine Waise); Fehler nach Prozessstart bleiben `unklar`, die
  Codex-Besitzmarke steht dann weiter. Eine aktive fremde Reservierung wird nie übernommen.
- **Startfestigkeit:** abgekoppelter Starter `leiste_starten.cmd` mit Doppelstart-Schutz und Protokoll,
  Messfehler mit Zeitstempel in `leiste.log`, Autostart-Verknüpfung (siehe README „Start und Autostart").

### Geändert
- **Menü aufgeräumt:** „Automatik Claude → Codex"-Haken entfällt (Modul bleibt, schaltbar per
  `masterwechsel automatik an|aus`); „Jetzt prüfen" ging in „Aktualisieren" auf (frisch messen,
  Zustände lesen und offene Übergaben abhaken — auch bei ausgeschalteter Automatik).
- Version 0.3.2 (`__init__.py`, `pyproject.toml`).

## [0.3.0] – 2026-10-15

### Neu
- **Automatische Übergabe Claude → Codex** (Freigabe 15.10.2026; nur Claude → Codex, nur
  eingeschaltete Paare, nur bei frischer Messung, ein Vorgang je Limitfenster, Rückweg manuell).
  Standardmäßig **aus** (`einstellungen.json`, Feld `automatik`); einschaltbar im Menüpunkt
  „Automatik Claude → Codex". Prüfung nach jeder erfolgreichen Claude-Messung (1-Minuten-Takt)
  und über „Jetzt prüfen" bzw. `masterwechsel automatik-pruefen [--trocken]`.
- **Paare** (`paare.py`, `paare.json`): Thema ↔ Codex-Chat (geprüfte, eindeutige UUID) ↔ laufende
  Übergabedatei. Das Thema wird als `re.fullmatch` geprüft (`^[a-z0-9][a-z0-9-]{0,79}$`, ein
  abschließendes Zeilenende ist damit abgelehnt); der laufende Pfad ist nicht frei, sondern exakt
  `.hermes/uebergabe/laufend/<thema>.md`. CLI `paar-setzen`, `paar-aktiv`, `paare`.
- **Sicherer Übergabepunkt:** Die laufende Übergabedatei führt in der ersten Zeile
  `Übergabebereit: ja|nein · <ISO-Zeit> · <HEAD-Kurzform>`; gelesen wird nur diese Zeile.
  Gesendet wird nur bei `ja`, Zeit ≤ 2 h und einer HEAD-Kurzform (7–12 Hexzeichen), die exakter
  Präfix des aktuellen `git rev-parse HEAD` ist. Der HEAD wird **frisch** ermittelt — vor der
  Reservierung und noch einmal nach der 30-Sekunden-Wartezeit, unmittelbar vor dem Versand; ein
  fremder Commit in dieser Zeitspanne blockiert den Versand (der HEAD-Vergleich ersetzt den
  Sekunden-Zeitvergleich).
- **Handschlag und Sperren:** Besitzdatei `<thema>.master` (`claude …` / `reserviert …` /
  `codex …`); Reservieren → 30 s warten → Kopfzeile und HEAD erneut prüfen → erst dann senden.
  Je Thema eine Betriebssystem-Sperre (`automatik-<thema>.lock`, nicht blockierend); ein belegtes
  Thema wird übersprungen. Der manuelle Rückwechsel nimmt dieselben Themensperren (blockierend,
  höchstens 5 s) in alphabetischer Reihenfolge und entwertet offene Vorgänge
  (`claude <Zeit> entwertet <ID>`); die Besitzmarke jedes Themas geht dabei wieder an Claude zurück
  (bei einem bereits bestätigten Vorgang ohne `entwertet`), damit kein Thema dauerhaft als
  „von Codex übernommen" gesperrt bleibt.
- **Vorgänge** (`vorgaenge.py`, `vorgaenge.json`): Kennung `<thema>@<Rücksetzzeit>` — je Paar und
  Limitfenster genau einer; eine vorhandene Kennung (jeder Phase) wird nie erneut gesendet. Der
  Eintrag steht dauerhaft (Phase `sende`) auf der Platte, **bevor** gesendet wird: ein Absturz
  danach führt zu keinem zweiten Versand.
- **Senden** (`codex_senden.py`): `codex.exe queue --thread <UUID> --message <Prompt>`
  (Argumentliste, keine Shell, Zeitgrenze 60 s; neueste `codex.exe` der Codex-App,
  `MASTER_SCHALTER_CODEX` hat Vorrang). Nur ein belegtes **Nicht-Starten** des Prozesses gibt den
  Besitz zurück (`fehler`); alles nach dem Start gilt konservativ als `unklar` (Codex-Besitz und
  Kennung bleiben erhalten).
- **Bestätigung** (`ack.py`): nur Assistentenantworten des Zielchats nach dem Sendezeitpunkt, die
  mit `ACK <kennung>` beginnen (Rollout-Dateien `rollout-*-<UUID>.jsonl` im Sitzungsordner). Der
  eigene Prompt zählt nie. Bestätigt wird **fail-closed** und atomar: Besitz (`<thema>.master`
  genau `codex <id>`), die frische Phase **und** das Setzen des globalen Masters liegen in **einem**
  gesperrten Abschnitt (Themensperre zuerst, darin kurz die globale Zustandssperre) — ohne
  prüfbares Repo oder bei inzwischen entwertetem Vorgang gibt es keine Bestätigung. Ein Rückwechsel
  läuft damit entweder komplett davor (dann keine Bestätigung) oder komplett danach (dann bleibt er
  der letzte Wille) und wird nie nachträglich auf Codex überschrieben. Reihenfolge im Teilschritt
  bewusst „globaler Master, dann Phase": bricht der Lauf dazwischen ab, bleibt der Vorgang offen
  und der nächste Lauf bestätigt erneut (idempotent) — nichts blockiert. Ohne ACK nach 15 Minuten
  „keine Bestätigung"; ein ACK auf einen entwerteten Vorgang bleibt wirkungslos.
- **Gültige Messwerte:** Der Codex-Verbrauch zählt nur von 0 bis 100. Negative, über 100 liegende,
  nicht endliche oder fehlende Werte gelten als **unbekannt** (`signale._fenster`/`_nur_zahlen`)
  und werden auch in der Entscheidung zurückgewiesen (`automatik._gueltiges_fenster`) — sie lösen
  nie einen Versand aus.
- **Paketoption** (`uebergabe.py`): `paket_bauen(..., *, plaene=True, minimal=False)` —
  rückwärtskompatibel. Der Automatikweg nutzt `plaene=False, minimal=True`: `_plaene` wird nicht
  aufgerufen, und der Abschnitt „Stand" enthält nur Zeitpunkt, HEAD, Anzahl Commits und die
  **Anzahl** uncommitteter Pfade — keine Betreffzeilen, keine Dateinamen. Der Prompt enthält nur
  Pfade, Kennung und Zahlen, keinen Dateiinhalt.
- **Datenordner verschoben:** `%USERPROFILE%\.master-schalter\` statt
  `%LOCALAPPDATA%\master-schalter\`. Claude- und Codex-App sind MSIX-Pakete; ihre Kindprozesse
  wurden je nach Starter in `AppData\Local\Packages\…` umgeleitet, sodass drei getrennte Zustände
  entstanden (Autostart, Codex-Start, Claude-CLI). `MASTER_SCHALTER_DATEN` bleibt Vorrang; alte
  Dateien werden nicht übernommen (Werte werden neu gemessen, Master neu gesetzt).

### Grenzen
- Der **Rückweg Codex → Claude bleibt manuell** (der Claude-Zustellweg ist unbelegt).
- Die Automatik arbeitet mit **beobachteten frischen Momentaufnahmen**; das ersetzt keine
  garantierte Quotenreservierung. Ephemere Codex-Läufe hinterlassen keine Rollouts — das
  Ausbleiben neuer Ereignisse ist deshalb ausdrücklich kein Nutzungsbeleg.
- Live-Abnahme (Probe an genau ein Paar, danach Automatik mit Schwelle) steht noch aus.

## [0.2.1] – 2026-10-15

### Neu
- **Hermes als dritter, manuell wählbarer Master** (Lage 3 der Kaskaden-Matrix: Thinker = Hermes/DeepSeek).
  `master.json` akzeptiert `"hermes"`, das Menü „Master wechseln" und `masterwechsel wechsel hermes` bieten
  ihn an; Tooltip und Statuszeile zeigen dann „M Hermes …“. Hermes hat kein eigenes Kontingent: kein
  Balken, kein weißer Punkt; `wechsel` legt wie gewohnt zuerst das Übergabepaket ab
  (`…_masterwechsel-<von>-hermes.md`).
- README-Fahrplan an die Release-Tabelle des v0.3-Plans angeglichen (Automatik = v0.3.0,
  Hermes-Sitzungen = v0.3.1, Rückweg = v0.4.0).

## [0.2.0] – 2026-10-14

### Neu
- README dokumentiert den optionalen Windows-Benutzer-Autostart über eine eigene
  `shell:startup`-Verknüpfung mit `pythonw.exe`, Startargumenten und Arbeitsordner.
  v0.2 bringt dafür kein eigenes Autostart-Menü oder Einrichtungs-Skript mit.
- Claude-Kontingent über `masterwechsel claude-messen` und im Taskleisten-Worker messen; beim
  Start, nach „Aktualisieren" und standardmäßig jede Minute (einstellbar über
  `claude_takt_min`, 1–60 Minuten). HTTP 429 löst bis zum nächsten Erfolg einen 5-Minuten-Takt aus.
- Der OAuth-Adapter liest den Access-Token zur Laufzeit aus `~/.claude/.credentials.json`, verwendet
  keinen Refresh-Token und speichert/protokolliert/zeigt den Token nicht. Beide Messfenster werden
  vor dem atomaren Schreiben auf vollständige, endliche Prozentwerte und Rücksetzzeiten geprüft.
- Aktiven Master, Wechselzeit, Kaskaden-Lage und Besetzung anzeigen.
- Masterwechsel per CLI oder Taskleistenmenü; das technische Übergabepaket wird vor dem
  Zustandswechsel geschrieben. Fehler beim Sperren oder Paketbau lassen den Zustand unverändert.
- Übergabepakete enthalten nur technische Metadaten und Pläne mit der expliziten Einordnung
  „technisch"; Datei- und Chat-Inhalte werden nicht übernommen.
- Schwelle im Taskleistenmenü auf 80, 90, 95, 97 oder 100 % einstellen.

### Grenzen
- v0.2 startet oder beschreibt keinen Chat. Der neue Master liest das Paket, wenn Robin ihn
  darauf hinweist.
- Die Claude-Usage-API ist eine inoffizielle Schnittstelle. Bei HTTP 401 oder abgelaufener
  Anmeldung erscheint eine generische Meldung; der bisherige Messwert bleibt erhalten.
- Nach einem Reset zeigen Tooltip und Balken bis zur nächsten Messung weiterhin 0 %; die Lage
  behandelt den Wert als unbekannt. Die Anzeige wird in v0.1.1 korrigiert.

## [0.1.0] – 2026-10-14

### Neu
- Taskleisten-Symbol (`master_schalter.leiste`) mit zwei Balken für Claude Code und Codex,
  Tooltip, Benachrichtigung per Linksklick und Menü per Rechtsklick.
- Kontingente lesen (`signale.py`): Codex aus den lokalen Sitzungsdateien (nur Zahlen, auch im
  Zwischenspeicher; inkrementell; gekürzte oder neu geschriebene Dateien werden an Größe bzw.
  geändertem Dateianfang (erste 4 KB) erkannt und von vorn gelesen; neuester Eintrag über alle
  Dateien — die Änderungszeit jeder Datei dient als Obergrenze, damit ältere Dateien gar nicht
  erst gelesen werden müssen), Claude aus der Statuszeilen-Datei.
- Befehlszeile `masterwechsel`: `status`, `statuszeile`, `claude-kontingent`.
- Schwelle für Rotfärbung einstellbar (`einstellungen.json`, Standard 97 %).

### Bekannte Grenzen
- Die Claude-Desktop-App führt die Statuszeile nicht aus; Claude-Werte kommen dann nur über
  `masterwechsel claude-kontingent` oder Claude Code im Terminal.
- Codex-Werte sind so frisch wie die letzte Codex-Sitzung (Prüfläufe mit `--ephemeral`
  schreiben keine).
