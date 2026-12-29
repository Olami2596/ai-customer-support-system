"""Seed synthetic support activity into a duplicated NexaFlow Airtable base.

Run from the project root:
    python -m scripts.seed_demo_data --dry-run
    python -m scripts.seed_demo_data --confirm --expected-base-id appXXXXXXXXXXXXXX
"""
from __future__ import annotations

import argparse
import time

from app.core.config import settings
from scripts.airtable_demo_api import AirtableDemoAPI, DemoAirtableError
from scripts.demo_data import build_demo_dataset, validate_batch_id

PRIMARY_FIELDS = {
    "Conversations": "conversation_id",
    "Messages": "message_id",
    "Tickets": "ticket_id",
    "CSAT Responses": "survey_id",
}

# Airtable fields with strict date/number types. Empty strings are invalid;
# optional values must be omitted from the payload entirely.
DATE_FIELDS = {
    "Conversations": ("created_at", "updated_at", "resolved_at"),
    "Messages": ("timestamp",),
    "Tickets": ("created_at",),
    "CSAT Responses": ("submitted_at", "sent_at"),
}
NUMBER_FIELDS = {
    "Conversations": ("zendesk_ticket_id",),
    "Tickets": ("zendesk_ticket_id",),
    "CSAT Responses": ("rating",),
}

def validate_typed_fields(dataset: dict[str, list[dict]]) -> None:
    """Fail before any Airtable writes if a typed field has an invalid blank value."""
    for table, rows in dataset.items():
        for row_number, row in enumerate(rows, start=1):
            for field in DATE_FIELDS.get(table, ()):
                if field in row and (row[field] is None or row[field] == ""):
                    raise ValueError(f"{table} row {row_number}: {field} must be omitted when empty.")
            for field in NUMBER_FIELDS.get(table, ()):
                if field in row and (row[field] is None or row[field] == "" or isinstance(row[field], bool)):
                    raise ValueError(f"{table} row {row_number}: {field} must be a number or omitted.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed synthetic NexaFlow support demo records.")
    parser.add_argument("--batch-id", default="NEXAFLOW-20261229", help="Stable identifier used to mark this demo batch.")
    parser.add_argument("--dry-run", action="store_true", help="Preview counts without writing (the default).")
    parser.add_argument("--confirm", action="store_true", help="Actually write the records to Airtable.")
    parser.add_argument("--expected-base-id", help="Must match AIRTABLE_BASE_ID; copy the app... ID from the duplicated base URL.")
    args = parser.parse_args()

    batch_id = validate_batch_id(args.batch_id)
    dataset = build_demo_dataset(batch_id)
    validate_typed_fields(dataset)
    print("NexaFlow synthetic demo-data preview")
    print("------------------------------------")
    for table, rows in dataset.items():
        print(f"{table}: {len(rows):,} records")
    print("Total:", f"{sum(map(len, dataset.values())):,}", "records")
    print("Customer emails use the reserved .example domain.")
    print("No Zendesk tickets or CSAT emails will be sent.")

    if not args.confirm:
        print("\nDry run only. No Airtable records were changed.")
        print("To write, use --confirm --expected-base-id <duplicated-base-id>.")
        return 0

    configured_base_id = settings.airtable_base_id
    if not configured_base_id or not args.expected_base_id:
        parser.error("--confirm requires AIRTABLE_BASE_ID in .env and --expected-base-id.")
    if args.expected_base_id.strip() != configured_base_id.strip():
        parser.error("The expected base ID does not match AIRTABLE_BASE_ID. No records were written.")
    if not settings.airtable_api_key:
        parser.error("AIRTABLE_API_KEY is not configured. No records were written.")

    api = AirtableDemoAPI(
        api_key=settings.airtable_api_key,
        base_id=configured_base_id,
        timeout=settings.airtable_timeout_seconds,
        max_retries=settings.airtable_max_retries,
    )
    prefix = f"DEMO-{batch_id}-"
    try:
        # Refuse to mix with a previous or partial run. Clean it explicitly first.
        existing = {}
        for table, primary in PRIMARY_FIELDS.items():
            found = api.list_by_prefix(table, primary, prefix)
            if found:
                existing[table] = len(found)
        if existing:
            details = ", ".join(f"{table}={count}" for table, count in existing.items())
            raise DemoAirtableError(
                f"Demo records with this batch ID already exist ({details}). "
                "Run the matching cleanup command before reseeding."
            )

        created_total = 0
        for table, rows in dataset.items():
            for offset in range(0, len(rows), 10):
                batch = rows[offset:offset + 10]
                created = api.create_batch(table, batch)
                created_total += len(created)
                print(f"Created {len(created):2d}/{len(rows):3d} in {table}")
                time.sleep(0.22)
        print(f"\nSeed completed: {created_total:,} records created in base {configured_base_id}.")
        print(f"Batch ID: {batch_id}")
        print("If a run was interrupted, use the cleanup script with the same batch ID before retrying.")
        return 0
    except Exception:
        print("\nSeeding stopped. Some earlier batches may already have been written.")
        print(f"Use: python -m scripts.clear_demo_data --confirm --batch-id {batch_id} --expected-base-id {configured_base_id}")
        raise
    finally:
        api.close()


if __name__ == "__main__":
    raise SystemExit(main())
