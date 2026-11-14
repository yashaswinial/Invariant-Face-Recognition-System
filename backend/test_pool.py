from database import get_connection, close_connection_pool

try:
    for i in range(3):
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                print(f"Test {i + 1}:", cursor.fetchone())

    print("Connection pool test successful.")

finally:
    close_connection_pool()
    print("Connection pool closed.")