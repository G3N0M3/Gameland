---
name: release-version
description: >-
  Use this skill when bumping Gameland's semantic version, updating
  CHANGELOG.md and VERSION, creating a vX.Y.Z git tag, or publishing a new
  release to GitHub.
---

# Release & Version Bump Workflow

Use **Gameland**'s single-source versioning tooling (`VERSION`, `bump_version`,
`gameland/core/versioning.py`) when cutting a new release.

## Steps

1. **Ensure a clean working tree and green test suite**:
   ```bash
   git status --short
   pytest -v
   ```
   Finish or commit pending feature changes before bumping the release version.

2. **Choose the Semantic Version bump**:
   - `patch` (`X.Y.Z+1`): Bug fixes, UI text fixes, test additions.
   - `minor` (`X.Y+1.0`): New games, bank/economy features, backwards-compatible UX enhancements.
   - `major` (`X+1.0.0`): Breaking `profile.json` schema or core architecture changes.

3. **Preview the bump with `--dry-run`**:
   ```bash
   ./bump_version <patch|minor|major> --dry-run
   ```

4. **Bump, update `CHANGELOG.md`, commit, and tag**:
   ```bash
   ./bump_version <patch|minor|major> -m "<release summary>" --tag
   ```
   This updates `VERSION`, `pyproject.toml`, `README.md`, and `CHANGELOG.md`,
   commits them (`chore(release): bump version to vX.Y.Z`), and creates an
   annotated tag `vX.Y.Z`. (Optionally expand `CHANGELOG.md` bullets before
   tagging if the release includes multiple items.)

5. **Verify runtime version & tests, then push with tags**:
   ```bash
   ./play_game --version
   pytest -v
   git push origin main --follow-tags
   ```
