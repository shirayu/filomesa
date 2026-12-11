"""Shared helpers for domain value object tests."""


def minimal_event() -> dict[str, object]:
    return {
        "id": "e1",
        "trigger": "trigger.chat.before_stream_start",
        "steps": [{"id": "s1", "type": "step.set.var", "params": {"name": "k", "value": "v"}}],
    }


def minimal_workflow_definition() -> dict[str, object]:
    return {
        "schema_version": 4,
        "id": "00000000-0000-4000-8000-000000000001",
        "name": "Apply params",
        "enabled": True,
        "events": [minimal_event()],
    }
