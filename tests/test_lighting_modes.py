"""Проверяет аппаратные цвета и приоритет живых сигналов без USB и фоновых потоков"""

import pathlib
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import Mock, patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from fake_keyboard import FakeKeyboard
from fake_key_watcher import KeyWatcher
from studio.device import DeviceManager, Offline
from studio.live import LiveEngine
from studio.keys import BY_HID, KEYS
from studio.layout_flash import language_key
from studio.services.configuration import ConfigurationService
from studio.services.lighting import LightingService
from studio.services.signals import SignalService
from studio.store import Store
from studio.profiles import FIELDS


class LightingModeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="lunacy-lighting-")
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(str(pathlib.Path(self.tmp.name) / "profile.json"))
        with (
            patch("studio.live.threading.Thread.start"),
            patch("studio.live.system_stats.Stats"),
            patch("studio.live.LiveScreen"),
            patch("studio.live.Combos"),
        ):
            self.dm = DeviceManager()
            self.dm.kb = FakeKeyboard()
            self.dm.kb.live = Mock(return_value=b"ack")
            self.engine = LiveEngine(self.dm, self.store, KeyWatcher())
        self.configuration = ConfigurationService(self.store, self.dm, self.engine)
        self.lighting = LightingService(self.store, self.dm, self.engine, self.configuration)
        self.signals = SignalService(self.store, self.engine)
        self.store.set("solid", "smart", "software")
        self.engine._draw(time.monotonic())
        self.assertEqual(self.engine.overlay, "сплошной цвет")
        self.assertTrue(self.dm.kb.live.called)

    def assert_hardware_mode(self):
        self.assertIsNone(self.store.get("smart", "software"))
        self.assertIsNone(self.engine.preview)
        self.assertIsNone(self.engine.overlay)
        self.assertIsNone(self.engine.frame_now())
        self.dm.kb.live.reset_mock()
        self.assertEqual(self.engine._draw(time.monotonic() + 2), 0)
        self.dm.kb.live.assert_not_called()
        self.assertTrue(self.store.get("smart", "hints"))
        self.assertTrue(self.store.get("smart", "layout_flash"))

    def enable_idle(self, setting=1):
        now = time.monotonic()
        self.store.set({"sleep": setting}, "settings")
        self.engine._draw(now)
        self.dm.kb.live.reset_mock()
        return now

    def test_idle_uses_selected_timeout_and_disables_all_live_layers(self):
        for setting, seconds in ((1, 60), (2, 300), (3, 1800)):
            with self.subTest(setting=setting):
                now = self.enable_idle(setting)
                self.engine.watcher.idle = seconds - 0.1
                self.engine._draw(now + seconds - 0.1)
                self.assertEqual(self.engine.overlay, "сплошной цвет")
                self.engine.watcher.idle = seconds
                self.engine.flash_layout("ru")
                self.engine._draw(now + seconds)
                self.assertEqual(self.engine.overlay, "подсветка выключена по таймеру")
                frame = self.dm.kb.live.call_args.args[0]
                self.assertEqual(set(frame.values()), {(0, 0, 0)})
                self.assertEqual(set(frame), {key.light_index for key in KEYS})
                self.engine.cancel_layout_flash()

    def test_idle_black_frame_is_renewed_without_changing_saved_lighting(self):
        self.lighting.apply_effect({"mode": 2, "rgb": [0, 255, 0]})
        lighting = self.store.get("lighting")
        now = self.enable_idle()
        self.engine.watcher.idle = 60
        with patch.object(self.dm.kb, "light_mode") as mode:
            self.engine._draw(now + 60)
            self.engine._draw(now + 60.2)
            self.assertEqual(self.dm.kb.live.call_count, 1)
            self.engine._draw(now + 61)
            self.assertEqual(self.dm.kb.live.call_count, 2)
            mode.assert_not_called()
        self.assertEqual(self.store.get("lighting"), lighting)
        self.assertEqual(self.store.get("settings", "sleep"), 1)

    def test_key_activity_wakes_hardware_lighting_and_is_not_consumed(self):
        for kind in ("effect", "user"):
            with self.subTest(kind=kind):
                if kind == "effect":
                    self.lighting.apply_effect({"mode": 2, "rgb": [0, 255, 0]})
                else:
                    self.lighting.apply_colors({"colors": {"1": [50, 20, 200]}, "brightness": 3})
                now = self.enable_idle()
                self.engine.watcher.idle = 60
                self.engine._draw(now + 60)
                self.assertEqual(set(self.dm.kb.live.call_args.args[0].values()), {(0, 0, 0)})
                method = "light_mode" if kind == "effect" else "user_light_mode"
                with patch.object(self.dm.kb, method) as restore:
                    result = self.engine.watcher.set_key({"vk": 0x41, "down": True})
                    self.assertEqual(result, {"ok": True})
                    self.engine._draw(now + 60.1)
                    restore.assert_called_once()
                    self.assertIs(restore.call_args.kwargs["save"], False)
                    self.engine._draw(now + 60.2)
                    self.assertEqual(restore.call_count, 1)
                self.assertIsNone(self.engine.overlay)

    def test_key_activity_wakes_software_background(self):
        now = self.enable_idle()
        self.engine.watcher.idle = 60
        self.engine._draw(now + 60)
        self.engine.watcher.set_key({"vk": 0x41, "down": True})
        self.engine._draw(now + 60.1)
        self.assertEqual(self.engine.overlay, "сплошной цвет")
        self.assertEqual(set(self.dm.kb.live.call_args.args[0].values()), {(40, 0, 120)})

    def test_idle_never_and_held_modifiers_keep_lighting_on(self):
        now = self.enable_idle(setting=0)
        self.engine.watcher.idle = 10000
        self.engine._draw(now + 10000)
        self.assertEqual(self.engine.overlay, "сплошной цвет")
        now = self.enable_idle()
        self.engine.watcher.set_key({"vk": 0x5B, "down": True})
        self.engine.watcher.idle = 10000
        self.engine._draw(now + 10000)
        self.assertNotEqual(self.engine.overlay, "подсветка выключена по таймеру")

    def test_idle_starts_after_configuration_and_preview_wakes_lighting(self):
        now = self.enable_idle()
        self.engine.watcher.idle = 10000
        self.engine._draw(now + 59)
        self.assertEqual(self.engine.overlay, "сплошной цвет")
        self.engine._draw(now + 60)
        with patch("studio.live.time.monotonic", return_value=now + 61):
            self.engine.show_preview({1: (1, 2, 3)}, seconds=5)
        self.engine._draw(now + 61)
        self.assertEqual(self.engine.overlay, "превью")
        with patch("studio.live.time.monotonic", return_value=now + 62):
            self.configuration.apply_settings({"sleep": 1})
        self.engine._draw(now + 121)
        self.assertEqual(self.engine.overlay, "сплошной цвет")
        self.engine._draw(now + 122)
        self.assertEqual(self.engine.overlay, "подсветка выключена по таймеру")

    def test_idle_retries_busy_device_and_disabled_timeout_restores_light(self):
        self.lighting.apply_effect({"mode": 2})
        now = self.enable_idle()
        self.engine.watcher.idle = 60
        with self.dm.lock:
            self.engine._draw(now + 60)
        self.dm.kb.live.assert_not_called()
        self.engine._draw(now + 60.1)
        self.dm.kb.live.assert_called_once()
        self.store.set(0, "settings", "sleep")
        with patch.object(self.dm.kb, "light_mode") as restore:
            self.engine._draw(now + 60.2)
            restore.assert_called_once()
        self.assertIsNone(self.engine.overlay)

    def test_effect_disables_solid_and_preview_and_persists_switch(self):
        self.engine.show_preview({1: (1, 2, 3)}, seconds=5)
        self.lighting.apply_effect({"mode": 2, "rgb": [0, 255, 0]})
        self.assert_hardware_mode()
        self.assertIsNone(Store(self.store.path).get("smart", "software"))
        self.assertEqual(self.store.get("lighting", "rgb"), [0, 255, 0])
        self.assertEqual(self.store.get("smart", "solid_rgb"), [40, 0, 120])

    def test_user_colors_disable_other_sources(self):
        for source in ("heatmap", "ambilight", "load", "solid"):
            with self.subTest(source=source):
                self.store.set(source, "smart", "software")
                self.lighting.apply_colors({"colors": {"1": [255, 90, 70]}, "brightness": 3})
                self.assert_hardware_mode()
                self.assertEqual(self.store.get("lighting", "user_colors"), {"1": [255, 90, 70]})

    def test_failed_or_invalid_write_keeps_live_settings_and_preview(self):
        self.engine.show_preview({1: (1, 2, 3)}, seconds=5)
        preview = self.engine.preview
        lighting = self.store.get("lighting")
        with patch.object(self.dm, "run", side_effect=Offline("нет клавиатуры")):
            for operation, body in (
                (self.lighting.apply_effect, {"mode": 2}),
                (self.lighting.apply_colors, {"colors": {"1": [1, 2, 3]}}),
            ):
                with self.assertRaises(Offline):
                    operation(body)
        with self.assertRaises(ValueError):
            self.lighting.apply_colors({"colors": {"999": [1, 2, 3]}})
        self.assertEqual(self.store.get("smart", "software"), "solid")
        self.assertEqual(self.engine.preview, preview)
        self.assertEqual(self.store.get("lighting"), lighting)

    def test_waiting_frame_cannot_restore_old_background_after_apply(self):
        started = threading.Event()
        errors = []

        def draw():
            started.set()
            try:
                self.engine._draw(time.monotonic() + 2)
            except Exception as error:
                errors.append(error)

        self.dm.kb.live.reset_mock()
        with self.engine.hardware_lighting():
            worker = threading.Thread(target=draw)
            worker.start()
            self.assertTrue(started.wait(timeout=2))
            self.lighting.apply_effect({"mode": 2})
        worker.join(timeout=2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(errors, [])
        self.dm.kb.live.assert_not_called()
        self.assert_hardware_mode()

    def test_applying_profile_disables_background(self):
        content = {field: self.store.get(field) for field in FIELDS}
        job = types.SimpleNamespace(state={})
        self.configuration.apply_profile(job, content, "профиль")
        self.assert_hardware_mode()
        self.assertIsNone(self.store.get("unsynced"))

    def test_live_source_can_be_enabled_again(self):
        self.lighting.apply_effect({"mode": 2})
        self.signals.configure({"software": "solid", "solid_rgb": [10, 20, 30]})
        self.engine._draw(time.monotonic() + 2)
        self.assertEqual(self.engine.overlay, "сплошной цвет")
        self.assertEqual({tuple(rgb) for rgb in self.engine.frame_now().values()}, {(10, 20, 30)})

    def test_layout_flash_temporarily_overrides_background(self):
        letter = str(BY_HID[0x04].light_index)
        for lang, rgb in ((0x0419, [255, 70, 30]), (0x0409, [30, 110, 255])):
            with self.subTest(lang=lang):
                now = time.monotonic()
                with patch("studio.live.time.monotonic", return_value=now):
                    self.engine.flash_layout(language_key(lang))
                self.engine._draw(now)
                self.assertEqual(self.engine.frame_now()[letter], rgb)
                self.assertTrue(self.engine.overlay.startswith("раскладка "))
                self.engine._draw(now + 2)
                self.assertIsNone(self.engine.layout_flash)
                self.assertEqual(self.engine.overlay, "сплошной цвет")

    def test_custom_layout_colors_and_duration_persist(self):
        colors = {"ru": [0, 255, 40], "en": [255, 0, 180], "other": [80, 60, 255]}
        self.signals.configure({"layout_colors": colors, "layout_flash_seconds": 4.5})
        saved = Store(self.store.path)
        self.assertEqual(saved.get("smart", "layout_colors"), colors)
        self.assertEqual(saved.get("smart", "layout_flash_seconds"), 4.5)
        self.signals.configure({"layout_colors": {"ru": [1, 2, 3]}})
        self.assertEqual(self.store.get("smart", "layout_colors", "en"), colors["en"])
        for language in colors:
            self.engine.flash_layout(language)
            flash = self.engine.layout_flash
            self.engine._draw(flash.started)
            self.assertEqual(
                self.engine.frame_now()[str(BY_HID[0x04].light_index)],
                self.store.get("smart", "layout_colors", language),
            )
            self.assertIsNotNone(self.engine._layout_flash(flash.started + 4.4))
            self.assertIsNone(self.engine._layout_flash(flash.started + 4.5))

    def test_invalid_layout_configuration_is_atomic(self):
        original = self.store.get("smart")
        for body in (
            {"layout_colors": []},
            {"layout_colors": {}},
            {"layout_colors": {"unknown": [1, 2, 3]}},
            {"layout_colors": {"ru": [1, 2]}},
            {"layout_colors": {"en": [256, 2, 3]}},
            {"layout_colors": {"other": [True, 2, 3]}},
            {"layout_colors": {"ru": [1.5, 2, 3]}},
            *(
                {"layout_flash_seconds": value}
                for value in (None, True, 0, 0.1, 10.1, "nan", "inf", "text")
            ),
            {"layout_colors": {"ru": [1, 2, 3]}, "layout_flash_seconds": 11},
        ):
            with self.subTest(body=body):
                with self.assertRaises(ValueError):
                    self.signals.configure(body)
                self.assertEqual(self.store.get("smart"), original)

    def test_latest_flash_replaces_previous_and_uses_snapshot(self):
        self.engine.flash_layout("ru")
        first = self.engine.layout_flash
        self.signals.configure({"layout_colors": {"ru": [1, 2, 3]}, "layout_flash_seconds": 5})
        self.assertEqual(self.engine.layout_flash, first)
        self.engine.flash_layout("en")
        self.assertEqual(self.engine.layout_flash.language, "en")
        self.assertEqual(self.engine.layout_flash.seconds, 5)
        self.engine.flash_layout("ru")
        self.assertEqual(self.engine.layout_flash.rgb, (1, 2, 3))

    def test_flash_restores_hardware_effect_without_saving_or_rewriting_colors(self):
        self.lighting.apply_effect({"mode": 2, "rgb": [0, 255, 0]})
        self.engine.flash_layout("ru")
        flash = self.engine.layout_flash
        with (
            patch.object(self.dm.kb, "light_mode") as restore,
            patch.object(self.dm.kb, "write_user_light") as colors,
        ):
            self.engine._draw(flash.started)
            restore.assert_not_called()
            self.engine._draw(flash.until)
            restore.assert_called_once_with(
                mode=2, rgb=[0, 255, 0], colorful=1, brightness=5, speed=3, direction=0, save=False
            )
            self.engine._draw(flash.until + 1)
            self.assertEqual(restore.call_count, 1)
            colors.assert_not_called()
            self.assertIsNone(self.engine.frame_now())

    def test_flash_restores_user_mode_and_retries_after_busy_device(self):
        self.lighting.apply_colors({"colors": {"1": [50, 20, 200]}, "brightness": 3})
        self.engine.flash_layout("en")
        flash = self.engine.layout_flash
        self.engine._draw(flash.started)
        with patch.object(self.dm, "try_run", return_value=None):
            self.engine._draw(flash.until)
        self.assertTrue(self.engine._hardware_restore_pending)
        with patch.object(self.dm.kb, "user_light_mode") as restore:
            self.engine._draw(flash.until + 1)
            restore.assert_called_once_with(brightness=3, save=False)
        self.assertFalse(self.engine._hardware_restore_pending)

    def test_disabling_layout_signal_dismisses_active_flash(self):
        self.engine.flash_layout("ru")
        self.engine._draw(time.monotonic())
        self.signals.configure({"layout_flash": False})
        self.assertIsNone(self.engine.layout_flash)
        self.engine._draw(time.monotonic() + 0.1)
        self.assertEqual(self.engine.overlay, "сплошной цвет")

    def test_layout_flash_takes_priority_over_held_modifiers(self):
        self.engine.watcher.held = {0xA2}
        self.engine.watcher.mods_since = time.monotonic() - 2
        self.engine.flash_layout("ru")
        self.engine._draw(time.monotonic())
        self.assertEqual(self.engine.overlay, "раскладка RU")

    def test_language_variants_and_unknown_identifiers(self):
        for value, expected in (
            (0x0419, "ru"),
            (0x0409, "en"),
            (0x0809, "en"),
            (0x040C, "other"),
            (0x12340419, "other"),
        ):
            with self.subTest(value=value):
                self.assertEqual(language_key(value), expected)

    def test_foreground_language_change_uses_saved_signal_settings(self):
        self.signals.configure({"layout_colors": {"en": [4, 200, 80]}, "layout_flash_seconds": 2.3})
        with patch("studio.live.platform_api.foreground", return_value=("editor", 0x0419)):
            self.engine._read_foreground(self.store.get("smart"))
            self.assertIsNone(self.engine.layout_flash)
        with patch("studio.live.platform_api.foreground", return_value=("editor", 0x0409)):
            self.engine._read_foreground(self.store.get("smart"))
            flash = self.engine.layout_flash
            self.assertEqual(flash.rgb, (4, 200, 80))
            self.assertEqual(flash.seconds, 2.3)
            self.engine._read_foreground(self.store.get("smart"))
            self.assertIs(self.engine.layout_flash, flash)
        self.signals.configure({"layout_flash": False})
        with patch("studio.live.platform_api.foreground", return_value=("editor", 0x0419)):
            self.engine._read_foreground(self.store.get("smart"))
            self.assertIsNone(self.engine.layout_flash)

    @unittest.skipUnless(sys.platform == "darwin", "macOS native backends")
    def test_mac_hint_polling_without_event_tap(self):
        from studio.platforms.macos import api as mac_api

        watcher = mac_api.KeyWatcher(start=False)
        self.engine.watcher = watcher
        with (
            patch.object(
                mac_api.Q, "CGEventSourceFlagsState", return_value=mac_api.MOD_FLAGS["win"] | 0x0008
            ) as flags,
            patch.object(mac_api.time, "monotonic", return_value=100) as clock,
        ):
            self.engine._draw(100)
            self.assertEqual(self.engine.overlay, "сплошной цвет")
            clock.return_value = 100.7
            self.engine._draw(100.7)
            self.assertTrue(self.engine.overlay.startswith("подсказки win"))
            self.assertEqual(self.engine.status()["modifiers"], ["win"])
            self.assertIsNotNone(self.engine.frame_now())
            self.assertIsNone(watcher.tap)
            flags.return_value = 0
            clock.return_value = 101
            self.engine._draw(101)
            self.assertEqual(self.engine.overlay, "сплошной цвет")
            self.assertEqual(self.engine.status()["modifiers"], [])

    def test_releasing_hint_restores_hardware_lighting_immediately(self):
        self.lighting.apply_effect({"mode": 2})
        self.engine.watcher.held = {0xA2}
        self.engine.watcher.mods_since = time.monotonic() - 2
        self.engine._draw(time.monotonic())
        self.assertTrue(self.engine.overlay.startswith("подсказки ctrl"))
        self.engine.watcher.held.clear()
        with patch.object(self.dm.kb, "light_mode") as restore:
            self.engine._draw(time.monotonic())
            self.assertIsNone(self.engine.overlay)
            self.assertIsNone(self.engine.frame_now())
            self.assertFalse(restore.call_args.kwargs["save"])
            self.assertEqual(restore.call_count, 1)

    def test_timer_overrides_background_and_key_only_dismisses_finished_timer(self):
        self.signals.timer({"minutes": 1})
        start = self.engine.timer["start"]
        self.engine._on_key(0x41)
        self.assertTrue(self.engine.timer_status()["running"])
        self.engine._draw(start + 0.1)
        self.assertTrue(self.engine.overlay.startswith("таймер"))
        with patch("studio.live.time.monotonic", return_value=start + 61):
            self.engine._draw(start + 61)
            self.assertTrue(self.engine.timer_status()["ringing"])
            self.assertEqual(self.engine.overlay, "таймер: время вышло")
            self.engine._on_key(0x41)
            self.assertFalse(self.engine.timer_status()["ringing"])
            self.engine._draw(start + 61)
            self.assertEqual(self.engine.overlay, "сплошной цвет")

    def test_timer_can_be_cancelled_and_expired_signal_stops_itself(self):
        self.signals.timer({"minutes": 1})
        self.signals.timer({"cancel": True})
        self.assertIsNone(self.engine.timer)
        self.signals.timer({"minutes": 1})
        self.engine._draw(self.engine.timer["start"] + 182)
        self.assertIsNone(self.engine.timer)
        self.assertEqual(self.engine.overlay, "сплошной цвет")


if __name__ == "__main__":
    unittest.main()
