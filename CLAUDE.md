# Pi MCP Server

A self-hosted MCP server whose tools are definitions of HTTP calls, stored as JSON files and managed over an API.
It extends `TemplateServer` from [python-template-server](https://github.com/javidahmed64592/python-template-server), which provides configuration, middleware, rate limiting and static files.

This is a public, general-purpose tool builder. Never commit anyone's own tools, hostnames or tokens. Tools belong in the directory set by `TOOLS_DIRECTORY`.

## Architecture

- `server.py` - `PiMcpServer(TemplateServer)`: reads the environment variables, adds the MCP endpoint and runs its session manager
- `mcp_token_auth.py` - Bearer token check, wrapped around the MCP endpoint
- `tool_registry.py` - Tool files, the HTTP calls, and registering tools with the MCP server
- `url_allowlist.py` - Decides which URLs tools can call
- `upstream_headers.py` - Headers such as API keys, matched to tools by URL
- `routers/tools_router.py` - `/api/tools` endpoints
- `models.py` - Configuration, tool definitions and responses
- `pi-mcp-server-frontend/` - Dashboard (Vite, React, TypeScript and MUI), built into `static/` and served at `/`. `src/lib/types.ts` mirrors `models.py`

## Rules That Are Easy to Break

- **Token check:** it wraps the endpoint and doesn't look at the request path, because the `/api` root path makes the endpoint answer on `/api/mcp` as well as `/mcp`.
- **Route order:** add the MCP route before `super()._setup_routes()`, which mounts static files at `/`.
- **Outgoing requests:** never follow redirects, because they can lead outside the allowed URLs.
- **Allowlist:** parse URLs with `httpx2.URL`, the parser that makes the request.
- **Parameters in the URL:** check the filled-in URL, not only the tool's. Refuse `.` and `..` before parsing, because `httpx2.URL` removes them, and slashes even though they'd be escaped, because servers decode them before routing.
- **`/api/tools` has no login of its own.** It relies on nginx, so never publish the port beyond `127.0.0.1`.
- **Expired sessions:** nginx answers the dashboard's API calls with a redirect to the login page. `src/lib/api.ts` fetches with `redirect: "manual"` and reloads the page when that happens. `src/lib/unsavedTool.ts` keeps an edit that was being saved, so that it can be restored after logging in.
- **`TOOLS_UPSTREAM_HEADERS` holds secrets.** Never log its value, including through a validation error, or return it from the API.
- **Content Security Policy:** the dashboard can't load fonts, scripts or images from other hosts.

## Commands

```sh
uv sync --all-extras             # Install dependencies
uv run pi-mcp-server             # Start server (http://localhost:8000/api), needs MCP_TOKEN
uv run -m pytest                 # Run tests with coverage
uv run -m ty check .             # Type checking
uv run -m ruff check .           # Linting
uv run -m ruff format .          # Formatting

# Dashboard, from pi-mcp-server-frontend/
npm ci                           # Install dependencies
npm run dev                      # Start with hot reload, using the API on port 8000 (leave NGINX_PROXY_URL empty)
npm run quality                  # Type checking, linting and formatting
npm run test:coverage            # Run tests with coverage

# Docker
export COMPOSE_FILE=docker-compose.yml:docker-compose.dev.yml  # Publish on 127.0.0.1, no authnet needed
docker compose up --build -d     # Build + start
docker compose logs -f pi-mcp-server  # View logs
docker compose down              # Stop and remove container
```

## Conventions

- Docstrings on everything, with `:param type name:` fields where they help
- Errors are raised from a message variable (`msg = ...`), as Ruff requires
- Tests replace endpoints with the `mock_upstream` fixture and use temporary tool directories
- The neon terminal theme in `src/lib/theme.ts` is the same file in `rocket-auth-server` and `rust-base-server`. Change it in all of them.
- The version in `pyproject.toml` must match `uv.lock` and the dashboard's `package.json`
