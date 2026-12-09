"""Жизненный цикл и строка меню macOS с AppKit в главном потоке"""

import fcntl
import os
import subprocess
import time
import webbrowser

import AppKit as A
import Foundation as F

_instance = None


def open_ui(url):
    for root in ("/Applications", os.path.expanduser("~/Applications")):
        for app, binary in (
            ("Microsoft Edge", "Microsoft Edge"),
            ("Google Chrome", "Google Chrome"),
        ):
            path = os.path.join(root, app + ".app", "Contents", "MacOS", binary)
            if os.path.isfile(path):
                try:
                    subprocess.Popen(
                        [path, "--app=" + url, "--window-size=1440,920"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    return
                except OSError:
                    pass
    webbrowser.open(url)


def single_instance(directory, port, running):
    global _instance
    _instance = open(os.path.join(directory, f"instance-{port}.lock"), "a+")
    end = time.monotonic() + 8
    while time.monotonic() < end:
        try:
            fcntl.flock(_instance.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            if running():
                return False
            time.sleep(0.25)
    return False


def notify(text, error=False):
    script = 'on run argv\n display alert "Lunacy Studio" message (item 1 of argv)\nend run'
    subprocess.Popen(
        ["/usr/bin/osascript", "-e", script, text],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


class _MenuTarget(F.NSObject):
    def clicked_(self, sender):
        self.tray.items[sender.tag()][1]()

    def refresh_(self, timer):
        for index, (_, callback, checked) in enumerate(self.tray.items):
            if checked:
                self.tray.menu.itemWithTag_(index).setState_(
                    A.NSControlStateValueOn if checked() else A.NSControlStateValueOff
                )

    def close_(self, sender):
        self.tray.app.stop_(None)
        # Будим цикл NSApplication для завершения из таймера или другого потока
        event = A.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
            A.NSApplicationDefined, (0, 0), 0, 0, 0, None, 0, 0, 0
        )
        self.tray.app.postEvent_atStart_(event, True)


class Tray:
    def __init__(self, icon, title, items):
        self.items = items
        self.app = A.NSApplication.sharedApplication()
        self.app.setActivationPolicy_(A.NSApplicationActivationPolicyAccessory)
        self.target = _MenuTarget.alloc().init()
        self.target.tray = self
        self.status = A.NSStatusBar.systemStatusBar().statusItemWithLength_(
            A.NSVariableStatusItemLength
        )
        self.status.button().setTitle_("☾")
        self.status.button().setToolTip_(title)
        self.menu = A.NSMenu.alloc().init()
        for index, (label, callback, checked) in enumerate(items):
            if not label:
                self.menu.addItem_(A.NSMenuItem.separatorItem())
                continue
            item = A.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(label, "clicked:", "")
            item.setTarget_(self.target)
            item.setTag_(index)
            self.menu.addItem_(item)
        self.status.setMenu_(self.menu)
        self.timer = F.NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            1.0, self.target, "refresh:", None, True
        )
        self.target.refresh_(None)

    def close(self):
        self.target.performSelectorOnMainThread_withObject_waitUntilDone_("close:", None, False)

    def loop(self):
        self.app.run()
        self.timer.invalidate()
        A.NSStatusBar.systemStatusBar().removeStatusItem_(self.status)


def wait_for_exit(pid, is_running):
    """Ожидает освобождения порта после запроса завершения"""
    for _ in range(40):
        if not is_running():
            return
        time.sleep(0.25)


def prepare_icon(resource_dir, data_dir):
    """Меню macOS использует текстовый значок луны"""
    return None
