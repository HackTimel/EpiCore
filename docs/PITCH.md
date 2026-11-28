# Pitch script — 3 minutes + Q&A

English, for the jury. Read [`README.md`](../README.md) first for the full architecture; this is the
spoken version plus the questions we expect.

## Timed script (0:00–3:00)

**0:00–0:30 — The problem**
"Since the 20th of November, 'buy now, pay later' is legally consumer credit in France. Providers
like Klarna, Oney or Alma now have to check solvency — but none of them can see what a customer
already owes at a competitor. The FICP only lists repayment *incidents*, not current debt, and even
open banking doesn't help: a loan granted yesterday at another provider has no debited instalment
yet, so it's invisible in a bank statement. In 2014, France's constitutional court actually struck
down a national 'positive' credit file for being too invasive. So today, providers just trust what
the customer tells them — and people stack up debt that stays invisible until the first missed
payment."

**0:30–1:00 — The solution**
"We built a shared BNPL registry on Kaspa. Every time a provider grants a credit, it's recorded
on-chain under a pseudonymous ID. Before granting a new one, any provider reads that person's real
history from the chain — not from what the customer says. A rule engine checks: is this person
flagged at the FICP? If not, does their declared income, minus expenses, minus everything they
already owe next month, leave enough room — with a 10% safety margin? Only then is the credit
accepted."

**1:00–1:40 — Why Kaspa, specifically**
"This only works if the registry is neutral — competitors won't trust a database one of them
controls. That rules out proof-of-stake chains, where whoever holds the most tokens has the most
say. Kaspa's proof-of-work gives that neutrality. It also needs to be fast enough for a checkout —
Kaspa's blockDAG confirms around ten blocks per second, where Bitcoin's ten-minute blocks would make
this impractical. And Kaspa's covenant support is exactly what lets us take this further: our next
step is a per-person UTXO that every new credit must spend, so two providers granting credit to the
same person at the same instant literally conflict on-chain — the network resolves it, not a
server."

**1:40–2:10 — Privacy, and responsible AI**
"We're conscious we're building something close to what got struck down in 2014. The difference:
nobody can browse this registry. The ID is a keyed hash — you need to already know someone's
identity *and* a secret held only by providers to find their record, and we're moving to per-person
encryption next. And the decision itself is not an opaque AI score — it's a transparent rule. The AI,
Claude, only explains a decision the engine already made, in plain language, with the alternatives
it computed. If Claude is unavailable, a deterministic fallback explanation is always shown. That
matters: the EU AI Act treats solvency scoring as high-risk, and the credit directive gives a right
to an explanation — we designed for both from the start."

**2:10–2:40 — Where we are right now**
"Today, the registry itself is live and tested: writing and reading real payloads on Kaspa
testnet-10, 37 tests, 88% coverage. The rule engine, the AI explainer and the demo interface are the
pieces we're finishing this afternoon — [adjust this line live, to match what's actually on screen
at pitch time]."

**2:40–3:00 — Closing**
"We're not claiming this is finished. But the hard part — proving competitors can share a ledger
none of them controls, fast enough to matter, without rebuilding a privacy-invasive central file — is
the part Kaspa makes possible. Thank you."

*(Timings are a guide, not a script to recite word for word — trim the middle sections live if a
question is likely to cover the same ground.)*

## Anticipated questions

**1. Why not just a shared database or API between providers, instead of a blockchain?**
Because any database needs an owner, and competitors won't trust one of their rivals — or even a
neutral third party they all have to pay and audit — to run it honestly. A proof-of-work chain
removes that single point of control: nobody can quietly edit history or lock a competitor out.

**2. Why Kaspa and not Bitcoin, Ethereum, or Solana?**
Bitcoin has the same proof-of-work neutrality but confirms roughly every 10 minutes — too slow for a
checkout decision. Ethereum and Solana are proof-of-stake: whoever holds the most stake has the most
influence over the ledger, which reintroduces exactly the trust problem we're trying to remove among
competitors. Kaspa's blockDAG (GHOSTDAG) is the one we found that is both PoW-neutral and fast enough
(~10 blocks/second).

**3. Isn't this the same over-reach the Conseil constitutionnel rejected in 2014?**
The 2014 objection was that *anyone with access could browse everyone's credit history*. Here nobody
can: looking up a person requires already knowing their identity and a secret held only by
registered providers, and entries are moving to per-person encryption. It's a shared ledger that
confirms a specific, already-known person's debt — not a browsable national file.

**4. What stops someone from declaring the same false income to every provider?**
Nothing, today — that's an honest limitation. Our coherence check only catches a mismatch against
that *same* person's own past declarations on our registry, not against external truth like payslips
or open banking, which is future work.

**5. What happens on someone's very first request, with no history?**
The decision still runs — median/mean over just the one declared figure — but there's no past
declaration to compare it against, so the coherence check can't flag anything yet. That's disclosed
as a known limitation, not hidden.

**6. Does the AI ever override the rule, or decide anything?**
No. `solvency.py` computes the `Decision` — accepted or refused, with the exact numbers — before the
AI ever sees it. Claude's only input is that already-finished decision; its only output is a
plain-language explanation and the alternatives the engine computed. If it fails for any reason, a
deterministic, non-AI fallback text is shown instead, so the explanation step never blocks the flow.

**7. Two providers could still grant credit to the same person at the same moment — what then?**
That's a real gap today, and it's our next concrete step, not a hand-wave: give every person a
single UTXO "credit token" that any new credit must spend. Two simultaneous grants become a
double-spend; Kaspa's GHOSTDAG consensus accepts only one, and the loser has to re-read the updated
history before retrying. That's a property only a UTXO chain gives you for free.

**8. What if the shared secret used for the anonymous ID leaks?**
Whoever holds it can compute the anonymous ID of anyone whose identity they already know — it
doesn't let them browse the registry blindly, but it is a real risk. Production would rotate it
regularly and move to a threshold scheme split across several providers, so no single leak is
enough; today's demo deliberately keeps one shared key for simplicity and says so.
