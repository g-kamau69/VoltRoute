import logging

from datetime import datetime, timezone
from email.message import EmailMessage
from html import escape

from app.services.email.config import get_email_settings

from app.services.email.sender import (
    send_email_message,
)


logger = logging.getLogger(__name__)


ROLE_LABELS = {
    "tenant_admin": "Company Administrator",
    "fleet_manager": "Fleet Manager",
    "driver": "Driver",
}


# ==========================================
# BUILD ACTIVATION EMAIL
# ==========================================

def build_activation_email(
    *,
    recipient_email: str,
    recipient_name: str,
    organization_name: str,
    work_email: str,
    role: str,
) -> EmailMessage:

    settings = get_email_settings()

    signin_url = (
        f"{settings.frontend_url.rstrip('/')}/login"
    )

    role_label = ROLE_LABELS.get(role, role)

    year = datetime.now(timezone.utc).year

    # Escape dynamic values before inserting them
    # into the HTML email template.

    safe_name = escape(recipient_name)
    safe_organization = escape(organization_name)
    safe_work_email = escape(work_email)
    safe_role = escape(role_label)

    safe_signin_url = escape(
        signin_url,
        quote=True,
    )

    message = EmailMessage()

    message["Subject"] = (
        "Welcome to VoltRoute - Your work account is ready"
    )

    message["To"] = recipient_email

    # ==========================================
    # PLAIN TEXT VERSION
    # ==========================================

    message.set_content(
        f"""Hello {recipient_name},

Welcome to VoltRoute.

Your organization work account has been
successfully activated.

ACCOUNT INFORMATION

Organization: {organization_name}
Work email: {work_email}
Account role: {role_label}
Account status: Active

You can now sign in to your workspace using
your assigned work email and the password
you created during account activation.

No organization ID is required.

Sign in here:

{signin_url}

Please keep your password secure.
VoltRoute will never ask you to share
your password through email.

If you did not activate this account,
contact your organization administrator.

Welcome aboard,

The VoltRoute Team
Electric Fleet Intelligence

Copyright {year} VoltRoute.
This is an automated account notification.
"""
    )

    # ==========================================
    # HTML EMAIL VERSION
    # ==========================================

    html_content = f"""
<!DOCTYPE html>
<html lang="en">

<head>

    <meta charset="UTF-8">

    <meta
        name="viewport"
        content="width=device-width, initial-scale=1.0"
    >

    <title>Welcome to VoltRoute</title>

</head>

<body style="
    margin:0;
    padding:0;
    background-color:#DFF3E8;
    font-family:Arial,Helvetica,sans-serif;
    color:#102F2B;
    -webkit-text-size-adjust:100%;
">

<table
    role="presentation"
    width="100%"
    cellspacing="0"
    cellpadding="0"
    border="0"
    style="background-color:#DFF3E8;"
>

<tr>

<td align="center" style="padding:32px 12px;">

<table
    role="presentation"
    width="100%"
    cellspacing="0"
    cellpadding="0"
    border="0"
    style="
        max-width:600px;
        background-color:#EAF8EF;
        border:1px solid #B3D5C5;
        border-radius:18px;
        overflow:hidden;
    "
>

<!-- BRAND HEADER -->

<tr>

<td style="
    background-color:#112B31;
    padding:28px 30px;
">

    <table
        role="presentation"
        cellpadding="0"
        cellspacing="0"
        border="0"
    >

        <tr>

            <td style="
                width:44px;
                height:44px;
                border-radius:10px;
                background-color:#1C4142;
                border:1px solid #397C6D;
                color:#6EE7AD;
                text-align:center;
                font-size:29px;
                font-weight:bold;
            ">
                V
            </td>

            <td style="
                padding-left:12px;
                font-size:26px;
                font-weight:bold;
                letter-spacing:-1px;
                color:#EFF7F4;
            ">
                Volt<span style="color:#6EE7AD;">Route</span>
            </td>

        </tr>

    </table>

    <p style="
        margin:18px 0 0;
        color:#A9C1BE;
        font-size:10px;
        font-weight:bold;
        letter-spacing:1.5px;
    ">
        ORGANIZATION ACCOUNT SERVICES
    </p>

</td>

</tr>

<!-- MAIN EMAIL CONTENT -->

<tr>

<td style="padding:32px 30px;">

    <table
        role="presentation"
        cellpadding="0"
        cellspacing="0"
        border="0"
    >

        <tr>

            <td style="
                width:58px;
                height:58px;
                border-radius:50%;
                background-color:#C5EAD7;
                color:#096C53;
                text-align:center;
                font-size:30px;
                font-weight:bold;
            ">
                &#10003;
            </td>

        </tr>

    </table>

    <p style="
        margin:22px 0 10px;
        color:#096C53;
        font-size:11px;
        font-weight:bold;
        letter-spacing:1px;
    ">
        ACCOUNT SUCCESSFULLY ACTIVATED
    </p>

    <h1 style="
        margin:0 0 18px;
        color:#102F2B;
        font-size:34px;
        font-weight:bold;
        letter-spacing:-1.5px;
        line-height:1.15;
    ">
        Welcome aboard.
    </h1>

    <p style="
        margin:0 0 16px;
        color:#365B51;
        font-size:15px;
        line-height:1.7;
    ">
        Hello {safe_name},
    </p>

    <p style="
        margin:0 0 24px;
        color:#365B51;
        font-size:15px;
        line-height:1.7;
    ">
        Your VoltRoute work account has been
        successfully activated. You can now
        securely access your organization's
        electric fleet management workspace.
    </p>

    <!-- ACCOUNT INFORMATION -->

    <table
        role="presentation"
        width="100%"
        cellspacing="0"
        cellpadding="0"
        border="0"
        style="
            background-color:#D5EEE2;
            border:1px solid #B3D5C5;
            border-radius:12px;
        "
    >

        <tr>

            <td style="
                padding:20px;
                border-bottom:1px solid #B3D5C5;
            ">

                <p style="
                    margin:0 0 8px;
                    color:#496B61;
                    font-size:10px;
                    font-weight:bold;
                    letter-spacing:1px;
                ">
                    ORGANIZATION
                </p>

                <strong style="
                    color:#102F2B;
                    font-size:17px;
                ">
                    {safe_organization}
                </strong>

            </td>

        </tr>

        <tr>

            <td style="
                padding:20px;
                border-bottom:1px solid #B3D5C5;
            ">

                <p style="
                    margin:0 0 8px;
                    color:#496B61;
                    font-size:10px;
                    font-weight:bold;
                    letter-spacing:1px;
                ">
                    YOUR ASSIGNED WORK EMAIL
                </p>

                <strong style="
                    color:#096C53;
                    font-size:16px;
                    overflow-wrap:anywhere;
                    word-break:break-word;
                ">
                    {safe_work_email}
                </strong>

            </td>

        </tr>

        <tr>

            <td style="padding:20px;">

                <p style="
                    margin:0 0 8px;
                    color:#496B61;
                    font-size:10px;
                    font-weight:bold;
                    letter-spacing:1px;
                ">
                    ACCOUNT ROLE
                </p>

                <strong style="
                    color:#102F2B;
                    font-size:15px;
                ">
                    {safe_role}
                </strong>

                <p style="
                    margin:16px 0 0;
                    color:#096C53;
                    font-size:13px;
                    font-weight:bold;
                ">
                    &#10003; Account status: Active
                </p>

            </td>

        </tr>

    </table>

    <!-- SIGN IN INSTRUCTIONS -->

    <p style="
        margin:24px 0;
        font-size:14px;
        line-height:1.8;
        color:#365B51;
    ">

        Sign in using the work email above and
        the password you created during account
        activation.

        <strong style="color:#102F2B;">
            No organization ID is required.
        </strong>

    </p>

    <!-- SIGN IN BUTTON -->

    <table
        role="presentation"
        width="100%"
        cellpadding="0"
        cellspacing="0"
        border="0"
    >

        <tr>

            <td
                align="center"
                style="
                    background-color:#096C53;
                    border-radius:10px;
                "
            >

                <a
                    href="{safe_signin_url}"
                    style="
                        display:block;
                        padding:17px 22px;
                        color:#FFFFFF;
                        font-size:15px;
                        font-weight:bold;
                        text-decoration:none;
                    "
                >
                    Sign in to your workspace &rarr;
                </a>

            </td>

        </tr>

    </table>

    <!-- SECURITY NOTICE -->

    <table
        role="presentation"
        width="100%"
        cellspacing="0"
        cellpadding="0"
        border="0"
        style="
            margin-top:26px;
            background-color:#D5EEE2;
            border-radius:10px;
        "
    >

        <tr>

            <td style="padding:18px;">

                <strong style="
                    color:#096C53;
                    font-size:13px;
                ">
                    Your security matters.
                </strong>

                <p style="
                    margin:8px 0 0;
                    color:#496B61;
                    font-size:12px;
                    line-height:1.7;
                ">
                    Keep your password secure.
                    VoltRoute will never ask you
                    to share your password by email.

                    If you did not activate this account,
                    contact your organization administrator.
                </p>

            </td>

        </tr>

    </table>

    <p style="
        margin:26px 0 8px;
        color:#365B51;
        font-size:14px;
        line-height:1.7;
    ">
        Welcome to the future of electric fleet operations.
    </p>

    <p style="
        margin:0;
        color:#102F2B;
        font-size:14px;
        font-weight:bold;
    ">
        The VoltRoute Team
    </p>

</td>

</tr>

<!-- FOOTER -->

<tr>

<td style="
    padding:24px 30px;
    background-color:#D5EEE2;
    border-top:1px solid #B3D5C5;
    text-align:center;
">

    <p style="
        margin:0 0 8px;
        color:#496B61;
        font-size:11px;
    ">
        &copy; {year} VoltRoute.
        Electric Fleet Intelligence.
    </p>

    <p style="
        margin:0;
        color:#496B61;
        font-size:10px;
    ">
        This is an automated account notification.
    </p>

</td>

</tr>

</table>

</td>

</tr>

</table>

</body>

</html>
"""

    message.add_alternative(
        html_content,
        subtype="html",
    )

    return message


# ==========================================
# DELIVER ACTIVATION CONFIRMATION
# ==========================================

def send_account_activation_email(
    *,
    recipient_email: str,
    recipient_name: str,
    organization_name: str,
    work_email: str,
    role: str,
) -> None:

    message = build_activation_email(
        recipient_email=recipient_email,
        recipient_name=recipient_name,
        organization_name=organization_name,
        work_email=work_email,
        role=role,
    )

    send_email_message(message)


# ==========================================
# SAFE POST-ACTIVATION NOTIFICATION
# ==========================================

def notify_account_activation(
    *,
    user_id: int,
    recipient_email: str,
    recipient_name: str,
    organization_name: str,
    work_email: str,
    role: str,
) -> None:

    try:

        send_account_activation_email(
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            organization_name=organization_name,
            work_email=work_email,
            role=role,
        )

        logger.info(
            "Activation confirmation submitted to SMTP for user_id=%s",
            user_id,
        )

    except Exception:

        # Email delivery must never invalidate
        # an already activated account.

        logger.error(
            "Activation confirmation failed for user_id=%s",
            user_id,
        )
