# Changelog

All notable changes to the public showcase repository (`agentic-ai-software-engineering`) are tracked here in Keep a Changelog + Semantic Versioning (`vX.Y.Z`) format.

Published states are listed under [Releases](https://github.com/HeartledAgentEngineer/agentic-ai-software-engineering/releases).

## [Unreleased]

- Wider `ruff` rules for the CI scripts, cross-model-review, readFREE, ShotReader and agent-setup (#49).
- Pinned Playwright for the Sonos browser check in `package.json` with a lockfile, watched by Dependabot, instead of an ad hoc install in CI (#49).
- Corrected texts that claimed too much or were out of date: the frontend of the personal AI agent cannot be started from this excerpt, OrbitView was a plan, and `SECURITY.md` no longer speaks of a private preview (#51).
- Added how the documentation itself is written (#51) and what ties a review to the exact files (#24).
- Fixed a dead link in the OrbitDesk changelog; it now points to the page in the Lab.
- OrbitDesk 0.11.52: working through a task queue per project (off by default), Orbi keeps stopped chats going within fixed limits, chats and goals continue after a usage limit, spoken messages, all projects and chats searchable. New recording and a section on how far the automation goes.
- Corrected the rollout guide: the Lab's release build has run for OrbitDesk (36 draft releases, none published).

## [v1.0.0] - 2026-12-28

First numbered state of the showcase. The entries below collect everything since the changelog was introduced.

- Set the release status in `docs/release-checklist.md` and `docs/enterprise-rollout.md`; project code is unchanged by the release (#94).
- Corrected the description of the secret scan: push and pull request runs scan only their new commits, the full history is scanned on manual dispatch (#94).

- Synced `projects/orbitdesk` from the 0.5.1 snapshot to version 0.11.22 of the Lab (package `orbitdesk`, `master_schalter` stays as a forwarding name): control room page, Orbi assistant, landing order, MCP server. New English README with the issue-to-merge workflow, `scripts/demo_server.py` (invented data, read only) and a recorded demo that replaces the 0.7.12 recording. Fixed a crash when Orbi was asked about a single project. The coverage floor of the suite went from 88 % to 85 %, because the much larger code base is less densely tested (86.80 %).
- `projects/examtrainer`: recorded demo and an overview of the AI features, including which ones need the Lab.
- `scripts/demos/record-browser-demos.cjs` records both new demos.

- Added `projects/examtrainer` (standalone zero-dependency local certification trainer for AI-103 / AI-200 / AI-300, version 1.8.2, without local chat and read-aloud bridges; 136 `node:test` tests, curated English README, dedicated `ExamTrainer · node:test` CI job bringing CI to 16 jobs, and Dependabot entry).

- Synced `projects/concertify` to the current Lab `main` state (`concertify.py` replaces `app.py`, `routes/snapshots.py`, `services/blacklist_service.py`, `services/concert_ingest_service.py`, `external/eventim_api_client.py`, `external/song_title_filter.py`, `domain/show_elements.py`, cover search/upload, 369 pytest + 15 Node UI tests; added Concertify UI Node tests to CI; updated README and `docs/verification.md` test counts including `personal-ai-agent` 60 tests).

- Linked the public development repository [Agentic AI Engineering Lab](https://github.com/HeartledAgentEngineer/agentic-ai-engineering-lab) from the README and replaced the former private "Playground" as the source in `agent-setup/` and `docs/` (promotion flow, release checklist, rollout table); the phone agent no longer pushes to `main` (own commits go to a `handy/<date>` branch for a pull request), so the open-work item about its direct pushes is removed; the release checklist now counts 15 CI jobs.
- `projects/personal-ai-agent`: both READMEs now describe the backend honestly as an excerpt instead of "included in full" / "complete architectural core" (23 importable modules, 6 present but not importable, at least 40 referenced modules omitted, `app.main` does not start on its own); new boundary test `tests/test_auszug_grenze.py` guards this (60 offline tests instead of 57).
- Updated transitive dependencies `cross-spawn` (`7.0.6` → `7.1.2`) and `ws` (`8.22.2` → `8.23.2`) in `projects/document-automation/package-lock.json` to resolve both `npm audit` advisories (`0` remaining vulnerabilities; `package.json` unchanged).
- Branch protection for `main` now requires a pull request to be up to date with `main` before it merges (`strict`), so CI always tests the exact combination that lands; `SECURITY.md` no longer lists this as a known limit.
- Marked the PasswordBox value `'erfunden'` in `tools/readfree/rauchtest_live.py` as a non-secret UI fixture with a comment above the script text, after a scanner report; the script text itself is unchanged (#67).
- Added a coverage floor per pytest suite (`ci_coverage_floor.py`, step `Coverage floor`): the job fails when line coverage, computed like the job summary with test code excluded, drops below the suite's `coverage_floor` in `ci.yml` (today's value rounded down minus one point, raised by hand) (#49).
- Added ESLint to `projects/document-automation` (same flat config and pinned versions as the workshop copy): `npm run lint` and `npm run check`, and an ESLint step in the CI job before the tests (#49).
- Pinned all 13 GitHub Actions uses in `.github/workflows/ci.yml` to full commit SHAs with an AST guard (`ci_pinned_actions.py`) and Dependabot config.
- Added scoped formatting (`ruff format --check` for `.github/scripts` and `projects/cross-model-review`) and `mypy` type checking (`.github/scripts` and `projects/concertify/domain`).
- Added the release readiness checklist (`docs/release-checklist.md`), this changelog structure, and the baseline validator (`.github/scripts/ci_release_readiness.py`).
- Added the aggregate check `ci ok` (green only when every CI job succeeded) as the one check to require for `main`, with a lint guard (`ci_aggregate_check.py`) that fails when a job is missing from it (#48).
- Enabled branch protection for `main`: pull request required (no approval count), required check `ci ok`, for admins too, no force pushes or deletion (#48).
- Dependabot now also watches `tools/readfree` and `tools/foundry-demos` (which also covers `shared_core` one folder down); a lint guard (`ci_dependabot_coverage.py`) fails when a pip or npm manifest directory is missing from `dependabot.yml` (#49).
- Fixed duplicate Dependabot pull requests: `tools/foundry-demos/shared_core` was listed next to `tools/foundry-demos`, whose pip update already reads requirement files one folder down. The coverage guard now counts such folders as covered by the parent and fails on the double listing (#49).
- Docs consistency pass from the text review (#51): foundry-demos row in the quality table, test totals explained in `docs/verification.md`, 15 agent tools in the backend README, setlist.fm key in the Concertify `.env` list, run/check notes for the agent frontend and `agent-setup`, back-links (the showcase validator test now copies the overview README its Sonos link points to), and `agent-setup` now describes `sync-portfolio.ps1` as a reporting check that copies nothing.
