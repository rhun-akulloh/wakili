"""LSK admission number checks.

Advocates are identified by their admission number, as printed on the certificate of
admission and shown on the LSK search (online.lsk.or.ke), e.g. P.105/1234/15:
"P.105", the serial, then the 2-digit year of admission. Recent serials have 5 digits
(e.g. P.105/18000/20).

Practising certificate numbers (LSK/2024/...) are not accepted: they change every year
and the LSK search cannot look them up.

This only checks the shape of the number. lsk_check.py checks it against the register.
"""

import re

from django.core.exceptions import ValidationError

ADMISSION_RE = re.compile(r"^P\.?105/(\d{1,6})/(\d{2}|\d{4})$")

FORMAT_HELP = (
    "Enter your advocate admission number in the form P.105/1234/15, as shown on your "
    "certificate of admission and next to your name on the LSK portal."
)


def normalize_lsk_number(value):
    """Uppercase, strip spaces, use the 'P.105/' prefix and a 2-digit year."""
    if not value:
        return ""
    value = re.sub(r"\s+", "", str(value)).upper()
    match = ADMISSION_RE.match(value)
    if match:
        serial, year = match.groups()
        return f"P.105/{int(serial)}/{year[-2:]}"
    return value


def validate_lsk_number(value):
    value = normalize_lsk_number(value)
    if not value:
        return
    if value.startswith("LSK/"):
        raise ValidationError(
            "That looks like a practising certificate number. Enter your admission number instead, "
            "in the form P.105/1234/15.",
            code="practising_certificate_number",
        )
    if not ADMISSION_RE.match(value):
        raise ValidationError(FORMAT_HELP, code="invalid_lsk_number")
