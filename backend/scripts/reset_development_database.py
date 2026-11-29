from sqlalchemy import inspect, text

from app.database import engine


PROTECTED_TABLES = {
    "platform_admins",
    "alembic_version",
    "spatial_ref_sys",
}

EXPECTED_DATABASE = "voltroute"


def main():

    if engine.url.database != EXPECTED_DATABASE:
        raise RuntimeError(
            "Reset aborted: unexpected database."
        )

    if engine.url.host not in (
        "localhost",
        "127.0.0.1",
    ):
        raise RuntimeError(
            "Reset aborted: database is not local."
        )

    with engine.begin() as connection:

        inspector = inspect(connection)

        all_tables = inspector.get_table_names(
            schema="public"
        )

        tables_to_reset = sorted(
            table
            for table in all_tables
            if table not in PROTECTED_TABLES
        )

        print("\nVOLTROUTE DEVELOPMENT DATABASE RESET")
        print("=" * 50)

        print("\nDatabase:", engine.url.database)

        print("\nTables to clear:")

        for table in tables_to_reset:
            print(f"  - {table}")

        print("\nProtected tables:")

        for table in sorted(PROTECTED_TABLES):
            print(f"  - {table}")

        if not tables_to_reset:
            print("\nNo tables to reset.")
            return

        print(
            "\nWARNING: All records in the listed "
            "tables will be permanently deleted."
        )

        confirmation = input(
            "\nType RESET VOLTROUTE to continue: "
        )

        if confirmation != "RESET VOLTROUTE":
            print("\nReset cancelled.")
            return

        preparer = engine.dialect.identifier_preparer

        qualified_tables = ", ".join(
            f'{preparer.quote_schema("public")}.'
            f'{preparer.quote(table)}'
            for table in tables_to_reset
        )

        statement = (
            f"TRUNCATE TABLE {qualified_tables} "
            "RESTART IDENTITY RESTRICT"
        )

        connection.execute(text(statement))

        print("\nDatabase records cleared successfully.")

        print("\nVerification:")

        for table in tables_to_reset:

            qualified_table = (
                f'{preparer.quote_schema("public")}.'
                f'{preparer.quote(table)}'
            )

            count = connection.scalar(
                text(
                    f"SELECT COUNT(*) "
                    f"FROM {qualified_table}"
                )
            )

            print(f"  {table}: {count} records")

        if "platform_admins" in all_tables:

            count = connection.scalar(
                text(
                    "SELECT COUNT(*) "
                    "FROM public.platform_admins"
                )
            )

            print(
                f"\nPlatform administrators preserved: "
                f"{count}"
            )

    print("\nRESET COMPLETE")


if __name__ == "__main__":
    main()