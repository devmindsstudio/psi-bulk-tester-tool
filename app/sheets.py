"""Read the list of site URLs from an .xlsx / .csv upload or a Google Sheets link."""
import csv
import io
import re
from urllib.parse import urlparse

import httpx
from openpyxl import load_workbook

HEADER_HINTS = ("url", "site", "website", "link", "domain", "store")
DOMAIN_RE = re.compile(r"^(https?://)?([a-z0-9-]+\.)+[a-z]{2,}(/.*)?$", re.I)


class SheetError(Exception):
    pass


def _looks_like_url(value) -> bool:
    return isinstance(value, str) and bool(DOMAIN_RE.match(value.strip()))


def normalize_url(value: str) -> str:
    value = value.strip()
    if not value.lower().startswith(("http://", "https://")):
        value = "https://" + value
    parsed = urlparse(value)
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path or '/'}" + (f"?{parsed.query}" if parsed.query else "")


def _extract(rows: list[list]) -> list[str]:
    """Pick the URL column (by header name, else by content) and return clean, unique URLs."""
    rows = [[("" if c is None else str(c).strip()) for c in r] for r in rows]
    rows = [r for r in rows if any(r)]
    if not rows:
        raise SheetError("The sheet is empty.")

    width = max(len(r) for r in rows)
    col, start = None, 0
    for i, cell in enumerate(rows[0]):
        if any(h in cell.lower() for h in HEADER_HINTS) and not _looks_like_url(cell):
            col, start = i, 1
            break
    if col is None:
        counts = [sum(_looks_like_url(r[i]) for r in rows if i < len(r)) for i in range(width)]
        if not counts or max(counts) == 0:
            raise SheetError("Couldn't find a column with website URLs. Add a header like 'Site URL'.")
        col = counts.index(max(counts))

    urls, seen = [], set()
    for r in rows[start:]:
        if col < len(r) and _looks_like_url(r[col]):
            url = normalize_url(r[col])
            key = url.lower().rstrip("/")
            if key not in seen:
                seen.add(key)
                urls.append(url)
    if not urls:
        raise SheetError("No valid URLs found in the sheet.")
    return urls


def from_upload(filename: str, content: bytes) -> list[str]:
    name = filename.lower()
    if name.endswith((".xlsx", ".xlsm")):
        try:
            wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        except Exception as e:
            raise SheetError(f"Couldn't open the Excel file: {e}")
        ws = wb.worksheets[0]
        return _extract([list(r) for r in ws.iter_rows(values_only=True)])
    if name.endswith((".csv", ".txt")):
        text = content.decode("utf-8-sig", errors="replace")
        return _extract(list(csv.reader(io.StringIO(text))))
    raise SheetError("Please upload an .xlsx or .csv file (old .xls isn't supported - re-save it as .xlsx).")


def from_google_sheet(link: str) -> list[str]:
    m = re.search(r"/spreadsheets/d/([a-zA-Z0-9_-]+)", link)
    if not m:
        raise SheetError("That doesn't look like a Google Sheets link.")
    gid = re.search(r"[#&?]gid=(\d+)", link)
    export = f"https://docs.google.com/spreadsheets/d/{m.group(1)}/export?format=csv&gid={gid.group(1) if gid else 0}"
    try:
        r = httpx.get(export, follow_redirects=True, timeout=30)
    except httpx.HTTPError as e:
        raise SheetError(f"Couldn't reach Google Sheets: {e}")
    if r.status_code != 200 or "text/csv" not in r.headers.get("content-type", ""):
        raise SheetError(
            "Couldn't read the Google Sheet. In Google Sheets click Share -> General access -> "
            "'Anyone with the link' (Viewer), or download it as .xlsx and upload the file instead."
        )
    return _extract(list(csv.reader(io.StringIO(r.content.decode("utf-8-sig", errors="replace")))))
