# Сторонние компоненты

Lunacy Studio распространяется по лицензии MIT (файл `LICENSE`). Внутри программы есть чужие компоненты, у каждого своя лицензия.

| Компонент | Где | Лицензия |
|---|---|---|
| Python 3.11 (встраиваемый дистрибутив с python.org) | `runtime/` в установленной программе | [PSF License](https://docs.python.org/3/license.html) |
| Python 3.12 | Внутри macOS `.app` | [PSF License](https://docs.python.org/3/license.html) |
| HIDAPI и Python binding hidapi | Внутри macOS `.app` | HIDAPI: BSD-3-Clause (из доступных лицензий); binding: BSD-3-Clause, тексты в метаданных пакета |
| PyObjC (Cocoa, Quartz) | Внутри macOS `.app` | MIT, тексты в метаданных пакетов |
| Pillow | Внутри macOS `.app` | HPND и лицензии встроенных кодеков, тексты в метаданных пакета |
| psutil | Внутри macOS `.app` | BSD-3-Clause, текст в метаданных пакета |
| certifi / Mozilla CA bundle | Внутри macOS `.app` | MPL-2.0, текст в метаданных пакета |
| PyInstaller bootloader | Внутри macOS `.app` | GPL-2.0-or-later с исключением для собранных приложений |
| Шрифт Inter (Rasmus Andersson и авторы Inter) | `studio/ui/fonts/` | SIL Open Font License 1.1, текст в `studio/ui/fonts/OFL.txt` |
| anatomy kit (`iso-kit`) - изометрические рисунки | `studio/ui/vendor/anatomy/` | MIT, текст в `studio/ui/vendor/anatomy/LICENSE.txt` |
| Transitions.dev - переход при открытии страниц | `studio/ui/vendor/transitions/` | Лицензия Transitions.dev: использовать в своем продукте можно, публиковать как отдельную библиотеку переходов нельзя. Текст в `studio/ui/vendor/transitions/LICENSE.txt` |

## Откуда взяты картинки

- Набор графики экрана (`studio/assets/graphics/`) нарисован кодом в [`tools/build_pack.py`](tools/build_pack.py). Цифры и подписи в нем растрированы шрифтом Bahnschrift, который входит в Windows.
- Рисунок луны и готовые фоны для экранчика (`studio/ui/assets/`) сгенерированы нейросетью Seedream для этого проекта и доработаны кодом.
- Иллюстрация клавиатуры в интерфейсе нарисована кодом по фотографиям своей клавиатуры.

## Торговые марки

Lunacy Studio - неофициальная программа. Она не связана с производителем клавиатуры Lunacy In Space, не одобрена и не поддерживается им. «Lunacy» и названия моделей - торговые марки их владельцев; здесь они названы только затем, чтобы было понятно, с какой клавиатурой работает программа.

Протокол клавиатуры восстановлен для совместимости: разбором фирменной программы и прошивки родственной клавиатуры и наблюдением за обменом с клавиатурой. Файлов и картинок производителя в репозитории нет, названия встроенных эффектов совпадают с названиями в его программе, чтобы их было легко узнать.
