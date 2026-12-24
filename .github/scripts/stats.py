"""Builds stats.svg and stats-dark.svg, the GitHub stats card for the profile README.

.github/workflows/stats.yml runs this once a day with the repo's GITHUB_TOKEN
and commits both files whenever the numbers change. The README picks one with
a <picture> element and prefers-color-scheme. To preview the card locally
without a token, render a saved stats file instead:

    python3 .github/scripts/stats.py --from-json sample.json
"""

import argparse
import base64
import json
import os
import urllib.request
from datetime import datetime, timezone
from xml.sax.saxutils import escape

LOGIN = os.environ.get("GH_LOGIN", "Aye-Shun")
OUT_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
OUTPUTS = {"light": "stats.svg", "dark": "stats-dark.svg"}

QUERY = """
query($login: String!) {
  user(login: $login) {
    login
    createdAt
    avatarUrl(size: 320)
    followers { totalCount }
    pullRequests { totalCount }
    issues { totalCount }
    repositories(ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false, first: 100) {
      totalCount
      nodes { stargazerCount }
    }
    contributionsCollection {
      totalCommitContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""

# Same look as assets/header-*.svg: calm, a serif for the name and numbers, no gradients
THEMES = {
    "light": dict(bg="#ffffff", border="#d1d9e0", ink="#1f2328", muted="#59636e", accent="#0969da"),
    "dark": dict(bg="#0d1117", border="#3d444d", ink="#f0f6fc", muted="#9198a1", accent="#4493f8"),
}
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI','Helvetica Neue',Arial,sans-serif"
SERIF = "ui-serif,Georgia,Cambria,'Times New Roman',serif"


def fetch(login, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-stats-card"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if body.get("errors"):
        raise SystemExit(f"GitHub API error: {body['errors']}")
    u = body["data"]["user"]
    cc = u["contributionsCollection"]
    days = [d for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    current, best = streaks(days)
    # SVGs shown through <img> can't load outside URLs, so embed the avatar
    with urllib.request.urlopen(u["avatarUrl"], timeout=30) as r:
        avatar = f"data:{r.headers.get_content_type()};base64,{base64.b64encode(r.read()).decode()}"
    return {
        "login": u["login"],
        "created_at": u["createdAt"],
        "contributions": cc["contributionCalendar"]["totalContributions"],
        "commits": cc["totalCommitContributions"],
        "prs": u["pullRequests"]["totalCount"],
        "issues": u["issues"]["totalCount"],
        "repos": u["repositories"]["totalCount"],
        "stars": sum(n["stargazerCount"] for n in u["repositories"]["nodes"]),
        "followers": u["followers"]["totalCount"],
        "streak": current,
        "best_streak": best,
        "avatar": avatar,
    }


def streaks(days):
    """Current and longest runs of days with at least one contribution.

    An empty today doesn't end the current streak, since the day isn't over.
    """
    counts = [d["contributionCount"] for d in sorted(days, key=lambda d: d["date"])]
    best = run = 0
    for c in counts:
        run = run + 1 if c else 0
        best = max(best, run)
    if counts and not counts[-1]:
        counts = counts[:-1]
    current = 0
    for c in reversed(counts):
        if not c:
            break
        current += 1
    return current, best


def plural(n, word):
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def uptime(created_at, today):
    """Account age, neofetch style: '1 year, 4 months'."""
    start = datetime.fromisoformat(created_at.replace("Z", "+00:00")).date()
    months = (today.year - start.year) * 12 + today.month - start.month - (today.day < start.day)
    years, months = divmod(max(months, 0), 12)
    parts = [plural(years, "year")] if years else []
    if months or not years:
        parts.append(plural(months, "month"))
    return ", ".join(parts)


def render(s, today, theme="light"):
    c = THEMES[theme]
    cells = [
        ("Contributions", f"{s['contributions']:,}"),
        ("Best streak", plural(s["best_streak"], "day")),
        ("Pull requests", f"{s['prs']:,}"),
        ("Public repos", f"{s['repos']:,}"),
    ]
    login = escape(s["login"])
    age = uptime(s["created_at"], today)
    note = "Contributions and best streak are for the last year."
    summary = (f"GitHub stats for {login}, on GitHub for {age}: "
               + ", ".join(f"{k.lower()} {v}" for k, v in cells) + f". {note}")

    W, pad, av = 560, 28, 64
    cols, col_w, row_h = 4, (560 - 56) / 4, 64
    grid_y = pad + av + 30
    rule_y = grid_y - 8
    note_y = grid_y + row_h + 16
    H = note_y + pad - 6
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'role="img" aria-labelledby="t d">',
        f'<title id="t">GitHub stats for {login}</title>',
        f'<desc id="d">{escape(summary)}</desc>',
        "<style>"
        f".n{{font-family:{SERIF};font-size:24px;font-weight:600;fill:{c['ink']}}}"
        f".v{{font-family:{SANS};font-size:24px;font-weight:600;fill:{c['ink']}}}"
        f".l,.s{{font-family:{SANS};font-size:13px;fill:{c['muted']}}}"
        f".s{{font-size:14px}}"
        "</style>",
        f'<defs><clipPath id="av"><circle cx="{pad + av / 2}" cy="{pad + av / 2}" r="{av / 2}"/></clipPath></defs>',
        f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="10" fill="{c["bg"]}" stroke="{c["border"]}"/>',
        f'<image href="{s["avatar"]}" x="{pad}" y="{pad}" width="{av}" height="{av}" '
        f'preserveAspectRatio="xMidYMid slice" clip-path="url(#av)"/>',
        f'<circle cx="{pad + av / 2}" cy="{pad + av / 2}" r="{av / 2 - .5}" fill="none" stroke="{c["border"]}"/>',
        f'<text class="n" x="{pad + av + 18}" y="{pad + 28}">{login}</text>',
        f'<text class="s" x="{pad + av + 18}" y="{pad + 50}">On GitHub for {escape(age)}</text>',
        f'<line x1="{pad}" y1="{rule_y}" x2="{W - pad}" y2="{rule_y}" stroke="{c["border"]}"/>',
    ]
    for i, (label, value) in enumerate(cells):
        x = pad + (i % cols) * col_w
        y = grid_y + (i // cols) * row_h
        out.append(f'<text class="v" x="{x:g}" y="{y + 26}">{escape(value)}</text>'
                   f'<text class="l" x="{x:g}" y="{y + 46}">{escape(label)}</text>')
    out.append(f'<text class="l" x="{pad}" y="{note_y}">{escape(note)}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from-json", help="render stats saved in this file instead of calling the API")
    args = ap.parse_args()
    if args.from_json:
        with open(args.from_json) as f:
            stats = json.load(f)
    else:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("GITHUB_TOKEN is not set (or pass --from-json)")
        stats = fetch(LOGIN, token)
    today = datetime.now(timezone.utc).date()
    for theme, name in OUTPUTS.items():
        path = os.path.join(OUT_DIR, name)
        with open(path, "w") as f:
            f.write(render(stats, today, theme))
        print(f"wrote {path}")

if __name__ == "__main__":
    main()
