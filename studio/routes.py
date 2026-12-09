"""Явное соответствие HTTP-маршрутов прикладным операциям"""

from dataclasses import dataclass
from collections.abc import Callable
import os
from urllib.parse import unquote
from .services.media import FrameSequence


@dataclass
class ApiRoutes:
    get: dict[str, Callable]
    post: dict[str, Callable]
    binary: dict[str, Callable]


def bind_routes(app):
    def decode_frames(body, headers):
        try:
            delays = [
                int(value) for value in headers.get("X-Delays", "").split(",") if value.strip()
            ]
        except ValueError:
            raise ValueError("X-Delays: задержки кадров - целые числа в мс через запятую")
        return FrameSequence(
            body=body,
            name=os.path.basename(unquote(headers.get("X-Filename", "кадры")))[-60:] or "кадры",
            source=headers.get("X-Source", "editor"),
            delays=delays,
        )

    def upload_file(body, headers):
        return app.screen.upload_file(
            body,
            filename=unquote(headers.get("X-Filename", "image")),
            slot=headers.get("X-Slot", "2"),
            fit=headers.get("X-Fit", "cover"),
        )

    def upload_frames(body, headers):
        return app.media.upload_frames(
            decode_frames(body, headers), slot=headers.get("X-Slot", "2")
        )

    def save_frames(body, headers):
        return app.media.save(decode_frames(body, headers))

    return ApiRoutes(
        get={
            "/api/device": app.system.device_info,
            "/api/profiles": app.profiles.list,
            "/api/stats": app.signals.stats,
            "/api/live/frame": app.signals.frame,
            "/api/screen/backgrounds": app.screen.backgrounds,
            "/api/claude/hooks": app.signals.hooks_status,
            "/api/screen/graphics": app.screen.graphics,
            "/api/library": app.media.list,
            "/api/update": app.system.update,
            "/api/state": app.state.snapshot,
            "/api/status": app.state.status,
        },
        post={
            "/api/keymap/commit": app.configuration.commit_keymap,
            "/api/library/upload": app.media.upload,
            "/api/library/rename": app.media.rename,
            "/api/library/delete": app.media.delete,
            "/api/macros": app.configuration.save_macros,
            "/api/macros/from_text": app.configuration.from_text,
            "/api/macros/triggers": app.configuration.set_triggers,
            "/api/lighting/effect": app.lighting.apply_effect,
            "/api/lighting/user": app.lighting.apply_colors,
            "/api/lighting/preview": app.lighting.preview,
            "/api/lighting/name": app.lighting.rename_effect,
            "/api/screen/display": app.screen.set_display,
            "/api/screen/time": app.screen.sync_time,
            "/api/settings": app.configuration.apply_settings,
            "/api/smart": app.signals.configure,
            "/api/heatmap/reset": app.signals.reset_heatmap,
            "/api/autostart": app.system.set_autostart,
            "/api/quit": app.system.quit,
            "/api/profiles/save": app.profiles.save,
            "/api/profiles/apply": app.profiles.apply,
            "/api/profiles/delete": app.profiles.delete,
            "/api/profiles/rename": app.profiles.rename,
            "/api/profiles/import": app.profiles.import_document,
            "/api/factory": app.profiles.reset_factory,
            "/api/screen/upload_builtin": app.screen.upload_builtin,
            "/api/live/flash": app.signals.flash,
            "/api/timer": app.signals.timer,
            "/api/screen/graphics/write": app.screen.write_graphics,
            "/api/experimental": app.system.experimental,
            "/api/update/check": app.system.update_check,
            "/api/update/install": app.system.update_install,
            "/api/update/settings": app.system.update_settings,
            "/api/claude/hooks/install": app.signals.install_hooks,
            "/api/claude/hooks/uninstall": app.signals.uninstall_hooks,
            "/api/claude": app.signals.claude_event,
        },
        binary={
            "/api/screen/upload": upload_file,
            "/api/screen/upload_frames": upload_frames,
            "/api/library/save": save_frames,
        },
    )
