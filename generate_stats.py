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
TOP_LANGS = 4

QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    name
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

FONT = "'Segoe UI', -apple-system, Ubuntu, Helvetica, sans-serif"
STYLE = f"""
<style>
  .card {{ fill: #ffffff; stroke: #d0d7de; }}
  .title {{ font: 600 18px {FONT}; fill: #0969da; }}
  .label {{ font: 400 14px {FONT}; fill: #59636e; }}
  .value {{ font: 600 14px {FONT}; fill: #1f2328; }}
  .icon {{ stroke: #59636e; fill: none; stroke-width: 1.5; stroke-linecap: round; stroke-linejoin: round; }}
  .icon-fill {{ fill: #59636e; }}
  .bar-bg {{ fill: #eaeef2; }}
  @media (prefers-color-scheme: dark) {{
    .card {{ fill: #0d1117; stroke: #30363d; }}
    .title {{ fill: #58a6ff; }}
    .label {{ fill: #9198a1; }}
    .value {{ fill: #f0f6fc; }}
    .icon {{ stroke: #9198a1; }}
    .icon-fill {{ fill: #9198a1; }}
    .bar-bg {{ fill: #21262d; }}
  }}
</style>
"""

# 16x16 icons, drawn in the .icon / .icon-fill styles.
ICONS = {
    "star": '<path class="icon-fill" d="M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z"/>',
    "commit": '<g class="icon"><circle cx="8" cy="8" r="3"/><path d="M1 8h4M11 8h4"/></g>',
    "pr": '<g class="icon"><circle cx="4" cy="3.5" r="2"/><circle cx="4" cy="12.5" r="2"/><circle cx="12" cy="12.5" r="2"/><path d="M4 5.5v5M12 10.5V6.5a3 3 0 0 0-3-3H7M8.5 2 7 3.5 8.5 5"/></g>',
    "repo": '<g class="icon"><path d="M3 13.5V3a1.5 1.5 0 0 1 1.5-1.5H13v10H4.5A1.5 1.5 0 0 0 3 13a1.5 1.5 0 0 0 1.5 1.5H13"/></g>',
    "contrib": '<g class="icon"><circle cx="8" cy="8" r="6.25"/><path d="M8 5v6M5 8h6"/></g>',
}

WIDTH, HEIGHT = 420, 200


def card(title, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}">'
        f"{STYLE}"
        f'<rect class="card" x="0.5" y="0.5" rx="8" width="{WIDTH - 1}" height="{HEIGHT - 1}"/>'
        f'<text class="title" x="24" y="38">{escape(title)}</text>'
        f"{body}</svg>"
    )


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
            ("star", "Total Stars", sum(r["stargazerCount"] for r in repos)),
            ("commit", "Commits (last year)", cc["totalCommitContributions"] + cc["restrictedContributionsCount"]),
            ("pr", "Pull Requests", user["pullRequests"]["totalCount"]),
            ("repo", "Public Repos", user["repositories"]["totalCount"]),
            ("contrib", "Contributed To", user["repositoriesContributedTo"]["totalCount"]),
        ],
        "langs": sorted(langs.items(), key=lambda kv: kv[1]["size"], reverse=True),
    }


def stats_svg(data):
    rows = []
    for i, (icon, label, value) in enumerate(data["stats"]):
        y = 74 + i * 27
        rows.append(
            f'<g transform="translate(24 {y - 12})">{ICONS[icon]}</g>'
            f'<text class="label" x="50" y="{y}">{escape(label)}</text>'
            f'<text class="value" x="{WIDTH - 24}" y="{y}" text-anchor="end">{value:,}</text>'
        )
    return card(f"{data['name']}'s GitHub Stats", "".join(rows))


def langs_svg(data):
    total = sum(l["size"] for _, l in data["langs"]) or 1
    # Percentages are of all code; languages under 0.1% are left off the card.
    langs = [(n, l, 100 * l["size"] / total) for n, l in data["langs"][:TOP_LANGS]]
    langs = [x for x in langs if x[2] >= 0.1]

    bar_x, bar_w, bar_y = 24, WIDTH - 48, 60
    segments, x = [], float(bar_x)
    for _, l, pct in langs:
        w = bar_w * pct / 100
        segments.append(f'<rect x="{x:.2f}" y="{bar_y}" width="{w + 0.5:.2f}" height="10" fill="{l["color"]}"/>')
        x += w

    legend = []
    for i, (name, l, pct) in enumerate(langs):
        lx, ly = 24, 102 + i * 26
        legend.append(
            f'<circle cx="{lx + 6}" cy="{ly - 5}" r="6" fill="{l["color"]}"/>'
            f'<text class="value" x="{lx + 20}" y="{ly}">{escape(name)}</text>'
            f'<text class="label" x="{WIDTH - 24}" y="{ly}" text-anchor="end">{pct:.1f}%</text>'
        )

    body = (
        f'<clipPath id="bar"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="10" rx="5"/></clipPath>'
        f'<g clip-path="url(#bar)"><rect class="bar-bg" x="{bar_x}" y="{bar_y}" width="{bar_w}" height="10"/>'
        + "".join(segments)
        + "</g>"
        + "".join(legend)
    )
    return card("Most Used Languages", body)


def main():
    data = fetch_stats(get_token())
    for _, label, value in data["stats"]:
        print(f"{label}: {value}")
    with open("stats.svg", "w", encoding="utf-8") as f:
        f.write(stats_svg(data))
    with open("top-langs.svg", "w", encoding="utf-8") as f:
        f.write(langs_svg(data))
    print("Wrote stats.svg and top-langs.svg")


if __name__ == "__main__":
    main()
