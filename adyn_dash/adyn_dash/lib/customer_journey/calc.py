"""Customer milestone computations adapted from package.ipynb.

No SQL connections, plots, or file writes. Customer-level helpers are internal;
module chart methods return aggregate tables only.
"""
from __future__ import annotations

import pandas as pd

MILESTONES = {
    "has_paid_order": "Customers with a paid order",
    "profile_complete": "Completed profile",
    "por_order_approved": "PoR order approval",
    "admin_order_approved": "Admin order approval",
    "test_shipped": "Test shipped",
    "test_delivered": "At least one test delivered",
    "medbio_complete": "Completed medical biography",
    "dna_returned": "DNA returned",
    "valid_dna_sample": "At least one valid DNA sample",
    "blood_returned": "Blood returned",
    "valid_blood_sample": "At least one valid blood sample",
    "results_generated": "Results generated",
    "admin_results_approved": "Admin result approval",
    "por_results_approved": "PoR result approval",
    "results_viewed": "Results viewed by customer",
    "virtual_care_booked": "At least one virtual care booking (email-date proxy)",
    "virtual_care_completed": "At least one virtual care visit (appointment-date proxy)",
    "has_rx": "At least one Rx record",
    "multiple_virtual_care_visits": "More than one virtual care visit (appointment-date proxy)",
}
NORTH_STAR_COLUMNS = ("medbio_complete", "valid_dna_sample", "valid_blood_sample")


def boolean(values):
    """Normalize bools, 0/1 and their string forms; preserve nulls; reject others."""
    s = values.astype("string").str.strip().str.lower().replace("", pd.NA)
    mapping = {"true": True, "false": False, "1": True, "0": False,
               "1.0": True, "0.0": False}
    if (s.notna() & ~s.isin(mapping)).any():
        raise ValueError(f"Unexpected Boolean values in {values.name}; confirm encoding")
    return s.map(mapping).astype("boolean")


def _unique(data, key, label):
    if data[key].isna().any() or data[key].duplicated().any():
        raise ValueError(f"{label}.{key} must be unique and nonmissing")


def _any(values):
    if values.fillna(False).any():
        return True
    return pd.NA if values.isna().any() else False


def prepare_customer_flags(data, conditions):
    """Any True wins; otherwise unknown wins over False, as in the notebook."""
    d = data.loc[data.customer_id.notna()].copy()
    out = d[["customer_id"]].copy()
    for column, condition in conditions.items():
        out[column] = condition(d).astype("boolean")
    if out.empty:
        return pd.DataFrame({"customer_id": d.customer_id.iloc[:0],
                             **{c: pd.Series(dtype="boolean") for c in conditions}})
    out = out.groupby("customer_id", as_index=False).agg({c: _any for c in conditions})
    for c in conditions:
        out[c] = out[c].astype("boolean")
    return out


def build_customer_flags(customers, profile_completions, orders, shipments, samples,
                         medical_bio_sub, result_values, appointments, rx_orders):
    """One row per master customer, following the notebook's verified join path.

    No source record stays unknown, except has_paid_order: absent means False,
    matching the notebook. Unlinked source records are excluded and audited.
    Presence means non-null, including empty strings/containers, as in notebook.
    Medical completion and appointment rules remain unconfirmed source proxies.
    """
    _unique(customers, "id", "customers")
    _unique(orders, "id", "orders")
    _unique(shipments, "id", "shipments")
    _unique(samples, "id", "samples")
    out = customers[["id"]].rename(columns={"id": "customer_id"}).copy()
    order_links = orders[["id", "customer_id"]].rename(columns={"id": "order_id"})
    shipping = shipments.merge(order_links, on="order_id", how="left", validate="many_to_one")
    sample_links = samples.merge(
        shipping[["id", "customer_id"]].rename(columns={"id": "shipment_id"}),
        on="shipment_id", how="left", validate="many_to_one")
    results = result_values.merge(
        sample_links[["id", "customer_id"]].rename(columns={"id": "dna_sample_id"}),
        on="dna_sample_id", how="left", validate="many_to_one")

    tables = [
        prepare_customer_flags(profile_completions, {
            "profile_complete": lambda d: boolean(d["complete"])}),
        prepare_customer_flags(orders, {
            "has_paid_order": lambda d: d.date_order_paid.notna(),
            "por_order_approved": lambda d: boolean(d.por_approved),
            "admin_order_approved": lambda d: boolean(d.adyn_approved)}),
        prepare_customer_flags(shipping, {
            "test_shipped": lambda d: d.date_shipped.notna(),
            "test_delivered": lambda d: d.delivered_to_customer_date.notna()}),
        prepare_customer_flags(medical_bio_sub, {
            # Keep notebook's unconfirmed exact text comparison, including nulls.
            "medbio_complete": lambda d: d.completion.astype("string").eq("100")}),
        prepare_customer_flags(sample_links, {
            "dna_returned": lambda d: d.kind.astype("string").eq("KIT-SLV") & d.received_by_lab_date.notna(),
            "valid_dna_sample": lambda d: d.kind.astype("string").eq("KIT-SLV") & d.status.astype("string").eq("valid"),
            "blood_returned": lambda d: d.kind.astype("string").eq("KIT-BLD") & d.received_by_lab_date.notna(),
            "valid_blood_sample": lambda d: d.kind.astype("string").eq("KIT-BLD") & d.status.astype("string").eq("valid")}),
        prepare_customer_flags(results, {
            "results_generated": lambda d: d["values"].notna(),
            "admin_results_approved": lambda d: boolean(d.adyn_approved),
            "por_results_approved": lambda d: boolean(d.por_approved),
            "results_viewed": lambda d: d.customer_viewed_date.notna()}),
    ]
    visits = appointments.loc[appointments.customer_id.notna()]
    if visits.id.isna().any():
        raise ValueError("Appointment IDs must be nonmissing for linked customers")
    vc = visits[["customer_id"]].drop_duplicates().copy()
    for flag, column, threshold in (
        ("virtual_care_booked", "emailed_date", 1),
        ("virtual_care_completed", "appointment_date", 1),
        ("multiple_virtual_care_visits", "appointment_date", 2),
    ):
        counts = visits.loc[visits[column].notna()].groupby("customer_id").id.nunique()
        vc[flag] = vc.customer_id.map(counts).fillna(0).ge(threshold).astype("boolean")
    tables.append(vc)
    rx = rx_orders.loc[rx_orders.customer_id.notna()]
    if rx.id.isna().any():
        raise ValueError("Rx IDs must be nonmissing for linked customers")
    tables.append(rx[["customer_id"]].drop_duplicates().assign(has_rx=True))
    for table in tables:
        out = out.merge(table, on="customer_id", how="left", validate="one_to_one")
    for column in MILESTONES:
        out[column] = out[column].astype("boolean")
    out["has_paid_order"] = out.has_paid_order.fillna(False)

    audit_rows = []
    for label, table in (
        ("profile_completions", profile_completions), ("orders", orders),
        ("shipments", shipping), ("samples", sample_links),
        ("medical_bio_sub", medical_bio_sub), ("result_values", results),
        ("appointments", appointments), ("rx_orders", rx_orders),
    ):
        linked = table.customer_id
        audit_rows.append(dict(source=label, n_records=len(table),
            n_missing_customer_id=int(linked.isna().sum()),
            n_customer_not_in_master=int((linked.notna() & ~linked.isin(out.customer_id)).sum())))
    out.attrs["link_checks"] = pd.DataFrame(audit_rows)
    return out


def customer_progress_summary(customers):
    """Independent milestone counts; denominator is ALL master customers."""
    n = len(customers)
    return pd.DataFrame([
        dict(milestone=label, n_customers=int(customers[c].eq(True).sum()),
             percent_all_customers=100 * customers[c].eq(True).sum() / n if n else float("nan"),
             n_unknown=int(customers[c].isna().sum()), denominator=n)
        for c, label in MILESTONES.items()
    ])


def north_star_summary(customers):
    """Requirement counts plus the intersection, not a sequential funnel."""
    flags = customers[list(NORTH_STAR_COLUMNS)].astype("boolean")
    known = flags.fillna(False)
    north_star = known.all(axis=1)
    unknown = ~flags.eq(False).fillna(False).any(axis=1) & flags.isna().any(axis=1)
    n = len(customers)
    rows = []
    for c in NORTH_STAR_COLUMNS:
        rows.append((MILESTONES[c], int(known[c].sum()), int(flags[c].isna().sum())))
    rows.append(("North Star: all three", int(north_star.sum()), int(unknown.sum())))
    return pd.DataFrame([
        dict(milestone=label, n_customers=count, n_unknown=missing, denominator=n,
             percent_all_customers=100 * count / n if n else float("nan"))
        for label, count, missing in rows
    ])


def demo_sources():
    """Synthetic fixtures exercise duplicate events, pending flags and links."""
    return {
        "customers": pd.DataFrame({"id": [1, 2, 3, 4]}),
        "profile_completions": pd.DataFrame({"customer_id": [1, 2, 2], "complete": [True, False, True]}),
        "orders": pd.DataFrame({"id": [10, 20], "customer_id": [1, 2],
            "date_order_paid": ["2024-01-01", None], "por_approved": [True, False], "adyn_approved": [True, None]}),
        "shipments": pd.DataFrame({"id": [100, 200], "order_id": [10, 20],
            "date_shipped": ["2024-01-02", "2024-01-02"],
            "delivered_to_customer_date": ["2024-01-03", None]}),
        "samples": pd.DataFrame({"id": [1000, 1001, 2000], "shipment_id": [100, 100, 200],
            "kind": ["KIT-SLV", "KIT-BLD", "KIT-SLV"], "status": ["valid", "valid", "invalid"],
            "received_by_lab_date": ["2024-01-06", "2024-01-06", None]}),
        "medical_bio_sub": pd.DataFrame({"customer_id": [1, 2], "completion": ["100", None]}),
        "result_values": pd.DataFrame({"id": [1, 2], "dna_sample_id": [1000, None],
            "values": ["recorded", None], "adyn_approved": [True, False], "por_approved": [True, None],
            "customer_viewed_date": ["2024-01-10", None]}),
        "appointments": pd.DataFrame({"id": [1, 2, 3], "customer_id": [1, 1, 2],
            "emailed_date": ["2024-01-10", "2024-01-11", None],
            "appointment_date": ["2024-01-12", "2024-01-13", None]}),
        "rx_orders": pd.DataFrame({"id": [1], "customer_id": [1]}),
    }
