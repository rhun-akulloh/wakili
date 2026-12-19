"""Sending email without letting a mail server problem crash a request."""

import logging

from django.conf import settings
from django.core.mail import send_mail

log = logging.getLogger(__name__)


def send_email(subject, body, recipients):
    """Send a plain text email. Returns True if it was handed to the mail server.

    Any failure (wrong SMTP login, sender not allowed, server unreachable, timeout) is
    written to the log with its traceback and False is returned. The log names neither the
    recipients nor the body, so no personal data or codes end up in it.
    """
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, list(recipients))
    except Exception:
        log.exception("Could not send email %r to %d recipient(s)", subject, len(recipients))
        return False
    return True
