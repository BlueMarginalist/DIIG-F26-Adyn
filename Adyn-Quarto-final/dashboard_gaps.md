# Adyn dashboard: chart register and gaps

Companion to `adyn-dashboard.qmd`. Following the dashboarding instructions, only charts produced by existing
back-end code are on the dashboard. Everything requested but not yet built is listed here, with what is
missing and where the chart would go. Scope: questions rated Medium, High or Highest.

Numbers below are for demo data only; nothing here describes real results.

## 1. Charts on the dashboard

The date filter is a fixed-period selector (all time, each calendar year, last full quarter). For charts that
follow people, the period selects the start (first paid order, first visit, first report view, first order)
and only events inside the period count. "All dates" charts cannot be filtered because their SQL aggregates
the date away; their "All dates" badge says so on hover.

| # | Tab | Chart | Back-end chart | Question(s) | Date filter |
|---|---|---|---|---|---|
| 1 | Overview | Customer journey milestones, grouped by stage | customer_journey.milestone_summary | 39, 44, 45 | paid in period; dated milestones inside it |
| 2 | Overview | Typical path through fulfillment | funnel.stage_gaps | 4 | paid in period; later steps inside it |
| 3 | Overview | Virtual care: completed visits per customer | virtual_care.approved_visit_frequency | 7, 10 | first report view in period; visits inside it |
| 4 | Overview | Estradiol by age, on and off birth control | biomarkers.hormone_by_age_bc | 40 | hormone tests in period |
| 5 | Overview | Demographics: age of patients | prescriptions.customer_age | 28 | first written Rx in period |
| 6 | Customer Journey | Customer milestone summary (CJ1) | customer_journey.milestone_summary | 39, 44 | as #1 |
| 7 | Customer Journey | North Star requirements (CJ2) | customer_journey.north_star | 45 | as #1 |
| 8 | Customer Journey | Paid orders per month | funnel.cohort_by_month | 44 | paid month in period |
| 9 | Customer Journey | Profile and shipping rates by month paid | funnel.cohort_by_month | 44, 46 | paid month in period (rates use any later date) |
| 10 | Fulfillment | Samples returned per delivered kit | funnel.delivered_kit_returns | 3 | all dates |
| 11 | Fulfillment | Delivered kits with both samples valid | funnel.delivered_kit_both_valid | 1 | all dates |
| 12 | Fulfillment | Sample validity by kit | funnel.kit_outcomes | 1, 2 | all dates |
| 13 | Fulfillment | Results viewed, with and without a replacement | funnel.replacement_vs_viewing | 2 | all dates |
| 14 | Fulfillment | Customers by number of replacement kits | funnel.replacement_buckets | 2 | all dates |
| 15 | Fulfillment | Why kits were replaced | funnel.replacement_reason_classes | 2 | all dates |
| 16 | Fulfillment | Recorded status of replaced samples | funnel.replaced_sample_status | 2 | all dates |
| 17 | Fulfillment | Days per fulfillment step | funnel.timing_steps | 4 | all dates (SQL percentiles) |
| 18 | Fulfillment | Where paid orders get stuck | funnel.furthest_step | 4, 44 | all dates |
| 19 | Fulfillment | Kits shipped, by state | funnel.ship_rate_by_state | 1 | paid in period; shipping inside it |
| 20 | Virtual Care | V1 After viewing a report: booked and completed | virtual_care.viewer_conversion | 8, 9 | first view in period; bookings/visits inside it |
| 21 | Virtual Care | V2 Booked but not completed, by status | virtual_care.viewer_noncompletion_status | 11 | as #20 |
| 22 | Virtual Care | V3 Completed visits per customer, by type | virtual_care.approved_visit_frequency | 7, 10 | as #3 |
| 23 | Virtual Care | V4 Repeat visit within the window | virtual_care.repeat_overall | 18 | all dates (fixed window and cutoff) |
| 24 | Virtual Care | V5 Repeat visits by age (dot + 95% CI) | virtual_care.repeat_by_age | 18 | all dates |
| 25 | Virtual Care | V6 Repeat visits by prior Rx (dot + 95% CI) | virtual_care.repeat_by_rx | 18 | all dates |
| 26 | Virtual Care | V7 + V8 First-to-last visit span (median + IQR) | virtual_care.visit_spans, overall_visit_span | 12 | first visit in period; visits inside it |
| 27 | Virtual Care | V9 Physician-reported score availability | virtual_care.satisfaction | 18b | visits held in period |
| 28 | Virtual Care | Completed visits per month (trend context) | virtual_care.monthly_visits | – | visits held in period |
| 29 | Hormones | H1 Hormone level by age, on and off birth control | biomarkers.hormone_by_age_bc | 40 | hormone tests in period |
| 30 | Hormones | H5 Hormone results outside the reference range | biomarkers.hormones_out_of_range | 33, 34 | results created in period |
| 30a | Hormones | H2 + H4 Hormone levels vs the age-specific reference range, with BMI / ancestry option | biomarkers.hormone_baseline_ranges | 34, 41 | hormone tests in period |
| 30b | Hormones | H6 Prescription switching, by hormone range status | biomarkers.switching_by_hormone_range | 33 | first hormone result in period |
| 31 | DNA | D3 Clotting-variant carriers by first method | biomarkers.clot_carriers_by_type | 33, 43 (part) | all dates |
| 31a | DNA | Genetic depression-risk scores | biomarkers.dna_depression_distribution | 42 (context) | all dates |
| 31b | DNA | Wanting to avoid mood side effects, by depression risk | biomarkers.dna_mood_concern_by_risk | 42 (proxy) | all dates |
| 31c | DNA | Prescription switching, by genetic risk | biomarkers.dna_switching_by_genetics | 33 | all dates |
| 31d | DNA | Clotting-variant carriers (F5, F2) | biomarkers.dna_carrier_prevalence | 43 (context) | all dates |
| 31e | DNA | Family history of clots, by carrier status | biomarkers.dna_carriers_family_clots | 43 (proxy) | all dates |
| 32 | Rx | First vs. last prescribed method | biomarkers.switching | 20, 27, 30 | first order in period; orders inside it |
| 33 | Rx | Patients per birth-control product | biomarkers.products | 20, 30 | as #32 |
| 34 | Rx | Customers who ordered more than once | prescriptions.repeat_customers | 27 | as #32 |
| 35 | Rx | Written prescriptions per patient | prescriptions.prescriptions_per_patient | 32 (part) | first written Rx in period |
| 36 | Rx | Prescription orders per month (EDA) | prescriptions.orders_by_month | – | orders placed in period |
| 37 | Rx | Side effects to avoid, by method chosen | biomarkers.side_effects_by_type | 31 | as #32 |
| 38 | Rx | Birth-control goals, by method chosen | biomarkers.bc_goals_by_type | 30 | as #32 |
| 39 | Rx | Prescription shipments, by state | prescriptions.shipments_by_state | 24 | shipments of orders placed in period |

Charts #3 and #22 show the same data (Overview summary and Virtual Care detail), as #2 and #18 did in the
earlier numbering.

## 2. Requested charts that are not on the dashboard

| Question | Request | What is missing | Where it would go |
|---|---|---|---|
| 1 (Medium) | Completion by age, state, gift vs self-purchase, by med bio status | No completion-rate analysis by these groups in `lib/funnel` (customers_raw has age_at_signup, state and gift flags, but no function uses them for completion) | Fulfillment, after #11 |
| 2 (High) | Replacements needed for valid blood / saliva; invalid samples that ended valid vs not returned; reasons (lost, QNS, hemolyzed); count per sample journey | Sample-level replacement chain analysis; structured replacement reasons (staging reasons are mostly placeholder text) | Fulfillment, replacing #14–#16 |
| 4 (High) | Journey clusters (fast completers, long waiters, stalled after profile, replacement loops) | Clustering / labelling code | Overview, next to #2 |
| 5 (Medium) | Early signals: time from PoR approval to viewing; who books a visit | PoR approval date (not exported) and a model | Fulfillment |
| 18a (High) | What predicts another visit (model) | Only descriptive rates exist (#23–#25) | Virtual Care, after #25 |
| 18b (Medium, optional) | Provider scores vs downstream visits / prescriptions | Analysis | Virtual Care, next to #27 |
| 19 (High) | Before Adyn: medications tried, duration, side effects, age at use | customerintake SQL: field names inside `intake_form` | Rx |
| 20 (High) | After Adyn: new vs same Rx as before, time since previous visit, refill vs switch | customerintake SQL + visit-to-Rx linkage | Rx, before #32 |
| 21 (High) | Why stop or switch | customerintake per medication; appointments.visit_notes / post_visit_summary (free text) | Rx |
| 24 (Medium) | Age and ever-pregnant status instead of geography | ever-pregnant from customerintake | Rx, replacing #39 |
| 28 (Medium) | Location and self-reported ancestry | ancestry from medicalhistory; customer location query | Overview, next to #5 |
| 29 (High) | Satisfied vs dissatisfied patients; final drug vs diagnoses | Definitions-tab logic in code; medicalhistory diagnoses | Rx |
| 30, 31 (High) | By hormone type incl. copper IUD | IUD SKUs are not in the product map | Rx (#32, #37, #38) |
| 32 (Highest) | Patients with ≥1 completed visit: 0, 1, 2, 3+ prescriptions; 2+ coloured refill vs new | Visit-to-prescription linkage (prescription patient_id ↔ customer id mapping is unvalidated); refill flag | Rx, replacing #35 |
| 33 (Medium) | Switching vs range status, depression risk and F5/F2, using the "satisfied" definition | Built as #30b and #31c with "switched" = 2+ different prescriptions; the Definitions-tab "satisfied" logic is not in code | Hormones, DNA |
| 34 (Highest) | H3: hormones before vs after a switch | Switch timing analysis (H2 is built as #30a); on/off source (see 3) | Hormones |
| 39 (High) | Reports generated → viewed → ordered (three-step bar) | Analysis joining reports and rxorders | Customer Journey |
| 41 (Highest) | H4: H2 by BMI and ancestry | Built in #30a with placeholder field names (`bmi`, `ancestry`); confirm the real keys (see 5) | Hormones |
| 42 (High) | D1: depression score vs self-reported depression | medicalhistory SQL (depression history); #31b is a medical-bio proxy | DNA, next to #31b |
| 43 (High) | D2: F5/F2 carriers vs self-reported clots, by ancestry | medicalhistory SQL (clot history, ancestry); #31e uses family history as a proxy | DNA, next to #31e |

## 3. Open decisions (left unresolved on purpose)

- **Birth control status at a test.** #4 and #29 use Shihyun's rule: latest Adyn prescription within 120 days
  before the test, grouped by formulation. Q34 suggests on/off from customerintake instead.
- **medicalhistory and customerintake field names.** Both tables store forms (`medical_history_form`,
  `intake_form`); the keys for BMI, ancestry, depression history, clot history and birth control history are
  needed before writing SQL.
- **PoR approval date.** Not exported. #3 and #22 use the first report view as the start date instead.

## 4. Deviations from the instructions, and why

- **Dot plots (H1, spans, timing).** Individual values would put patient-level rows in the HTML, which the
  instructions forbid. These charts show the median as a dot and the middle half as a bar, per group.
- **Denominators.** Every card states the denominator the code uses. Where it differs from Adyn's rule, the
  card says so: shipping uses paid customers, not admin approval (#13, #19); Rx charts use patients with
  an order or prescription, not patients with ≥1 completed visit (#32–#39).
- **Undated milestones.** Profile completion, approvals, sample validity and med bio completion have no date
  in the sources, so in #1, #6 and #7 they count whenever recorded.
- **H5 (#30) and H6 (#30b)** use each result's own lab reference range. The age-specific ranges and the
  bc_affected flag from the Hormone ranges tab are used in #30a only.
- **Dropped as out of scope or replaced:** visit_frequency (replaced by V3), visit_gaps, report_waits,
  report_wait_by_type (unrated), transitions, video_to_async (Low), hormone_by_type, rx_by_hormone_third,
  rx_by_depression_third (replaced by #31b and #31c), dna_sample_quality (Q35 Low).
- **Small groups.** Any count of people or events between 1 and 9 is hidden in the HTML. Medians in #4/#29
  come from groups of at least 3 patients (back-end rule) and groups under 10 are hidden on the page.

## 5. Caveats taken off the dashboard cards

These notes used to sit under the charts. They were moved here so the client view reads cleanly; they
still apply.

- Typical path through fulfillment: journey clusters (fast completers, long waiters, stalled after profile,
  replacement loops) are not in the code yet.
- Demographics: location and self-reported ancestry need data not yet in the code.
- Why kits were replaced: most free-text reasons in staging are placeholder text; lost / QNS / hemolyzed
  classes need structured reasons.
- Hormones: birth control status comes from Adyn prescription orders; whether customer intake should define
  on/off instead is still open. #29 labels its axis "lab units"; #30a uses the units from the Hormone ranges
  tab. Out-of-range (#30) uses each result's own reference range.
- Written prescriptions per patient: zero-prescription visit patients and refill vs new colouring (Q32) are
  not in the code yet.
- DNA: Q42 (depression score vs self-reported depression) and Q43 (F5/F2 vs self-reported clots, by
  ancestry) still need depression history, clot history and ancestry from `medicalhistory`. The DNA tab shows
  the closest medical-bio answers instead (mood side effects to avoid; family history of clots).
- Results viewed with and without a replacement: Adyn's shipping denominator (admin approval) is not applied in
  this code. Days per fulfillment step: only orders paid since the back end's timing start date are used.
- First vs. last prescribed method: Adyn's Rx denominator (at least one completed visit) is not applied in this
  code.
- Chart numbers were removed from card titles; the numbering in section 1 stays as the internal register.
- Hormones, Q41 (split by BMI and self-reported ancestry): `sources/biomarkers/medical_history.sql` reads the
  keys `bmi` and `ancestry` from `medicalhistory.medical_history_form`. These names are placeholders. Confirm
  them with `select distinct jsonb_object_keys(medical_history_form::jsonb) from medicalhistory;` and change only
  those two keys. Until then the BMI and ancestry options show no data on live data (demo data has them).
- Hormones, Q34: each age band's reference band uses the Hormone ranges tab's range for the middle age of the
  band (21, 27, 32, 37, 42). Q33 uses each result's own lab range, like the out-of-range chart.
