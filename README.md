# Succession Navigator: demo data, mock PMS API and knowledge-base documents

Everything Purple Fabric connects to for the hackathon demo. All people and numbers are fictional.
Standard-library Python only: nothing to install.

```
data/build_data.py        generates the mock HR data (data/*.json)
scoring/score_candidates.py  scoring logic; paste this into a Purple Fabric Custom tool
api/server.py             mock Performance Management System API (uses the same scoring file)
docs/build_docs.py        generates the 4 DOCX files for the knowledge bases (docs/*.docx)
tests/test_demo.py        checks the demo story and every endpoint
```

## Run it

```bash
python3 data/build_data.py          # only needed if you change the data
python3 docs/build_docs.py          # only needed if you change the documents
python3 -m unittest discover tests  # 27 tests
SN_API_KEY=pick-a-secret python3 api/server.py   # http://localhost:8080
```

## Make it reachable from Purple Fabric

Purple Fabric runs in the cloud, so it needs a public HTTPS URL. Pick one:

| Option | Command | Notes |
|---|---|---|
| Cloudflare quick tunnel (recommended) | `brew install cloudflared` then `cloudflared tunnel --url http://localhost:8080` | No account. Prints an `https://….trycloudflare.com` URL. The URL changes each time you restart it. |
| localtunnel | `npx localtunnel --port 8080` | No install or account. Add the header `bypass-tunnel-reminder: true` to every Purple Fabric API tool. |
| ngrok | `brew install ngrok`, sign up, `ngrok http 8080` | Needs a free account and auth token. |
| Render (stays up without your laptop) | Push this folder to GitHub, create a Web Service from it (`render.yaml` is included) | Free tier sleeps when idle; first call takes ~30s. Saved plans reset on restart. |

Always set `SN_API_KEY` when the URL is public, and add the header `X-API-Key: <your key>` to every tool.

## Purple Fabric setup

### API tools (Tools → Create Tool → API; one call per tool)

Base URL: `https://succession-navigator-pms.onrender.com` · Header on every tool: `X-API-Key: <key>`.
Purple Fabric API tools only send **static** query parameters ("dynamic parameters are not yet supported"),
so every tool that needs a value uses **POST with a JSON body**. Leave the Parameters section empty.
`role_id` accepts `R1`, `R2`, `R3` or the role title.

| Tool name | Method | URL | JSON body (sample schema) |
|---|---|---|---|
| get_role_profile | POST | `/profile` | `{"role_id": "R2"}` |
| get_candidates | POST | `/candidates` | `{"role_id": "R2"}` (input for score_candidates) |
| get_scored_candidates | POST | `/candidates/scored` | `{"role_id": "R2"}` |
| get_employee | POST | `/employee` | `{"emp_id": "E005", "name": ""}` |
| get_key_role_risk | GET | `/risk` | none |
| get_high_risk_roles | POST | `/roles/high-risk` | `{"department": ""}` (optional filter). High risk = more than 5 years at the company and level L5-L7. R1-R3 first as `Critical`, the rest `High`. |
| get_nine_box | POST | `/ninebox` | `{"role_id": "R2"}` (9-box grid: performance × potential) |
| save_succession_plan | POST | `/plans` | `{"role_id": "", "departing_emp_id": "", "candidates": "", "development_plans": ""}` |
| get_succession_plans | POST | `/plans/list` | `{"role_id": "R1"}` (newest first) |
| approve_plan | POST | `/plans/approve` | `{"plan_id": "", "role_id": "R1", "approved_by": "", "comment": ""}` |

The GET query-parameter and path-style URLs still work for curl.

Reset saved plans before the demo (don't add this as a Purple Fabric tool):

```bash
curl -X DELETE -H "X-API-Key: $SN_API_KEY" https://succession-navigator-pms.onrender.com/plans
```

### Debugging what Purple Fabric sends

The server keeps the last 30 requests in memory (not `/health` or the debug endpoint itself): time, method,
full path with query string, every header (the `X-API-Key` value shown as `***`), the raw body (first 4000
characters), the role ID it used, and the response status. Each one is also logged to stderr as a line
starting `REQUEST {...}` (body cut to 500 characters), so it shows in the Render logs.

```bash
# 1. Clear the buffer
curl -X DELETE -H "X-API-Key: $SN_API_KEY" https://succession-navigator-pms.onrender.com/debug/requests
# 2. Run the agent in Purple Fabric (e.g. ask about R3), then see exactly what arrived, newest first
curl -s -H "X-API-Key: $SN_API_KEY" https://succession-navigator-pms.onrender.com/debug/requests | python3 -m json.tool
```

Look for the agent's value (e.g. `R3`) in `path`, `headers` and `body`. The read endpoints also find
`role_id`, `emp_id`, `name` and `department` inside a wrapper such as `{"input": {"role_id": "R3"}}`,
`{"parameters": {...}}`, `{"args": {...}}`, `{"body": {...}}` or a JSON string in `text`/`body`/`input`.
A top-level value still wins over a nested one, and the body wins over the query string.
The buffer is in memory only, so it empties when Render restarts the service.

Role IDs: `R1` Head of Sales Operations (holder resigning), `R2` Engineering Manager Platform, `R3` Finance Controller.

### Why the API tools always send the same role

Purple Fabric API tools send only what was saved at design time: query parameters and the sample body are
static, and the agent's input is not sent at all (seen in `/debug/requests`). Two ways round it:

1. **Custom tool `pms_call` (recommended).** Paste `tools/pms_call.py` into Tools → Create Tool → Custom and
   set `API_KEY` in it. The agent calls `pms_call(action, role_id=..., ...)` and the tool makes the HTTP call
   with the real values. Actions: scored_candidates, nine_box, role_profile, employee, high_risk_roles,
   key_role_risk, list_plans, save_plan, approve_plan.
2. **Static API tools that need no input:** `GET /candidates/scored/critical` (all critical roles, full detail) and
   `GET /candidates/scored/all` (all 49 high-risk roles, top 3 each). The agent picks its role from the result.
   Read-only: saving a plan for a specific role still needs option 1.

### Custom tool: score_candidates

Tools → Create Tool → Custom. Paste the whole of `scoring/score_candidates.py`.
The function is `score_candidates(candidates_payload)`. It takes the output of `get_candidates`, as a dict or JSON string, and uses only the `json` module.
For **Test**, paste the output of `curl -H "X-API-Key: …" <url>/roles/R1/candidates`.
If passing data between workflow steps turns out to be awkward, call `get_scored_candidates` instead: it returns exactly the same result.

### Knowledge bases (Knowledge Garden → Create New → Import)

Settings for all four: **Block** chunking, **table extraction on**, **Text Embedding 3 Small**.

| Knowledge base | File | Suggested metadata |
|---|---|---|
| KB_RoleProfiles | docs/Role_Success_Profiles.docx | doc_type=role_profile |
| KB_CourseCatalogue | docs/Course_Catalogue.docx | doc_type=course_catalogue |
| KB_TalentPolicy | docs/Talent_Succession_Policy.docx | doc_type=policy |
| KB_Handover_RahulMehta | docs/Handover_Rahul_Mehta.docx | role_id=R1, doc_type=handover |

Retrieval Test questions: "What competency level does Head of Sales Operations need for stakeholder management?",
"Which course builds stakeholder management at advanced level?", "What happens to a candidate scoring 70?",
"How did Rahul run vendor renewals?"

## The demo story (role R1, Head of Sales Operations)

| Candidate | Fit | Band | What it shows |
|---|---|---|---|
| Arjun Nair (E004) | 100 | Ready now, but doesn't want the role | Aspiration is asked, not assumed; makes R1 a key-role risk |
| **Priya Sharma (E005)** | **81.7** | **Ready in 6-12 months** | Main demo: rising KPI; gaps in stakeholder management, leadership experience, forecasting and budgeting skills |
| Meera Iyer (E006) | 77.0 | Ready in 6-12 months | Higher all-years average than Priya but falling, so ranks lower |
| Karan Malhotra (E009) | 70.7 | Ready in 6-12 months | Lenient manager: ratings corrected by −0.79 |
| Anita Desai (E002) | 70.5 | Ready in 6-12 months | Solid but low potential |

9-box grid for R1: box 9 Future leader = Arjun, Priya; box 5 Core player = Meera, Karan, Neha; box 3 = Anita, Deepak; box 2 = Sunil.

Also: Finance Controller (R3) has no ready-now successor, so it shows up in the risk view.

## Organisation data

100 fictional employees in 8 departments, levels L2 to L7. Every employee has `years_at_company`
(to 4 December 2026) and `level_rank` (L7 = 7). 49 positions are high risk (more than 5 years and L5-L7).
A position is **critical** when its holder is at L7 and has more than 5 years at the company; this is worked out
from the data, not a fixed list (`CRITICAL_LEVEL` and `CRITICAL_MIN_YEARS` in `api/server.py`). With today's data
that is 8 roles: R1-R3 (formal profiles) plus R4-R8 (Heads of Marketing, Customer Success, Product, Operations
and HR). The 46 high-risk positions beyond R1-R3 get role IDs R4 to R49 with a success profile
generated from the holder's level and skills (candidates: same department, one or two levels below), so
scoring, the 9-box and plans work for them too. `/roles`, `/risk` and `/candidates/scored/critical` list the critical roles. People added beyond the original 38 are at L4 and below in Sales
Operations, Engineering and Finance (so the R1-R3 candidate pools don't change) or in five new departments,
and the company KPI averages used for calibration are unchanged.
