# GitHub Streak Guard

An [Antigravity](https://antigravity.google) agent skill (and standalone CLI helper) that checks whether you've made a GitHub contribution today, tracks your current streak and year-to-date progress, and—if today's square is still empty—suggests 2–3 quick 5-minute tasks and helps you ship one.

## What It Does

1. **Checks today's contribution status** via the GitHub GraphQL API (`gh api graphql`).
2. **Reports your streak & YTD stats** (`safe`, `at_risk`, or `inactive`, plus active days out of days elapsed this year).
3. **Suggests concrete 5-minute tasks** tailored to your recently active repositories (small `TODO`s, doc improvements, unit tests, TIL notes, or quick coding katas)—no fake or empty commits.
4. **Helps ship & verify** that your commit targets the default branch with a verified GitHub email, then re-checks that today's square is green.

## Requirements

- [GitHub CLI (`gh`)](https://cli.github.com/) authenticated (`gh auth status`)
- Python 3.8+ (uses only the Python standard library)

## Installation

### As an Antigravity Workspace Skill

Clone directly into your project's `.agents/skills/` directory:

```bash
mkdir -p .agents/skills
git clone https://github.com/abdullahhasif/github-streak-guard.git .agents/skills/github-streak-guard
```

### As a Global Antigravity Skill

Clone into your global Antigravity skills directory:

```bash
mkdir -p ~/.gemini/config/skills
git clone https://github.com/abdullahhasif/github-streak-guard.git ~/.gemini/config/skills/github-streak-guard
```

Then ask Antigravity:
> *"Check my GitHub streak"* or *"Run github-streak-guard"*

Pair it with `/schedule` in Antigravity (e.g., daily at 9 PM) to get an automatic evening check before midnight.

## Standalone CLI Usage

You can also run the helper script directly:

```bash
# Basic check (auto-detects your system local timezone)
python3 scripts/check_streak.py --include-repos

# Override timezone explicitly (useful in UTC cloud/CI environments)
python3 scripts/check_streak.py --tz <IANA_TIMEZONE> --include-repos

# Or pass a specific date override
python3 scripts/check_streak.py --today 2027-01-01 --include-repos

# JSON output for scripts or automations
python3 scripts/check_streak.py --json

# Check any GitHub username
python3 scripts/check_streak.py --user octocat
```

## Repository Structure

```text
github-streak-guard/
├── SKILL.md                 # Antigravity skill definition and workflow
├── scripts/
│   └── check_streak.py      # Zero-dependency Python streak checker (via gh CLI)
├── README.md
└── LICENSE
```

## License

MIT
