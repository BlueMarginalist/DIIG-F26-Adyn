"""The dashboard's data step: back-end exports in, small aggregate tables out to the browser.

Runs once, when Quarto renders the page. It reads the back end's fixed-period build
(`python -m adyn_dash.build --periods ...`, one folder per period), keeps only the charts the page
draws, hides small cells and hands the result to Observable JS. Nothing queries a database afterwards.

WHERE THE NUMBERS COME FROM
    ADYN_DATA_DIR set   -> a period build made elsewhere (for example a live build against the database):
                             python -m adyn_dash.build --env-file .env --periods \
                                 --data-through YYYY-MM-DD --vc-data-through YYYY-MM-DD --out <dir>
    ADYN_DATA_DIR unset -> this script runs the same build on the back end's synthetic demo data.

    ADYN_REPO        the back-end checkout (folder containing adyn_dash/). Default: ../../Adyn-Backend, then ..
    ADYN_MIN_CELL    smallest group shown (default 10). Smaller non-zero counts are hidden, see suppress().

SMALL GROUPS
    Every number here ends up inside the HTML file. A row with any count (customers, patients, visits,
    orders, ...) between 1 and ADYN_MIN_CELL - 1 has all its numbers hidden and is marked `suppressed`.
    Zero stays zero. Medians without a count column (hormone_by_type) cannot be checked here; the back
    end only drops method groups under 3 patients.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEMO_THROUGH = "2025-09-30"          # demo data runs to autumn 2025
MIN_CELL = int(os.environ.get("ADYN_MIN_CELL", "10"))

# Columns that count people, or events small enough to point to a person (visits, orders, samples).
# Used only to decide suppression.
PERSON_COLUMNS = {
    "customers", "patients", "customer_ids", "repeat_customers", "denominator", "report_viewers",
    "booked_without_observed_completion", "n_patients", "n_picked", "paid_customers", "shipped_customers",
    "viewed", "customers_with_usable_span", "ids_with_usable_span", "repeat_customer_ids", "kits",
    "delivered_kits", "both_valid", "n", "paid", "shipped", "n_yes", "n_customers", "n_unknown",
    # event counts that can still point to a person when tiny
    "visits", "pairs", "reports", "async_visits", "orders", "n_orders", "n_records", "shipments", "records",
    "samples", "with_sample", "valid", "n_values", "n_analyzed", "genotyped",
}
# Columns that describe the row, never hidden
KEEP_COLUMNS = {"bin_start", "bin_end", "window_days", "cutoff_exclusive", "small_n", "small_group",
                "cutoff_completeness_confirmed"}

# Every back-end chart the page draws, in page order
CHARTS = [
    # Overview
    "customer_journey.north_star", "customer_journey.milestone_summary", "virtual_care.viewer_conversion",
    "virtual_care.repeat_overall", "funnel.stage_gaps", "virtual_care.approved_visit_frequency",
    "biomarkers.hormone_by_age_bc", "prescriptions.customer_age",
    # Customer journey
    "funnel.cohort_by_month",
    # Fulfillment and sample return
    "funnel.delivered_kit_returns", "funnel.delivered_kit_both_valid", "funnel.kit_outcomes",
    "funnel.replacement_vs_viewing", "funnel.replacement_buckets", "funnel.replacement_reason_classes",
    "funnel.replaced_sample_status", "funnel.timing_steps", "funnel.furthest_step", "funnel.ship_rate_by_state",
    # Virtual care
    "virtual_care.viewer_noncompletion_status", "virtual_care.repeat_by_age", "virtual_care.repeat_by_rx",
    "virtual_care.visit_spans", "virtual_care.overall_visit_span", "virtual_care.satisfaction",
    "virtual_care.monthly_visits",
    # Hormones and DNA
    "biomarkers.hormones_out_of_range", "biomarkers.hormone_baseline_ranges",
    "biomarkers.switching_by_hormone_range",
    "biomarkers.dna_depression_distribution", "biomarkers.dna_mood_concern_by_risk",
    "biomarkers.dna_switching_by_genetics", "biomarkers.dna_carrier_prevalence",
    "biomarkers.dna_carriers_family_clots", "biomarkers.clot_carriers_by_type",
    # Rx
    "biomarkers.switching", "biomarkers.products", "prescriptions.repeat_customers",
    "prescriptions.prescriptions_per_patient", "prescriptions.orders_by_month", "biomarkers.side_effects_by_type",
    "biomarkers.bc_goals_by_type", "prescriptions.shipments_by_state",
]


def backend_repo() -> Path:
    for c in (os.environ.get("ADYN_REPO"), HERE.parent.parent / "Adyn-Backend", HERE.parent):
        if c and (Path(c) / "adyn_dash" / "adyn_dash" / "periods.py").is_file():
            return Path(c).resolve()
    raise FileNotFoundError("Set ADYN_REPO to a back-end checkout that has adyn_dash/adyn_dash/periods.py")


def period_build_dir() -> tuple[Path, str]:
    if os.environ.get("ADYN_DATA_DIR"):
        return Path(os.environ["ADYN_DATA_DIR"]), os.environ.get("ADYN_DATA_THROUGH", "")
    out = HERE / "_data" / "demo"
    subprocess.run([sys.executable, "-W", "ignore", "-m", "adyn_dash.build", "--demo", "--periods",
                    "--data-through", DEMO_THROUGH, "--vc-data-through", DEMO_THROUGH, "--out", str(out)],
                   cwd=backend_repo() / "adyn_dash", check=True, capture_output=True, text=True)
    return out, DEMO_THROUGH


def _is_count(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def suppress(rows: list, labels=()) -> tuple[list, int]:
    """Hide every number of a row whose person count is 1..MIN_CELL-1. Label columns (the chart's x and
    colour columns, such as a number-of-prescriptions bucket) stay, so the row keeps its place."""
    keep = KEEP_COLUMNS | {c for c in labels if c and c not in PERSON_COLUMNS}  # a count is never a label
    out, hidden = [], 0
    for r in rows:
        small = any(_is_count(r.get(c)) and 0 < r[c] < MIN_CELL for c in PERSON_COLUMNS if c in r)
        if small:
            hidden += 1
            r = {k: (None if _is_count(v) and k not in keep else v) for k, v in r.items()}
            r["suppressed"] = True
        out.append(r)
    return out, hidden


_NP_STR = re.compile(r"np\.str_\('([^']*)'\)")


def clean_option(text):
    """Questionnaire options arrive as "[np.str_('Weight gain')]"; show "Weight gain"."""
    if not isinstance(text, str):
        return text
    inner = _NP_STR.findall(text)
    return ", ".join(inner) if inner else text.strip("[]'\"")


def load() -> dict:
    build_dir, through = period_build_dir()
    index = json.loads((build_dir / "periods.json").read_text(encoding="utf-8"))
    data = {}
    for p in index["periods"]:
        manifest = json.loads((build_dir / p["dir"] / "manifest.json").read_text(encoding="utf-8"))
        by_id = {c["id"]: c for c in manifest["charts"]}
        charts = {}
        for cid in CHARTS:
            c = by_id.get(cid)
            if c is None:
                charts[cid] = {"status": "error", "message": "Chart not found in this build.", "rows": []}
                continue
            rows = json.loads((build_dir / p["dir"] / c["file"]).read_text(encoding="utf-8"))
            if "option" in (c.get("columns") or []):
                for r in rows:
                    r["option"] = clean_option(r["option"])
            rows, hidden = suppress(rows, (c["spec"].get("x"), c["spec"].get("color")))
            charts[cid] = {"status": c["status"], "message": c.get("message") or c.get("error", ""),
                           "title": c["spec"]["title"], "note": c["spec"].get("note", ""),
                           "period": c.get("period", {"mode": "all_dates", "text": ""}),
                           "rows": rows, "suppressed": hidden}
        data[p["key"]] = charts
    periods = [{k: p[k] for k in ("key", "label", "start", "end")} for p in index["periods"]]
    return {"source": index["source"], "generated_at": index["generated_at"], "data_through": through,
            "min_cell": MIN_CELL, "periods": periods, "data": data}
