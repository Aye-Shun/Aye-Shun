"""Builds stats.svg and stats-dark.svg, the GitHub stats card on the profile README.

.github/workflows/stats.yml runs this once a day with the repo's GITHUB_TOKEN
and commits both files when a number has changed. The README picks one by color
scheme. To preview the card without a token, pass the numbers in a file:

    echo '{"contributions": 2508, "prs": 12, "repos": 8}' > sample.json
    python3 .github/scripts/stats.py --from-json sample.json
"""

import argparse
import json
import os
import urllib.request

LOGIN = os.environ.get("GH_LOGIN", "Aye-Shun")
OUT_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
OUTPUTS = {"light": "stats.svg", "dark": "stats-dark.svg"}

# Left out on purpose: streaks. GitHub splits contributions into days by the
# token's timezone, so the workflow and my own computer disagree on how long one is.
QUERY = """
query($login: String!) {
  user(login: $login) {
    pullRequests { totalCount }
    repositories(ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) { totalCount }
    contributionsCollection { contributionCalendar { totalContributions } }
  }
}
"""

# Same colors as the other cards
THEMES = {
    "light": dict(bg="#ffffff", border="#d1d9e0", ink="#1f2328", muted="#59636e"),
    "dark": dict(bg="#0d1117", border="#3d444d", ink="#f0f6fc", muted="#9198a1"),
}
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI','Helvetica Neue',Arial,sans-serif"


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
    user = body["data"]["user"]
    return {
        "contributions": user["contributionsCollection"]["contributionCalendar"]["totalContributions"],
        "prs": user["pullRequests"]["totalCount"],
        "repos": user["repositories"]["totalCount"],
    }


def render(s, theme="light"):
    c = THEMES[theme]
    # x of each column's text; the README shows the card at 500px, and about 290px on phones
    cells = [
        (24, s["contributions"], "contributions in the last year"),
        (258, s["prs"], "pull request" if s["prs"] == 1 else "pull requests"),
        (384, s["repos"], "public repo" if s["repos"] == 1 else "public repos"),
    ]
    W, H = 500, 92
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        'role="img" aria-labelledby="t">',
        '<title id="t">On GitHub: ' + ", ".join(f"{n:,} {label}" for _, n, label in cells) + "</title>",
        "<style>"
        f".n{{font-family:{SANS};font-size:24px;font-weight:600;fill:{c['ink']}}}"
        f".l{{font-family:{SANS};font-size:15px;fill:{c['muted']}}}"
        "</style>",
        f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="10" fill="{c["bg"]}" stroke="{c["border"]}"/>',
    ]
    for i, (x, n, label) in enumerate(cells):
        if i:
            out.append(f'<path d="M{x - 19.5} 24v{H - 48}" stroke="{c["border"]}"/>')
        out.append(f'<text class="n" x="{x}" y="45">{n:,}</text><text class="l" x="{x}" y="68">{label}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from-json", help="render the numbers in this file instead of calling the API")
    args = ap.parse_args()
    if args.from_json:
        with open(args.from_json) as f:
            stats = json.load(f)
    else:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("GITHUB_TOKEN is not set (or pass --from-json)")
        stats = fetch(LOGIN, token)
    for theme, name in OUTPUTS.items():
        path = os.path.join(OUT_DIR, name)
        with open(path, "w") as f:
            f.write(render(stats, theme))
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
