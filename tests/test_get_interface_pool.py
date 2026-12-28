import json

from yapi_mcp.client import YapiError
from yapi_mcp.server import yapi_get_interface


class _Open:
    def __init__(self, client):
        self.client = client

    def __enter__(self):
        return self.client, None

    def __exit__(self, *args):
        return False


class _FakeClient:
    base_url = "https://yapi.example.com"

    def get_interface(self, iid):
        return {"_id": iid, "title": "t", "path": "/p", "method": "get"}


def test_get_interface_forwards_project_id(monkeypatch):
    captured = {}

    def fake_open(**kwargs):
        captured.update(kwargs)
        return _Open(_FakeClient())

    monkeypatch.setattr("yapi_mcp.server.open_client", fake_open)
    out = json.loads(yapi_get_interface(interface_id=63842, project_id=542))
    assert captured["project_id"] == 542
    assert out["interface"]["id"] == 63842


def test_get_interface_missing_credentials_hint(monkeypatch):
    def fake_open(**kwargs):
        raise YapiError("缺少凭证：优先配置项目 open token（YAPI_TOKEN）")

    monkeypatch.setattr("yapi_mcp.server.open_client", fake_open)
    out = json.loads(yapi_get_interface(interface_id=63842))
    assert "缺少凭证" in out["error"]
    assert "project_id" in out["error"]
