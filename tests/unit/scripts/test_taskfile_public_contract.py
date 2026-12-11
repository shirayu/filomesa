"""Independent contract fixtures for the public Task rename."""

from pathlib import Path
from typing import Any

import yaml

from scripts.packages.task_contracts.taskfile_includes import load_flattened_tasks


def _tasks(path: str) -> dict[str, dict[str, Any]]:
    return load_flattened_tasks(Path(path))


def _vars(path: str) -> dict[str, Any]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return data["vars"]


def _public_task_names() -> set[str]:
    root = yaml.safe_load(Path("Taskfile.yml").read_text(encoding="utf-8"))
    names = {name for name, definition in root["tasks"].items() if not definition.get("internal", False)}
    for namespace, include_path in root["includes"].items():
        included = yaml.safe_load(Path(include_path).read_text(encoding="utf-8"))
        names.update(
            f"{namespace}:{name}"
            for name, definition in included["tasks"].items()
            if not definition.get("internal", False)
        )
    return names


def test_public_task_rename_mapping_is_closed() -> None:
    expected_public_names = {
        "dev:dependencies:update",
        "dev:frontend:preview",
        "dev:i18n:prune-unused",
        "dev:db:revision",
        "format:python",
        "format:markdown",
        "test:scripts-python",
        "test:scripts-python:coverage",
        "test:scripts-ts",
        "test:scripts-ts:coverage",
        "test:e2e",
        "test:e2e:ci",
        "test:e2e:ci-like",
        "test:e2e:operations-receipt",
        "tool:report:performance",
        "landing:dev",
        "db:setup:dev",
        "db:setup:database",
        "db:setup:runtime-login",
        "db:check",
        "db:check:database",
        "db:check:runtime-write",
        "db:upgrade",
        "db:cutover",
        "storage:write-health",
    }
    removed_public_names = {
        "build:update",
        "build:preview",
        "db:revision",
        "db:init",
        "db:provision-runtime-login",
        "db:health",
        "db:runtime-write-health",
        "db:baseline",
        "db:migrate",
        "format:backend",
        "format:md",
        "format:i18n",
        "test:scripts_python",
        "test:scripts_python:coverage",
        "test:scripts_ts",
        "test:scripts_ts:coverage",
        "test:e2e:headless",
        "test:e2e:headless:ci",
        "test:e2e:headless:slow",
        "test:e2e:slow",
        "test:full-e2e-operations-receipt",
        "test:performance",
    }

    actual_names = _public_task_names()

    assert expected_public_names <= actual_names
    assert not removed_public_names & actual_names


def test_serve_forwards_server_cli_arguments() -> None:
    tasks = _tasks("Taskfile.yml")

    assert tasks["serve"]["deps"] == ["build:frontend"]
    assert tasks["serve"]["cmds"] == ["{{.PYTHON}} -m {{.PACKAGE_NAME}} server start {{.CLI_ARGS}}"]


def test_developer_and_format_contracts() -> None:
    dev = _tasks("taskfiles/Taskfile.dev.yml")
    fmt = _tasks("taskfiles/Taskfile.format.yml")

    assert dev["compose:exec"]["cmds"] == [
        {"task": "_compose", "vars": {"COMPOSE_ARGS": "exec {{.CLI_ARGS}}"}},
    ]
    assert dev["compose:up:localhost"]["cmds"] == [
        {"task": "_require_quadlet_stopped"},
        {"task": "_compose", "vars": {"COMPOSE_ARGS": "up -d {{.CLI_ARGS}}", "ACCESS_MODE": "local"}},
    ]
    assert dev["compose:up:tailnet"]["cmds"] == [
        {"task": "_require_quadlet_stopped"},
        {"task": "_compose", "vars": {"COMPOSE_ARGS": "up -d {{.CLI_ARGS}}", "ACCESS_MODE": "tailnet"}},
    ]
    assert "compose:up" not in dev
    install_cmds = dev["_quadlet:install"]["cmds"]
    assert "dev_access.sh" in install_cmds[0]
    assert '--bind-address "$bind_address"' in install_cmds[0]
    assert install_cmds[1] == "systemctl --user daemon-reload"
    assert dev["quadlet:install:localhost"]["cmds"] == [
        {"task": "_quadlet:install", "vars": {"ACCESS_MODE": "local"}},
    ]
    assert dev["quadlet:install:tailnet"]["cmds"] == [
        {"task": "_quadlet:install", "vars": {"ACCESS_MODE": "tailnet"}},
    ]
    assert "quadlet:install" not in dev
    build_cmds = dev["quadlet:build"]["cmds"]
    assert build_cmds[0] == {"task": "compose:build"}
    assert "io.filomesa.dev.image-pin=true" in build_cmds[1]
    assert build_cmds[2] == {"task": "_compose", "vars": {"COMPOSE_ARGS": "pull db seaweedfs-master"}}
    assert dev["quadlet:enable"]["cmds"] == [
        {"task": "quadlet:build"},
        "systemctl --user enable filomesa-dev.target",
    ]
    assert dev["quadlet:disable"]["cmds"] == [
        "systemctl --user disable filomesa-dev.target",
        "systemctl --user daemon-reload",
    ]
    assert dev["quadlet:status"]["cmds"] == [
        "systemctl --user list-units --all --no-pager 'filomesa-dev*'",
        {"task": "quadlet:verify-images"},
    ]
    assert dev["quadlet:verify-images"]["cmds"] == [
        "{{.HOST_PYTHON}} {{.DIR_SCRIPTS}}/tools/verify_dev_quadlet_images.py",
    ]
    assert dev["desktop:check"]["cmds"] == [
        "{{.HOST_PYTHON}} {{.DIR_CONTAINER_DEV}}/check_linux_desktop_integration.py {{.CLI_ARGS}}",
    ]

    assert dev["dependencies:update"]["cmds"] == [
        {"task": ":build:setup:toolchain"},
        "mise upgrade --local",
        "mise lock",
        {"task": "actions:pin:update"},
        {"task": "container-images:update"},
        "{{.PNPM}} up --latest '!@hey-api/openapi-ts'",
        "{{.PNPM}} up @hey-api/openapi-ts@next",
        "{{.UV}} sync --upgrade --all-extras",
        {"task": "toolchain:sync-references"},
        {"task": ":format:toml"},
        {"task": ":format:biome"},
    ]
    assert dev["container-images:update"]["cmds"] == ["{{.PYTHON}} {{.FILE_SCRIPT_UPDATE_CONTAINER_IMAGES}}"]
    assert dev["actions:pin:update"]["cmds"] == ["{{.PINACT}} run -u"]
    assert dev["toolchain:sync-references"]["cmds"] == ["{{.PYTHON}} {{.FILE_SCRIPT_SYNC_TOOLCHAIN_REFERENCES}}"]
    assert dev["frontend:preview"]["deps"] == [":build:frontend"]
    assert dev["frontend:preview"]["env"] == {
        "__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS": "{{.FILOMESA_DEV_FRONTEND_ADDITIONAL_ALLOWED_HOSTS}}"
    }
    assert dev["frontend:preview"]["cmds"] == [
        "{{.PNPM}} exec vite preview --host {{.FILOMESA_DEV_FRONTEND_HOST}} "
        "--port {{.FILOMESA_DEV_FRONTEND_PREVIEW_PORT}}"
    ]
    assert fmt["all"]["deps"] == ["python", "biome", "markdown", "toml", ":landing:format"]
    assert fmt["python"]["cmds"] == ["{{.RUFF}} format --respect-gitignore", "{{.RUFF}} check --fix"]
    assert fmt["markdown"]["cmds"] == ["{{.PNPM}} exec markdownlint-cli2 --fix"]
    assert dev["i18n:prune-unused"]["cmds"] == ["{{.PNPM}} exec tsx {{.FILE_SCRIPT_CHECK_I18N_KEYS}} --remove-unused"]
    assert dev["db:revision"]["deps"] == [":build:setup:deps:python"]
    assert dev["db:revision"]["cmds"] == [
        ': "${FILOMESA_DATABASE_PROVISIONING_URL:?Set FILOMESA_DATABASE_PROVISIONING_URL for revision generation}"',
        "{{.PYTHON}} -m alembic -c alembic.ini revision --autogenerate {{.CLI_ARGS}}",
    ]


def test_test_and_report_contracts() -> None:
    tests = _tasks("taskfiles/Taskfile.test.yml")
    tools = _tasks("taskfiles/Taskfile.tool.yml")

    assert tests["all"]["cmds"][-1] == {"task": ":landing:test"}
    assert tests["all"]["cmds"][-2] == {"task": "e2e"}
    assert tests["scripts-python"]["cmds"] == [
        "{{.PYTEST_ENV_PREFIX}} {{.PYTEST}} {{.DIR_TESTS_UNIT_SCRIPTS}}/ -p no:playwright "
        "{{.PYTEST_XDIST_ARGS}} {{.CLI_ARGS}}"
    ]
    assert tests["scripts-ts"]["cmds"] == [
        "{{.PNPM}} exec vitest run --config {{.FILE_VITEST_SCRIPTS_CONFIG}} {{.VITEST_WORKER_ARGS}} {{.CLI_ARGS}}"
    ]
    assert tests["scripts-python:coverage"]["vars"]["HTML_REPORT"] == '{{.HTML_REPORT | default "false"}}'
    assert tests["scripts-python:coverage:_run"]["vars"]["HTML_REPORT"] == '{{.HTML_REPORT | default "false"}}'
    assert tests["scripts-ts:coverage"]["vars"]["COVERAGE_REPORTERS"] == (
        '{{.COVERAGE_REPORTERS | default "--coverage.reporter=cobertura"}}'
    )
    assert tests["scripts-ts:coverage:_run"]["vars"]["COVERAGE_REPORTERS"] == (
        '{{.COVERAGE_REPORTERS | default "--coverage.reporter=cobertura"}}'
    )
    assert tests["backend:coverage"]["vars"]["HTML_REPORT"] == '{{.HTML_REPORT | default "false"}}'
    assert tests["backend:coverage:_run"]["vars"]["HTML_REPORT"] == '{{.HTML_REPORT | default "false"}}'
    assert tests["frontend:coverage"]["vars"]["COVERAGE_REPORTERS"] == (
        '{{.COVERAGE_REPORTERS | default "--coverage.reporter=text --coverage.reporter=cobertura"}}'
    )
    assert tests["frontend:coverage:_run"]["vars"]["COVERAGE_REPORTERS"] == (
        '{{.COVERAGE_REPORTERS | default "--coverage.reporter=text --coverage.reporter=cobertura"}}'
    )
    taskfile_vars = _vars("taskfiles/Taskfile.vars.yml")
    assert tests["e2e"]["deps"] == [{"task": ":build:frontend"}]
    assert tests["e2e"]["cmds"][0] == {
        "task": "e2e:_core",
        "vars": {"E2E_MAX_WORKERS": "{{.E2E_NORMAL_CAP_LOCAL}}"},
    }
    e2e_core_commands = "\n".join(str(command) for command in tests["e2e:_core"]["cmds"])
    assert "playwright install chromium --no-shell" in e2e_core_commands
    assert "E2E_BROWSER_ARGS='{{.PYTEST_BROWSER_ARGS}}'" in e2e_core_commands
    assert "--e2e-args {{.PYTEST_XDIST_ARGS}}" in e2e_core_commands
    assert tests["e2e:_core"]["vars"]["PYTEST_BROWSER_ARGS"] == "--browser-channel=chromium"
    assert taskfile_vars["E2E_NORMAL_CAP_LOCAL"] == "4"
    assert tests["e2e:ci"]["cmds"][0] == {
        "task": "e2e:_core",
        "vars": {"E2E_MAX_WORKERS": "2", "INSTALL_PLAYWRIGHT": "false"},
    }
    assert tests["e2e:ci-like"]["cmds"][0]["vars"] == {
        "E2E_CPU_THROTTLE_RATE": "4",
        "XDIST_ARGS": "-n 2 --dist=loadfile",
    }
    assert tests["e2e:operations-receipt"]["cmds"] == [
        "{{.PYTHON}} -m scripts.packages.test_quality.full_e2e_operations_receipt "
        "--junit-xml {{.DIR_COVERAGE_E2E}}/{{.FILE_JUNIT_XML}} "
        "--operations-json {{.DIR_COVERAGE_E2E}}/{{.FILE_E2E_OPERATIONS_JSON}} {{.CLI_ARGS}}"
    ]
    assert "performance" not in tests
    performance_commands = "\n".join(tools["report:performance"]["cmds"])
    assert "test_di_invariants.py" in performance_commands
    assert "exit 0" in performance_commands
    ensure_coverage = tools["count:_ensure-coverage"]
    assert ensure_coverage["internal"] is True
    assert '" --cached "' in ensure_coverage["cmds"][0]
    assert "-newer" in ensure_coverage["cmds"][0]
    expected_coverage_tasks = {
        "count:backend": "test:backend:coverage",
        "count:scripts-python": "test:scripts-python:coverage",
        "count:scripts-ts": "test:scripts-ts:coverage",
        "count:frontend": "test:frontend:coverage",
    }
    for task_name, coverage_task in expected_coverage_tasks.items():
        count_task = tools[task_name]
        assert "deps" not in count_task
        assert count_task["cmds"][0]["task"] == "count:_ensure-coverage"
        assert count_task["cmds"][0]["vars"]["COVERAGE_TASK"] == coverage_task


def test_test_safety_lint_contract() -> None:
    lint = _tasks("taskfiles/Taskfile.lint.yml")
    expected_public_names = {
        "tests",
        "tests:toplevel-spyon",
        "tests:tmpdir-usage",
        "tests:mkdtemp-cleanup",
        "tests:stable-time-fixtures",
        "tests:external-io-timeouts",
        "tests:database-isolation",
        "tests:integration-async-boundaries",
        "tests:e2e-sse-abort",
        "tests:e2e-stream-response-reads",
        "tests:hardcoded-tmp-path",
        "architecture:chat-history-reconciliation-boundary",
        "architecture:persisted-action-save-proof",
        "ux:admin-dashboard-link",
    }
    removed_public_names = {
        "tests:all",
        "style:toplevel-spyon",
        "repo:test-tmpdir-usage",
        "repo:test-mkdtemp-cleanup",
        "repo:test-stable-time-fixtures",
        "repo:test-external-io-timeouts",
        "repo:test-database-isolation",
        "repo:integration-test-async-boundaries",
        "repo:e2e-sse-abort",
        "repo:e2e-stream-response-reads",
        "repo:hardcoded-tmp-path",
    }
    public_names = {name for name, definition in lint.items() if not definition.get("internal", False)}

    assert expected_public_names <= public_names
    assert not removed_public_names & public_names
    assert "ux:ts-custom" in public_names
    assert "style:ts-custom" not in lint
    assert all(lint[name].get("internal", False) for name in ("tests:ts-custom", "repo:ts-custom"))


def test_database_task_wrapper_contract() -> None:
    db = _tasks("taskfiles/Taskfile.db.yml")

    assert set(db) == {
        "setup:dev",
        "setup:database",
        "setup:database:pending",
        "setup:runtime-login",
        "check",
        "check:database",
        "check:runtime-write",
        "check:runtime-permissions",
        "upgrade",
        "upgrade:dev",
        "current",
        "history",
        "repair:artifacts",
        "cutover",
    }
    assert db["current"]["cmds"] == [
        (
            ': "${FILOMESA_DATABASE_PROVISIONING_URL:?'
            'Set FILOMESA_DATABASE_PROVISIONING_URL for migration revision inspection}"'
        ),
        "{{.PYTHON}} -m alembic -c alembic.ini current",
    ]
    assert db["history"]["cmds"] == ["{{.PYTHON}} -m alembic -c alembic.ini history"]
    assert db["setup:database"]["cmds"] == [
        ': "${FILOMESA_DATABASE_OPERATOR_URL_FILE:?Set FILOMESA_DATABASE_OPERATOR_URL_FILE for administrator setup}"',
        ': "${FILOMESA_DATABASE_RUNTIME_URL_FILE:?Set FILOMESA_DATABASE_RUNTIME_URL_FILE for administrator setup}"',
        {"task": "setup:database:pending"},
        (
            "{{.PYTHON}} {{.FILE_SCRIPT_DEV_SETUP_BOOTSTRAP}} "
            '--database-url-file "$FILOMESA_DATABASE_OPERATOR_URL_FILE" '
            '--runtime-database-url-file "$FILOMESA_DATABASE_RUNTIME_URL_FILE" {{.CLI_ARGS}}'
        ),
    ]
    assert db["setup:dev"]["cmds"] == [
        """environment_file=/run/filomesa/dev-environment
if [ ! -r "$environment_file" ]; then
  echo "Development environment file is missing: $environment_file" >&2
  echo "Recreate the dev Compose services so secret-bootstrap can run." >&2
  exit 1
fi
# shellcheck source=/dev/null
. "$environment_file"

until pg_isready -q -h "${FILOMESA_DEV_COMPOSE_DB_HOST:-db}" -U filomesa -d filomesa; do
  sleep 2
done
task db:setup:database
task db:check:runtime-write
task db:check:runtime-permissions
""",
    ]
    expected_pending_setup = """if [ "${FILOMESA_DEV_DATABASE_BOOTSTRAPPED:-false}" = "true" ]; then
  : "${FILOMESA_DATABASE_PROVISIONING_URL_FILE:?Set the provisioning URL file}"
  : "${FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN_FILE:?Set the runtime-write epoch token file}"
  {{.PYTHON}} -m {{.PACKAGE_NAME}} db provision \\
    --database-url-file "$FILOMESA_DATABASE_PROVISIONING_URL_FILE" \\
    --runtime-write-epoch-token-file "$FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN_FILE" \\
    --non-interactive --verify-existing {{.CLI_ARGS}}
else
  : "${FILOMESA_DATABASE_PROVISIONING_URL:?Set FILOMESA_DATABASE_PROVISIONING_URL for database provisioning}"
  : "${FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN_FILE:?Set the runtime-write epoch token file for database provisioning}"
  {{.PYTHON}} -m {{.PACKAGE_NAME}} db provision "$FILOMESA_DATABASE_PROVISIONING_URL" \\
    --runtime-write-epoch-token-file "$FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN_FILE" {{.CLI_ARGS}}
fi
"""
    assert db["setup:database:pending"]["cmds"] == [expected_pending_setup]
    assert db["setup:runtime-login"]["cmds"] == [
        ': "${FILOMESA_DATABASE_PROVISIONING_URL_FILE:?Set '
        'FILOMESA_DATABASE_PROVISIONING_URL_FILE for runtime login provisioning}"',
        ': "${FILOMESA_SECRET_BUNDLE_DIR:?Set FILOMESA_SECRET_BUNDLE_DIR for runtime login provisioning}"',
        "{{.PYTHON}} -m {{.PACKAGE_NAME}} db provision-runtime-login "
        '--provisioning-url-file "$FILOMESA_DATABASE_PROVISIONING_URL_FILE" '
        '--secret-bundle "$FILOMESA_SECRET_BUNDLE_DIR" {{.CLI_ARGS}}',
    ]
    assert db["check:database"]["cmds"] == [
        ': "${FILOMESA_DATABASE_PROVISIONING_URL:?Set FILOMESA_DATABASE_PROVISIONING_URL for database health checks}"',
        'FILOMESA_DATABASE_URL="$FILOMESA_DATABASE_PROVISIONING_URL" '
        "{{.PYTHON}} -m {{.PACKAGE_NAME}} db health {{.CLI_ARGS}}",
    ]
    assert db["check:runtime-write"]["cmds"] == [
        ': "${FILOMESA_DATABASE_PROVISIONING_URL:?Set '
        'FILOMESA_DATABASE_PROVISIONING_URL for runtime write health checks}"',
        'FILOMESA_DATABASE_URL="$FILOMESA_DATABASE_PROVISIONING_URL" '
        "{{.PYTHON}} -m {{.PACKAGE_NAME}} db runtime-write-health {{.CLI_ARGS}}",
    ]
    assert db["check:runtime-permissions"]["cmds"] == [
        ': "${FILOMESA_DATABASE_URL:?Set FILOMESA_DATABASE_URL for runtime permission checks}"',
        "{{.PYTHON}} -m {{.PACKAGE_NAME}} db runtime-permissions {{.CLI_ARGS}}",
    ]
    assert db["upgrade"]["cmds"][-1].endswith("db migrate {{if .CLI_ARGS}}{{.CLI_ARGS}}{{else}}--help{{end}}")
    assert db["repair:artifacts"]["cmds"][-1].endswith(
        "db repair-artifacts {{if .CLI_ARGS}}{{.CLI_ARGS}}{{else}}--help{{end}}"
    )
    assert db["cutover"]["cmds"][-1].endswith("db cutover {{if .CLI_ARGS}}{{.CLI_ARGS}}{{else}}--help{{end}}")


def test_database_check_aggregate_exit_contract() -> None:
    db = _tasks("taskfiles/Taskfile.db.yml")
    assert db["check"]["vars"] == {"_HAS_CLI_ARGS": "{{if .CLI_ARGS}}true{{else}}false{{end}}"}
    assert db["check"]["cmds"] == [
        """if [ "{{._HAS_CLI_ARGS}}" = "true" ]; then
  echo "task db:check does not accept arguments" >&2
  exit 2
fi

database_status=0
task --silent db:check:database || database_status=$?
runtime_write_status=0
task --silent db:check:runtime-write || runtime_write_status=$?
runtime_permissions_status=0
task --silent db:check:runtime-permissions || runtime_permissions_status=$?

if [ "$database_status" -ne 0 ] || [ "$runtime_write_status" -ne 0 ] || [ "$runtime_permissions_status" -ne 0 ]; then
  exit 1
fi
"""
    ]


def test_storage_write_health_task_wrapper_contract() -> None:
    storage = _tasks("taskfiles/Taskfile.storage.yml")

    assert storage["write-health"]["deps"] == [":build:setup:deps:python"]
    assert storage["write-health"]["cmds"] == ["{{.PYTHON}} -m {{.PACKAGE_NAME}} storage write-health {{.CLI_ARGS}}"]
