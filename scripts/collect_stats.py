"""Read one year of aggregate contribution data using GitHub CLI in Actions."""

import json
import subprocess
from datetime import date, timedelta

QUERY = """
query ProfileStats($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def _count(value: int) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("Invalid contribution count")
    return value


def _summarize(payload: dict) -> dict:
    if not isinstance(payload, dict) or payload.get("errors"):
        raise ValueError("GitHub did not return complete statistics")
    collection = payload["data"]["user"]["contributionsCollection"]
    calendar = collection["contributionCalendar"]
    total = _count(calendar["totalContributions"])
    days = {}
    for week in calendar["weeks"]:
        for entry in week["contributionDays"]:
            day = date.fromisoformat(entry["date"])
            if day.isoformat() != entry["date"] or day in days:
                raise ValueError("Invalid or duplicate calendar date")
            days[day] = _count(entry["contributionCount"])

    if not days or sum(days.values()) != total:
        raise ValueError("Incomplete contribution calendar")

    active = sorted(day for day, count in days.items() if count)
    longest = streak = 0
    previous = None
    for day in active:
        streak = streak + 1 if previous == day - timedelta(days=1) else 1
        longest = max(longest, streak)
        previous = day

    return {
        "contributions": total,
        "commits": _count(collection["totalCommitContributions"]),
        "pull_requests": _count(collection["totalPullRequestContributions"]),
        "active_days": len(active),
        "longest_streak": longest,
        "best_day": max(days.values()),
        "as_of": max(days).isoformat(),
    }


def collect(login: str) -> dict:
    """Use the runner's GitHub CLI credentials. A failed query aborts the update."""
    response = subprocess.run(
        ["gh", "api", "graphql", "--hostname", "github.com",
         "-f", f"query={QUERY}", "-f", f"login={login}"],
        check=True, capture_output=True, text=True, timeout=45,
    )
    return _summarize(json.loads(response.stdout))
