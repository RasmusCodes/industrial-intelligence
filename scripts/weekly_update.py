"""Weekly refresh of the dashboard's live parts: new data, financials and segments, indicator charts, the forecast
for the coming quarters and the timeline.

The study itself stays as run: the walk-forward backtests, the returns tests and the company mapping are not
recomputed, so the README, the case studies and the project page keep matching the dashboard. The staged bundle
is checked against the bundle currently in the website folder: the study's parts must be byte-equal there.

    python scripts/weekly_update.py --stage DIR             download, rebuild the live steps, stage and check
    python scripts/weekly_update.py --stage DIR --offline   the same from the raw cache (no network)

Writes data/logs/weekly_status.json. Exit codes: 0 staged and checked; 1 a rebuild step failed; 2 the staged
bundle failed a check (publish nothing). A source that fails to download is logged and keeps its previous data.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from indintel import paths  # noqa: E402

# not sec_text: the mapping layer's quotes are verified against the annual reports it cites
SOURCES = ["sec", "sec_xbrl", "sec_releases", "alfred", "eia860m", "eia930", "eia861m", "census_c30", "comtrade",
           "indeed", "queues", "usaspending", "ted", "tdlr"]
LIVE_STEPS = ["fundamentals", "releases", "segments", "indicators", "panel", "events"]
CURRENT = ROOT.parent / "website" / "apps" / "industrial-intelligence" / "data"   # what the site serves now
FROZEN_COMPANY = ("backtest", "backtest_summary", "margin_backtest", "profile", "profile_source", "drivers")
FROZEN_INDEX = ("results", "meta")
PHONE = re.compile(r"\(?\b\d{3}\)?[-. ]\d{3}[-. ]\d{4}\b")
EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63})+")   # bounded: no quadratic backtracking


def fetch(offline: bool, status: dict) -> None:
    from indintel.__main__ import CONNECTORS
    from indintel.http import Fetcher
    import importlib
    f = Fetcher(offline=offline)
    for name in SOURCES:
        t0 = time.time()
        try:
            mod, fn, _ = CONNECTORS[name]
            getattr(importlib.import_module(mod), fn)(f)
            status["sources"][name] = {"ok": True, "s": round(time.time() - t0)}
        except Exception as e:                       # keep going: this source keeps its previous data
            status["sources"][name] = {"ok": False, "s": round(time.time() - t0), "error": f"{type(e).__name__}: {e}"[:300]}
            traceback.print_exc()
        print(f"  fetch {name}: {status['sources'][name]}", flush=True)
    status["network_requests"] = f.n_network


def rebuild(stage: Path, status: dict) -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    from run_all import run_step
    for step in LIVE_STEPS:
        t0 = time.time()
        run_step(step)
        status["steps"][step] = round(time.time() - t0)
    from indintel.export import main as export
    stage.mkdir(parents=True, exist_ok=True)
    for old in stage.glob("*.json"):
        old.unlink()
    export(str(stage), repo_copy=False)


def check(stage: Path) -> list[str]:
    """Problems with the staged bundle; empty when it may be published."""
    problems = []
    current = {p.name for p in CURRENT.glob("*.json")}
    staged = {p.name for p in stage.glob("*.json")}
    if current and staged != current:
        problems.append(f"file set differs from the current bundle: +{sorted(staged - current)} -{sorted(current - staged)}")
    total = sum(p.stat().st_size for p in stage.glob("*.json"))
    if not 1e6 < total < 20e6:
        problems.append(f"bundle size {total / 1e6:.1f} MB outside 1-20 MB")
    idx = json.loads((stage / "index.json").read_text(encoding="utf-8"))
    today = datetime.now(timezone.utc).date().isoformat()
    if not str(idx.get("generated", "")).startswith(today):
        problems.append(f"index.json generated {idx.get('generated')} is not today ({today})")
    if len(idx.get("companies", [])) != 20:
        problems.append(f"{len(idx.get('companies', []))} companies, expected 20")
    for p in sorted(stage.glob("*.json")):
        text = p.read_text(encoding="utf-8")
        if PHONE.search(text) or ("@" in text and EMAIL.search(text)):
            problems.append(f"{p.name}: phone number or e-mail address in the data")
        if not (CURRENT / p.name).exists():
            continue
        new, old = json.loads(text), json.loads((CURRENT / p.name).read_text(encoding="utf-8"))
        for key in (FROZEN_INDEX if p.name == "index.json" else FROZEN_COMPANY):
            if new.get(key) != old.get(key):
                problems.append(f"{p.name}: '{key}' changed, but the study's results are fixed")
        if p.name != "index.json":
            fc = new.get("forecast") or {}
            if not new.get("mapping_only") and fc and not str(fc.get("as_of", "")).startswith(today):
                problems.append(f"{p.name}: forecast as of {fc.get('as_of')}, not today")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, help="folder for the staged dashboard bundle")
    ap.add_argument("--offline", action="store_true", help="use the raw cache only")
    args = ap.parse_args()
    stage = Path(args.stage)
    status = {"started": datetime.now(timezone.utc).isoformat(timespec="seconds"), "sources": {}, "steps": {},
              "stage": str(stage), "result": None}
    out = paths.LOGS / "weekly_status.json"
    try:
        fetch(args.offline, status)
        rebuild(stage, status)
    except Exception as e:
        traceback.print_exc()
        status.update(result="rebuild failed", error=f"{type(e).__name__}: {e}"[:500])
        out.write_text(json.dumps(status, indent=1), encoding="utf-8")
        return 1
    problems = check(stage)
    status.update(problems=problems, result="checked" if not problems else "check failed",
                  failed_sources=[k for k, v in status["sources"].items() if not v["ok"]],
                  finished=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    out.write_text(json.dumps(status, indent=1), encoding="utf-8")
    print(json.dumps({k: status[k] for k in ("result", "problems", "failed_sources")}, indent=1), flush=True)
    return 0 if not problems else 2


if __name__ == "__main__":
    sys.exit(main())
