"""Customer milestones and North Star. Analyses by Morgan Kay.

Matches the AnalysisModule / Source / @chart format of prescriptions.py.
Computations live in lib/customer_journey/calc.py. Only aggregate chart tables
are returned. SQL lives in sources/customer_journey/; demo data in lib/customer_journey/demo.py.
"""
from __future__ import annotations

from functools import cached_property

from ..lib.customer_journey import calc
from ..module import AnalysisModule, chart
from ..source import Source


class CustomerJourney(AnalysisModule):
    name = "customer_journey"
    title = "Customer milestones and North Star"
    owner = "Morgan Kay"
    # Source aliases follow the notebook variables. See README for SQL tables.
    # These declarations do NOT by themselves register live source queries.
    sources = (
        Source("customer_journey", "customers", ("id",)),
        Source("customer_journey", "profile_completions", ("customer_id", "complete")),
        Source("customer_journey", "orders", ("id", "customer_id", "date_order_paid", "por_approved", "adyn_approved")),
        Source("customer_journey", "shipments", ("id", "order_id", "date_shipped", "delivered_to_customer_date")),
        Source("customer_journey", "samples", ("id", "shipment_id", "kind", "status", "received_by_lab_date")),
        Source("customer_journey", "medical_bio_sub", ("customer_id", "completion")),
        Source("customer_journey", "result_values", ("id", "dna_sample_id", "values", "adyn_approved", "por_approved", "customer_viewed_date")),
        Source("customer_journey", "appointments", ("id", "customer_id", "emailed_date", "appointment_date")),
        Source("customer_journey", "rx_orders", ("id", "customer_id")),
    )
    assumptions = (
        "All master customers are the denominator; payment is an independent milestone, not a cohort filter.",
        "Each customer counts once per milestone. Milestones overlap and are not a sequential funnel.",
        "Missing flags stay unknown except absent paid-order records, which count False as in the notebook.",
        "Test shipments are assumed to be the notebook's Shipments source, not RxShipments; scope needs confirmation.",
        "Results link only through dna_sample_id -> Samples -> Shipments -> Orders. Missing DNA links remain excluded and audited.",
        "Medical biography completion uses the notebook's unconfirmed text value '100'; no submission/report fallback is inferred.",
        "Booking uses emailed_date presence and completed visits use appointment_date presence, matching notebook proxies, not verified statuses.",
        "Non-null values indicate results generated, including empty containers/strings. No extra content checks are inferred.",
        "North Star requires all three confirmed flags: completed medical biography, valid KIT-SLV DNA and valid KIT-BLD blood.",
        "No event-date cutoff, test-account exclusion, or canceled-order exclusion is applied, matching the notebook.",
    )

    @cached_property
    def customer_flags(self):
        return calc.build_customer_flags(**{
            source: self.data(source) for source in (
                "customers", "profile_completions", "orders", "shipments", "samples",
                "medical_bio_sub", "result_values", "appointments", "rx_orders")
        })

    @chart("Customer milestone summary", "table",
           note="Independent counts and unknowns; percentages use all master customers.")
    def milestone_summary(self):
        return calc.customer_progress_summary(self.customer_flags)

    @chart("Customers reaching each milestone", "bar", x="milestone", y="n_customers",
           note="Counts overlap. This is not a sequential conversion funnel.")
    def milestones(self):
        return calc.customer_progress_summary(self.customer_flags)

    @chart("North Star requirements and combined completion", "bar", x="milestone", y="n_customers",
           note="Combined completion requires med bio AND valid DNA AND valid blood for the same customer.")
    def north_star(self):
        return calc.north_star_summary(self.customer_flags)

    @chart("North Star counts and unknown status", "table")
    def north_star_counts(self):
        return calc.north_star_summary(self.customer_flags)

    @chart("Customer linkage checks", "table", internal=True,
           note="Record counts, not unique customers. Review unmatched records before interpreting milestones.")
    def link_checks(self):
        return self.customer_flags.attrs["link_checks"].copy()

    @classmethod
    def demo_sources(cls, cfg):
        from ..lib.customer_journey.demo import synthetic_sources
        return synthetic_sources()
