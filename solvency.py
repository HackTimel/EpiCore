"""Decision engine: pure, deterministic rules (no I/O, no clock, no AI).

The AI never decides: it only explains the Decision produced here (see explainer.py).
Rules (validated, see docs/TASKS.md):
  1. FICP-registered -> refused, no computation.
  2. remainder = median(declared incomes) - mean(declared expenses), history + today.
  3. accepted if remainder >= (installments due next month + new installment) * 1.10.
  4. declarations > 15 % away from the median of previous ones are flagged (not blocking).
All amounts are integer cents; rounding always goes in the prudent direction.
"""
from __future__ import annotations

import calendar
from datetime import date
from statistics import median
from typing import Iterable

from models import (
    Alternative,
    CreditEntry,
    CreditRequest,
    Decision,
    Incoherence,
    Reason,
    Status,
)

SAFETY_MARGIN_PCT = 110          # due amounts must be covered with a 10 % margin
INCOHERENCE_THRESHOLD_PCT = 15.0
ALLOWED_INSTALLMENTS = (3, 4)


def add_months(d: date, k: int) -> date:
    years, month_index = divmod(d.month - 1 + k, 12)
    year, month = d.year + years, month_index + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def _ceil_div(numerator: int, denominator: int) -> int:
    return -(-numerator // denominator)


def installment_cents(amount_cents: int, installments: int) -> int:
    return _ceil_div(amount_cents, installments)


def _future_installments(entry: CreditEntry) -> Iterable[tuple[date, int]]:
    # Installment 0 is paid on the purchase day, so only 1..n-1 can still be owed.
    amount = installment_cents(entry.amount_cents, entry.installments)
    for k in range(1, entry.installments):
        yield add_months(entry.granted_on, k), amount


def due_next_month_cents(history: list[CreditEntry], today: date) -> int:
    window_end = add_months(today, 1)
    return sum(amount for e in history for due, amount in _future_installments(e)
               if today < due <= window_end)


def outstanding_cents(history: list[CreditEntry], today: date) -> int:
    return sum(amount for e in history for due, amount in _future_installments(e) if due > today)


def _incoherence(field: str, declared: int, previous: list[int]) -> Incoherence | None:
    if not previous:
        return None
    reference = int(median(previous))
    if reference == 0:
        return None
    gap = round(abs(declared - reference) / reference * 100, 1)
    return Incoherence(field, declared, reference, gap) if gap > INCOHERENCE_THRESHOLD_PCT else None


def detect_incoherences(request: CreditRequest, history: list[CreditEntry]) -> tuple[Incoherence, ...]:
    candidates = (
        _incoherence("income", request.declared_income_cents, [e.declared_income_cents for e in history]),
        _incoherence("expenses", request.declared_expenses_cents, [e.declared_expenses_cents for e in history]),
    )
    return tuple(c for c in candidates if c is not None)


def _validate(request: CreditRequest) -> None:
    if request.amount_cents <= 0:
        raise ValueError("amount must be positive")
    if request.installments not in ALLOWED_INSTALLMENTS:
        raise ValueError(f"installments must be one of {ALLOWED_INSTALLMENTS}")
    if request.declared_income_cents < 0 or request.declared_expenses_cents < 0:
        raise ValueError("declared income and expenses must be >= 0")


def _required(due_cents: int) -> int:
    return _ceil_div(due_cents * SAFETY_MARGIN_PCT, 100)


def _alternatives(remainder: int, existing_due: int) -> tuple[Alternative, ...]:
    # Largest new installment m with (existing + m) * 1.10 <= remainder, in exact integer arithmetic.
    max_installment = (remainder * 100) // SAFETY_MARGIN_PCT - existing_due
    if max_installment <= 0:
        return ()
    return tuple(Alternative(n, max_installment * n) for n in ALLOWED_INSTALLMENTS)


def assess(request: CreditRequest, history: list[CreditEntry], is_ficp: bool, today: date) -> Decision:
    _validate(request)
    if is_ficp:
        return Decision(Status.REFUSED, Reason.FICP)

    incomes = [e.declared_income_cents for e in history] + [request.declared_income_cents]
    expenses = [e.declared_expenses_cents for e in history] + [request.declared_expenses_cents]
    median_income = int(median(incomes))                 # floor: prudent
    mean_expenses = _ceil_div(sum(expenses), len(expenses))  # ceil: prudent
    remainder = median_income - mean_expenses

    existing = due_next_month_cents(history, today)
    new = installment_cents(request.amount_cents, request.installments)
    required = _required(existing + new)
    accepted = remainder >= required

    return Decision(
        status=Status.ACCEPTED if accepted else Status.REFUSED,
        reason=Reason.OK if accepted else Reason.INSUFFICIENT_BUDGET,
        median_income_cents=median_income,
        mean_expenses_cents=mean_expenses,
        monthly_remainder_cents=remainder,
        existing_due_next_month_cents=existing,
        new_installment_cents=new,
        required_cents=required,
        outstanding_cents=outstanding_cents(history, today),
        incoherences=detect_incoherences(request, history),
        alternatives=() if accepted else _alternatives(remainder, existing),
    )
