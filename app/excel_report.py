"""Write results.xlsx: a colour-coded Summary sheet plus a Details sheet."""
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .psi import CATEGORIES

FILLS = {
    "good": PatternFill("solid", fgColor="D1FADF"),
    "average": PatternFill("solid", fgColor="FEF0C7"),
    "poor": PatternFill("solid", fgColor="FEE4E2"),
}
TEXT = {"good": "067647", "average": "B54708", "poor": "B42318"}
HEAD_FILL = PatternFill("solid", fgColor="0F172A")
GROUP_FILL = {"mobile": PatternFill("solid", fgColor="E0E7FF"), "desktop": PatternFill("solid", fgColor="DCFCE7")}
THIN = Side(style="thin", color="E5E7EB")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
VERDICT = {"FAST": "Passed", "AVERAGE": "Needs improvement", "SLOW": "Failed"}
DEVICE_COLS = [(k, label) for k, label in CATEGORIES] + [("LCP", "LCP"), ("TBT", "TBT"), ("CLS", "CLS")]


def _rating(score):
    return None if score is None else "good" if score >= 90 else "average" if score >= 50 else "poor"


def _style(cell, rating=None, bold=False):
    cell.border = BORDER
    cell.alignment = CENTER
    if rating:
        cell.fill = FILLS[rating]
        cell.font = Font(bold=True, color=TEXT[rating])
    elif bold:
        cell.font = Font(bold=True)


def _link(cell, target, text):
    cell.value = text
    cell.hyperlink = target
    cell.font = Font(color="1D4ED8", underline="single")
    cell.border = BORDER
    cell.alignment = CENTER


def write(path, sites: list[dict], strategies: list[str]):
    """sites: [{"url", "results": {strategy: parsed or None}, "errors": {strategy: str}, "cards": {strategy: relpath}}]"""
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"

    # Two header rows: device group, then metric names
    headers = ["Sr/No", "Website"]
    ws.append(headers + [""] * (len(DEVICE_COLS) * len(strategies)) + ["Real-user Core Web Vitals"]
              + [f"{s.capitalize()} report" for s in strategies] + [f"{s.capitalize()} report card" for s in strategies] + ["Status"])
    ws.append(headers + [label for _ in strategies for _, label in DEVICE_COLS])
    col = 3
    for s in strategies:
        ws.merge_cells(start_row=1, start_column=col, end_row=1, end_column=col + len(DEVICE_COLS) - 1)
        ws.cell(1, col).value = s.upper()
        for c in range(col, col + len(DEVICE_COLS)):
            for r in (1, 2):
                ws.cell(r, c).fill = GROUP_FILL[s]
                ws.cell(r, c).font = Font(bold=True, color="0F172A")
                ws.cell(r, c).alignment = CENTER
                ws.cell(r, c).border = BORDER
        col += len(DEVICE_COLS)
    last = ws.max_column
    for c in list(range(1, 3)) + list(range(col, last + 1)):
        ws.merge_cells(start_row=1, start_column=c, end_row=2, end_column=c)
        cell = ws.cell(1, c)
        cell.fill, cell.font, cell.alignment, cell.border = HEAD_FILL, Font(bold=True, color="FFFFFF"), CENTER, BORDER

    for i, site in enumerate(sites, 1):
        row = ws.max_row + 1
        _style(ws.cell(row, 1, i))
        _link(ws.cell(row, 2), site["url"], site["url"])
        ws.cell(row, 2).alignment = Alignment(vertical="center")
        c = 3
        field_text = "No data"
        for s in strategies:
            res = site["results"].get(s)
            for key, _ in DEVICE_COLS:
                cell = ws.cell(row, c)
                if res and key in res["scores"]:
                    cell.value = res["scores"][key]
                    _style(cell, _rating(cell.value))
                elif res:
                    m = res["metrics"].get(key, {})
                    cell.value = m.get("display", "-")
                    _style(cell, m.get("rating") if m.get("rating") in FILLS else None)
                else:
                    cell.value = "-"
                    _style(cell)
                c += 1
            if field_text == "No data" and res and res.get("field"):
                verdict = VERDICT.get(res["field"].get("overall"))
                field_text = f"{verdict} ({s})" if verdict else f"Available ({s})"
        _style(ws.cell(row, c, field_text))
        c += 1
        for s in strategies:
            res = site["results"].get(s)
            if res:
                _link(ws.cell(row, c), res["report_link"], "Open PSI")
            else:
                _style(ws.cell(row, c, "-"))
            c += 1
        for s in strategies:
            card = site["cards"].get(s)
            if card:
                _link(ws.cell(row, c), card, "View image")
            else:
                _style(ws.cell(row, c, "-"))
            c += 1
        errors = [f"{s}: {e}" for s, e in site["errors"].items()]
        status = ws.cell(row, c, "OK" if not errors else "; ".join(errors))
        _style(status)
        if errors:
            status.font = Font(color="B42318")
            status.alignment = Alignment(wrap_text=True, vertical="center")

    widths = {1: 7, 2: 36}
    for c in range(1, ws.max_column + 1):
        ws.column_dimensions[get_column_letter(c)].width = widths.get(c, 13)
    ws.column_dimensions[get_column_letter(ws.max_column)].width = 40
    ws.row_dimensions[1].height = 22
    ws.row_dimensions[2].height = 30
    ws.freeze_panes = "C3"

    # Details: one row per site per device, with every metric and the top fixes
    wd = wb.create_sheet("Details")
    head = ["Website", "Device", "Performance", "Accessibility", "Best Practices", "SEO",
            "FCP", "LCP", "TBT", "CLS", "Speed Index",
            "Field LCP", "Field INP", "Field CLS", "Field verdict", "Top issues to fix", "Tested URL", "Tested at", "Error"]
    wd.append(head)
    for c in range(1, len(head) + 1):
        cell = wd.cell(1, c)
        cell.fill, cell.font, cell.alignment, cell.border = HEAD_FILL, Font(bold=True, color="FFFFFF"), CENTER, BORDER
    for site in sites:
        for s in strategies:
            res = site["results"].get(s)
            if not res:
                wd.append([site["url"], s.capitalize()] + [""] * (len(head) - 3) + [site["errors"].get(s, "")])
                continue
            f = res.get("field") or {}
            row = [site["url"], s.capitalize()] + [res["scores"].get(k) for k, _ in CATEGORIES] \
                + [res["metrics"][m]["display"] for m in ("FCP", "LCP", "TBT", "CLS", "SI")] \
                + [f.get(m, {}).get("display", "-") for m in ("LCP", "INP", "CLS")] \
                + [VERDICT.get(f.get("overall"), "No data"),
                   "\n".join(f"- {x}" for x in res["issues"]), res["final_url"], res.get("fetch_time", ""), ""]
            wd.append(row)
            r = wd.max_row
            for c in range(3, 7):
                _style(wd.cell(r, c), _rating(wd.cell(r, c).value))
            for c, m in zip(range(7, 12), ("FCP", "LCP", "TBT", "CLS", "SI")):
                rating = res["metrics"][m]["rating"]
                _style(wd.cell(r, c), rating if rating in FILLS else None)
            for c, m in zip(range(12, 15), ("LCP", "INP", "CLS")):
                rating = f.get(m, {}).get("rating")
                _style(wd.cell(r, c), rating if rating in FILLS else None)
            wd.cell(r, 16).alignment = Alignment(wrap_text=True, vertical="top")
    for c, w in enumerate([34, 10, 12, 13, 13, 8, 9, 9, 10, 8, 11, 10, 10, 10, 16, 70, 34, 22, 40], 1):
        wd.column_dimensions[get_column_letter(c)].width = w
    wd.freeze_panes = "C2"

    wb.save(path)
