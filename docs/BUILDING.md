# Сборка Windows и macOS

[Главная](../README.md) · [Установка](INSTALLATION.md) · [Разработка](DEVELOPMENT.md)

Сборка включает Python и зависимости внутрь приложения. На компьютере пользователя они не нужны. Windows собирается на Windows, macOS на macOS; скрипт не выполняет сборку для другой операционной системы.

## Требования

| Цель | Среда | Дополнительно |
|---|---|---|
| Windows x64 | Windows 10/11 x64, Python 3.11+ | Inno Setup 6 для установщика; C# из .NET Framework 4 |
| macOS ARM64 | Mac, Python 3.12 ARM64 | Зависимости `packaging/requirements_macos.txt` |
| macOS Intel | Mac, Python 3.12 x86_64 | Зависимости той же архитектуры |
| Тесты интерфейса | Любая из этих сред | Node.js 22+ |
| Проверки оформления | Python 3.11+ | `requirements_dev.txt` |

Все команды ниже выполняются из корня репозитория. При первой сборке нужен интернет для загрузки зависимостей. Для установки готового приложения используйте [отдельное руководство](INSTALLATION.md).

## 1. Получите исходники

```bash
git clone https://github.com/ninezeroshine/lunacy-studio.git
cd lunacy-studio
```

Версия результата берется из `studio/version.py`. Для локальной проверки менять ее не нужно.

## 2. Подготовьте среду

### Windows: PowerShell

Проверьте Python и Node.js:

```powershell
python --version
node --version
```

Сервис Windows использует только стандартную библиотеку. Виртуальное окружение и pip-зависимости для приложения не требуются. Полный установщик собирает Inno Setup 6. Скрипт ищет `ISCC.exe` в `PATH`, Program Files и `%LOCALAPPDATA%\Programs\Inno Setup 6`.

Компилятор C# ожидается в `%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe`. При отсутствии установите компонент .NET Framework 4. Для ZIP без установщика Inno Setup не нужен.

### macOS: Terminal

Используйте Python 3.12 нужной архитектуры:

```bash
python3 --version
python3 -c 'import platform; print(platform.machine())'
node --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r packaging/requirements_macos.txt
```

Для Apple Silicon команда должна вывести `arm64`, для Intel `x86_64`. Нельзя установить ARM-зависимости и затем запросить Intel-сборку одним флагом. Отдельная архитектура требует отдельного окружения. На Apple Silicon допустимо x86_64-окружение через уже установленную Rosetta; CI собирает архитектуры на отдельных исполнителях.

В зависимости входят HIDAPI, PyObjC, Pillow, psutil, certifi и PyInstaller. Версии закреплены в файле требований. Системные `arch`, `ditto` и `codesign` доступны на macOS; Xcode для обычной сборки не нужен. Он или Command Line Tools потребуются для `xcrun notarytool` при нотариализации.

## 3. Проверьте проект

На обеих платформах:

```bash
python tools/check_repository.py
python packaging/run_tests.py
```

Тесты используют заглушки клавиатуры и ввода, временные профили и локальный HTTP-сервер. Они не записывают данные в реальную клавиатуру и не требуют разрешений на глобальный перехват. Порты локального сервера должны быть доступны среде запуска.

Для проверки форматирования и импортов:

```bash
python -m pip install -r requirements_dev.txt
python -m ruff check studio lunacy packaging tests tools
python -m ruff format --check studio lunacy packaging tests tools
```

## 4. Соберите нужную цель

### Windows: установщик и ZIP

```powershell
python packaging/build.py --target windows
```

Без установщика:

```powershell
python packaging/build.py --target windows --no-installer
```

Без `--target` скрипт выбирает текущую систему автоматически.

Скрипт загружает официальный `python-3.11.9-embed-amd64.zip` в `build/windows/cache/`, проверяет закрепленную SHA-256, копирует приложение в `build/windows/stage/`, собирает C#-запускатель и проверяет импорт сервиса встроенным Python. Затем создает ZIP и, если включено, запускает Inno Setup.

| Результат | Расположение |
|---|---|
| Установщик | `dist/LunacyStudio-Setup-X.Y.Z.exe` |
| Переносимый архив | `dist/LunacyStudio-X.Y.Z-portable.zip` |
| Контрольные суммы Windows | `dist/SHA256SUMS.txt` |
| Папка для проверки до упаковки | `build/windows/stage/` |

При `--no-installer` EXE-установщик не создается. Для проверки запустите EXE из `build/windows/stage/` либо распакуйте ZIP в новую папку. Не переносите один запускатель отдельно от `runtime` и `app`.

### macOS: Apple Silicon

В активированном ARM64-окружении:

```bash
python packaging/build.py --target macos --arch arm64
```

### macOS: Intel

В активированном x86_64-окружении:

```bash
python packaging/build.py --target macos --arch x86_64
```

Скрипт создает ICNS из существующей иконки, запускает PyInstaller с целевой архитектурой, включает ресурсы и лицензии, выполняет `--smoke-test` готового бинарника и проверяет подпись через `codesign --verify --deep --strict`. Архив создает `ditto` с сохранением прав запуска и символических ссылок.

| Результат | Расположение |
|---|---|
| Приложение ARM64 | `dist/macOS-arm64/Lunacy Studio.app` |
| Архив ARM64 | `dist/LunacyStudio-X.Y.Z-macOS-arm64.zip` |
| Приложение Intel | `dist/macOS-x86_64/Lunacy Studio.app` |
| Архив Intel | `dist/LunacyStudio-X.Y.Z-macOS-x86_64.zip` |
| Суммы одной архитектуры | `dist/SHA256SUMS-macOS-<arch>.txt` |
| Временные файлы | `build/macos/` |

Проверка `--smoke-test` не открывает USB, браузер или пользовательский профиль. Обычный запуск проверяется отдельно: перенесите `.app` в Applications и откройте ее. Необходимые разрешения перечислены в [руководстве по установке](INSTALLATION.md).

## 5. Проверьте контрольные суммы

Windows, для выбранного файла:

```powershell
Get-FileHash .\dist\LunacyStudio-X.Y.Z-portable.zip -Algorithm SHA256
```

Сравните результат со строкой того же файла в `dist/SHA256SUMS.txt`.

macOS, после ARM64-сборки:

```bash
cd dist
shasum -a 256 -c SHA256SUMS-macOS-arm64.txt
cd ..
```

Для Intel замените `arm64` на `x86_64`. Общий `SHA256SUMS.txt` для всех платформ формируется в задаче публикации GitHub Actions.

## Подпись и нотариализация macOS

Обычная сборка получает ad-hoc подпись и не требует аккаунта Apple. Для распространения с Developer ID сертификат должен уже находиться в Keychain:

```bash
export LUNACY_CODESIGN_IDENTITY="Developer ID Application: ИМЯ (TEAMID)"
python packaging/build.py --target macos --arch arm64
```

Для нотариализации подготовьте профиль `notarytool` в Keychain и укажите его имя:

```bash
python packaging/build.py --target macos --arch arm64 --notary-profile lunacy-release
```

Скрипт отправит подписанный ZIP, дождется результата, выполнит `stapler` для `.app` и пересоздаст архив с новой контрольной суммой. Пароли и сертификаты в репозиторий не добавляются. Текущий CI не настраивает Developer ID автоматически.

## Частые ошибки сборки

| Ошибка | Причина и действие |
|---|---|
| Не найден `ISCC.exe` | Установить Inno Setup 6 либо добавить `--no-installer` |
| Не найден `csc.exe` | Проверить .NET Framework 4 и 64-битную Windows |
| Не совпала SHA-256 Python | Сборка остановлена до упаковки; проверить источник загрузки и сеть, не подменять закрепленную сумму на случайную |
| Не найдены `hid`, `Quartz`, `PIL` | Активировать Mac-окружение и поставить зависимости из файла требований |
| Несовместимая архитектура | Проверить `platform.machine()` и заново создать окружение нужной архитектуры |
| Не найден `node` | Установить Node.js 22+ для запуска тестов интерфейса |
| Тесты не могут открыть порт | Разрешить локальный сервер на `127.0.0.1` в среде запуска |
| `notarytool` не видит профиль | Проверить имя профиля, Keychain и доступность `xcrun` |

Очистить промежуточную сборку можно удалением `build/` при закрытых сборочных процессах. Это также удалит кэш загрузок и созданные внутри него окружения. Готовые файлы в `dist/` и данные пользователя от этого не изменятся.

## Проверки GitHub Actions

На каждый push в `main` и pull request обычный CI проверяет Windows и macOS Intel. Новый запуск для той же ветки отменяет устаревшие проверки.

Apple Silicon проверяется отдельно: в Actions откройте `CI macOS ARM64`, нажмите `Run workflow` и выберите ветку. Ручной workflow должен сначала появиться в основной ветке репозитория. Очередь ARM не задерживает обычный CI. При выпуске по тегу обе архитектуры macOS по-прежнему обязательны.

Если задача показывает `Queued` и шаги еще не начались, GitHub пока не выделил исполнитель. Лимит выполнения 30 минут действует после начала работы и не ограничивает очередь. Устаревший запуск можно отменить через `Cancel workflow`; при нехватке Mac повторите его позже. Доступность исполнителей описана в [документации GitHub](https://docs.github.com/en/actions/reference/runners/github-hosted-runners).

## Выпуск

1. Выполните проверки из раздела 3 и проверьте готовое приложение обычным запуском
2. Добавьте раздел `## [X.Y.Z] - дата` в `CHANGELOG.md` и закоммитьте изменения
3. Выполните `python packaging/release.py X.Y.Z`, когда готовы отправить выпуск в `origin`

Скрипт обновляет `studio/version.py`, создает коммит и аннотированный тег `vX.Y.Z`, отправляет ветку и тег. Он не предназначен для локальной сборки. Тег запускает независимые задачи Windows, ARM64 и Intel; после их успеха отдельная задача публикует установщик, portable ZIP, два Mac ZIP и общий `SHA256SUMS.txt`.

У опубликованного выпуска не заменяйте тег и файлы: исправление выпускайте с новым номером. Если задача Actions упала без изменения кода, повторите неудавшиеся задачи. После публикации проверьте все четыре файла, суммы, первый запуск на целевых системах и выбор архитектуры при обновлении. На Mac отдельно проверьте Gatekeeper на скачанном архиве.

## Статус платформ

| Проверка | Результат |
|---|---|
| ARM64: тесты, сборка, ресурсы, меню, API, один экземпляр и выход | Проверены на macOS 15.1.1 |
| x86_64: те же проверки | Выполнены через Rosetta на Apple Silicon |
| USB на ARM64, прошивка 1.19 | Обнаружение, версия, сохранение цветов и переключение между программным и аппаратным светом проверены |
| Отдельный Intel Mac и минимум macOS 11 | Еще не проверены |
| Остальные USB-операции, системные разрешения и Gatekeeper скачанного выпуска | Требуют отдельного прогона |

Перед стабильным Mac-выпуском проверьте переподключение, раскладку с восстановлением, изображение в слоте 2, модификаторы и цифровой Enter в макросах, Ambilight и автозапуск. Успешная сборка не заменяет проверку на оборудовании.
