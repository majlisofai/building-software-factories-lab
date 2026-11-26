# syntax=docker/dockerfile:1
# CI image for the software factory's GitLab jobs (runner docker executor image `adlc-ci:local`).
# Build from the repo root: ci/build-image.sh  (the context must contain requirements.txt).
#
# Jobs run as root: GitLab's helper clones /builds as root, and the factory runs Claude Code with
# --permission-mode acceptEdits + --allowedTools (bypassPermissions is refused as root, and is not used).
# A non-root `adlc` user (uid 1000) exists for jobs that prefer it: `runuser -u adlc -- <cmd>`.
FROM python:3.12-slim-bookworm

ARG NODE_MAJOR=22
ARG UV_VERSION=0.13.10
ARG CLAUDE_CODE_VERSION=2.1.332
ARG PLAYWRIGHT_VERSION=1.65.2

LABEL org.opencontainers.image.title="adlc-ci" \
      org.opencontainers.image.description="Software factory CI image: Python 3.12, Node ${NODE_MAJOR}, uv, Claude Code, Playwright Chromium" \
      org.opencontainers.image.source="building-software-factories-lab/ci/Dockerfile" \
      io.adlc.versions.python="3.12" \
      io.adlc.versions.node="${NODE_MAJOR}" \
      io.adlc.versions.uv="${UV_VERSION}" \
      io.adlc.versions.claude-code="${CLAUDE_CODE_VERSION}" \
      io.adlc.versions.playwright="${PLAYWRIGHT_VERSION}"

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    DISABLE_AUTOUPDATER=1

# System tools and Node.js from NodeSource.
RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends git curl ca-certificates make gnupg libatomic1; \
    install -d -m 0755 /etc/apt/keyrings; \
    curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key \
      | gpg --dearmor -o /etc/apt/keyrings/nodesource.gpg; \
    echo "deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_${NODE_MAJOR}.x nodistro main" \
      > /etc/apt/sources.list.d/nodesource.list; \
    apt-get update; \
    apt-get install -y --no-install-recommends nodejs; \
    apt-get purge -y --auto-remove gnupg; \
    rm -rf /var/lib/apt/lists/*; \
    node --version; npm --version

# Claude Code CLI, pinned.
RUN npm install -g "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" \
    && npm cache clean --force \
    && claude --version

# uv, the repo's Python deps, Playwright and its Chromium (with system libraries).
COPY requirements.txt /tmp/requirements.txt
RUN set -eux; \
    pip install "uv==${UV_VERSION}"; \
    pip install -r /tmp/requirements.txt "playwright==${PLAYWRIGHT_VERSION}"; \
    playwright install --with-deps chromium; \
    chmod -R a+rX "${PLAYWRIGHT_BROWSERS_PATH}"; \
    rm -rf /var/lib/apt/lists/* /tmp/requirements.txt; \
    uv --version

# Optional non-root user; /builds checkouts are root-owned, so trust them for git.
RUN useradd --create-home --uid 1000 --shell /bin/bash adlc \
    && git config --system --add safe.directory '*'

WORKDIR /builds
CMD ["bash"]
