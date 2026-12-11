"""Literal expectations for the shipped browser security defaults."""

from filomesa.domain.value_objects.system_config import SecurityHeaderSettings


def test_default_csp_is_the_reviewed_literal() -> None:
    assert SecurityHeaderSettings().content_security_policy == (
        "frame-ancestors 'none'; default-src 'self'; script-src 'self'; "
        "style-src 'self'; style-src-elem 'self' 'unsafe-inline'; "
        "style-src-attr 'unsafe-inline'; img-src 'self' data: blob:; "
        "font-src 'self' data:; base-uri 'self'; form-action 'self'; object-src 'none'"
    )


def test_default_csp_keeps_script_sources_strict_while_allowing_injected_style_elements() -> None:
    directives = {
        directive.split()[0]: directive.split()[1:]
        for directive in SecurityHeaderSettings().content_security_policy.split("; ")
    }

    assert directives["script-src"] == ["'self'"]
    assert "'unsafe-inline'" in directives["style-src-elem"]
    assert not any(source.startswith("'sha256-") for source in directives["style-src-elem"])
