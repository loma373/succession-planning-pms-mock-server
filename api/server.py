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
"""

import json
import os
import sys
import threading
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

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
                    plans = [p for p in plans if p.get("role_id") == q["role_id"][0]]
                return self._send(200, plans)
            if len(parts) == 2 and parts[0] == "plans":
                plan = _read_plans().get(parts[1])
                return self._send(200, plan) if plan else self._send(404, {"error": "No such plan"})
            return self._send(404, {"error": "Not found", "path": url.path})
        except KeyError as exc:
            return self._send(404, {"error": f"Unknown id: {exc}"})

    def do_POST(self):
        url = urlparse(self.path)
        parts = [p for p in url.path.split("/") if p]
        if not self._authorised(url.path):
            return
        body = self._body()
        with _lock:
            plans = _read_plans()
            if parts == ["plans"]:
                plan_id = "P-" + uuid.uuid4().hex[:6].upper()
                plan = {"plan_id": plan_id, "role_id": body.get("role_id"),
                        "departing_emp_id": body.get("departing_emp_id"),
                        "candidates": body.get("candidates", body.get("text")),
                        "development_plans": body.get("development_plans"),
                        "status": "PENDING_HR_APPROVAL", "created_at": _now(),
                        "approved_by": None, "approved_at": None, "comment": None}
                plans[plan_id] = plan
                _write_plans(plans)
                return self._send(201, plan)
            if len(parts) == 3 and parts[0] == "plans" and parts[2] == "approve":
                plan = plans.get(parts[1])
                if not plan:
                    return self._send(404, {"error": "No such plan"})
                if not body.get("approved_by"):
                    return self._send(400, {"error": "approved_by is required"})
                plan.update(status="APPROVED", approved_by=body["approved_by"], approved_at=_now(),
                            comment=body.get("comment"))
                _write_plans(plans)
                return self._send(200, plan)
        return self._send(404, {"error": "Not found", "path": url.path})

    def log_message(self, fmt, *args):
        sys.stderr.write(f"{_now()} {self.command} {self.path} -> {args[1] if len(args) > 1 else ''}\n")


def main():
    port = int(os.environ.get("PORT", "8080"))
    print(f"Mock PMS API on http://0.0.0.0:{port}  (API key {'on' if API_KEY else 'off'})")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
