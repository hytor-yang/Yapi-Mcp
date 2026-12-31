"""YApi MCP server entrypoint for Cursor / other MCP hosts."""

from __future__ import annotations

import json
from typing import Any

from mcp.server import MCPServer

from .client import YapiError, login_with_password, open_client
from .config import (
    clear_runtime_secrets,
    config_file_path,
    get_runtime_settings,
    load_settings,
    merge_token_pool,
    update_runtime_settings,
)
from .normalize import (
    build_project_catalog,
    flatten_menu,
    normalize_interface,
    search_index,
)
from .session import clear_session, load_session, session_path
from .url_parser import parse_yapi_url

mcp = MCPServer(
    "yapi",
    instructions=(
        "Fetch YApi project API docs (JSON request/response) from a project URL "
        "so the agent can implement client integrations. Prefer durable project "
        "open token (YAPI_TOKEN). Fallback: YAPI_EMAIL/YAPI_PASSWORD with auto "
        "session refresh. Configure via env, .yapi-mcp.json, yapi_configure, or "
        "yapi_login. Flow: configure → parse URL → list/search → get detail → "
        "generate client code."
    ),
)


def _dumps(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


@mcp.tool()
def yapi_configure(
    base_url: str | None = None,
    token: str | None = None,
    uid: int | None = None,
    cookie: str | None = None,
    email: str | None = None,
    password: str | None = None,
    timeout: float | None = None,
    clear_secrets: bool = False,
) -> str:
    """Set runtime connection settings for this MCP session (overrides env/file).

    Prefer durable project open token in env / `.yapi-mcp.json`. Use email+password
    for auto session refresh. Never echoes secrets.
    """
    if clear_secrets:
        clear_runtime_secrets()
    kwargs: dict[str, Any] = {}
    if base_url is not None:
        kwargs["base_url"] = base_url
    if token is not None:
        kwargs["token"] = token
    if uid is not None:
        kwargs["uid"] = uid
    if cookie is not None:
        kwargs["cookie"] = cookie
    if email is not None:
        kwargs["email"] = email
    if password is not None:
        kwargs["password"] = password
    if timeout is not None:
        kwargs["timeout"] = timeout
    if kwargs:
        update_runtime_settings(**kwargs)
    effective = load_settings()
    return _dumps(
        {
            "runtime": get_runtime_settings().public_dict(),
            "effective": effective.public_dict(),
            "hint": (
                "Prefer project open token for long-lived access. "
                "Runtime secrets stay in-memory for this MCP process only."
            ),
        }
    )


@mcp.tool()
def yapi_get_config() -> str:
    """Show non-secret connection settings currently in effect."""
    effective = load_settings()
    session = load_session(effective.base_url)
    return _dumps(
        {
            "runtime": get_runtime_settings().public_dict(),
            "effective": effective.public_dict(),
            "session_file": str(session_path()),
            "session": session.public_dict() if session else None,
            "sources": [
                "tool args",
                "yapi_configure runtime",
                "env / .env (YAPI_BASE_URL, YAPI_TOKEN, YAPI_EMAIL, YAPI_PASSWORD, ...)",
                "persisted session (~/.yapi-mcp/session.json)",
                "config file (.yapi-mcp.json or YAPI_MCP_CONFIG)",
            ],
            "auth_priority": [
                "1. explicit token= tool arg",
                "2. token pool: .yapi-mcp.json tokens[project_id]",
                "3. project open token (YAPI_TOKEN non-JWT)",
                "4. explicit Cookie / login JWT",
                "5. persisted session file",
                "6. YAPI_EMAIL + YAPI_PASSWORD auto-login",
            ],
        }
    )


@mcp.tool()
def yapi_login(
    email: str | None = None,
    password: str | None = None,
    base_url: str | None = None,
    clear_existing_session: bool = True,
) -> str:
    """Login with email/password, persist session cookies for later auto-use.

    Set credentials once via env or this tool; later requests reuse
    ~/.yapi-mcp/session.json and auto-refresh on 40011 when password is available.
    """
    try:
        settings = load_settings(base_url=base_url, email=email, password=password)
        if not settings.base_url:
            raise YapiError("缺少 YAPI_BASE_URL / base_url")
        if not settings.email or not settings.password:
            raise YapiError("缺少邮箱或密码：传入参数或配置 YAPI_EMAIL / YAPI_PASSWORD")
        if clear_existing_session:
            clear_session()
        if email or password or base_url:
            update_runtime_settings(
                **{
                    k: v
                    for k, v in {
                        "base_url": base_url,
                        "email": email,
                        "password": password,
                    }.items()
                    if v is not None
                }
            )
        session = login_with_password(
            base_url=settings.base_url,
            email=settings.email,
            password=settings.password,
            timeout=settings.timeout,
        )
        return _dumps(
            {
                "ok": True,
                "session": session.public_dict(),
                "session_file": str(session_path()),
                "hint": "Session persisted. Prefer switching to project open token when possible.",
            }
        )
    except YapiError as exc:
        return _dumps({"error": str(exc), "errcode": exc.errcode})


@mcp.tool()
def yapi_fetch_project_token(
    project_id: int | None = None,
    url: str | None = None,
    base_url: str | None = None,
) -> str:
    """Fetch durable project open token (needs login session or email/password).

    Use this when the YApi UI has no visible「token 配置」tab. Returns token length
    only in the tool output by default messaging — full token is included so the
    agent can ask the user to save it as YAPI_TOKEN.
    """
    try:
        with open_client(url=url, base_url=base_url) as (client, parts):
            pid = project_id or (parts.project_id if parts else None)
            if pid is None:
                raise YapiError("缺少 project_id")
            if client.auth_mode == "open":
                raise YapiError(
                    "当前已是项目 open token 模式，无需再拉取。"
                    "若要换取 token，请改用登录会话（清空 YAPI_TOKEN 或使用 email/password）。"
                )
            token = client.get_project_token(int(pid))
            return _dumps(
                {
                    "project_id": pid,
                    "token": token,
                    "token_len": len(token),
                    "hint": (
                        "Save as durable YAPI_TOKEN (project open token). "
                        "Then restart MCP; email/password becomes optional."
                    ),
                }
            )
    except YapiError as exc:
        return _dumps({"error": str(exc), "errcode": exc.errcode})


@mcp.tool()
def yapi_sync_project_tokens(
    group_id: int | None = None,
    project_ids: list[int] | None = None,
    dry_run: bool = False,
    base_url: str | None = None,
) -> str:
    """Enumerate accessible projects and refresh the per-project token pool.

    Needs a login session (cookie or email/password) — refuses in open-token
    mode. Enumerates all groups/projects (or filter by group_id / project_ids),
    fetches each durable project open token, and merges into tokens[project_id]
    in the config file (YAPI_MCP_CONFIG or cwd). Add/update only, never deletes.
    Token values are never echoed — counts and lengths only. dry_run=true skips
    the write and reports what would change.
    """
    try:
        with open_client(base_url=base_url) as (client, _):
            if client.auth_mode == "open":
                raise YapiError(
                    "当前为项目 open token 模式，无法拉取其它项目 token；"
                    "请改用登录会话（配置 cookie 或邮箱密码）。"
                )
            if project_ids:
                projects: list[dict[str, Any]] = [{"_id": pid} for pid in project_ids]
            elif group_id is not None:
                projects = client.list_projects(group_id)
            else:
                projects = []
                for group in client.list_groups():
                    gid = group.get("_id") if isinstance(group, dict) else None
                    if gid is None:
                        continue
                    projects.extend(client.list_projects(int(gid)))
            pids: list[int] = []
            names: dict[int, str] = {}
            for row in projects:
                pid = row.get("_id") if isinstance(row, dict) else None
                if pid is None:
                    continue
                key = int(pid)
                if key not in names:
                    pids.append(key)
                    names[key] = str(row.get("name") or "")
            fetched: dict[str, str] = {}
            failed: list[dict[str, Any]] = []
            for pid in pids:
                try:
                    fetched[str(pid)] = client.get_project_token(pid)
                except YapiError as exc:
                    failed.append(
                        {"project_id": pid, "name": names.get(pid, ""), "error": str(exc)}
                    )
            if dry_run:
                return _dumps(
                    {
                        "base_url": client.base_url,
                        "dry_run": True,
                        "enumerated": len(pids),
                        "would_update": len(fetched),
                        "would_add": sum(1 for k in fetched if k not in _existing_pool()),
                        "failed": failed,
                    }
                )
            path = config_file_path()
            if path is None:
                raise YapiError(
                    "无法定位可写配置文件：请设置 YAPI_MCP_CONFIG 指向 .yapi-mcp.json，"
                    "或在含 .yapi-mcp.json 的目录启动 MCP"
                )
            summary = merge_token_pool(path, fetched)
            return _dumps(
                {
                    "base_url": client.base_url,
                    "enumerated": len(pids),
                    "updated": summary["updated"],
                    "added": summary["added"],
                    "failed": failed,
                    "pool_size": summary["pool_size"],
                    "config_file": str(path),
                    "hint": (
                        "Token pool saved (values not echoed). Config is re-read per "
                        "request — no MCP restart needed. New projects next time: rerun."
                    ),
                }
            )
    except YapiError as exc:
        return _dumps({"error": str(exc), "errcode": exc.errcode})


def _existing_pool() -> dict[str, str]:
    try:
        return load_settings().tokens
    except Exception:
        return {}


@mcp.tool()
def yapi_parse_url(url: str) -> str:
    """Parse a YApi page URL into base_url, project_id, and optional interface_id.

    Example: https://yapi.example.com/project/123/interface/api/
    """
    parts = parse_yapi_url(url)
    return _dumps(
        {
            "base_url": parts.base_url,
            "project_id": parts.project_id,
            "interface_id": parts.interface_id,
            "raw_path": parts.raw_path,
        }
    )


@mcp.tool()
def yapi_get_project(
    url: str | None = None,
    project_id: int | None = None,
    base_url: str | None = None,
    token: str | None = None,
) -> str:
    """Get YApi project metadata (name, basepath, desc)."""
    try:
        with open_client(url=url, base_url=base_url, token=token, project_id=project_id) as (client, parts):
            pid = project_id or (parts.project_id if parts else None)
            data = client.get_project(pid)
            return _dumps({"base_url": client.base_url, "project": data})
    except YapiError as exc:
        return _dumps({"error": str(exc), "errcode": exc.errcode})


@mcp.tool()
def yapi_list_interfaces(
    url: str | None = None,
    project_id: int | None = None,
    base_url: str | None = None,
    token: str | None = None,
    keyword: str | None = None,
    path: str | None = None,
    method: str | None = None,
) -> str:
    """List interfaces under a YApi project (from list_menu), with optional filters.

    Pass a browser URL like https://yapi.example.com/project/123/interface/api/
    or set project_id + base_url. Credentials via env / config / token arg.
    """
    try:
        with open_client(url=url, base_url=base_url, token=token, project_id=project_id) as (client, parts):
            pid = project_id or (parts.project_id if parts else None)
            if pid is None:
                raise YapiError("缺少 project_id：请在 url 中包含 /project/{id} 或显式传入")
            menu = client.list_menu(pid)
            rows = flatten_menu(menu)
            matched = search_index(rows, keyword=keyword, path=path, method=method)
            return _dumps(
                {
                    "base_url": client.base_url,
                    "project_id": pid,
                    "total": len(rows),
                    "matched": len(matched),
                    "interfaces": matched,
                }
            )
    except YapiError as exc:
        return _dumps({"error": str(exc), "errcode": exc.errcode})


@mcp.tool()
def yapi_get_interface(
    interface_id: int | None = None,
    project_id: int | None = None,
    url: str | None = None,
    base_url: str | None = None,
    token: str | None = None,
) -> str:
    """Get one interface's full JSON request/response definition for client codegen.

    Pass interface_id together with project_id (needed for token-pool credential
    lookup), or a detail URL:
    https://yapi.example.com/project/123/interface/api/456
    """
    try:
        with open_client(
            url=url, base_url=base_url, token=token, project_id=project_id
        ) as (client, parts):
            iid = interface_id or (parts.interface_id if parts else None)
            if iid is None:
                raise YapiError("缺少 interface_id")
            raw = client.get_interface(iid)
            return _dumps(
                {
                    "base_url": client.base_url,
                    "interface": normalize_interface(raw),
                }
            )
    except YapiError as exc:
        msg = str(exc)
        if "缺少凭证" in msg and url is None and project_id is None:
            msg += "；token 池模式下请同时传 project_id（或含 /project/{id} 的 url）以定位凭证"
        return _dumps({"error": msg, "errcode": exc.errcode})


@mcp.tool()
def yapi_export_catalog(
    url: str | None = None,
    project_id: int | None = None,
    base_url: str | None = None,
    token: str | None = None,
    include_details: bool = False,
    limit: int = 50,
) -> str:
    """Export a project API catalog for agent understanding / client scaffolding.

    By default returns an index (method/path/title). Set include_details=true to
    also pull normalized request/response bodies (capped by limit).
    """
    try:
        with open_client(url=url, base_url=base_url, token=token, project_id=project_id) as (client, parts):
            pid = project_id or (parts.project_id if parts else None)
            if pid is None:
                raise YapiError("缺少 project_id")
            project = client.get_project(pid)
            rows = flatten_menu(client.list_menu(pid))
            catalog = build_project_catalog(
                project=project, menu_rows=rows, base_url=client.base_url
            )
            if include_details:
                details = []
                for row in rows[: max(0, limit)]:
                    iid = row.get("id")
                    if iid is None:
                        continue
                    raw = client.get_interface(int(iid))
                    details.append(normalize_interface(raw))
                catalog["details"] = details
                catalog["details_count"] = len(details)
            return _dumps(catalog)
    except YapiError as exc:
        return _dumps({"error": str(exc), "errcode": exc.errcode})


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
