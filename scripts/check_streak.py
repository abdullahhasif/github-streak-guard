#!/usr/bin/env python3
"""Check GitHub contribution streak and today's activity via the gh CLI."""

import argparse
import datetime as dt
import json
import subprocess
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

CALENDAR_QUERY = """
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

LOCAL_DAY_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      commitContributionsByRepository(maxRepositories: 25) {
        contributions(first: 25) {
          nodes { occurredAt commitCount }
        }
      }
      issueContributions(first: 25) {
        nodes { occurredAt }
      }
      pullRequestContributions(first: 25) {
        nodes { occurredAt }
      }
      pullRequestReviewContributions(first: 25) {
        nodes { occurredAt }
      }
      repositoryContributions(first: 25) {
        nodes { occurredAt }
      }
    }
  }
}
"""

CONTRIBUTION_EVENT_TYPES = {
    "PushEvent",
    "CreateEvent",
    "IssuesEvent",
    "PullRequestEvent",
    "PullRequestReviewEvent",
}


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


def parse_iso_utc(ts):
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(dt.timezone.utc)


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
            f"query={CALENDAR_QUERY}",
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


def fetch_local_day_contributions(login, today, tz):
    """Count timestamped contributions occurring within `today` in timezone `tz`.

    GitHub's GraphQL contributionCalendar always buckets days in UTC, which can
    report 0 for a user's local day between midnight local time and 00:00 UTC.
    This checks exact timestamps within the user's local day window.
    """
    start_local = dt.datetime.combine(today, dt.time.min, tzinfo=tz)
    end_local = start_local + dt.timedelta(days=1)
    start_utc = start_local.astimezone(dt.timezone.utc)
    end_utc = end_local.astimezone(dt.timezone.utc)

    from_str = start_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    to_str = (end_utc - dt.timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ")

    gql_count = 0
    out, err = run_gh(
        [
            "api",
            "graphql",
            "-f",
            f"query={LOCAL_DAY_QUERY}",
            "-f",
            f"login={login}",
            "-f",
            f"from={from_str}",
            "-f",
            f"to={to_str}",
        ]
    )
    if not err and out:
        try:
            cc = json.loads(out)["data"]["user"]["contributionsCollection"]
            for field in (
                "issueContributions",
                "pullRequestContributions",
                "pullRequestReviewContributions",
                "repositoryContributions",
            ):
                for node in (cc.get(field) or {}).get("nodes") or []:
                    ts = parse_iso_utc(node["occurredAt"])
                    if start_utc <= ts < end_utc:
                        gql_count += 1
            for repo_entry in cc.get("commitContributionsByRepository") or []:
                for node in (repo_entry.get("contributions") or {}).get("nodes") or []:
                    ts = parse_iso_utc(node["occurredAt"])
                    if start_utc <= ts < end_utc:
                        gql_count += int(node.get("commitCount") or 1)
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            pass

    event_count = 0
    ev_out, ev_err = run_gh(["api", f"users/{login}/events"])
    if not ev_err and ev_out:
        try:
            for ev in json.loads(ev_out):
                if ev.get("type") not in CONTRIBUTION_EVENT_TYPES:
                    continue
                created = ev.get("created_at")
                if not created:
                    continue
                ts = parse_iso_utc(created)
                if start_utc <= ts < end_utc:
                    event_count += 1
        except (TypeError, ValueError, json.JSONDecodeError):
            pass

    return max(gql_count, event_count)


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
        "--tz",
        help="IANA timezone name (e.g. Asia/Karachi, America/New_York) for local-day checks",
    )
    parser.add_argument(
        "--today",
        help="Local date in YYYY-MM-DD format (defaults to today in --tz or system local date)",
    )
    parser.add_argument(
        "--include-repos",
        action="store_true",
        help="Also list recently pushed repositories for quick task suggestions",
    )
    parser.add_argument("--json", action="store_true", help="Output JSON")
    args = parser.parse_args()

    tz = None
    if args.tz:
        try:
            tz = ZoneInfo(args.tz)
        except ZoneInfoNotFoundError:
            print(f"Error: unknown timezone '{args.tz}'.", file=sys.stderr)
            sys.exit(2)

    try:
        if args.today:
            today = dt.date.fromisoformat(args.today)
        elif tz:
            today = dt.datetime.now(tz).date()
        else:
            today = dt.date.today()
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

    today_str = today.isoformat()
    utc_today_count = days_map.get(today_str, 0)
    local_window_count = None
    if tz is not None:
        local_window_count = fetch_local_day_contributions(login, today, tz)
        if local_window_count > utc_today_count:
            days_map[today_str] = local_window_count

    result = compute_streak(days_map, today)
    result["user"] = login
    if tz is not None:
        result["timezone"] = args.tz
        result["utc_calendar_today_contributions"] = utc_today_count
        result["local_window_contributions"] = local_window_count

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

    tz_suffix = f" ({args.tz})" if args.tz else ""
    print(f"GitHub User: @{login}")
    print(f"Date:        {result['today']}{tz_suffix}")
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
