"""Окно приложения, один экземпляр и уведомления рабочего стола Windows"""

import ctypes
import os
import subprocess
import threading
import webbrowser

from .tray import Tray as Tray, make_icon


def _window_rect():
    """Окно по центру рабочей области экрана (без панели задач): ~85 % ширины и 88 % высоты, не больше 1600×1000
    Без явной позиции Edge ставил окно приложения куда придется - например, в левую половину экрана"""
    import ctypes
    import ctypes.wintypes as wt

    r = wt.RECT()
    if not ctypes.windll.user32.SystemParametersInfoW(
        0x30, 0, ctypes.byref(r), 0
    ):  # Получаем рабочую область: SPI_GETWORKAREA
        return 1440, 920, 80, 60
    # рабочая область и SetWindowPos - в одних координатах этого процесса, масштаб экрана учитывать не нужно
    aw, ah = r.right - r.left, r.bottom - r.top
    w, h = int(min(1600, aw * 0.85)), int(min(1000, ah * 0.88))
    return w, h, r.left + (aw - w) // 2, r.top + (ah - h) // 2


def _find_studio_windows():
    """Видимые окна верхнего уровня с «Lunacy Studio» в заголовке: {hwnd}"""
    import ctypes
    import ctypes.wintypes as wt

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


def _center_new_window(before, rect):
    """Edge восстанавливает окно приложения там, где оно было в прошлый раз (часто прилипшим к половине экрана),
    и не слушает --window-position. Поэтому новое окно Studio ставим по центру сами. Чужие и уже открытые окна
    не трогаем: только то, что появилось после запуска"""
    import ctypes
    import time

    u = ctypes.windll.user32
    x, y, w, h = rect
    for _ in range(40):  # до 10 с: Edge может стартовать не сразу
        time.sleep(0.25)
        new = _find_studio_windows() - before
        if new:
            hwnd = new.pop()
            u.ShowWindow(hwnd, 9)  # SW_RESTORE: снять прилипание и развернутость
            u.SetWindowPos(
                hwnd, None, x, y, w, h, 0x0004 | 0x0010
            )  # Сохраняем порядок окон и фокус: SWP_NOZORDER | SWP_NOACTIVATE
            return


def open_ui(url):
    """Окно программы: Edge в режиме приложения (без вкладок и адресной строки), если его нет - браузер по умолчанию"""
    roots = [os.environ.get(v) for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    for exe in [
        os.path.join(r, "Microsoft", "Edge", "Application", "msedge.exe") for r in roots if r
    ]:
        if os.path.isfile(exe):
            try:
                w, h, x, y = _window_rect()
                before = _find_studio_windows()
                subprocess.Popen(
                    [exe, f"--app={url}", f"--window-size={w},{h}", f"--window-position={x},{y}"],
                    close_fds=True,
                )
                threading.Thread(
                    target=_center_new_window, args=(before, (x, y, w, h)), daemon=True
                ).start()
                return
            except OSError:
                break
    webbrowser.open(url)


def single_instance(directory, port, is_running):
    """Именованный мьютекс на порт: двойной щелчок и автозапуск не поднимут вторую копию со вторым хуком клавиатуры
    -> True, если эта копия главная. После --quit старая копия еще секунду выходит: подождем ее, а не молча закроемся"""
    import ctypes
    import ctypes.wintypes as wt
    import time

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = wt.HANDLE
    k.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
    k.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
    k.WaitForSingleObject.restype = wt.DWORD
    h = k.CreateMutexW(None, False, f"Local\\LunacyStudio-{port}")
    if not h:
        return True  # без мьютекса работаем как раньше: второй запуск остановит порт
    end = time.monotonic() + 8
    while time.monotonic() < end:
        if k.WaitForSingleObject(h, 250) in (
            0,
            0x80,
        ):  # WAIT_OBJECT_0, WAIT_ABANDONED: упавшая копия
            return True
        if is_running():
            return False
    return False


def wait_for_exit(pid, is_running):
    """Ожидает завершения процесса, чтобы установщик мог заменить файлы"""
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = ctypes.c_void_p
    k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    h = k.OpenProcess(
        0x100000, False, pid
    )  # SYNCHRONIZE: ждем выхода процесса, он держит файлы программы
    if h:
        try:
            k.WaitForSingleObject(h, 10000)
        finally:
            k.CloseHandle(ctypes.c_void_p(h))
        return
    for _ in range(40):  # процесс не открылся - хотя бы порт
        if not is_running():
            return
        threading.Event().wait(0.25)


def notify(text, error=False):
    """Показывает сообщение через системное окно Windows"""
    ctypes.windll.user32.MessageBoxW(None, text, "Lunacy Studio", 0x10 if error else 0x40)


def prepare_icon(resource_dir, data_dir):
    """Возвращает иконку из ресурсов или создает запасную в каталоге данных"""
    icon = os.path.join(resource_dir, "assets", "icon.ico")
    if not os.path.isfile(icon):
        icon = os.path.join(data_dir, "icon.ico")
        make_icon(icon)
    return icon
