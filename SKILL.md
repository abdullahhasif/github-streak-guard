---
name: github-streak-guard
description: >-
  Checks whether the user has made a GitHub contribution today, reports their
  current contribution streak and year-to-date progress, and—if today's square
  is still empty—suggests 2–3 quick 5-minute tasks and helps ship one. Use when
  the user asks to check their GitHub streak, keep their GitHub graph green,
  run a daily streak guard, or find a quick contribution to make today.
---

# GitHub Streak Guard

Protect the user's daily GitHub contribution streak by checking today's activity
and—when today's square is still empty—helping them ship a real, meaningful
5-minute contribution.

## Prerequisites

- Requires the GitHub plugin (`gh` CLI authenticated). If GitHub is not
  connected or `gh` reports an auth error, ask the user to connect GitHub before
  proceeding.

## Workflow

### 1. Check Today's Contributions and Streak

Run the bundled helper script [`scripts/check_streak.py`](./scripts/check_streak.py).
By default it uses the local system timezone; if the user is in a different
timezone than the environment (e.g., a UTC cloud VM), pass their IANA timezone
via `--tz <USER_IANA_TIMEZONE>`:

```bash
python3 scripts/check_streak.py --include-repos --json
# Or override timezone when running in a UTC cloud environment:
python3 scripts/check_streak.py --tz <USER_IANA_TIMEZONE> --include-repos --json
```

(Resolve the script path relative to this skill's directory.)

### 2. Report Status Clearly

Summarize the result concisely:
- **Today's status**: Green (`safe`) vs. Empty (`at_risk` or `inactive`)
- **Today's count**: number of contributions today
- **Current streak**: consecutive days (note if it's at risk of resetting at midnight)
- **Year-to-date progress**: active days out of days elapsed so far this year

If `status == "safe"`, congratulate the user briefly and stop—unless they ask
for another task.

### 3. If Today's Square Is Empty, Suggest 2–3 Quick 5-Minute Tasks

Tailor suggestions to the user's `recent_repos` (when available) and keep each
option concrete and doable in ~5 minutes:

1. **Repo micro-win**: Pick one of their recent repos and offer to fix a small
   `TODO`, tighten a docstring/README section, add a unit test, or review an
   open PR/issue.
2. **Today I Learned (TIL) note**: Offer to draft and commit a short dated
   Markdown note summarizing one thing they learned or solved today.
3. **5-minute coding kata**: Offer a bite-sized algorithm, utility, or
   refactoring exercise with a quick test in their preferred language.

Never suggest empty commits, fake timestamp backdating, or bot-spam commits.

### 4. Help Ship the Chosen Task

Once the user picks an option:
1. Implement or draft the change cleanly.
2. Verify before committing:
   - The commit targets the repository's **default branch** (or opens a PR/issue,
     which also counts immediately).
   - `git config user.email` matches an email verified on the user's GitHub
     account (warn the user if it looks like a placeholder or mismatch).
   - If the execution environment's timezone differs from the user's local
     timezone (e.g., a UTC cloud VM), prefix `git commit` with
     `TZ=<USER_IANA_TIMEZONE>` so the commit's author date carries the user's
     local offset and GitHub credits it to their local day.
3. Commit and push (after confirming with the user if pushing to a shared or
   production repository).
4. Re-run `check_streak.py` (with `--tz <USER_IANA_TIMEZONE>` if needed) to
   confirm today's square is now green.
