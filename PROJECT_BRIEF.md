# Project brief — Build AI on Kaspa hackathon (EPITA, 28 Nov 2026)

Written from the planning discussion. Read this before coding. Deadline: **Devpost submission before 16:00** (GitHub repo + slides, no video). Pitch: 3 min + 2 min Q&A, in English.

## Judging (/100)
Technical understanding 30 · Kaspa relevance 20 (Kaspa must be essential, not swappable) · Usefulness 20 · No AI slop 10 · Deployment/progress 10 (live demo not required) · Pitch 10.

## Problem
Since 20 Nov 2026 (EU directive 2023/2225, French ordinance 2025-880), "buy now, pay later" (3x/4x payments) is legally consumer credit in France: providers (Klarna, Oney, Alma…) must assess solvency (income, expenses) and may check the FICP.
But no provider can see a customer's BNPL credits at competitors. The FICP only lists repayment *incidents*. A national "positive" credit registry was struck down by the Conseil constitutionnel on 13 March 2014 as a disproportionate privacy intrusion. So providers rely on what the customer declares → loans to people who can't repay → provider losses + over-indebtedness (especially young people).

**Question:** how can lenders see a customer's real total BNPL debt, without a central database that threatens privacy?

## Solution
A shared BNPL credit registry on Kaspa testnet-10.
1. **Registry on Kaspa**: each provider records each granted credit on-chain (anonymous ID, amount, provider, date). Nobody owns the registry.
2. **AI solvency**: computes a personal limit from the customer's income/expenses (fake bank statements), reads the current total from Kaspa, decides accept/refuse **with a clear explanation** (the directive gives a right to an explanation for automated decisions).
3. **Rule**: accept only if total on Kaspa + new amount ≤ AI limit.
4. **Customer never touches Kaspa**: pays in euros by card as usual; providers use Kaspa in the background and pay the tiny fees.

## Decisions already made
- Language: Python, conda env `kaspa` (SDK `kaspa` 2.1.0), network **testnet-10**.
- **Read path: REST API + local cache.** Write with the SDK; read back via public api-tn10.kaspa.org indexer (decode payloads); keep a local JSON copy as fallback for the demo.
- **Wallets: one registry key** in `.env` (never committed; `.env` in `.gitignore`). Provider name goes in the payload. (Production: one key per provider — say so in the pitch.)
- **Anonymous ID: HMAC-SHA256(name + birth date + ID number, consortium secret from .env).** Same ID across providers, outsiders can't brute-force it.
- **Tests: focused pytest** on pure logic (anon ID, payload encode/decode, summing, filtering invalid payloads), network mocked.
- Registry wallet address: `kaspatest:qpurvqevku39r0uvcztp0qfu0cetxhg7yvnju20xqmvp965s7zkeqhjt7k2ya` (key generated into `.env` on 28 Nov; needs testnet-10 faucet funds before live writes).

## Planned files
- `registry.py` — `record_credit(anon_id, amount, provider)`, `get_total(anon_id)`
- `solvency.py` — limit computation + decision + explanation
- `profiles/` — 2-3 fake customers as CSV bank statements (e.g. Léa, student, ~700 €/month, tight; Tom, employee, ~2200 €/month)
- `app.py` — Streamlit demo: pick customer, provider, amount → decision, explanation, link to tx on testnet explorer
- `tests/`, `README.md`, `.gitignore`, `.env.example`

## Plan
- ~13:45 registry (write + read + cache)
- ~14:30 solvency AI
- ~15:15 Streamlit demo
- 15:15–15:50 README, slides, push, Devpost

## Stretch goals (only if time)
- **Concurrent-credit demo (strongest Kaspa argument)**: the customer's running total is a single UTXO held by a covenant; each new credit must spend it. Two providers granting at the same moment = a double spend → GHOSTDAG accepts only one. Show two simultaneous requests, one fails.
- **Covenant (Argent)** that refuses any credit pushing the total above the limit.
- **ZK proof**: customer proves "total < limit" without revealing which credits (future work in pitch).

## Why Kaspa and not another chain (for the pitch)
- Shared registry between competitors must be **neutral**: with proof-of-work, nobody can buy control by holding tokens (unlike proof-of-stake chains such as Solana/Ethereum).
- **Fast enough for checkout** (10 blocks/s); other PoW chains with covenants are too slow.
- **Covenants** enforce the limit on L1; **atomic/ordered UTXO spending** blocks simultaneous over-borrowing; **ZK verification** on L1 answers the 2014 privacy objection.
- Known limits to acknowledge: payments stay in euros (Kaspa = registry, not payment rail); needs providers to participate; shared secret rotation if leaked.

## Working style
Explain each design choice briefly so the author can defend it to the jury. Keep it simple and demo-ready.
