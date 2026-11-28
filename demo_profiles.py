"""Fictional demo customers (profiles/*.json): identity, past BNPL credits and today's request."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Optional

from models import CreditEntry, CreditRequest, Identity

DEFAULT_DIR = Path(__file__).parent / "profiles"


@dataclass(frozen=True)
class Profile:
    key: str
    label: str
    identity: Identity
    history: list[CreditEntry]
    demo_request: CreditRequest


def to_cents(value) -> int:
    try:
        cents = Decimal(str(value)) * 100
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid amount: {value!r}") from exc
    if value is None or cents != cents.to_integral_value():
        raise ValueError(f"Invalid amount: {value!r}")
    return int(cents)


def _entry(row: dict, today: date) -> CreditEntry:
    return CreditEntry(row["provider"], to_cents(row["amount_eur"]), int(row["installments"]),
                       today - timedelta(days=int(row["days_ago"])),
                       to_cents(row["declared_income_eur"]), to_cents(row["declared_expenses_eur"]))


def _request(row: dict) -> CreditRequest:
    return CreditRequest(row["provider"], to_cents(row["amount_eur"]), int(row["installments"]),
                         to_cents(row["declared_income_eur"]), to_cents(row["declared_expenses_eur"]))


def _load_one(path: Path, today: date) -> Profile:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return Profile(path.stem, raw["label"], Identity(**raw["identity"]),
                       [_entry(row, today) for row in raw["history"]], _request(raw["demo_request"]))
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid profile {path.name}: {exc!r}") from exc


def load_profiles(directory: Path | str = DEFAULT_DIR, today: Optional[date] = None) -> dict[str, Profile]:
    today = today or date.today()
    return {p.stem: _load_one(p, today) for p in sorted(Path(directory).glob("*.json"))}
