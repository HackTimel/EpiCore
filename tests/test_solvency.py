from datetime import date

import pytest

from models import Alternative, CreditEntry, CreditRequest, Reason, Status
from solvency import (
    add_months,
    assess,
    detect_incoherences,
    due_next_month_cents,
    installment_cents,
    outstanding_cents,
)

TODAY = date(2026, 11, 28)


def entry(amount, n, granted_on, income=150000, expenses=107400, provider="Klarna"):
    return CreditEntry(provider, amount, n, granted_on, income, expenses, txid=f"tx-{provider}-{granted_on}")


def request(amount, n, income, expenses, provider="Oney"):
    return CreditRequest(provider, amount, n, income, expenses)


# ---------- add_months / installment_cents ----------

@pytest.mark.parametrize("start,k,expected", [
    (date(2026, 1, 31), 1, date(2026, 2, 28)),   # clamp to month end
    (date(2028, 1, 31), 1, date(2028, 2, 29)),   # leap year
    (date(2026, 12, 15), 1, date(2027, 1, 15)),  # year rollover
    (date(2026, 11, 3), 2, date(2027, 1, 3)),
    (date(2026, 5, 10), 0, date(2026, 5, 10)),
])
def test_add_months(start, k, expected):
    assert add_months(start, k) == expected


@pytest.mark.parametrize("amount,n,expected", [(12000, 3, 4000), (10000, 3, 3334), (30000, 4, 7500)])
def test_installment_rounds_up(amount, n, expected):
    assert installment_cents(amount, n) == expected


# ---------- due next month / outstanding ----------

def test_credit_granted_today_counts_its_second_installment():
    assert due_next_month_cents([entry(12000, 3, TODAY)], TODAY) == 4000


def test_installment_due_today_is_not_next_month():
    # granted one month ago: installment 1 is due today (already paid), installment 2 is next month
    assert due_next_month_cents([entry(12000, 3, date(2026, 10, 28))], TODAY) == 4000


def test_fully_repaid_credit_owes_nothing():
    old = entry(12000, 3, date(2026, 6, 1))
    assert due_next_month_cents([old], TODAY) == 0
    assert outstanding_cents([old], TODAY) == 0


def test_outstanding_counts_all_future_installments():
    # 3x granted today: installments 1 and 2 are still owed
    assert outstanding_cents([entry(12000, 3, TODAY)], TODAY) == 8000


# ---------- incoherences ----------

def test_no_incoherence_without_history():
    assert detect_incoherences(request(60000, 3, 999999, 1), []) == ()


def test_incoherence_threshold_is_strictly_above_15_percent():
    history = [entry(10000, 3, TODAY, income=100000, expenses=50000)]
    assert detect_incoherences(request(10000, 3, 115000, 50000), history) == ()
    found = detect_incoherences(request(10000, 3, 116000, 30000), history)
    assert [(i.field, i.gap_pct) for i in found] == [("income", 16.0), ("expenses", 40.0)]


# ---------- assess: rules ----------

def test_ficp_refuses_without_any_computation():
    decision = assess(request(1000, 3, 500000, 0), [], is_ficp=True, today=TODAY)
    assert (decision.status, decision.reason) == (Status.REFUSED, Reason.FICP)
    assert decision.monthly_remainder_cents is None and decision.alternatives == ()


def test_exact_threshold_is_accepted_one_cent_more_is_refused():
    # remainder 11000; 30000 in 3x -> 10000/month -> required 11000
    accepted = assess(request(30000, 3, 11000, 0), [], False, TODAY)
    refused = assess(request(30003, 3, 11000, 0), [], False, TODAY)
    assert accepted.status == Status.ACCEPTED and accepted.required_cents == 11000
    assert refused.status == Status.REFUSED and refused.required_cents == 11002


def test_median_neutralises_a_single_inflated_income():
    history = [entry(1000, 3, date(2026, 1, 1), income=150000), entry(1000, 3, date(2026, 2, 1), income=150000)]
    decision = assess(request(1000, 3, 900000, 107400), history, False, TODAY)
    assert decision.median_income_cents == 150000


def test_negative_remainder_is_refused_without_alternatives():
    decision = assess(request(3000, 3, 50000, 60000), [], False, TODAY)
    assert decision.status == Status.REFUSED and decision.monthly_remainder_cents == -10000
    assert decision.alternatives == ()


@pytest.mark.parametrize("bad", [
    request(0, 3, 1, 1), request(1000, 2, 1, 1), request(1000, 5, 1, 1), request(1000, 3, -1, 1),
])
def test_invalid_request_raises(bad):
    with pytest.raises(ValueError):
        assess(bad, [], False, TODAY)


# ---------- assess: demo scenarios (acceptance tests) ----------

def test_employee_tom_is_accepted():
    history = [entry(30000, 4, date(2026, 11, 8), income=245000, expenses=130000, provider="Alma")]
    decision = assess(request(50000, 4, 245000, 131400), history, False, TODAY)
    assert decision.status == Status.ACCEPTED
    assert (decision.monthly_remainder_cents, decision.existing_due_next_month_cents,
            decision.new_installment_cents, decision.required_cents) == (114300, 7500, 12500, 22000)
    assert decision.incoherences == ()


def test_overextended_karim_is_refused_with_incoherence_and_exact_alternatives():
    history = [entry(26700, 3, date(2026, 11, 3), provider="Klarna"),
               entry(36000, 3, date(2026, 11, 13), provider="Oney"),
               entry(19800, 3, date(2026, 11, 23), provider="Alma")]
    decision = assess(request(60000, 3, 210000, 107400), history, False, TODAY)
    assert (decision.status, decision.reason) == (Status.REFUSED, Reason.INSUFFICIENT_BUDGET)
    assert (decision.median_income_cents, decision.monthly_remainder_cents) == (150000, 42600)
    assert (decision.existing_due_next_month_cents, decision.required_cents) == (27500, 52250)
    assert [(i.field, i.gap_pct) for i in decision.incoherences] == [("income", 40.0)]
    assert decision.alternatives == (Alternative(3, 33681), Alternative(4, 44908))


def test_alternative_bounds_are_exact():
    history = [entry(26700, 3, date(2026, 11, 3)), entry(36000, 3, date(2026, 11, 13)),
               entry(19800, 3, date(2026, 11, 23))]
    at_max = assess(request(33681, 3, 150000, 107400), history, False, TODAY)
    above = assess(request(33682, 3, 150000, 107400), history, False, TODAY)
    assert at_max.status == Status.ACCEPTED and above.status == Status.REFUSED


def test_student_lea_small_purchase_accepted_big_one_refused():
    small = assess(request(12000, 3, 70000, 60000), [], False, TODAY)
    big = assess(request(45000, 3, 70000, 60000), [], False, TODAY)
    assert small.status == Status.ACCEPTED and small.required_cents == 4400
    assert big.status == Status.REFUSED
    assert big.alternatives == (Alternative(3, 27270), Alternative(4, 36360))
