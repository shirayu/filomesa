"""Admin users API semantic user-id boundary contract tests."""

import inspect

from filomesa.domain.value_objects.identifiers import UserId
from filomesa.presentation.api.admin import users as admin_users


def test_admin_user_id_path_parameters_are_semantic_user_ids() -> None:
    """Admin handlers must let FastAPI/Pydantic own UserId parsing."""
    for handler in (admin_users.get_user, admin_users.update_user, admin_users.delete_user):
        annotations = inspect.get_annotations(handler, eval_str=True)

        assert annotations["user_id"] == UserId


def test_admin_user_handlers_do_not_reparse_user_id_inside_handler() -> None:
    """Handler-local UUID parsing bypasses the presentation boundary contract."""
    source = inspect.getsource(admin_users)

    assert "uuid.UUID(user_id)" not in source
