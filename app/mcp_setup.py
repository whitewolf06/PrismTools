"""Prepare a local Codex connection only after the user clicks Connect."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
import tomllib

from .config import safe_is_file
from .mcp_access import client_config, launch_config, skill_dir


class ConfigConflict(ValueError):
    """A non-local server or an invalid profile must be reviewed by its owner."""


def codex_config_path() -> Path:
    home = os.getenv("CODEX_HOME")
    return (Path(home).expanduser() if home else Path.home() / ".codex") / "config.toml"


def user_skill_dir() -> Path:
    return Path.home() / ".agents" / "skills" / "prismtools"


def _config_bytes(original: bytes) -> tuple[bytes, bool]:
    # Keep existing comments and client-specific server options, including restrictions.
    import tomlkit
    from tomlkit.exceptions import TOMLKitError

    text = original.decode("utf-8-sig")
    data = tomllib.loads(text)
    servers = data.get("mcp_servers", {})
    if not isinstance(servers, dict):
        raise ConfigConflict()
    expected = tomllib.loads(client_config("toml"))["mcp_servers"]["prismtools"]
    current = servers.get("prismtools")
    if current is not None:
        if not isinstance(current, dict) or "url" in current or not current.get("command"):
            raise ConfigConflict()
        if current.get("enabled") is False:
            raise ConfigConflict()
        if current["command"] == expected["command"] and current.get("args", []) == expected["args"]:
            return original, False
    try:
        doc = tomlkit.parse(text)
        if current is None:
            doc.setdefault("mcp_servers", tomlkit.table())["prismtools"] = expected
        else:
            for key in ("command", "args"):
                doc["mcp_servers"]["prismtools"][key] = expected[key]
        result = tomlkit.dumps(doc)
    except TOMLKitError as exc:
        raise ConfigConflict() from exc
    data.setdefault("mcp_servers", {})["prismtools"] = (
        {**current, "command": expected["command"], "args": expected["args"]} if current else expected
    )
    if tomllib.loads(result) != data:
        raise ConfigConflict()
    return result.encode("utf-8"), current is not None


def _read(path: Path) -> bytes | None:
    if path.is_symlink():
        raise ConfigConflict()
    return path.read_bytes() if safe_is_file(path) else None


@dataclass(frozen=True)
class Change:
    path: Path
    before: bytes | None
    after: bytes
    replaces: bool

    def write(self, *, rollback=False):
        expected, new = (self.after, self.before) if rollback else (self.before, self.after)
        if _read(self.path) != expected:
            raise ConfigConflict()
        if new is None:
            self.path.unlink()
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        stream = NamedTemporaryFile(dir=self.path.parent, delete=False)
        temp = Path(stream.name)
        try:
            with stream:
                stream.write(new)
            if _read(self.path) != expected:
                raise ConfigConflict()
            temp.replace(self.path)
        finally:
            temp.unlink(missing_ok=True)


def plan_codex_setup() -> list[Change]:
    command, args = launch_config()
    if not safe_is_file(command) or (args and not safe_is_file(args[0])):
        raise FileNotFoundError(command)
    config = codex_config_path()
    target = user_skill_dir()
    if not config.is_absolute() or target.is_symlink() or (target / "agents").is_symlink():
        raise ConfigConflict()
    old_config = _read(config)
    try:
        new_config, replaces = _config_bytes(old_config or b"")
    except (ValueError, TypeError, KeyError) as exc:
        raise ConfigConflict() from exc
    changes = []
    for name in ("SKILL.md", "agents/openai.yaml"):
        path = target / name
        before = _read(path)
        after = (skill_dir() / name).read_bytes()
        if before != after:
            changes.append(Change(path, before, after, before is not None))
    if new_config != old_config:
        changes.append(Change(config, old_config, new_config, replaces))
    return changes


def apply_codex_setup(changes: list[Change]) -> None:
    written = []
    try:
        for change in changes:
            change.write()
            written.append(change)
    except (OSError, ConfigConflict):
        for change in reversed(written):
            change.write(rollback=True)
        raise
