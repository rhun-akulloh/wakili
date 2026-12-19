from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.core.email import send_email

from .models import OTPChallenge


class EmailNotSent(Exception):
    """The verification code could not be emailed. The cause is in the server log."""


def _send_code(user, code, purpose):
    minutes = settings.OTP_TTL_SECONDS // 60
    action = "finish creating your account" if purpose == OTPChallenge.Purpose.REGISTER else "sign in"
    sent = send_email(
        "Your Wakili verification code",
        (
            f"Hello {user.first_name},\n\n"
            f"Your verification code is {code}. Use it to {action}.\n"
            f"It expires in {minutes} minutes. If you did not request it, ignore this email.\n"
        ),
        [user.email],
    )
    if not sent:
        raise EmailNotSent()


def issue_challenge(user, purpose) -> OTPChallenge:
    """Invalidate older open challenges and email a fresh code.

    Raises EmailNotSent if the email fails, and then changes nothing.
    """
    with transaction.atomic():
        OTPChallenge.objects.filter(user=user, consumed_at__isnull=True).update(consumed_at=timezone.now())
        code = OTPChallenge.generate_code()
        challenge = OTPChallenge(user=user, purpose=purpose)
        challenge.set_code(code)
        challenge.save()
        _send_code(user, code, purpose)
    return challenge


def resend_challenge(challenge: OTPChallenge) -> OTPChallenge:
    """Email a new code for the same challenge. Raises EmailNotSent and changes nothing if it fails."""
    with transaction.atomic():
        code = OTPChallenge.generate_code()
        challenge.set_code(code)
        challenge.resend_count += 1
        challenge.save(update_fields=["code_hash", "sent_at", "expires_at", "attempts", "resend_count"])
        _send_code(challenge.user, code, challenge.purpose)
    return challenge
