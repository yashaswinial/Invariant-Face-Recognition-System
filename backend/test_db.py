
import os

import psycopg
from dotenv import load_dotenv

load_dotenv()

try:
    with psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        connect_timeout=5,
    ) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT current_database(), version()"
            )
            database_name, version = cursor.fetchone()

            print("Database connection successful!")
            print("Database:", database_name)
            print("Version:", version.split(",")[0])

except Exception as error:
    print("Database connection failed:", error)
