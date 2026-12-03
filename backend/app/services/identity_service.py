import os
import re
import unicodedata

from fastapi import HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.tenant import Tenant
from app.models.user import User


# ==========================================
# IDENTITY CONFIGURATION
# ==========================================

WORK_EMAIL_DOMAIN = os.getenv(
    "WORK_EMAIL_DOMAIN",
    "voltroute.com",
).strip().lower()

MAX_SLUG_LENGTH = 63
MIN_USERNAME_LENGTH = 3
MAX_USERNAME_LENGTH = 64

NAMESPACE_PATTERN = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$"
)

USERNAME_PATTERN = re.compile(
    r"^[a-z0-9]+(?:[._-][a-z0-9]+)*$"
)

RESERVED_NAMESPACES = {
    "www",
    "api",
    "admin",
    "platform",
    "auth",
    "mail",
    "smtp",
    "support",
    "system",
    "security",
    "localhost",
    "dashboard",
    "accounts",
    "login",
    "register",
    "voltroute",
}

RESERVED_USERNAMES = {
    "root",
    "system",
    "superadmin",
    "platformadmin",
    "postmaster",
    "mailer-daemon",
    "security",
    "abuse",
    "noreply",
    "no-reply",
}


# ==========================================
# TEXT NORMALIZATION
# ==========================================

def normalize_ascii(value: str) -> str:

    return (
        unicodedata.normalize(
            "NFKD",
            value,
        )
        .encode("ascii", "ignore")
        .decode("ascii")
        .strip()
        .lower()
    )


# ==========================================
# ORGANIZATION NAMESPACE
# ==========================================

def generate_namespace(
    organization_name: str,
) -> str:

    normalized = normalize_ascii(
        organization_name
    )

    slug = re.sub(
        r"[^a-z0-9]",
        "",
        normalized,
    )

    slug = slug[:MAX_SLUG_LENGTH]

    if not slug:
        slug = "organization"

    if slug in RESERVED_NAMESPACES:
        slug = f"{slug}-company"

    return slug[:MAX_SLUG_LENGTH]


def validate_namespace(slug: str) -> str:

    slug = slug.strip().lower()

    if (
        not slug
        or len(slug) > MAX_SLUG_LENGTH
        or not NAMESPACE_PATTERN.fullmatch(slug)
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid organization namespace.",
        )

    if slug in RESERVED_NAMESPACES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="This organization namespace is reserved.",
        )

    return slug


def is_namespace_available(
    db: Session,
    slug: str,
    exclude_tenant_id: int | None = None,
) -> bool:

    statement = select(Tenant.id).where(
        Tenant.slug == slug
    )

    if exclude_tenant_id is not None:
        statement = statement.where(
            Tenant.id != exclude_tenant_id
        )

    return db.scalar(statement) is None


def reserve_unique_namespace(
    db: Session,
    organization_name: str,
) -> str:

    # PostgreSQL transaction-level advisory lock.
    # Namespace allocation requests are serialized.
    # The lock is released on commit or rollback.

    db.execute(
        text(
            "SELECT pg_advisory_xact_lock(:key)"
        ),
        {"key": 81732001},
    )

    base_slug = generate_namespace(
        organization_name
    )

    candidate = base_slug
    counter = 2

    while not is_namespace_available(
        db,
        candidate,
    ):

        suffix = f"-{counter}"

        candidate = (
            base_slug[
                :MAX_SLUG_LENGTH - len(suffix)
            ].rstrip("-")
            + suffix
        )

        counter += 1

    return validate_namespace(candidate)


# ==========================================
# WORK USERNAME
# ==========================================

def validate_username(username: str) -> str:

    username = username.strip().lower()

    if (
        len(username) < MIN_USERNAME_LENGTH
        or len(username) > MAX_USERNAME_LENGTH
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Username must contain "
                "between 3 and 64 characters."
            ),
        )

    if not USERNAME_PATTERN.fullmatch(
        username
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Username may contain lowercase "
                "letters, numbers, dots, "
                "underscores and hyphens. "
                "Separators cannot be consecutive "
                "or appear at the beginning or end."
            ),
        )

    if username in RESERVED_USERNAMES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="This username is reserved.",
        )

    return username


def suggest_username(full_name: str) -> str:

    normalized = normalize_ascii(
        full_name
    )

    username = re.sub(
        r"[^a-z0-9]",
        "",
        normalized,
    )

    if len(username) < MIN_USERNAME_LENGTH:
        username = f"user{username}"

    if username in RESERVED_USERNAMES:
        username = f"{username}user"

    return username[:MAX_USERNAME_LENGTH]


# ==========================================
# WORK EMAIL GENERATION
# ==========================================

def build_work_email(
    username: str,
    organization_slug: str,
) -> str:

    normalized_username = validate_username(
        username
    )

    normalized_slug = validate_namespace(
        organization_slug
    )

    work_email = (
        f"{normalized_username}"
        f"@{normalized_slug}"
        f".{WORK_EMAIL_DOMAIN}"
    )

    if len(work_email) > 254:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Generated work email is too long.",
        )

    return work_email


def is_work_email_available(
    db: Session,
    work_email: str,
    exclude_user_id: int | None = None,
) -> bool:

    statement = select(User.id).where(
        User.work_email == work_email
    )

    if exclude_user_id is not None:
        statement = statement.where(
            User.id != exclude_user_id
        )

    return db.scalar(statement) is None


# ==========================================
# SUGGEST AVAILABLE WORK USERNAME
# ==========================================

def suggest_available_username(
    db: Session,
    full_name: str,
    organization_slug: str,
) -> str:

    base_username = suggest_username(
        full_name
    )

    candidate = base_username
    counter = 2

    while True:

        work_email = build_work_email(
            candidate,
            organization_slug,
        )

        if is_work_email_available(
            db,
            work_email,
        ):
            return candidate

        suffix = str(counter)

        candidate = (
            base_username[
                :MAX_USERNAME_LENGTH - len(suffix)
            ]
            + suffix
        )

        counter += 1


# ==========================================
# PREPARE WORK IDENTITY
# ==========================================

def prepare_work_identity(
    db: Session,
    tenant_id: int,
    username: str,
    exclude_user_id: int | None = None,
) -> str:

    tenant = db.get(
        Tenant,
        tenant_id,
    )

    if tenant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found.",
        )

    if tenant.status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization is not active.",
        )

    if not tenant.slug:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Organization namespace "
                "has not been configured."
            ),
        )

    work_email = build_work_email(
        username,
        tenant.slug,
    )

    if not is_work_email_available(
        db,
        work_email,
        exclude_user_id,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This work username is already "
                "in use. Choose another username."
            ),
        )

    return work_email
