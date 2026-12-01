# Adyn Customer Analytics

This project prepares SQL-backed data exports for the Adyn dashboard.

## Start here

- [Install and run the backend](adyn_dash/README.md)
- [Database settings and switching](adyn_dash/docs/DATABASE_SETUP.md)
- [Simple guide to the codebase](adyn_dash/docs/CODEBASE_GUIDE.md)
- [Dashboard output mappings and remaining gaps](adyn_dash/docs/dashboard_coverage.csv)
- [Shared metric definitions](adyn_dash/adyn_dash/metrics.py)

## Analysis areas

| Area | Analyst | Module |
| --- | --- | --- |
| Fulfillment and sample returns | Michelle | `funnel` |
| Virtual care | Susan | `virtual_care` |
| Hormones and genetics | Shihyun | `biomarkers` |
| Prescriptions | Morgan | `prescriptions` |

## Last reported validation

Susan pushed commit `5f6b113` to `backend-cleanup` after all 79 tests and Ruff passed, and all 79 staging exports built with zero empty states and zero errors. These exports include internal analyses; they are not 79 approved client-facing charts. The newer virtual-care analyses are included.

Frontend integration and unresolved definitions still need team review. See the coverage file above. This record does not verify later branch changes or a merge into `integration`. Client production database compatibility remains unverified.
