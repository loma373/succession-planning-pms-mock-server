"""Succession Navigator candidate scoring.

Self-contained and standard-library only, so it can be pasted into a Purple Fabric
Custom tool as-is. The mock API imports the same file, so both always agree.

Input: the JSON returned by GET /roles/{role_id}/candidates (a dict, or that dict as a
JSON string). Output: a dict with every candidate's fit score, readiness band, gaps and a
plain-English explanation, ranked best first.

Method (also described in the Talent & Succession Policy document):
  1. KPI: last 3 years, corrected for lenient or strict managers (the manager's team
     average versus the company average that year), weighted towards recent years
     (20/30/50), then nudged by the trend (rising adds, falling subtracts, max 0.3).
  2. Competencies: each one below target loses fit in proportion to the gap.
  3. Experience: total years and years leading people versus the role's minimums.
  4. Skills: share of the role's required skills the candidate has.
  5. Potential: High / Medium / Low.
  Weighted into a 0-100 fit score, then banded. Each person is also placed on the 9-box
  grid: performance (effective KPI: High >= 4.0, Medium >= 3.5, else Low) x potential. Aspiration is not part of the score: it is
  reported separately, so HR knows whether to approach the person.
"""

import json

RECENCY_WEIGHTS = (0.2, 0.3, 0.5)
TREND_FACTOR = 0.5
TREND_CAP = 0.3
MIN_TEAM_FOR_CALIBRATION = 3
COMPETENCY_GAP_SCALE = 1.5
POTENTIAL_FIT = {"High": 1.0, "Medium": 0.6, "Low": 0.25}
KPI_FLOOR = 3.0

# 9-box grid: performance (calibrated, trend-adjusted KPI) x potential (talent review rating).
NINE_BOX_PERFORMANCE = ((4.0, "High"), (3.5, "Medium"), (float("-inf"), "Low"))
NINE_BOX_LABELS = {
    ("High", "High"): (9, "Future leader"),
    ("High", "Medium"): (8, "High performer"),
    ("High", "Low"): (6, "Trusted professional"),
    ("Medium", "High"): (7, "High potential"),
    ("Medium", "Medium"): (5, "Core player"),
    ("Medium", "Low"): (3, "Effective contributor"),
    ("Low", "High"): (4, "Rough diamond"),
    ("Low", "Medium"): (2, "Inconsistent performer"),
    ("Low", "Low"): (1, "Under-performer"),
}


def _clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def _kpi_component(cand, calibration, min_kpi):
    history = sorted(cand["kpi_history"], key=lambda h: h["year"])
    last3 = history[-3:]
    company = calibration["company_avg_by_year"]
    managers = calibration["manager_avg_by_year"]
    team_sizes = calibration.get("manager_team_size", {})

    adjusted, raw = [], []
    for h in last3:
        year = str(h["year"])
        score = h["overall_kpi"]
        raw.append(score)
        mgr = h.get("manager_id")
        shift = 0.0
        if mgr and team_sizes.get(mgr, 0) >= MIN_TEAM_FOR_CALIBRATION:
            mgr_avg = managers.get(mgr, {}).get(year)
            comp_avg = company.get(year)
            if mgr_avg is not None and comp_avg is not None:
                shift = mgr_avg - comp_avg
        adjusted.append(score - shift)

    def effective(values):
        weights = RECENCY_WEIGHTS[-len(values):]
        total_w = sum(weights)
        recency = sum(v * w for v, w in zip(values, weights)) / total_w
        slope = (values[-1] - values[0]) / max(1, len(values) - 1)
        trend = max(-TREND_CAP, min(TREND_CAP, slope * TREND_FACTOR))
        return recency, slope, recency + trend

    recency, slope, eff = effective(adjusted)
    _, _, eff_raw = effective(raw)
    fit = _clamp((eff - KPI_FLOOR) / (min_kpi - KPI_FLOOR))
    all_years_avg = sum(h["overall_kpi"] for h in history) / len(history)
    return {
        "fit": fit,
        "effective_kpi": round(eff, 2),
        "effective_kpi_without_calibration": round(eff_raw, 2),
        "calibration_shift": round((sum(raw) - sum(adjusted)) / len(raw), 2),
        "trend_per_year": round(slope, 2),
        "trend": "rising" if slope > 0.1 else "falling" if slope < -0.1 else "steady",
        "average_all_years": round(all_years_avg, 2),
    }


def _competency_component(cand, targets):
    fits, gaps = [], []
    for name, target in targets.items():
        rating = cand["competencies"].get(name, 0)
        gap = max(0.0, target - rating)
        fits.append(_clamp(1 - gap / COMPETENCY_GAP_SCALE))
        if gap > 0:
            gaps.append({"competency": name, "current": rating, "target": target, "gap": round(gap, 1)})
    gaps.sort(key=lambda g: -g["gap"])
    return {"fit": sum(fits) / len(fits) if fits else 1.0, "gaps": gaps}


def _experience_component(cand, profile):
    years = _clamp(cand["years_total_experience"] / profile["min_years_experience"])
    leading = _clamp(cand["years_leading_people"] / profile["min_years_leading"])
    gaps = []
    def yrs(n):
        return f"{n} year" if n == 1 else f"{n} years"
    if cand["years_total_experience"] < profile["min_years_experience"]:
        gaps.append(f"{yrs(cand['years_total_experience'])} of experience vs {profile['min_years_experience']} needed")
    if cand["years_leading_people"] < profile["min_years_leading"]:
        gaps.append(f"{yrs(cand['years_leading_people'])} leading people vs {profile['min_years_leading']} needed")
    return {"fit": 0.5 * years + 0.5 * leading, "gaps": gaps}


def _skills_component(cand, required):
    have = {s["skill"] for s in cand.get("skills", [])}
    missing = [s for s in required if s not in have]
    fit = (len(required) - len(missing)) / len(required) if required else 1.0
    return {"fit": fit, "missing": missing}


def nine_box(effective_kpi, potential):
    """Places a person on the 9-box grid. Box 9 is top right (high performance, high potential)."""
    performance = next(level for cutoff, level in NINE_BOX_PERFORMANCE if effective_kpi >= cutoff)
    potential = potential if potential in ("High", "Medium", "Low") else "Low"
    box, label = NINE_BOX_LABELS[(performance, potential)]
    return {"performance": performance, "potential": potential, "box": box, "label": label}


def _planner_query(cand, target_title, comp, exp, skills):
    """One line with everything the Development_Planner agent needs (its only input is a Query)."""
    gaps = [f"{g['competency']} {g['current']} vs {g['target']}" for g in comp["gaps"]] + exp["gaps"]
    if skills["missing"]:
        gaps.append("missing skills: " + ", ".join(skills["missing"]))
    return (f"Candidate: {cand['name']}; current role: {cand['current_role']}; target role: {target_title}; "
            f"gaps: {'; '.join(gaps) if gaps else 'none'}")


def _band(score, bands):
    if score >= bands["ready_now"]:
        return "Ready now"
    if score >= bands["ready_soon"]:
        return "Ready in 6-12 months"
    return "Ready in 1-2+ years"


def _explain(name, kpi, comp, exp, skills, potential, aspiration, band):
    parts = []
    if kpi["trend"] == "rising":
        parts.append(f"KPI rising ({kpi['trend_per_year']:+.2f}/year)")
    elif kpi["trend"] == "falling":
        parts.append(f"KPI falling ({kpi['trend_per_year']:+.2f}/year) despite a {kpi['average_all_years']} all-years average")
    else:
        parts.append("KPI steady")
    if abs(kpi["calibration_shift"]) >= 0.3:
        direction = "lenient" if kpi["calibration_shift"] > 0 else "strict"
        parts.append(f"ratings adjusted by {-kpi['calibration_shift']:+.2f} for a {direction} manager")
    if comp["gaps"]:
        top = comp["gaps"][0]
        parts.append(f"biggest gap: {top['competency']} ({top['current']} vs {top['target']})")
    else:
        parts.append("meets every competency target")
    if exp["gaps"]:
        parts.append(exp["gaps"][0])
    if skills["missing"]:
        parts.append("missing skills: " + ", ".join(skills["missing"]))
    parts.append(f"potential {potential}")
    text = f"{name}: {band}. " + "; ".join(parts) + "."
    if not aspiration:
        text += " Has said they do not want a senior role, so HR should talk to them before including them."
    return text


def score_candidates(candidates_payload, top_n=5):
    """Score and rank every candidate for one role. Returns a dict (JSON-serialisable)."""
    data = json.loads(candidates_payload) if isinstance(candidates_payload, str) else candidates_payload
    profile = data["profile"]
    weights = profile["weights"]
    calibration = data["calibration"]

    results = []
    for cand in data["candidates"]:
        kpi = _kpi_component(cand, calibration, profile["min_kpi"])
        comp = _competency_component(cand, profile["competency_targets"])
        exp = _experience_component(cand, profile)
        skills = _skills_component(cand, profile["required_skills"])
        pot_fit = POTENTIAL_FIT.get(cand["potential"], 0.25)
        score = 100 * (
            weights["kpi"] * kpi["fit"]
            + weights["competencies"] * comp["fit"]
            + weights["experience"] * exp["fit"]
            + weights["skills"] * skills["fit"]
            + weights["potential"] * pot_fit
        )
        score = round(score, 1)
        band = _band(score, profile["bands"])
        aspiration = bool(cand.get("aspiration_senior_role"))
        results.append({
            "emp_id": cand["emp_id"],
            "name": cand["name"],
            "current_role": cand["current_role"],
            "grade": cand["grade"],
            "fit_score": score,
            "band": band,
            "wants_senior_role": aspiration,
            "breakdown": {
                "kpi": round(100 * weights["kpi"] * kpi["fit"], 1),
                "competencies": round(100 * weights["competencies"] * comp["fit"], 1),
                "experience": round(100 * weights["experience"] * exp["fit"], 1),
                "skills": round(100 * weights["skills"] * skills["fit"], 1),
                "potential": round(100 * weights["potential"] * pot_fit, 1),
            },
            "kpi": kpi,
            "competency_gaps": comp["gaps"],
            "experience_gaps": exp["gaps"],
            "missing_skills": skills["missing"],
            "potential": cand["potential"],
            "nine_box": nine_box(kpi["effective_kpi"], cand["potential"]),
            "planner_query": _planner_query(cand, profile["title"], comp, exp, skills),
            "explanation": _explain(cand["name"], kpi, comp, exp, skills, cand["potential"], aspiration, band),
        })

    results.sort(key=lambda r: -r["fit_score"])
    interested = [r for r in results if r["wants_senior_role"]]
    grid = {}
    for r in results:
        cell = f"{r['nine_box']['box']} {r['nine_box']['label']} ({r['nine_box']['performance']} performance, {r['nine_box']['potential']} potential)"
        grid.setdefault(cell, []).append(r["name"])
    needs_dev = (not any(r["band"] == "Ready now" for r in interested)
                 and any(r["band"] == "Ready in 6-12 months" for r in interested[:top_n]))
    return {
        "role_id": data["role_id"],
        "role_title": profile["title"],
        "weights": weights,
        "bands": profile["bands"],
        "ranked": results,
        "shortlist": interested[:top_n],
        "not_interested_but_strong": [r for r in results if not r["wants_senior_role"] and r["band"] == "Ready now"],
        "ready_now_count": sum(1 for r in interested if r["band"] == "Ready now"),
        "ready_soon_count": sum(1 for r in interested if r["band"] == "Ready in 6-12 months"),
        "nine_box_grid": dict(sorted(grid.items(), key=lambda kv: -int(kv[0].split()[0]))),
        # Ready-made text fields for Purple Fabric automation agents, so they copy rather than retype.
        "shortlist_text": "\n".join(
            f"{i}. {r['name']} | fit {r['fit_score']} | {r['band']} | 9-box {r['nine_box']['box']} {r['nine_box']['label']}"
            for i, r in enumerate(interested[:top_n], 1))
            + "".join(f"\nAlso strong but does not want a senior role: {r['name']} (fit {r['fit_score']})"
                      for r in results if not r["wants_senior_role"] and r["band"] == "Ready now"),
        # Development plans are only needed when nobody who wants the role is ready now.
        "needs_development": needs_dev,
        "development_queue": "\n".join(r["planner_query"] for r in interested[:top_n]
                                       if r["band"] == "Ready in 6-12 months") if needs_dev else "",
    }
