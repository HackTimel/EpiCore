"""Checkout flow used by the demo UI: FICP -> Kaspa history -> rule engine -> AI explanation -> record."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Callable, Optional

from explainer import explain
from ficp import is_ficp_registered
from models import CreditEntry, CreditRequest, Decision, Identity
from registry import RawRecord, compute_anon_id, default_secret, get_history, get_raw_records, record_credit
from solvency import assess


@dataclass
class CheckResult:
    decision: Decision
    explanation: str
    anon_id: str
    history: list[CreditEntry] = field(default_factory=list)
    raw_records: list[RawRecord] = field(default_factory=list)


def run_check(identity: Identity, request: CreditRequest, today: date, lang: str, *,
              ficp: Callable = is_ficp_registered, history: Callable = get_history,
              raw: Callable = get_raw_records, explainer: Callable = explain,
              anon: Optional[Callable] = None) -> CheckResult:
    anon_id = (anon or (lambda i: compute_anon_id(i, default_secret())))(identity)
    if ficp(identity):
        # FICP first: no need to read the registry nor compute anything.
        decision = assess(request, [], is_ficp=True, today=today)
        return CheckResult(decision, explainer(decision, request, lang), anon_id)
    past = history(identity)
    decision = assess(request, past, is_ficp=False, today=today)
    return CheckResult(decision, explainer(decision, request, lang), anon_id, past, raw(identity))


def grant(identity: Identity, request: CreditRequest, today: date,
          record: Callable = record_credit) -> str:
    entry = CreditEntry(request.provider, request.amount_cents, request.installments, today,
                        request.declared_income_cents, request.declared_expenses_cents)
    return record(identity, entry)
