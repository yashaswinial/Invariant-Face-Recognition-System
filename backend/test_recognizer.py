
import cv2
from services.face_recognizer import FaceRecognizer

# Load the test image
image_path = r"E:\6256ff88-0fea-4277-ad41-c0f71987cd8f.jpg"
image = cv2.imread(image_path)

if image is None:
    raise FileNotFoundError(f"Image not found: {image_path}")

# Initialize the face recognition model
recognizer = FaceRecognizer()

# Detect faces and generate embeddings
results = recognizer.get_face_embeddings(image)

print("Number of faces:", len(results))

for index, face in enumerate(results, start=1):
    print(f"\nFace {index}")
    print("Bounding box:", face["bbox"])
    print("Detection confidence:", face["det_score"])
    print("Embedding length:", len(face["embedding"]))
    print("First 5 embedding values:", face["embedding"][:5])
