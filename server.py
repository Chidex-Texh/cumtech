import json
import os
import re
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("PORTFOLIO_DATA_DIR", Path.home() / ".chinwendu_portfolio"))
DATABASE_PATH = DATA_DIR / "applications.sqlite3"
MAX_REQUEST_BYTES = 16_384
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SERVICES = {
    "App development — from $700",
    "Web development — from $600",
    "Website development — from $250",
    "Windows application — from $600",
    "Data analysis & dashboards — custom quote",
    "Video editing — custom quote",
    "Graphic design & branding — custom quote",
    "UI/UX design — custom quote",
    "E-commerce setup — custom quote",
    "SEO & digital presence — custom quote",
    "Business automation — custom quote",
    "Something else",
}


def initialize_database():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DATABASE_PATH, timeout=5)) as connection:
        with connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS inquiries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL,
                    service TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )


class PortfolioHandler(BaseHTTPRequestHandler):
    server_version = "PortfolioServer/1.0"

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/health":
            self._send_json(200, {"ok": True})
            return
        if path not in ("/", "/index.html"):
            self._send_json(404, {"error": "Not found."})
            return

        page = (ROOT / "index.html").read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.end_headers()
        self.wfile.write(page)

    def do_POST(self):
        if urlsplit(self.path).path != "/api/applications":
            self._send_json(404, {"error": "Not found."})
            return
        if self.headers.get_content_type() != "application/json":
            self._send_json(415, {"error": "Send the enquiry as JSON."})
            return

        length_header = self.headers.get("Content-Length")
        try:
            request_length = int(length_header or "")
        except ValueError:
            self._send_json(400, {"error": "A valid Content-Length header is required."})
            return
        if request_length < 0:
            self._send_json(400, {"error": "Invalid request length."})
            return
        if request_length > MAX_REQUEST_BYTES:
            self._send_json(413, {"error": "The enquiry is too large."})
            return

        try:
            payload = json.loads(self.rfile.read(request_length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "The enquiry must contain valid JSON."})
            return
        if not isinstance(payload, dict):
            self._send_json(400, {"error": "The enquiry must be a JSON object."})
            return

        name = payload.get("name")
        email = payload.get("email")
        service = payload.get("service")
        details = payload.get("details", "")
        if not all(isinstance(value, str) for value in (name, email, service, details)):
            self._send_json(400, {"error": "Complete the required enquiry fields."})
            return

        name, email, service, details = (
            name.strip(),
            email.strip(),
            service.strip(),
            details.strip(),
        )
        if not name or len(name) > 120:
            self._send_json(400, {"error": "Enter a name between 1 and 120 characters."})
            return
        if len(email) > 254 or not EMAIL_PATTERN.fullmatch(email):
            self._send_json(400, {"error": "Enter a valid email address."})
            return
        if service not in SERVICES:
            self._send_json(400, {"error": "Choose one of the listed services."})
            return
        if len(details) > 5000:
            self._send_json(400, {"error": "Project details must be 5,000 characters or fewer."})
            return

        try:
            with closing(sqlite3.connect(DATABASE_PATH, timeout=5)) as connection:
                with connection:
                    connection.execute(
                        "INSERT INTO inquiries (name, email, service, details) VALUES (?, ?, ?, ?)",
                        (name, email, service, details),
                    )
        except sqlite3.Error as error:
            self.log_error("Could not save an enquiry: %s", error)
            self._send_json(500, {"error": "We couldn't save your enquiry. Please try again."})
            return

        self._send_json(201, {"ok": True, "message": "Thanks — your enquiry has been received."})

    def _send_json(self, status, payload):
        response = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(response)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(response)


def main():
    host = os.environ.get("PORTFOLIO_HOST", "127.0.0.1")
    port = int(os.environ.get("PORTFOLIO_PORT", "8000"))
    initialize_database()
    with ThreadingHTTPServer((host, port), PortfolioHandler) as server:
        print(f"Portfolio ready at http://{host}:{port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nPortfolio server stopped.")


if __name__ == "__main__":
    main()
