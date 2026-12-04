"""Purple Fabric Custom tool: call the mock PMS API with real inputs.

Purple Fabric API tools only send what was saved at design time, so an agent's role_id never reaches the
API. A Custom tool receives the agent's arguments, so this one makes the HTTP call itself.
Paste this whole file into Tools -> Create Tool -> Custom. Standard library only.
Set API_KEY below (or leave it empty if SN_API_KEY isn't set on Render).
"""

import json
import urllib.error
import urllib.request

BASE_URL = "https://succession-navigator-pms.onrender.com"
API_KEY = "PASTE-YOUR-SN_API_KEY-HERE"

ACTIONS = {
    "scored_candidates": ("POST", "/candidates/scored"),
    "nine_box": ("POST", "/ninebox"),
    "role_profile": ("POST", "/profile"),
    "employee": ("POST", "/employee"),
    "high_risk_roles": ("POST", "/roles/high-risk"),
    "key_role_risk": ("GET", "/risk"),
    "list_plans": ("POST", "/plans/list"),
    "save_plan": ("POST", "/plans"),
    "approve_plan": ("POST", "/plans/approve"),
}


def pms_call(action, role_id="", emp_id="", name="", department="", departing_emp_id="",
             development_plans="", plan_id="", approved_by="", comment=""):
    """action: one of scored_candidates, nine_box, role_profile, employee, high_risk_roles, key_role_risk,
    list_plans, save_plan, approve_plan. role_id is R1, R2, R3 ... or a role title."""
    if action not in ACTIONS:
        return {"error": f"Unknown action {action!r}", "actions": sorted(ACTIONS)}
    method, path = ACTIONS[action]
    fields = {"role_id": role_id, "emp_id": emp_id, "name": name, "department": department,
              "departing_emp_id": departing_emp_id, "development_plans": development_plans,
              "plan_id": plan_id, "approved_by": approved_by, "comment": comment}
    body = {k: str(v) for k, v in fields.items() if v not in (None, "")}
    req = urllib.request.Request(BASE_URL + path, method=method,
                                 data=json.dumps(body).encode() if method == "POST" else None,
                                 headers={"Content-Type": "application/json", "X-API-Key": API_KEY})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            return {"error": e.code, **json.loads(e.read())}
        except ValueError:
            return {"error": e.code}
    except Exception as e:  # noqa: BLE001 - return the reason to the agent instead of failing the tool
        return {"error": str(e)}
