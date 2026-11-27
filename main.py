import os
from pathlib import Path

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

import analyzer
from auth import (
    clear_login_cookie,
    get_current_user,
    hash_password,
    require_user,
    set_login_cookie,
    verify_password,
)
from database import get_db, init_db
from models import Prediction, User

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="Nexora")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

# Create tables on startup (safe to run repeatedly: only missing tables are created)
try:
    init_db()
except Exception as e:  # don't crash the whole app if the DB is briefly unreachable
    print("DB INIT ERROR:", e)

# Locally we serve /public ourselves. On Vercel, files in /public are served by its CDN at the site root.
if os.getenv("VERCEL"):
    templates.env.globals["css_url"] = "/style.css"
else:
    app.mount("/static-local", StaticFiles(directory=str(BASE_DIR / "public")), name="public")
    templates.env.globals["css_url"] = "/static-local/style.css"

# ---------------------------------------------------------------- constants
SKILL_CATEGORIES = {
    "Programming languages": ["Python", "Java", "C++", "C", "JavaScript"],
    "CS fundamentals": ["DSA", "Algorithms", "OS", "DBMS", "CN"],
    "Web development": ["React", "Node.js", "HTML/CSS", "Django", "Flask"],
    "Data and AI": ["ML", "SQL", "Data Analysis", "Deep Learning", "NLP"],
    "Other": ["Cloud", "System Design", "CP", "Git", "Problem Solving", "Aptitude", "Communication Skills"],
}
ALL_SKILLS = {s for group in SKILL_CATEGORIES.values() for s in group}

GOALS = ["Any IT job", "Mid-tier product", "Top product"]
GOAL_HELP = {
    "Any IT job": "3-6 LPA",
    "Mid-tier product": "8-15 LPA",
    "Top product": "25+ LPA",
}
DOMAINS = list(analyzer.DOMAIN_SKILL_MAP.keys())

BREAKDOWN_ROWS = [
    ("cgpa", "CGPA"),
    ("skills", "Skills (domain-weighted)"),
    ("projects", "Projects"),
    ("internships", "Internships"),
    ("domain_fit", "Domain fit"),
    ("backlogs", "Backlogs"),
]

TIER_LABELS = {"mass": "Mass recruiter", "mid": "Mid-tier", "top": "Top product"}


def score_meta(score: int) -> dict:
    if score >= 85:
        return {"color": "#22c55e", "label": "Excellent", "msg": "You are a strong candidate. Start applying to top companies."}
    if score >= 70:
        return {"color": "#22c55e", "label": "Strong", "msg": "Great profile. You are well placed for your goal."}
    if score >= 50:
        return {"color": "#f59e0b", "label": "Decent", "msg": "A few improvements can unlock significantly better companies."}
    return {"color": "#ef4444", "label": "Needs work", "msg": "Follow the action plan below to improve fast."}


def render(request: Request, name: str, user: User | None, status_code: int = 200, **context):
    """Small helper so every page gets request, current user and shared constants."""
    context.update(user=user, tier_labels=TIER_LABELS)
    return templates.TemplateResponse(request, name, context, status_code=status_code)


def redirect(url: str) -> RedirectResponse:
    # 303 = "after this POST, go GET that page" (stops the browser re-submitting on refresh)
    return RedirectResponse(url, status_code=303)


# ---------------------------------------------------------------- home / auth
@app.get("/", response_class=HTMLResponse)
def home(user: User | None = Depends(get_current_user)):
    return redirect("/analyze" if user else "/login")


@app.get("/signup", response_class=HTMLResponse)
def signup_page(request: Request, user: User | None = Depends(get_current_user)):
    if user:
        return redirect("/analyze")
    return render(request, "signup.html", None, error=None, form={})


@app.post("/signup", response_class=HTMLResponse)
def signup(
    request: Request,
    name: str = Form(""),
    email: str = Form(""),
    password: str = Form(""),
    db: Session = Depends(get_db),
):
    name, email = name.strip(), email.strip().lower()
    form = {"name": name, "email": email}

    error = None
    if not name:
        error = "Enter your name."
    elif "@" not in email or "." not in email.split("@")[-1]:
        error = "Enter a valid email address."
    elif len(password) < 8:
        error = "Password must be at least 8 characters."
    elif len(password.encode("utf-8")) > 72:
        error = "Password is too long (max 72 bytes)."
    elif db.scalar(select(User).where(User.email == email)):
        error = "An account with this email already exists. Log in instead."

    if error:
        return render(request, "signup.html", None, status_code=400, error=error, form=form)

    user = User(name=name, email=email, password_hash=hash_password(password))
    db.add(user)
    db.commit()

    response = redirect("/analyze")
    set_login_cookie(response, user.id)
    return response


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, user: User | None = Depends(get_current_user)):
    if user:
        return redirect("/analyze")
    return render(request, "login.html", None, error=None, form={})


@app.post("/login", response_class=HTMLResponse)
def login(
    request: Request,
    email: str = Form(""),
    password: str = Form(""),
    db: Session = Depends(get_db),
):
    email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(password, user.password_hash):
        return render(
            request, "login.html", None, status_code=400,
            error="Wrong email or password.", form={"email": email},
        )
    response = redirect("/analyze")
    set_login_cookie(response, user.id)
    return response


@app.post("/logout")
def logout():
    response = redirect("/login")
    clear_login_cookie(response)
    return response


# ---------------------------------------------------------------- analyze
def render_analyze(request, user, error=None, values=None, status_code=200):
    return render(
        request, "analyze.html", user, status_code=status_code,
        error=error, values=values or {},
        skill_categories=SKILL_CATEGORIES, goals=GOALS, goal_help=GOAL_HELP, domains=DOMAINS,
    )


@app.get("/analyze", response_class=HTMLResponse)
def analyze_page(request: Request, user: User = Depends(require_user)):
    return render_analyze(request, user)


@app.post("/analyze", response_class=HTMLResponse)
async def analyze(
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    # `skills` is a multi-checkbox field, so read the raw form instead of a single Form() value
    form = await request.form()
    skills = [s for s in form.getlist("skills") if s in ALL_SKILLS]
    goal = form.get("goal", "")
    primary = form.get("primary_domain", "")
    secondary = form.get("secondary_domain", "")
    if secondary == "None" or secondary == primary:
        secondary = ""

    values = {
        "cgpa": form.get("cgpa", ""), "projects": form.get("projects", ""),
        "backlogs": form.get("backlogs", ""), "internships": form.get("internships", ""),
        "skills": skills, "goal": goal, "primary_domain": primary, "secondary_domain": secondary,
    }

    try:
        cgpa = float(values["cgpa"])
        projects = int(values["projects"])
        backlogs = int(values["backlogs"])
        internships = int(values["internships"])
    except ValueError:
        return render_analyze(request, user, "Enter valid numbers in the profile fields.", values, 400)

    error = None
    if not (0 <= cgpa <= 10):
        error = "CGPA must be between 0 and 10."
    elif not (0 <= projects <= 20):
        error = "Projects must be between 0 and 20."
    elif not (0 <= backlogs <= 20):
        error = "Backlogs must be between 0 and 20."
    elif not (0 <= internships <= 10):
        error = "Internships must be between 0 and 10."
    elif not skills:
        error = "Select at least one skill."
    elif goal not in GOALS:
        error = "Pick a placement goal."
    elif primary not in DOMAINS:
        error = "Pick a primary domain."
    elif secondary and secondary not in DOMAINS:
        error = "Pick a valid secondary domain."
    if error:
        return render_analyze(request, user, error, values, 400)

    # --- the same pipeline as the old Streamlit app ---
    score, breakdown = analyzer.calculate_score(cgpa, skills, projects, internships, backlogs, primary, secondary)
    eligible = analyzer.match_companies(cgpa, skills, backlogs, goal)
    eligible_names = [c["name"] for c in eligible]
    stretch = analyzer.get_stretch_companies(cgpa, skills, backlogs, goal, eligible_names)
    gap = analyzer.get_skills_gap(skills, goal)
    plan = analyzer.generate_action_plan(
        cgpa, skills, projects, internships, backlogs, goal, score, eligible, stretch, gap
    )

    prediction = Prediction(
        user_id=user.id, cgpa=cgpa, projects=projects, internships=internships, backlogs=backlogs,
        skills=skills, goal=goal, primary_domain=primary, secondary_domain=secondary,
        score=score, breakdown=breakdown, eligible=eligible, stretch=stretch,
        skills_gap=gap, action_plan=plan,
    )
    db.add(prediction)
    db.commit()

    return redirect(f"/results/{prediction.id}")


# ---------------------------------------------------------------- results
def get_owned_prediction(db: Session, prediction_id: int, user: User) -> Prediction:
    prediction = db.scalar(
        select(Prediction).where(Prediction.id == prediction_id, Prediction.user_id == user.id)
    )
    if not prediction:
        raise HTTPException(status_code=404, detail="Result not found")
    return prediction


@app.get("/results/{prediction_id}", response_class=HTMLResponse)
def results(
    request: Request,
    prediction_id: int,
    dream: str = "",
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    p = get_owned_prediction(db, prediction_id, user)
    eligible_names = {c["name"] for c in p.eligible}

    # Dream company tracker: the 3 companies you are closest to...
    closest = []
    for company in analyzer.COMPANIES:
        if company["name"] in eligible_names:
            continue
        g = analyzer.get_dream_company_gap(p.cgpa, p.skills, p.backlogs, company["name"])
        if g:
            closest.append(g)
    closest.sort(key=lambda g: len(g["missing"]))
    closest = closest[:3]

    # ...and the gap for the company picked in the dropdown
    dream_gap = None
    if dream:
        dream_gap = analyzer.get_dream_company_gap(p.cgpa, p.skills, p.backlogs, dream)

    return render(
        request, "results.html", user,
        p=p, meta=score_meta(p.score), breakdown_rows=BREAKDOWN_ROWS,
        closest=closest, dream=dream, dream_gap=dream_gap,
        dream_eligible=dream in eligible_names,
        company_names=[c["name"] for c in analyzer.COMPANIES],
    )


# ---------------------------------------------------------------- history + progress
@app.get("/history", response_class=HTMLResponse)
def history(request: Request, user: User = Depends(require_user), db: Session = Depends(get_db)):
    predictions = db.scalars(
        select(Prediction).where(Prediction.user_id == user.id).order_by(Prediction.created_at.desc())
    ).all()
    return render(request, "history.html", user, predictions=predictions, score_meta=score_meta)


@app.get("/progress", response_class=HTMLResponse)
def progress(request: Request, user: User = Depends(require_user), db: Session = Depends(get_db)):
    predictions = db.scalars(
        select(Prediction).where(Prediction.user_id == user.id).order_by(Prediction.created_at.asc())
    ).all()

    points = [
        {
            "label": p.created_at.strftime("%d %b, %H:%M"),
            "score": p.score,
            "id": p.id,
        }
        for p in predictions
    ]
    change = None
    if len(points) >= 2:
        change = points[-1]["score"] - points[0]["score"]

    return render(
        request, "progress.html", user,
        points=points, change=change,
        best=max((p["score"] for p in points), default=None),
    )


@app.get("/health")
def health():
    return {"status": "ok"}
