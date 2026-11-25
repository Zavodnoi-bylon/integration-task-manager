"""Upgrade/restore rehearsal against an explicitly disposable synthetic database."""
from __future__ import annotations

import argparse
import importlib.util
import os
from pathlib import Path
import shutil
import tempfile

import psycopg


ROOT = Path(__file__).resolve().parents[3]


def load_migrator(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("prepare", "upgrade"))
    mode = parser.parse_args().mode
    dsn = os.environ["TEST_DATABASE_URL"]
    with psycopg.connect(dsn) as connection:
        name = connection.execute("SELECT current_database()").fetchone()[0]
        if not name.startswith("tm_miniapp_only_verify"):
            raise RuntimeError("Refusing a non-disposable database")

    canonical = load_migrator("canonical_migrate", ROOT / "scripts/migrate_postgres.py")
    mini = load_migrator("mini_migrate", ROOT / "services/task-miniapp/scripts/migrate_postgres.py")
    directory = ROOT / "services/task-miniapp/migrations"
    if mode == "prepare":
        with psycopg.connect(dsn) as connection:
            if connection.execute("SELECT 1 FROM pg_roles WHERE rolname='activity_reader'").fetchone() is None:
                connection.execute("CREATE ROLE activity_reader NOLOGIN")
        canonical.apply_migrations(dsn, ROOT / "migrations")
        with tempfile.TemporaryDirectory() as temporary:
            for path in directory.glob("*.sql"):
                if int(path.name[:4]) <= 17:
                    shutil.copy2(path, Path(temporary) / path.name)
            mini.apply(dsn, Path(temporary))
        with psycopg.connect(dsn) as connection:
            for profile in ("kalisto", "mephisto"):
                for user, role in ((100, "client"), (200, "technician")):
                    connection.execute(
                        "SELECT ticketing.register_member(%s,%s,NULL,%s,%s,now())",
                        (profile, user, "Synthetic fixture", role),
                    )
                connection.execute(
                    "SELECT ticketing.create_ticket(%s,100,200,'Synthetic preserved ticket',now(),%s,'telegram',NULL,'{}'::jsonb,'general')",
                    (profile, f"verify:{profile}"),
                )
                connection.execute(
                    """INSERT INTO ticketing.outbox(profile_key,recipient_user_id,notification_type,
                       deduplication_key,payload,status,attempts,last_error_code)
                       SELECT %s,user_id,'staff_ticket_opened','synthetic-exhausted','{}'::jsonb,
                              'failed',8,'TelegramDeliveryError'
                       FROM ticketing.telegram_users WHERE telegram_user_id=200""", (profile,),
                )
            connection.execute(
                "UPDATE ticketing.memberships SET active=false WHERE user_id IN "
                "(SELECT user_id FROM ticketing.telegram_users WHERE telegram_user_id=100)"
            )
        print("PRE_UPGRADE_FIXTURE_READY version=17 tickets=2")
        return

    with psycopg.connect(dsn) as connection:
        before = connection.execute(
            "SELECT ticket_id,profile_key,ticket_number,title,status_code FROM ticketing.tickets ORDER BY ticket_id"
        ).fetchall()
        if len(before) != 2:
            raise AssertionError("Synthetic restore fixture is missing")
        outbox_before = connection.execute(
            "SELECT outbox_id,profile_key,status,attempts,last_error_code FROM ticketing.outbox ORDER BY outbox_id"
        ).fetchall()
    applied = mini.apply(dsn, directory)
    expected = [path.name for path in sorted(directory.glob("*.sql")) if int(path.name[:4]) > 17]
    if applied != expected or mini.apply(dsn, directory):
        raise AssertionError("Migration was not applied exactly once")
    with psycopg.connect(dsn) as connection:
        after = connection.execute(
            "SELECT ticket_id,profile_key,ticket_number,title,status_code FROM ticketing.tickets ORDER BY ticket_id"
        ).fetchall()
        if before != after:
            raise AssertionError("Migration changed existing tickets")
        outbox_after = connection.execute(
            "SELECT outbox_id,profile_key,status,attempts,last_error_code FROM ticketing.outbox ORDER BY outbox_id"
        ).fetchall()
        if len(outbox_before) != 2 or outbox_before != outbox_after:
            raise AssertionError("Migration changed or requeued historic outbox")
        for profile in ("kalisto", "mephisto"):
            connection.execute(
                "SELECT ticketing.register_member(%s,100,NULL,'Updated identity','client',now())", (profile,),
            )
            connection.execute(
                "SELECT ticketing.sync_configured_roles(%s,%s,%s)", (profile, [100], [200]),
            )
        inactive = connection.execute(
            "SELECT count(*) FROM ticketing.memberships m JOIN ticketing.telegram_users u USING(user_id) "
            "WHERE u.telegram_user_id=100 AND NOT m.active AND m.role='client'"
        ).fetchone()[0]
        if inactive != 2:
            raise AssertionError("Revocation or role changed during registration/startup")
    print(f"RESTORE_UPGRADE_OK version={max(int(path.name[:4]) for path in directory.glob('*.sql'))} preserved_tickets=2 revoked_memberships=2 preserved_failed_outbox=2")


if __name__ == "__main__":
    main()
