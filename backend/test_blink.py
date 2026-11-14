
import cv2
from insightface.app import FaceAnalysis
from services.liveness_detector import LivenessDetector

model = FaceAnalysis(
    name="buffalo_l",
    providers=["CPUExecutionProvider"]
)
model.prepare(ctx_id=-1, det_size=(320, 320))

camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)

camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)

if not camera.isOpened():
    raise RuntimeError("Could not open webcam.")

liveness = LivenessDetector()

print("Blink test started. Blink naturally.")
print("Press R to reset. Press Q to quit.")

try:
    while True:
        success, frame = camera.read()

        if not success:
            break

        faces = model.get(frame)

        if len(faces) == 1:
            landmarks = getattr(
                faces[0], "landmark_2d_106", None
            )

            if landmarks is not None:
                result = liveness.update(landmarks)

                status = (
                    "BLINK DETECTED"
                    if result["blink_detected"]
                    else "Blink to test liveness"
                )

                cv2.putText(
                    frame,
                    f"EAR: {result['ear']}",
                    (20, 35),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (0, 255, 255),
                    2
                )

                cv2.putText(
                    frame,
                    status,
                    (20, 70),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (0, 255, 0)
                    if result["blink_detected"]
                    else (0, 0, 255),
                    2
                )
        else:
            message = (
                "No face detected"
                if len(faces) == 0
                else "Only ONE person allowed"
            )

            cv2.putText(
                frame,
                message,
                (20, 35),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 0, 255),
                2
            )

        cv2.imshow("Blink Liveness Test", frame)
        key = cv2.waitKey(1) & 0xFF

        if key == ord("q"):
            break
        elif key == ord("r"):
            liveness = LivenessDetector()
            print("Blink state reset.")

finally:
    camera.release()
    cv2.destroyAllWindows()
