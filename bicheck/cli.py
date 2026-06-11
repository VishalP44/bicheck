#!/usr/bin/env python3
"""
bicheck — BI Health Check CLI
Usage:
  bicheck report.pbix
  bicheck report.twb
  bicheck report.twbx
"""

import sys
import os
import argparse

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box

from bicheck.parsers.powerbi import parse_pbix
from bicheck.parsers.tableau import parse_tableau
from bicheck.scoring.engine import calculate_score

console = Console()

SEVERITY_COLOUR = {"high": "red", "medium": "yellow", "low": "blue"}
SEVERITY_ICON   = {"high": "✖", "medium": "⚠", "low": "ℹ"}


def print_banner():
    console.print(Panel.fit(
        "[bold white]📊  BI Health Check[/bold white]\n"
        "[dim]Instant audit for Power BI & Tableau reports[/dim]",
        border_style="bright_yellow",
        padding=(0, 4),
    ))
    console.print()


def print_score(score_data: dict):
    score = score_data["score"]
    grade = score_data["grade"]
    label = score_data["label"]
    color = {"A": "bright_green", "B": "green", "C": "yellow", "D": "red"}.get(grade, "white")

    console.print(Panel(
        f"[bold {color}]{score}/100[/bold {color}]   "
        f"[bold]Grade {grade}[/bold]  ·  {label}\n\n"
        f"[red]■[/red] {score_data['high']} critical   "
        f"[yellow]■[/yellow] {score_data['medium']} medium   "
        f"[blue]■[/blue] {score_data['low']} low   "
        f"[dim]({score_data['total_issues']} total issues)[/dim]",
        title="[bold]Health Score[/bold]",
        border_style=color,
        padding=(1, 4),
    ))
    console.print()


def print_summary(parsed: dict):
    table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    table.add_column(style="dim")
    table.add_column(style="bold white")

    if parsed["tool"] == "powerbi":
        table.add_row("Pages",         str(len(parsed.get("pages", []))))
        table.add_row("Tables",        str(len(parsed.get("tables", []))))
        table.add_row("Measures",      str(len(parsed.get("measures", []))))
        table.add_row("Relationships", str(len(parsed.get("relationships", []))))
        table.add_row("Visuals",       str(len(parsed.get("visuals", []))))
    else:
        table.add_row("Dashboards",        str(len(parsed.get("dashboards", []))))
        table.add_row("Worksheets",        str(len(parsed.get("worksheets", []))))
        table.add_row("Calculated Fields", str(len(parsed.get("calculated_fields", []))))
        table.add_row("Data Sources",      str(len(parsed.get("data_sources", []))))

    console.print(Panel(table, title="[bold]File Summary[/bold]", border_style="dim", padding=(0, 2)))
    console.print()


def print_issues(issues: list):
    if not issues:
        console.print("[bold green]✔  No issues found.[/bold green]\n")
        return

    console.print(f"[bold]Issues Found ({len(issues)})[/bold]\n")

    for issue in issues:
        sev   = issue["severity"]
        color = SEVERITY_COLOUR[sev]
        icon  = SEVERITY_ICON[sev]

        console.print(
            f"  [{color}]{icon} [{sev.upper()}][/{color}]  "
            f"[bold]{issue['title']}[/bold]  "
            f"[dim]{issue['category']}[/dim]"
        )
        console.print(f"  [dim]  {issue['detail']}[/dim]")
        console.print(f"  [cyan]  → Fix: {issue['fix']}[/cyan]")
        console.print()


def print_cta():
    console.print(Panel(
        "[bold white]Want the full audit report?[/bold white]\n\n"
        "  • Full issue list with business impact explained in plain English\n"
        "  • Priority order — what to fix first and why\n"
        "  • Quick wins you can action today\n"
        "  • Executive summary you can share with your manager\n\n"
        "[bold yellow]  ₹5,000  /  $60  —  delivered within 24 hours[/bold yellow]\n\n"
        "[dim]  Email: [bold]vishalrpatil2010@gmail.com[/bold][/dim]\n"
        "[dim]  Need multiple reports? Let's talk pricing.[/dim]",
        border_style="bright_yellow",
        padding=(1, 2),
    ))


def generate_ai_report(parsed: dict, score_data: dict, filepath: str):
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        console.print("[red]✖  ANTHROPIC_API_KEY not set.[/red]\n")
        return

    console.print("[dim]Generating full report...[/dim]")
    from bicheck.ai.report_generator import generate_full_report
    from pathlib import Path

    report_md = generate_full_report(parsed["tool"], score_data, parsed)
    out_path = Path(filepath).with_suffix(".audit.md")
    out_path.write_text(report_md)
    console.print(f"\n[bold green]✔  Full report saved → {out_path}[/bold green]\n")


def main():
    parser = argparse.ArgumentParser(
        prog="bicheck",
        description="BI Health Check — instant audit for Power BI and Tableau files",
    )
    parser.add_argument("file", help="Path to .pbix, .twb, or .twbx file")
    parser.add_argument("--full-report", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    filepath = args.file
    if not os.path.exists(filepath):
        console.print(f"[red]✖  File not found: {filepath}[/red]")
        sys.exit(1)

    ext = filepath.rsplit(".", 1)[-1].lower()
    if ext not in ("pbix", "twb", "twbx"):
        console.print("[red]✖  Unsupported file. Use .pbix, .twb, or .twbx[/red]")
        sys.exit(1)

    print_banner()
    console.print(f"[dim]Auditing:[/dim] [bold]{filepath}[/bold]\n")

    with open(filepath, "rb") as f:
        file_bytes = f.read()

    with console.status("[dim]Analysing...[/dim]", spinner="dots"):
        parsed = parse_pbix(file_bytes) if ext == "pbix" else parse_tableau(file_bytes, filepath)
        score_data = calculate_score(parsed["issues"])

    if parsed.get("binary_model"):
        console.print(Panel(
            "[yellow]⚠  This file uses a binary data model (newer Power BI format).[/yellow]\n"
            "   Model checks (measures, tables, relationships) could not be run.\n"
            "   Layout and visual checks are still applied.\n\n"
            "[dim]   To get full model analysis, export a DataModelSchema from Power BI Desktop\n"
            "   or email the file to [bold]vishalrpatil2010@gmail.com[/bold] for a manual audit.[/dim]",
            border_style="yellow",
            padding=(1, 2),
        ))
        console.print()

    if "parse_error" in parsed:
        console.print(f"[yellow]⚠  Partial parse: {parsed['parse_error']}[/yellow]\n")

    print_score(score_data)
    print_summary(parsed)
    print_issues(score_data["all_issues"])

    if args.full_report:
        generate_ai_report(parsed, score_data, filepath)
    else:
        print_cta()


if __name__ == "__main__":
    main()
