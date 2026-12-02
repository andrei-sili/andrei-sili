#!/usr/bin/env python3
"""Fetch the public GitHub numbers shown on the profile and store them in data/github-stats.json.

Only data that anyone can see on the public profile is used: the contribution calendar,
public repositories and their languages. The token comes from GITHUB_TOKEN (set by
GitHub Actions) or, locally, from `gh auth token`.

Usage: python3 scripts/fetch_github_stats.py [login]
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "github-stats.json"
LOGIN = sys.argv[1] if len(sys.argv) > 1 else "andrei-sili"

QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    repositories(ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false, first: 100) {
      totalCount
      nodes { languages(first: 20) { edges { size node { name color } } } }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def token() -> str:
    if os.environ.get("GITHUB_TOKEN"):
        return os.environ["GITHUB_TOKEN"]
    return subprocess.run(["gh", "auth", "token"], check=True, capture_output=True, text=True).stdout.strip()


def graphql(query: str, variables: dict) -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token()}", "User-Agent": "profile-stats-script"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.load(resp)
    if payload.get("errors"):
        raise SystemExit(f"GraphQL error: {payload['errors']}")
    return payload["data"]


def streaks(days: list[dict]) -> tuple[int, int]:
    """Current and longest run of days with at least one contribution.

    Today does not break the current streak while it is still empty.
    """
    longest = run = 0
    for d in days:
        run = run + 1 if d["count"] > 0 else 0
        longest = max(longest, run)
    current = 0
    tail = days[:-1] if days and days[-1]["count"] == 0 else days
    for d in reversed(tail):
        if d["count"] == 0:
            break
        current += 1
    return current, longest


def main() -> None:
    user = graphql(QUERY, {"login": LOGIN})["user"]
    cal = user["contributionsCollection"]["contributionCalendar"]
    days = [{"date": d["date"], "count": d["contributionCount"]}
            for w in cal["weeks"] for d in w["contributionDays"]]
    langs: dict[str, dict] = {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            entry = langs.setdefault(name, {"name": name, "color": edge["node"]["color"] or "#8b949e", "size": 0})
            entry["size"] += edge["size"]
    total_size = sum(l["size"] for l in langs.values()) or 1
    top = sorted(langs.values(), key=lambda l: l["size"], reverse=True)
    languages = [{"name": l["name"], "color": l["color"], "share": round(100 * l["size"] / total_size, 1)} for l in top]
    busiest = max(days, key=lambda d: d["count"]) if days else {"date": None, "count": 0}
    current, longest = streaks(days)
    stats = {
        "login": LOGIN,
        "synced": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "member_since": user["createdAt"][:10],
        "public_repos": user["repositories"]["totalCount"],
        "contributions": cal["totalContributions"],
        "active_days": sum(1 for d in days if d["count"] > 0),
        "current_streak": current,
        "longest_streak": longest,
        "busiest_day": busiest,
        "languages": languages,
        "weeks": [[d["contributionCount"] for d in w["contributionDays"]] for w in cal["weeks"]],
        "first_day": days[0]["date"] if days else str(date.today()),
    }
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(stats, indent=1) + "\n", encoding="utf-8")
    print(f"{LOGIN}: {stats['contributions']} contributions, {stats['active_days']} active days, "
          f"streak {current}/{longest}, {len(languages)} languages -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
