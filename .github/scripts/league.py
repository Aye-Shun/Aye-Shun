"""Builds league.svg and league-dark.svg, a card with my League of Legends rank and last session.

The card isn't on the profile README at the moment. The data comes from
deeplol.gg's public read-only endpoints (no API key).

.github/workflows/league.yml runs this once a day and commits both files when
the card has changed. If deeplol can't be reached or doesn't know the Riot ID,
the run fails and the saved card stays as it is. To preview the card without
fetching, render saved data:

    python3 .github/scripts/league.py --from-json sample.json

Needs Pillow, to crop the rank emblem and shrink champion icons.
"""

import argparse
import base64
import http.client
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from PIL import Image

RIOT_ID = os.environ.get("RIOT_ID", "")             # "Name#TAG"
PLATFORM = os.environ.get("LOL_PLATFORM", "na1").lower()
QUEUE = int(os.environ.get("LOL_QUEUE", "420"))     # 420 = Ranked Solo/Duo, 440 = Ranked Flex
TZ = ZoneInfo(os.environ.get("LOL_TIMEZONE", "America/New_York"))
SESSION_GAP_MIN = 120    # a longer break than this between games ends a session (matches deeplol)
MATCH_LOOKBACK = 40      # most recent games (any queue) to look through for the latest session
SHOWN_GAMES = 6          # champion icons on the card (one row); the win/loss count covers the whole session
PER_ROW = 6
MIN_H = 272              # as tall as the stats card next to it
GAP_Y = 9                # empty strip that keeps rows of cards apart, since a README can't set margins
OUT_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
OUTPUTS = {"light": "league.svg", "dark": "league-dark.svg"}

QUEUES = {420: ("ranked_solo_5x5", "Ranked Solo/Duo"), 440: ("ranked_flex_sr", "Ranked Flex")}
DIVISIONS = {1: "I", 2: "II", 3: "III", 4: "IV"}
DEEPLOL = "https://b2c-api-cdn.deeplol.gg"
USER_AGENT = "profile-league-card (+https://github.com/Aye-Shun/Aye-Shun)"
DDRAGON = "https://ddragon.leagueoflegends.com"
CDRAGON = "https://raw.communitydragon.org/latest/plugins/rcp-fe-lol-static-assets/global/default/images"

# Same look as the other cards: a serif for the name, the system font for the rest
THEMES = {
    "light": dict(bg="#ffffff", border="#d1d9e0", ink="#1f2328", muted="#59636e", art="#e6eaef",
                  win="#1a7f37", loss="#cf222e", badge="#ffffff"),
    "dark": dict(bg="#0d1117", border="#3d444d", ink="#f0f6fc", muted="#9198a1", art="#212830",
                 win="#3fb950", loss="#ff7b72", badge="#0d1117"),
}
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI','Helvetica Neue',Arial,sans-serif"
SERIF = "ui-serif,Georgia,Cambria,'Times New Roman',serif"
APEX = {"MASTER", "GRANDMASTER", "CHALLENGER"}   # no divisions above Diamond

# What a dropped connection, an HTTP error or a garbled answer raises
NETWORK_ERRORS = (OSError, http.client.HTTPException, ValueError)
RETRY_WAITS = (5, 20, 60)   # seconds


def download(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


class DeeplolDown(Exception):
    """deeplol answered with errors or obviously incomplete data."""


class RiotIdNotFound(Exception):
    """deeplol says there is no player with this Riot ID (HTTP 404 from /summoner/summoner).

    That's not an outage: the player was most likely renamed, and retrying won't help.
    """


def deeplol(path, **params):
    """GET one of deeplol's read-only endpoints, retrying a few times on errors."""
    url = f"{DEEPLOL}{path}?{urllib.parse.urlencode(params)}"
    for wait in (*RETRY_WAITS, None):
        try:
            data = json.loads(download(url))
            if not isinstance(data, dict):
                raise ValueError(f"expected a JSON object, got {type(data).__name__}")
            return data
        except NETWORK_ERRORS as e:
            if getattr(e, "code", None) == 404 and path == "/summoner/summoner":
                raise RiotIdNotFound(f"HTTP 404 from {path}") from e
            if wait is None:
                raise DeeplolDown(f"{path}: {e}") from e
            time.sleep(wait)


def data_uri(im, size, fmt):
    """Shrink an image to fit size x size and return it as a data URI.

    Everything is embedded in the SVG, so keep it small: JPEG for the square
    champion art, a 256-colour PNG for the emblem (it needs transparency).
    """
    im = im.copy()
    im.thumbnail((size, size), Image.LANCZOS)
    buf = io.BytesIO()
    if fmt == "jpeg":
        im.convert("RGB").save(buf, "JPEG", quality=85, optimize=True)
    else:
        im.quantize(256, method=Image.Quantize.FASTOCTREE).save(buf, "PNG", optimize=True)
    return f"data:image/{fmt};base64," + base64.b64encode(buf.getvalue()).decode()


def emblem_uri(tier):
    """The tier's ranked emblem, cropped out of its big transparent canvas to a square."""
    im = Image.open(io.BytesIO(download(f"{CDRAGON}/ranked-emblem/emblem-{tier.lower()}.png"))).convert("RGBA")
    # ignore the faint outer glow when finding the emblem's edges
    im = im.crop(im.getchannel("A").point(lambda a: 255 if a > 40 else 0).getbbox())
    side = max(im.size)
    square = Image.new("RGBA", (side, side))
    square.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
    return data_uri(square, 192, "png")


def champion_icons():
    """championId -> (champion name, function returning its icon as a data URI)."""
    version = json.loads(download(f"{DDRAGON}/api/versions.json"))[0]
    data = json.loads(download(f"{DDRAGON}/cdn/{version}/data/en_US/champion.json"))["data"]

    def icon(file):
        im = Image.open(io.BytesIO(download(f"{DDRAGON}/cdn/{version}/img/champion/{file}"))).convert("RGB")
        return data_uri(im, 88, "jpeg")

    return {int(c["key"]): (c["name"], lambda f=c["image"]["full"]: icon(f)) for c in data.values()}


def recent_matches(puuid, platform, offset=0):
    """A page of the player's matches in every queue, newest first (deeplol ignores its queue filter)."""
    return deeplol("/match/matches", puu_id=puuid, platform_id=platform, offset=offset, count=20,
                   queue_type="ALL", champion_id=0, only_list=1, last_updated_at=0).get("match_id_list") or []


def session_games(puuid, platform, champs, page):
    """The player's latest run of games in QUEUE, newest first.

    `page` is the first page of recent_matches(). It mixes every queue, so each
    match is opened to check which one it was; match details are CDN-cached.
    """
    games, newer_start = [], None
    for offset in range(0, MATCH_LOOKBACK, 20):
        if offset:
            page = recent_matches(puuid, platform, offset)
        for m in page:
            match = deeplol("/match/match-cached", match_id=m["match_id"], platform_id=platform)
            info = match["match_basic_dict"]
            if info["queue_id"] != QUEUE:
                continue
            start = info["creation_timestamp"]
            if newer_start is not None and newer_start - (start + info["game_duration"]) > SESSION_GAP_MIN * 60:
                return games
            me = next(p for p in match["participants_list"] if p["puu_id"] == puuid)
            stats = me["final_stat_dict"]
            name, icon = champs.get(me["champion_id"], (f"Champion {me['champion_id']}", None))
            games.append({
                "champion": name,
                "result": "remake" if info["is_remake"] else "win" if me["is_win"] else "loss",
                "kda": f"{stats['kills']}/{stats['deaths']}/{stats['assists']}",
                "start": int(start * 1000),
                "duration": info["game_duration"],
                "icon": icon,
            })
            newer_start = start
        if len(page) < 20:
            break
    return games


def fetch():
    if "#" not in RIOT_ID:
        raise SystemExit('Set RIOT_ID to your Riot ID, like "Name#NA1"')
    name, tag = RIOT_ID.rsplit("#", 1)
    platform = PLATFORM.upper()
    who = deeplol("/summoner/summoner", riot_id_name=name, riot_id_tag_line=tag, platform_id=platform)
    who = who.get("summoner_basic_info_dict") or {}
    puuid = who.get("puu_id")
    if not puuid:
        raise DeeplolDown(f"no player {RIOT_ID} on {platform} (check the Riot ID, or deeplol is down)")

    queue_key, queue_name = QUEUES[QUEUE]
    entry = deeplol("/summoner/summoner-realtime", platform_id=platform, summoner_id="", puu_id=puuid)
    if "season_tier_info_dict" not in entry:
        raise DeeplolDown(f"no rank data: {str(entry)[:120]}")
    entry = entry["season_tier_info_dict"].get(queue_key) or {}
    tier = entry.get("tier") or None
    matches = recent_matches(puuid, platform)

    # Skip the match and icon downloads if there's no newer game and the rank hasn't moved.
    # Not deeplol's own "updated" time: that only changes when someone presses Update there,
    # while new games show up on their own.
    state = {"latest": matches[0]["match_id"] if matches else None,
             **{k: entry.get(k) for k in ("tier", "division", "league_points", "wins", "losses")}}
    if previous_state() == state and os.environ.get("LEAGUE_FORCE") != "true":
        return None

    games = session_games(puuid, platform, champion_icons(), matches)
    if not games and entry.get("wins", 0) + entry.get("losses", 0) > 0:
        # ranked games on record but none in the match list: deeplol is mid-hiccup
        raise DeeplolDown("empty match list for a player with ranked games")
    for i, g in enumerate(games):   # newest first, like deeplol's list
        g["icon"] = g["icon"]() if g["icon"] and i < SHOWN_GAMES else None

    return {
        "riot_id": f"{who['riot_id_name']}#{who['riot_id_tag_line']}",
        "platform": PLATFORM,
        "queue": queue_name,
        "tier": tier,
        "division": DIVISIONS.get(entry.get("division")),
        "lp": entry.get("league_points", 0),
        "wins": entry.get("wins", 0),
        "losses": entry.get("losses", 0),
        "emblem": emblem_uri(tier) if tier else None,
        "games": games,
        "state": state,
    }


def previous_state():
    """The data the saved cards were built from, or None if either card is missing or unreadable."""
    states = []
    for name in OUTPUTS.values():
        try:
            with open(os.path.join(OUT_DIR, name)) as f:
                m = re.search(r"<!-- card-state (\{.*?\}) -->", f.read(4096))
            states.append(json.loads(m.group(1)) if m else None)
        except (OSError, ValueError):
            return None
    return states[0] if states[0] == states[1] else None


def server_name(platform):
    names = {"eun1": "EUNE", "la1": "LAN", "la2": "LAS", "oc1": "OCE", "sg2": "SG", "tw2": "TW", "vn2": "VN"}
    return names.get(platform, platform.rstrip("0123456789").upper())


def count(n, one, many):
    return f"{n:,} {one if n == 1 else many}"


def session_when(games):
    """When the session was and how long its games took: 'Dec 23, 50 min'."""
    first, last = (datetime.fromtimestamp(g["start"] / 1000, TZ) for g in (games[-1], games[0]))   # newest first
    if first.date() == last.date():
        days = f"{last:%b} {last.day}"
    elif first.month == last.month:
        days = f"{first:%b} {first.day}–{last.day}"
    else:
        days = f"{first:%b} {first.day}–{last:%b} {last.day}"
    hours, minutes = divmod(sum(g.get("duration", 0) for g in games) // 60, 60)
    played = " ".join([f"{hours} h"] * bool(hours) + [f"{minutes} min"] * bool(minutes))
    return f"{days}, {played}" if played else days


def render(s, theme="light"):
    c = THEMES[theme]
    tier, games = s["tier"], s["games"]
    if tier:
        division = f" {s['division']}" if s["division"] and tier not in APEX else ""
        rank = f"{tier.title()}{division}, {s['lp']} LP"
    else:
        rank = "Unranked"
    played = s["wins"] + s["losses"]
    season = (f"{count(s['wins'], 'win', 'wins')} and {count(s['losses'], 'loss', 'losses')} this season"
              f" ({s['wins'] / played:.0%})" if played else "No ranked games this season yet")
    wins, losses = (sum(g["result"] == r for g in games) for r in ("win", "loss"))
    session = f"{count(wins, 'win', 'wins')}, {count(losses, 'loss', 'losses')}"
    queue = f"{s['queue']}, {server_name(s['platform'])}"
    name, tag = s["riot_id"].rsplit("#", 1)
    summary = (f"League of Legends, {s['riot_id']}. {queue}: {rank}. {season}. "
               + (f"Last session: {session}." if games else "No recent ranked games."))

    W, pad, emb, icon, row_h = 416, 24, 72, 42, 74
    ix = pad + emb + 16
    rule_y = pad + emb + 14
    head_y = rule_y + 30
    icons_y = head_y + 16
    shown = games[:SHOWN_GAMES]
    rows = -(-len(shown) // PER_ROW)
    step = (W - 2 * pad - icon) / (PER_ROW - 1)   # a full row reaches both margins
    H = max(MIN_H, (icons_y + rows * row_h if shown else head_y) + 40)
    foot_y = H - 20
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H + GAP_Y}" '
        f'viewBox="0 0 {W} {H + GAP_Y}" '
        'role="img" aria-labelledby="t">',
        *([f"<!-- card-state {json.dumps(s['state'], separators=(',', ':'))} -->"] if s.get("state") else []),
        f'<title id="t">{escape(summary)}</title>',
        "<style>"
        f".n{{font-family:{SERIF};font-size:19px;font-weight:600;fill:{c['ink']}}}"
        f".b,.m,.w{{font-family:{SANS};font-size:14px;fill:{c['ink']}}}"
        f".b,.w{{font-weight:600}}.m{{fill:{c['muted']}}}.k{{font-size:13px}}"
        f".w{{font-size:11px;fill:{c['badge']}}}"
        "</style>",
        f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="10" fill="{c["bg"]}" stroke="{c["border"]}"/>',
    ]
    if s["emblem"]:
        out.append(f'<image href="{s["emblem"]}" x="{pad}" y="{pad}" width="{emb}" height="{emb}"/>')
    else:
        out.append(f'<circle cx="{pad + emb / 2:g}" cy="{pad + emb / 2:g}" r="{emb / 2 - 8:g}" fill="{c["art"]}"/>')
    out += [
        f'<text class="n" x="{ix}" y="{pad + 20}">{escape(name)}<tspan fill="{c["muted"]}" font-weight="400">'
        f'#{escape(tag)}</tspan></text>',
        f'<text class="b" x="{ix}" y="{pad + 44}">{escape(rank)}<tspan class="m" font-weight="400" dx="10">'
        f'{escape(queue)}</tspan></text>',
        f'<text class="m" x="{ix}" y="{pad + 66}">{escape(season)}</text>',
        f'<path d="M{pad} {rule_y}.5H{W - pad}" stroke="{c["border"]}"/>',
    ]

    if games:
        out.append(f'<text class="b" x="{pad}" y="{head_y}">Last session<tspan class="m" font-weight="400" dx="10">'
                   f'{session}</tspan></text>'
                   f'<text class="m" x="{W - pad}" y="{head_y}" text-anchor="end">{session_when(games)}</text>')
    else:
        out.append(f'<text class="m" x="{pad}" y="{head_y}">No recent {escape(s["queue"])} games</text>')
    for i, g in enumerate(shown):
        x, y = round(pad + (i % PER_ROW) * step, 1), icons_y + (i // PER_ROW) * row_h
        mid = f"{x + icon / 2:g}"
        color = c.get(g["result"], c["muted"])   # a remake is neither
        if g["icon"]:
            art = (f'<clipPath id="g{i}"><rect x="{x}" y="{y}" width="{icon}" height="{icon}" rx="8"/></clipPath>'
                   f'<image href="{g["icon"]}" x="{x}" y="{y}" width="{icon}" height="{icon}" clip-path="url(#g{i})"/>')
        else:
            art = (f'<rect x="{x}" y="{y}" width="{icon}" height="{icon}" rx="8" fill="{c["art"]}"/>'
                   f'<text class="m k" x="{mid}" y="{y + 26}" text-anchor="middle">{escape(g["champion"][:3])}</text>')
        # the letter means the result doesn't depend on telling the colors apart
        letter = {"win": "W", "loss": "L"}.get(g["result"], "R")
        out.append(f'<g><title>{escape(g["champion"])}, {g["result"]}, {g["kda"]}</title>{art}'
                   f'<circle cx="{x + icon - 4:g}" cy="{y + icon - 4}" r="10" fill="{color}" stroke="{c["bg"]}" stroke-width="2"/>'
                   f'<text class="w" x="{x + icon - 4:g}" y="{y + icon}" text-anchor="middle">{letter}</text>'
                   f'<text class="m k" x="{mid}" y="{y + icon + 22}" text-anchor="middle">{g["kda"]}</text></g>')
    more = f"{len(games) - len(shown)} earlier games not shown. " if len(games) > len(shown) else ""
    out.append(f'<text class="m k" x="{pad}" y="{foot_y}">{more}Data from deeplol.gg</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def save(stats):
    """Write both cards, unless they'd look the same as the saved ones. Returns whether it wrote."""
    def visible(svg):
        return re.sub(r"<!-- card-state .*? -->", "", svg)

    cards = {os.path.join(OUT_DIR, name): render(stats, theme) for theme, name in OUTPUTS.items()}
    saved = {}
    for path in cards:
        if os.path.exists(path):
            with open(path) as f:
                saved[path] = f.read()
    if all(visible(saved.get(path, "")) == visible(svg) for path, svg in cards.items()):
        return False   # say, a new ARAM game: not worth a commit
    for path, svg in cards.items():
        with open(path, "w") as f:
            f.write(svg)
        print(f"wrote {path}")
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from-json", help="render data saved in this file instead of fetching it")
    args = ap.parse_args()
    if args.from_json:
        with open(args.from_json) as f:
            stats = json.load(f)
    else:
        try:
            stats = fetch()
        except RiotIdNotFound:
            print(f"::error::deeplol doesn't know the Riot ID {RIOT_ID!r} on {PLATFORM.upper()} (HTTP 404), "
                  "so it was probably renamed. Update the RIOT_ID repository variable "
                  "(Settings > Secrets and variables > Actions > Variables).")
            sys.exit(1)
        except (DeeplolDown, *NETWORK_ERRORS) as e:
            print(f"::error::couldn't fetch the League data, so the saved card stays as it is: {e}")
            sys.exit(1)
    if stats is None or not save(stats):
        print("nothing new since the last card")


if __name__ == "__main__":
    main()
