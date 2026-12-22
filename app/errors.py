"""Translate technical FFmpeg and yt-dlp errors into clear Russian messages."""

from __future__ import annotations

import re


def translate_ffmpeg_error(raw_output: str, return_code: int = 1) -> str:
    """Convert raw FFmpeg stderr text into a human-friendly Russian explanation."""
    text = (raw_output or "").strip()
    low = text.lower()

    if not text:
        return f"Не удалось конвертировать файл (код ошибки FFmpeg: {return_code})."

    if (
        "does not contain any stream" in low
        or "matches no streams" in low
        or "stream map" in low and "matches no" in low
    ):
        return "В выбранном видеофайле нет аудиодорожки — извлечь звук невозможно."

    if "no such file or directory" in low or "cannot find the file" in low:
        return "Файл не найден. Возможно, он был перемещён, переименован или удалён."

    if "permission denied" in low or "access is denied" in low:
        return "Нет прав доступа к файлу или папке сохранения. Выберите другую папку."

    if "no space left on device" in low:
        return "Недостаточно свободного места на диске для сохранения MP3."

    if (
        "invalid data found when processing input" in low
        or "moov atom not found" in low
        or "could not find codec parameters" in low
    ):
        return "Файл повреждён или имеет неподдерживаемый формат."

    if "unknown encoder" in low or "encoder 'libmp3lame' not found" in low:
        return "Встроенный FFmpeg не поддерживает кодирование MP3 (libmp3lame)."

    if "is a directory" in low:
        return "Указанный путь является папкой, а не видеофайлом."

    return (
        "Ошибка конвертации файла. Раскройте «Технический лог» ниже, "
        "чтобы посмотреть подробности от FFmpeg."
    )


def is_browser_cookie_error(raw_output: str) -> bool:
    """Return True if yt-dlp failed while reading/decrypting a browser's local cookies DB."""
    low = (raw_output or "").lower()
    return (
        ("could not copy" in low and "cookie" in low)
        or "failed to decrypt with dpapi" in low
        or "app-bound" in low
        or ("permissionerror" in low and "cookie" in low)
        or "cookie database" in low
        or ("could not find" in low and "cookies" in low)
    )


def translate_yt_dlp_error(raw_output: str, return_code: int = 1) -> str:
    """Convert raw yt-dlp output into a clear Russian error message with actionable hints."""
    text = (raw_output or "").strip()
    low = text.lower()

    if "http error 429" in low or "too many requests" in low:
        return "Сервис временно ограничил запросы (429). Приостановите загрузки и попробуйте позже."
    if "http error 403" in low or "403: forbidden" in low:
        return "Сервис отказал в доступе (403). Проверьте доступность материала и разрешение на скачивание."
    if "yandexmusic" in low and ("failed to parse json" in low or "doctype" in low):
        return "Яндекс Музыка вернула страницу вместо данных трека. Откройте ссылку в сервисе и проверьте доступ."
    if "spotify" in low and "unsupported url" in low:
        return "Загрузка треков из Spotify недоступна. Для офлайн-прослушивания используйте приложение Spotify."

    if not text:
        return f"Загрузка завершилась с ошибкой (код {return_code})."

    if (
        "could not copy" in low
        and "cookie" in low
        or "failed to decrypt with dpapi" in low
        or "app-bound" in low
        or ("permissionerror" in low and "cookie" in low)
        or "cookie database" in low
    ):
        return (
            "Не удалось прочитать cookies из браузера: пока Chrome/Edge открыт (или включено шифрование Chrome), "
            "Windows блокирует файл cookies. Отключите cookies браузера, выберите «Файл cookies.txt» или Firefox "
            "в «Настройках → Загрузчик»."
        )

    if "could not find" in low and "cookies" in low:
        return (
            "Не удалось найти профиль или cookies выбранного браузера. "
            "Убедитесь, что браузер установлен, либо переключите cookies на «Не использовать» / «Файл cookies.txt»."
        )

    if "sign in to confirm you" in low or "confirm you're not a bot" in low or "not a bot" in low:
        return (
            "YouTube запросил проверку аккаунта (защита от ботов). "
            "Подключите cookies из Firefox или «Файл cookies.txt» в «Настройках → Загрузчик» (либо смените прокси)."
        )

    if "sign in to confirm your age" in low or "age-restricted" in low or "confirm your age" in low:
        return (
            "У видео есть возрастное ограничение. Подключите cookies (Firefox или «Файл cookies.txt») "
            "в «Настройках → Загрузчик»."
        )

    if "private video" in low:
        return (
            "Это видео с ограниченным доступом (приватное). "
            "Если у вас есть доступ, подключите cookies (Firefox или «Файл cookies.txt») в «Настройках → Загрузчик»."
        )

    if "members-only" in low or "join this channel" in low:
        return "Это видео доступно только спонсорам канала."

    if (
        "video unavailable" in low
        or "this video is not available" in low
        or "has been removed" in low
        or "account associated with this video has been terminated" in low
        or "this video has been removed" in low
    ):
        return "Видео недоступно: оно удалено, скрыто автором или ограничено в вашем регионе."

    if "this live event will begin" in low or "premieres in" in low:
        return "Трансляция или премьера ещё не началась."

    if (
        "proxyerror" in low
        or "unable to connect to proxy" in low
        or "cannot connect to proxy" in low
        or "socks" in low and ("error" in low or "failed" in low or "refused" in low)
    ):
        return (
            "Не удалось подключиться через указанный прокси-сервер. "
            "Проверьте адрес, порт и протокол (http:// или socks5://) в «Настройках → Загрузчик»."
        )

    if (
        "is not a valid url" in low
        or "unsupported url" in low
        or "truncated id" in low
        or "incomplete youtube id" in low
    ):
        return "Некорректная ссылка. Вставьте полную ссылку на видео или трек (например, https://www.youtube.com/watch?v=...)."

    if "requested format is not available" in low:
        return (
            "Выбранное качество недоступно для этого видео. "
            "Попробуйте качество «Лучшее» или нажмите «Обновить yt-dlp» в «Настройках → Загрузчик»."
        )

    if "ffmpeg is not installed" in low or "ffprobe and ffmpeg not found" in low:
        return "Не найден FFmpeg в папке bin/. Убедитесь, что файлы ffmpeg.exe и ffprobe.exe на месте."

    if "permission denied" in low or "access is denied" in low:
        return "Нет прав на запись в выбранную папку сохранения. Выберите другую папку."

    if "no space left on device" in low:
        return "Недостаточно свободного места на диске для сохранения файла."

    if (
        "unable to download webpage" in low
        or "connection reset" in low
        or "timed out" in low
        or "getaddrinfo failed" in low
        or "name or service not known" in low
        or "failed to resolve" in low
        or "remote end closed connection" in low
        or "ssl" in low and "error" in low
        or "winerror 10054" in low
        or "winerror 10060" in low
        or "winerror 10061" in low
        or "connection refused" in low
        or "eof occurred in violation of protocol" in low
    ):
        return (
            "Не удалось подключиться к сервису (таймаут или обрыв соединения). "
            "Проверьте интернет или укажите прокси в «Настройках → Загрузчик»."
        )

    # Try to extract the last ERROR: line if present
    error_lines = [
        line.strip()
        for line in text.splitlines()
        if re.match(r"^error:", line.strip(), re.IGNORECASE)
    ]
    if error_lines:
        return (
            "Не удалось скачать медиа. Попробуйте обновить yt-dlp или проверить настройки в "
            "«Настройках → Загрузчик» (подробности в техническом логе)."
        )

    return (
        "Произошла ошибка при работе с YouTube. Раскройте «Технический лог», "
        "чтобы увидеть подробное сообщение."
    )
