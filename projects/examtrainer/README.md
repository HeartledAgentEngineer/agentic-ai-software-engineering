# ExamTrainer

A standalone local browser app for Microsoft certification practice (**AI-103**, with schema-validated import profiles for **AI-200** and **AI-300**). Zero external npm dependencies — built with plain ES modules and Node.js built-ins.

**Stack:** JavaScript (ES modules) · HTML/CSS · Node.js (`node:http`, `node:test`) · JSON Schema

## Quick start (no `npm install` needed)

Requires Node.js ≥ 20:

```bash
cd projects/examtrainer
npm start        # opens local server at http://127.0.0.1:4173/
```

Run the full offline test suite:

```bash
npm test         # 80 passed (node --test tests/*.test.mjs tests/abnahme/*.test.mjs)
```

## What it does

- **Isolated exam profiles:** `AI-103` ships with a bilingual (DE/EN) starter pack covering all 5 official AI-103 domains and all 8 question formats (`einzel`, `mehrfach`, `raster`, `serie`, `dropdown`, `zuordnung`, `reihenfolge`, `fallstudie`); `AI-200` and `AI-300` start cleanly empty for custom pack imports.
- **Four modes with reload-safe persistence:** Learn mode (instant explanations, signal words, Learn links), timed Exam simulation (countdown, auto-lock, separate case-study sections), Weakness training, and Trainer explanation mode.
- **Honest readiness scoring:** Separates raw score, percentage, and an explicitly marked *internal approximation* on a 0–1,000 scale (not an official Microsoft score); readiness requires fresh unseen questions.
- **Local agent API (loopback only):** `GET /api/current`, `GET /api/current.md`, and `GET /api/status` expose the active question on `127.0.0.1:4173` (solutions automatically hidden in exam mode to prevent spoilers).
- **Local pack store:** Imports validated packs into `~/.examtrainer/packs/` (outside Git, configurable via `EXAMTRAINER_DATA_DIR`) with SHA-256 verification and path-traversal / symlink protection.

## Content and attribution

- The bundled starter pack (`src/data/ai103-starter.js`, 22 scenarios + 1 case study) was **AI-generated** from public [Microsoft Learn](https://learn.microsoft.com/en-us/legal/termsofuse) documentation topics for study purposes.
- It contains **no real Microsoft exam questions** and no third-party brain dumps. The pack validator (`src/domain/schema.js`) enforces official source URLs and rejects third-party dump origins.

## Local-only features (omitted in this showcase)

The live development copy in the [Lab](https://github.com/HeartledAgentEngineer/agentic-ai-engineering-lab) also includes local helper bridges (`an_chat_bridge.py`, `chat_bruecke.py`, `claude_hook.py`) that forward questions to local desktop agent chats. Those bridges depend on local workspace configuration and are intentionally omitted here; the UI's "Send to chat" action is therefore **local only** in this showcase copy.

## Structure

| Path | Role |
|---|---|
| `index.html`, `server.mjs` | Single-page UI entry and zero-dependency loopback HTTP server (`127.0.0.1:4173`) |
| `src/domain/` | Validation (`schema.js`), scoring (`scoring.js`), sessions (`session.js`), storage, answer recognition |
| `src/data/` | Certification profiles (`profiles.js`) and bilingual AI-103 starter pack (`ai103-starter.js`) |
| `src/server/` | Local pack store (`pack-store.mjs`) and explanation ratings store (`bewertungen.mjs`) |
| `src/ui/` | Responsive light/dark UI (`app.js`, `render.js`) |
| `tests/`, `tests/abnahme/` | 80 offline `node:test` unit and acceptance tests |

← [Back to overview](../../README.md)
