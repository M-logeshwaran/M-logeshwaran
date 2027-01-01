#!/usr/bin/env python3
"""Auto-update profile intro details from live GitHub data.

Updates:
- assets/telemetry-stats.svg (stats, top languages, latest pushed repo)
- assets/terminal.svg (live LEET_CODE solved count)
- README.md (live LEET_CODE count between HTML comment markers)

Runs on daily cron, manual workflow_dispatch, and pushes to main (with [skip ci]).
Zero third-party Python dependencies.
"""
import argparse
import datetime
import html
import json
import os
import re
import sys
import urllib.request

USERNAME = os.environ.get("GITHUB_USERNAME", "M-logeshwaran")
DEFAULT_SVG_OUT = "assets/telemetry-stats.svg"
DEFAULT_TERMINAL = "assets/terminal.svg"
DEFAULT_README = "README.md"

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
    latest_repo = None
    latest_push = ""

    for r in repos:
        if r.get("fork"):
            continue
        public_count += 1
        stars += int(r.get("stargazers_count", 0))
        forks += int(r.get("forks_count", 0))
        if r["name"].lower() != USERNAME.lower():
            pushed = r.get("pushed_at") or ""
            if pushed > latest_push:
                latest_push = pushed
                latest_repo = r["name"]
        langs = gh_rest(f"repos/{USERNAME}/{r['name']}/languages", token)
        for lang, b in langs.items():
            lang_bytes[lang] = lang_bytes.get(lang, 0) + int(b)

    # Fetch live LEET_CODE .cpp count
    leetcode_count = 75
    try:
        lc_tree = gh_rest(f"repos/{USERNAME}/LEET_CODE/git/trees/main?recursive=1", token)
        cpp_files = [
            x["path"] for x in lc_tree.get("tree", [])
            if x.get("type") == "blob" and x["path"].startswith("CODES/") and x["path"].endswith(".cpp")
        ]
        if cpp_files:
            leetcode_count = len(cpp_files)
    except Exception:
        pass

    query = """
    query($login: String!) {
      user(login: $login) {
        followers { totalCount }
        contributionsCollection {
          totalCommitContributions
          totalPullRequestContributions
          totalIssueContributions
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
        "leetcode_count": leetcode_count,
        "latest_repo": latest_repo or "N/A",
        "latest_push": latest_push[:10] if latest_push else "N/A",
    }


def render_svg(data: dict) -> str:
    now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lang_bytes = data.get("lang_bytes", {})
    total_b = sum(lang_bytes.values()) or 1
    top_langs = sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)[:6]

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
        bar_rects.append(f'<rect x="{bar_x:.1f}" y="0" width="{seg_w:.1f}" height="12" fill="{color}"/>')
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
    latest_repo = html.escape(data.get("latest_repo", "N/A"))
    latest_push = html.escape(data.get("latest_push", "N/A"))

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 242" width="920" height="242" role="img" aria-label="GitHub telemetry stats, top languages, and latest repo activity for {html.escape(data['username'])}">
  <defs>
    <linearGradient id="tmBg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#141321"/>
      <stop offset="100%" stop-color="#1e1632"/>
    </linearGradient>
    <clipPath id="langBarClip">
      <rect x="0" y="0" width="390" height="12" rx="6"/>
    </clipPath>
  </defs>
  <rect x="1" y="1" width="918" height="240" rx="14" fill="url(#tmBg)" stroke="#472855" stroke-width="1.5"/>

  <text x="30" y="34" font-family="'Segoe UI', 'Helvetica Neue', Arial, Helvetica, sans-serif" font-size="16" font-weight="700" fill="#f8d847">Mission Telemetry  ·  {html.escape(data['username'])}</text>
  <text x="890" y="34" text-anchor="end" font-family="'DejaVu Sans Mono', 'Consolas', 'Liberation Mono', 'Courier New', monospace" font-size="10.5" fill="#9c89b3">Auto-synced {now_utc}</text>
  <line x1="30" y1="48" x2="890" y2="48" stroke="#342047" stroke-width="1"/>

  <g transform="translate(30, 68)" font-family="'DejaVu Sans Mono', 'Consolas', 'Liberation Mono', 'Courier New', monospace">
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

  <line x1="478" y1="66" x2="478" y2="188" stroke="#342047" stroke-width="1"/>

  <g transform="translate(500, 68)">
    <text x="0" y="14" font-family="'Segoe UI', 'Helvetica Neue', Arial, Helvetica, sans-serif" font-size="13.5" font-weight="700" fill="#fff7fb">Top Languages (by repo bytes)</text>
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

  <!-- Latest activity footer bar -->
  <rect x="30" y="202" width="860" height="24" rx="6" fill="#19132a" stroke="#342047"/>
  <circle cx="44" cy="214" r="3.5" fill="#34d399"/>
  <text x="56" y="218" font-family="'DejaVu Sans Mono', 'Consolas', 'Liberation Mono', 'Courier New', monospace" font-size="10.8" fill="#d9c6e0">LATEST PUSH: <tspan fill="#f8d847">{latest_repo}</tspan> ({latest_push})   ·   LEET_CODE: <tspan fill="#fe428e">{data.get('leetcode_count', 75)} C++ solved</tspan></text>
</svg>
'''


def update_synced_text(data: dict, terminal_path: str, readme_path: str, missions_path: str = "assets/current-missions.svg"):
    lc = int(data.get("leetcode_count", 75))
    if os.path.exists(terminal_path):
        t = open(terminal_path, "r", encoding="utf-8").read()
        nt = re.sub(
            r"DSA in C\+\+ \(\d+\+? solved in LEET_CODE\)",
            f"DSA in C++ ({lc} solved in LEET_CODE)",
            t,
        )
        if nt != t:
            open(terminal_path, "w", encoding="utf-8", newline="\n").write(nt)
            print(f"Updated {terminal_path} -> {lc} LEET_CODE solved")

    if os.path.exists(missions_path):
        m = open(missions_path, "r", encoding="utf-8").read()
        nm = re.sub(
            r'(<text y="6" text-anchor="middle" font-family="ui-monospace, Menlo, monospace" font-size="18" font-weight="800" fill="#f8d847">)\d+(</text>)',
            rf"\g<1>{lc}\g<2>",
            m,
        )
        nm = re.sub(
            r"DSA in C\+\+ \(\d+ solved\)",
            f"DSA in C++ ({lc} solved)",
            nm,
        )
        if nm != m:
            open(missions_path, "w", encoding="utf-8", newline="\n").write(nm)
            print(f"Updated {missions_path} -> {lc} LEET_CODE solved")

    if os.path.exists(readme_path):
        r = open(readme_path, "r", encoding="utf-8").read()
        nr = re.sub(
            r"(<!-- LEETCODE_COUNT_START -->).*?(<!-- LEETCODE_COUNT_END -->)",
            rf"\g<1>{lc}\g<2>",
            r,
        )
        if nr != r:
            open(readme_path, "w", encoding="utf-8", newline="\n").write(nr)
            print(f"Updated {readme_path} -> {lc} LEET_CODE solved")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-json", help="Path to pre-fetched JSON snapshot")
    parser.add_argument("--out", default=DEFAULT_SVG_OUT)
    parser.add_argument("--terminal", default=DEFAULT_TERMINAL)
    parser.add_argument("--readme", default=DEFAULT_README)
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
    update_synced_text(data, args.terminal, args.readme)


if __name__ == "__main__":
    main()
