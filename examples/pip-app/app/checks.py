"""Check a list of URLs and report which are up."""

import urllib.request


def is_up(url: str, timeout: float = 3.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return 200 <= response.status < 400
    except OSError:
        return False


def report(urls: list[str]) -> dict[str, bool]:
    return {url: is_up(url) for url in urls}


def main() -> None:
    import os

    for url, up in report(os.environ.get("URLS", "https://example.com").split(",")).items():
        print(("UP  " if up else "DOWN"), url)
