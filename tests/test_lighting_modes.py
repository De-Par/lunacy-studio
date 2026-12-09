"""Проверяет переключение живого фона на аппаратные цвета без USB и фоновых потоков"""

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


if __name__ == "__main__":
    unittest.main()
