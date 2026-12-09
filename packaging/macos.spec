"""Описание macOS-сборки для запуска через общий скрипт packaging/build.py"""

import os
import pathlib
import sysconfig
from PyInstaller.utils.hooks import copy_metadata

root = pathlib.Path(SPECPATH).parent
arch = os.environ["LUNACY_BUILD_ARCH"]
version = os.environ["LUNACY_BUILD_VERSION"]
icon = os.environ.get("LUNACY_BUILD_ICON")
licenses = []
for distribution in (
    "hidapi",
    "Pillow",
    "psutil",
    "pyobjc-core",
    "pyobjc-framework-Cocoa",
    "pyobjc-framework-Quartz",
    "certifi",
    "pyinstaller",
):
    licenses += copy_metadata(distribution)
python_license = pathlib.Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
if python_license.is_file():
    licenses.append((str(python_license), "licenses/Python"))

a = Analysis(
    [str(root / "studio" / "main.py")],
    pathex=[str(root)],
    datas=[(str(root / "studio" / name), "studio/" + name) for name in ("ui", "data", "assets")]
    + [(str(root / "LICENSE"), "."), (str(root / "THIRD_PARTY_NOTICES.md"), ".")]
    + licenses,
    hiddenimports=[
        "hid",
        "PIL.Image",
        "PIL.ImageGrab",
        "psutil",
        "AppKit",
        "Quartz",
        "Foundation",
        "certifi",
    ],
    excludes=[
        "studio.platforms.windows",
        "lunacy.transport.windows",
        "lunacy.image_backends.windows",
        "tkinter",
        "matplotlib",
        "numpy",
        "scipy",
        "IPython",
        "pytest",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LunacyStudio",
    console=False,
    target_arch=arch,
    codesign_identity=os.environ.get("LUNACY_CODESIGN_IDENTITY") or None,
    entitlements_file=str(root / "packaging" / "macos-entitlements.plist"),
)
collection = COLLECT(exe, a.binaries, a.datas, name="LunacyStudio")
app = BUNDLE(
    collection,
    name="Lunacy Studio.app",
    icon=icon,
    bundle_identifier="io.github.ninezeroshine.lunacy-studio",
    version=version,
    info_plist={
        "CFBundleShortVersionString": version,
        "CFBundleVersion": version,
        "LSMinimumSystemVersion": "11.0",
        "LSUIElement": True,
        "NSHighResolutionCapable": True,
        "NSInputMonitoringUsageDescription": "Подсказки сочетаний и счётчики нажатий без записи текста.",
        "NSAccessibilityUsageDescription": "Глобальные сочетания и воспроизведение ваших макросов.",
    },
)
