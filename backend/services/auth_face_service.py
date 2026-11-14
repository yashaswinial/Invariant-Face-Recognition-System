import threading
import time

from services.auth_service import decode_face_challenge_token
from services.camera_service import camera_service
from services.head_pose_liveness import HeadPoseLiveness


class AuthFaceService:
    """
    Handles face verification after password authentication.

    Verification requires:
    1. A valid temporary challenge token.
    2. A match with the registered face of the account.
    3. Successful liveness verification.

    Successful liveness is preserved for the current session.
    """

    SESSION_TTL_SECONDS = 180
    MAX_ATTEMPTS = 150

    def __init__(self):
        self._sessions = {}
        self._used_challenges = {}
        self._lock = threading.RLock()

    # ---------------------------------------------------------
    # Challenge token validation
    # ---------------------------------------------------------

    def _decode_challenge(self, challenge_token):
        if not challenge_token:
            raise ValueError(
                "Face verification token is required."
            )

        try:
            claims = decode_face_challenge_token(
                challenge_token
            )

            user_id = claims.get("sub")
            email = claims.get("email")
            jti = claims.get("jti")

            if not user_id or not email or not jti:
                raise ValueError(
                    "Invalid face verification challenge."
                )

            return {
                "user_id": int(user_id),
                "email": email,
                "jti": str(jti),
            }

        except Exception as exc:
            raise ValueError(
                "Invalid or expired face verification challenge."
            ) from exc

    # ---------------------------------------------------------
    # Extract face keypoints
    # ---------------------------------------------------------

    @staticmethod
    def _extract_keypoints(detected_face):
        if isinstance(detected_face, dict):
            keypoints = detected_face.get("kps")
        else:
            keypoints = getattr(
                detected_face,
                "kps",
                None,
            )

        if keypoints is None:
            return None

        try:
            import numpy as np

            keypoints = np.asarray(
                keypoints,
                dtype=np.float32,
            )

            if keypoints.shape != (5, 2):
                print(
                    "Invalid face keypoint shape:",
                    keypoints.shape,
                )
                return None

            if not np.isfinite(keypoints).all():
                print(
                    "Face keypoints contain invalid values."
                )
                return None

            return keypoints

        except (TypeError, ValueError) as exc:
            print(
                "Could not process facial keypoints:",
                exc,
            )
            return None

    # ---------------------------------------------------------
    # Session cleanup
    # ---------------------------------------------------------

    def cleanup_expired_sessions(self):
        now = time.monotonic()

        with self._lock:
            expired_sessions = [
                jti
                for jti, session in self._sessions.items()
                if now >= session["expires_at"]
            ]

            expired_challenges = [
                jti
                for jti, expiry in self._used_challenges.items()
                if now >= expiry
            ]

            for jti in expired_challenges:
                self._used_challenges.pop(jti, None)

        for jti in expired_sessions:
            self._remove_session(jti)

    # ---------------------------------------------------------
    # Start face verification
    # ---------------------------------------------------------

    def start_session(self, challenge_token):
        claims = self._decode_challenge(
            challenge_token
        )

        self.cleanup_expired_sessions()

        jti = claims["jti"]

        with self._lock:
            if jti in self._used_challenges:
                raise ValueError(
                    "This face verification challenge "
                    "has already been used."
                )

            self._used_challenges[jti] = (
                time.monotonic()
                + self.SESSION_TTL_SECONDS
            )

        stream_id = None

        try:
            started = camera_service.start()

            if not started:
                raise RuntimeError(
                    "Could not open webcam."
                )

            stream_id = camera_service.register_stream()

            now = time.monotonic()

            session = {
                "user_id": claims["user_id"],
                "email": claims["email"],
                "jti": jti,

                "created_at": now,
                "expires_at": (
                    now + self.SESSION_TTL_SECONDS
                ),

                "attempts": 0,
                "last_frame_id": None,

                "liveness": HeadPoseLiveness(),
                "liveness_verified": False,
                "liveness_result": None,

                "stream_id": stream_id,

                "completed": False,
                "result": None,
                "access_issued": False,

                "lock": threading.RLock(),
            }

            with self._lock:
                self._sessions[jti] = session

            return {
                "success": True,
                "message": "Face verification started.",
                "expires_in": self.SESSION_TTL_SECONDS,
            }

        except Exception:
            if stream_id:
                camera_service.unregister_stream(stream_id)

            with self._lock:
                self._used_challenges.pop(jti, None)

            raise

    # ---------------------------------------------------------
    # Process one fresh camera frame
    # ---------------------------------------------------------

    def process_frame(self, challenge_token):
        claims = self._decode_challenge(
            challenge_token
        )

        self.cleanup_expired_sessions()

        jti = claims["jti"]

        with self._lock:
            session = self._sessions.get(jti)

        if session is None:
            raise ValueError(
                "Verification session not found. "
                "Please log in again."
            )

        with session["lock"]:

            if (
                session["user_id"] != claims["user_id"]
                or session["email"] != claims["email"]
            ):
                raise ValueError(
                    "Authentication session mismatch."
                )

            # Never repeat liveness after successful completion.
            if session["completed"]:
                return {
                    "success": True,
                    "verified": True,
                    "message": "Face verification already completed.",
                    "liveness": session["result"]["liveness"],
                    "face": session["result"]["face"],
                }

            if time.monotonic() >= session["expires_at"]:
                raise ValueError(
                    "Face verification session expired. "
                    "Please log in again."
                )

            if session["attempts"] >= self.MAX_ATTEMPTS:
                raise ValueError(
                    "Maximum face verification attempts exceeded."
                )

            session["attempts"] += 1

            if not camera_service.is_running:
                raise RuntimeError(
                    "Camera is not running."
                )

            # Get the latest raw camera frame.
            frame_id, frame = (
                camera_service.get_latest_raw_frame()
            )

            if frame is None:
                return {
                    "success": True,
                    "verified": False,
                    "message": "Waiting for camera frame.",
                }

            # Do not process the same frame repeatedly.
            if frame_id == session["last_frame_id"]:
                return {
                    "success": True,
                    "verified": False,
                    "message": "Waiting for a new camera frame.",
                }

            session["last_frame_id"] = frame_id

            detected_faces = (
                camera_service.get_detected_faces(frame)
            )

            if not detected_faces:
                if not session["liveness_verified"]:
                    session["liveness"].no_face(
                        time.monotonic()
                    )

                return {
                    "success": True,
                    "verified": False,
                    "message": (
                        "No face detected. Look at the camera."
                    ),
                }

            if len(detected_faces) != 1:
                if not session["liveness_verified"]:
                    session["liveness"].no_face(
                        time.monotonic()
                    )

                return {
                    "success": True,
                    "verified": False,
                    "message": (
                        "Only one person should be visible."
                    ),
                }

            detected_face = detected_faces[0]

            # Match only against this account's registered faces.
            face_result = (
                camera_service.recognition_service
                .recognize_user_detected_faces(
                    session["user_id"],
                    detected_faces,
                )
            )

            if not face_result.get("match"):
                if not session["liveness_verified"]:
                    session["liveness"].no_face(
                        time.monotonic()
                    )

                return {
                    "success": True,
                    "verified": False,
                    "message": (
                        "Face does not match this account."
                    ),
                }

            # Extract facial keypoints.
            keypoints = self._extract_keypoints(
                detected_face
            )

            if keypoints is None:
                return {
                    "success": True,
                    "verified": False,
                    "message": (
                        "Unable to detect facial landmarks."
                    ),
                }

            # -------------------------------------------------
            # Liveness verification
            # -------------------------------------------------

            if not session["liveness_verified"]:

                liveness_result = (
                    session["liveness"].update(
                        keypoints,
                        time.monotonic(),
                        identity=session["user_id"],
                    )
                )

                # Check the explicit Boolean success field.
                if not liveness_result.get("live", False):
                    return {
                        "success": True,
                        "verified": False,
                        "message": liveness_result.get(
                            "status_text",
                            "Complete the liveness challenge.",
                        ),
                        "liveness": liveness_result,
                        "face": face_result,
                    }

                # Liveness has succeeded. Lock it for this session.
                session["liveness_verified"] = True
                session["liveness_result"] = liveness_result

            # -------------------------------------------------
            # Both checks have succeeded
            # -------------------------------------------------

            session["completed"] = True

            session["result"] = {
                "verified": True,
                "user_id": session["user_id"],
                "email": session["email"],
                "face": face_result,
                "liveness": session["liveness_result"],
            }

            return {
                "success": True,
                "verified": True,
                "message": (
                    "Face and liveness verification successful."
                ),
                "face": face_result,
                "liveness": session["liveness_result"],
            }

    # ---------------------------------------------------------
    # Consume successful verification exactly once
    # ---------------------------------------------------------

    def consume_success(self, challenge_token):
        claims = self._decode_challenge(
            challenge_token
        )

        with self._lock:
            session = self._sessions.get(
                claims["jti"]
            )

        if session is None:
            raise ValueError(
                "Verification session not found."
            )

        with session["lock"]:

            if (
                session["user_id"] != claims["user_id"]
                or session["email"] != claims["email"]
            ):
                raise ValueError(
                    "Authentication session mismatch."
                )

            if (
                not session["completed"]
                or session["result"] is None
                or not session["liveness_verified"]
            ):
                raise ValueError(
                    "Face and liveness verification is not complete."
                )

            if session.get("access_issued", False):
                raise ValueError(
                    "This verification has already been consumed."
                )

            session["access_issued"] = True
            result = session["result"]

        self._remove_session(claims["jti"])

        return result

    # ---------------------------------------------------------
    # Remove session and release camera lease
    # ---------------------------------------------------------

    def _remove_session(self, jti):
        with self._lock:
            session = self._sessions.pop(
                jti,
                None,
            )

        if session is None:
            return

        stream_id = session.get("stream_id")

        if stream_id:
            try:
                camera_service.unregister_stream(
                    stream_id
                )
            except Exception as exc:
                print(
                    "Could not release authentication "
                    "camera stream:",
                    exc,
                )

    # ---------------------------------------------------------
    # Cancel verification
    # ---------------------------------------------------------

    def cancel_session(self, challenge_token):
        claims = self._decode_challenge(
            challenge_token
        )

        self._remove_session(claims["jti"])

        return {
            "success": True,
            "message": "Face verification cancelled.",
        }


# Shared service instance
auth_face_service = AuthFaceService()