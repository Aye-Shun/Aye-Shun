"""Builds spotify.svg and spotify-dark.svg, a card of the tracks I played most recently on Spotify.

Spotify returns an empty play history for my account at the moment, so the
branch holds two blank images and the README shows nothing in their place. The
card appears by itself once there are tracks.

.github/workflows/spotify.yml runs this every hour with the SPOTIFY_CLIENT_ID,
SPOTIFY_CLIENT_SECRET and SPOTIFY_REFRESH_TOKEN secrets (spotify_auth.py sets
them up) and publishes both files to the spotify-card branch. If the secrets are
missing or the history is empty, it leaves that branch alone. To preview the
card, render saved data instead of calling Spotify:

    python3 .github/scripts/spotify.py --from-json sample.json

Needs Pillow, to shrink the album art that gets embedded in the SVG.
"""

import argparse
import base64
import io
import json
import os
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from PIL import Image

OUT = os.environ.get("CARD_OUT", "spotify.svg")   # the light card; the dark one is written next to it as -dark
TZ = ZoneInfo(os.environ.get("CARD_TIMEZONE", "America/New_York"))
RECENT = 4   # tracks listed under the last played one

# Same look as the header and stats card: calm, a serif for titles, no gradients
THEMES = {
    "light": dict(bg="#ffffff", border="#d1d9e0", ink="#1f2328", muted="#59636e", accent="#0969da", art="#e6eaef"),
    "dark": dict(bg="#0d1117", border="#3d444d", ink="#f0f6fc", muted="#9198a1", accent="#4493f8", art="#212830"),
}
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI','Helvetica Neue',Arial,sans-serif"
SERIF = "ui-serif,Georgia,Cambria,'Times New Roman',serif"


def get_json(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "profile-spotify-card", **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def art_uri(url, size):
    req = urllib.request.Request(url, headers={"User-Agent": "profile-spotify-card"})
    with urllib.request.urlopen(req, timeout=30) as r:
        im = Image.open(io.BytesIO(r.read())).convert("RGB")
    im.thumbnail((size, size), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def fetch(client_id, client_secret, refresh_token):
    auth = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    token = get_json("https://accounts.spotify.com/api/token",
                     data=urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": refresh_token}).encode(),
                     headers={"Authorization": f"Basic {auth}", "Content-Type": "application/x-www-form-urlencoded"})
    items = get_json("https://api.spotify.com/v1/me/player/recently-played?limit=20",
                     headers={"Authorization": f"Bearer {token['access_token']}"})["items"]
    tracks, last_uri = [], None
    for it in items:
        t = it["track"]
        if t["uri"] == last_uri:
            continue   # the same song played twice in a row
        last_uri = t["uri"]
        images = sorted(t["album"]["images"], key=lambda i: i.get("width") or 0)
        tracks.append({
            "name": t["name"],
            "artists": ", ".join(a["name"] for a in t["artists"]),
            "played_at": it["played_at"],
            "art_url": next((i["url"] for i in images if (i.get("width") or 0) >= 200), images[-1]["url"] if images else None),
            "small_url": images[0]["url"] if images else None,
        })
        if len(tracks) > RECENT:
            break
    for i, t in enumerate(tracks):   # big art for the last played track, thumbnails for the rest
        big, small = t.pop("art_url"), t.pop("small_url")
        src, size = (big, 224) if i == 0 else (small, 72)
        t["art"] = art_uri(src, size) if src else None
    return {"tracks": tracks}


def fit(text, max_px, char_px):
    """Cut text to roughly max_px wide, assuming every character is char_px wide (a safe upper
    bound for proportional fonts) and counting wide (CJK) characters as two."""
    out, used = "", 0
    for ch in text:
        w = char_px * (2 if unicodedata.east_asian_width(ch) in "WF" else 1)
        if used + w > max_px:
            return out.rstrip() + "…"
        out, used = out + ch, used + w
    return out


def when(played_at):
    t = datetime.fromisoformat(played_at.replace("Z", "+00:00")).astimezone(TZ)
    return f"{t:%b} {t.day}, {t.hour % 12 or 12}:{t:%M} {'AM' if t.hour < 12 else 'PM'}"


# Empty strip that keeps rows of cards apart, since a README can't set margins
GAP_Y = 9


def render(s, theme="light"):
    c = THEMES[theme]
    W, pad, art = 416, 24, 84
    tracks = s["tracks"]
    ix = pad + art + 16
    top_y = pad
    list_y = top_y + art + 44
    row_h = 44
    rest = tracks[1:]
    H = (list_y + (len(rest) - 1) * row_h + 38) if rest else (top_y + art + pad if tracks else 88)
    first = tracks[0] if tracks else None
    summary = (f"Last played on Spotify: {first['name']} by {first['artists']}" if first else "No recently played tracks")
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H + GAP_Y}" '
        f'viewBox="0 0 {W} {H + GAP_Y}" '
        f'role="img" aria-labelledby="t">',
        f'<title id="t">{escape(summary)}</title>',
        "<style>"
        f".n{{font-family:{SERIF};font-size:18px;font-weight:600;fill:{c['ink']}}}"
        f".b{{font-family:{SANS};font-size:14px;fill:{c['ink']}}}"
        f".m{{font-family:{SANS};font-size:13px;fill:{c['muted']}}}"
        f".a{{font-family:{SANS};font-size:13px;font-weight:600;fill:{c['accent']}}}"
        "</style>",
        f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="10" fill="{c["bg"]}" stroke="{c["border"]}"/>',
    ]
    if first:
        art_el = (f'<image href="{first["art"]}" x="{pad}" y="{top_y}" width="{art}" height="{art}" clip-path="url(#art)"/>'
                  if first["art"] else f'<rect x="{pad}" y="{top_y}" width="{art}" height="{art}" rx="8" fill="{c["art"]}"/>')
        out += [
            f'<defs><clipPath id="art"><rect x="{pad}" y="{top_y}" width="{art}" height="{art}" rx="8"/></clipPath></defs>',
            art_el,
            f'<rect x="{pad + .5}" y="{top_y + .5}" width="{art - 1}" height="{art - 1}" rx="7.5" fill="none" stroke="{c["border"]}"/>',
            f'<text class="a" x="{ix}" y="{top_y + 13}">Last played</text>'
            f'<text class="m" x="{ix}" y="{top_y + 31}">{when(first["played_at"])}</text>',
            f'<text class="n" x="{ix}" y="{top_y + 57}">{escape(fit(first["name"], W - pad - ix, 11.4))}</text>',
            f'<text class="b" x="{ix}" y="{top_y + 78}">{escape(fit(first["artists"], W - pad - ix, 8.1))}</text>',
        ]
    else:
        out.append(f'<text class="m" x="{pad}" y="{H / 2 + 5:g}">Nothing played recently</text>')

    if rest:
        out.append(f'<line x1="{pad}" y1="{list_y - 30}" x2="{W - pad}" y2="{list_y - 30}" stroke="{c["border"]}"/>')
        for i, t in enumerate(rest):
            y = list_y + i * row_h
            thumb = (f'<clipPath id="a{i}"><rect x="{pad}" y="{y - 18}" width="32" height="32" rx="5"/></clipPath>'
                     f'<image href="{t["art"]}" x="{pad}" y="{y - 18}" width="32" height="32" clip-path="url(#a{i})"/>'
                     if t["art"] else f'<rect x="{pad}" y="{y - 18}" width="32" height="32" rx="5" fill="{c["art"]}"/>')
            label = fit(f'{t["name"]}, {t["artists"]}', W - 2 * pad - 44 - 118, 8.1)
            out.append(f'{thumb}<text class="b" x="{pad + 44}" y="{y + 4}">{escape(label)}</text>'
                       f'<text class="m" x="{W - pad}" y="{y + 4}" text-anchor="end">{when(t["played_at"])}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def dark_path(path):
    root, ext = os.path.splitext(path)
    return f"{root}-dark{ext}"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from-json", help="render data saved in this file instead of calling Spotify")
    args = ap.parse_args()
    if args.from_json:
        with open(args.from_json) as f:
            data = json.load(f)
    else:
        creds = [os.environ.get(k) for k in ("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "SPOTIFY_REFRESH_TOKEN")]
        if not all(creds):
            print("::notice::Spotify isn't connected yet (run spotify_auth.py), so there's no card to build")
            return
        data = fetch(*creds)
        if not data["tracks"]:
            print("::notice::Spotify returned no recent tracks; keeping the last published card")
            return
    os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
    for theme, path in (("light", OUT), ("dark", dark_path(OUT))):
        with open(path, "w") as f:
            f.write(render(data, theme))
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
