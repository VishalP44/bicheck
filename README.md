# bicheck

A CLI that audits Power BI (`.pbix`) and Tableau (`.twb`/`.twbx`) files for performance, maintainability, and best-practice issues — no upload, no cloud, everything runs on the file's bytes locally.

## Problem

BI reports rot quietly. Dashboards accumulate too many visuals per page, live connections that never got an extract, implicit measures dragged in instead of proper DAX, leftover "test"/"dummy" fields from development — and nobody notices until a report is unusably slow or a stakeholder loses trust in the numbers. There's no quick, vendor-neutral way to check a `.pbix` or `.twbx` file for these problems before sharing it.

## Approach

`bicheck` parses the report file's internal structure directly:

- **Power BI (`.pbix`)** — unzips the file and reads `Report/Layout` (pages, visuals, field references) and `DataModelSchema` (tables, measures, relationships) where available. Newer Power BI files with a binary data model are detected and handled gracefully — layout/visual checks still run, model checks are skipped with a clear note.
- **Tableau (`.twb`/`.twbx`)** — parses the workbook XML with `lxml` to extract data sources, extracts vs. live connections, calculated fields, worksheets, and dashboard zone counts.

Each parser runs a set of rule-based checks (too many visuals per page, complex/nested DAX or LOD expressions, inactive relationships, live connections without extracts, suspect/leftover field names, oversized models, overcrowded dashboards, etc.) and emits a list of issues with severity, category, plain-English detail, and a suggested fix. A scoring engine converts severity-weighted issue counts into a 0–100 health score and letter grade (A–D).

## Tech stack

- Python 3.9+
- `lxml` for Tableau XML parsing
- `rich` for the terminal UI (panels, tables, colored severity output)
- Optional: `anthropic` SDK for generating a full narrative audit report (paid-tier feature, gated behind `ANTHROPIC_API_KEY`)

## Key features

- Zero-upload, fully local analysis — the file never leaves the machine
- Works on both major BI platforms with a single CLI
- Graceful degradation for newer Power BI binary model formats
- Severity-weighted health score (A–D grade) with a breakdown of high/medium/low issues
- Each finding includes a concrete fix, not just a warning
- Optional AI-generated executive summary report (`--full-report`, requires an Anthropic API key)

## Run it

```bash
pip install bicheck

bicheck report.pbix
bicheck report.twb
bicheck report.twbx
```

Example output includes a health score panel, a file summary (pages/tables/measures/relationships for Power BI; dashboards/worksheets/calculated fields/data sources for Tableau), and a detailed issue list with severity, category, and fix recommendations.

### Local development

```bash
git clone https://github.com/VishalP44/bicheck
cd bicheck
pip install -e .
bicheck path/to/report.pbix
```
