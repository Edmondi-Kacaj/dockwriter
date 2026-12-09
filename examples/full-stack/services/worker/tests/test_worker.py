import io
import json

from shop_worker import main


def test_fetch(monkeypatch):
    rows = [{"id": 1, "item": "book", "quantity": 2}]
    monkeypatch.setattr(
        main.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(json.dumps(rows).encode())
    )
    assert main.fetch("http://x")[0].item == "book"
