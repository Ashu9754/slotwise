"""Fill an empty development database. Run: python -m app.demo"""
import random
from datetime import date, timedelta

from app.config import Settings
from app.main import create_app
from app.models import (
    Booking,
    Guest,
    Membership,
    Organization,
    Slot,
    User,
    Visit,
)
from app.security import hash_password

NAMES = """Aarav Mehta, Asha Verma, Bhavna Joshi, Chirag Patel, Divya Nair,
Farhan Ali, Gauri Kulkarni, Harpreet Singh, Ishaan Roy, Kavya Reddy, Meera Das,
Nikhil Jain, Pooja Yadav, Ravi Nair, Sana Khan, Tarun Bose"""


def fill(app) -> None:
    rng = random.Random(5)
    with app.state.sessions() as session:
        if session.get(Organization, 1):
            raise SystemExit("The database already contains data.")
        password = hash_password("demo-only-password")
        session.add(Organization(id=1, name="Lotus Studio"))
        session.add_all(User(id=i, email=f"{role}@lotus.test", password_hash=password)
                        for i, role in enumerate(("owner", "receptionist", "host"), 1))
        session.flush()
        session.add_all(Membership(org_id=1, user_id=i, role=role) for i, role in
                        enumerate(("owner", "receptionist", "host"), 1))
        session.add(Slot(id=1, org_id=1, name="Evening Yoga", capacity=20,
                          price_paise=1_500_000, starts_on=date(2026, 12, 1)))
        for i, name in enumerate(NAMES.replace("\n", " ").split(", "), 1):
            session.add(Guest(id=i, org_id=1, name=name, phone=f"+120255501{i:02}"))
            session.flush()
            session.add(Booking(id=i, org_id=1, slot_id=1, guest_id=i))
            session.flush()
            reliability = 0.55 if i in (4, 8, 13) else 0.92
            for day in range(12):
                status = "arrived" if rng.random() < reliability else "missed"
                session.add(Visit(
                    org_id=1, booking_id=i, status=status,
                    held_on=date(2026, 12, 1) + timedelta(days=day)))
        session.commit()


if __name__ == "__main__":
    fill(create_app(Settings.from_env()))
    print("Demo data ready. Sign in as host@lotus.test, demo-only-password")
