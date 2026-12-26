# Sprachkommandos für Orbi (OrbitDesk)

Stand 21.11.2026 (v0.7.16). Orbi versteht diese Befehle auf Zuruf. **Alles Lesende läuft lokal**
(Chat-Titel und -Inhalte gehen nie ans Modell, Regel G9; sensible Themen wie `personal-ai-agent` blockieren bereits vor STT). **Alles Schreibende läuft über den
Planer und braucht vorher ein „ja" von Robin** — nichts wird ungefragt geändert.

## 1. Lage klären (Transparenz)

| Befehl — so fragen | Was Orbi belegt antwortet | Quelle im Code |
|---|---|---|
| „Lage" · „Briefing" · „Wie sieht es aus?" · „Überblick" | wer rechnet, knappe/volle Fenster mit Reset, gemeldete Messfehler, liegen gebliebene Sperren, wartende Meldungen | `sprach_zentrale.lage_bericht` |
| „Was arbeitet bei Hermes/Claude/Codex/Antigravity?" · „Wer arbeitet?" · „Welche Harnesse arbeiten gerade?" · „Was machen die (denn/genau/da)?" · „Was passiert (denn/genau) gerade?" · „Woran arbeitet der/er (gerade)?" | wer wirklich rechnet + je Harness der neueste Chat mit Alter und Zahl der letzten 24 h; rechnet gerade niemand, sagt Orbi statt pauschal „alles ruhig" die **jüngste Sitzung mit Thema und Alter** („war aber gerade eben aktiv", Fenster 5 Minuten) | `welche_chats_arbeiten_bericht` (chat_inspektor) |
| „Welcher Chat hängt bei ChatGPT/Codex?" · „Wer ist im Limit?" · „Hängt ein Chat im Limit?" | volle Kontingent-Fenster + jüngste Chats des Harness mit Alter; Stillstand bei vollem Fenster wird als Einordnung benannt | `chat_haengt_bericht` |
| „Was hängt gerade?" · „Liegt etwas im Lock?" · „Welche Sperren liegen herum?" | wartende Meldungen + liegen gebliebene Sperrdateien mit Alter | `haengende_arbeiten_bericht` |
| „Wann ist Codex/Claude/Gemini wieder frei?" | Fenster + Reset-Zeit + Restzeit (nichts geschätzt) | `wann_frei_bericht` (signale) |
| „Welche Themen habe ich?" · „Themenliste" | alle Themen mit ihrem Master | `themen_bericht` (paare, modi) |
| „Welcher Master passt zu den Chats?" · „Passen die Master?" | Abgleich Master ↔ registrierte Chats mit Beleg (jüngste Aktivität je Harness) | `master_wirklichkeit_bericht` |
| „Was ist der Stand von <Thema>?" · „Status <Thema>" | Ziel, Status, nächster Schritt, letzter Commit | `projekt_aktivitaet_und_stand` |
| „Welche Chats warten?" · „Offene Rückfragen?" · „Blauer Punkt?" | gebundene Chats, die bereit sind oder Fragen offen haben (ohne Inhalte bei sensiblen Themen) | `offene_chats_fragen_bericht` (`offene_chats_fragen`) |
| „Was fragt der Chat <Thema>?" · „Chat-Detail <Thema>" | letzter Assistenten-Beitrag der eindeutig gebundenen Sitzung (lokal; bei sensiblen Themen nur Status) | `chat_detail_bericht` (`chat_detail_lesen`) |
| „Was ist das Ziel von <Thema>?" | kompakte Zielansage mit Kosten | `thema_ansage` (ziele) |
| „Inhalt des Chats <Thema>" · „Worum geht es in diesem Chat?" | inhaltlicher Arbeitsstand aus dem Chat (lokal) | `chat_inhalt_bericht` |
| „Gedanken von <Thema>" | Reasoning/Denkprozess aus dem Chat (lokal) | `chat_gedanken_vorlesen` |
| „Quoten?" · „Kontingente?" · „Verbrauch?" | Verbräuche aller Plattformen inkl. Antigravity | `kontingente_bericht` (signale) |
| „Budgets?" · „Kosten?" | lokale Budgets und Ausgaben je Thema | `kosten_budget.kosten_uebersicht` |
| „Was ist neu?" · „Letzte Commits" | die letzten Commits im Arbeitsbaum mit Alter | `neuigkeiten_bericht` (git) |
| „Was hast du zuletzt geändert?" · „Was hast du für mich getan?" · „Zeig mir dein Protokoll" · „Änderungsprotokoll" | die jüngsten Einträge des Entscheidungsprotokolls in Klartext (z. B. „Master gesetzt bei orbitdesk"), mit Alter und Grund — eigene Aktionen und Wechselphasen, keine Chat-Inhalte | `protokoll_bericht` (protokoll.jsonl) |
| „Gibt es Fehler?" · „Welche Messungen fehlen?" | gemeldete Messprobleme (z. B. abgelaufener Zugang) | `fehler_bericht` (messfehler.json) |
| „Was muss ich tun?" · „Fragen an mich?" | Punkte, die auf Robin warten (Budgets, Wartegründe) | `fragen_an_robin` |
| „Was wurde bei <Thema> zuletzt bearbeitet?" · „Was steht bei <Thema> an?" | Aktivität und Stand des Themas | `projekt_aktivitaet_und_stand` |
| „Was läuft wo?" · „Was machen die Agenten?" | Vogelperspektive über alle Themen | `was_laeuft_wo` |
| „Neue Chats?" · „Ungemeldete Chats?" | unregistrierte Sitzungen als Themenvorschlag | `chat_discovery.neue_themen_vorschlaege` |

## 2. Ziele setzen (schreibend, mit Bestätigung)

| Befehl — so fragen | Wirkung |
|---|---|
| „Setze Ziel für <Thema> auf: …" · „Neues Ziel für <Thema>: …" | setzt Titel + Zieltext des Goals; Status, nächster Schritt und Wartegrund bleiben erhalten (`ziel_setzen`) |
| „Nächster Schritt für <Thema> auf …" | setzt nur den nächsten Schritt (`goal_schritt_setzen`) |
| „Lösche das Goal für <Thema>" | entfernt das Goal (`goal_loeschen`; Löschen braucht „ja löschen") |
| „Neues Thema <Name>: <Auftrag>" | legt Thema an und delegiert (`thema_anlegen`) |

## 3. Rollen, Übergaben, Stände (Autonomie mit Kontrolle)

| Befehl — so fragen | Wirkung |
|---|---|
| „Setze Master bei <Thema> auf Codex/Claude/Antigravity/Hermes" | Master des Themas setzen (`master_setzen`) |
| „Setze Worker/Prüfer bei <Thema> auf …" | Ausführer/Prüfer setzen (`worker_setzen`, `pruefer_setzen`) |
| „Setze Arbeitsweise bei <Thema> auf Vibe/Protokoll" | Arbeitsweise setzen (`arbeitsweise_setzen`) |
| „Übergib <Thema> an <Rolle>" · „Übergabe an <Rolle> für <Thema>" | Rollenwechsel des Themas; der Chat wird dabei nicht angestoßen (`thema_uebergeben`) |
| „Sag <Thema> <Nachricht>" · „Antworte <Thema>: …" | rollenneutrale Rückmeldung/Anweisung an den eindeutig gebundenen Chat (`chat_anweisen`; sensible Themen gesperrt) |
| „Übernimm den Chat <Kennung> als Thema …" | neuen Chat als Thema registrieren (`chat_uebernehmen`) |
| „Synchronisiere die Stände" | Branch/HEAD/Themen abgleichen (`staende_synchronisieren`) |
| „Gleiche die Master ab" · „Gleiche die Master an die Wirklichkeit an" · „Mach einen Master-Abgleich" | zieht die Master auf die Harnesses der registrierten, zuletzt aktiven Chats nach — nur eindeutige Abweichungen; „kontingent" und Themen ohne registrierten Chat bleiben außen vor (`master_abgleichen`) |
| „Benenne Thema <alt> in <neu> um" | Umbenennung in allen 16 Speichern (`thema_umbenennen`) |
| „Lösche das Thema <Name>" | löscht das Thema vollständig (`thema_loeschen`) |

## 4. Oberfläche & Terminals

| Befehl — so fragen | Wirkung |
|---|---|
| „Öffne Terminals" · „Vier Ecken" · „Starte Terminals" | bis zu 4 Projekt-Terminals kacheln (Monitor 2) |
| „Hol <App> nach vorne" | Fenster in den Vordergrund (z. B. Antigravity, Hermes, OrbitDesk) |

## Was Orbi bewusst nicht tut (ehrlich)

- Er kann **keine fremden Chats** (ChatGPT-Web, Claude, Gemini, Codex-Desktop) für Robin
  starten oder dort tippen — „einfach losarbeiten" läuft über die Chats selbst. OrbitDesk
  bereitet vor (Thema, Ziel, Rolle, Terminal) und **beobachtet** belegt, was dort passiert.
- Der Wechseldialog bietet neben „unterbrechen"/„warten" auch **„Nur Rolle wechseln (ohne Übergabe)"** —
  sinnvoll, wenn beim Ziel schon ein registrierter Chat arbeitet; der Dialog sagt es dann an.
- Nichts Schreibendes passiert ohne Bestätigung („Passt das?" → „ja"); Löschen braucht
  ausdrücklich „ja löschen".
- Kennungen (UUIDs) werden nie gesprochen.
- Kennzahlen werden nie geschätzt: fehlt eine Messung, sagt Orbi das (im „Lage"-Bericht und
  in „Gibt es Fehler?").
