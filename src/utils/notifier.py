import os
import smtplib
import json
from urllib import request, error
from email.mime.text import MIMEText


def _send_via_smtp(to_email: str, subject: str, body_markdown: str) -> tuple[bool, str]:
    host = os.getenv("SMTP_HOST")
    port = int(os.getenv("SMTP_PORT", "587"))
    user = os.getenv("SMTP_USER")
    password = os.getenv("SMTP_PASSWORD")
    from_email = os.getenv("SMTP_FROM", user or "")

    if not host or not user or not password or not from_email:
        return (
            False,
            "Faltan variables SMTP: SMTP_HOST, SMTP_USER, SMTP_PASSWORD, SMTP_FROM.",
        )

    msg = MIMEText(body_markdown, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = from_email
    msg["To"] = to_email

    try:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.starttls()
            server.login(user, password)
            server.send_message(msg)
        return (True, "Reporte enviado correctamente.")
    except Exception as exc:
        return (False, f"Error enviando correo: {type(exc).__name__}: {exc}")


def _send_via_webhook(to_email: str, subject: str, body_markdown: str) -> tuple[bool, str]:
    webhook_url = os.getenv("N8N_WEBHOOK_URL")
    if not webhook_url:
        return (
            False,
            "Falta variable N8N_WEBHOOK_URL para modo webhook.",
        )

    payload = {
        "to_email": to_email,
        "subject": subject,
        "body_markdown": body_markdown,
    }
    data = json.dumps(payload).encode("utf-8")
    req = request.Request(
        webhook_url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with request.urlopen(req, timeout=20) as resp:
            status = getattr(resp, "status", 200)
            body = resp.read().decode("utf-8", errors="ignore")
        if 200 <= status < 300:
            return (True, "Reporte enviado correctamente vía webhook n8n.")
        return (False, f"Webhook respondió con status {status}: {body[:300]}")
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")
        return (False, f"Error HTTP webhook {exc.code}: {detail[:300]}")
    except Exception as exc:
        return (False, f"Error webhook n8n: {type(exc).__name__}: {exc}")


def send_report_email(to_email: str, subject: str, body_markdown: str) -> tuple[bool, str]:
    mode = os.getenv("EMAIL_MODE", "smtp").strip().lower()
    if mode == "webhook":
        return _send_via_webhook(to_email, subject, body_markdown)
    return _send_via_smtp(to_email, subject, body_markdown)
