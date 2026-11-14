
from insightface.app import FaceAnalysis


class FaceRecognizer:
    def __init__(self):
        # Only load what we use: face detection + face recognition.
        # The default also loads 3D landmarks, 106-point landmarks and
        # gender/age models, which are never used and slow every frame.
        # Embeddings are identical, so registered faces stay valid.
        self.model = FaceAnalysis(
            name="buffalo_l",
            allowed_modules=["detection", "recognition"],
            providers=["CPUExecutionProvider"]
        )

        self.model.prepare(
            ctx_id=-1,
            det_size=(320, 320)
        )

    def get_detected_faces(self, image):
        if image is None:
            raise ValueError("Image could not be loaded")

        return self.model.get(image)

    def get_face_embeddings(self, image):
        faces = self.get_detected_faces(image)

        results = []

        for face in faces:
            results.append({
                "embedding": face.normed_embedding.tolist(),
                "bbox": face.bbox.astype(int).tolist(),
                "det_score": float(face.det_score),
                # 5 key points: eyes, nose, mouth corners (head pose)
                "kps": face.kps.tolist()
            })

        return results
