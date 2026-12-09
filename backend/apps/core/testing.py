"""Shared helpers for tests."""

import re

from django.core import mail
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.lawyers.models import LawyerProfile, LegalField

PASSWORD = "Str0ng-pass-123!"


def make_client_user(email="client@example.com", **extra):
    return User.objects.create_user(
        email=email, password=PASSWORD, first_name="Wanjiru", last_name="Kamau", role=User.Role.CLIENT,
        email_verified=True, **extra
    )


_lsk_serial = 1000


def next_lsk_number():
    global _lsk_serial
    _lsk_serial += 1
    return f"P.105/{_lsk_serial}/10"


def make_lawyer(email="lawyer@example.com", verified=True, county="Nairobi", town="Westlands", specialities=()):
    user = User.objects.create_user(
        email=email, password=PASSWORD, first_name="Otieno", last_name="Odhiambo", role=User.Role.LAWYER,
        email_verified=True,
    )
    profile = LawyerProfile.objects.create(
        user=user,
        county=county,
        town=town,
        admission_year=2010,
        lsk_number=next_lsk_number(),
        verification_status=(LawyerProfile.Verification.VERIFIED if verified else LawyerProfile.Verification.PENDING),
    )
    for slug in specialities:
        profile.specialities.add(LegalField.objects.get(slug=slug))
    return profile


def auth_client(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def last_otp_code():
    """Pull the OTP out of the most recent email sent (locmem backend in tests)."""
    match = re.search(r"code is (\d+)", mail.outbox[-1].body)
    assert match, mail.outbox[-1].body
    return match.group(1)
