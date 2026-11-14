
from datetime import datetime

import numpy as np
from psycopg.types.json import Jsonb

from database import get_connection
from services.face_recognizer import FaceRecognizer


class FaceRegistration:

    DUPLICATE_THRESHOLD = 0.60

    def __init__(self, recognizer=None):
        self.recognizer = recognizer or FaceRecognizer()

    # ============================================
    # 1. PREPARE FACE EMBEDDING
    # ============================================

    def prepare_face(self, name, images):
        """
        Validate face samples and generate one normalized
        embedding without inserting anything into the database.
        """

        if not isinstance(name, str) or not name.strip():
            raise ValueError("Person name cannot be empty.")

        name = name.strip()

        if isinstance(images, np.ndarray):
            images = [images]

        if not isinstance(images, (list, tuple)) or not images:
            raise ValueError("No face samples provided.")

        embeddings = []

        for index, image in enumerate(images, start=1):

            if image is None:
                raise ValueError(
                    f"Sample {index} is invalid."
                )

            faces = self.recognizer.get_face_embeddings(image)

            if len(faces) == 0:
                raise ValueError(
                    f"No face detected in sample {index}. "
                    "Please capture the samples again."
                )

            if len(faces) > 1:
                raise ValueError(
                    f"Multiple faces detected in sample {index}. "
                    "Only one person should be visible."
                )

            embedding = np.asarray(
                faces[0]["embedding"],
                dtype=np.float32,
            )

            if embedding.ndim != 1 or not np.all(np.isfinite(embedding)):
                raise ValueError(
                    f"Invalid face embedding in sample {index}."
                )

            norm = np.linalg.norm(embedding)

            if norm == 0:
                raise ValueError(
                    f"Invalid face embedding in sample {index}."
                )

            embeddings.append(embedding / norm)

        average_embedding = np.mean(
            np.stack(embeddings),
            axis=0,
        )

        norm = np.linalg.norm(average_embedding)

        if norm == 0 or not np.isfinite(norm):
            raise ValueError(
                "Could not create a valid face template."
            )

        normalized_embedding = average_embedding / norm

        return {
            "name": name,
            "embedding": normalized_embedding.tolist(),
            "samples": len(embeddings),
            "registered_at": datetime.now().isoformat(),
        }

    # ============================================
    # 2. CHECK DUPLICATE FACE
    # ============================================

    def check_duplicate(self, connection, embedding):
        """
        Compare a prepared embedding against all registered faces.

        The caller supplies the database connection so this check
        can run inside the signup transaction.
        """

        normalized_embedding = np.asarray(
            embedding,
            dtype=np.float32,
        )

        norm = np.linalg.norm(normalized_embedding)

        if norm == 0 or not np.isfinite(norm):
            raise ValueError("Invalid face template.")

        normalized_embedding = normalized_embedding / norm

        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT person_id, name, embedding
                FROM registered_faces
                """
            )

            existing_faces = cursor.fetchall()

        duplicate = None
        best_similarity = -1.0

        for person_id, existing_name, stored_embedding in existing_faces:

            existing_vector = np.asarray(
                stored_embedding,
                dtype=np.float32,
            )

            if (
                existing_vector.ndim != 1
                or existing_vector.shape != normalized_embedding.shape
                or not np.all(np.isfinite(existing_vector))
            ):
                continue

            existing_norm = np.linalg.norm(existing_vector)

            if existing_norm == 0:
                continue

            similarity = float(
                np.dot(
                    normalized_embedding,
                    existing_vector / existing_norm,
                )
            )

            if similarity > best_similarity:
                best_similarity = similarity
                duplicate = (person_id, existing_name)

        if (
            duplicate is not None
            and best_similarity >= self.DUPLICATE_THRESHOLD
        ):
            existing_id, existing_name = duplicate

            raise ValueError(
                "This face may already be registered. "
                f"Closest match: person ID {existing_id} "
                f"({existing_name}), similarity "
                f"{best_similarity:.4f}. "
                "Registration was rejected."
            )

    # ============================================
    # 3. SAVE FACE USING EXISTING CONNECTION
    # ============================================

    def save_face(self, connection, prepared_face, user_id=None):
        """
        Insert a prepared face using an existing database connection.

        Does not open or commit a separate transaction.
        """

        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO registered_faces
                    (
                        name,
                        embedding,
                        registered_at,
                        sample_count,
                        user_id
                    )
                VALUES (%s, %s, %s, %s, %s)
                RETURNING person_id, name
                """,
                (
                    prepared_face["name"],
                    Jsonb(prepared_face["embedding"]),
                    prepared_face["registered_at"],
                    prepared_face["samples"],
                    user_id,
                ),
            )

            person_id, saved_name = cursor.fetchone()

        return {
            "person_id": person_id,
            "name": saved_name,
            "samples": prepared_face["samples"],
            "message": "Face registered successfully.",
        }

    # ============================================
    # 4. EXISTING REGISTRATION METHOD
    # ============================================

    def register_face(self, name, images, user_id=None):
        """
        Preserve compatibility with existing dashboard registration.
        """

        prepared_face = self.prepare_face(name, images)

        with get_connection() as connection:

            self.check_duplicate(
                connection,
                prepared_face["embedding"],
            )

            result = self.save_face(
                connection,
                prepared_face,
                user_id,
            )

        return result
