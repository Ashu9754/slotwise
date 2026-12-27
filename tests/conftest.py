import logging
import os
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Base, make_engine, make_session_factory
from app.main import create_app
from app.models import Guest, Membership, Organization, Slot, User
from app.permissions import Actor
from app.security import hash_password, sign_token

SECRET = "test-secret"
PASSWORD_HASH = hash_password("correct horse battery")


# region: fixtures
@pytest.fixture
def app():
    return create_app(Settings(
        environment="test", database_url="sqlite://", session_secret=SECRET,
        webhook_secret="test-webhook", ai_enabled=False))


@pytest.fixture
def session(app):
    with app.state.sessions() as session:
        yield session


@pytest.fixture
def world(session):
    """Two businesses. Every test can then prove they stay apart."""
    session.add_all([
        Organization(id=1, name="Lotus Studio"),
        Organization(id=2, name="Riverside Clinic"),
        User(id=1, email="owner@lotus.test", password_hash=PASSWORD_HASH),
        User(id=2, email="desk@lotus.test", password_hash=PASSWORD_HASH),
        User(id=3, email="host@lotus.test", password_hash=PASSWORD_HASH),
        User(id=4, email="owner@riverside.test", password_hash=PASSWORD_HASH),
    ])
    session.flush()
    session.add_all([
        Membership(org_id=1, user_id=1, role="owner"),
        Membership(org_id=1, user_id=2, role="receptionist"),
        Membership(org_id=1, user_id=3, role="host"),
        Membership(org_id=2, user_id=4, role="owner"),
        Guest(id=1, org_id=1, name="Asha Verma", phone="+12025550101"),
        Guest(id=2, org_id=1, name="Ravi Nair", phone="+12025550102"),
        Guest(id=3, org_id=1, name="Meera Das", phone="+12025550103"),
        Guest(id=9, org_id=2, name="Kabir Shah", phone="+12025550109"),
        Slot(id=1, org_id=1, name="Evening Yoga", capacity=2,
              price_paise=1_500_000, starts_on=date(2027, 1, 4)),
        Slot(id=9, org_id=2, name="Morning Physio", capacity=20,
              price_paise=1_800_000, starts_on=date(2027, 1, 4)),
    ])
    session.commit()


@pytest.fixture
def client(app, world):
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def as_user():
    def headers(user_id: int, org_id: int = 1) -> dict:
        return {"Authorization": f"Bearer {sign_token(user_id, org_id, SECRET)}"}
    return headers


OWNER = Actor(user_id=1, org_id=1, role="owner")
DESK = Actor(user_id=2, org_id=1, role="receptionist")
HOST = Actor(user_id=3, org_id=1, role="host")
# endregion


@pytest.fixture
def pg_sessions():
    """Real PostgreSQL, empty schema, one slot with exactly one seat."""
    engine = make_engine(os.environ["TEST_POSTGRES_URL"])
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    sessions = make_session_factory(engine)
    with sessions() as session:
        session.add_all([Organization(id=1, name="Race"),
                         User(id=2, email="d@x.test", password_hash="-")])
        session.flush()
        session.add(Slot(id=1, org_id=1, name="Tiny", capacity=1, price_paise=0,
                          starts_on=date(2027, 1, 4)))
        session.add_all(Guest(id=i, org_id=1, name=f"S{i}", phone=f"+120255501{i:02}")
                        for i in range(1, 9))
        session.commit()
    yield sessions
    engine.dispose()


logging.getLogger("httpx").setLevel(logging.WARNING)
