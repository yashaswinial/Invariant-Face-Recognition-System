
import json
import os
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
JSON_PATH = BASE_DIR / "data" / "registered_faces.json"

load_dotenv(BASE_DIR / ".env")


def migrate_faces():
    if not JSON_PATH.exists():
        raise FileNotFoundError(
            f"Face backup not found: {JSON_PATH}"
        )

    with JSON_PATH.open("r", encoding="utf-8") as file:
        faces = json.load(file)

    if not isinstance(faces, dict):
        raise ValueError("Unexpected registered faces JSON format.")

    for name, record in faces.items():
        if (
            not isinstance(name, str)
            or not name.strip()
            or not isinstance(record, dict)
            or not isinstance(record.get("embedding"), list)
            or not record["embedding"]
        ):
            raise ValueError(f"Invalid face record: {name!r}")

        if not all(
            isinstance(value, (int, float)) and not isinstance(value, bool)
            and __import__("math").isfinite(value)
            for value in record["embedding"]
        ):
            raise ValueError(f"Invalid embedding values for {name!r}")

    connection_settings = {
        "host": os.getenv("DB_HOST"),
        "port": os.getenv("DB_PORT", "5432"),
        "dbname": os.getenv("DB_NAME"),
        "user": os.getenv("DB_USER"),
        "password": os.getenv("DB_PASSWORD"),
        "connect_timeout": 5,
    }

    inserted = 0
    skipped = 0

    with psycopg.connect(**connection_settings) as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS registered_faces (
                    name TEXT PRIMARY KEY,
                    embedding JSONB NOT NULL,
                    registered_at TEXT NOT NULL,
                    sample_count INTEGER NOT NULL
                        CHECK (sample_count > 0)
                )
            """)

            for name, record in faces.items():
                cursor.execute(
                    """
                    INSERT INTO registered_faces
                        (name, embedding, registered_at, sample_count)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (name) DO NOTHING
                    """,
                    (
                        name,
                        Jsonb(record["embedding"]),
                        record.get("registered_at", ""),
                        int(record.get("sample_count", 1)),
                    ),
                )

                if cursor.rowcount == 1:
                    inserted += 1
                else:
                    skipped += 1

            cursor.execute("""
                SELECT name, jsonb_array_length(embedding)
                FROM registered_faces
                ORDER BY name
            """)
            rows = cursor.fetchall()

    print("Migration completed successfully!")
    print("New records inserted:", inserted)
    print("Existing records skipped:", skipped)
    print("Total people in PostgreSQL:", len(rows))

    for name, embedding_length in rows:
        print(f"- {name}: {embedding_length} embedding values")


if __name__ == "__main__":
    migrate_faces()
