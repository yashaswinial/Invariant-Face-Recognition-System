
import cv2
import json
from pathlib import Path

from services.face_recognizer import FaceRecognizer
from services.face_matcher import FaceMatcher
from services.liveness_detector import LivenessDetector

# Limit OpenCV's CPU thread usage
cv2.setNumThreads(2)

# Open webcam
camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)
camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)

if not camera.isOpened():
    raise RuntimeError("Could not open webcam.")

# Initialize the recognition model only once
recognizer = FaceRecognizer()
matcher = FaceMatcher()
liveness = LivenessDetector()

# Load registered embeddings directly; don't create another model
database_path = (
    Path(__file__).resolve().parent / "data" / "registered_faces.json"
)

if database_path.exists():
    with open(database_path, "r", encoding="utf-8") as file:
        registered_faces = json.load(file)
else:
    registered_faces = {}

print("Registered people:", list(registered_faces.keys()))
print("Blink to verify liveness. Press Q to quit.")

# Process one frame out of every three
PROCESS_EVERY = 3
frame_count = 0

last_faces = []
status = "Position your face"
status_color = (0, 165, 255)

try:
    while True:
        success, frame = camera.read()

        if not success:
            print("Could not read camera frame.")
            break

        frame_count += 1

        # Run expensive model inference less frequently
        if frame_count % PROCESS_EVERY == 1:
            faces = recognizer.get_detected_faces(frame)

            if len(faces) == 0:
                last_faces = []
                liveness = LivenessDetector()
                status = "No face detected"
                status_color = (0, 0, 255)

            elif len(faces) > 1:
                last_faces = []
                liveness = LivenessDetector()
                status = "WARNING: Only ONE person allowed"
                status_color = (0, 0, 255)

            else:
                face = faces[0]
                last_faces = [face]

                landmarks = getattr(
                    face, "landmark_2d_106", None
                )

                if landmarks is None:
                    status = "Landmarks unavailable"
                    status_color = (0, 0, 255)

                else:
                    live_result = liveness.update(landmarks)

                    if not live_result["live"]:
                        status = "Please blink to verify liveness"
                        status_color = (0, 165, 255)

                    else:
                        embedding = face.normed_embedding.tolist()

                        best_name = "Unknown"
                        best_similarity = -1.0

                        for name, data in registered_faces.items():
                            result = matcher.compare_faces(
                                embedding,
                                data["embedding"]
                            )

                            if result["similarity"] > best_similarity:
                                best_similarity = result["similarity"]

                            if result["match"]:
                                best_name = name

                        status = (
                            f"{best_name} ({best_similarity:.2f})"
                        )
                        status_color = (
                            (0, 255, 0)
                            if best_name != "Unknown"
                            else (0, 0, 255)
                        )

        # Draw the most recently processed face box
        for face in last_faces:
            x1, y1, x2, y2 = face.bbox.astype(int)

            cv2.rectangle(
                frame, (x1, y1), (x2, y2), status_color, 2
            )

        cv2.putText(
            frame,
            status,
            (20, 35),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            status_color,
            2
        )

        cv2.imshow("Optimized Live Face Authentication", frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

finally:
    camera.release()
    cv2.destroyAllWindows()
