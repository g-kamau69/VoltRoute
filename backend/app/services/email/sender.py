import smtplib
import ssl

from datetime import datetime
from email.message import EmailMessage

from app.services.email.config import get_email_settings


class EmailDeliveryError(Exception):
    """Raised when an email cannot be delivered."""


# ==========================================
# SHARED SMTP EMAIL DELIVERY
# ==========================================

def send_email_message(message: EmailMessage) -> None:

    settings = get_email_settings()

    if not all(
        [
            settings.smtp_host,
            settings.smtp_username,
            settings.smtp_password,
            settings.from_email,
        ]
    ):
        raise EmailDeliveryError(
            "SMTP email delivery is not configured."
        )

    if "From" not in message:
        message["From"] = settings.from_email

    try:

        context = ssl.create_default_context()

        with smtplib.SMTP(
            settings.smtp_host,
            settings.smtp_port,
            timeout=15,
        ) as smtp:

            smtp.ehlo()

            smtp.starttls(context=context)

            smtp.ehlo()

            smtp.login(
                settings.smtp_username,
                settings.smtp_password,
            )

            refused = smtp.send_message(message)

            if refused:
                raise EmailDeliveryError(
                    "One or more email recipients were rejected."
                )

    except (smtplib.SMTPException, OSError) as exc:

        raise EmailDeliveryError(
            "Unable to deliver email."
        ) from exc


# ==========================================
# EXISTING INVITATION EMAIL
# ==========================================

def send_invitation_email(
    *,
    recipient_email: str,
    recipient_name: str,
    organization_name: str,
    tenant_id: int,
    role: str,
    invitation_url: str,
    expires_at: datetime,
) -> None:

    role_labels = {
        "tenant_admin": "Company Administrator",
        "fleet_manager": "Fleet Manager",
        "driver": "Driver",
    }

    role_label = role_labels.get(role, role)

    message = EmailMessage()

    message["Subject"] = (
        f"You're invited to join {organization_name} on VoltRoute"
    )

    message["To"] = recipient_email

    message.set_content(
        f"""Hello {recipient_name},

You've been invited to join {organization_name} on VoltRoute.

Assigned role: {role_label}

To activate your organization work account, open the link below:

{invitation_url}

During activation, you will:

1. Create your organization-managed work username.
2. Receive your assigned VoltRoute work email.
3. Create a secure password.
4. Activate your account.

After activation, you will receive a confirmation email
containing your assigned work email.

You can then sign in using your work email and password.
You do not need to enter an organization ID.

This invitation expires on:
{expires_at.strftime('%Y-%m-%d %H:%M:%S UTC')}

If you were not expecting this invitation,
you can safely ignore this email.

Welcome aboard,

The VoltRoute Team
Electric Fleet Intelligence
"""
    )

    send_email_message(message)
