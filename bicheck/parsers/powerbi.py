import zipfile
import json
import re
from pathlib import Path


def parse_pbix(file_bytes: bytes) -> dict:
    """Extract audit data from a .pbix file (which is a ZIP archive)."""
    results = {
        "tool": "powerbi",
        "pages": [],
        "measures": [],
        "tables": [],
        "relationships": [],
        "visuals": [],
        "issues": [],
    }

    try:
        import io
        zf = zipfile.ZipFile(io.BytesIO(file_bytes))
        names = zf.namelist()

        # --- Layout (pages + visuals) ---
        layout_files = [n for n in names if "Report/Layout" in n or n == "Report/Layout"]
        for lf in layout_files:
            try:
                raw = zf.read(lf).decode("utf-16-le", errors="ignore")
                layout = json.loads(raw)
                sections = layout.get("sections", [])
                for section in sections:
                    page_name = section.get("displayName", "Unnamed Page")
                    visual_containers = section.get("visualContainers", [])
                    results["pages"].append(page_name)
                    for vc in visual_containers:
                        try:
                            cfg = json.loads(vc.get("config", "{}"))
                            visual_type = (
                                cfg.get("singleVisual", {})
                                .get("visualType", "unknown")
                            )
                            results["visuals"].append({
                                "page": page_name,
                                "type": visual_type,
                            })
                        except Exception:
                            pass
            except Exception:
                pass

        # --- Data model (tables, measures, relationships) ---
        # Newer .pbix files use binary "DataModel" (VertiPaq/ABF format)
        # Older ones use "DataModelSchema" (JSON). We can only parse JSON.
        has_binary_model = "DataModel" in names and "DataModelSchema" not in names
        if has_binary_model:
            results["binary_model"] = True

        model_files = [n for n in names if "DataModelSchema" in n]
        for mf in model_files:
            try:
                raw = zf.read(mf)
                for encoding in ("utf-16-le", "utf-8"):
                    try:
                        text = raw.decode(encoding, errors="ignore")
                        model = json.loads(text)
                        _extract_model(model, results)
                        break
                    except Exception:
                        continue
            except Exception:
                pass

        # Fallback: scan any JSON-like file for measures
        if not results["measures"] and not has_binary_model:
            for name in names:
                if name.endswith(".json"):
                    try:
                        raw = zf.read(name).decode("utf-8", errors="ignore")
                        data = json.loads(raw)
                        _extract_model(data, results)
                    except Exception:
                        pass

    except Exception as e:
        results["parse_error"] = str(e)

    results["issues"] = _run_powerbi_checks(results)
    return results


def _extract_model(model: dict, results: dict):
    model_data = model.get("model", model)
    for table in model_data.get("tables", []):
        table_name = table.get("name", "Unknown")
        results["tables"].append(table_name)
        for measure in table.get("measures", []):
            results["measures"].append({
                "name": measure.get("name"),
                "expression": measure.get("expression", ""),
                "table": table_name,
            })
    for rel in model_data.get("relationships", []):
        results["relationships"].append({
            "from": rel.get("fromTable"),
            "to": rel.get("toTable"),
            "active": rel.get("isActive", True),
        })


def _run_powerbi_checks(data: dict) -> list:
    issues = []

    # Visuals per page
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

    # Measures with complex nested DAX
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

    # Inactive relationships
    inactive = [r for r in data["relationships"] if not r.get("active", True)]
    if inactive:
        issues.append({
            "severity": "medium",
            "category": "Data Model",
            "title": f"{len(inactive)} inactive relationship(s) found",
            "detail": "Inactive relationships are ignored by default and can cause confusion or silent errors.",
            "fix": "Activate needed relationships or remove unused ones.",
        })

    # Large number of tables
    if len(data["tables"]) > 15:
        issues.append({
            "severity": "low",
            "category": "Data Model",
            "title": f"Large model: {len(data['tables'])} tables",
            "detail": "Models with many tables are harder to maintain and can impact query performance.",
            "fix": "Review if all tables are needed. Consider consolidating lookup tables.",
        })

    # No measures at all
    if not data["measures"] and data["tables"]:
        issues.append({
            "severity": "high",
            "category": "Best Practice",
            "title": "No measures found in the model",
            "detail": "All calculations appear to be implicit or in visuals directly. This leads to inconsistent metrics.",
            "fix": "Create explicit measures for all KPIs to ensure consistency across reports.",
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

    return issues
