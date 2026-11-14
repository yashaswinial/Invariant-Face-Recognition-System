
import os
import smtplib
from dotenv import load_dotenv

load_dotenv()

email = os.getenv("SMTP_EMAIL")
password = os.getenv("SMTP_APP_PASSWORD")

if not email or not password:
    raise ValueError("SMTP credentials are missing from .env")

try:
    with smtplib.SMTP("smtp.gmail.com", 587) as server:
        server.starttls()
        server.login(email, password)

    print("Gmail SMTP connection successful!")

except Exception as error:
    print("Gmail SMTP connection failed:", error)
