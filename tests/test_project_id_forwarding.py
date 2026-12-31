import json

from yapi_mcp.server import (
    yapi_export_catalog,
    yapi_get_project,
    yapi_list_interfaces,
)


class _Open:
    def __init__(self, client):
        self.client = client

    def __enter__(self):
        return self.client, None

    def __exit__(self, *args):
        return False


class _FakeClient:
    base_url = "https://yapi.example.com"

    def get_project(self, pid):
        return {"_id": pid, "name": "p"}

    def list_menu(self, pid):
        return [
            {
                "_id": 1,
                "name": "cat",
                "list": [
                    {"_id": 11, "title": "msg", "path": "/message", "method": "get"}
                ],
            }
        ]


def _capture(monkeypatch):
    captured = {}

    def fake_open(**kwargs):
        captured.update(kwargs)
        return _Open(_FakeClient())

    monkeypatch.setattr("yapi_mcp.server.open_client", fake_open)
    return captured


def test_get_project_forwards_project_id(monkeypatch):
    captured = _capture(monkeypatch)
    out = json.loads(
        yapi_get_project(project_id=542, base_url="https://yapi.example.com")
    )
    assert captured["project_id"] == 542
    assert out["project"]["_id"] == 542


def test_list_interfaces_forwards_project_id(monkeypatch):
    captured = _capture(monkeypatch)
    out = json.loads(
        yapi_list_interfaces(
            project_id=542,
            base_url="https://yapi.example.com",
            keyword="message",
        )
    )
    assert captured["project_id"] == 542
    assert out["matched"] == 1


def test_export_catalog_forwards_project_id(monkeypatch):
    captured = _capture(monkeypatch)
    out = json.loads(
        yapi_export_catalog(project_id=542, base_url="https://yapi.example.com")
    )
    assert captured["project_id"] == 542
    assert out["project"]["id"] == 542
