
import os
import sqlite3
from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash
from fastapi import HTTPException, Header

from app.config import DATABASE_PATH

SECRET_KEY = os.getenv("VERITY_SECRET_KEY", "change-this-local-development-secret")
ALGORITHM = "HS256"
password_hash = PasswordHash.recommended()


def register_user(username, email, password, role="User"):
    if role not in ("User", "Admin"):
        raise HTTPException(status_code=400, detail="Invalid role")

    hashed = password_hash.hash(password)

    try:
        with sqlite3.connect(DATABASE_PATH) as db:
            cursor = db.execute(
                """INSERT INTO users
                (username, email, password_hash, role, created_at)
                VALUES (?, ?, ?, ?, ?)""",
                (username, email, hashed, role, datetime.now(timezone.utc).isoformat())
            )
            return {"id": cursor.lastrowid, "username": username, "role": role}
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Username or email already exists")



def login_user(email, password):
    with sqlite3.connect(DATABASE_PATH) as db:
        db.row_factory = sqlite3.Row
        user = db.execute(
            "SELECT * FROM users WHERE email = ?", (email.strip().lower(),)
        ).fetchone()

    if not user or not password_hash.verify(password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = jwt.encode(
        {
            "sub": str(user["id"]),
            "role": user["role"],
            "exp": datetime.now(timezone.utc) + timedelta(hours=8),
        },
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    return {"access_token": token, "token_type": "bearer", "role": user["role"]}

def get_current_user(authorization: str = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authentication required")

    try:
        payload = jwt.decode(
            authorization.split(" ", 1)[1],
            SECRET_KEY,
            algorithms=[ALGORITHM],
        )
        return {"id": int(payload["sub"]), "role": payload["role"]}
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired token")


from fastapi import Depends

def require_admin(user=Depends(get_current_user)):
    if user.get("role") != "Admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user