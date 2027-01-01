#!/usr/bin/env python3
"""Generate Frontier Mission Control telemetry-stats.svg from real GitHub data.

Runs inside GitHub Actions with GITHUB_TOKEN (zero third-party dependencies).
Also supports --input-json for offline testing or local snapshot generation.
"""
import argparse
import datetime
import html
import json
import os
import sys
import urllib.request

USERNAME = os.environ.get("GITHUB_USERNAME", "M-logeshwaran")
OUT_PATH = os.environ.get("OUT_PATH", "assets/telemetry-stats.svg")

LANG_COLORS = {
    "Python": "#f8d847",
    "C++": "#fe428e",
    "C": "#b9a8c9",
    "TypeScript": "#38bdf8",
    "Rust": "#ff7a59",
    "HTML": "#fb7185",
    "CSS": "#c084fc",
    "JavaScript": "#fde047",
    "Shell": "#34d399",
    "CMake": "#a78bfa",
}


def gh_rest(path: str, token: str):
    req = urllib.request.Request(
        f"https://api.github.com/{path}",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": f"{USERNAME}-telemetry-generator",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def gh_graphql(query: str, variables: dict, token: str):
    body = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": f"{USERNAME}-telemetry-generator",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_live_data(token: str) -> dict:
    repos = gh_rest(f"users/{USERNAME}/repos?per_page=100", token)
    lang_bytes: dict[str, int] = {}
    stars = 0
    forks = 0
    public_count = 0
    for r in repos:
        if r.get("fork"):
            continue
        public_count += 1
        stars += int(r.get("stargazers_count", 0))
        forks += int(r.get("forks_count", 0))
        langs = gh_rest(f"repos/{USERNAME}/{r['name']}/languages", token)
        for lang, b in langs.items():
            lang_bytes[lang] = lang_bytes.get(lang, 0) + int(b)

    query = """
    query($login: String!) {
      user(login: $login) {
        followers { totalCount }
        contributionsCollection {
          totalCommitContributions
          totalPullRequestContributions
          totalIssueContributions
          restrictedContributionsCount
          contributionCalendar { totalContributions }
        }
      }
    }
    """
    gql = gh_graphql(query, {"login": USERNAME}, token)
    u = gql["data"]["user"]
    cc = u["contributionsCollection"]
    return {
        "username": USERNAME,
        "public_repos": public_count,
        "stars": stars,
        "forks": forks,
        "followers": int(u["followers"]["totalCount"]),
        "total_contributions": int(cc["contributionCalendar"]["totalContributions"]),
        "commits": int(cc["totalCommitContributions"]),
        "prs": int(cc["totalPullRequestContributions"]),
        "issues": int(cc["totalIssueContributions"]),
        "lang_bytes": lang_bytes,
    }


def render_svg(data: dict) -> str:
    now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lang_bytes = data.get("lang_bytes", {})
    total_b = sum(lang_bytes.values()) or 1
    top_langs = sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)[:6]

    # Build stacked bar segments (width 390px)
    bar_x = 0.0
    bar_w = 390.0
    bar_rects = []
    legend_items = []
    for idx, (lang, b) in enumerate(top_langs):
        pct = (b / total_b) * 100.0
        seg_w = max(2.0, (b / total_b) * bar_w)
        if idx == len(top_langs) - 1:
            seg_w = max(2.0, bar_w - bar_x)
        color = LANG_COLORS.get(lang, "#9c89b3")
        bar_rects.append(
            f'<rect x="{bar_x:.1f}" y="0" width="{seg_w:.1f}" height="12" fill="{color}"/>'
        )
        bar_x += seg_w

        col = idx % 2
        row = idx // 2
        lx = col * 198
        ly = row * 24
        legend_items.append(
            f'<g transform="translate({lx}, {ly})">'
            f'<circle cx="5" cy="-4" r="4.5" fill="{color}"/>'
            f'<text x="16" y="0" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="11.5" fill="#f4edf7">{html.escape(lang)}</text>'
            f'<text x="176" y="0" text-anchor="end" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="11.5" fill="#b9a8c9">{pct:.1f}%</text>'
            f'</g>'
        )

    bar_svg = "\n        ".join(bar_rects)
    legend_svg = "\n      ".join(legend_items)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 218" width="920" height="218" role="img" aria-label="GitHub telemetry stats and top languages for {html.escape(data['username'])}">
  <defs>
    <linearGradient id="tmBg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#141321"/>
      <stop offset="100%" stop-color="#1e1632"/>
    </linearGradient>
    <clipPath id="langBarClip">
      <rect x="0" y="0" width="390" height="12" rx="6"/>
    </clipPath>
  </defs>
  <rect x="1" y="1" width="918" height="216" rx="14" fill="url(#tmBg)" stroke="#472855" stroke-width="1.5"/>

  <!-- Header -->
  <text x="30" y="34" font-family="system-ui, -apple-system, Segoe UI, Roboto, sans-serif" font-size="15.5" font-weight="700" fill="#f8d847">Mission Telemetry  ·  {html.escape(data['username'])}</text>
  <text x="890" y="34" text-anchor="end" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="10.5" fill="#9c89b3">Updated {now_utc}</text>
  <line x1="30" y1="48" x2="890" y2="48" stroke="#342047" stroke-width="1"/>

  <!-- Left stats grid -->
  <g transform="translate(30, 74)" font-family="ui-monospace, Menlo, Consolas, monospace">
    <g>
      <rect x="0" y="0" width="204" height="54" rx="9" fill="#1b152d" stroke="#3b2550"/>
      <text x="14" y="21" font-size="10.5" fill="#b9a8c9">PUBLIC REPOS</text>
      <text x="14" y="43" font-size="21" font-weight="700" fill="#fe428e">{data['public_repos']}</text>
    </g>
    <g transform="translate(216, 0)">
      <rect x="0" y="0" width="204" height="54" rx="9" fill="#1b152d" stroke="#3b2550"/>
      <text x="14" y="21" font-size="10.5" fill="#b9a8c9">STARS EARNED</text>
      <text x="14" y="43" font-size="21" font-weight="700" fill="#f8d847">{data['stars']}</text>
    </g>
    <g transform="translate(0, 66)">
      <rect x="0" y="0" width="204" height="54" rx="9" fill="#1b152d" stroke="#3b2550"/>
      <text x="14" y="21" font-size="10.5" fill="#b9a8c9">CONTRIBUTIONS (1Y)</text>
      <text x="14" y="43" font-size="21" font-weight="700" fill="#f4edf7">{data['total_contributions']}</text>
    </g>
    <g transform="translate(216, 66)">
      <rect x="0" y="0" width="204" height="54" rx="9" fill="#1b152d" stroke="#3b2550"/>
      <text x="14" y="21" font-size="10.5" fill="#b9a8c9">COMMITS / PRS</text>
      <text x="14" y="43" font-size="21" font-weight="700" fill="#ff9bb4">{data['commits']} <tspan font-size="13" fill="#b9a8c9">/ {data['prs']}</tspan></text>
    </g>
  </g>

  <!-- Vertical separator -->
  <line x1="478" y1="68" x2="478" y2="194" stroke="#342047" stroke-width="1"/>

  <!-- Right languages breakdown -->
  <g transform="translate(500, 74)">
    <text x="0" y="14" font-family="system-ui, -apple-system, Segoe UI, Roboto, sans-serif" font-size="13.5" font-weight="700" fill="#fff7fb">Top Languages (by repo bytes)</text>
    <g transform="translate(0, 28)">
      <rect x="0" y="0" width="390" height="12" rx="6" fill="#2a1f3d"/>
      <g clip-path="url(#langBarClip)">
        {bar_svg}
      </g>
    </g>
    <g transform="translate(0, 68)">
      {legend_svg}
    </g>
  </g>
</svg>
'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-json", help="Path to pre-fetched JSON snapshot")
    parser.add_argument("--out", default=OUT_PATH)
    args = parser.parse_args()

    if args.input_json:
        with open(args.input_json, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            print("ERROR: GITHUB_TOKEN is required when --input-json is not provided.", file=sys.stderr)
            sys.exit(1)
        data = fetch_live_data(token)

    svg = render_svg(data)
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(svg)
    print(f"Wrote {args.out} ({len(svg)} bytes)")


if __name__ == "__main__":
    main()
