import json
from types import SimpleNamespace

import pytest

from explainer import MODEL, build_facts, explain, fallback_explanation
from models import Alternative, CreditRequest, Decision, Incoherence, Reason, Status

REQUEST = CreditRequest("Oney", 60000, 3, 210000, 107400)
FICP = Decision(Status.REFUSED, Reason.FICP)
ACCEPTED = Decision(Status.ACCEPTED, Reason.OK, 245000, 130700, 114300, 7500, 12500, 22000, 22500)
REFUSED = Decision(
    Status.REFUSED, Reason.INSUFFICIENT_BUDGET, 150000, 107400, 42600, 27500, 20000, 52250, 55000,
    incoherences=(Incoherence("income", 210000, 150000, 40.0),),
    alternatives=(Alternative(3, 33681), Alternative(4, 44908)),
)


class FakeClient:
    """Mimics anthropic.Anthropic().beta.messages.create."""

    def __init__(self, text="Explained by Claude.", stop_reason="end_turn", error=None):
        self.calls = []
        self._response = SimpleNamespace(stop_reason=stop_reason,
                                         content=[SimpleNamespace(type="text", text=text)])
        self._error = error
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if self._error:
            raise self._error
        return self._response


# ---------- build_facts ----------

def test_facts_contain_numbers_only_no_personal_or_competitor_data():
    # Act
    facts = build_facts(REFUSED, REQUEST, "en")
    dumped = json.dumps(facts)
    # Assert
    assert facts["status"] == "refused" and facts["monthly_remainder"] == "€426.00"
    assert facts["total_due_next_month_with_margin"] == "€522.50"
    assert facts["alternatives"] == [{"installments": 3, "max_amount": "€336.81"},
                                     {"installments": 4, "max_amount": "€449.08"}]
    for forbidden in ("Oney", "Klarna", "Alma", "anon", "name", "birth"):
        assert forbidden not in dumped


def test_ficp_facts_have_no_budget_figures():
    facts = build_facts(FICP, REQUEST, "fr")
    assert facts["reason"] == "ficp" and "monthly_remainder" not in facts
    assert facts["requested_amount"] == "600,00 €"


# ---------- fallback ----------

@pytest.mark.parametrize("decision,lang,expected", [
    (FICP, "fr", "FICP"), (FICP, "en", "FICP"),
    (ACCEPTED, "fr", "acceptée"), (ACCEPTED, "en", "approved"),
    (REFUSED, "fr", "refusée"), (REFUSED, "en", "declined"),
])
def test_fallback_covers_every_outcome_in_both_languages(decision, lang, expected):
    assert expected in fallback_explanation(decision, REQUEST, lang)


def test_fallback_mentions_incoherence_and_alternatives():
    text = fallback_explanation(REFUSED, REQUEST, "en")
    assert "40.0%" in text and "€336.81" in text and "€449.08" in text


# ---------- explain ----------

def test_explain_uses_claude_with_facts_only():
    # Arrange
    client = FakeClient("Claude says no, kindly.")
    # Act
    text = explain(REFUSED, REQUEST, "en", client=client)
    # Assert
    assert text == "Claude says no, kindly."
    call = client.calls[0]
    assert call["model"] == MODEL and call["output_config"] == {"effort": "low"}
    assert json.loads(call["messages"][0]["content"]) == build_facts(REFUSED, REQUEST, "en")
    assert "never change" in call["system"].lower()


@pytest.mark.parametrize("client", [
    FakeClient(error=RuntimeError("network down")),
    FakeClient(stop_reason="refusal"),
    FakeClient(text="   "),
])
def test_explain_falls_back_on_any_problem(client):
    assert explain(ACCEPTED, REQUEST, "en", client=client) == fallback_explanation(ACCEPTED, REQUEST, "en")


def test_explain_falls_back_when_no_client_can_be_built(monkeypatch):
    import explainer
    monkeypatch.setattr(explainer, "_default_client", lambda: None)
    assert explain(FICP, REQUEST, "fr") == fallback_explanation(FICP, REQUEST, "fr")
