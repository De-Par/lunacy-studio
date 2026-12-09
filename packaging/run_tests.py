"""Запускает все тесты Windows и macOS на заглушках и временных данных"""

import os
import pathlib
import platform
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
STARTUP_TIMEOUT = 60
SUITE_TIMEOUT = 180
# -I игнорирует PYTHONUTF8, поэтому кодировку задаем в командной строке
PYTHON = (
    ["/usr/bin/arch", "-" + platform.machine(), sys.executable]
    if sys.platform == "darwin"
    else [sys.executable]
) + ["-I", "-X", "utf8"]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    failures = []
    with tempfile.TemporaryDirectory(prefix="lunacy-tests-") as tmp:
        env = dict(os.environ, LUNACY_NO_UPDATE="1", LUNACY_DATA_DIR=tmp)
        env.pop("LUNACY_ALLOW_REAL", None)
        env.pop("LUNACY_NO_DEVICE", None)  # В заглушке DeviceManager открывает только FakeKeyboard

        def step(name):
            print(f"== {name}", flush=True)
            cmd = ["node", "tests/" + name] if name.endswith(".mjs") else PYTHON + ["tests/" + name]
            try:
                result = subprocess.run(cmd, cwd=ROOT, env=env, timeout=SUITE_TIMEOUT)
            except subprocess.TimeoutExpired:
                print(f"FAILED: {name} - таймаут {SUITE_TIMEOUT} с", flush=True)
                failures.append(name)
                return
            if result.returncode:
                failures.append(name)

        for name in (
            "test_runner.py",
            "test_profile_store.py",
            "test_screen_graphics.py",
            "test_live_screen.py",
            "test_lighting_modes.py",
            "test_http_server.py",
            "test_macro_shortcuts.py",
            "test_platform_backends.py",
            "test_ui_drafts.mjs",
            "test_screen_plan.mjs",
        ):
            step(name)

        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        env["STUDIO_URL"] = url
        with open(os.path.join(tmp, "stub.log"), "w+", encoding="utf-8") as log:
            stub = subprocess.Popen(
                PYTHON + ["tests/stub_server.py", "--port", str(port), "--block-delay", "0.01"],
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            try:
                deadline = time.monotonic() + STARTUP_TIMEOUT
                while time.monotonic() < deadline:
                    if stub.poll() is not None:
                        raise RuntimeError(f"stub exited before it was ready: {stub.returncode}")
                    try:
                        with urllib.request.urlopen(url + "/", timeout=1):
                            break
                    except OSError:
                        time.sleep(0.25)
                else:
                    raise RuntimeError(f"stub startup timeout: {STARTUP_TIMEOUT} s")
                step("test_api.py")
                step("test_media_library.py")
            except Exception:
                log.flush()
                log.seek(0)
                print(log.read())
                raise
            finally:
                stub.terminate()
                try:
                    stub.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    stub.kill()
                    stub.wait()
    print("FAILED: " + ", ".join(failures) if failures else "all tests passed")
    return bool(failures)


if __name__ == "__main__":
    sys.exit(main())
