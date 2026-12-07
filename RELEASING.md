# Releasing

1. On a branch, set `__version__` in `p6_dashboard/__init__.py` to `X.Y.Z` and give the `CHANGELOG.md` section
   its date. Pin `p6mcp` in `pyproject.toml` to a release tag of MCP for Primavera P6 (never a branch; a commit only
   between releases, during development) and run the tests against it in a clean virtual environment.
2. Run the checks:
   - `ruff check .` and `python -m pytest -q` with `P6DASH_FORBIDDEN` set to the private list of real project and
     client names (the test then fails on any of them in a tracked file).
   - The maintainer's real-data check: build the dashboard of the private reference project and compare its key
     figures with the product's `p6_project_summary` and cost earned value, then build dashboards from a copy of a
     real P6 database with `--db` as well (P6 declares its columns in upper case: 0.1.0 refused every project of a
     real database while every XER build passed). Real schedules never enter this repository.
   - Open the demo dashboard in a browser: every tab, both themes, phone width, print preview.
   - `p6-dashboard serve --xer` with the demo files: the list, a dashboard, a baseline and a weight change, an
     error (`?weight=resource:NOPE`), Save as HTML.
3. Merge to `main` once CI is green, then tag: `git tag vX.Y.Z` and `git push origin vX.Y.Z`.
4. The Release workflow checks that the tag matches `__version__`, runs the tests and opens a DRAFT release with
   the wheel, the source archive, the demo dashboard and `SHA256SUMS`, its notes taken from `CHANGELOG.md`.
5. Check the draft's assets against `SHA256SUMS`, then publish it.
6. On `main`, set `__version__` to the next `X.Y.Z+1.dev0` and open its `CHANGELOG.md` section.
