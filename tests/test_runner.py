"""Проверяет UTF-8 в изолированных тестах и запуск заглушки с однобайтной кодировкой вывода"""

import http.client
import json
import os
from pathlib import Path
import runpy
import socket
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
RUNNER = runpy.run_path(str(ROOT / "packaging/run_tests.py"))
PYTHON = RUNNER["PYTHON"]
STARTUP_TIMEOUT = RUNNER["STARTUP_TIMEOUT"]


class TestRunnerTests(unittest.TestCase):
    def test_isolated_python_uses_utf8_for_both_output_streams(self):
        code = (
            "import json, sys; "
            "print(json.dumps({'isolated': sys.flags.isolated, 'utf8': sys.flags.utf8_mode, "
            "'stdout': sys.stdout.encoding, 'stderr': sys.stderr.encoding})); "
            "print('проверка UTF-8'); print('ошибка UTF-8', file=sys.stderr)"
        )
        result = subprocess.run(
            PYTHON + ["-c", code],
            env=dict(os.environ, PYTHONUTF8="0", PYTHONIOENCODING="cp1252"),
            capture_output=True,
            encoding="utf-8",
            check=True,
            timeout=10,
        )
        lines = result.stdout.splitlines()
        self.assertEqual(
            json.loads(lines[0]),
            {"isolated": 1, "utf8": 1, "stdout": "utf-8", "stderr": "utf-8"},
        )
        self.assertEqual(lines[1], "проверка UTF-8")
        self.assertEqual(result.stderr.strip(), "ошибка UTF-8")

    def test_stub_starts_with_cp1252_output(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        code = (
            "import runpy, sys; "
            "sys.stdout.reconfigure(encoding='cp1252'); "
            "sys.stderr.reconfigure(encoding='cp1252'); "
            "sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"
        )
        with tempfile.TemporaryDirectory(prefix="lunacy-runner-") as temporary:
            log_path = Path(temporary) / "stub.log"
            with log_path.open("wb") as log:
                process = subprocess.Popen(
                    PYTHON + ["-c", code, str(ROOT / "tests/stub_server.py"), "--port", str(port)],
                    cwd=ROOT,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                )
                try:
                    deadline = time.monotonic() + STARTUP_TIMEOUT
                    while time.monotonic() < deadline:
                        output = log_path.read_text(encoding="utf-8")
                        if "заглушка: http://127.0.0.1:" in output:
                            break
                        if process.poll() is not None:
                            self.fail(f"заглушка завершилась: {process.returncode}\n{output}")
                        time.sleep(0.05)
                    else:
                        self.fail(f"заглушка не запустилась за {STARTUP_TIMEOUT} с\n{output}")
                    self.assertIn("данные:", output)
                    self.assertNotIn("UnicodeEncodeError", output)
                    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                    try:
                        connection.request("GET", "/api/status")
                        response = connection.getresponse()
                        self.assertEqual(response.status, 200)
                        self.assertTrue(json.loads(response.read())["connected"])
                    finally:
                        connection.close()
                finally:
                    if process.poll() is None:
                        process.terminate()
                        try:
                            process.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait()


if __name__ == "__main__":
    unittest.main()
