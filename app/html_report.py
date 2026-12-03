"""Write report.html: a self-contained summary page that sits next to the report card images."""
import html
from datetime import datetime

from .psi import CATEGORIES


def _rating(score):
    return "na" if score is None else "good" if score >= 90 else "average" if score >= 50 else "poor"


def _chip(score):
    return f'<span class="chip {_rating(score)}">{"-" if score is None else score}</span>'


def _avg(values):
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values)) if values else None


def write(path, sites: list[dict], strategies: list[str], brand: str, source_name: str):
    e = html.escape
    stats = []
    for s in strategies:
        perf = _avg([site["results"][s]["scores"]["performance"] for site in sites if site["results"].get(s)])
        stats.append((f"Avg {s} performance", _chip(perf)))
    ok = sum(1 for site in sites if not site["errors"])
    stats.insert(0, ("Websites tested", f'<b class="big">{ok}/{len(sites)}</b>'))

    head = "".join(f'<th colspan="{len(CATEGORIES)}" class="grp {s}">{s.capitalize()}</th>' for s in strategies)
    sub = "".join(f'<th data-sort="num">{label}</th>' for _ in strategies for _, label in CATEGORIES)
    rows, cards = [], []
    for i, site in enumerate(sites, 1):
        cells = []
        for s in strategies:
            res = site["results"].get(s)
            for key, _ in CATEGORIES:
                score = res["scores"].get(key) if res else None
                cells.append(f'<td data-v="{-1 if score is None else score}">{_chip(score)}</td>')
        links = " ".join(
            f'<a href="{e(site["results"][s]["report_link"])}" target="_blank" rel="noopener">{s.capitalize()} PSI</a>'
            for s in strategies if site["results"].get(s)
        )
        err = "".join(f'<div class="err">{e(s)}: {e(m)}</div>' for s, m in site["errors"].items())
        rows.append(
            f'<tr><td data-v="{i}">{i}</td><td class="site"><a href="{e(site["url"])}" target="_blank" rel="noopener">{e(site["url"])}</a>{err}</td>'
            f'{"".join(cells)}<td class="links">{links}</td></tr>'
        )
        for s in strategies:
            if site["cards"].get(s):
                cards.append(f'<a class="card" href="{e(site["cards"][s])}" target="_blank"><img loading="lazy" src="{e(site["cards"][s])}" alt="{e(site["url"])} {s}"></a>')

    stat_html = "".join(f'<div class="stat"><span>{e(k)}</span>{v}</div>' for k, v in stats)
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(brand)} - PageSpeed Report</title>
<style>
:root {{ --ink:#1f2937; --muted:#6b7280; --line:#e5e7eb; --bg:#f8fafc; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; font:14px/1.5 "Segoe UI", system-ui, sans-serif; color:var(--ink); background:var(--bg); }}
header {{ background:#0f172a; color:#fff; padding:24px 32px; }}
header h1 {{ margin:0; font-size:22px; }} header p {{ margin:4px 0 0; color:#cbd5e1; }}
main {{ padding:24px 32px; max-width:1500px; margin:auto; }}
.stats {{ display:flex; gap:16px; flex-wrap:wrap; margin-bottom:24px; }}
.stat {{ background:#fff; border:1px solid var(--line); border-radius:12px; padding:14px 20px; display:flex; flex-direction:column; gap:6px; min-width:180px; }}
.stat span {{ color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.04em; }}
.big {{ font-size:24px; }} .stat .chip {{ align-self:flex-start; font-size:18px; }}
.wrap {{ overflow-x:auto; background:#fff; border:1px solid var(--line); border-radius:12px; }}
table {{ border-collapse:collapse; width:100%; }}
th, td {{ padding:8px 10px; border-bottom:1px solid var(--line); text-align:center; white-space:nowrap; }}
th {{ background:#f1f5f9; font-size:12px; cursor:pointer; user-select:none; }}
th.grp.mobile {{ background:#e0e7ff; }} th.grp.desktop {{ background:#dcfce7; }}
td.site {{ text-align:left; white-space:normal; min-width:240px; }}
td.links a {{ margin:0 4px; }}
a {{ color:#1d4ed8; text-decoration:none; }} a:hover {{ text-decoration:underline; }}
.chip {{ display:inline-block; min-width:38px; padding:3px 8px; border-radius:999px; font-weight:700; }}
.chip.good {{ background:#d1fadf; color:#067647; }} .chip.average {{ background:#fef0c7; color:#b54708; }}
.chip.poor {{ background:#fee4e2; color:#b42318; }} .chip.na {{ background:#f2f4f7; color:#667085; }}
.err {{ color:#b42318; font-size:12px; }}
h2 {{ margin:32px 0 12px; font-size:18px; }}
.cards {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(420px, 1fr)); gap:16px; }}
.card img {{ width:100%; border-radius:10px; border:1px solid var(--line); display:block; background:#fff; }}
</style></head><body>
<header><h1>{e(brand)} - PageSpeed Insights Report</h1>
<p>{e(source_name)} &middot; generated {datetime.now().strftime("%d %b %Y, %H:%M")} &middot; 90-100 good, 50-89 needs improvement, 0-49 poor</p></header>
<main>
<div class="stats">{stat_html}</div>
<div class="wrap"><table id="t"><thead>
<tr><th rowspan="2" data-sort="num">#</th><th rowspan="2" data-sort="text">Website</th>{head}<th rowspan="2">Full reports</th></tr>
<tr>{sub}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>
<h2>Report cards</h2>
<div class="cards">{"".join(cards)}</div>
</main>
<script>
// Click a column header to sort by it
const table = document.getElementById("t");
const cols = [...table.querySelectorAll("thead th[data-sort]")];
const colIndex = th => th.parentElement.rowIndex === 0 ? [...th.parentElement.children].indexOf(th) : 2 + [...th.parentElement.children].indexOf(th);
cols.forEach(th => th.addEventListener("click", () => {{
  const i = colIndex(th), asc = th.dataset.dir !== "asc";
  cols.forEach(c => delete c.dataset.dir); th.dataset.dir = asc ? "asc" : "desc";
  const body = table.tBodies[0];
  [...body.rows].sort((a, b) => {{
    const x = a.cells[i], y = b.cells[i];
    const r = th.dataset.sort === "num" ? (+x.dataset.v) - (+y.dataset.v) : x.textContent.localeCompare(y.textContent);
    return asc ? r : -r;
  }}).forEach(r => body.appendChild(r));
}}));
</script>
</body></html>"""
    path.write_text(page, encoding="utf-8")
