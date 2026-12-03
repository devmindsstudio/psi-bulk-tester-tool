"""Call the Google PageSpeed Insights API and boil the response down to what we report."""
import asyncio
import base64
from urllib.parse import quote

import httpx

API = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
CATEGORIES = [
    ("performance", "Performance"),
    ("accessibility", "Accessibility"),
    ("best-practices", "Best Practices"),
    ("seo", "SEO"),
]
LAB_METRICS = [
    ("first-contentful-paint", "FCP", "First Contentful Paint"),
    ("largest-contentful-paint", "LCP", "Largest Contentful Paint"),
    ("total-blocking-time", "TBT", "Total Blocking Time"),
    ("cumulative-layout-shift", "CLS", "Cumulative Layout Shift"),
    ("speed-index", "SI", "Speed Index"),
]
FIELD_METRICS = [
    ("LARGEST_CONTENTFUL_PAINT_MS", "LCP"),
    ("INTERACTION_TO_NEXT_PAINT", "INP"),
    ("CUMULATIVE_LAYOUT_SHIFT_SCORE", "CLS"),
]


class PSIError(Exception):
    def __init__(self, message: str, retryable: bool = False, fatal: bool = False):
        super().__init__(message)
        self.retryable = retryable
        self.fatal = fatal  # stop the whole run (bad key, daily quota gone)


def report_link(url: str, strategy: str) -> str:
    return f"https://pagespeed.web.dev/analysis?url={quote(url, safe='')}&form_factor={strategy}"


async def run(client: httpx.AsyncClient, url: str, strategy: str, api_key: str, attempts: int = 3) -> dict:
    params = [("url", url), ("strategy", strategy)] + [("category", c) for c, _ in CATEGORIES]
    if api_key:
        params.append(("key", api_key))
    last = None
    for attempt in range(attempts):
        try:
            return parse(await _fetch(client, params), url, strategy)
        except PSIError as e:
            last = e
            if e.fatal or not e.retryable:
                raise
        except (httpx.TimeoutException, httpx.TransportError) as e:
            last = PSIError(f"Network problem: {e.__class__.__name__}", retryable=True)
        await asyncio.sleep(5 * (attempt + 1))
    raise last


async def _fetch(client: httpx.AsyncClient, params) -> dict:
    r = await client.get(API, params=params, timeout=180)
    if r.status_code == 200:
        return r.json()
    try:
        err = r.json().get("error", {})
        msg = err.get("message", r.text[:300])
    except ValueError:
        msg = r.text[:300]
    low = msg.lower()
    if r.status_code in (400, 403) and ("api key" in low or "api_key" in low or "has not been used" in low or "disabled" in low):
        raise PSIError(f"API key problem: {msg}", fatal=True)
    if r.status_code == 429:
        if "per day" in low:
            raise PSIError("Daily Google API quota used up. Add your own API key in Settings, or try again tomorrow.", fatal=True)
        raise PSIError("Rate limited by Google, retrying...", retryable=True)
    if r.status_code >= 500:
        # Lighthouse sometimes fails to load a slow site; a retry often works.
        raise PSIError(f"Google couldn't test this page: {msg}", retryable=True)
    raise PSIError(msg)


def _rating(score):
    if score is None:
        return "na"
    return "good" if score >= 0.9 else "average" if score >= 0.5 else "poor"


def parse(data: dict, url: str, strategy: str) -> dict:
    lh = data.get("lighthouseResult") or {}
    if lh.get("runtimeError", {}).get("code") not in (None, "NO_ERROR"):
        raise PSIError(lh["runtimeError"].get("message", "Lighthouse failed to load the page"), retryable=True)
    cats, audits = lh.get("categories", {}), lh.get("audits", {})

    scores = {}
    for key, _ in CATEGORIES:
        s = cats.get(key, {}).get("score")
        scores[key] = None if s is None else round(s * 100)

    metrics = {}
    for audit_id, short, _ in LAB_METRICS:
        a = audits.get(audit_id, {})
        metrics[short] = {
            "display": (a.get("displayValue") or "-").replace("\xa0", " "),
            "value": a.get("numericValue"),
            "rating": _rating(a.get("score")),
        }

    field = None
    le = data.get("loadingExperience") or {}
    if le.get("metrics"):
        field = {"overall": le.get("overall_category"), "origin_fallback": bool(le.get("origin_fallback"))}
        for key, short in FIELD_METRICS:
            m = le["metrics"].get(key)
            if not m:
                continue
            p = m.get("percentile")
            display = f"{p / 100:.2f}" if short == "CLS" else (f"{p / 1000:.1f} s" if short == "LCP" else f"{p} ms")
            field[short] = {"display": display, "rating": {"FAST": "good", "AVERAGE": "average", "SLOW": "poor"}.get(m.get("category"), "na")}

    # Biggest performance problems, the "Insights/Diagnostics" section of the PSI report.
    issues = []
    for ref in cats.get("performance", {}).get("auditRefs", []):
        if ref.get("group") == "metrics":
            continue
        a = audits.get(ref["id"], {})
        score = a.get("score")
        if score is None or score >= 0.9 or a.get("scoreDisplayMode") in ("notApplicable", "informative", "manual"):
            continue
        savings = (a.get("details") or {}).get("overallSavingsMs") or 0
        issues.append((savings, ref.get("weight", 0), a.get("title", ref["id"]), a.get("displayValue", "")))
    issues.sort(key=lambda x: (x[0], x[1]), reverse=True)

    screenshot = None
    shot = (audits.get("final-screenshot", {}).get("details") or {}).get("data", "")
    if "," in shot:
        try:
            screenshot = base64.b64decode(shot.split(",", 1)[1])
        except ValueError:
            pass

    return {
        "url": url,
        "final_url": lh.get("finalDisplayedUrl") or lh.get("finalUrl") or url,
        "strategy": strategy,
        "scores": scores,
        "metrics": metrics,
        "field": field,
        "issues": [f"{t} ({d})" if d else t for _, _, t, d in issues[:5]],
        "screenshot": screenshot,
        "fetch_time": lh.get("fetchTime"),
        "report_link": report_link(url, strategy),
    }
