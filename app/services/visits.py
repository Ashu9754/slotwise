from datetime import date

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.errors import Invalid, NotFound
from app.models import Booking, Guest, Slot, Visit
from app.permissions import Actor
from app.services import audit


def check_in(session: Session, actor: Actor, *, slot_id: int,
                    held_on: date, marks: dict[int, str]) -> int:
    """Save one date. Marking the same day twice corrects the earlier marks."""
    actor.require("visit.write")
    valid = set(session.scalars(
        select(Booking.id).where(
            Booking.slot_id == slot_id, Booking.org_id == actor.org_id,
            Booking.status == "active")
    ))
    unknown = set(marks) - valid
    if unknown:
        raise Invalid(f"{len(unknown)} of these guests are not in this slot.")
    existing = {
        row.booking_id: row for row in session.scalars(
            select(Visit).where(
                Visit.booking_id.in_(marks),
                Visit.held_on == held_on))
    }
    for booking_id, status in marks.items():
        if booking_id in existing:
            existing[booking_id].status = status
        else:
            session.add(Visit(
                org_id=actor.org_id, booking_id=booking_id,
                held_on=held_on, status=status))
    audit.record(session, actor, "visits.recorded", "slot", slot_id,
                 held_on=held_on.isoformat(), count=len(marks))
    return len(marks)


# region: missing
def missing_regulars(session: Session, actor: Actor, *, below: float = 0.75,
            min_visits: int = 5) -> list[dict]:
    """Guests who come less often than the threshold."""
    actor.require("guest.read")
    came = func.sum(
        case((Visit.status.in_(["arrived", "late"]), 1), else_=0))
    held = func.count(Visit.id)
    rows = session.execute(
        select(Guest.id, Guest.name, came.label("came"),
               held.label("held"))
        .join(Booking, Booking.guest_id == Guest.id)
        .join(Visit, Visit.booking_id == Booking.id)
        .where(Guest.org_id == actor.org_id, Booking.status == "active")
        .group_by(Guest.id, Guest.name)
        .having(held >= min_visits, came * 1.0 / held < below)
        .order_by((came * 1.0 / held).asc(), Guest.id)
    )
    return [{"guest_id": r.id, "name": r.name,
             "rate": round(r.came / r.held, 2), "held": r.held} for r in rows]
# endregion


# region: facts
def visit_facts(session: Session, actor: Actor, booking_id: int) -> dict:
    """The few facts a message may use. No phone, no surname, no payments."""
    actor.require("guest.read")
    came = func.coalesce(func.sum(
        case((Visit.status.in_(["arrived", "late"]), 1), else_=0)), 0)
    row = session.execute(
        select(Guest.name, Slot.name.label("slot"),
               came.label("came"),
               func.count(Visit.id).label("held"))
        .select_from(Booking)
        .join(Guest, Guest.id == Booking.guest_id)
        .join(Slot, Slot.id == Booking.slot_id)
        .outerjoin(Visit, Visit.booking_id == Booking.id)
        .where(Booking.id == booking_id, Booking.org_id == actor.org_id)
        .group_by(Guest.name, Slot.name)
    ).first()
    if row is None:
        raise NotFound("Booking not found.")
    if row.held == 0:
        raise Invalid("No visits have been recorded for this guest yet.")
    return {"name": row.name.split()[0], "slot": row.slot,
            "came": row.came, "held": row.held}
# endregion
