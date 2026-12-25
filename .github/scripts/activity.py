"""Builds three cards for the profile README: the languages in my public repos,
what I changed last, and whether each project's tests pass.

.github/workflows/stats.yml runs this once a day and commits what changed. To
preview without a token, save the data once and draw from that:

    GITHUB_TOKEN=... python3 .github/scripts/activity.py --save-json sample.json
    python3 .github/scripts/activity.py --from-json sample.json
"""

import argparse
import json
import os
import urllib.request
from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo

LOGIN = os.environ.get("GH_LOGIN", "Aye-Shun")
OUT_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets"))

QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      nodes {
        name
        languages(first: 20) { edges { size node { name } } }
        defaultBranchRef {
          name
          target { ... on Commit { history(first: 10) { nodes { messageHeadline committedDate author { user { login } } } } } }
        }
      }
    }
  }
}
"""

THEMES = {
    "light": dict(bg="#ffffff", border="#d1d9e0", ink="#1f2328", muted="#59636e", track="#eaeef2", accent="#0969da",
                  good="#1a7f37", bad="#cf222e"),
    "dark": dict(bg="#0d1117", border="#3d444d", ink="#f0f6fc", muted="#9198a1", track="#21262d", accent="#4493f8",
                 good="#3fb950", bad="#f85149"),
}
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI','Helvetica Neue',Arial,sans-serif"
SERIF = "ui-serif,Georgia,Cambria,'Times New Roman',serif"
ONLY_PUBLISHES = {"kenneth-park-portfolio"}  # its workflow runs no tests
GAP_Y = 9  # the gap between rows, since a README can't set margins


def call(path, token, body=None):
    request = urllib.request.Request(
        "https://api.github.com/" + path,
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-activity-cards"},
    )
    with urllib.request.urlopen(request, timeout=30) as r:
        answer = json.load(r)
    if body and answer.get("errors"):
        raise SystemExit(f"GitHub API error: {answer['errors']}")
    return answer


def last_result(repo, branch, token):
    """How the newest finished test run went: True, False, or None if there are none."""
    runs = call(f"repos/{LOGIN}/{repo}/actions/runs?branch={branch}&event=push&per_page=30", token)["workflow_runs"]
    for run in runs:
        if run["conclusion"] in ("success", "failure"):
            return run["conclusion"] == "success"
    return None


def fetch(token):
    user = call("graphql", token, {"query": QUERY, "variables": {"login": LOGIN}})["data"]["user"]
    sizes, commits, results = {}, [], {}
    for repo in user["repositories"]["nodes"]:
        if repo["name"] == LOGIN or not repo["defaultBranchRef"]:
            continue
        for edge in repo["languages"]["edges"]:
            sizes[edge["node"]["name"]] = sizes.get(edge["node"]["name"], 0) + edge["size"]
        for commit in repo["defaultBranchRef"]["target"]["history"]["nodes"]:
            if (commit["author"]["user"] or {}).get("login") == LOGIN:
                commits.append([commit["committedDate"], repo["name"], commit["messageHeadline"]])
                break
        if repo["name"] not in ONLY_PUBLISHES:
            result = last_result(repo["name"], repo["defaultBranchRef"]["name"], token)
            if result is not None:
                results[repo["name"]] = result
    return {"sizes": sizes, "commits": sorted(commits, reverse=True), "results": results}


def text(x, y, s, size, fill, font=SANS, weight=400, anchor="start"):
    return (f'<text x="{x:g}" y="{y:g}" font-family="{font}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}" fill="{fill}">{escape(s)}</text>')


def frame(w, h, title, t, body):
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h + GAP_Y}" viewBox="0 0 {w} {h + GAP_Y}" '
        'role="img" aria-labelledby="t">',
        f'<title id="t">{escape(title)}</title>',
        f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="9.5" fill="{t["bg"]}" stroke="{t["border"]}"/>',
        *body, "</svg>",
    ]) + "\n"


def languages(data, t):
    total = sum(data["sizes"].values())
    ranked = sorted(data["sizes"].items(), key=lambda item: -item[1])
    rows = ranked[:5]
    if len(ranked) > 5:
        rows.append(("Other", sum(size for _, size in ranked[5:])))
    out = [text(24, 36, "Languages, by amount of code", 17, t["ink"], SERIF, 600)]
    said = []
    for i, (name, size) in enumerate(rows):
        y, share = 68 + i * 30, 100 * size / total
        width = max(3, 222 * share / 100)
        shown = f"{share:.0f}%" if share >= 1 else "<1%"
        said.append(f"{name} {shown}")
        out += [text(24, y, name, 14, t["ink"]),
                f'<rect x="118" y="{y - 10}" width="222" height="10" rx="5" fill="{t["track"]}"/>',
                f'<rect x="118" y="{y - 10}" width="{width:.1f}" height="10" rx="{min(5, width / 2):.1f}" fill="{t["accent"]}"/>',
                text(392, y, shown, 14, t["muted"], SANS, 400, "end")]
    return frame(416, 240, "Languages in my public repos: " + ", ".join(said), t, out)


def shorten(s, limit):
    return s if len(s) <= limit else s[:limit].rsplit(" ", 1)[0].rstrip(",;:. ") + "…"


def lately(data, t):
    out = [text(24, 36, "Last changed", 17, t["ink"], SERIF, 600)]
    said = []
    for i, (when, repo, message) in enumerate(data["commits"][:4]):
        y = 67 + i * 45
        local = datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone(ZoneInfo("America/New_York"))
        day = local.strftime("%b %-d")
        said.append(f"{repo} on {day}, {message}")
        out += [text(24, y, repo, 14, t["ink"], SANS, 600), text(392, y, day, 13, t["muted"], SANS, 400, "end"),
                text(24, y + 19, shorten(message, 52), 13, t["muted"])]
    return frame(416, 240, "Last changed: " + "; ".join(said), t, out)


def checks(data, t):
    results = sorted(data["results"].items())
    passing = sum(ok for _, ok in results)
    rows = -(-len(results) // 3)
    out = [text(28, 45, "Tests on GitHub", 21, t["ink"], SERIF, 600),
           text(808, 45, f"{passing} of {len(results)} projects passed their last run", 18, t["muted"], SANS, 400, "end")]
    for i, (repo, ok) in enumerate(results):
        x, y = 28 + i // rows * 268, 88 + i % rows * 34
        color, mark = (t["good"], f"M{x + 5} {y - 6}l4 4 7-8") if ok else (t["bad"], f"M{x + 6} {y - 11}l9 9m0-9l-9 9")
        out += [f'<circle cx="{x + 10.5}" cy="{y - 6.5}" r="10.5" fill="{color}"/>',
                f'<path d="{mark}" fill="none" stroke="{t["bg"]}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>',
                text(x + 32, y, repo, 18, t["ink"])]
    said = ", ".join(repo + (" passing" if ok else " failing") for repo, ok in results)
    return frame(836, 78 + rows * 34, f"Latest test runs on GitHub: {said}", t, out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from-json", help="draw the data in this file instead of calling the API")
    ap.add_argument("--save-json", help="also save the data here")
    args = ap.parse_args()
    if args.from_json:
        with open(args.from_json) as f:
            data = json.load(f)
    else:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("GITHUB_TOKEN is not set (or pass --from-json)")
        data = fetch(token)
    if args.save_json:
        with open(args.save_json, "w") as f:
            json.dump(data, f, indent=1)
    for theme, t in THEMES.items():
        for name, card in (("languages", languages), ("lately", lately), ("checks", checks)):
            with open(os.path.join(OUT_DIR, f"{name}-{theme}.svg"), "w") as f:
                f.write(card(data, t))


if __name__ == "__main__":
    main()
