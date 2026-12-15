import hashlib
import hmac
import json
import logging
import smtplib
from email.message import EmailMessage
from typing import Optional

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def send_completion_webhook(
    webhook_url: Optional[str],
    project_id: str,
    status: str,
    title: str,
    share_url: str,
    clip_count: int,
) -> None:
    if not webhook_url:
        return
    settings = get_settings()
    payload = {
        "event": "project.completed" if status == "completed" else "project.failed",
        "project_id": project_id,
        "status": status,
        "title": title,
        "share_url": share_url,
        "clip_count": clip_count,
    }
    body = json.dumps(payload).encode("utf-8")
    sig = hmac.new(settings.webhook_signing_secret.encode("utf-8"), body, hashlib.sha256).hexdigest()

    try:
        httpx.post(
            webhook_url,
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-ClipForge-Signature": f"sha256={sig}",
            },
            timeout=10.0,
        )
    except Exception as exc:
        logger.warning("Webhook delivery failed for project %s: %s", project_id, exc)


def send_completion_email(
    recipient_email: str,
    enabled: bool,
    project_title: str,
    project_url: str,
    clip_count: int,
    status: str,
) -> None:
    settings = get_settings()
    if not enabled or not settings.smtp_host or not recipient_email:
        return

    msg = EmailMessage()
    msg["Subject"] = (
        f"Your ClipForge clips are ready: {project_title}"
        if status == "completed"
        else f"ClipForge processing update: {project_title}"
    )
    msg["From"] = settings.email_from
    msg["To"] = recipient_email

    if status == "completed":
        msg.set_content(
            f"Hi,\n\nClipForge finished processing '{project_title}' and generated {clip_count} viral-ready clips.\n\n"
            f"Review and export your clips here:\n{project_url}\n\n— ClipForge"
        )
    else:
        msg.set_content(
            f"Hi,\n\nProcessing for '{project_title}' encountered an error. Visit your project page for details:\n{project_url}\n\n— ClipForge"
        )

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
            if settings.smtp_user and settings.smtp_password:
                server.starttls()
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
    except Exception as exc:
        logger.warning("Email notification failed for %s: %s", recipient_email, exc)
