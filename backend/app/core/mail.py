"""Markedline — e-mail. Sent after the answer, so its time does not show who has an account."""

from __future__ import annotations

import asyncio
import re
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import get_settings
from app.core.logger import get_logger

logger = get_logger("crimescope.mail")

_ADDRESS = re.compile(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")
_MAX_WAITING = 500
_running: set[asyncio.Task] = set()


def clean_address(value: str) -> str | None:
    """Lower case, or None when it is not a plain address."""
    address = value.strip().lower()
    return address if len(address) <= 254 and _ADDRESS.fullmatch(address) else None


def enabled() -> bool:
    return bool(get_settings().smtp_host)


def _deliver(to: str, subject: str, text: str) -> None:
    s = get_settings()
    message = EmailMessage()  # refuses line breaks in headers
    message["From"], message["To"], message["Subject"] = s.mail_from, to, subject
    message.set_content(text)
    # Certificates are checked. Without that, anybody on the way could read the codes.
    context = ssl.create_default_context()
    if s.smtp_security == "tls":
        server = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=15, context=context)
    else:
        server = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15)
    with server:
        if s.smtp_security == "starttls":
            server.starttls(context=context)
        if s.smtp_user:
            server.login(s.smtp_user, s.smtp_password)
        server.send_message(message)


async def _send(to: str, subject: str, text: str) -> None:
    for pause in (0, 2, 10):
        await asyncio.sleep(pause)
        try:
            await asyncio.to_thread(_deliver, to, subject, text)
            return
        except (OSError, smtplib.SMTPException) as e:
            logger.warning("E-mail not sent: %s", type(e).__name__)  # no address, no code


def send(to: str, subject: str, text: str) -> None:
    """shortcut: lost when the process stops. The person asks for a new code. Use a queue if mail
    ever carries something that cannot be asked for again."""
    if not enabled():
        return
    if len(_running) >= _MAX_WAITING:
        logger.error("Too many e-mails are waiting. One was dropped")
        return
    name = get_settings().product_name
    task = asyncio.create_task(_send(to, f"{subject} | {name}", f"{text}\n\n{name}\n"))
    _running.add(task)
    task.add_done_callback(_running.discard)
