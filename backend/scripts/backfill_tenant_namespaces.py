from sqlalchemy import select, text

from app.database import SessionLocal
from app.models.tenant import Tenant
from app.services.identity_service import (
    reserve_unique_namespace,
)


def main():

    with SessionLocal() as db:

        try:

            db.execute(
                text(
                    "SELECT pg_advisory_xact_lock(:key)"
                ),
                {"key": 81732001},
            )

            tenants = db.scalars(
                select(Tenant)
                .where(Tenant.slug.is_(None))
                .order_by(Tenant.id.asc())
                .with_for_update()
            ).all()

            if not tenants:
                print(
                    "All organizations already "
                    "have namespaces."
                )
                return

            updated = []

            for tenant in tenants:

                tenant.slug = reserve_unique_namespace(
                    db,
                    tenant.name,
                )

                db.flush()

                updated.append(
                    (
                        tenant.id,
                        tenant.name,
                        tenant.slug,
                    )
                )

            db.commit()

            for tenant_id, name, slug in updated:

                print(
                    f"Tenant #{tenant_id}: "
                    f"{name} -> {slug}"
                )

            print(
                f"\nSuccessfully configured "
                f"{len(updated)} organization namespace(s)."
            )

        except Exception:

            db.rollback()
            raise


if __name__ == "__main__":
    main()