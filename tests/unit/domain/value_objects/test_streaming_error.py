"""Public streaming error detail projection contract."""

from filomesa.domain.value_objects.streaming_error import project_streaming_error_detail


def test_missing_streaming_error_detail_remains_absent() -> None:
    assert project_streaming_error_detail(None) is None


def test_streaming_error_detail_normalizes_control_whitespace() -> None:
    assert project_streaming_error_detail(" provider\nerror\x00detail ") == "provider error detail"
