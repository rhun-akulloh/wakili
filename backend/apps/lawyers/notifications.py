from apps.core.email import send_email

from .models import LawyerProfile


def notify_verification_result(profile):
    """Email the lawyer once their profile is verified or rejected."""
    user = profile.user
    if profile.verification_status == LawyerProfile.Verification.VERIFIED:
        subject = "Your Wakili profile is verified"
        body = "Good news: your advocate profile has been verified and now appears in search."
    else:
        subject = "Your Wakili verification needs attention"
        body = "We could not verify your advocate profile."
        if profile.verification_note:
            body += f"\n\nReason: {profile.verification_note}"
        body += "\n\nPlease update your details in the app and we will check again."
    send_email(subject, f"Hello {user.first_name},\n\n{body}\n", [user.email])
