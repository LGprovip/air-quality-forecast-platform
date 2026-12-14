import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import secrets
from fastapi import HTTPException, Request, status

from forecast_app.config import (
    DEMO_ADMIN_PASS,
    DEMO_ADMIN_USER,
    DEMO_VIEWER_PASS,
    DEMO_VIEWER_USER,
    SESSION_COOKIE_NAME,
    SESSION_SECRET,
)
from forecast_app.db import SessionLocal, UserAccount


def hash_password(password: str, salt_hex: str | None = None) -> str:
    salt = salt_hex or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return f"{salt}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_hex, expected_digest = stored_hash.split("$", 1)
    except ValueError:
        return False
    actual_digest = hash_password(password, salt_hex).split("$", 1)[1]
    return hmac.compare_digest(actual_digest, expected_digest)


def seed_users() -> None:
    db = SessionLocal()
    try:
        users_to_seed = [
            (DEMO_ADMIN_USER, DEMO_ADMIN_PASS, "Quản trị viên", "admin"),
            (DEMO_VIEWER_USER, DEMO_VIEWER_PASS, "Giảng viên / Người xem", "viewer"),
        ]
        for username, raw_pass, full_name, role in users_to_seed:
            existing = db.query(UserAccount).filter(UserAccount.username == username).first()
            if not existing:
                db.add(
                    UserAccount(
                        username=username,
                        password_hash=hash_password(raw_pass),
                        full_name=full_name,
                        role=role,
                    )
                )
        db.commit()
    finally:
        db.close()


def register_user(username: str, password: str, full_name: str) -> UserAccount:
    clean_username = username.strip()
    clean_name = full_name.strip()
    if not clean_username.isalnum() and "_" not in clean_username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tên đăng nhập chỉ gồm chữ, số hoặc dấu gạch dưới (_).",
        )

    db = SessionLocal()
    try:
        exists = db.query(UserAccount).filter(UserAccount.username == clean_username).first()
        if exists:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Tên đăng nhập đã tồn tại trong CSDL.",
            )
        new_user = UserAccount(
            username=clean_username,
            password_hash=hash_password(password),
            full_name=clean_name,
            role="viewer",
        )
        db.add(new_user)
        db.commit()
        db.refresh(new_user)
        return new_user
    finally:
        db.close()


def authenticate_user(username: str, password: str) -> UserAccount | None:
    db = SessionLocal()
    try:
        user = db.query(UserAccount).filter(UserAccount.username == username.strip()).first()
        if user and verify_password(password, user.password_hash):
            return user
        return None
    finally:
        db.close()


def create_session_token(username: str, full_name: str, role: str, ttl_hours: int = 24) -> str:
    payload = {
        "sub": username,
        "name": full_name,
        "role": role,
        "exp": int((datetime.now(timezone.utc) + timedelta(hours=ttl_hours)).timestamp()),
    }
    encoded = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("utf-8")
    signature = hmac.new(
        SESSION_SECRET.encode("utf-8"), encoded.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return f"{encoded}.{signature}"


def decode_session_token(token: str | None) -> dict | None:
    if not token or "." not in token:
        return None
    encoded, signature = token.rsplit(".", 1)
    expected_sig = hmac.new(
        SESSION_SECRET.encode("utf-8"), encoded.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(signature, expected_sig):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(encoded.encode("utf-8")).decode("utf-8"))
    except Exception:
        return None
    if int(payload.get("exp", 0)) < int(datetime.now(timezone.utc).timestamp()):
        return None
    return payload


def get_current_user(request: Request) -> dict | None:
    return decode_session_token(request.cookies.get(SESSION_COOKIE_NAME))


def require_auth_api(request: Request) -> dict:
    user = get_current_user(request)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Chưa đăng nhập phiên làm việc.",
        )
    return user