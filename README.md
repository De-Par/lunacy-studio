<p align="center"><img src="docs/images/banner.png" alt="Lunacy Studio: клавиши, макросы, подсветка и экран Lunacy In Space 98 в одном приложении"></p>

<p align="center">
  <a href="https://github.com/ninezeroshine/lunacy-studio/releases/latest"><img alt="Последняя версия" src="https://img.shields.io/github/v/release/ninezeroshine/lunacy-studio?label=%D0%B2%D0%B5%D1%80%D1%81%D0%B8%D1%8F&color=e0c48c&labelColor=0f1628"></a>
  <a href="https://github.com/ninezeroshine/lunacy-studio/actions/workflows/ci.yml"><img alt="Проверки проекта" src="https://img.shields.io/github/actions/workflow/status/ninezeroshine/lunacy-studio/ci.yml?branch=main&label=CI&labelColor=0f1628"></a>
  <a href="https://github.com/ninezeroshine/lunacy-studio/releases"><img alt="Скачивания" src="https://img.shields.io/github/downloads/ninezeroshine/lunacy-studio/total?label=%D1%81%D0%BA%D0%B0%D1%87%D0%B8%D0%B2%D0%B0%D0%BD%D0%B8%D1%8F&color=9eacce&labelColor=0f1628"></a>
  <a href="LICENSE"><img alt="Лицензия MIT" src="https://img.shields.io/badge/license-MIT-9eacce?labelColor=0f1628"></a>
</p>

<h3 align="center">Ваша клавиатура. Ваши привычки.</h3>

<p align="center">Клавиши, макросы, свет и маленький экран Lunacy In Space 98 в одном приложении.<br>Неофициальная альтернатива фирменной программе, с локальным хранением настроек.</p>

<p align="center">
  <a href="https://github.com/ninezeroshine/lunacy-studio/releases/latest"><strong>Скачать</strong></a> ·
  <a href="docs/INSTALLATION.md">Установка</a> ·
  <a href="docs/BUILDING.md">Собрать из исходников</a> ·
  <a href="README.en.md">English</a>
</p>

![Lunacy Studio в работе: обзор, клавиши, макросы и подсветка](docs/images/demo.webp)

## Настройте под себя

| Задача | Что дает Studio |
|---|---|
| Удобнее работать | Переназначение клавиш и слоя Fn, сочетания, мультимедиа и кнопки мыши |
| Меньше повторять | Запись макросов, создание из текста, паузы и наглядное проигрывание |
| Быстрее ориентироваться | 20 эффектов, цвета отдельных клавиш, подсказки сочетаний и сигнал раскладки со своими цветами и длительностью |
| Сделать экран своим | Видео, GIF, изображения, рисунки и 12 анимированных узоров с библиотекой готовых работ |
| Не пропускать важное | Фокус-таймер с индикацией на клавиатуре и тепловая карта нажатий |
| Сохранить результат | Именованные профили, экспорт и перенос на другой компьютер |

## Выберите сборку

Готовому приложению не нужны отдельно установленные Python и библиотеки. Файлы доступны на [странице выпуска](https://github.com/ninezeroshine/lunacy-studio/releases/latest), если соответствующая сборка уже опубликована.

| Система | Файл | Статус |
|---|---|---|
| Windows 10 / 11, x64 | `LunacyStudio-Setup-X.Y.Z.exe` | Установщик |
| Windows без установки | `LunacyStudio-X.Y.Z-portable.zip` | Распаковать и запустить `LunacyStudio.exe` |
| macOS, Apple Silicon | `LunacyStudio-X.Y.Z-macOS-arm64.zip` | Предварительный порт для M1 и новее |
| macOS, Intel | `LunacyStudio-X.Y.Z-macOS-x86_64.zip` | Предварительный порт для x86_64 |

**Начните с кабеля USB.** Подключите клавиатуру, поставьте переключатель в среднее положение и закройте фирменную программу, включая ее значок в трее. По Bluetooth настройка недоступна, через 2.4G нельзя загрузить экран.

Windows проверена с Lunacy In Space 98 на прошивке 1.12. На Mac ARM64 с прошивкой 1.19 проверены обнаружение и сохранение цветов; состояние остальных проверок описано в [руководстве сборки](docs/BUILDING.md#статус-платформ). Подробные шаги: [установка и первый запуск](docs/INSTALLATION.md).

## Собрать самому

Установите Python 3.12 и Node.js 22+, затем выполните в Terminal или Git Bash:

```bash
./test.sh
./build.sh
```

Скрипты подготовят окружение и зависимости; готовые файлы появятся в `dist/`. Параметры для обеих Mac-архитектур и Windows: [сборка](docs/BUILDING.md).

## Посмотрите, как это устроено

| Клавиши и слой Fn | Макросы с лентой времени |
|:---:|:---:|
| ![Переназначение клавиш на карте клавиатуры](docs/images/keys.jpg) | ![Редактор и проигрывание макроса](docs/images/macros.jpg) |

| Свет под ваше рабочее место | Экран с вашими изображениями |
|:---:|:---:|
| ![Настройка эффектов и цвета подсветки](docs/images/light.jpg) | ![Редактор изображения и узоры для экрана](docs/images/screen.jpg) |

<details>
<summary>Сигналы и настройки</summary>

| Сигналы без лишних уведомлений | Настройки клавиатуры и профили |
|:---:|:---:|
| ![Подсказки сочетаний и сигналы](docs/images/signals.jpg) | ![Настройки на наглядных схемах](docs/images/settings.jpg) |

</details>

## Что нужно знать перед первой записью

- Клавиши и макросы сначала остаются черновиком. Кнопка **«Записать в клавиатуру»** применяет изменения; работают Ctrl + S и Cmd + S
- Аппаратные назначения сохраняются в клавиатуре. Живой свет, сигналы, таймер выключения подсветки и макросы на сочетаниях требуют запущенную Studio
- Загрузка в **слот 1** удаляет заводскую анимацию этого слота. Для первого изображения выберите слот 2
- Экспериментальная графика и «Живые числа» выключены по умолчанию: они заменяют заводские картинки во флеш-памяти, резервной копии нет

Приложение хранит настройки, профили, библиотеку и журнал локально. Проверки обновлений и загрузки новых версий в программе нет. Пути данных, замена версии и удаление описаны в [руководстве по установке](docs/INSTALLATION.md).

## Для тех, кто хочет разобраться

- [Как собирать и проверять проект](docs/BUILDING.md): Windows, macOS ARM64 и Intel, зависимости, команды и результаты
- [Как устроен код](docs/DEVELOPMENT.md): пакеты, поток данных, тесты и правила изменений
- [Описание команд клавиатуры](docs/PROTOCOL.md) и [порядок выпуска](docs/BUILDING.md#выпуск)
- [Сообщить об ошибке](https://github.com/ninezeroshine/lunacy-studio/issues/new/choose) или [помочь с кодом](CONTRIBUTING.md)

Lunacy Studio не связана с производителем клавиатуры и им не одобрена. Протокол восстановлен для совместимости; файлы производителя в проект не входят. Код распространяется по [MIT](LICENSE), сторонние компоненты перечислены в [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
