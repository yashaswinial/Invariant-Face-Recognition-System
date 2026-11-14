
import threading
import time
import uuid

import cv2

from services.face_recognition_service import FaceRecognitionService
from services.head_pose_liveness import HeadPoseLiveness
from services.face_registration import FaceRegistration
from services.activity_logger import activity_logger


class CameraService:
    """Webcam, face recognition, and head-pose liveness.

    Three things run independently:
      - Capture thread: reads webcam frames.
      - Inference thread: detects and recognizes faces.
      - HTTP stream: draws the latest results on frames.

    Authentication sessions can also access copied raw frames
    without opening a second webcam.
    """

    IDLE_STOP_SECONDS = 3.0

    def __init__(self):
        self.camera = None

        self.lock = threading.Lock()
        self._lifecycle = threading.Lock()

        self.active_streams = set()
        self._idle_timer = None

        # Face recognition services
        self.recognition_service = FaceRecognitionService()

        self.recognizer = self.recognition_service.recognizer

        self.registration_service = FaceRegistration(
            recognizer=self.recognizer
        )

        # Dashboard liveness remains independent.
        self.liveness = HeadPoseLiveness()

        # Camera lifecycle
        self._run = threading.Event()
        self._capture_thread = None
        self._inference_thread = None

        # Latest raw camera frame
        self._frame_lock = threading.Lock()
        self._latest_frame = None
        self._frame_id = 0

        # Protect shared InsightFace model inference.
        self._recognizer_lock = threading.Lock()

        # Dashboard recognition state
        self._state_lock = threading.Lock()

        self._overlay = {
            "faces": [],
            "liveness": None,
        }

        self._last_face_time = None

        self.latest_status = self._idle_status()

    # ------------------------------------------------------------
    # Camera status
    # ------------------------------------------------------------

    @staticmethod
    def _idle_status():
        return {
            "recognition_status": "Waiting for recognition",
            "name": "—",
            "person_id": None,
            "similarity": None,
            "liveness_status": "Not verified",
            "live": False,
            "verified": False,
            "liveness_step": 0,
            "liveness_total": 4,
        }

    # ------------------------------------------------------------
    # Opening / closing the webcam
    # ------------------------------------------------------------

    def _open_camera(self):
        """Try several camera backends and indexes."""

        attempts = [
            (0, cv2.CAP_DSHOW),
            (0, cv2.CAP_MSMF),
            (0, cv2.CAP_ANY),
            (1, cv2.CAP_DSHOW),
        ]

        for index, backend in attempts:

            capture = cv2.VideoCapture(index, backend)

            if capture.isOpened():
                print(
                    f"Webcam opened "
                    f"(index={index}, backend={backend})"
                )

                return capture

            capture.release()

        return None

    def _cancel_idle_timer(self):

        if self._idle_timer is not None:
            self._idle_timer.cancel()
            self._idle_timer = None

    def start(self):
        """Start the webcam and its background threads."""

        with self._lifecycle:

            with self.lock:
                self._cancel_idle_timer()

                if (
                    self.camera is not None
                    and self._run.is_set()
                ):
                    return True

            camera = self._open_camera()

            if camera is None:
                print(
                    "Could not open any webcam. "
                    "Close other apps using the camera and try again."
                )

                return False

            camera.set(
                cv2.CAP_PROP_FRAME_WIDTH,
                640,
            )

            camera.set(
                cv2.CAP_PROP_FRAME_HEIGHT,
                480,
            )

            camera.set(
                cv2.CAP_PROP_BUFFERSIZE,
                1,
            )

            # Reset latest frame
            with self._frame_lock:
                self._latest_frame = None
                self._frame_id = 0

            # Reset dashboard state
            with self._state_lock:
                self._overlay = {
                    "faces": [],
                    "liveness": None,
                }

                self._last_face_time = None
                self.latest_status = self._idle_status()

            self.liveness = HeadPoseLiveness()

            with self.lock:

                self.camera = camera
                self._run.set()

                self._capture_thread = threading.Thread(
                    target=self._capture_loop,
                    args=(camera,),
                    daemon=True,
                    name="CameraCaptureThread",
                )

                self._inference_thread = threading.Thread(
                    target=self._inference_loop,
                    daemon=True,
                    name="CameraInferenceThread",
                )

                self._capture_thread.start()
                self._inference_thread.start()

            return True

    def _shutdown_locked(self):
        """Mark camera and streams as stopped. Requires self.lock."""

        self.active_streams.clear()

        self._cancel_idle_timer()

        self._run.clear()
        self.camera = None

        return [
            self._capture_thread,
            self._inference_thread,
        ]

    def _join(self, threads):

        current = threading.current_thread()

        for thread in threads:

            if thread is not None and thread is not current:
                thread.join(timeout=3)

    def stop(self):
        """Stop the webcam and background threads."""

        with self._lifecycle:

            with self.lock:
                threads = self._shutdown_locked()

            self._join(threads)

            with self._frame_lock:
                self._latest_frame = None

            with self._state_lock:

                self._overlay = {
                    "faces": [],
                    "liveness": None,
                }

                self._last_face_time = None
                self.latest_status = self._idle_status()

    def is_running(self):
        return self._run.is_set()

    # ------------------------------------------------------------
    # Browser stream bookkeeping
    # ------------------------------------------------------------

    def register_stream(self):

        stream_id = uuid.uuid4().hex

        with self.lock:
            self._cancel_idle_timer()
            self.active_streams.add(stream_id)

        return stream_id

    def is_stream_active(self, stream_id):

        with self.lock:
            return (
                stream_id in self.active_streams
                and self._run.is_set()
            )

    def unregister_stream(self, stream_id):
        """Stop webcam after a delay when all streams close."""

        with self.lock:

            self.active_streams.discard(stream_id)

            if self.active_streams or not self._run.is_set():
                return

            self._cancel_idle_timer()

            self._idle_timer = threading.Timer(
                self.IDLE_STOP_SECONDS,
                self._stop_if_idle,
            )

            self._idle_timer.daemon = True
            self._idle_timer.start()

    def _stop_if_idle(self):

        with self._lifecycle:

            with self.lock:

                if self.active_streams or not self._run.is_set():
                    return

                threads = self._shutdown_locked()

            self._join(threads)

            with self._frame_lock:
                self._latest_frame = None

            with self._state_lock:

                self._overlay = {
                    "faces": [],
                    "liveness": None,
                }

                self._last_face_time = None
                self.latest_status = self._idle_status()

    # ------------------------------------------------------------
    # Capture thread
    # ------------------------------------------------------------

    def _capture_loop(self, camera):

        try:

            while self._run.is_set():

                success, frame = camera.read()

                if not success or frame is None:
                    time.sleep(0.02)
                    continue

                with self._frame_lock:

                    self._latest_frame = frame
                    self._frame_id += 1

        finally:
            camera.release()

    # ------------------------------------------------------------
    # Authentication frame access
    # ------------------------------------------------------------

    def get_latest_raw_frame(self):
        """
        Return a copy of the latest unannotated webcam frame.

        Returns:
            (frame_id, frame)

        If no frame is available:
            (frame_id, None)
        """

        with self._frame_lock:

            if self._latest_frame is None:
                return self._frame_id, None

            return (
                self._frame_id,
                self._latest_frame.copy(),
            )

    # ------------------------------------------------------------
    # Shared face inference
    # ------------------------------------------------------------

    def get_detected_faces(self, frame):
        """
        Run InsightFace inference safely.

        Authentication sessions should use this method instead
        of calling the recognizer directly.
        """

        if frame is None:
            return []

        with self._recognizer_lock:

            return self.recognizer.get_face_embeddings(frame)

    # ------------------------------------------------------------
    # Dashboard inference thread
    # ------------------------------------------------------------

    def _inference_loop(self):

        last_id = 0

        while self._run.is_set():

            with self._frame_lock:

                frame = self._latest_frame
                frame_id = self._frame_id

            if frame is None or frame_id == last_id:
                time.sleep(0.005)
                continue

            last_id = frame_id

            try:
                self._process_frame(frame)

            except Exception as error:

                print(
                    "Face recognition/liveness error:",
                    error,
                )

                time.sleep(0.05)

    @staticmethod
    def _area(bbox):

        x1, y1, x2, y2 = bbox

        return max(0, x2 - x1) * max(0, y2 - y1)

    def _process_frame(self, frame):

        now = time.monotonic()

        detected_faces = self.get_detected_faces(frame)

        if not detected_faces:

            live = self.liveness.no_face(now)

            with self._state_lock:

                self._overlay = {
                    "faces": [],
                    "liveness": live,
                }

                if (
                    self._last_face_time is None
                    or now - self._last_face_time > 1.0
                ):

                    status = self._idle_status()

                    status["liveness_status"] = live["status_text"]
                    status["liveness_step"] = live["done"]
                    status["liveness_total"] = live["total"]

                    self.latest_status = status

            return

        recognition_results = (
            self.recognition_service.recognize_detected_faces(
                detected_faces
            )
        )

        # Run dashboard liveness on the largest detected face.
        main = max(
            range(len(detected_faces)),
            key=lambda i: self._area(
                detected_faces[i]["bbox"]
            ),
        )

        main_result = recognition_results[main]

        live = self.liveness.update(
            detected_faces[main]["kps"],
            now=now,
            identity=main_result["person_id"],
        )

        faces = []

        for index, (face, result) in enumerate(
            zip(detected_faces, recognition_results)
        ):

            activity_logger.record_event(
                result["name"],
                result["similarity"],
            )

            faces.append({
                "person_id": result["person_id"],
                "bbox": face["bbox"],
                "name": result["name"],
                "similarity": result["similarity"],
                "main": index == main,
            })

        name = main_result["name"]
        person_id = main_result["person_id"]
        similarity = main_result["similarity"]

        status = {
            "recognition_status": (
                "Face recognized"
                if name != "Unknown"
                else (
                    "Unknown face"
                    if similarity > 0
                    else "Waiting for recognition"
                )
            ),

            "name": name,
            "person_id": person_id,
            "similarity": round(float(similarity), 4),

            "liveness_status": live["status_text"],
            "live": bool(live["live"]),

            "verified": bool(
                live["live"] and person_id is not None
            ),

            "liveness_step": live["done"],
            "liveness_total": live["total"],

            "head_pose": {
                "yaw": live["yaw"],
                "pitch": live["pitch"],
            },
        }

        with self._state_lock:

            self._last_face_time = now

            self._overlay = {
                "faces": faces,
                "liveness": live,
            }

            self.latest_status = status

    # ------------------------------------------------------------
    # Dashboard status access
    # ------------------------------------------------------------

    def get_status(self):

        with self._state_lock:
            return self.latest_status.copy()

    # ------------------------------------------------------------
    # Browser frame
    # ------------------------------------------------------------

    def get_frame(self, after_id=0):
        """Return (frame_id, annotated mirrored frame)."""

        frame_id, frame = self.get_latest_raw_frame()

        if frame is None or frame_id == after_id:
            return after_id, None

        display = cv2.flip(frame, 1)

        with self._state_lock:
            overlay = self._overlay.copy()

        self._draw_overlay(display, overlay)

        return frame_id, display

    # ------------------------------------------------------------
    # Drawing helpers
    # ------------------------------------------------------------

    @staticmethod
    def _text(
        image,
        text,
        origin,
        scale,
        color,
        thickness=2,
    ):

        cv2.putText(
            image,
            text,
            origin,
            cv2.FONT_HERSHEY_SIMPLEX,
            scale,
            (0, 0, 0),
            thickness + 3,
            cv2.LINE_AA,
        )

        cv2.putText(
            image,
            text,
            origin,
            cv2.FONT_HERSHEY_SIMPLEX,
            scale,
            color,
            thickness,
            cv2.LINE_AA,
        )

    def _draw_overlay(self, image, overlay):

        height, width = image.shape[:2]

        for face in overlay["faces"]:

            x1, y1, x2, y2 = face["bbox"]

            # Mirror face rectangle with the preview.
            x1, x2 = width - x2, width - x1

            known = face["person_id"] is not None

            color = (
                (0, 200, 0)
                if known
                else (0, 0, 255)
            )

            cv2.rectangle(
                image,
                (x1, y1),
                (x2, y2),
                color,
                2,
            )

            person_id = face["person_id"]

            identity_text = (
                f"{face['name']} (ID: {person_id})"
                if person_id is not None
                else face["name"]
            )

            self._text(
                image,
                (
                    f"{identity_text} | "
                    f"{face['similarity']:.2f}"
                ),
                (x1, max(y1 - 10, 55)),
                0.6,
                color,
            )

        live = overlay["liveness"]

        cv2.rectangle(
            image,
            (0, 0),
            (width, 38),
            (30, 30, 30),
            -1,
        )

        if live is None or not overlay["faces"]:

            banner = (
                "No face detected - look at the camera"
            )

            banner_color = (0, 200, 255)

        else:

            banner = live["status_text"]

            banner_color = (
                (0, 255, 0)
                if live["live"]
                else (255, 255, 255)
            )

        self._text(
            image,
            banner,
            (10, 27),
            0.7,
            banner_color,
        )

        if live is None or not overlay["faces"]:
            return

        # Liveness progress dots.
        for i in range(live["total"]):

            center = (
                width - 20 - (
                    live["total"] - 1 - i
                ) * 22,
                19,
            )

            done = i < live["done"]

            cv2.circle(
                image,
                center,
                7,
                (
                    (0, 220, 0)
                    if done
                    else (120, 120, 120)
                ),
                -1 if done else 2,
                cv2.LINE_AA,
            )

        # Arrow showing the requested head movement.
        direction = live["direction"]

        if direction is not None:

            cx = width // 2
            cy = height // 2
            reach = 90

            vectors = {
                "LEFT": (-reach, 0),
                "RIGHT": (reach, 0),
                "UP": (0, -reach),
                "DOWN": (0, reach),
            }

            dx, dy = vectors[direction]

            cv2.arrowedLine(
                image,
                (cx - dx // 3, cy - dy // 3),
                (cx + dx, cy + dy),
                (0, 200, 255),
                5,
                cv2.LINE_AA,
                0,
                0.35,
            )


# ------------------------------------------------------------
# Shared camera service instance
# ------------------------------------------------------------

camera_service = CameraService()
