"""Run every registered chart and write the files the dashboard reads.

    python -m adyn_dash.build --demo                      # synthetic data, no database
    python -m adyn_dash.build --env-file .env             # live database (read-only)
    python -m adyn_dash.build --demo --modules virtual_care,funnel --out dashboard/data

Output (under --out):
    manifest.json                    one entry per chart: module, spec, assumptions, row count, status
    <module>/<chart>.json            the chart's table as a list of records
A chart that fails is recorded in the manifest with its error; the others still build.
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Iterable, Optional

import numpy as np
import pandas as pd

from .database import DemoBackend, PostgresBackend
from .config import Config
from .modules import ALL_MODULES
from .periods import Period, PeriodStore, all_time_config, describe, rules_for, standard_periods
from .source import DataStore, SourceUnavailable


def _clean_value(v):
    if v is None or v is pd.NaT:
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        return None if (math.isnan(v) or math.isinf(v)) else float(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, (pd.Timestamp, datetime, date)):
        return v.isoformat()
    if isinstance(v, pd.Period):
        return str(v)
    if isinstance(v, (pd.Interval,)):
        return str(v)
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return v


def to_records(table: pd.DataFrame) -> list:
    """A table as JSON-safe records (NaN/NaT become null, timestamps become ISO strings)."""
    out = table.copy()
    out.columns = [str(c) for c in out.columns]
    return [{k: _clean_value(v) for k, v in row.items()} for row in out.to_dict("records")]


def _run_chart(module, klass, spec, out_dir: Path, extra: Optional[dict] = None) -> dict:
    entry = {"module": klass.name, "module_title": klass.title, "owner": klass.owner,
             "id": f"{klass.name}.{spec.name}", "spec": spec.as_dict(),
             "assumptions": list(klass.assumptions), **(extra or {})}
    path = out_dir / klass.name / f"{spec.name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        table = module.run(spec.name)
        if "export_metadata" in table.attrs:
            entry["export_metadata"] = json.loads(json.dumps(table.attrs["export_metadata"], default=_clean_value))
        path.write_text(json.dumps(to_records(table), indent=1), encoding="utf-8")
        entry.update(status="empty" if table.empty else "ok", rows=len(table),
                     columns=[str(c) for c in table.columns], file=f"{klass.name}/{spec.name}.json")
        if table.empty:
            entry.update(reason="no_matching_records", message="No matching data is available.")
        if table.attrs:
            entry["analysis_metadata"] = json.loads(json.dumps(table.attrs, default=_clean_value))
    except SourceUnavailable as error:
        path.write_text("[]", encoding="utf-8")
        entry.update(status="empty", reason=error.reason, source=error.key,
                     message="Data is unavailable for this chart.", rows=0,
                     columns=[], file=f"{klass.name}/{spec.name}.json")
    except Exception as error:  # noqa: BLE001  one failing chart must not stop the build
        path.write_text("[]", encoding="utf-8")
        # Database exception details can contain values/connection context.
        message = (type(error).__name__ if type(error).__module__.startswith("psycopg")
                   else f"{type(error).__name__}: {error}"[:300])
        entry.update(status="error", error=message, rows=0, columns=[],
                     file=f"{klass.name}/{spec.name}.json")
    return entry


def _write_manifest(out_dir: Path, entries, demo: bool, date_range: dict, period=None) -> dict:
    manifest = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "source": "demo" if demo else "live",
                "global_filter_support": {
                    "age": {"supported": False, "reason": "No common age cohort is implemented across all exports."},
                    "date_range": date_range,
                },
                "charts": entries}
    if period is not None:
        manifest["period"] = period.as_dict()
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest


def build(modules: Optional[Iterable[str]] = None, out: str = "dashboard/data", demo: bool = False,
          env_file: Optional[str] = None, cfg: Optional[Config] = None,
          periods: Optional[Iterable[Period]] = None) -> dict:
    """Build every chart once, or once per fixed period (out/<period key>/...) when periods are given."""
    cfg = cfg or Config()
    if periods is not None:
        cfg = all_time_config(cfg)
    chosen = [ALL_MODULES[n] for n in (modules or ALL_MODULES)]
    backend = DemoBackend(chosen) if demo else PostgresBackend(cfg, env_file=env_file)
    store = DataStore(backend, cfg)
    out_dir = Path(out)
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        if periods is None:
            entries = []
            for klass in chosen:
                module = klass(store, cfg)
                for spec in klass.charts():
                    entries.append(_run_chart(module, klass, spec, out_dir))
            return _write_manifest(out_dir, entries, demo, {
                "supported": False, "reason": "No common date-range cohort is implemented across all exports; "
                "individual analysis windows are not a dashboard-wide filter."})
        index = []
        for period in periods:
            period_dir = out_dir / period.key
            period_dir.mkdir(parents=True, exist_ok=True)
            entries = []
            for klass in chosen:
                instances = {}  # one module instance per distinct rule set, so cached tables never mix
                sources = {s.name: s for s in klass.sources}
                for spec in klass.charts():
                    rules = rules_for(klass.name, spec.name)
                    applies = rules is not None and (period.bounded or any(r.always for r in rules.values()))
                    key = id(rules) if applies else None
                    if key not in instances:
                        view = store if key is None else PeriodStore(store, rules, period, sources)
                        instances[key] = klass(view, cfg)
                    entries.append(_run_chart(instances[key], klass, spec, period_dir,
                                              {"period": describe(klass.name, spec.name)}))
            _write_manifest(period_dir, entries, demo, {
                "supported": "fixed_periods",
                "reason": "Built once per fixed period; see each chart's period.mode."}, period)
            index.append({**period.as_dict(), "dir": period.key,
                          "errors": sum(e["status"] == "error" for e in entries),
                          "empty": sum(e["status"] == "empty" for e in entries)})
        result = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "source": "demo" if demo else "live", "periods": index}
        (out_dir / "periods.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
        return result
    finally:
        backend.close()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--demo", action="store_true", help="use synthetic data instead of the database")
    p.add_argument("--env-file", help="path to a .env file with DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD (default: ./.env)")
    p.add_argument("--modules", help="comma-separated module names (default: all)")
    p.add_argument("--out", default="dashboard/data")
    p.add_argument("--as-of", help="date used for ages (default: today)")
    p.add_argument("--schema", help="database schema (or DB_SCHEMA)")
    p.add_argument("--sql-override-dir", help="optional folder of compatible replacement queries")
    p.add_argument("--vc-data-through", help="provisional inclusive UTC cutoff for virtual-care repeat charts")
    p.add_argument("--vc-window-days", type=int, default=90)
    p.add_argument("--periods", action="store_true",
                   help="build once per fixed period (all time, calendar years, last full quarter) into out/<period>/")
    p.add_argument("--data-through", help="inclusive last date of the data, used to define periods (default: today)")
    p.add_argument("--years", help="comma-separated calendar years to build as periods (default: the last two)")
    a = p.parse_args(argv)
    cfg = Config(as_of=a.as_of, database_schema=a.schema, sql_override_dir=a.sql_override_dir,
                 vc_data_through=a.vc_data_through, vc_window_days=a.vc_window_days)
    periods = None
    if a.periods:
        through = a.data_through or a.vc_data_through or date.today().isoformat()
        years = [int(y) for y in a.years.split(",")] if a.years else ()
        periods = standard_periods(through, years)
    manifest = build(a.modules.split(",") if a.modules else None, a.out, a.demo, a.env_file, cfg, periods)
    if periods is not None:
        for p_ in manifest["periods"]:
            print(f"{p_['label']:<34} errors: {p_['errors']}  empty: {p_['empty']}")
        return 1 if any(p_["errors"] for p_ in manifest["periods"]) else 0
    ok = [c for c in manifest["charts"] if c["status"] == "ok"]
    bad = [c for c in manifest["charts"] if c["status"] == "error"]
    empty = [c for c in manifest["charts"] if c["status"] == "empty"]
    print(f"Built {len(ok)} charts into {Path(a.out).resolve()}")
    print(f"Empty states: {len(empty)}; errors: {len(bad)}")
    for c in bad:
        print(f"  FAILED {c['id']}: {c['error']}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
