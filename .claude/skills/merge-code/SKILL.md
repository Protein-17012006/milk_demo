---
name: merge-code
description: Use when a branch of this repo is finished and the person asks to merge it into main ("merge", "merge vào main", "gộp nhánh"). Tests, looks for secrets, merges locally, cleans up. Never pushes.
---

# Merge a finished branch into local main

A step that fails ends the merge: say which one and why, and do not go around it.

1. **The branch.** In its worktree, `git status -s` is empty. Read `git log --oneline main..HEAD` and
   `git diff --stat main...HEAD`: a file nobody asked to change is a question for the person.
2. **Main moved?** If `git log --oneline HEAD..main` prints anything, merge `main` into the branch first and test that.
3. **Tests**, with the commands of `AGENTS.md`:
   - all of pytest, `ruff check .` and `ruff format --check .`;
   - `npm test` and `npm run build` in `frontend/` when the branch changes it;
   - `cfn-lint` when it changes `infra/*.yaml`.
4. **Secrets.** This repo is public, a push cannot be taken back, and it carries every commit: a line that a later commit
   took out is still there. Look at what each commit adds, not at the difference with main:

   ```bash
   git log -p --cc --format=%B main..HEAD | grep -vE '^[- ]' | grep -iE '([0-9]{1,3}\.){3}[0-9]{1,3}|arn:aws:|\b[0-9]{12}\b|\b(AKIA|ASIA)[0-9A-Z]{16}|PRIVATE KEY|gh[pousr]_[A-Za-z0-9]{20}|github_pat_|password *=|\.ts\.net|amazonaws\.com|amplifyapp\.com|cloudfront\.net|s3://|bucket[a-z_]*["'\'']? *[:=] *["'\'']?[a-z0-9.-]{8}'
   git log --name-only --format= main..HEAD | sort -u | grep -iE '\.(env|pem|key|pt|onnx|mp4|jpe?g|png)$'
   ```

   Read each line found: a loopback address, a version or a made-up value in a test is fine. A real address, account id,
   bucket name, key, store image or model weight is not: take it out of the branch's commits, not only out of its last one.
5. **Documents.** A new module, flow or release step is in `AGENTS.md`, `docs/architecture.md` or `docs/runbook.md`; a new
   spec has its line in `docs/specs.md`; the branch's plan is deleted.
6. **Merge.** In the main clone, with `main` checked out and clean: `git merge --ff-only <branch>`, or
   `git merge --no-ff <branch>` when main has commits of its own. After a `--no-ff` merge, run pytest again.
7. **Clean up.** `git worktree remove <path>`, then `git branch -d <branch>`. If git refuses, stop and say what it says;
   never use `--force` or `-D` without asking.
8. **Stop here.** Do not push. Say what was merged, the test numbers, and how many commits `main` is ahead of GitHub
   (`git rev-list --count origin/main..main`), and ask whether to push. Never `git push --tags`.

Merging does not release anything. A release is its own step with its own OK: `docs/runbook.md`.
