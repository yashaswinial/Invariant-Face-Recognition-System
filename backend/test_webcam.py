
import cv2
from services.face_detector import FaceDetector

# Initialize webcam
camera = cv2.VideoCapture(0)

if not camera.isOpened():
    raise RuntimeError("Could not open webcam.")

# Initialize our existing face detector
detector = FaceDetector()

print("Real-time face detection started.")
print("Press Q to close the window.")

while True:
    success, frame = camera.read()

    if not success:
        print("Could not read camera frame.")
        break

    # Detect faces in the current frame
    faces = detector.detect_faces(frame)

    # Draw a bounding box around every detected face
    for face in faces:
        x = face["x"]
        y = face["y"]
        width = face["width"]
        height = face["height"]
        confidence = face["confidence"]

        cv2.rectangle(
            frame,
            (x, y),
            (x + width, y + height),
            (0, 255, 0),
            2
        )

        label = f"Face: {confidence:.2f}"

        cv2.putText(
            frame,
            label,
            (x, max(y - 10, 20)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 0),
            2
        )

    # Show the number of detected faces
    cv2.putText(
        frame,
        f"Faces detected: {len(faces)}",
        (20, 35),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (0, 255, 255),
        2
    )

    cv2.imshow("Real-Time Face Detection", frame)

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

camera.release()
cv2.destroyAllWindows()
