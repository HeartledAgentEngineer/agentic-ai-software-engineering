const labels = new Map([
  ["eingereiht", "⏳ Eingereiht"],
  ["zugestellt", "✓ Zugestellt"],
  ["wartet_auf_sitzungsaktivitaet", "⏸ Wartet auf Chataktivität"],
  ["abgeholt", "✓ Vom Chat abgeholt"],
  ["arbeitet", "● In Bearbeitung"],
  ["recherchiert", "🔎 Recherchiert"],
  ["ausfuehrung", "⚙ Führt Werkzeug aus"],
  ["wartet", "⏸ Wartet auf Eingabe oder Freigabe"],
  ["limit", "⚠ Nutzungslimit erreicht"],
  ["fehler", "⚠ Fehler gemeldet"]
]);

function age(ms) {
  const sec = Math.max(0, Math.floor(ms / 1000));
  return sec < 60 ? sec + " s" : Math.floor(sec / 60) + " min " + (sec % 60) + " s";
}

export function progressText(e, now = Date.now()) {
  if (e.status === "bewertet") return "✓ Antwort angekommen";
  const elapsed = now - Date.parse(e.erstelltAm);
  const silence = now - Date.parse(e.signalAm);
  const phase = labels.get(e.phase) || labels.get(e.versand) || "⏳ Gesendet";
  const time = Number.isFinite(elapsed) ? " · seit " + age(elapsed) : "";
  if (!e.phase) return phase + time + " · noch keine Arbeitsbestätigung";
  if (!Number.isFinite(silence)) return phase + time;
  if (silence >= 90000) return "Letzte Meldung vor " + age(silence) + " · " + phase + " · aktueller Stand unbekannt";
  return phase + time + " · Signal vor " + age(silence);
}

export function refreshProgress(root, entries, offline = false) {
  root.querySelectorAll?.("[data-job-progress]").forEach(node => {
    const entry = entries.find(e => e.auftrag === node.dataset.jobProgress);
    if (entry) node.textContent = offline ? "⚠ Trainer nicht erreichbar · letzter Stand: " + progressText(entry) : progressText(entry);
  });
}
