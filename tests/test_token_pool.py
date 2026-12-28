import json
from pathlib import Path

import pytest

from yapi_mcp.client import resolve_connection
from yapi_mcp.config import (
    YapiSettings,
    _from_mapping,
    load_settings,
    reset_runtime_settings,
)


def _clear_env(monkeypatch) -> None:
    for name in (
        "YAPI_BASE_URL",
        "YAPI_TOKEN",
        "YAPI_UID",
        "YAPI_EMAIL",
        "YAPI_PASSWORD",
    ):
        monkeypatch.delenv(name, raising=False)


def _write_config(tmp_path: Path, cfg: dict) -> None:
    (tmp_path / ".yapi-mcp.json").write_text(json.dumps(cfg), encoding="utf-8")


def test_pool_selects_token_by_project_id(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _clear_env(monkeypatch)
    reset_runtime_settings()
    _write_config(
        tmp_path,
        {
            "base_url": "https://yapi.example.com",
            "token": "generic-token",
            "tokens": {"123": "pool-token-123", "456": "pool-token-456"},
        },
    )

    settings, parts = resolve_connection(
        url="https://yapi.example.com/project/123/interface/api/"
    )
    assert parts.project_id == 123
    assert settings.token == "pool-token-123"

    settings, parts = resolve_connection(
        url="https://yapi.example.com/project/456"
    )
    assert settings.token == "pool-token-456"
    reset_runtime_settings()


def test_pool_miss_falls_back_to_generic_token(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _clear_env(monkeypatch)
    reset_runtime_settings()
    _write_config(
        tmp_path,
        {
            "base_url": "https://yapi.example.com",
            "token": "generic-token",
            "tokens": {"123": "pool-token-123"},
        },
    )

    settings, _ = resolve_connection(
        url="https://yapi.example.com/project/999/interface/api/"
    )
    assert settings.token == "generic-token"

    settings, _ = resolve_connection(url="https://yapi.example.com")
    assert settings.token == "generic-token"
    reset_runtime_settings()


def test_explicit_token_arg_wins_over_pool(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _clear_env(monkeypatch)
    reset_runtime_settings()
    _write_config(
        tmp_path,
        {
            "base_url": "https://yapi.example.com",
            "tokens": {"123": "pool-token-123"},
        },
    )

    settings, _ = resolve_connection(
        url="https://yapi.example.com/project/123", token="arg-token"
    )
    assert settings.token == "arg-token"
    reset_runtime_settings()


def test_pool_beats_env_token(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _clear_env(monkeypatch)
    monkeypatch.setenv("YAPI_BASE_URL", "https://yapi.example.com")
    monkeypatch.setenv("YAPI_TOKEN", "env-token")
    reset_runtime_settings()
    _write_config(tmp_path, {"tokens": {"123": "pool-token-123"}})

    settings, _ = resolve_connection(
        url="https://yapi.example.com/project/123/interface/api/"
    )
    assert settings.token == "pool-token-123"
    reset_runtime_settings()


def test_merged_keeps_pool_from_lower_priority_layer():
    file_cfg = YapiSettings(tokens={"1": "t1"})
    env_cfg = YapiSettings(base_url="https://env.example.com")
    merged = file_cfg.merged(env_cfg)
    assert merged.tokens == {"1": "t1"}
    assert merged.base_url == "https://env.example.com"


def test_public_dict_masks_pool_values():
    data = YapiSettings(tokens={"20": "secret-a", "3": "secret-b"}).public_dict()
    assert data["token_pool_size"] == 2
    assert data["token_pool_project_ids"] == ["20", "3"]
    assert "secret-a" not in json.dumps(data)
    assert "secret-b" not in json.dumps(data)


def test_from_mapping_rejects_non_dict_tokens():
    with pytest.raises(ValueError):
        _from_mapping({"tokens": ["not-a-map"]})


def test_from_mapping_normalizes_tokens(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _clear_env(monkeypatch)
    reset_runtime_settings()
    _write_config(tmp_path, {"tokens": {" 12 ": " tok ", "": "ignored", "13": ""}})

    settings = load_settings()
    assert settings.tokens == {"12": "tok"}
    reset_runtime_settings()


def test_pool_selects_token_by_explicit_project_id(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _clear_env(monkeypatch)
    reset_runtime_settings()
    _write_config(
        tmp_path,
        {
            "base_url": "https://yapi.example.com",
            "tokens": {"123": "pool-token-123"},
        },
    )

    settings, parts = resolve_connection(project_id=123)
    assert parts is None
    assert settings.token == "pool-token-123"
    reset_runtime_settings()


def test_url_project_id_beats_explicit_project_id(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _clear_env(monkeypatch)
    reset_runtime_settings()
    _write_config(
        tmp_path,
        {
            "base_url": "https://yapi.example.com",
            "tokens": {"123": "tok-123", "456": "tok-456"},
        },
    )

    settings, _ = resolve_connection(
        url="https://yapi.example.com/project/123/interface/api/1", project_id=456
    )
    assert settings.token == "tok-123"
    reset_runtime_settings()


def test_url_without_project_id_falls_back_to_explicit(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _clear_env(monkeypatch)
    reset_runtime_settings()
    _write_config(
        tmp_path,
        {
            "base_url": "https://yapi.example.com",
            "tokens": {"123": "pool-token-123"},
        },
    )

    settings, _ = resolve_connection(
        url="https://yapi.example.com", project_id=123
    )
    assert settings.token == "pool-token-123"
    reset_runtime_settings()
