import random

import pytest
from sqlalchemy import func, select

from app.errors import Conflict, Invalid
from app.models import Payment
from app.services.bookings import book_place
from app.services.payments import paid_so_far, record_payment, rupees
from tests.conftest import DESK


@pytest.fixture
def seat(session, world):
    booking = book_place(session, DESK, slot_id=1, guest_id=1)
    session.commit()
    return booking.id


# region: idempotent
def test_retry_with_same_key_charges_once(session, seat):
    first = record_payment(session, DESK, booking_id=seat,
                           amount_paise=500_000, method="upi", key="retry-01")
    second = record_payment(session, DESK, booking_id=seat,
                            amount_paise=500_000, method="upi", key="retry-01")
    assert first.id == second.id
    assert session.scalar(select(func.count(Payment.id))) == 1


def test_same_key_for_another_amount_is_refused(session, seat):
    record_payment(session, DESK, booking_id=seat, amount_paise=500_000,
                   method="upi", key="retry-01")
    with pytest.raises(Conflict):
        record_payment(session, DESK, booking_id=seat, amount_paise=900_000,
                       method="upi", key="retry-01")
# endregion


# region: property
def test_total_paid_never_exceeds_the_fee(session, seat):
    rng = random.Random(7)
    for attempt in range(200):
        try:
            record_payment(session, DESK, booking_id=seat,
                           amount_paise=rng.randint(1, 400_000), method="cash",
                           key=f"attempt-{attempt}")
        except Invalid:
            pass
        assert 0 <= paid_so_far(session, seat) <= 1_500_000
# endregion


@pytest.mark.parametrize("paise, text", [
    (0, "₹0.00"), (5, "₹0.05"), (99_900, "₹999.00"), (100_000, "₹1,000.00"),
    (12_345_600, "₹1,23,456.00"), (1_00_00_000_00, "₹1,00,00,000.00"),
    (-15_000, "-₹150.00"),
])
def test_indian_digit_grouping(paise, text):
    assert rupees(paise) == text
