# PPB — GitHub module rewrite guide

## Repository model

Use a **monorepo with a branch per module** now. Contracts, fixtures, consumer tests and dependency review can change atomically. Long-lived branches drift; keep PRs small and rebase often. Separate repos make sense only once release cadence or environment incompatibilities justify versioned packages and cross-repo contract CI. A source ZIP is a handoff, not a parallel source of truth. Do not commit private decks, persuasion docs, proprietary models or fonts without permission. None were published in this delivery.

Proposed structure after approval (do not mass-move files as the first PR):

```text
contracts/                       # schemas, compatibility policy, versioned fixtures
modules/<module_id>/
  pyproject.toml                 # its direct requirements, entry point, extras
  module.toml                    # port and profile declarations
  src/ppb_<module_id>/
    api.py                       # stable Python surface
    cli.py                       # JSON command/response adapter
    ui.py                        # port adapter for operator tasks
    _internal/                   # private implementation/storage migrations
  tests/{unit,contract}/
  fixtures/
  docs/{HELP,INSTALL,CHANGELOG}.md
integration/                     # focused edges and release scenarios
locks/                           # per Python/platform/provider-set lock profiles
.github/workflows/
```

## Step by step (run locally)

```bash
git clone <APPROVED_GIT_URL> ppb
cd ppb
git switch main
git pull --ff-only
git tag ppb-pre-module-split       # one-time local tag; choose a unique name
python -m venv .venv
# Bash: source .venv/bin/activate; PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e '.[test,media,research]'
python -m pytest -ra             # establish baseline before replacement

git switch -c rewrite/strategy-v1
# 1. Snapshot request/response fixtures and failure semantics, as reviewed by consumers.
# 2. Replace only the provider behind the existing entry point and keep old import shims.
python -m pytest -q tests/test_v07_contracts.py tests/test_v08_modular.py
python -m pip check

git add ppb/authoring/strategy.py tests
# Add contract fixtures/docs if changed; review the exact staged paths.
git diff --cached --stat
git commit -m 'Replace strategy provider behind strategy.v1'
git fetch origin
git rebase origin/main
git push -u origin rewrite/strategy-v1
```

On GitHub, open the PR with module owner and affected consumer reviewers. Record baseline, contract fields/semantics changed (or none), tested limits, dependency/lock diff, migration, rollback, and applicable platform checks. Protect `main` with required review and checks. For internal edits require module unit + contract suite; for schemas, versions, external media profiles, storage, shared dependencies or transport require downstream targeted integration and review; for a release run full build workflows, app startup, Linux/Windows targets, and Windows/Mac desktop PowerPoint acceptance where claimed. Run speech-model tests in an explicitly prepared environment, never claim skipped coverage. Test actual artifacts, not just mock successes. Pilot workflow should build PPTX/PDF/video separately with a known source, check outputs, then exercise narration and cues in desktop PowerPoint. Publish a tag/release only after rights review and human approval; record lockfiles, fixture run, supported platforms, hashes and assets metadata. No repository URL or branch migration was applied here.

Rollback before merge: abandon or revert branch commits. After merge: `git revert <SQUASH_COMMIT>` on a rollback branch, run the affected tests, submit a rollback PR; do not force-push protected branches. Deployment rollback selects the previous locked environment after stopping workers, validating data migrations, and verifying artifacts. For a DB schema upgrade, restore only from a compatible backup with explicit acknowledgment of lost subsequent writes, or forward-fix.

## Recommended order and first replacement

1. Stabilize core contract fixtures, diagnostic vocabulary and adapters; do not rename the rest at once.
2. **First rewrite branch: Strategy.** It is small, deterministic, has no media runtime, and is already a supervised port. Keep `strategy.v1` schema, decision and success preservation, allowed roles and review gate. Swap only the adapter’s provider body, run the strategy fixture corpus and `strategy → review → template` flow, deploy against the unchanged workflow. Simulate provider absence, supply the same contract through a recovery ticket, and confirm downstream uses the approved brief unchanged. Rollback reselects the old provider, not a data rewrite.
3. Research, then Template/Content Mix (retain the `template_choice` forwarding alias).
4. Authoring and Project separately, with storage migration before provider isolation.
5. Narration, PPTX and PDF, then Video; their contract checks should move from examples to artifact-profile fixtures.
6. Extract shared host adapters and complete workflow ports only when their consumer contracts exist.

**Owner approvals:** (a) smaller core plus orchestration; (b) monorepo and strategy-first plan; (c) contract ID/version and profile compatibility rules; (d) independent distribution and dependency isolation policy; (e) update trust roots, backup/retention, Windows/Mac acceptance, and which files can be public. The delivered recovery patch does not imply approval to implement the rest.
