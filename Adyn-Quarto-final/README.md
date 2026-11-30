# Adyn dashboard — Quarto + OJS

A Quarto dashboard fed by the `adyn_dash` back end. Python runs once at render time, builds every back-end
chart for a few fixed periods and ships those small aggregate tables to the browser; Observable JS (OJS)
draws them, so the output is a static site.

## Files
- `adyn-dashboard.qmd` — the dashboard (data cell, period selector, seven pages: Overview, Customer Journey, Fulfillment & Sample Return, Virtual Care, Hormones, DNA, Rx; charts numbered #1–#39)
- `dashboard_gaps.md` — chart register (number → back-end chart → question → date filter) and every requested chart that is not built yet
- `live_data.py` — the data step: runs or reads the back end's period build, hides small groups, lists the charts the page uses (`CHARTS`)
- `lineage.py` — the "SQL & code" panel of each card, read from the back-end code (saved copy: `lineage.json`)
- `adyn.scss` — theme: Adyn Identity Manual palette (Adyn Green page with white text, Sage/Terracotta/Iris/Mustard/Mahogany charts) with Fraunces (headings, big numbers) and Inter (text)
- `adyn-logo.svg` — Adyn primary mark in Seafoam (manual: white or Seafoam on dark backgrounds)
- `adyn-dashboard.html` + `adyn-dashboard_files/` — rendered output

## Run it
```
pip install jupyter pandas numpy scipy
quarto preview adyn-dashboard.qmd      # demo data, built from the back end in ../../Adyn-Backend (or ADYN_REPO)
```
Open the rendered HTML through a web server (`quarto preview`, GitHub Pages,
Quarto Pub, Posit Connect). Double-clicking the .html file won't work, because
browsers block OJS modules on `file://`.

## Single-file version for sharing
```
quarto render adyn-dashboard.qmd
python3 make_standalone.py adyn-dashboard.html adyn-dashboard-standalone.html
```
`adyn-dashboard-standalone.html` has every local file embedded and opens with a
double-click. The viewer needs an internet connection: the chart libraries
(Observable Plot, d3) load from cdn.jsdelivr.net and the fonts from Google Fonts.

## How the data flows
1. **Back end, once per period.** `python -m adyn_dash.build --periods` (branch `dashboard-periods` of the back end)
   runs every chart for: all time, each of the last two calendar years, and the last full quarter, relative to
   `--data-through`. Each period is a folder with its own `manifest.json`.
2. **What a period means** is set per chart in the back end's `periods.py` and written under every card. The
   period selects the start (first paid order, first completed visit, first report view, first order, hormone
   test) and **only events inside the period count**; later events are treated as not having happened yet.
   Customer journey charts always use the paid cohort.
   - Charts whose SQL aggregates away the date (kit outcomes, replacements, timing percentiles, repeat-visit
     window, genetics, questionnaire answers, North Star) carry an **All dates** badge and do not change.
3. **Data step** (`live_data.py`, at render time). Without settings it runs the back end on its synthetic demo
   data. For real numbers, build against the database and point the page at that folder:
   ```
   cd ../../Adyn-Backend/adyn_dash
   python -m adyn_dash.build --env-file .env --periods --data-through YYYY-MM-DD --vc-data-through YYYY-MM-DD --out <dir>
   ADYN_DATA_DIR=<dir> ADYN_DATA_THROUGH=YYYY-MM-DD quarto render adyn-dashboard.qmd
   ```
4. **Small groups.** Every number ends up inside the HTML file. A row with any count of people or events
   (customers, patients, visits, orders, ...) from 1 to `ADYN_MIN_CELL - 1` (default 10) has all its numbers
   hidden; cards say how many groups are hidden and KPIs show "hidden" rather than a partial total.
   Medians without a count (hormone medians by method) cannot be checked here.
5. **Header.** One period selector for the whole page. `adyn-dashboard.html?period=2024` opens on a period
   (keys: `all`, the years, `last_quarter`).
6. **Empty and error states** come from the manifest's `status`: an empty chart shows its message, a failed
   chart says it failed. Nothing falls back to stale or invented numbers.

## Quarto quirks hit while building (1.11)
- OJS cells with `//| output: false` are dropped in dashboards and never run.
  Shared helper cells sit in a `::: {.d-none}` div instead.
- An OJS cell of the form `x = ({...})` didn't define `x` in a dashboard.
  Write `x = { return {...}; }`.
- Anything placed before `# {.toolbar}` pushes the toolbar to the bottom of the
  page. The data cell and helpers sit inside the toolbar section.
- Quarto rewrites every literal `Plot.plot({...})` call so the chart resizes with its card. The charts
  here size themselves instead, through the `chart()` helper: a ResizeObserver redraws each chart at the
  card's real width, so axis text stays at a true 12px and never gets stretched. They call Plot through
  `plotChart(options)`, which Quarto doesn't rewrite. Letting Quarto rewrite them caused an endless
  redraw loop.
- Tooltips are custom, not Plot's built-in `tip`. Each chart has an invisible pointer mark that darkens the
  hovered bar, and `chart()` shows a Chart.js-style box: dark background, bold title, colour key and value.
- Quarto keeps an empty source-code wrapper for every `echo: false` cell. Inside cards it stretched
  and pushed charts down, so `adyn.scss` hides it.

## Adding a card
1. Add the back-end chart id (`module.chart`) to `CHARTS` in `live_data.py`.
2. In the qmd: `card("module.chart", rows => hbar(...))` inside a `::: {.card title="..."}` block. `card()` adds
   the period badge, the "SQL & code" panel and the empty/error states; `rows` are the chart's rows for the
   selected period. Several charts: `card(["a.x", "b.y"], (rowsX, rowsY) => ...)`.
3. If the chart should follow the period, add its source rule to `PERIOD_RULES` in the back end's `periods.py`.
- **Axes:** pass `xLabel` and `yLabel`, with units, to `hbar`, `vbar`, `grouped`, `lineChart` and `heat`.
- **Line charts:** each series gets its own dash pattern and marker shape (`lineChart`).
- **Expanded view:** `chart()` makes plots taller there. Keep the auto-height card rules off
  `[data-full-screen="true"]`.

## Not on the page yet
See `dashboard_gaps.md`: requested charts without back-end code (H2–H4, H6, D1, D2, Q39 and others), what each needs,
and where it would go. Only charts produced by existing back-end code are on the page.
