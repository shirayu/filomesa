"""Regression checks for the development image runtime state boundary."""

from pathlib import Path

DEV_DOCKERFILE = Path("containers/dev/Dockerfile")


def _dockerfile_instructions(dockerfile: str) -> list[tuple[str, str]]:
    instructions: list[tuple[str, str]] = []
    current = ""

    for line in dockerfile.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        current = f"{current} {stripped[:-1]}" if stripped.endswith("\\") else f"{current} {stripped}"
        if stripped.endswith("\\"):
            continue

        parts = current.strip().split(None, 1)
        if len(parts) == 2:
            instructions.append((parts[0].upper(), parts[1]))
        current = ""

    assert not current.strip(), "Dockerfile ends with an incomplete continued instruction"
    return instructions


def test_dev_image_prepares_deployment_state_for_the_unprivileged_user() -> None:
    dockerfile = DEV_DOCKERFILE.read_text(encoding="utf-8")

    assert "mkdir -p /run/filomesa" in dockerfile
    assert "chown appuser:appuser /run/filomesa" in dockerfile


def test_dev_image_limits_debian_frontend_to_the_apt_build_command() -> None:
    instructions = _dockerfile_instructions(DEV_DOCKERFILE.read_text(encoding="utf-8"))

    frontend_build_configuration = [
        (instruction, body)
        for instruction, body in instructions
        if instruction == "ARG"
        and body.split(None, 1)[0].partition("=")[0] == "DEBIAN_FRONTEND"
        or instruction == "ENV"
        and any(token.partition("=")[0] == "DEBIAN_FRONTEND" for token in body.split())
    ]
    assert not frontend_build_configuration, "DEBIAN_FRONTEND must not be declared with Dockerfile ENV or ARG"

    apt_run_commands = [
        body
        for instruction, body in instructions
        if instruction == "RUN" and any(token in {"apt", "apt-get"} for token in body.split())
    ]
    assert any("DEBIAN_FRONTEND=noninteractive" in body.split() for body in apt_run_commands), (
        "apt build commands must set DEBIAN_FRONTEND=noninteractive locally"
    )
