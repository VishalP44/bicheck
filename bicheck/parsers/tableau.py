import zipfile
import io
from lxml import etree


def parse_tableau(file_bytes: bytes, filename: str) -> dict:
    """Extract audit data from a .twb (XML) or .twbx (ZIP) file."""
    results = {
        "tool": "tableau",
        "dashboards": [],
        "worksheets": [],
        "calculated_fields": [],
        "data_sources": [],
        "extracts": [],
        "issues": [],
    }

    try:
        if filename.endswith(".twbx"):
            zf = zipfile.ZipFile(io.BytesIO(file_bytes))
            twb_files = [n for n in zf.namelist() if n.endswith(".twb")]
            if not twb_files:
                results["parse_error"] = "No .twb found inside .twbx"
                return results
            xml_bytes = zf.read(twb_files[0])
        else:
            xml_bytes = file_bytes

        root = etree.fromstring(xml_bytes)
        _extract_tableau(root, results)

    except Exception as e:
        results["parse_error"] = str(e)

    results["issues"] = _run_tableau_checks(results)
    return results


def _extract_tableau(root, results: dict):
    # Data sources
    for ds in root.findall(".//datasource"):
        name = ds.get("name", "Unknown")
        caption = ds.get("caption", name)
        results["data_sources"].append(caption)

        # Check for extract vs live
        if ds.find(".//extract") is not None:
            results["extracts"].append(caption)

        # Calculated fields
        for col in ds.findall(".//column"):
            formula = col.find("calculation")
            if formula is not None:
                field_name = col.get("caption") or col.get("name", "Unknown")
                formula_text = formula.get("formula", "")
                results["calculated_fields"].append({
                    "name": field_name,
                    "formula": formula_text,
                    "source": caption,
                })

    # Worksheets
    for ws in root.findall(".//worksheet"):
        results["worksheets"].append(ws.get("name", "Unnamed"))

    # Dashboards
    for db in root.findall(".//dashboard"):
        name = db.get("name", "Unnamed")
        zones = db.findall(".//zone")
        results["dashboards"].append({
            "name": name,
            "zone_count": len(zones),
        })


def _run_tableau_checks(data: dict) -> list:
    issues = []

    # Live connections (no extract) on large sources
    live_sources = [s for s in data["data_sources"] if s not in data["extracts"]]
    if live_sources:
        issues.append({
            "severity": "medium",
            "category": "Performance",
            "title": f"{len(live_sources)} live connection(s) detected",
            "detail": f"Sources without extracts query the database on every interaction: {', '.join(live_sources[:3])}.",
            "fix": "Consider using extracts for sources that don't need real-time data to improve dashboard speed.",
        })

    # Nested / complex calculated fields
    complex_keywords = ["IF ", "IIF(", "CASE ", "FIXED", "INCLUDE", "EXCLUDE", "WINDOW_"]
    for cf in data["calculated_fields"]:
        formula = cf["formula"].upper()
        hits = [k for k in complex_keywords if k in formula]
        if len(hits) >= 2:
            issues.append({
                "severity": "medium",
                "category": "Calculation Complexity",
                "title": f"Complex calculated field: '{cf['name']}'",
                "detail": f"Uses {', '.join(hits)}. Heavily nested LOD or table calc expressions slow render times.",
                "fix": "Simplify or push the logic to the data source / dbt model instead.",
            })

    # Too many calculated fields
    if len(data["calculated_fields"]) > 20:
        issues.append({
            "severity": "medium",
            "category": "Maintainability",
            "title": f"{len(data['calculated_fields'])} calculated fields in workbook",
            "detail": "Large numbers of calculated fields are hard to maintain and often contain duplicates.",
            "fix": "Audit for unused or duplicate fields. Move business logic upstream to your data model.",
        })

    # Crowded dashboards
    for db in data["dashboards"]:
        if db["zone_count"] > 10:
            issues.append({
                "severity": "high",
                "category": "UX",
                "title": f"Dashboard '{db['name']}' has {db['zone_count']} zones",
                "detail": "Overcrowded dashboards overwhelm users and slow rendering.",
                "fix": "Split into focused dashboards or use tab navigation.",
            })

    # No extracts at all
    if data["data_sources"] and not data["extracts"]:
        issues.append({
            "severity": "high",
            "category": "Performance",
            "title": "No extracts — all connections are live",
            "detail": "Every user interaction hits the source database directly. This causes slow load times at scale.",
            "fix": "Set up scheduled extract refreshes for non-real-time data sources.",
        })

    # Many worksheets
    if len(data["worksheets"]) > 20:
        issues.append({
            "severity": "low",
            "category": "Maintainability",
            "title": f"Workbook has {len(data['worksheets'])} worksheets",
            "detail": "Large workbooks are slow to open and difficult to maintain.",
            "fix": "Archive unused sheets and split large workbooks by subject area.",
        })

    return issues
