"""Tests for StartCommand argument parsing."""

import argparse

from filomesa.presentation.cli.start_command import StartCommand


def test_default_flags() -> None:
    parser = argparse.ArgumentParser()
    StartCommand().add_arguments(parser)

    args = parser.parse_args(["--reload"])
    assert args.reload is True
    assert args.allow_insecure_cookies is False


def test_dev_ports_and_hosts() -> None:
    parser = argparse.ArgumentParser()
    StartCommand().add_arguments(parser)

    args = parser.parse_args(["--dev-frontend-ports", "3000,3001", "--dev-hosts", "localhost"])
    assert args.dev_frontend_ports == "3000,3001"
    assert args.dev_hosts == "localhost"


def test_allow_insecure_cookies_flag() -> None:
    parser = argparse.ArgumentParser()
    StartCommand().add_arguments(parser)

    args = parser.parse_args(["--allow-insecure-cookies"])
    assert args.allow_insecure_cookies is True
