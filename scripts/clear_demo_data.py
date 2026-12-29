"""Delete only records whose primary IDs carry the selected DEMO batch prefix.

Run from the project root:
    python -m scripts.clear_demo_data --batch-id NEXAFLOW-20261229 --dry-run
    python -m scripts.clear_demo_data --batch-id NEXAFLOW-20261229 --confirm --expected-base-id appXXXXXXXXXXXXXX
"""
from __future__ import annotations

import argparse
import time

from app.core.config import settings
from scripts.airtable_demo_api import AirtableDemoAPI
from scripts.seed_demo_data import PRIMARY_FIELDS
from scripts.demo_data import validate_batch_id

# Delete child records before parent conversations.
DELETE_ORDER = ("Messages", "Tickets", "CSAT Responses", "Conversations")


def main() -> int:
    parser = argparse.ArgumentParser(description="Safely remove one synthetic NexaFlow demo batch.")
    parser.add_argument("--batch-id", default="NEXAFLOW-20261229")
    parser.add_argument("--dry-run", action="store_true", help="List matching records without deleting (the default).")
    parser.add_argument("--confirm", action="store_true", help="Actually delete the matching records.")
    parser.add_argument("--expected-base-id", help="Must match AIRTABLE_BASE_ID in .env.")
    args = parser.parse_args()
    batch_id = validate_batch_id(args.batch_id)

    if not settings.airtable_api_key or not settings.airtable_base_id:
        parser.error("AIRTABLE_API_KEY and AIRTABLE_BASE_ID must be configured.")
    if args.confirm and (not args.expected_base_id or args.expected_base_id.strip() != settings.airtable_base_id.strip()):
        parser.error("--confirm requires --expected-base-id matching AIRTABLE_BASE_ID. No records were deleted.")

    api = AirtableDemoAPI(
        api_key=settings.airtable_api_key,
        base_id=settings.airtable_base_id,
        timeout=settings.airtable_timeout_seconds,
        max_retries=settings.airtable_max_retries,
    )
    prefix = f"DEMO-{batch_id}-"
    try:
        matches = {}
        for table in DELETE_ORDER:
            primary = PRIMARY_FIELDS[table]
            records = api.list_by_prefix(table, primary, prefix)
            matches[table] = records
            print(f"{table}: {len(records)} matching records")
        total = sum(len(rows) for rows in matches.values())
        if not args.confirm:
            print(f"\nDry run: {total} records would be deleted. Nothing was changed.")
            print("To delete, add --confirm --expected-base-id <duplicated-base-id>.")
            return 0
        deleted = 0
        for table in DELETE_ORDER:
            ids = [record["id"] for record in matches[table]]
            for offset in range(0, len(ids), 10):
                deleted += api.delete_batch(table, ids[offset:offset + 10])
                time.sleep(0.22)
        print(f"\nCleanup complete: {deleted} demo records deleted from {settings.airtable_base_id}.")
        return 0
    finally:
        api.close()


if __name__ == "__main__":
    raise SystemExit(main())
