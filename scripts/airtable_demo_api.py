"""Small, conservative Airtable REST client for demo seeding and cleanup."""
from __future__ import annotations

import time
from urllib.parse import quote
from typing import Any

import httpx


class DemoAirtableError(RuntimeError):
    pass


class AirtableDemoAPI:
    def __init__(self, *, api_key: str, base_id: str, timeout: float = 20.0, max_retries: int = 3):
        if not api_key or not base_id:
            raise DemoAirtableError("AIRTABLE_API_KEY and AIRTABLE_BASE_ID must be configured.")
        self.api_key = api_key
        self.base_id = base_id
        self.max_retries = max_retries
        self.client = httpx.Client(timeout=timeout, headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        })

    def close(self) -> None:
        self.client.close()

    def _url(self, table: str) -> str:
        return f"https://api.airtable.com/v0/{self.base_id}/{quote(table, safe='')}"

    def _request(self, method: str, url: str, *, params=None, json=None, retry_safe=False) -> dict[str, Any]:
        attempts = self.max_retries + 1 if retry_safe else 1
        for attempt in range(attempts):
            try:
                response = self.client.request(method, url, params=params, json=json)
                if response.status_code == 429 and retry_safe and attempt < attempts - 1:
                    delay = response.headers.get("Retry-After")
                    time.sleep(float(delay) if delay else 30.0)
                    continue
                if response.status_code >= 500 and retry_safe and attempt < attempts - 1:
                    time.sleep(min(2 ** attempt, 8))
                    continue
                response.raise_for_status()
                return response.json() if response.content else {}
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                if retry_safe and attempt < attempts - 1:
                    time.sleep(min(2 ** attempt, 8))
                    continue
                raise DemoAirtableError(f"Airtable network error ({type(exc).__name__}).") from exc
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                body = exc.response.text[:500]
                raise DemoAirtableError(f"Airtable returned HTTP {status}: {body}") from exc
        raise DemoAirtableError("Airtable request failed after retries.")

    def list_by_prefix(self, table: str, primary_field: str, prefix: str) -> list[dict[str, Any]]:
        safe_prefix = prefix.replace('"', '\\"')
        formula = f'LEFT({{{primary_field}}}, {len(prefix)})="{safe_prefix}"'
        params: dict[str, Any] = {"pageSize": 100, "filterByFormula": formula}
        records: list[dict[str, Any]] = []
        while True:
            result = self._request("GET", self._url(table), params=params, retry_safe=True)
            records.extend(result.get("records", []))
            offset = result.get("offset")
            if not offset:
                return records
            params["offset"] = offset
            time.sleep(0.22)

    def create_batch(self, table: str, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not 1 <= len(records) <= 10:
            raise ValueError("Airtable batch creates must contain between 1 and 10 records.")
        # POST is deliberately not retried: a timeout can have an uncertain outcome.
        result = self._request("POST", self._url(table), json={"records": [{"fields": row} for row in records]})
        created = result.get("records", [])
        if len(created) != len(records):
            raise DemoAirtableError(f"Airtable created {len(created)} of {len(records)} records in {table}.")
        return created

    def delete_batch(self, table: str, record_ids: list[str]) -> int:
        if not 1 <= len(record_ids) <= 10:
            raise ValueError("Airtable batch deletes must contain between 1 and 10 record IDs.")
        params = [("records[]", record_id) for record_id in record_ids]
        self._request("DELETE", self._url(table), params=params)
        return len(record_ids)
