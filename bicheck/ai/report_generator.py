"""Generate full audit report narrative using Claude API (paid tier only)."""

import anthropic

client = anthropic.Anthropic()

SYSTEM_PROMPT = """You are a senior BI consultant with deep expertise in Power BI and Tableau.
You write clear, actionable audit reports for business stakeholders — not just developers.
Your tone is direct, professional, and helpful. Avoid jargon where possible.
Format your output in clean markdown."""


def generate_full_report(tool: str, score_data: dict, file_summary: dict) -> str:
    issues = score_data["all_issues"]
    score = score_data["score"]
    grade = score_data["grade"]

    issues_text = "\n".join([
        f"- [{i['severity'].upper()}] {i['title']}: {i['detail']} FIX: {i['fix']}"
        for i in issues
    ])

    summary_text = _build_summary(tool, file_summary)

    prompt = f"""You have audited a {tool.replace('powerbi','Power BI').replace('tableau','Tableau')} report with the following findings:

HEALTH SCORE: {score}/100 (Grade {grade})

FILE SUMMARY:
{summary_text}

ISSUES FOUND:
{issues_text if issues_text else "No issues detected."}

Write a full audit report with these sections:
1. **Executive Summary** (3-4 sentences, plain English, suitable for a manager)
2. **Health Score Breakdown** (explain what the score means in context)
3. **Critical Issues** (only high severity — explain business impact clearly)
4. **Recommendations** (prioritised list with estimated effort: Low/Medium/High)
5. **Quick Wins** (things that can be fixed in under 1 hour)
6. **Next Steps** (3 concrete actions to take this week)

Keep each section concise and actionable."""

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=2000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
        extra_headers={"anthropic-beta": "prompt-caching-2024-07-31"},
    )

    return message.content[0].text


def _build_summary(tool: str, file_summary: dict) -> str:
    if tool == "powerbi":
        return (
            f"Pages: {len(file_summary.get('pages', []))}, "
            f"Tables: {len(file_summary.get('tables', []))}, "
            f"Measures: {len(file_summary.get('measures', []))}, "
            f"Relationships: {len(file_summary.get('relationships', []))}, "
            f"Total visuals: {len(file_summary.get('visuals', []))}"
        )
    else:
        return (
            f"Dashboards: {len(file_summary.get('dashboards', []))}, "
            f"Worksheets: {len(file_summary.get('worksheets', []))}, "
            f"Calculated fields: {len(file_summary.get('calculated_fields', []))}, "
            f"Data sources: {len(file_summary.get('data_sources', []))}"
        )
