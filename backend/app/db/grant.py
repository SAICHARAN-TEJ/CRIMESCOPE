"""
Gives the running app its own database account, which can read and write rows but not
change tables. In the activity log it can only add and read.

Runs after the migrations, as the owner: DATABASE_URL is the owner here, APP_DATABASE_URL
is what the app will use. Safe to run again, and how a new password takes effect.
"""

from __future__ import annotations

import asyncio
import os

from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import create_async_engine


async def grant(owner_url: str, app_url: str) -> None:
    app = make_url(app_url)
    engine = create_async_engine(owner_url)
    async with engine.begin() as db:
        async def run(template: str, *values: str) -> None:
            # format() quotes names (%I) and values (%L) inside the database.
            places = ", ".join(f":v{i}" for i in range(len(values)))
            sql = await db.scalar(
                text(f"SELECT format(:t, VARIADIC ARRAY[{places}]::text[])"),
                {"t": template, **{f"v{i}": v for i, v in enumerate(values)}},
            )
            await db.exec_driver_sql(sql)

        if not await db.scalar(text("SELECT 1 FROM pg_roles WHERE rolname = :n"), {"n": app.username}):
            await run("CREATE ROLE %I", app.username)
        await run(
            "ALTER ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD %L",
            app.username, app.password,
        )
        await db.exec_driver_sql("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        await run("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM %I", app.username)
        await run("GRANT USAGE ON SCHEMA public TO %I", app.username)
        await run("GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO %I", app.username)
        tables = await db.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))
        for table in tables.all():
            rights = {"activity": "SELECT, INSERT", "alembic_version": "SELECT"}.get(
                table, "SELECT, INSERT, UPDATE, DELETE"
            )
            await run(f"GRANT {rights} ON %I TO %I", table, app.username)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(grant(os.environ["DATABASE_URL"], os.environ["APP_DATABASE_URL"]))
    print("[migrate] The app's database account is ready")
