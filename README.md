# Agentic AI Software Engineering

[![CI](https://github.com/HeartledAgentEngineer/agentic-ai-software-engineering/actions/workflows/ci.yml/badge.svg)](https://github.com/HeartledAgentEngineer/agentic-ai-software-engineering/actions/workflows/ci.yml)

**I build AI agents — and I build software with AI agents.**

I build software together with AI coding agents — and I build the system around them that makes their work
verifiable: rules, gates, roles and handovers. I come from automation engineering (PLC programming, HMIs,
commissioning), and I bring its habits along: test against the real system, change one thing at a time, keep every
step reversible.

**My role: architect and orchestrator.** I am not a hand-coder, and I don't pretend to be one. I design the
architecture and the logic, cut the work into small steps that can be checked, and let AI agents write most of the
code. What I own is everything around it: I read and understand the code, I decide what counts as done, and I make
every claim checkable — by a test, a gate or a review from a second model. The
[Journey](JOURNEY.md) is the honest record of a steep learning curve over the last months.

This repository is my curated showcase. It shows **what I built**, **how I work with agents**, and **how I got
here**.

Day-to-day development happens in the public **[Agentic AI Engineering Lab](https://github.com/HeartledAgentEngineer/agentic-ai-engineering-lab)** (in German): every change
there goes through an issue, its own branch and a pull request, and `main` accepts it only with eleven green required
checks. This showcase is the curated English selection; a project moves here only after a privacy review.

| Start here | What you find |
|---|---|
| [My Journey](JOURNEY.md) | From prompting to running several agents and models as one system — stage by stage, each with a project as evidence |
| [How I work](HOW-I-WORK.md) | The working method: verification gate, planner / reviewer / worker roles across harnesses, cross-model review, state in files |
| [Delivery and checks](docs/enterprise-rollout.md#ci-releases-and-portfolio-promotion) | What runs automatically (CI), what stays a controlled step (merge, release), and what is still missing |
| [Projects](#projects) | The projects that came out of it, from a PLC digital twin to a multi-agent control room (*Leitwarte*) |

Quick links: [Projects](#projects) · [Private Tools](tools/README.md) · [Sonos simulation](projects/sonos-music-drop/README.md)

---

## Projects

| Project | What it is | Stack | Status |
|---|---|---|---|
| [OrbitDesk](projects/orbitdesk/) | Local control room for several coding agents: issues, worktrees, pull requests, checks, landing order and quota on one 3D screen ([demo](projects/orbitdesk/#orbitdesk)) | Python, SQLite, JavaScript, three.js, MCP, pytest | In daily use on my PC; automatic agent switching and working through a task queue are optional and off by default |
| [Cross-model review](projects/cross-model-review/) | Review loop: a plan or result is checked by a fresh run of another model family; the verdict is a machine-readable line, the protocol is shown to me | Python, Codex CLI, Hermes | In daily use |
| [Personal AI agent](projects/personal-ai-agent/) | Personal assistant on Android: chat, long-term memory, tool calls, coding-agent routing | Python, FastAPI, web frontend, Termux | In daily use |
| [Private Tools](tools/README.md) · [Foundry demos](tools/foundry-demos/README.md) | Personal-purpose dictation, selected-text readback, and screenshot OCR/readback; separate runnable Azure Speech/Vision evaluation services are available | Windows, Python, PowerShell | Personal apps plus local evaluation demos; no enterprise deployment |
| [Sonos Music Drop](projects/sonos-music-drop/README.md) | Local application concept with a deterministic browser simulation using sample data; it does not control Sonos or play audio | Python concept, HTML, CSS, JavaScript | Simulation only; the README gives the repository ZIP instructions and browser entry point |
| [Concertify](projects/concertify/) | Web app that builds concert playlists from live setlists; migration from prototype to a 5-layer architecture in progress (17 of 80 routes moved) | Python, Flask, SQLite, Server-Sent Events, Spotify / Ticketmaster / Eventim APIs | Working prototype |
| [ExamTrainer](projects/examtrainer/) | Standalone local certification trainer for AI-103 (extensible to AI-200 / AI-300) with learn mode, timed simulation, 8 question formats, a local API for AI agents, and zero external npm dependencies | JavaScript (ES modules), HTML/CSS, Node.js (`node:test`) | In daily use |
| [RAG knowledge base](projects/rag-knowledge-base/) | Semantic knowledge base with hybrid search (vector + full-text reciprocal rank fusion) | Python, FastAPI, PostgreSQL + pgvector, Mistral / Gemini | Working prototype |
| [Document automation](projects/document-automation/) | Data-driven CV generator: JSON → validated, escaped HTML → A4 PDF, plus PDF merging | Node.js, Puppeteer, pdf-lib, node:test | Stable local tool |
| [University foundations: mail-order company in C](projects/university-foundations/mail-order-c/) | My 2020 university lab code, unchanged — plus a 2026 review with compiler warnings and characterization tests | C (structs, pointers, linked lists, binary files), clang | Archive + review |
| [Agent setup](agent-setup/) | The skills, sub-agents and git hook behind the method | Markdown skills, Bash, Node.js | In daily use |

### Other experiments

| Project | What it is | Dependency / status |
|---|---|---|
| [Elevator digital twin](projects/elevator-digital-twin/) | Browser HMI experiment for TwinCAT logic | Requires the Node ADS bridge, WebSocket connection, and external browser assets; optional and network-dependent |
| [Squirrel game](projects/squirrel-game/) | Small canvas game from a rapid-prototyping exercise | Optional experiment |

```mermaid
graph LR
    subgraph OT["Where I come from"]
        U["University foundations (C)"]
        E["Elevator digital twin"]
    end
    subgraph Products["Own products"]
        C["Concertify"]
        ET["ExamTrainer"]
        R["RAG knowledge base"]
        D["Document automation"]
        S["Squirrel game"]
    end
    subgraph Daily["Tools I use every day"]
        T["typeFREE"]
        L["readFREE"]
        P["Personal AI agent"]
        SR["ShotReader"]
    end
    subgraph System["Agents as one system"]
        M["OrbitDesk · control room"]
        X["Cross-model review"]
        A["Agent setup"]
    end
    OT --> Products --> Daily --> System
```

---

## Multi-Agent Ecosystem & Control Room (*Leitwarte*)

Coming from industrial automation, I treat multi-agent software engineering like a **control room (*Leitwarte*)**:
multiple specialized harnesses and frontier/cloud models operate under one tool-agnostic rule set ([`AGENTS.md`](agent-setup/AGENTS.md)),
with verification through **[Cross-model review](projects/cross-model-review/)** and automated gates. **[OrbitDesk](projects/orbitdesk/)** is the screen in front of it: one task flies from issue to merge while I watch the agents, the checks and the quota. It is a personal tool on one PC, not a hosted team service; the [enterprise rollout guide](docs/enterprise-rollout.md) lists what a company would still need.

![OrbitDesk: one invented task goes from issue card to agent work, checks and merge](projects/orbitdesk/docs/demo.gif)

*One task from issue to merge, recorded with invented data. [How the workflow works](projects/orbitdesk/README.md#the-workflow-behind-it).*

- **Agent harnesses:** **Claude Code** · **OpenAI Codex** (ChatGPT CLI & Desktop) · **Google Antigravity** · **Hermes** (sensitive agent-workflow content stays on the explicitly approved Foundry route)
- **Model & provider layer:** Frontier models across families (**Claude Opus/Sonnet**, **OpenAI GPT-6 Sol/Luna/Astra**, **Google Gemini**). **OpenRouter** is used by the personal-purpose speech tools with the user's credentials and by a separate sanitized technical-review route; these are distinct data flows, and OpenRouter carries no blanket privacy guarantee. Sensitive personal agent-workflow content stays with Hermes through an explicitly approved Foundry route. Azure / Foundry is an enterprise evaluation direction; its public source export remains subject to separate privacy review.

```mermaid
flowchart TB
    subgraph Companion["Control room · OrbitDesk"]
        OD["Issues, worktrees, pull requests, checks<br/>Quota, role profiles and handovers"]
    end
    RULES["AGENTS.md + Skills<br/>Tool-agnostic governance"]
    subgraph Harnesses["Agent Harnesses & Model Families"]
        PLAN["Planner (Thinker)<br/>Claude Code · Antigravity · Codex<br/>Frontier models"]
        WORK["Worker (Builder)<br/>Codex · Claude Sonnet · Hermes via approved Foundry route<br/>OpenRouter: sanitized technical review only"]
        REV["Cross-Model Reviewer<br/>pruefkreis.py · Different model family<br/>Codex read-only sandbox · Hermes -t file,todo"]
        PRIV["Data handling boundary<br/>Sensitive personal agent content: Hermes via explicitly approved Foundry route<br/>Personal-tool OpenRouter routes are separate; no blanket privacy guarantee"]
    end
    subgraph Gates["Deterministic Verification Gates"]
        HOOK["Git pre-commit hook<br/>Project test suites + identity check"]
        CI["GitHub Actions CI<br/>Gitleaks → Ruff → 8× pytest → Node → Clang C"]
    end
    OD -.->|Operator sees state and quota| PLAN
    RULES --> PLAN
    PLAN -->|Technical task| WORK
    WORK -->|Diff + check command = 0| REV
    REV -->|URTEIL: FREI / EINWAND| PLAN
    PLAN -.->|Sensitive scope only| PRIV
    WORK --> HOOK --> CI
```

---

## Quality at a glance

Every push to `main`, pull request, and manual workflow dispatch runs [CI](.github/workflows/ci.yml): a secret scan (Gitleaks; new commits on a push or pull request, the full history on manual dispatch), a lint gate (ruff bug-class rules: syntax errors, undefined names; wider rules [folder by folder](docs/verification.md); `ruff format --check` on `.github/scripts` and `projects/cross-model-review`; `mypy` type checking on `.github/scripts/ci_pinned_actions.py`, `.github/scripts/ci_test_report.py`, `.github/scripts/ci_release_readiness.py`, `.github/scripts/ci_aggregate_check.py`, `.github/scripts/ci_dependabot_coverage.py`, `.github/scripts/ci_coverage_floor.py`, and `projects/concertify/domain`, while the other Python modules are not format- or type-checked yet; plus the [`ci_release_readiness.py`](.github/scripts/ci_release_readiness.py) baseline check), the test suites below, a syntax check of every JavaScript file, ESLint and the Node test runner for document automation, and the C characterization tests.

Each pytest job also writes a job summary (every test with its result, skipped tests with their reason, line coverage per module), keeps the JUnit and coverage reports for 14 days, and fails when line coverage drops below the floor recorded for the suite; [how to read a run](docs/verification.md#test-report-and-coverage-per-suite).

| Project | Automated tests | Runs in CI | Known gap |
|---|---|---|---|
| OrbitDesk | 4,481 pytest tests (4,475 passed, 6 skipped on CI) | yes (Windows) | desktop windows, other vendors' agents and speech use stand-ins; the 3D page is checked by hand and in the recorded demo |
| typeFREE | 659 pytest tests (658 passed, 1 skipped on CI) | yes (Windows) | hotkeys and audio are mocked; real devices are tested by hand |
| readFREE | 88 pytest tests | yes (Windows) | clipboard, hotkey API, player and speech client are fakes; a manual smoke test covers real windows and audio, the real key press and voice are tested by hand |
| ShotReader | PowerShell self-test (`-Test`): speed rules, clipboard-format rule, image fingerprint, decision rules, 30-image memory, local OCR and speech | yes (Windows) | the OpenRouter speech call and the window are checked by hand |
| Foundry demos (Azure speech servers) | 87 pytest tests; every network call except loopback is blocked | yes (Linux) | Azure, Entra and LLM calls are stand-ins; real credentials, provisioning and live provider behaviour are not verified |
| Concertify | 369 passed, 2 skipped (pytest) + 15 passed (node:test UI) | yes (Linux) | external APIs are stubbed; `concertify.py` still holds 63 of 80 routes and 6 `global` statements |
| ExamTrainer | 136 passed (`node:test`, unit + acceptance) | yes (Linux) | local chat and read-aloud bridges are intentionally omitted from the showcase, so those buttons have no effect here |
| Personal AI agent | 60 pytest tests | yes (Linux) | this is an excerpt; the full private suite is larger and not published |
| Cross-model review | 99 pytest tests | yes (Linux) | CLI agents are replaced by stand-ins; real review runs are logged in protocols |
| RAG knowledge base | 13 pytest tests (chunking + query path with fakes) | yes (Linux) | ingestion (`ingest.py`) and the real database are not tested; `test_embeddings.py` is a manual check against the live API |
| Document automation | 11 node:test tests (CV data model, HTML rendering, PDF merge error paths) | yes (Linux) | the browser PDF print step (Puppeteer) is checked by hand; `npm audit` reported 0 vulnerabilities on 2026-11-23 (Puppeteer 25; a manual check, not a CI step) |
| University foundations (C, 2020) | 12 checks in C against the unchanged 2020 code | yes (Windows, clang) | two of the checks pin known bugs on purpose; see the review |
| Elevator digital twin | — | JS syntax only (ADS bridge) | PLC logic needs the TwinCAT runtime and is checked by hand there, not in CI |
| Squirrel game | — | no | single HTML file with inline script, not covered by the JS check |

The gaps are listed on purpose: a green badge should not claim more than the pipeline checks.

## How the work is done

Every project here was built with AI coding agents (**Claude Code**, **OpenAI Codex**, **Google Antigravity**, and **Hermes** via **OpenRouter** / **Microsoft Foundry**). The short version of the method — the long one is in [How I work](HOW-I-WORK.md):

- **Done means verified.** A step is finished when the project's check command exits with 0, not when it looks
  plausible. A sub-agent's success message is not evidence; the diff is.
- **Rules are wishes, guards are rules.** What an agent *may* do is enforced by permission settings and a
  pre-commit hook, not by a sentence in a prompt.
- **Different roles, different models.** One model plans, a model from a different family reviews, cheaper
  models build — OrbitDesk shows who works on what and how much quota is left. I watch the review protocols instead of carrying messages between agents.
- **State lives in files.** Plans, journals and handover files make it possible to stop, switch tools or switch
  agents in the middle of a task.
- **Code and docs in the same commit.** Documentation must not claim anything the code does not do.
- **The texts are made the same way.** Agents draft most of the documentation, a model of another family reviews it,
  and I decide what gets published.

## License

[MIT](LICENSE)
