"""Forgot password (spec 043): the code, and its email.

The code is six digits from `secrets`, shown once in the email and kept only as
a hash (`UserStore.recovery_set_code`). The subject never carries it.
"""

from __future__ import annotations

import secrets

from vg.alerts.catalogue import Message
from vg.auth.store import RECOVERY_MINUTES


def new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def code_message(code: str, language: str) -> Message:
    if language == "ar":
        return Message(
            subject="رمز استعادة كلمة المرور - VisionGuard",
            body=(f"رمز استعادة كلمة المرور: {code}\n\n"
                  f"الرمز صالح لمدة {RECOVERY_MINUTES} دقائق ويعمل مرة واحدة.\n"
                  "إذا لم تطلب ذلك، تجاهل هذه الرسالة."),
            language="ar")
    return Message(
        subject="Your VisionGuard password reset code",
        body=(f"Your password reset code is {code}\n\n"
              f"It works once and expires in {RECOVERY_MINUTES} minutes.\n"
              "If you did not ask for this, ignore this email."),
        language="en")
