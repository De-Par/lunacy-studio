"""Проверяет платформенные реализации HID, автозапуска и ввода

Все обращения к устройству и записи ввода заменены заглушками
Запуск: python -I tests/test_platform_backends.py
"""

import os
import pathlib
import plistlib
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from lunacy.transport import macos as mac_transport
from lunacy import images
from studio import autostart, paths


class PlatformTests(unittest.TestCase):
    def test_data_directory(self):
        with patch.dict(os.environ, {"LUNACY_DATA_DIR": "/tmp/lunacy-isolated"}):
            self.assertEqual(paths.data_dir(), os.path.abspath("/tmp/lunacy-isolated"))
        with (
            patch.dict(os.environ, {"LUNACY_DATA_DIR": ""}),
            patch.object(paths, "IS_MACOS", True),
        ):
            self.assertEqual(
                pathlib.Path(paths.data_dir()),
                pathlib.Path.home() / "Library" / "Application Support" / "LunacyStudio",
            )

    def test_hid_selection_uses_usage_page_and_interface(self):
        devices = [
            {"path": b"keyboard", "usage_page": 1, "interface_number": 3},
            {"path": b"screen", "usage_page": 0xFF68, "interface_number": 2},
            {"path": b"commands", "usage_page": 0xFF13, "interface_number": -1},
        ]
        fake = types.SimpleNamespace(enumerate=lambda vid, pid: devices)
        with patch.dict(sys.modules, {"hid": fake}):
            self.assertEqual(
                mac_transport.find("vid_05ac&pid_024f&mi_03").info["path"], b"commands"
            )
            self.assertEqual(mac_transport.find("vid_05ac&pid_024f&mi_02").info["path"], b"screen")
            devices[2]["interface_number"] = 1
            self.assertIsNone(mac_transport.find("vid_05ac&pid_024f&mi_03"))

    def test_hid_reports_preserve_feature_id_and_normalize_input(self):
        class FakeHid:
            def open_path(self, path):
                pass

            def close(self):
                pass

            def send_feature_report(self, data):
                return len(data)

            def get_feature_report(self, report_id, size):
                return b"\0" + b"\x04\x18\0\1" + bytes(60)

            def read(self, size, timeout):
                return b"\x01\x5a\x02" + bytes(61)

            def write(self, data):
                return len(data)

        fake = types.SimpleNamespace(device=FakeHid)
        with patch.dict(sys.modules, {"hid": fake}):
            with mac_transport.HidDevice(
                mac_transport.DevicePath({"path": b"vendor"}, "pid_024f")
            ) as device:
                feature = device.get_feature(65)
                self.assertEqual(len(feature), 65)
                self.assertEqual(feature[1:5], b"\x04\x18\0\1")
                self.assertEqual(device.read(65)[:4], b"\0\x01\x5a\x02")
                self.assertTrue(device.set_feature(bytes(65)))
                self.assertEqual(device.write(bytes(4097)), 4097)

    def test_launchagent_roundtrip_and_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            agent = pathlib.Path(tmp) / "LaunchAgents/test.plist"
            args = [sys.executable, "--no-browser"]
            with (
                patch.object(autostart, "IS_MACOS", True),
                patch.object(autostart, "AGENT", agent),
                patch.object(autostart, "command", lambda: args),
            ):
                self.assertFalse(autostart.enabled())
                autostart.set_enabled(True)
                self.assertTrue(autostart.enabled())
                self.assertEqual(plistlib.loads(agent.read_bytes())["ProgramArguments"], args)
                stale = {
                    "ProgramArguments": [str(pathlib.Path(tmp) / "missing-app"), "--no-browser"]
                }
                agent.write_bytes(plistlib.dumps(stale))
                autostart.migrate()
                self.assertTrue(autostart.enabled())
                autostart.set_enabled(False)
                self.assertFalse(agent.exists())

    def test_launchagent_migrates_previous_identifier_without_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = pathlib.Path(tmp)
            agent = folder / "app.lunacy.studio.plist"
            legacy = folder / "io.github.previous.lunacy-studio.plist"
            args = [str(folder / "LunacyStudio"), "--no-browser"]
            legacy.write_bytes(plistlib.dumps({"Label": legacy.stem, "ProgramArguments": args}))
            with (
                patch.object(autostart, "IS_MACOS", True),
                patch.object(autostart, "AGENT", agent),
                patch.object(autostart, "command", lambda: args),
            ):
                autostart.migrate()
                self.assertTrue(autostart.enabled())
                self.assertFalse(legacy.exists())
                self.assertEqual(plistlib.loads(agent.read_bytes())["Label"], autostart.LABEL)
                autostart.cleanup()
                self.assertFalse(agent.exists())

    def test_launchagent_keeps_another_existing_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = pathlib.Path(tmp)
            other = folder / "other/LunacyStudio"
            other.parent.mkdir()
            other.touch()
            legacy = folder / "io.github.previous.lunacy-studio.plist"
            legacy.write_bytes(plistlib.dumps({"ProgramArguments": [str(other), "--no-browser"]}))
            with (
                patch.object(autostart, "IS_MACOS", True),
                patch.object(autostart, "AGENT", folder / "app.lunacy.studio.plist"),
                patch.object(autostart, "command", lambda: [str(folder / "LunacyStudio")]),
            ):
                autostart.migrate()
                self.assertFalse(autostart.enabled())
                self.assertTrue(legacy.exists())

    def test_shared_pixel_conversion(self):
        self.assertEqual(images.rgb565(bytes([0, 0, 255, 255]) * (240 * 135))[:2], b"\0\xf8")
        self.assertEqual(images.bgra_from_rgb565(b"\0\xf8", 1, 1), b"\0\0\xff\xff")
        self.assertTrue(images.png(images.test_pattern()).startswith(b"\x89PNG\r\n\x1a\n"))

    @unittest.skipUnless(sys.platform == "darwin", "macOS native backends")
    def test_macos_images_animation_and_transparency(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "animated.gif"
            Image.new("RGB", (40, 40), "red").save(
                path,
                save_all=True,
                append_images=[Image.new("RGB", (40, 40), "blue")],
                duration=[40, 80],
                loop=0,
            )
            frames = images.load(path, "contain", max_frames=1)
            self.assertEqual((len(frames), frames.total, frames[0][1]), (1, 2, 40))
            self.assertEqual(frames[0][0][:4], b"\0\0\0\xff")
            self.assertEqual(len(frames[0][0]), 240 * 135 * 4)
            transparent = pathlib.Path(tmp) / "transparent.png"
            Image.new("RGBA", (10, 10), (255, 0, 0, 0)).save(transparent)
            self.assertEqual(images.load(transparent)[0][0][:4], b"\0\0\0\xff")

    @unittest.skipUnless(sys.platform == "darwin", "macOS native backends")
    def test_mac_key_mapping_and_injected_events(self):
        from studio.platforms.macos import api as mac_api

        self.assertEqual(mac_api.MAC_TO_VK[mac_api.HID_TO_MAC[0x04]], 0x41)
        self.assertEqual(mac_api.HID_TO_MAC[0x58], 76)
        self.assertEqual(mac_api.VK_TO_MAC[0x0D], 36)
        watcher = mac_api.KeyWatcher(start=False)
        watcher.counting = True
        watcher.handle(0x41, True, injected=True)
        self.assertEqual(watcher.today, 0)
        watcher.handle(0x41, True)
        watcher.handle(0x41, True)  # Автоповтор не увеличивает скорость печати
        self.assertEqual(watcher.today, 1)
        self.assertEqual(watcher.take_counts(), {0x41: 2})
        watcher.handle(0x41, False)
        with patch.object(
            mac_api.Q, "CGEventSourceFlagsState", return_value=mac_api.MOD_FLAGS["win"] | 0x0008
        ):
            watcher.handle(0x5B, True)
            self.assertEqual(
                watcher.mods(), {"win"}
            )  # Cmd хранится под общим идентификатором модификатора
            watcher.on_combo = lambda vk, mods: vk == 0x4D and mods == {"win"}
            self.assertTrue(watcher.handle(0x4D, True))
            self.assertTrue(watcher.handle(0x4D, False))

    @unittest.skipUnless(sys.platform == "darwin", "macOS native backends")
    def test_mac_keyboard_idle_works_without_event_tap(self):
        from studio.platforms.macos import api as mac_api

        watcher = mac_api.KeyWatcher(start=False)
        with (
            patch.object(mac_api.Q, "CGEventSourceFlagsState", return_value=0) as flags,
            patch.object(mac_api.Q, "CGEventSourceSecondsSinceLastEventType") as elapsed,
        ):
            elapsed.side_effect = [90.0, 80.0, 120.0]
            self.assertEqual(watcher.idle_seconds(), 80.0)
            self.assertEqual(
                [call.args[1] for call in elapsed.call_args_list],
                [
                    mac_api.Q.kCGEventKeyDown,
                    mac_api.Q.kCGEventKeyUp,
                    mac_api.Q.kCGEventFlagsChanged,
                ],
            )
            elapsed.reset_mock()
            flags.return_value = mac_api.MOD_FLAGS["win"] | 0x0008
            self.assertEqual(watcher.idle_seconds(), 0.0)
            elapsed.assert_not_called()
        self.assertIsNone(watcher.tap)

    @unittest.skipUnless(sys.platform == "win32", "Windows native backends")
    def test_windows_keyboard_idle_ignores_injected_input(self):
        import ctypes
        from studio.platforms.windows import api as win_api

        with (
            patch.object(win_api.threading.Thread, "start"),
            patch.object(win_api.time, "monotonic", return_value=100) as clock,
            patch.object(win_api.u32, "CallNextHookEx", return_value=0),
        ):
            watcher = win_api.KeyWatcher()
            clock.return_value = 150
            self.assertEqual(watcher.idle_seconds(), 50)
            event = win_api.KBD()
            event.vk, event.flags = 0x41, 0x10
            watcher._hook(0, 0x100, ctypes.addressof(event))
            self.assertEqual(watcher.idle_seconds(), 50)
            event.flags = 0
            watcher._hook(0, 0x100, ctypes.addressof(event))
            self.assertEqual(watcher.idle_seconds(), 0)
            clock.return_value = 160
            watcher._hook(0, 0x101, ctypes.addressof(event))
            self.assertEqual(watcher.idle_seconds(), 0)

    @unittest.skipUnless(sys.platform == "darwin", "macOS native backends")
    def test_mac_modifiers_work_without_event_tap_and_keep_hold_delay(self):
        from studio.platforms.macos import api as mac_api

        watcher = mac_api.KeyWatcher(start=False)
        ctrl, shift = mac_api.MOD_FLAGS["ctrl"], mac_api.MOD_FLAGS["shift"]
        with (
            patch.object(mac_api, "accessibility_allowed", return_value=False),
            patch.object(mac_api.Q, "CGEventSourceFlagsState") as flags,
            patch.object(mac_api.time, "monotonic", return_value=100) as clock,
        ):
            flags.return_value = ctrl | 0x0001
            self.assertEqual(watcher.mods(), {"ctrl"})
            self.assertEqual(watcher.held, {0xA2})
            self.assertEqual(watcher.mods_since, 100)
            clock.return_value = 101
            self.assertEqual(watcher.mods(), {"ctrl"})
            self.assertEqual(watcher.mods_since, 100)
            flags.return_value = ctrl | shift | 0x0001 | 0x0004
            self.assertEqual(watcher.mods(), {"ctrl", "shift"})
            self.assertEqual(watcher.held, {0xA2, 0xA1})
            self.assertEqual(watcher.mods_since, 101)
            flags.return_value = 0
            self.assertEqual(watcher.mods(), set())
            self.assertEqual(watcher.held, set())
            self.assertIsNone(watcher.tap)

    @unittest.skipUnless(sys.platform == "darwin", "macOS native backends")
    def test_mac_modifier_sides_and_combined_flags(self):
        from studio.platforms.macos import api as mac_api

        for vk, side in mac_api.MOD_SIDE_FLAGS.items():
            with self.subTest(vk=vk):
                flag = mac_api.MOD_FLAGS[mac_api.MODS[vk]]
                self.assertEqual(mac_api.modifier_keys(flag | side), {vk})
                self.assertEqual(mac_api.modifier_keys(side), set())
        self.assertEqual(mac_api.modifier_keys(mac_api.MOD_FLAGS["win"]), {0x5B})
        self.assertEqual(
            mac_api.modifier_keys(mac_api.MOD_FLAGS["ctrl"] | 0x0001 | 0x2000), {0xA2, 0xA3}
        )

    @unittest.skipUnless(sys.platform == "darwin", "macOS native backends")
    def test_mac_modifier_callback_uses_event_flags_before_system_state_updates(self):
        from studio.platforms.macos import api as mac_api

        watcher = mac_api.KeyWatcher(start=False)
        event = object()
        ctrl = mac_api.MOD_FLAGS["ctrl"]

        def field(event, name):
            return 0 if name == mac_api.Q.kCGEventSourceUserData else 59

        with (
            patch.object(mac_api, "key_pressed", return_value=False),
            patch.object(mac_api.Q, "CGEventGetIntegerValueField", side_effect=field),
            patch.object(mac_api.Q, "CGEventGetFlags", return_value=ctrl | 0x0001) as flags,
        ):
            self.assertIs(
                watcher._callback(None, mac_api.Q.kCGEventFlagsChanged, event, None), event
            )
            self.assertEqual(watcher.held, {0xA2})
            flags.return_value = ctrl | 0x2000
            watcher.held.add(0xA3)
            watcher._callback(None, mac_api.Q.kCGEventFlagsChanged, event, None)
            self.assertEqual(watcher.held, {0xA3})

    @unittest.skipUnless(sys.platform == "darwin", "macOS native backends")
    def test_mac_macro_flags_and_permission_denial(self):
        from studio.platforms.macos import api as mac_api
        from studio import combos

        posted = []

        def keyboard(source, code, down):
            return {"code": code, "down": down, "flags": 0}

        def flags(event, value):
            event["flags"] = value

        with (
            patch.object(mac_api, "accessibility_allowed", lambda: True),
            patch.object(mac_api, "_post", posted.append),
            patch.object(mac_api, "_sent_modifiers", set()),
            patch.object(mac_api.Q, "CGEventCreateKeyboardEvent", keyboard),
            patch.object(mac_api.Q, "CGEventGetFlags", lambda event: event["flags"]),
            patch.object(mac_api.Q, "CGEventSetFlags", flags),
        ):
            for step in (
                ("down", 0xE3),
                ("down", 0x06),
                ("up", 0x06),
                ("up", 0xE3),
                ("down", 0x58),
                ("up", 0x58),
            ):
                mac_api.send(combos.to_inputs(step))
        command = mac_api.MOD_FLAGS["win"]
        self.assertEqual([e["flags"] for e in posted[:4]], [command, command, command, 0])
        self.assertEqual([e["code"] for e in posted[-2:]], [76, 76])
        with patch.object(mac_api, "accessibility_allowed", lambda: False):
            with self.assertRaises(RuntimeError):
                mac_api.send(combos.to_inputs(("down", 0x04)))
        with patch.object(mac_api.Q, "CGPreflightScreenCaptureAccess", lambda: False):
            self.assertEqual(mac_api.screen_grid(2, 1), [[(0, 0, 0), (0, 0, 0)]])


if __name__ == "__main__":
    unittest.main()
