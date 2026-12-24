# Yapi-Mcp

MCP server that fetches [YApi](https://github.com/YMFE/yapi) project API docs (JSON request / JSON response) so coding agents can integrate client projects from a pasted YApi URL.

[中文文档](README.md)

<!-- mcp-name: io.github.ContextDong/yapi-mcp -->

## Features

- Parse YApi page URLs → `base_url` / `project_id` / `interface_id`
- List / search interfaces, export catalogs
- Fetch normalized request & response JSON (JSON Schema / examples)
- **Durable auth**: prefer project open token; optional email/password with auto session refresh
- Dynamic credentials via env, `.env`, `.yapi-mcp.json`, `yapi_configure`, `yapi_login`

## Quick install

```json
{
  "mcpServers": {
    "yapi": {
      "command": "uvx",
      "args": ["--from", "contextdong-yapi-mcp", "yapi-mcp"],
      "env": {
        "YAPI_BASE_URL": "https://yapi.example.com",
        "YAPI_TOKEN": "YOUR_PROJECT_OPEN_TOKEN"
      }
    }
  }
}
```

```bash
pip install contextdong-yapi-mcp
```

## Durable access (set once)

Priority (high → low):

1. Explicit `token=` tool arg
2. **Token pool**: `tokens[project_id]` in `.yapi-mcp.json`
3. **Project open token** (recommended) → `YAPI_TOKEN`
4. Explicit Cookie / login JWT
5. Persisted session at `~/.yapi-mcp/session.json`
6. **Email + password** auto-login → `YAPI_EMAIL` / `YAPI_PASSWORD`

### Multi-project token pool

`.yapi-mcp.json` accepts a `tokens` map keyed by `project_id`; each call picks the matching open token automatically:

```json
{
  "base_url": "https://yapi.example.com",
  "tokens": {
    "1234": "PROJECT_1234_OPEN_TOKEN",
    "5678": "PROJECT_5678_OPEN_TOKEN"
  }
}
```

Switching projects is just a different URL / `project_id` — no env edits, no MCP restart. Unlisted projects fall back to the generic token / session. With a login session, call `yapi_sync_project_tokens` to enumerate all accessible projects and refresh the pool in one shot.

### Project open token

- Standard UI: Project → **Settings → token config**
- If the tab is missing (customized YApi): call `yapi_fetch_project_token` while logged in, or `GET /api/project/token?project_id=<id>`

### Email / password fallback

```bash
YAPI_EMAIL=you@example.com
YAPI_PASSWORD=your-password
```

Sessions are cached and refreshed automatically on `errcode: 40011`.

Login JWTs expire in ~7 days — do not rely on them alone.

## Tools

| Tool | Purpose |
|------|---------|
| `yapi_configure` / `yapi_get_config` | Runtime / inspect non-secret config |
| `yapi_login` | Login and persist session |
| `yapi_fetch_project_token` | Fetch durable open token via session |
| `yapi_sync_project_tokens` | Enumerate projects via session and batch-refresh the token pool |
| `yapi_parse_url` | Parse host + ids |
| `yapi_get_project` | Project metadata |
| `yapi_list_interfaces` | Searchable index |
| `yapi_get_interface` | Full JSON req/res |
| `yapi_export_catalog` | Catalog export |

## Install the Skill (optional)

This repo ships a read-only agent Skill (`skills/contextdong-yapi-api/SKILL.md`) that guides agents on using the MCP tools properly (query workflow, read-only boundaries, YApi host safety checks). Install it from the repo URL via [vercel-labs/skills](https://github.com/vercel-labs/skills):

```bash
# Temporary fork branch install until the upstream PR is merged
npx skills add https://github.com/hytor-yang/Yapi-Mcp/tree/tmp-skill-install
# or pick the skill and target agent explicitly
npx skills add https://github.com/hytor-yang/Yapi-Mcp/tree/tmp-skill-install --skill contextdong-yapi-api -a <agent>
```

> This branch is only for temporary installation before the upstream merge; afterwards use `npx skills add ContextDong/Yapi-Mcp`.

Note: installing the Skill and configuring the MCP server are two independent steps — `npx skills add` only installs instruction files and does not configure the MCP server. Set up the MCP as shown in "Quick install" first.

## License

MIT
