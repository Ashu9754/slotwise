from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    """Unknown fields are an error, so typos and probing both surface."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SignIn(Strict):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=200)
    org_id: int


class GuestIn(Strict):
    name: str = Field(min_length=1, max_length=120)
    phone: str = Field(pattern=r"^\+[1-9]\d{7,14}$")


class GuestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    phone: str


class GuestPage(BaseModel):
    items: list[GuestOut]
    next_cursor: str | None


class SlotIn(Strict):
    name: str = Field(min_length=1, max_length=120)
    starts_on: date
    capacity: int = Field(gt=0, le=500)
    price_paise: int = Field(ge=0)


class SlotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    starts_on: date
    capacity: int
    price_paise: int


class RosterRow(BaseModel):
    booking_id: int
    name: str


class BookingIn(Strict):
    guest_id: int


class BookingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    slot_id: int
    guest_id: int
    status: str


class CheckIn(Strict):
    held_on: date
    marks: dict[int, Literal["arrived", "late", "missed"]]


class PaymentIn(Strict):
    amount_paise: int = Field(gt=0)
    method: Literal["cash", "upi", "card", "bank"]


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    booking_id: int
    amount_paise: int
    method: str
