
import cv2
from insightface.app import FaceAnalysis

model = FaceAnalysis(
    name="buffalo_l",
    providers=["CPUExecutionProvider"]
)
model.prepare(ctx_id=-1, det_size=(640, 640))

camera = cv2.VideoCapture(0)

if not camera.isOpened():
    raise RuntimeError("Could not open webcam.")

print("Landmark inspection started. Press Q to quit.")
printed = False

try:
    while True:
        success, frame = camera.read()

        if not success:
            break

        faces = model.get(frame)

        for face in faces:
            landmarks = getattr(face, "landmark_2d_106", None)

            if landmarks is None:
                continue

            if not printed:
                print("Landmark shape:", landmarks.shape)
                print("\nCandidate eye landmark coordinates:")

                for index in list(range(33, 43)) + list(range(87, 97)):
                    print(index, landmarks[index].astype(int).tolist())

                printed = True

            # Draw all landmarks with their indices
            for index, point in enumerate(landmarks):
                x, y = point.astype(int)

                cv2.circle(frame, (x, y), 2, (0, 255, 0), -1)
                cv2.putText(
                    frame,
                    str(index),
                    (x + 2, y - 2),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.35,
                    (0, 255, 255),
                    1
                )

        cv2.imshow("106 Facial Landmark Inspection", frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

finally:
    camera.release()
    cv2.destroyAllWindows()
