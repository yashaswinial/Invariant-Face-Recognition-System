
import cv2

from services.face_recognizer import FaceRecognizer
from services.face_matcher import FaceMatcher

image_path1 = r"E:\6256ff88-0fea-4277-ad41-c0f71987cd8f.jpg"
image_path2 = r"E:\32171b51-0ffd-4e28-81d8-a66ab6ebd763.jpg"

image1 = cv2.imread(image_path1)
image2 = cv2.imread(image_path2)

if image1 is None:
    raise FileNotFoundError(f"First image not found: {image_path1}")

if image2 is None:
    raise FileNotFoundError(f"Second image not found: {image_path2}")

recognizer = FaceRecognizer()
matcher = FaceMatcher()

faces1 = recognizer.get_face_embeddings(image1)
faces2 = recognizer.get_face_embeddings(image2)

if not faces1:
    raise ValueError("No face detected in the first image")

if not faces2:
    raise ValueError("No face detected in the second image")

embedding1 = faces1[0]["embedding"]
embedding2 = faces2[0]["embedding"]

result = matcher.compare_faces(embedding1, embedding2)

print("\n--- Face Matching Result ---")
print("Image 1:", image_path1)
print("Image 2:", image_path2)
print("Similarity:", result["similarity"])
print("Threshold:", result["threshold"])
print("Match decision:", result["match"])
