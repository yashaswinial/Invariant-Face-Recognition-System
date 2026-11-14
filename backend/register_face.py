import cv2
import time

from services.face_registration import FaceRegistration

cv2.setNumThreads(2)

camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)
camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)

if not camera.isOpened():
    raise RuntimeError("Could not open webcam.")

registration = FaceRegistration()

name = input("\nEnter the person's name: ").strip()

if not name:
    camera.release()
    raise ValueError("Name cannot be empty.")

TOTAL_SAMPLES = 5
SAMPLE_INTERVAL = 1.5
PROCESS_EVERY = 3

samples = []
frame_count = 0
last_capture_time = 0
face_count = 0
status = "Position your face in the camera"

positions = [
    "Look straight",
    "Turn slightly LEFT",
    "Look straight",
    "Turn slightly RIGHT",
    "Look straight"
]

print("\n=== Automatic Face Registration ===")
print("Keep only ONE face visible.")
print("Follow the head-position instructions.")
print("Samples are captured automatically.")
print("Press Q to cancel.")

try:
    while len(samples) < TOTAL_SAMPLES:
        success, frame = camera.read()

        if not success:
            print("Could not read camera frame.")
            break

        frame_count += 1
        current_time = time.time()

        if frame_count % PROCESS_EVERY == 1:
            faces = registration.recognizer.get_detected_faces(frame)
            face_count = len(faces)

            if face_count == 0:
                status = "No face detected - look at camera"

            elif face_count > 1:
                status = "WARNING: Only ONE person allowed"

            else:
                face = faces[0]
                x1, y1, x2, y2 = face.bbox.astype(int)

                face_width = x2 - x1
                face_height = y2 - y1

                if face_width < 100 or face_height < 100:
                    status = "Move closer to the camera"

                else:
                    height, width = frame.shape[:2]

                    x1 = max(0, x1)
                    y1 = max(0, y1)
                    x2 = min(width, x2)
                    y2 = min(height, y2)

                    face_region = frame[y1:y2, x1:x2]

                    if face_region.size == 0:
                        status = "Invalid face region"

                    else:
                        gray_face = cv2.cvtColor(
                            face_region, cv2.COLOR_BGR2GRAY
                        )

                        sharpness = cv2.Laplacian(
                            gray_face, cv2.CV_64F
                        ).var()

                        if sharpness < 60:
                            status = "Image blurry - hold still"

                        elif current_time - last_capture_time >= SAMPLE_INTERVAL:
                            samples.append(frame.copy())
                            last_capture_time = current_time

                            print(
                                f"Captured sample "
                                f"{len(samples)}/{TOTAL_SAMPLES} "
                                f"(sharpness: {sharpness:.1f})"
                            )

                            if len(samples) < TOTAL_SAMPLES:
                                status = (
                                    f"Sample captured. Next: "
                                    f"{positions[len(samples)]}"
                                )
                            else:
                                status = "All samples captured!"

        display_frame = frame.copy()

        color = (0, 255, 0) if face_count == 1 else (0, 0, 255)

        cv2.putText(
            display_frame,
            f"Registering: {name}",
            (20, 35),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 255, 255),
            2
        )

        cv2.putText(
            display_frame,
            f"Samples: {len(samples)}/{TOTAL_SAMPLES}",
            (20, 70),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            color,
            2
        )

        instruction = (
            positions[len(samples)]
            if len(samples) < TOTAL_SAMPLES
            else "Registration processing..."
        )

        cv2.putText(
            display_frame,
            instruction,
            (20, 105),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (255, 255, 0),
            2
        )

        cv2.putText(
            display_frame,
            status,
            (20, 140),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            color,
            2
        )

        cv2.putText(
            display_frame,
            "Press Q to cancel",
            (20, 175),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (255, 255, 255),
            2
        )

        cv2.imshow("Automatic Face Registration", display_frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            print("Registration cancelled.")
            break

    if len(samples) == TOTAL_SAMPLES:
        print("\nGenerating the combined face template...")
        result = registration.register_face(name, samples)
        print("\n", result)

finally:
    camera.release()
    cv2.destroyAllWindows()