# syntax=docker/dockerfile:1

# These versions are checked against mise.lock by
# scripts/lint/py/repo/check_container_toolchain.py.
FROM ghcr.io/astral-sh/uv:0.13.13 AS uv

# ============================================
# Stage 1: Python Wheel Build
# ============================================
FROM python:3.14.10-slim-trixie AS python-builder

ENV UV_NO_CONFIG=1

COPY --from=uv /uv /uvx /bin/

WORKDIR /build

# Copy Python project files and the migration graph used at runtime.
COPY pyproject.toml README.md alembic.ini ./
COPY database_migrations ./database_migrations
COPY filomesa ./filomesa

# The checked-in generated frontend contracts are owned by
# task build:setup:generate. Wheel creation does not need the runtime
# dependencies installed in the builder; the runtime installer handles them.
RUN uv build --wheel --out-dir /dist

# ============================================
# Stage 2: Frontend Build
# ============================================
FROM node:26.15.0-trixie-slim AS frontend-builder
WORKDIR /build

ENV PNPM_HOME="/root/.local/share/pnpm" \
    PATH="/root/.local/share/pnpm:$PATH"

# Use the repository package-manager contract. `mise.toml` intentionally uses
# the moving `latest` selector for local toolchain installation, while
# package.json pins the reproducible version used by this image build.
COPY package.json ./
RUN set -eux; \
    PNPM_SPEC="$(node -p "require('./package.json').packageManager")"; \
    case "${PNPM_SPEC}" in pnpm@*) ;; *) echo "package.json packageManager must be pnpm@<version>" >&2; exit 1 ;; esac; \
    echo "PNPM_SPEC=${PNPM_SPEC}"; \
    npm i -g "${PNPM_SPEC}"; \
    pnpm --version

# Copy package files and workspace dependency policy before fetching. The
# workspace file owns overrides, and the pnpm hook affects the lockfile
# checksum.
COPY pnpm-workspace.yaml ./
COPY pnpm-lock.yaml ./
COPY .pnpmfile.cjs ./

# Pre-fetch dependencies to leverage layer caching. pnpm fetch consumes the
# checked-in lockfile directly; pnpm 12 does not support --frozen-lockfile on
# this command. The subsequent install still enforces the frozen lockfile.
RUN pnpm fetch

# Copy frontend source and configuration files
COPY frontend ./frontend
COPY biome.json ./
COPY .gitignore ./
COPY postcss.config.js ./
COPY tsconfig.json ./
COPY tsconfig.node.json ./
COPY vite.config.ts ./
# The licenses page imports the application license text as a raw module.
COPY LICENSE.txt ./

# Install dependencies and build assets from the checked-in generated
# frontend contracts. Contract generation is intentionally not duplicated in
# the production image build.
RUN pnpm install --offline --frozen-lockfile && \
    mkdir -p /build/license-manifests && \
    NODE_ENV=production VITE_LICENSE_MANIFEST=true VITE_BUILD_CHECKS=false VITE_BUNDLE_ANALYZE=false pnpm exec vite build --emptyOutDir && \
    cp ./dist/license-modules.json /build/license-manifests/normal-ui.json && \
    NODE_ENV=production VITE_SETUP_BUILD=true VITE_LICENSE_MANIFEST=true VITE_BUILD_CHECKS=false VITE_BUNDLE_ANALYZE=false pnpm exec vite build --emptyOutDir && \
    cp ./dist/setup/license-modules.json /build/license-manifests/setup-ui.json && \
    pnpm exec license-checker --production --json --start /build --out /build/license-manifests/npm-licenses.json && \
    rm ./dist/license-modules.json ./dist/setup/license-modules.json && \
    cp ./dist/setup/setup.html ./dist/setup/index.html

# ============================================
# Stage 3: Python Runtime Installer
# ============================================
FROM python:3.14.10-slim-trixie AS python-runtime-installer

# Install the wheel and its runtime dependencies in a disposable stage. The
# final image receives only Python packages and the two console entrypoints,
# not the uv binary used to install them.
# hadolint ignore=DL3008
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY --from=uv /uv /uvx /bin/
COPY --from=python-builder /dist/*.whl /tmp/
RUN uv pip install --system --no-cache /tmp/*.whl && \
    rm /tmp/*.whl

# ============================================
# Stage 4: Python Runtime (no frontend assets)
# ============================================
# Shared by runtime-base and runtime-light so both carry the same user,
# installed application, and console commands.
FROM python:3.14.10-slim-trixie AS runtime-python

ARG FILOMESA_BUILD_REVISION=unknown
LABEL org.opencontainers.image.revision=${FILOMESA_BUILD_REVISION}

# Install runtime dependencies
# hadolint ignore=DL3008
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Create unprivileged user
RUN useradd --uid 1000 --user-group --create-home --shell /bin/bash appuser && \
    mkdir -p /app && \
    chown -R appuser:appuser /app

# Copy only the installed application/dependencies and the console commands
# used by the Compose services. uv remains confined to the installer stage.
COPY --from=python-runtime-installer /usr/local/lib/python3.14/site-packages /usr/local/lib/python3.14/site-packages
COPY --from=python-runtime-installer /usr/local/bin/filomesa /usr/local/bin/uvicorn /usr/local/bin/

COPY examples/workflow /opt/workflow_presets

# ============================================
# Stage 4b: Production Runtime Base
# ============================================
FROM runtime-python AS runtime-base

# Copy built frontend assets into the installed package
COPY --from=frontend-builder /build/dist /tmp/frontend-dist
RUN package_root="$(python3 -c 'import filomesa, pathlib; print(pathlib.Path(filomesa.__file__).resolve().parent)')" \
    && dist_dir="${package_root}/dist" \
    && rm -rf "${dist_dir}" \
    && cp -a /tmp/frontend-dist "${dist_dir}" \
    && rm -rf /tmp/frontend-dist

# Generate the inventory in a disposable stage with both the final runtime
# packages and the frontend builder's package metadata. Only the JSON artifact
# is copied into the runtime image, so npm build dependencies stay out of it.
FROM runtime-base AS license-inventory

COPY --from=frontend-builder /build/node_modules /build/node_modules
COPY --from=frontend-builder /build/license-manifests /tmp/license-manifests
COPY containers/prod/license_inventory.py /tmp/generate_license_inventory.py
COPY config/licenses/compatibility.json /tmp/license-compatibility.json
COPY pyproject.toml uv.lock /tmp/license-tools/
COPY --from=uv /uv /uvx /bin/
WORKDIR /tmp/license-tools
RUN UV_PROJECT_ENVIRONMENT=/tmp/license-tools/.venv uv sync --locked --no-install-project --only-group license-inventory && \
    /tmp/license-tools/.venv/bin/pip-licenses --python /usr/local/bin/python3 --with-system --from=classifier --format=json \
        --output-file /tmp/license-manifests/python-classifiers.json && \
    /tmp/license-tools/.venv/bin/pip-licenses --python /usr/local/bin/python3 --with-system --from=meta --format=json \
        --output-file /tmp/license-manifests/python-metadata.json && \
    python3 /tmp/generate_license_inventory.py \
        --normal-ui-manifest /tmp/license-manifests/normal-ui.json \
        --setup-ui-manifest /tmp/license-manifests/setup-ui.json \
        --npm-license-report /tmp/license-manifests/npm-licenses.json \
        --python-classifier-report /tmp/license-manifests/python-classifiers.json \
        --python-metadata-report /tmp/license-manifests/python-metadata.json \
        --compatibility-policy /tmp/license-compatibility.json \
        --project-metadata /tmp/license-tools/pyproject.toml \
        --output /tmp/licenses.json \
    && python3 /tmp/generate_license_inventory.py \
        --normal-ui-manifest /tmp/license-manifests/normal-ui.json \
        --setup-ui-manifest /tmp/license-manifests/setup-ui.json \
        --npm-license-report /tmp/license-manifests/npm-licenses.json \
        --python-classifier-report /tmp/license-manifests/python-classifiers.json \
        --python-metadata-report /tmp/license-manifests/python-metadata.json \
        --compatibility-policy /tmp/license-compatibility.json \
        --project-metadata /tmp/license-tools/pyproject.toml \
        --output /tmp/licenses-rerun.json \
    && cmp /tmp/licenses.json /tmp/licenses-rerun.json \
    && rm -rf /build/node_modules /tmp/license-manifests /tmp/generate_license_inventory.py /tmp/licenses-rerun.json

# ============================================
# Stage 5a: Light Runtime (CLI-only, no frontend or license inventory)
# ============================================
# Used by CI to run one-shot filomesa commands (secret bootstrap, storage
# provisioning) without building the frontend. It is not a deployable image:
# it has no served UI and no license inventory. Keep the user, directories, and
# environment aligned with the runtime stage below.
FROM runtime-python AS runtime-light

RUN mkdir -p /run/filomesa/secrets /run/filomesa/database \
        /run/filomesa-provisioning/secrets /run/filomesa-provisioning/database \
    && chmod 700 /run/filomesa /run/filomesa/secrets /run/filomesa/database \
        /run/filomesa-provisioning /run/filomesa-provisioning/secrets /run/filomesa-provisioning/database \
    && chown -R appuser:appuser /run/filomesa /run/filomesa-provisioning

USER 1000:1000
WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PATH="/home/appuser/.local/bin:$PATH" \
    FILOMESA_WORKFLOW_PRESETS_DIR=/opt/workflow_presets

# ============================================
# Stage 5b: Production Runtime
# ============================================
FROM runtime-base AS runtime

COPY --from=license-inventory /tmp/licenses.json /usr/local/lib/python3.14/site-packages/filomesa/dist/licenses.json

RUN mkdir -p /run/filomesa/secrets /run/filomesa/database \
        /run/filomesa-provisioning/secrets /run/filomesa-provisioning/database \
    && chmod 700 /run/filomesa /run/filomesa/secrets /run/filomesa/database \
        /run/filomesa-provisioning /run/filomesa-provisioning/secrets /run/filomesa-provisioning/database \
    && chown -R appuser:appuser /run/filomesa /run/filomesa-provisioning

USER 1000:1000
WORKDIR /app

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PATH="/home/appuser/.local/bin:$PATH" \
    FILOMESA_WORKFLOW_PRESETS_DIR=/opt/workflow_presets \
    FILOMESA_BUILD_REVISION=${FILOMESA_BUILD_REVISION}

# Expose default port
EXPOSE 41000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD ["python3", "-c", "import sys; from urllib.request import urlopen; urlopen('http://localhost:41000/health'); sys.exit(0)"]

# Default command
CMD ["filomesa", "server", "start"]
