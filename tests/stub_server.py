"""Lunacy Studio на заглушке клавиатуры (tests/fake_keyboard.py): настоящий сервер и интерфейс, профиль и слоты во
временной папке, журнал записей графики - тоже. В клавиатуру и в профиль пользователя ничего не пишет; рядом может
работать настоящая Studio на 47800

python -I tests/stub_server.py [--port 47801] [--block-delay 0.15]
Затем интерфейс на http://127.0.0.1:47801/, а сквозной тест так: set STUDIO_URL=http://127.0.0.1:47801 и python -I tests/test_api.py"""

import os
import sys
import tempfile
import argparse
import threading
import logging
import faulthandler

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [TESTS_DIR, os.path.dirname(TESTS_DIR)]


def start(port=47801, block_delay=0.002):
    """Поднять сервис в этом процессе. -> (app, httpd, временная папка)"""
    tmp = tempfile.mkdtemp(prefix="studio-stub-")
    os.environ["APPDATA"] = tmp  # store.DATA_DIR считается при импорте - до него
    os.environ["LUNACY_DATA_DIR"] = os.path.join(tmp, "LunacyStudio")
    os.environ["LUNACY_NO_UPDATE"] = "1"  # заглушка не ходит на GitHub
    logging.basicConfig(
        filename=os.path.join(tmp, "studio.log"),
        level=logging.INFO,
        encoding="utf-8",
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )
    import fake_keyboard
    from studio import device, graphics
    from studio.application import Application
    from studio.http import serve
    from studio.store import Store
    from fake_key_watcher import KeyWatcher
    from studio.live import LiveEngine

    fake_keyboard.FakeKeyboard.block_delay = block_delay
    device.Keyboard = fake_keyboard.FakeKeyboard
    graphics.GRAPHICS_RUNS_DIR = os.path.join(
        tmp, "runs"
    )  # фиктивная запись не должна попасть в журнал пользователя
    store = Store()
    dm = device.DeviceManager()
    watcher = KeyWatcher()
    engine = LiveEngine(dm, store, watcher)
    httpd = None
    app = Application(store, dm, engine, lambda: threading.Thread(target=httpd.shutdown).start())
    # Маршрут существует только в процессе заглушки
    httpd = serve(app, port)
    httpd.routes.post["/api/test/key"] = watcher.set_key
    return app, httpd, tmp


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=47801)
    ap.add_argument(
        "--block-delay", type=float, default=0.15, help="секунд на блок экрана (железо: 0.15)"
    )
    a = ap.parse_args()
    faulthandler.dump_traceback_later(30, repeat=True)
    try:
        app, httpd, tmp = start(a.port, a.block_delay)
        print(f"заглушка: http://127.0.0.1:{httpd.server_port}/  данные: {tmp}", flush=True)
    finally:
        faulthandler.cancel_dump_traceback_later()
    threading.Event().wait()
