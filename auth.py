import os
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from database import get_db
from models import User

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY is not set. Add a long random string to .env (see .env.example).")

ALGORITHM = "HS256"
COOKIE_NAME = "nexora_token"
TOKEN_DAYS = 7
IS_PROD = bool(os.getenv("VERCEL"))  # Vercel sets this automatically


# ---------- passwords ----------
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


# ---------- login token (stored in a cookie) ----------
def create_token(user_id: int) -> str:
    payload = {
        "sub": str(user_id),
        "exp": datetime.now(timezone.utc) + timedelta(days=TOKEN_DAYS),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def set_login_cookie(response: Response, user_id: int) -> None:
    response.set_cookie(
        COOKIE_NAME,
        create_token(user_id),
        max_age=TOKEN_DAYS * 24 * 3600,
        httponly=True,  # JavaScript can't read it (protects against XSS theft)
        samesite="lax",  # not sent on cross-site POSTs (basic CSRF protection)
        secure=IS_PROD,  # HTTPS-only on Vercel
    )


def clear_login_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME)


# ---------- dependencies used by routes ----------
def get_current_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    """Returns the logged-in user, or None if not logged in / token invalid."""
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
    return db.get(User, user_id)


def require_user(user: User | None = Depends(get_current_user)) -> User:
    """Use on pages that need login. Not logged in -> redirect to /login."""
    if user is None:
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    return user
