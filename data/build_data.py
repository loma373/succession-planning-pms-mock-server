"""Generates the mock Performance Management System data (all names and numbers are fake).

Run:  python3 data/build_data.py
Writes employees.json, kpi_history.json, roles.json, role_profiles.json,
resignations.json and courses.json into this folder.

Sales Operations is hand-written so the demo tells a story (Priya, Arjun, Meera, Karan).
Engineering and Finance are generated from a fixed random seed.
"""

import json
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent
YEARS = [2021, 2022, 2023, 2024, 2025]
COMPETENCIES = ["Leadership", "Stakeholder Management", "Strategic Thinking",
                "People Development", "Domain Expertise", "Decision Making"]

employees, kpis = [], []


def add(emp_id, name, role, grade, dept, manager, joined, years_exp, years_role, years_lead,
        team_size, potential, aspiration, comps, skills, kpi_by_year, location="Bengaluru",
        mobility=True, target_role=None):
    employees.append({
        "emp_id": emp_id, "name": name, "current_role": role, "grade": grade, "department": dept,
        "location": location, "date_of_joining": joined, "years_total_experience": years_exp,
        "years_in_role": years_role, "years_leading_people": years_lead, "team_size_managed": team_size,
        "manager_id": manager, "potential": potential, "aspiration_senior_role": aspiration,
        "target_role": target_role if aspiration else None, "mobility": mobility,
        "competencies": dict(zip(COMPETENCIES, comps)),
        "skills": [{"skill": s, "level": lvl} for s, lvl in skills],
    })
    for year, score in zip(YEARS[-len(kpi_by_year):], kpi_by_year):
        kpis.append({"emp_id": emp_id, "year": year, "overall_kpi": score, "manager_id": manager})


SO = "Sales Operations"
HSO = "Head of Sales Operations"
# Leadership
add("E001", "Rahul Mehta", HSO, "L7", SO, None, "2014-06-02", 18, 6, 10, 12, "High", True,
    [4.5, 4.5, 4.5, 4.5, 4.5, 4.5], [("CRM Analytics", "Expert"), ("Sales Forecasting", "Expert"), ("Budgeting", "Expert")],
    [4.3, 4.4, 4.5, 4.4, 4.5])
add("E002", "Anita Desai", "Senior Manager, Sales Operations", "L6", SO, "E001", "2016-03-14", 13, 4, 5, 5, "Low", True,
    [3.5, 3.5, 3.0, 3.5, 4.0, 3.5], [("CRM Analytics", "Advanced"), ("Sales Forecasting", "Advanced")],
    [3.7, 3.6, 3.7, 3.6, 3.7], target_role=HSO)
add("E003", "Sunil Kapoor", "Senior Manager, Sales Planning", "L6", SO, "E001", "2017-08-21", 12, 3, 4, 4, "Medium", True,
    [3.5, 3.0, 3.5, 3.0, 3.5, 3.0], [("Sales Forecasting", "Advanced"), ("Budgeting", "Intermediate")],
    [3.4, 3.5, 3.3, 3.4, 3.4], target_role=HSO)
add("E004", "Arjun Nair", "Senior Manager, Key Accounts", "L6", SO, "E001", "2015-01-12", 11, 4, 4, 6, "High", False,
    [4.5, 4.5, 4.0, 4.0, 4.5, 4.0], [("CRM Analytics", "Expert"), ("Sales Forecasting", "Expert"), ("Budgeting", "Advanced")],
    [4.2, 4.3, 4.4, 4.5, 4.5], mobility=False)
# Anita's team (a typical rater)
add("E005", "Priya Sharma", "Manager, Sales Analytics", "L5", SO, "E002", "2018-07-02", 9, 3, 1, 4, "High", True,
    [3.5, 3.0, 3.5, 3.5, 4.5, 3.0], [("CRM Analytics", "Expert")],
    [3.3, 3.4, 3.6, 3.9, 4.2], target_role=HSO)
add("E006", "Meera Iyer", "Manager, Channel Operations", "L5", SO, "E002", "2016-11-07", 10, 5, 3, 5, "Medium", True,
    [4.0, 3.0, 3.5, 3.5, 4.0, 3.5], [("CRM Analytics", "Advanced"), ("Sales Forecasting", "Advanced")],
    [4.7, 4.6, 4.5, 4.0, 3.4], target_role=HSO)
add("E007", "Neha Gupta", "Manager, Sales Enablement", "L5", SO, "E002", "2019-02-18", 7, 2, 1, 3, "Medium", True,
    [3.0, 3.0, 3.0, 3.5, 3.5, 3.0], [("CRM Analytics", "Intermediate")],
    [3.4, 3.5, 3.5], target_role=HSO)
add("E008", "Vikram Rao", "Senior Analyst, Sales Ops", "L4", SO, "E002", "2021-05-10", 5, 3, 0, 0, "Medium", True,
    [2.5, 3.0, 2.5, 2.5, 3.5, 3.0], [("CRM Analytics", "Advanced")],
    [3.3, 3.5, 3.4, 3.6, 3.5])
# Sunil's team (a lenient rater: everyone scores high)
add("E009", "Karan Malhotra", "Manager, Sales Planning", "L5", SO, "E003", "2019-09-02", 7, 3, 1, 3, "Medium", True,
    [3.5, 3.5, 3.0, 3.0, 3.5, 3.0], [("Sales Forecasting", "Advanced")],
    [4.5, 4.6, 4.6, 4.7, 4.8], target_role=HSO)
add("E010", "Deepak Joshi", "Manager, Territory Planning", "L5", SO, "E003", "2018-04-16", 8, 4, 2, 3, "Low", True,
    [3.0, 3.0, 3.0, 3.0, 3.5, 3.0], [("Sales Forecasting", "Intermediate")],
    [4.4, 4.5, 4.5, 4.6, 4.5], target_role=HSO)
add("E011", "Sneha Kulkarni", "Senior Analyst, Planning", "L4", SO, "E003", "2020-10-05", 5, 4, 0, 0, "Medium", False,
    [2.5, 3.0, 3.0, 2.5, 3.5, 3.0], [("Sales Forecasting", "Intermediate")],
    [4.4, 4.6, 4.5, 4.7, 4.6])
add("E012", "Rohan Bhat", "Analyst, Planning", "L4", SO, "E003", "2022-06-20", 3, 3, 0, 0, "Medium", True,
    [2.5, 2.5, 2.5, 2.5, 3.0, 2.5], [],
    [4.5, 4.6, 4.7])

# Engineering and Finance: generated
rng = random.Random(20261204)
FIRST = ["Aditya", "Kavya", "Ishaan", "Pooja", "Siddharth", "Ananya", "Rajesh", "Divya", "Manish", "Shreya",
         "Gaurav", "Lakshmi", "Nikhil", "Ritu", "Harish", "Tanvi", "Varun", "Swati", "Abhishek", "Nandini",
         "Kunal", "Aparna", "Mohit", "Pallavi", "Sameer", "Bhavna", "Tarun", "Jyoti"]
LAST = ["Verma", "Reddy", "Pillai", "Banerjee", "Chopra", "Menon", "Saxena", "Shetty", "Agarwal", "Naidu",
        "Dutta", "Hegde", "Sinha", "Krishnan"]
names = [f"{f} {l}" for f, l in zip(FIRST, rng.sample(LAST * 2, len(FIRST)))]

DEPTS = [
    ("Engineering", "E1", "Engineering Manager, Platform",
     ["System Design", "Cloud Architecture", "Budgeting"], ["Pune", "Bengaluru"]),
    ("Finance", "F1", "Finance Controller",
     ["IFRS Reporting", "Financial Planning", "Audit Management"], ["Mumbai", "Bengaluru"]),
]
name_iter = iter(names)
counter = 13
for dept, prefix, head_title, dept_skills, cities in DEPTS:
    head_id = f"E{counter:03d}"; counter += 1
    add(head_id, next(name_iter), head_title, "L7", dept, None, "2013-04-01", 17, 5, 9, 12, "High", True,
        [4.5] * 6, [(s, "Expert") for s in dept_skills], [4.3, 4.4, 4.4, 4.5, 4.4], location=cities[0])
    leads = []
    for i in range(2):
        lid = f"E{counter:03d}"; counter += 1
        leads.append(lid)
        base = rng.uniform(3.4, 4.1)
        add(lid, next(name_iter), f"Senior Manager, {dept}", "L6", dept, head_id, f"201{5+i}-0{3+i}-01",
            rng.randint(11, 14), rng.randint(2, 5), rng.randint(3, 6), rng.randint(4, 7),
            rng.choice(["High", "Medium", "Low"]), rng.random() > 0.3,
            [round(rng.uniform(3.0, 4.5) * 2) / 2 for _ in COMPETENCIES],
            [(s, "Advanced") for s in rng.sample(dept_skills, 2)],
            [round(min(5, max(2.5, base + rng.uniform(-0.3, 0.3))), 1) for _ in YEARS],
            location=rng.choice(cities), target_role=head_title)
    for i in range(10):
        eid = f"E{counter:03d}"; counter += 1
        grade = "L5" if i < 5 else "L4"
        base = rng.uniform(3.0, 4.3)
        drift = rng.uniform(-0.15, 0.15)
        n_years = rng.randint(3, 5)
        add(eid, next(name_iter), ("Manager, " if grade == "L5" else "Senior Specialist, ") + dept, grade, dept,
            leads[i % 2], f"20{18 + (5 - n_years)}-0{rng.randint(1, 9)}-15",
            rng.randint(5, 10) if grade == "L5" else rng.randint(3, 6), rng.randint(1, 4),
            rng.randint(1, 3) if grade == "L5" else 0, rng.randint(2, 5) if grade == "L5" else 0,
            rng.choice(["High", "Medium", "Medium", "Low"]), rng.random() > 0.25,
            [round(rng.uniform(2.5, 4.0) * 2) / 2 for _ in COMPETENCIES],
            [(s, rng.choice(["Intermediate", "Advanced"])) for s in rng.sample(dept_skills, rng.randint(1, 2))],
            [round(min(5, max(2.5, base + drift * k + rng.uniform(-0.2, 0.2))), 1) for k in range(n_years)],
            location=rng.choice(cities), target_role=head_title)

heads = {e["department"]: e["emp_id"] for e in employees if e["grade"] == "L7"}
roles = [
    {"role_id": "R1", "title": HSO, "department": SO, "grade": "L7", "incumbent_emp_id": heads[SO],
     "criticality": "High", "status": "Notice"},
    {"role_id": "R2", "title": "Engineering Manager, Platform", "department": "Engineering", "grade": "L7",
     "incumbent_emp_id": heads["Engineering"], "criticality": "High", "status": "Active"},
    {"role_id": "R3", "title": "Finance Controller", "department": "Finance", "grade": "L7",
     "incumbent_emp_id": heads["Finance"], "criticality": "Medium", "status": "Active"},
]
WEIGHTS = {"kpi": 0.35, "competencies": 0.30, "experience": 0.15, "skills": 0.10, "potential": 0.10}
BANDS = {"ready_now": 85, "ready_soon": 65}
profiles = {
    "R1": {"role_id": "R1", "title": HSO, "min_kpi": 4.0,
           "competency_targets": {"Leadership": 4.0, "Stakeholder Management": 4.0, "Strategic Thinking": 3.5,
                                  "People Development": 3.5, "Domain Expertise": 4.0, "Decision Making": 3.5},
           "min_years_experience": 8, "min_years_leading": 3,
           "required_skills": ["CRM Analytics", "Sales Forecasting", "Budgeting"],
           "eligible_grades": ["L5", "L6"], "weights": WEIGHTS, "bands": BANDS},
    "R2": {"role_id": "R2", "title": "Engineering Manager, Platform", "min_kpi": 4.0,
           "competency_targets": {"Leadership": 4.0, "Stakeholder Management": 3.5, "Strategic Thinking": 4.0,
                                  "People Development": 4.0, "Domain Expertise": 4.0, "Decision Making": 3.5},
           "min_years_experience": 9, "min_years_leading": 3,
           "required_skills": ["System Design", "Cloud Architecture", "Budgeting"],
           "eligible_grades": ["L5", "L6"], "weights": WEIGHTS, "bands": BANDS},
    "R3": {"role_id": "R3", "title": "Finance Controller", "min_kpi": 3.9,
           "competency_targets": {"Leadership": 3.5, "Stakeholder Management": 4.0, "Strategic Thinking": 3.5,
                                  "People Development": 3.5, "Domain Expertise": 4.5, "Decision Making": 4.0},
           "min_years_experience": 10, "min_years_leading": 3,
           "required_skills": ["IFRS Reporting", "Financial Planning", "Audit Management"],
           "eligible_grades": ["L5", "L6"], "weights": WEIGHTS, "bands": BANDS},
}
resignations = [{"departing_emp_id": "E001", "role_id": "R1", "resignation_date": "2026-11-20",
                 "last_working_day": "2027-02-19"}]

C = "course"; M = "mentoring"; S = "stretch"
courses = [
    ("C01", "Influencing Without Authority", "Stakeholder Management", "Intermediate", 4, "Virtual cohort", C),
    ("C02", "Executive Stakeholder Management", "Stakeholder Management", "Advanced", 6, "Classroom + coaching", C),
    ("C03", "Leading Leaders", "Leadership", "Advanced", 8, "Blended", C),
    ("C04", "First-Time People Manager", "Leadership", "Foundation", 4, "Virtual cohort", C),
    ("C05", "Strategic Thinking for Managers", "Strategic Thinking", "Intermediate", 5, "Blended", C),
    ("C06", "Business Strategy Simulation", "Strategic Thinking", "Advanced", 3, "Workshop", C),
    ("C07", "Coaching Skills for Leaders", "People Development", "Intermediate", 4, "Virtual cohort", C),
    ("C08", "Building High-Performing Teams", "People Development", "Advanced", 6, "Blended", C),
    ("C09", "Data-Driven Decision Making", "Decision Making", "Intermediate", 3, "Self-paced", C),
    ("C10", "Decision Making Under Uncertainty", "Decision Making", "Advanced", 4, "Workshop", C),
    ("C11", "Budgeting and Financial Acumen for Managers", "Budgeting", "Intermediate", 4, "Self-paced", C),
    ("C12", "Advanced Sales Forecasting", "Sales Forecasting", "Advanced", 4, "Self-paced", C),
    ("C13", "CRM Analytics Masterclass", "CRM Analytics", "Advanced", 3, "Self-paced", C),
    ("C14", "Executive Presence and Communication", "Stakeholder Management", "Advanced", 4, "Coaching", C),
    ("C15", "Managing Managers", "Leadership", "Intermediate", 5, "Blended", C),
    ("C16", "Cloud Architecture Leadership", "Cloud Architecture", "Advanced", 6, "Blended", C),
    ("C17", "System Design at Scale", "System Design", "Advanced", 6, "Workshop", C),
    ("C18", "IFRS Update for Controllers", "IFRS Reporting", "Advanced", 3, "Classroom", C),
    ("C19", "Audit Readiness and Controls", "Audit Management", "Advanced", 4, "Classroom", C),
    ("M01", "Mentoring by the Outgoing Role Holder", "Leadership", "Advanced", 12, "1:1 weekly during notice period", M),
    ("M02", "Executive Sponsor Mentoring", "Strategic Thinking", "Advanced", 12, "1:1 fortnightly", M),
    ("M03", "Peer Learning Circle for New Leaders", "People Development", "Intermediate", 8, "Group, fortnightly", M),
    ("S01", "Lead the Quarterly Business Review", "Stakeholder Management", "Advanced", 12, "Stretch assignment", S),
    ("S02", "Own the Annual Budget Draft", "Budgeting", "Advanced", 8, "Stretch assignment", S),
    ("S03", "Acting Head During Leave Cover", "Leadership", "Advanced", 4, "Stretch assignment", S),
    ("S04", "Own a Key Client Account Escalation", "Decision Making", "Advanced", 8, "Stretch assignment", S),
]
courses = [{"id": c[0], "title": c[1], "builds": c[2], "level": c[3], "duration_weeks": c[4],
            "format": c[5], "type": {"course": "10 - formal learning", "mentoring": "20 - learning from others",
                                     "stretch": "70 - on-the-job experience"}[c[6]]} for c in courses]

for fname, obj in [("employees.json", employees), ("kpi_history.json", kpis), ("roles.json", roles),
                   ("role_profiles.json", profiles), ("resignations.json", resignations), ("courses.json", courses)]:
    (OUT / fname).write_text(json.dumps(obj, indent=2) + "\n")
print(f"{len(employees)} employees, {len(kpis)} KPI records, {len(roles)} roles, {len(courses)} learning items")
