"""The worker: fetches orders from the API every few seconds."""

import json
import os
import time
import urllib.request

from shop_core import Order


def fetch(url: str) -> list[Order]:
    with urllib.request.urlopen(url, timeout=5) as response:
        return [Order(**row) for row in json.load(response)]


def main() -> None:
    url = os.environ.get("API_URL", "http://api:8000/api/orders")
    while True:
        try:
            print(f"{len(fetch(url))} orders to process", flush=True)
        except OSError as exc:
            print(f"API not reachable: {exc}", flush=True)
        time.sleep(5)
