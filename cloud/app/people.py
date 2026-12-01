"""People. One phone number is one person with one role: passenger or guardian."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import Person

PASSENGER = "passenger"
GUARDIAN = "guardian"
ROLES = (PASSENGER, GUARDIAN)


def get_person(db: Session, person_id: str) -> Person | None:
    ident = str(person_id or "").strip()
    if not ident:
        return None
    return db.get(Person, ident)


def ensure_person(db: Session, person_id: str, name: str = "", phone: str = "", push_token: str = "") -> Person:
    row = get_person(db, person_id)
    if row is None:
        row = Person(id=person_id, name=name or "", phone=phone or "", push_token=push_token or "")
        db.add(row)
        db.flush()
        return row
    if name and not row.name:
        row.name = name
    if phone and not row.phone:
        row.phone = phone
    if push_token:
        row.push_token = push_token
    return row


def normalize_phone(raw: str) -> str:
    """E.164. A bare 10-digit number gets the default country code."""
    text = str(raw or "").strip()
    digits = "".join(ch for ch in text if ch.isdigit())
    if text.startswith("00"):
        digits = digits[2:]
    elif not text.startswith("+"):
        country = "".join(ch for ch in str(settings.msg91_country or "91") if ch.isdigit()) or "91"
        if len(digits) == 11 and digits.startswith("0"):
            digits = digits[1:]
        if len(digits) == 10:
            digits = country + digits
    if not 10 <= len(digits) <= 15:
        raise HTTPException(400, "enter a valid phone number")
    return "+" + digits


def find_by_phone(db: Session, phone: str) -> Person | None:
    """``phone`` is normalized. Stored phones are normalized at startup."""
    return db.scalars(select(Person).where(Person.phone == phone)).first()


def me_public(person: Person) -> dict:
    return {
        "personId": person.id,
        "name": person.name,
        "phone": person.phone,
        "role": person.role or "",
    }
