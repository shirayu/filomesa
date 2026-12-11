"""An unmapped request field must fail loudly instead of silently writing the wrong entity field."""

import uuid

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.system_config import ClientImageResizePolicy, MediaSettings
from filomesa.usecase.user_setting_update import UpdateUserSettingUseCase
from filomesa.usecase.user_setting_update_requests import UpdateUserSettingUseCaseRequestBase
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class _UnmappedFieldRequest(UpdateUserSettingUseCaseRequestBase):
    """A request field not registered in _GROUP_FIELD_OWNERS or any special case."""

    not_a_real_setting: str | None = None


@pytest.mark.asyncio
async def test_unhandled_field_raises_instead_of_silently_misrouting() -> None:
    use_case = UpdateUserSettingUseCase(
        unit_of_work=StubUnitOfWork(),
        media_settings=MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
        pending_retention_seconds=24 * 3600,
    )

    with pytest.raises(AppException) as error:
        await use_case.execute(
            _UnmappedFieldRequest(user_id=uuid.uuid4(), not_a_real_setting="value"),
        )

    assert error.value.error_code is ServerErrorCode.INTERNAL_ERROR
