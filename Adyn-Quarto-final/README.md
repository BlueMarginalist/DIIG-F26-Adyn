# Adyn dashboard — Quarto + OJS proof of concept

The mockup rebuilt as a Quarto dashboard. Python runs once at render time and
ships weekly aggregates to the browser; Observable JS (OJS) does the filtering
and drawing in the browser, so the output is a static site.

## Files
- `adyn-dashboard.qmd` — the dashboard (data cell, filters, five pages)
- `adyn.scss` — theme: Adyn Identity Manual palette (Adyn Green page with white text, Sage/Terracotta/Iris/Mustard/Mahogany charts) with Fraunces (headings, big numbers) and Inter (text)
- `adyn-logo.svg` — Adyn primary mark in Seafoam (manual: white or Seafoam on dark backgrounds)
- `adyn-dashboard.html` + `adyn-dashboard_files/` — rendered output

## Run it
```
pip install jupyter pandas numpy
quarto preview adyn-dashboard.qmd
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
1. SQL (today: fabricated sample data) runs once, at render time. The qmd data cell builds the weekly funnel
   rows; `dashboard_data.py` builds one weekly dataset ("cube") per chart: week x age x category with
   additive measures. **To use real data, replace `sample_frames()` there with queries returning the columns in
   `CONTRACT`** (and replace the data cell's funnel rows). Ship aggregates only.
2. `ojs_define` hands the rows and cubes to the browser. Nothing queries a database after the render.
3. The header inputs set the dates and age group for every chart, summary tile and insight sentence.
4. Each chart card also has its own "Dates" picker. It overrides the header dates for that card only
   (the age group still comes from the header) until "Reset to dashboard".
5. Percentages are computed from summed numerators and denominators. Medians are **estimated from binned
   counts** (bin widths are in `dashboard_data.py`). Rate ratios and odds ratios are **unadjusted**, computed
   from summed counts; they are not regression or time-to-event models.
6. With real data, recent weeks may not have had time to finish later steps (for example day 56 in the
   cumulative chart). Decide how to handle immature cohorts before showing short date ranges as results.
   Also suppress or merge very small cells: every weekly cell is readable inside the HTML file.

Periods are relative to the data's as-of date (the last refresh), not the
viewer's clock. Re-render on a schedule to keep "last 30 days" current.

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

## Client feedback edits
- **Cards:** each titled card goes through `info("<id>", header, render)`, which adds the date picker and an
  "SQL & code" panel. Settings are in `chart_meta.json` (dataset, proposed `filter.date` field,
  related back-end charts). Add an entry there for every new titled card.
- **SQL and code links:** `lineage.py` reads them from the repository (`ADYN_REPO`, the parent folder or
  `../Adyn-Dashboard`; needs `scipy` too) and saves `lineage.json`, used when the repository is not found.
  The SQL shown is the *closest* back-end query; it does not produce the numbers on the card. The SQL text
  is inside the HTML, so anyone with the file can read it.
- **Date filter:** every card follows the header and has its own date picker. A new card needs a dataset in
  `dashboard_data.py` (add it to `CONTRACT`), then `info("<id>", header, S => ...)`, where `S` is the selection.
- **Axes:** pass `xLabel` and `yLabel`, with units, to `hbar`, `vbar`, `grouped` and `lineChart`.
- **Line charts:** each series gets its own dash pattern and marker shape (`lineChart`).
- **Expanded view:** `chart()` makes plots taller there. Keep the auto-height card rules off
  `[data-full-screen="true"]`.

All figures are fabricated sample data from the mockup.
