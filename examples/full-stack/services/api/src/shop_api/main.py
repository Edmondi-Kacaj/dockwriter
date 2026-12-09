"""The shop API: GET /orders lists orders (from memory, to keep the example small)."""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from shop_core import Order

ORDERS = [Order(1, "book", 2), Order(2, "lamp", 1)]


def list_orders() -> list[dict[str, object]]:
    return [o.to_dict() for o in ORDERS]


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path.rstrip("/") == "/api/orders":
            body, status = json.dumps(list_orders()).encode(), 200
        else:
            body, status = b'{"error": "not found"}', 404
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    print("database:", os.environ.get("DATABASE_URL", "(not set)"), flush=True)
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
