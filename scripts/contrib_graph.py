"""Self-hosted version of the classic 'activity graph': daily contributions
for the last 31 days as a line chart with points and a filled area.
Uses only the Python standard library."""
import datetime as dt
import json
import os
import sys
import urllib.request

USER = os.environ.get("GH_USER", "")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT = os.environ.get("OUT", "assets/contrib-graph.svg")
ACCENT = os.environ.get("ACCENT", "#ea7689")
DAYS = int(os.environ.get("DAYS", "31"))

QUERY = """query($login:String!){user(login:$login){contributionsCollection{
contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}"""


def fetch_days():
    if os.environ.get("MOCK"):  
        import random
        random.seed(11)
        today = dt.date.today()
        return [(today - dt.timedelta(days=i),
                 0 if random.random() < 0.3 else max(0, int(random.gauss(4, 3))))
                for i in range(60, -1, -1)]
    body = json.dumps({"query": QUERY, "variables": {"login": USER}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql", data=body,
        headers={"Authorization": f"bearer {TOKEN}",
                 "Content-Type": "application/json",
                 "User-Agent": "contrib-graph"})
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.load(r)
    user = (payload.get("data") or {}).get("user")
    if not user:
        sys.exit(f"Could not fetch contributions: {payload.get('errors')}")
    cal = user["contributionsCollection"]["contributionCalendar"]
    days = [(dt.date.fromisoformat(x["date"]), x["contributionCount"])
            for w in cal["weeks"] for x in w["contributionDays"]]
    today = dt.date.today()
    return [(d, n) for d, n in days if d <= today]


def smooth_path(pts, lo, hi):
    """Gentle curve through the points; control points are clamped so the
    line never dips below zero or above the top of the chart."""
    clamp = lambda y: max(lo, min(hi, y))
    k = 6.0  
    d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for i in range(len(pts) - 1):
        p0 = pts[i - 1] if i else pts[i]
        p1, p2 = pts[i], pts[i + 1]
        p3 = pts[i + 2] if i + 2 < len(pts) else p2
        c1 = (p1[0] + (p2[0] - p0[0]) / k, clamp(p1[1] + (p2[1] - p0[1]) / k))
        c2 = (p2[0] - (p3[0] - p1[0]) / k, clamp(p2[1] - (p3[1] - p1[1]) / k))
        d += (f" C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f}"
              f" {p2[0]:.1f},{p2[1]:.1f}")
    return d


def build(days):
    days = sorted(days)[-DAYS:]
    counts = [n for _, n in days]
    W, H = 900, 360
    L, R, T, B = 78, 34, 36, 78
    base, top = H - B, T
    peak = max(counts)
    step = int(os.environ.get("Y_STEP", "0"))
    if step <= 0:
        step = next(s for s in (2, 5, 10, 20, 50, 100, 200, 500)
                    if max(peak, 1) / s <= 12)
    ymax = max(2, -(-peak // step)) * step
    xs = lambda i: L + i * (W - L - R) / max(1, len(days) - 1)
    ys = lambda v: base - (v / ymax) * (base - top)
    pts = [(xs(i), ys(v)) for i, v in enumerate(counts)]

    line = smooth_path(pts, top, base)
    area = f"{line} L{pts[-1][0]:.1f},{base} L{pts[0][0]:.1f},{base} Z"

    grid = ""
    for k in range(ymax // step + 1):
        v = step * k
        y = ys(v)
        grid += (f'<line x1="{L}" x2="{W - R}" y1="{y:.1f}" y2="{y:.1f}" class="grid"/>'
                 f'<text x="{L - 12}" y="{y + 4:.1f}" class="lbl" text-anchor="end">{v}</text>')
    xlabels = ""
    for i, (d, _) in enumerate(days):
        x = xs(i)
        xlabels += (f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{top}" y2="{base}" class="vgrid"/>'
                    f'<text x="{x:.1f}" y="{base + 22}" class="lbl" text-anchor="middle">{d.day}</text>')
    dots = "".join(
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" class="pt" style="animation-delay:{1.2 + i * 0.03:.2f}s"/>'
        for i, (x, y) in enumerate(pts))

    first, last = days[0][0], days[-1][0]
    span = (f"{first.strftime('%b %d')} – {last.strftime('%b %d, %Y')}")

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Daily contributions, {span}">
<defs>
  <linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="{ACCENT}" stop-opacity="0.5"/>
    <stop offset="1" stop-color="{ACCENT}" stop-opacity="0"/>
  </linearGradient>
</defs>
<style>
  text {{ font-family: system-ui, "Segoe UI", Roboto, sans-serif; fill: {ACCENT}; }}
  .lbl {{ font-size: 12px; }}
  .axis {{ font-size: 14px; font-weight: 600; }}
  .grid {{ stroke: {ACCENT}; stroke-opacity: .22; stroke-dasharray: 3 5; }}
  .vgrid {{ stroke: {ACCENT}; stroke-opacity: .08; }}
  .pt {{ fill: #24292f; stroke: {ACCENT}; stroke-width: 2; animation: pop .4s ease-out backwards; }}
  @media (prefers-color-scheme: dark) {{ .pt {{ fill: #c9d1d9; }} }}
  .line {{ stroke-dasharray: 1; stroke-dashoffset: 0; animation: draw 1.6s ease-out; }}
  @keyframes draw {{ from {{ stroke-dashoffset: 1; }} to {{ stroke-dashoffset: 0; }} }}
  .area {{ animation: fade 1.6s ease-out; }}
  @keyframes fade {{ from {{ opacity: 0; }} to {{ opacity: 1; }} }}
  @keyframes pop {{ from {{ opacity: 0; }} to {{ opacity: 1; }} }}
</style>
{grid}
{xlabels}
<path d="{area}" fill="url(#fill)" class="area"/>
<path d="{line}" fill="none" stroke="{ACCENT}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round" pathLength="1" class="line"/>
{dots}
<text x="{(L + W - R) / 2:.0f}" y="{H - 28}" class="axis" text-anchor="middle">Days</text>
<text x="{(L + W - R) / 2:.0f}" y="{H - 10}" class="lbl" text-anchor="middle" fill-opacity=".7">{span}</text>
<text transform="translate(20 {(top + base) / 2:.0f}) rotate(-90)" class="axis" text-anchor="middle">Contributions</text>
</svg>
"""


def main():
    if not USER and not os.environ.get("MOCK"):
        sys.exit("Set GH_USER to the GitHub username.")
    svg = build(fetch_days())
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(svg)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
