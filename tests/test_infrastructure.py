from datetime import timedelta

import pytest
from sqlalchemy import select

from app.config import Settings
from app.db import Base, make_engine, make_session_factory
from app.errors import Invalid, Unauthenticated
from app.jobs import MAX_ATTEMPTS, run_due_jobs
from app.models import Membership, OutboxMessage, User, now
from app.security import hash_password, read_token, sign_token, verify_password
from app.services.uploads import MAX_BYTES, check_upload
from app.setup import first_owner
from app.webhooks import verify_signature


def test_production_refuses_weak_secrets():
    with pytest.raises(RuntimeError):
        Settings("production", "sqlite://", "dev-only-secret", "x" * 40,
                 False).check()


def test_passwords_are_salted_and_checked():
    one, two = hash_password("s3cret"), hash_password("s3cret")
    assert one != two
    assert verify_password("s3cret", one) and not verify_password("S3cret", one)


def test_tokens_expire_and_cannot_be_edited():
    assert read_token(sign_token(5, 1, "k"), "k") == (5, 1)
    with pytest.raises(Unauthenticated):
        read_token(sign_token(5, 1, "k", ttl=-1), "k")
    with pytest.raises(Unauthenticated):
        read_token(sign_token(5, 1, "k").replace("5.1.", "1.1.", 1), "k")


# region: jobs
def test_failed_job_waits_then_retries_then_dies(session):
    session.add(OutboxMessage(kind="email.welcome", payload={}))
    session.commit()

    def broken(_payload):
        raise ConnectionError("mail server is down")

    clock = now()
    for _ in range(MAX_ATTEMPTS):
        assert run_due_jobs(session, {"email.welcome": broken}, at=clock) == 1
        assert run_due_jobs(session, {"email.welcome": broken}, at=clock) == 0
        clock += timedelta(hours=1)
    message = session.query(OutboxMessage).one()
    assert (message.status, message.attempts) == ("dead", MAX_ATTEMPTS)
    assert "mail server is down" in message.last_error
# endregion


def test_uploads_trust_bytes_not_names():
    content_type, key = check_upload(b"%PDF-1.7 ...", org_id=3)
    assert content_type == "application/pdf"
    assert key.startswith("org/3/") and key.endswith(".pdf")
    with pytest.raises(Invalid):
        check_upload(b"<script>alert(1)</script>", org_id=3)
    with pytest.raises(Invalid):
        check_upload(b"%PDF-" + b"0" * MAX_BYTES, org_id=3)


# region: webhook
def test_webhook_signature():
    import hashlib
    import hmac
    body, stamp, secret = b'{"id": 1}', "1000", "shh"
    good = hmac.new(b"shh", b"1000." + body, hashlib.sha256).hexdigest()
    verify_signature(body, stamp, good, secret, clock=lambda: 1100)
    for sent_body, signature, time in [
        (b'{"id": 2}', good, 1100),   # body changed
        (body, "0" * 64, 1100),       # forged
        (body, good, 2000),           # replayed too late
    ]:
        with pytest.raises(Unauthenticated):
            verify_signature(sent_body, stamp, signature, secret,
                             clock=lambda now=time: now)
# endregion


def test_first_owner_is_created_once():
    engine = make_engine("sqlite://")
    Base.metadata.create_all(engine)
    sessions = make_session_factory(engine)
    with sessions.begin() as session:
        first_owner(session, "Lotus Studio", "Owner@Lotus.test", "a-long-password")
    with sessions() as session:
        assert session.scalar(select(User.email)) == "owner@lotus.test"
        assert session.scalar(select(Membership.role)) == "owner"
        with pytest.raises(SystemExit):
            first_owner(session, "Second", "x@y.test", "another-password")
