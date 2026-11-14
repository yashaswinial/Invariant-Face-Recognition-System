
import asyncio
import time
import cv2
import base64
import numpy as np
import re
import secrets
import hashlib
from contextlib import asynccontextmanager
from database import close_connection_pool
from datetime import datetime, timedelta, timezone

from fastapi import (
    FastAPI,
    HTTPException,
    Request,
    Depends,
)
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from pydantic import (
    BaseModel,
    Field,
    field_validator,
    model_validator,
)

from psycopg.types.json import Jsonb

from database import get_connection

from services.camera_service import camera_service
from services.face_registration import FaceRegistration
from services.activity_logger import activity_logger

from services.auth_service import (
    hash_password,
    verify_password,
    create_access_token,
    create_face_challenge_token,
)

from services.auth_face_service import auth_face_service

from services.auth_dependencies import (
    get_current_user,
    require_admin,
)

from services.email_service import send_password_reset_otp


class CreateAdminRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Name cannot be empty.")
        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        value = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Enter a valid email address.")
        return value
    
class FaceRegistrationRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    images: list[str] = Field(min_length=5, max_length=5)


class AccountRegistrationRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("Name cannot be empty.")

        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        value = value.strip().lower()

        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Enter a valid email address.")

        return value

class AccountRegistrationWithFaceRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)
    images: list[str] = Field(min_length=5, max_length=5)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("Name cannot be empty.")

        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        value = value.strip().lower()

        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Enter a valid email address.")

        return value

    @field_validator("images")
    @classmethod
    def validate_images(cls, value):
        if len(value) != 5:
            raise ValueError("Exactly five face images are required.")

        return value

class CreateAdminRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Name cannot be empty.")
        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        value = value.strip().lower()

        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Enter a valid email address.")

        return value

class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        return value.strip().lower()

class FaceChallengeRequest(BaseModel):
    challenge_token: str = Field(min_length=20)

class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        return value.strip().lower()


class ResetPasswordRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    otp: str = Field(pattern=r"^\d{6}$")
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        return value.strip().lower()

    @model_validator(mode="after")
    def validate_password_match(self):
        if self.new_password != self.confirm_password:
            raise ValueError("Passwords do not match.")

        return self


# ============================================================
# FASTAPI APPLICATION
# ============================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    close_connection_pool()

app = FastAPI(
    title="Invariant Face Recognition System",
    description="Backend API for face registration and recognition",
    version="1.0.0",
    lifespan=lifespan
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5500",
        "http://localhost:5500",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# FORGOT PASSWORD - GENERATE AND SEND OTP
# ============================================================

@app.post("/api/auth/forgot-password")
def forgot_password(request: ForgotPasswordRequest):

    otp = f"{secrets.randbelow(900000) + 100000:06d}"

    otp_hash = hashlib.sha256(
        otp.encode()
    ).hexdigest()

    user_id = None

    try:
        # Find the account.
        with get_connection() as connection:
            with connection.cursor() as cursor:

                cursor.execute(
                    """
                    SELECT user_id
                    FROM users
                    WHERE LOWER(email) = %s
                    AND is_active = TRUE
                    """,
                    (request.email,),
                )

                user = cursor.fetchone()

                if user is None:
                    return {
                        "status": "success",
                        "message": (
                            "If an active account exists for this email, "
                            "an OTP has been sent."
                        ),
                    }

                user_id = user[0]

                # Invalidate older OTPs.
                cursor.execute(
                    """
                    UPDATE password_reset_otps
                    SET used = TRUE
                    WHERE user_id = %s
                    AND used = FALSE
                    """,
                    (user_id,),
                )

                # Store new hashed OTP.
                cursor.execute(
                    """
                    INSERT INTO password_reset_otps
                    (user_id, otp_hash, expires_at)
                    VALUES (%s, %s, %s)
                    """,
                    (
                        user_id,
                        otp_hash,
                        datetime.now(timezone.utc)
                        + timedelta(minutes=5),
                    ),
                )

        # Send email after database transaction commits.
        send_password_reset_otp(
            request.email,
            otp,
        )

        return {
            "status": "success",
            "message": (
                "If an active account exists for this email, "
                "an OTP has been sent."
            ),
        }

    except Exception as error:

        print("FORGOT PASSWORD ERROR:", repr(error))

        # If sending fails, invalidate the pending OTP.
        if user_id is not None:
            try:
                with get_connection() as connection:
                    with connection.cursor() as cursor:
                        cursor.execute(
                            """
                            UPDATE password_reset_otps
                            SET used = TRUE
                            WHERE user_id = %s
                            AND otp_hash = %s
                            AND used = FALSE
                            """,
                            (user_id, otp_hash),
                        )
            except Exception as cleanup_error:
                print("OTP CLEANUP ERROR:", repr(cleanup_error))

        raise HTTPException(
            status_code=500,
            detail="Unable to send OTP. Please try again.",
        )




@app.post("/api/auth/reset-password")
def reset_password(request: ResetPasswordRequest):

    otp_hash = hashlib.sha256(
        request.otp.encode()
    ).hexdigest()

    with get_connection() as connection:
        with connection.cursor() as cursor:

            # Find active user.
            cursor.execute(
                """
                SELECT user_id
                FROM users
                WHERE LOWER(email) = %s
                AND is_active = TRUE
                """,
                (request.email,),
            )

            user = cursor.fetchone()

            if user is None:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid or expired OTP.",
                )

            user_id = user[0]

            # Lock the latest unused OTP.
            cursor.execute(
                """
                SELECT id, otp_hash, expires_at, attempts
                FROM password_reset_otps
                WHERE user_id = %s
                AND used = FALSE
                ORDER BY created_at DESC, id DESC
                LIMIT 1
                FOR UPDATE
                """,
                (user_id,),
            )

            otp_record = cursor.fetchone()

            if otp_record is None:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid or expired OTP.",
                )

            otp_id, stored_hash, expires_at, attempts = otp_record

            # Check expiry.
            if expires_at <= datetime.now(timezone.utc):

                cursor.execute(
                    """
                    UPDATE password_reset_otps
                    SET used = TRUE
                    WHERE id = %s
                    """,
                    (otp_id,),
                )

                raise HTTPException(
                    status_code=400,
                    detail="OTP expired. Please request a new OTP.",
                )

            # Check attempts.
            if attempts >= 5:

                cursor.execute(
                    """
                    UPDATE password_reset_otps
                    SET used = TRUE
                    WHERE id = %s
                    """,
                    (otp_id,),
                )

                raise HTTPException(
                    status_code=400,
                    detail="Too many incorrect attempts. Request a new OTP.",
                )

            # Verify OTP securely.
            if not secrets.compare_digest(
                stored_hash,
                otp_hash,
            ):

                new_attempts = attempts + 1

                cursor.execute(
                    """
                    UPDATE password_reset_otps
                    SET attempts = %s,
                        used = CASE
                            WHEN %s >= 5 THEN TRUE
                            ELSE used
                        END
                    WHERE id = %s
                    """,
                    (
                        new_attempts,
                        new_attempts,
                        otp_id,
                    ),
                )

                remaining = 5 - new_attempts

                raise HTTPException(
                    status_code=400,
                    detail=(
                        "Invalid OTP. "
                        f"{remaining} attempts remaining."
                        if remaining > 0
                        else "Too many incorrect attempts. Request a new OTP."
                    ),
                )

            # OTP verified. Hash the new password.
            new_password_hash = hash_password(
                request.new_password
            )

            # Update password.
            cursor.execute(
                """
                UPDATE users
                SET password_hash = %s
                WHERE user_id = %s
                """,
                (
                    new_password_hash,
                    user_id,
                ),
            )

            # Invalidate all OTPs for this account.
            cursor.execute(
                """
                UPDATE password_reset_otps
                SET used = TRUE
                WHERE user_id = %s
                """,
                (user_id,),
            )

            # Record security event.
            cursor.execute(
                """
                INSERT INTO audit_logs
                (user_id, event_type, details)
                VALUES (%s, %s, %s)
                """,
                (
                    user_id,
                    "PASSWORD_RESET",
                    Jsonb({"email": request.email}),
                ),
            )

    return {
        "status": "success",
        "message": (
            "Password changed successfully. "
            "Please log in with your new password."
        ),
    }



@app.post("/api/auth/register", status_code=201)
def register_account(request: AccountRegistrationWithFaceRequest):

    print("\n========== ACCOUNT + FACE REGISTRATION ==========")

    # 1. Prepare the face embeddings before opening the transaction.
    images = []

    if len(request.images) != 5:
        raise HTTPException(
            status_code=400,
            detail="Exactly five face images are required.",
        )

    for index, encoded_image in enumerate(request.images, start=1):
        try:
            image_bytes = base64.b64decode(
                encoded_image,
                validate=True,
            )

            image_array = np.frombuffer(
                image_bytes,
                dtype=np.uint8,
            )

            image = cv2.imdecode(
                image_array,
                cv2.IMREAD_COLOR,
            )

            if image is None:
                raise ValueError("Invalid image.")

            images.append(image)

        except Exception as error:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid face sample {index}: {error}",
            )

    registration_service = camera_service.registration_service

    try:
        prepared_face = registration_service.prepare_face(
            request.name,
            images,
        )

        password_hash = hash_password(request.password)

        # 2. Insert account and face using the SAME transaction.
        with get_connection() as connection:
            with connection.cursor() as cursor:

                cursor.execute(
                    """
                    INSERT INTO users
                        (name, email, password_hash, role)
                    VALUES (%s, %s, %s, 'USER')
                    ON CONFLICT DO NOTHING
                    RETURNING user_id, name, email, role, created_at
                    """,
                    (
                        request.name,
                        request.email,
                        password_hash,
                    ),
                )

                user = cursor.fetchone()

                if user is None:
                    raise HTTPException(
                        status_code=409,
                        detail="An account with this email already exists.",
                    )

                # 3. Check for duplicate faces inside this transaction.
                registration_service.check_duplicate(
                    connection,
                    prepared_face["embedding"],
                )

                # 4. Save the face linked to the new account.
                face_result = registration_service.save_face(
                    connection,
                    prepared_face,
                    user_id=user[0],
                )

                # 5. Save audit event.
                cursor.execute(
                    """
                    INSERT INTO audit_logs
                        (user_id, event_type, details)
                    VALUES (%s, %s, %s)
                    """,
                    (
                        user[0],
                        "ACCOUNT_REGISTERED",
                        Jsonb({
                            "email": user[2],
                            "face_person_id": face_result["person_id"],
                            "face_samples": face_result["samples"],
                        }),
                    ),
                )

        print("Account and face registration successful.")
        print("User ID:", user[0])
        print("Face person ID:", face_result["person_id"])

        return {
            "status": "success",
            "message": (
                "Account and face registered successfully. "
                "You can now log in."
            ),
            "user": {
                "user_id": user[0],
                "name": user[1],
                "email": user[2],
                "role": user[3],
                "created_at": user[4].isoformat(),
            },
            "face": face_result,
        }

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )

    except Exception as error:
        import traceback
        traceback.print_exc()

        raise HTTPException(
            status_code=500,
            detail="Account registration failed. Please try again.",
        )


@app.post("/api/auth/login")
def login_account(
    request: LoginRequest,
    http_request: Request,
):

    with get_connection() as connection:
        with connection.cursor() as cursor:

            cursor.execute(
                """
                SELECT user_id, name, email,
                       password_hash, role, is_active
                FROM users
                WHERE LOWER(email) = %s
                """,
                (request.email,),
            )

            user = cursor.fetchone()

            authenticated = (
                user is not None
                and user[5]
                and verify_password(user[3], request.password)
            )

            if not authenticated:
                cursor.execute(
                    """
                    INSERT INTO audit_logs
                    (user_id, event_type, details, ip_address)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (
                        user[0] if user else None,
                        "LOGIN_FAILURE",
                        Jsonb({"email": request.email}),
                        http_request.client.host
                        if http_request.client
                        else None,
                    ),
                )

                raise HTTPException(
                    status_code=401,
                    detail="Invalid email or password, or account is inactive.",
                )

            # Password is correct.
            # Do NOT issue the final access token here.
            challenge_token = create_face_challenge_token(
                user_id=user[0],
                email=user[2],
            )

            cursor.execute(
                """
                INSERT INTO audit_logs
                (user_id, event_type, details, ip_address)
                VALUES (%s, %s, %s, %s)
                """,
                (
                    user[0],
                    "LOGIN_PASSWORD_VERIFIED",
                    Jsonb({"email": user[2]}),
                    http_request.client.host
                    if http_request.client
                    else None,
                ),
            )

    return {
        "status": "success",
        "message": "Password verified. Face verification is required.",
        "requires_face_verification": True,
        "challenge_token": challenge_token,
        "token_type": "face_verification",
        "expires_in": 180,
        "user": {
            "user_id": user[0],
            "name": user[1],
            "email": user[2],
            "role": user[4],
        },
    }


@app.post("/api/auth/face/start")
async def start_face_verification(
    request: FaceChallengeRequest,
):
    try:
        result = await run_in_threadpool(
            auth_face_service.start_session,
            request.challenge_token,
        )

        return result

    except ValueError as error:
        raise HTTPException(
            status_code=401,
            detail=str(error),
        )

    except Exception as error:
        print("FACE AUTH START ERROR:", repr(error))

        raise HTTPException(
            status_code=503,
            detail="Unable to start face verification. Please try again.",
        )




@app.post("/api/auth/face/verify")
async def verify_face_login(
    request: FaceChallengeRequest,
    http_request: Request,
):
    try:
        # Process a fresh frame and check face + liveness.
        result = await run_in_threadpool(
            auth_face_service.process_frame,
            request.challenge_token,
        )

        # Verification is still in progress.
        if not result.get("verified"):
            return {
                "status": "success",
                "verified": False,
                "message": result.get(
                    "message",
                    "Face verification in progress.",
                ),
                "liveness": result.get("liveness"),
                "face": result.get("face"),
            }

        # Consume the successful challenge exactly once.
        verified_data = await run_in_threadpool(
            auth_face_service.consume_success,
            request.challenge_token,
        )

        user_id = verified_data["user_id"]

        # Fetch the account again. Do not trust role or account
        # status from the temporary challenge token.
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

                user = cursor.fetchone()

                if user is None or not user[4]:
                    raise HTTPException(
                        status_code=401,
                        detail="Account not found or inactive.",
                    )

                # Issue the final access token only now.
                access_token = create_access_token(
                    user_id=user[0],
                    email=user[2],
                    role=user[3],
                )

                cursor.execute(
                    """
                    INSERT INTO audit_logs
                    (user_id, event_type, details, ip_address)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (
                        user[0],
                        "LOGIN_SUCCESS",
                        Jsonb({
                            "email": user[2],
                            "authentication": "password_face_liveness",
                        }),
                        http_request.client.host
                        if http_request.client
                        else None,
                    ),
                )

        return {
            "status": "success",
            "verified": True,
            "message": (
                f"Hello, {user[1]}! "
                "Liveness detected. You are a verified user."
            ),
            "access_token": access_token,
            "token_type": "bearer",
            "expires_in": 3600,
            "user": {
                "user_id": user[0],
                "name": user[1],
                "email": user[2],
                "role": user[3],
            },
            "face": verified_data["face"],
            "liveness": verified_data["liveness"],
        }

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=401,
            detail=str(error),
        )

    except Exception as error:
        print("FACE AUTH VERIFY ERROR:", repr(error))

        raise HTTPException(
            status_code=500,
            detail="Face verification failed. Please try again.",
        )


# ============================================================
# FACE AUTHENTICATION - CANCEL VERIFICATION
# ============================================================

@app.post("/api/auth/face/cancel")
async def cancel_face_verification(
    request: FaceChallengeRequest,
):
    try:
        result = await run_in_threadpool(
            auth_face_service.cancel_session,
            request.challenge_token,
        )

        return result

    except ValueError as error:
        raise HTTPException(
            status_code=401,
            detail=str(error),
        )

    except Exception as error:
        print("FACE AUTH CANCEL ERROR:", repr(error))

        raise HTTPException(
            status_code=500,
            detail="Unable to cancel face verification.",
        )



@app.get("/api/auth/me")
def get_my_account(
    current_user: dict = Depends(get_current_user),
):
    return {
        "status": "success",
        "user": current_user,
    }


@app.post("/api/register")
def register_person(
    request: FaceRegistrationRequest,
    current_user: dict = Depends(get_current_user),
):

    print("\n========== REGISTRATION DEBUG ==========")
    print("Name:", repr(request.name))
    print("Number of images:", len(request.images))

    name = request.name.strip()

    if not name:
        raise HTTPException(
            status_code=400,
            detail="Person name cannot be empty.",
        )

    images = []

    for index, encoded_image in enumerate(
        request.images,
        start=1,
    ):
        try:
            print(f"Decoding sample {index}...")

            image_bytes = base64.b64decode(
                encoded_image,
                validate=True,
            )

            image_array = np.frombuffer(
                image_bytes,
                dtype=np.uint8,
            )

            image = cv2.imdecode(
                image_array,
                cv2.IMREAD_COLOR,
            )

            if image is None:
                raise ValueError(
                    "Image decoding returned None"
                )

            print(
                f"Sample {index}: "
                f"shape={image.shape}, "
                f"bytes={len(image_bytes)}"
            )

            images.append(image)

        except Exception as error:

            print(
                f"Sample {index} decoding error:",
                repr(error),
            )

            raise HTTPException(
                status_code=400,
                detail=f"Sample {index} is not a valid image: {error}",
            )

    try:
        print("Starting face registration...")

        result = camera_service.registration_service.register_face(
            name,
            images,
            user_id=current_user["user_id"],
        )

        print("Registration successful:", result)
        print("========================================\n")

        return {
            "status": "success",
            **result,
        }

    except Exception as error:

        print("REGISTRATION FAILED:", repr(error))

        import traceback
        traceback.print_exc()

        raise HTTPException(
            status_code=400,
            detail=str(error),
        )



_SECURITY_SEVERITY = {
    "LOGIN_FAILURE": "high",
    "LOGIN_SUCCESS": "low",
    "ACCOUNT_REGISTERED": "low",
    "ADMIN_ACCOUNT_CREATED": "medium",
    "PASSWORD_RESET": "medium",
}



@app.get("/api/admin/users")
def admin_list_users(
    admin: dict = Depends(require_admin),
):

    with get_connection() as connection:
        with connection.cursor() as cursor:

            cursor.execute(
                """
                SELECT user_id, name, email,
                       role, is_active, created_at
                FROM users
                ORDER BY created_at DESC, user_id DESC
                """
            )

            rows = cursor.fetchall()

    return {
        "status": "success",
        "users": [
            {
                "user_id": row[0],
                "name": row[1],
                "email": row[2],
                "role": row[3],
                "is_active": row[4],
                "created_at": (
                    row[5].isoformat()
                    if row[5]
                    else None
                ),
            }
            for row in rows
        ],
    }

@app.post("/api/admin/create-admin", status_code=201)
def create_admin_account(
    request: CreateAdminRequest,
    admin: dict = Depends(require_admin),
):
    password_hash = hash_password(request.password)

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO users (name, email, password_hash, role)
                VALUES (%s, %s, %s, 'ADMIN')
                ON CONFLICT DO NOTHING
                RETURNING user_id, name, email, role, created_at
                """,
                (request.name, request.email, password_hash),
            )

            user = cursor.fetchone()

            if user is None:
                raise HTTPException(
                    status_code=409,
                    detail="An account with this email already exists.",
                )

            cursor.execute(
                """
                INSERT INTO audit_logs (user_id, event_type, details)
                VALUES (%s, %s, %s)
                """,
                (
                    admin["user_id"],
                    "ADMIN_ACCOUNT_CREATED",
                    Jsonb({
                        "created_admin_id": user[0],
                        "created_admin_email": user[2],
                    }),
                ),
            )

    return {
        "status": "success",
        "message": "New administrator created successfully.",
        "admin": {
            "user_id": user[0],
            "name": user[1],
            "email": user[2],
            "role": user[3],
            "created_at": user[4].isoformat(),
        },
    }
@app.delete("/api/admin/users/{user_id}")
def delete_user_account(
    user_id: int,
    admin: dict = Depends(require_admin),
):
    admin_id = admin["user_id"]

    # Prevent an admin from deleting their own account.
    if user_id == admin_id:
        raise HTTPException(
            status_code=400,
            detail="You cannot delete your own account.",
        )

    with get_connection() as connection:
        with connection.cursor() as cursor:

            # Lock active admin rows to protect the last active admin.
            cursor.execute(
                """
                SELECT user_id
                FROM users
                WHERE role = 'ADMIN' AND is_active = TRUE
                ORDER BY user_id
                FOR UPDATE
                """
            )
            active_admin_ids = [row[0] for row in cursor.fetchall()]

            # Find and lock the target account.
            cursor.execute(
                """
                SELECT user_id, name, email, role, is_active
                FROM users
                WHERE user_id = %s
                FOR UPDATE
                """,
                (user_id,),
            )

            target = cursor.fetchone()

            if target is None:
                raise HTTPException(
                    status_code=404,
                    detail="User account not found.",
                )

            target_id, name, email, role, is_active = target

            if (
                role == "ADMIN"
                and is_active
                and len(active_admin_ids) <= 1
            ):
                raise HTTPException(
                    status_code=400,
                    detail="Cannot delete the last active administrator.",
                )

            # Explicitly delete this user's registered face records.
            cursor.execute(
                """
                DELETE FROM registered_faces
                WHERE user_id = %s
                """,
                (user_id,),
            )
            deleted_faces = cursor.rowcount

            # Preserve the deletion event in the audit history.
            cursor.execute(
                """
                INSERT INTO audit_logs (user_id, event_type, details)
                VALUES (%s, %s, %s)
                """,
                (
                    admin_id,
                    "USER_ACCOUNT_DELETED",
                    Jsonb({
                        "deleted_user_id": target_id,
                        "deleted_user_name": name,
                        "deleted_user_email": email,
                        "deleted_user_role": role,
                        "deleted_faces": deleted_faces,
                    }),
                ),
            )

            # OTP records are automatically deleted through ON DELETE CASCADE.
            # Historical audit records retain their details; their user_id
            # becomes NULL through ON DELETE SET NULL.
            cursor.execute(
                """
                DELETE FROM users
                WHERE user_id = %s
                """,
                (user_id,),
            )

    return {
        "status": "success",
        "message": "User account deleted successfully.",
        "deleted_user_id": user_id,
        "deleted_faces": deleted_faces,
    }

@app.post("/api/admin/create-admin", status_code=201)
def create_admin_account(
    request: CreateAdminRequest,
    admin: dict = Depends(require_admin),
):

    password_hash = hash_password(request.password)

    with get_connection() as connection:
        with connection.cursor() as cursor:

            cursor.execute(
                """
                INSERT INTO users
                (name, email, password_hash, role)
                VALUES (%s, %s, %s, 'ADMIN')
                ON CONFLICT DO NOTHING
                RETURNING user_id, name, email, role, created_at
                """,
                (
                    request.name.strip(),
                    request.email,
                    password_hash,
                ),
            )

            user = cursor.fetchone()

            if user is None:
                raise HTTPException(
                    status_code=409,
                    detail="An account with this email already exists.",
                )

            cursor.execute(
                """
                INSERT INTO audit_logs
                (user_id, event_type, details)
                VALUES (%s, %s, %s)
                """,
                (
                    admin["user_id"],
                    "ADMIN_ACCOUNT_CREATED",
                    Jsonb({
                        "created_admin_id": user[0],
                        "created_admin_email": user[2],
                    }),
                ),
            )

    return {
        "status": "success",
        "message": "New administrator created successfully.",
        "admin": {
            "user_id": user[0],
            "name": user[1],
            "email": user[2],
            "role": user[3],
            "created_at": user[4].isoformat(),
        },
    }



@app.get("/api/admin/faces")
def admin_list_faces(
    admin: dict = Depends(require_admin),
):

    with get_connection() as connection:
        with connection.cursor() as cursor:

            cursor.execute(
                """
                SELECT person_id, name, user_id,
                       registered_at, sample_count
                FROM registered_faces
                ORDER BY person_id DESC
                """
            )

            rows = cursor.fetchall()

    return {
        "status": "success",
        "faces": [
            {
                "person_id": row[0],
                "name": row[1],
                "user_id": row[2],
                "registered_at": row[3],
                "sample_count": row[4],
            }
            for row in rows
        ],
    }



@app.get("/api/admin/security/events")
def admin_security_events(
    limit: int = 100,
    admin: dict = Depends(require_admin),
):

    limit = max(1, min(limit, 500))

    with get_connection() as connection:
        with connection.cursor() as cursor:

            cursor.execute(
                """
                SELECT a.audit_id, a.event_type, a.details,
                       a.ip_address, a.created_at, u.email
                FROM audit_logs a
                LEFT JOIN users u ON u.user_id = a.user_id
                ORDER BY a.created_at DESC, a.audit_id DESC
                LIMIT %s
                """,
                (limit,),
            )

            rows = cursor.fetchall()

    events = []

    for audit_id, event_type, details, ip, created_at, email in rows:

        details = details or {}

        who = details.get("email") or email or "unknown"

        event_details = (
            f"{who}" + (f" from {ip}" if ip else "")
        )

        events.append(
            {
                "id": audit_id,
                "timestamp": (
                    created_at.isoformat()
                    if created_at
                    else None
                ),
                "event_type": event_type,
                "severity": _SECURITY_SEVERITY.get(
                    event_type,
                    "medium",
                ),
                "details": event_details,
            }
        )

    return {
        "status": "success",
        "events": events,
    }


@app.get("/api/health")
def health_check():

    return {
        "status": "success",
        "message": "Face recognition backend is running",
    }



@app.get("/api/dashboard/stats")
def get_dashboard_stats():

    registered_faces = (
        camera_service.recognition_service.load_registered_faces()
    )

    return activity_logger.get_dashboard_stats(
        len(registered_faces)
    )



@app.get("/api/camera/status")
def get_camera_status():

    return camera_service.latest_status


@app.post("/api/camera/start")
def start_camera():

    if not camera_service.start():
        raise HTTPException(
            status_code=503,
            detail=(
                "Could not open webcam. "
                "Check whether another application is using it."
            ),
        )

    return {
        "status": "success",
        "message": "Camera started",
    }


def _next_jpeg(after_id):
    """Blocking helper: newest frame as JPEG."""

    frame_id, frame = camera_service.get_frame(after_id)

    if frame is None:
        return after_id, None

    success, buffer = cv2.imencode(
        ".jpg",
        frame,
        [cv2.IMWRITE_JPEG_QUALITY, 80],
    )

    if not success:
        return after_id, None

    return frame_id, buffer.tobytes()



async def generate_frames(request: Request, stream_id):

    last_id = 0
    last_frame_time = time.monotonic()
    has_streamed = False

    try:

        while camera_service.is_stream_active(stream_id):

            if await request.is_disconnected():
                break

            last_id, jpeg = await run_in_threadpool(
                _next_jpeg,
                last_id,
            )

            now = time.monotonic()

            if jpeg is None:

                limit = 3.0 if has_streamed else 15.0

                if now - last_frame_time > limit:
                    break

                await asyncio.sleep(0.01)
                continue

            has_streamed = True
            last_frame_time = now

            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n"
                + jpeg
                + b"\r\n"
            )

    finally:
        camera_service.unregister_stream(stream_id)



@app.get("/api/camera/stream")
async def camera_stream(request: Request):

    started = await run_in_threadpool(
        camera_service.start
    )

    if not started:
        raise HTTPException(
            status_code=503,
            detail="Could not open webcam.",
        )

    stream_id = camera_service.register_stream()

    return StreamingResponse(
        generate_frames(request, stream_id),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={
            "Cache-Control": "no-store",
        },
    )


@app.post("/api/camera/stop")
def stop_camera():

    camera_service.stop()

    return {
        "status": "success",
        "message": "Camera stopped",
    }
