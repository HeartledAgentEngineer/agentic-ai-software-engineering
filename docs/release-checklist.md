# Release checklist and promotion workflow

This checklist defines how a showcase milestone becomes a SemVer release in this public repository (`agentic-ai-software-engineering`). It adds a repeatable verification baseline without creating a tag or publishing a release automatically.

## Promotion and release flow

```text
Lab (main, public)
  -> sanitized privacy export & verification
  -> feature branch & pull request in this repository
  -> green GitHub Actions CI (16/16 jobs on exact commit)
  -> independent cross-model review (different model family, URTEIL: FREI)
  -> SemVer tag vX.Y.Z & GitHub draft release (keeping prior release downloadable)
  -> explicit owner approval before publishing or visibility changes
```

## Five-point release gate (`#110`)

| Gate | How it is verified | Scope / owner |
|---|---|---|
| 1. Required docs & workflow files present | Automated in CI and locally via `python .github/scripts/ci_release_readiness.py --repo-root .` | `README.md`, `SECURITY.md`, `CHANGELOG.md`, `docs/verification.md`, `docs/enterprise-rollout.md`, `docs/release-checklist.md`, `.github/workflows/ci.yml` |
| 2. Hygiene scan (secrets/paths/markers) | Automated (`gitleaks` in CI + `ci_release_readiness.py` scan for conflict markers and non-placeholder `C:\Users\<user>` paths) | Script checks tracked text files; CI additionally runs `gitleaks`: new commits on a push or pull request, the full history on manual dispatch. Before a release, start the `CI` workflow by hand on `main` |
| 3. SemVer & changelog verification | Automated on release prep via `python .github/scripts/ci_release_readiness.py --repo-root . --version vX.Y.Z` | Validates strict `vX.Y.Z` format and a populated `## [vX.Y.Z] - YYYY-MM-DD` section in `CHANGELOG.md` |
| 4. Full CI & cross-model review | External / mandatory on exact commit | All 16 GitHub Actions jobs green + cross-model review `URTEIL: FREI` from another model family. The full commit ID identifies the reviewed files, because Git derives it from the content of every file |
| 5. Rollback path & explicit owner approval | Human sign-off (never automated) | Prior release remains available for rollback; Sebastian explicitly approves publication |

## Current release status

The first SemVer release is **v1.0.0** (2026-12-28). It is tagged and published by hand after the gates above; nothing triggers a release automatically. The next release keeps v1.0.0 downloadable as the way back. Do not create release tags or publish releases without explicit owner approval.
