"""Fixed reporting periods for the dashboard.

The dashboard is a static page, so it cannot re-run an analysis for an arbitrary date range. Instead the
build runs once per fixed period (all time, each calendar year, the last full quarter) and the page offers
those periods in a selector (the dashboard's filter.date).

Two principles, applied to every chart that can follow a period:

1. The period selects the start. Charts that follow people pick them by the date their story starts
   (first paid order, first completed visit, first report view, first prescription order).
2. Only events inside the period count. Later events after the period end are treated as not having
   happened yet.

A period never changes a metric definition. It only narrows the rows a chart starts from, with one rule
per source, declared in PERIOD_RULES below:

* ``entry``: people whose first qualifying event falls in the period; only their rows dated inside the
  period are kept.
* ``rows``: rows whose own date falls in the period (orders placed, visits held, results created).
* ``via``: rows linked to rows of another source that fall in the period (shipments of orders placed).
* ``censor``: event dates outside the period are blanked, so the event does not count.

A chart with no rule is ``all_dates``: its source is aggregated in SQL without a usable date, so the chart
shows all observed dates whatever period is selected, and the manifest says so.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Tuple

import pandas as pd

from .metrics import COMPLETED_OUTCOME, COMPLETED_STATUS
from .source import DataStore, Source


@dataclass(frozen=True)
class Period:
    """[start, end) as ISO dates. start/end of None means unbounded (all time)."""
    key: str
    label: str
    start: Optional[str] = None
    end: Optional[str] = None

    @property
    def bounded(self) -> bool:
        return self.start is not None or self.end is not None

    def mask(self, values: pd.Series) -> pd.Series:
        when = pd.to_datetime(values, errors="coerce", utc=True, format="mixed")
        keep = when.notna()
        if self.start:
            keep &= when >= pd.Timestamp(self.start, tz="UTC")
        if self.end:
            keep &= when < pd.Timestamp(self.end, tz="UTC")
        return keep

    def as_dict(self) -> dict:
        return {"key": self.key, "label": self.label, "start": self.start, "end": self.end}


def standard_periods(data_through: str, years: Iterable[int] = ()) -> List[Period]:
    """All time, each listed calendar year (default: the two years up to data_through), last full quarter."""
    through = date.fromisoformat(data_through)
    years = sorted(set(years) or {through.year - 1, through.year})
    periods = [Period("all", "All time")]
    for y in years:
        end = min(date(y + 1, 1, 1), through + timedelta(days=1))
        label = str(y) if end == date(y + 1, 1, 1) else f"{y} to date"
        periods.append(Period(str(y), label, f"{y}-01-01", end.isoformat()))
    # last quarter that ends on or before data_through
    q_start_month = 3 * ((through.month - 1) // 3) + 1
    this_q = date(through.year, q_start_month, 1)
    next_day = through + timedelta(days=1)
    q_end = this_q if next_day < _add_months(this_q, 3) else _add_months(this_q, 3)
    q_start = _add_months(q_end, -3)
    quarter = (q_start.month - 1) // 3 + 1
    periods.append(Period("last_quarter", f"Last full quarter (Q{quarter} {q_start.year})",
                          q_start.isoformat(), q_end.isoformat()))
    return periods


def _add_months(d: date, months: int) -> date:
    m = d.month - 1 + months
    return date(d.year + m // 12, m % 12 + 1, 1)


@dataclass(frozen=True)
class Rule:
    kind: str                              # entry | rows | via | keep (only censor/flags)
    date: Optional[str] = None             # date column (on the linked source for "via")
    id: Optional[str] = None               # person column for "entry"; link column for "via"
    where: Tuple[Tuple[str, str], ...] = ()  # entry event filter: (column, value), case-insensitive
    source: Optional[str] = None           # "via": linked source name in the same module
    source_id: Optional[str] = None        # "via": linked source's key column
    within: bool = True                    # "entry": keep only the rows dated inside the period
    censor: Tuple[str, ...] = ()           # event dates blanked when outside the period
    flags: Tuple[Tuple[str, str], ...] = ()  # (flag, date): flag set False when its date is outside
    always: bool = False                   # also applies to "all time" (a cohort definition, not a window)
    text: str = ""                         # plain-language description for the dashboard

    def apply(self, frame: pd.DataFrame, period: Period, linked: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        if self.kind == "rows":
            out = frame.loc[period.mask(frame[self.date])].copy()
        elif self.kind == "entry":
            events = frame
            for column, value in self.where:
                events = events.loc[events[column].astype("string").str.strip().str.lower().eq(value)]
            first = pd.to_datetime(events[self.date], errors="coerce", utc=True, format="mixed") \
                .groupby(events[self.id]).min()
            ids = first.index[period.mask(first)]
            out = frame.loc[frame[self.id].isin(ids)].copy()
            if self.within:
                out = out.loc[period.mask(out[self.date])]
        elif self.kind == "via":
            keys = linked.loc[period.mask(linked[self.date]), self.source_id]
            out = frame.loc[frame[self.id].isin(keys)].copy()
        elif self.kind == "keep":
            out = frame.copy()
        else:
            raise ValueError(f"Unknown period rule {self.kind}")
        if period.bounded:
            for flag, column in self.flags:
                when = out[column]
                out.loc[when.notna() & ~period.mask(when), flag] = False
            for column in self.censor:
                out[column] = out[column].where(period.mask(out[column]))
        return out


def entry(id_col, date_col, text, where=(), censor=()):
    return Rule("entry", date_col, id=id_col, where=tuple(where), censor=tuple(censor), text=text)


def rows(date_col, text, censor=()):
    return Rule("rows", date_col, censor=tuple(censor), text=text)


def via(id_col, source, source_id, date_col, text, always=False):
    return Rule("via", date_col, id=id_col, source=source, source_id=source_id, always=always, text=text)


def blank(*columns, text=""):
    return Rule("keep", censor=tuple(columns), text=text)


# ---- rules per chart ---------------------------------------------------------------------------------------
_FUNNEL_EVENTS = ("sent_to_allied", "shipped", "lab_received", "lab_processed", "result_created",
                  "result_approved_date", "result_viewed")
_PAID = {"customers_raw": Rule(
    "rows", "first_paid", censor=_FUNNEL_EVENTS, flags=(("result_approved", "result_approved_date"),),
    text="Customers whose first paid order is in the period; later steps count only if they happened "
         "inside the period. An approval without a recorded date is kept.")}
_PAID_MONTHS = {"cohort_by_month": rows("paid_month", "Paid orders in the period, by month paid. Profile and "
                                        "shipping shares are counted by the SQL at any later date.")}
_REPLACEMENT_MONTHS = {"replacements_by_month": rows("paid_month", "Replacement orders paid in the period, by month.")}
_COMPLETED = (("status", COMPLETED_STATUS), ("appointment_outcome", COMPLETED_OUTCOME))
_FIRST_VISIT = {"appointments": entry(
    "customer_id", "appointment_date",
    "Customers whose first completed visit is in the period; only their visits inside the period count.",
    where=_COMPLETED)}
_VISITS_HELD = {"appointments": rows("appointment_date", "Completed visits held in the period.")}
_REPORTS_VIEWED = {"reports": rows("customer_viewed_date", "Reports viewed in the period; only bookings made "
                                   "inside the period count."),
                   "appointments": rows("created_date", "")}
_FIRST_VIEW = {"customer_cohort": rows("first_viewed_date",
                                       "Customers who first viewed a report in the period; bookings and "
                                       "completed visits count only inside the period."),
               "appointments": rows("created_date", "", censor=("appointment_date",))}
_APPROVED_VIEWERS = {"customer_cohort": rows("first_viewed_date",
                                             "Customers with a PoR-approved result who first viewed a report in "
                                             "the period (the approval date is not exported, so the first view "
                                             "stands in for it); completed visits inside the period."),
                     "appointments": rows("appointment_date", "")}
_ORDERS = {"rx_orders": rows("date_order_placed", "Prescription orders placed in the period.")}
_RX_PATIENTS = {"rx_orders": entry("customer_id", "date_order_placed",
                                   "Customers whose first prescription order is in the period; only their "
                                   "orders inside the period count.")}
_WRITTEN_PATIENTS = {"rx_written": entry("patient_id", "rx_written_date_time",
                                         "Patients whose first written prescription is in the period; only "
                                         "prescriptions written inside the period count.")}
_WRITTEN = {"rx_written": rows("rx_written_date_time", "Prescriptions written in the period.")}
_PACKED = {"rx_packed": rows("order_receipt_date_time", "Orders received by the pharmacy in the period.")}
_SHIPPED = {"rx_shipments": via("rx_order_id", "rx_orders", "id", "date_order_placed",
                                "Shipments of prescription orders placed in the period.")}
_HORMONE_PATIENTS = {"hormones_raw": entry("customer_id", "created_date",
                                           "Patients whose first hormone result is in the period; only results "
                                           "inside the period count.")}
_HORMONE_RESULTS = {"hormones_raw": rows("created_date", "Hormone results created in the period.")}
_HORMONE_TESTS = {"hormones_raw": rows("created_date", "Hormone tests in the period; birth control status "
                                       "uses prescription orders placed before each test.")}
_BIO_RX = {"rx_orders": entry("customer_id", "date_order_placed",
                              "Patients whose first prescription order is in the period; only orders inside "
                              "the period count (first and last method within the period).")}
_PAID_COHORT = {
    "customers": via("id", "orders", "customer_id", "date_order_paid", always=True,
                     text="Customers with a paid order in the period (all time: any paid order); later "
                          "milestones count only if they happened inside the period. Milestones without a "
                          "date (profile, approvals, sample validity, med bio) count whenever recorded."),
    "orders": blank("date_order_paid"),
    "shipments": blank("date_shipped", "delivered_to_customer_date"),
    "samples": blank("received_by_lab_date"),
    "result_values": blank("customer_viewed_date"),
    "appointments": blank("emailed_date", "appointment_date"),
}

PERIOD_RULES: Dict[str, Dict[str, Dict[str, Rule]]] = {
    "funnel": {
        **{c: _PAID for c in ("funnel", "stage_gaps", "ship_rate_by_year", "ship_rate_by_state",
                              "result_rates_by_year")},
        "cohort_by_month": _PAID_MONTHS,
        "replacements_by_month": _REPLACEMENT_MONTHS,
    },
    "virtual_care": {
        **{c: _FIRST_VISIT for c in ("visit_frequency", "visit_spans", "overall_visit_span", "visit_gaps",
                                     "transitions", "video_to_async", "first_visit_types", "quality")},
        **{c: _VISITS_HELD for c in ("satisfaction", "monthly_visits")},
        **{c: _REPORTS_VIEWED for c in ("report_waits", "report_wait_by_type")},
        **{c: _FIRST_VIEW for c in ("viewer_conversion", "viewer_noncompletion_status")},
        "approved_visit_frequency": _APPROVED_VIEWERS,
    },
    "prescriptions": {
        **{c: _ORDERS for c in ("orders_by_month", "order_status", "approval_flags", "orders_by_sku",
                                "orders_by_bc", "refills_allowed", "quantity_distribution", "quantity_by_bc",
                                "payment_delay", "payment_delay_by_sku", "payment_delay_by_bc",
                                "payment_delay_trend", "missing_values")},
        "repeat_customers": _RX_PATIENTS,
        **{c: _WRITTEN_PATIENTS for c in ("prescriptions_per_patient", "customer_age")},
        "entry_delay": _WRITTEN,
        **{c: _PACKED for c in ("packing_delay", "packing_delay_trend")},
        "shipments_by_state": _SHIPPED,
    },
    "biomarkers": {
        **{c: _HORMONE_PATIENTS for c in ("hormone_by_type", "rx_by_hormone_third", "hormone_tests")},
        **{c: _HORMONE_RESULTS for c in ("hormones_out_of_range", "hormone_reference_summary",
                                         "hormone_spikes")},
        **{c: _HORMONE_TESTS for c in ("hormone_by_age_bc", "patients_by_age_bc", "hormone_baseline_ranges")},
        "switching_by_hormone_range": _HORMONE_PATIENTS,
        **{c: _BIO_RX for c in ("products", "switching", "bc_goals_by_type", "side_effects_by_type")},
    },
    "customer_journey": {c: _PAID_COHORT for c in ("milestone_summary", "milestones", "north_star",
                                                   "north_star_counts", "link_checks")},
}


def rules_for(module: str, chart: str) -> Optional[Dict[str, Rule]]:
    """The source rules for one chart, or None when the chart cannot follow a period."""
    return PERIOD_RULES.get(module, {}).get(chart)


def describe(module: str, chart: str) -> dict:
    rules = rules_for(module, chart)
    if rules is None:
        return {"mode": "all_dates",
                "text": "Shows all observed dates: its source is aggregated without a usable date."}
    return {"mode": "period", "text": " ".join(r.text for r in rules.values() if r.text)}


def all_time_config(cfg):
    """Config for a period build: the funnel monthly cohort window is opened to all observed dates, and
    each period then keeps its own months (rule on paid_month)."""
    return replace(cfg, cohort_start="2000-01-01", cohort_end="2100-01-01")


class PeriodStore:
    """A DataStore view that narrows each source with the chart's rule; other sources pass through."""

    def __init__(self, base: DataStore, rules: Dict[str, Rule], period: Period, module_sources: Dict[str, Source]):
        self.base, self.rules, self.period = base, rules, period
        self.cfg = base.cfg
        self._sources = module_sources
        self._cache: Dict[str, pd.DataFrame] = {}

    def get(self, source: Source) -> pd.DataFrame:
        frame = self.base.get(source)
        rule = self.rules.get(source.name)
        if rule is None or not (self.period.bounded or rule.always):
            return frame
        if source.key not in self._cache:
            linked = self.base.get(self._sources[rule.source]) if rule.kind == "via" else None
            self._cache[source.key] = rule.apply(frame, self.period, linked)
        return self._cache[source.key]
