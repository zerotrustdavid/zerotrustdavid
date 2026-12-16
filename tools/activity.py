"""
Draws the contributions panel on the profile from GitHub's public
contribution calendar.

The glass frame and the letter shapes are made once by design/build.py in the
profileassets repository and kept beside this script
(activity-frame-*.svg and glyphs.json): a wide panel for larger screens and a
phone panel. This script only adds the weekly bars and the figures to each, so
it needs nothing beyond the Python standard library.

Usage:
    python tools/activity.py LOGIN OUT_DIR             # reads GITHUB_TOKEN
    python tools/activity.py LOGIN OUT_DIR --data F    # a saved calendar, for testing

The figures are exactly what GitHub's calendar reports for the last 52 weeks.
If the request fails, the script exits non-zero and leaves the existing
images untouched, so the profile keeps the last good panel.
"""

import datetime as dt
import json
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}"""


def fetch(login, token):
    body = json.dumps({"query": QUERY, "variables": {"login": login}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql", data=body,
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "profile-activity"})
    with urllib.request.urlopen(req, timeout=30) as res:
        data = json.load(res)
    if data.get("errors"):
        raise SystemExit(f"GraphQL error: {data['errors']}")
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]


def num(v):
    s = f"{v:.1f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


class Type:
    def __init__(self, atlas):
        self.upem = atlas["upem"]
        self.adv = atlas["advance"]
        self.g = atlas["glyphs"]

    def width(self, s, size, tracking=0.0):
        return len(s) * (self.adv + tracking * self.upem) * size / self.upem - tracking * size

    def draw(self, s, size, x, y, fill, tracking=0.0, anchor="start"):
        w = self.width(s, size, tracking)
        if anchor == "end":
            x -= w
        elif anchor == "middle":
            x -= w / 2
        sc = size / self.upem
        step = (self.adv + tracking * self.upem) * sc
        out = []
        for i, ch in enumerate(s):
            d = self.g[ch]
            if d:
                out.append(f'<path transform="translate({num(x + i * step)} {num(y)}) scale({sc:.4f} {-sc:.4f})" d="{d}"/>')
        return f'<g fill="{fill}">{"".join(out)}</g>'


def summarise(weeks):
    weeks = [w["contributionDays"] for w in weeks if w["contributionDays"]][-52:]
    totals = [sum(d["contributionCount"] for d in w) for w in weeks]
    months = {}
    for w in weeks:
        for d in w:
            key = d["date"][:7]
            months[key] = months.get(key, 0) + d["contributionCount"]
    busiest = max(months.items(), key=lambda kv: (kv[1], kv[0])) if any(months.values()) else None
    return weeks, totals, busiest


def render(theme, weeks, totals, busiest, today, atlas, variant="wide"):
    t = atlas["themes"][theme]
    L = atlas["layouts"][variant]
    x0, y0, x1, y1 = L["chart"]
    T = Type(atlas)
    n = len(totals)
    step = (x1 - x0) / max(n, 1)
    bw = min(8.0, step * 0.6)
    top = max(totals) if totals and max(totals) > 0 else 1
    # The bars rise once when the image loads, left to right, then stay still.
    # The rule sits inside prefers-reduced-motion: no-preference, so anyone who
    # has asked for less motion sees the finished chart straight away.
    g = ['<style>@media (prefers-reduced-motion:no-preference){'
         '.b{transform-box:fill-box;transform-origin:50% 100%;animation:rise .9s cubic-bezier(.2,.7,.2,1) both}'
         '.f{animation:fade 1.2s ease-out .6s both}'
         '@keyframes rise{from{transform:scaleY(0)}to{transform:scaleY(1)}}'
         '@keyframes fade{from{opacity:0}to{opacity:1}}}</style>']
    g += [f'<defs><linearGradient id="bar-{theme}" x1="0" y1="0" x2="0" y2="1">'
         f'<stop offset="0" stop-color="{t["signal"]}" stop-opacity="1"/>'
         f'<stop offset="1" stop-color="{t["signal"]}" stop-opacity="0.35"/></linearGradient></defs>']
    last_label = -1e9
    for i, (days, v) in enumerate(zip(weeks, totals)):
        cx = x0 + step * (i + 0.5)
        if v > 0:
            h = max(4.0, (y1 - y0 - 6) * v / top)
            g.append(f'<rect class="b" style="animation-delay:{i * 22}ms" x="{num(cx - bw / 2)}" y="{num(y1 - h)}" '
                     f'width="{num(bw)}" height="{num(h)}" rx="{num(bw / 2)}" fill="url(#bar-{theme})"/>')
        else:
            g.append(f'<circle cx="{num(cx)}" cy="{num(y1 - 2)}" r="1.6" fill="{t["line"]}" fill-opacity="{num(min(t["line_op"] * 4, 0.6))}"/>')
        first = days[0]["date"]
        prev = weeks[i - 1][0]["date"] if i else None
        my, msize, mgap = L["months"]
        if (prev is None or prev[5:7] != first[5:7]) and cx - last_label > mgap:
            g.append(T.draw(MONTHS[int(first[5:7]) - 1], msize, cx, my, t["text2"], 0.1, "middle"))
            last_label = cx
    total = sum(totals)
    if busiest:
        y, m = busiest[0].split("-")
        label = f"{MONTHS[int(m) - 1]} {y}"
    else:
        label = "NONE YET"
    figures = []
    for (fx, fy, fsize, anchor), val in zip(L["figures"], [f"{total:,}", f"{max(totals):,}", label]):
        figures.append(T.draw(val, fsize, fx, fy, t["text"], -0.02 if val[0].isdigit() else 0.0, anchor))
    g.append(f'<g class="f">{"".join(figures)}</g>')
    ux, uy, usize, uanchor = L["updated"]
    g.append(T.draw(f"UPDATED {today.day} {MONTHS[today.month - 1]} {today.year}", usize, ux, uy, t["text2"], 0.12, uanchor))
    suffix = "" if variant == "wide" else "-" + variant
    with open(os.path.join(HERE, f"activity-frame{suffix}-{theme}.svg"), encoding="utf-8") as fh:
        frame = fh.read()
    assert "<!--ACTIVITY-->" in frame
    return frame.replace("<!--ACTIVITY-->", "".join(g))


def main():
    login, out_dir = sys.argv[1], sys.argv[2]
    if "--data" in sys.argv:
        with open(sys.argv[sys.argv.index("--data") + 1], encoding="utf-8") as fh:
            weeks = json.load(fh)
    else:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("GITHUB_TOKEN is not set")
        weeks = fetch(login, token)
    with open(os.path.join(HERE, "glyphs.json"), encoding="utf-8") as fh:
        atlas = json.load(fh)
    weeks, totals, busiest = summarise(weeks)
    if len(totals) < 52:
        raise SystemExit(f"expected 52 weeks, got {len(totals)}")
    today = dt.datetime.now(dt.timezone.utc).date()
    for theme in ("dark", "light"):
        for variant in atlas["layouts"]:
            svg = render(theme, weeks, totals, busiest, today, atlas, variant)
            suffix = "" if variant == "wide" else "-" + variant
            with open(os.path.join(out_dir, f"activity{suffix}-{theme}.svg"), "w", encoding="utf-8") as fh:
                fh.write(svg)
    print(f"{sum(totals)} contributions, busiest week {max(totals)}, busiest month {busiest}")


if __name__ == "__main__":
    main()
