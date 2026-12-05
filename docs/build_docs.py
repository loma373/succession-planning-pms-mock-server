"""Builds the four DOCX files for the Purple Fabric knowledge bases (standard library only).

Run:  python3 docs/build_docs.py
Writes into docs/:
  Role_Success_Profiles.docx      -> KB_RoleProfiles
  Course_Catalogue.docx           -> KB_CourseCatalogue
  Talent_Succession_Policy.docx   -> KB_TalentPolicy
  Handover_Rahul_Mehta.docx       -> KB_Handover_RahulMehta

Role requirements and courses come from data/*.json, so the documents always match the API.
All people, numbers and companies are fictional.
"""

import json
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = Path(__file__).resolve().parent


# ---------- minimal DOCX writer ----------
class Doc:
    def __init__(self):
        self.body = []

    def _run(self, text, bold=False):
        rpr = "<w:rPr><w:b/></w:rPr>" if bold else ""
        return f'<w:r>{rpr}<w:t xml:space="preserve">{escape(str(text))}</w:t></w:r>'

    def h(self, text, level=1):
        self.body.append(f'<w:p><w:pPr><w:pStyle w:val="Heading{level}"/></w:pPr>{self._run(text)}</w:p>')

    def p(self, text, bold_lead=None):
        runs = (self._run(bold_lead, True) if bold_lead else "") + self._run(text)
        self.body.append(f"<w:p>{runs}</w:p>")

    def bullets(self, items):
        for item in items:
            if isinstance(item, tuple):
                self.p(item[1], bold_lead=f"• {item[0]}: ")
            else:
                self.p(f"• {item}")

    def table(self, header, rows):
        def cell(text, bold=False):
            return (f'<w:tc><w:tcPr><w:tcW w:w="0" w:type="auto"/></w:tcPr>'
                    f"<w:p>{self._run(text, bold)}</w:p></w:tc>")
        border = "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="808080"/>'
                         for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
        xml = [f'<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblBorders>{border}</w:tblBorders></w:tblPr>']
        xml.append("<w:tr>" + "".join(cell(h, True) for h in header) + "</w:tr>")
        for r in rows:
            xml.append("<w:tr>" + "".join(cell(c) for c in r) + "</w:tr>")
        xml.append("</w:tbl>")
        self.body.append("".join(xml))
        self.body.append("<w:p/>")

    def save(self, path):
        ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {ns}><w:body>'
                    + "".join(self.body)
                    + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" '
                      'w:bottom="1134" w:left="1134" w:header="0" w:footer="0" w:gutter="0"/></w:sectPr>'
                      "</w:body></w:document>")
        styles = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles {ns}>'
                  '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/>'
                  '<w:sz w:val="22"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120"/>'
                  "</w:pPr></w:pPrDefault></w:docDefaults>"
                  '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
                  + "".join(
                      f'<w:style w:type="paragraph" w:styleId="Heading{i}"><w:name w:val="heading {i}"/>'
                      f'<w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:keepNext/>'
                      f'<w:spacing w:before="{240 if i == 1 else 180}" w:after="80"/><w:outlineLvl w:val="{i-1}"/></w:pPr>'
                      f'<w:rPr><w:b/><w:sz w:val="{36 if i == 1 else 28 if i == 2 else 24}"/></w:rPr></w:style>'
                      for i in (1, 2, 3))
                  + "</w:styles>")
        content_types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                         '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                         '<Default Extension="xml" ContentType="application/xml"/>'
                         '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                         '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
                         "</Types>")
        rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
                "</Relationships>")
        doc_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                    "</Relationships>")
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", content_types)
            z.writestr("_rels/.rels", rels)
            z.writestr("word/document.xml", document)
            z.writestr("word/styles.xml", styles)
            z.writestr("word/_rels/document.xml.rels", doc_rels)


profiles = json.loads((DATA / "role_profiles.json").read_text())
roles = {r["role_id"]: r for r in json.loads((DATA / "roles.json").read_text())}
courses = json.loads((DATA / "courses.json").read_text())

FICTION = "All names, figures and organisations in this document are fictional and created for a hackathon demo."

# ---------- 1. Role success profiles ----------
ROLE_TEXT = {
    "R1": ("Leads the Sales Operations function: forecasting, sales planning, CRM governance, territory design "
           "and the commercial operating rhythm for a 12-person team.",
           ["Own the monthly sales forecast and the quarterly business review with the CRO",
            "Set and manage the Sales Operations budget",
            "Run CRM governance and data quality across regions",
            "Design territories and quotas with Finance and Sales leadership",
            "Develop managers and analysts in the team; succession for key roles"]),
    "R2": ("Leads the Platform engineering group: reliability, cloud architecture and delivery for shared "
           "services used by every product team.",
           ["Own platform roadmap and reliability targets",
            "Set architecture standards and review major designs",
            "Manage the platform budget, including cloud spend",
            "Hire, coach and grow engineering managers and senior engineers"]),
    "R3": ("Leads financial control: month-end close, statutory reporting under IFRS, internal controls and audit.",
           ["Own month-end and year-end close",
            "Lead statutory reporting under IFRS",
            "Run the internal controls framework and external audit",
            "Partner with business heads on financial planning"]),
}
GOOD = {
    "Leadership": "Sets direction, makes the team accountable and leads through change.",
    "Stakeholder Management": "Builds trust with senior leaders, handles conflicting priorities and negotiates outcomes.",
    "Strategic Thinking": "Links day-to-day work to multi-year goals and spots risks and opportunities early.",
    "People Development": "Coaches, gives honest feedback and grows successors.",
    "Domain Expertise": "Deep knowledge of the function's tools, data and processes.",
    "Decision Making": "Makes timely decisions with incomplete information and owns the result.",
}
d = Doc()
d.h("Role Success Profiles: Senior Roles")
d.p("Document type: Role success profile. Used by the Succession Navigator to define what each senior role needs. "
    "Competency targets use the 1 to 5 scale from the performance management system. " + FICTION)
for rid, prof in profiles.items():
    role = roles[rid]
    purpose, resp = ROLE_TEXT[rid]
    d.h(f"{prof['title']} (role ID {rid})", 1)
    d.p(f"Department: {role['department']}. Grade: {role['grade']}. Criticality: {role['criticality']}. Current status: {role['status']}.")
    d.h("Purpose of the role", 2)
    d.p(purpose)
    d.h("Key responsibilities", 2)
    d.bullets(resp)
    d.h("Competency targets", 2)
    d.table(["Competency", "Target level (1-5)", "What good looks like"],
            [[c, f"{t}", GOOD[c]] for c, t in prof["competency_targets"].items()])
    d.h("Experience and skills required", 2)
    d.bullets([("Minimum overall KPI (trend-adjusted, last 3 years)", f"{prof['min_kpi']} out of 5"),
               ("Minimum total experience", f"{prof['min_years_experience']} years"),
               ("Minimum years leading people", f"{prof['min_years_leading']} years"),
               ("Required skills", ", ".join(prof["required_skills"])),
               ("Eligible grades for succession", ", ".join(prof["eligible_grades"]))])
    d.h("Scoring weights", 2)
    d.table(["Dimension", "Weight"], [[k.capitalize(), f"{int(v * 100)}%"] for k, v in prof["weights"].items()])
    d.p(f"Ready now: fit score {prof['bands']['ready_now']} or more. Ready in 6-12 months: "
        f"{prof['bands']['ready_soon']} to {prof['bands']['ready_now']}. Ready in 1-2+ years: below {prof['bands']['ready_soon']}.")
d.save(OUT / "Role_Success_Profiles.docx")

# ---------- 2. Course catalogue ----------
WHEN = {
    "Stakeholder Management": "the candidate struggles to influence senior leaders or manage competing priorities",
    "Leadership": "the candidate has limited experience leading managers or leading through change",
    "Strategic Thinking": "the candidate focuses on short-term delivery and needs a longer-range view",
    "People Development": "the candidate needs to coach others and build successors",
    "Decision Making": "the candidate hesitates on decisions or escalates too often",
    "Budgeting": "the candidate has not owned a budget",
    "Sales Forecasting": "the candidate lacks hands-on forecasting experience",
    "CRM Analytics": "the candidate needs stronger CRM data and reporting skills",
    "Cloud Architecture": "the candidate needs to lead cloud architecture decisions",
    "System Design": "the candidate needs to review large-scale designs",
    "IFRS Reporting": "the candidate needs current IFRS knowledge",
    "Audit Management": "the candidate has not led an external audit",
}
d = Doc()
d.h("Learning and Development Catalogue")
d.p("Document type: Course catalogue. Used by the Development Planner to build plans that close specific gaps. "
    "Plans follow the 70-20-10 model: about 70% on-the-job stretch assignments, 20% learning from others "
    "(mentoring), 10% formal courses. " + FICTION)
d.h("Summary table", 2)
d.table(["ID", "Title", "Builds", "Level", "Weeks", "Format", "70-20-10 type"],
        [[c["id"], c["title"], c["builds"], c["level"], str(c["duration_weeks"]), c["format"], c["type"]] for c in courses])
for c in courses:
    d.h(f"{c['id']}: {c['title']}", 2)
    d.bullets([("Builds", c["builds"]), ("Level", c["level"]), ("Duration", f"{c['duration_weeks']} weeks"),
               ("Format", c["format"]), ("70-20-10 type", c["type"])])
    d.p(f"Recommend when {WHEN.get(c['builds'], 'the candidate has a gap in ' + c['builds'])}.")
d.save(OUT / "Course_Catalogue.docx")

# ---------- 3. Talent and succession policy ----------
d = Doc()
d.h("Talent and Succession Policy")
d.p("Document type: HR policy. Version 2.1, effective 1 April 2026. Owner: Head of Talent. " + FICTION)
d.h("1. Purpose", 2)
d.p("To fill senior roles from inside the company wherever a suitable successor exists, to make succession "
    "decisions fair and explainable, and to develop people who are close to ready.")
d.h("2. When succession planning starts", 2)
d.bullets(["Within 2 working days of a resignation in a senior (L7) role.",
           "Every quarter for all roles marked High criticality, even when no one is leaving.",
           "A role with no ready-now successor is reported to the leadership team as a key-role risk."])
d.h("2.1 High-risk and critical positions", 3)
d.p("A position is high risk when its holder has been with the company for more than 5 years and is in one of the "
    "top 3 levels (L5, L6 or L7). Losing such a person takes long company knowledge with them. HR reviews the list "
    "of high-risk positions every quarter.")
d.p("A position is critical when its holder is at the top level (L7) and has been with the company for more "
    "than 5 years. Criticality follows this rule, not a fixed list: a role becomes critical as soon as its holder "
    "meets it. Today that covers R1 Head of Sales Operations, R2 Engineering Manager, Platform, R3 Finance "
    "Controller and the Heads of Marketing, Customer Success, Product, Operations and Human Resources. "
    "Every critical position must have a success profile and a succession plan.")
d.h("3. How candidates are assessed", 2)
d.p("Candidates come from the same department, in the eligible grades for the role. Each candidate gets a fit "
    "score from 0 to 100 made of five weighted parts:")
d.table(["Part", "Weight", "How it is measured"], [
    ["KPI performance", "35%", "Overall KPI for the last 3 years, weighted 20/30/50 towards the most recent year, adjusted for the trend and calibrated for manager leniency"],
    ["Competencies", "30%", "Ratings against the role's competency targets; each gap reduces the score in proportion to its size"],
    ["Experience", "15%", "Total years and years leading people against the role's minimums"],
    ["Skills", "10%", "Share of the role's required skills the candidate has"],
    ["Potential", "10%", "Talent review potential rating: High, Medium or Low"]])
d.h("3.1 Manager calibration", 3)
d.p("Some managers rate generously and others strictly. Before scoring, the difference between a manager's team "
    "average and the company average for that year is removed from each rating. This applies only when the manager "
    "rated at least 3 people that year.")
d.h("3.2 Trend", 3)
d.p("A rising KPI adds up to 0.3 to the effective KPI, and a falling KPI removes up to 0.3. A strong all-years "
    "average does not outweigh a clear recent decline.")
d.h("3.3 The 9-box grid", 3)
d.p("Every candidate is also placed on the 9-box grid. Performance is the calibrated, trend-adjusted KPI: High at "
    "4.0 or above, Medium from 3.5, otherwise Low. Potential is the talent review rating. The grid is used to "
    "discuss talent in calibration meetings; the readiness decision uses the full fit score.")
d.table(["", "Low potential", "Medium potential", "High potential"], [
    ["High performance", "6 Trusted professional", "8 High performer", "9 Future leader"],
    ["Medium performance", "3 Effective contributor", "5 Core player", "7 High potential"],
    ["Low performance", "1 Under-performer", "2 Inconsistent performer", "4 Rough diamond"]])
d.p("Succession candidates normally come from boxes 7, 8 and 9. People in box 9 who are not ready yet get "
    "development priority.")
d.h("4. Readiness bands", 2)
d.table(["Band", "Fit score", "What happens"], [
    ["Ready now", "85 or more", "Can be appointed or made acting role holder. HR confirms interest first."],
    ["Ready in 6-12 months", "65 to 84.9", "Gets an individual development plan with a 90-day review."],
    ["Ready in 1-2+ years", "Below 65", "Stays in the long-term talent pool and is reviewed yearly."]])
d.p("If no internal candidate reaches the ready-in-6-12-months band, HR prepares an external hiring brief listing "
    "the gaps an external hire must cover.")
d.h("5. Individual development plans", 2)
d.bullets(["Every plan targets the candidate's specific gaps, largest gap first.",
           "Plans follow the 70-20-10 model: at least one stretch assignment, one mentoring arrangement and no more than two formal courses at a time.",
           "Where the outgoing role holder is serving notice, they mentor the lead successor weekly during the notice period.",
           "Each plan has milestones and a reassessment of the fit score after 90 days.",
           "Plans last no longer than 12 months."])
d.h("6. Aspiration and consent", 2)
d.p("A candidate's stated career aspiration is recorded but is not part of the fit score. HR speaks to every "
    "shortlisted candidate before a plan is shared, and nobody is placed on a development plan for a role they do "
    "not want.")
d.h("7. Fairness", 2)
d.bullets(["Gender, age, religion, caste, marital status, disability and other protected characteristics are never used in scoring.",
           "Shortlists are checked for imbalance before approval.",
           "Every recommendation shows how its score was calculated."])
d.h("8. Confidentiality", 2)
d.p("Succession shortlists, scores and plans are confidential. Only HR business partners, the Head of Talent and "
    "the hiring leader may see them. Candidates see only their own development plan.")
d.h("9. Approval", 2)
d.p("AI-generated succession recommendations are advisory. A succession plan takes effect only after an HR "
    "business partner approves it, and the approver's name and time are recorded.")
d.save(OUT / "Talent_Succession_Policy.docx")

# ---------- 4. Handover notes ----------
d = Doc()
d.h("Handover Notes: Head of Sales Operations")
d.p("Document type: Handover notes. Outgoing role holder: Rahul Mehta (E001). Last working day: 19 February 2027. "
    "For the successor and the acting role holder. " + FICTION)
d.h("1. What the role really involves", 2)
d.bullets(["About 40% of my time goes on the forecast and the quarterly business review (QBR).",
           "About 25% on CRM governance and data quality: if the CRM is wrong, every number we report is wrong.",
           "About 20% on people: two senior managers, coaching, hiring.",
           "About 15% on budget, vendors and ad-hoc requests from the CRO."])
d.h("2. Key stakeholders", 2)
d.table(["Person", "Role", "What they need from Sales Ops", "Tips"], [
    ["Vandana Rao", "Chief Revenue Officer", "Accurate forecast by the 3rd working day; QBR pack", "Wants the one-page summary first, detail only if asked"],
    ["Imran Sheikh", "Finance Business Partner", "Forecast vs budget; quota changes", "Agree numbers with him before the CRO sees them"],
    ["Regional sales heads (4)", "North, South, West, East", "Territory and quota decisions; CRM fixes", "Weekly 30-minute call; the West head escalates fast"],
    ["Lakshmi Iyer", "IT, CRM platform owner", "Change requests, licence counts", "Raise changes before the 10th for next month's release"]])
d.h("3. Recurring processes", 2)
d.h("3.1 Monthly forecast", 3)
d.p("Regions submit in the CRM by the last working day. Sunil's planning team consolidates on day 1, I review with "
    "Imran on day 2, and the forecast goes to the CRO on day 3. Watch the West region: they commit late and revise "
    "often.")
d.h("3.2 Quarterly business review", 3)
d.p("The QBR pack is drafted in weeks 10-11 of each quarter. Anita owns the slides; I own the story and the "
    "risks page. The CRO always asks about pipeline coverage and the top 10 deals.")
d.h("3.3 Vendor renewals", 3)
d.p("Sales Operations owns three vendor contracts: the CRM add-on for forecasting (renews every April), the "
    "data-enrichment service (renews every October) and the sales training provider (renews every January).")
d.bullets(["Start each renewal 90 days before the end date. Ask the vendor for usage data first.",
           "Compare usage with licence count: we cut 15% of unused CRM add-on licences at the last renewal.",
           "Get two competing quotes for anything over INR 20 lakh a year, even if we plan to stay.",
           "Procurement (contact: Ramesh Pai) runs the paperwork; Sales Ops owns the business case and negotiation.",
           "Finance must approve any increase above 5%. Imran needs 2 weeks' notice.",
           "The October data-enrichment renewal is open now: the vendor proposed a 12% increase. My recommendation is to push back to 5% using last year's usage drop."])
d.h("3.4 CRM governance", 3)
d.p("A monthly data-quality report goes to regional heads. Opportunities without a close date or next step are "
    "flagged automatically. Any change to stages or fields needs my sign-off and must go to IT before the 10th.")
d.h("3.5 Budget", 3)
d.p("The annual Sales Ops budget is about INR 3.2 crore, mostly people and tools. The draft is due to Finance in "
    "January. Tools are 30% of spend and the easiest place to find savings.")
d.h("4. Open issues at handover", 2)
d.bullets(["Data-enrichment vendor renewal (see 3.3), decision due by 15 January.",
           "Territory redesign for the South region is half done; the proposal is in the shared drive.",
           "Two analyst roles are open in Sunil's team.",
           "The CRO has asked for a weekly pipeline email; a draft format is agreed but not started."])
d.h("5. Advice for my successor", 2)
d.bullets(["Spend the first month with each regional head; trust comes before process changes.",
           "Keep the forecast calendar fixed. The CRO values predictability over speed.",
           "Agree numbers with Finance before any senior meeting. Never surprise Imran.",
           "Protect time for coaching the two senior managers; they are the bench for this role."])
d.save(OUT / "Handover_Rahul_Mehta.docx")

print("Wrote:", ", ".join(p.name for p in sorted(OUT.glob("*.docx"))))
