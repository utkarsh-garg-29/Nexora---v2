import json
import os
from pathlib import Path
from dotenv import load_dotenv
from groq import Groq
load_dotenv()

# Model name comes from .env (GROQ_MODEL); falls back to this default
MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

# Absolute path, so it works no matter where the server is started from (local or Vercel)
COMPANIES_PATH = Path(__file__).resolve().parent / "companies.json"
with open(COMPANIES_PATH, "r", encoding="utf-8") as f:
    COMPANIES = json.load(f)


DOMAIN_SKILL_MAP = {
    "Web Development (Frontend/Backend/Full Stack)": [
        "JavaScript", "React", "Node.js", "HTML/CSS", "Django", "Flask", "SQL", "Git"
    ],
    "Data Science / ML / AI": [
        "Python", "ML", "Deep Learning", "NLP", "Data Analysis", "SQL", "Statistics"
    ],
    "DevOps / Cloud": [
        "Cloud", "Git", "Linux", "Python", "Docker", "CI/CD", "System Design"
    ],
    "Android / Mobile Dev": [
        "Java", "Kotlin", "Python", "Git", "SQL", "React"
    ],
    "Competitive Programming / SDE roles": [
        "DSA", "Algorithms", "CP", "C++", "Java", "Python", "Problem Solving", "System Design"
    ],
    "Cybersecurity": [
        "Python", "CN", "OS", "Linux", "C++", "DSA"
    ]
}


def calculate_score(cgpa, skills, projects, internships, backlogs, primary_domain="", secondary_domain=""):
    """
    AI-powered, domain-aware placement readiness scorer using Groq.
    Returns a tuple: (total_score: int, breakdown: dict)
    breakdown = {
        "cgpa":           {"score": int, "max": 25, "reason": str},
        "skills":         {"score": int, "max": 30, "reason": str},
        "projects":       {"score": int, "max": 20, "reason": str},
        "internships":    {"score": int, "max": 15, "reason": str},
        "domain_fit":     {"score": int, "max": 10, "reason": str},
        "backlogs":       {"score": int, "max": 0,  "reason": str},
    }
    Falls back to rule-based scoring if Groq is unavailable.
    """
    primary_core = DOMAIN_SKILL_MAP.get(primary_domain, [])
    secondary_core = DOMAIN_SKILL_MAP.get(secondary_domain, [])

    domain_context = ""
    if primary_domain:
        domain_context = f"""
Target Domains:
- Primary: {primary_domain}
  Core skills for this domain: {', '.join(primary_core) if primary_core else 'General'}
- Secondary: {secondary_domain if secondary_domain else 'None'}
  Core skills for secondary: {', '.join(secondary_core) if secondary_core else 'N/A'}

IMPORTANT: Evaluate skills, projects, and internships RELATIVE to the target domains.
A student with Python + ML + Data Analysis targeting "Data Science / ML / AI" should score much higher on skills
than the same person targeting "Cybersecurity". Weight domain-relevant skills much more than irrelevant ones.
"""
    try:
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))

        prompt = f"""
You are an expert placement readiness evaluator for Indian B.Tech CSE students.

Score this student's domain-specific placement readiness out of 100.
Be generous but accurate — a 9 CGPA student with 4 projects and 2 internships is genuinely strong and should score 88-95.
Do NOT undervalue strong profiles. A fresher with 9 CGPA, 4+ projects, and 2 internships targeting any domain deserves 85+.

Student Profile:
- CGPA: {cgpa} / 10
- Skills: {', '.join(skills) if skills else 'None'}
- Projects Completed: {projects}
- Internships Done: {internships}
- Active Backlogs: {backlogs}

{domain_context}

Scoring weights (use these as MAXIMUMS, not fixed brackets):
- CGPA: max 25 points
- Skills (domain-relevance + quality + quantity): max 30 points  ← most important, weighted by domain fit
- Projects: max 20 points
- Internships: max 15 points
- Domain Fit (how well overall profile aligns with target domain): max 10 points
- Backlogs: penalty up to -15 points (0 backlogs = 0 penalty)

Respond ONLY with valid JSON. No explanation outside the JSON. Format exactly:
{{
  "cgpa":        {{"score": <int>, "reason": "<one short sentence>"}},
  "skills":      {{"score": <int>, "reason": "<one short sentence mentioning domain relevance>"}},
  "projects":    {{"score": <int>, "reason": "<one short sentence>"}},
  "internships": {{"score": <int>, "reason": "<one short sentence>"}},
  "domain_fit":  {{"score": <int>, "reason": "<one short sentence about overall domain alignment>"}},
  "backlogs":    {{"score": <int>, "reason": "<one short sentence>"}}
}}

Rules:
- All scores must be integers
- cgpa score: 0 to 25
- skills score: 0 to 30
- projects score: 0 to 20
- internships score: 0 to 15
- domain_fit score: 0 to 10
- backlogs score: -15 to 0 (negative penalty or zero)
- reason must be one sentence, plain text, no asterisks
"""

        response = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=2000,
            temperature=0.3,
            reasoning_effort="low"
        )

        raw = response.choices[0].message.content.strip()

        # strip markdown code fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        raw = raw.strip()

        data = json.loads(raw)

        breakdown = {
            "cgpa":        {"score": int(data["cgpa"]["score"]),        "max": 25, "reason": data["cgpa"]["reason"]},
            "skills":      {"score": int(data["skills"]["score"]),      "max": 30, "reason": data["skills"]["reason"]},
            "projects":    {"score": int(data["projects"]["score"]),    "max": 20, "reason": data["projects"]["reason"]},
            "internships": {"score": int(data["internships"]["score"]), "max": 15, "reason": data["internships"]["reason"]},
            "domain_fit":  {"score": int(data["domain_fit"]["score"]),  "max": 10, "reason": data["domain_fit"]["reason"]},
            "backlogs":    {"score": int(data["backlogs"]["score"]),    "max": 0,  "reason": data["backlogs"]["reason"]},
        }

        total = sum(v["score"] for v in breakdown.values())
        total = max(0, min(total, 100))
        return total, breakdown

    except Exception as e:
        print("GROQ ERROR (scoring):", e)
        # --- Fallback: rule-based scoring ---
        breakdown = {}

        if cgpa >= 9.0:
            breakdown["cgpa"] = {"score": 25, "max": 25, "reason": "Exceptional CGPA — top tier for all recruiters."}
        elif cgpa >= 8.0:
            breakdown["cgpa"] = {"score": 21, "max": 25, "reason": "Strong CGPA — eligible for most companies."}
        elif cgpa >= 7.0:
            breakdown["cgpa"] = {"score": 17, "max": 25, "reason": "Decent CGPA — meets the 7.0 cutoff for many roles."}
        elif cgpa >= 6.0:
            breakdown["cgpa"] = {"score": 11, "max": 25, "reason": "Borderline CGPA — limits company options significantly."}
        else:
            breakdown["cgpa"] = {"score": 4, "max": 25, "reason": "Low CGPA — most companies will filter you out early."}

        # domain-aware skill scoring
        primary_core_lower = [s.lower() for s in primary_core]
        skills_lower = [s.lower() for s in skills]
        domain_matches = sum(1 for s in skills_lower if s in primary_core_lower)
        skill_score = min(30, domain_matches * 5 + max(0, len(skills) - domain_matches) * 2)
        breakdown["skills"] = {
            "score": skill_score, "max": 30,
            "reason": f"{domain_matches} of your skills are relevant to {primary_domain or 'your target domain'}."
        }

        if projects >= 4:
            breakdown["projects"] = {"score": 20, "max": 20, "reason": "Excellent project count — shows strong hands-on experience."}
        elif projects == 3:
            breakdown["projects"] = {"score": 15, "max": 20, "reason": "Good project count — solid practical experience."}
        elif projects == 2:
            breakdown["projects"] = {"score": 10, "max": 20, "reason": "Decent projects — build 1-2 more before placement."}
        elif projects == 1:
            breakdown["projects"] = {"score": 5, "max": 20, "reason": "Only 1 project — needs more to be competitive."}
        else:
            breakdown["projects"] = {"score": 0, "max": 20, "reason": "No projects — this is a major red flag for recruiters."}

        if internships >= 2:
            breakdown["internships"] = {"score": 15, "max": 15, "reason": "Multiple internships — strong industry exposure."}
        elif internships == 1:
            breakdown["internships"] = {"score": 10, "max": 15, "reason": "One internship — good start, real-world experience adds credibility."}
        else:
            breakdown["internships"] = {"score": 0, "max": 15, "reason": "No internships — try to get at least one before placements."}

        domain_fit_score = min(10, domain_matches * 2) if primary_domain else 5
        breakdown["domain_fit"] = {
            "score": domain_fit_score, "max": 10,
            "reason": f"Profile alignment with {primary_domain or 'target domain'} is {'strong' if domain_fit_score >= 7 else 'moderate' if domain_fit_score >= 4 else 'weak'}."
        }

        if backlogs == 0:
            breakdown["backlogs"] = {"score": 0, "max": 0, "reason": "No backlogs — clean academic record."}
        elif backlogs == 1:
            breakdown["backlogs"] = {"score": -5, "max": 0, "reason": "1 backlog — minor penalty, clear it ASAP."}
        elif backlogs == 2:
            breakdown["backlogs"] = {"score": -10, "max": 0, "reason": "2 backlogs — significant penalty, most companies will reject."}
        else:
            breakdown["backlogs"] = {"score": -15, "max": 0, "reason": f"{backlogs} backlogs — severe penalty, clearing these is the #1 priority."}

        total = sum(v["score"] for v in breakdown.values())
        total = max(0, min(total, 100))
        return total, breakdown

# ---------------------------------------------------------------------------
# Skill matching (one shared implementation used by every feature)
# ---------------------------------------------------------------------------
PROGRAMMING_LANGUAGES = {"python", "java", "c++", "c", "javascript", "kotlin"}

# A skill the student ticked can also satisfy these (more general) requirements
SKILL_ALIASES = {
    "dsa": {"data structures", "algorithms"},
    "ml": {"machine learning"},
    "deep learning": {"machine learning"},
    "cp": {"competitive programming"},
    "system design": {"system design basics"},
    "cloud": {"cloud basics"},
}


def _capabilities(skills):
    """Everything the student's ticked skills cover, including aliases."""
    caps = set()
    for s in skills:
        s = s.lower().strip()
        caps.add(s)
        caps.update(SKILL_ALIASES.get(s, set()))
    return caps


def _has_requirement(caps, req):
    """True if the student's capabilities satisfy one requirement string (exact match, no substrings)."""
    req = req.lower().strip()
    if req == "any programming language":
        return bool(caps & PROGRAMMING_LANGUAGES)
    if " or " in req:  # e.g. "python or java or c++"
        return any(_has_requirement(caps, part) for part in req.split(" or "))
    return req in caps


def _missing_skills(skills, required):
    caps = _capabilities(skills)
    return [req for req in required if not _has_requirement(caps, req)]


def _goal_allows(company, goal):
    if goal == "Any IT job" and company["tier"] != "mass":
        return False
    if goal == "Mid-tier product" and company["tier"] == "top":
        return False
    return True


def _company_gaps(company, cgpa, skills, backlogs):
    """List of human-readable things still missing for this company (empty list = eligible)."""
    gaps = []
    if cgpa < company["min_cgpa"]:
        gaps.append(f"Need {round(company['min_cgpa'] - cgpa, 1)} more CGPA (min: {company['min_cgpa']})")
    if backlogs > company["backlogs_allowed"]:
        if company["backlogs_allowed"] == 0:
            gaps.append("Clear all backlogs. This company has a strict zero backlog policy")
        else:
            gaps.append(f"Reduce backlogs to {company['backlogs_allowed']} or fewer")
    missing = _missing_skills(skills, company["required_skills"])
    if missing:
        gaps.append(f"Learn: {', '.join(missing)}")
    return gaps


def match_companies(cgpa, skills, backlogs, goal):
    """Companies where CGPA, backlogs AND every required skill are met."""
    eligible = []
    for company in COMPANIES:
        if not _goal_allows(company, goal):
            continue
        if _company_gaps(company, cgpa, skills, backlogs):
            continue
        eligible.append({
            "name": company["name"],
            "tier": company["tier"],
            "package_lpa": company["package_lpa"],
            "description": company["description"],
        })
    return eligible


def get_stretch_companies(cgpa, skills, backlogs, goal, eligible_names):
    """Companies you're not eligible for yet, but only 1-2 things away."""
    stretch = []
    for company in COMPANIES:
        if company["name"] in eligible_names or not _goal_allows(company, goal):
            continue
        gaps = _company_gaps(company, cgpa, skills, backlogs)
        if 0 < len(gaps) <= 2:
            stretch.append({
                "name": company["name"],
                "tier": company["tier"],
                "package_lpa": company["package_lpa"],
                "missing": gaps,
            })
    return stretch


def get_skills_gap(skills, goal):
    goal_skills = {
        "Any IT job": [
            "data structures", "algorithms", "sql", "python",
            "communication skills", "aptitude", "problem solving"
        ],
        "Mid-tier product": [
            "data structures", "algorithms", "python", "sql",
            "system design basics", "problem solving", "javascript",
            "machine learning", "cloud basics"
        ],
        "Top product": [
            "data structures", "algorithms", "competitive programming",
            "system design", "problem solving", "python",
            "javascript", "machine learning", "cloud basics", "sql"
        ]
    }
    # top 3 missing skills for this goal
    return _missing_skills(skills, goal_skills.get(goal, []))[:3]


def generate_action_plan(cgpa, skills, projects, internships, backlogs, goal, score, eligible_companies, stretch_companies, skills_gap):
    try:
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))

        eligible_names = [c["name"] for c in eligible_companies]
        stretch_names = [c["name"] for c in stretch_companies]

        prompt = f"""
You are a placement advisor for Indian B.Tech CSE students.

Here is a student's profile:
- CGPA: {cgpa}
- Skills: {', '.join(skills)}
- Projects: {projects}
- Internships: {internships}
- Active Backlogs: {backlogs}
- Placement Goal: {goal}
- Placement Readiness Score: {score}/100
- Currently Eligible For: {', '.join(eligible_names) if eligible_names else 'None'}
- Stretch Companies: {', '.join(stretch_names) if stretch_names else 'None'}
- Top Skills to Learn: {', '.join(skills_gap) if skills_gap else 'None'}

Give a personalized action plan with exactly 5 points.
Each point should be specific, actionable, and realistic for an Indian B.Tech student.
Be direct and practical. No generic advice.

Format STRICTLY like this:
1. Main action point starting with a verb
   → specific sub-step or detail
   → another sub-step if needed

2. Main action point starting with a verb
   → specific sub-step or detail

(and so on till 5)

Rules:
- Main points must be numbered 1 to 5
- Sub-points must start with → on a new line
- Each → must be on its own separate line
- No paragraphs, no long sentences, no asterisks, no dashes
- Use only the data provided, do not give generic advice
"""

        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "user", "content": prompt}
            ],
            max_tokens=2000,
            reasoning_effort="low"
        )

        return response.choices[0].message.content

    except Exception as e:
        print("GROQ ERROR (action plan):", e)
        # fallback if the AI call fails
        plan = []
        if backlogs > 0:
            plan.append(f"Clear your {backlogs} active backlog(s) immediately — most companies have a zero backlog policy.")
        if skills_gap:
            plan.append(f"Start learning {skills_gap[0]} — it is the most critical missing skill for your {goal} goal.")
        if projects < 3:
            plan.append("Build at least 2 more projects and host them on GitHub to strengthen your profile.")
        if internships == 0:
            plan.append("Apply for internships on Internshala or LinkedIn — even a 1-month internship adds 10 points to your score.")
        if cgpa < 7.0:
            plan.append("Focus on improving your CGPA this semester — a 7.0+ CGPA unlocks significantly more companies.")
        plan.append("Practice 2 DSA problems daily on LeetCode to build consistency before placement season.")
        return "\n".join(f"{i+1}. {p}" for i, p in enumerate(plan))

def get_dream_company_gap(cgpa, skills, backlogs, company_name):
    company = next((c for c in COMPANIES if c["name"].lower() == company_name.lower()), None)
    if not company:
        return None

    gap = {
        "name": company["name"],
        "package_lpa": company["package_lpa"],
        "tier": company["tier"],
        "missing": [],
        "you_have": []
    }

    # CGPA
    if cgpa >= company["min_cgpa"]:
        gap["you_have"].append(f"CGPA {cgpa} meets the {company['min_cgpa']} minimum")
    else:
        gap["missing"].append(f"Improve CGPA from {cgpa} to {company['min_cgpa']} (need {round(company['min_cgpa'] - cgpa, 1)} more)")

    # Backlogs
    if backlogs <= company["backlogs_allowed"]:
        gap["you_have"].append("Backlog requirement met")
    elif company["backlogs_allowed"] == 0:
        gap["missing"].append("Clear all active backlogs (strict zero backlog policy)")
    else:
        gap["missing"].append(f"Reduce backlogs to {company['backlogs_allowed']} or fewer")

    # Skills
    caps = _capabilities(skills)
    for req in company["required_skills"]:
        r = req.lower().strip()
        if _has_requirement(caps, r):
            gap["you_have"].append("Basic programming requirement met" if r == "any programming language" else f"You know {r}")
        else:
            gap["missing"].append("Learn at least one programming language" if r == "any programming language" else f"Learn {r}")

    return gap
