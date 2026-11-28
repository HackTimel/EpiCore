# Slide plan (8 slides)

Title + 3 bullets + suggested visual for each. Matches the timed script in
[`PITCH.md`](PITCH.md). A ready-to-use deck is at
[`../pitch/CreditLine-pitch.pptx`](../pitch/CreditLine-pitch.pptx).

## 1 — Title
- Shared BNPL Credit Registry on Kaspa
- Hackathon EPITA × Kaspa — Build AI on Kaspa
- Team names
- **Visual:** title card, Kaspa + EPITA/ESIEA logos, dark background.

## 2 — The problem
- BNPL became regulated consumer credit on 20 Nov 2026 — but providers lend blind to each other
- FICP only lists incidents; open banking can't see yesterday's loan elsewhere
- A national "positive" registry was struck down in 2014 for being too invasive
- **Visual:** three provider logos (Klarna/Oney/Alma-style) each with a "?" over the other two — nobody sees the rest.

## 3 — The solution
- A shared registry on Kaspa: every granted credit recorded under a pseudonymous ID
- A transparent rule engine decides — not an opaque score
- AI explains the decision in plain language; it never decides
- **Visual:** simple left-to-right flow — Customer → Provider → Kaspa → Decision (reuse the README architecture diagram, redrawn as a graphic).

## 4 — Why it has to be Kaspa
- Proof-of-work neutrality — no competitor can buy control, unlike proof-of-stake chains
- ~10 blocks/second — fast enough for checkout (Bitcoin: ~10 minutes)
- Covenants + UTXOs are the path to enforcing the rule on-chain, not just logging it
- **Visual:** small comparison table — Bitcoin / Ethereum-Solana / Kaspa — neutrality vs. speed, Kaspa is the only one with both.

## 5 — How it works, end to end
- Customer declares identity + income/expenses to a provider — never touches Kaspa
- Provider reads the person's full history from the chain before deciding
- FICP check → rule engine → AI explanation → (if accepted) new entry written back
- **Visual:** the architecture diagram from `README.md`, as a clean graphic.

## 6 — Privacy & responsible AI
- Anonymous ID = keyed hash — nobody can browse the registry without already knowing who they're looking for
- Per-person encryption is the next step (AES-256-GCM, key derived from identity)
- AI Act: solvency scoring is high-risk — the rule decides, Claude only explains, with a deterministic fallback
- **Visual:** two small icons — a locked file (can't browse) and a speech bubble (AI explains, doesn't decide).

## 7 — What's built right now
- Registry live on testnet-10: write + read, 37 tests, 88% coverage
- Rule engine, AI explainer, demo UI: in progress (show current screen/terminal)
- *(Update this slide right before presenting — show whatever is actually running.)*
- **Visual:** screenshot of the Streamlit app or a terminal running the test suite.

## 8 — Closing
- Who it's for: any BNPL provider lending blind to competitors' exposure
- Honest limits: a consistent lie across all providers isn't caught yet; same-instant double-grant isn't blocked yet (next: per-person UTXO token)
- Kaspa gives competitors a rule they can't cheat, without a database none of them should control
- **Visual:** single closing line on a dark slide, Kaspa logo.
