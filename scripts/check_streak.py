#!/usr/bin/env python3
"""Check GitHub contribution streak and today's activity via the gh CLI."""

import argparse
import datetime as dt
import json
import subprocess
import sys

GRAPHQL_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""


def run_gh(args):
    try:
        proc = subprocess.run(
            ["gh", *args],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return None, "gh CLI is not installed or not on PATH."
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip()
        return None, err or f"gh exited with code {proc.returncode}"
    return proc.stdout.strip(), None


def compute_streak(days_map, today):
    """Compute today's count, active/pending streak, and YTD stats."""
    today_str = today.isoformat()
    today_count = days_map.get(today_str, 0)

    if today_count > 0:
        status = "safe"
        streak = 0
        cursor = today
        while days_map.get(cursor.isoformat(), 0) > 0:
            streak += 1
            cursor -= dt.timedelta(days=1)
    else:
        streak = 0
        cursor = today - dt.timedelta(days=1)
        while days_map.get(cursor.isoformat(), 0) > 0:
            streak += 1
            cursor -= dt.timedelta(days=1)
        status = "at_risk" if streak > 0 else "inactive"

    year_prefix = f"{today.year}-"
    ytd_contributions = sum(
        c for d, c in days_map.items() if d.startswith(year_prefix) and d <= today_str
    )
    ytd_active_days = sum(
        1
        for d, c in days_map.items()
        if d.startswith(year_prefix) and d <= today_str and c > 0
    )
    day_of_year = (today - dt.date(today.year, 1, 1)).days + 1

    return {
        "today": today_str,
        "today_contributions": today_count,
        "status": status,
        "current_streak": streak,
        "ytd_contributions": ytd_contributions,
        "ytd_active_days": ytd_active_days,
        "day_of_year": day_of_year,
    }


def fetch_contributions(login, today):
    # Query 370 days ending tomorrow (UTC) so timezone offsets never clip today.
    from_dt = (today - dt.timedelta(days=370)).isoformat() + "T00:00:00Z"
    to_dt = (today + dt.timedelta(days=1)).isoformat() + "T23:59:59Z"

    out, err = run_gh(
        [
            "api",
            "graphql",
            "-f",
            f"query={GRAPHQL_QUERY}",
            "-f",
            f"login={login}",
            "-f",
            f"from={from_dt}",
            "-f",
            f"to={to_dt}",
        ]
    )
    if err:
        return None, err

    data = json.loads(out)
    user = (data.get("data") or {}).get("user")
    if not user:
        return None, f"GitHub user '{login}' not found."

    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    days_map = {}
    for week in weeks:
        for day in week["contributionDays"]:
            days_map[day["date"]] = day["contributionCount"]
    return days_map, None


def fetch_recent_repos(limit=10):
    out, err = run_gh(
        [
            "repo",
            "list",
            "--limit",
            str(limit),
            "--json",
            "nameWithOwner,description,pushedAt,isPrivate,defaultBranchRef",
        ]
    )
    if err:
        return []
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return []


def main():
    parser = argparse.ArgumentParser(description="Check GitHub contribution streak.")
    parser.add_argument("--user", help="GitHub username (defaults to authenticated gh user)")
    parser.add_argument(
        "--today",
        help="Local date in YYYY-MM-DD format (defaults to system local date)",
    )
    parser.add_argument(
        "--include-repos",
        action="store_true",
        help="Also list recently pushed repositories for quick task suggestions",
    )
    parser.add_argument("--json", action="store_true", help="Output JSON")
    args = parser.parse_args()

    try:
        today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()
    except ValueError:
        print(f"Error: invalid --today date '{args.today}', expected YYYY-MM-DD.", file=sys.stderr)
        sys.exit(2)

    login = args.user
    if not login:
        login, err = run_gh(["api", "user", "--jq", ".login"])
        if err:
            print(f"Error: could not determine authenticated GitHub user: {err}", file=sys.stderr)
            sys.exit(1)

    days_map, err = fetch_contributions(login, today)
    if err:
        print(f"Error: failed to fetch contributions: {err}", file=sys.stderr)
        sys.exit(1)

    result = compute_streak(days_map, today)
    result["user"] = login

    if args.include_repos:
        result["recent_repos"] = fetch_recent_repos()

    if args.json:
        print(json.dumps(result, indent=2))
        return

    status_label = {
        "safe": "GREEN (safe for today)",
        "at_risk": "EMPTY TODAY (streak at risk!)",
        "inactive": "EMPTY TODAY (no active streak yet)",
    }[result["status"]]

    print(f"GitHub User: @{login}")
    print(f"Date:        {result['today']}")
    print(f"Status:      {status_label}")
    print(f"Today:       {result['today_contributions']} contribution(s)")
    print(f"Streak:      {result['current_streak']} day(s)")
    print(
        f"Year-to-date: {result['ytd_active_days']}/{result['day_of_year']} active days "
        f"({result['ytd_contributions']} total contributions)"
    )
    if args.include_repos and result.get("recent_repos"):
        print("\nRecent repositories:")
        for repo in result["recent_repos"]:
            vis = "private" if repo.get("isPrivate") else "public"
            desc = f" — {repo['description']}" if repo.get("description") else ""
            print(f"  - {repo['nameWithOwner']} ({vis}){desc}")


if __name__ == "__main__":
    main()
