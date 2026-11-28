# Devpost submission text

Copy-paste into the Devpost fields. No secrets, no keys, no real personal data.

## Inspiration

Since 20 November 2026, "buy now, pay later" is legally consumer credit in France, and providers
must assess solvency. But none of them can see what a customer already owes at a competitor — the
FICP only lists repayment incidents, and open banking can't show a loan granted yesterday elsewhere
(its first instalment hasn't even been debited yet). France already tried a national "positive"
credit registry in the 2000s; it was struck down by the Conseil constitutionnel in 2014 as a
disproportionate privacy intrusion. We wanted to know whether a *neutral, unbrowsable* shared ledger
— one no provider and no government controls — could solve the same problem without repeating that
mistake.

## What it does

It's a shared BNPL credit registry built on Kaspa testnet-10. Every time a provider grants a
"pay-in-instalments" credit, it's recorded on-chain under a pseudonymous ID derived from the
customer's identity. Before granting a new credit, any provider can read that person's real,
cross-provider history from the chain. A transparent rule engine — not an opaque AI score — checks
the FICP first, then whether the customer's declared income minus expenses leaves enough room to
cover what they already owe next month, plus the new instalment, with a 10% safety margin. An AI
(Claude) then explains the decision in plain language and proposes the alternatives the engine
computed — it never makes the decision itself. The customer never touches Kaspa; they keep paying in
euros as usual.

## How we built it

- **Registry (`registry.py`)**: the Kaspa Python SDK builds a self-send transaction carrying a small
  JSON payload per credit. The Kaspa node RPC only exposes unspent outputs, not address history, so
  reads go through the public `api-tn10.kaspa.org` REST indexer, merged with a local JSON cache that
  covers indexer lag and outages during the demo. The anonymous ID is `HMAC-SHA256(consortium
  secret, name|birth date|ID number)` — a keyed hash, not a bare one, so nobody can precompute IDs
  for people they don't already know.
- **Rule engine (`solvency.py`)**: pure functions, no I/O, fully unit-tested — median income, mean
  expenses, real instalments due next month, a coherence check against each person's own declaration
  history.
- **Explainer**: calls Claude with only the engine's already-computed numbers (no identity, no raw
  history) and a system prompt that forbids it from changing or second-guessing the decision; falls
  back to a deterministic template if the API is unavailable.
- **Demo**: a Streamlit app wiring the above together with four fictional profiles (a student, an
  employee, an over-indebted customer, and one flagged at a simulated FICP).

## Challenges we ran into

- The Kaspa node RPC can't list an address's transaction history — only its current unspent outputs
  — which pushed us to add a REST-indexer read path and a local cache as a fallback for demo
  reliability.
- Designing an anonymous ID that's the *same* across every provider for one person, but useless to
  anyone trying to browse the registry without already knowing who they're looking for.
- Keeping the AI strictly advisory: the EU AI Act treats solvency scoring as high-risk, so the
  architecture had to make it structurally impossible for the AI to decide, not just a prompt
  instruction.
- Time: with a single afternoon, we had to sequence a testable registry first, then the rule engine
  and explainer in parallel, and leave on-chain enforcement (a covenant that *rejects* an
  over-limit credit, instead of just logging it) as a scoped next step rather than attempting it
  under time pressure.

## Accomplishments that we're proud of

- A registry that actually writes and reads real transactions on Kaspa testnet-10, with 37 tests and
  88% coverage — not a mockup.
- An anonymous-ID scheme that directly answers the 2014 constitutional objection: the registry is
  shared, but nobody can browse it.
- A decision engine kept deliberately boring and auditable — every number in the final explanation
  traces back to a documented rule, nothing is "the model decided."

## What's next

- Per-person encryption of each entry (AES-256-GCM, key derived from identity) so even a full copy
  of the chain's payloads is unreadable without the person re-presenting their identity.
- A Kaspa covenant that enforces the limit on L1 — a credit transaction simply can't be built if it
  would exceed it — instead of only logging history for a Python rule engine to check.
- A per-person UTXO "credit token" that every new credit must spend, so two providers granting
  credit to the same person at the same instant conflict on-chain (a double-spend GHOSTDAG can only
  resolve one way) instead of silently both succeeding.
- A zero-knowledge proof that "total debt < limit" without revealing the underlying credits, to
  reduce what's observable even further.
- Real per-provider keys and an allow-list of registered provider addresses, instead of one shared
  demo wallet.
