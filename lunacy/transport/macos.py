"""Транспорт HIDAPI для macOS с общей нумерацией отчетов

Выбирает только служебные usage pages из docs/PROTOCOL.md
Нулевой ID сохраняется у feature-отчетов и добавляется к входным отчетам
"""

import re
from dataclasses import dataclass

PAGES = {2: 0xFF68, 3: 0xFF13}  # Описано в docs/PROTOCOL.md


@dataclass(frozen=True)
class DevicePath:
    info: dict
    tag: str

    def lower(self):
        return self.tag.lower()


def find(tag):
    import hid

    match = re.fullmatch(r"vid_([0-9a-f]{4})&pid_([0-9a-f]{4})&mi_([0-9a-f]{2})", tag.lower())
    if not match:
        raise ValueError(f"неверный HID selector: {tag}")
    vid, pid, interface = (int(x, 16) for x in match.groups())
    page = PAGES.get(interface)
    if page is None:
        return None
    matches = [
        d
        for d in hid.enumerate(vid, pid)
        if d.get("usage_page") == page and d.get("interface_number", -1) in (-1, interface)
    ]
    return DevicePath(matches[0], tag) if matches else None


class HidDevice:
    def __init__(self, path, overlapped=False):
        import hid

        self.path, self.overlapped = path, overlapped
        self.h = hid.device()
        try:
            self.h.open_path(path.info["path"])
        except Exception:
            self.h.close()
            raise

    def close(self):
        if self.h is not None:
            self.h.close()
            self.h = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def attributes(self):
        d = self.path.info
        return d["vendor_id"], d["product_id"], d.get("release_number", 0)

    def strings(self):
        return self.path.info.get("manufacturer_string"), self.path.info.get("product_string")

    def set_feature(self, data):
        try:
            return self.h.send_feature_report(bytes(data)) == len(data)
        except OSError:
            return False

    def get_feature(self, size, report_id=0):
        try:
            raw = bytes(self.h.get_feature_report(report_id, size))
            # HIDAPI сохраняет ID feature-отчета, в том числе нулевой
            return raw or None
        except OSError:
            return None

    def write(self, data, timeout_ms=1000):
        try:
            return self.h.write(bytes(data))
        except OSError:
            return -1

    def read(self, size, timeout_ms=300):
        try:
            raw = bytes(self.h.read(size, timeout_ms))
            return b"\0" + raw if len(raw) == size - 1 else raw or None
        except OSError:
            return None
