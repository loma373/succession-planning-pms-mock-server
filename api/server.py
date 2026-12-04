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
"""

import json
import os
import sys
import threading
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scoring"))
from score_candidates import score_candidates  # noqa: E402

DATA = ROOT / "data"
PLANS_FILE = Path(os.environ.get("SN_PLANS_FILE", DATA / "plans.json"))
API_KEY = os.environ.get("SN_API_KEY")
_lock = threading.Lock()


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


def high_risk_roles(department=None):
    """Roles whose holder has more than 5 years at the company and is in the top 3 levels (L5-L7).
    R1-R3 are the critical positions and always come first; every other match is 'High'."""
    by_holder = {r["incumbent_emp_id"]: r for r in ROLES.values()}
    out = []
    for e in EMPLOYEES.values():
        if e["years_at_company"] <= HIGH_RISK_MIN_YEARS or e["level_rank"] < HIGH_RISK_MIN_LEVEL:
            continue
        if department and department.strip().lower() not in e["department"].lower():
            continue
        role = by_holder.get(e["emp_id"])
        out.append({
            "role_id": role["role_id"] if role else None,
            "role_title": e["current_role"], "department": e["department"],
            "holder_emp_id": e["emp_id"], "holder_name": e["name"], "level": e["grade"],
            "years_at_company": e["years_at_company"],
            "risk_level": "Critical" if role else "High",
            "holder_status": role["status"] if role else "Active",
            "has_succession_plan_profile": bool(role),
            "reason": f"{e['years_at_company']} years at the company (more than {HIGH_RISK_MIN_YEARS}) "
                      f"and level {e['grade']} (top 3 levels)",
        })
    out.sort(key=lambda r: (r["role_id"] is None, r["role_id"] or "", -int(r["level"][1:]), -r["years_at_company"]))
    return out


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

    def _send(self, status, body):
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
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            # Some tools send the JSON as a string inside a field; accept plain text too.
            return {"text": raw.decode(errors="replace")}

    def do_GET(self):
        url = urlparse(self.path)
        parts = [p for p in url.path.split("/") if p]
        if not self._authorised(url.path):
            return
        q = parse_qs(url.query)
        try:
            if parts == ["health"]:
                return self._send(200, {"status": "ok"})
            if parts == ["roles"]:
                return self._send(200, list(ROLES.values()))
            if parts == ["roles", "risk"]:
                out = []
                for rid, role in ROLES.items():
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
                plans = list(_read_plans().values())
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
            if parts in (["profile"], ["candidates"], ["candidates", "scored"], ["ninebox"]):
                rid = resolve_role(arg("role_id"))
                if not rid:
                    return self._send(400, {"error": "role_id is required (R1, R2, R3 or the role title)",
                                            "roles": [{"role_id": r, "title": x["title"]} for r, x in ROLES.items()]})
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
            if parts == ["employee"]:
                emp = EMPLOYEES.get(arg("emp_id").strip().upper())
                if not emp and arg("name"):
                    n = arg("name").strip().lower()
                    emp = next((e for e in EMPLOYEES.values() if n in e["name"].lower()), None)
                return self._send(200, _employee_with_kpis(emp)) if emp else self._send(404, {"error": "No such employee; pass emp_id or name"})
            if parts == ["risk"]:
                self.path = "/roles/risk"
                return self.do_GET()
            if parts in (["roles", "high-risk"], ["high-risk"]):
                roles = high_risk_roles(arg("department") or None)
                return self._send(200, {
                    "rule": f"High risk = more than {HIGH_RISK_MIN_YEARS} years at the company and level L5, L6 or L7. "
                            "R1-R3 are the critical positions with succession profiles.",
                    "count": len(roles),
                    "critical_count": sum(1 for r in roles if r["risk_level"] == "Critical"),
                    "roles": roles,
                    "summary_text": "\n".join(
                        f"{r['risk_level']} | {r['role_id'] or '-'} | {r['role_title']} | {r['holder_name']} "
                        f"({r['level']}, {r['years_at_company']} yrs)" for r in roles)})
            return self._send(404, {"error": "Not found", "path": url.path})
        except KeyError as exc:
            return self._send(404, {"error": f"Unknown id: {exc}"})

    def do_POST(self):
        url = urlparse(self.path)
        parts = [p for p in url.path.split("/") if p]
        if not self._authorised(url.path):
            return
        body = self._body()
        # Purple Fabric tools may send values as query parameters, or send empty strings when a
        # field isn't mapped. Merge query values in, and treat blank strings as missing.
        for key, values in parse_qs(url.query).items():
            if values and values[0].strip() and not _filled(body.get(key)):
                body[key] = values[0]
        # Purple Fabric API tools only send static query parameters, so the read endpoints also accept
        # POST with the values in a JSON body, e.g. POST /candidates/scored {"role_id": "R2"}.
        if parts in (["profile"], ["candidates"], ["candidates", "scored"], ["ninebox"], ["employee"],
                     ["risk"], ["plans", "list"], ["roles", "high-risk"], ["high-risk"]):
            args = {k: str(v) for k, v in body.items()
                    if k in ("role_id", "emp_id", "name", "department") and _filled(v)}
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
                    pending = sorted((p for p in plans.values() if p["status"] == "PENDING_HR_APPROVAL"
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
        url = urlparse(self.path)
        if not self._authorised(url.path):
            return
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
