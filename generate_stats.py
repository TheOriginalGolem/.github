"""Generate GitHub stats SVG cards (stats.svg, top-langs.svg) from the GitHub GraphQL API.

Only public repositories are counted, so local runs match the Actions run.
Needs a token in GITHUB_TOKEN (the Actions token works for public data).
Locally, falls back to `gh auth token` if GITHUB_TOKEN is not set.
"""
import json
import os
import subprocess
import urllib.request
from html import escape

USERNAME = "TheOriginalGolem"
TOP_LANGS = 6

QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    name
    followers { totalCount }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      totalPullRequestContributions
      totalIssueContributions
    }
    repositoriesContributedTo(contributionTypes: [COMMIT, PULL_REQUEST, ISSUE, REPOSITORY]) { totalCount }
    pullRequests { totalCount }
    repositories(ownerAffiliations: OWNER, privacy: PUBLIC, first: 100, after: $cursor) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        isFork
        stargazerCount
        forkCount
        languages(first: 20, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""

STYLE = """
<style>
  .card { fill: #ffffff; stroke: #d0d7de; }
  .title { font: 600 18px 'Segoe UI', Ubuntu, sans-serif; fill: #0969da; }
  .label { font: 400 14px 'Segoe UI', Ubuntu, sans-serif; fill: #1f2328; }
  .value { font: 700 14px 'Segoe UI', Ubuntu, sans-serif; fill: #1f2328; }
  .bar-bg { fill: #eaeef2; }
  @media (prefers-color-scheme: dark) {
    .card { fill: #0d1117; stroke: #30363d; }
    .title { fill: #58a6ff; }
    .label, .value { fill: #e6edf3; }
    .bar-bg { fill: #21262d; }
  }
</style>
"""


def get_token():
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        return token
    return subprocess.check_output(["gh", "auth", "token"], text=True).strip()


def graphql(token, variables):
    body = json.dumps({"query": QUERY, "variables": variables}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"bearer {token}", "User-Agent": "github-stats-card-generator"},
    )
    with urllib.request.urlopen(req) as resp:
        data = json.loads(resp.read().decode())
    if "errors" in data:
        raise RuntimeError(data["errors"])
    return data["data"]["user"]


def fetch_stats(token):
    cursor = None
    repos = []
    while True:
        user = graphql(token, {"login": USERNAME, "cursor": cursor})
        repos.extend(user["repositories"]["nodes"])
        page = user["repositories"]["pageInfo"]
        if not page["hasNextPage"]:
            break
        cursor = page["endCursor"]

    cc = user["contributionsCollection"]
    langs = {}
    # Forks are included on purpose: most of the Java work lives in a fork (HBM's NTM).
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            entry = langs.setdefault(name, {"size": 0, "color": edge["node"]["color"] or "#8b949e"})
            entry["size"] += edge["size"]

    return {
        "name": user["name"] or USERNAME,
        "stats": [
            ("Total Stars", sum(r["stargazerCount"] for r in repos)),
            ("Commits (last year)", cc["totalCommitContributions"] + cc["restrictedContributionsCount"]),
            ("Total PRs", user["pullRequests"]["totalCount"]),
            ("Public Repos", user["repositories"]["totalCount"]),
            ("Contributed To", user["repositoriesContributedTo"]["totalCount"]),
            ("Followers", user["followers"]["totalCount"]),
        ],
        "langs": sorted(langs.items(), key=lambda kv: kv[1]["size"], reverse=True),
    }


def fmt(n):
    if n >= 1000:
        return f"{n / 1000:.1f}k"
    return str(n)


def stats_svg(data):
    width, row_h, top = 400, 28, 60
    height = top + row_h * len(data["stats"]) + 10
    rows = []
    for i, (label, value) in enumerate(data["stats"]):
        y = top + i * row_h
        rows.append(
            f'<text class="label" x="25" y="{y}">{escape(label)}:</text>'
            f'<text class="value" x="{width - 25}" y="{y}" text-anchor="end">{fmt(value)}</text>'
        )
    title = escape(f"{data['name']}'s GitHub Stats")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
        f"{STYLE}"
        f'<rect class="card" x="0.5" y="0.5" rx="6" width="{width - 1}" height="{height - 1}"/>'
        f'<text class="title" x="25" y="32">{title}</text>'
        + "".join(rows)
        + "</svg>"
    )


def langs_svg(data):
    langs = data["langs"][:TOP_LANGS]
    total = sum(l["size"] for _, l in langs) or 1
    width, bar_w = 400, 350
    height = 80 + 26 * ((len(langs) + 1) // 2)

    segments, x = [], 25.0
    for _, l in langs:
        w = bar_w * l["size"] / total
        segments.append(f'<rect x="{x:.2f}" y="50" width="{w:.2f}" height="8" fill="{l["color"]}"/>')
        x += w

    legend = []
    for i, (name, l) in enumerate(langs):
        col, row = i % 2, i // 2
        lx, ly = 25 + col * 180, 84 + row * 26
        pct = 100 * l["size"] / total
        legend.append(
            f'<circle cx="{lx + 5}" cy="{ly - 5}" r="5" fill="{l["color"]}"/>'
            f'<text class="label" x="{lx + 16}" y="{ly}">{escape(name)} {pct:.1f}%</text>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
        f"{STYLE}"
        f'<rect class="card" x="0.5" y="0.5" rx="6" width="{width - 1}" height="{height - 1}"/>'
        f'<text class="title" x="25" y="32">Most Used Languages</text>'
        f'<clipPath id="bar"><rect x="25" y="50" width="{bar_w}" height="8" rx="4"/></clipPath>'
        f'<g clip-path="url(#bar)"><rect class="bar-bg" x="25" y="50" width="{bar_w}" height="8"/>'
        + "".join(segments)
        + "</g>"
        + "".join(legend)
        + "</svg>"
    )


def main():
    data = fetch_stats(get_token())
    for label, value in data["stats"]:
        print(f"{label}: {value}")
    with open("stats.svg", "w", encoding="utf-8") as f:
        f.write(stats_svg(data))
    with open("top-langs.svg", "w", encoding="utf-8") as f:
        f.write(langs_svg(data))
    print("Wrote stats.svg and top-langs.svg")


if __name__ == "__main__":
    main()
