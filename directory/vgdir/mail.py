"""Outgoing mail. No third-party service: files in development, plain SMTP in production.

`SmtpMailer` reads VGDIR_SMTP_HOST / PORT / USER / PASSWORD / FROM and uses STARTTLS.
"""

from __future__ import annotations

import logging
import os
import re
import smtplib
import threading
from email.message import EmailMessage
from typing import Protocol

log = logging.getLogger(__name__)


class Mailer(Protocol):
    def send(self, to: str, subject: str, body: str) -> None: ...


class FileMailer:
    """One .txt per message in a folder. For development and tests."""

    def __init__(self, directory: str) -> None:
        self.directory = directory
        os.makedirs(directory, exist_ok=True)
        self._n = 0
        self._lock = threading.Lock()

    def send(self, to: str, subject: str, body: str) -> None:
        safe = re.sub(r"[^A-Za-z0-9@._-]", "_", to)
        with self._lock:
            while True:
                self._n += 1
                path = os.path.join(self.directory, f"{self._n:05d}-{safe}.txt")
                if not os.path.exists(path):
                    break
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(f"To: {to}\nSubject: {subject}\n\n{body}\n")


class SmtpMailer:
    def __init__(self, host: str, port: int, user: str | None, password: str | None,
                 sender: str) -> None:
        self.host, self.port, self.user, self.password, self.sender = host, port, user, password, sender

    @classmethod
    def from_env(cls) -> "SmtpMailer | None":
        host = os.environ.get("VGDIR_SMTP_HOST")
        if not host:
            return None
        user = os.environ.get("VGDIR_SMTP_USER")
        return cls(host, int(os.environ.get("VGDIR_SMTP_PORT", "587")), user,
                   os.environ.get("VGDIR_SMTP_PASSWORD"),
                   os.environ.get("VGDIR_SMTP_FROM") or user or "visionguard@localhost")

    def send(self, to: str, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.sender, to, subject
        msg.set_content(body)
        with smtplib.SMTP(self.host, self.port, timeout=20) as smtp:
            smtp.starttls()
            if self.user:
                smtp.login(self.user, self.password or "")
            smtp.send_message(msg)


class LogMailer:
    """Used when no mail is configured. Says so, loudly; never pretends to deliver."""

    def send(self, to: str, subject: str, body: str) -> None:
        log.warning("NO MAIL CONFIGURED - not delivered to %s: %s", to, subject)


def choose(mail_to_file: str | None) -> Mailer:
    if mail_to_file:
        return FileMailer(mail_to_file)
    return SmtpMailer.from_env() or LogMailer()
