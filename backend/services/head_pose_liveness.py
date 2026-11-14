"""
Head-pose liveness verification.

The user must complete the configured head movement challenge.
Once completed, liveness remains completed for the lifetime of
this instance. A new login challenge creates a new instance.
"""

import random
import time

import numpy as np


class HeadPoseLiveness:
    # ---------------------------------------------------------
    # Configuration
    # ---------------------------------------------------------

    YAW_THRESHOLD = 0.18
    PITCH_THRESHOLD = 0.10

    CROSS_AXIS_LIMIT = 1.6
    CENTER_TOLERANCE = 0.5

    CALIBRATION_FRAMES = 5
    HOLD_FRAMES = 3
    CENTER_FRAMES = 2

    STEP_TIMEOUT = 15.0
    FACE_LOST_RESET = 3.0

    YAW_LEFT_SIGN = 1

    DIRECTIONS = ("LEFT", "RIGHT", "UP", "DOWN")
    ACTIVE_DIRECTIONS = ("DOWN",)

    def __init__(self):
        self.reset()

    # ---------------------------------------------------------
    # Reset
    # ---------------------------------------------------------

    def reset(self, notice=""):
        self.order = random.sample(
            self.ACTIVE_DIRECTIONS,
            len(self.ACTIVE_DIRECTIONS),
        )

        self.index = 0
        self.state = "calibrating"
        self.state_since = None

        self.hold = 0
        self.samples = []

        self.base_yaw = 0.0
        self.base_pitch = 0.0

        self.identity = None
        self.last_seen = None

        self.notice = notice

        self.yaw = 0.0
        self.pitch = 0.0

    # ---------------------------------------------------------
    # Face pose estimation
    # ---------------------------------------------------------

    @staticmethod
    def estimate_pose(kps):
        points = np.asarray(kps, dtype=np.float32)

        if points.shape != (5, 2):
            return None

        if not np.isfinite(points).all():
            return None

        eye_mid = points[:2].mean(axis=0)
        mouth_mid = points[3:5].mean(axis=0)
        nose = points[2]

        eye_distance = abs(
            float(points[1][0] - points[0][0])
        )

        face_height = float(
            mouth_mid[1] - eye_mid[1]
        )

        if eye_distance < 1e-3 or face_height < 1e-3:
            return None

        yaw = (
            float(nose[0] - eye_mid[0]) / eye_distance
        )

        pitch = (
            float(nose[1] - eye_mid[1]) / face_height
        )

        return yaw, pitch

    # ---------------------------------------------------------
    # Missing face handling
    # ---------------------------------------------------------

    def no_face(self, now=None):
        now = time.monotonic() if now is None else now

        # Completed liveness must never restart.
        if self.state == "completed":
            return self._snapshot()

        if (
            self.last_seen is not None
            and now - self.last_seen > self.FACE_LOST_RESET
        ):
            self.reset("Face lost - starting again")

        return self._snapshot()

    # ---------------------------------------------------------
    # Main update
    # ---------------------------------------------------------

    def update(self, kps, now=None, identity=None):
        now = time.monotonic() if now is None else now

        # Keep successful liveness locked.
        if self.state == "completed":
            return self._snapshot()

        pose = self.estimate_pose(kps)

        if pose is None:
            return self.no_face(now)

        # Prevent a different person from continuing the challenge.
        if identity is not None and identity != "Unknown":
            if (
                self.identity is not None
                and identity != self.identity
            ):
                self.reset(
                    "Different person detected - starting again"
                )

            self.identity = identity

        self.last_seen = now

        self.yaw, self.pitch = pose

        if self.state == "calibrating":
            self._calibrate(now)

        elif self.state == "challenge":
            self._challenge(now)

        elif self.state == "returning":
            self._returning(now)

        return self._snapshot()

    # ---------------------------------------------------------
    # Calibration
    # ---------------------------------------------------------

    def _calibrate(self, now):
        self.samples.append(
            (self.yaw, self.pitch)
        )

        if len(self.samples) >= self.CALIBRATION_FRAMES:
            self.base_yaw = float(
                np.median([sample[0] for sample in self.samples])
            )

            self.base_pitch = float(
                np.median([sample[1] for sample in self.samples])
            )

            self.samples = []

            self.state = "challenge"
            self.state_since = now
            self.hold = 0
            self.notice = ""

    # ---------------------------------------------------------
    # Pose calculations
    # ---------------------------------------------------------

    def _deltas(self):
        return (
            self.yaw - self.base_yaw,
            self.pitch - self.base_pitch,
        )

    def _direction_reached(self, direction):
        dyaw, dpitch = self._deltas()

        user_yaw = self.YAW_LEFT_SIGN * dyaw

        yaw_ok = (
            abs(dyaw)
            < self.YAW_THRESHOLD * self.CROSS_AXIS_LIMIT
        )

        pitch_ok = (
            abs(dpitch)
            < self.PITCH_THRESHOLD * self.CROSS_AXIS_LIMIT
        )

        if direction == "LEFT":
            return (
                user_yaw > self.YAW_THRESHOLD
                and pitch_ok
            )

        if direction == "RIGHT":
            return (
                user_yaw < -self.YAW_THRESHOLD
                and pitch_ok
            )

        if direction == "UP":
            return (
                dpitch < -self.PITCH_THRESHOLD
                and yaw_ok
            )

        if direction == "DOWN":
            return (
                dpitch > self.PITCH_THRESHOLD
                and yaw_ok
            )

        return False

    def _is_centered(self):
        dyaw, dpitch = self._deltas()

        return (
            abs(dyaw)
            < self.YAW_THRESHOLD * self.CENTER_TOLERANCE
            and
            abs(dpitch)
            < self.PITCH_THRESHOLD * self.CENTER_TOLERANCE
        )

    # ---------------------------------------------------------
    # Timeout
    # ---------------------------------------------------------

    def _timed_out(self, now):
        return (
            self.state_since is not None
            and now - self.state_since > self.STEP_TIMEOUT
        )

    # ---------------------------------------------------------
    # Challenge
    # ---------------------------------------------------------

    def _challenge(self, now):
        if self._timed_out(now):
            self.reset("Too slow - starting again")
            return

        direction = self.order[self.index]

        if self._direction_reached(direction):
            self.hold += 1
        else:
            self.hold = 0

        if self.hold >= self.HOLD_FRAMES:
            self.index += 1
            self.hold = 0

            if self.index >= len(self.order):
                # Liveness success is permanent for this instance.
                self.state = "completed"
                self.state_since = None
                self.notice = "Liveness Verified"
                return

            self.state = "returning"
            self.state_since = now

    # ---------------------------------------------------------
    # Return to center
    # ---------------------------------------------------------

    def _returning(self, now):
        if self._timed_out(now):
            self.reset("Too slow - starting again")
            return

        if self._is_centered():
            self.hold += 1
        else:
            self.hold = 0

        if self.hold >= self.CENTER_FRAMES:
            self.hold = 0
            self.state = "challenge"
            self.state_since = now

    # ---------------------------------------------------------
    # Result
    # ---------------------------------------------------------

    def _snapshot(self):
        total = len(self.order)

        if self.state == "completed":
            text = "Liveness Verified"
            direction = None

        elif self.state == "challenge":
            direction = self.order[self.index]
            text = (
                f"Turn your head {direction} "
                f"({self.index + 1}/{total})"
            )

        elif self.state == "returning":
            direction = None
            text = "Good - look straight at the camera"

        else:
            direction = None
            text = self.notice or "Look straight at the camera"

        dyaw, dpitch = self._deltas()

        return {
            "live": self.state == "completed",
            "state": self.state,
            "status_text": text,
            "direction": direction,
            "done": self.index,
            "total": total,
            "yaw": round(dyaw, 3),
            "pitch": round(dpitch, 3),
        }
