"""Weekly "cubes" behind every chart, so the browser can filter by date and age without querying a database.

HOW THE PAGE USES THEM
    SQL runs once, when the dashboard is rendered. Each dataset is one row per
        (week of the chart's own date field, age band, category)  ->  additive measures
    Observable JS adds up the weeks and ages the viewer selects, then computes percentages, medians and
    ratios from those sums. Percentages are never averaged: numerators and denominators are stored.

CONNECTING REAL DATA
    Replace sample_frames() with queries that return the same long DataFrames (see CONTRACT below), then
    keep cube(). In SQL the shape is simply:
        SELECT date_trunc('week', <date field>) AS week, age, <category columns>, SUM(...) / COUNT(*) ...
        GROUP BY 1, 2, 3
    The <date field> of each dataset is listed in CONTRACT and shown in the card's "SQL & code" panel.
    For medians, group by a duration or value bin and return n per bin; BIN_WIDTH below records bin sizes.
    Everything returned here ends up inside the HTML file: return aggregates only, and suppress or merge
    very small cells before sharing real data.

THE NUMBERS ARE FABRICATED SAMPLE DATA. With the default filters (last 12 months, all ages) they add up
to the figures in the original mockup. Outside that selection they vary a little, so filtering is visible.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# dataset -> (date field that defines `week`, category columns, additive measure columns)
CONTRACT = {
    "segments":        ("orders.date_order_paid", ["segment"], ["n"]),
    "visits":          ("appointments.appointment_date", ["visit_type", "bucket"], ["n"]),
    "estradiol":       ("hormonevalues.created_date", ["birth_control", "bin"], ["n"]),
    "shbg":            ("hormonevalues.created_date", ["birth_control", "bin"], ["n"]),
    "step_days":       ("orders.date_order_paid", ["step", "bin"], ["n"]),
    "cumulative":      ("orders.date_order_paid", ["series", "day"], ["done", "paid"]),
    "predictors":      ("orders.date_order_paid", ["predictor"], ["events_with", "days_with", "events_without", "days_without"]),
    "viewed_by_exp":   ("orders.date_order_paid", ["experience"], ["yes", "total"]),
    "samples_per_kit": ("orders.date_order_paid", ["samples"], ["n"]),
    "path_days":       ("orders.date_order_paid", ["journey", "stage", "bin"], ["n"]),
    "completion_age":  ("orders.date_order_paid", ["all"], ["yes", "total"]),
    "purchase":        ("orders.date_order_paid", ["purchase"], ["yes", "total"]),
    "signals":         ("orders.date_order_paid", ["signal"], ["yes_with", "no_with", "yes_without", "no_without"]),
    "state":           ("orders.date_order_paid", ["state"], ["completed", "gift", "total"]),
    "state_days":      ("orders.date_order_paid", ["state", "bin"], ["n"]),
    "not_completed":   ("appointments.appointment_date", ["status"], ["n", "viewers"]),
    "repeat_pred":     ("appointments.appointment_date", ["predictor"], ["yes_with", "no_with", "yes_without", "no_without"]),
    "satisfaction":    ("appointments.appointment_date", ["visit_type"], ["recorded", "expected_blank", "unclear_blank", "score_sum", "total"]),
    "satisfaction_all":("appointments.appointment_date", ["all"], ["score_sum", "scores"]),
    "dna_quality":     ("samples.received_by_lab_date", ["result"], ["n"]),
    "cyp2c19":         ("samples.received_by_lab_date", ["status"], ["n"]),
    "biomarker_values":("hormonevalues.created_date", ["biomarker", "bin"], ["n"]),
    "biomarker_range": ("hormonevalues.created_date", ["biomarker"], ["out", "total"]),
    "variants":        ("samples.received_by_lab_date", ["gene"], ["carriers", "total"]),
    "kpi_rates":       ("orders.date_order_paid", ["metric"], ["yes", "total"]),
    "kpi_days":        ("orders.date_order_paid", ["metric", "bin"], ["n"]),
}

AGES = ["<24", "25–29", "30–34", "35+"]
SHARE = np.array([.12, .28, .33, .27])
BIN_OFFSETS = np.array([-2, -1, 0, 1, 2])
BIN_WEIGHTS = np.array([.1, .2, .4, .2, .1])

BIN_WIDTH: dict[str, dict[str, float]] = {}


class _Sample:
    """Splits mockup totals into weekly, age-level rows.

    `trend` and `age_effect` are zero on average over the last 52 weeks and over the age mix, so the
    default selection reproduces the mockup exactly while other selections differ slightly.
    """

    def __init__(self, weeks, paid_week):
        self.weeks = list(weeks)
        share = np.asarray(paid_week, float)
        last = slice(len(share) - 52, len(share))
        self.week_share = share / share[last].sum()                      # last 52 weeks sum to 1
        raw = np.clip((np.arange(len(share)) - (len(share) - 26.5)) / 26.0, -1.6, 1.0)
        self.trend = raw - np.sum(self.week_share[last] * raw[last])     # newer weeks above, older below
        effect = np.array([0.9, 0.4, -0.2, -0.7])
        self.age_effect = effect - np.sum(SHARE * effect)
        self.base = np.outer(self.week_share, SHARE)                     # fraction of a 12-month total

    def factor(self, by_age=True, strength=1.0):
        """Variation for each (week, age); averages to zero over the default selection."""
        f = 0.14 * self.trend[:, None] + (0.07 * self.age_effect[None, :] if by_age else 0)
        return strength * np.broadcast_to(f, self.base.shape)

    def rate(self, p, by_age=True, strength=1.0):
        """A proportion that moves around p but stays inside (0, 1)."""
        return p + self.factor(by_age, strength) * min(p, 1 - p)

    def shares(self, targets, by_age=True):
        """Category shares (summing to 1) for each (week, age)."""
        s = np.asarray(targets, float) / np.sum(targets)
        sign = np.where(np.arange(len(s)) % 2 == 0, 1.0, -1.0)
        direction = s * sign - s * np.sum(s * sign)                      # sums to zero
        return s[None, None, :] + self.factor(by_age)[:, :, None] * direction[None, None, :]

    def frame(self, categories: dict, measures: dict) -> pd.DataFrame:
        """categories: constant labels for this block; measures: name -> array of shape (weeks, ages)."""
        w, a = self.base.shape
        out = {"week": np.repeat(self.weeks, a), "age": np.tile(AGES, w)}
        for k, v in categories.items():
            out[k] = [v] * (w * a)
        for k, v in measures.items():
            out[k] = np.asarray(v, float).reshape(-1)
        return pd.DataFrame(out)

    def histogram(self, dataset, group, categories, median, total, width=None, age=None):
        """Binned values whose interpolated median is `median` for the default selection."""
        width = width or max(round(median * 0.08, 2), 0.1)
        BIN_WIDTH.setdefault(dataset, {})[group] = width
        counts = self.base * total
        shift = 1.2 * 0.1 * self.factor(by_age=age is None, strength=4)  # moves mass between bins 2 and 4
        frames = []
        for i, (offset, weight) in enumerate(zip(BIN_OFFSETS, BIN_WEIGHTS)):
            part = weight + (-shift if i == 1 else shift if i == 3 else 0)
            n = counts * np.clip(part, 0, None)
            if age is not None:                                          # this median belongs to one age band
                n = n * (np.arange(len(AGES)) == age)[None, :] / SHARE[age]
            frames.append(self.frame({**categories, "bin": round(median + offset * width, 4)}, {"n": n}))
        return pd.concat(frames, ignore_index=True)


def sample_frames(weeks, paid_week) -> dict[str, pd.DataFrame]:
    """Fabricated long-format datasets that follow CONTRACT."""
    S = _Sample(weeks, paid_week)
    out: dict[str, list] = {name: [] for name in CONTRACT}

    def add(name, frame):
        out[name].append(frame)

    def split(name, column, labels, targets, total, extra=None):
        sh = S.shares(targets)
        for i, label in enumerate(labels):
            add(name, S.frame({**(extra or {}), column: label}, {"n": S.base * total * sh[:, :, i]}))

    split("segments", "segment", ["Fast completers", "Steady", "Long waiters", "Stalled after profile", "Replacement loops"],
          [38, 31, 14, 11, 6], 9640)

    visit_types = ["Initial", "Follow-up", "Rx renewal", "Lab review"]
    visit_shares = [[58, 32, 7, 3], [81, 13, 4, 2], [88, 8, 3, 1], [70, 22, 6, 2]]
    for vt, targets in zip(visit_types, visit_shares):
        split("visits", "bucket", ["0 visits", "1 visit", "2 visits", "3+ visits"], targets, 1330, {"visit_type": vt})

    hormones = {"estradiol": [[88, 80, 68, 50], [34, 33, 31, 28], [55, 52, 48, 40]],
                "shbg": [[52, 54, 58, 64], [146, 142, 138, 130], [72, 72, 70, 70]]}
    for name, table in hormones.items():
        for bc, medians in zip(["No birth control", "Estrogen + progestin", "Progestin-only"], table):
            for a, median in enumerate(medians):
                add(name, S.histogram(name, f"{bc}", {"birth_control": bc}, median, 2000,
                                      width=4.0, age=a))

    for step, days in [("Complete profile", 1.4), ("View results", 2.6), ("Complete med bio", 3.8),
                       ("Return DNA", 6.2), ("Return blood", 7.9), ("Book virtual care", 9.4)]:
        add("step_days", S.histogram("step_days", step, {"step": step}, days, 7000))

    days = [0, 7, 14, 21, 28, 42, 56]
    series = {"Profile": [41, 76, 83, 85, 85, 85, 85], "Med bio": [12, 44, 65, 73, 76, 78, 79],
              "DNA returned": [3, 28, 55, 68, 72, 74, 75], "Blood returned": [2, 24, 52, 66, 71, 73, 74],
              "Care booked": [0, 3, 8, 13, 16, 18, 19]}
    for label, values in series.items():
        for day, pct in zip(days, values):
            paid = S.base * 9640
            add("cumulative", S.frame({"series": label, "day": day},
                                      {"done": paid * (S.rate(pct / 100) if pct else 0 * paid), "paid": paid}))

    for label, ratio in [("Reported active side effect", 1.8), ("Age 30–34 vs. under 24", 1.3),
                         ("Gift purchase", 0.6), ("Replacement kit issued", 0.5)]:
        exposed, unexposed = S.base * 40000, S.base * 120000
        add("predictors", S.frame({"predictor": label}, {
            "events_with": exposed * 0.05 * ratio * (1 + 0.6 * S.factor()), "days_with": exposed,
            "events_without": unexposed * 0.05, "days_without": unexposed}))

    for label, pct in [("On time", 88), ("Long delay", 71), ("Replacement", 74), ("Both", 58)]:
        total = S.base * 1500
        add("viewed_by_exp", S.frame({"experience": label}, {"yes": total * S.rate(pct / 100), "total": total}))

    split("samples_per_kit", "samples", ["0 samples", "1 sample", "2 samples"], [9.4, 12.1, 78.5], 7720)

    stages = ["Paid to profile", "To approval", "To shipped", "To delivered", "To return", "To results"]
    for journey, values in [("Fast", [.6, .4, .8, 2.1, 3.0, 2.5]), ("Long waiters", [3.2, 1.9, 1.4, 2.9, 9.8, 6.1]),
                            ("Replacement", [1.9, 1.1, 1.2, 2.6, 8.4, 7.3])]:
        for stage, median in zip(stages, values):
            add("path_days", S.histogram("path_days", f"{journey}|{stage}", {"journey": journey, "stage": stage},
                                         median, 1500))

    total = S.base * 9640
    by_age = np.array([80.1, 79.0, 77.2, 73.5]) / 100
    p = by_age[None, :] + S.factor(by_age=False) * np.minimum(by_age, 1 - by_age)[None, :]
    add("completion_age", S.frame({"all": "all"}, {"yes": total * p, "total": total}))

    for label, pct, size in [("Self-purchase", 82.4, 8600), ("Gift", 71.9, 1040)]:
        total = S.base * size
        add("purchase", S.frame({"purchase": label}, {"yes": total * S.rate(pct / 100), "total": total}))

    def two_by_two(name, column, label, odds_ratio, size):
        """Counts whose unadjusted odds ratio is `odds_ratio` for the default selection."""
        group = S.base * size / 2
        base_p = 0.40
        odds = odds_ratio * base_p / (1 - base_p)
        p_with = odds / (1 + odds)
        with_rate, without_rate = S.rate(p_with, strength=0.6), np.full(S.base.shape, base_p)
        add(name, S.frame({column: label}, {"yes_with": group * with_rate, "no_with": group * (1 - with_rate),
                                            "yes_without": group * without_rate,
                                            "no_without": group * (1 - without_rate)}))

    for label, value in [("Profile within 3 days", 2.6), ("Med history at intake", 2.1),
                         ("PoR approval within 2 days", 1.7), ("Admin approval within 2 days", 1.4)]:
        two_by_two("signals", "signal", label, value, 9640)
    for label, value in [("Rx issued", 2.4), ("Same provider (NPI)", 1.9), ("Prior score 4+", 1.6),
                         ("Age 30–34 vs. <24", 1.3)]:
        two_by_two("repeat_pred", "predictor", label, value, 1330)

    for st, completion, median_days, gift, size in [("CA", 74.2, 7.1, 12.4, 1420), ("TX", 71.8, 6.8, 9.9, 1010),
                                                    ("NY", 78.9, 5.4, 14.1, 930), ("FL", 72.5, 6.6, 11.2, 860),
                                                    ("NC", 77.1, 5.9, 10.3, 540), ("WA", 76.4, 6.9, 13.0, 510)]:
        total = S.base * size
        add("state", S.frame({"state": st}, {"completed": total * S.rate(completion / 100),
                                             "gift": total * S.rate(gift / 100), "total": total}))
        add("state_days", S.histogram("state_days", st, {"state": st}, median_days, size))

    for status, pct in [("Patient no-show", 2.7), ("Cancelled", 1.9), ("Rescheduled, unresolved", 1.4),
                        ("Provider no-show", 0.6)]:
        viewers = S.base * 5320
        add("not_completed", S.frame({"status": status}, {"n": viewers * S.rate(pct / 100), "viewers": viewers}))

    for vt, recorded, expected, score, size in [("Initial consult", 86.2, 0.0, 4.6, 1330), ("Follow-up", 61.5, 22.0, 4.4, 410),
                                                ("Rx renewal", 8.4, 88.0, 4.2, 250), ("Lab review", 70.5, 10.0, 4.5, 190)]:
        total = S.base * size
        rec = S.rate(recorded / 100, strength=0.5)
        exp = np.full(S.base.shape, expected / 100)
        if expected == 0:                      # nothing is expected to be blank: the rest is unclear
            unclear = 1 - rec
        else:
            unclear = 1 - rec - exp
        add("satisfaction", S.frame({"visit_type": vt}, {
            "recorded": total * rec, "expected_blank": total * exp, "unclear_blank": total * unclear,
            "score_sum": total * rec * (score + 0.15 * S.factor()), "total": total}))
    scores = S.base * 1550
    add("satisfaction_all", S.frame({"all": "all"}, {"score_sum": scores * (4.5 + 0.5 * S.factor()), "scores": scores}))

    split("dna_quality", "result", ["Valid", "Low yield", "Failed"], [91.9, 6.1, 2.0], 7010)
    split("cyp2c19", "status", ["Poor", "Intermediate", "Normal", "Rapid", "Ultrarapid"], [2.6, 24.8, 41.3, 28.1, 3.2], 6620)

    for marker, median, out_pct, width in [("Estradiol", 62, 31.4, 5.0), ("SHBG", 78, 8.1, 6.0),
                                           ("FSH", 31, 22.1, 2.5), ("LH", 9.4, 14.3, 0.8)]:
        add("biomarker_values", S.histogram("biomarker_values", marker, {"biomarker": marker}, median, 6150, width=width))
        total = S.base * 6150
        add("biomarker_range", S.frame({"biomarker": marker}, {"out": total * S.rate(out_pct / 100), "total": total}))

    for gene, pct in [("MTHFR", 38.2), ("COMT", 49.5), ("F5", 5.1), ("CYP2D6", 18.7), ("VDR", 41.3)]:
        total = S.base * 6620
        add("variants", S.frame({"gene": gene}, {"carriers": total * S.rate(pct / 100), "total": total}))

    total = S.base * 7720
    add("kpi_rates", S.frame({"metric": "replacement_kit"}, {"yes": total * S.rate(0.078), "total": total}))
    add("kpi_days", S.histogram("kpi_days", "paid_to_viewed", {"metric": "paid_to_viewed"}, 21.0, 5320, width=1.0))
    add("kpi_days", S.histogram("kpi_days", "delivery_to_return", {"metric": "delivery_to_return"}, 6.2, 6560))

    return {name: pd.concat(parts, ignore_index=True) for name, parts in out.items()}


def cube(frame: pd.DataFrame, name: str, weeks: list[str]) -> dict:
    """Pack a long DataFrame into a compact array indexed by [week][age][category][measure]."""
    _, category_columns, measures = CONTRACT[name]
    missing = set(["week", "age", *category_columns, *measures]) - set(frame.columns)
    if missing:
        raise ValueError(f"{name}: columns missing: {', '.join(sorted(missing))}")
    keys = frame[category_columns].drop_duplicates()
    cats = [list(row) for row in keys.itertuples(index=False, name=None)]
    cat_index = {tuple(c): i for i, c in enumerate(cats)}
    week_index = {w: i for i, w in enumerate(weeks)}
    age_index = {a: i for i, a in enumerate(AGES)}
    unknown = set(frame["week"]) - set(week_index) | set(frame["age"]) - set(age_index)
    if unknown:
        raise ValueError(f"{name}: unknown week or age values, e.g. {sorted(map(str, unknown))[:3]}")
    values = np.zeros((len(weeks), len(AGES), len(cats), len(measures)))
    w = frame["week"].map(week_index).to_numpy()
    a = frame["age"].map(age_index).to_numpy()
    c = np.array([cat_index[t] for t in frame[category_columns].itertuples(index=False, name=None)])
    np.add.at(values, (w, a, c), frame[measures].to_numpy(float))
    return {"cats": [[v.item() if hasattr(v, "item") else v for v in row] for row in cats],
            "measures": measures, "width": BIN_WIDTH.get(name, {}),
            "v": [round(float(x), 5) for x in values.reshape(-1)]}


def build_cubes(weeks, paid_week) -> dict:
    """weeks: week start dates (YYYY-MM-DD strings); paid_week: paid customers per week (sets weekly volume)."""
    weeks = [str(w) for w in weeks]
    frames = sample_frames(weeks, paid_week)
    return {name: cube(frames[name], name, weeks) for name in CONTRACT}
