import zipfile
import json
import re
import io

KNOWN_VISUALS = {
    "barChart", "lineChart", "card", "slicer", "table", "matrix",
    "pieChart", "funnel", "columnChart", "donutChart", "scatterChart",
    "areaChart", "ribbonChart", "waterfallChart", "treemap", "gauge",
    "kpi", "multiRowCard", "image", "textbox", "shape", "actionButton",
    "arcGISMap", "filledMap", "map", "clusteredBarChart",
    "clusteredColumnChart", "tableEx", "pivotTable", "cardNew",
    "stackedBarChart", "stackedColumnChart", "hundredPercentStackedBarChart",
    "hundredPercentStackedColumnChart", "lineClusteredColumnComboChart",
    "lineStackedColumnComboChart", "realTimeLineChart", "decompositionTreeVisual",
    "keyDriversVisual", "qnaVisual", "smartNarrativeVisual", "xVizBulletChart",
    "",
}

SUSPECT_NAME_PATTERNS = re.compile(
    r'^(dummy|test|temp|old|copy|new|delete|unused|placeholder|draft|backup|sample)',
    re.IGNORECASE
)


def parse_pbix(file_bytes: bytes) -> dict:
    results = {
        "tool": "powerbi",
        "pages": [],
        "measures": [],
        "tables": [],
        "relationships": [],
        "visuals": [],
        "fields_used": set(),
        "custom_visuals": set(),
        "implicit_measures": [],
        "suspect_measures": [],
        "issues": [],
    }

    try:
        zf = zipfile.ZipFile(io.BytesIO(file_bytes))
        names = zf.namelist()

        # --- Layout (pages + visuals + fields) ---
        layout_files = [n for n in names if n == "Report/Layout" or n.startswith("Report/Layout")]
        for lf in layout_files:
            try:
                raw = zf.read(lf).decode("utf-16-le", errors="ignore")
                layout = json.loads(raw)
                _extract_layout(layout, results)
            except Exception:
                pass

        # --- Table names from DiagramLayout (works even with binary DataModel) ---
        if "DiagramLayout" in names:
            try:
                raw = zf.read("DiagramLayout").decode("utf-16-le", errors="ignore")
                diagram = json.loads(raw)
                for diag in diagram.get("diagrams", []):
                    for node in diag.get("nodes", []):
                        idx = node.get("nodeIndex", "")
                        parts = idx.split(" ", 1)
                        if len(parts) == 2 and parts[1]:
                            results["tables"].append(parts[1])
            except Exception:
                pass

        # --- Data model JSON (older format only) ---
        has_binary_model = "DataModel" in names and "DataModelSchema" not in names
        if has_binary_model:
            results["binary_model"] = True

        for mf in [n for n in names if "DataModelSchema" in n]:
            try:
                raw = zf.read(mf)
                for encoding in ("utf-16-le", "utf-8"):
                    try:
                        model = json.loads(raw.decode(encoding, errors="ignore"))
                        _extract_model(model, results)
                        break
                    except Exception:
                        continue
            except Exception:
                pass

    except Exception as e:
        results["parse_error"] = str(e)

    results["fields_used"] = list(results["fields_used"])
    results["custom_visuals"] = list(results["custom_visuals"])
    results["issues"] = _run_powerbi_checks(results)
    return results


def _extract_layout(layout: dict, results: dict):
    for section in layout.get("sections", []):
        page_name = section.get("displayName", "Unnamed Page")
        results["pages"].append(page_name)
        for vc in section.get("visualContainers", []):
            try:
                cfg = json.loads(vc.get("config", "{}"))
                sv = cfg.get("singleVisual", {})
                vtype = sv.get("visualType", "")

                results["visuals"].append({"page": page_name, "type": vtype})

                if vtype and vtype not in KNOWN_VISUALS:
                    results["custom_visuals"].add(vtype)

                # Extract field references from projections
                for proj in sv.get("projections", {}).values():
                    for p in proj:
                        qref = p.get("queryRef", "")
                        if qref:
                            results["fields_used"].add(qref)
                            # Detect implicit aggregations e.g. Sum(Table.Column)
                            if re.match(r'^(Sum|Count|Average|Min|Max)\(', qref, re.IGNORECASE):
                                results["implicit_measures"].append(qref)

            except Exception:
                pass


def _extract_model(model: dict, results: dict):
    model_data = model.get("model", model)
    for table in model_data.get("tables", []):
        table_name = table.get("name", "Unknown")
        if table_name not in results["tables"]:
            results["tables"].append(table_name)
        for measure in table.get("measures", []):
            name = measure.get("name", "")
            expr = measure.get("expression", "")
            results["measures"].append({"name": name, "expression": expr, "table": table_name})
            if SUSPECT_NAME_PATTERNS.match(name):
                results["suspect_measures"].append(name)
    for rel in model_data.get("relationships", []):
        results["relationships"].append({
            "from": rel.get("fromTable"),
            "to": rel.get("toTable"),
            "active": rel.get("isActive", True),
        })


def _run_powerbi_checks(data: dict) -> list:
    issues = []

    # --- Visual checks (work on all files) ---
    for page in data["pages"]:
        page_visuals = [v for v in data["visuals"] if v["page"] == page]
        if len(page_visuals) > 8:
            issues.append({
                "severity": "high",
                "category": "Performance",
                "title": f"Too many visuals on '{page}'",
                "detail": f"{len(page_visuals)} visuals found. More than 8 visuals per page slows render time significantly.",
                "fix": "Split into multiple focused pages or remove low-value visuals.",
            })

    # Custom visuals
    custom = [v for v in data["custom_visuals"] if v]
    if custom:
        issues.append({
            "severity": "high",
            "category": "Security & Performance",
            "title": f"{len(custom)} unverified custom visual(s) detected",
            "detail": f"Custom visuals are not certified by Microsoft and can introduce security risks or slow load times: {', '.join(custom[:3])}.",
            "fix": "Replace with certified Microsoft visuals where possible, or verify these are from a trusted publisher.",
        })

    # Implicit measures (fields dragged in raw instead of proper DAX)
    if data["implicit_measures"]:
        unique_implicit = list(set(data["implicit_measures"]))[:5]
        issues.append({
            "severity": "high",
            "category": "Best Practice",
            "title": f"{len(data['implicit_measures'])} implicit measure(s) — raw columns used instead of DAX",
            "detail": f"Fields like {', '.join(unique_implicit[:3])} are aggregated directly in visuals. This causes inconsistent metrics across the report.",
            "fix": "Create explicit DAX measures for all KPIs to ensure consistency and reusability.",
        })

    # Suspect measure names
    if data["suspect_measures"]:
        issues.append({
            "severity": "medium",
            "category": "Data Quality",
            "title": f"Suspicious measure names found: {', '.join(data['suspect_measures'][:5])}",
            "detail": "Measures named 'Dummy', 'Test', 'Old', 'Temp' etc. suggest leftover development artefacts in a production report.",
            "fix": "Remove or rename all placeholder/test measures before sharing with stakeholders.",
        })

    # Many pages
    if len(data["pages"]) > 10:
        issues.append({
            "severity": "low",
            "category": "UX",
            "title": f"Report has {len(data['pages'])} pages",
            "detail": "Too many pages makes navigation hard for end users.",
            "fix": "Group related pages or use bookmarks/buttons for navigation instead.",
        })

    # --- Model checks (only when DataModelSchema available) ---
    complex_funcs = ["CALCULATE", "FILTER", "ALL", "ALLEXCEPT", "SUMX", "AVERAGEX"]
    for m in data["measures"]:
        expr = m.get("expression", "")
        hits = [f for f in complex_funcs if f in expr.upper()]
        if len(hits) >= 3:
            issues.append({
                "severity": "medium",
                "category": "DAX Complexity",
                "title": f"Complex DAX in measure '{m['name']}'",
                "detail": f"Uses {', '.join(hits)} — nested iterator functions can cause slow queries.",
                "fix": "Consider breaking into intermediate measures or using variables (VAR).",
            })

    inactive = [r for r in data["relationships"] if not r.get("active", True)]
    if inactive:
        issues.append({
            "severity": "medium",
            "category": "Data Model",
            "title": f"{len(inactive)} inactive relationship(s) found",
            "detail": "Inactive relationships are ignored by default and can cause confusion or silent errors.",
            "fix": "Activate needed relationships or remove unused ones.",
        })

    if len(data["tables"]) > 15:
        issues.append({
            "severity": "low",
            "category": "Data Model",
            "title": f"Large model: {len(data['tables'])} tables",
            "detail": "Models with many tables are harder to maintain and can impact query performance.",
            "fix": "Review if all tables are needed. Consider consolidating lookup tables.",
        })

    return issues
