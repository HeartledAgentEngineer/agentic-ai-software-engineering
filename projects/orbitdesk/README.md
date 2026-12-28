# OrbitDesk

A local control room for software work with several AI coding agents. It shows on one screen which agent works on which
task, what the GitHub checks say, which branch may be merged next, and how much quota Claude Code, Codex and Antigravity
have left. I use it every day to run my own projects.

![OrbitDesk: the task "Weather v2.1: Rain alert" starts as a card, flies as a shuttle while an agent works, waits for its checks and lands after the merge](docs/demo.gif)

**What you see:** one task from plan to merge, with invented projects. The card *#12 Weather v2.1: Rain alert* waits on
the left. When work starts, a shuttle takes off. It moves on when the pull request is open and its checks run. Once they
are green it flies into the hangar and waits there; after the merge it has landed and the task appears on the right. The recording uses the real page and
the real board logic on a temporary Git repository; issues, pull requests, agent activity and quota are made up
([`scripts/demo_server.py`](scripts/demo_server.py)). The interface is in German, the language I work in.

**Stack:** Python 3.12 · standard-library HTTP server · SQLite · plain JavaScript + [three.js](https://threejs.org) · tkinter / pystray · pytest

## The workflow behind it

Every change takes the same way, no matter which agent does the work:

```mermaid
flowchart LR
    I["Issue<br/>one checkable change"] --> W["Worktree + branch<br/>one per project"]
    W --> A["Agent works<br/>Claude Code · Codex<br/>Antigravity · Hermes"]
    A --> P["Pull request<br/>checks on GitHub"]
    P -->|red| A
    P -->|green| R["Review by another<br/>model family<br/>(depends on risk)"]
    R --> L["Landing order<br/>one at a time"]
    L --> M["Merged into main"]
```

| Step | On screen | What OrbitDesk does |
|---|---|---|
| Issue | Card on the left, grouped by project | Shows title, short summary and order. *Starten* prepares the job and waits for my yes. With automation switched on for a project, the next task starts by itself after a merge |
| Agent works | Shuttle in flight, coloured by agent | Reads Git and local session data: branch, unsaved files, unpushed commits, current activity |
| Pull request | Shuttle in the second zone | Shows running, green or red checks, conflicts and a missing `main` |
| Ready to land | Shuttle in the hangar, with its place in the landing order | Can wake the project's agent chat once per state: checks green, checks red, or `main` missing |
| Merged | Card on the right | Shows what arrived. OrbitDesk itself never merges; the project's agent chat does, under the repository's rules |

The rules live outside the app, in [`AGENTS.md`](../../agent-setup/AGENTS.md) and in branch protection. OrbitDesk makes them
visible, it does not replace them.

## What it can do

- **Board.** Issues, worktrees, branches, pull requests and merges of one repository in one 3D view, served to the browser from this PC.
- **Quota.** Measured usage windows and reset times for Claude Code, Codex and Antigravity, plus estimated Hermes API cost. Stale or missing readings are shown as such.
- **Orbi, the assistant.** Answers questions such as "Who may land?" or "How far is project X?" directly from the board data, without a model. Other questions go to a language model. What I ask Orbi to change is first shown as a plan and runs only after "yes". Orbi also takes spoken messages, summarises what happened in all chats today and searches past chats on the PC.
- **Handover between agents.** Per-topic profiles, ownership markers and a handover with acknowledgement. Automatic switching at a quota limit exists and is **off by default**.
- **Working through a queue.** Automation is switched on per project and is **off by default**. See the next section.
- **Access from other tools.** An MCP server (Model Context Protocol) offers status, board and goals to agents, and a touch page works on a tablet in my private network.

## How far the automation goes

With automation on for a project, OrbitDesk keeps the work moving between my visits:

- After a merge it hands the next task of that project to the project's agent chat.
- If a chat stops in the middle of a task, Orbi reads its last message after a minute, answers a simple question in my place or
  nudges it on. Question and answer are shown at the project. After two nudges without visible progress it stops.
- If a job is waiting for a Claude chat whose process has ended, OrbitDesk resumes that chat under the same ID, at most once per job. A Codex goal that stopped at a usage limit continues once Codex is free again.

**What stays with me:** deleting, money, credentials, publishing, sending, personal data, industrial controllers and rule changes.
A fixed word list checks for these first, then the model; in doubt the question comes to me. Such a filter can miss a case,
so it does not replace the branch protection and the approval prompts of the agents. An answer from Orbi grants no permissions.

## Try it without any account

Requires Git and Python 3.12 or newer, developed and tested on Windows. From this directory:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[leiste,dev]"
.\.venv\Scripts\python.exe scripts\demo_server.py
```

Open the printed address and paste the printed token. The demo reads no chat, sign-in or quota of your PC, calls no
network service and refuses every change to the board. `GET /demo/next` with the same token moves the example task one step on.

To use it for real, run `.\.venv\Scripts\orbitdesk-gui.exe` for the control room or `.\.venv\Scripts\orbitdesk-leiste-gui.exe` for the tray icon.
That needs the signed-in GitHub command line (`gh`) and the agents you use. `masterwechsel status` prints the state as text.

## Data and safety

- The web server listens on `127.0.0.1` by default. It accepts a single private or VPN address, never a public one or `0.0.0.0`. Every data request needs a bearer token. The host is checked on every request, the origin on every write.
- State is stored per user in `%USERPROFILE%\.master-schalter` (the name of the first version).
- It is **not an offline app**: it calls GitHub, the providers' usage endpoints and, for Orbi's free questions and speech, a language model provider with your own sign-in or key.
- For topics marked as sensitive, the board shows at most technical facts such as branch, commits, issue and pull request. Chat titles and chat texts stay locked and are not sent to Orbi's models.
- When Orbi reads a chat, the text goes only to the program the chat came from.

## Limits

- Built for one person on one Windows PC. No team accounts, single sign-on, central monitoring or cost allocation.
- It follows my conventions: branch names end with the issue number, one standing worktree per project, German labels.
- Starting and waking agents depends on the desktop apps and command lines of other vendors and can break when they change. Tests replace them with stand-ins.
- This folder is a curated copy of version 0.11.52 from the [Lab](https://github.com/HeartledAgentEngineer/agentic-ai-engineering-lab). Code comments, changelog and tests are in German; `Robin` stands in for my name.

## Verification

```powershell
.\.venv\Scripts\python.exe -m pip install httpx
.\.venv\Scripts\python.exe -m pytest -q
```

The same suite runs on Windows in the [public CI](../../.github/workflows/ci.yml); see [how to read a run](../../docs/verification.md).
For what a company-wide setup would still need, see the [enterprise rollout guide](../../docs/enterprise-rollout.md).

← [Back to overview](../../README.md)
