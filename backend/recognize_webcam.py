
import cv2

from services.face_recognition_service import FaceRecognitionService

camera = cv2.VideoCapture(0)

if not camera.isOpened():
    raise RuntimeError("Could not open webcam.")

recognition_service = FaceRecognitionService()

print("Single-person face recognition started.")
print("Press Q to quit.")

try:
    while True:
        success, frame = camera.read()

        if not success:
            print("Could not read camera frame.")
            break

        results = recognition_service.recognize_faces(frame)

        # Enforce exactly one visible face
        if len(results) == 0:
            message = "No face detected"
            color = (0, 0, 255)

        elif len(results) > 1:
            message = "Multiple faces! Only ONE person allowed."
            color = (0, 0, 255)

        else:
            result = results[0]

            x1, y1, x2, y2 = result["bbox"]
            name = result["name"]
            similarity = result["similarity"]

            color = (
                (0, 255, 0)
                if name != "Unknown"
                else (0, 0, 255)
            )

            cv2.rectangle(
                frame, (x1, y1), (x2, y2), color, 2
            )

            cv2.putText(
                frame,
                f"{name} ({similarity:.2f})",
                (x1, max(y1 - 10, 20)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                color,
                2
            )

            message = "Single face verified"

        # Display status
        cv2.putText(
            frame,
            message,
            (20, 35),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            color,
            2
        )

        cv2.imshow("Single-Person Face Recognition", frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

finally:
    camera.release()
    cv2.destroyAllWindows()
