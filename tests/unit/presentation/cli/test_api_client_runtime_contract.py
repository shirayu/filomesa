from filomesa.domain.errors.codes import AuthErrorCode, ServerErrorCode
from filomesa.presentation.cli.api_client import HTTPCLIAPIClient


def test_build_http_error_preserves_runtime_contract_mismatch_identity() -> None:
    """A server runtime-contract-version mismatch should keep its upgrade identity for the CLI."""
    payload = (
        '{"detail":"Runtime contract version mismatch.","error_id":"11111111-1111-4111-8111-111111111111",'
        '"error_code":"error.server.runtimeContractVersionMismatch","category":"server",'
        '"workflow_error_policy":null,"context":null,"timestamp":"2026-03-26T00:00:00Z",'
        '"expected_version":1,"upgrade_required":true}'
    )

    client_error = HTTPCLIAPIClient._build_http_error(payload, 409)

    assert client_error.error_code == ServerErrorCode.RUNTIME_CONTRACT_VERSION_MISMATCH
    assert client_error.context["status_code"] == 409
    assert client_error.context["upgrade_required"] is True
    assert client_error.context["expected_version"] == 1


def test_build_http_error_omits_upgrade_context_when_not_required() -> None:
    """Non-upgrade errors should not gain upgrade_required/expected_version keys."""
    payload = (
        '{"detail":"Authentication required","error_id":"11111111-1111-4111-8111-111111111111",'
        '"error_code":"error.auth.tokenMissing",'
        '"category":"auth","workflow_error_policy":null,"context":null,'
        '"timestamp":"2026-03-26T00:00:00Z"}'
    )

    client_error = HTTPCLIAPIClient._build_http_error(payload, 401)

    assert client_error.error_code == AuthErrorCode.TOKEN_MISSING
    assert client_error.message == "Authentication required"
    assert client_error.context["status_code"] == 401
    assert "upgrade_required" not in client_error.context
    assert "expected_version" not in client_error.context
