"""Lunacy Studio: фоновый сервис + веб-интерфейс http://127.0.0.1:47800.
Установленная программа запускается через LunacyStudio.exe; из исходников — pythonw -I studio\\main.py
(без окна консоли; значок появится в трее). Интерфейс открывается отдельным окном Edge в режиме приложения."""
import os, sys, logging, logging.handlers, webbrowser, socket, threading, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from studio.store import Store, DIR                      # noqa: E402
from studio.device import DeviceManager                  # noqa: E402
from studio.winapi import KeyWatcher                     # noqa: E402
from studio.live import LiveEngine                       # noqa: E402
from studio import server, tray                          # noqa: E402

URL = f"http://127.0.0.1:{server.PORT}/"


def window_rect():
    """Окно по центру рабочей области экрана (без панели задач): ~85 % ширины и 88 % высоты, не больше 1600×1000.
    Без явной позиции Edge ставил окно приложения куда придётся — например, в левую половину экрана."""
    import ctypes, ctypes.wintypes as wt
    r = wt.RECT()
    if not ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0):   # SPI_GETWORKAREA
        return 1440, 920, 80, 60
    # рабочая область и SetWindowPos — в одних координатах этого процесса, масштаб экрана учитывать не нужно
    aw, ah = r.right - r.left, r.bottom - r.top
    w, h = int(min(1600, aw * 0.85)), int(min(1000, ah * 0.88))
    return w, h, r.left + (aw - w) // 2, r.top + (ah - h) // 2


def _studio_windows():
    """Видимые окна верхнего уровня с «Lunacy Studio» в заголовке: {hwnd}."""
    import ctypes, ctypes.wintypes as wt
    u, out = ctypes.windll.user32, set()

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def cb(h, _):
        n = u.GetWindowTextLengthW(h)
        if n and u.IsWindowVisible(h):
            b = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(h, b, n + 1)
            if "Lunacy Studio" in b.value:
                out.add(h)
        return True
    u.EnumWindows(cb, 0)
    return out


def _place_new_window(before, rect):
    """Edge восстанавливает окно приложения там, где оно было в прошлый раз (часто прилипшим к половине экрана),
    и не слушает --window-position. Поэтому новое окно Studio ставим по центру сами. Чужие и уже открытые окна
    не трогаем: только то, что появилось после запуска."""
    import ctypes, time
    u = ctypes.windll.user32
    x, y, w, h = rect
    for _ in range(40):                                     # до 10 с: Edge может стартовать не сразу
        time.sleep(0.25)
        new = _studio_windows() - before
        if new:
            hwnd = new.pop()
            u.ShowWindow(hwnd, 9)                           # SW_RESTORE: снять прилипание и развёрнутость
            u.SetWindowPos(hwnd, None, x, y, w, h, 0x0004 | 0x0010)   # SWP_NOZORDER | SWP_NOACTIVATE
            return


def open_ui():
    """Окно программы: Edge в режиме приложения (без вкладок и адресной строки), если его нет — браузер по умолчанию."""
    roots = [os.environ.get(v) for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    for exe in [os.path.join(r, "Microsoft", "Edge", "Application", "msedge.exe") for r in roots if r]:
        if os.path.isfile(exe):
            try:
                w, h, x, y = window_rect()
                before = _studio_windows()
                subprocess.Popen([exe, f"--app={URL}", f"--window-size={w},{h}", f"--window-position={x},{y}"], close_fds=True)
                threading.Thread(target=_place_new_window, args=(before, (x, y, w, h)), daemon=True).start()
                return
            except OSError:
                break
    webbrowser.open(URL)


def already_running():
    s = socket.socket()
    try:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", server.PORT)) == 0
    finally:
        s.close()


SESSION = os.path.join(DIR, "session.json")    # порт и токен запущенного сервиса: для --quit из установщика


QUIT_REFUSED = 2                                # код выхода --quit: идёт запись в клавиатуру, файлы менять нельзя


def quit_running():
    """--quit: попросить запущенную Studio закрыться (установщик делает так перед заменой файлов).
    Отказала, потому что идёт запись, — код QUIT_REFUSED: установщик останавливается, пока ничего не удалено."""
    import ctypes, json, urllib.error, urllib.request
    try:
        with open(SESSION, encoding="utf-8") as f:
            s = json.load(f)
        req = urllib.request.Request(f"http://127.0.0.1:{s['port']}/api/quit", data=b"{}", method="POST",
                                     headers={"X-Studio-Token": s["token"], "Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=5).read()
    except urllib.error.HTTPError as e:
        if e.code == 400:
            sys.exit(QUIT_REFUSED)
        return                                  # чужая страница или старый токен — установщик закроет файлы сам
    except Exception:
        return                                  # не запущена
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = ctypes.c_void_p
    k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    h = k.OpenProcess(0x100000, False, s.get("pid", 0))   # SYNCHRONIZE: ждём выхода процесса, он держит файлы программы
    if h:
        k.WaitForSingleObject(h, 10000)
        return
    for _ in range(40):                         # процесс не открылся — хотя бы порт
        if not already_running():
            return
        threading.Event().wait(0.25)


def uninstall_cleanup():
    """--uninstall: перед удалением программы убрать то, что она сама прописала вне своей папки."""
    from studio import claude_hooks
    quit_running()
    try:
        claude_hooks.uninstall()                # иначе каждое событие Claude Code запускало бы curl в никуда
    except (ValueError, OSError):
        pass                                    # чужой файл настроек испорчен — не трогаем
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, server.RUN_KEY, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            if os.path.dirname(HERE).lower() in winreg.QueryValueEx(k, "LunacyStudio")[0].lower():
                winreg.DeleteValue(k, "LunacyStudio")
    except OSError:
        pass


def single_instance():
    """Именованный мьютекс на порт: двойной щелчок и автозапуск не поднимут вторую копию со вторым хуком клавиатуры.
    -> True, если эта копия главная. После --quit старая копия ещё секунду выходит: подождём её, а не молча закроемся."""
    import ctypes, ctypes.wintypes as wt, time
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = wt.HANDLE
    k.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
    k.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
    k.WaitForSingleObject.restype = wt.DWORD
    h = k.CreateMutexW(None, False, f"Local\\LunacyStudio-{server.PORT}")
    if not h:
        return True                             # без мьютекса работаем как раньше: второй запуск остановит порт
    end = time.monotonic() + 8
    while time.monotonic() < end:
        if k.WaitForSingleObject(h, 250) in (0, 0x80):   # WAIT_OBJECT_0, WAIT_ABANDONED: упавшая копия
            return True
        if already_running():
            return False
    return False


def fatal(text):
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, text, "Lunacy Studio", 0x10)


def main():
    os.makedirs(DIR, exist_ok=True)
    if "--quit" in sys.argv:
        quit_running()
        return
    if "--uninstall" in sys.argv:
        uninstall_cleanup()
        return
    # журнал с ротацией: 1 МБ × 3 файла, чтобы повторяющаяся ошибка не съела диск
    handler = logging.handlers.RotatingFileHandler(os.path.join(DIR, "studio.log"), maxBytes=1_000_000, backupCount=3,
                                                   encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler], format="%(asctime)s %(name)s %(levelname)s %(message)s")
    if sys.stdout is None:                                  # pythonw
        sys.stdout = sys.stderr = open(os.devnull, "w")
    if not single_instance():
        if "--no-browser" not in sys.argv:
            open_ui()
        return
    if already_running():                       # мы единственная Studio, значит порт занят чужой программой
        logging.error("порт %s занят другой программой", server.PORT)
        fatal(f"Порт {server.PORT} занят другой программой, поэтому Lunacy Studio не может запуститься.\n\n"
              f"Закрой эту программу или перезагрузи компьютер. Журнал: {os.path.join(DIR, 'studio.log')}")
        return
    store = Store()
    dm = DeviceManager()
    watcher = KeyWatcher()
    engine = LiveEngine(dm, store, watcher)
    t = None

    def quit_app(force=False):
        job = app.job.state if app else {}
        if not force and job.get("status") == "running":
            # обрыв посередине оставил бы клавиатуру записанной наполовину; ждём конца и выходим сами
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, f"Сейчас идёт «{job.get('name')}». Lunacy Studio закроется сама, "
                                             "когда запись закончится.", "Lunacy Studio", 0x40)
            def later():
                while app.job.state.get("status") == "running":
                    threading.Event().wait(0.5)
                quit_app(force=True)
            threading.Thread(target=later, daemon=True).start()
            return
        logging.info("выход")
        dm.stop()
        if t:
            t.close()
        else:
            os._exit(0)

    app = None
    app = server.App(store, dm, engine, watcher, quit_app)

    def on_connect():
        if store.get("screen").get("auto_time"):
            try:
                app.sync_time(wait=None)     # при подключении ждём, если клавиатура занята
            except Exception as e:
                logging.warning("синхронизация времени: %s", e)
    dm.on_connect.append(on_connect)
    if dm.connected:                            # успела подключиться раньше, чем появился обработчик
        threading.Thread(target=on_connect, daemon=True).start()
    try:
        app.migrate_autostart()
    except OSError:
        logging.warning("не удалось обновить путь автозапуска")
    server.serve(app)
    logging.info("сервис запущен на %s", URL)
    try:
        import json
        with open(SESSION, "w", encoding="utf-8") as f:
            json.dump({"port": server.PORT, "token": server.TOKEN, "pid": os.getpid()}, f)
    except OSError:
        logging.warning("не записал session.json")

    icon = os.path.join(HERE, "assets", "icon.ico")       # иконка программы (packaging/icon.ico)
    if not os.path.isfile(icon):
        icon = os.path.join(DIR, "icon.ico")
        tray.make_icon(icon)

    def toggle_hints():
        s = store.get("smart"); s["hints"] = not s["hints"]; store.set(s, "smart")

    from studio.version import VERSION
    t = tray.Tray(icon, f"Lunacy Studio {VERSION}", [
        ("Открыть Lunacy Studio", open_ui, None),
        ("Подсказчик горячих клавиш", toggle_hints, lambda: store.get("smart")["hints"]),
        ("", None, None),
        ("Выход", quit_app, None),
    ])
    if "--no-browser" not in sys.argv:
        threading.Timer(0.5, open_ui).start()
    t.loop()
    dm.stop()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:                      # под pythonw stderr некуда: без этого программа молча не запустится
        logging.exception("запуск")
        fatal(f"Lunacy Studio не запустилась: {e}\n\nЖурнал: {os.path.join(DIR, 'studio.log')}")
        sys.exit(1)
