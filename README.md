# Shared BNPL Credit Registry on Kaspa

Buy-now-pay-later providers (Klarna, Oney, Alma…) each see only their own credits, so a person can
stack loans across providers. This project records every BNPL credit on the Kaspa blockchain
(testnet-10) under an anonymous ID, so any provider can check a person's **total** BNPL debt before
granting a new one. An AI computes a personal limit from income and expenses; a credit is accepted
only if `total + new amount ≤ limit`, with a clear explanation.

## Problem

A customer can take "pay in installments" credits from several providers **on the same day**, because none
of them sees what the others have already granted. The FICP (French credit-incident register) does not
cover this: it only lists repayment *incidents*. Over-indebtedness stays invisible until the first missed
payment. A national "positive" credit register was struck down by the Conseil constitutionnel in 2014
(decision 2014-690 DC) as a disproportionate privacy intrusion, so the fix cannot be a central database.

## Decision rules (validated)

1. FICP-registered → refused immediately, no computation.
2. Monthly remainder = median of all declared incomes − mean of all declared expenses (history on Kaspa + today).
3. Accepted if remainder ≥ (installments due next month on existing BNPL + new installment) × 1.10.
4. Declarations differing by > 15 % from the person's previous ones are flagged as incoherent (shown, not blocking).
5. AI (Claude) explains the decision and the alternatives; it never decides.

Full specification and team task split: [`docs/TASKS.md`](docs/TASKS.md).

## Status

- ✅ Registry v1: write/read payloads on testnet-10, local cache, retries (37 tests, 88 % coverage).
- 🚧 Registry v2 (per-person AES-256-GCM encryption), decision engine, AI explainer, Streamlit demo.
- 🔭 Roadmap: on-chain enforcement with a Kaspa covenant (`CreditLine`: a credit only passes if the rule
  holds, checked by the network itself) and a per-person UTXO so two simultaneous credits conflict.

## Structure

| Path | Role |
|---|---|
| `registry.py` | Kaspa read/write: `record_credit(anon_id, amount, provider)`, `get_total(anon_id)`, `compute_anon_id(...)` |
| `solvency.py` | AI limit + accept/reject decision (step 2) |
| `app.py` | Streamlit demo UI (step 3) |
| `profiles/` | Fake bank statements: `student.csv`, `employee.csv`, `overextended.csv` |
| `tests/` | pytest suite (network mocked) |

## Setup

```powershell
conda activate kaspa
pip install -r requirements.txt
copy .env.example .env   # then fill KASPA_PRIVATE_KEY and ANON_ID_SECRET
python registry.py address   # prints the registry address -> fund it with a testnet-10 faucet
python -m pytest --cov=registry
```

## Design choices

1. **Data in the transaction payload.** Each credit is a self-send transaction (registry address →
   itself) carrying a compact JSON payload (`app`, `v`, `id`, `amt`, `p`, `ts`, ~150 bytes). Self-send keeps
   the cost to the network fee only, and the payload is immutable and timestamped by the blockchain.
2. **Amounts in integer cents.** No floating-point rounding on financial data.
3. **Versioned, tagged payloads.** `app="bnpl-reg"` + `v=1` let readers ignore unrelated
   transactions and let the format evolve without breaking old records.
4. **Anonymous ID = HMAC-SHA256(secret, name|birth date|ID number).** A bare SHA-256 can be
   recomputed by anyone who knows a person's identity, then looked up on the public chain. A keyed
   hash with a consortium secret (held only by providers) prevents this. Inputs are normalized
   (case, accents, spaces) so the same person always gets the same ID. No personal data goes on-chain.
5. **Write with the SDK, read with the indexer.** The Kaspa node RPC only exposes *unspent* outputs,
   not an address's transaction history or payloads. We read history from the public Kaspa REST
   indexer (`api-tn10.kaspa.org`), keeping only accepted transactions.
6. **Local cache as a safety net.** Each recorded credit is also stored in `.registry_cache.json`, and
   merged with chain data by transaction id (no double counting). It covers indexer lag right after
   a write, and indexer outages during the demo.
7. **Public Resolver with retries.** The SDK `Resolver` picks a random public node. Some hang, so every
   call has a timeout and is retried on a fresh node.
8. **One registry key for the demo.** All providers write through a single funded wallet and the
   provider name is in the payload. In production each provider would sign with its own key.
9. **No secrets in code.** Keys come from `.env` (git-ignored); `.env.example` documents them.
10. **Testable by design.** The writer/reader are injected interfaces, so the tests run offline
    with fakes (37 tests, 88% coverage of `registry.py`).

## Known limitations

- Credits are only added: repayments and closures are not recorded yet (the total only grows).
- The amount is public on-chain (linked to a pseudonymous ID, not to a person).
- Reading depends on a public indexer; production would run its own Kaspa node + indexer.
- Anyone can write a payload with the registry tag; production should only trust records signed by
  known provider addresses.
