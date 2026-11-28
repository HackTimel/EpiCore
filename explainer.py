"""AI explanation of a credit decision (the AI explains, it never decides).

The decision is computed by solvency.py (transparent rules: creditworthiness assessment is "high-risk"
under the EU AI Act, and the consumer-credit directive grants a right to an explanation).
Claude only rewrites the computed figures in plain language. Only figures are sent: no name, no identity,
no anonymous ID, no competitor name. Any failure falls back to a deterministic template.
"""
from __future__ import annotations

import json
import logging
from typing import Optional

from models import CreditRequest, Decision, Reason, Status

logger = logging.getLogger(__name__)

MODEL = "claude-opus-5-5"
LANG_NAMES = {"fr": "French", "en": "English"}

SYSTEM_PROMPT = """You explain a "buy now, pay later" credit decision to the customer of a BNPL provider.
The decision was ALREADY made by a transparent rule engine; you receive its figures as JSON.

Rules:
- Never change, question or second-guess the decision. Never recommend a different outcome.
- Use only the figures given. Never invent, recompute or round numbers differently.
- Write 3 to 5 short sentences in the requested language, plain words, polite and neutral, no markdown.
- Refused for budget: explain that the monthly amount left after expenses does not cover what would be due
  next month (other installment plans + this new installment, including a 10% safety margin),
  then offer the alternatives given, if any.
- Accepted: say so and give the key figures (amount left per month vs amount due next month).
- If "incoherences" is not empty, mention factually that today's declaration differs from previous ones
  and that the median of all declarations was used. Never accuse the customer of lying.
- Reason "ficp": say the customer is registered in the Banque de France register of repayment incidents
  (FICP), so the request cannot be granted, and that they can contact the Banque de France about it.
  Give no other figure.
"""


def eur(cents: int, lang: str) -> str:
    sign = "-" if cents < 0 else ""
    euros, rest = divmod(abs(cents), 100)
    if lang == "fr":
        return f"{sign}{euros:,}".replace(",", " ") + f",{rest:02d} €"
    return f"{sign}€{euros:,}.{rest:02d}"


def _pct(value: float, lang: str) -> str:
    return f"{value:.1f}".replace(".", ",") + " %" if lang == "fr" else f"{value:.1f}%"


def build_facts(decision: Decision, request: CreditRequest, lang: str) -> dict:
    facts = {"language": LANG_NAMES.get(lang, "English"), "status": decision.status.value,
             "reason": decision.reason.value, "requested_amount": eur(request.amount_cents, lang),
             "installments": request.installments}
    if decision.reason == Reason.FICP:
        return facts
    facts.update({
        "new_monthly_installment": eur(decision.new_installment_cents, lang),
        "monthly_remainder": eur(decision.monthly_remainder_cents, lang),
        "existing_due_next_month": eur(decision.existing_due_next_month_cents, lang),
        "total_due_next_month_with_margin": eur(decision.required_cents, lang),
        "still_owed_on_existing_bnpl": eur(decision.outstanding_cents or 0, lang),
        "incoherences": [{"field": i.field, "declared_today": eur(i.declared_cents, lang),
                          "previous_median": eur(i.reference_cents, lang), "gap": _pct(i.gap_pct, lang)}
                         for i in decision.incoherences],
        "alternatives": [{"installments": a.installments, "max_amount": eur(a.amount_cents, lang)}
                         for a in decision.alternatives],
    })
    return facts


# ---------------------------------------------------------------- deterministic fallback

_TEXT = {
    "fr": {
        "ficp": "Votre demande de {amount} en {n} fois est refusée : vous êtes inscrit(e) au FICP, le fichier "
                "des incidents de remboursement de la Banque de France. Vous pouvez contacter la Banque de France "
                "pour connaître votre situation.",
        "ok": "Votre demande de {amount} en {n} fois ({inst} par mois) est acceptée. Après vos dépenses, il vous "
              "reste environ {rem} par mois, et le mois prochain vous devrez {due} au total, autres paiements en "
              "plusieurs fois et marge de sécurité de 10 % compris.",
        "ko": "Votre demande de {amount} en {n} fois est refusée. Après vos dépenses, il vous reste environ {rem} "
              "par mois, mais le mois prochain vous devriez payer {due} : {existing} pour vos autres paiements en "
              "plusieurs fois et {inst} pour ce nouvel achat, marge de sécurité de 10 % comprise.",
        "alt": " Nous pourrions accepter jusqu'à {options}.",
        "alt_item": "{amount} en {n} fois", "or": " ou ",
        "inc": " À noter : {field} déclaré(es) aujourd'hui ({declared}) diffère(nt) de {gap} de vos déclarations "
               "précédentes ({ref}) ; le calcul retient la médiane de toutes vos déclarations.",
        "income": "le salaire", "expenses": "les dépenses",
    },
    "en": {
        "ficp": "Your request for {amount} in {n} installments is declined: you are registered in the FICP, the "
                "Banque de France register of repayment incidents. You can contact the Banque de France about "
                "your situation.",
        "ok": "Your request for {amount} in {n} installments ({inst} per month) is approved. After your expenses "
              "you have about {rem} left each month, and next month you will owe {due} in total, including your "
              "other installment plans and a 10% safety margin.",
        "ko": "Your request for {amount} in {n} installments is declined. After your expenses you have about "
              "{rem} left each month, but next month you would owe {due}: {existing} for your other installment "
              "plans and {inst} for this purchase, including a 10% safety margin.",
        "alt": " We could approve up to {options}.",
        "alt_item": "{amount} in {n} installments", "or": " or ",
        "inc": " Note: the {field} you declared today ({declared}) differs by {gap} from your previous "
               "declarations ({ref}); the median of all your declarations was used.",
        "income": "income", "expenses": "expenses",
    },
}


def fallback_explanation(decision: Decision, request: CreditRequest, lang: str = "fr") -> str:
    t = _TEXT.get(lang, _TEXT["en"])
    amount = eur(request.amount_cents, lang)
    if decision.reason == Reason.FICP:
        return t["ficp"].format(amount=amount, n=request.installments)
    key = "ok" if decision.status == Status.ACCEPTED else "ko"
    text = t[key].format(amount=amount, n=request.installments, inst=eur(decision.new_installment_cents, lang),
                         rem=eur(decision.monthly_remainder_cents, lang), due=eur(decision.required_cents, lang),
                         existing=eur(decision.existing_due_next_month_cents, lang))
    if decision.alternatives:
        options = t["or"].join(t["alt_item"].format(amount=eur(a.amount_cents, lang), n=a.installments)
                               for a in decision.alternatives)
        text += t["alt"].format(options=options)
    for inc in decision.incoherences:
        text += t["inc"].format(field=t[inc.field], declared=eur(inc.declared_cents, lang),
                                gap=_pct(inc.gap_pct, lang), ref=eur(inc.reference_cents, lang))
    return text


# ---------------------------------------------------------------- Claude

def _default_client():
    try:
        import anthropic
        from dotenv import load_dotenv
        load_dotenv()
        return anthropic.Anthropic(timeout=20.0, max_retries=1)
    except Exception as exc:  # no SDK or no credentials: the fallback text is used
        logger.info("Claude unavailable: %r", exc)
        return None


def explain(decision: Decision, request: CreditRequest, lang: str = "fr", client=None) -> str:
    """Plain-language explanation. Never raises: falls back to the deterministic template."""
    fallback = fallback_explanation(decision, request, lang)
    client = client or _default_client()
    if client is None:
        return fallback
    try:
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=1024,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": json.dumps(build_facts(decision, request, lang),
                                                             ensure_ascii=False)}],
        )
    except Exception as exc:
        logger.warning("Claude call failed, using fallback text: %r", exc)
        return fallback
    if response.stop_reason == "refusal":
        return fallback
    text = "".join(b.text for b in response.content if b.type == "text").strip()
    return text or fallback
