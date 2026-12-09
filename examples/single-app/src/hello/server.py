"""A tiny HTTP server: GET / answers with a greeting."""

import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def greeting(name: str = "world") -> str:
    return f"{os.environ.get('GREETING', 'hello')}, {name}!"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = greeting().encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()


if __name__ == "__main__":
    main()
