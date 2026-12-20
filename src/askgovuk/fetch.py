"""Download HMRC guidance from the public GOV.UK search and content APIs."""

import json
import sys
import time
from pathlib import Path

import httpx

BASE = "https://www.gov.uk"
ORG = "hm-revenue-customs"
FORMATS = ("guide", "answer")
RAW_DIR = Path("data/raw")
PAGE_SIZE = 100
DELAY = 0.15  # GOV.UK asks API users to stay well under 10 requests/second


def list_paths(client: httpx.Client) -> list[str]:
    paths: list[str] = []
    for fmt in FORMATS:
        start = 0
        while True:
            resp = client.get(
                f"{BASE}/api/search.json",
                params={
                    "filter_organisations": ORG,
                    "filter_format": fmt,
                    "fields": "link",
                    "count": PAGE_SIZE,
                    "start": start,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            paths += [r["link"] for r in data["results"]]
            start += PAGE_SIZE
            if start >= data["total"]:
                break
            time.sleep(DELAY)
    return sorted(set(paths))


def fetch_all(limit: int | None = None) -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    saved = 0
    with httpx.Client(timeout=30, headers={"User-Agent": "ask-govuk/0.1 (portfolio project)"}) as client:
        paths = list_paths(client)[:limit]
        for path in paths:
            out = RAW_DIR / (path.strip("/").replace("/", "__") + ".json")
            if out.exists():
                continue
            resp = client.get(f"{BASE}/api/content{path}")
            if resp.status_code == 404:
                continue
            resp.raise_for_status()
            out.write_text(json.dumps(resp.json()))
            saved += 1
            time.sleep(DELAY)
    return saved


if __name__ == "__main__":
    n = fetch_all(int(sys.argv[1]) if len(sys.argv) > 1 else None)
    print(f"saved {n} documents to {RAW_DIR}")
