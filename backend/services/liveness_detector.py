import numpy as np


class LivenessDetector:
    EAR_THRESHOLD = 0.55
    REQUIRED_CLOSED_FRAMES = 2

    def __init__(self):
        self.reset()

    def reset(self):
        self.closed_frames = 0
        self.blink_detected = False
        self.last_ear = None

    @staticmethod
    def eye_aspect_ratio(eye_points):
        points = np.asarray(
            eye_points,
            dtype=np.float32
        )

        vertical_1 = np.linalg.norm(
            points[1] - points[5]
        )

        vertical_2 = np.linalg.norm(
            points[2] - points[4]
        )

        horizontal = np.linalg.norm(
            points[0] - points[3]
        )

        if horizontal <= 0:
            return 0.0

        return float(
            (vertical_1 + vertical_2)
            / (2.0 * horizontal)
        )

    def no_face(self):
        # Clear an incomplete blink when the face disappears.
        # Never clear a successfully detected blink.
        if not self.blink_detected:
            self.closed_frames = 0

        return self._snapshot()

    def update(self, landmarks):
        # Once a blink is verified, preserve the result.
        if self.blink_detected:
            return self._snapshot()

        try:
            points = np.asarray(
                landmarks,
                dtype=np.float32
            )
        except (TypeError, ValueError):
            return self.no_face()

        if points.shape != (106, 2):
            return self.no_face()

        if not np.isfinite(points).all():
            return self.no_face()

        # InsightFace 106-point eye landmarks.
        left_eye = points[[35, 36, 37, 38, 39, 40]]
        right_eye = points[[89, 90, 91, 92, 93, 94]]

        left_ear = self.eye_aspect_ratio(left_eye)
        right_ear = self.eye_aspect_ratio(right_eye)

        average_ear = (left_ear + right_ear) / 2.0

        self.last_ear = average_ear

        if average_ear < self.EAR_THRESHOLD:
            self.closed_frames += 1

        else:
            # Eyes reopened after sufficient closed frames.
            if (
                self.closed_frames
                >= self.REQUIRED_CLOSED_FRAMES
            ):
                self.blink_detected = True

            self.closed_frames = 0

        return self._snapshot()

    def _snapshot(self):
        return {
            "live": self.blink_detected,
            "blink_detected": self.blink_detected,
            "ear": (
                round(self.last_ear, 3)
                if self.last_ear is not None
                else None
            ),
            "closed_frames": self.closed_frames,
            "status_text": (
                "Liveness Verified"
                if self.blink_detected
                else "Please blink naturally"
            )
        }