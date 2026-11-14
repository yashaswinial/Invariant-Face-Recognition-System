
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError

from database import get_connection
from services.auth_service import decode_access_token


bearer_scheme = HTTPBearer(auto_error=False)


# ============================================
# 1. GET CURRENT AUTHENTICATED USER
# ============================================

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
):
    """
    Authenticate a request using the final access token.

    Temporary face verification tokens are rejected
    by decode_access_token().
    """

    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Validate final access token
    try:
        payload = decode_access_token(credentials.credentials)

        user_id = int(payload["sub"])

        if user_id <= 0:
            raise ValueError("Invalid user ID.")

    except (InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Fetch the latest account information from PostgreSQL
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT user_id, name, email, role, is_active
                FROM users
                WHERE user_id = %s
                """,
                (user_id,),
            )

            row = cursor.fetchone()

    if row is None or not row[4]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not found or deactivated.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if row[3] not in ("ADMIN", "USER"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid account role.",
        )

    return {
        "user_id": row[0],
        "name": row[1],
        "email": row[2],
        "role": row[3],
        "is_active": row[4],
    }


# ============================================
# 2. ADMIN AUTHORIZATION
# ============================================

def require_admin(
    current_user: dict = Depends(get_current_user),
):
    """Allow access only to ADMIN accounts."""

    if current_user["role"] != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required.",
        )

    return current_user
