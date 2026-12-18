"""Demo data: one demo candidate and three demo jobs. Safe to run repeatedly."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import FileBlob, Job, Profile, StoredFile, User
from .security import hash_password
from .storage import upload_root

DEMO_RESUME_ID = "demo-resume"
DEMO_RESUME_KEY = "demo/demo-resume.pdf"
# A tiny valid one-page PDF. It is a placeholder for the demo persona, not a real resume.
DEMO_RESUME_PDF = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"
)


def demo_profile_data(email: str) -> dict:
    return {
        "name": "Asha Verma",
        "email": email,
        "phone": "+91 98765 43210",
        "education": "B.Sc. Statistics · 2025",
        "skills": "Excel · SQL · Communication · Research",
        "experience": "",
        "resume": "Asha_Verma_Resume.pdf",
        "resumeFileId": DEMO_RESUME_ID,
    }


def ensure_demo_resume(db: Session, user: User) -> None:
    use_db = get_settings().storage_backend == "db"
    key = "db" if use_db else DEMO_RESUME_KEY
    if not use_db:
        path = upload_root() / DEMO_RESUME_KEY
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_bytes(DEMO_RESUME_PDF)
    record = db.get(StoredFile, DEMO_RESUME_ID)
    if not record:
        record = StoredFile(id=DEMO_RESUME_ID, user_id=user.id, kind="resume", original_name="Asha_Verma_Resume.pdf",
                            content_type="application/pdf", size=len(DEMO_RESUME_PDF), storage_key=key)
        db.add(record)
        db.flush()
    else:
        record.storage_key = key
    if use_db and not db.get(FileBlob, DEMO_RESUME_ID):
        db.add(FileBlob(file_id=DEMO_RESUME_ID, data=DEMO_RESUME_PDF))
    profile = db.scalar(select(Profile).where(Profile.user_id == user.id))
    if profile and not (profile.data or {}).get("resumeFileId") and (profile.data or {}).get("resume") == "Asha_Verma_Resume.pdf":
        profile.data = {**profile.data, "resumeFileId": DEMO_RESUME_ID}


def seed(db: Session) -> None:
    settings = get_settings()
    demo_email = settings.demo_email.lower()
    user = db.query(User).filter(User.email == demo_email).first()
    if not user:
        user = User(email=demo_email, name="Asha Verma", password_hash=hash_password(settings.demo_password))
        db.add(user)
        db.flush()
        db.add(Profile(user_id=user.id, data=demo_profile_data(demo_email)))
        db.flush()
    ensure_demo_resume(db, user)
    jobs=[
      {"id":"acme-data","title":"Data Analyst","company":"Acme Technologies","location":"Mumbai · Hybrid","type":"Full-time","summary":"Turn business data into clear reports and practical insights for product and operations teams.","original_text":"Data Analyst — Acme Technologies\nLocation: Mumbai · Hybrid\nType: Full-time\n\nThe Data Analyst will turn business data into clear reports and practical insights for product and operations teams. Responsibilities include analyzing operational datasets, building recurring reports and dashboards, and partnering with business teams to explain findings. Required: 2+ years working with data, SQL, and Excel or spreadsheet analysis. Preferred: Python and experience with dashboards. Application process: Resume, application questions, short recruiter call. Deadline: Not stated.","skills":["SQL","Excel","Data visualization","Python"],"required":["2+ years working with data","SQL","Excel or spreadsheet analysis"],"preferred":["Python","Experience with dashboards"],"responsibilities":["Analyze operational datasets","Build recurring reports and dashboards","Partner with business teams to explain findings"],"process":["Resume","Application questions","Short recruiter call"],"deadline":"Not stated","source":"Company job description","apply_mode":"partner"},
      {"id":"northstar-ux","title":"UX Research Intern","company":"Northstar Labs","location":"Mumbai · Remote","type":"Internship","summary":"Support user research, synthesize qualitative findings and help product teams make evidence-informed decisions.","original_text":"UX Research Intern — Northstar Labs\nLocation: Mumbai · Remote\nType: Internship\n\nSupport user research, synthesize qualitative findings and help product teams make evidence-informed decisions. Responsibilities include supporting interviews and usability studies, synthesizing notes into themes, and creating research readouts. Required: current student or recent graduate and strong written communication. Preferred: Figma and a prior research project. Application process: Resume, portfolio, application questions. Deadline: October 18, 2026.","skills":["Research","Figma","Interviewing","Writing"],"required":["Current student or recent graduate","Strong written communication"],"preferred":["Figma","Prior research project"],"responsibilities":["Support interviews and usability studies","Synthesize notes into themes","Create research readouts"],"process":["Resume","Portfolio","Application questions"],"deadline":"October 18, 2026","source":"Employer-submitted demo job","apply_mode":"external"},
      {"id":"orbit-support","title":"Customer Support Specialist","company":"Orbit Cloud","location":"Pune · Hybrid","type":"Full-time","summary":"Help customers solve product questions through clear communication, troubleshooting and thoughtful follow-up.","original_text":"Customer Support Specialist — Orbit Cloud\nLocation: Pune · Hybrid\nType: Full-time\n\nHelp customers solve product questions through clear communication, troubleshooting and thoughtful follow-up. Responsibilities include responding to customer questions, documenting recurring issues, and coordinating with product and engineering. Required: strong written communication and comfort with customer-facing work. Preferred: SaaS support experience and CRM familiarity. Application process: Resume, scenario questions, interview. Deadline: October 12, 2026.","skills":["Communication","Troubleshooting","CRM"],"required":["Strong written communication","Comfort with customer-facing work"],"preferred":["SaaS support experience","CRM familiarity"],"responsibilities":["Respond to customer questions","Document recurring issues","Coordinate with product and engineering"],"process":["Resume","Scenario questions","Interview"],"deadline":"October 12, 2026","source":"Public demo feed","apply_mode":"external"}
    ]

    common=[
      {"key":"name","label":"What is your full name?","hint":"We will use this exactly as it appears on your application.","type":"text","required":True,"prefillKey":"name"},
      {"key":"email","label":"What email should the employer use?","hint":"Use an address you check regularly.","type":"email","required":True,"prefillKey":"email"}
    ]
    forms={
      "acme-data": common + [{"key":"phone","label":"What is your phone number?","hint":"Use a 10-digit number.","type":"tel","required":True,"prefillKey":"phone"},{"key":"resume","label":"Which resume should we use?","hint":"Choose your resume file. This demo build records only the file name; the file itself is not uploaded.","type":"file","required":True,"prefillKey":"resume","accept":".pdf,.doc,.docx"},{"key":"authorization","label":"Are you authorized to work in India?","hint":"Choose one answer.","type":"choice","required":True,"sensitive":True,"choices":["Yes","No","I am not sure","Prefer not to say"]},{"key":"why","label":"Why are you interested in this role?","hint":"Write in your own words.","type":"textarea","required":True,"validation":{"minLength":20}},{"key":"support","label":"Optional support request","hint":"Optional.","type":"note","required":False}],
      "northstar-ux": common + [{"key":"resume","label":"Which resume should we use?","hint":"Choose your resume file. This demo build records only the file name; the file itself is not uploaded.","type":"file","required":True,"prefillKey":"resume","accept":".pdf,.doc,.docx"},{"key":"studentStatus","label":"Are you currently a student or recent graduate?","hint":"Choose one.","type":"choice","required":True,"sensitive":True,"choices":["Current student","Recent graduate","Neither","Prefer not to say"]},{"key":"portfolio","label":"Where can the team view your portfolio?","hint":"Optional portfolio link.","type":"text","required":False},{"key":"why","label":"What interests you about UX research?","hint":"Mention a relevant project if useful.","type":"textarea","required":True,"validation":{"minLength":20}}],
      "orbit-support": common + [{"key":"phone","label":"What is your phone number?","hint":"Use the number you want a recruiter to call.","type":"tel","required":True,"prefillKey":"phone"},{"key":"resume","label":"Which resume should we use?","hint":"Choose your resume file. This demo build records only the file name; the file itself is not uploaded.","type":"file","required":True,"prefillKey":"resume","accept":".pdf,.doc,.docx"},{"key":"authorization","label":"Are you authorized to work in India?","hint":"Choose one answer.","type":"choice","required":True,"sensitive":True,"choices":["Yes","No","I am not sure","Prefer not to say"]},{"key":"scenario","label":"How would you respond to a frustrated customer?","hint":"Give a short example.","type":"textarea","required":True,"validation":{"minLength":20}},{"key":"support","label":"Optional note for the employer","hint":"Optional.","type":"note","required":False}]
    }
    for x in jobs:
        existing = db.get(Job, x["id"])
        if not existing:
            db.add(Job(**x, form=forms[x["id"]]))
        else:
            existing.form = forms[x["id"]]
    db.commit()
