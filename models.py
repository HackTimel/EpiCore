"""Shared data contract between registry, solvency, explainer and app.

Do not change field names or types without telling the whole team (see docs/TASKS.md).
All money amounts are integer cents.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Optional


@dataclass(frozen=True)
class Identity:
    full_name: str
    birth_date: str        # "YYYY-MM-DD"
    id_number: str         # identity document number


@dataclass(frozen=True)
class CreditEntry:
    """One registry record on Kaspa, once decrypted."""
    provider: str
    amount_cents: int
    installments: int      # 3 or 4
    granted_on: date       # first installment is paid on this day
    declared_income_cents: int    # monthly income declared for this request
    declared_expenses_cents: int  # monthly expenses declared, BNPL excluded
    txid: Optional[str] = None


@dataclass(frozen=True)
class CreditRequest:
    """The request being assessed."""
    provider: str
    amount_cents: int
    installments: int
    declared_income_cents: int
    declared_expenses_cents: int


class Status(str, Enum):
    ACCEPTED = "accepted"
    REFUSED = "refused"


class Reason(str, Enum):
    OK = "ok"
    FICP = "ficp"
    INSUFFICIENT_BUDGET = "insufficient_budget"


@dataclass(frozen=True)
class Incoherence:
    field: str             # "income" or "expenses"
    declared_cents: int    # value declared today
    reference_cents: int   # median of previous declarations
    gap_pct: float         # e.g. 83.3


@dataclass(frozen=True)
class Alternative:
    installments: int
    amount_cents: int      # amount that would be accepted with this number of installments


@dataclass(frozen=True)
class Decision:
    status: Status
    reason: Reason
    median_income_cents: Optional[int] = None       # None when refused for FICP
    mean_expenses_cents: Optional[int] = None
    monthly_remainder_cents: Optional[int] = None
    existing_due_next_month_cents: Optional[int] = None
    new_installment_cents: Optional[int] = None
    required_cents: Optional[int] = None            # (existing + new) * 1.10, rounded up
    outstanding_cents: Optional[int] = None         # total still owed on existing BNPL
    incoherences: tuple[Incoherence, ...] = ()
    alternatives: tuple[Alternative, ...] = ()
