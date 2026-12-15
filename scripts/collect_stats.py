"""Read the same rolling calendar that a visitor to the public profile sees."""

import json
import re
import subprocess
from datetime import date, timedelta
from html.parser import HTMLParser
from urllib.request import Request, urlopen

QUERY = """
query ProfileStats($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
    }
  }
}
"""


class Calendar(HTMLParser):
    """Use the displayed total, and the calendar squares only for active dates."""

    def __init__(self):
        super().__init__()
        self.heading = []
        self.in_heading = False
        self.days = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "h2" and attrs.get("id") == "js-contribution-activity-description":
            self.in_heading = True
        if tag == "td" and "data-date" in attrs:
            day = date.fromisoformat(attrs["data-date"])
            level = int(attrs["data-level"])
            if day in self.days or not 0 <= level <= 4:
                raise ValueError("Invalid calendar square")
            # Levels are colour buckets and must never be added as event counts.
            self.days[day] = level > 0

    def handle_data(self, data):
        if self.in_heading:
            self.heading.append(data)

    def handle_endtag(self, tag):
        if tag == "h2":
            self.in_heading = False

    def summary(self):
        heading = " ".join("".join(self.heading).split())
        match = re.fullmatch(r"([0-9,]+|No) contributions? in the last year", heading)
        if not match or not 365 <= len(self.days) <= 373:
            raise ValueError("Public contribution calendar is incomplete")
        total = 0 if match[1] == "No" else int(match[1].replace(",", ""))
        if max(self.days) - min(self.days) != timedelta(days=len(self.days) - 1):
            raise ValueError("Missing calendar date")
        active = sum(self.days.values())
        if active > total or bool(active) != bool(total):
            raise ValueError("Calendar total is inconsistent with its active days")
        longest = streak = 0
        # The HTML groups days by weekday, not by week.
        for day in sorted(self.days):
            streak = streak + 1 if self.days[day] else 0
            longest = max(longest, streak)
        return {
            "contributions": total, "active_days": active,
            "longest_streak": longest, "as_of": max(self.days).isoformat(),
        }


def collect(login: str) -> dict:
    if not re.fullmatch(r"[a-zA-Z0-9-]+", login):
        raise ValueError("Invalid GitHub username")
    # No authentication on the calendar request, so the result matches the public page.
    request = Request(f"https://github.com/users/{login}/contributions", headers={
        "Accept-Language": "en-US", "User-Agent": f"{login}-profile-stats",
    })
    calendar = Calendar()
    with urlopen(request, timeout=30) as response:
        calendar.feed(response.read().decode("utf-8"))
    calendar.close()
    values = calendar.summary()

    # GraphQL supplies the breakdown. Its overall total may differ from the web UI.
    response = subprocess.run(
        ["gh", "api", "graphql", "--hostname", "github.com",
         "-f", f"query={QUERY}", "-f", f"login={login}"],
        check=True, capture_output=True, text=True, timeout=45,
    )
    payload = json.loads(response.stdout)
    if payload.get("errors"):
        raise ValueError("GitHub did not return complete statistics")
    breakdown = payload["data"]["user"]["contributionsCollection"]
    for field, key in (("totalCommitContributions", "commits"),
                       ("totalPullRequestContributions", "pull_requests")):
        count = breakdown[field]
        if type(count) is not int or count < 0:
            raise ValueError("Invalid contribution count")
        values[key] = count
    return values
