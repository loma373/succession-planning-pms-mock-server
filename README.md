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
python3 -m unittest discover tests  # 11 tests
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

| Tool name | Method | URL | Description to paste (the orchestrator reads this) |
|---|---|---|---|
| get_role_profile | GET | `/roles/{role_id}/profile` | Returns the success profile of a senior role: competency targets, minimum KPI, experience, skills, weights and readiness bands. |
| get_candidates | GET | `/roles/{role_id}/candidates` | Returns every eligible internal candidate for a senior role with 5 years of KPI history, competencies, skills, potential, aspiration, plus manager calibration data. Input to score_candidates. |
| get_scored_candidates | GET | `/roles/{role_id}/candidates/scored` | Returns candidates already scored and ranked with readiness bands, gaps and explanations. Use when a ranked shortlist is needed. |
| get_employee | GET | `/employees/{emp_id}` | Returns one employee's profile and KPI history. |
| get_key_role_risk | GET | `/roles/risk` | Lists senior roles and whether each has a ready-now successor who wants the role. |
| save_succession_plan | POST | `/plans` | Saves a succession plan (role_id, departing_emp_id, candidates, development_plans). Status starts as PENDING_HR_APPROVAL. |
| get_succession_plans | GET | `/plans?role_id={role_id}` | Lists saved succession plans for a role, with status and approver. |
| approve_plan | POST | `/plans/{plan_id}/approve` | Approves a succession plan. Body: approved_by (required), comment. Only call when an HR user explicitly approves. |

Role IDs: `R1` Head of Sales Operations (holder resigning), `R2` Engineering Manager Platform, `R3` Finance Controller.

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

Also: Finance Controller (R3) has no ready-now successor, so it shows up in the risk view.
