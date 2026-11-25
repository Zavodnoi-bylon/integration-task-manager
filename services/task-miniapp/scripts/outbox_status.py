"""Read-only delivery diagnostics, without recipients, message bodies or credentials."""
from __future__ import annotations

import argparse
import json
import os

import psycopg
from psycopg.rows import dict_row


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("kalisto", "mephisto"), required=True)
    args = parser.parse_args()
    dsn = os.environ.get("DATABASE_URL", "").strip()
    if not dsn:
        parser.error("DATABASE_URL is required")
    with psycopg.connect(dsn, options="-c default_transaction_read_only=on", row_factory=dict_row) as connection:
        rows = connection.execute(
            """SELECT status,attempts,
                CASE WHEN last_error_code IN (
                    'TelegramDeliveryError','RuntimeError','TimeoutError',
                    'telegram_rate_limited','telegram_bad_request','telegram_unauthorized',
                    'telegram_forbidden','telegram_not_found','telegram_transport_error',
                    'telegram_invalid_response','unsupported_notification_type',
                    'condition_not_met','retry_exhausted'
                ) OR last_error_code ~ '^telegram_http_[0-9]{3}$'
                THEN last_error_code WHEN last_error_code IS NULL THEN NULL ELSE 'other_error' END AS error_code,
                count(*) AS total,
                count(*) FILTER (WHERE status='sending' AND lease_expires_at<=now()) AS expired_leases
                FROM ticketing.outbox WHERE profile_key=%s
                GROUP BY 1,2,3 ORDER BY 1,2,3""", (args.profile,),
        ).fetchall()
    print(json.dumps({"profile": args.profile, "groups": rows}, ensure_ascii=False))


if __name__ == "__main__":
    main()
