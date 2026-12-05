"""Checks that the demo story holds and the API works.  Run:  python3 -m unittest discover tests"""

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["SN_PLANS_FILE"] = str(Path(tempfile.mkdtemp()) / "plans.json")
os.environ["SN_API_KEY"] = "test-key"
sys.path.insert(0, str(ROOT / "api"))
sys.path.insert(0, str(ROOT / "scoring"))
import server  # noqa: E402
from score_candidates import score_candidates  # noqa: E402


class DemoStory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r1 = score_candidates(server.candidates_payload("R1"))
        cls.by_name = {r["name"]: r for r in cls.r1["ranked"]}

    def test_priya_is_top_interested_and_ready_in_6_12_months(self):
        top = self.r1["shortlist"][0]
        self.assertEqual(top["name"], "Priya Sharma")
        self.assertEqual(top["band"], "Ready in 6-12 months")
        self.assertEqual(top["competency_gaps"][0]["competency"], "Stakeholder Management")

    def test_arjun_ready_now_but_not_interested(self):
        arjun = self.by_name["Arjun Nair"]
        self.assertEqual(arjun["band"], "Ready now")
        self.assertFalse(arjun["wants_senior_role"])
        self.assertIn("Arjun Nair", [r["name"] for r in self.r1["not_interested_but_strong"]])
        self.assertNotIn("Arjun Nair", [r["name"] for r in self.r1["shortlist"]])

    def test_meera_higher_average_but_ranks_below_priya(self):
        meera, priya = self.by_name["Meera Iyer"], self.by_name["Priya Sharma"]
        self.assertGreater(meera["kpi"]["average_all_years"], priya["kpi"]["average_all_years"])
        self.assertEqual(meera["kpi"]["trend"], "falling")
        self.assertLess(meera["fit_score"], priya["fit_score"])

    def test_karan_lenient_manager_is_corrected(self):
        k = self.by_name["Karan Malhotra"]["kpi"]
        self.assertGreater(k["calibration_shift"], 0.5)
        self.assertLess(k["effective_kpi"], k["effective_kpi_without_calibration"] - 0.5)

    def test_finance_has_no_ready_now_successor(self):
        self.assertEqual(score_candidates(server.candidates_payload("R3"))["ready_now_count"], 0)

    def test_nine_box_placement(self):
        self.assertEqual(self.by_name["Priya Sharma"]["nine_box"]["label"], "Future leader")
        self.assertEqual(self.by_name["Arjun Nair"]["nine_box"]["box"], 9)
        self.assertEqual(self.by_name["Meera Iyer"]["nine_box"]["performance"], "Medium")
        self.assertEqual(self.by_name["Karan Malhotra"]["nine_box"]["label"], "Core player")
        self.assertEqual(sum(len(v) for v in self.r1["nine_box_grid"].values()), len(self.r1["ranked"]))

    def test_planner_query(self):
        q = self.by_name["Priya Sharma"]["planner_query"]
        self.assertTrue(q.startswith("Candidate: Priya Sharma; current role: Manager, Sales Analytics; target role: Head of Sales Operations"))
        self.assertIn("Stakeholder Management 3.0 vs 4.0", q)
        self.assertIn("missing skills: Sales Forecasting, Budgeting", q)

    def test_agent_text_fields(self):
        self.assertTrue(self.r1["needs_development"])
        self.assertTrue(self.r1["shortlist_text"].startswith("1. Priya Sharma | fit 81.7 | Ready in 6-12 months | 9-box 9 Future leader"))
        self.assertIn("Also strong but does not want a senior role: Arjun Nair", self.r1["shortlist_text"])
        queue = self.r1["development_queue"].split("\n")
        self.assertEqual(len(queue), 4)
        self.assertTrue(queue[0].startswith("Candidate: Priya Sharma"))

    def test_no_development_when_someone_is_ready_now(self):
        r2 = score_candidates(server.candidates_payload("R2"))
        self.assertEqual(r2["shortlist"][0]["band"], "Ready now")
        self.assertFalse(r2["needs_development"])
        self.assertEqual(r2["development_queue"], "")

    def test_accepts_json_string_input(self):
        as_string = json.dumps(server.candidates_payload("R1"))
        self.assertEqual(score_candidates(as_string)["shortlist"][0]["name"], "Priya Sharma")


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def call(self, path, body=None, key="test-key"):
        req = urllib.request.Request(self.base + path, method="POST" if body is not None else "GET",
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", **({"X-API-Key": key} if key else {})})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_api_key_required(self):
        self.assertEqual(self.call("/roles", key=None)[0], 401)
        self.assertEqual(self.call("/health", key=None)[0], 200)

    def test_candidates_and_scored(self):
        status, body = self.call("/roles/R1/candidates")
        self.assertEqual(status, 200)
        self.assertEqual(len(body["candidates"]), 8)
        self.assertEqual(self.call("/roles/R1/candidates/scored")[1]["shortlist"][0]["name"], "Priya Sharma")

    def test_risk(self):
        risk = {r["role_id"]: r for r in self.call("/roles/risk")[1]}
        self.assertTrue(risk["R3"]["at_risk"])
        # Sales Ops is at risk too: its only ready-now person (Arjun) doesn't want the role.
        self.assertTrue(risk["R1"]["at_risk"])
        self.assertEqual(risk["R1"]["ready_now_but_not_interested"], ["Arjun Nair"])
        self.assertFalse(risk["R2"]["at_risk"])

    def test_plan_save_and_approve(self):
        status, plan = self.call("/plans", {"role_id": "R1", "departing_emp_id": "E001", "candidates": ["E005"]})
        self.assertEqual((status, plan["status"]), (201, "PENDING_HR_APPROVAL"))
        self.assertEqual(self.call(f"/plans/{plan['plan_id']}/approve", {})[0], 400)
        status, approved = self.call(f"/plans/{plan['plan_id']}/approve", {"approved_by": "HRBP Kavita", "comment": "Go"})
        self.assertEqual((status, approved["status"], approved["approved_by"]), (200, "APPROVED", "HRBP Kavita"))
        self.assertEqual(self.call("/plans?role_id=R1")[1][0]["status"], "APPROVED")

    def test_query_parameter_routes(self):
        self.assertEqual(self.call("/candidates/scored?role_id=R1")[1]["shortlist"][0]["name"], "Priya Sharma")
        self.assertEqual(self.call("/candidates/scored?role_id=head%20of%20sales%20operations")[1]["role_id"], "R1")
        self.assertEqual(self.call("/profile?role_id=Finance%20Controller")[1]["role_id"], "R3")
        self.assertEqual(len(self.call("/candidates?role_id=R1")[1]["candidates"]), 8)
        self.assertEqual(self.call("/candidates")[0], 400)
        self.assertEqual(self.call("/employee?emp_id=e005")[1]["name"], "Priya Sharma")
        self.assertEqual(self.call("/employee?name=meera")[1]["emp_id"], "E006")
        self.assertEqual(len(self.call("/risk")[1]), 8)
        grid = self.call("/ninebox?role_id=R1")[1]
        self.assertIn("Priya Sharma", next(v for k, v in grid["grid"].items() if k.startswith("9 ")))

    def test_read_endpoints_accept_post_body(self):
        body = self.call("/candidates/scored", {"role_id": "R2"})[1]
        self.assertEqual((body["role_id"], body["shortlist"][0]["name"]), ("R2", "Ishaan Verma"))
        self.assertEqual(self.call("/ninebox", {"role_id": "Finance Controller"})[1]["role_id"], "R3")
        self.assertEqual(self.call("/profile", {"role_id": "R2"})[1]["role_id"], "R2")
        self.assertEqual(self.call("/employee", {"emp_id": "E013"})[1]["name"], "Aditya Naidu")
        self.assertEqual(len(self.call("/risk", {})[1]), 8)
        self.assertEqual(self.call("/plans/list", {"role_id": "R3"})[0], 200)
        self.assertEqual(self.call("/candidates/scored", {"role_id": ""})[0], 400)

    def test_high_risk_roles(self):
        body = self.call("/roles/high-risk")[1]
        # Critical is decided by the rule: holder at L7 with more than 5 years at the company.
        self.assertEqual([r["role_id"] for r in body["roles"] if r["risk_level"] == "Critical"], ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8"])
        self.assertEqual(body["critical_count"], 8)
        for r in body["roles"]:
            self.assertEqual(r["risk_level"] == "Critical", r["level"] == "L7" and r["years_at_company"] > 5)
        self.assertTrue(all(r["years_at_company"] > 5 and r["level"] in ("L5", "L6", "L7") for r in body["roles"]))
        hr = self.call("/high-risk", {"department": "Human Resources"})[1]["roles"]
        self.assertTrue(hr and all(r["department"] == "Human Resources" for r in hr))
        self.assertEqual(len(server.EMPLOYEES), 100)

    def test_high_risk_roles_can_be_scored_and_planned(self):
        r4 = self.call("/roles/high-risk")[1]["roles"][3]
        self.assertEqual((r4["role_id"], r4["risk_level"], r4["success_profile"]), ("R4", "Critical", "generated"))
        r9 = self.call("/roles/high-risk")[1]["roles"][8]
        self.assertEqual((r9["role_id"], r9["risk_level"], r9["level"]), ("R9", "High", "L6"))
        scored = self.call("/candidates/scored", {"role_id": "R4"})[1]
        self.assertTrue(scored["shortlist"])
        status, plan = self.call("/plans", {"role_id": "R4", "development_plans": "test"})
        self.assertEqual((status, plan["role_id"], plan["departing_emp_id"]), (201, "R4", r4["holder_emp_id"]))
        self.assertTrue(plan["candidates"])
        # The critical-role views list every L7 role held for more than 5 years.
        self.assertEqual([r["role_id"] for r in self.call("/roles")[1]], ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8"])
        self.assertEqual(len(self.call("/risk")[1]), 8)

    def test_static_all_roles_endpoints(self):
        crit = self.call("/candidates/scored/critical")[1]["roles"]
        self.assertEqual([r["role_id"] for r in crit], ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8"])
        self.assertTrue(crit[0]["shortlist_text"].startswith("1. Priya Sharma"))
        self.assertFalse(crit[1]["needs_development"])
        every = self.call("/candidates/scored/all")[1]["roles"]
        self.assertEqual(len(every), 49)
        self.assertIn("Om Das", every[3]["top_candidates"])

    def test_employee_nine_box(self):
        priya = self.call("/employee/ninebox", {"emp_id": "E005"})[1]
        self.assertEqual((priya["name"], priya["nine_box"]["box"], priya["nine_box"]["label"]), ("Priya Sharma", 9, "Future leader"))
        self.assertIn("box 9 Future leader", priya["summary_text"])
        # Same placement as in the R1 grid.
        self.assertEqual(self.by_name_r1()["Karan Malhotra"]["nine_box"]["label"],
                         self.call("/employee/ninebox?name=karan")[1]["nine_box"]["label"])
        rahul = self.call("/employee/ninebox", {"name": "Rahul Mehta"})[1]
        self.assertEqual((rahul["holds_role_id"], rahul["high_risk"]), ("R1", True))
        self.assertEqual(self.call("/employee/ninebox", {"emp_id": "E999"})[0], 404)

    def by_name_r1(self):
        return {r["name"]: r for r in score_candidates(server.candidates_payload("R1"))["ranked"]}

    def test_approve_by_role_without_plan_id(self):
        _, plan = self.call("/plans", {"role_id": "Engineering Manager, Platform", "candidates": []})
        self.assertEqual(plan["role_id"], "R2")
        status, approved = self.call("/plans/approve", {"role_id": "R2", "approved_by": "HRBP Kavita"})
        self.assertEqual((status, approved["plan_id"], approved["status"]), (200, plan["plan_id"], "APPROVED"))
        # Nothing left pending for R2, so a second approval finds nothing.
        self.assertEqual(self.call("/plans/approve", {"role_id": "R2", "approved_by": "x"})[0], 404)

    def test_save_with_blank_fields_infers_role_and_shortlist(self):
        status, plan = self.call("/plans", {"role_id": "", "departing_emp_id": "", "candidates": "", "development_plans": ""})
        self.assertEqual((status, plan["role_id"], plan["departing_emp_id"]), (201, "R1", "E001"))
        self.assertEqual(plan["candidates"][0]["name"], "Priya Sharma")
        self.assertIsNone(plan["development_plans"])
        status, approved = self.call("/plans/approve", {"plan_id": "", "role_id": "", "approved_by": "HRBP Kavita"})
        self.assertEqual((status, approved["plan_id"]), (200, plan["plan_id"]))

    def test_save_with_query_parameters(self):
        status, plan = self.call("/plans?role_id=R3&departing_emp_id=E027", {})
        self.assertEqual((status, plan["role_id"]), (201, "R3"))

    def test_zz_delete_clears_plans(self):
        self.call("/plans", {"role_id": "R1"})
        req = urllib.request.Request(self.base + "/plans", method="DELETE", headers={"X-API-Key": "test-key"})
        with urllib.request.urlopen(req) as r:
            self.assertGreater(json.loads(r.read())["deleted"], 0)
        self.assertEqual(self.call("/plans")[1], [])

    def debug_requests(self, method="GET", key="test-key"):
        req = urllib.request.Request(self.base + "/debug/requests", method=method,
                                     headers={"X-API-Key": key} if key else {})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_debug_buffer_records_request_with_key_redacted(self):
        self.assertEqual(self.debug_requests(key=None)[0], 401)
        self.call("/candidates/scored?probe=1", {"role_id": "R2", "marker": "debug-test"})
        status, data = self.debug_requests()
        self.assertEqual(status, 200)
        latest = data["requests"][0]
        self.assertEqual((latest["method"], latest["path"]), ("POST", "/candidates/scored?probe=1"))
        self.assertIn("debug-test", latest["body"])
        self.assertEqual(latest["resolved_role_id"], "R2")
        self.assertEqual(latest["status"], 200)
        key_header = next(v for k, v in latest["headers"].items() if k.lower() == "x-api-key")
        self.assertEqual(key_header, "***")
        self.assertNotIn("test-key", json.dumps(data))
        # The debug endpoint and /health don't record themselves.
        self.assertFalse(any(r["path"].startswith(("/debug", "/health")) for r in data["requests"]))

    def test_debug_buffer_delete_clears(self):
        self.call("/roles")
        status, cleared = self.debug_requests("DELETE")
        self.assertEqual(status, 200)
        self.assertGreater(cleared["cleared"], 0)
        self.assertEqual(self.debug_requests()[1]["count"], 0)

    def test_nested_body_role_id(self):
        self.assertEqual(self.call("/candidates/scored", {"input": {"role_id": "R3"}})[1]["role_id"], "R3")
        self.assertEqual(self.call("/profile", {"parameters": {"role_id": "R2"}})[1]["role_id"], "R2")
        self.assertEqual(self.call("/ninebox", {"body": json.dumps({"role_id": "R3"})})[1]["role_id"], "R3")
        self.assertEqual(self.call("/employee", {"args": {"emp_id": "E005"}})[1]["name"], "Priya Sharma")
        # Flat body still wins over a nested value, and the body wins over the query string.
        self.assertEqual(self.call("/profile", {"role_id": "R1", "input": {"role_id": "R3"}})[1]["role_id"], "R1")
        self.assertEqual(self.call("/profile?role_id=R1", {"input": {"role_id": "R3"}})[1]["role_id"], "R3")

    def test_unknown_ids(self):
        self.assertEqual(self.call("/employees/E999")[0], 404)
        self.assertEqual(self.call("/plans/P-NOPE")[0], 404)


if __name__ == "__main__":
    unittest.main()

    def test_critical_follows_rule_not_a_fixed_list(self):
        old = server.EMPLOYEES["E013"]["years_at_company"]
        try:
            server.EMPLOYEES["E013"]["years_at_company"] = 4.0   # R2 holder drops to 5 years or less
            self.assertFalse(server._is_critical(server.EMPLOYEES["E013"]))
        finally:
            server.EMPLOYEES["E013"]["years_at_company"] = old
        self.assertFalse(server._is_critical({"years_at_company": 12, "level_rank": 6}))
        self.assertTrue(server._is_critical({"years_at_company": 5.1, "level_rank": 7}))
