# p6-dashboard

Interactive, self-contained HTML performance dashboards of Primavera P6 projects, built on
[MCP for Primavera P6](https://github.com/nizarhamza/p6-mcp).

Status: early development (v0.1 in progress). One command writes one HTML file that opens offline in any
browser (fonts aside) and can be mailed or printed: six views (overview, progress and SPI, WBS, breakdown by any
activity code, activities, milestones), filters on WBS levels, activity codes, status and criticality, an
activity detail panel, light and dark themes.

## What it reads

Every source MCP for Primavera P6 reads: a P6 Professional standalone database, the product's local copy of a
SQL Server or Oracle database or of a P6 EPPM server, or XER files (an update and its baseline). All figures
come from the product's own readers, so they match its tools: planned value as `p6_project_summary`, curves
spread over working time as `p6_progress_curve`, variances and float in working days.

## Try it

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

Options: `--weight auto|units|cost|resource:<Resource ID>` (what the progress percentages weigh),
`--codes "Discipline,Phase"` (the activity code types to filter on), `--near-days 10`.

## Data

The repository holds synthetic data only: `tests/fixtures/demo_*.xer`, a 225/63 kV GIS substation project
generated for testing. Never commit real schedules or databases (`.gitignore` blocks them).

## License

Apache-2.0. Not affiliated with Oracle. Primavera is a trademark of Oracle.
