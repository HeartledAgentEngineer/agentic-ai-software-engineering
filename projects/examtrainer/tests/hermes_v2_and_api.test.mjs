import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import crypto from "node:crypto";
import { createStaticServer } from "../server.mjs";
import { normalizeHermesV2Pack, detectPackFormat } from "../src/domain/hermes-v2.js";
import { LocalPackStore } from "../src/server/pack-store.mjs";
import { evaluateAnswer } from "../src/domain/scoring.js";
import {
  createInitialState,
  getQuestionsForProfile,
  getAvailablePacksForProfile,
  togglePackInPortfolio,
  deleteV1PackFromState,
  importQuestionPackIntoState
} from "../src/domain/storage.js";
import { STARTER_PACKS_BY_EXAM } from "../src/data/ai103-starter.js";

function sha256(buf) {
  return crypto.createHash("sha256").update(buf).digest("hex");
}

function createSyntheticHermesDir() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "examtrainer-hermes-src-"));
  const imgDir = path.join(dir, "images");
  fs.mkdirSync(imgDir, { recursive: true });

  const pngBytes = Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
    "base64"
  );
  fs.writeFileSync(path.join(imgDir, "q1.png"), pngBytes);
  fs.writeFileSync(path.join(imgDir, "sol1.png"), pngBytes);

  const packObj = {
    meta: { exam: "AI-103", title: "Synthetisches Testpaket", version: "2.0" },
    questions: [
      {
        id: 1,
        topic: 1,
        interaction: "single",
        context: "standalone",
        text: "Synthetic question 1 about Azure AI.",
        options: [
          { letter: "A", text: "Option A" },
          { letter: "B", text: "Option B" }
        ],
        images: ["images/q1.png"],
        answer: { letter: "B", image: "", source: "verified" },
        explanation: "Option B is correct because of synthetic rule.",
        why_not: ["A: Wrong option"]
      },
      {
        id: 2,
        topic: 2,
        interaction: "multi",
        context: "standalone",
        text: "Which two options apply?",
        options: [
          { letter: "A", text: "First" },
          { letter: "B", text: "Second" },
          { letter: "C", text: "Third" }
        ],
        images: [],
        answer: { letter: "AC", image: "", source: "community" },
        answer_conflict: ["AC", "BC"],
        explanation: "A and C are correct."
      },
      {
        id: 3,
        topic: 3,
        interaction: "hotspot",
        context: "case",
        series_id: "C001",
        text: "Synthetic hotspot task.",
        options: [],
        images: ["images/q1.png"],
        answer: { letter: "", image: "images/sol1.png", blanks: ["val1", "val2"], source: "derived" },
        explanation: "See solution image."
      },
      {
        id: 4,
        topic: 3,
        interaction: "single",
        context: "standalone",
        text: "Question without known solution.",
        options: [
          { letter: "A", text: "X" },
          { letter: "B", text: "Y" }
        ],
        images: [],
        answer: { letter: "", image: "", source: "" },
        explanation: ""
      }
    ]
  };

  const packBytes = Buffer.from(JSON.stringify(packObj, null, 2), "utf-8");
  fs.writeFileSync(path.join(dir, "fragen_paket.json"), packBytes);

  const manifest = {
    format: "question-pack-transfer",
    version: 1,
    exam: "AI-103",
    question_count: 4,
    files: [
      { path: "fragen_paket.json", bytes: packBytes.length, sha256: sha256(packBytes) },
      { path: "images/q1.png", bytes: pngBytes.length, sha256: sha256(pngBytes) },
      { path: "images/sol1.png", bytes: pngBytes.length, sha256: sha256(pngBytes) }
    ]
  };
  fs.writeFileSync(path.join(dir, "uebergabe.json"), JSON.stringify(manifest, null, 2), "utf-8");
  return dir;
}

test("Hermes-v2-Adapter normalisiert single, multi, hotspot (selbsttest), Konflikte und fehlende Lösungen", () => {
  const srcDir = createSyntheticHermesDir();
  try {
    const raw = JSON.parse(fs.readFileSync(path.join(srcDir, "fragen_paket.json"), "utf-8"));
    assert.equal(detectPackFormat(raw), "hermes-v2");

    const norm = normalizeHermesV2Pack(raw, {
      packId: "test-hermes",
      assetBaseUrl: "/api/packs/test-hermes/assets/"
    });
    assert.equal(norm.ok, true);
    assert.equal(norm.questions.length, 4);

    assert.equal(norm.questions[0].form, "einzel");
    assert.deepEqual(norm.questions[0].bilder, ["/api/packs/test-hermes/assets/images/q1.png"]);

    assert.equal(norm.questions[1].form, "mehrfach");
    assert.equal(norm.questions[1].auswahlAnzahl, 2);
    assert.deepEqual(norm.questions[1].konfliktAntworten, ["AC", "BC"]);

    assert.equal(norm.questions[2].form, "selbsttest");
    assert.equal(norm.questions[2].loesungBild, "/api/packs/test-hermes/assets/images/sol1.png");
    assert.deepEqual(norm.questions[2].loesungBlanks, ["val1", "val2"]);
    assert.equal(evaluateAnswer(norm.questions[2], "gewusst").vollstaendigRichtig, true);
    assert.equal(evaluateAnswer(norm.questions[2], "nicht_gewusst").erreichtePunkte, 0);

    assert.equal(norm.questions[3].hatLoesung, false);
  } finally {
    fs.rmSync(srcDir, { recursive: true, force: true });
  }
});

test("Hermes-v2-Adapter übernimmt strukturierte dropdown-, raster-, zuordnung- und reihenfolge-Aufgaben nativ", () => {
  const pack = {
    meta: { exam: "AI-103", title: "Strukturiertes Hermes-Paket" },
    questions: [
      {
        id: 10,
        interaction: "hotspot",
        form: "dropdown",
        text: "Select capabilities in the answer area.",
        codeVorlage: "Retain preferences: {{0}}\nUpload docs in chat: {{1}}",
        luecken: [
          { id: "g1", label: "Req 1", optionen: ["Memory", "Threads"], richtig: "Memory", erklaerung: "Memory persists across chats." },
          { id: "g2", label: "Req 2", optionen: ["File Search", "Bing"], richtig: "File Search", erklaerung: "File Search grounds uploaded files." }
        ]
      },
      {
        id: 11,
        interaction: "yesno",
        form: "raster",
        text: "Evaluate statements.",
        aussagen: [
          { id: "s1", en: "Statement 1", richtig: true, erklaerung: "True" },
          { id: "s2", en: "Statement 2", richtig: false, erklaerung: "False" }
        ]
      },
      {
        id: 12,
        interaction: "ranking",
        form: "reihenfolge",
        text: "Order the steps.",
        schritte: [
          { id: "a", en: "Step 1", erklaerung: "First" },
          { id: "b", en: "Step 2", erklaerung: "Second" },
          { id: "c", en: "Step 3", erklaerung: "Third" }
        ]
      }
    ]
  };
  const norm = normalizeHermesV2Pack(pack, { packId: "hermes-struct" });
  assert.equal(norm.ok, true);
  assert.equal(norm.questions[0].form, "dropdown");
  assert.equal(norm.questions[0].luecken.length, 2);
  assert.equal(evaluateAnswer(norm.questions[0], { g1: "Memory", g2: "File Search" }).vollstaendigRichtig, true);

  assert.equal(norm.questions[1].form, "raster");
  assert.equal(evaluateAnswer(norm.questions[1], { s1: true, s2: false }).vollstaendigRichtig, true);

  assert.equal(norm.questions[2].form, "reihenfolge");
  assert.equal(evaluateAnswer(norm.questions[2], ["a", "b", "c"]).vollstaendigRichtig, true);
});

test("KI-Agenten-API liefert aktuelle Frage als JSON & Markdown und blendet Lösungen im Prüfungsmodus aus", async () => {
  const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), "examtrainer-data-"));
  const server = createStaticServer(undefined, { dataDir });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}`;

  try {
    const sampleQ = STARTER_PACKS_BY_EXAM["AI-103"].fragen[1];

    // 1. Lernmodus -> voller Kontext inklusive Lösung & Merksatz
    const postLearn = await fetch(`${base}/api/current`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        view: "session",
        activeExam: "AI-103",
        language: "de",
        modus: "lernmodus",
        questionIndex: 0,
        totalQuestions: 5,
        revealed: false,
        userAnswer: "A",
        question: sampleQ
      })
    });
    assert.equal(postLearn.status, 200);

    const curLearn = await (await fetch(`${base}/api/current`)).json();
    assert.equal(curLearn.ok, true);
    assert.equal(curLearn.solutionHidden, false);
    assert.equal(curLearn.question.id, sampleQ.id);
    assert.equal(curLearn.question.optionen[0].richtig, true);

    const mdRes = await fetch(`${base}/api/current.md`);
    assert.equal(mdRes.status, 200);
    const mdText = await mdRes.text();
    assert.ok(mdText.includes(sampleQ.id));
    assert.ok(mdText.includes("*(korrekt)*"));

    // 2. Prüfungsmodus (nicht aufgelöst) -> Lösung & Merksatz ausgeblendet!
    await fetch(`${base}/api/current`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        view: "session",
        activeExam: "AI-103",
        language: "de",
        modus: "simulation",
        questionIndex: 0,
        totalQuestions: 5,
        revealed: false,
        userAnswer: "A",
        question: sampleQ
      })
    });

    const curSim = await (await fetch(`${base}/api/current`)).json();
    assert.equal(curSim.solutionHidden, true);
    assert.equal(curSim.question.optionen[0].richtig, undefined);
    assert.equal(curSim.question.merksatz, undefined);

    const status = await (await fetch(`${base}/api/status`)).json();
    assert.equal(status.ok, true);
    assert.equal(status.hasActiveQuestion, true);
    assert.equal(status.modus, "simulation");
  } finally {
    await new Promise((r) => server.close(r));
    fs.rmSync(dataDir, { recursive: true, force: true });
  }
});

test("Lokaler Paket-Store: Ordner-Import mit SHA-256-Prüfung, Bild-Auslieferung, Traversal-Schutz und Löschen", async () => {
  const srcDir = createSyntheticHermesDir();
  const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), "examtrainer-data-"));
  const server = createStaticServer(undefined, { dataDir });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}`;

  try {
    // 1. Gültiger Ordner-Import
    const impRes = await fetch(`${base}/api/packs/import-dir`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ dirPath: srcDir, packId: "test-pack-1" })
    });
    assert.equal(impRes.status, 200);
    const impData = await impRes.json();
    assert.equal(impData.ok, true);
    assert.equal(impData.meta.sha256Verified, true);
    assert.equal(impData.meta.sha256CheckedFiles, 3);
    assert.equal(impData.meta.imageCount, 2);
    assert.equal(impData.questionsCount, 4);

    // 2. Liste & Einzelabruf
    const listData = await (await fetch(`${base}/api/packs`)).json();
    assert.equal(listData.packs.length, 1);
    assert.equal(listData.packs[0].paketId, "test-pack-1");

    const getPack = await (await fetch(`${base}/api/packs/test-pack-1`)).json();
    assert.equal(getPack.ok, true);
    assert.equal(getPack.questions.length, 4);

    // 3. Bild-Auslieferung + Traversal-Schutz
    const imgRes = await fetch(`${base}/api/packs/test-pack-1/assets/images/q1.png`);
    assert.equal(imgRes.status, 200);
    assert.equal(imgRes.headers.get("content-type"), "image/png");

    const badImg = await fetch(`${base}/api/packs/test-pack-1/assets/..%2Fmeta.json`);
    assert.equal(badImg.status, 404);

    // 3b. On-Demand-Cache: PATCH speichert deutsche Übersetzung & extrahierte Dropdowns + localImagePaths in /api/current
    const q1 = getPack.questions[0];
    await fetch(`${base}/api/current`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        view: "session",
        activeExam: "AI-103",
        language: "de",
        modus: "lernmodus",
        questionIndex: 0,
        totalQuestions: 4,
        question: q1
      })
    });
    const curWithImg = await (await fetch(`${base}/api/current`)).json();
    assert.equal(curWithImg.localImagePaths.length, 1);
    assert.ok(fs.existsSync(curWithImg.localImagePaths[0]));
    assert.equal(curWithImg.patchEndpoint, `/api/packs/test-pack-1/questions/${q1.id}`);

    const patchRes = await fetch(`${base}${curWithImg.patchEndpoint}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text: { de: "Deutsche Übersetzung von Frage 1." },
        merksatz: { de: "Merksatz auf Deutsch." }
      })
    });
    assert.equal(patchRes.status, 200);
    const patchData = await patchRes.json();
    assert.equal(patchData.ok, true);
    assert.equal(patchData.question.text.de, "Deutsche Übersetzung von Frage 1.");
    assert.equal(patchData.question.text.en, q1.text.en);
    assert.ok(patchData.question.veredeltAm);

    const reloadedPack = await (await fetch(`${base}/api/packs/test-pack-1`)).json();
    assert.equal(reloadedPack.questions[0].text.de, "Deutsche Übersetzung von Frage 1.");

    // 4. Löschen des Pakets
    const delRes = await fetch(`${base}/api/packs/test-pack-1`, { method: "DELETE" });
    assert.equal(delRes.status, 200);
    const listAfter = await (await fetch(`${base}/api/packs`)).json();
    assert.equal(listAfter.packs.length, 0);

    // 5. Manipulation einer Datei -> SHA-256-Prüfung lehnt ab!
    fs.appendFileSync(path.join(srcDir, "images", "q1.png"), "tampered");
    const tamperedRes = await fetch(`${base}/api/packs/import-dir`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ dirPath: srcDir, packId: "test-pack-bad" })
    });
    assert.equal(tamperedRes.status, 400);
    const tamperedData = await tamperedRes.json();
    assert.equal(tamperedData.ok, false);
    assert.ok(tamperedData.errors.some((e) => e.includes("SHA-256")));
  } finally {
    await new Promise((r) => server.close(r));
    fs.rmSync(srcDir, { recursive: true, force: true });
    fs.rmSync(dataDir, { recursive: true, force: true });
  }
});

test("Portfolio-Auswahl filtert aktive Pakete und v1-Pakete lassen sich sauber löschen", () => {
  let state = createInitialState();
  const qCopy = structuredClone(STARTER_PACKS_BY_EXAM["AI-103"].fragen[1]);
  qCopy.id = "ai103-extra-0001";
  const extraPack = {
    schemaVersion: "1.0",
    paketId: "ai103-zusatz",
    titel: "AI-103 Zusatzpaket",
    pruefung: "AI-103",
    erstelltAm: "2026-12-08T12:00:00Z",
    fragen: [qCopy]
  };

  const imp = importQuestionPackIntoState(state, extraPack, {
    starterPacksByExam: STARTER_PACKS_BY_EXAM
  });
  assert.equal(imp.ok, true);
  state = imp.state;

  const packs = getAvailablePacksForProfile(state, "AI-103", STARTER_PACKS_BY_EXAM, []);
  assert.equal(packs.length, 2);

  // Starterpaket abwählen -> nur Zusatzpaket aktiv!
  state = togglePackInPortfolio(state, "AI-103", "starter:AI-103");
  const filtered = getQuestionsForProfile(state, "AI-103", STARTER_PACKS_BY_EXAM, {
    respectPortfolio: true
  });
  assert.equal(filtered.length, 1);
  assert.equal(filtered[0].id, "ai103-extra-0001");

  // Zusatzpaket löschen -> 0 Fragen im Portfolio, Starter wieder aktivieren -> 22 Fragen
  state = deleteV1PackFromState(state, "AI-103", "ai103-zusatz");
  state = togglePackInPortfolio(state, "AI-103", "starter:AI-103");
  const afterDelete = getQuestionsForProfile(state, "AI-103", STARTER_PACKS_BY_EXAM, {
    respectPortfolio: true
  });
  assert.equal(afterDelete.length, STARTER_PACKS_BY_EXAM["AI-103"].fragen.length);
});

test("Hermes-v2-Adapter übernimmt fallstudien-Block und fallstudieId für Einzel- und Dropdown-Fragen", () => {
  const rawPack = {
    meta: { pack_id: "case-test", exam: "AI-103", title: "Fallstudien-Test" },
    fallstudien: [
      {
        id: "cs-contoso-1",
        titel: { de: "Fallstudie 1: Contoso, Ltd", en: "Case Study 1: Contoso, Ltd" },
        uebersicht: "Contoso ist ein Einzelhändler.",
        umgebung: "Vorhandenes Microsoft Foundry-Projekt.",
        anforderungen: "- Minimale Latenz\n- Hohe Stabilität"
      }
    ],
    questions: [
      {
        id: "cs-1",
        context: "case",
        interaction: "single",
        fallstudieId: "cs-contoso-1",
        text: "Welche Architektur passt?",
        options: [
          { letter: "A", text: "Option A" },
          { letter: "B", text: "Option B" }
        ],
        answer: { letter: "A" }
      },
      {
        id: "cs-2",
        context: "case",
        form: "dropdown",
        fallstudieId: "cs-contoso-1",
        text: "Konfigurieren Sie das Deployment.",
        codeVorlage: "type: {{0}}",
        luecken: [
          { id: "g1", label: "Type", optionen: ["Standard", "Global Standard"], richtig: "Global Standard" }
        ]
      }
    ]
  };

  const res = normalizeHermesV2Pack(rawPack, { packId: "case-test", exam: "AI-103" });
  assert.equal(res.ok, true);
  assert.equal(res.fallstudien.length, 1);
  assert.equal(res.fallstudien[0].id, "cs-contoso-1");
  assert.equal(res.fallstudien[0].titel.de, "Fallstudie 1: Contoso, Ltd");
  assert.equal(res.fallstudien[0].anforderungen.de, "- Minimale Latenz\n- Hohe Stabilität");

  assert.equal(res.questions[0].form, "fallstudie");
  assert.equal(res.questions[0].fallstudieId, "cs-contoso-1");
  assert.equal(res.questions[1].form, "dropdown");
  assert.equal(res.questions[1].fallstudieId, "cs-contoso-1");
});

test("Altfragen: nummerierter Fallstudienblock wird in drei Tabs verschoben und Hotspottext bleibt", () => {
  const legacyText = {
    de: ["Fallstudie 4: Contoso", "Übersicht:", "Synthetische Übersicht.", "Umgebung:", "Synthetische Umgebung.", "Anforderungen:", "Synthetische Anforderungen.", "Hotspot-Frage 1:", "Wähle den synthetischen Dienst."].join("\n"),
    en: ["Case Study 4: Contoso", "Overview:", "Synthetic overview.", "Environment:", "Synthetic environment.", "Requirements:", "Synthetic requirements.", "Hotspot Question 1:", "Choose the synthetic service."].join("\n")
  };
  const result = normalizeHermesV2Pack({
    meta: { exam: "AI-103", title: "Synthetic legacy case" },
    questions: [{
      id: "legacy-1", context: "case", interaction: "hotspot", text: legacyText, options: [],
      answer: { image: "", blanks: [], source: "" }, explanation: ""
    }]
  }, { packId: "synthetic-legacy" });

  assert.equal(result.ok, true);
  assert.equal(result.fallstudien.length, 1);
  assert.equal(result.fallstudien[0].titel.de, "Fallstudie 4: Contoso");
  assert.equal(result.fallstudien[0].titel.en, "Case Study 4: Contoso");
  assert.equal(result.fallstudien[0].uebersicht.de, "Synthetische Übersicht.");
  assert.equal(result.fallstudien[0].umgebung.de, "Synthetische Umgebung.");
  assert.equal(result.fallstudien[0].anforderungen.de, "Synthetische Anforderungen.");
  assert.equal(result.questions[0].fallstudieId, result.fallstudien[0].id);
  assert.equal(result.questions[0].text.en, "Hotspot Question 1:\nChoose the synthetic service.");
});

test("Alt-Cache: normalisiertes Legacy-Pack wird beim Lesen aufbereitet ohne Cache-Schreibzugriff", () => {
  const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), "examtrainer-legacy-cache-"));
  const packId = "synthetic-legacy-cache";
  const packDir = path.join(dataDir, "packs", packId);
  fs.mkdirSync(packDir, { recursive: true });
  const normalizedPath = path.join(packDir, "normalized.json");
  const legacyCache = {
    bereiche: [],
    fallstudien: [],
    questions: [{
      id: "synthetic-legacy-cache-q1", paketId: packId, form: "selbsttest", originalInteraction: "hotspot",
      text: {
        de: "Fallstudie 7: Fabrikam\nÜbersicht:\nCache overview\nHotspot Question 1:\nCache task",
        en: "Case Study 7: Fabrikam\nOverview:\nCache overview\nHotspot Question 1:\nCache task"
      },
      frage: {
        de: "HOTSPOT: Löse die Aufgabe für dich selbst (siehe Bild/Text) und vergleiche anschließend mit der Lösung.",
        en: "HOTSPOT: Solve the task yourself using the prompt/image, then compare with the solution."
      }
    }]
  };
  fs.writeFileSync(path.join(packDir, "meta.json"), JSON.stringify({ paketId: packId }), "utf8");
  fs.writeFileSync(normalizedPath, JSON.stringify(legacyCache), "utf8");
  const bytesBefore = fs.readFileSync(normalizedPath);

  try {
    const pack = new LocalPackStore(dataDir).getPack(packId);
    assert.equal(pack.fallstudien.length, 1);
    assert.equal(pack.questions[0].fallstudieId, pack.fallstudien[0].id);
    assert.equal(pack.questions[0].text.de, "Hotspot Question 1:\nCache task");
    assert.equal(pack.questions[0].frage.de, "Löse die Aufgabe selbst und prüfe sie mit der Lösung.");
    assert.deepEqual(fs.readFileSync(normalizedPath), bytesBefore);
  } finally {
    fs.rmSync(dataDir, { recursive: true, force: true });
  }
});
