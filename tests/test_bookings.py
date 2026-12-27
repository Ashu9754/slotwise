import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import func, select

from app.errors import Conflict, Forbidden, NotFound, SlotFull
from app.models import AuditLog, Booking, OutboxMessage
from app.services.bookings import book_place
from tests.conftest import DESK, HOST


# region: basic
def test_booking_writes_place_audit_and_welcome(session, world):
    booking = book_place(session, DESK, slot_id=1, guest_id=1)
    session.commit()

    assert booking.status == "active"
    entry = session.scalars(select(AuditLog)).one()
    assert (entry.action, entry.actor_id) == ("booking.created", 2)
    assert session.scalars(select(OutboxMessage)).one().kind == "email.welcome"


def test_full_slot_is_refused(session, world):
    book_place(session, DESK, slot_id=1, guest_id=1)
    book_place(session, DESK, slot_id=1, guest_id=2)
    with pytest.raises(SlotFull):
        book_place(session, DESK, slot_id=1, guest_id=3)
# endregion


def test_same_guest_twice_is_a_conflict(session, world):
    book_place(session, DESK, slot_id=1, guest_id=1)
    session.commit()
    with pytest.raises(Conflict):
        book_place(session, DESK, slot_id=1, guest_id=1)


def test_leaving_and_rejoining_is_allowed(session, world):
    first = book_place(session, DESK, slot_id=1, guest_id=1)
    first.status = "left"
    session.commit()
    second = book_place(session, DESK, slot_id=1, guest_id=1)
    session.commit()
    assert second.id != first.id


# region: isolation
@pytest.mark.parametrize("slot_id, guest_id", [(9, 1), (1, 9), (404, 1)])
def test_other_businesses_are_invisible(session, world, slot_id, guest_id):
    with pytest.raises(NotFound):
        book_place(session, DESK, slot_id=slot_id, guest_id=guest_id)
# endregion


def test_hosts_cannot_book(session, world):
    with pytest.raises(Forbidden):
        book_place(session, HOST, slot_id=1, guest_id=1)


# region: race
@pytest.mark.skipif("TEST_POSTGRES_URL" not in os.environ,
                    reason="row locks need PostgreSQL")
def test_last_seat_goes_to_one_guest(pg_sessions):
    def attempt(guest_id: int) -> str:
        with pg_sessions() as session:
            try:
                book_place(session, DESK, slot_id=1, guest_id=guest_id)
                session.commit()
                return "ok"
            except SlotFull:
                return "full"

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(attempt, range(1, 9)))  # capacity is 1
    assert results.count("ok") == 1
    with pg_sessions() as session:
        assert session.scalar(select(func.count(Booking.id))) == 1
# endregion
