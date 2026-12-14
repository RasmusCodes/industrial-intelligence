"""The weekly refresh refuses a bundle whose study results changed, that is stale, or that carries contact details."""
import importlib.util
import json
import pathlib
from datetime import datetime, timezone


def load_weekly():
    path = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "weekly_update.py"
    spec = importlib.util.spec_from_file_location("weekly_update", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write_bundle(d: pathlib.Path, generated: str, results=1, backtest=1, title="ok", n=20):
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.json").write_text(json.dumps({"generated": generated, "companies": [{"ticker": f"C{i}"} for i in range(n)],
                                              "results": {"r": results}, "meta": {}, "pad": "x" * 600_000}))
    (d / "C0.json").write_text(json.dumps({"backtest": [backtest], "forecast": {"as_of": generated},
                                           "timeline": [{"title": title}], "pad": "y" * 600_000}))


def test_weekly_check(tmp_path, monkeypatch):
    weekly = load_weekly()
    today = datetime.now(timezone.utc).date().isoformat()
    current, stage = tmp_path / "current", tmp_path / "stage"
    write_bundle(current, "2026-11-26")
    monkeypatch.setattr(weekly, "CURRENT", current)
    write_bundle(stage, today)
    assert weekly.check(stage) == []
    write_bundle(stage, today, results=2)
    assert any("'results' changed" in p for p in weekly.check(stage))
    write_bundle(stage, today, backtest=2)
    assert any("'backtest' changed" in p for p in weekly.check(stage))
    write_bundle(stage, today, title="Media: someone@example.com, (555) 010-1234")
    assert any("e-mail" in p for p in weekly.check(stage))
    write_bundle(stage, "2026-12-01")
    assert any("not today" in p for p in weekly.check(stage))
    write_bundle(stage, today, n=19)
    assert any("19 companies" in p for p in weekly.check(stage))
