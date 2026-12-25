"""Draws the project cards and the Second Opinion picture on the profile README.

    python3 .github/scripts/cards.py

They only change when I edit this file, so no workflow runs it. What's drawn is
real: Pathfinder Lab's routes are computed here, the CSV is that repo's own
example, the rent changes come from that repo's table, the power cuts from Crash-safe KV's tests, the Game Boy picture is a recorded game, and the Second Opinion
table comes from its benchmark run of December 24, 2026 (cases c17 and c13).
"""

import heapq
import os
from html import escape

OUT_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets"))
THEMES = {
    "light": dict(bg="#ffffff", border="#d1d9e0", ink="#1f2328", muted="#59636e", panel="#f6f8fa", cell="#e1e6eb",
                  wall="#8c959f", accent="#0969da", soft="#ddf4ff", second="#bc4c00", rough="#f3d9b1", good="#1a7f37"),
    "dark": dict(bg="#0d1117", border="#3d444d", ink="#f0f6fc", muted="#9198a1", panel="#151b23", cell="#262c36",
                 wall="#656c76", accent="#4493f8", soft="#132d4f", second="#f0883e", rough="#5a4122", good="#3fb950"),
}
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI','Helvetica Neue',Arial,sans-serif"
SERIF = "ui-serif,Georgia,Cambria,'Times New Roman',serif"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"

# Two cards fit side by side on a desktop. The empty strip below is the gap
# between rows, since a README can't set margins.
W, H, PANEL = 416, 216, 124
GAP_Y = 9


def text(x, y, s, size, fill, font=SANS, weight=400, anchor="start"):
    return (f'<text x="{x:g}" y="{y:g}" font-family="{font}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}" fill="{fill}" xml:space="preserve">{escape(s)}</text>')


def rect(x, y, w, h, fill, r=0):
    return f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{r}" fill="{fill}"/>'


# S start, G goal, # wall, ~ rough ground that costs 5 instead of 1
FIELD = """
.......#........
.S..~~~~~~~..G..
....~~~~~~~.....
..#.~~~~~~~..#..
..#..........#..
"""


def route(grid, cost):
    """The cheapest route, trying up, right, down, left like Pathfinder Lab does."""
    find = {ch: (r, c) for r, row in enumerate(grid) for c, ch in enumerate(row) if ch in "SG"}
    start, goal = find["S"], find["G"]
    best, prev, queue, order = {start: 0}, {}, [(0, 0, start)], 0
    while queue:
        d, _, cell = heapq.heappop(queue)
        if d > best[cell]:
            continue
        r, c = cell
        for n in ((r - 1, c), (r, c + 1), (r + 1, c), (r, c - 1)):
            if not (0 <= n[0] < len(grid) and 0 <= n[1] < len(grid[0])) or grid[n[0]][n[1]] == "#":
                continue
            if d + cost(grid[n[0]][n[1]]) < best.get(n, 1e9):
                best[n], prev[n] = d + cost(grid[n[0]][n[1]]), cell
                order += 1
                heapq.heappush(queue, (best[n], order, n))
    path = [goal]
    while path[-1] != start:
        path.append(prev[path[-1]])
    return path[::-1]


def pathfinder(t):
    grid = FIELD.strip().split("\n")
    size, pitch, x0, y0 = 17, 20, 50, 13
    out = [rect(x0 + c * pitch, y0 + r * pitch, size, size,
                {"#": t["wall"], "~": t["rough"]}.get(ch, t["cell"]), 3)
           for r, row in enumerate(grid) for c, ch in enumerate(row)]
    for color, cost in ((t["second"], lambda ch: 5 if ch == "~" else 1), (t["accent"], lambda ch: 1)):
        points = [(x0 + c * pitch + size / 2, y0 + r * pitch + size / 2) for r, c in route(grid, cost)]
        out.append(f'<polyline points="{" ".join(f"{x:g},{y:g}" for x, y in points)}" fill="none" stroke="{color}" '
                   'stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>')
    for x, y in (points[0], points[-1]):
        out.append(f'<circle cx="{x:g}" cy="{y:g}" r="6" fill="{t["bg"]}" stroke="{t["ink"]}" stroke-width="3"/>')
    return "".join(out)


def bookmarks(t):
    out = [text(24, 33, "GET", 13, t["good"], MONO, 700), text(56, 33, "/bookmarks?tag=python", 13, t["ink"], MONO),
           text(W - 24, 33, "200", 13, t["muted"], MONO, 400, "end")]
    out += [f'<rect x="24.5" y="48.5" width="{W - 49}" height="56" rx="6" fill="{t["bg"]}" stroke="{t["border"]}"/>',
            text(38, 72, "Python docs", 14, t["ink"], SANS, 600),
            text(38, 92, "https://docs.python.org/3/", 12, t["muted"], MONO),
            rect(W - 92, 60, 54, 20, t["soft"], 10), text(W - 65, 74.5, "python", 12, t["accent"], SANS, 600, "middle")]
    return "".join(out)


def csv_check(t, rows):
    xs = [24, 176, 290]
    out, seen = [], set()
    for i, row in enumerate(rows):
        y = 28 + i * 21
        if i and tuple(row) in seen:
            out.append(rect(16, y - 15, W - 32, 20, t["soft"], 4))
        seen.add(tuple(row))
        for x, cell in zip(xs, row):
            if cell.strip():
                out.append(text(x, y, cell, 12.5, t["muted"] if i == 0 else t["ink"], MONO, 600 if i == 0 else 400))
            else:
                out.append(f'<rect x="{x + .75}" y="{y - 12.25}" width="44" height="14.5" rx="3" fill="none" '
                           f'stroke="{t["second"]}" stroke-width="1.5" stroke-dasharray="3 2.5"/>')
    return "".join(out)


# The tiles of the emulator's Snake, one color number per pixel: wall, body, food and head.
SNAKE_TILES = {
    "1": "33333333 32223222 32223222 33333333 33333333 22223222 22223222 33333333",
    "2": "03333330 32222223 32222223 32222223 32222223 32222223 32222223 03333330",
    "3": "00003300 00030000 03333330 33233333 32333333 33333333 03333330 00333300",
    "4": "03333330 33333333 33033033 33033033 33333333 33333333 33333333 03333330",
}
LCD = ("#d3dcb4", "#9aa879", "#526147", "#1e2a23")


def gameboy(t):
    """43 moves of a real game, rows 8 to 13 of the screen. snake.txt has a line of tiles per move."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "snake.txt")) as f:
        moves = f.read().split()
    pixel, size, seconds = W / 160, W / 20, len(moves) * 0.13
    out = ['<clipPath id="p"><path d="M0 124V10A10 10 0 0 1 10 0H406A10 10 0 0 1 416 10V124Z"/></clipPath>'
           '<g clip-path="url(#p)" shape-rendering="crispEdges">', rect(0, 0, W, PANEL, LCD[0]), "<defs>"]
    for tile, rows in SNAKE_TILES.items():
        out.append(f'<g id="t{tile}">')
        for y, row in enumerate(rows.split()):
            x = 0
            while x < 8:
                end = x + 1
                while end < 8 and row[end] == row[x]:
                    end += 1
                if row[x] != "0":  # a little too wide and tall, so no gaps show between pixels
                    out.append(rect(x * pixel, y * pixel, (end - x) * pixel + .1, pixel + .1, LCD[int(row[x])]))
                x = end
        out.append("</g>")
    out.append("</defs>")
    for cell in range(len(moves[0])):
        place = f'x="{cell % 20 * size:g}" y="{cell // 20 * size:g}"'
        for tile in SNAKE_TILES:
            shown = [move[cell] == tile for move in moves]
            if all(shown):
                out.append(f'<use href="#t{tile}" {place}/>')
            elif any(shown):
                changes = [i for i in range(len(shown)) if i == 0 or shown[i] != shown[i - 1]]
                values = ";".join("visible" if shown[i] else "hidden" for i in changes)
                times = ";".join(f"{i / len(shown):.4g}" for i in changes)
                out.append(f'<use href="#t{tile}" {place} visibility="{values.split(";")[0]}"><animate '
                           f'attributeName="visibility" calcMode="discrete" dur="{seconds:g}s" repeatCount="indefinite" '
                           f'values="{values}" keyTimes="{times}"/></use>')
    return "".join(out + ["</g>"])


# Points added to the share of renters paying 30% or more of income, 2019 to 2025, and the 90% margin of error
RENT = [("New Jersey", 4.0, 1.7), ("Sussex", 24.0, 15.1), ("Essex", 4.4, 4.8), ("Camden", 0.8, 6.6), ("Salem", -13.2, 16.7)]


def rent(t):
    def x(points):
        return 236 + points * 3.9

    out = [f'<path d="M{x(0):g} 12V{PANEL - 10}" stroke="{t["wall"]}" stroke-width="1.5"/>']
    for i, (place, change, margin) in enumerate(RENT):
        y, color = 23 + i * 20, t["second"] if i == 0 else t["accent"]
        clear = abs(change) > margin
        out += [text(24, y + 4.5, place, 12.5, t["ink"], SANS, 600 if i == 0 else 400),
                f'<path d="M{x(change - margin):g} {y}H{x(change + margin):g}" stroke="{color}" stroke-width="2.5" stroke-linecap="round"/>',
                f'<circle cx="{x(change):g}" cy="{y}" r="4.5" fill="{color if clear else t["panel"]}" stroke="{color}" stroke-width="2"/>']
    return "".join(out)


def crash(t):
    """A log of finished writes, and one that the power cut stopped halfway."""
    out = []
    for i, label in enumerate(("put a", "put b", "del a")):
        x = 24 + i * 92
        out += [rect(x, 20, 84, 34, t["accent"], 5), text(x + 42, 42, label, 13, t["bg"], MONO, 600, "middle")]
    out += [f'<path d="M305 20H349L341 31L351 42L343 54H305A5 5 0 0 1 300 49V25A5 5 0 0 1 305 20Z" fill="none" '
            f'stroke="{t["second"]}" stroke-width="2"/>',
            text(322, 42, "put", 13, t["second"], MONO, 600, "middle"),
            f'<path d="M379 14L364 40H375L369 60L388 32H376Z" fill="{t["second"]}"/>',
            text(24, 92, "37,236", 21, t["ink"], SERIF, 600), text(100, 92, "simulated power cuts", 13, t["muted"]),
            text(254, 92, "0", 21, t["ink"], SERIF, 600), text(273, 92, "finished writes lost", 13, t["muted"])]
    return "".join(out)


SALES = [line.split(",") for line in """product,units,price
Notebook,3,4.50
Pen,,1.25
Notebook,3,4.50
Folder,2,""".split("\n")]

CARDS = {
    "crash-safe-kv": ("Crash-safe KV", "Java", "A small database that keeps every finished write",
                      "through a power cut. No libraries.", crash),
    "nj-rent-burden": ("NJ Rent Burden", "Python", "Which counties got harder to rent in? Census data",
                       "shows the state did, but can't rank its counties.", rent),
    "pathfinder-lab": ("Pathfinder Lab", "JavaScript", "Fewest moves (blue) or cheapest ground (orange)?",
                       "Paint a map and watch BFS, Dijkstra and A* search it.", pathfinder),
    "bookmark-api": ("Bookmark API", "Python", "Save links and filter them by tag.",
                     "FastAPI and SQLite, with tests.", bookmarks),
    "csv-quality-check": ("CSV Quality Check", "Python", "Finds missing cells, repeated rows and rows",
                          "with the wrong number of fields.", lambda t: csv_check(t, SALES)),
    "gameboy-cpu": ("Game Boy CPU", "Python", "The Game Boy's processor and screen, in plain",
                    "Python. That's Snake running on it. No sound.", gameboy),
}


def card(name, theme):
    t = THEMES[theme]
    title, language, line1, line2, draw = CARDS[name]
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H + GAP_Y}" '
        f'viewBox="0 0 {W} {H + GAP_Y}" role="img" aria-labelledby="t">',
        f'<title id="t">{escape(f"{title}: {line1} {line2}")}</title>',
        f'<clipPath id="c"><rect width="{W}" height="{H}" rx="10"/></clipPath>',
        f'<g clip-path="url(#c)">{rect(0, 0, W, H, t["bg"])}{rect(0, 0, W, PANEL, t["panel"])}'
        f'<path d="M0 {PANEL}.5H{W}" stroke="{t["border"]}"/></g>',
        draw(t),
        text(24, PANEL + 33, title, 19, t["ink"], SERIF, 600),
        text(W - 24, PANEL + 32, language, 13, t["muted"], SANS, 400, "end"),
        text(24, PANEL + 57, line1, 14, t["muted"]),
        text(24, PANEL + 77, line2, 14, t["muted"]),
        f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="9.5" fill="none" stroke="{t["border"]}"/>',
        "</svg>",
    ]) + "\n"


# (what was wrong, who raised it, who agreed when asked)
FINDINGS = [
    ("Length check forgets the packet id", {"Claude", "Gemini", "GPT"}, set()),
    ("Message handshake never finishes", {"GPT"}, {"Claude", "Gemini"}),
    ("URL parameter lands after the #", {"GPT"}, {"Claude", "Gemini"}),
]
MODELS = ("Claude", "Gemini", "GPT")


def second_opinion(theme):
    t = THEMES[theme]
    w, row, top = 836, 58, 66
    h = top + row * len(FINDINGS) + 8
    cols = [510, 636, 762]
    said = "; ".join(f"{what}: raised by {', '.join(m for m in MODELS if m in raised)}"
                     + (f", then {' and '.join(m for m in MODELS if m in agreed)} agreed" if agreed else "")
                     for what, raised, agreed in FINDINGS)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
        'aria-labelledby="t">',
        f'<title id="t">{escape(said)}</title>',
        f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="10" fill="{t["bg"]}" stroke="{t["border"]}"/>',
        text(28, 42, "Three findings from the benchmark", 21, t["muted"]),
    ]
    out += [text(x, 42, m, 21, t["ink"], SANS, 600, "middle") for x, m in zip(cols, MODELS)]
    for i, (what, raised, agreed) in enumerate(FINDINGS):
        y = top + i * row
        out += [f'<path d="M28 {y}.5H{w - 28}" stroke="{t["border"]}"/>', text(28, y + 37, what, 22, t["ink"], SERIF, 600)]
        for x, m in zip(cols, MODELS):
            if m in raised:
                out += [rect(x - 47, y + 13, 94, 33, t["accent"], 16.5),
                        text(x, y + 36, "found it", 19, t["bg"], SANS, 600, "middle")]
            elif m in agreed:
                out += [f'<rect x="{x - 46}" y="{y + 14}" width="92" height="31" rx="15.5" fill="none" '
                        f'stroke="{t["border"]}" stroke-width="2"/>',
                        text(x, y + 36, "agreed", 19, t["muted"], SANS, 400, "middle")]
    return "\n".join(out + ["</svg>"]) + "\n"


def main():
    for theme in THEMES:
        files = {f"card-{name}": card(name, theme) for name in CARDS}
        files["second-opinion"] = second_opinion(theme)
        for name, svg in files.items():
            with open(os.path.join(OUT_DIR, f"{name}-{theme}.svg"), "w") as f:
                f.write(svg)
    print(f"wrote {2 * (len(CARDS) + 1)} files to {OUT_DIR}")


if __name__ == "__main__":
    main()
