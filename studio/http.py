"""Локальный HTTP-сервер, проверка запросов и раздача ресурсов интерфейса"""

import json
import logging
import os
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, quote
from lunacy import Refused
from . import library, graphics, slots
from .device import Offline, Busy, refused_text
from .library import FRAME_BYTES
from .paths import UI_DIR
from .routes import bind_routes

log = logging.getLogger(__name__)
FRAMES_LIMIT = 69 * FRAME_BYTES

SLOT_PNG = re.compile(r"^/api/screen/slot/([12])\.png$")
LIB_FILE = re.compile(r"^/api/library/([0-9a-f]{12})/(thumb\.png|frames\.bin)$")
PACK_PNG = re.compile(r"^/api/screen/pack/([0-9a-f]{6}|_sheet|_live)\.png$")
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".otf": "font/otf",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
    ".json": "application/json; charset=utf-8",
    ".webp": "image/webp",
    ".txt": "text/plain; charset=utf-8",
    ".jpg": "image/jpeg",
    ".gif": "image/gif",
}


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "LunacyStudio"

    def log_message(self, fmt, *a):
        pass

    def _host_ok(self):
        return self.headers.get("Host", "") in (
            f"127.0.0.1:{self.server.server_port}",
            f"localhost:{self.server.server_port}",
        )

    def _send(self, code, obj=None, body=None, ctype="application/json; charset=utf-8", extra=None):
        data = body if body is not None else json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "X-Frame-Options", "DENY"
        )  # страница с токеном не встраивается в чужой сайт
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        try:
            return self._get()
        except Exception as e:
            log.exception("GET %s", self.path)
            return self._send(500, {"error": f"внутренняя ошибка: {e}"})

    def _get(self):
        if not self._host_ok():
            return self._send(403, {"error": "host"})
        u = urlparse(self.path)
        path, q = u.path, parse_qs(u.query)
        if path in self.server.routes.get:
            return self._send(200, self.server.routes.get[path](q))
        if (
            path == "/api/profiles/export"
        ):  # данные пользователя: токен в заголовке или ?token= (для ссылки)
            token = self.headers.get("X-Studio-Token") or (q.get("token") or [""])[0]
            if not secrets.compare_digest(token.encode(), self.server.token.encode()):
                return self._send(403, {"error": "нет токена"})
            try:
                name, doc = self.server.application.profiles.export(q)
            except ValueError as e:
                return self._send(404, {"error": str(e)})
            data = json.dumps(doc, ensure_ascii=False, indent=1).encode()
            return self._send(
                200,
                body=data,
                ctype="application/json; charset=utf-8",
                extra={
                    "Content-Disposition": 'attachment; filename="profile.json"; '
                    f"filename*=UTF-8''{quote(name + '.json')}"
                },
            )
        m = SLOT_PNG.match(path)
        if m:
            f = slots.png_path(int(m.group(1)))
            if not os.path.isfile(f):
                return self._send(404, {"error": "в этот слот отсюда ещё не заливали"})
            with open(f, "rb") as fh:
                return self._send(200, body=fh.read(), ctype="image/png")
        m = LIB_FILE.match(path)
        if m:
            f = library.file(m.group(1), m.group(2))
            if not os.path.isfile(f):
                return self._send(404, {"error": "нет такого видео в библиотеке"})
            with open(f, "rb") as fh:
                return self._send(
                    200,
                    body=fh.read(),
                    ctype="image/png" if f.endswith(".png") else "application/octet-stream",
                )
        m = PACK_PNG.match(path)
        if m:
            f = os.path.join(graphics.PREVIEW, m.group(1) + ".png")
            if not os.path.isfile(f):
                return self._send(
                    404,
                    {"error": "этой картинки в наборе нет: пересобери набор (tools/build_pack.py)"},
                )
            with open(f, "rb") as fh:
                return self._send(200, body=fh.read(), ctype="image/png")
        if path == "/":
            path = "/index.html"
        f = os.path.normpath(os.path.join(UI_DIR, path.lstrip("/")))
        if os.path.commonpath((UI_DIR, f)) != UI_DIR or not os.path.isfile(f):
            return self._send(404, {"error": "нет такого файла"})
        with open(f, "rb") as resource:
            data = resource.read()
        if f == os.path.join(UI_DIR, "index.html"):
            data = data.replace(b"__TOKEN__", self.server.token.encode())
        self._send(
            200, body=data, ctype=TYPES.get(os.path.splitext(f)[1], "application/octet-stream")
        )

    def do_POST(self):
        if not self._host_ok():
            return self._send(403, {"error": "host"})
        path = urlparse(self.path).path
        try:
            n = int(self.headers.get("Content-Length", 0))
        except ValueError:
            n = -1
        limit = (
            64 * 1024
            if path == "/api/claude"
            else 30 * 1024 * 1024
            if path == "/api/screen/upload"
            else FRAMES_LIMIT
            if path in ("/api/screen/upload_frames", "/api/library/save")
            else 2 * 1024 * 1024
        )
        if not 0 <= n <= limit:
            self.close_connection = True
            if (
                path == "/api/claude"
            ):  # хук шлет пару килобайт; большее не читаем и Claude Code не ругаем
                return self._send(200, {"ok": True, "ignored": True})
            return self._send(
                413,
                {"error": "запрос слишком большой" if n > limit else "неверная длина запроса"},
            )
        if path != "/api/claude" and self.headers.get("X-Studio-Token") != self.server.token:
            self.close_connection = True  # без токена тело даже не читаем
            return self._send(403, {"error": "нет токена"})
        body = self.rfile.read(n) if n else b""
        try:
            if (
                path == "/api/claude"
            ):  # хуки Claude Code: без токена, умеет только мигать подсветкой
                # JSON заставляет браузер спросить разрешение (OPTIONS - отказ): чужой сайт сюда не достучится
                if (
                    self.headers.get("Content-Type", "").split(";")[0].strip().lower()
                    != "application/json"
                ):
                    return self._send(200, {"ok": True, "ignored": True})
                try:
                    payload = json.loads(body or b"{}")
                except ValueError:
                    return self._send(200, {"ok": True, "ignored": True})
                return self._send(200, self.server.routes.post[path](payload))
            if path in self.server.routes.binary:
                return self._send(200, self.server.routes.binary[path](body, self.headers))
            fn = self.server.routes.post.get(path)
            if not fn:
                return self._send(404, {"error": "нет такого метода"})
            return self._send(200, fn(json.loads(body or b"{}")))
        except Offline as e:
            return self._send(503, {"error": str(e)})
        except Busy as e:
            return self._send(409, {"error": str(e)})
        except Refused as e:
            return self._send(409, {"error": refused_text(e)})
        except KeyError as e:
            return self._send(400, {"error": f"в запросе нет поля {e}"})
        except (TypeError, AttributeError) as e:
            log.warning("POST %s: %r", path, e)
            return self._send(
                400, {"error": f"неверный формат запроса или внутренняя ошибка ({e})"}
            )
        except (ValueError, AssertionError, RuntimeError) as e:
            return self._send(400, {"error": str(e) or "неверный запрос"})
        except Exception as e:
            log.exception("POST %s", path)
            return self._send(500, {"error": f"внутренняя ошибка: {e}"})


class LocalServer(ThreadingHTTPServer):
    allow_reuse_address = False

    def __init__(self, application, port):
        self.application = application
        self.routes = bind_routes(application)
        self.token = secrets.token_urlsafe(24)
        super().__init__(("127.0.0.1", port), RequestHandler)


def serve(application, port):
    server = LocalServer(application, port)
    threading.Thread(target=server.serve_forever, name="http", daemon=True).start()
    return server
