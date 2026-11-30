import json

import pandas as pd

from adyn_dash.build import build
from adyn_dash.config import Config
from adyn_dash.modules import ALL_MODULES
from adyn_dash.periods import PERIOD_RULES, Period, entry, rows, standard_periods, via

P2024 = Period("2024", "2024", "2024-01-01", "2025-01-01")


def test_standard_periods_use_full_years_and_last_full_quarter():
    keys = [(p.key, p.start, p.end) for p in standard_periods("2025-09-30")]
    assert keys == [("all", None, None), ("2024", "2024-01-01", "2025-01-01"),
                    ("2025", "2025-01-01", "2025-10-01"), ("last_quarter", "2025-07-01", "2025-10-01")]
    # mid-quarter: the last *full* quarter is the previous one
    last = standard_periods("2025-11-15")[-1]
    assert (last.start, last.end) == ("2025-07-01", "2025-10-01")


def test_entry_rule_selects_start_in_period_and_keeps_only_events_inside():
    d = pd.DataFrame({"customer_id": [1, 1, 1, 2, 2], "status": ["completed"] * 5,
                      "when": ["2024-03-01", "2024-08-01", "2025-02-01", "2023-12-01", "2024-05-01"]})
    kept = entry("customer_id", "when", "", where=(("status", "completed"),)).apply(d, P2024)
    assert kept.when.tolist() == ["2024-03-01", "2024-08-01"]   # 2 started in 2023; 2025 event is outside


def test_censor_blanks_events_outside_and_flags_follow_their_date():
    from adyn_dash.periods import Rule
    d = pd.DataFrame({"first_paid": ["2024-02-01", "2024-03-01"], "viewed": ["2024-05-01", "2025-03-01"],
                      "approved": [True, True], "approved_at": ["2024-04-01", "2025-01-02"]})
    out = Rule("rows", "first_paid", censor=("viewed",), flags=(("approved", "approved_at"),)).apply(d, P2024)
    assert out.viewed.isna().tolist() == [False, True]
    assert out.approved.tolist() == [True, False]


def test_paid_cohort_rule_applies_to_all_time():
    from adyn_dash.periods import PERIOD_RULES
    assert PERIOD_RULES["customer_journey"]["north_star"]["customers"].always


def test_rows_and_via_rules():
    d = pd.DataFrame({"id": [1, 2], "when": ["2024-06-01", "2025-06-01"]})
    assert rows("when", "").apply(d, P2024).id.tolist() == [1]
    ships = pd.DataFrame({"order_id": [1, 2, 2]})
    assert via("order_id", "orders", "id", "when", "").apply(ships, P2024, d).order_id.tolist() == [1]


def test_rules_name_real_charts_and_sources():
    for module, charts in PERIOD_RULES.items():
        klass = ALL_MODULES[module]
        names = {c.name for c in klass.charts()}
        sources = {s.name for s in klass.sources}
        for chart, rules in charts.items():
            assert chart in names, f"{module}.{chart}"
            assert set(rules) <= sources, f"{module}.{chart}"


def test_period_build_writes_one_folder_per_period(tmp_path):
    periods = standard_periods("2025-09-30")
    index = build(out=str(tmp_path), demo=True, cfg=Config(vc_data_through="2025-09-30"), periods=periods)
    assert [p["key"] for p in index["periods"]] == ["all", "2024", "2025", "last_quarter"]
    assert all(p["errors"] == 0 for p in index["periods"])
    m = json.loads((tmp_path / "2024" / "manifest.json").read_text())
    by_id = {c["id"]: c for c in m["charts"]}
    assert by_id["funnel.funnel"]["period"]["mode"] == "period"
    assert by_id["funnel.kit_outcomes"]["period"]["mode"] == "all_dates"
    paid_all = json.loads((tmp_path / "all" / "funnel" / "funnel.json").read_text())[1]["customers"]
    paid_2024 = json.loads((tmp_path / "2024" / "funnel" / "funnel.json").read_text())[1]["customers"]
    assert 0 < paid_2024 < paid_all
    months = json.loads((tmp_path / "2024" / "funnel" / "cohort_by_month.json").read_text())
    assert months and all(r["paid_month"].startswith("2024") for r in months)
