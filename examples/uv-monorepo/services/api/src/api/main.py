"""The API: answers with the number of jobs it has queued (always 0 here)."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def status() -> dict[str, int]:
    return {"queued": 0}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = json.dumps(status()).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
