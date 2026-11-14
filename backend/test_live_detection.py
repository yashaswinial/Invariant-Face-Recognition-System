
import cv2
from services.face_recognizer import FaceRecognizer

print("Loading InsightFace model...")
recognizer = FaceRecognizer()
print("Model loaded. Opening webcam...")

camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)

if not camera.isOpened():
    print("ERROR: Could not open webcam.")
    raise SystemExit(1)

try:
    while True:
        success, frame = camera.read()

        if not success:
            print("ERROR: Could not read webcam frame.")
            break

        faces = recognizer.get_detected_faces(frame)

        for face in faces:
            x1, y1, x2, y2 = face.bbox.astype(int)
            score = float(face.det_score)

            cv2.rectangle(
                frame, (x1, y1), (x2, y2), (0, 255, 0), 2
            )
            cv2.putText(
                frame,
                f"Face: {score:.2f}",
                (x1, max(y1 - 10, 20)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 0),
                2
            )

        cv2.imshow("Face Detection Test - Press Q to Quit", frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

finally:
    camera.release()
    cv2.destroyAllWindows()

