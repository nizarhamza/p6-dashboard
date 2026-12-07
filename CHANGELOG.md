# Changelog

## 0.1.1 (2026-12-07)

Requires MCP for Primavera P6 4.4.1 (installed from its v4.4.1 tag).

- Fixed: `build`, `dataset` and `serve` on a P6 database (`--db`, or the database MCP for Primavera P6 is set to
  use) refused every project with "has no data date: schedule it in P6 (F9) first", even right after an F9. P6
  declares its column names in upper case and the dashboard module of MCP for Primavera P6 4.3.0 read them in lower
  case only; 4.4.1 fixes it. XER files were not affected.
- Changed (from MCP for Primavera P6 4.4.0): the cost weight of the progress percentages (planned, earned, SPI and
  the S-curves) counts the project's expenses, as the cost view already did, and `--weight auto` picks the cost
  weight for a project with expenses and no budgeted units.
- Tests: the command line now also builds from a database whose columns are in upper case, as P6 declares them.

## 0.1.0 (2026-12-03)

First release: one command writes one self-contained HTML performance dashboard of a Primavera P6 project.
Requires MCP for Primavera P6 4.3.0 (installed from its v4.3.0 tag).

- Sources: XER files (an update and its baseline), a P6 Professional standalone database, or the database MCP for
  Primavera P6 is set to use. The dataset and the page are MCP for Primavera P6's own dashboard module
  (`p6mcp.core.htmldash`, the module behind its `p6_export_html_dashboard` tool): p6-dashboard opens the source,
  reads it in one snapshot and calls that module.
- Views: overview, progress and SPI, cost (BAC, PV, EV, AC, CPI, EAC by the project's estimate to complete
  technique, VAC), resources (labor per month against the baseline, units by resource), critical path (P6 float
  paths or the longest path, driving links), WBS tree, breakdown by any activity code, activities (sortable, CSV
  download), milestones.
- Weights of the progress percentages: budgeted units (the default when the project has them), budgeted cost, the
  units of one resource, original duration or one per activity.
- Filters on WBS levels 1 and 2, every activity code type, status, criticality, float path and a text search;
  every figure is recomputed for the activities kept. Filters and view are kept in the link.
- Activity panel: dates, variances, float, cost, resources, predecessors and successors with the driving links.
- Light and dark themes, A3 landscape print, 12 px minimum text.
- Offline: fonts embedded (IBM Plex, Source Serif 4, SIL Open Font License); large datasets embedded compressed.
- `serve`: the projects of a source in the browser, from this PC only (127.0.0.1, GET only, Host checked,
  read-only source): a list grouped by EPS, each dashboard with a bar to change the baseline and the weight, and
  Save as HTML (the file `build` writes). Pages kept in memory until a source file changes; a "Building..." page
  while a large project is read.
