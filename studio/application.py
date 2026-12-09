"""Создает сервисы приложения и связывает их зависимости"""

from .jobs import BackgroundJob
from .updater import Updater
from .services.configuration import ConfigurationService
from .services.lighting import LightingService
from .services.media import MediaService
from .services.profiles import ProfileService
from .services.screen import ScreenService
from .services.signals import SignalService
from .services.state import StateService
from .services.system import SystemService


class Application:
    def __init__(self, store, device_manager, engine, on_quit):
        self.store = store
        self.device_manager = device_manager
        self.engine = engine
        self.jobs = BackgroundJob()
        self.updater = Updater(store, on_quit)
        self.jobs.blocked = self.updater.busy
        self.configuration = ConfigurationService(store, device_manager, engine)
        self.system = SystemService(store, device_manager, self.jobs, self.updater, on_quit)
        self.lighting = LightingService(store, device_manager, engine, self.configuration)
        self.signals = SignalService(store, engine)
        self.screen = ScreenService(
            store, device_manager, engine, self.jobs, self.configuration, self.system
        )
        self.media = MediaService(self.screen)
        self.profiles = ProfileService(store, self.configuration, self.jobs)
        self.state = StateService(
            store, device_manager, engine, self.jobs, self.updater, self.system
        )
