<div align="center">

<img src="docs/assets/og-cover.png" alt="PrismTools — Fast Native Windows Desktop Multitool" width="840">

# PrismTools v0.17.1

**Быстрый нативный настольный мультитул для Windows без WebView, рекламы и подписок.**  
**Fast native Windows desktop multitool with zero WebView overhead and 0% idle CPU.**

[![Version](https://img.shields.io/badge/version-v0.17.1-2bd685?style=flat-square)](CHANGELOG.md)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-38bdf8?style=flat-square)](#установка-и-запуск)
[![Stack](https://img.shields.io/badge/stack-Python%203.11%20%2B%20PySide6-f2bf38?style=flat-square)](#стек-и-архитектура)
[![Idle CPU](https://img.shields.io/badge/idle%20CPU-0%25-2bd685?style=flat-square)](#ключевые-инженерные-принципы)
[![Website](https://img.shields.io/badge/site-prismtools.gorbach--dev.ru-f05a54?style=flat-square)](https://prismtools.gorbach-dev.ru/)

[🌐 Официальный сайт](https://prismtools.gorbach-dev.ru/) · [⬇ Скачать установщик (`PrismTools-Setup.exe`)](https://github.com/whitewolf06/PrismTools/releases/latest/download/PrismTools-Setup.exe) · [📋 История изменений](CHANGELOG.md) · [🇺🇸 English Website](https://prismtools.gorbach-dev.ru/en/)

</div>

---

## О проекте

**PrismTools** объединяет 10 инструментов в одном лёгком нативном приложении на **Qt 6 (PySide6)** со встроенными портативными движками **FFmpeg / FFprobe** и **yt-dlp**.

По умолчанию в правой панели видны все десять инструментов. Нажмите ⓘ рядом с названием, чтобы узнать, как пользоваться инструментом. Скрыть его можно через «Модули» над рабочей папкой или правой кнопкой мыши. Скрытый инструмент исчезает из меню и мини-трея, а его глобальные горячие клавиши освобождаются.

---

## Модули

| # | Модуль | Возможности | Горячая клавиша |
|---|--------|-------------|-----------------|
| **01** | **Скриншоты и редактор** | Захват области, монитора или всех экранов на мультимониторных системах, мгновенное копирование в буфер (`Ctrl+V`), компактный тост, быстрый редактор (стрелки, рамки, маркер, карандаш, текст, мозаика-размытие, обрезка) и библиотека в 3 режимах (`Список / Плитка / Крупно`). | `Alt + Shift + S` / `F` |
| **02** | **Запись экрана** | Запись области экрана в **MP4** со звуком ПК и микрофона или в **GIF**. | `Alt + Shift + R` |
| **03** | **Сжатие видео** | Сжатие ролика для Telegram, уменьшение разрешения до 720p, удаление звука и создание GIF. | — |
| **04** | **Конвертер изображений** | Пакетная конвертация и сжатие в `WebP`, `JPG`, `PNG` и многоразмерный `ICO (16..256 px)`, ресайз, очистка EXIF/GPS-метаданных и автоподхват скриншотов. | — |
| **05** | **Мультисервисный загрузчик** | Единая строка URL для YouTube, YT Music, VK Видео, Rutube, SoundCloud, Twitch, Bandcamp, TikTok: превью, плейлисты, `MP4` / `MP3`, прокси, cookies и обновление `yt-dlp` в 1 клик. | — |
| **06** | **Видео → MP3** | Пакетное извлечение аудио из `MP4`, `MKV`, `MOV`, `AVI`, `WebM` перетаскиванием (`128–320 кбит/с`) с прогрессом по каждому файлу. | — |
| **07** | **Нарезка аудио** | Выбор фрагмента по звуковой волне, прослушивание и сохранение отрезка из аудио или видео в MP3. | — |
| **08** | **Нарезка видео** | Выбор границ на шкале, предпросмотр и сохранение фрагмента в MP4 со звуком или без него. | — |
| **09** | **Офлайн Dev-карман** | 100% локальные утилиты без отправки данных в сеть: Unified Diff с подсветкой, JSON-форматтер/валидатор, Base64 / URL / JWT-декодер, генератор паролей и UUID, MD5/SHA-хеши, Unix Timestamp. | — |
| **10** | **Пипетка цвета** | Мультимониторная лупа `11×11` поверх любых окон: клик копирует `HEX`, `Shift + клик` — `RGB`, история палитры и конвертация `HEX / RGB / HSL`. | `Alt + Shift + C` |

---

## Ключевые инженерные принципы

- **0% CPU в простое:** нативный Qt 6 без Chromium/WebView, глобальные хоткеи работают через события Win32 `RegisterHotKey` без поллинга.
- **Single Instance:** защита через `QLocalServer` — повторный запуск разворачивает активное окно и не плодит дубликаты в трее.
- **Сквозная медиа-библиотека:** единая рабочая директория (`Screenshots`, `Recordings`, `Images`, `YouTube`, `MP3`, `Clips`) с независимым переопределением под каждый инструмент и мгновенной передачей созданных файлов между разделами.
- **Мультиязычность (RU / EN):** автоопределение локали Windows при первом запуске и живое переключение в *Настройки → Оформление*.
- **Автообновления и онлайн-установщик:** версия-независимый `PrismTools-Setup.exe` ставится в `%LOCALAPPDATA%\Programs\PrismTools` без прав администратора и сохраняет `settings.json`.

---

## Стек и архитектура

| Слой | Технологии |
|------|------------|
| **Ядро и UI** | Python 3.11+, PySide6 (Qt 6 Widgets / Multimedia / Network), кастомная тёмная и светлая темы + 4 акцента |
| **Системная интеграция Windows** | Win32 API (`RegisterHotKey`, DWM Dark Titlebar, AppUserModelID), нативный **WASAPI Loopback + Mic** через `ctypes` |
| **Медиа-движки** | Портативные `ffmpeg.exe`, `ffprobe.exe`, `yt-dlp.exe` (хранятся в `bin/`, подтягиваются скриптом) |
| **Сборка и CI/CD** | PyInstaller (`--onedir` для мгновенного запуска + `--onefile` для лёгкого онлайн-установщика), GitHub Actions (`release.yml`, `pages.yml`) |
| **Лендинг (`docs/`)** | Статический двуязычный SEO-сайт на кастомной теме поверх Legato UI CSS, автодеплой на GitHub Pages (`prismtools.gorbach-dev.ru`) |

### Структура репозитория

```text
PrismTools/
├── main.py                     # Точка входа, Single Instance (QLocalServer), загрузка тем/i18n
├── app/                        # Исходный код настольного приложения
│   ├── config.py               # Единый источник APP_VERSION, AppSettings, пути хранилища
│   ├── main_window.py          # Оболочка окна, сайдбар, управление модулями и треем
│   ├── styles.py / icons.py    # Темы (Dark/Light + 4 акцента), кастомные виджеты и иконки
│   ├── i18n.py / i18n_en.py    # Автоопределение локали ОС и RU/EN локализация
│   ├── hotkeys.py              # Глобальные хоткеи Win32 RegisterHotKey
│   ├── wasapi_capture.py       # Нативный захват системного звука (WASAPI Loopback) и микрофона
│   ├── tab_*.py                # Модули (Быстрый старт, Скриншоты, Видео, Изображения, Загрузчик, MP3, Нарезка, Dev, Настройки)
│   ├── modules_dialog.py       # Настройка видимости модулей (+ пресеты)
│   ├── changelog_dialog.py     # Встроенное окно «История изменений»
│   └── updater.py              # Проверка и установка обновлений через GitHub Releases
├── installer/                  # Графический онлайн-установщик PrismTools-Setup.exe
├── scripts/                    # Автоматизация: сборка, загрузка движков, синхронизация метаданных
│   ├── fetch_engines.ps1       # Скачивание портативных ffmpeg/ffprobe/yt-dlp в bin/
│   ├── build_release.ps1       # Сборка PrismTools.exe, портативного ZIP и PrismTools-Setup.exe
│   ├── sync_meta.py            # Единая синхронизация версии и CHANGELOG.md -> приложение + сайт + README
│   └── extract_release_notes.py# Извлечение заметок релиза из CHANGELOG.md для GitHub Releases
├── docs/                       # Исходники лендинга для GitHub Pages (prismtools.gorbach-dev.ru)
├── assets/                     # Иконки приложения, шрифты Legato Sans и сгенерированный changelog.json
├── CHANGELOG.md                # Каноническая история изменений (SemVer)
└── AGENTS.md                   # Инженерные и релизные правила репозитория
```

---

## Установка и запуск

### Для пользователей Windows 10 / 11
Скачайте лёгкий онлайн-установщик [**PrismTools-Setup.exe**](https://github.com/whitewolf06/PrismTools/releases/latest/download/PrismTools-Setup.exe) (или портативный ZIP из [Releases](https://github.com/whitewolf06/PrismTools/releases/latest)) — права администратора не требуются.

### Локальный запуск для разработки (без установки)

```powershell
# 1. Создать виртуальное окружение и установить зависимости
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt

# 2. Подтянуть портативные движки (ffmpeg, ffprobe, yt-dlp) в bin/
.\scripts\fetch_engines.ps1

# 3. Запустить приложение в dev-режиме
.\.venv\Scripts\python.exe main.py --dev
```

В настроенной папке проекта достаточно дважды щёлкнуть **`PrismTools DEV.vbs`**. Приложение запустится из исходников в отдельном окне с пометкой DEV. При первом запуске оно возьмёт настройки из `settings.json`, покажет все модули и отключит автоматическую проверку обновлений. Дальше изменения сохраняются отдельно в `settings.dev.json`. Рабочие папки остаются общими, инструменты создают реальные файлы.

Обычный профиль запускается через `Запуск.vbs`. Если обе копии открыты, глобальные сочетания может удерживать первая. Закройте её, когда закончите работу, и нажмите «Перепроверить» в настройках горячих клавиш второй копии.

### Синхронизация метаданных и сборка релиза

```powershell
# Синхронизировать APP_VERSION и CHANGELOG.md -> assets/changelog.json, docs/assets/changelog.json, README.md
.\.venv\Scripts\python.exe scripts/sync_meta.py

# Собрать PrismTools.exe, портативный ZIP и онлайн-установщик PrismTools-Setup.exe
.\scripts\build_release.ps1
```

---

<div align="center">

Разработано: [**Горбач Дмитрий**](https://gorbach-dev.ru) · Сайт: [prismtools.gorbach-dev.ru](https://prismtools.gorbach-dev.ru/)

</div>
