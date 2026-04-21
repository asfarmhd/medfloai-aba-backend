"""
Fetch a 360-degree view of a single client from CentralReach crxapi.
Hits every known per-client endpoint and saves each full response.
"""
from __future__ import annotations
import json, os
from pathlib import Path
import requests

OUTPUT_DIR = Path(__file__).parent / "output" / "centralreach" / "client_360"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

env_path = Path(__file__).parent.parent / ".env"
for line in env_path.read_text().splitlines():
    if "=" in line and not line.strip().startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

COOKIE = os.environ["CR_SESSION_COOKIE"]
csrf = next((p.split("=", 1)[1] for p in COOKIE.split(";") if p.strip().startswith("csrf-token=")), "")

HEADERS = {
    "Accept": "application/json",
    "Cookie": COOKIE,
    "X-Csrf-Token": csrf,
    "Origin": "https://members.centralreach.com",
    "Referer": "https://members.centralreach.com/",
    "User-Agent": "Mozilla/5.0 Chrome/130.0",
}

CLIENT_ID = 4836808  # Adrian Middlebrooks — first client in the list

ENDPOINTS = [
    ("basics",              f"https://members.centralreach.com/crxapi/contacts/{CLIENT_ID}/basics"),
    ("activity",            f"https://members.centralreach.com/crxapi/contact/{CLIENT_ID}/activity?activityTypeId=-1&pageSize=20&pageIndex=1"),
    ("care_team",           f"https://members.centralreach.com/crxapi/care/{CLIENT_ID}/members"),
    ("insurances",          f"https://members.centralreach.com/crxapi/contacts/{CLIENT_ID}/insurances"),
    ("metadata",            f"https://members.centralreach.com/crxapi/contacts/{CLIENT_ID}/metadata"),
    ("additional_contacts", f"https://members.centralreach.com/crxapi/contacts/{CLIENT_ID}/additional-contacts?contactId={CLIENT_ID}"),
    # Connected Employees — user gave ID 4837456; also try with our CLIENT_ID
    ("connected_employees_4837456", "https://members.centralreach.com/crxapi/contacts/connections/clients/single-client-owner/4837456/connected"),
    ("connected_employees_4836808", f"https://members.centralreach.com/crxapi/contacts/connections/clients/single-client-owner/{CLIENT_ID}/connected"),
]


def top_keys(obj, depth=0):
    if isinstance(obj, dict):
        return list(obj.keys())
    if isinstance(obj, list) and obj:
        if isinstance(obj[0], dict):
            return f"list[{len(obj)}] with item keys: {list(obj[0].keys())}"
        return f"list[{len(obj)}] of {type(obj[0]).__name__}"
    return type(obj).__name__


def main():
    summary = []
    for label, url in ENDPOINTS:
        print(f"\n[{label}] GET {url}")
        try:
            r = requests.get(url, headers=HEADERS, timeout=30)
        except Exception as e:
            print(f"[{label}] error: {e}")
            summary.append({"label": label, "url": url, "error": str(e)})
            continue

        print(f"[{label}] status={r.status_code} content-type={r.headers.get('content-type','')} length={len(r.content)}")

        # Save raw text first (works even on non-JSON error pages)
        raw_path = OUTPUT_DIR / f"{label}.raw.txt"
        raw_path.write_text(r.text[:10000], encoding="utf-8")

        entry = {"label": label, "url": url, "status": r.status_code, "length": len(r.content)}

        if r.status_code == 200 and "json" in (r.headers.get("content-type") or "").lower():
            try:
                data = r.json()
                out_path = OUTPUT_DIR / f"{label}.json"
                out_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
                shape = top_keys(data)
                print(f"[{label}] shape: {shape}")
                entry["file"] = out_path.name
                entry["shape"] = shape
            except Exception as e:
                entry["parse_error"] = str(e)
        else:
            entry["note"] = "non-200 or non-json; see .raw.txt"
            print(f"[{label}] first 200 chars: {r.text[:200]}")

        summary.append(entry)

    (OUTPUT_DIR / "_summary.json").write_text(json.dumps(summary, indent=2))
    print("\n=== SUMMARY ===")
    for s in summary:
        print(f"  {s['label']:<32} status={s.get('status','?')} shape={s.get('shape', s.get('note',''))}")


if __name__ == "__main__":
    main()
