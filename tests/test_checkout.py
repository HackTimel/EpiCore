from datetime import date

from checkout import grant, run_check
from models import CreditEntry, CreditRequest, Identity, Reason, Status
from registry import RawRecord

TODAY = date(2026, 11, 28)
WHO = Identity("Tom Bernard", "1994-07-19", "TB9407192")
REQUEST = CreditRequest("Oney", 50000, 4, 245000, 131400)
PAST = CreditEntry("Alma", 30000, 4, date(2026, 11, 8), 245000, 130000, "tx1")


def deps(ficp=False, history=(PAST,), calls=None):
    calls = calls if calls is not None else []
    return dict(
        ficp=lambda identity: ficp,
        history=lambda identity: calls.append("history") or list(history),
        raw=lambda identity: [RawRecord("tx1", "7b7d")],
        explainer=lambda decision, request, lang: f"explained in {lang}",
        anon=lambda identity: "f" * 64,
    )


def test_full_check_reads_kaspa_decides_and_explains():
    # Act
    result = run_check(WHO, REQUEST, TODAY, "en", **deps())
    # Assert
    assert result.decision.status == Status.ACCEPTED
    assert result.history == [PAST] and result.raw_records[0].txid == "tx1"
    assert result.explanation == "explained in en" and result.anon_id == "f" * 64


def test_ficp_stops_before_reading_kaspa():
    calls = []
    result = run_check(WHO, REQUEST, TODAY, "fr", **deps(ficp=True, calls=calls))
    assert result.decision.reason == Reason.FICP
    assert calls == [] and result.history == []


def test_grant_records_the_request_dated_today():
    # Arrange
    recorded = []
    # Act
    txid = grant(WHO, REQUEST, TODAY, record=lambda identity, entry: recorded.append(entry) or "tx-new")
    # Assert
    assert txid == "tx-new"
    assert recorded == [CreditEntry("Oney", 50000, 4, TODAY, 245000, 131400)]
