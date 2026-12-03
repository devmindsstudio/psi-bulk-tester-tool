"""Web server: serves the UI and the JSON API it talks to."""
import hashlib
import hmac
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import config, jobs, sheets

STATIC = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(_app):
    jobs.load_history()
    yield


app = FastAPI(title="PSI Bulk Tester", lifespan=lifespan)

# ---- Password gate (only when APP_PASSWORD is set, i.e. on the hosted server) ----
AUTH_COOKIE = "psi_auth"
OPEN_PATHS = {"/login", "/favicon.ico"}


def _auth_token(password: str) -> str:
    # Changing APP_PASSWORD changes the token, which signs everyone out.
    return hmac.new(password.encode(), b"psi-bulk-tester", hashlib.sha256).hexdigest()


@app.middleware("http")
async def require_password(request: Request, call_next):
    password = config.app_password()
    if not password or request.url.path in OPEN_PATHS:
        return await call_next(request)
    if hmac.compare_digest(request.cookies.get(AUTH_COOKIE, ""), _auth_token(password)):
        return await call_next(request)
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": "Password required"}, status_code=401)
    return RedirectResponse("/login", status_code=303)


def _login_page(error: str = "") -> HTMLResponse:
    brand = config.load()["brand_name"]
    msg = f'<p class="err">{error}</p>' if error else ""
    return HTMLResponse(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>PageSpeed Bulk Tester</title>
<style>
  body {{ margin:0; min-height:100vh; display:grid; place-items:center; background:#0f172a; font:15px/1.5 "Segoe UI", system-ui, sans-serif; padding:16px; }}
  form {{ background:#fff; border-radius:16px; padding:32px; width:min(380px, 100%); box-shadow:0 20px 60px rgba(0,0,0,.35); }}
  h1 {{ font-size:20px; margin:0 0 4px; color:#111827; }} p {{ margin:0 0 20px; color:#6b7280; }}
  input {{ font:inherit; width:100%; box-sizing:border-box; padding:11px 14px; border:1px solid #d1d5db; border-radius:10px; margin-bottom:14px; }}
  button {{ font:inherit; font-weight:600; width:100%; padding:11px; border:0; border-radius:10px; background:#1a73e8; color:#fff; cursor:pointer; }}
  button:hover {{ background:#1558b0; }} .err {{ color:#b42318; background:#fee4e2; padding:8px 12px; border-radius:8px; }}
</style></head><body>
<form method="post" action="/login">
  <h1>{brand} &middot; PageSpeed Bulk Tester</h1>
  <p>Enter the password to continue.</p>{msg}
  <input type="password" name="password" placeholder="Password" autofocus required>
  <button type="submit">Open the tool</button>
</form></body></html>""")


@app.get("/login")
def login_form():
    if not config.app_password():
        return RedirectResponse("/", status_code=303)
    return _login_page()


@app.post("/login")
def login(request: Request, password: str = Form("")):
    expected = config.app_password()
    if not expected:
        return RedirectResponse("/", status_code=303)
    if not hmac.compare_digest(password.encode(), expected.encode()):
        return _login_page("Wrong password, please try again.")
    resp = RedirectResponse("/", status_code=303)
    https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    resp.set_cookie(AUTH_COOKIE, _auth_token(expected), max_age=30 * 24 * 3600, httponly=True, samesite="lax", secure=https)
    return resp


def _job(job_id):
    job = jobs.JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Run not found")
    return job


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/settings")
def get_settings():
    cfg = config.load()
    key = cfg["api_key"]
    return {**cfg, "api_key": "", "has_key": bool(key), "key_hint": f"...{key[-4:]}" if key else "",
            "key_locked": bool(config.env_api_key())}


@app.post("/api/settings")
def set_settings(payload: dict):
    if not payload.get("api_key"):
        payload.pop("api_key", None)  # blank field = keep the saved key
    config.save(payload)
    return get_settings()


@app.post("/api/preview")
async def preview(file: UploadFile | None = File(None), sheet_link: str = Form("")):
    """Read the sheet and return the URLs found, so the user can check before starting."""
    try:
        if file and file.filename:
            urls, name = sheets.from_upload(file.filename, await file.read()), file.filename
        elif sheet_link.strip():
            urls, name = sheets.from_google_sheet(sheet_link.strip()), "Google Sheet"
        else:
            raise sheets.SheetError("Upload a file or paste a Google Sheets link.")
    except sheets.SheetError as e:
        raise HTTPException(400, str(e))
    return {"urls": urls, "source": name}


@app.post("/api/jobs")
async def start_job(payload: dict):
    urls = [sheets.normalize_url(u) for u in payload.get("urls", []) if str(u).strip()]
    strategies = [s for s in ("mobile", "desktop") if s in payload.get("strategies", [])]
    if not urls:
        raise HTTPException(400, "No URLs to test.")
    if not strategies:
        raise HTTPException(400, "Pick at least one device.")
    job = jobs.create(urls, strategies, payload.get("source") or "Uploaded sheet")
    return job.summary()


@app.get("/api/jobs")
async def list_jobs():
    return sorted((j.summary() for j in jobs.JOBS.values()), key=lambda j: j["created"], reverse=True)


@app.get("/api/jobs/{job_id}")
async def job_detail(job_id: str):
    return _job(job_id).summary(with_sites=True)


@app.post("/api/jobs/{job_id}/cancel")
async def cancel_job(job_id: str):
    _job(job_id).cancel()
    return {"ok": True}


@app.post("/api/jobs/{job_id}/retry")
async def retry_job(job_id: str):
    job = _job(job_id)
    if job.status in ("queued", "running"):
        raise HTTPException(400, "This run is still in progress.")
    if not any(s["errors"] for s in job.sites):
        raise HTTPException(400, "Nothing failed in this run.")
    job.start(only_failed=True)
    return job.summary()


@app.delete("/api/jobs/{job_id}")
async def delete_job(job_id: str):
    _job(job_id)
    jobs.delete(job_id)
    return {"ok": True}


@app.get("/api/jobs/{job_id}/download")
def download(job_id: str):
    job = _job(job_id)
    path = job.dir / "report.zip"
    if not path.exists():
        raise HTTPException(404, "Report isn't ready yet.")
    return FileResponse(path, filename=f"PageSpeed-Report-{job.id}.zip")


@app.get("/api/jobs/{job_id}/excel")
def download_excel(job_id: str):
    job = _job(job_id)
    path = job.dir / "results.xlsx"
    if not path.exists():
        raise HTTPException(404, "Report isn't ready yet.")
    return FileResponse(path, filename=f"PageSpeed-Results-{job.id}.xlsx")


config.RUNS_DIR.mkdir(exist_ok=True)
app.mount("/runs", StaticFiles(directory=config.RUNS_DIR), name="runs")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
