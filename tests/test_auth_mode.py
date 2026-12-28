from yapi_mcp.client import detect_auth_mode


def test_session_jwt():
    # Synthetic JWT payload only — not a real credential.
    token = (
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
        "eyJ1aWQiOjQyLCJpYXQiOjEsImV4cCI6Mn0."
        "sig"
    )
    mode, uid = detect_auth_mode(token)
    assert mode == "session"
    assert uid == 42


def test_open_token():
    mode, uid = detect_auth_mode("plain-project-token")
    assert mode == "open"
    assert uid is None


def test_token_beats_cookie(monkeypatch):
    from yapi_mcp.client import YapiClient
    from yapi_mcp.config import YapiSettings

    monkeypatch.setattr("yapi_mcp.client.load_session", lambda base_url: None)
    settings = YapiSettings(
        base_url="https://yapi.example.com",
        token="plain-project-token",
        cookie="_yapi_token=old; _yapi_uid=1",
    )
    client = YapiClient(settings)
    try:
        assert client.auth_mode == "open"
        assert client.token == "plain-project-token"
        assert "Cookie" not in client._http.headers
    finally:
        client.close()


def test_cookie_used_when_no_token(monkeypatch):
    from yapi_mcp.client import YapiClient
    from yapi_mcp.config import YapiSettings

    monkeypatch.setattr("yapi_mcp.client.load_session", lambda base_url: None)
    settings = YapiSettings(
        base_url="https://yapi.example.com",
        cookie="_yapi_token=old; _yapi_uid=1",
    )
    client = YapiClient(settings)
    try:
        assert client.auth_mode == "session"
        assert client._http.headers.get("Cookie") == "_yapi_token=old; _yapi_uid=1"
    finally:
        client.close()
