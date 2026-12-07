"""Adopt existing review tasks; defaults to a rolled-back dry run."""
import argparse
import asyncio
import json
import os
from datetime import UTC, datetime

import psycopg
from psycopg.rows import dict_row

from dest_miniapp.review_reminder_rollout import seed_review_reminders


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Commit the queue update")
    args = parser.parse_args()
    dsn = os.getenv("DATABASE_URL", "").strip()
    if not dsn:
        raise SystemExit("DATABASE_URL is required")
    async with await psycopg.AsyncConnection.connect(dsn, row_factory=dict_row, autocommit=True) as connection:
        result = await seed_review_reminders(connection, now=datetime.now(UTC), apply=args.apply)
    print(json.dumps(result))


if __name__ == "__main__":
    asyncio.run(main())
