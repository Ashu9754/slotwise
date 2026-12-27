import random
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import OutboxMessage, now

MAX_ATTEMPTS = 5


# region: worker
def backoff(attempt: int) -> timedelta:
    """30 s, 60 s, 2 min, 4 min ... with jitter so retries spread out."""
    return timedelta(seconds=30 * 2 ** (attempt - 1) * random.uniform(0.8, 1.2))


def run_due_jobs(session: Session, handlers: dict[str, Callable[[dict], None]],
                 *, at: datetime | None = None, limit: int = 20) -> int:
    at = at or now()
    messages = session.scalars(
        select(OutboxMessage)
        .where(OutboxMessage.status == "pending", OutboxMessage.run_after <= at)
        .order_by(OutboxMessage.id)
        .limit(limit)
        .with_for_update(skip_locked=True)  # other workers take other rows
    ).all()
    for message in messages:
        message.attempts += 1
        try:
            handlers[message.kind](message.payload)
            message.status = "done"
        except Exception as error:  # noqa: BLE001  (jobs fail in any way)
            message.last_error = f"{type(error).__name__}: {error}"[:300]
            if message.attempts >= MAX_ATTEMPTS:
                message.status = "dead"
            else:
                message.run_after = at + backoff(message.attempts)
    session.commit()
    return len(messages)
# endregion
