# ExamTrainer

A standalone local browser app for Microsoft certification practice (**AI-103**, with schema-validated import profiles for **AI-200** and **AI-300**). Zero external npm dependencies — built with plain ES modules and Node.js built-ins.

![ExamTrainer: a practice question about agent tools is answered in learn mode, then every option, the matching table and the memory hook are explained](docs/demo.gif)

**What you see:** the bundled AI-103 pack in learn mode. Three answers are chosen and revealed: every option is explained, right or
wrong, followed by a table that matches each requirement to its option, a memory hook and the Microsoft Learn source. The recording runs without
any AI service.

I built this app to prepare for AI-103 and passed the exam in December 2026.

**Stack:** JavaScript (ES modules) · HTML/CSS · Node.js (`node:http`, `node:test`) · JSON Schema

## Quick start (no `npm install` needed)

Requires Node.js ≥ 20:

```bash
cd projects/examtrainer
npm start        # opens local server at http://127.0.0.1:4173/
```

Run the full offline test suite:

```bash
npm test         # 136 passed (node --test tests/*.test.mjs tests/abnahme/*.test.mjs)
```

## What it does

- **Isolated exam profiles:** `AI-103` ships with a bilingual (DE/EN) starter pack covering all 5 official AI-103 domains and all 8 question formats (`einzel`, `mehrfach`, `raster`, `serie`, `dropdown`, `zuordnung`, `reihenfolge`, `fallstudie`); `AI-200` and `AI-300` start cleanly empty for custom pack imports.
- **Four modes with reload-safe persistence:** Learn mode (instant explanations, signal words, Learn links), timed Exam simulation, Weakness training (questions missed in the last three runs), and Trainer explanation mode.
- **Exam-length simulation:** Defaults to 100 minutes and a random 40–60 questions when the active packs hold enough of them. Case studies are separate sections, and yes/no scenario series form a locked block without going back.
- **Case-study colour coding:** After an answer is revealed, lines that belong to a named project and the question's signal words are highlighted; the simulation stays unmarked.
- **Exam history and review:** Past runs can be reopened, and the questions answered incorrectly can be practised again in Learn mode.
- **Honest readiness scoring:** Separates raw score, percentage, and an explicitly marked *internal approximation* on a 0–1,000 scale (not an official Microsoft score); readiness requires two consecutive simulations at 850 or more internal points, and the share of unseen questions is shown alongside.
- **Local agent API (loopback only):** `GET /api/current`, `GET /api/current.md`, and `GET /api/status` expose the active question on `127.0.0.1:4173` (solutions automatically hidden in exam mode to prevent spoilers).
- **Local pack store:** Imports validated packs into `~/.examtrainer/packs/` (outside Git, configurable via `EXAMTRAINER_DATA_DIR`) with SHA-256 verification and path-traversal / symlink protection.

## How AI is used

| AI feature | How it works | In this showcase |
|---|---|---|
| **Your agent as tutor** | An AI agent on the same PC reads the open question from `GET /api/current.md` and explains it. The [tutor skill](docs/skills/examtrainer-tutor/SKILL.md) (in German) tells it how: translate, name the signal words, explain why each distractor is wrong | Works with any agent that can read a local address |
| **No spoilers** | In an exam simulation the API leaves out the solution, so an agent cannot give it away by accident | Works |
| **Explain it yourself** | You type or dictate why you chose an answer; an agent judges correctness and depth, and you can ask back | The page and rating store are included; sending to a desktop chat needs the Lab's bridge |
| **Voice input** | A recording is transcribed by a provider of your choice | Works with your own key |
| **Read-aloud** | Question and solution are read by an AI voice through readFREE | Buttons only; the bridge is in the Lab |
| **AI-written questions** | The practice pack was written by AI from public Microsoft Learn topics and is checked by a schema validator | Included |

Try the tutor interface: start the app, open a question in learn mode, then run

```bash
curl http://127.0.0.1:4173/api/current.md
```

## Content and attribution

- The bundled starter pack (`src/data/ai103-starter.js`, 22 scenarios + 1 case study) consists of **original, AI-authored practice scenarios** derived from public [Microsoft Learn](https://learn.microsoft.com/) AI-103 study topics. Microsoft's [terms of use](https://learn.microsoft.com/en-us/legal/termsofuse) apply to the linked pages.
- It is **not copied from official Microsoft exams** or third-party brain dumps (a 10-item web-search spot-check found zero verbatim matches). The pack validator (`src/domain/schema.js`) enforces official source URLs and rejects third-party dump origins.

## Local-only features (omitted in this showcase)

The live development copy in the [Lab](https://github.com/HeartledAgentEngineer/agentic-ai-engineering-lab) also includes Python helper bridges (`an_chat_bridge.py`, `chat_bruecke.py`, `claude_hook.py`) that forward questions to local desktop agent chats. Those Python bridges depend on local workspace configuration and are intentionally omitted here; `server.mjs` retains the same-origin `/api/an-chat` endpoint and its mock-dispatcher security tests (`tests/an_chat*.test.mjs`), while live forwarding stays inactive in the standalone showcase copy.

Read-aloud works the same way: the buttons and `src/server/readfree.mjs` are included, but the Python speech bridge to the separate readFREE project is omitted, so no audio is produced here.

Voice input is optional. It stays off unless you set your own `OPENROUTER_API_KEY`, `GROQ_API_KEY` or `OPENAI_API_KEY` as an environment variable. The server also looks for these names in the Lab's `02_Softwareentwicklung_IT/typeFREE/.env`, a path that does not exist in this repository. With a key, the recording is sent to that provider for transcription.

## Structure

| Path | Role |
|---|---|
| `index.html`, `server.mjs` | Single-page UI entry and zero-dependency loopback HTTP server (`127.0.0.1:4173`) |
| `src/domain/` | Validation (`schema.js`), scoring (`scoring.js`), sessions (`session.js`), exam blocks (`pruefungsbloecke.js`), storage, answer recognition |
| `src/data/` | Certification profiles (`profiles.js`) and bilingual AI-103 starter pack (`ai103-starter.js`) |
| `src/server/` | Local pack store (`pack-store.mjs`), explanation ratings store (`bewertungen.mjs`), read-aloud handler (`readfree.mjs`) |
| `src/ui/` | Responsive light/dark UI (`app.js`, `render.js`) |
| `tests/`, `tests/abnahme/` | 136 offline `node:test` unit and acceptance tests |

← [Back to overview](../../README.md)
