"""Forgot password (spec 043): the code, and the two emails.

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


def website_message(language: str) -> Message:
    """For an account the website made: no code, and where to sign in instead."""
    if language == "ar":
        return Message(
            subject="تسجيل الدخول إلى VisionGuard",
            body=("هذا الحساب يسجل الدخول عبر vision-guard.org وليست له كلمة مرور "
                  "منفصلة على هذا الجهاز.\n"
                  "إذا لم تطلب ذلك، تجاهل هذه الرسالة."),
            language="ar")
    return Message(
        subject="Signing in to VisionGuard",
        body=("This account signs in through vision-guard.org and has no separate "
              "password on this box.\n"
              "If you did not ask for this, ignore this email."),
        language="en")
