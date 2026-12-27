from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Header, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import schemas
from app.ai.follow_up import draft_follow_up
from app.db import session_scope
from app.errors import Conflict, Forbidden, Unauthenticated
from app.models import AuditLog, Booking, Guest, Membership, Slot, User
from app.pagination import page
from app.permissions import Actor
from app.security import hash_password, read_token, sign_token, verify_password
from app.services import audit, bookings, payments, visits
from app.services.exports import csv_lines

router = APIRouter(prefix="/api")

# Verified against when the email is unknown, so both paths take equal time.
DUMMY_HASH = hash_password("no such user")


# region: deps
def get_session(request: Request):
    yield from session_scope(request.app.state.sessions)


Db = Annotated[Session, Depends(get_session, scope="function")]


def current_actor(request: Request, session: Db,
                  authorization: Annotated[str, Header()] = "",
                  cookie: Annotated[str, Cookie(alias="session")] = "") -> Actor:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer":
        check_same_site(request)  # browsers attach cookies by themselves
        token = cookie
    user_id, org_id = read_token(token, request.app.state.settings.session_secret)
    # Read the role on every request: a removed member loses access at once.
    role = session.scalar(
        select(Membership.role)
        .where(Membership.user_id == user_id, Membership.org_id == org_id)
    )
    if role is None:
        raise Unauthenticated("Sign in to continue.")
    return Actor(user_id=user_id, org_id=org_id, role=role)


Me = Annotated[Actor, Depends(current_actor)]
# endregion


# region: same-site
def check_same_site(request: Request) -> None:
    """Refuse a change that another website sent with our user's cookie."""
    if request.method in ("GET", "HEAD"):
        return
    origin = request.headers.get("origin", "")
    if origin.partition("://")[2] != request.headers.get("host"):
        raise Forbidden("This request did not come from Slotwise.")
# endregion


@router.post("/sessions")
def sign_in(data: schemas.SignIn, request: Request, response: Response,
            session: Db) -> dict:
    user = session.scalar(select(User).where(User.email == data.email.lower()))
    stored = user.password_hash if user else DUMMY_HASH
    matches = verify_password(data.password, stored)
    member = user and session.scalar(
        select(Membership.id)
        .where(Membership.user_id == user.id, Membership.org_id == data.org_id))
    if not (matches and member):
        raise Unauthenticated("Email or password is incorrect.")
    settings = request.app.state.settings
    token = sign_token(user.id, data.org_id, settings.session_secret)
    response.set_cookie("session", token, httponly=True, samesite="lax",
                        secure=settings.environment == "production")
    return {"token": token}


# region: guests
@router.get("/guests")
def list_guests(session: Db, me: Me, q: str = "", cursor: str | None = None,
                  limit: int = 25) -> schemas.GuestPage:
    me.require("guest.read")
    query = select(Guest).where(Guest.org_id == me.org_id)
    if q:
        query = query.where(Guest.name.icontains(q, autoescape=True))
    rows, next_cursor = page(session, query, Guest.id,
                             cursor=cursor, limit=limit)
    return schemas.GuestPage(items=rows, next_cursor=next_cursor)
# endregion


@router.post("/guests", status_code=201)
def create_guest(data: schemas.GuestIn, session: Db,
                   me: Me) -> schemas.GuestOut:
    me.require("guest.write")
    taken = session.scalar(select(Guest.id).where(
        Guest.org_id == me.org_id, Guest.phone == data.phone))
    if taken:
        raise Conflict("A guest with this phone number already exists.")
    guest = Guest(org_id=me.org_id, **data.model_dump())
    session.add(guest)
    session.flush()
    audit.record(session, me, "guest.created", "guest", guest.id)
    return guest


@router.get("/guests.csv")
def export_guests(session: Db, me: Me) -> StreamingResponse:
    me.require("report.export")
    rows = session.execute(
        select(Guest.id, Guest.name, Guest.phone)
        .where(Guest.org_id == me.org_id).order_by(Guest.id)).all()
    audit.record(session, me, "guests.exported", "organization", me.org_id,
                 rows=len(rows))
    stamp = datetime.now(UTC).strftime("%Y-%m-%d")
    return StreamingResponse(
        csv_lines(["id", "name", "phone"], rows), media_type="text/csv",
        headers={"Content-Disposition":
                 f'attachment; filename="guests-{stamp}.csv"'})


@router.get("/guests/missing")
def guests_missing_regulars(session: Db, me: Me) -> list[dict]:
    return visits.missing_regulars(session, me)


@router.post("/slots", status_code=201)
def create_slot(data: schemas.SlotIn, session: Db,
                 me: Me) -> schemas.SlotOut:
    me.require("slot.write")
    slot = Slot(org_id=me.org_id, **data.model_dump())
    session.add(slot)
    session.flush()
    audit.record(session, me, "slot.created", "slot", slot.id)
    return slot


@router.get("/slots")
def list_slots(session: Db, me: Me) -> list[schemas.SlotOut]:
    me.require("guest.read")
    return list(session.scalars(
        select(Slot).where(Slot.org_id == me.org_id)
        .order_by(Slot.starts_on.desc(), Slot.id).limit(100)))


@router.get("/slots/{slot_id}/roster")
def roster(slot_id: int, session: Db, me: Me) -> list[schemas.RosterRow]:
    me.require("guest.read")
    rows = session.execute(
        select(Booking.id, Guest.name)
        .join(Guest, Guest.id == Booking.guest_id)
        .where(Booking.slot_id == slot_id, Booking.org_id == me.org_id,
               Booking.status == "active")
        .order_by(Guest.name))
    return [schemas.RosterRow(booking_id=r.id, name=r.name) for r in rows]


# region: book-route
@router.post("/slots/{slot_id}/bookings", status_code=201)
def book(slot_id: int, data: schemas.BookingIn, session: Db,
          me: Me) -> schemas.BookingOut:
    return bookings.book_place(
        session, me, slot_id=slot_id, guest_id=data.guest_id)
# endregion


@router.put("/slots/{slot_id}/visits")
def mark(slot_id: int, data: schemas.CheckIn, session: Db, me: Me) -> dict:
    saved = visits.check_in(
        session, me, slot_id=slot_id, held_on=data.held_on, marks=data.marks)
    return {"saved": saved}


# region: payment-route
@router.post("/bookings/{booking_id}/payments", status_code=201)
def pay(booking_id: int, data: schemas.PaymentIn, session: Db, me: Me,
        idempotency_key: Annotated[str, Header(min_length=8, max_length=80)],
        ) -> schemas.PaymentOut:
    return payments.record_payment(
        session, me, booking_id=booking_id, amount_paise=data.amount_paise,
        method=data.method, key=idempotency_key)
# endregion


# region: note-route
@router.post("/bookings/{booking_id}/follow-up")
def follow_up(booking_id: int, request: Request, session: Db,
                  me: Me) -> dict:
    """Return a draft. A person reads it, edits it and sends it."""
    facts = visits.visit_facts(session, me, booking_id)
    draft, source = draft_follow_up(request.app.state.llm, facts)
    return {"text": draft.text, "needs_call": draft.needs_call, "source": source}
# endregion


@router.get("/audit")
def audit_trail(session: Db, me: Me, limit: int = 50) -> list[dict]:
    me.require("member.write")
    rows = session.scalars(
        select(AuditLog).where(AuditLog.org_id == me.org_id)
        .order_by(AuditLog.id.desc()).limit(min(limit, 200)))
    return [{"action": r.action, "actor_id": r.actor_id, "entity": r.entity,
             "entity_id": r.entity_id, "detail": r.detail,
             "at": r.created_at.isoformat()} for r in rows]
