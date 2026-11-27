# Nexora v2 (FastAPI + Jinja2 + PostgreSQL)

## Run locally (Windows, PowerShell)

1. Put this folder's contents in `E:\projects\nexora\nexora-v2`.
2. `companies.json` is already included (your original 16 companies). Edit it whenever you refresh the data.
3. Create and fill `.env` (copy `.env.example`):
   - DATABASE_URL: a Postgres URL (Neon: create a database, copy its connection string)
   - SECRET_KEY: run `python -c "import secrets; print(secrets.token_urlsafe(48))"`
   - GROQ_API_KEY and GROQ_MODEL from your old app
4. Install and run:

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload
```

5. Open http://127.0.0.1:8000, sign up, run an analysis.

Tables are created automatically on first start.

## Deploy to Vercel

1. Push the folder to a GitHub repo (`.env` is git-ignored, never commit it).
2. Vercel -> Add New Project -> import the repo. Vercel detects FastAPI from `main.py` / `requirements.txt`.
3. Project Settings -> Environment Variables: add DATABASE_URL, SECRET_KEY, GROQ_API_KEY, GROQ_MODEL.
4. Deploy.

## Files

- main.py: all routes (signup, login, analyze, results, history, progress)
- auth.py: password hashing, login cookie, route protection
- database.py / models.py: DB connection and the users + predictions tables
- analyzer.py: your old scoring, matching, gap and AI plan logic (only the companies.json path changed)
- templates/: HTML pages; public/style.css: styling
