"""Create the tables and the first owner on a new server. Run once:
python -m app.setup "Lotus Studio" owner@example.com"""
import sys
from getpass import getpass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import Base, make_engine, make_session_factory
from app.models import Membership, Organization, User
from app.security import hash_password


def first_owner(session: Session, business: str, email: str, password: str) -> None:
    if session.scalar(select(Organization.id).limit(1)):
        raise SystemExit("This database is already in use. Nothing was changed.")
    if len(password) < 12:
        raise SystemExit("Use at least 12 characters.")
    organization = Organization(name=business)
    user = User(email=email.lower(), password_hash=hash_password(password))
    session.add_all([organization, user])
    session.flush()
    session.add(Membership(org_id=organization.id, user_id=user.id, role="owner"))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    engine = make_engine(Settings.from_env().database_url)
    Base.metadata.create_all(engine)
    with make_session_factory(engine).begin() as session:
        first_owner(session, *sys.argv[1:], getpass("Password for the owner: "))
    print("Ready. Sign in as", sys.argv[2])
