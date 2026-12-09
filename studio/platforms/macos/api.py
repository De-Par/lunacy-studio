"""Системный API macOS через Quartz и AppKit

Коды VK служат общими идентификаторами клавиш для переносимых профилей
Отсутствие разрешений отключает зависимые функции, но не USB и интерфейс
"""

import ctypes
import logging
import threading
import time
import zlib

import AppKit
import Quartz as Q
import objc

from ... import keys as K

log = logging.getLogger("studio.mac")
INJECTED = 0x4C554E41  # Помечаем свои события Quartz для защиты от повторного перехвата
# Соответствие USB HID и кодов Apple по физическим позициям, независимо от раскладки
HID_TO_MAC = dict(
    zip(
        range(0x04, 0x1E),
        (
            0,
            11,
            8,
            2,
            14,
            3,
            5,
            4,
            34,
            38,
            40,
            37,
            46,
            45,
            31,
            35,
            12,
            15,
            1,
            17,
            32,
            9,
            13,
            7,
            16,
            6,
        ),
    )
)
HID_TO_MAC.update(dict(zip(range(0x1E, 0x28), (18, 19, 20, 21, 23, 22, 26, 28, 25, 29))))
HID_TO_MAC.update(
    {
        0x28: 36,
        0x29: 53,
        0x2A: 51,
        0x2B: 48,
        0x2C: 49,
        0x2D: 27,
        0x2E: 24,
        0x2F: 33,
        0x30: 30,
        0x31: 42,
        0x33: 41,
        0x34: 39,
        0x35: 50,
        0x36: 43,
        0x37: 47,
        0x38: 44,
        0x39: 57,
        0x46: 105,
        0x47: 107,
        0x48: 113,
        0x49: 114,
        0x4A: 115,
        0x4B: 116,
        0x4C: 117,
        0x4D: 119,
        0x4E: 121,
        0x4F: 124,
        0x50: 123,
        0x51: 125,
        0x52: 126,
        0x53: 71,
        0x54: 75,
        0x55: 67,
        0x56: 78,
        0x57: 69,
        0x58: 76,
        0x59: 83,
        0x5A: 84,
        0x5B: 85,
        0x5C: 86,
        0x5D: 87,
        0x5E: 88,
        0x5F: 89,
        0x60: 91,
        0x61: 92,
        0x62: 82,
        0x63: 65,
        0xE0: 59,
        0xE1: 56,
        0xE2: 58,
        0xE3: 55,
        0xE4: 62,
        0xE5: 60,
        0xE6: 61,
        0xE7: 54,
    }
)
HID_TO_MAC.update(
    dict(zip(range(0x3A, 0x46), (122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111)))
)
MAC_TO_VK = {mac: K.HID_TO_VK[hid] for hid, mac in HID_TO_MAC.items() if hid in K.HID_TO_VK}
VK_TO_MAC = {
    vk: HID_TO_MAC[hid] for hid, vk in K.HID_TO_VK.items() if hid in HID_TO_MAC and hid != 0x58
}
MODS = {vk: name for name, vks in K.MOD_VK.items() for vk in vks}
MOD_FLAGS = {
    "ctrl": Q.kCGEventFlagMaskControl,
    "shift": Q.kCGEventFlagMaskShift,
    "alt": Q.kCGEventFlagMaskAlternate,
    "win": Q.kCGEventFlagMaskCommand,
}
# Маски левой и правой сторон из IOKit/hidsystem/IOLLEvent.h
MOD_SIDE_FLAGS = {
    0xA2: 0x0001,
    0xA3: 0x2000,
    0xA0: 0x0002,
    0xA1: 0x0004,
    0xA4: 0x0020,
    0xA5: 0x0040,
    0x5B: 0x0008,
    0x5C: 0x0010,
}


def modifier_keys(flags):
    """Только модификаторы: стороны из флагов устройства, общая маска для удаленного ввода"""
    held = {
        vk for vk, mask in MOD_SIDE_FLAGS.items() if flags & mask and flags & MOD_FLAGS[MODS[vk]]
    }
    for name, mask in MOD_FLAGS.items():
        if flags & mask and not any(MODS[vk] == name for vk in held):
            held.add(K.MOD_VK[name][0])
    return held


_ax = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
_ax.AXIsProcessTrusted.restype = ctypes.c_bool


def accessibility_allowed():
    return bool(_ax.AXIsProcessTrusted())


def permissions():
    return {
        "accessibility": accessibility_allowed(),
        "input_monitoring": bool(Q.CGPreflightListenEventAccess()),
        "screen_capture": bool(Q.CGPreflightScreenCaptureAccess()),
    }


def key_pressed(vk):
    # Общие коды модификаторов нужны только для ожидания отпускания перед макросом
    generic = {0x11: "ctrl", 0x10: "shift", 0x12: "alt"}.get(vk)
    if generic:
        return any(key_pressed(v) for v in K.MOD_VK[generic][:2])
    code = VK_TO_MAC.get(vk)
    return code is not None and bool(
        Q.CGEventSourceKeyState(Q.kCGEventSourceStateCombinedSessionState, code)
    )


class KeyWatcher:
    def __init__(self, start=True):
        self.held, self._down, self._eaten = set(), set(), set()
        self._state_lock = threading.RLock()
        self.mods_since, self.other_pressed = 0.0, False
        self.counting, self.counts = False, {}
        self._counts_lock = threading.Lock()
        self.on_key = self.on_combo = None
        self.minutes, self.today, self.day = {}, 0, time.strftime("%Y-%m-%d")
        self.tap = None
        if start:
            threading.Thread(target=self._loop, name="keytap", daemon=True).start()

    def mods(self):
        # Флаги сессии доступны без перехвата обычных клавиш и восстанавливают пропущенные события
        with self._state_lock:
            flags = int(Q.CGEventSourceFlagsState(Q.kCGEventSourceStateCombinedSessionState))
            held = modifier_keys(flags)
            old = frozenset(MODS[v] for v in self.held)
            current = frozenset(MODS[v] for v in held)
            if old != current:
                self.mods_since, self.other_pressed = time.monotonic(), False
            self.held = held
            return current

    def handle(self, vk, down, injected=False):
        """Возвращает True для перехвата сочетания макроса с общими кодами профиля"""
        with self._state_lock:
            return self._handle(vk, down, injected)

    def idle_seconds(self):
        """Время без ввода с любой клавиатуры, доступное без разрешения на перехват"""
        if self.mods():
            return 0.0
        return max(
            0.0,
            min(
                Q.CGEventSourceSecondsSinceLastEventType(Q.kCGEventSourceStateHIDSystemState, kind)
                for kind in (Q.kCGEventKeyDown, Q.kCGEventKeyUp, Q.kCGEventFlagsChanged)
            ),
        )

    def _handle(self, vk, down, injected):
        if injected:
            return False
        if vk in MODS:
            previous = {MODS[key] for key in self.held}
            if down:
                self.held.add(vk)
            else:
                self.held.discard(vk)
            if previous != {MODS[key] for key in self.held}:
                self.mods_since, self.other_pressed = time.monotonic(), False
        elif down and self.held:
            self.other_pressed = True
            if self.on_combo and self.on_combo(vk, self.mods()):
                self._eaten.add(vk)
                return True
        if vk in self._eaten and not down:
            self._eaten.discard(vk)
            return True
        if not down:
            self._down.discard(vk)
            return False
        if vk not in self._down:
            self._down.add(vk)
            minute = int(time.time() // 60)
            self.minutes[minute] = self.minutes.get(minute, 0) + 1
            self.minutes = {m: n for m, n in self.minutes.items() if m >= minute - 60}
            day = time.strftime("%Y-%m-%d")
            if day != self.day:
                self.day, self.today = day, 0
            self.today += 1
        if self.counting:
            with self._counts_lock:
                self.counts[vk] = self.counts.get(vk, 0) + 1
        if self.on_key:
            self.on_key(vk)
        return False

    def _callback(self, proxy, kind, event, context):
        try:
            if kind in (Q.kCGEventTapDisabledByTimeout, Q.kCGEventTapDisabledByUserInput):
                Q.CGEventTapEnable(self.tap, True)
                return event
            if Q.CGEventGetIntegerValueField(event, Q.kCGEventSourceUserData) == INJECTED:
                return event
            code = Q.CGEventGetIntegerValueField(event, Q.kCGKeyboardEventKeycode)
            vk = MAC_TO_VK.get(code)
            if vk is None:
                return event
            down = (
                vk in modifier_keys(int(Q.CGEventGetFlags(event)))
                if kind == Q.kCGEventFlagsChanged
                else kind == Q.kCGEventKeyDown
            )
            if self.handle(vk, down):
                return None
        except Exception:
            log.exception("обработка клавиши macOS")
        return event

    def _loop(self):
        # Перехват сочетаний требует Accessibility, повторяем проверку после выдачи доступа
        # Перезапуск и повторные запросы разрешения не нужны
        mask = sum(1 << x for x in (Q.kCGEventKeyDown, Q.kCGEventKeyUp, Q.kCGEventFlagsChanged))
        while True:
            if accessibility_allowed():
                self.tap = Q.CGEventTapCreate(
                    Q.kCGSessionEventTap,
                    Q.kCGHeadInsertEventTap,
                    Q.kCGEventTapOptionDefault,
                    mask,
                    self._callback,
                    None,
                )
                if self.tap is not None:
                    source = Q.CFMachPortCreateRunLoopSource(None, self.tap, 0)
                    Q.CFRunLoopAddSource(Q.CFRunLoopGetCurrent(), source, Q.kCFRunLoopCommonModes)
                    Q.CGEventTapEnable(self.tap, True)
                    Q.CFRunLoopRun()
                    return
            time.sleep(3)

    def activity(self):
        minute = int(time.time() // 60)
        current = time.strftime("%Y-%m-%d") == self.day
        return {
            "kpm": [
                self.minutes.get(m, 0) if current else 0 for m in range(minute - 59, minute + 1)
            ],
            "today": self.today if current else 0,
            "second": round(time.time() % 60),
        }

    def take_counts(self):
        with self._counts_lock:
            counts, self.counts = self.counts, {}
        return counts


def _post(event):
    Q.CGEventSetIntegerValueField(event, Q.kCGEventSourceUserData, INJECTED)
    Q.CGEventPost(Q.kCGHIDEventTap, event)


_sent_modifiers = set()


def send(inputs):
    if not accessibility_allowed():
        raise RuntimeError(
            "Для макросов разреши Lunacy Studio в macOS → Конфиденциальность и безопасность → Универсальный доступ"
        )
    for item in inputs:
        if item.type == 1:
            key = item.u.ki
            code = 76 if key.wVk == 0x0D and key.dwFlags & 1 else VK_TO_MAC.get(key.wVk)
            if code is None:
                continue
            down = not bool(key.dwFlags & 2)
            if key.wVk in MODS:
                if down:
                    _sent_modifiers.add(key.wVk)
                else:
                    _sent_modifiers.discard(key.wVk)
            event = Q.CGEventCreateKeyboardEvent(None, code, down)
            flags = Q.CGEventGetFlags(event)
            for name, flag in MOD_FLAGS.items():
                if any(vk in _sent_modifiers for vk in K.MOD_VK[name]):
                    flags |= flag
                elif key.wVk in K.MOD_VK[name] and not down:
                    flags &= ~flag
            Q.CGEventSetFlags(event, flags)
            _post(event)
        else:
            mouse = item.u.mi
            for dn, up, button in (
                (2, 4, 0),
                (8, 16, 1),
                (32, 64, 2),
                (128, 256, 2 + mouse.mouseData),
            ):
                if mouse.dwFlags & (dn | up):
                    down = bool(mouse.dwFlags & dn)
                    kind = (
                        (Q.kCGEventLeftMouseDown if down else Q.kCGEventLeftMouseUp)
                        if button == 0
                        else (Q.kCGEventRightMouseDown if down else Q.kCGEventRightMouseUp)
                        if button == 1
                        else (Q.kCGEventOtherMouseDown if down else Q.kCGEventOtherMouseUp)
                    )
                    point = Q.CGEventGetLocation(Q.CGEventCreate(None))
                    _post(Q.CGEventCreateMouseEvent(None, kind, point, button))


# PyObjC не предоставляет API источников ввода Carbon, поэтому здесь нужен ctypes
_carbon = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
_cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
_carbon.TISCopyCurrentKeyboardInputSource.restype = ctypes.c_void_p
_carbon.TISGetInputSourceProperty.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_carbon.TISGetInputSourceProperty.restype = ctypes.c_void_p
_cf.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long, ctypes.c_uint32]
_cf.CFStringGetCString.restype = ctypes.c_bool
_cf.CFRelease.argtypes = [ctypes.c_void_p]
_source_id = ctypes.c_void_p.in_dll(_carbon, "kTISPropertyInputSourceID")


def foreground():
    with objc.autorelease_pool():
        app = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
        bundle = str(app.bundleIdentifier() or "").lower() if app else ""
    source = _carbon.TISCopyCurrentKeyboardInputSource()
    name = ctypes.create_string_buffer(512)
    try:
        value = _carbon.TISGetInputSourceProperty(source, _source_id) if source else None
        if value:
            _cf.CFStringGetCString(value, name, len(name), 0x08000100)  # Кодировка UTF-8
    finally:
        if source:
            _cf.CFRelease(source)
    layout = name.value.decode("utf-8", "replace").lower()
    lang = (
        0x0419
        if "russian" in layout
        else 0x0409
        if any(x in layout for x in (".us", ".abc", "british"))
        else zlib.crc32(name.value)
    )
    return bundle, lang


def vendor_app():
    return ""  # Фирменная программа доступна только на Windows


def screen_grid(cols=19, rows=6):
    if not Q.CGPreflightScreenCaptureAccess():
        return [[(0, 0, 0)] * cols for _ in range(rows)]
    from PIL import Image, ImageGrab

    with ImageGrab.grab() as shot:
        with shot.resize((cols, rows), Image.Resampling.BOX).convert("RGB") as small:
            pixels = list(small.getdata())
    return [pixels[y * cols : (y + 1) * cols] for y in range(rows)]
