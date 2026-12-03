"""Background runs: test every URL on each device, make report cards, then build the Excel/HTML/ZIP outputs."""
import asyncio
import json
import re
import secrets
import shutil
import zipfile
from datetime import datetime
from urllib.parse import urlparse

import httpx

from . import config, excel_report, html_report, psi, report_card

JOBS: dict[str, "Job"] = {}


def _slug(url: str) -> str:
    return re.sub(r"[^a-zA-Z0-9.-]+", "-", urlparse(url).netloc or url).strip("-")[:60] or "site"


class Job:
    def __init__(self, urls, strategies, source_name, job_id=None):
        self.id = job_id or f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"
        self.dir = config.RUNS_DIR / self.id
        self.source_name = source_name
        self.strategies = strategies
        self.created = datetime.now().isoformat(timespec="seconds")
        self.finished = None
        self.status = "queued"  # queued | running | done | cancelled | error
        self.message = ""
        self.sites = [
            {"url": u, "results": {}, "errors": {}, "cards": {}, "state": {s: "pending" for s in strategies}}
            for u in urls
        ]
        self._cancel = False
        self._task = None

    # ---- progress / persistence -------------------------------------------------
    @property
    def total(self):
        return len(self.sites) * len(self.strategies)

    @property
    def completed(self):
        return sum(1 for site in self.sites for st in site["state"].values() if st in ("done", "error"))

    def summary(self, with_sites=False):
        data = {
            "id": self.id, "source": self.source_name, "strategies": self.strategies,
            "created": self.created, "finished": self.finished, "status": self.status,
            "message": self.message, "total": self.total, "completed": self.completed,
            "sites_count": len(self.sites),
            "failed": sum(1 for s in self.sites if s["errors"]),
            "has_zip": (self.dir / "report.zip").exists(),
        }
        if with_sites:
            data["sites"] = [
                {"url": s["url"], "state": s["state"], "errors": s["errors"], "cards": s["cards"],
                 "scores": {k: v["scores"] for k, v in s["results"].items()}}
                for s in self.sites
            ]
        return data

    def save(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        data = self.summary()
        data["sites"] = self.sites
        (self.dir / "job.json").write_text(json.dumps(data, indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path):
        data = json.loads(path.read_text(encoding="utf-8"))
        job = cls([], data["strategies"], data["source"], data["id"])
        job.created, job.finished, job.message = data["created"], data.get("finished"), data.get("message", "")
        job.sites = data["sites"]
        job.status = data["status"]
        if job.status in ("queued", "running"):  # app was closed mid-run
            job.status, job.message = "cancelled", "Stopped because the app was closed. Use 'Retry failed' to finish it."
            for site in job.sites:
                for s, st in site["state"].items():
                    if st in ("pending", "running"):
                        site["state"][s] = "error"
                        site["errors"][s] = "Not tested (run was interrupted)"
        return job

    # ---- running -----------------------------------------------------------------
    def start(self, only_failed=False):
        if only_failed:
            for site in self.sites:
                for s in list(site["errors"]):
                    site["state"][s] = "pending"
                    site["errors"].pop(s)
        self._cancel = False
        self.status, self.message, self.finished = "running", "", None
        self._task = asyncio.create_task(self._run())

    def cancel(self):
        self._cancel = True
        if self._task:
            self._task.cancel()

    async def _run(self):
        cfg = config.load()
        (self.dir / "cards").mkdir(parents=True, exist_ok=True)
        sem = asyncio.Semaphore(cfg["concurrency"])
        fatal = None

        async def one(index, site, strategy):
            nonlocal fatal
            async with sem:
                if self._cancel or fatal:
                    return
                site["state"][strategy] = "running"
                try:
                    res = await psi.run(client, site["url"], strategy, cfg["api_key"])
                    png = await asyncio.to_thread(report_card.render, res, cfg["brand_name"])
                    rel = f"cards/{index:03d}_{_slug(site['url'])}_{strategy}.png"
                    (self.dir / rel).write_bytes(png)
                    res.pop("screenshot", None)
                    site["results"][strategy], site["cards"][strategy] = res, rel
                    site["state"][strategy] = "done"
                except psi.PSIError as e:
                    site["errors"][strategy], site["state"][strategy] = str(e), "error"
                    if e.fatal:
                        fatal = str(e)
                except Exception as e:  # keep the run going whatever one site does
                    site["errors"][strategy], site["state"][strategy] = f"Unexpected error: {e}", "error"

        try:
            async with httpx.AsyncClient(headers={"User-Agent": "Devminds-PSI-Tool"}) as client:
                await asyncio.gather(*(
                    one(i, site, s)
                    for i, site in enumerate(self.sites, 1)
                    for s in self.strategies if site["state"][s] == "pending"
                ))
            self.status = "error" if fatal else "done"
            self.message = fatal or ""
        except asyncio.CancelledError:
            self.status, self.message = "cancelled", "Stopped by user. Results so far are included."
        finally:
            for site in self.sites:
                for s, st in site["state"].items():
                    if st in ("pending", "running"):
                        site["state"][s] = "error"
                        site["errors"][s] = "Not tested (run stopped)" if not fatal else "Not tested: " + fatal
            await asyncio.to_thread(self.build_outputs, cfg["brand_name"])
            self.finished = datetime.now().isoformat(timespec="seconds")
            self.save()

    def build_outputs(self, brand):
        excel_report.write(self.dir / "results.xlsx", self.sites, self.strategies)
        html_report.write(self.dir / "report.html", self.sites, self.strategies, brand, self.source_name)
        with zipfile.ZipFile(self.dir / "report.zip", "w", zipfile.ZIP_DEFLATED) as z:
            z.write(self.dir / "results.xlsx", "results.xlsx")
            z.write(self.dir / "report.html", "report.html")
            for png in sorted((self.dir / "cards").glob("*.png")):
                z.write(png, f"cards/{png.name}")


def create(urls, strategies, source_name) -> Job:
    job = Job(urls, strategies, source_name)
    JOBS[job.id] = job
    job.save()
    job.start()
    return job


def load_history():
    config.RUNS_DIR.mkdir(exist_ok=True)
    for path in config.RUNS_DIR.glob("*/job.json"):
        try:
            job = Job.load(path)
            JOBS[job.id] = job
        except Exception:
            continue


def delete(job_id):
    job = JOBS.pop(job_id, None)
    if job:
        job.cancel()
        shutil.rmtree(job.dir, ignore_errors=True)
