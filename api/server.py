"""Mock Performance Management System (PMS) API for the Succession Navigator demo.

Standard library only. Run:  python3 api/server.py   (PORT defaults to 8080)
Optional: set SN_API_KEY to require an  X-API-Key  header on every call except /health.

Endpoints
  GET  /health
  GET  /roles                              senior roles and their status
  GET  /roles/risk                         key-role risk: ready-now successors per role
  GET  /roles/{role_id}/profile            success profile used for scoring
  GET  /roles/{role_id}/candidates         raw candidate pool + calibration data (input to score_candidates)
  GET  /roles/{role_id}/candidates/scored  same pool, already scored (backup if the custom tool can't be used)
  GET  /employees/{emp_id}                 one employee with KPI history
  GET  /resignations                       open resignations
  GET  /courses                            learning catalogue (structured copy of the DOCX)
  POST /plans                              save a succession plan  -> status PENDING_HR_APPROVAL
  GET  /plans                              list plans (optional ?role_id=R1)
  GET  /plans/{plan_id}                    one plan
  POST /plans/{plan_id}/approve            {"approved_by": "...", "comment": "..."}
  DELETE /plans                            clear all saved plans (reset before a demo)

Query-parameter versions (use these in Purple Fabric API tools; role_id accepts R1 or the role title)
  GET  /profile?role_id=R1
  GET  /candidates?role_id=R1
  GET  /candidates/scored?role_id=R1
  GET  /employee?emp_id=E005   (or ?name=Priya)
  GET  /risk
  GET  /ninebox?role_id=R1                 9-box grid of the role's candidate pool
  POST /plans/approve                      {"plan_id": "..." or "role_id": "R1", "approved_by": "...", "comment": "..."}

Debugging (needs X-API-Key like everything else)
  GET    /debug/requests                   last 30 requests received (newest first): path, headers, raw body
  DELETE /debug/requests                   clear that buffer
"""

import json
import os
import sys
import threading
import uuid
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, parse_qsl, urlencode, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scoring"))
from score_candidates import _kpi_component, nine_box, score_candidates  # noqa: E402

DATA = ROOT / "data"
PLANS_FILE = Path(os.environ.get("SN_PLANS_FILE", DATA / "plans.json"))
API_KEY = os.environ.get("SN_API_KEY")
_lock = threading.Lock()

# Recent requests, for finding out exactly what a caller (e.g. Purple Fabric) sends. See /debug/requests.
DEBUG_MAX = 30
DEBUG_BODY_LIMIT = 4000
DEBUG_LOG_BODY_LIMIT = 500
DEBUG_SKIP_PATHS = ("/health", "/debug/requests")
_debug_requests = deque(maxlen=DEBUG_MAX)
_debug_lock = threading.Lock()

# The read endpoints that accept POST with values in the body, and the keys they read.
READ_ROUTES = (["profile"], ["candidates"], ["candidates", "scored"], ["ninebox"], ["employee"], ["employee", "ninebox"],
               ["risk"], ["plans", "list"], ["roles", "high-risk"], ["high-risk"])
READ_KEYS = ("role_id", "emp_id", "name", "department")
# Wrapper keys some tools put the real arguments under, e.g. {"input": {"role_id": "R3"}}.
NESTED_KEYS = ("body", "input", "inputs", "parameters", "params", "args", "arguments", "data", "payload",
               "query", "text", "json", "request")


def _load(name):
    return json.loads((DATA / name).read_text())


EMPLOYEES = {e["emp_id"]: e for e in _load("employees.json")}
KPIS = _load("kpi_history.json")
ROLES = {r["role_id"]: r for r in _load("roles.json")}
PROFILES = _load("role_profiles.json")
RESIGNATIONS = _load("resignations.json")
COURSES = _load("courses.json")


def _calibration():
    company, managers, team = {}, {}, {}
    for k in KPIS:
        y = str(k["year"])
        company.setdefault(y, []).append(k["overall_kpi"])
        if k["manager_id"]:
            managers.setdefault(k["manager_id"], {}).setdefault(y, []).append(k["overall_kpi"])
            team.setdefault(k["manager_id"], set()).add(k["emp_id"])
    avg = lambda xs: round(sum(xs) / len(xs), 2)
    return {
        "company_avg_by_year": {y: avg(v) for y, v in company.items()},
        "manager_avg_by_year": {m: {y: avg(v) for y, v in ys.items()} for m, ys in managers.items()},
        "manager_team_size": {m: len(v) for m, v in team.items()},
        "method": "A manager's team average minus the company average that year is removed from each rating, "
                  "for managers with at least 3 people rated.",
    }


CALIBRATION = _calibration()


HIGH_RISK_MIN_YEARS = 5      # more than this many years at the company
HIGH_RISK_MIN_LEVEL = 5      # top 3 levels: L5, L6, L7
CRITICAL_MIN_YEARS = 5       # critical = more than this many years at the company ...
CRITICAL_LEVEL = 7           # ... and the holder is at L7


def _is_high_risk(e):
    return e["years_at_company"] > HIGH_RISK_MIN_YEARS and e["level_rank"] >= HIGH_RISK_MIN_LEVEL


def _is_critical(e):
    return e["years_at_company"] > CRITICAL_MIN_YEARS and e["level_rank"] >= CRITICAL_LEVEL


def _register_high_risk_roles():
    """Give every other high-risk position a role ID (R4 onwards) and a generated success profile, so the
    same scoring, 9-box and plan endpoints work for it. Profiles are derived from the holder's level and skills."""
    holders = {r["incumbent_emp_id"] for r in ROLES.values()}
    matches = sorted((e for e in EMPLOYEES.values() if _is_high_risk(e) and e["emp_id"] not in holders),
                     key=lambda e: (-e["level_rank"], -e["years_at_company"], e["emp_id"]))
    weights, bands = PROFILES["R1"]["weights"], PROFILES["R1"]["bands"]
    for n, e in enumerate(matches, start=len(ROLES) + 1):
        rid, lvl = f"R{n}", e["level_rank"]
        title = f"{e['current_role']} ({e['name']})"
        ROLES[rid] = {"role_id": rid, "title": title, "department": e["department"], "grade": e["grade"],
                      "incumbent_emp_id": e["emp_id"], "criticality": "High", "status": "Active",
                      "profile_source": "generated from the holder's level and skills"}
        target = {7: 4.0, 6: 3.5, 5: 3.0}[lvl]
        PROFILES[rid] = {
            "role_id": rid, "title": title, "min_kpi": 3.8,
            "competency_targets": {c: target for c in e["competencies"]},
            "min_years_experience": {7: 10, 6: 7, 5: 5}[lvl], "min_years_leading": {7: 3, 6: 2, 5: 1}[lvl],
            "required_skills": [sk["skill"] for sk in e["skills"]],
            "eligible_grades": [f"L{lvl - 2}", f"L{lvl - 1}"], "weights": weights, "bands": bands,
            "generated": True}


_register_high_risk_roles()

# Critical positions follow the rule (L7 holder with more than 5 years at the company), not a fixed list.
# Ordered by role ID: R1-R3 (formal profiles) first, then generated L7 roles.
CRITICAL_ROLE_IDS = [rid for rid, r in ROLES.items() if _is_critical(EMPLOYEES[r["incumbent_emp_id"]])]
CRITICAL_RULE = f"Critical = level L{CRITICAL_LEVEL} and more than {CRITICAL_MIN_YEARS} years at the company."


def high_risk_roles(department=None):
    """Roles whose holder has more than 5 years at the company and is in the top 3 levels (L5-L7).
    Those whose holder is L7 with more than 5 years are 'Critical'; the rest are 'High'. All have a role_id."""
    out = []
    for rid, role in ROLES.items():
        e = EMPLOYEES[role["incumbent_emp_id"]]
        if not _is_high_risk(e):
            continue
        if department and department.strip().lower() not in e["department"].lower():
            continue
        critical = rid in CRITICAL_ROLE_IDS
        out.append({
            "role_id": rid, "role_title": role["title"], "department": e["department"],
            "holder_emp_id": e["emp_id"], "holder_name": e["name"], "level": e["grade"],
            "years_at_company": e["years_at_company"],
            "risk_level": "Critical" if critical else "High",
            "holder_status": role["status"],
            "success_profile": "generated" if PROFILES[rid].get("generated") else "formal",
            "reason": (f"Critical: level {e['grade']} and {e['years_at_company']} years at the company "
                       f"(more than {CRITICAL_MIN_YEARS})" if critical else
                       f"{e['years_at_company']} years at the company (more than {HIGH_RISK_MIN_YEARS}) "
                       f"and level {e['grade']} (top 3 levels)"),
        })
    out.sort(key=lambda r: int(r["role_id"][1:]))
    return out

def employee_nine_box(emp):
    """One employee's profile with their 9-box placement, calculated the same way as in the role grids."""
    e = _employee_with_kpis(emp)
    kpi = _kpi_component(e, CALIBRATION, 4.0)
    box = nine_box(kpi["effective_kpi"], e["potential"])
    role = next((r for r in ROLES.values() if r["incumbent_emp_id"] == e["emp_id"]), None)
    manager = EMPLOYEES.get(e["manager_id"] or "")
    high_risk = _is_high_risk(e)
    summary = (f"{e['name']} ({e['emp_id']}), {e['current_role']}, {e['grade']}, {e['department']}, "
               f"{e['years_at_company']} years at the company. "
               f"9-box: box {box['box']} {box['label']} ({box['performance']} performance, {box['potential']} potential). "
               f"Effective KPI {kpi['effective_kpi']} ({kpi['trend']}"
               + (f", calibration {-kpi['calibration_shift']:+}" if kpi["calibration_shift"] else "") + "). "
               + ("Holds a high-risk position" + (f" ({role['role_id']})" if role else "") + "." if high_risk
                  else "Not in a high-risk position."))
    return {
        "emp_id": e["emp_id"], "name": e["name"], "current_role": e["current_role"], "level": e["grade"],
        "department": e["department"], "location": e["location"], "date_of_joining": e["date_of_joining"],
        "years_at_company": e["years_at_company"], "years_total_experience": e["years_total_experience"],
        "manager": f"{manager['name']} ({manager['emp_id']})" if manager else None,
        "potential": e["potential"], "wants_senior_role": e["aspiration_senior_role"],
        "competencies": e["competencies"], "skills": e["skills"], "kpi_history": e["kpi_history"],
        "nine_box": {**box, "effective_kpi": kpi["effective_kpi"], "calibration_shift": kpi["calibration_shift"],
                     "trend": kpi["trend"],
                     "how": "Performance = calibrated, trend-adjusted KPI of the last 3 years (High >= 4.0, "
                            "Medium >= 3.5, else Low). Potential = talent review rating."},
        "high_risk": high_risk, "holds_role_id": role["role_id"] if role else None,
        "summary_text": summary,
    }


def _role_summary(rid, compact=False):
    """Scored result for one role, for the all-roles endpoints. compact keeps only names, scores and bands."""
    sc = score_candidates(candidates_payload(rid))
    holder = EMPLOYEES[ROLES[rid]["incumbent_emp_id"]]
    if compact:
        return {"role_id": rid, "role_title": sc["role_title"], "risk_level": "Critical" if rid in CRITICAL_ROLE_IDS else "High",
                "ready_now_count": sc["ready_now_count"],
                "top_candidates": "; ".join(f"{r['name']} {r['fit_score']} {r['band']}" for r in sc["shortlist"][:3])}
    return {"role_id": rid, "role_title": sc["role_title"], "department": ROLES[rid]["department"],
            "risk_level": "Critical" if rid in CRITICAL_ROLE_IDS else "High",
            "holder": f"{holder['name']} ({holder['emp_id']})", "holder_status": ROLES[rid]["status"],
            "ready_now_count": sc["ready_now_count"], "needs_development": sc["needs_development"],
            "shortlist_text": sc["shortlist_text"],
            "top_candidates": [{"name": r["name"], "emp_id": r["emp_id"], "fit_score": r["fit_score"], "band": r["band"],
                                "nine_box": r["nine_box"]["label"], "explanation": r["explanation"]}
                               for r in sc["shortlist"][:3]],
            "development_queue": sc["development_queue"]}


def _employee_with_kpis(emp):
    hist = sorted(({"year": k["year"], "overall_kpi": k["overall_kpi"], "manager_id": k["manager_id"]}
                   for k in KPIS if k["emp_id"] == emp["emp_id"]), key=lambda h: h["year"])
    return {**emp, "kpi_history": hist}


def candidates_payload(role_id):
    role, profile = ROLES[role_id], PROFILES[role_id]
    pool = [_employee_with_kpis(e) for e in EMPLOYEES.values()
            if e["department"] == role["department"] and e["grade"] in profile["eligible_grades"]
            and e["emp_id"] != role["incumbent_emp_id"]]
    return {"role_id": role_id, "role": role, "profile": profile, "candidates": pool, "calibration": CALIBRATION}


def resolve_role(value):
    """Accepts a role ID (R1) or a role title, any case. Returns the role ID or None."""
    if not value:
        return None
    v = value.strip().lower()
    for rid, role in ROLES.items():
        if v == rid.lower() or v == role["title"].lower():
            return rid
    for rid, role in ROLES.items():
        if v in role["title"].lower():
            return rid
    return None


def _filled(value):
    """True unless the value is missing, None, or a blank string / empty list."""
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict)):
        return bool(value)
    return True


def _parse_loose(value):
    """A dict from a dict, a JSON string (possibly JSON inside a JSON string) or a form-encoded string; else None."""
    for _ in range(3):
        if isinstance(value, dict):
            return value
        if not isinstance(value, str) or not value.strip():
            return None
        text = value.strip()
        try:
            value = json.loads(text)
            continue
        except json.JSONDecodeError:
            pass
        if "=" in text and not text.startswith("{"):
            pairs = parse_qsl(text, keep_blank_values=True)
            return dict(pairs) if pairs else None
        return None
    return value if isinstance(value, dict) else None


def _find_nested(body, key, depth=0):
    """Look for a filled `key` inside the usual wrapper fields (body/input/parameters/args/text/...)."""
    if depth > 3 or not isinstance(body, dict):
        return None
    for wrapper in NESTED_KEYS:
        inner = _parse_loose(body.get(wrapper))
        if not inner:
            continue
        if _filled(inner.get(key)) and not isinstance(inner.get(key), (dict, list)):
            return inner[key]
        found = _find_nested(inner, key, depth + 1)
        if found is not None:
            return found
    return None


def lift_nested_args(body):
    """Fill missing top-level role_id/emp_id/name/department from nested wrappers. Flat values always win."""
    for key in READ_KEYS:
        if not _filled(body.get(key)):
            found = _find_nested(body, key)
            if found is not None:
                body[key] = found
    return body


def _redacted_headers(headers):
    return {k: ("***" if k.lower() == "x-api-key" else v) for k, v in headers.items()}


def _read_plans():
    if PLANS_FILE.exists():
        return json.loads(PLANS_FILE.read_text())
    return {}


def _write_plans(plans):
    PLANS_FILE.write_text(json.dumps(plans, indent=2) + "\n")


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Handler(BaseHTTPRequestHandler):
    server_version = "SuccessionNavigatorMockPMS/1.0"

    def _capture(self):
        """Read the raw body once and record the request in the debug buffer (except /health and /debug)."""
        if getattr(self, "_captured", False):
            return
        self._captured = True
        length = int(self.headers.get("Content-Length") or 0)
        self._raw_body = self.rfile.read(length) if length else b""
        path_only = urlparse(self.path).path.rstrip("/") or "/"
        if path_only in DEBUG_SKIP_PATHS:
            self._debug_entry = None
            return
        self._debug_entry = {
            "time": _now(), "method": self.command, "path": self.path,
            "client": self.client_address[0] if self.client_address else None,
            "headers": _redacted_headers(self.headers),
            "body": self._raw_body.decode(errors="replace")[:DEBUG_BODY_LIMIT],
            "body_length": len(self._raw_body),
            "resolved_role_id": None, "status": None,
        }
        with _debug_lock:
            _debug_requests.append(self._debug_entry)

    def _note_role(self, rid):
        entry = getattr(self, "_debug_entry", None)
        if entry is not None:
            entry["resolved_role_id"] = rid

    def _send(self, status, body):
        entry = getattr(self, "_debug_entry", None)
        if entry is not None and entry["status"] is None:
            entry["status"] = status
            summary = {**entry, "body": entry["body"][:DEBUG_LOG_BODY_LIMIT]}
            sys.stderr.write("REQUEST " + json.dumps(summary) + "\n")
        payload = json.dumps(body, indent=2).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _authorised(self, path):
        if not API_KEY or path == "/health":
            return True
        if self.headers.get("X-API-Key") == API_KEY:
            return True
        self._send(401, {"error": "Missing or wrong X-API-Key header"})
        return False

    def _body(self):
        self._capture()
        raw = self._raw_body
        if not raw:
            return {}
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            # Some tools send the JSON as a string inside a field; accept plain text too.
            return {"text": raw.decode(errors="replace")}
        if isinstance(body, dict):
            return body
        # A JSON string holding JSON, or a list/number: keep it under "text" so nothing crashes.
        return {"text": body if isinstance(body, str) else json.dumps(body)}

    def do_GET(self):
        self._capture()
        url = urlparse(self.path)
        parts = [p for p in url.path.split("/") if p]
        if not self._authorised(url.path):
            return
        q = parse_qs(url.query)
        try:
            if parts == ["health"]:
                return self._send(200, {"status": "ok"})
            if parts == ["debug", "requests"]:
                with _debug_lock:
                    items = list(reversed(_debug_requests))
                return self._send(200, {"count": len(items), "max": DEBUG_MAX, "requests": items})
            if parts == ["roles"]:
                return self._send(200, [ROLES[r] for r in CRITICAL_ROLE_IDS])
            if parts == ["roles", "risk"]:
                out = []
                for rid in CRITICAL_ROLE_IDS:
                    role = ROLES[rid]
                    s = score_candidates(candidates_payload(rid))
                    out.append({"role_id": rid, "title": role["title"], "status": role["status"],
                                "criticality": role["criticality"], "ready_now": s["ready_now_count"],
                                "ready_in_6_12_months": s["ready_soon_count"],
                                "ready_now_but_not_interested": [r["name"] for r in s["not_interested_but_strong"]],
                                "at_risk": s["ready_now_count"] == 0,
                                "best_candidate": s["shortlist"][0]["name"] if s["shortlist"] else None})
                return self._send(200, out)
            if len(parts) >= 3 and parts[0] == "roles" and parts[1] in ROLES:
                rid = parts[1]
                if parts[2:] == ["profile"]:
                    return self._send(200, PROFILES[rid])
                if parts[2:] == ["candidates"]:
                    return self._send(200, candidates_payload(rid))
                if parts[2:] == ["candidates", "scored"]:
                    return self._send(200, score_candidates(candidates_payload(rid)))
            if len(parts) == 2 and parts[0] == "employees":
                emp = EMPLOYEES.get(parts[1])
                return self._send(200, _employee_with_kpis(emp)) if emp else self._send(404, {"error": "No such employee"})
            if parts == ["resignations"]:
                return self._send(200, RESIGNATIONS)
            if parts == ["courses"]:
                return self._send(200, COURSES)
            if parts == ["plans"]:
                plans = list(reversed(list(_read_plans().values())))  # latest save first on equal timestamps
                if "role_id" in q:
                    rid = resolve_role(q["role_id"][0]) or q["role_id"][0]
                    plans = [p for p in plans if p.get("role_id") == rid]
                plans.sort(key=lambda p: p["created_at"], reverse=True)
                return self._send(200, plans)
            if len(parts) == 2 and parts[0] == "plans":
                plan = _read_plans().get(parts[1])
                return self._send(200, plan) if plan else self._send(404, {"error": "No such plan"})
            # Query-parameter versions, for tools that can't fill in path values.
            arg = lambda name: (q.get(name) or [""])[0]
            # Static-call versions: Purple Fabric API tools can't pass the agent's input, so these need no
            # input and return every role; the agent picks the role it needs from the result.
            if parts in (["candidates", "scored", "critical"], ["candidates", "scored", "all"]):
                ids = CRITICAL_ROLE_IDS if parts[-1] == "critical" else [r["role_id"] for r in high_risk_roles()]
                return self._send(200, {"roles": [_role_summary(r, compact=parts[-1] == "all") for r in ids],
                                        "how_to_use": "Find the entry whose role_id or role_title matches the question."})
            if parts in (["profile"], ["candidates"], ["candidates", "scored"], ["ninebox"]):
                rid = resolve_role(arg("role_id"))
                self._note_role(rid)
                if not rid:
                    return self._send(400, {"error": "role_id is required (a role ID such as R1, or the role title)",
                                            "roles": [{"role_id": r, "title": ROLES[r]["title"]} for r in CRITICAL_ROLE_IDS],
                                            "more": "These are the critical roles; all high-risk roles are listed by /roles/high-risk"})
                if parts == ["profile"]:
                    return self._send(200, PROFILES[rid])
                if parts == ["candidates"]:
                    return self._send(200, candidates_payload(rid))
                scored = score_candidates(candidates_payload(rid))
                if parts == ["ninebox"]:
                    return self._send(200, {
                        "role_id": rid, "role_title": scored["role_title"],
                        "axes": "Performance = calibrated, trend-adjusted KPI (High >= 4.0, Medium >= 3.5, else Low). "
                                "Potential = talent review rating.",
                        "grid": scored["nine_box_grid"],
                        "people": [{"name": r["name"], "box": r["nine_box"]["box"], "label": r["nine_box"]["label"],
                                    "performance": r["nine_box"]["performance"], "potential": r["nine_box"]["potential"],
                                    "fit_score": r["fit_score"], "wants_senior_role": r["wants_senior_role"]}
                                   for r in scored["ranked"]]})
                return self._send(200, scored)
            if parts in (["employee"], ["employee", "ninebox"]):
                emp = EMPLOYEES.get(arg("emp_id").strip().upper())
                if not emp and arg("name"):
                    n = arg("name").strip().lower()
                    emp = next((e for e in EMPLOYEES.values() if n in e["name"].lower()), None)
                if not emp:
                    return self._send(404, {"error": "No such employee; pass emp_id or name"})
                return self._send(200, employee_nine_box(emp) if parts[-1] == "ninebox" else _employee_with_kpis(emp))
            if parts == ["risk"]:
                self.path = "/roles/risk"
                return self.do_GET()
            if parts in (["roles", "high-risk"], ["high-risk"]):
                roles = high_risk_roles(arg("department") or None)
                return self._send(200, {
                    "rule": f"High risk = more than {HIGH_RISK_MIN_YEARS} years at the company and level L5, L6 or L7. "
                            f"{CRITICAL_RULE} Every role here has a role_id usable for scoring and plans.",
                    "count": len(roles),
                    "critical_count": sum(1 for r in roles if r["risk_level"] == "Critical"),
                    "roles": roles,
                    "summary_text": "\n".join(
                        f"{r['risk_level']} | {r['role_id']} | {r['role_title']} | {r['holder_name']} "
                        f"({r['level']}, {r['years_at_company']} yrs)" for r in roles)})
            return self._send(404, {"error": "Not found", "path": url.path})
        except KeyError as exc:
            return self._send(404, {"error": f"Unknown id: {exc}"})

    def do_POST(self):
        self._capture()
        url = urlparse(self.path)
        parts = [p for p in url.path.split("/") if p]
        if not self._authorised(url.path):
            return
        body = self._body()
        if parts in READ_ROUTES:
            # Values may arrive wrapped, e.g. {"input": {"role_id": "R3"}}; the body still wins over the query.
            lift_nested_args(body)
        # Purple Fabric tools may send values as query parameters, or send empty strings when a
        # field isn't mapped. Merge query values in, and treat blank strings as missing.
        for key, values in parse_qs(url.query).items():
            if values and values[0].strip() and not _filled(body.get(key)):
                body[key] = values[0]
        # Purple Fabric API tools only send static query parameters, so the read endpoints also accept
        # POST with the values in a JSON body, e.g. POST /candidates/scored {"role_id": "R2"}.
        if parts in READ_ROUTES:
            args = {k: str(v) for k, v in body.items() if k in READ_KEYS and _filled(v)}
            route = "/plans" if parts == ["plans", "list"] else url.path
            self.path = route + ("?" + urlencode(args) if args else "")
            return self.do_GET()
        with _lock:
            plans = _read_plans()
            if parts == ["plans"]:
                plan_id = "P-" + uuid.uuid4().hex[:6].upper()
                notes = []
                rid = resolve_role(body.get("role_id")) if _filled(body.get("role_id")) else None
                departing = body.get("departing_emp_id") if _filled(body.get("departing_emp_id")) else None
                if not rid and departing:
                    rid = next((r for r, x in ROLES.items() if x["incumbent_emp_id"] == departing), None)
                    if rid:
                        notes.append("role_id taken from the departing employee's role")
                if not rid and len(RESIGNATIONS) == 1:
                    rid = RESIGNATIONS[0]["role_id"]
                    notes.append("role_id was empty; used the open resignation")
                if rid and not departing:
                    departing = ROLES[rid]["incumbent_emp_id"]
                candidates = body.get("candidates") if _filled(body.get("candidates")) else body.get("text")
                if not _filled(candidates) and rid:
                    scored = score_candidates(candidates_payload(rid))
                    candidates = [{"emp_id": r["emp_id"], "name": r["name"], "fit_score": r["fit_score"],
                                   "band": r["band"], "nine_box": r["nine_box"]["label"],
                                   "explanation": r["explanation"]} for r in scored["shortlist"]]
                    notes.append("candidates were empty; attached the calculated shortlist")
                self._note_role(rid)
                plan = {"plan_id": plan_id, "role_id": rid, "departing_emp_id": departing,
                        "candidates": candidates,
                        "development_plans": body.get("development_plans") if _filled(body.get("development_plans")) else None,
                        "status": "PENDING_HR_APPROVAL", "created_at": _now(),
                        "approved_by": None, "approved_at": None, "comment": None, "notes": notes}
                plans[plan_id] = plan
                _write_plans(plans)
                return self._send(201, plan)
            if (len(parts) == 3 and parts[0] == "plans" and parts[2] == "approve") or parts == ["plans", "approve"]:
                plan_id = parts[1] if len(parts) == 3 else (body.get("plan_id") if _filled(body.get("plan_id")) else None)
                plan = plans.get(plan_id) if plan_id else None
                if not plan and not plan_id:
                    # No plan ID: approve the newest pending plan for the role, or the newest pending plan overall.
                    rid = resolve_role(body.get("role_id")) if _filled(body.get("role_id")) else None
                    # Reversed save order first, so plans saved in the same second still put the latest first.
                    pending = sorted((p for p in reversed(list(plans.values())) if p["status"] == "PENDING_HR_APPROVAL"
                                      and (rid is None or p.get("role_id") in (rid, None, ""))),
                                     key=lambda p: p["created_at"], reverse=True)
                    plan = pending[0] if pending else None
                if not plan:
                    pending_ids = [p["plan_id"] for p in plans.values() if p["status"] == "PENDING_HR_APPROVAL"]
                    return self._send(404, {"error": "No pending plan found. Save one first, or pass plan_id.",
                                            "pending_plan_ids": pending_ids})
                if not _filled(body.get("approved_by")):
                    return self._send(400, {"error": "approved_by is required: the name of the HR person approving"})
                plan.update(status="APPROVED", approved_by=body["approved_by"], approved_at=_now(),
                            comment=body.get("comment"))
                _write_plans(plans)
                return self._send(200, plan)
        return self._send(404, {"error": "Not found", "path": url.path})

    def do_DELETE(self):
        """DELETE /plans clears all saved plans (for resetting before a demo). Not meant as an agent tool."""
        self._capture()
        url = urlparse(self.path)
        if not self._authorised(url.path):
            return
        if [p for p in url.path.split("/") if p] == ["debug", "requests"]:
            with _debug_lock:
                count = len(_debug_requests)
                _debug_requests.clear()
            return self._send(200, {"cleared": count})
        if [p for p in url.path.split("/") if p] == ["plans"]:
            with _lock:
                count = len(_read_plans())
                _write_plans({})
            return self._send(200, {"deleted": count})
        return self._send(404, {"error": "Not found", "path": url.path})

    def log_message(self, fmt, *args):
        sys.stderr.write(f"{_now()} {self.command} {self.path} -> {args[1] if len(args) > 1 else ''}\n")


def main():
    port = int(os.environ.get("PORT", "8080"))
    print(f"Mock PMS API on http://0.0.0.0:{port}  (API key {'on' if API_KEY else 'off'})")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
