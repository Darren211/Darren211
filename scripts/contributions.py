"""Build script-free contribution snakes from the repository owner's GitHub calendar."""

from datetime import date, timedelta
from itertools import groupby
import json
import os
from pathlib import Path
import sys
from urllib.request import Request, urlopen
from xml.etree import ElementTree

QUERY = """
query Calendar($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
  }
}"""
PITCH = 18
MARGIN = 26
COLORS = {"FIRST_QUARTILE": "#9786df", "SECOND_QUARTILE": "#fc8f98",
          "THIRD_QUARTILE": "#ffb17d", "FOURTH_QUARTILE": "#ffe38e"}


def get_calendar():
    payload = {"query": QUERY, "variables": {"login": os.environ["GITHUB_REPOSITORY_OWNER"]}}
    req = Request("https://api.github.com/graphql", data=json.dumps(payload).encode(),
                  headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
                           "Content-Type": "application/json", "User-Agent": "profile-calendar"})
    with urlopen(req, timeout=30) as response:
        result = json.load(response)
    if result.get("errors"):
        raise RuntimeError([e["message"] for e in result["errors"]])
    return result["data"]["user"]["contributionsCollection"]


def parse_calendar(data):
    calendar = data["contributionCalendar"]
    days = [(date.fromisoformat(day["date"]), day["contributionCount"], day["contributionLevel"])
            for week in calendar["weeks"] for day in week["contributionDays"]]
    if not 360 <= len(days) <= 371 or any(d != days[0][0] + timedelta(days=i)
                                         for i, (d, _, _) in enumerate(days)):
        raise ValueError("Incomplete calendar. Keeping previous artwork.")
    start = days[0][0] - timedelta(days=(days[0][0].weekday() + 1) % 7)
    cells = {divmod((d - start).days, 7): (count, level) for d, count, level in days}
    streak = max((len(list(g)) for active, g in groupby(days, lambda d: d[1] > 0)
                  if active), default=0)
    return cells, start, (data["totalCommitContributions"], calendar["totalContributions"], streak)


def route_for(cells):
    """Move east one column at a time. Sweep occupied rows without doubling back."""
    columns = max(x for x, y in cells) + 1
    targets = [sorted(r for (c, r), (n, _) in cells.items() if c == x and n)
               for x in range(columns)] + [[]]
    row = 0 if targets[0] else 3
    route = [(-2, row), (-1, row)]
    waves = (1, 5, 2, 6, 3, 0, 4, 1, 5, 0, 3)
    for x, occupied in enumerate(targets[:-1]):
        route.append((x, row))
        goal = row
        if occupied:
            goal = occupied[-1] if row <= occupied[0] else occupied[0]
        elif x % 4 == 1:
            goal = waves[(x // 4) % len(waves)]
        # Enter next week's run from one end, extending this turn if needed.
        upcoming = targets[x + 1]
        if upcoming and upcoming[0] < goal < upcoming[-1]:
            goal = upcoming[-1] if goal >= row else upcoming[0]
        step = 1 if goal >= row else -1
        route.extend((x, r) for r in range(row + step, goal + step, step))
        row = goal
    route.extend((x, route[-1][1]) for x in range(columns, columns + 12))
    return route


def animation(route):
    # Time by distance so the body follows the head at a constant speed.
    times = [0]
    directions = []
    for (x, y), (a, b) in zip(route, route[1:]):
        times.append(times[-1] + abs(a - x) + abs(b - y))
        directions.append(90 if b > y else -90 if b < y else 0)
    duration = times[-1]
    pct = lambda t: f"{100 * t / duration:.3f}%"
    speed = max(.095, min(.165, 19 / duration))
    shift = 14
    style = [f".move,.turn,.food{{animation-duration:{duration*speed:.4f}s;"
             f"animation-delay:var(--lag,{-shift*speed:.4f}s);animation-iteration-count:infinite;"
             "animation-timing-function:linear}",
             ".move{animation-name:walk}.turn{animation-name:look;animation-timing-function:step-end}"]
    walk, look = [], []
    for i, ((x, y), t) in enumerate(zip(route, times)):
        if i == 0 or i == len(route)-1 or directions[i] != directions[i-1]:
            walk.append(f"{pct(t)}{{transform:translate({x*PITCH:g}px,{y*PITCH:g}px)}}")
            if i < len(directions):
                look.append(f"{pct(t)}{{transform:rotate({directions[i]}deg)}}")
    style.append("@keyframes walk{" + "".join(walk) + "}")
    style.append("@keyframes look{" + "".join(look) + "}")
    return style, dict(zip(route, times)), pct, duration, speed, shift


def snake(route, shift, speed):
    body = []
    for i, color in enumerate(["#9afadf", "#65e8db", "#45d9de", "#45bceb", "#5e9ded",
                               "#768bf2", "#8875df", "#9769cd", "#8b5ab5", "#774e99"]):
        x, y = route[shift - i]
        size = 17 if i < 4 else 16 - (i - 4)
        body.append(f'<g class="move" style="--lag:{(i-shift)*speed:.4f}s" '
                    f'transform="translate({x*PITCH:g} {y*PITCH:g})">')
        if i == 0:
            body.append('<g class="turn"><path d="M8 0h5l3 -2m-3 2 3 2" stroke="#ff998f" '
                        'stroke-width="1.7" fill="none"/><rect x="-9" y="-9" width="19" height="18" '
                        'rx="6" fill="#96ffe3"/><path fill="#10193b" d="M3 -6h3v4H3zM3 2h3v4H3z"/></g>')
        else:
            body.append(f'<rect x="{-size/2}" y="{-size/2}" width="{size}" height="{size}" '
                        f'rx="4" fill="{color}"/>')
        body.append("</g>")
    return "".join(body)


def stats(values, width):
    commits, total, streak = values
    stats = [(f"{commits:,}", "COMMITS", "#83eadf",
              '<path d="M-13 0h7m12 0h7" stroke="currentColor" stroke-width="3"/>'
              '<circle r="6" fill="none" stroke="currentColor" stroke-width="3"/>'),
             (f"{total:,}", "CONTRIBUTIONS", "#ffd498",
              '<path d="M0-13 3-4 13 0 3 4 0 13 -3 4 -13 0 -3-4Z"/>'),
             (f"{streak}d", "BEST STREAK", "#ff9486",
              '<path d="M-9 3Q-10 0-5-6L-4-1Q2-5 0-14Q11-6 9 4A9 9 0 0 1-9 3"/>'
              '<path d="M-4 6Q-4 3 1-1L4 6A4 4 0 0 1-4 6" fill="#ffe090"/>')]
    items = []
    for x, (num, label, color, icon) in zip([.05, .34, .71], stats):
        if width < 700:
            items.append(f'<g transform="translate({width*x:.1f},30)" fill="{color}" color="{color}">'
                         f'{icon}<text x="22" y="9" font-size="28" font-weight="bold">{num}</text>'
                         f'<text x="-10" y="36" font-size="16" fill="#ced6ff">{label}</text></g>')
        else:
            items.append(f'<g transform="translate({width*x:.1f},34)" fill="{color}" color="{color}">'
                         f'{icon}<text x="23" y="7" font-size="23" font-weight="bold">{num}'
                         f'<tspan font-size="18" dx="12" fill="#d8dffa">{label}</tspan></text></g>')
    return "".join(items)


def render(data, compact=False):
    cells, start, values = parse_calendar(data)
    route = route_for(cells)
    style, times, pct, duration, speed, shift = animation(route)
    columns = max(x for x, _ in cells) + 1
    span = (columns + 1) // 2 if compact else columns
    width = span * PITCH + 2 * MARGIN
    first = 121 if compact else 91
    band = 219
    height = first + 187 + (band if compact else 0)
    totals = [sum(cells.get((x, y), (0,))[0] for y in range(7)) for x in range(columns)]
    peak = max(1, max(totals))
    definitions = ['''<linearGradient id="night" x2=".85" y2="1">
 <stop stop-color="#101835"/><stop offset=".56" stop-color="#1e2551"/>
 <stop offset="1" stop-color="#382558"/></linearGradient>
<linearGradient id="dawn" x2="0" y2="1"><stop stop-color="#ffa083" stop-opacity=".65"/>
 <stop offset="1" stop-color="#ff8b9e" stop-opacity=".05"/></linearGradient>''',
                   '<g id="player">' + snake(route, shift, speed) + '</g>']
    elements = [f'<rect width="{width}" height="{height}" rx="15" fill="url(#night)"/>',
                stats(values, width)]
    for index, offset in enumerate(range(0, columns, span)):
        count = min(columns - offset, span)
        top = first + index * band
        left = MARGIN + PITCH // 2
        elements.append(f'<g transform="translate({left} {top})">')
        # Label each month at its first Sunday. Skip a short partial month
        # at the left edge instead of dropping the first complete month.
        months = [(i, start + timedelta(weeks=offset+i)) for i in range(count)]
        labels = [(i, w) for i, w in months if w.day <= 7]
        if labels and labels[0][0] >= 3:
            labels.insert(0, months[0])
        for i, week in labels:
            tx = min(i * PITCH - 7, count * PITCH - 36)
            elements.append(f'<text x="{tx}" y="-19" font-size="{17 if compact else 15}" '
                            f'fill="#b2bee8">{week.strftime("%b")}</text>')
        for (x, y), (n, level) in cells.items():
            if not offset <= x < offset + count:
                continue
            cx, cy = (x-offset)*PITCH, y*PITCH
            square = f'<rect x="{cx-7}" y="{cy-7}" width="14" height="14" rx="3"'
            elements.append(square + ' fill="#93a5ea" fill-opacity=".17"/>')
            if not n:
                continue
            # Each lit tile disappears exactly as the head reaches it.
            hit = times[(x, y)]
            name = f'eat{x}_{y}'
            style.append(f'@keyframes {name}{{0%,{pct(hit-.3)}{{opacity:1}}'
                         f'{pct(hit+.3)},{pct(duration-4)}{{opacity:0}}100%{{opacity:1}}}}')
            elements.append(f'<g class="food" style="animation-name:{name}">'
                            + square + f' fill="{COLORS[level]}"/>'
                            + f'<path fill="#fff5d9" d="M{cx-4} {cy-4}h4v2h-4Z"/></g>')
        # The same uninterrupted motion wraps into the second half on phones.
        definitions.append(f'<clipPath id="board{index}"><rect x="-9" y="-11" '
                           f'width="{count*PITCH}" height="130"/></clipPath>')
        elements.append(f'<g clip-path="url(#board{index})"><use href="#player" '
                        f'transform="translate({-offset*PITCH} 0)"/></g>')
        # Weekly totals share the same vertical scale on both halves.
        points = [(i*PITCH, 165-round(totals[i+offset]/peak*32, 1)) for i in range(count)]
        path = 'M-7 165 ' + ' '.join(f'L{x} {y:g}' for x, y in points)
        path += f' L{(count-1)*PITCH+7} 165'
        elements.append(f'<path d="{path}Z" fill="url(#dawn)"/>'
                        f'<path d="{path}" fill="none" stroke="#fd9a90" stroke-width="2" '
                        'stroke-linejoin="round"/>')
        elements.extend(f'<circle cx="{x}" cy="{y:g}" r="3.6" fill="#ffe3a3"/>'
                        for x, y in points if y < 165)
        elements.append("</g>")

    title = f"{values[0]} commits, {values[1]} contributions, {values[2]}-day best streak"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width*2}" height="{height*2}" '
            f'viewBox="0 0 {width} {height}" font-family="ui-monospace,Consolas,monospace" role="img">\n'
            f'<title>{title}</title>\n'
            '<desc>Daily GitHub contributions over the past year, with weekly totals below.</desc>\n'
            '<style>@media (prefers-reduced-motion:no-preference){\n' + '\n'.join(style)
            + '\n}</style>\n<defs>\n' + '\n'.join(definitions) + '\n</defs>\n'
            + '\n'.join(elements) + '\n</svg>\n')


if __name__ == "__main__":
    data = get_calendar()
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for filename, compact in [("snake.svg", False), ("snake-mobile.svg", True)]:
        svg = render(data, compact)
        ElementTree.fromstring(svg)
        (out / filename).write_text(svg, encoding="utf-8")
        print(filename, len(svg), "bytes")
