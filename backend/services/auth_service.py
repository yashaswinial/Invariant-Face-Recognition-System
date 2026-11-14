
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import (
    InvalidHashError,
    VerificationError,
    VerifyMismatchError,
)
from dotenv import load_dotenv


# ============================================
# 1. CONFIGURATION
# ============================================

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

JWT_SECRET = os.getenv("JWT_SECRET")
JWT_ALGORITHM = "HS256"

JWT_EXPIRE_MINUTES = 60
FACE_CHALLENGE_EXPIRE_MINUTES = 3

if not JWT_SECRET or len(JWT_SECRET) < 32:
    raise RuntimeError(
        "JWT_SECRET must be configured in backend/.env "
        "and contain at least 32 characters."
    )

password_hasher = PasswordHasher()


# ============================================
# 2. PASSWORD HASHING
# ============================================

def hash_password(password: str) -> str:
    """Hash a password using Argon2."""

    if not password or len(password) < 8:
        raise ValueError(
            "Password must contain at least 8 characters."
        )

    if len(password.encode("utf-8")) > 1024:
        raise ValueError("Password is too long.")

    return password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a password without exposing the stored hash."""

    try:
        return password_hasher.verify(password_hash, password)

    except (
        VerifyMismatchError,
        VerificationError,
        InvalidHashError,
        TypeError,
    ):
        return False


# ============================================
# 3. FINAL ACCESS TOKEN
# ============================================

def create_access_token(
    user_id: int,
    email: str,
    role: str
) -> str:
    """
    Create the final JWT.

    This token must only be issued after successful
    password, face and liveness verification.
    """

    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(user_id),
        "email": email,
        "role": role,
        "token_type": "access",
        "iat": now,
        "exp": now + timedelta(
            minutes=JWT_EXPIRE_MINUTES
        ),
    }

    return jwt.encode(
        payload,
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )


# ============================================
# 4. TEMPORARY FACE CHALLENGE TOKEN
# ============================================

def create_face_challenge_token(
    user_id: int,
    email: str,
) -> str:
    """
    Create a short-lived token for face verification.

    This token is NOT an authenticated access token.
    """

    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(user_id),
        "email": email,
        "token_type": "face_verification",
        "jti": secrets.token_urlsafe(32),
        "iat": now,
        "exp": now + timedelta(
            minutes=FACE_CHALLENGE_EXPIRE_MINUTES
        ),
    }

    return jwt.encode(
        payload,
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )


# ============================================
# 5. GENERAL TOKEN DECODING
# ============================================

def decode_access_token(token: str) -> dict:
    """
    Decode and validate a JWT.

    Only final access tokens are accepted.
    Face challenge tokens are rejected.
    """

    payload = jwt.decode(
        token,
        JWT_SECRET,
        algorithms=[JWT_ALGORITHM],
        options={
            "require": [
                "sub",
                "exp",
                "iat",
                "token_type",
            ]
        },
    )

    if payload.get("token_type") != "access":
        raise jwt.InvalidTokenError(
            "A valid access token is required."
        )

    return payload


# ============================================
# 6. FACE CHALLENGE TOKEN DECODING
# ============================================

def decode_face_challenge_token(token: str) -> dict:
    """
    Decode and validate a face verification token.

    Final access tokens cannot be used here.
    """

    payload = jwt.decode(
        token,
        JWT_SECRET,
        algorithms=[JWT_ALGORITHM],
        options={
            "require": [
                "sub",
                "exp",
                "iat",
                "jti",
                "token_type",
            ]
        },
    )

    if payload.get("token_type") != "face_verification":
        raise jwt.InvalidTokenError(
            "A valid face verification token is required."
        )

    return payload
