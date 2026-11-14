import os
import smtplib
from email.mime.text import MIMEText

from dotenv import load_dotenv

load_dotenv()

server_name = os.getenv("SMTP_SERVER", "")
port = int(os.getenv("SMTP_PORT", "587"))
username = os.getenv("SMTP_USERNAME", "")
password = os.getenv("SMTP_PASSWORD", "")
recipient = os.getenv("ALERT_EMAIL", "")

try:
    message = MIMEText("TOPRAK Platform SMTP test mesajı başarıyla gönderildi.")
    message["Subject"] = "SMTP Test"
    message["From"] = username
    message["To"] = recipient

    with smtplib.SMTP(server_name, port) as server:
        server.starttls()
        server.login(username, password)
        server.sendmail(username, recipient, message.as_string())

    print("✓ E-posta başarıyla gönderildi!")

except Exception as e:
    print(f"✗ SMTP hatası: {type(e).__name__}: {e}")
