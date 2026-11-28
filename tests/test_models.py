from dataclasses import FrozenInstanceError
from datetime import date

import pytest

from models import (
    Alternative,
    CreditEntry,
    CreditRequest,
    Decision,
    Identity,
    Incoherence,
    Reason,
    Status,
)


def test_credit_entry_is_immutable_and_txid_optional():
    # Arrange
    entry = CreditEntry("Alma", 30000, 4, date(2026, 11, 8), 245000, 130000)
    # Act / Assert
    assert entry.txid is None
    with pytest.raises(FrozenInstanceError):
        entry.amount_cents = 1


def test_enums_serialize_as_plain_strings():
    assert Status.ACCEPTED == "accepted" and Status.REFUSED == "refused"
    assert {r.value for r in Reason} == {"ok", "ficp", "insufficient_budget"}


def test_ficp_decision_needs_only_status_and_reason():
    decision = Decision(Status.REFUSED, Reason.FICP)
    assert decision.monthly_remainder_cents is None
    assert decision.incoherences == () and decision.alternatives == ()


def test_full_decision_holds_incoherences_and_alternatives():
    # Arrange
    incoherence = Incoherence("income", 210000, 150000, 40.0)
    alternative = Alternative(4, 44800)
    # Act
    decision = Decision(
        Status.REFUSED, Reason.INSUFFICIENT_BUDGET,
        median_income_cents=150000, mean_expenses_cents=107400, monthly_remainder_cents=42600,
        existing_due_next_month_cents=27500, new_installment_cents=20000, required_cents=52250,
        outstanding_cents=55000, incoherences=(incoherence,), alternatives=(alternative,),
    )
    # Assert
    assert decision.incoherences[0].field == "income"
    assert decision.alternatives[0].installments == 4


def test_identity_and_request_are_plain_value_objects():
    assert Identity("Léa Martin", "2005-03-02", "AB123") == Identity("Léa Martin", "2005-03-02", "AB123")
    assert CreditRequest("Oney", 60000, 3, 210000, 107400).installments == 3
