
import os
import smtplib
import ssl

from email.message import EmailMessage
from dotenv import load_dotenv

load_dotenv()


def send_password_reset_otp(receiver_email: str, otp: str):

    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "465"))

    sender_email = os.getenv("SMTP_EMAIL")
    app_password = os.getenv("SMTP_APP_PASSWORD")

    if not sender_email or not app_password:
        raise RuntimeError("Gmail SMTP configuration is missing.")

    message = EmailMessage()

    message["Subject"] = "Password Reset OTP - Invariant Face Recognition"
    message["From"] = sender_email
    message["To"] = receiver_email

    message.set_content(
        f"""
Hello,

We received a request to reset your Invariant Face Recognition account password.

Your OTP is: {otp}

This OTP is valid for 5 minutes.

Do not share this OTP with anyone.

If you did not request a password reset, please ignore this email.

Regards,
Invariant Face Recognition System
"""
    )

    context = ssl.create_default_context()

    try:
        print("Connecting to Gmail SMTP using SSL...")

        with smtplib.SMTP_SSL(
            smtp_host,
            smtp_port,
            timeout=30,
            context=context
        ) as server:

            server.set_debuglevel(1)

            print("SMTP SSL connection established.")

            print("Logging into Gmail...")

            server.login(sender_email, app_password)

            print("SMTP login successful.")

            server.send_message(message)

            print("Password reset OTP email sent successfully.")

        return True

    except Exception as error:

        print("PASSWORD RESET EMAIL ERROR:", repr(error))

        raise
