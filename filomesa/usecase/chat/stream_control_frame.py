"""SSE formatting for the public durable-action control frame.

The control frame is the first chunk each durable stream action kind (send,
edit-submit, resend, regenerate, continue) yields, before any provider-visible
effect. Yielding it as the generator's first element -- rather than having a
presentation-layer wrapper race it against generator laziness -- makes
"control frame before provider acquisition" a structural property of the
generator's own code instead of an implicit ordering assumption.
"""

from __future__ import annotations

from filomesa.domain.value_objects.chat_stream_event import ControlEvent
from filomesa.domain.value_objects.durable_action_contract import DurableControlFrame


def control_frame_event(control_frame: DurableControlFrame) -> ControlEvent:
    return ControlEvent(data=control_frame)
