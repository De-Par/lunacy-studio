"""Проверяет независимость локальных серверов, токены и границу каталога ресурсов"""

import http.client
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio.http import serve


class HttpServerTests(unittest.TestCase):
    def application(self, name):
        app = SimpleNamespace(
            **{
                name: Mock()
                for name in (
                    "configuration",
                    "system",
                    "lighting",
                    "signals",
                    "screen",
                    "media",
                    "profiles",
                    "state",
                )
            }
        )
        app.state.snapshot.return_value = {"name": name}
        app.signals.configure.return_value = {"ok": True}
        return app

    def start(self, app):
        server = serve(app, 0)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def request(self, server, path, method="GET", token=None, host=None, body=b"{}", headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
        self.addCleanup(connection.close)
        headers = dict(headers or {})
        if token:
            headers["X-Studio-Token"] = token
        if host:
            headers["Host"] = host
        connection.request(method, path, body=body if method == "POST" else None, headers=headers)
        response = connection.getresponse()
        return response.status, response.read()

    def test_servers_have_independent_routes_and_tokens(self):
        first_app, second_app = self.application("first"), self.application("second")
        first, second = self.start(first_app), self.start(second_app)
        self.assertIn(b'"first"', self.request(first, "/api/state")[1])
        self.assertIn(b'"second"', self.request(second, "/api/state")[1])
        self.assertEqual(self.request(second, "/api/smart", "POST", first.token)[0], 403)
        second_app.signals.configure.assert_not_called()
        self.assertEqual(self.request(second, "/api/smart", "POST", second.token)[0], 200)
        second_app.signals.configure.assert_called_once_with({})
        first_app.signals.configure.assert_not_called()
        self.assertEqual(
            self.request(first, "/api/state", host=f"localhost:{second.server_port}")[0], 403
        )

    def test_resource_path_cannot_escape_into_neighbor_directory(self):
        with tempfile.TemporaryDirectory(prefix="lunacy-http-") as temporary:
            root = Path(temporary)
            ui, private = root / "ui", root / "ui-private"
            ui.mkdir()
            private.mkdir()
            (ui / "index.html").write_text("__TOKEN__")
            (private / "secret.txt").write_text("private")
            with patch("studio.http.UI_DIR", str(ui)):
                server = self.start(self.application("test"))
                self.assertEqual(self.request(server, "/")[1], server.token.encode())
                self.assertEqual(self.request(server, "/../ui-private/secret.txt")[0], 404)

    def test_all_write_routes_require_session_token(self):
        app = self.application("test")
        server = self.start(app)
        for path in (*server.routes.post, *server.routes.binary):
            for token in (None, "invalid"):
                with self.subTest(path=path, token=token):
                    self.assertEqual(self.request(server, path, "POST", token)[0], 403)
        for service in vars(app).values():
            self.assertEqual(service.mock_calls, [])

    def test_invalid_json_never_reaches_configuration(self):
        app = self.application("test")
        server = self.start(app)
        for body in (b"{", b"[]", b"null", b'"text"', b"1", b"true"):
            with self.subTest(body=body):
                self.assertEqual(
                    self.request(server, "/api/settings", "POST", server.token, body=body)[0],
                    400,
                )
        app.configuration.apply_settings.assert_not_called()

    def test_unknown_routes_and_oversized_requests_are_rejected(self):
        app = self.application("test")
        server = self.start(app)
        path = "/api/unknown"
        self.assertEqual(self.request(server, path)[0], 404)
        self.assertEqual(self.request(server, path, "POST")[0], 403)
        self.assertEqual(self.request(server, path, "POST", server.token)[0], 404)
        self.assertEqual(
            self.request(
                server,
                "/api/settings",
                "POST",
                server.token,
                headers={"Content-Length": str(2 * 1024 * 1024 + 1)},
            )[0],
            413,
        )
        app.configuration.apply_settings.assert_not_called()


if __name__ == "__main__":
    unittest.main()
