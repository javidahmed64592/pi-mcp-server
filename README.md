[![Python](https://img.shields.io/badge/Python-3.13-3776AB.svg?style=flat&logo=python&logoColor=ffd343)](https://docs.python.org/3.13/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Latest-009688?style=flat&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![CI](https://img.shields.io/github/actions/workflow/status/javidahmed64592/pi-mcp-server/ci.yml?branch=main&style=flat-square&label=CI&logo=github)](https://github.com/javidahmed64592/pi-mcp-server/actions/workflows/ci.yml)
[![Build](https://img.shields.io/github/actions/workflow/status/javidahmed64592/pi-mcp-server/build.yml?branch=main&style=flat-square&label=Build&logo=github)](https://github.com/javidahmed64592/pi-mcp-server/actions/workflows/build.yml)
[![Docs](https://img.shields.io/github/actions/workflow/status/javidahmed64592/pi-mcp-server/docs.yml?branch=main&style=flat-square&label=Docs&logo=github)](https://github.com/javidahmed64592/pi-mcp-server/actions/workflows/docs.yml)
[![Docker](https://img.shields.io/github/actions/workflow/status/javidahmed64592/pi-mcp-server/docker.yml?branch=main&style=flat-square&label=Docker&logo=github)](https://github.com/javidahmed64592/pi-mcp-server/actions/workflows/docker.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

<!-- omit from toc -->
# Pi MCP Server

A self-hosted [MCP](https://modelcontextprotocol.io/) server for building tools from HTTP endpoints.
Describe an endpoint on your network as a tool in the dashboard, and MCP clients such as Claude Code can use it, with no code to write and no restart.

<!-- omit from toc -->
## Table of Contents
- [Prerequisites](#prerequisites)
- [Quick Start](#quick-start)
  - [Installation](#installation)
  - [Configuration](#configuration)
  - [Managing the Container](#managing-the-container)
- [Running Behind rocket-auth-server](#running-behind-rocket-auth-server)
- [Tools](#tools)
  - [Creating a Tool](#creating-a-tool)
  - [Parameters in the URL](#parameters-in-the-url)
  - [Objects in the Body](#objects-in-the-body)
  - [API Keys](#api-keys)
  - [Keeping Tools in a Private Repository](#keeping-tools-in-a-private-repository)
  - [API](#api)
- [Connecting Claude Code](#connecting-claude-code)
- [License](#license)

## Prerequisites

- Docker and Docker Compose installed
- [rocket-auth-server](https://github.com/javidahmed64592/rocket-auth-server), or another nginx setup that puts a login in front of everything except `/mcp`

## Quick Start

### Installation

Download the latest release from [GitHub Releases](https://github.com/javidahmed64592/pi-mcp-server/releases).

### Configuration

Rename `.env.example` to `.env` and edit it to configure the server.

| Variable | Description |
| --- | --- |
| `HOST` | Server host address (default: 0.0.0.0) |
| `PORT` | Server port (default: 8000) |
| `NGINX_PROXY_URL` | Public URL of the server, such as `https://mcp.example.com`. MCP requests for any other hostname are refused, apart from local ones. |
| `MCP_TOKEN` | Token that MCP clients send. Required. Generate one with `openssl rand -hex 32`. |
| `TOOLS_DIRECTORY` | Directory containing the tool files (default: `./tools`) |
| `TOOLS_ALLOWED_BASE_URLS` | Comma-separated URLs that tools can call, such as `http://my-app:8000/api/`. Tools can't call anything else. |
| `TOOLS_UPSTREAM_HEADERS` | Optional headers to send to tools' endpoints. See [API Keys](#api-keys). |

How long to wait for a tool's endpoint is set by `tools.timeout_seconds` in `configuration/config.json`. This file is part of the image, so rebuild it after a change.

### Managing the Container

```sh
# Start the container
docker compose up -d

# Stop the container
docker compose down

# Update to the latest version
docker compose pull && docker compose up -d

# View the logs
docker compose logs -f pi-mcp-server
```

**Note:** You may need to add your user to the Docker group and log out/in for permission changes to take effect:
```sh
sudo usermod -aG docker ${USER}
```

## Running Behind rocket-auth-server

[rocket-auth-server](https://github.com/javidahmed64592/rocket-auth-server) puts one login in front of every site on the home network. The container publishes no ports, and joins the `authnet` Docker network, which rocket-auth-server creates, so start that one first.

Then follow its [guide to adding a protected site](https://github.com/javidahmed64592/rocket-auth-server#adding-a-new-protected-site), with:

| Subdomain | Container | Port |
| --- | --- | --- |
| `mcp` | `pi-mcp-server` | `PORT` in `.env`, `8000` by default |

The guide's example puts the login in front of the whole site, but MCP clients can't follow a browser login, so `/mcp` has to be left out of it:

| Path | Protected by |
| --- | --- |
| `/mcp` | The bearer token, checked by this server |
| Everything else | **The nginx login only.** Anyone who can reach `/api/tools` directly can change the tools. |

So use this as `nginx/templates/mcp-site.conf.template` instead of the example:

```nginx
server {
    listen 80;
    server_name mcp${AUTH_COOKIE_DOMAIN};
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl;
    server_name mcp${AUTH_COOKIE_DOMAIN};
    include /etc/nginx/snippets/ssl.conf;
    include /etc/nginx/snippets/auth.conf;

    set $upstream_mcp pi-mcp-server:8000;

    location = /mcp {
        proxy_pass http://$upstream_mcp;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 310s;
    }

    location / {
        auth_request /internal/auth-verify;
        error_page 401 = /internal/login-redirect;
        add_header Cache-Control "no-store" always;

        proxy_pass http://$upstream_mcp;
        proxy_set_header Host $host;
        proxy_set_header Cookie $http_cookie;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 310s;
    }
}
```

Add a DNS record for the new hostname, and recreate nginx as the guide says.

To run the server without the proxy for local development, use the override file from this repository, which publishes the port on `127.0.0.1` only:

```sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build -d
```

## Tools

### Creating a Tool

Open the server's URL in a browser to use the dashboard. From there you can create, edit, test, disable and delete tools, and see any tool files that were skipped.

Each tool is a JSON file in the tools directory, named after the tool, so you can also write the files yourself:

```json
{
  "name": "get_temperature_history",
  "description": "Get temperature readings in Celsius for a recent period. Use for questions about trends.",
  "method": "GET",
  "url": "http://my-app:8000/api/temperature",
  "params": [
    {
      "name": "hours",
      "type": "integer",
      "description": "How many hours to look back",
      "required": true
    }
  ],
  "read_only": true,
  "enabled": true
}
```

- `description` is what the model reads when it chooses a tool. Say what it returns and when to use it.
- `name` can contain lowercase letters, digits and underscores, and must start with a letter.
- `method` is `GET`, which sends parameters as a query string, or `POST`, which sends them as a JSON body.
- `type` is `string`, `integer`, `number`, `boolean` or [`object`](#objects-in-the-body). Optional parameters are left out of the request when they aren't given.
- `read_only` tells MCP clients that the tool changes nothing.
- `enabled` hides a tool from MCP clients when it's `false`.

Redirects aren't followed, because they could lead outside the allowed URLs.

### Parameters in the URL

Put a parameter's name in braces to make it part of the URL's path. It isn't sent anywhere else.

```json
{
  "name": "restart_container",
  "description": "Restart a Docker container.",
  "method": "POST",
  "url": "http://my-app:8000/api/containers/{container_id}/restart",
  "params": [
    {
      "name": "container_id",
      "type": "string",
      "description": "ID of the container"
    }
  ]
}
```

These parameters must be required, and can't be objects. Their values are escaped, and the final URL is checked against `TOOLS_ALLOWED_BASE_URLS` again. A call is refused if a value is empty, contains a slash, or makes a part of the path `.` or `..`, because it could reach a different endpoint.

### Objects in the Body

If an endpoint expects an object inside its JSON body, use the type `object` and describe its fields in `params`. Fields can be objects too.

```json
{
  "name": "create_note",
  "description": "Create a note.",
  "method": "POST",
  "url": "http://my-app:8000/api/notes",
  "params": [
    {
      "name": "note",
      "type": "object",
      "description": "The note to create",
      "params": [
        { "name": "title", "type": "string", "description": "Title of the note" },
        { "name": "content", "type": "string", "description": "Text of the note", "required": false }
      ]
    }
  ]
}
```

This sends `{"note": {"title": "...", "content": "..."}}`. Tools that use `GET` can't have objects.

### API Keys

If an endpoint needs an API key or another header, set it in `.env` for the base URL it belongs to:

```sh
TOOLS_UPSTREAM_HEADERS='{"http://my-app:8000/api/": {"X-API-Key": "my-key"}}'
```

Every tool under that base URL sends the header. If more than one base URL matches, the longest one wins.
The values never appear in tool files, the dashboard or MCP clients. Recreate the container after a change.

### Keeping Tools in a Private Repository

This repository contains no tools. To keep yours under version control, clone your own repository and point `TOOLS_DIRECTORY` at it. Only `.json` files at the top level are read, so it can have a README too.

- Tools created through the API are written to that checkout, ready for you to commit.
- Clone the repository before starting the container. If the directory doesn't exist, Docker creates an empty one owned by root.
- After pulling changes, use **Reload files** in the dashboard.
- If you delete the directory and clone it again, restart the container. Docker stays attached to the old directory until then.

Don't put passwords or API keys in tool files. Use [`TOOLS_UPSTREAM_HEADERS`](#api-keys) instead.

### API

The dashboard uses these endpoints, which are also on the Swagger page at `/api/docs`.

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/tools` | List tools, and any files that were skipped with the reason |
| POST | `/api/tools` | Create a tool |
| PUT | `/api/tools/{name}` | Replace or rename a tool |
| DELETE | `/api/tools/{name}` | Delete a tool |
| POST | `/api/tools/{name}/test` | Call a tool with a JSON object of arguments and return the result |
| POST | `/api/tools/reload` | Load the tool files again |

## Connecting Claude Code

```sh
claude mcp add --transport http --scope user pi-tools https://mcp.example.com/mcp \
  --header "Authorization: Bearer <MCP_TOKEN>"
```

Run `/mcp` in Claude Code to check the connection, and to reconnect if a new tool doesn't appear.

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
