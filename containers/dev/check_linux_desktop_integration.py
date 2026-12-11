#!/usr/bin/env python3
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import NoReturn


def fail(message: str) -> NoReturn:
    sys.stderr.write(f"ERROR: {message}\n")
    raise SystemExit(1)


def require_socket(path: Path) -> None:
    if not path.is_socket():
        fail(f"{path} is not a socket")


def runtime_dir() -> Path:
    value = os.environ.get("XDG_RUNTIME_DIR")
    if not value:
        fail("XDG_RUNTIME_DIR is not set")
    return Path(value)


def check_host_session() -> Path:
    path = runtime_dir()
    require_socket(path / "bus")
    require_socket(path / "pulse" / "native")
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        fail("DISPLAY or WAYLAND_DISPLAY is required for Herdr system notifications")
    return path


def require_command(name: str) -> None:
    import shutil

    if shutil.which(name) is None:
        fail(f"{name} is not installed")


def running_in_container(path: Path) -> bool:
    return path == Path("/run/host-desktop") or Path("/.dockerenv").exists() or Path("/run/.containerenv").exists()


def write_test_tone(path: Path) -> None:
    import math
    import wave

    sample_rate = 44100
    duration_seconds = 0.25
    frequency = 880

    with wave.open(str(path), "w") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(sample_rate)
        for index in range(int(sample_rate * duration_seconds)):
            value = int(32767 * 0.25 * math.sin(2 * math.pi * frequency * index / sample_rate))
            sound.writeframesraw(value.to_bytes(2, "little", signed=True))


def write_sound_troubleshooting_help() -> None:
    sys.stdout.write(
        "If you did not hear it:\n"
        "- Check the host output volume and mute state.\n"
        "- Check the selected host output device.\n"
        "- Check whether PulseAudio/PipeWire shows a paplay stream while this command runs.\n"
    )


def check_container_tools() -> None:
    import subprocess
    import tempfile

    require_command("notify-send")
    require_command("paplay")

    subprocess.run(
        ["notify-send", "dev container", "notification test"],
        check=True,
    )
    sys.stdout.write("Sent desktop notification.\n")

    with tempfile.TemporaryDirectory() as temp_dir:
        sound_path = Path(temp_dir) / "dev-container-test.wav"
        write_test_tone(sound_path)
        subprocess.run(["paplay", str(sound_path)], check=True)
        sys.stdout.write("Played test sound through PulseAudio/PipeWire.\n")
        write_sound_troubleshooting_help()


def parse_args() -> tuple[bool, bool]:
    arguments = sys.argv[1:]
    if "--host" in arguments:
        container = False
        host = False
        for argument in arguments:
            if argument == "--container":
                container = True
            elif argument == "--host":
                host = True
            elif argument in {"-h", "--help"}:
                sys.stdout.write(
                    "usage: check_linux_desktop_integration.py [--container] [--host]\n\n"
                    "Check Linux desktop notification and sound socket integration.\n\n"
                    "options:\n"
                    "  --container  Run notification and sound checks even outside a container.\n"
                    "  --host       Check only host session prerequisites.\n"
                    "  -h, --help   Show this help message and exit.\n"
                )
                raise SystemExit(0)
            else:
                sys.stderr.write(f"ERROR: unrecognized argument: {argument}\n")
                raise SystemExit(2)
        return container, host

    import argparse

    parser = argparse.ArgumentParser(description="Check Linux desktop notification and sound socket integration.")
    parser.add_argument(
        "--container",
        action="store_true",
        help="Run notify-send and paplay even when this script is not auto-detected as running in a container.",
    )
    parser.add_argument(
        "--host",
        action="store_true",
        help="Check only host session prerequisites, even if invoked from a container.",
    )
    args = parser.parse_args()
    return args.container, args.host


def main() -> None:
    container, host = parse_args()
    path = check_host_session()

    if not host and (container or running_in_container(path)):
        check_container_tools()
        sys.stdout.write("Container notification and sound checks passed.\n")
        return

    sys.stdout.write(f"Host desktop session sockets are ready: {path}\n")


if __name__ == "__main__":
    main()
