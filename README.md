# p6-dashboard

Interactive, self-contained HTML performance dashboards of Primavera P6 projects, built on
[MCP for Primavera P6](https://github.com/nizarhamza/p6-mcp).

Status: v0.1.1. One command writes one HTML file that opens in any browser,
offline too (fonts embedded: IBM Plex and Source Serif 4, SIL Open Font License, shipped with MCP for Primavera
P6), and can be mailed or printed (A3 landscape). Views: overview, progress and SPI, cost
(earned value, CPI, EAC, when the project has costs), resources (labor histogram against the baseline, units by
resource), critical path (P6 float paths or the longest path, with the driving links), WBS, breakdown by any
activity code, activities (sortable, CSV download), milestones. Filters on WBS levels, activity codes, status,
criticality and float path; the filters and the view are kept in the link, so a filtered view can be shared. An
activity panel shows its dates, cost, resources, predecessors and successors. Light and dark themes. Large
projects are embedded compressed (a 3,000 activity project makes a file of about 0.6 MB, fonts included).

![Overview of the synthetic demo project](docs/screenshots/overview.png)

| Cost | Resources | Critical path |
| --- | --- | --- |
| ![Cost view](docs/screenshots/cost.png) | ![Resources view](docs/screenshots/resources.png) | ![Critical path view](docs/screenshots/critical-path.png) |

The dark theme follows the system setting or the button in the header:
[overview in the dark theme](docs/screenshots/overview-dark.png). All screenshots show the synthetic demo project
of `tests/fixtures`.

## How it relates to MCP for Primavera P6

The dashboard itself (the data it reads and the page) is part of MCP for Primavera P6 since its module
`p6mcp.core.htmldash`: in Claude Desktop or another MCP client, ask for it and the product's tool
`p6_export_html_dashboard` writes the same page. p6-dashboard is the command line for it, without an AI client:
it opens the source (XER files, a database file or the database the product is set to use) and calls that module.
p6-dashboard 0.1.1 installs MCP for Primavera P6 4.4.1, the first release whose module reads a real P6 database
(0.1.0 installed 4.3.0, which refused every project of one).

## What it reads

Every source MCP for Primavera P6 reads: a P6 Professional standalone database, the product's local copy of a
SQL Server or Oracle database or of a P6 EPPM server, or XER files (an update and its baseline). All figures
come from the product's own readers, so they match its tools: planned value as `p6_project_summary`, curves
spread over working time as `p6_progress_curve`, variances and float in working days.

## Try it

Python 3.10 or later (CI runs 3.12 and 3.13 on Windows) and Git: MCP for Primavera P6 is installed from GitHub
at the version `pyproject.toml` pins.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\p6-dashboard list --xer tests\fixtures\demo_update.xer tests\fixtures\demo_baseline.xer
.venv\Scripts\p6-dashboard build --xer tests\fixtures\demo_update.xer tests\fixtures\demo_baseline.xer --project DEMO-SS225
```

`build` writes `DEMO-SS225.dashboard.html` (`--out` picks another name). With two XER files and no baseline link
in them, the other project is taken as the baseline; `--baseline <Project ID>` picks it. `dataset` writes the
same data as JSON.

Without `--db` or `--xer`, the database MCP for Primavera P6 is set to use is read.

## Browse the projects of a source

```powershell
.venv\Scripts\p6-dashboard serve --xer tests\fixtures\demo_update.xer tests\fixtures\demo_baseline.xer
```

`serve` opens the browser on the projects of the source, grouped by EPS (baselines and template projects left
out). A project opens its dashboard with a bar on top to change the baseline (the project baseline set in P6, or
any other project of the source) and the weight, go back to the list, or save the page as the same file `build`
writes. Pages are kept in memory until a source file changes. Options: `--port` (default 8765), `--no-open`,
`--near-days`, and the same `--db` / `--xer` as `build`.

The server answers this PC only: it listens on 127.0.0.1, accepts only GET requests addressed to 127.0.0.1 or
localhost (a web page of another site cannot reach it), reads the source read-only, and sends each page with a
content security policy that allows no network request. It is not meant to be shared on a network.

Options: `--weight` (what the progress percentages weigh): `auto` (the default: budgeted units when the project
has them, else budgeted cost), `units`, `cost`, `resource:<Resource ID>`, `duration` (original duration in hours;
milestones, LOE and WBS summary left out, as the product's duration % complete) or `equal` (one per activity, LOE
and WBS summary left out). `--codes "Discipline,Phase"` (the activity code types to filter on), `--near-days 10`.

## Data

The repository holds synthetic data only: `tests/fixtures/demo_*.xer`, a 225/63 kV GIS substation project
generated for testing. Never commit real schedules or databases (`.gitignore` blocks them).

## License

Apache-2.0. Not affiliated with Oracle. Primavera is a trademark of Oracle.
