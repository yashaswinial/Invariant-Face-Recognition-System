
import numpy as np


class FaceMatcher:
    # Preliminary threshold for experimentation only.
    # Calibrate it using a larger evaluation dataset.
    THRESHOLD = 0.60

    @staticmethod
    def cosine_similarity(embedding1, embedding2):
        vector1 = np.asarray(embedding1, dtype=np.float32)
        vector2 = np.asarray(embedding2, dtype=np.float32)

        if vector1.shape != vector2.shape:
            raise ValueError(
                "Embeddings must have the same dimensions"
            )

        norm1 = np.linalg.norm(vector1)
        norm2 = np.linalg.norm(vector2)

        if norm1 == 0 or norm2 == 0:
            raise ValueError(
                "Embeddings must not be zero vectors"
            )

        score = np.dot(vector1, vector2) / (norm1 * norm2)
        return float(score)

    @classmethod
    def compare_faces(cls, embedding1, embedding2):
        score = cls.cosine_similarity(
            embedding1, embedding2
        )

        return {
            "similarity": round(score, 4),
            "threshold": cls.THRESHOLD,
            "match": score >= cls.THRESHOLD
        }
