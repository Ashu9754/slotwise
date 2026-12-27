from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import Conflict, NotFound, SlotFull
from app.models import Booking, Guest, OutboxMessage, Slot
from app.permissions import Actor
from app.services import audit


# region: book
def book_place(session: Session, actor: Actor, *, slot_id: int,
                  guest_id: int) -> Booking:
    actor.require("booking.write")

    # Lock the slot row so two receptionists cannot both take the last seat.
    slot = session.scalar(
        select(Slot)
        .where(Slot.id == slot_id, Slot.org_id == actor.org_id)
        .with_for_update()
    )
    if slot is None:
        raise NotFound("Slot not found.")
    guest = session.scalar(
        select(Guest)
        .where(Guest.id == guest_id, Guest.org_id == actor.org_id)
    )
    if guest is None:
        raise NotFound("Guest not found.")

    if places_taken(session, slot_id) >= slot.capacity:
        raise SlotFull(f"{slot.name} has no free places.")

    booking = Booking(org_id=actor.org_id, slot_id=slot_id,
                          guest_id=guest_id)
    session.add(booking)
    try:
        session.flush()
    except IntegrityError as error:
        raise Conflict("This guest is already in the slot.") from error

    audit.record(session, actor, "booking.created", "booking", booking.id,
                 slot_id=slot_id, guest_id=guest_id)
    session.add(OutboxMessage(kind="email.welcome",
                              payload={"booking_id": booking.id}))
    return booking


def places_taken(session: Session, slot_id: int) -> int:
    return session.scalar(
        select(func.count()).select_from(Booking)
        .where(Booking.slot_id == slot_id, Booking.status == "active")
    )
# endregion
