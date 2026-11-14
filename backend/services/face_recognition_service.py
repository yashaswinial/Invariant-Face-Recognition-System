import threading
import time

import numpy as np

from database import get_connection
from services.face_recognizer import FaceRecognizer
from services.face_matcher import FaceMatcher


class FaceRecognitionService:

    def __init__(self):
        self.recognizer = FaceRecognizer()
        self.matcher = FaceMatcher()

        self._db_lock = threading.Lock()
        self._last_refresh = 0.0
        self._cache_seconds = 2.0

        self._person_ids = []
        self._names = []
        self._matrix = None

    # ============================================
    # 1. LOAD ALL REGISTERED FACES
    # ============================================

    def load_registered_faces(self):
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("""
                    SELECT person_id, name, embedding,
                           registered_at, sample_count
                    FROM registered_faces
                    ORDER BY person_id
                """)

                rows = cursor.fetchall()

        return [
            {
                "person_id": person_id,
                "name": name,
                "embedding": embedding,
                "registered_at": registered_at,
                "sample_count": sample_count,
            }
            for person_id, name, embedding, registered_at, sample_count in rows
        ]

    # ============================================
    # 2. REFRESH GLOBAL FACE CACHE
    # ============================================

    def _refresh_cache(self):
        now = time.monotonic()

        if now - self._last_refresh < self._cache_seconds:
            return

        try:
            data = self.load_registered_faces()

            person_ids = []
            names = []
            rows = []

            for registered_data in data:
                vector = np.asarray(
                    registered_data["embedding"],
                    dtype=np.float32,
                )

                if vector.ndim != 1 or not np.all(np.isfinite(vector)):
                    continue

                norm = np.linalg.norm(vector)

                if norm == 0:
                    continue

                person_ids.append(registered_data["person_id"])
                names.append(registered_data["name"])
                rows.append(vector / norm)

            self._person_ids = person_ids
            self._names = names
            self._matrix = np.stack(rows) if rows else None
            self._last_refresh = now

        except Exception as error:
            print("PostgreSQL face cache refresh failed:", error)

            if self._last_refresh == 0.0:
                self._person_ids = []
                self._names = []
                self._matrix = None

    # ============================================
    # 3. GLOBAL FACE RECOGNITION
    # ============================================

    def recognize_detected_faces(self, detected_faces):

        with self._db_lock:
            self._refresh_cache()

            person_ids = list(self._person_ids)
            names = list(self._names)
            matrix = self._matrix

        results = []

        for detected_face in detected_faces:

            best_person_id = None
            best_name = "Unknown"
            best_similarity = 0.0

            embedding = np.asarray(
                detected_face["embedding"],
                dtype=np.float32,
            )

            norm = np.linalg.norm(embedding)

            if (
                matrix is not None
                and embedding.ndim == 1
                and np.all(np.isfinite(embedding))
                and norm > 0
                and matrix.shape[1] == embedding.shape[0]
            ):
                similarities = matrix @ (embedding / norm)

                best_index = int(np.argmax(similarities))
                score = float(similarities[best_index])

                if score > 0:
                    best_similarity = score
                    best_person_id = person_ids[best_index]
                    best_name = names[best_index]

            if best_similarity < self.matcher.THRESHOLD:
                best_person_id = None
                best_name = "Unknown"

            results.append({
                "person_id": best_person_id,
                "name": best_name,
                "similarity": round(float(best_similarity), 4),
                "bbox": detected_face["bbox"],
            })

        return results

    # ============================================
    # 4. ACCOUNT-SPECIFIC FACE VERIFICATION
    # ============================================

    def recognize_user_detected_faces(self, user_id, detected_faces):
        """
        Compare already-detected faces only against the
        embeddings belonging to the specified user.

        IMPORTANT:
        This method does not run InsightFace inference.
        The caller must obtain detected_faces through
        CameraService.get_detected_faces().
        """

        if not user_id or int(user_id) <= 0:
            raise ValueError("Invalid user account.")

        if not detected_faces:
            return {
                "match": False,
                "similarity": 0.0,
                "message": "No face detected.",
            }

        if len(detected_faces) > 1:
            return {
                "match": False,
                "similarity": 0.0,
                "message": (
                    "Multiple faces detected. "
                    "Only one person should be visible."
                ),
            }

        captured_embedding = np.asarray(
            detected_faces[0]["embedding"],
            dtype=np.float32,
        )

        if (
            captured_embedding.ndim != 1
            or not np.all(np.isfinite(captured_embedding))
        ):
            return {
                "match": False,
                "similarity": 0.0,
                "message": "Invalid face embedding.",
            }

        captured_norm = np.linalg.norm(captured_embedding)

        if captured_norm == 0:
            return {
                "match": False,
                "similarity": 0.0,
                "message": "Invalid face embedding.",
            }

        captured_embedding = captured_embedding / captured_norm

        # Only retrieve faces belonging to this account.
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT person_id, name, embedding
                    FROM registered_faces
                    WHERE user_id = %s
                    ORDER BY person_id
                    """,
                    (int(user_id),),
                )

                registered_faces = cursor.fetchall()

        if not registered_faces:
            return {
                "match": False,
                "similarity": 0.0,
                "message": "No face is registered for this account.",
            }

        best_person_id = None
        best_name = None
        best_similarity = 0.0

        for person_id, name, stored_embedding in registered_faces:

            stored_vector = np.asarray(
                stored_embedding,
                dtype=np.float32,
            )

            if (
                stored_vector.ndim != 1
                or stored_vector.shape != captured_embedding.shape
                or not np.all(np.isfinite(stored_vector))
            ):
                continue

            stored_norm = np.linalg.norm(stored_vector)

            if stored_norm == 0:
                continue

            stored_vector = stored_vector / stored_norm

            similarity = float(
                np.dot(captured_embedding, stored_vector)
            )

            if similarity > best_similarity:
                best_similarity = similarity
                best_person_id = person_id
                best_name = name

        is_match = (
            best_person_id is not None
            and best_similarity >= self.matcher.THRESHOLD
        )

        return {
            "match": is_match,
            "person_id": best_person_id if is_match else None,
            "name": best_name if is_match else None,
            "similarity": round(best_similarity, 4),
            "message": (
                "Face matched successfully."
                if is_match
                else "Face verification failed."
            ),
        }

    # ============================================
    # 5. LEGACY IMAGE-BASED ACCOUNT VERIFICATION
    # ============================================

    def recognize_user_face(self, user_id, image):
        """
        Legacy image-based method.

        Do not use this method in the new authentication
        workflow because it performs its own inference.

        Authentication should use:
        recognize_user_detected_faces()
        with detections from CameraService.
        """

        if image is None:
            raise ValueError("Image could not be loaded.")

        detected_faces = self.recognizer.get_face_embeddings(image)

        return self.recognize_user_detected_faces(
            user_id,
            detected_faces,
        )

    # ============================================
    # 6. RECOGNIZE FACES FROM AN IMAGE
    # ============================================

    def recognize_faces(self, image):

        if image is None:
            raise ValueError("Image could not be loaded.")

        detected_faces = self.recognizer.get_face_embeddings(image)

        return self.recognize_detected_faces(detected_faces)
