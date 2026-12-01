# Find your way around the backend

## Start here

There are two folders named `adyn_dash`:

- The outer folder has `pyproject.toml` and `README.md`. Run terminal commands here.
- The inner folder contains the Python code.

All paths in the table below start from the outer folder.

## Where to find things

| What you need | Where to look |
| --- | --- |
| Install and run the project | `README.md` |
| Connect or switch databases | [DATABASE_SETUP.md](DATABASE_SETUP.md), then your private settings file |
| Read-only database connection code | `adyn_dash/database.py` |
| Shared settings and thresholds | `adyn_dash/config.py` |
| Shared metric rules and definitions | `adyn_dash/metrics.py` |
| SQL that reads the database | `adyn_dash/sources/<area>/*.sql` |
| Chart calculations and labels | `adyn_dash/modules/<area>.py` |
| Supporting cleaning and analysis functions | `adyn_dash/lib/<area>/` |
| SQL loading, required columns, and caching | `adyn_dash/source.py` |
| Chart definitions and aggregate-output checks | `adyn_dash/module.py` |
| Build JSON exports and status information | `adyn_dash/build.py` |
| Automated checks | `tests/` |
| Demo-to-output mapping and gaps | `docs/dashboard_coverage.csv` |
| Definitions for the four recent exports | `docs/coverage_update.md` |

The areas are `funnel` (Michelle), `virtual_care` (Susan), `biomarkers` (Shihyun), and `prescriptions` (Morgan). These are analysis ownership areas; frontend integration is separate.

## How data reaches the dashboard

1. The selected settings file connects the backend to PostgreSQL.
2. SQL files retrieve the data; `source.py` caches each source during the build.
3. The module and supporting functions calculate aggregate tables.
4. `build.py` writes one JSON file per export plus `manifest.json`.
5. The Quarto frontend must read those JSON files and draw the charts.

Building exports does not automatically update the dashboard HTML. The standalone HTML used in our review contains illustrative values. Morgan and Shihyun handle connecting accepted exports to the frontend.

## Example: change a virtual-care analysis

Start with `adyn_dash/modules/virtual_care.py`. Find the method for the export you need. Follow its `data(...)` source names to the SQL files in `adyn_dash/sources/virtual_care/`. Supporting visit rules are in `adyn_dash/lib/virtual_care/` and shared rules are in `adyn_dash/metrics.py`.

After changes, run from the outer folder:

```bash
python -m pytest -q
python -m ruff check .
python -m adyn_dash.build --demo --out demo_output
```

Then run a fresh live build with your private settings file and inspect its statuses. Demo mode uses synthetic data; it does not validate the real database. Susan last reported all 79 tests and Ruff passing, and 79 staging exports with no errors. New changes need their own checks.

## How to read the output

Under the folder passed to `--out`, `virtual_care/viewer_conversion.json` is one example data table. `manifest.json` lists each table's filename, status, columns, labels, and assumptions.

- `ok`: a nonempty table was exported.
- `empty`: no matching or available source data; do not display it as zero.
- `error`: calculation or query failed; investigate before using it.

Respect `spec.internal`: internal tables are for team review. The hormone reference summary is internal until units are verified. Shared age/date controls are not universally supported; consult `global_filter_support` and each analysis's definitions. Keep customer, shipment, sample, and visit denominators distinct.
