"""First-run generation of config.yml from config.example.yml."""

from __future__ import annotations

from pathlib import Path

import pytest

from onavi_anyshake_bridge.cli import main
from onavi_anyshake_bridge.config import bootstrap_config
from onavi_anyshake_bridge.config import bootstrap as bootstrap_module
from onavi_anyshake_bridge.config import ConfigError

EXAMPLE = "sensor:\n  port: /dev/ttyUSB0\nsample_rate: 100\n"


def test_bootstrap_creates_missing_config(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.example.yml").write_text(EXAMPLE)
    target = tmp_path / "nested" / "config.yml"

    assert bootstrap_config(target) is True
    assert target.read_text() == EXAMPLE


def test_bootstrap_never_overwrites(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.example.yml").write_text(EXAMPLE)
    target = tmp_path / "config.yml"
    target.write_text("sample_rate: 50\n")

    assert bootstrap_config(target) is False
    assert target.read_text() == "sample_rate: 50\n"


def test_bootstrap_without_example_fails_clearly(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(bootstrap_module, "find_example", lambda: None)

    with pytest.raises(ConfigError, match="no config.example.yml available"):
        bootstrap_config(tmp_path / "config.yml")


def test_cli_init_config_flag(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.example.yml").write_text(EXAMPLE)
    target = tmp_path / "config.yml"

    assert main(["--config", str(target), "--init-config"]) == 0
    assert target.read_text() == EXAMPLE
    assert main(["--config", str(target), "--init-config"]) == 0


def test_cli_reports_bootstrap_failure_instead_of_hiding_it(tmp_path,
                                                           monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(bootstrap_module, "find_example", lambda: None)

    assert main(["--config", str(tmp_path / "config.yml"), "--check"]) == 2
    err = capsys.readouterr().err
    assert "could not generate config" in err
    assert "config file not found" in err


def test_cli_uses_example_env_override(tmp_path, monkeypatch):
    workdir = tmp_path / "workdir"
    workdir.mkdir()
    example = tmp_path / "custom-example.yml"
    example.write_text("sample_rate: 125\n")
    monkeypatch.setenv("ONAVI_CONFIG_EXAMPLE", str(example))
    monkeypatch.chdir(workdir)
    target = workdir / "config.yml"

    assert main(["--config", str(target), "--init-config"]) == 0
    assert target.read_text() == "sample_rate: 125\n"
