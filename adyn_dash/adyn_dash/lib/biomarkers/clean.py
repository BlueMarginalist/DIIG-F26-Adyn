"""Cleaning and reshaping. Every function takes DataFrames and returns a new one."""
import numpy as np
import pandas as pd

# Product names and method types, inferred from the sku codes. Confirm with the team.
from ...metrics import PRODUCTS, ESTROGEN_TYPES

# Hormone formulation of each method type (shihyun/hormones-age-bc): estrogen + progestin vs progestin only
FORMULATIONS = {
    "combined pill": "estrogen + progestin",
    "patch": "estrogen + progestin",
    "ring": "estrogen + progestin",
    "progestin-only pill": "progestin only",
    "injection": "progestin only",
}
OFF_BC = "off birth control"
BC_STATUSES = [OFF_BC, "estrogen + progestin", "progestin only"]

# Age bands (years) for hormone-by-age summaries: [18, 25) -> "18-24", ..., 40+
AGE_BINS = [18, 25, 30, 35, 40, 120]
AGE_LABELS = ["18-24", "25-29", "30-34", "35-39", "40+"]

def clean_answers(answers):
    """Normalize apostrophes and treat '***' / empty strings as missing."""
    df = answers.replace({"’": "'"}, regex=True)
    return df.replace({"***": np.nan, "": np.nan})

def clean_hormones(raw):
    """Drop placeholder values (negative or infinite) and flag out-of-range results."""
    df = raw[(raw["value"] >= 0) & np.isfinite(raw["value"])].copy()
    df["below_range"] = df["value"] < df["ref_low"]
    df["above_range"] = df["value"] > df["ref_high"]
    return df


def hormone_wide(hormones):
    """One row per patient, one column per hormone (repeat tests averaged)."""
    return hormones.groupby(["customer_id", "hormone"])["value"].mean().unstack()


def label_products(rx):
    """Add product name, method type and an estrogen flag to rx orders."""
    df = rx.copy()
    df["product"] = df["sku"].map(lambda s: PRODUCTS.get(s, (s, "unknown"))[0])
    df["method_type"] = df["sku"].map(lambda s: PRODUCTS.get(s, (s, "unknown"))[1])
    df["has_estrogen"] = df["method_type"].isin(ESTROGEN_TYPES)
    df["formulation"] = df["method_type"].map(FORMULATIONS)
    return df


def rx_per_patient(rx):
    """One row per patient who ordered: products tried, first/last product and type."""
    df = label_products(rx).sort_values(["customer_id", "date_order_placed"])
    g = df.groupby("customer_id")
    out = pd.DataFrame({
        "n_rx_tried": g["sku"].nunique(),
        "n_types_tried": g["method_type"].nunique(),
        "first_product": g["product"].first(),
        "first_type": g["method_type"].first(),
        "last_product": g["product"].last(),
        "last_type": g["method_type"].last(),
        "first_order": g["date_order_placed"].min(),
        "ever_estrogen": g["has_estrogen"].any(),
    })
    out["switched"] = out["n_rx_tried"] > 1
    return out


def genetics_flags(genetics):
    """Index by patient and add a clotting-variant carrier flag."""
    df = genetics.set_index("customer_id").copy()
    df["clot_carrier"] = (df["f5_leiden"] > 0) | (df["f2_prothrombin"] > 0)
    return df


def patient_table(hormones_wide, rx_patients, genetics=None):
    """One row per patient with hormone results, joined to prescriptions and genetics."""
    df = hormones_wide.join(rx_patients, how="left")
    df["n_rx_tried"] = df["n_rx_tried"].fillna(0).astype(int)
    df["any_rx"] = df["n_rx_tried"] > 0
    df["switched"] = df["switched"].fillna(False).astype(bool)
    if genetics is not None:
        df = df.join(genetics, how="left")
    return df


def thirds(series, labels=("low", "middle", "high")):
    """Split a numeric column into thirds (tertiles)."""
    return pd.qcut(series, 3, labels=list(labels))


def split_multiselect(answers, field):
    """One yes/no column per option for a multi-select answer stored like "['A', 'B']"."""
    import ast

    def parse(v):
        if not isinstance(v, str):
            return []
        try:
            out = ast.literal_eval(v)
        except (ValueError, SyntaxError):
            return [v]
        return list(out) if isinstance(out, (list, tuple)) else [str(out)]

    lists = answers[field].map(parse)
    answered = lists.map(len) > 0
    dummies = lists[answered].explode().str.replace("’", "'").pipe(pd.get_dummies).groupby(level=0).max()
    return dummies.astype(bool)


def age_bands(age, bins=AGE_BINS, labels=AGE_LABELS):
    """Age in years -> ordered age band (e.g. '25-29')."""
    return pd.cut(age, bins=bins, labels=labels, right=False)


def hormone_age_bc(hormones, rx_orders, dob, window_days=120):
    """One row per patient, hormone and birth control status at the time of the test.

    For each blood sample, the patient counts as ON birth control if their latest
    Adyn prescription order before the test date was placed within `window_days`
    (default 120, about a 3-month supply plus a margin; confirm with the team),
    and the formulation is that order's (estrogen + progestin, or progestin only).
    Otherwise the sample counts as OFF. Repeat samples with the same status are
    averaged, so a patient tested both on and off appears once in each group.

    Only Adyn prescriptions are visible here, so a patient on a method from an
    outside provider is counted as off.
    """
    h = hormones.copy()
    h["test_date"] = pd.to_datetime(h["created_date"]).dt.tz_localize(None).dt.normalize()
    # A sample's test date is its earliest result date
    h["test_date"] = h.groupby(["customer_id", "sample_id"])["test_date"].transform("min")

    samples = h[["customer_id", "sample_id", "test_date"]].drop_duplicates().sort_values("test_date")
    rx = label_products(rx_orders)
    rx = rx[rx["formulation"].notna()].assign(
        order_date=pd.to_datetime(rx["date_order_placed"]).dt.tz_localize(None).dt.normalize())
    rx = rx[["customer_id", "order_date", "formulation"]].sort_values("order_date")
    s = pd.merge_asof(samples, rx, left_on="test_date", right_on="order_date",
                      by="customer_id", direction="backward", allow_exact_matches=False)
    on = s["order_date"].notna() & ((s["test_date"] - s["order_date"]).dt.days <= window_days)
    s["bc_status"] = s["formulation"].where(on, OFF_BC)

    births = dob.set_index("customer_id")["date_of_birth"]
    s["age"] = (s["test_date"] - pd.to_datetime(s["customer_id"].map(births))).dt.days / 365.25

    d = h.merge(s[["customer_id", "sample_id", "bc_status", "age"]], on=["customer_id", "sample_id"])
    d = d.dropna(subset=["age"])
    out = d.groupby(["customer_id", "hormone", "bc_status"], as_index=False).agg(
        value=("value", "mean"), age=("age", "mean"), n_samples=("sample_id", "nunique"))
    out["bc_status"] = pd.Categorical(out["bc_status"], categories=BC_STATUSES, ordered=True)
    out["age_band"] = age_bands(out["age"])
    return out


# ---- Age-specific reference ranges (Hormone ranges tab of the question-prioritization sheet) -------------
# (age_low, age_high, reference_low, reference_high), ages inclusive. The sheet's AMH "2021-07-17" is Excel
# mangling "17-21". E2, FSH and LH have bc_affected = TRUE: birth control changes them, so no range is shown.
AGE_REFERENCE_RANGES = {
    "AMH": [(17, 21, 1.05, 12.86), (18, 25, 1.02, 14.63), (25, 30, 0.69, 13.39), (31, 35, 0.36, 10.07),
            (36, 40, 0.18, 5.68), (41, 45, 0.01, 2.99)],
    "SHBG": [(0, 46, 18.2, 135.5), (47, 150, 16.8, 125.2)],
    "DHEA-S": [(18, 21, 51.0, 321.0), (21, 30, 18.0, 391.0), (31, 40, 23.0, 266.0), (41, 50, 19.0, 231.0),
               (51, 60, 8.0, 188.0), (61, 70, 12.0, 133.0), (71, 150, 7.0, 177.0)],
}
BC_AFFECTED = ("E2", "FSH", "LH")
HORMONE_UNITS = {"AMH": "ng/mL", "SHBG": "nmol/L", "DHEA-S": "ug/dL", "E2": "pg/mL", "FSH": "mIU/mL",
                 "LH": "mIU/mL"}
# Age used to pick each dashboard age band's reference range (the band's middle; 42 for 40+)
AGE_BAND_MIDPOINTS = {"18-24": 21, "25-29": 27, "30-34": 32, "35-39": 37, "40+": 42}
ON_BC, OFF_BC_LABEL = "on hormonal birth control", "off birth control"
BMI_BINS = [0, 18.5, 25, 30, 200]
BMI_LABELS = ["under 18.5", "18.5 to 24.9", "25 to 29.9", "30 or more"]


def reference_range(hormone, age):
    """(low, high) lab reference range for a hormone at an age, or (nan, nan). Where two of the sheet's
    age ranges overlap at their edge, the later (older) range is used."""
    hit = (np.nan, np.nan)
    for lo_age, hi_age, lo, hi in AGE_REFERENCE_RANGES.get(hormone, []):
        if lo_age <= age <= hi_age:
            hit = (lo, hi)
    return hit


def bmi_groups(bmi):
    return pd.cut(bmi, bins=BMI_BINS, labels=BMI_LABELS, right=False)
