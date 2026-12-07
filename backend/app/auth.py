"""Authentication: local users with PBKDF2 hashes + JWT.

For production swap `login` for Microsoft Entra ID (OIDC) and keep the JWT /
AccessContext plumbing: the RBAC engine only needs a `User` row.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import os
from typing import Optional

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import AuditLog, User
from .rbac import AccessContext, build_access

_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str, *, salt: Optional[bytes] = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return f"pbkdf2${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    check = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 200_000)
    return hmac.compare_digest(check.hex(), digest_hex)


def create_token(user: User) -> str:
    exp = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    return jwt.encode({"sub": str(user.id), "email": user.email, "exp": exp}, settings.JWT_SECRET,
                      algorithm=settings.JWT_ALGORITHM)


def get_current_user(creds: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
                     db: Session = Depends(get_db)) -> User:
    if not creds:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        payload = jwt.decode(creds.credentials, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User inactive")
    return user


def get_access(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> AccessContext:
    return build_access(db, user)


def audit(db: Session, user: Optional[User], action: str, entity: str = "", entity_id: Optional[int] = None,
          **detail) -> None:
    db.add(AuditLog(user_id=user.id if user else None, action=action, entity=entity, entity_id=entity_id,
                    detail={k: (v if isinstance(v, (str, int, float, bool, list, dict, type(None))) else str(v))
                            for k, v in detail.items()}))
