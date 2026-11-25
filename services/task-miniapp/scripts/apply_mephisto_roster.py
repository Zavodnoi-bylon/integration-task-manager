"""Apply an explicitly reviewed Mephisto shared-team roster. Dry-run by default.

CSV columns: profile,telegram_user_id,display_name,username,access_kind.
Kinds: bdm, buyer, service (preserve existing access), excluded_deleted.
Use DATABASE_MIGRATION_URL; never run from an HTTP endpoint or with a bot role.
All roster BDMs supervise all roster buyers. No user IDs belong in Git.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path

import psycopg


def read_roster(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    seen = set()
    for row in rows:
        identifier = int(row["telegram_user_id"])
        if identifier <= 0 or identifier in seen or row["profile"] != "mephisto":
            raise ValueError("Invalid or duplicate Mephisto ID")
        if row["access_kind"] not in {"bdm", "buyer", "service", "excluded_deleted"}:
            raise ValueError("Unknown access kind")
        row["telegram_user_id"] = identifier
        if len(row.get("display_name", "")) > 128 or len(row.get("username", "")) > 128:
            raise ValueError("Identity display value too long")
        seen.add(identifier)
    if not any(row["access_kind"] == "bdm" for row in rows) or not any(row["access_kind"] == "buyer" for row in rows):
        raise ValueError("A shared team requires BDMs and buyers")
    return rows


def apply_roster(dsn: str, rows: list[dict], *, apply: bool = False) -> dict:
    bdm = [row["telegram_user_id"] for row in rows if row["access_kind"] == "bdm"]
    buyers = [row["telegram_user_id"] for row in rows if row["access_kind"] == "buyer"]
    service = [row["telegram_user_id"] for row in rows if row["access_kind"] == "service"]
    excluded = [row["telegram_user_id"] for row in rows if row["access_kind"] == "excluded_deleted"]
    with psycopg.connect(dsn) as connection:
        profile = connection.execute("SELECT profile_key FROM ticketing.bot_profiles WHERE profile_key='mephisto' FOR UPDATE").fetchone()
        if profile is None:
            raise ValueError("Mephisto profile is missing")
        existing = connection.execute(
            """SELECT u.telegram_user_id,m.role,m.active FROM ticketing.memberships m
               JOIN ticketing.telegram_users u USING(user_id) WHERE m.profile_key='mephisto'
               ORDER BY m.user_id FOR UPDATE OF m"""
        ).fetchall()
        staff = {row[0] for row in existing if row[1] in {"technician", "admin"}}
        if staff & set(bdm + buyers + excluded):
            raise ValueError("Roster would change an existing staff membership")
        allowed = set(bdm + buyers + service) | staff
        revoked = sum(row[2] and row[0] not in allowed for row in existing)
        result = {"profile": "mephisto", "bdms": len(bdm), "buyers": len(buyers),
                  "shared_team_links": len(bdm)*len(buyers), "preserved_staff": len(staff),
                  "revoked_nonlisted": revoked, "excluded_deleted": len(excluded), "applied": apply}
        if not apply:
            connection.rollback()
            return result
        connection.execute(
            """UPDATE ticketing.memberships m SET active=false,updated_at=now()
               FROM ticketing.telegram_users u WHERE m.user_id=u.user_id AND m.profile_key='mephisto'
               AND m.active AND NOT (u.telegram_user_id=ANY(%s))""", (list(allowed),),
        )
        identifiers = {}
        for row in rows:
            if row["access_kind"] not in {"bdm", "buyer"}:
                continue
            uid = connection.execute(
                """INSERT INTO ticketing.telegram_users(telegram_user_id,username,display_name,first_seen_at,last_seen_at)
                   VALUES(%s,NULLIF(%s,''),%s,now(),now()) ON CONFLICT(telegram_user_id) DO UPDATE SET
                   username=EXCLUDED.username,display_name=EXCLUDED.display_name RETURNING user_id""",
                (row["telegram_user_id"], row.get("username", ""), row.get("display_name") or str(row["telegram_user_id"])),
            ).fetchone()[0]
            identifiers[row["telegram_user_id"]] = uid
            connection.execute(
                """INSERT INTO ticketing.memberships(profile_key,user_id,role,access_kind,active,joined_at,updated_at)
                   VALUES('mephisto',%s,%s,%s,true,now(),now()) ON CONFLICT(profile_key,user_id) DO UPDATE SET
                   role=EXCLUDED.role,access_kind=EXCLUDED.access_kind,active=true,updated_at=now()""",
                (uid, "supervisor" if row["access_kind"] == "bdm" else "client", row["access_kind"]),
            )
        connection.execute("UPDATE ticketing.supervisor_subordinates SET active=false,updated_at=now() WHERE profile_key='mephisto'")
        for lead in bdm:
            for buyer in buyers:
                connection.execute(
                    """INSERT INTO ticketing.supervisor_subordinates(profile_key,supervisor_user_id,subordinate_user_id)
                       VALUES('mephisto',%s,%s) ON CONFLICT(profile_key,supervisor_user_id,subordinate_user_id)
                       DO UPDATE SET active=true,updated_at=now()""", (identifiers[lead], identifiers[buyer]),
                )
        connection.execute("UPDATE ticketing.bot_profiles SET self_registration_enabled=false WHERE profile_key='mephisto'")
        connection.execute(
            """DELETE FROM ticketing.miniapp_sessions s USING ticketing.memberships m
               WHERE s.profile_key='mephisto' AND m.profile_key=s.profile_key AND m.user_id=s.user_id AND NOT m.active"""
        )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roster", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    dsn = os.environ.get("DATABASE_MIGRATION_URL", "")
    if not dsn:
        parser.error("DATABASE_MIGRATION_URL is required")
    try:
        result = apply_roster(dsn, read_roster(args.roster), apply=args.apply)
    except Exception as exc:
        print(json.dumps({"error": type(exc).__name__}))
        raise SystemExit(1) from None
    print(json.dumps(result))


if __name__ == "__main__":
    main()
