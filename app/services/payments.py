from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import Conflict, Invalid, NotFound
from app.models import Booking, Payment, Slot
from app.permissions import Actor
from app.services import audit


# region: payment
def record_payment(session: Session, actor: Actor, *, booking_id: int,
                   amount_paise: int, method: str, key: str) -> Payment:
    actor.require("payment.write")

    # Lock first, then look for the key: a retry waits here and finds it.
    row = session.execute(
        select(Booking, Slot.price_paise)
        .join(Slot, Slot.id == Booking.slot_id)
        .where(Booking.id == booking_id, Booking.org_id == actor.org_id)
        .with_for_update(of=Booking)
    ).first()
    if row is None:
        raise NotFound("Booking not found.")

    earlier = session.scalar(
        select(Payment)
        .where(Payment.org_id == actor.org_id, Payment.idempotency_key == key)
    )
    if earlier is not None:
        same = (earlier.booking_id, earlier.amount_paise, earlier.method) == (
            booking_id, amount_paise, method)
        if not same:
            raise Conflict("This key was already used for a different payment.")
        return earlier

    due = row.price_paise - paid_so_far(session, booking_id)
    if amount_paise > due:
        raise Invalid(f"Only {rupees(due)} is due on this booking.")

    payment = Payment(org_id=actor.org_id, booking_id=booking_id,
                      amount_paise=amount_paise, method=method,
                      idempotency_key=key)
    session.add(payment)
    session.flush()
    audit.record(session, actor, "payment.recorded", "payment", payment.id,
                 amount_paise=amount_paise, method=method)
    return payment
# endregion


def paid_so_far(session: Session, booking_id: int) -> int:
    return session.scalar(
        select(func.coalesce(func.sum(Payment.amount_paise), 0))
        .where(Payment.booking_id == booking_id)
    )


# region: rupees
def rupees(paise: int) -> str:
    """Format paise with Indian digit grouping: 12345600 -> ₹1,23,456.00"""
    sign = "-" if paise < 0 else ""
    whole, fraction = divmod(abs(paise), 100)
    digits = str(whole)
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return f"{sign}₹{','.join([*groups, tail])}.{fraction:02d}"
# endregion
