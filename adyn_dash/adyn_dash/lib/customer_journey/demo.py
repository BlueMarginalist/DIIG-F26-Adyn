"""Synthetic demo tables for the customer journey module (placeholder data, not real customers).

Shaped like the source SQL in sources/customer_journey/. Dates run from 2024 to autumn 2025 so the
dashboard's fixed periods have something to show. calc.demo_sources() stays as the small edge-case fixture.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def synthetic_sources(n: int = 900, seed: int = 11) -> dict:
    rng = np.random.default_rng(seed)
    ids = np.arange(1, n + 1)
    start = pd.Timestamp("2024-01-01")
    paid_day = rng.integers(0, 600, n)
    paid = rng.random(n) < 0.85

    def later(base, days_lo, days_hi, keep):
        out = [base[i] + pd.Timedelta(days=int(rng.integers(days_lo, days_hi))) if keep[i] else None
               for i in range(n)]
        return pd.Series(out, dtype="object")

    paid_at = pd.Series([start + pd.Timedelta(days=int(d)) for d in paid_day])
    orders = pd.DataFrame({
        "id": ids + 10_000, "customer_id": ids,
        "date_order_paid": [paid_at[i] if paid[i] else None for i in range(n)],
        "por_approved": rng.random(n) < 0.93, "adyn_approved": rng.random(n) < 0.92,
    })
    shipped = paid & (rng.random(n) < 0.9)
    ship_at = later(paid_at, 2, 12, shipped)
    delivered = shipped & (rng.random(n) < 0.95)
    shipments = pd.DataFrame({
        "id": ids + 20_000, "order_id": ids + 10_000,
        "date_shipped": ship_at,
        "delivered_to_customer_date": [ship_at[i] + pd.Timedelta(days=3) if delivered[i] else None for i in range(n)],
    })
    sample_rows = []
    for i in range(n):
        if not delivered[i]:
            continue
        for k, kind in enumerate(("KIT-SLV", "KIT-BLD")):
            returned = rng.random() < 0.85
            sample_rows.append(dict(
                id=(i + 1) * 10 + k, shipment_id=int(ids[i] + 20_000), kind=kind,
                status=("valid" if rng.random() < 0.88 else "invalid") if returned else None,
                received_by_lab_date=ship_at[i] + pd.Timedelta(days=int(rng.integers(8, 40))) if returned else None))
    samples = pd.DataFrame(sample_rows)
    dna = samples[samples.kind.eq("KIT-SLV") & samples.received_by_lab_date.notna()]
    viewed = rng.random(len(dna)) < 0.8
    result_values = pd.DataFrame({
        "id": np.arange(1, len(dna) + 1), "dna_sample_id": dna.id.to_numpy(),
        "values": "recorded", "adyn_approved": rng.random(len(dna)) < 0.95,
        "por_approved": rng.random(len(dna)) < 0.93,
        "customer_viewed_date": [d + pd.Timedelta(days=int(rng.integers(10, 30))) if v else None
                                 for d, v in zip(dna.received_by_lab_date, viewed)],
    })
    appt_rows, a = [], 0
    for i in np.flatnonzero(paid & (rng.random(n) < 0.35)):
        for _ in range(int(rng.integers(1, 4))):
            a += 1
            booked = paid_at[i] + pd.Timedelta(days=int(rng.integers(40, 200)))
            appt_rows.append(dict(id=a, customer_id=int(ids[i]), emailed_date=booked,
                                  appointment_date=booked + pd.Timedelta(days=7) if rng.random() < 0.8 else None))
    rx_ids = ids[rng.random(n) < 0.2]
    return {
        "customers": pd.DataFrame({"id": ids}),
        "profile_completions": pd.DataFrame({"customer_id": ids, "complete": rng.random(n) < 0.85}),
        "orders": orders, "shipments": shipments, "samples": samples,
        "medical_bio_sub": pd.DataFrame({"customer_id": ids, "completion": np.where(rng.random(n) < 0.8, "100", None)}),
        "result_values": result_values,
        "appointments": pd.DataFrame(appt_rows),
        "rx_orders": pd.DataFrame({"id": np.arange(1, len(rx_ids) + 1), "customer_id": rx_ids}),
    }
