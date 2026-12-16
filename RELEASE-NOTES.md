## Pi MCP Server v{{VERSION}}

**A self-hosted MCP server for building tools from HTTP endpoints.**

### Quick Start

```bash
# Download and extract
wget https://github.com/{{REPOSITORY}}/releases/download/v{{VERSION}}/{{PACKAGE_NAME}}_{{VERSION}}.tar.gz
tar -xzf {{PACKAGE_NAME}}_{{VERSION}}.tar.gz
cd {{PACKAGE_NAME}}_{{VERSION}}

# Set up environment variables
cp .env.example .env

# Set MCP_TOKEN, NGINX_PROXY_URL and TOOLS_ALLOWED_BASE_URLS in .env

# Run the container using Docker Compose
docker compose up -d
```

### Access

The container publishes no ports. It joins the `authnet` Docker network created by [rocket-auth-server](https://github.com/javidahmed64592/rocket-auth-server), whose nginx proxy serves it behind a login. See the README for details.
