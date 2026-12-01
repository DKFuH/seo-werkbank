"""No default credentials, repeatable init and explicit Docker wiring."""
import importlib.util
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "full_stack.py"
_spec = importlib.util.spec_from_file_location("seo_full_stack_launcher", SCRIPT)
assert _spec is not None and _spec.loader is not None
full_stack = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(full_stack)


def test_full_stack_env_initialization(tmp_path, monkeypatch):
    file = tmp_path / ".env"
    monkeypatch.setattr(full_stack, "ENV_FILE", file)
    assert set(full_stack.prepare_env()) == {"POSTGRES_PASSWORD", "SEARXNG_SECRET"}
    text = file.read_text(encoding="utf-8")
    values = full_stack._values(text)
    assert all(len(values[k]) == 64 for k in full_stack.SECRET_KEYS)
    assert values["POSTGRES_PASSWORD"] != values["SEARXNG_SECRET"]
    assert full_stack.prepare_env() == []
    assert file.read_text(encoding="utf-8") == text


def test_full_stack_preserves_unrelated_settings(tmp_path, monkeypatch):
    file = tmp_path / ".env"
    file.write_text("SEO_PORT=8123\n# personal value\n", encoding="utf-8")
    monkeypatch.setattr(full_stack, "ENV_FILE", file)
    full_stack.prepare_env()
    result = file.read_text(encoding="utf-8")
    assert "SEO_PORT=8123" in result
    assert "# personal value" in result
    assert result.count("POSTGRES_PASSWORD=") == 1
    assert result.count("SEARXNG_SECRET=") == 1


def test_full_stack_rejects_insecure_password(tmp_path, monkeypatch):
    file = tmp_path / ".env"
    file.write_text("POSTGRES_PASSWORD=change-me\n", encoding="utf-8")
    monkeypatch.setattr(full_stack, "ENV_FILE", file)
    with pytest.raises(ValueError, match="POSTGRES_PASSWORD"):
        full_stack.prepare_env()
    assert "SEARXNG_SECRET" not in file.read_text(encoding="utf-8")


def test_full_stack_compose_file_uses_private_searxng():
    root = Path(__file__).resolve().parents[2]
    content = (root / "docker-compose.full.yml").read_text(encoding="utf-8")
    assert "SEO_SEARXNG_URL: \"http://searxng:8080\"" in content
    assert "POSTGRES_PASSWORD:?" in content
    assert "searxng:" in content
    assert "seo-postgres:" in content
    assert "    expose:" in content
    assert "SEARXNG_SECRET:" in content


def test_full_stack_applies_project_overrides_and_env_file_to_compose(tmp_path, monkeypatch):
    monkeypatch.setattr(full_stack, "ROOT", tmp_path)
    render = tmp_path / "docker-compose.render.yml"
    local = tmp_path / "local override.yml"
    render.touch()
    local.touch()
    env_file = tmp_path / "custom.env"
    captured = []

    def run(argv, **kwargs):
        captured.append((argv, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(full_stack.subprocess, "run", run)
    monkeypatch.setattr(full_stack.sys, "argv", [
        "full_stack.py", "ps", "-p", "seo-test", "-f", render.name, "-f", local.name, "--env-file", env_file.name,
    ])
    assert full_stack.main() == 0
    assert not env_file.exists()
    argv, options = captured[0]
    assert argv == [
        "docker", "compose", "-f", "docker-compose.full.yml", "--project-name", "seo-test",
        "-f", render.as_posix(), "-f", local.as_posix(), "--env-file", env_file.as_posix(), "ps",
    ]
    assert options["cwd"] == tmp_path
    assert options["env"]["SEO_FULL_STACK_ENV_FILE"] == env_file.as_posix()


def test_custom_init_does_not_change_default_secrets(tmp_path, monkeypatch, capsys):
    default = tmp_path / ".env"
    custom = tmp_path / "restore-test.env"
    default.write_text("# existing environment\n", encoding="utf-8")
    monkeypatch.setattr(full_stack, "ROOT", tmp_path)
    monkeypatch.setattr(full_stack, "ENV_FILE", default)
    monkeypatch.setattr(full_stack.sys, "argv", ["full_stack.py", "init", "--env-file", custom.name])
    assert full_stack.main() == 0
    assert default.read_text(encoding="utf-8") == "# existing environment\n"
    new_values = full_stack._values(custom.read_text(encoding="utf-8"))
    assert set(new_values) == set(full_stack.SECRET_KEYS)
    output = capsys.readouterr().out
    assert all(value not in output for value in new_values.values())


def test_default_compose_target_and_invalid_override(tmp_path, monkeypatch):
    monkeypatch.setattr(full_stack, "ROOT", tmp_path)
    assert full_stack.ComposeContext(None, [], None).argv == ["docker", "compose", "-f", "docker-compose.full.yml"]
    with pytest.raises(ValueError, match="project name"):
        full_stack.ComposeContext("invalid project", [], None)
    with pytest.raises(ValueError, match="override is not a file"):
        full_stack.ComposeContext("seo-test", [Path("missing.yml")], None)


@pytest.mark.skipif(shutil.which("docker") is None, reason="Docker CLI unavailable")
def test_real_compose_resolves_selected_environment_and_override(tmp_path, monkeypatch):
    if subprocess.run(["docker", "compose", "version"], capture_output=True, check=False).returncode:
        pytest.skip("Compose plugin unavailable")
    for key in ("POSTGRES_PASSWORD", "SEARXNG_SECRET", "SEO_PORT"):
        monkeypatch.delenv(key, raising=False)
    env_file = tmp_path / "custom.env"
    env_file.write_text("POSTGRES_PASSWORD=ci-placeholder-only\nSEARXNG_SECRET=ci-placeholder-only\n"
                        "SEO_PORT=28123\nSEO_COMPOSE_SMOKE=from-custom-env\n", encoding="utf-8")
    override = tmp_path / "override.yml"
    override.write_text("services:\n  app:\n    environment:\n      SEO_OVERRIDE_SMOKE: from-override\n", encoding="utf-8")
    context = full_stack.ComposeContext("seo-context-test", [override], env_file)
    result = subprocess.run([*context.argv, "config", "--format", "json"], cwd=full_stack.ROOT,
                            env=context.env, capture_output=True, text=True, check=True)
    config = json.loads(result.stdout)
    assert config["name"] == "seo-context-test"
    app = config["services"]["app"]
    assert any(str(port["published"]) == "28123" for port in app["ports"])
    assert app["environment"]["SEO_COMPOSE_SMOKE"] == "from-custom-env"
    assert app["environment"]["SEO_OVERRIDE_SMOKE"] == "from-override"
