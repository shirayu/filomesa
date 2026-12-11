"""Regression checks for the production image build boundary."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DOCKERFILE = ROOT / "containers/prod/Dockerfile"
DOCKERIGNORE = ROOT / ".dockerignore"
VITE_CONFIG = ROOT / "vite.config.ts"


def test_production_image_uses_checked_in_contracts_without_build_time_regeneration() -> None:
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")

    assert "COPY frontend ./frontend" in dockerfile
    assert "COPY database_migrations ./database_migrations" in dockerfile
    assert "COPY pyproject.toml README.md alembic.ini ./" in dockerfile
    assert "openapi-ts" not in dockerfile
    assert "COPY scripts ./scripts" not in dockerfile
    assert "uv sync --frozen --no-dev" not in dockerfile
    assert "uv build --wheel --out-dir /dist" in dockerfile


def test_production_frontend_build_skips_development_checks_and_analysis() -> None:
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")
    vite_config = VITE_CONFIG.read_text(encoding="utf-8")

    assert "VITE_BUILD_CHECKS=false" in dockerfile
    assert "VITE_BUNDLE_ANALYZE=false" in dockerfile
    assert "stats.html" not in dockerfile
    assert 'process.env.VITE_BUNDLE_ANALYZE === "true"' in vite_config
    assert 'process.env.VITE_BUILD_CHECKS !== "false"' in vite_config


def test_production_image_reads_pnpm_version_from_package_json_contract() -> None:
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")

    assert "COPY package.json ./" in dockerfile
    assert "require('./package.json').packageManager" in dockerfile
    assert 'npm i -g "${PNPM_SPEC}"' in dockerfile
    assert "COPY mise.toml" not in dockerfile
    assert "awk -F" not in dockerfile


def test_production_image_sources_are_allowed_by_dockerignore() -> None:
    dockerignore = DOCKERIGNORE.read_text(encoding="utf-8").splitlines()

    assert "!examples/" in dockerignore
    assert "!examples/workflow/" in dockerignore
    assert "!alembic.ini" in dockerignore
    assert "!database_migrations/" in dockerignore
    assert "!pnpm-workspace.yaml" in dockerignore
    assert "!.gitignore" in dockerignore
    assert "!mise.toml" not in dockerignore
    assert "frontend/**/*.test.*" in dockerignore
    assert "frontend/**/*.spec.*" in dockerignore
    assert "frontend/**/__tests__/" in dockerignore
    assert "filomesa/**/__pycache__/" in dockerignore
    assert "filomesa/**/*.py[cod]" in dockerignore
    assert "!containers/" in dockerignore
    assert "!containers/prod/" in dockerignore
    assert "!containers/prod/license_inventory.py" in dockerignore
    assert (ROOT / "examples/workflow").is_dir()
    assert "bootstrap-compose-secrets.sh" not in DOCKERFILE.read_text(encoding="utf-8")


def test_packaged_workflow_presets_have_one_image_owned_runtime_path() -> None:
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")

    assert "COPY examples/workflow /opt/workflow_presets" in dockerfile
    assert "FILOMESA_WORKFLOW_PRESETS_DIR=/opt/workflow_presets" in dockerfile


def test_application_is_installed_under_app() -> None:
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")
    runtime_stage = dockerfile.split(" AS runtime\n", maxsplit=1)[1]
    runtime_python_stage = dockerfile.split(" AS runtime-python\n", maxsplit=1)[1].split(
        " AS runtime-base\n", maxsplit=1
    )[0]

    assert "WORKDIR /app" in dockerfile
    assert "COPY --from=uv /uv /uvx /bin/" not in runtime_stage
    assert "uv pip install --system --no-cache /tmp/*.whl" in dockerfile
    assert "COPY --from=python-runtime-installer /usr/local/lib/python3.14/site-packages" in runtime_python_stage
    assert "COPY --from=python-runtime-installer /usr/local/bin/filomesa /usr/local/bin/uvicorn" in runtime_python_stage
    assert "chmod 700 /run/filomesa /run/filomesa/secrets /run/filomesa/database" in dockerfile
    assert "/run/filomesa-provisioning/secrets /run/filomesa-provisioning/database" in dockerfile
    assert "chown -R appuser:appuser /run/filomesa /run/filomesa-provisioning" in dockerfile
    assert "VIRTUAL_ENV" not in dockerfile
    assert "python3" in dockerfile


def test_light_runtime_stage_excludes_frontend_and_license_inventory() -> None:
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")
    light_stage = dockerfile.split(" AS runtime-light\n", maxsplit=1)[1].split(
        "# ====", maxsplit=1
    )[0]
    runtime_python_stage = dockerfile.split(" AS runtime-python\n", maxsplit=1)[1].split(
        " AS runtime-base\n", maxsplit=1
    )[0]

    assert "FROM runtime-python AS runtime-light" in dockerfile
    assert "frontend-builder" not in light_stage
    assert "license-inventory" not in light_stage
    assert "frontend-builder" not in runtime_python_stage
    assert "USER 1000:1000" in light_stage
