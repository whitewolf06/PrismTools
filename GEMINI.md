# Правила проекта PrismTools (`GEMINI.md`)

**Единый канонический файл правил проекта — [`AGENTS.md`](AGENTS.md).**
Всегда читай и соблюдай [`AGENTS.md`](AGENTS.md) перед внесением изменений и коммитами.

Краткое напоминание ключевых инвариантов (полный текст — в [`AGENTS.md`](AGENTS.md)):
- **SemVer (`MAJOR.MINOR.PATCH`)**: перед каждым коммитом обязательно повышать `APP_VERSION` в [`app/config.py`](app/config.py) (`PATCH +1` на любой фикс/правку, `MINOR +1` на новую фичу), добавлять запись в [`CHANGELOG.md`](CHANGELOG.md) и указывать версию в commit message.
- **Хранилище**: общая `workspace_root` (`Screenshots`, `YouTube`, `MP3`, `Clips`) с независимым переопределением на каждый тул (`settings.get_*_dir()`) и сквозной синхронизацией через `MediaLibraryService`.
- **UI и надёжность**: Dark-First + Light (`setPalette` + `setStyleSheet` + DWM titlebar), мини-трей без CPU/RAM, 0% CPU в простое, Single Instance (`QLocalServer`), `safe_is_dir`/`safe_is_file`, сохранность `settings.json`, `Запуск.vbs` в UTF-16 LE с BOM.
