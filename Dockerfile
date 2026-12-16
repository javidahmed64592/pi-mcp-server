# Multi-stage Dockerfile for Pi MCP Server
# Stage 1: Frontend build stage - build the dashboard
FROM node:25-alpine AS frontend-builder

WORKDIR /frontend

# Copy frontend package files
COPY pi-mcp-server-frontend/package*.json ./

# Install dependencies
RUN npm ci

# Copy frontend source
COPY pi-mcp-server-frontend/ ./

# Build static files
RUN npm run build

# Stage 2: Backend build stage - build wheel using uv
FROM python:3.13-slim AS backend-builder

WORKDIR /build

# Install Git for dependency resolution
RUN apt-get update && apt-get install -y git && rm -rf /var/lib/apt/lists/*

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Copy backend source files
COPY pi_mcp_server/ ./pi_mcp_server/
COPY pyproject.toml .here LICENSE README.md ./

# Copy built frontend from previous stage
COPY --from=frontend-builder /frontend/out ./static/

# Build the wheel
RUN uv build --wheel

# Stage 3: Runtime stage
FROM python:3.13-slim

WORKDIR /app

# Install Git for dependency resolution
RUN apt-get update && apt-get install -y git && rm -rf /var/lib/apt/lists/*

# Install uv in runtime stage
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Copy the built wheel from backend builder
COPY --from=backend-builder /build/dist/*.whl /tmp/

# Copy configuration
COPY configuration /app/configuration/

# Install the wheel
RUN uv pip install --system --no-cache /tmp/*.whl && \
    rm /tmp/*.whl

# Create required directories
RUN mkdir -p /app/logs

# Copy included files from installed wheel to app directory
RUN SITE_PACKAGES_DIR=$(find /usr/local/lib -name "site-packages" -type d | head -1) && \
    cp -r "${SITE_PACKAGES_DIR}/static" /app/static && \
    cp "${SITE_PACKAGES_DIR}/.here" /app/.here

# Expose server port
EXPOSE $PORT

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:$PORT/api/health', context=__import__('ssl')._create_unverified_context()).read()" || exit 1

CMD ["pi-mcp-server"]
