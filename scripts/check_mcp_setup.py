"""Exercise Codex setup against disposable homes only. No live client or profile required."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import tomllib
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import mcp_setup as setup
from app.config import get_subprocess_flags
from app.mcp_access import launch_config, skill_text


def check(root):
    config = setup.codex_config_path()
    skill = setup.user_skill_dir() / "SKILL.md"
    assert root in config.parents and root in skill.parents
    initial = setup.plan_codex_setup()
    assert len(initial) == 3 and not any(c.replaces for c in initial)
    setup.apply_codex_setup(initial)
    assert skill.read_text(encoding="utf-8") == skill_text()
    assert not setup.plan_codex_setup()
    command, args = launch_config()
    if "--cli" in sys.argv:
        # The CLI only reads one entry in a fresh profile, from an empty temporary directory.
        result = subprocess.run(["codex.exe", "mcp", "get", "prismtools", "--json"], cwd=root,
                                capture_output=True, encoding="utf-8", timeout=25,
                                creationflags=get_subprocess_flags())
        assert result.returncode == 0, result.stderr
        entry = json.loads(result.stdout)
        assert entry["transport"]["command"] == command and entry["transport"]["args"] == args
        print("Codex CLI recognized the local stdio command and arguments")

    unrelated = ('# personal settings\n[mcp_servers.first]\ncommand = "one"\n'
                 '[features]\nexample = true\n[mcp_servers.second]\nurl = "https://example.invalid"\n')
    config.write_text(unrelated, encoding="utf-8")
    changes = setup.plan_codex_setup()
    assert len(changes) == 1 and not changes[0].replaces
    setup.apply_codex_setup(changes)
    updated = tomllib.loads(config.read_text(encoding="utf-8"))
    assert updated["mcp_servers"].pop("prismtools")["command"] == command
    assert updated == tomllib.loads(unrelated)

    previous = ('# keep me\n[mcp_servers.other]\ncommand = "other"\n'
                '[mcp_servers.prismtools]\ncommand = "old" # retained\n'
                'args = ["--previous"]\ndisabled_tools = ["download_youtube"]\n'
                'tool_timeout_sec = 240\n[features]\nexample = true\n')
    config.write_text(previous, encoding="utf-8")
    old = config.read_bytes()
    changes = setup.plan_codex_setup()
    assert len(changes) == 1 and changes[0].replaces and config.read_bytes() == old
    setup.apply_codex_setup(changes)
    new_text = config.read_text(encoding="utf-8")
    data = tomllib.loads(new_text)
    assert "# keep me" in new_text and "# retained" in new_text
    assert data["mcp_servers"]["other"] == {"command": "other"} and data["features"]["example"]
    assert data["mcp_servers"]["prismtools"] == {
        "command": command, "args": args, "disabled_tools": ["download_youtube"], "tool_timeout_sec": 240}
    assert not setup.plan_codex_setup()

    for payload in ("[broken", '[mcp_servers.prismtools]\nurl = "https://example.invalid"',
                    '[mcp_servers.prismtools]\ncommand = "old"\nenabled = false'):
        config.write_text(payload, encoding="utf-8")
        try:
            setup.plan_codex_setup()
        except setup.ConfigConflict:
            assert config.read_text(encoding="utf-8") == payload
        else:
            raise AssertionError("Should refuse to overwrite a conflicting config")

    skill.write_text("customized", encoding="utf-8")
    config.write_bytes(old)
    changes = setup.plan_codex_setup()
    assert len(changes) == 2 and all(c.replaces for c in changes)
    config.write_bytes(b"# concurrent edit")
    try:
        setup.apply_codex_setup(changes)
    except setup.ConfigConflict:
        assert config.read_bytes() == b"# concurrent edit"
        assert skill.read_bytes() == b"customized"
    else:
        raise AssertionError("Concurrent edit lost")
    print("Setup, repeat, migration, restrictions, conflict and rollback passed")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        home = Path(tmp).resolve()
        with patch.object(Path, "home", return_value=home), \
                patch.dict(os.environ, CODEX_HOME=str(home / "codex"), USERPROFILE=str(home), HOME=str(home)):
            check(home)
