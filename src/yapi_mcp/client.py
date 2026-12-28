"""Thin YApi HTTP client (project open-token, session cookie, or email login)."""

from __future__ import annotations

import base64
import json
from typing import Any

import httpx

from .config import YapiSettings, load_settings
from .session import SessionData, clear_session, load_session, save_session
from .url_parser import YapiUrlParts, parse_yapi_url


class YapiError(RuntimeError):
    def __init__(self, message: str, *, errcode: int | None = None, payload: Any = None):
        super().__init__(message)
        self.errcode = errcode
        self.payload = payload


def _b64url_json(segment: str) -> dict[str, Any] | None:
    try:
        padded = segment + "=" * (-len(segment) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def detect_auth_mode(token: str) -> tuple[str, int | None]:
    """Return ('session'|'open', uid_or_none).

    Login JWTs contain uid/iat/exp and must be sent as cookies
    `_yapi_token` + `_yapi_uid`. Project open tokens are passed as ?token=.
    """
    parts = token.split(".")
    if len(parts) == 3:
        payload = _b64url_json(parts[1]) or {}
        uid = payload.get("uid")
        if uid is not None:
            try:
                return "session", int(uid)
            except (TypeError, ValueError):
                return "session", None
    return "open", None


def login_with_password(
    *,
    base_url: str,
    email: str,
    password: str,
    timeout: float = 30.0,
) -> SessionData:
    """POST /api/user/login and persist `_yapi_token` + `_yapi_uid`."""
    url = base_url.rstrip("/")
    with httpx.Client(base_url=url, timeout=timeout, headers={"Accept": "application/json"}) as http:
        response = http.post(
            "/api/user/login",
            json={"email": email, "password": password},
        )
        response.raise_for_status()
        body = response.json()
        if isinstance(body, dict) and body.get("errcode") not in (None, 0):
            raise YapiError(
                str(body.get("errmsg") or f"YApi login error {body.get('errcode')}"),
                errcode=body.get("errcode"),
                payload=body,
            )

        token = response.cookies.get("_yapi_token")
        uid_raw = response.cookies.get("_yapi_uid")
        data = body.get("data") if isinstance(body, dict) else None
        if not token and isinstance(data, dict):
            # Some deployments return token fields in body instead of Set-Cookie.
            token = data.get("token") or data.get("_yapi_token")
        if uid_raw is None and isinstance(data, dict):
            uid_raw = data.get("uid") or data.get("_id")
        if not token or uid_raw is None:
            raise YapiError(
                "登录成功但未拿到 _yapi_token/_yapi_uid，请检查 YApi 登录响应"
            )
        return save_session(base_url=url, yapi_token=str(token), yapi_uid=int(uid_raw))


class YapiClient:
    def __init__(self, settings: YapiSettings, *, allow_login: bool = True) -> None:
        if not settings.base_url:
            raise YapiError(
                "缺少 YApi 地址：请传入 url / base_url，或配置 YAPI_BASE_URL / yapi_configure"
            )

        self.settings = settings
        self.base_url = settings.base_url.rstrip("/")
        self.timeout = settings.timeout
        self.allow_login = allow_login
        self.token = settings.token or ""
        self.auth_mode = "open"
        self.uid: int | None = settings.uid
        self._http = httpx.Client(
            base_url=self.base_url,
            timeout=self.timeout,
            headers={"Accept": "application/json"},
        )
        self._configure_auth(initial=True)

    def _configure_auth(self, *, initial: bool = False, force_login: bool = False) -> None:
        """Apply auth by priority: open token > cookie > session file > email/password."""
        settings = self.settings

        # 1) Project open token or login JWT (explicit token arg / token pool / YAPI_TOKEN)
        if self.token and not force_login:
            mode, detected_uid = detect_auth_mode(self.token)
            self.auth_mode = mode
            self.uid = settings.uid if settings.uid is not None else detected_uid
            self._http.cookies.clear()
            self._http.headers.pop("Cookie", None)
            if mode == "session":
                self._http.cookies.set("_yapi_token", self.token)
                if self.uid is not None:
                    self._http.cookies.set("_yapi_uid", str(self.uid))
            return

        # 2) Explicit raw Cookie header
        if settings.cookie and not force_login:
            self.auth_mode = "session"
            self._http.cookies.clear()
            self._http.headers["Cookie"] = settings.cookie
            self.token = ""
            return

        # 3) Persisted session
        if not force_login:
            session = load_session(self.base_url)
            if session:
                self._apply_session(session)
                return

        # 4) Email / password login
        if self.allow_login and settings.email and settings.password:
            session = login_with_password(
                base_url=self.base_url,
                email=settings.email,
                password=settings.password,
                timeout=self.timeout,
            )
            self._apply_session(session)
            return

        if initial:
            raise YapiError(
                "缺少凭证：优先配置项目 open token（YAPI_TOKEN）；"
                "或配置 YAPI_EMAIL/YAPI_PASSWORD 以自动登录；"
                "也可传入登录 JWT / Cookie"
            )

    def _apply_session(self, session: SessionData) -> None:
        self.auth_mode = "session"
        self.token = ""
        self.uid = session.yapi_uid
        self._http.cookies.clear()
        self._http.headers.pop("Cookie", None)
        self._http.cookies.set("_yapi_token", session.yapi_token)
        self._http.cookies.set("_yapi_uid", str(session.yapi_uid))

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> YapiClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        _retried: bool = False,
    ) -> Any:
        query: dict[str, Any] = {}
        if self.auth_mode == "open" and self.token:
            query["token"] = self.token
        if params:
            query.update({k: v for k, v in params.items() if v is not None})

        response = self._http.request(
            method,
            path,
            params=query or None,
            json=json_body,
        )
        response.raise_for_status()
        body = response.json()
        if isinstance(body, dict) and body.get("errcode") not in (None, 0):
            errcode = body.get("errcode")
            # Login session expired / not logged in → refresh once.
            if (
                errcode == 40011
                and not _retried
                and self.allow_login
                and self.auth_mode == "session"
                and self.settings.email
                and self.settings.password
            ):
                clear_session()
                self._configure_auth(force_login=True)
                return self._request(
                    method,
                    path,
                    params=params,
                    json_body=json_body,
                    _retried=True,
                )
            raise YapiError(
                str(body.get("errmsg") or f"YApi error {errcode}"),
                errcode=errcode,
                payload=body,
            )
        return body.get("data") if isinstance(body, dict) and "data" in body else body

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return self._request("GET", path, params=params)

    def get_project(self, project_id: int | None = None) -> Any:
        params: dict[str, Any] = {}
        if project_id is not None:
            params["id"] = project_id
        return self._get("/api/project/get", params)

    def list_menu(self, project_id: int) -> Any:
        return self._get("/api/interface/list_menu", {"project_id": project_id})

    def list_interfaces(
        self,
        project_id: int,
        *,
        page: int = 1,
        limit: int = 1000,
    ) -> Any:
        return self._get(
            "/api/interface/list",
            {"project_id": project_id, "page": page, "limit": limit},
        )

    def list_cat(self, catid: int, *, page: int = 1, limit: int = 1000) -> Any:
        return self._get(
            "/api/interface/list_cat",
            {"catid": catid, "page": page, "limit": limit},
        )

    def get_interface(self, interface_id: int) -> Any:
        return self._get("/api/interface/get", {"id": interface_id})

    def get_cat_menu(self, project_id: int) -> Any:
        return self._get("/api/interface/getCatMenu", {"project_id": project_id})

    def get_project_token(self, project_id: int) -> str:
        """Fetch durable project open token (requires login session)."""
        data = self._get("/api/project/token", {"project_id": project_id})
        if isinstance(data, str) and data:
            return data
        if isinstance(data, dict):
            token = data.get("token") or data.get("data")
            if isinstance(token, str) and token:
                return token
        raise YapiError("未能解析项目 open token")

    def list_groups(self) -> list[dict[str, Any]]:
        """List groups visible to the current login (requires login session)."""
        data = self._get("/api/group/list")
        return data if isinstance(data, list) else []

    def list_projects(self, group_id: int, *, limit: int = 500) -> list[dict[str, Any]]:
        """List projects under a group (requires login session)."""
        data = self._get(
            "/api/project/list",
            {"group_id": group_id, "page": 1, "limit": limit},
        )
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return data.get("list") or []
        return []


def resolve_connection(
    *,
    url: str | None = None,
    base_url: str | None = None,
    token: str | None = None,
    uid: int | None = None,
    email: str | None = None,
    password: str | None = None,
    project_id: int | None = None,
) -> tuple[YapiSettings, YapiUrlParts | None]:
    parts: YapiUrlParts | None = None
    url_base: str | None = None
    if url:
        parts = parse_yapi_url(url)
        url_base = parts.base_url

    settings = load_settings(
        base_url=url_base or base_url,
        token=token,
        uid=uid,
        email=email,
        password=password,
    )
    if not settings.base_url and url_base:
        settings.base_url = url_base
    # Per-project token pool beats the generic token; an explicit token= call arg wins over both.
    # URL-derived project id takes precedence; explicit project_id covers id-only tool calls.
    pool_pid = (
        parts.project_id
        if parts is not None and parts.project_id is not None
        else project_id
    )
    if token is None and pool_pid is not None and settings.tokens:
        pooled = settings.tokens.get(str(pool_pid))
        if pooled:
            settings.token = pooled
    return settings, parts


class ClientSession:
    """Context manager yielding (client, parsed_url_parts)."""

    def __init__(
        self,
        *,
        url: str | None = None,
        base_url: str | None = None,
        token: str | None = None,
        uid: int | None = None,
        email: str | None = None,
        password: str | None = None,
        project_id: int | None = None,
    ) -> None:
        settings, parts = resolve_connection(
            url=url,
            base_url=base_url,
            token=token,
            uid=uid,
            email=email,
            password=password,
            project_id=project_id,
        )
        self.client = YapiClient(settings)
        self.parts = parts

    def __enter__(self) -> tuple[YapiClient, YapiUrlParts | None]:
        return self.client, self.parts

    def __exit__(self, *args: object) -> None:
        self.client.close()


def open_client(
    *,
    url: str | None = None,
    base_url: str | None = None,
    token: str | None = None,
    uid: int | None = None,
    email: str | None = None,
    password: str | None = None,
    project_id: int | None = None,
) -> ClientSession:
    return ClientSession(
        url=url,
        base_url=base_url,
        token=token,
        uid=uid,
        email=email,
        password=password,
        project_id=project_id,
    )
