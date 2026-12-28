import json
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

import server


class PortfolioApiTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        data_dir = Path(self.temporary_directory.name)
        self.database_path = data_dir / "applications.sqlite3"
        self.data_dir_patch = patch.object(server, "DATA_DIR", data_dir)
        self.database_patch = patch.object(server, "DATABASE_PATH", self.database_path)
        self.data_dir_patch.start()
        self.database_patch.start()
        server.initialize_database()

        self.http_server = ThreadingHTTPServer(("127.0.0.1", 0), server.PortfolioHandler)
        self.server_thread = threading.Thread(target=self.http_server.serve_forever)
        self.server_thread.start()
        self.url = f"http://127.0.0.1:{self.http_server.server_port}/api/applications"

    def tearDown(self):
        self.http_server.shutdown()
        self.http_server.server_close()
        self.server_thread.join()
        self.database_patch.stop()
        self.data_dir_patch.stop()
        self.temporary_directory.cleanup()

    def post_json(self, payload):
        request = Request(
            self.url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            response = urlopen(request, timeout=3)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.loads(response.read().decode("utf-8"))

    def saved_inquiries(self):
        with closing(sqlite3.connect(self.database_path)) as connection:
            return connection.execute(
                "SELECT name, email, service, details FROM inquiries"
            ).fetchall()

    def test_valid_enquiry_is_saved(self):
        status, response = self.post_json({
            "name": "Ada Example",
            "email": "ada@example.com",
            "service": "App development — from $700",
            "details": "A small booking app.",
        })

        self.assertEqual(status, 201)
        self.assertTrue(response["ok"])
        self.assertEqual(
            self.saved_inquiries(),
            [("Ada Example", "ada@example.com", "App development — from $700", "A small booking app.")],
        )

    def test_unknown_service_is_rejected_without_saving(self):
        status, response = self.post_json({
            "name": "Ada Example",
            "email": "ada@example.com",
            "service": "An unlisted service",
            "details": "",
        })

        self.assertEqual(status, 400)
        self.assertIn("listed services", response["error"])
        self.assertEqual(self.saved_inquiries(), [])

    def test_invalid_email_is_rejected_without_saving(self):
        status, response = self.post_json({
            "name": "Ada Example",
            "email": "not-an-email",
            "service": "Video editing — custom quote",
            "details": "",
        })

        self.assertEqual(status, 400)
        self.assertIn("valid email", response["error"])
        self.assertEqual(self.saved_inquiries(), [])


if __name__ == "__main__":
    unittest.main()
