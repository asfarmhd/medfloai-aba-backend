"""
Fetch all client records from CentralReach crxapi and save full data.

Paginates through /crxapi/internal/contacts/query with filter=clients.
Saves full JSON to output/centralreach/clients_all.json and a compact
id/name CSV-style index to clients_index.json.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import requests

API_URL = "https://members.centralreach.com/crxapi/internal/contacts/query"
OUTPUT_DIR = Path(__file__).parent / "output" / "centralreach"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

env_path = Path(__file__).parent.parent / ".env"
if env_path.exists():
    for line in env_path.read_text().splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

COOKIE = os.environ.get("CR_SESSION_COOKIE")
if not COOKIE:
    raise SystemExit("Set CR_SESSION_COOKIE in .env")


def _csrf(cookie: str) -> str:
    for p in cookie.split(";"):
        p = p.strip()
        if p.startswith("csrf-token="):
            return p.split("=", 1)[1]
    return ""


HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json",
    "Cookie": COOKIE,
    "Origin": "https://members.centralreach.com",
    "Referer": "https://members.centralreach.com/",
    "X-Csrf-Token": _csrf(COOKIE),
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130.0 Safari/537.36",
}


def fetch_page(page: int, page_size: int = 100) -> dict:
    body = {"filter": "clients", "page": page, "pageSize": page_size}
    r = requests.post(API_URL, headers=HEADERS, json=body, timeout=30)
    r.raise_for_status()
    return r.json()


def main():
    all_items: list[dict] = []
    page = 1
    page_size = 200
    seen_ids: set[int] = set()

    while True:
        print(f"[fetch] page={page} pageSize={page_size} ...")
        data = fetch_page(page, page_size)
        items = data.get("items") or []
        if not items:
            print("[fetch] no items — stopping")
            break

        new = 0
        for it in items:
            iid = it.get("id")
            if iid in seen_ids:
                continue
            seen_ids.add(iid)
            all_items.append(it)
            new += 1
        print(f"[fetch] +{new} new (total={len(all_items)}), next={data.get('next')}, result={data.get('result')}")

        # Stop if fewer than requested (last page) or no new
        if new == 0 or len(items) < page_size:
            break
        page += 1
        time.sleep(0.3)

    full_path = OUTPUT_DIR / "clients_all.json"
    full_path.write_text(json.dumps(all_items, indent=2))
    print(f"[out] wrote {full_path.name} ({len(all_items)} records)")

    # Compact index
    idx = [
        {
            "id": it.get("id"),
            "firstName": it.get("firstName"),
            "lastName": it.get("lastName"),
            "isActive": it.get("isActive"),
            "type": it.get("type"),
            "labels": it.get("labels"),
            "birthDate": it.get("birthDate"),
            "caseLoadCount": it.get("caseLoadCount"),
            "careTeamCount": it.get("careTeamCount"),
        }
        for it in all_items
    ]
    (OUTPUT_DIR / "clients_index.json").write_text(json.dumps(idx, indent=2))
    print(f"[out] wrote clients_index.json")

    # Quick stats
    active = sum(1 for x in all_items if x.get("isActive") == 1)
    print(f"[stats] total={len(all_items)}  active={active}  inactive={len(all_items)-active}")


if __name__ == "__main__":
    main()
