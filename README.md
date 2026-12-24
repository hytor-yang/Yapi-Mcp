# Yapi-Mcp

从粘贴的 [YApi](https://github.com/YMFE/yapi) 项目地址拉取接口文档（JSON 请求 / JSON 响应），供编码 Agent 自动理解并对接客户端项目的 MCP Server。

[English](README_EN.md)

<!-- mcp-name: io.github.ContextDong/yapi-mcp -->

## 功能

- 解析 YApi 页面 URL → `base_url` / `project_id` / `interface_id`
- 列出 / 搜索接口，导出目录
- 拉取归一化后的请求与响应 JSON（JSON Schema / 示例）
- **长期访问**：优先项目 open token；备选邮箱密码一次配置后自动登录并缓存会话
- **动态凭证**：环境变量、`.env`、`.yapi-mcp.json`、运行时 `yapi_configure` / `yapi_login`

## 快速接入

### Cursor / Claude Desktop MCP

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

从 Git 安装：

```json
{
  "mcpServers": {
    "yapi": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/ContextDong/Yapi-Mcp",
        "yapi-mcp"
      ],
      "env": {
        "YAPI_BASE_URL": "https://yapi.example.com",
        "YAPI_TOKEN": "YOUR_PROJECT_OPEN_TOKEN"
      }
    }
  }
}
```

或：

```bash
pip install contextdong-yapi-mcp
# 或: pip install git+https://github.com/ContextDong/Yapi-Mcp
```

## 一次配置、长期访问

鉴权优先级（高 → 低）：

1. 调用时显式传 `token=` 参数
2. **token 池**：`.yapi-mcp.json` 的 `tokens[project_id]`
3. **项目 open token**（推荐，长期有效）→ `YAPI_TOKEN`
4. 显式 Cookie / 登录 JWT
5. 本地会话缓存 `~/.yapi-mcp/session.json`
6. **邮箱 + 密码**自动登录并续期 → `YAPI_EMAIL` / `YAPI_PASSWORD`

### 推荐：项目 open token

1. 标准 YApi：项目页 → **设置 → token 配置** → 复制  
2. 若设置页没有「token 配置」（部分定制版）：先登录，再调用工具 `yapi_fetch_project_token`，或请求  
   `GET /api/project/token?project_id=<id>`  
3. 写入环境变量后**重启 MCP / Cursor**

### 备选：邮箱密码（自动续期）

```bash
YAPI_BASE_URL=https://yapi.example.com
YAPI_EMAIL=you@example.com
YAPI_PASSWORD=your-password
```

也可调用 `yapi_login`。会话写入 `%USERPROFILE%\.yapi-mcp\session.json`；遇到 `errcode: 40011` 会自动重登一次。

> 登录 JWT / Cookie 约 7 天过期，不适合作为唯一长期凭证。

## 配置凭证（仓库内不存放密钥）

| 变量 | 说明 |
|------|------|
| `YAPI_BASE_URL` | YApi 主机 |
| `YAPI_TOKEN` | **优先**：项目 open token；也可是登录 JWT |
| `YAPI_EMAIL` / `YAPI_PASSWORD` | 备选自动登录 |
| `YAPI_UID` | 可选；登录 JWT 一般会自动解析 |
| `YAPI_COOKIE` | 可选；原始 Cookie 头 |
| `YAPI_SESSION_FILE` | 可选；会话缓存路径 |

```bash
cp .env.example .env
cp .yapi-mcp.example.json .yapi-mcp.json
```

### 多项目 token 池（免切换配置）

`.yapi-mcp.json` 支持 `tokens` 映射，按 `project_id` 自动选择对应项目的 open token：

```json
{
  "base_url": "https://yapi.example.com",
  "tokens": {
    "1234": "PROJECT_1234_OPEN_TOKEN",
    "5678": "PROJECT_5678_OPEN_TOKEN"
  }
}
```

配置后切项目只需换 URL / `project_id` 参数，无需改 env 或重启 MCP。未命中的项目回落到通用 token / 会话。

登录态下可调用工具 `yapi_sync_project_tokens` 一键枚举账号可见的项目并批量刷新池，无需手工逐个收集。

**切勿提交** `.env`、`.yapi-mcp.json`、真实 token / 密码。

## 工具列表

| 工具 | 用途 |
|------|------|
| `yapi_configure` / `yapi_get_config` | 动态配置 / 查看非敏感配置 |
| `yapi_login` | 邮箱密码登录并持久化会话 |
| `yapi_fetch_project_token` | 登录态下拉取项目 open token（UI 无入口时） |
| `yapi_sync_project_tokens` | 登录态下枚举全部项目并批量刷新 token 池（写回配置文件） |
| `yapi_parse_url` | 解析 URL |
| `yapi_get_project` | 项目元信息 |
| `yapi_list_interfaces` | 接口索引 |
| `yapi_get_interface` | 单接口完整 JSON 定义 |
| `yapi_export_catalog` | 导出目录 |

## 安装 Skill（可选）

仓库自带面向 Agent 的只读 Skill（`skills/contextdong-yapi-api/SKILL.md`），指导 Agent 规范使用上述 MCP 工具（查询流程、只读边界、YApi 主机安全核对）。通过 [vercel-labs/skills](https://github.com/vercel-labs/skills) 按仓库地址安装：

```bash
# 上游合并前，临时使用 fork 分支地址安装
npx skills add https://github.com/hytor-yang/Yapi-Mcp/tree/tmp-skill-install
# 或显式指定 Skill 与目标 Agent
npx skills add https://github.com/hytor-yang/Yapi-Mcp/tree/tmp-skill-install --skill contextdong-yapi-api -a <agent>
```

> 该分支仅用于合并回上游前的临时安装；合并后请改用 `npx skills add ContextDong/Yapi-Mcp`。

注意：Skill 安装与 MCP 配置是两步、相互独立——`npx skills add` 只安装指令文件，不会配置 MCP server。请先按「快速接入」配好 MCP，再安装 Skill。

## Agent 用法

```text
根据 https://yapi.example.com/project/123/interface/api/ 对接登录相关接口
```

## 本地开发

```bash
python -m pip install -e ".[dev]"
python -m pytest
python -m yapi_mcp.server
```

## MCP Registry

- 官方名：`io.github.ContextDong/yapi-mcp`
- PyPI：`contextdong-yapi-mcp`
- 短名 `yapi-mcp` 在 PyPI 已被占用

## License

MIT
