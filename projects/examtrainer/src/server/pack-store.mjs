/**
 * Lokaler Paket-Speicher für importierte Fragenpakete (außerhalb des Git-Repositories).
 * Standardpfad: ~/.examtrainer/packs/ (überschreibbar über EXAMTRAINER_DATA_DIR oder Option dataDir).
 * Unterstützt Hermes-v2-Ordnerimporte (fragen_paket.json + images/ + uebergabe.json SHA-256),
 * Einzel-JSON-Importe, Bild-Auslieferung mit Symlink-/Traversal-Schutz sowie sicheres Löschen.
 */

import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import crypto from "node:crypto";
import {
  normalizeHermesV2Pack,
  sanitizePackId,
  sanitizeRelativeAssetPath
} from "../domain/hermes-v2.js";
import { normalizeLegacyCaseStudies } from "../domain/legacy-case-studies.js";

const PACK_ID_SAFE_RE = /^[a-z0-9][a-z0-9._-]{1,63}$/;

export function getDefaultDataDir() {
  if (process.env.EXAMTRAINER_DATA_DIR && process.env.EXAMTRAINER_DATA_DIR.trim()) {
    return path.resolve(process.env.EXAMTRAINER_DATA_DIR.trim());
  }
  return path.join(os.homedir(), ".examtrainer");
}

function sha256File(filePath) {
  const hash = crypto.createHash("sha256");
  hash.update(fs.readFileSync(filePath));
  return hash.digest("hex");
}

function ensureInside(baseDir, targetPath) {
  const resolvedBase = path.resolve(baseDir);
  const resolvedTarget = path.resolve(targetPath);
  const rel = path.relative(resolvedBase, resolvedTarget);
  if (rel.startsWith("..") || path.isAbsolute(rel)) return false;
  return true;
}

export class LocalPackStore {
  constructor(dataDir = getDefaultDataDir()) {
    this.dataDir = path.resolve(dataDir);
    this.packsDir = path.join(this.dataDir, "packs");
  }

  ensureDirs() {
    fs.mkdirSync(this.packsDir, { recursive: true });
  }

  resolvePackDir(packId) {
    if (typeof packId !== "string" || !PACK_ID_SAFE_RE.test(packId)) {
      return null;
    }
    const target = path.resolve(this.packsDir, packId);
    if (!ensureInside(this.packsDir, target) || target === this.packsDir) {
      return null;
    }
    return target;
  }

  listPacks() {
    if (!fs.existsSync(this.packsDir)) return [];
    const entries = fs.readdirSync(this.packsDir, { withFileTypes: true });
    const packs = [];
    for (const ent of entries) {
      if (!ent.isDirectory() || !PACK_ID_SAFE_RE.test(ent.name)) continue;
      const metaPath = path.join(this.packsDir, ent.name, "meta.json");
      if (!fs.existsSync(metaPath)) continue;
      try {
        const meta = JSON.parse(fs.readFileSync(metaPath, "utf-8"));
        packs.push(meta);
      } catch {
        // Defekte Metadaten überspringen
      }
    }
    packs.sort((a, b) => String(b.importiertAm || "").localeCompare(String(a.importiertAm || "")));
    return packs;
  }

  getPack(packId) {
    const dir = this.resolvePackDir(packId);
    if (!dir) return null;
    const normPath = path.join(dir, "normalized.json");
    const metaPath = path.join(dir, "meta.json");
    if (!fs.existsSync(normPath) || !fs.existsSync(metaPath)) return null;
    try {
      const meta = JSON.parse(fs.readFileSync(metaPath, "utf-8"));
      const data = JSON.parse(fs.readFileSync(normPath, "utf-8"));
      const legacyCaseNormalization = normalizeLegacyCaseStudies(packId, data.questions || [], data.fallstudien || []);
      return {
        meta,
        bereiche: data.bereiche || [],
        fallstudien: legacyCaseNormalization.fallstudien,
        questions: legacyCaseNormalization.questions
      };
    } catch {
      return null;
    }
  }

  deletePack(packId) {
    const dir = this.resolvePackDir(packId);
    if (!dir || !fs.existsSync(dir)) {
      return { ok: false, error: `Paket „${packId}“ nicht gefunden.` };
    }
    fs.rmSync(dir, { recursive: true, force: true });
    return { ok: true, deletedPackId: packId };
  }

  /**
   * Aktualisiert eine einzelne Frage eines lokalen Pakets (On-Demand-Cache für
   * deutsche Übersetzungen, extrahierte Dropdown-/Zuordnungs-/Reihenfolge-Daten und Erklärungen).
   */
  updateQuestion(packId, questionId, patch) {
    const dir = this.resolvePackDir(packId);
    if (!dir) return { ok: false, error: "Ungültige Paket-ID." };
    const normPath = path.join(dir, "normalized.json");
    if (!fs.existsSync(normPath)) {
      return { ok: false, error: `Paket „${packId}“ nicht gefunden.` };
    }
    if (!patch || typeof patch !== "object" || Array.isArray(patch)) {
      return { ok: false, error: "Ungültiges Patch-Objekt." };
    }

    let data;
    try {
      data = JSON.parse(fs.readFileSync(normPath, "utf-8"));
    } catch (err) {
      return { ok: false, error: `Paketdatei unlesbar: ${err.message}` };
    }

    const questions = Array.isArray(data.questions) ? data.questions : [];
    const idx = questions.findIndex((q) => q && q.id === questionId);
    if (idx === -1) {
      return { ok: false, error: `Frage „${questionId}“ im Paket „${packId}“ nicht gefunden.` };
    }

    const prev = questions[idx];
    const next = structuredClone(prev);

    const mergeBi = (baseObj, incoming) => {
      if (typeof incoming === "string" && incoming.trim()) {
        return { ...(baseObj || {}), de: incoming.trim() };
      }
      if (incoming && typeof incoming === "object") {
        const out = { ...(baseObj || {}) };
        if (typeof incoming.de === "string" && incoming.de.trim()) out.de = incoming.de.trim();
        if (typeof incoming.en === "string" && incoming.en.trim()) out.en = incoming.en.trim();
        return out;
      }
      return baseObj;
    };

    if (patch.text !== undefined) next.text = mergeBi(next.text, patch.text);
    if (patch.frage !== undefined) next.frage = mergeBi(next.frage, patch.frage);
    if (patch.merksatz !== undefined) next.merksatz = mergeBi(next.merksatz, patch.merksatz);
    if (typeof patch.erklaerungText === "string") next.erklaerungText = patch.erklaerungText.trim();
    if (Array.isArray(patch.warumNicht)) {
      next.warumNicht = patch.warumNicht.filter((x) => typeof x === "string" && x.trim());
    }
    if (patch.signalwoerter && typeof patch.signalwoerter === "object") {
      next.signalwoerter = patch.signalwoerter;
    }
    if (Array.isArray(patch.anforderungen)) {
      next.anforderungen = patch.anforderungen;
    }
    if (Array.isArray(patch.optionen)) {
      // Optionen können entweder übersetzt (per key gemergt) oder komplett geliefert werden
      if (Array.isArray(next.optionen) && next.optionen.length > 0) {
        const patchByKey = new Map(patch.optionen.filter((o) => o && o.key).map((o) => [o.key, o]));
        next.optionen = next.optionen.map((o) => {
          const p = patchByKey.get(o.key);
          if (!p) return o;
          return {
            ...o,
            de: typeof p.de === "string" && p.de.trim() ? p.de.trim() : o.de,
            en: typeof p.en === "string" && p.en.trim() ? p.en.trim() : o.en,
            richtig: typeof p.richtig === "boolean" ? p.richtig : o.richtig,
            erklaerung: p.erklaerung ? mergeBi(o.erklaerung, p.erklaerung) : o.erklaerung
          };
        });
      } else {
        next.optionen = patch.optionen;
      }
    }

    // Aufwertung einer Bild-/Selbsttest-Aufgabe in echte interaktive Aufgabenform
    const allowedForms = ["einzel", "mehrfach", "raster", "serie", "dropdown", "zuordnung", "reihenfolge", "selbsttest"];
    if (typeof patch.form === "string" && allowedForms.includes(patch.form)) {
      next.form = patch.form;
    }
    if (typeof patch.codeVorlage === "string") next.codeVorlage = patch.codeVorlage;
    if (Array.isArray(patch.luecken)) next.luecken = patch.luecken;
    if (Array.isArray(patch.aussagen)) next.aussagen = patch.aussagen;
    if (Array.isArray(patch.zuordnungQuellen)) next.zuordnungQuellen = patch.zuordnungQuellen;
    if (Array.isArray(patch.zuordnungZiele)) next.zuordnungZiele = patch.zuordnungZiele;
    if (Array.isArray(patch.schritte)) next.schritte = patch.schritte;
    if (Array.isArray(patch.quellen)) {
      next.quellen = patch.quellen.filter(
        (s) => s && typeof s.titel === "string" && typeof s.url === "string" && /^https:\/\//i.test(s.url)
      );
    }

    next.veredeltAm = new Date().toISOString();
    questions[idx] = next;

    const tmpPath = `${normPath}.tmp-${Date.now()}`;
    fs.writeFileSync(tmpPath, JSON.stringify({ ...data, questions }), "utf-8");
    fs.renameSync(tmpPath, normPath);

    return { ok: true, question: next };
  }

  /**
   * Prüft uebergabe.json SHA-256-Prüfsummen im Quellordner, falls vorhanden.
   */
  verifyManifest(sourceDir) {
    const manifestPath = path.join(sourceDir, "uebergabe.json");
    if (!fs.existsSync(manifestPath)) {
      return { present: false, ok: true, checkedFiles: 0, mismatches: [], exam: null };
    }
    let manifest;
    try {
      manifest = JSON.parse(fs.readFileSync(manifestPath, "utf-8"));
    } catch (err) {
      return {
        present: true,
        ok: false,
        checkedFiles: 0,
        mismatches: [`uebergabe.json ungültig: ${err.message}`],
        exam: null
      };
    }

    const files = Array.isArray(manifest.files) ? manifest.files : [];
    const mismatches = [];
    let checkedFiles = 0;

    for (const f of files) {
      if (!f || typeof f.path !== "string" || typeof f.sha256 !== "string") continue;
      const rel = f.path.replace(/\\/g, "/").replace(/^\.\//, "");
      if (!rel || rel.includes("..") || rel.startsWith("/")) {
        mismatches.push(`Unsicherer Dateipfad im Manifest: ${f.path}`);
        continue;
      }
      const fullPath = path.resolve(sourceDir, rel);
      if (!ensureInside(sourceDir, fullPath) || !fs.existsSync(fullPath)) {
        mismatches.push(`Datei fehlt laut uebergabe.json: ${rel}`);
        continue;
      }
      const actual = sha256File(fullPath);
      checkedFiles += 1;
      if (actual.toLowerCase() !== f.sha256.toLowerCase()) {
        mismatches.push(`SHA-256-Abweichung bei ${rel}`);
      }
    }

    return {
      present: true,
      ok: mismatches.length === 0,
      checkedFiles,
      mismatches,
      exam: typeof manifest.exam === "string" ? manifest.exam : null
    };
  }

  /**
   * Importiert ein lokales Hermes-v2-Paketverzeichnis (fragen_paket.json + images/ + optional uebergabe.json).
   */
  importFromDirectory(rawDirPath, { packId = null, exam = null } = {}) {
    if (typeof rawDirPath !== "string" || !rawDirPath.trim()) {
      return { ok: false, errors: ["Bitte einen gültigen lokalen Ordnerpfad angeben."] };
    }
    const sourceDir = path.resolve(rawDirPath.trim());
    if (!fs.existsSync(sourceDir) || !fs.statSync(sourceDir).isDirectory()) {
      return { ok: false, errors: [`Ordner nicht gefunden: ${sourceDir}`] };
    }

    const packFile = path.join(sourceDir, "fragen_paket.json");
    if (!fs.existsSync(packFile) || !fs.statSync(packFile).isFile()) {
      return { ok: false, errors: [`Datei fragen_paket.json fehlt im Ordner: ${sourceDir}`] };
    }

    const manifestCheck = this.verifyManifest(sourceDir);
    if (!manifestCheck.ok) {
      return {
        ok: false,
        errors: [
          "Integritätsprüfung (uebergabe.json SHA-256) fehlgeschlagen:",
          ...manifestCheck.mismatches.slice(0, 10)
        ]
      };
    }

    let rawJson;
    try {
      rawJson = JSON.parse(fs.readFileSync(packFile, "utf-8"));
    } catch (err) {
      return { ok: false, errors: [`fragen_paket.json konnte nicht gelesen werden: ${err.message}`] };
    }

    const effectiveExam = exam || manifestCheck.exam || rawJson?.meta?.exam || "AI-103";
    const resolvedId = sanitizePackId(packId || rawJson?.meta?.pack_id || `hermes-${effectiveExam.toLowerCase()}`);
    const assetBaseUrl = `/api/packs/${encodeURIComponent(resolvedId)}/assets/`;

    const normalized = normalizeHermesV2Pack(rawJson, {
      packId: resolvedId,
      exam: effectiveExam,
      assetBaseUrl
    });
    if (!normalized.ok) {
      return { ok: false, errors: normalized.errors };
    }

    this.ensureDirs();
    const targetDir = this.resolvePackDir(resolvedId);
    if (!targetDir) {
      return { ok: false, errors: ["Ungültige Paket-ID."] };
    }

    // Atomar ersetzen (altes Verzeichnis erst nach erfolgreichem Aufbau tauschen)
    const tmpDir = `${targetDir}.tmp-${Date.now()}`;
    fs.mkdirSync(tmpDir, { recursive: true });
    let imageCount = 0;

    try {
      const srcImagesDir = path.join(sourceDir, "images");
      if (fs.existsSync(srcImagesDir) && fs.statSync(srcImagesDir).isDirectory()) {
        const dstImagesDir = path.join(tmpDir, "images");
        fs.mkdirSync(dstImagesDir, { recursive: true });
        for (const ent of fs.readdirSync(srcImagesDir, { withFileTypes: true })) {
          if (!ent.isFile()) continue;
          const safeRel = sanitizeRelativeAssetPath(`images/${ent.name}`);
          if (!safeRel) continue;
          fs.copyFileSync(path.join(srcImagesDir, ent.name), path.join(tmpDir, safeRel));
          imageCount += 1;
        }
      }

      const meta = {
        ...normalized.packMeta,
        imageCount,
        sha256Verified: manifestCheck.present && manifestCheck.ok,
        sha256CheckedFiles: manifestCheck.checkedFiles
      };

      fs.writeFileSync(path.join(tmpDir, "meta.json"), JSON.stringify(meta, null, 2), "utf-8");
      fs.writeFileSync(
        path.join(tmpDir, "normalized.json"),
        JSON.stringify({
          bereiche: normalized.bereiche,
          fallstudien: normalized.fallstudien || [],
          questions: normalized.questions
        }),
        "utf-8"
      );

      if (fs.existsSync(targetDir)) {
        fs.rmSync(targetDir, { recursive: true, force: true });
      }
      fs.renameSync(tmpDir, targetDir);

      return {
        ok: true,
        meta,
        bereiche: normalized.bereiche,
        questionsCount: normalized.questions.length
      };
    } catch (err) {
      try {
        fs.rmSync(tmpDir, { recursive: true, force: true });
      } catch {
        // ignore cleanup error
      }
      return { ok: false, errors: [`Fehler beim lokalen Speichern des Pakets: ${err.message}`] };
    }
  }

  /**
   * Importiert ein Hermes-v2-JSON direkt (ohne lokalen Ordnerpfad).
   */
  importFromJson(rawInput, { packId = null, exam = null } = {}) {
    let rawJson = rawInput;
    if (typeof rawInput === "string") {
      try {
        rawJson = JSON.parse(rawInput);
      } catch (err) {
        return { ok: false, errors: [`Ungültiges JSON: ${err.message}`] };
      }
    }
    const effectiveExam = exam || rawJson?.meta?.exam || "AI-103";
    const resolvedId = sanitizePackId(packId || rawJson?.meta?.pack_id || `hermes-${effectiveExam.toLowerCase()}`);
    const assetBaseUrl = `/api/packs/${encodeURIComponent(resolvedId)}/assets/`;
    const normalized = normalizeHermesV2Pack(rawJson, {
      packId: resolvedId,
      exam: effectiveExam,
      assetBaseUrl
    });
    if (!normalized.ok) {
      return { ok: false, errors: normalized.errors };
    }

    this.ensureDirs();
    const targetDir = this.resolvePackDir(resolvedId);
    if (!targetDir) return { ok: false, errors: ["Ungültige Paket-ID."] };

    const meta = {
      ...normalized.packMeta,
      imageCount: 0,
      sha256Verified: false,
      sha256CheckedFiles: 0
    };

    fs.mkdirSync(targetDir, { recursive: true });
    fs.writeFileSync(path.join(targetDir, "meta.json"), JSON.stringify(meta, null, 2), "utf-8");
    fs.writeFileSync(
      path.join(targetDir, "normalized.json"),
      JSON.stringify({
        bereiche: normalized.bereiche,
        fallstudien: normalized.fallstudien || [],
        questions: normalized.questions
      }),
      "utf-8"
    );

    return { ok: true, meta, bereiche: normalized.bereiche, questionsCount: normalized.questions.length };
  }

  /**
   * Löst eine Bilddatei eines Pakets sicher (inkl. Symlink- und Traversal-Prüfung) auf.
   */
  resolveAssetFile(packId, relAssetPath) {
    const dir = this.resolvePackDir(packId);
    if (!dir) return null;
    const safeRel = sanitizeRelativeAssetPath(relAssetPath);
    if (!safeRel) return null;

    const candidate = path.resolve(dir, safeRel);
    if (!ensureInside(dir, candidate)) return null;
    try {
      const realBase = fs.realpathSync(dir);
      const realFile = fs.realpathSync(candidate);
      if (!ensureInside(realBase, realFile)) return null;
      const stat = fs.statSync(realFile);
      if (!stat.isFile()) return null;
      return realFile;
    } catch {
      return null;
    }
  }
}
