"""Background check of a lawyer's details against the LSK register.

Flow: the lawyer presses "Request verification", the profile is queued, and a worker
thread checks queued profiles one at a time. The admin can also queue profiles, and
`python manage.py check_lsk` runs the queue from a scheduler instead of the web process.

What happens with each result:
- match (admission number found, name agrees, status Active): verified automatically
  when LSK_AUTO_APPROVE is on, otherwise left for an admin with the evidence.
- barred (number and name agree, status Struck Off or Suspended): rejected automatically
  when LSK_AUTO_APPROVE is on.
- anything else (not found, other name, Inactive, Deceased, Unknown, several matches,
  a practising certificate number the search cannot look up, or any technical failure):
  the lawyer stays pending and the reason is stored for an admin. A technical failure
  never rejects anyone.
"""

import logging
import re
import threading
import unicodedata

from django.conf import settings
from django.core.cache import cache
from django.db import close_old_connections, transaction
from django.utils import timezone

from . import lsk_register
from .models import LawyerProfile
from .notifications import notify_verification_result
from .validators import ADMISSION_RE

log = logging.getLogger(__name__)
Check = LawyerProfile.LskCheck

ACTIVE = "active"
BARRED_STATUSES = {"struck off", "suspended"}


def _tokens(name):
    name = unicodedata.normalize("NFKD", name)
    name = "".join(c for c in name if not unicodedata.combining(c))
    return set(re.findall(r"[a-z]+", name.casefold()))


def name_matches(profile, register_name):
    """Every part of the name the lawyer signed up with must appear in the register name.

    The register lists names in its own order (often surname first) and may hold extra
    names, so order and extra names are ignored.
    """
    wanted = _tokens(f"{profile.user.first_name} {profile.user.last_name}")
    return bool(wanted) and wanted <= _tokens(register_name)


def _describe(entry):
    year = f" for {entry.practising_year}" if entry.practising_year else ""
    return f'{entry.name} ({entry.number}), status "{entry.status or "not shown"}"{year}'


def _cached_search(query):
    key = "lsk-search:" + re.sub(r"\W", "_", query.casefold())
    entries = cache.get(key)
    if entries is None:
        entries = lsk_register.search(query)
        cache.set(key, entries, settings.LSK_CHECK_CACHE_SECONDS)
    return entries


def evaluate(profile):
    """Look the profile up and return (result, note). Raises LookupFailed on technical trouble."""
    number = profile.lsk_number
    full_name = profile.user.full_name

    if not ADMISSION_RE.match(number):
        # Profiles saved before only admission numbers were accepted may hold a practising
        # certificate number, which the search cannot look up, so only the name is checked.
        entries = _cached_search(full_name)
        named = [e for e in entries if name_matches(profile, e.name)]
        if not named:
            return Check.NOT_FOUND, f'No advocate named "{full_name}" was found on the LSK register.'
        found = "; ".join(_describe(e) for e in named[:5])
        return Check.NEEDS_REVIEW, (
            f"{number} is a practising certificate number, which the LSK search cannot look up. "
            f"Advocates with this name: {found}. Ask the lawyer for their P.105 admission number, or confirm by hand."
        )

    entries = [e for e in _cached_search(number) if e.number.replace(" ", "").upper() == number]
    if not entries:
        return Check.NOT_FOUND, f"{number} was not found on the LSK register."
    if len(entries) > 1:
        return Check.NEEDS_REVIEW, "The register lists more than one advocate with this number: " + "; ".join(
            _describe(e) for e in entries
        )

    entry = entries[0]
    found = "Register shows " + _describe(entry) + "."
    if not name_matches(profile, entry.name):
        return Check.NAME_MISMATCH, f'{found} That does not match the name on this account, "{full_name}".'
    status = entry.status.strip().casefold()
    if status == ACTIVE:
        return Check.MATCH, found
    if status in BARRED_STATUSES:
        return Check.BARRED, found
    if status == "inactive":
        return Check.INACTIVE, found + " The advocate has no practising certificate for this year."
    return Check.NEEDS_REVIEW, found


def run_check(profile):
    """Check one profile now and apply the result. Returns the result."""
    claimed = LawyerProfile.objects.filter(pk=profile.pk).exclude(lsk_check_result=Check.RUNNING).update(
        lsk_check_result=Check.RUNNING
    )
    if not claimed:
        return None  # someone else is checking it
    profile.refresh_from_db()
    try:
        result, note = evaluate(profile)
    except lsk_register.LookupFailed as exc:
        log.warning("LSK check for profile %s could not run: %s", profile.pk, exc)
        result, note = Check.ERROR, str(exc)
    except Exception:  # never let a scraper bug reject or block anyone
        log.exception("LSK check crashed for profile %s", profile.pk)
        result, note = Check.ERROR, "The LSK check hit an unexpected error. See the server log."

    profile.lsk_check_result = result
    profile.lsk_check_note = note
    profile.lsk_checked_at = timezone.now()
    fields = ["lsk_check_result", "lsk_check_note", "lsk_checked_at"]

    decided = False
    if settings.LSK_AUTO_APPROVE and profile.verification_status == LawyerProfile.Verification.PENDING:
        if result == Check.MATCH:
            profile.verification_status = LawyerProfile.Verification.VERIFIED
            profile.verified_at = profile.lsk_checked_at
            profile.verified_by = None
            profile.verification_note = "Verified automatically against the LSK register. " + note
            decided = True
        elif result == Check.BARRED:
            profile.verification_status = LawyerProfile.Verification.REJECTED
            profile.verified_at = None
            profile.verified_by = None
            profile.verification_note = (
                f"The LSK register shows {profile.lsk_number} as not permitted to practise. "
                "Contact us if this is out of date."
            )
            decided = True
        if decided:
            fields += ["verification_status", "verified_at", "verified_by", "verification_note"]
    profile.save(update_fields=fields + ["updated_at"])
    if decided:
        notify_verification_result(profile)
    return result


# --- Queue -----------------------------------------------------------------

_worker = None
_worker_guard = threading.Lock()
_more_work = threading.Event()


def queue_check(profile):
    """Mark the profile for checking and make sure the worker is running."""
    LawyerProfile.objects.filter(pk=profile.pk).update(
        lsk_check_result=Check.QUEUED, lsk_check_note="", lsk_checked_at=None
    )
    profile.lsk_check_result = Check.QUEUED
    transaction.on_commit(start_worker)


def start_check_for(profile):
    """Queue a check for a lawyer whose details are new or changed, unless already verified.

    Used right after signup (once the email code is accepted) and when a lawyer edits their
    admission number or year, so nobody has to press a button for the first check.
    """
    if profile.is_verified or not profile.lsk_number:
        return False
    fields = ["verification_requested_at", "updated_at"]
    profile.verification_requested_at = timezone.now()
    if profile.verification_status == LawyerProfile.Verification.REJECTED:
        profile.verification_status = LawyerProfile.Verification.PENDING
        fields.append("verification_status")
    profile.save(update_fields=fields)
    queue_check(profile)
    return True


def lookup_number(number):
    """Look one admission number up for the live check on the form. Returns the entry or None."""
    entries = [e for e in _cached_search(number) if e.number.replace(" ", "").upper() == number]
    return entries[0] if len(entries) == 1 else None


def process_queue(limit=None):
    """Check queued profiles one by one, oldest request first. Returns how many were checked."""
    done = 0
    while limit is None or done < limit:
        profile = (
            LawyerProfile.objects.filter(lsk_check_result=Check.QUEUED)
            .select_related("user")
            .order_by("verification_requested_at", "pk")
            .first()
        )
        if profile is None:
            break
        run_check(profile)
        done += 1
    return done


def _worker_main():
    global _worker
    try:
        while True:
            _more_work.clear()
            process_queue()
            with _worker_guard:
                # Something queued while we were finishing? Go round again.
                if not _more_work.is_set():
                    _worker = None
                    return
    finally:
        close_old_connections()


def start_worker():
    """Start the background worker unless it is switched off or already running."""
    global _worker
    if not settings.LSK_AUTO_CHECK:
        return
    with _worker_guard:
        _more_work.set()
        if _worker is not None and _worker.is_alive():
            return
        _worker = threading.Thread(target=_worker_main, name="lsk-check", daemon=True)
        _worker.start()
