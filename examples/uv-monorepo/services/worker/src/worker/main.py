"""The worker: polls the API every few seconds."""

import json
import os
import time
import urllib.request


def poll(url: str) -> int:
    with urllib.request.urlopen(url, timeout=5) as response:
        return int(json.load(response)["queued"])


def main() -> None:
    url = os.environ.get("API_URL", "http://api:8000")
    while True:
        try:
            print(f"queued jobs: {poll(url)}", flush=True)
        except OSError as exc:
            print(f"api not reachable: {exc}", flush=True)
        time.sleep(5)
