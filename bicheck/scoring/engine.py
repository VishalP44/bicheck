"""Converts raw issues into a 0-100 health score with a grade."""

SEVERITY_PENALTY = {"high": 20, "medium": 10, "low": 5}


def calculate_score(issues: list) -> dict:
    penalty = sum(SEVERITY_PENALTY.get(i.get("severity", "low"), 5) for i in issues)
    score = max(0, 100 - penalty)

    if score >= 85:
        grade, label, color = "A", "Excellent", "#22c55e"
    elif score >= 70:
        grade, label, color = "B", "Good", "#84cc16"
    elif score >= 50:
        grade, label, color = "C", "Needs Work", "#f59e0b"
    else:
        grade, label, color = "D", "Critical Issues", "#ef4444"

    high = [i for i in issues if i["severity"] == "high"]
    medium = [i for i in issues if i["severity"] == "medium"]
    low = [i for i in issues if i["severity"] == "low"]

    return {
        "score": score,
        "grade": grade,
        "label": label,
        "color": color,
        "total_issues": len(issues),
        "high": len(high),
        "medium": len(medium),
        "low": len(low),
        "top_issues": issues[:3],  # teaser for free tier
        "all_issues": issues,
    }
