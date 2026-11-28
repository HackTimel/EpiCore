"""Streamlit demo: a BNPL provider checks a customer against the shared Kaspa registry.

Run:  streamlit run app.py
"""
from __future__ import annotations

import json
import os
from datetime import date

import streamlit as st

from checkout import grant, run_check
from demo_profiles import load_profiles, to_cents
from explainer import eur
from models import CreditRequest, Status
from registry import OfflineWriter, record_credit
from solvency import installment_cents, outstanding_cents

EXPLORER = os.getenv("KASPA_EXPLORER_URL", "https://tn10.kaspa.stream/transactions/")
PROVIDERS = ["Klarna", "Oney", "Alma"]

st.set_page_config(page_title="Kaspa BNPL Registry", page_icon="🧾", layout="wide")


@st.cache_data
def profiles():
    return load_profiles()


def tx_link(txid: str) -> str:
    return f"`{txid}` (local cache)" if txid.startswith("offline-") else f"[{txid[:16]}…]({EXPLORER}{txid})"


def sidebar_request(profile) -> tuple[CreditRequest, str, bool]:
    st.sidebar.header("Checkout")
    r, k = profile.demo_request, profile.key
    provider = st.sidebar.selectbox("Provider", PROVIDERS, index=PROVIDERS.index(r.provider), key=f"p_{k}")
    amount = st.sidebar.number_input("Amount (€)", min_value=1.0, value=r.amount_cents / 100, step=10.0, key=f"a_{k}")
    installments = st.sidebar.radio("Installments", [3, 4], index=[3, 4].index(r.installments),
                                    horizontal=True, key=f"n_{k}")
    st.sidebar.caption("Declared by the customer today (editable: try lying!)")
    income = st.sidebar.number_input("Monthly income (€)", min_value=0.0, value=r.declared_income_cents / 100,
                                     step=50.0, key=f"i_{k}")
    expenses = st.sidebar.number_input("Monthly expenses, excl. BNPL (€)", min_value=0.0,
                                       value=r.declared_expenses_cents / 100, step=50.0, key=f"e_{k}")
    lang = st.sidebar.radio("Explanation language", ["en", "fr"], horizontal=True)
    offline = st.sidebar.toggle("Offline mode (no testnet KAS)", value=True,
                                help="Records go to the local cache instead of a Kaspa transaction.")
    request = CreditRequest(provider, to_cents(f"{amount:.2f}"), int(installments),
                            to_cents(f"{income:.2f}"), to_cents(f"{expenses:.2f}"))
    return request, lang, offline


def show_history(result, today: date) -> None:
    st.subheader("2 · Shared registry on Kaspa")
    st.caption(f"Anonymous ID: `{result.anon_id[:16]}…` — records decrypted with a key derived from the "
               "customer's identity (never stored).")
    if not result.history:
        st.info("No BNPL credit recorded for this person.")
        return
    st.table([{"Provider": e.provider, "Amount": eur(e.amount_cents, "en"), "Plan": f"{e.installments}x",
               "Granted": e.granted_on.isoformat(),
               "Monthly": eur(installment_cents(e.amount_cents, e.installments), "en"),
               "Still owed": eur(outstanding_cents([e], today), "en"),
               "Declared income": eur(e.declared_income_cents, "en")} for e in result.history])
    st.markdown(" · ".join(tx_link(e.txid) for e in result.history if e.txid))


def show_computation(d) -> None:
    st.subheader("3 · Budget check (transparent rule)")
    cols = st.columns(4)
    cols[0].metric("Median declared income", eur(d.median_income_cents, "en"))
    cols[1].metric("Mean declared expenses", eur(d.mean_expenses_cents, "en"))
    cols[2].metric("Left per month", eur(d.monthly_remainder_cents, "en"))
    cols[3].metric("Due next month +10%", eur(d.required_cents, "en"),
                   help=f"{eur(d.existing_due_next_month_cents, 'en')} other BNPL + "
                        f"{eur(d.new_installment_cents, 'en')} new installment, ×1.10")
    for inc in d.incoherences:
        st.warning(f"⚠️ Incoherent declaration: {inc.field} declared today {eur(inc.declared_cents, 'en')} vs "
                   f"median of previous declarations {eur(inc.reference_cents, 'en')} ({inc.gap_pct:.1f}% gap). "
                   "The median is used.")


def show_decision(result) -> None:
    d = result.decision
    st.subheader("4 · Decision")
    (st.success if d.status == Status.ACCEPTED else st.error)(f"**{d.status.value.upper()}**")
    st.markdown(f"🤖 {result.explanation}")
    with st.expander("What the blockchain sees (public data)"):
        st.caption("Only an anonymous ID and ciphertext: no name, no amount, no provider.")
        for raw in result.raw_records:
            st.code(json.dumps(json.loads(bytes.fromhex(raw.payload_hex)), indent=1), language="json")


def main() -> None:
    st.title("🧾 Shared BNPL Credit Registry on Kaspa")
    st.caption("Competing providers record every BNPL credit on Kaspa, encrypted. Rules decide, AI explains.")
    all_profiles = profiles()
    key = st.sidebar.selectbox("Customer", list(all_profiles), format_func=lambda k: all_profiles[k].label)
    profile = all_profiles[key]
    request, lang, offline = sidebar_request(profile)
    today = date.today()

    if st.sidebar.button("Check request", type="primary", use_container_width=True):
        with st.spinner("Checking FICP, reading Kaspa, computing…"):
            st.session_state["result"] = (key, request, run_check(profile.identity, request, today, lang))
        st.session_state.pop("txid", None)

    stored = st.session_state.get("result")
    if not stored or stored[0] != key or stored[1] != request:
        st.info("Pick a customer, adjust the request and click **Check request**.")
        return
    result = stored[2]
    st.subheader("1 · FICP (Banque de France)")
    if result.decision.reason.value == "ficp":
        st.error("Registered in the FICP → refused, no further computation.")
    else:
        st.success("Not registered.")
        show_history(result, today)
        show_computation(result.decision)
    show_decision(result)

    if result.decision.status == Status.ACCEPTED and "txid" not in st.session_state:
        if st.button("Record credit on Kaspa", type="primary"):
            writer = OfflineWriter() if offline else None
            with st.spinner("Encrypting and submitting the transaction…"):
                try:
                    st.session_state["txid"] = grant(profile.identity, request, today,
                                                     record=lambda i, e: record_credit(i, e, writer=writer))
                except Exception as exc:  # keep the demo alive on network trouble
                    st.error(f"Could not record the credit: {exc}")
            st.rerun()
    if "txid" in st.session_state:
        st.success(f"✅ Recorded: {tx_link(st.session_state['txid'])}")


main()
