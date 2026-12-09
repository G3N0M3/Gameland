---
name: git-workflow
description: >-
  Use this skill when committing, branching, syncing, or pushing Gameland
  changes to GitHub (git@github.com:G3N0M3/Gameland.git), ensuring tests pass
  and player save data or caches are never committed.
---

# Gameland Git Workflow

Follow this procedure for day-to-day Git operations in **Gameland**.

## Steps

1. **Run verification before staging**:
   ```bash
   pytest -v
   ./play_game --version
   ```
   Do not commit failing tests or broken TUI layouts.

2. **Check status and protect ignored/runtime files**:
   ```bash
   git status
   git diff --stat
   ```
   Confirm `data/profile.json`, `__pycache__/`, and `.pytest_cache/` are NOT staged
   (they must stay ignored in `.gitignore`). Never commit API keys, tokens, or
   personal save files.

3. **Verify repo identity and SSH remote**:
   ```bash
   git config user.name
   git remote -v
   ```
   Expected local config: `G3N0M3` and `origin` pointing to
   `git@github.com:G3N0M3/Gameland.git` (SSH authentication is configured).

4. **Stage and commit with Conventional Commits**:
   Use clear prefixes: `feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`.
   ```bash
   git add <files>
   git commit -m "<type>: <concise summary>"
   ```

5. **Sync and push safely**:
   ```bash
   git pull --rebase origin main
   git push origin main
   ```
   Never force-push `main`. Confirm `git status -s` is clean after pushing.
