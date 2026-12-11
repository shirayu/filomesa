"""Shared decision clock for durable action lifecycle commands."""

from typing import Any

from sqlalchemy import DateTime, func
from sqlalchemy.sql import cast as sa_cast

_TEST_DECISION_CLOCK_SETTING = "app.durable_action_test_clock"


def lifecycle_clock() -> Any:
    test_clock = sa_cast(func.current_setting(_TEST_DECISION_CLOCK_SETTING, True), DateTime(timezone=True))
    return func.coalesce(test_clock, func.clock_timestamp())
