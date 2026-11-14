
import cv2
from pathlib import Path
from services.face_detector import FaceDetector

detector = FaceDetector()

image_path = input("Enter the full path of a face image: ").strip().strip('"')
image = cv2.imread(image_path)

if image is None:
    print("ERROR: Could not load the image. Check the path.")
else:
    faces = detector.detect_faces(image.copy())

    print("Number of faces detected:", len(faces))

    for i, face in enumerate(faces, start=1):
        x = face["x"]
        y = face["y"]
        width = face["width"]
        height = face["height"]

        print(f"Face {i}: x={x}, y={y}, width={width}, height={height}")

        cv2.rectangle(
            image,
            (x, y),
            (x + width, y + height),
            (0, 255, 0),
            2
        )

    output_path = Path(__file__).with_name("detection_result.jpg")

    if cv2.imwrite(str(output_path), image):
        print("Result saved to:", output_path.resolve())
    else:
        print("ERROR: Could not save the result image.")
