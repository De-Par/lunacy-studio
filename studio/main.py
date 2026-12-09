"""Запускает локальный сервис, системное меню и интерфейс Lunacy Studio

Платформенные окна, уведомления и защита от второго запуска вынесены в platforms
"""

import os
import sys
import logging
import logging.handlers
import socket
import threading

APP_DIR = (
    os.path.join(sys._MEIPASS, "studio")
    if getattr(sys, "frozen", False)
    else os.path.dirname(os.path.abspath(__file__))
)
sys.path.insert(0, os.path.dirname(APP_DIR))

from studio.store import Store, DATA_DIR  # noqa: E402
from studio.device import DeviceManager  # noqa: E402
from studio.platforms import api as platform_api, desktop  # noqa: E402
from studio.paths import IS_MACOS  # noqa: E402

KeyWatcher = platform_api.KeyWatcher
from studio.live import LiveEngine  # noqa: E402
from studio.application import Application  # noqa: E402
from studio.http import serve  # noqa: E402
from studio import autostart  # noqa: E402
from studio.version import VERSION  # noqa: E402

PORT = int(os.environ.get("LUNACY_STUDIO_PORT", "47800"))
URL = f"http://127.0.0.1:{PORT}/"


def is_running():
    s = socket.socket()
    try:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PORT)) == 0
    finally:
        s.close()


SESSION = os.path.join(
    DATA_DIR, "session.json"
)  # порт и токен запущенного сервиса: для --quit из установщика


QUIT_REFUSED = 2  # код выхода --quit: идет запись в клавиатуру, файлы менять нельзя


def request_shutdown():
    """--quit: попросить запущенную Studio закрыться (установщик делает так перед заменой файлов)
    Отказала, потому что идет запись, - код QUIT_REFUSED: установщик останавливается, пока ничего не удалено"""
    import json
    import urllib.error
    import urllib.request

    try:
        with open(SESSION, encoding="utf-8") as f:
            s = json.load(f)
        req = urllib.request.Request(
            f"http://127.0.0.1:{s['port']}/api/quit",
            data=b"{}",
            method="POST",
            headers={"X-Studio-Token": s["token"], "Content-Type": "application/json"},
        )
        urllib.request.urlopen(req, timeout=5).read()
    except urllib.error.HTTPError as e:
        if e.code == 400:
            sys.exit(QUIT_REFUSED)
        return  # чужая страница или старый токен - установщик закроет файлы сам
    except Exception:
        return  # не запущена
    desktop.wait_for_exit(s.get("pid", 0), is_running)


def remove_integrations():
    """--uninstall: перед удалением программы убрать то, что она сама прописала вне своей папки"""
    from studio import claude_hooks

    request_shutdown()
    try:
        claude_hooks.uninstall()  # иначе каждое событие Claude Code запускало бы curl в никуда
    except (ValueError, OSError):
        pass  # чужой файл настроек испорчен - не трогаем
    from studio import autostart

    autostart.cleanup()


def main():
    if "--smoke-test" in sys.argv:
        # Проверяем сборку без устройства, хуков, данных пользователя и окна интерфейса
        import json
        from pathlib import Path
        from lunacy import images

        for path in (
            "ui/index.html",
            "data/keyboard.json",
            "data/hotkeys/windows.json",
            "data/hotkeys/macos.json",
            "assets/graphics/pack.bin.gz",
        ):
            if not (Path(APP_DIR) / path).is_file():
                raise RuntimeError(f"в сборке нет {path}")
        if IS_MACOS:
            import certifi
            import ssl  # noqa: F401

            ssl.create_default_context(cafile=certifi.where())
        if not images.png(images.test_pattern()).startswith(b"\x89PNG"):
            raise RuntimeError("проверка картинок не прошла")
        print(json.dumps({"runtime": "ok", "platform": sys.platform, "version": VERSION}))
        return
    os.makedirs(DATA_DIR, exist_ok=True)
    if "--quit" in sys.argv:
        request_shutdown()
        return
    if "--uninstall" in sys.argv:
        remove_integrations()
        return
    # журнал с ротацией: 1 МБ × 3 файла, чтобы повторяющаяся ошибка не съела диск
    handler = logging.handlers.RotatingFileHandler(
        os.path.join(DATA_DIR, "studio.log"), maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    logging.basicConfig(
        level=logging.INFO,
        handlers=[handler],
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )
    if sys.stdout is None:  # Запуск без консоли через pythonw
        sys.stdout = sys.stderr = open(os.devnull, "w")
    if not desktop.single_instance(DATA_DIR, PORT, is_running):
        if "--no-browser" not in sys.argv:
            desktop.open_ui(URL)
        return
    if is_running():  # мы единственная Studio, значит порт занят чужой программой
        logging.error("порт %s занят другой программой", PORT)
        desktop.notify(
            f"Порт {PORT} занят другой программой, поэтому Lunacy Studio не может запуститься.\n\n"
            f"Закрой эту программу или перезагрузи компьютер. Журнал: {os.path.join(DATA_DIR, 'studio.log')}",
            error=True,
        )
        return
    store = Store()
    device_manager = DeviceManager()
    watcher = KeyWatcher()
    engine = LiveEngine(device_manager, store, watcher)
    tray_icon = None

    def shutdown(force=False):
        job = app.jobs.state if app else {}
        if not force and job.get("status") == "running":
            # обрыв посередине оставил бы клавиатуру записанной наполовину; ждем конца и выходим сами
            text = f"Сейчас идёт «{job.get('name')}». Lunacy Studio закроется сама, когда запись закончится."
            desktop.notify(text)

            def later():
                while app.jobs.state.get("status") == "running":
                    threading.Event().wait(0.5)
                shutdown(force=True)

            threading.Thread(target=later, daemon=True).start()
            return
        logging.info("выход")
        device_manager.stop()
        if tray_icon:
            tray_icon.close()
        else:
            os._exit(0)

    app = None
    app = Application(store, device_manager, engine, shutdown)

    def on_connect():
        if store.get("screen").get("auto_time"):
            try:
                app.screen.sync_time(wait=None)
            except Exception as e:
                logging.warning("синхронизация времени: %s", e)

    device_manager.on_connect.append(on_connect)
    if device_manager.connected:  # успела подключиться раньше, чем появился обработчик
        threading.Thread(target=on_connect, daemon=True).start()
    try:
        autostart.migrate()
    except OSError:
        logging.warning("не удалось обновить путь автозапуска")
    httpd = serve(app, PORT)
    logging.info("сервис запущен на %s", URL)
    try:
        import json

        with open(SESSION, "w", encoding="utf-8") as f:
            json.dump({"port": PORT, "token": httpd.token, "pid": os.getpid()}, f)
    except OSError:
        logging.warning("не записал session.json")

    icon = desktop.prepare_icon(APP_DIR, DATA_DIR)

    def toggle_hints():
        s = store.get("smart")
        s["hints"] = not s["hints"]
        store.set(s, "smart")

    tray_icon = desktop.Tray(
        icon,
        f"Lunacy Studio {VERSION}",
        [
            ("Открыть Lunacy Studio", lambda: desktop.open_ui(URL), None),
            ("Подсказчик горячих клавиш", toggle_hints, lambda: store.get("smart")["hints"]),
            ("", None, None),
            ("Выход", shutdown, None),
        ],
    )
    if "--no-browser" not in sys.argv:
        threading.Timer(0.5, lambda: desktop.open_ui(URL)).start()
    tray_icon.loop()
    device_manager.stop()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # под pythonw stderr некуда: без этого программа молча не запустится
        if "--smoke-test" in sys.argv:
            raise
        logging.exception("запуск")
        desktop.notify(
            f"Lunacy Studio не запустилась: {e}\n\nЖурнал: {os.path.join(DATA_DIR, 'studio.log')}",
            error=True,
        )
        sys.exit(1)
