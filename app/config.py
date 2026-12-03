"""Settings stored in config.json next to the app, editable from the web UI.

On a server (e.g. Render) the API key and password come from environment variables instead:
  PSI_API_KEY   Google PageSpeed API key (hidden from the UI and can't be changed there)
  APP_PASSWORD  password needed to open the tool (no password when unset, e.g. running locally)
"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "config.json"
RUNS_DIR = ROOT / "runs"

DEFAULTS = {
    "api_key": "",
    "concurrency": 4,      # PSI tests running at the same time
    "brand_name": "Devminds Studio",
}


def env_api_key() -> str:
    return os.environ.get("PSI_API_KEY", "").strip()


def app_password() -> str:
    return os.environ.get("APP_PASSWORD", "")


def _stored() -> dict:
    data = dict(DEFAULTS)
    if CONFIG_FILE.exists():
        try:
            data.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    return data


def load() -> dict:
    data = _stored()
    if env_api_key():
        data["api_key"] = env_api_key()
    return data


def save(updates: dict) -> dict:
    if env_api_key():
        updates.pop("api_key", None)  # the server's key is fixed and never written to disk
    data = _stored()
    data.update({k: v for k, v in updates.items() if k in DEFAULTS})
    data["concurrency"] = max(1, min(10, int(data.get("concurrency") or 4)))
    CONFIG_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return load()
