"""Tests for the application route-composition architecture backstop."""

from pathlib import Path

from scripts.packages.route_composition.checker import check_source


def test_direct_application_route_registration_is_rejected() -> None:
    path = Path("filomesa/presentation/feature.py")
    issues = check_source(
        path,
        """
def register(app, router):
    app.include_router(router)
    app.add_api_route("/unsafe", endpoint, methods=["POST"])
    app.mount("/unsafe", child)
    app.router.routes.append(route)
""",
    )

    assert len(issues) == 4
    assert all("ApplicationRouteComposer" in issue.message for issue in issues)


def test_canonical_composer_and_registry_calls_are_allowed() -> None:
    composer_issues = check_source(
        Path("filomesa/presentation/route_composition.py"),
        "app.include_router(router)\napp.add_api_route('/safe', endpoint)\napp.router.routes.append(route)\n",
    )
    registry_issues = check_source(
        Path("filomesa/presentation/router_registry.py"),
        "composer.include_router(spec)\n",
    )

    assert composer_issues == []
    assert registry_issues == []


def test_setup_only_server_composition_root_is_allowed() -> None:
    """The setup server is a deliberately separate minimal composition root (Task 01-02)."""
    factory_issues = check_source(
        Path("filomesa/presentation/setup_server/app_factory.py"),
        "app.include_router(setup_router)\napp.include_router(health_router)\n",
    )
    static_issues = check_source(
        Path("filomesa/presentation/setup_server/static.py"),
        "app.mount(SETUP_STATIC_MOUNT_PATH, StaticFiles(directory=static_dir))\n",
    )

    assert factory_issues == []
    assert static_issues == []


def test_phase_gateway_composition_root_is_allowed() -> None:
    issues = check_source(
        Path("filomesa/presentation/phase_gateway.py"),
        "app.mount('/_setup-assets', assets)\napp.api_route('/{path:path}', methods=['GET'])\n",
    )

    assert issues == []
