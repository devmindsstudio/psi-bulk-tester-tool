"""Draw a PSI-style report card PNG (score gauges, metrics, site screenshot) from parsed results."""
import io
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image, ImageDraw, ImageFont

from .psi import CATEGORIES, LAB_METRICS

W, H = 1400, 820
S = 2  # draw at 2x and downscale for smooth circles and text

COLORS = {  # (ring/fill, text) matching PageSpeed Insights' palette
    "good": ("#0cce6b", "#008800"),
    "average": ("#ffa400", "#c33300"),
    "poor": ("#ff4e42", "#cc0000"),
    "na": ("#b0b0b0", "#666666"),
}
INK, MUTED, LINE, BG_SOFT = "#1f2937", "#6b7280", "#e5e7eb", "#f8fafc"

# Windows fonts when available; the bundled Lato is used on servers (e.g. Render) that have none.
_FONT_DIRS = [Path("C:/Windows/Fonts"), Path(__file__).parent / "fonts"]
_FONT_FILES = {"regular": ["segoeui.ttf", "arial.ttf", "Lato-Regular.ttf"], "bold": ["segoeuib.ttf", "arialbd.ttf", "Lato-Bold.ttf"]}
_font_cache = {}


def font(size: int, weight: str = "regular"):
    key = (size, weight)
    if key not in _font_cache:
        f = None
        for name in _FONT_FILES[weight]:
            for d in _FONT_DIRS:
                if (d / name).exists():
                    f = ImageFont.truetype(str(d / name), size * S)
                    break
            if f:
                break
        _font_cache[key] = f or ImageFont.load_default(size * S)
    return _font_cache[key]


def score_rating(score):
    if score is None:
        return "na"
    return "good" if score >= 90 else "average" if score >= 50 else "poor"


def _xy(*vals):
    return [v * S for v in vals]


def _text(d, xy, text, size, fill=INK, weight="regular", anchor="la"):
    d.text(_xy(*xy), text, font=font(size, weight), fill=fill, anchor=anchor)


def _fit(d, text, size, max_w, weight="regular"):
    """Shorten text with an ellipsis until it fits max_w."""
    f = font(size, weight)
    if d.textlength(text, font=f) <= max_w * S:
        return text
    while text and d.textlength(text + "...", font=f) > max_w * S:
        text = text[:-1]
    return text + "..."


def _tint(hex_color, amount):
    """Mix a color with white; amount=0.1 gives a pale 10% tint."""
    rgb = [int(hex_color[i:i + 2], 16) for i in (1, 3, 5)]
    return tuple(round(255 - (255 - c) * amount) for c in rgb)


def _gauge(d, cx, cy, r, score, label):
    ring, txt = COLORS[score_rating(score)]
    box = _xy(cx - r, cy - r, cx + r, cy + r)
    d.ellipse(box, fill=_tint(ring, 0.1))
    d.arc(box, 0, 360, fill=_tint(ring, 0.25), width=10 * S)
    if score:
        d.arc(box, -90, -90 + 360 * score / 100, fill=ring, width=10 * S)
    _text(d, (cx, cy), "-" if score is None else str(score), 44, txt, "bold", "mm")
    _text(d, (cx, cy + r + 26), label, 18, INK, "bold", "mm")


def render(result: dict, brand: str) -> bytes:
    img = Image.new("RGB", (W * S, H * S), "white")
    d = ImageDraw.Draw(img)

    # Header bar
    d.rectangle(_xy(0, 0, W, 76), fill="#0f172a")
    _text(d, (40, 38), brand, 24, "white", "bold", "lm")
    tested = result.get("fetch_time") or datetime.utcnow().isoformat()
    try:
        tested = datetime.fromisoformat(tested.replace("Z", "+00:00")).strftime("%d %b %Y, %H:%M UTC")
    except ValueError:
        pass
    _text(d, (W - 40, 38), f"PageSpeed Report  |  {tested}", 16, "#cbd5e1", "regular", "rm")

    # Site + device
    host = urlparse(result["url"]).netloc or result["url"]
    device = result["strategy"].capitalize()
    _text(d, (40, 118), _fit(d, host, 34, 620, "bold"), 34, INK, "bold", "lm")
    pill_x = 40 + min(d.textlength(host, font=font(34, "bold")) / S, 620) + 20
    d.rounded_rectangle(_xy(pill_x, 100, pill_x + 110, 136), radius=18 * S, fill="#e0e7ff")
    _text(d, (pill_x + 55, 118), device.upper(), 15, "#3730a3", "bold", "mm")
    _text(d, (40, 156), _fit(d, result["url"], 15, 800), 15, MUTED)

    # Category gauges
    for i, (key, label) in enumerate(CATEGORIES):
        _gauge(d, 125 + i * 200, 280, 72, result["scores"].get(key), label)

    # Lab metrics
    top = 420
    d.rounded_rectangle(_xy(40, top, 860, top + 190), radius=14 * S, fill=BG_SOFT, outline=LINE, width=S)
    _text(d, (64, top + 30), "Core Web Vitals & lab metrics", 18, INK, "bold", "lm")
    for i, (_, short, name) in enumerate(LAB_METRICS):
        m = result["metrics"].get(short, {})
        ring, txt = COLORS[m.get("rating", "na")]
        x = 64 + i * 160
        d.ellipse(_xy(x, top + 72, x + 12, top + 84), fill=ring)
        _text(d, (x + 20, top + 78), short, 16, MUTED, "bold", "lm")
        _text(d, (x, top + 118), m.get("display", "-"), 28, txt, "bold", "lm")
        _text(d, (x, top + 156), _fit(d, name, 12, 150), 12, MUTED, "regular", "lm")

    # Real-user (field) data
    top = 632
    d.rounded_rectangle(_xy(40, top, 860, top + 84), radius=14 * S, fill=BG_SOFT, outline=LINE, width=S)
    _text(d, (64, top + 26), "Real-user data (Chrome UX Report, last 28 days)", 16, INK, "bold", "lm")
    field = result.get("field")
    if not field:
        _text(d, (64, top + 58), "Not enough real-user traffic for Google to report field data.", 15, MUTED, "regular", "lm")
    else:
        x = 64
        for short in ("LCP", "INP", "CLS"):
            m = field.get(short)
            if not m:
                continue
            _text(d, (x, top + 58), short, 15, MUTED, "bold", "lm")
            _text(d, (x + 44, top + 58), m["display"], 17, COLORS[m["rating"]][1], "bold", "lm")
            x += 190
        verdict = {"FAST": "Passed", "AVERAGE": "Needs improvement", "SLOW": "Failed"}.get(field.get("overall"), "")
        if verdict:
            _text(d, (836, top + 58), f"Core Web Vitals: {verdict}", 15, INK, "bold", "rm")

    # Screenshot panel
    px0, py0, px1, py1 = 900, 100, W - 40, H - 60
    d.rounded_rectangle(_xy(px0, py0, px1, py1), radius=16 * S, fill="#f1f5f9", outline=LINE, width=S)
    if result.get("screenshot"):
        try:
            shot = Image.open(io.BytesIO(result["screenshot"])).convert("RGB")
            max_w, max_h = (px1 - px0 - 40) * S, (py1 - py0 - 40) * S
            ratio = min(max_w / shot.width, max_h / shot.height)
            shot = shot.resize((int(shot.width * ratio), int(shot.height * ratio)), Image.LANCZOS)
            sx = (px0 + px1) * S // 2 - shot.width // 2
            sy = (py0 + py1) * S // 2 - shot.height // 2
            d.rounded_rectangle((sx - 6 * S, sy - 6 * S, sx + shot.width + 6 * S, sy + shot.height + 6 * S), radius=10 * S, fill="#111827")
            img.paste(shot, (sx, sy))
        except Exception:
            _text(d, ((px0 + px1) / 2, (py0 + py1) / 2), "Screenshot unavailable", 16, MUTED, "regular", "mm")
    else:
        _text(d, ((px0 + px1) / 2, (py0 + py1) / 2), "Screenshot unavailable", 16, MUTED, "regular", "mm")

    # Footer
    _text(d, (40, H - 30), "Source: Google PageSpeed Insights (Lighthouse lab test).  90-100 good  |  50-89 needs improvement  |  0-49 poor", 13, MUTED, "regular", "lm")

    out = io.BytesIO()
    img.resize((W, H), Image.LANCZOS).save(out, "PNG", optimize=True)
    return out.getvalue()
