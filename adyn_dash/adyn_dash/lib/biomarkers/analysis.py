"""Summaries and tests. Every function takes DataFrames and returns a DataFrame."""
import numpy as np
import pandas as pd
from scipy import stats
from ...metrics import METHOD_MIN_N, VALID_SAMPLE_STATUS, DNA_SAMPLE_KIND, BLOOD_SAMPLE_KIND

from .clean import thirds

def hormone_summary(hormones):
    """Per hormone: results, patients, median and share outside the reference range."""
    g = hormones.groupby("hormone")
    return pd.DataFrame({
        "n_values": g.size(),
        "n_patients": g["customer_id"].nunique(),
        "median": g["value"].median(),
        "share_below": g["below_range"].mean(),
        "share_above": g["above_range"].mean(),
    })

def placeholder_counts(hormones_raw):
    """Per hormone: how many values are negative or infinite."""
    v = hormones_raw["value"]
    return hormones_raw.assign(negative=v < 0, infinite=v == float("inf")) \
        .groupby("hormone")[["negative", "infinite"]].sum()

def spike_summary(hormones):
    """Most repeated value per hormone, how often it appears and when."""
    counts = hormones.groupby(["hormone", "value"]).agg(
        n=("value", "size"), first_seen=("created_date", "min"), last_seen=("created_date", "max"))
    top = counts.sort_values("n", ascending=False).groupby(level="hormone").head(1)
    top = top.reset_index().set_index("hormone").sort_index()
    top["share_of_rows"] = top["n"] / hormones.groupby("hormone").size()
    return top

def spike_samples(hormones):
    """Per sample: how many of its hormones equal that hormone's spike value."""
    spikes = spike_summary(hormones)["value"]
    hit = hormones[hormones["value"] == hormones["hormone"].map(spikes)]
    return hit.groupby(["customer_id", "sample_id"]).agg(
        n_spiked_hormones=("hormone", "size"), created=("created_date", "min")).reset_index()

def rate_by_group(patients, group, outcome="any_rx"):
    """Patients, count and share with `outcome` for each value of `group`.
        `group` can be a column name or a Series aligned to patients (e.g. thirds()).
        """
    key = patients[group] if isinstance(group, str) else group
    g = patients[outcome].astype(float).groupby(key, observed=True)
    return pd.DataFrame({"patients": g.size(), "n_yes": g.sum().astype(int), "share": g.mean()})

def rate_by_thirds(patients, columns, outcome="any_rx"):
    """rate_by_group for each column split into thirds. Long table: column, third, ..."""
    rows = []
    for col in columns:
        t = rate_by_group(patients, thirds(patients[col]), outcome)
        rows.append(t.rename_axis("third").reset_index().assign(variable=col))
    return pd.concat(rows, ignore_index=True)[["variable", "third", "patients", "n_yes", "share"]]

def hormone_tests(patients, hormones, alpha=0.05):
    """Does each hormone relate to (a) any prescription, (b) number tried, (c) first product?
        Mann-Whitney, Spearman and Kruskal-Wallis, with a Bonferroni cutoff.
        """
    rows = []
    for h in hormones:
        d = patients.dropna(subset=[h])
        has, no = d.loc[d["any_rx"], h], d.loc[~d["any_rx"], h]
        rho, p_count = stats.spearmanr(has, d.loc[d["any_rx"], "n_rx_tried"])
        groups = [g[h] for _, g in d.dropna(subset=["first_product"]).groupby("first_product") if len(g) >= 3]
        rows.append({
            "hormone": h, "median_with_rx": has.median(), "median_no_rx": no.median(),
            "p_any_rx": stats.mannwhitneyu(has, no).pvalue,
            "rho_n_tried": rho, "p_n_tried": p_count,
            "p_first_product": stats.kruskal(*groups).pvalue if len(groups) > 1 else float("nan"),
        })
    res = pd.DataFrame(rows).set_index("hormone")
    cutoff = alpha / (3 * len(hormones))
    res["any_significant"] = (res[["p_any_rx", "p_n_tried", "p_first_product"]] < cutoff).any(axis=1)
    res.attrs["bonferroni_cutoff"] = cutoff
    return res

def products_summary(rx_orders):
    """Patients and orders per product, with its method type."""
    return rx_orders.groupby(["product", "method_type"]).agg(
        patients=("customer_id", "nunique"), orders=("sku", "size")
    ).reset_index().sort_values("patients", ascending=False)

def switch_matrix(rx_patients, by="type"):
    """Counts of first -> last product (or method type) among patients."""
    a, b = (f"first_{by}", f"last_{by}") if by == "type" else ("first_product", "last_product")
    return pd.crosstab(rx_patients[a], rx_patients[b])

def answer_by_product(answers, rx_patients, field, product_col="first_type"):
    """Crosstab of one medical-biography answer against the product patients chose."""
    d = answers[[field]].join(rx_patients[[product_col]], how="inner")
    return pd.crosstab(d[field], d[product_col])

"""Per patient: valid DNA sample, valid blood sample, completed medical bio, has a report."""
def north_star(samples, medbio, reports, valid_status=VALID_SAMPLE_STATUS, complete_value=None):
    """Per patient: valid DNA sample, valid blood sample, completed medical bio, has a report.

    Sample status 'valid' means usable. On staging `completion` is always empty,
    so by default any medical biography submission counts as complete; pass
    complete_value (e.g. 100) once the team confirms how completion is stored.
    """
    valid = samples[samples["status"] == valid_status]
    report_samples = set(reports["dna_sample_id"].dropna()) | set(reports["hormone_sample_id"].dropna())
    customers = pd.Index(samples["customer_id"].unique()).union(medbio["customer_id"].unique())
    out = pd.DataFrame(index=customers.rename("customer_id"))
    out["valid_dna"] = out.index.isin(valid.loc[valid["kind"] == DNA_SAMPLE_KIND, "customer_id"])
    out["valid_blood"] = out.index.isin(valid.loc[valid["kind"] == BLOOD_SAMPLE_KIND, "customer_id"])
    done = medbio if complete_value is None else medbio[medbio["completion"] == complete_value]
    # Reports from the newer pipeline (Nov 2023 on) don't link medbio_1_id but
    # carry the questionnaire answers, so a report with answers also counts
    answered = reports[reports["has_answers"].fillna(False).astype(bool)]
    answered_samples = set(answered["dna_sample_id"].dropna()) | set(answered["hormone_sample_id"].dropna())
    via_report = samples.loc[samples["sample_id"].isin(answered_samples), "customer_id"]
    out["medbio_complete"] = out.index.isin(done["customer_id"]) | out.index.isin(via_report)
    out["has_report"] = out.index.isin(samples.loc[samples["sample_id"].isin(report_samples), "customer_id"])
    out["north_star"] = out[["valid_dna", "valid_blood", "medbio_complete"]].all(axis=1)
    out["missing_report"] = out["north_star"] & ~out["has_report"]
    return out

def north_star_counts(ns):
    """Aggregate counts from north_star(), safe to share."""
    return ns[["valid_dna", "valid_blood", "medbio_complete", "north_star", "has_report", "missing_report"]].sum()

def compare_by_type(patients, variables, type_col="first_type", min_n=METHOD_MIN_N, alpha=0.05):
    """Do numeric variables (hormones, dep_zscore) differ across product types?

    One row per variable: median per type, and a Kruskal-Wallis p-value across
    types with at least `min_n` patients. Bonferroni cutoff in .attrs.
    """
    d = patients.dropna(subset=[type_col])
    keep = d[type_col].value_counts()
    d = d[d[type_col].isin(keep[keep >= min_n].index)]
    rows = []
    for v in variables:
        groups = [g[v].dropna() for _, g in d.groupby(type_col)]
        groups = [g for g in groups if len(g) >= min_n]
        row = d.groupby(type_col)[v].median().to_dict()
        row["p_value"] = stats.kruskal(*groups).pvalue if len(groups) > 1 else float("nan")
        rows.append({"variable": v, **row})
    res = pd.DataFrame(rows).set_index("variable")
    res.attrs["n_per_type"] = keep[keep >= min_n].to_dict()
    res.attrs["bonferroni_cutoff"] = alpha / len(variables)
    return res


def type_by_flag(patients, flag="clot_carrier", type_col="first_type"):
    """Crosstab of a yes/no flag against product type, with a chi-square p-value."""
    d = patients.dropna(subset=[flag, type_col])
    table = pd.crosstab(d[flag].astype(bool), d[type_col])
    table.attrs["p_value"] = stats.chi2_contingency(table).pvalue if table.shape[0] > 1 and table.shape[1] > 1 else float("nan")
    return table


def options_by_type(answers, rx_patients, field, type_col="first_type", min_n=5):
    """For each option of a multi-select question: how many picked it, the share of
    each product type among those who did, and a chi-square p-value (picked vs not)."""
    from .clean import split_multiselect

    opts = split_multiselect(answers, field).join(rx_patients[[type_col]], how="inner")
    rows = []
    for opt in opts.columns.drop(type_col):
        picked = opts[opt]
        if picked.sum() < min_n:
            continue
        table = pd.crosstab(picked, opts[type_col])
        p = stats.chi2_contingency(table).pvalue if table.shape == (2, table.shape[1]) and table.shape[1] > 1 else float("nan")
        share = opts[picked][type_col].value_counts(normalize=True)
        rows.append({"option": opt, "n_picked": int(picked.sum()), **share.add_prefix("share_").to_dict(), "p_value": p})
    if not rows:
        return pd.DataFrame()
    res = pd.DataFrame(rows).set_index("option").sort_values("p_value")
    share_cols = [c for c in res.columns if c.startswith("share_")]
    res[share_cols] = res[share_cols].fillna(0)
    return res


def age_bc_summary(table, hormones=None):
    """Hormone levels by age band and birth control status, from clean.hormone_age_bc().

    One row per hormone, age band and status: patients, median and quartiles.
    """
    d = table if hormones is None else table[table["hormone"].isin(hormones)]
    g = d.groupby(["hormone", "age_band", "bc_status"], observed=True)["value"]
    out = pd.DataFrame({
        "patients": g.size(), "median": g.median(),
        "q1": g.quantile(0.25), "q3": g.quantile(0.75),
    })
    return out.reset_index()


# ---- DNA tab -------------------------------------------------------------------------------------------
# Genetic results have no exported result date, so these summaries cover all dates.

def wilson_ci(k, n, z=1.96):
    """95% Wilson interval for a proportion (arrays in, two arrays out)."""
    import numpy as np
    k, n = np.asarray(k, float), np.asarray(n, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        p = k / n
        d = 1 + z ** 2 / n
        c = (p + z ** 2 / (2 * n)) / d
        h = z * np.sqrt(p * (1 - p) / n + z ** 2 / (4 * n ** 2)) / d
    return c - h, c + h


def share_table(flag, group, order=None):
    """Customers, count with `flag`, share and 95% CI for each value of `group` (missing values dropped)."""
    d = pd.DataFrame({"flag": flag, "group": group}).dropna()
    g = d["flag"].astype(float).groupby(d["group"], observed=True)
    out = pd.DataFrame({"customers": g.size(), "n_yes": g.sum().astype(int)})
    out["share"] = out["n_yes"] / out["customers"]
    out["lo"], out["hi"] = wilson_ci(out["n_yes"], out["customers"])
    if order is not None:
        out = out.reindex([o for o in order if o in out.index])
    out.index = out.index.astype(str)
    return out.rename_axis("group").reset_index()


ZSCORE_BINS = ((-float("inf"), -2, "below -2"), (-2, -1, "-2 to -1"), (-1, 0, "-1 to 0"),
               (0, 1, "0 to 1"), (1, 2, "1 to 2"), (2, float("inf"), "above 2"))


def zscore_bins(z):
    """Customers per one-SD band of the depression-risk z-score."""
    z = z.dropna()
    return pd.DataFrame([{"band": label, "customers": int(((z >= lo) & (z < hi)).sum())}
                         for lo, hi, label in ZSCORE_BINS])


def carrier_prevalence(genetics):
    """Share of genotyped customers with 1 or 2 risk alleles, per variant, plus either variant."""
    typed = genetics.dropna(subset=["f5_leiden", "f2_prothrombin"])
    n, rows = len(typed), []
    for name, col in (("Factor V Leiden", "f5_leiden"), ("Prothrombin (F2)", "f2_prothrombin")):
        for k, label in ((1, "1 risk allele"), (2, "2 risk alleles")):
            m = int((typed[col].astype(int) == k).sum())
            rows.append({"variant": name, "alleles": label, "customers": m, "genotyped": n,
                         "share": m / n if n else float("nan")})
    m = int(typed["clot_carrier"].sum())
    rows.append({"variant": "Either variant", "alleles": "carrier", "customers": m, "genotyped": n,
                 "share": m / n if n else float("nan")})
    return pd.DataFrame(rows)


def picked_any(answers, field, pattern):
    """True where a medical-bio answer contains an option matching `pattern` (case-insensitive).
    Missing answers stay missing, so they drop out of the denominator."""
    s = answers[field]
    return s.str.contains(pattern, case=False, regex=True).where(s.notna())


# ---- Hormones tab: Q34 baseline vs age-specific ranges, Q41 strata, Q33 range status and switching ----------

def baseline_by_age(age_bc, strata=None, min_n=3):
    """Q34 / Q41. Median and quartiles per hormone x age band x on/off birth control, with the age-specific
    reference range for each band. `strata` (indexed by customer) adds BMI-group and ancestry splits.
    Groups under `min_n` patients are dropped."""
    from .clean import (AGE_BAND_MIDPOINTS, OFF_BC, OFF_BC_LABEL, ON_BC, bmi_groups, reference_range)
    d = age_bc.dropna(subset=["age_band"]).copy()
    d["bc"] = np.where(d["bc_status"].astype(str) == OFF_BC, OFF_BC_LABEL, ON_BC)
    d["age_band"] = d["age_band"].astype(str)
    splits = [("All patients", pd.Series("All patients", index=d.index))]
    if strata is not None and len(strata):
        s = strata.reindex(d["customer_id"]).set_axis(d.index)
        if "bmi" in s:
            splits.append(("BMI", bmi_groups(s["bmi"]).astype(str).where(s["bmi"].notna())))
        if "ancestry" in s:
            splits.append(("Ancestry", s["ancestry"].astype("string").str.strip()))
    parts = []
    for split, group in splits:
        g = d.assign(split=split, group=group).dropna(subset=["group"])
        if g.empty:
            continue
        agg = g.groupby(["hormone", "split", "group", "age_band", "bc"], observed=True).agg(
            patients=("customer_id", "nunique"), median=("value", "median"),
            q1=("value", lambda v: v.quantile(0.25)), q3=("value", lambda v: v.quantile(0.75))).reset_index()
        parts.append(agg)
    if not parts:
        return pd.DataFrame(columns=["hormone", "split", "group", "age_band", "bc", "patients", "median", "q1",
                                     "q3", "ref_low", "ref_high"])
    out = pd.concat(parts, ignore_index=True)
    out = out[out["patients"] >= min_n].reset_index(drop=True)
    refs = [reference_range(h, AGE_BAND_MIDPOINTS.get(b, np.nan)) for h, b in zip(out["hormone"], out["age_band"])]
    out["ref_low"] = [r[0] for r in refs]
    out["ref_high"] = [r[1] for r in refs]
    return out


def switching_by_range(hormones, rx_patients):
    """Q33. Per hormone: share of patients with a prescription who switched (2+ different prescriptions),
    for patients with any result outside the lab reference range vs all results inside it."""
    h = hormones.dropna(subset=["ref_low", "ref_high"])
    flag = (h["below_range"] | h["above_range"]).groupby([h["customer_id"], h["hormone"]]).any()
    flag = flag.rename("out_of_range").reset_index()
    d = flag.merge(rx_patients[["switched"]], left_on="customer_id", right_index=True, how="inner")
    rows = []
    for hormone, g in d.groupby("hormone"):
        status = g["out_of_range"].map({True: "Out of range", False: "In range"})
        t = share_table(g["switched"], status.values, ("In range", "Out of range")).assign(hormone=hormone)
        rows.append(t)
    if not rows:
        return pd.DataFrame(columns=["group", "customers", "n_yes", "share", "lo", "hi", "hormone"])
    return pd.concat(rows, ignore_index=True)
