"""Curated English localization dictionary and dynamic templates for PrismTools.

Keys are canonical Russian UI strings (gettext-style) so Russian has zero indirection
and English covers every static label, tooltip, error, dialog, worker status, and installer string.
"""

from __future__ import annotations

import re

# Exact string lookup (whitespace-stripped matching is also handled automatically by tr()).
EN_EXACT: dict[str, str] = {
    # ---------- Language & General ----------
    "Авто (ОС)": "Auto (OS)",
    "Русский": "Русский",
    "English": "English",
    "Язык интерфейса": "Interface language",
    "По умолчанию определяется по языку Windows (русский для RU, английский для остальных). Переключается мгновенно.": (
        "Auto-detected from Windows locale by default (Russian for RU, English for all others). Switches live."
    ),
    "Язык интерфейса изменён": "Interface language changed",

    # ---------- Quick start and mini-tray ----------
    "Быстрый старт": "Quick start",
    "Снимок экрана": "Screenshot",
    "Записать весь экран": "Record full screen",
    "Снимок области": "Capture area",
    "В буфер или в редактор": "To clipboard or editor",
    "Видео MP4 или GIF": "MP4 video or GIF",
    "Модули": "Modules",
    "Рабочие папки": "Working folders",
    "Доступ агентов по MCP": "MCP agent access",
    "Разрешить доступ по MCP": "Allow MCP access",
    "Выбрать все": "Select all",
    "Снять выбор": "Clear selection",
    "Выберите папки с исходниками и результатами. Наведите курсор на название, чтобы увидеть путь. Подпапки не сканируются.": "Select source and output folders. Hover over a name to see its path. Subfolders are excluded.",
    "Если у двух категорий один путь, достаточно открыть доступ к одной из них.": "If categories share a folder, granting access to either one exposes its contents.",
    "Подключение и навык": "Connection and skill",
    "Codex запустит PrismTools MCP на этом компьютере через stdio. Кнопка добавит сервер в config.toml и установит общий навык prismtools.": "Codex runs PrismTools MCP locally over stdio. Connecting adds the server to config.toml and installs the shared prismtools skill.",
    "Подключить Codex": "Connect Codex",
    "Скопировать запрос": "Copy prompt",
    "Отправьте этот текст агенту, который может настраивать свой MCP-клиент.": "Send this prompt to an agent that can configure its MCP client.",
    "Вручную": "Manual setup",
    "После подключения агент может получить SKILL.md командой get_skill. Для проверки доступа вызовите list_folders.": "Once connected, the agent can fetch SKILL.md with get_skill. Call list_folders to verify access.",
    "Доступ выключен. Включите его, чтобы агент мог работать с выбранными файлами.": "Access is off. Enable it to let the agent work with media in the selected folders.",
    "Уже есть подключение или навык prismtools. Заменить только настройки запуска и файлы навыка из списка?": "A prismtools connection or skill already exists. Replace only the launch settings and skill files listed below?",
    "Не удалось обновить настройки Codex. Проверьте config.toml и существующее подключение prismtools.": "Could not update Codex settings. Check config.toml and the existing prismtools connection.",
    "Не удалось установить подключение и навык. Проверьте файлы приложения и права на запись или скопируйте запрос агенту.": "Setup failed. Check the application files and write access or copy the prompt for your agent.",
    "Сервер и навык настроены. Перезапустите Codex и попросите агента вызвать list_folders.": "Server and skill configured. Restart Codex and ask the agent to call list_folders.",
    "Сервер и навык настроены. Включите доступ выше и перезапустите Codex.": "Server and skill configured. Enable access above and restart Codex.",
    "Сервер и навык уже настроены. Для проверки попросите агента вызвать list_folders.": "Server and skill already configured. Ask your agent to call list_folders to verify access.",
    "Подключи локальный сервер PrismTools по MCP через stdio на этом компьютере. Проверь путь, добавь или обнови только запись prismtools в настройках своего клиента. Сохрани остальные серверы и мои ограничения. Если настройки недоступны, объясни, что нужно сделать.": "Connect the local PrismTools MCP server over stdio on this computer. Check the path and add or update only the prismtools entry in your client's settings. Preserve other servers and my restrictions. If you cannot edit the settings, explain the steps needed.",
    "После подключения получи общий навык через get_skill или прочитай ресурс ниже. Если клиент поддерживает навыки, установи его как prismtools. Проверь доступ через list_folders. Если нужен перезапуск, сообщи об этом.": "Once connected, fetch the shared skill via get_skill or read the resource below. If the client supports skills, install it as prismtools. Verify access with list_folders. Let me know if a restart is needed.",
    "Запрос скопирован. Отправьте его агенту на этом компьютере.": "Prompt copied. Send it to an agent on this computer.",
    "Файл настроек Codex": "Codex config file",
    "MCP включён. Настроить доступ": "MCP enabled. Configure access",
    "Подключить агента по MCP": "Connect an agent via MCP",
    "Агент может сжать ролик, убрать звук или сделать GIF. Исходное видео останется на месте.": "The agent can compress a video, remove audio or create a GIF. The original video stays intact.",
    "Агент может сохранить всю звуковую дорожку видео в MP3 и выбрать битрейт от 128 до 320 кбит/с.": "The agent can extract the entire soundtrack to MP3 at 128 to 320 kbps.",
    "Агент может вырезать звук из аудио или видео и сохранить фрагмент в MP3.": "The agent can extract a clip from audio or video and save it as MP3.",
    "Агент может вырезать фрагмент видео и сохранить новый MP4 со звуком или без него.": "The agent can trim a video and save a new MP4 with or without audio.",
    "Агент может скачать одно публичное видео с YouTube или его звук в MP3. Без плейлистов и cookies браузера.": "The agent can download one public YouTube video or its audio as MP3. Playlists and browser cookies are excluded.",
    "Готовые видео": "Video exports",
    "Агент запускает локальный сервер через stdio. PrismTools можно закрыть. Доступ к экрану, микрофону и буферу обмена не предоставляется.": "The agent starts a local stdio server. You can close PrismTools. Screen, microphone and clipboard access are excluded.",
    "Инструменты и папки": "Tools and folders",
    "Сначала включите инструмент в разделе «Модули».": "Enable this tool in Modules first.",
    "Агент видит названия медиафайлов и их свойства. Отметьте папки с исходниками и результатами. Наведите курсор на папку, чтобы увидеть путь.": "The agent can see media filenames and metadata. Select input and output folders. Hover over a folder to see its path.",
    "Права действуют на папку целиком. Если у двух категорий один путь, достаточно разрешить одну для просмотра. Подпапки не сканируются.": "Access applies to the whole folder. If categories share a path, allowing either makes its contents visible. Subfolders are excluded.",
    "Как подключить": "Connection setup",
    "Копировать конфигурацию": "Copy configuration",
    "Включите доступ выше. Добавьте блок в ~/.codex/config.toml. Если секция prismtools уже есть, замените её.": "Enable access above and add this block to ~/.codex/config.toml. Replace any existing prismtools section.",
    "Включите доступ выше. Добавьте prismtools в раздел mcpServers вашего клиента. Сохраните остальные серверы.": "Enable access above. Add prismtools to the mcpServers section of your client. Keep your other servers.",
    "Переподключите клиент и попросите агента вызвать list_folders, затем list_media для rec. Для нарезки укажите файл, начало и конец в секундах.": "Reconnect your client and ask the agent to call list_folders, then list_media for rec. To trim a clip, give the filename, start and end in seconds.",
    "Доступ выключен": "Access is off",
    "Не удалось сохранить права MCP. Проверьте доступ к файлу настроек.": "Could not save MCP permissions. Check write access to the settings file.",
    "Выберите хотя бы одну папку.": "Select at least one folder.",
    "Доступ включён. Изменения действуют со следующего запроса.": "Access is on. Changes apply to the next request.",
    "Рабочая папка": "Workspace",
    "Горячие клавиши": "Keyboard shortcuts",
    "Настроить горячие клавиши": "Configure shortcuts",
    "Последние действия": "Recent activity",
    "Здесь появятся результаты работы с инструментами.": "Results from your tools will appear here.",
    "Область, весь экран и редактор": "Region, full screen and editor",
    "Запись в MP4 и GIF": "Record MP4 or GIF",
    "Сжатие и смена формата": "Compress and convert",
    "YouTube, VK и другие": "YouTube, VK and more",
    "Скачать видео или музыку": "Download video or music",
    "Извлечь звуковую дорожку": "Extract an audio track",
    "Вырезать фрагмент": "Cut a clip",
    "JSON, Diff, пароли и хеши": "JSON, diff, passwords, hashes",
    "Цвет с экрана в HEX, RGB и HSL": "Pick HEX, RGB or HSL colors",
    "Фрагменты": "Clips",
    "Новые файлы сохраняются рядом с исходными.": "New files are saved alongside the originals.",
    "Поменять": "Swap",
    "Настроить модули": "Configure modules",
    "Снимков пока нет": "No screenshots yet",
    "Скачать из буфера": "Download from clipboard",
    "Последний снимок": "Latest screenshot",
    "Открыть PrismTools": "Open PrismTools",
    "Выйти из PrismTools": "Quit PrismTools",
    "Выделите область, снимите один монитор или все сразу. Откройте снимок в редакторе, чтобы добавить стрелки, текст или размытие. По правому клику доступны копирование и сохранение.": "Capture an area, one display or all displays. Open a screenshot to add arrows, text or blur. Right-click to copy or save.",
    "Запишите область или весь экран в MP4 или GIF. Перед стартом можно включить звук компьютера и микрофон для MP4. Частоту кадров и запись курсора можно изменить в настройках.": "Record a region or a full display as MP4 or GIF. Enable system audio and microphone for MP4 before recording. Adjust frame rate and cursor capture in Settings.",
    "Выберите ролик с компьютера или из библиотеки. Уменьшите размер файла, уберите звук или сохраните GIF. Для отдельного фрагмента откройте «Нарезку видео».": "Choose a video from your computer or library. Reduce its size, remove sound or make a GIF. Use Video Trimmer for a specific segment.",
    "Добавьте файлы с компьютера или скриншоты из библиотеки. Выберите размер, качество и формат для всей очереди. После конвертации в списке останутся только необработанные файлы.": "Add files from your computer or screenshots from the library. Pick size, quality and format for the entire queue. Only unfinished files stay in the list.",
    "Вставьте ссылку на видео, трек или плейлист. Проверьте ссылку, выберите видео или MP3 и запустите загрузку. В настройках можно выбрать папку и настроить доступ через браузер.": "Paste a video, track or playlist link. Check it, select video or MP3 and start downloading. Configure the folder and browser access in Settings.",
    "Выберите одно или несколько видео и задайте битрейт. Звуковая дорожка каждого ролика сохранится в отдельный MP3. Исходные видео останутся без изменений.": "Select one or more videos and a bitrate. Each soundtrack is saved as a separate MP3. The original videos are left untouched.",
    "Откройте аудио или видео. Перетащите маркеры на звуковой волне или введите время начала и конца. Прослушайте фрагмент и сохраните его в отдельный MP3.": "Open an audio or video file. Drag the markers on the waveform or enter the start and end times. Listen to the selection and save it as a separate MP3.",
    "Выберите видео и задайте начало и конец фрагмента на шкале времени. Посмотрите отрывок и сохраните его в новый MP4 со звуком или без него. Исходник останется без изменений.": "Choose a video and mark the start and end on the timeline. Preview the clip and save a new MP4 with or without sound. The original stays untouched.",
    "Сравнивайте тексты, форматируйте JSON, работайте с Base64 и JWT, создавайте пароли, считайте хеши и переводите метки времени. Данные обрабатываются на компьютере.": "Compare text, format JSON, work with Base64 and JWT, generate passwords, compute hashes and convert timestamps. Processing runs locally.",
    "Наведите лупу на точку экрана и щёлкните, чтобы скопировать цвет. В Dev-кармане можно посмотреть его в HEX, RGB и HSL.": "Point the magnifier at a pixel and click to copy the color. Dev Pocket shows HEX, RGB and HSL values.",
    "Частота кадров": "Frame rate",
    "Сюда сохраняются сжатые видео и фрагменты MP4.": "Compressed videos and MP4 clips are saved here.",
    "Формат записи": "Recording format",
    "С компьютера": "From computer",
    "Из библиотеки": "From library",
    "Записей пока нет": "No recordings yet",
    "Нарезка видео": "Video Trimmer",
    "Что умеет инструмент?": "What does this tool do?",
    "Выбрать фрагмент и сохранить в MP4": "Select a clip and save as MP4",
    "Размер, качество, звук и GIF": "Size, quality, sound and GIF",
    "Смотреть фрагмент": "Preview clip",
    "Ошибка нарезки видео": "Video trimming error",
    "Начало": "Start",
    "Сохранить MP3": "Save MP3",
    "Сохранить MP4": "Save MP4",
    "Громкость": "Volume",
    "Перетащите видео сюда": "Drop a video here",
    "Перетащите аудио или видео сюда": "Drop audio or video here",
    "В этой категории пока нет файлов": "No files in this category yet",
    "Видео": "Video",
    "Аудио и видео": "Audio and video",
    "Вернуть инструмент можно кнопкой «Модули» на боковой панели.": "Restore the tool with Modules in the sidebar.",
    "VK Видео": "VK Video",
    "Rutube · SoundCloud · Twitch · Bandcamp · TikTok · Vimeo · Дзен": "Rutube · SoundCloud · Twitch · Bandcamp · TikTok · Vimeo · Dzen",
    "Вставьте ссылку на видео, трек или плейлист": "Paste a video, track or playlist URL",
    "Воспроизвести": "Play",
    "Пауза": "Pause",
    "Прослушать фрагмент": "Preview clip",
    "Cookies: выкл": "Cookies off",
    "Остановить запись": "Stop recording",
    "Снимок": "Capture",
    "Снимок больше недоступен": "Screenshot no longer available",
    "Папка недоступна": "Folder unavailable",
    "Стоп": "Stop",
    "Снимок всего экрана": "Full screen capture",
    "Сочетание занято": "Shortcut in use",

    # ---------- Navigation & App Chrome ----------
    "Обзор": "Overview",
    "Скриншоты": "Screenshots",
    "Запись и видео": "Record & Video",
    "Изображения": "Images",
    "Загрузчик": "Downloader",
    "Видео → MP3": "Video → MP3",
    "Нарезка аудио": "Audio Trimmer",
    "Dev-карман": "Dev Pocket",
    "Настройки": "Settings",
    "ИНСТРУМЕНТЫ": "TOOLS",
    "В трей": "To Tray",
    "Свернуть окно в системный трей": "Minimize window to system tray",
    "Мини-трей": "Mini Tray",
    "Открыть мини-панель трея (быстрые скриншоты и подсказки горячих клавиш)": (
        "Open mini tray popover (quick capture and hotkey hints)"
    ),
    "Запись": "Record",
    "Записать область экрана в MP4 или GIF": "Record screen area to MP4 or GIF",
    "Пипетка": "Color Picker",
    "Взять цвет любого пикселя на экране (лупа 11×11)": "Pick any pixel color on screen (11×11 loupe)",
    "Скриншот": "Screenshot",
    "Быстро выделить область экрана": "Quickly capture a screen area",
    "Скриншот области": "Area screenshot",
    "Скриншот всего экрана": "Full screen screenshot",
    "Запись области экрана": "Record screen area",
    "Запись области": "Record area",
    "Пипетка цвета": "Color picker",
    "Выход": "Quit",
    "■ Стоп": "■ Stop",
    "Переключить на светлую тему": "Switch to light theme",
    "Переключить на тёмную тему": "Switch to dark theme",
    "Сейчас выполняется конвертация, загрузка, нарезка или обновление yt-dlp.\nОстановить операцию и закрыть приложение?": (
        "A conversion, download, audio trim, or yt-dlp update is currently in progress.\nStop the task and quit?"
    ),
    "Обновить": "Update",
    "Откройте «Настройки → Обновления», чтобы скачать и установить.": (
        "Open «Settings → Updates» to download and install."
    ),
    "Закрыть": "Close",
    "Готово": "Done",
    "+ Модули": "+ Modules",
    "Включить или скрыть инструменты в меню и мини-трее": "Show or hide tools in sidebar and mini tray",
    "Скрыть из меню": "Hide from menu",
    "Настроить модули...": "Customize modules...",
    "Модуль скрыт": "Module hidden",
    "Вернуть его можно через «+ Модули» в боковом меню.": "You can restore it anytime via «+ Modules» in the sidebar.",
    "Скрыт модуль": "Module hidden",
    "Модули и инструменты": "Modules & Tools",
    "Скрытые инструменты исчезают из меню, «Быстрого старта» и мини-трея, а их глобальные горячие клавиши освобождаются. Вернуть любой модуль можно в любой момент.": (
        "Hidden tools are removed from the sidebar, Quick Start, and Mini Tray, and their global hotkeys are freed. You can re-enable any module anytime."
    ),
    "Всё включено": "All enabled",
    "Только экран": "Screen capture only",
    "Без Dev-кармана": "Without Dev Pocket",
    "Захват области и экрана, аннотации, библиотека": "Region & screen capture, annotations, library",
    "Запись со звуком WASAPI, GIF, сжатие под Telegram": "WASAPI audio recording, GIF, Telegram compression",
    "WebP, JPG, PNG, ICO 16..256, очистка EXIF": "WebP, JPG, PNG, ICO 16..256, EXIF strip",
    "YouTube, VK, Rutube, SoundCloud, Twitch, TikTok": "YouTube, VK, Rutube, SoundCloud, Twitch, TikTok",
    "Пакетное извлечение аудио через FFmpeg": "Batch audio extraction via FFmpeg",
    "Живой плеер со звуковой волной и экспортом клипов": "Live waveform player and accurate clip export",
    "Офлайн Diff, JSON, JWT/Base64, пароли, хеши": "Offline Diff, JSON, JWT/Base64, passwords, hashes",
    "Мультимониторная лупа 11×11 и копирование HEX/RGB": "Multi-monitor 11×11 loupe & HEX/RGB copy",
    "История изменений": "Changelog",
    "Открыть историю изменений": "Open changelog",
    "Все релизы на GitHub": "All releases on GitHub",
    "Файл истории изменений не найден.": "Changelog file not found.",

    # ---------- Mini Tray Popover ----------
    "Все инструменты, библиотека и настройки": "All tools, media library & settings",
    "Свернуть": "Hide",
    "Область": "Area",
    "Экран": "Screen",
    "Готов к работе": "Ready",
    "ГОРЯЧИЕ КЛАВИШИ": "HOTKEYS",
    "Весь экран": "Full screen",
    "БЫСТРЫЕ ИНСТРУМЕНТЫ": "QUICK TOOLS",
    "Записать область (MP4 / GIF)": "Record area (MP4 / GIF)",
    "Пипетка цвета (лупа)": "Color picker (loupe)",
    "Редактировать последний скрин": "Edit latest screenshot",
    "Скачать по ссылке из буфера": "Download URL from clipboard",
    "Откл.": "Off",
    "Записи": "Recordings",
    "Загрузки": "Downloads",
    "Нет": "None",

    # ---------- Config & Hotkeys ----------
    "Лучшее": "Best",
    "PNG (без потерь)": "PNG (lossless)",
    "JPEG (компактный)": "JPEG (compact)",
    "Screenshot_ГГГГ-ММ-ДД_ЧЧ-ММ-СС": "Screenshot_YYYY-MM-DD_HH-MM-SS",
    "Скрин_ДД.ММ.ГГГГ_ЧЧ-ММ-СС": "Shot_DD.MM.YYYY_HH-MM-SS",
    "ГГГГ-ММ-ДД_ЧЧ-ММ-СС": "YYYY-MM-DD_HH-MM-SS",
    "Не использовать": "Do not use",
    "Файл cookies.txt": "cookies.txt file",
    "Отключено": "Disabled",
    "Недоступно": "Unavailable",
    "Занята другой программой или 2-й копией в трее": "In use by another app or 2nd tray instance",

    # ---------- Color Picker ----------
    "ЛКМ — копировать HEX  •  Shift + ЛКМ — RGB  •  ПКМ / Esc — отмена": (
        "LMB — copy HEX  •  Shift + LMB — RGB  •  RMB / Esc — cancel"
    ),
    "Цвет скопирован ✓": "Color copied ✓",

    # ---------- Overview ----------
    "●  Мультитул готов": "●  Multitool ready",
    "Быстрые действия под рукой": "Quick actions at your fingertips",
    "Мгновенные скриншоты, запись экрана в MP4/GIF, сжатие видео под Telegram, YouTube, пакетный MP3, нарезка аудио и офлайн Dev-карман.": (
        "Instant screenshots, MP4/GIF screen recording with audio, Telegram video compression, media downloader, batch MP3, audio trimmer & offline Dev tools."
    ),
    "Выделить область": "Capture Area",
    "Запись экрана": "Record Screen",
    "Инструменты": "Tools",
    "Настроить правила и папки  →": "Configure rules & folders  →",
    "Скриншоты и редактор": "Screenshots & Editor",
    "Область или весь экран, мгновенный буфер, разметка и библиотека скринов.": (
        "Region or full screen, instant clipboard, annotations & screenshot library."
    ),
    "Запись экрана и видео": "Screen Recorder & Video",
    "Запись области в MP4/GIF, сжатие под Telegram < 20 МБ, обрезка и удаление звука.": (
        "Area capture to MP4/GIF with audio, Telegram < 20 MB presets, trim & mute."
    ),
    "Конвертер изображений": "Image Converter",
    "Пакетно: WebP, JPG, PNG, сборка ICO (16..256), ресайз и очистка EXIF.": (
        "Batch WebP, JPG, PNG, multi-size ICO (16..256), resize & EXIF stripping."
    ),
    "Мультисервисный загрузчик": "Multi-Service Downloader",
    "YouTube, YT Music, VK, Rutube, SoundCloud, Twitch, Bandcamp, TikTok · превью и плейлисты.": (
        "YouTube, YT Music, VK, Rutube, SoundCloud, Twitch, Bandcamp, TikTok · previews & playlists."
    ),
    "Пакетное извлечение звука из MP4, MKV, MOV, AVI и WebM перетаскиванием.": (
        "Drag-and-drop batch audio extraction from MP4, MKV, MOV, AVI & WebM."
    ),
    "Прослушивание в реальном времени, звуковая волна и точное сохранение фрагментов.": (
        "Live playback, interactive waveform & frame-accurate MP3 clip export."
    ),
    "Dev-карман и Пипетка цвета": "Dev Pocket & Color Picker",
    "100% локально: сравнение Diff, JSON-форматтер, декодер Base64/JWT, пароли/хеши, Timestamp и лупа 11×11.": (
        "100% offline: Diff compare, JSON formatter, Base64/JWT decoder, passwords/hashes, Timestamp & 11×11 loupe."
    ),
    "Последняя активность": "Recent Activity",
    "Очистить": "Clear",
    "yt-dlp готов": "yt-dlp ready",
    "Волна + плеер": "Waveform + Player",
    "Офлайн-утилиты": "Offline Utilities",
    "Diff · JSON · JWT · Хеши · Цвета": "Diff · JSON · JWT · Hashes · Colors",
    "Горячие клавиши откл.": "Hotkeys disabled",
    "Исходник": "Source",
    "Своя папка": "Custom folder",
    "Прокси": "Proxy",
    "Пока действий в этой сессии нет. Выберите любой инструмент выше, чтобы начать.": (
        "No activity in this session yet. Pick any tool above to get started."
    ),

    # ---------- Screenshots & Editor ----------
    "Захватить монитор под курсором мыши": "Capture display under the mouse cursor",
    "Все экраны": "All Screens",
    "Захватить сразу все подключённые мониторы": "Capture all connected displays at once",
    "Папка": "Folder",
    "Открыть папку хранения скриншотов в Проводнике": "Open screenshots folder in Explorer",
    "Папка хранения, формат, шаблон имени и горячие клавиши": "Storage folder, format, filename template & hotkeys",
    "Скриншот мгновенно копируется в буфер (Ctrl+V) и появляется в библиотеке ниже.": (
        "Screenshots are copied straight to the clipboard (Ctrl+V) and appear in the library below."
    ),
    "Библиотека скриншотов (0)": "Screenshots Library (0)",
    "Режим отображения библиотеки скриншотов": "Screenshots library view mode",
    "Пересканировать папку скриншотов": "Rescan screenshots folder",
    "Убрать несохранённые": "Clear unsaved",
    "Очистить временные скриншоты из памяти (файлы на диске не удаляются)": (
        "Remove unsaved in-memory shots (disk files are untouched)"
    ),
    "Автосохранение": "Auto-save",
    "По кнопке": "Manual save",
    "Редактор": "Editor",
    "Уведомление": "Toast",
    "Скриншот скопирован в буфер обмена (Ctrl+V).": "Screenshot copied to clipboard (Ctrl+V).",
    "Скопировано в буфер": "Copied to clipboard",
    "Вставьте через Ctrl+V": "Paste with Ctrl+V",
    "Удалить скриншот?": "Delete screenshot?",
    "Нажмите, чтобы открыть в редакторе": "Click to open in editor",
    "Править": "Edit",
    "Копия": "Copy",
    "Сохранён": "Saved",
    "В буфере": "Clipboard",
    "Скопировано": "Copied",
    "Файл скриншота не найден на диске.": "Screenshot file not found on disk.",
    "сохранён": "saved",
    "в буфере": "in clipboard",
    "Скриншот сохранён": "Screenshot saved",
    "Библиотека скриншотов пока пуста": "Screenshots library is empty",
    "Сделайте скриншот кнопкой выше. Здесь появятся свежие снимки из буфера и файлы из папки скриншотов.": (
        "Take a screenshot above. Recent clipboard shots and saved files from your folder will appear here."
    ),
    "Убрать из ленты сессии": "Remove from session feed",
    "В папке": "Reveal",
    "Удалить файл с диска": "Delete file from disk",
    "Список": "List",
    "Плитка": "Tiles",
    "Крупно": "Large",
    "В папку": "Folder",
    "Ошибка сохранения скриншота": "Failed to save screenshot",
    "Сохр.": "Save",
    "Показать файл в Проводнике": "Show file in Explorer",
    "Сохранить в папку": "Save to folder",
    "Буфер": "Buffer",
    "Сохранить": "Save",
    "Нажмите, чтобы сразу открыть редактор": "Click to open editor immediately",
    "Редактировать": "Edit",
    "Скопировать в буфер обмена ещё раз": "Copy to clipboard again",
    "Скопировано в буфер ✓": "Copied to clipboard ✓",
    "Выделите область мышью  •  Двойной клик — весь экран  •  Esc — отмена": (
        "Drag to select area  •  Double-click — full screen  •  Esc — cancel"
    ),
    "Сохранено и скопировано ✓": "Saved & copied ✓",
    "Сохранено в папку ✓": "Saved to folder ✓",
    "Красный": "Red",
    "Янтарный": "Amber",
    "Зелёный": "Green",
    "Индиго": "Indigo",
    "Синий": "Blue",
    "Белый": "White",
    "Чёрный": "Black",
    "Стрелка": "Arrow",
    "Стрелка (1) — Shift фиксирует угол": "Arrow (1) — Hold Shift to snap angle",
    "Рамка": "Box",
    "Прямоугольник (2)": "Rectangle (2)",
    "Маркер": "Marker",
    "Полупрозрачный маркер (3) — Shift рисует ровно": "Highlighter (3) — Hold Shift for straight line",
    "Карандаш": "Pen",
    "Свободное рисование (4)": "Freehand drawing (4)",
    "Текст": "Text",
    "Добавить подпись (5)": "Add text label (5)",
    "Размытие": "Blur",
    "Скрыть личные данные мозаикой (6)": "Pixelate sensitive areas (6)",
    "Обрезка": "Crop",
    "Обрезать скриншот (7)": "Crop screenshot (7)",
    "Введите текст и нажмите Enter...": "Type text and press Enter...",
    "Редактор скриншота — PrismTools": "Screenshot Editor — PrismTools",
    "Применить обрезку": "Apply Crop",
    "Отменить (Ctrl+Z)": "Undo (Ctrl+Z)",
    "Повторить (Ctrl+Y)": "Redo (Ctrl+Y)",
    "Убрать всю разметку": "Clear all annotations",
    "Цвет:": "Color:",
    "Толщина:": "Size:",
    "Вписать": "Fit",
    "Уменьшить масштаб": "Zoom out",
    "Увеличить масштаб": "Zoom in",
    "Подогнать под окно (Ctrl+0)": "Fit to window (Ctrl+0)",
    "Сохранить как…": "Save As…",
    "Быстро сохранить PNG в папку скриншотов (Ctrl+S)": "Quick-save to screenshots folder (Ctrl+S)",
    "Копировать": "Copy",
    "Скопировать в буфер обмена (Ctrl+C)": "Copy to clipboard (Ctrl+C)",
    "Копировать и закрыть": "Copy & Close",
    "Скопировать готовый скриншот и сразу закрыть окно (Ctrl+Enter)": "Copy final screenshot and close (Ctrl+Enter)",
    "Скопировано в буфер обмена ✓  Можно вставлять (Ctrl+V)": "Copied to clipboard ✓  Ready to paste (Ctrl+V)",
    "Сохранить скриншот": "Save Screenshot",
    "PNG изображение (*.png);;JPEG изображение (*.jpg)": "PNG Image (*.png);;JPEG Image (*.jpg)",
    "Нажмите Enter или «Применить обрезку» (Esc — отменить выделение)": (
        "Press Enter or «Apply Crop» (Esc to cancel selection)"
    ),
    "Не удалось сохранить файл по выбранному пути.": "Could not save file to the selected path.",

    # ---------- Collapsible Tech Log ----------
    "▸  Показать технический лог": "▸  Show technical log",
    "▾  Скрыть технический лог": "▾  Hide technical log",
    "Показать технический лог": "Show technical log",
    "Скрыть технический лог": "Hide technical log",

    # ---------- Screen Recorder & Video Studio ----------
    "Системный по умолчанию": "System default",
    "Финализация…": "Finalizing…",
    "Переключить формат записи: MP4 / GIF": "Toggle recording format: MP4 / GIF",
    "Звук ПК": "PC Audio",
    "Записывать системный звук компьютера (WASAPI Loopback)": "Record system audio (WASAPI Loopback)",
    "Микрофон": "Microphone",
    "● Начать": "● Start",
    "Подтвердить параметры и начать запись экрана": "Confirm settings and start screen recording",
    "Отменить (Esc)": "Cancel (Esc)",
    "Отменить запись без сохранения": "Cancel recording without saving",
    "Формат GIF не поддерживает запись звука": "GIF format does not support audio recording",
    "ПК": "PC",
    "Мик": "Mic",
    "Не найден FFmpeg (bin/ffmpeg.exe). Проверьте папку bin/.": "FFmpeg not found (bin/ffmpeg.exe). Check bin/ folder.",
    "Запись отменена.": "Recording cancelled.",
    "Сборка оптимизированного GIF…": "Building optimized GIF…",
    "Не удалось собрать GIF-файл.": "Failed to create GIF file.",
    "[WASAPI] Запись системного звука (Loopback) активна.": "[WASAPI] System audio (Loopback) capture active.",
    "Сведение видео, звука ПК и микрофона…": "Mixing video, system audio & microphone…",
    "Не удалось свести видео и звук.": "Failed to mux video and audio.",
    "Сведение звука и видео…": "Muxing audio and video…",
    "WASAPI доступен только на Windows.": "WASAPI is only available on Windows.",
    "Не найдено аудиоустройство Windows.": "No Windows audio device found.",
    "Telegram < 20 МБ": "Telegram < 20 MB",
    "Подбирает битрейт автоматически под лимит 19 МБ (~720p)": "Auto-calculates bitrate to fit 19 MB (~720p)",
    "Компактный 720p": "Compact 720p",
    "Уменьшает до 720p (CRF 26) — обычно в 3–5× меньше": "Downscales to 720p (CRF 26) — typically 3–5× smaller",
    "Сбалансированный (CRF 24)": "Balanced (CRF 24)",
    "Сохраняет разрешение, аккуратное сжатие H.264": "Keeps original resolution with clean H.264 compression",
    "Высокое качество (CRF 20)": "High Quality (CRF 20)",
    "Минимальные потери — идеально для обрезки": "Minimal loss — ideal for trimming",
    "GIF-анимация": "Animated GIF",
    "Оптимизированная палитра, 15 fps, ширина до 720px": "Optimized palette, 15 fps, max width 720px",
    "Запуск обработки…": "Starting processing…",
    "Готово": "Done",
    "Перетащите видео сюда или нажмите для выбора": "Drop a video here or click to browse",
    "MP4, MKV, MOV, AVI, WebM · Обрезка по времени, сжатие под Telegram, удаление звука или GIF": (
        "MP4, MKV, MOV, AVI, WebM · Trim, Telegram compression, mute audio or export GIF"
    ),
    "Быстрая запись области экрана": "Quick Screen Area Recording",
    "Выделите участок на любом мониторе, затем подтвердите формат и звук (ПК / микрофон) на компактной плавающей панели перед стартом. Готовые файлы сохраняются в \\Recordings.": (
        "Select any region on any display, then confirm format and audio (PC / Mic) on the floating bar before starting. Saved to \\Recordings."
    ),
    "Записать область": "Record Area",
    "■ Остановить запись": "■ Stop Recording",
    "Формат:": "Format:",
    "Записывать курсор": "Capture cursor",
    "Звук (MP4):": "Audio (MP4):",
    "Звук экрана (ПК)": "System Audio (PC)",
    "Записывать системный звук Windows (WASAPI Loopback)": "Capture Windows system audio (WASAPI Loopback)",
    "Записывать голос с выбранного микрофона": "Record voice from selected microphone",
    "Выберите микрофон (по умолчанию — системный Windows)": "Select microphone (default: Windows system mic)",
    "Нажмите «Записать область» или горячую клавишу — после выделения появится панель с выбором звука и кнопкой «Начать» (автостарта нет).": (
        "Click «Record Area» or press the hotkey — after selecting a region, confirm audio toggles and click «Start» (no auto-start)."
    ),
    "Библиотека записей (0)": "Recordings Library (0)",
    "Видео из Записей и YouTube (0)": "Videos from Recordings & YouTube (0)",
    "Выберите ролик из записей экрана или загрузок YouTube в один клик:": (
        "Pick a clip from Screen Recordings or Downloads in one click:"
    ),
    "Обновить библиотеку видео": "Refresh video library",
    "Файл не выбран": "No file selected",
    "Выбрать видео…": "Choose video…",
    "Пресет:": "Preset:",
    "Обрезка:": "Trim:",
    "Конец": "End",
    "Сбросить": "Reset",
    "Удалить звук": "Remove audio",
    "Сохранить видео без аудиодорожки (удобно для скринкастов)": "Save video without audio track (great for screencasts)",
    "Папка сохранения": "Output folder",
    "Выберите видеофайл и пресет сжатия, затем нажмите «Сжать и сохранить».": (
        "Choose a video file and compression preset, then click «Compress & Save»."
    ),
    "Сжать и сохранить": "Compress & Save",
    "Отмена": "Cancel",
    "Открыть файл": "Open File",
    "Открыть папку": "Open Folder",
    "Выберите видеофайл": "Select video file",
    "Видео загружено. Выберите пресет и нажмите «Сжать и сохранить».": (
        "Video loaded. Choose a preset and click «Compress & Save»."
    ),
    "Запуск обработки видео…": "Starting video processing…",
    "Не найден FFmpeg (bin/ffmpeg.exe).": "FFmpeg not found (bin/ffmpeg.exe).",
    "Исходный видеофайл не найден.": "Source video file not found.",
    "Обработка отменена.": "Processing cancelled.",
    "От": "From",
    "До": "To",
    "Папка исходного видео": "Source video folder",
    "Сохраняется рядом с исходным видеофайлом": "Saved alongside the source video file",
    "звук ПК": "PC audio",
    "микрофон": "mic",
    "Запись экрана сохранена": "Screen recording saved",
    "отменена": "cancelled",
    "Записей пока нет. Нажмите «Записать область» выше — готовые MP4 и GIF появятся здесь.": (
        "No recordings yet. Click «Record Area» above — finished MP4 and GIF clips will appear here."
    ),
    "Открыть": "Open",
    "Пока нет видео в папках «Записи» и «YouTube». Запишите экран или скачайте ролик — они появятся здесь.": (
        "No videos in «Recordings» or «YouTube» yet. Record your screen or download a video to see it here."
    ),
    "Выбрать": "Select",
    "Со звуком": "With audio",
    "Без звука": "Muted",
    "Неверный формат времени «От». Пример: 00:05.0 или 12": "Invalid «From» time format. Example: 00:05.0 or 12",
    "Неверный формат времени «До». Пример: 00:25.0 или 45": "Invalid «To» time format. Example: 00:25.0 or 45",
    "Время «До» должно быть больше времени «От».": "«To» time must be greater than «From» time.",
    "Сжатие видео": "Compress Video",
    "Видео готово": "Video ready",
    "Запись экрана (MP4 / GIF)": "Screen Recording (MP4 / GIF)",
    "Сжатие и обрезка видео": "Compress & Trim Video",
    "Сборка GIF…": "Building GIF…",
    "Отмена…": "Cancelling…",
    "Запись отменена до старта.": "Recording cancelled before start.",
    "Запись отменена": "Recording cancelled",
    "Ошибка записи экрана": "Screen recording error",
    "Сжать / обрезать →": "Compress / Trim →",
    "Сжатие отменено": "Compression cancelled",
    "Ошибка обработки видео": "Video processing error",
    "Сохранение MP4…": "Saving MP4…",
    "Завершение…": "Finishing…",

    # ---------- Image Converter ----------
    "Без изменения": "Keep original",
    "До 1920 px (Full HD)": "Max 1920 px (Full HD)",
    "До 1280 px (HD / Web)": "Max 1280 px (HD / Web)",
    "До 800 px (Компакт)": "Max 800 px (Compact)",
    "До 512 px (Аватар / Стикер)": "Max 512 px (Avatar / Sticker)",
    "До 256 px (Иконка)": "Max 256 px (Icon)",
    "Перетащите изображения сюда или нажмите для выбора": "Drop images here or click to browse",
    "PNG, JPG, WebP, BMP, TIFF, GIF → пакетная конвертация в WebP / JPG / PNG / ICO (16..256), ресайз и очистка EXIF": (
        "PNG, JPG, WebP, BMP, TIFF, GIF → batch convert to WebP / JPG / PNG / ICO (16..256), resize & strip EXIF"
    ),
    "Скриншоты из библиотеки PrismTools (0)": "Screenshots from PrismTools Library (0)",
    "Добавляйте сохранённые скриншоты в очередь оптимизации в один клик:": (
        "Add saved screenshots to the optimization queue in one click:"
    ),
    "Добавить все": "Add all",
    "Обновить список скриншотов": "Refresh screenshots list",
    "Очередь изображений (0)": "Image Queue (0)",
    "Добавить файлы…": "Add files…",
    "Очистить список": "Clear list",
    "Качество: 85%": "Quality: 85%",
    "Размер:": "Size:",
    "Очистить EXIF-метаданные (камера, GPS)": "Strip EXIF metadata (camera, GPS)",
    "Добавьте изображения или выберите скриншоты из библиотеки выше.": (
        "Add images or pick screenshots from the library above."
    ),
    "Конвертировать": "Convert",
    "Выберите изображения": "Select images",
    "Запуск пакетной обработки изображений…": "Starting batch image conversion…",
    "Не удалось прочитать изображение": "Failed to read image",
    "ФАЙЛ": "FILE",
    "ИСХОДНЫЙ": "ORIGINAL",
    "СТАТУС": "STATUS",
    "Папка исходного файла": "Source file folder",
    "Сохраняется рядом с исходной картинкой": "Saved next to the original image",
    "Сохранённых скриншотов пока нет. Сохраните скриншот — он сразу появится здесь.": (
        "No saved screenshots yet. Save a screenshot and it will appear here immediately."
    ),
    "Конвертация изображений отменена": "Image conversion cancelled",
    "Не удалось сохранить JPG": "Failed to save JPG",
    "Отменено": "Cancelled",
    "Файл не найден": "File not found",
    "В очереди": "Queued",
    "+ Добавить": "+ Add",
    "Ожидание": "Pending",
    "Конвертация…": "Converting…",
    "Не удалось сохранить WebP": "Failed to save WebP",
    "Не удалось сохранить PNG": "Failed to save PNG",
    "Конвертация завершена с ошибками": "Conversion finished with errors",
    "Ошибка конвертации изображений": "Image conversion error",

    # ---------- Downloader (YouTube / Multi-Service) ----------
    "Ссылка на видео, трек или плейлист": "Video, track, or playlist URL",
    "Вставьте ссылку YouTube / YT Music / VK Видео / Rutube / SoundCloud / Twitch / Bandcamp / TikTok...": (
        "Paste YouTube / YT Music / VK Video / Rutube / SoundCloud / Twitch / Bandcamp / TikTok URL..."
    ),
    "Вставить": "Paste",
    "Проверить": "Inspect",
    "Загрузить название, длительность и превью до скачивания": "Load title, duration & thumbnail before downloading",
    "Качество:": "Quality:",
    "Битрейт:": "Bitrate:",
    "Весь плейлист": "Full playlist",
    "Если ссылка ведёт на плейлист/альбом — скачать все элементы в отдельную подпапку": (
        "If URL is a playlist/album — download all items into a subfolder"
    ),
    "Cookies: выкл ▾": "Cookies: off ▾",
    "Быстро переключить или отключить cookies браузера для загрузчика": (
        "Quickly switch or disable browser cookies for downloads"
    ),
    "Папка, прокси, cookies, yt-dlp": "Folder, proxy, cookies, yt-dlp",
    "Название: —": "Title: —",
    "Для YouTube, VK и Rutube сначала проверьте ссылку без cookies. У каждого сервиса свои правила. Сохраняйте только то, что вам разрешено скачивать. Сайт видит ваш IP, а с cookies может связать запросы с аккаунтом и заблокировать его. В настройках загрузчика можно изменить паузу и порог подтверждения плейлиста.": "For YouTube, VK and Rutube, check the link without cookies first. Each site has its own rules. Only save content you are allowed to download. Sites see your IP. With cookies, they may link requests to your account and block it. Adjust playlist delays and confirmation thresholds in the downloader settings.",
    "Безопасность загрузок": "Download safety",
    "Ссылки проверяются с вашего компьютера. Сайт видит IP даже без входа. Скачивайте только разрешённые материалы. Одновременно работает одна загрузка или проверка ссылки, включая MCP. При ошибке 429 или CAPTCHA загрузка останавливается. Внешние настройки yt-dlp не используются.": "Links are checked from your PC. The site sees your IP even without an account. Only download permitted content. PrismTools runs one download or link check at a time, including MCP. It stops on HTTP 429 or CAPTCHA and ignores external yt-dlp settings.",
    "Пауза в плейлисте": "Playlist delay",
    "Перед каждой загрузкой, включая первую.": "Before each download, including the first.",
    "Подтверждение плейлиста": "Playlist confirmation",
    "Если размер неизвестен, спросим в любом случае.": "Always ask if the playlist size is unknown.",
    "Всегда": "Always",
    "Для открытых ссылок оставьте cookies выключенными. При входе есть риск блокировки аккаунта.": "Leave cookies off for public links. Signing in can put your account at risk.",
    "Сервис может временно или навсегда заблокировать ваш аккаунт.": "The service may temporarily or permanently block your account.",
    "При проверке ссылок и скачивании сервис сможет связать запросы с вашим аккаунтом. Если материал доступен без входа, оставьте cookies выключенными. Выбор сохранится до отключения. Не передавайте файл cookies другим людям.": "Checking links and downloading with cookies can associate requests with your account. If you can access the content without signing in, leave cookies off. This setting stays on until you disable it. Never share your cookies file.",
    "Включить cookies": "Enable cookies",
    "Не удалось сохранить настройки cookies": "Could not save cookie settings",
    "Скачать весь плейлист?": "Download the entire playlist?",
    "Размер плейлиста неизвестен.": "Playlist size is unknown.",
    "Файлы будут загружаться по одному. Большое число запросов может привести к ограничению доступа.": "Files will download one at a time. A large number of requests may result in restricted access.",
    "Включены cookies. Сервис может заблокировать аккаунт.": "Cookies are on. The service may block your account.",
    "Скачать плейлист": "Download playlist",
    "Загрузка плейлиста отменена.": "Playlist download cancelled.",
    "Пауза перед загрузкой…": "Waiting to download\u2026",
    "Cookies: файл": "Cookies: file",
    "Для открытых ссылок лучше без cookies. Сервис видит ваш IP. Сохраняйте только разрешённые материалы.": "Leave cookies off for public links. The service sees your IP. Only save content you have permission to download.",
    "Cookies включены. Проверки ссылок и загрузки могут быть связаны с аккаунтом. Есть риск блокировки.": "Cookies are on. Link checks and downloads may be associated with your account, which could be blocked.",
    "Уже идёт проверка ссылки или загрузка. Дождитесь её завершения.": "A link check or download is already in progress. Wait for it to finish.",
    "Сервис временно ограничил запросы (429). Загрузка остановлена. Попробуйте позже.": "The service is rate limiting requests (429). Download stopped. Try again later.",
    "Сервис запросил проверку (CAPTCHA). Загрузка остановлена. Откройте сервис в браузере.": "The service requested verification (CAPTCHA). Download stopped. Open the service in your browser.",
    "Доступ ограничен. Откройте материал на сайте и проверьте, разрешено ли его скачивание.": "Access is restricted. Open the content on the site and check whether downloading is allowed.",
    "Проверка ссылки отменена.": "Link check cancelled.",
    "Открыть в сервисе": "Open in service",
    "Яндекс Музыка": "Yandex Music",
    "Spotify не предоставляет MP3 по ссылке. Слушать офлайн можно в приложении Spotify.": "Spotify links do not provide MP3 files. Use the Spotify app for offline listening.",
    "Ссылка распознана. Доступность треков и плейлистов зависит от сервиса. Скачивайте только с разрешения.": "Link recognized. Track and playlist availability depends on the service. Only download with permission.",
    "Сервис временно ограничил запросы (429). Приостановите загрузки и попробуйте позже.": "The service is rate limiting requests (429). Pause downloads and try again later.",
    "Сервис отказал в доступе (403). Проверьте доступность материала и разрешение на скачивание.": "Access denied (403). Check availability and permission to download.",
    "Яндекс Музыка вернула страницу вместо данных трека. Откройте ссылку в сервисе и проверьте доступ.": "Yandex Music returned a web page instead of track data. Open the link in the service to check access.",
    "Загрузка треков из Spotify недоступна. Для офлайн-прослушивания используйте приложение Spotify.": "Spotify track downloads are unavailable. Use the Spotify app for offline listening.",
    "Подготовка загрузки…": "Preparing download\u2026",
    "Проверка ссылки…": "Checking link\u2026",
    "Чтение плейлиста…": "Reading playlist\u2026",
    "Загрузка страницы…": "Loading page\u2026",
    "Выбор потока…": "Selecting stream\u2026",
    "Получение данных…": "Fetching data\u2026",
    "Повторная попытка…": "Retrying\u2026",
    "Статус: ожидание ссылки": "Status: waiting for URL",
    "Скорость: —": "Speed: —",
    "Вставьте ссылку на видео, трек или плейлист (YouTube, VK, Rutube, SoundCloud, Twitch, Bandcamp и др.). Для VK и закрытых роликов включите Cookies браузера в «Настройках».": (
        "Paste a video, track, or playlist link (YouTube, VK, Rutube, SoundCloud, Twitch, Bandcamp, etc.). For private/VK videos, enable Cookies in «Settings»."
    ),
    "Скачать": "Download",
    "Открыть скачанный файл в системном плеере": "Open downloaded file in default player",
    "Скачать заново": "Re-download",
    "Повторно скачать этот же ролик": "Download this item again",
    "Сжать видео…": "Compress video…",
    "Открыть скачанное видео в «Запись и видео → Сжатие и обрезка»": (
        "Open downloaded video in «Record & Video → Compress & Trim»"
    ),
    "Нарезать…": "Trim…",
    "Открыть скачанный файл в «Нарезке аудио»": "Open downloaded file in «Audio Trimmer»",
    "Проверка…": "Checking…",
    "Получаем информацию и превью по ссылке…": "Fetching metadata & preview…",
    "Без названия": "Untitled",
    "Выберите файл cookies.txt": "Select cookies.txt file",
    "Cookies (*.txt);;Все файлы (*.*)": "Cookies (*.txt);;All files (*.*)",
    "Получение данных...": "Fetching info...",
    "Статус: получение информации...": "Status: fetching info...",
    "сервису": "service",
    "Введите корректную ссылку (https://...), чтобы загрузить превью.": "Enter a valid URL (https://...) to load preview.",
    "Не удалось получить превью": "Failed to fetch preview",
    "Готово к загрузке": "Ready to download",
    "Превью получено — выберите формат и нажмите «Скачать».": "Preview ready — pick format and click «Download».",
    "Прокси: вкл.": "Proxy: on",
    "не выбран": "not selected",
    "Вставьте ссылку на видео, трек или плейлист.": "Paste a video, track, or playlist URL.",
    "Ссылка должна начинаться с http:// или https://.": "URL must start with http:// or https://.",
    "Укажите папку сохранения загрузок в разделе «Настройки».": "Set a downloads output folder in «Settings».",
    "Статус: отменено": "Status: cancelled",
    "Загрузка отменена пользователем.": "Download cancelled by user.",
    "Загрузка отменена": "Download cancelled",
    "Остановка загрузки...": "Stopping download...",
    "Видео (MP4)": "Video (MP4)",
    "Аудио (MP3)": "Audio (MP3)",
    "Не удалось получить превью.": "Failed to fetch preview.",
    "Проверьте ссылку или настройки.": "Check the URL or settings.",
    "Нажмите, чтобы выбрать файл cookies.txt": "Click to select a cookies.txt file",
    "Cookies отключены (рекомендуется для открытых видео). Нажмите, чтобы выбрать.": (
        "Cookies disabled (recommended for public videos). Click to configure."
    ),
    "Статус: готово": "Status: done",
    "Загрузка завершена": "Download complete",
    "Статус: ошибка": "Status: error",
    "Ошибка загрузки": "Download error",
    "Обнаружена ссылка на плейлист — отметьте, чтобы скачать всё целиком": (
        "Playlist URL detected — check to download all items"
    ),
    "Загрузка": "Download",

    # ---------- Video -> MP3 ----------
    "Перетащите видеофайлы сюда": "Drop video files here",
    "Поддерживаются MP4, MKV, MOV, AVI, WebM и другие видеоформаты": "Supports MP4, MKV, MOV, AVI, WebM and more",
    "Выбрать файлы...": "Choose files...",
    "Видео из YouTube / библиотеки PrismTools (0)": "Videos from YouTube / PrismTools Library (0)",
    "Нажмите «+ В очередь», чтобы извлечь звук без поиска файла в Проводнике": (
        "Click «+ Queue» to extract audio without browsing in Explorer"
    ),
    "+ Добавить все": "+ Add all",
    "Обновить список видео из папки YouTube": "Refresh video list from YouTube folder",
    "Очередь файлов (0)": "File Queue (0)",
    "Битрейт MP3:": "MP3 Bitrate:",
    "Добавьте видеофайлы или выберите скачанные ролики из библиотеки выше.": (
        "Add video files or pick downloaded clips from the library above."
    ),
    "Конвертировать в MP3": "Convert to MP3",
    "Открыть готовый MP3 в «Нарезке аудио»": "Open converted MP3 in «Audio Trimmer»",
    "Выберите видеофайлы": "Select video files",
    "Ожидает": "Pending",
    "Убрать из списка": "Remove from list",
    "Подготовка к конвертации...": "Preparing conversion...",
    "В папке YouTube пока нет видеофайлов. Скачайте ролик в разделе «YouTube» — он сразу появится здесь для быстрого извлечения MP3.": (
        "No videos in YouTube folder yet. Download a video in «Downloader» and it will appear here for 1-click MP3 extraction."
    ),
    "Готовый MP3 сохраняется рядом с каждым исходным видео": "MP3 is saved alongside each source video",
    "Перетащенные файлы не похожи на видео. Выберите видеофайлы (MP4, MKV, MOV, AVI, WebM и др.).": (
        "Dropped files don't look like videos. Choose MP4, MKV, MOV, AVI, WebM, etc."
    ),
    "Конвертация… 0%": "Converting… 0%",
    "Готово ✓": "Done ✓",
    "Конвертация в MP3 отменена": "MP3 conversion cancelled",
    "Остановка конвертации...": "Stopping conversion...",
    "✓ В очереди": "✓ Queued",
    "+ В очередь": "+ Queue",
    "Укажите папку сохранения в разделе «Настройки».": "Set an output folder in «Settings».",
    "Конвертация отменена пользователем.": "Conversion cancelled by user.",
    "MP3 готов": "MP3 ready",
    "Не удалось конвертировать выбранные файлы. Раскройте «Технический лог» ниже.": (
        "Failed to convert selected files. Expand «Technical log» below."
    ),
    "Ошибка конвертации MP3": "MP3 conversion error",
    "Подробности доступны в техническом логе.": "See technical log for details.",

    # ---------- Audio Trimmer ----------
    "Перетащите аудио- или видеофайл (MP3, WAV, M4A, MP4, MKV и др.) сюда или выберите кнопкой": (
        "Drop an audio or video file (MP3, WAV, M4A, MP4, MKV, etc.) here or click browse"
    ),
    "Открыть файл...": "Open file...",
    "Выбрать из библиотеки PrismTools (0)": "Pick from PrismTools Library (0)",
    "Обновить список файлов из библиотеки PrismTools": "Refresh PrismTools Library files",
    "Текущее время: 00:00.0 / 00:00.0": "Current time: 00:00.0 / 00:00.0",
    "Выбранный фрагмент: 00:00.0": "Selected clip: 00:00.0",
    "▶  Воспроизвести": "▶  Play",
    "−5 с": "−5 s",
    "Назад на 5 секунд": "Back 5 seconds",
    "+5 с": "+5 s",
    "Вперёд на 5 секунд": "Forward 5 seconds",
    "▶  Прослушать фрагмент": "▶  Preview Clip",
    "Воспроизвести только выделенный участок от Начала до Конца": "Play only the selected segment from Start to End",
    "Громкость:": "Volume:",
    "[ Начало здесь": "[ Mark Start",
    "Поставить начало фрагмента на текущую позицию прослушивания": "Set clip start to current playback position",
    "Начало фрагмента (ММ:СС.д)": "Clip start (MM:SS.d)",
    "Сдвинуть начало на −0.5 сек": "Nudge start by −0.5 s",
    "Сдвинуть начало на +0.5 сек": "Nudge start by +0.5 s",
    "Конец здесь ]": "Mark End ]",
    "Поставить конец фрагмента на текущую позицию прослушивания": "Set clip end to current playback position",
    "Конец фрагмента (ММ:СС.д)": "Clip end (MM:SS.d)",
    "Сдвинуть конец на −0.5 сек": "Nudge end by −0.5 s",
    "Сдвинуть конец на +0.5 сек": "Nudge end by +0.5 s",
    "Выделить весь файл целиком": "Select entire file",
    "Подсказка: кликайте по волне для перемотки, тяните зелёный и красный маркеры или нажимайте «Начало здесь» / «Конец здесь» прямо во время прослушивания.": (
        "Tip: click waveform to seek, drag green/red handles, or hit «Mark Start» / «Mark End» live while listening."
    ),
    "Имя файла:": "Filename:",
    "Заполнится автоматически по таймкоду": "Auto-filled from timestamps",
    "Откройте аудио- или видеофайл, выберите нужный участок и сохраните фрагмент.": (
        "Open an audio or video file, select the segment, and export your clip."
    ),
    "Вырезать и сохранить MP3": "Trim & Save MP3",
    "Выберите поддерживаемый аудио- или видеофайл (MP3, WAV, M4A, OGG, FLAC, MP4, MKV и др.).": (
        "Select a supported audio or video file (MP3, WAV, M4A, OGG, FLAC, MP4, MKV, etc.)."
    ),
    "Выберите аудио- или видеофайл": "Select audio or video file",
    "Другой файл...": "Other file...",
    "Загрузка файла и построение звуковой волны...": "Loading file and building waveform...",
    "Не удалось воспроизвести этот файл встроенным плеером. Вы всё равно можете указать границы по времени и вырезать MP3 через FFmpeg.": (
        "Built-in player could not play this file. You can still set timestamps and export MP3 via FFmpeg."
    ),
    "Вырезаем и сохраняем фрагмент...": "Trimming and saving clip...",
    "Откройте или перетащите аудио- / видеофайл, чтобы увидеть звуковую волну и выбрать фрагмент": (
        "Open or drop an audio/video file to view its waveform and select a clip"
    ),
    "Вырезанный фрагмент сохраняется рядом с исходным файлом": "Clip is saved alongside the source file",
    "Файлов в выбранной категории пока нет. Скачайте ролик в «YouTube» или конвертируйте видео в MP3 — они сразу появятся здесь.": (
        "No files in this category yet. Download in «Downloader» or convert to MP3 to see them here."
    ),
    "Файл не найден.": "File not found.",
    "Готово! Включите воспроизведение, отметьте нужный кусок и нажмите «Вырезать и сохранить MP3».": (
        "Ready! Press Play, mark your segment, and click «Trim & Save MP3»."
    ),
    "⏸  Пауза": "⏸  Pause",
    "Выбранный фрагмент слишком короткий (меньше 0.1 с).": "Selected segment is too short (under 0.1 s).",
    "Сохранение фрагмента отменено": "Clip export cancelled",
    "Остановка сохранения...": "Stopping export...",
    "Построение звуковой волны…": "Building waveform…",
    "Все": "All",
    "Нарезка": "Clips",
    "Открыт": "Opened",
    "В выбранном файле нет аудиодорожки.": "Selected file has no audio track.",
    "Аудиофрагмент": "Audio clip",
    "Фрагмент сохранён": "Clip saved",
    "Ошибка нарезки аудио": "Audio trim error",

    # ---------- Dev Pocket ----------
    "100% локально": "100% offline",
    "Все данные обрабатываются только на вашем ПК, ничего не отправляется в интернет": (
        "All data is processed strictly locally on your PC — nothing is sent online"
    ),
    "Было (A)": "Before (A)",
    "Файл…": "File…",
    "Вставьте исходный текст, код или конфиг…": "Paste original text, code, or config…",
    "Стало (B)": "After (B)",
    "Вставьте изменённый текст для сравнения…": "Paste modified text to compare…",
    "Сравнить": "Compare",
    "⇄ Поменять": "⇄ Swap",
    "Игнорировать пробелы": "Ignore whitespace",
    "Ожидание текста": "Waiting for text",
    "Копировать Diff": "Copy Diff",
    "Результат сравнения (Unified Diff)": "Comparison Result (Unified Diff)",
    "Здесь появятся добавленные (+) и удалённые (−) строки…": "Added (+) and removed (−) lines will appear here…",
    "Открыть текстовый файл": "Open text file",
    "Все файлы (*.*)": "All files (*.*)",
    "Форматировать": "Format",
    "Сжать": "Minify",
    "Минифицировать JSON в одну строку": "Minify JSON into a single line",
    "2 пр.": "2 sp.",
    "4 пр.": "4 sp.",
    "Сорт. ключи": "Sort keys",
    "Вставьте JSON — форматирование и проверка синтаксиса выполняются локально.": (
        "Paste JSON — formatting and validation run 100% locally."
    ),
    "Минифицировано": "Minified",
    "Отформатировано": "Formatted",
    "Base64 и URL-кодирование": "Base64 & URL Encoding",
    "Исходный текст или закодированная строка…": "Source text or encoded string…",
    "Результат…": "Result…",
    "Кодировать →": "Encode →",
    "Декодировать →": "Decode →",
    "Копировать результат": "Copy result",
    "Локальный декодер JWT": "Offline JWT Decoder",
    "Вставьте JWT-токен": "Paste JWT token",
    "Вставить токен": "Paste token",
    "Копировать Payload": "Copy Payload",
    "Генератор криптостойких паролей и UUID": "Cryptographic Password & UUID Generator",
    "Сгенерировать": "Generate",
    "Длина: 20": "Length: 20",
    "Новый": "New",
    "5 шт. в буфер": "Copy 5",
    "Хеш-суммы текста и файлов (MD5 / SHA-1 / SHA-256 / SHA-512)": "Text & File Hashes (MD5 / SHA-1 / SHA-256 / SHA-512)",
    "Выбрать файл…": "Choose file…",
    "Введите строку для мгновенного вычисления хешей (или выберите файл справа)…": (
        "Type text for instant hashes (or pick a file on the right)…"
    ),
    "Источник: текст": "Source: text",
    "Источник: текст (UTF-8)": "Source: text (UTF-8)",
    "Выберите файл для расчёта хеш-сумм": "Select a file to compute hashes",
    "Текущее время": "Current Time",
    "Обновить сейчас": "Refresh now",
    "Конвертер Timestamp ↔ Дата": "Timestamp ↔ Date Converter",
    "Например: 1797693000 или 1797693000000": "Example: 1797693000 or 1797693000000",
    "Локальное: —": "Local: —",
    "Копировать Timestamp": "Copy Timestamp",
    "Формат: ГГГГ-ММ-ДД ЧЧ:ММ:СС": "Format: YYYY-MM-DD HH:MM:SS",
    "Пипетка цвета с лупой 11×11": "Color Picker with 11×11 Loupe",
    "Наведите на любой пиксель экрана: ЛКМ копирует HEX, Shift + ЛКМ — RGB.": (
        "Hover any pixel on screen: LMB copies HEX, Shift + LMB copies RGB."
    ),
    "Взять цвет": "Pick Color",
    "Последние цвета (0)": "Recent Colors (0)",
    "Diff скопирован ✓": "Diff copied ✓",
    "✓ Тексты идентичны": "✓ Texts are identical",
    "✓ Различий не найдено — оба блока полностью совпадают.": "✓ No differences found — both blocks are identical.",
    "JSON скопирован в буфер обмена ✓": "JSON copied to clipboard ✓",
    "JSON скопирован": "JSON copied",
    "Готов ко вставке через Ctrl+V": "Ready to paste with Ctrl+V",
    "Поле пустое — вставьте JSON для проверки.": "Field is empty — paste JSON to validate.",
    "Скопировано ✓": "Copied ✓",
    "Некорректный формат JWT": "Invalid JWT format",
    "Unix (сек):": "Unix (sec):",
    "Unix (мс):": "Unix (ms):",
    "Timestamp (сек или мс):": "Timestamp (sec or ms):",
    "Дата (ГГГГ-ММ-ДД ЧЧ:ММ:СС):": "Date (YYYY-MM-DD HH:MM:SS):",
    "Нажмите «Взять цвет с экрана» или глобальную горячую клавишу — сохранённые цвета появятся здесь.": (
        "Click «Pick Color» or press the global hotkey — saved colors will appear here."
    ),
    "Пароли и Хеши": "Passwords & Hashes",
    "Время": "Timestamp",
    "Ошибка синтаксиса JSON": "JSON syntax error",
    "✓ Разобрано (без поля exp)": "✓ Decoded (no exp claim)",
    "Ошибка декодирования": "Decode error",
    "Локальное: некорректный timestamp": "Local: invalid timestamp",

    # ---------- Settings ----------
    "Перевести все тулы в общую": "Reset all tools to workspace",
    "Сбросить индивидуальные пути и сохранять все категории внутри общей папки": (
        "Reset custom overrides and store all categories inside the shared workspace folder"
    ),
    "Базовая директория, внутри которой автоматически зарезервированы подпапки по категориям (Screenshots, Recordings, Images, YouTube, MP3, Clips). Ниже любой инструмент можно переназначить на отдельную папку.": (
        "Base directory with reserved category subfolders (Screenshots, Recordings, Images, YouTube, MP3, Clips). Any tool can still be pointed to a custom folder below."
    ),
    "Обзор...": "Browse...",
    "Обзор…": "Browse…",
    "Оформление и окно": "Appearance & Window",
    "Скриншоты: хранение, поведение и клавиши": "Screenshots: Storage, Behavior & Hotkeys",
    "Формат файла": "File format",
    "Шаблон имени файла": "Filename template",
    "Без задержки": "No delay",
    "3 секунды": "3 seconds",
    "5 секунд": "5 seconds",
    "Глобальные горячие клавиши": "Global Hotkeys",
    "Перепроверить": "Re-check",
    "Повторно зарегистрировать горячие клавиши (например, после закрытия другой программы)": (
        "Re-register global hotkeys (e.g. after closing a conflicting app)"
    ),
    "Запись экрана и обработка видео": "Screen Recording & Video Processing",
    "Обновить список подключённых микрофонов": "Refresh connected microphones",
    "Загрузчик: папка, прокси, cookies и yt-dlp": "Downloader: Folder, Proxy, Cookies & yt-dlp",
    "Прокси-сервер (опционально)": "Proxy server (optional)",
    "Например: http://127.0.0.1:10808 или socks5://127.0.0.1:1080": (
        "Example: http://127.0.0.1:10808 or socks5://127.0.0.1:1080"
    ),
    "Выберите экспортированный файл cookies.txt (Netscape format)…": (
        "Select exported cookies.txt file (Netscape format)…"
    ),
    "Выбрать cookies.txt…": "Choose cookies.txt…",
    "Движок yt-dlp": "yt-dlp Engine",
    "Версия: проверка...": "Version: checking...",
    "Обновить yt-dlp": "Update yt-dlp",
    "Видео → MP3 и Нарезка аудио": "Video → MP3 & Audio Trimmer",
    "Репозиторий GitHub для обновлений (owner/repo)": "GitHub updates repository (owner/repo)",
    "Например: whitewolf06/PrismTools или https://github.com/whitewolf06/PrismTools": (
        "Example: whitewolf06/PrismTools or https://github.com/whitewolf06/PrismTools"
    ),
    "Проверить обновления": "Check for Updates",
    "Начать обновление": "Start update",
    "Открыть релиз": "View release",
    "Подробности доступны в настройках.": "See Settings for details.",
    "Подробнее": "Details",
    "Не удалось запустить установщик": "Could not launch the installer",
    "Готовые файлы": "Output files",
    "Не удалось открыть файл": "Could not open the file",
    "Не удалось открыть папку": "Could not open the folder",
    "Скачать и установить": "Download & Install",
    "Открыть релиз на GitHub": "Open Release on GitHub",
    "Все инструменты переведены в общую папку": "All tools switched to shared workspace",
    "Выберите папку для хранения скриншотов": "Select screenshots folder",
    "Выберите папку для записей экрана": "Select screen recordings folder",
    "Выберите папку для обработанных видео": "Select processed videos folder",
    "Выберите папку для конвертированных изображений": "Select converted images folder",
    "Выберите папку для загрузок с YouTube": "Select downloads folder",
    "Выберите папку для сохранения MP3": "Select MP3 output folder",
    "Выберите папку для фрагментов аудио": "Select audio clips folder",
    "Обновление…": "Updating…",
    "Проверяем и устанавливаем обновление yt-dlp...": "Checking and installing yt-dlp update...",
    "Обновление скачано — запускаем установщик…": "Update downloaded — launching installer…",
    "Тема интерфейса": "Interface theme",
    "Тёмная тема по умолчанию в стиле WhiteWolf, можно мгновенно переключить на светлую.": (
        "Dark-first WhiteWolf aesthetic by default, switchable to light mode anytime."
    ),
    "Цветовой акцент": "Accent color",
    "Выберите фирменный оттенок: ShiftApp Mint, Fono Cyan, WhiteVPN Blue или Legato Indigo.": (
        "Pick a signature accent: ShiftApp Mint, Fono Cyan, WhiteVPN Blue, or Legato Indigo."
    ),
    "Сворачивать в трей при закрытии окна": "Minimize to tray on window close",
    "Окно скрывается в системный трей, а глобальные горячие клавиши и мини-трей продолжают работать.": (
        "Hides the window to system tray while global hotkeys and mini tray stay active."
    ),
    "Хранение скриншотов": "Screenshots storage",
    "По умолчанию сохраняются в подпапку общей директории; можно указать отдельную папку в любом месте.": (
        "Saved to the shared workspace subfolder by default; can be overridden to any folder."
    ),
    "Действие после съёмки": "After capture",
    "Скриншот всегда мгновенно копируется в буфер (Ctrl+V). Выберите, что показывать поверх.": (
        "Screenshots are always copied to clipboard (Ctrl+V). Choose what appears next."
    ),
    "Автосохранение сразу при съёмке": "Auto-save immediately on capture",
    "Если выключено — файл не засоряет диск, пока вы не нажмёте «Сохранить».": (
        "When off, nothing is written to disk until you explicitly click «Save»."
    ),
    "Временно прячет главное окно перед захватом, если вы запускаете скриншот из интерфейса.": (
        "Temporarily hides the main window when triggering a capture from inside the app."
    ),
    "Задержка перед захватом (из окна)": "Capture delay (from window)",
    "Удобно, если нужно успеть открыть выпадающее меню перед съёмкой.": (
        "Useful when you need time to open a dropdown menu before capturing."
    ),
    "Скриншот выделенной области": "Region screenshot",
    "Запускает мгновенное выделение на любом мониторе.": "Starts instant region selection on any monitor.",
    "Моментально снимает активный монитор под курсором.": "Instantly captures the display under your cursor.",
    "Пипетка цвета с лупой": "Color picker loupe",
    "Запускает пиксельную лупу 11×11 для копирования HEX/RGB.": "Opens an 11×11 pixel magnifier to copy HEX/RGB.",
    "Запись области экрана (старт / стоп)": "Record screen area (start / stop)",
    "Запускает выделение области для записи, а при повторном нажатии — завершает запись.": (
        "Starts area selection for recording; press again to stop."
    ),
    "Хранение записей экрана": "Screen recordings storage",
    "Готовые MP4 и GIF-записи экрана; автоматически видны в «Сжатии видео» и «Видео → MP3».": (
        "Saved MP4 and GIF recordings; automatically visible in «Compress Video» and «Video → MP3»."
    ),
    "Записывать звук экрана (ПК)": "Record system audio (PC)",
    "Системный звук Windows (WASAPI Loopback) — работает без «Стереомикшера». Можно переключать перед стартом.": (
        "Windows system audio (WASAPI Loopback) — no Stereo Mix needed. Toggleable before recording."
    ),
    "Записывать микрофон по умолчанию": "Record microphone by default",
    "Включает запись голоса с микрофона (также можно включать/выключать прямо на панели перед стартом).": (
        "Enables microphone voice capture (also toggleable on the pre-record bar)."
    ),
    "Микрофон для записи экрана": "Recording microphone",
    "По умолчанию используется системный микрофон Windows.": "Uses the default Windows microphone.",
    "Сохранение сжатых и обрезанных видео": "Compressed & trimmed video output",
    "Куда сохранять результат работы модуля «Сжатие и обрезка видео».": (
        "Where to save outputs from «Compress & Trim Video»."
    ),
    "Сохранение «Конвертер изображений»": "«Image Converter» output",
    "Куда сохранять оптимизированные WebP, JPG, PNG и ICO.": "Where to save optimized WebP, JPG, PNG & ICO files.",
    "Хранение загрузок YouTube": "Downloader storage",
    "Скачанные ролики автоматически подхватываются в «Видео → MP3» и «Нарезке аудио».": (
        "Downloaded videos are automatically picked up by «Video → MP3» and «Audio Trimmer»."
    ),
    "Cookies для авторизации": "Authentication cookies",
    "Битрейт MP3 по умолчанию": "Default MP3 bitrate",
    "Используется в инструментах «Видео → MP3» и «Нарезка аудио».": "Used by «Video → MP3» and «Audio Trimmer».",
    "Сохранение «Видео → MP3»": "«Video → MP3» output",
    "Сохранение «Нарезка аудио»": "«Audio Trimmer» output",
    "Куда сохранять вырезанные аудиофрагменты.": "Where to save trimmed audio clips.",
    "Проверять обновления при запуске": "Check for updates on startup",
    "Проверка идёт в фоне. При повторном запуске результат хранится 15 минут.": (
        "Checks run in the background. Results are reused for 15 minutes on startup."
    ),
    "yt-dlp.exe не найден в папке bin/": "yt-dlp.exe not found in bin/ folder",
    "yt-dlp обновлён": "yt-dlp updated",
    "Ошибка обновления yt-dlp": "yt-dlp update failed",
    "Ошибка загрузки обновления": "Update download failed",
    "Хранилище": "Storage",
    "Оформление": "Appearance",
    "Видео и фото": "Video & Photos",
    "Аудио и MP3": "Audio & MP3",
    "Обновления": "Updates",
    "Проверьте адрес репозитория. Публичный релиз не найден.": "Check the repository address. No public release was found.",
    "Сбой проверки": "Check failed",
    "Укажите репозиторий GitHub в настройках обновлений.": "Set a GitHub repository in the update settings.",
    "Тёмная": "Dark",
    "Светлая": "Light",
    "Уведомление внизу": "Bottom toast",
    "Сразу редактор": "Open editor",
    "Своя": "Custom",
    "Сначала укажите репозиторий GitHub (например: whitewolf/PrismTools).": (
        "Enter a GitHub repository first (e.g. whitewolf06/PrismTools)."
    ),
    "Ошибка проверки обновлений": "Update check failed",
    "Обновлений нет": "Up to date",
    "Не удалось скачать обновление.": "Could not download update.",
    "Повторите позже.": "Try again later.",
    "Сохраняется в папке исходного файла": "Saved in the source file's folder",
    "Нажмите «Скачать и установить» в разделе Обновления.": "Click «Download & Install» under Updates.",

    "Отмена расчёта хешей…": "Cancelling hash calculation…",
    "Расчёт хеш-сумм отменён": "Hash calculation cancelled",
    " Отменить": " Cancel",
    # ---------- Updater ----------
    "Загрузка завершена": "Download complete",
    "Укажите репозиторий GitHub в формате owner/PrismTools (например: whitewolf/PrismTools).": (
        "Specify GitHub repo as owner/PrismTools (e.g. whitewolf06/PrismTools)."
    ),
    "В релизе не найден файл установщика.": "No installer file found in release assets.",
    "Загрузка обновления отменена.": "Update download cancelled.",
    "Превышен лимит запросов GitHub API. Повторите проверку чуть позже.": (
        "GitHub API rate limit exceeded. Please try again later."
    ),

    # ---------- Errors & Workers ----------
    "Ошибка конвертации файла. Раскройте «Технический лог» ниже, чтобы посмотреть подробности от FFmpeg.": (
        "File conversion failed. Expand «Technical log» below for FFmpeg details."
    ),
    "Произошла ошибка при работе с YouTube. Раскройте «Технический лог», чтобы увидеть подробное сообщение.": (
        "Download failed. Expand «Technical log» for details."
    ),
    "В выбранном видеофайле нет аудиодорожки — извлечь звук невозможно.": (
        "Selected video file has no audio stream — cannot extract audio."
    ),
    "Файл не найден. Возможно, он был перемещён, переименован или удалён.": (
        "File not found. It may have been moved, renamed, or deleted."
    ),
    "Нет прав доступа к файлу или папке сохранения. Выберите другую папку.": (
        "Permission denied for the file or output folder. Choose another folder."
    ),
    "Недостаточно свободного места на диске для сохранения MP3.": "Not enough free disk space to save MP3.",
    "Файл повреждён или имеет неподдерживаемый формат.": "File is corrupted or uses an unsupported format.",
    "Встроенный FFmpeg не поддерживает кодирование MP3 (libmp3lame).": (
        "Bundled FFmpeg does not support MP3 encoding (libmp3lame)."
    ),
    "Указанный путь является папкой, а не видеофайлом.": "The specified path is a folder, not a video file.",
    "Не удалось прочитать cookies из браузера: пока Chrome/Edge открыт (или включено шифрование Chrome), Windows блокирует файл cookies. Отключите cookies браузера, выберите «Файл cookies.txt» или Firefox в «Настройках → Загрузчик».": (
        "Could not read browser cookies: while Chrome/Edge is open (or App-Bound encryption is enabled), Windows locks the cookies database. Disable browser cookies or use «cookies.txt» / Firefox in «Settings → Downloader»."
    ),
    "Не удалось найти профиль или cookies выбранного браузера. Убедитесь, что браузер установлен, либо переключите cookies на «Не использовать» / «Файл cookies.txt».": (
        "Could not find profile or cookies for the selected browser. Make sure it is installed, or switch to «Do not use» / «cookies.txt»."
    ),
    "YouTube запросил проверку аккаунта (защита от ботов). Подключите cookies из Firefox или «Файл cookies.txt» в «Настройках → Загрузчик» (либо смените прокси).": (
        "YouTube requested account verification (bot check). Enable Firefox cookies or «cookies.txt» in «Settings → Downloader» (or change proxy)."
    ),
    "У видео есть возрастное ограничение. Подключите cookies (Firefox или «Файл cookies.txt») в «Настройках → Загрузчик».": (
        "This video is age-restricted. Connect cookies (Firefox or «cookies.txt») in «Settings → Downloader»."
    ),
    "Это видео с ограниченным доступом (приватное). Если у вас есть доступ, подключите cookies (Firefox или «Файл cookies.txt») в «Настройках → Загрузчик».": (
        "This video is private. If you have access, connect cookies (Firefox or «cookies.txt») in «Settings → Downloader»."
    ),
    "Это видео доступно только спонсорам канала.": "This video is available to channel members only.",
    "Видео недоступно: оно удалено, скрыто автором или ограничено в вашем регионе.": (
        "Video unavailable: removed, private, or geo-restricted."
    ),
    "Трансляция или премьера ещё не началась.": "Live stream or premiere has not started yet.",
    "Не удалось подключиться через указанный прокси-сервер. Проверьте адрес, порт и протокол (http:// или socks5://) в «Настройках → Загрузчик».": (
        "Could not connect through the configured proxy. Check address, port, and protocol (http:// or socks5://) in «Settings → Downloader»."
    ),
    "Некорректная ссылка. Вставьте полную ссылку на видео или трек (например, https://www.youtube.com/watch?v=...).": (
        "Invalid URL. Paste a full video or track link (e.g. https://www.youtube.com/watch?v=...)."
    ),
    "Выбранное качество недоступно для этого видео. Попробуйте качество «Лучшее» или нажмите «Обновить yt-dlp» в «Настройках → Загрузчик».": (
        "Selected quality is unavailable for this video. Try «Best» or click «Update yt-dlp» in «Settings → Downloader»."
    ),
    "Сервис отклонил загрузку (ошибка 403). Попробуйте нажать «Обновить yt-dlp» в «Настройках → Загрузчик» или подключить cookies.": (
        "Service rejected the download (HTTP 403). Try «Update yt-dlp» in «Settings → Downloader» or enable cookies."
    ),
    "YouTube временно ограничил запросы (ошибка 429). Подождите немного, подключите cookies из браузера или смените прокси.": (
        "YouTube temporarily rate-limited requests (HTTP 429). Wait a moment, enable cookies, or switch proxy."
    ),
    "Не найден FFmpeg в папке bin/. Убедитесь, что файлы ffmpeg.exe и ffprobe.exe на месте.": (
        "FFmpeg not found in bin/. Ensure ffmpeg.exe and ffprobe.exe are present."
    ),
    "Нет прав на запись в выбранную папку сохранения. Выберите другую папку.": (
        "No write permission for the output folder. Choose another folder."
    ),
    "Недостаточно свободного места на диске для сохранения файла.": "Not enough free disk space to save the file.",
    "Не удалось подключиться к сервису (таймаут или обрыв соединения). Проверьте интернет или укажите прокси в «Настройках → Загрузчик».": (
        "Could not connect to service (timeout or network error). Check your internet connection or proxy in «Settings → Downloader»."
    ),
    "Не удалось скачать медиа. Попробуйте обновить yt-dlp или проверить настройки в «Настройках → Загрузчик» (подробности в техническом логе).": (
        "Failed to download media. Try updating yt-dlp or checking «Settings → Downloader» (see technical log)."
    ),
    "Сайт (yt-dlp)": "Site (yt-dlp)",
    "Не найден FFmpeg (bin/ffmpeg.exe). Проверьте наличие файлов в папке bin.": "FFmpeg not found (bin/ffmpeg.exe).",
    "Введите ссылку (https://...)": "Enter URL (https://...)",
    "Дзен": "Dzen",
    "Не найден yt-dlp (bin/yt-dlp.exe). Проверьте наличие файла в папке bin.": "yt-dlp not found (bin/yt-dlp.exe).",
    "Не найден FFmpeg (bin/ffmpeg.exe). Он нужен для склейки потоков и MP3.": (
        "FFmpeg not found (bin/ffmpeg.exe). Required for stream merging and MP3."
    ),
    "Загрузка...": "Downloading...",
    "Исходный файл не найден.": "Source file not found.",
    "Выбран слишком короткий фрагмент (меньше 0.1 сек). Расширьте границы.": (
        "Selected clip is too short (under 0.1 s). Widen the selection."
    ),
    "В файле нет аудиодорожки": "File has no audio stream",
    "VK Музыка": "VK Music",
    "VK Видео / VK": "VK Video / VK",
    "Не найден bin/yt-dlp.exe.": "bin/yt-dlp.exe not found.",
    "[ОТМЕНА] Загрузка прервана пользователем.": "[CANCELLED] Download aborted by user.",
    "Загрузка аудиодорожки...": "Downloading audio track...",
    "Конвертация в MP3 (FFmpeg)...": "Converting to MP3 (FFmpeg)...",
    "Кодирование MP3...": "Encoding MP3...",
    "Не найден файл bin/yt-dlp.exe.": "bin/yt-dlp.exe not found.",
    "Не найден FFmpeg в папке bin/.": "FFmpeg not found in bin/.",
    "[ОТМЕНА] Сохранение фрагмента прервано.": "[CANCELLED] Clip export aborted.",
    "Сохранение фрагмента отменено.": "Clip export cancelled.",
    "FFmpeg не найден": "FFmpeg not found",
    "Не удалось создать папку сохранения": "Could not create output folder",
    "Таймаут получения данных по ссылке.": "Timed out fetching URL metadata.",
    "Не удалось разобрать ответ сервиса.": "Could not parse service response.",
    "Загрузка видеопотока...": "Downloading video stream...",
    "Склейка видео и аудио (FFmpeg)...": "Merging video & audio (FFmpeg)...",
    "Склейка потоков в MP4...": "Muxing streams into MP4...",
    "Финальная обработка файла...": "Post-processing file...",
    "Обработка...": "Processing...",
    "Ошибка запуска FFmpeg": "Failed to start FFmpeg",
    "Файл уже загружен, обработка...": "File already downloaded, processing...",

    # ---------- Workspace Setup Dialog ----------
    "Выберите базовую директорию для файлов PrismTools. Внутри автоматически зарезервируются подпапки по категориям, чтобы инструменты видели скачанные видео и аудио друг друга. Для любого инструмента вы всегда сможете указать отдельную папку в «Настройках».": (
        "Choose a base folder for PrismTools files. Category subfolders are reserved automatically so tools share downloads and recordings seamlessly. Any tool can be pointed to a custom folder later in «Settings»."
    ),
    "Укажите базовую папку PrismTools...": "Choose base PrismTools folder...",
    "Структура категорий по умолчанию:": "Default category structure:",
    "Переключить все инструменты на эту папку": "Switch all tools to this folder",
    "Оставить текущие папки": "Keep current folders",
    "Настроить позже": "Configure later",
    "Применить и создать папки": "Apply & Create Folders",
    "Выберите общую рабочую папку PrismTools": "Select shared PrismTools workspace folder",
    "Записи и видео": "Recordings & Video",
    "Если выключить — ваши ранее заданные папки останутся индивидуальными переопределениями.": (
        "When unchecked, previously configured folders stay as per-tool overrides."
    ),
    "Все 6 категорий по умолчанию будут сохранять файлы в свои подпапки выше.": (
        "All 6 default categories will save files into their subfolders above."
    ),

    # ---------- Branded Windows Installer ----------
    "Удаление приложения (ваши скриншоты, видео и аудиофайлы останутся нетронутыми).": (
        "Uninstalling the app (your screenshots, videos, and audio files remain untouched)."
    ),
    "Быстрый настольный мультитул: скриншоты, запись экрана со звуком, загрузчик, MP3, изображения и Dev-карман.": (
        "Fast desktop multitool: screenshots, screen recorder with audio, downloader, MP3, images & Dev Pocket."
    ),
    "Подготовка…": "Preparing…",
    "✓ Готово": "✓ Done",
    "Выберите папку установки": "Select installation folder",
    "Выберите рабочую папку": "Select workspace folder",
    "Распаковываем файлы приложения…": "Extracting application files…",
    "Настраиваем рабочую папку…": "Setting up workspace folder…",
    "Создаём ярлыки…": "Creating shortcuts…",
    "Регистрируем приложение в Windows…": "Registering app in Windows…",
    "Установка завершена!": "Installation complete!",
    "Удаляем ярлыки и автозапуск…": "Removing shortcuts and autostart…",
    "Удаляем файлы программы (ваши медиафайлы не трогаем)…": (
        "Removing application files (your media files are untouched)…"
    ),
    "Удаление завершено!": "Uninstall complete!",
    "Будут удалены исполняемые файлы программы, ярлыки и запись в автозапуске. Ваша рабочая папка с сохранёнными файлами не будет затронута.": (
        "Program binaries, shortcuts, and autostart entry will be removed. Your workspace folder and saved files will NOT be touched."
    ),
    "Папка установки программы": "Application install folder",
    "Рабочая папка для скриншотов, записей и загрузок": "Workspace folder for screenshots, recordings & downloads",
    "Создать ярлык на рабочем столе": "Create Desktop shortcut",
    "Добавить ярлык в меню «Пуск»": "Add Start Menu shortcut",
    "✓ Установлено": "✓ Installed",
    "✕ Ошибка": "✕ Error",
    "Проверьте права доступа к папке.": "Check folder write permissions.",
    "✓ Удалено": "✓ Removed",
    "Не найден архив payload.zip. Соберите релиз через scripts/build_release.ps1.": (
        "payload.zip archive not found. Build the release via scripts/build_release.ps1."
    ),
    "Обнаружена существующая установка — ваши настройки settings.json будут сохранены.": (
        "Existing installation detected — your settings.json will be preserved."
    ),
    "Проверяем последнюю версию на GitHub…": "Checking latest release on GitHub…",
    "Онлайн-установщик · скачает последнюю версию с GitHub при запуске": (
        "Online installer · downloads the latest release from GitHub on install"
    ),
    "Проверьте подключение к интернету и права доступа к папке.": (
        "Check your internet connection and folder write permissions."
    ),
    "Установка отменена пользователем.": "Installation cancelled by user.",
    "Не удалось получить ссылку на загрузку архива.": "Could not obtain archive download URL.",
    "Не удалось определить последний релиз на GitHub.": "Could not determine the latest GitHub release.",
}


def _plural_monitors(m: re.Match[str]) -> str:
    n = int(m.group(1))
    return f"{n} monitor" if n == 1 else f"{n} monitors"


# Ordered dynamic pattern translations for f-strings & composed UI labels.
EN_PATTERNS: list[tuple[re.Pattern[str], object]] = [
    (re.compile(r"^(\d+) монитор[аов]*$"), _plural_monitors),
    # Sidebar nav counts & Tray / Chrome
    (re.compile(r"^Скриншоты\s+\((\d+)\)$"), r"Screenshots (\1)"),
    (re.compile(r"^Видео → MP3\s+\((\d+)\)$"), r"Video → MP3 (\1)"),
    (re.compile(r"^Скриншоты\s*\((\d+)\)$"), r"Screenshots (\1)"),
    (re.compile(r"^Открыть (.+)$"), r"Open \1"),
    (re.compile(r"^Настройки (.+)$"), r"\1 Settings"),
    (re.compile(r"^Папка (.+)$"), r"\1 Folder"),
    (re.compile(r"^Выйти из (.+)$"), r"Quit \1"),
    (re.compile(r"^Закрыть (.+)\?$"), r"Quit \1?"),
    (re.compile(r"^(.+) — быстрые скриншоты и медиа$"), r"\1 — fast screenshots & media"),
    (re.compile(r"^Развернуть главное окно (.+) со всеми инструментами$"), r"Open main \1 window with all tools"),
    (re.compile(r"^Доступно обновление (.+) v(.+)$"), r"Update available: \1 v\2"),
    (re.compile(r"^Доступно обновление v(.+)$"), r"Update available: v\1"),
    (re.compile(r"^Внимание: не найдены движки \((.+)\) в папке bin/\. Часть функций может не работать\.$"),
     r"Warning: missing engines (\1) in bin/. Some features may not work."),
    (re.compile(r"^(.+) свёрнут в трей\. Скриншот области: (.+)\. Нажмите на иконку в трее для мини-панели\.$"),
     r"\1 minimized to tray. Area screenshot: \2. Click tray icon for mini panel."),
    (re.compile(r"^(.+) свёрнут в трей\. Нажмите на иконку в трее для быстрого доступа\.$"),
     r"\1 minimized to tray. Click the tray icon for quick access."),
    (re.compile(r"^Общая рабочая папка: (.+)$"), r"Shared workspace: \1"),
    (re.compile(r"^Общая рабочая папка (.+)$"), r"Shared \1 Workspace"),
    (re.compile(r"^Рабочая папка — (.+) v(.+)$"), r"Workspace — \1 v\2"),
    (re.compile(r"^Версия v(.+) · Единое хранилище с синхронизацией инструментов$"),
     r"Version v\1 · Unified storage synced across all tools"),
    (re.compile(r"^Выберите общую рабочую папку (.+)$"), r"Select shared \1 workspace folder"),
    (re.compile(r"^Готов к работе · (\d+) монитор[аов]*$"),
     lambda m: f"Ready · {_plural_monitors(m)}"),
    (re.compile(r"^●  Готов к работе  ·  (\d+) монитор[аов]*  ·  FFmpeg \+ yt-dlp$"),
     lambda m: f"●  Ready  ·  {_plural_monitors(m)}  ·  FFmpeg + yt-dlp"),

    # Hotkeys & tooltips
    (re.compile(r"^Активна \((.+)\)$"), r"Active (\1)"),
    (re.compile(r"^✓ Активна \((.+)\)$"), r"✓ Active (\1)"),
    (re.compile(r"^⚠ (.+)$"), lambda m: f"⚠ {_tr_inline(m.group(1))}"),
    (re.compile(r"^Не удалось назначить \(код (.+)\)$"), r"Failed to register (code \1)"),
    (re.compile(r"^Скриншот области \((.+)\)$"), r"Area screenshot (\1)"),
    (re.compile(r"^Скриншот всего экрана \((.+)\)$"), r"Full screen screenshot (\1)"),
    (re.compile(r"^Весь экран \((.+)\)$"), r"Full screen (\1)"),
    (re.compile(r"^Запись области \((.+)\)$"), r"Record area (\1)"),
    (re.compile(r"^Пипетка цвета \((.+)\)$"), r"Color picker (\1)"),
    (re.compile(r"^Область: (.+)  •  Весь экран: (.+)$"), r"Area: \1  •  Full screen: \2"),
    (re.compile(r"^Область: (.+)$"), r"Area: \1"),
    (re.compile(r"^Горячая клавиша области: (.+)$"), r"Area hotkey: \1"),

    # Overview cards
    (re.compile(r"^В библиотеке: (\d+)  ·  (.+)$"), lambda m: f"In library: {m.group(1)}  ·  {_tr_inline(m.group(2))}"),
    (re.compile(r"^Записей: (\d+)  ·  (.+)$"), r"Recordings: \1  ·  \2"),
    (re.compile(r"^(.+) / GIF · Telegram < 20 МБ$"), r"\1 / GIF · Telegram < 20 MB"),
    (re.compile(r"^Файлов: (\d+) · (.+)$"), lambda m: f"Files: {m.group(1)} · {_tr_inline(m.group(2))}"),
    (re.compile(r"^Файлов: (\d+)$"), r"Files: \1"),
    (re.compile(r"^EXIF-очистка · (.+)$"), lambda m: f"EXIF strip · {_tr_inline(m.group(1))}"),
    (re.compile(r"^Нарезок: (\d+) · (.+)$"), lambda m: f"Clips: {m.group(1)} · {_tr_inline(m.group(2))}"),
    (re.compile(r"^Пипетка: (.+) · Цветов: (\d+)$"), r"Picker: \1 · Colors: \2"),
    (re.compile(r"^Пипетка: (.+)$"), r"Picker: \1"),
    (re.compile(r"^Пока действий в этой сессии нет\. Нажмите (.+) для мгновенного скриншота или выберите любой инструмент выше\.$"),
     r"No activity in this session yet. Press \1 for an instant screenshot or pick any tool above."),

    # Storage & Settings dynamic strings
    (re.compile(r"^Общая \(\\(.+)\)$"), r"Shared (\\\1)"),
    (re.compile(r"^Скриншоты: (.+)$"), lambda m: f"Screenshots: {_tr_inline(m.group(1))}"),
    (re.compile(r"^Записи: (.+)$"), lambda m: f"Recordings: {_tr_inline(m.group(1))}"),
    (re.compile(r"^Изображения: (.+)$"), lambda m: f"Images: {_tr_inline(m.group(1))}"),
    (re.compile(r"^Загрузчик: (.+)$"), lambda m: f"Downloader: {_tr_inline(m.group(1))}"),
    (re.compile(r"^Загрузки: (.+)$"), lambda m: f"Downloads: {_tr_inline(m.group(1))}"),
    (re.compile(r"^Нарезка: (.+)$"), lambda m: f"Clips: {_tr_inline(m.group(1))}"),
    (re.compile(r"^MP3: (.+)$"), lambda m: f"MP3: {_tr_inline(m.group(1))}"),
    (re.compile(r"^(.+): исходник$"), lambda m: f"{_tr_inline(m.group(1))}: source"),
    (re.compile(r"^(.+): своя папка$"), lambda m: f"{_tr_inline(m.group(1))}: custom folder"),
    (re.compile(r"^О программе и обновления (.+)$"), r"About & \1 Updates"),
    (re.compile(r"^Текущая версия: v(.+) · Автообновление через GitHub Releases$"),
     r"Current version: v\1 · Auto-update via GitHub Releases"),
    (re.compile(r"^Пример имени файла:  (.+)$"), r"Filename preview:  \1"),
    (re.compile(r"^Скрывать окно (.+) при съёмке кнопкой$"), r"Hide \1 window when capturing via button"),
    (re.compile(r"^Если открытый Chrome/Edge блокирует файл cookies, (.+) автоматически скачает без них\. Для закрытых видео надёжнее всего «Файл cookies\.txt» или Firefox\.$"),
     r"If open Chrome/Edge locks the cookies DB, \1 automatically falls back without cookies. For private videos, «cookies.txt» or Firefox is most reliable."),
    (re.compile(r"^Общая категория (.+), папка исходного видео или произвольная директория\.$"),
     r"Shared category \1, source file folder, or a custom directory."),
    (re.compile(r"^Установлена версия: (.+)$"), r"Installed version: \1"),
    (re.compile(r"^Проверяем релизы в (.+)…$"), r"Checking releases in \1…"),
    (re.compile(r"^Доступна новая версия (.+) v(.+) \(установлена v(.+)\)\.$"),
     r"New version \1 v\2 available (installed v\3)."),
    (re.compile(r"^Установлена актуальная версия (.+) v(.+)\.$"), r"\1 v\2 is up to date."),
    (re.compile(r"^Скачать и установить v(.+)$"), r"Download & Install v\1"),
    (re.compile(r"^Скачиваем (.+)…$"), r"Downloading \1…"),
    (re.compile(r"^Файл скачан: (.+)$"), r"Downloaded file: \1"),

    # Bitrates & Units
    (re.compile(r"^(\d+) кбит/с \(по умолч\.\)$"), r"\1 kbps (default)"),
    (re.compile(r"^(\d+) кбит/с \(по умолчанию\)$"), r"\1 kbps (default)"),
    (re.compile(r"^(\d+) кбит/с$"), r"\1 kbps"),
    (re.compile(r"^([0-9.,]+) Б$"), r"\1 B"),
    (re.compile(r"^([0-9.,]+) КБ$"), r"\1 KB"),
    (re.compile(r"^([0-9.,]+) МБ$"), r"\1 MB"),
    (re.compile(r"^([0-9.,]+) ГБ$"), r"\1 GB"),
    (re.compile(r"^([0-9.,]+) ТБ$"), r"\1 TB"),

    # Screenshots Library & Editor dynamic strings
    (re.compile(r"^Библиотека скриншотов \((\d+)\)$"), r"Screenshots Library (\1)"),
    (re.compile(r"^([A-Z]+) · (Автосохранение|По кнопке) · (Редактор|Уведомление)(?: · (\d+) с)?$"),
     lambda m: f"{m.group(1)} · {_tr_inline(m.group(2))} · {_tr_inline(m.group(3))}"
     + (f" · {m.group(4)} s" if m.group(4) else "")),
    (re.compile(r"^Скриншот (\d+) × (\d+) px скопирован в буфер и сохранён\.$"),
     r"Screenshot \1 × \2 px copied to clipboard and saved."),
    (re.compile(r"^Скриншот (\d+) × (\d+) px скопирован в буфер \(можно сразу вставить Ctrl\+V\)\.$"),
     r"Screenshot \1 × \2 px copied to clipboard (ready to paste with Ctrl+V)."),
    (re.compile(r"^Удалить файл с диска\?\n(.+)$"), r"Delete file from disk?\n\1"),
    (re.compile(r"^Снимок (.+)$"), r"Shot \1"),
    (re.compile(r"^Скриншот (\d+)×(\d+)$"), r"Screenshot \1×\2"),
    (re.compile(r"^Последний скрин \((.+)\) · (\d+)×(\d+)$"), lambda m: f"Latest shot ({_tr_inline(m.group(1))}) · {m.group(2)}×{m.group(3)}"),
    (re.compile(r"^Последний скрин · (\d+)×(\d+)$"), r"Latest shot · \1×\2"),
    (re.compile(r"^Сделайте скриншот кнопкой выше или клавишей (.+)\. Здесь появятся свежие снимки из буфера и сохранённые файлы из вашей папки скриншотов\.$"),
     r"Take a screenshot above or press \1. Recent clipboard shots and saved files from your folder will appear here."),
    (re.compile(r"^(\d+) × (\d+) px  •  Ctrl\+C копировать • Ctrl\+Enter копировать и закрыть$"),
     r"\1 × \2 px  •  Ctrl+C copy • Ctrl+Enter copy & close"),
    (re.compile(r"^Обрезано: (\d+) × (\d+) px \(можно отменить Ctrl\+Z\)$"), r"Cropped: \1 × \2 px (Ctrl+Z to undo)"),
    (re.compile(r"^Сохранено и скопировано ✓  (.+)$"), r"Saved & copied ✓  \1"),
    (re.compile(r"^Сохранено ✓  (.+)$"), r"Saved ✓  \1"),
    (re.compile(r"^Сохранено: (.+)$"), r"Saved: \1"),
    (re.compile(r"^Скопировано в буфер: (.+)$"), r"Copied to clipboard: \1"),
    (re.compile(r"^Удалён файл: (.+)$"), r"Deleted file: \1"),
    (re.compile(r"^Не удалось открыть изображение: (.+)$"), r"Failed to open image: \1"),
    (re.compile(r"^Не удалось сохранить файл: (.+)$"), r"Failed to save file: \1"),
    (re.compile(r"^Не удалось удалить файл: (.+)$"), r"Failed to delete file: \1"),
    (re.compile(r"^Ошибка сохранения: (.+)$"), r"Save error: \1"),
    (re.compile(r"^Не удалось записать (.+)$"), r"Failed to write \1"),
    (re.compile(r"^Скопировано в буфер, но не удалось сохранить файл: (.+)$"),
     r"Copied to clipboard, but failed to save file: \1"),

    # Color Picker dynamic strings
    (re.compile(r"^Скопирован (.+) ✓$"), r"Copied \1 ✓"),
    (re.compile(r"^Скопировать (.+)$"), r"Copy \1"),
    (re.compile(r"^Последние цвета \((\d+)\)$"), r"Recent Colors (\1)"),
    (re.compile(r"^Нажмите, чтобы выбрать и скопировать (.+)$"), r"Click to select and copy \1"),

    # Screen Recorder & Video dynamic strings
    (re.compile(r"^Выделите область для записи \((.+), (\d+) fps\)  ·  Двойной клик — весь экран  ·  Старт после подтверждения  ·  Esc / ПКМ — отмена$"),
     r"Drag to select recording area (\1, \2 fps)  ·  Double-click — full screen  ·  Confirm to start  ·  Esc / RMB — cancel"),
    (re.compile(r"^Записывать микрофон: (.+)$"), lambda m: f"Record microphone: {_tr_inline(m.group(1))}"),
    (re.compile(r"^Системный по умолчанию \((.+)\)$"), r"System default (\1)"),
    (re.compile(r"^Область (\d+)×(\d+) выбрана\. Настройте звук на панели и нажмите «Начать»\.$"),
     r"Area \1×\2 selected. Adjust audio on the bar and click «Start»."),
    (re.compile(r"^Идёт запись (.+) \((\d+)×(\d+), (\d+) fps(.*)\)…$"),
     lambda m: f"Recording {m.group(1)} ({m.group(2)}×{m.group(3)}, {m.group(4)} fps{_tr_audio_suffix(m.group(5))})…"),
    (re.compile(r"^Запись сохранена(.*): (.+)$"),
     lambda m: f"Recording saved{_tr_audio_suffix(m.group(1))}: {m.group(2)}"),
    (re.compile(r"^Библиотека записей \((\d+)\)$"), r"Recordings Library (\1)"),
    (re.compile(r"^Видео из Записей и YouTube \((\d+)\)$"), r"Videos from Recordings & YouTube (\1)"),
    (re.compile(r"^Видеофайлы \((.+)\);;Все файлы \(\*\.\*\)$"), r"Video files (\1);;All files (*.*)"),
    (re.compile(r"^(.+) · анализ…$"), r"\1 · analyzing…"),
    (re.compile(r"^Запись: (.+)$"), r"Recording: \1"),
    (re.compile(r"^([0-9.,]+) с · (.+)$"), lambda m: f"{m.group(1)} s · {_tr_inline(m.group(2))}"),
    (re.compile(r"^([0-9.,]+) с$"), r"\1 s"),
    (re.compile(r"^✓ Готово: (.+)  ·  (.+) → (.+) \((.+)\)$"),
     lambda m: f"✓ Done: {m.group(1)}  ·  {_tr_inline(m.group(2))} → {_tr_inline(m.group(3))} ({m.group(4)})"),
    (re.compile(r"^Обработка: (\d+)%$"), r"Processing: \1%"),
    (re.compile(r"^FFmpeg завершился с кодом (.+)\.$"), r"FFmpeg exited with code \1."),
    (re.compile(r"^Не удалось создать папку: (.+)$"), r"Failed to create folder: \1"),
    (re.compile(r"^Не удалось подготовить папку сохранения: (.+)$"), r"Failed to prepare output folder: \1"),
    (re.compile(r"^Ошибка запуска записи: (.+)$"), r"Failed to start recording: \1"),
    (re.compile(r"^Запись завершилась с кодом (.+)\.$"), r"Recording exited with code \1."),
    (re.compile(r"^Ошибка обработки видео: (.+)$"), r"Video processing error: \1"),

    # Images dynamic strings
    (re.compile(r"^Скриншоты из библиотеки PrismTools \((\d+)\)$"), r"Screenshots from PrismTools Library (\1)"),
    (re.compile(r"^Качество: (\d+)%$"), r"Quality: \1%"),
    (re.compile(r"^Изображения \((.+)\);;Все файлы \(\*\.\*\)$"), r"Images (\1);;All files (*.*)"),
    (re.compile(r"^Очередь изображений \((\d+)\)$"), r"Image Queue (\1)"),
    (re.compile(r"^Файл (\d+) из (\d+): (.+) — (\d+)%$"), r"File \1 of \2: \3 — \4%"),
    (re.compile(r"^Файл (\d+) из (\d+): (.+)$"), r"File \1 of \2: \3"),
    (re.compile(r"^Обработано (\d+) из (\d+)$"), r"Processed \1 of \2"),
    (re.compile(r"^Отменено\. Успешно обработано: (\d+)\.$"), r"Cancelled. Successfully processed: \1."),
    (re.compile(r"^✓ Готово! Файлов: (\d+)  ·  (.+) → (.+) \((.+)\)$"),
     lambda m: f"✓ Done! Files: {m.group(1)}  ·  {_tr_inline(m.group(2))} → {_tr_inline(m.group(3))} ({m.group(4)})"),
    (re.compile(r"^✓ Готово! Обработано файлов: (\d+)\.$"), r"✓ Done! Processed files: \1."),
    (re.compile(r"^Конвертация (\d+) шт\. → (.+)$"), r"Converted \1 files → \2"),
    (re.compile(r"^Изображения готовы \((\d+)\)$"), r"Images ready (\1)"),
    (re.compile(r"^Завершено с ошибками: успешно (\d+), ошибок (\d+)\.$"),
     r"Completed with errors: \1 succeeded, \2 failed."),
    (re.compile(r"^Успешно: (\d+), ошибок: (\d+)$"), r"Succeeded: \1, failed: \2"),
    (re.compile(r"^Не удалось обработать файлы \(ошибок: (\d+)\)\.$"), r"Failed to process files (errors: \1)."),
    (re.compile(r"^Не удалось обработать файлы \((.+)\)\.$"), r"Failed to process files (\1)."),

    # MP3 & Trimmer dynamic strings
    (re.compile(r"^Видео из YouTube / библиотеки PrismTools \((\d+)\)$"), r"Videos from YouTube / PrismTools Library (\1)"),
    (re.compile(r"^Очередь файлов \((\d+)\)$"), r"File Queue (\1)"),
    (re.compile(r"^Готово к конвертации файлов: (\d+)\. Нажмите «Конвертировать в MP3»\.$"),
     r"Ready to convert \1 file(s). Click «Convert to MP3»."),
    (re.compile(r"^Конвертация… (\d+)%$"), r"Converting… \1%"),
    (re.compile(r"^Добавлено видеофайлов: (\d+)\. Пропущено неподдерживаемых файлов: (\d+)\.$"),
     r"Added \1 video file(s). Skipped \2 unsupported file(s)."),
    (re.compile(r"^Конвертация отменена\. Успешно сохранено файлов до отмены: (\d+)\.$"),
     r"Conversion cancelled. Files saved before cancellation: \1."),
    (re.compile(r"^Конвертировано MP3: (\d+) шт\.$"), r"Converted \1 MP3 file(s)"),
    (re.compile(r"^Готово! MP3 сохранён: (.+)$"), r"Done! MP3 saved: \1"),
    (re.compile(r"^Готово! Успешно конвертировано файлов: (\d+)\.$"), r"Done! Successfully converted \1 file(s)."),
    (re.compile(r"^Завершено с ошибками: успешно (\d+), ошибок (\d+)\. Подробности смотрите в таблице и техническом логе ниже\.$"),
     r"Completed with errors: \1 succeeded, \2 failed. See table and technical log below."),
    (re.compile(r"^Выбрать из библиотеки PrismTools \((\d+)\)$"), r"Pick from PrismTools Library (\1)"),
    (re.compile(r"^Аудио и видео \((.+)\);;Все файлы \(\*\.\*\)$"), r"Audio & Video (\1);;All files (*.*)"),
    (re.compile(r"^\[Плеер\] (.+)$"), r"[Player] \1"),
    (re.compile(r"^Текущее время: (.+) / (.+)$"), r"Current time: \1 / \2"),
    (re.compile(r"^Выбранный фрагмент: (.+)$"), r"Selected clip: \1"),
    (re.compile(r"^(.+) — можно сразу выделить и вырезать следующий кусочек\.$"),
     lambda m: f"{_tr_inline(m.group(1))} — you can select and trim another clip right away."),
    (re.compile(r"^Фрагмент сохранён: (.+) \((.+)\)$"), r"Clip saved: \1 (\2)"),
    (re.compile(r"^Сохранение фрагмента… (\d+)%$"), r"Saving clip… \1%"),

    # Downloader / Workers dynamic strings
    (re.compile(r"^Подключаемся к (.+)\.\.\.$"), lambda m: f"Connecting to {_tr_inline(m.group(1))}..."),
    (re.compile(r"^Подключение к (.+)\.\.\.$"), lambda m: f"Connecting to {_tr_inline(m.group(1))}..."),
    (re.compile(r"^Повторное подключение к (.+) без cookies\.\.\.$"),
     lambda m: f"Reconnecting to {_tr_inline(m.group(1))} without cookies..."),
    (re.compile(r"^Получение информации \((.+)\)\.\.\.$"), lambda m: f"Fetching info ({_tr_inline(m.group(1))})..."),
    (re.compile(r"^(\d+(?:\.\d+)? (?:Б|КБ|МБ|ГБ|ТБ)(?:/с)?(?: из [^•]+)?(?: • .*)?|фрагмент \d+/\d+.*|осталось \d+:\d+.*)$"),
     lambda m: m[1].replace(" из ", " of ").replace("фрагмент ", "fragment ").replace("осталось ", "remaining ")
     .replace("КБ", "KB").replace("МБ", "MB").replace("ГБ", "GB").replace("ТБ", "TB").replace("Б", "B").replace("/с", "/s")),
    (re.compile(r"^(.+) · Плейлист$"), lambda m: f"{_tr_inline(m[1])} · Playlist"),
    (re.compile(r"^Включить cookies из (.+)\?$"), lambda m: f"Enable cookies from {_tr_inline(m[1])}?"),
    (re.compile(r"^В плейлисте (\d+) элементов\.$"), r"This playlist contains \1 items."),
    (re.compile(r"^От (\d+)$"), r"\1 or more"),
    (re.compile(r"^Пауза перед загрузкой · (\d+) с$"), r"Waiting to download · \1 s"),
    (re.compile(r"^(\d+) с$"), r"\1 s"),
    (re.compile(r"^Прошло ([\d:]+) · Нет новых данных о ходе загрузки (\d+) с$"),
     r"Elapsed \1 · No progress updates for \2 s"),
    (re.compile(r"^Прошло ([\d:]+)$"), r"Elapsed \1"),
    (re.compile(r"^Статус: (.+)$"), lambda m: f"Status: {_tr_inline(m.group(1))}"),
    (re.compile(r"^Скорость: (.+)$"), lambda m: f"Speed: {_tr_inline(m.group(1))}"),
    (re.compile(r"^Название: (.+)$"), r"Title: \1"),
    (re.compile(r"^Итоговый файл: (.+)$"), r"Output file: \1"),
    (re.compile(r"^Плейлист \((\d+) элементов\)$"), r"Playlist (\1 items)"),
    (re.compile(r"^Cookies: не выбран ▾$"), "Cookies: not set ▾"),
    (re.compile(r"^Cookies: Файл cookies\.txt ▾$"), "Cookies: cookies.txt ▾"),
    (re.compile(r"^Превью получено \(без cookies — открытый (.+) заблокировал файл\)\. Нажмите «Скачать»\.$"),
     r"Preview loaded (without cookies — open \1 locked its DB). Click «Download»."),
    (re.compile(r"^Активны cookies (.+)\. Если браузер открыт и блокирует файл, PrismTools автоматически скачает без них\. Нажмите, чтобы переключить\.$"),
     r"Cookies active (\1). If the browser is open and locks its DB, PrismTools automatically retries without them. Click to switch."),
    (re.compile(r"^Готово! Сохранён файл: (.+?) \(скачано без cookies браузера\)$"),
     r"Done! Saved file: \1 (downloaded without browser cookies)"),
    (re.compile(r"^Готово! Сохранён файл: (.+)$"), r"Done! Saved file: \1"),
    (re.compile(r"^Готово! Скачан плейлист \((\d+) файлов\)(.*)\.$"),
     lambda m: f"Done! Downloaded playlist ({m.group(1)} files){' (without browser cookies)' if m.group(2) else ''}."),
    (re.compile(r"^Загрузка успешно завершена(.*)!$"),
     lambda m: f"Download completed successfully{' (without browser cookies)' if m.group(1) else ''}!"),
    (re.compile(r"^(.+) заблокировал cookies — повтор без cookies\.\.\.$"),
     r"\1 locked cookies — retrying without cookies..."),
    (re.compile(r"^(.+) заблокировал cookies, а без них загрузка не удалась: (.+)$"),
     lambda m: f"{m.group(1)} locked cookies, and fallback failed: {_tr_inline(m.group(2))}"),
    (re.compile(r"^Браузер \((.+)\) заблокировал cookies, а без них: (.+)$"),
     lambda m: f"Browser ({m.group(1)}) locked cookies, and fallback failed: {_tr_inline(m.group(2))}"),
    (re.compile(r"^(.+)/с$"), lambda m: f"{_tr_inline(m.group(1))}/s"),
    (re.compile(r"^Установлена актуальная версия yt-dlp \((.+)\)\.$"), r"yt-dlp is up to date (\1)."),
    (re.compile(r"^yt-dlp успешно обновлён до версии (.+)\.$"), r"yt-dlp updated to version \1."),
    (re.compile(r"^Не удалось конвертировать файл \(код ошибки FFmpeg: (.+)\)\.$"),
     r"Could not convert file (FFmpeg exit code: \1)."),
    (re.compile(r"^Загрузка завершилась с ошибкой \(код (.+)\)\.$"), r"Download failed (exit code \1)."),
    (re.compile(r"^Ошибка: (.+)$"), lambda m: f"Error: {_tr_inline(m.group(1))}"),
    (re.compile(r"^Не удалось подключиться к GitHub: (.+)$"), r"Could not connect to GitHub: \1"),
    (re.compile(r"^Ошибка загрузки обновления: (.+)$"), r"Update download error: \1"),
    (re.compile(r"^Релизы не найдены в репозитории (.+)\. Опубликуйте первый Release на GitHub\.$"),
     r"No releases found in \1. Publish your first Release on GitHub."),
    (re.compile(r"^GitHub ограничил запросы\. Повторите проверку после (.+) по местному времени\.$"),
     r"GitHub rate limit reached. Try again after \1 local time."),
    (re.compile(r"^GitHub вернул ошибку HTTP (.+)\.$"), r"GitHub returned HTTP \1."),
    (re.compile(r"^Загрузка: (.+) / (.+) МБ$"), r"Downloading: \1 / \2 MB"),
    (re.compile(r"^Загрузка: (.+) МБ$"), r"Downloading: \1 MB"),

    # Dev Pocket dynamic strings
    (re.compile(r"^Длина: (\d+)$"), r"Length: \1"),
    (re.compile(r"^Локально: (.+)  ·  UTC: (.+)$"), r"Local: \1  ·  UTC: \2"),
    (re.compile(r"^Локальное:  (.+)  \((.+)\)$"), lambda m: f"Local:  {m.group(1)}  ({_tr_inline(m.group(2))})"),
    (re.compile(r"^Источник: файл (.+)$"), r"Source: file \1"),
    (re.compile(r"^Вычисление хешей: (.+) \((\d+)%\)…$"), r"Hashing file: \1 (\2%)…"),
    (
        re.compile(r"^… скрыто ещё (\d+) строк для плавности интерфейса \(кнопка «Копировать diff» скопирует всё\)$"),
        r"… \1 more lines hidden for smooth UI (click «Copy diff» to copy everything)",
    ),
    (re.compile(r"^✓ Валидный JSON · (.+) \((.+), (\d+) Б\)$"),
     lambda m: f"✓ Valid JSON · {m.group(1)} ({_tr_inline(m.group(2))}, {m.group(3)} B)"),
    (re.compile(r"^ключей: (\d+)$"), r"keys: \1"),
    (re.compile(r"^элементов: (\d+)$"), r"items: \1"),
    (re.compile(r"^Строка (\d+), колонка (\d+): (.+)$"), r"Line \1, column \2: \3"),
    (re.compile(r"^Ошибка JSON \((.+)\)$"), lambda m: f"JSON error ({_tr_inline(m.group(1))})"),
    (re.compile(r"^Ошибка разбора JWT: (.+)$"), r"JWT parse error: \1"),
    (re.compile(r"^Ошибка чтения файла: (.+)$"), r"File read error: \1"),
    (re.compile(r"^✓ Активен до (.+)$"), r"✓ Valid until \1"),
    (re.compile(r"^⚠ Истёк (.+)$"), r"⚠ Expired \1"),
    (re.compile(r"^Истекает (.+)$"), lambda m: f"Expires {_tr_inline(m.group(1))}"),
    (re.compile(r"^Истёк (.+)$"), lambda m: f"Expired {_tr_inline(m.group(1))}"),
    (re.compile(r"^через (.+)$"), lambda m: f"in {_tr_inline(m.group(1))}"),
    (re.compile(r"^(.+) назад$"), lambda m: f"{_tr_inline(m.group(1))} ago"),
    (re.compile(r"^(\d+) дн (\d+) ч$"), r"\1 d \2 h"),
    (re.compile(r"^(\d+) ч (\d+) мин$"), r"\1 h \2 min"),
    (re.compile(r"^(\d+) мин (\d+) с$"), r"\1 min \2 s"),

    # Installer dynamic strings
    (re.compile(r"^Установка (.+) v(.+)$"), r"Install \1 v\2"),
    (re.compile(r"^Установка (.+)$"), r"Install \1"),
    (re.compile(r"^Последняя версия: v(.+) · (\d+) МБ \(GitHub Releases\)$"),
     r"Latest version: v\1 · \2 MB (GitHub Releases)"),
    (re.compile(r"^Последняя версия: v(.+) \(GitHub Releases\)$"),
     r"Latest version: v\1 (GitHub Releases)"),
    (re.compile(r"^Подключаемся к GitHub \(v(.+)\)…$"), r"Connecting to GitHub (v\1)…"),
    (re.compile(r"^Скачивание v(.+): (.+) / (.+) МБ \((.+) МБ/с\)$"),
     r"Downloading v\1: \2 / \3 MB (\4 MB/s)"),
    (re.compile(r"^Скачивание v(.+): (.+) МБ \((.+) МБ/с\)$"),
     r"Downloading v\1: \2 MB (\3 MB/s)"),
    (re.compile(r"^В релизе (.+) не найден архив приложения \(\.zip\)\.$"),
     r"Application archive (.zip) not found in release \1."),
    (re.compile(r"^Удаление (.+)$"), r"Uninstall \1"),
    (re.compile(r"^Удалить (.+) с этого компьютера\?$"), r"Uninstall \1 from this computer?"),
    (re.compile(r"^Запускать (.+) вместе с Windows \(в системном трее\)$"), r"Launch \1 with Windows (in system tray)"),
    (re.compile(r"^Установить (.+)$"), r"Install \1"),
    (re.compile(r"^Обновить (.+)$"), r"Update \1"),
    (re.compile(r"^Удалить (.+)$"), r"Uninstall \1"),
    (re.compile(r"^Устанавливаем (.+)…$"), r"Installing \1…"),
    (re.compile(r"^Удаляем (.+)…$"), r"Uninstalling \1…"),
    (re.compile(r"^Останавливаем запущенный (.+)…$"), r"Stopping running \1…"),
    (re.compile(r"^Останавливаем (.+)…$"), r"Stopping \1…"),
    (re.compile(r"^Запустить (.+)$"), r"Launch \1"),
    (re.compile(r"^(.+) v(.+) успешно установлен!$"), r"\1 v\2 installed successfully!"),
    (re.compile(r"^(.+) удалён\. Ваши скриншоты, видео и аудиофайлы в рабочей папке сохранены\.$"),
     r"\1 uninstalled. Your screenshots, videos, and audio files in the workspace were preserved."),
    (re.compile(r"^Папка установки: (.+)$"), r"Install folder: \1"),
    (re.compile(r"^(.+) — быстрый настольный мультитул$"), r"\1 — fast desktop multitool"),
    (re.compile(r"^Ошибка установки: (.+)$"), r"Installation error: \1"),
    (re.compile(r"^Ошибка удаления: (.+)$"), r"Uninstall error: \1"),
    (re.compile(r"^Копирование: (.+)$"), r"Copying: \1"),
    (re.compile(r"^\+ Модули \((\d+)/(\d+)\)$"), r"+ Modules (\1/\2)"),
    (re.compile(r"^Активно модулей: (\d+) из (\d+)$"), r"Active modules: \1 of \2"),
    (re.compile(r"^Модули — (.+)$"), r"Modules — \1"),
    (re.compile(r"^История изменений — (.+)$"), r"Changelog — \1"),
    (re.compile(r"^История изменений (.+)$"), r"\1 Changelog"),
]


def _tr_audio_suffix(raw: str) -> str:
    s = raw or ""
    s = s.replace("звук ПК + микрофон", "PC audio + mic")
    s = s.replace("звук ПК", "PC audio")
    s = s.replace("микрофон", "mic")
    s = s.replace("Звук:", "Audio:")
    return s


def _tr_inline(text: str) -> str:
    """Recursive helper for sub-fragments inside composed dynamic patterns."""
    if not text:
        return text
    stripped = text.strip()
    if stripped in EN_EXACT:
        return EN_EXACT[stripped]
    for pat, repl in EN_PATTERNS:
        m = pat.match(stripped)
        if m:
            return repl(m) if callable(repl) else m.expand(repl)  # type: ignore[arg-type]
    return text
