"""Draws assets/header-light.svg and assets/header-dark.svg.

    python3 .github/scripts/header.py

The route isn't drawn by hand: it's the shortest way from A to B on the map
below, found with a breadth-first search that moves up, right, down or left. My
name counts as a wall. The script refuses a map with more than one shortest
route, so Pathfinder Lab's BFS gives this same route for the map.
"""

import os
from collections import deque

# "." open, "#" wall, blank is the space my name takes up
MAP = """
A....##...##...##..#.###.###....
..##.........#.....#.......#....
                  .#...#.#..#...
                  .#...#.##.#...
                  .###.##.....#.
##.........##...##......#..####.
#.....###..............##.##...B
"""

THEMES = {
    "light": dict(ink="#1f2328", open="#eaeef2", wall="#8c959f", route="#0969da", hole="#ffffff"),
    "dark": dict(ink="#f0f6fc", open="#1c2128", wall="#545d68", route="#4493f8", hole="#0d1117"),
}
SERIF = "ui-serif,Georgia,Cambria,'Times New Roman',serif"
CELL, PITCH, RADIUS = 22, 26, 4
OUT_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets"))


def parse(text):
    grid = text.strip("\n").split("\n")
    if len({len(row) for row in grid}) != 1:
        raise SystemExit("every row of the map has to be the same length")
    at = {ch: (r, c) for r, row in enumerate(grid) for c, ch in enumerate(row) if ch in "AB"}
    return grid, at["A"], at["B"]


def shortest_route(grid, start, goal):
    """The cells from start to goal, or an error unless exactly one route is shortest."""
    dist, ways, prev, queue = {start: 0}, {start: 1}, {}, deque([start])
    while queue:
        cell = r, c = queue.popleft()
        for nr, nc in ((r - 1, c), (r, c + 1), (r + 1, c), (r, c - 1)):
            if not (0 <= nr < len(grid) and 0 <= nc < len(grid[0])) or grid[nr][nc] in "# ":
                continue
            if (nr, nc) not in dist:
                dist[nr, nc], ways[nr, nc], prev[nr, nc] = dist[cell] + 1, ways[cell], cell
                queue.append((nr, nc))
            elif dist[nr, nc] == dist[cell] + 1:
                ways[nr, nc] += ways[cell]
    if ways.get(goal) != 1:
        raise SystemExit(f"the map needs exactly one shortest route, this one has {ways.get(goal, 0)}")
    route = [goal]
    while route[-1] != start:
        route.append(prev[route[-1]])
    return route[::-1]


def center(cell):
    r, c = cell
    return c * PITCH + CELL // 2, r * PITCH + CELL // 2


def squares(grid, chars, color):
    """One path with a square for every cell of these kinds, its corners rounded by the stroke."""
    side = CELL - 2 * RADIUS
    d = "".join(f"M{c * PITCH + RADIUS} {r * PITCH + RADIUS}h{side}v{side}h-{side}z"
                for r, row in enumerate(grid) for c, ch in enumerate(row) if ch in chars)
    return f'<path fill="{color}" stroke="{color}" stroke-width="{2 * RADIUS}" stroke-linejoin="round" d="{d}"/>'


def render(theme):
    t = THEMES[theme]
    grid, start, goal = parse(MAP)
    route = shortest_route(grid, start, goal)
    width, height = len(grid[0]) * PITCH - (PITCH - CELL), len(grid) * PITCH - (PITCH - CELL)
    gap = [r for r, row in enumerate(grid) if row[0] == " "]   # the rows the name sits in
    middle = (gap[0] * PITCH + gap[-1] * PITCH + CELL) / 2
    size = 62
    (ax, ay), (bx, by) = center(start), center(goal)
    line = " ".join("{},{}".format(*center(cell)) for cell in route)
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        'role="img" aria-labelledby="t d">',
        '<title id="t">Kenneth Park</title>',
        '<desc id="d">My name set into a grid with walls. A line takes the shortest route from the top left corner '
        'to the bottom right, going around the walls and the name.</desc>',
        squares(grid, ".AB", t["open"]),
        squares(grid, "#", t["wall"]),
        # cap height is about 0.7 of the font size, so this centres the capitals in the gap
        f'<text x="0" y="{middle + size * .35:.1f}" font-family="{SERIF}" font-size="{size}" font-weight="600" '
        f'letter-spacing="-.5" fill="{t["ink"]}">Kenneth Park</text>',
        # The route draws itself once. Without animation support it's simply there.
        "<style>@media (prefers-reduced-motion:no-preference){"
        ".r{stroke-dasharray:1;animation:r 2.4s .3s ease-in-out backwards}"
        ".b{animation:b .3s 2.6s ease-out backwards}"
        "@keyframes r{from{stroke-dashoffset:1}}@keyframes b{from{opacity:0}}}</style>",
        f'<polyline class="r" pathLength="1" points="{line}" fill="none" stroke="{t["route"]}" stroke-width="7" '
        'stroke-linecap="round" stroke-linejoin="round"/>',
        f'<circle cx="{ax}" cy="{ay}" r="6.5" fill="{t["hole"]}" stroke="{t["route"]}" stroke-width="5"/>',
        f'<circle class="b" cx="{bx}" cy="{by}" r="9" fill="{t["route"]}"/>',
        "</svg>",
    ]) + "\n"


def main():
    for theme in THEMES:
        path = os.path.join(OUT_DIR, f"header-{theme}.svg")
        with open(path, "w") as f:
            f.write(render(theme))
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
