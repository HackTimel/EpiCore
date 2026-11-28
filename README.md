# Shared BNPL Credit Registry on Kaspa

Competing "buy now, pay later" providers (Klarna, Oney, Alma…) record every BNPL credit on Kaspa,
**encrypted per person**. Before granting a new one, a provider reads the customer's real BNPL history
across all providers. **Transparent rules decide; AI explains.**

> **Built in one day at the hackathon "Build AI on Kaspa"** (Google Developer Group EPITA × Kaspa, 28 November 2026).
> Theme: Finance × AI on the Kaspa blockchain. Team of [N] students. Network: **Kaspa testnet-10**.

## Problem

Since 20 November 2026 (EU directive 2023/2225), BNPL is legally consumer credit in France: providers must
check the customer's creditworthiness. But a customer can take "pay in installments" credits from several
providers **on the same day**, because none of them sees what the others have granted:

- the **FICP** (Banque de France) only lists repayment *incidents*, not ongoing credits;
- even open banking does not show a credit granted yesterday elsewhere (no installment debited yet);
- a national "positive" credit register was struck down by the Conseil constitutionnel in 2014
  (decision 2014-690 DC) as a disproportionate privacy intrusion, so the fix cannot be a central database.

Result: providers rely on what the customer declares, and over-indebtedness stays invisible until the
first missed payment.

## How it works

```mermaid
flowchart LR
    A[Customer at checkout<br/>declares income & expenses] --> B{FICP?}
    B -- registered --> R[Refused]
    B -- no --> C[Read history on Kaspa<br/>decrypt with identity-derived key]
    C --> D[Rule engine<br/>median income − mean expenses<br/>vs dues next month +10%]
    D --> E[AI explains the decision<br/>+ alternatives]
    E -- accepted --> F[Encrypted record written<br/>to Kaspa]
```

### Decision rules (`solvency.py`)

1. **FICP-registered → refused immediately**, no computation.
2. **Monthly remainder** = *median* of all declared incomes − *mean* of all declared expenses
   (all previous declarations on Kaspa + today's). The median neutralises a one-off inflated salary.
3. **Due next month** = installments of existing BNPL (all providers) due in the coming month
   + the new installment (the first installment is paid at purchase).
4. **Accepted if remainder ≥ due next month × 1.10** (10 % safety margin).
5. Declarations differing by **> 15 %** from the person's previous ones are **flagged** (shown, not blocking).
6. When refused, the engine computes **exact alternatives** (maximum amount accepted in 3x and 4x).

All amounts are integer cents; every rounding goes in the prudent direction.

### Privacy by design (our answer to the 2014 decision)

- **No central database**: records live on Kaspa; no provider owns or can edit the registry.
- **Per-person encryption**: each record is encrypted with **AES-256-GCM** under a key
  `HMAC(consortium secret, "key" | normalised identity)`. The key is **never stored**: a provider can only
  read someone's records when that person is present and gives their identity for a credit request.
  Nobody can browse the registry or list indebted people.
- **What the chain sees**: an anonymous ID (`HMAC(secret, "id" | identity)`) and ciphertext. No name, no
  amount, no provider. The anonymous ID is GCM associated data, so a record cannot be re-filed under someone else.
- **Data minimisation**: BNPL only; the FICP is queried by each provider directly and never stored here.

### AI that explains, never decides (`explainer.py`)

Creditworthiness assessment is a *high-risk* AI use under the EU AI Act, and the consumer-credit directive
grants a right to an explanation. So the decision is a transparent rule, and **Claude** (`claude-opus-5-5`)
only turns the computed figures into a clear explanation with the alternatives. Only figures are sent
(no identity, no anonymous ID, no competitor name). If Claude is unavailable, a deterministic FR/EN
explanation is used, so the demo never breaks.

### Why Kaspa

- **Neutral between competitors**: proof-of-work, so no provider can buy control of the shared registry.
- **Fast enough for checkout**: ~10 blocks per second (Bitcoin: one block every 10 minutes).
- **UTXO + GHOSTDAG**: lets us make two simultaneous credits for the same person conflict as a double spend
  (roadmap), the attack no off-chain check can stop.
- **Covenants and ZK verification** are already in the Kaspa SDK: next step is enforcing the rule on L1.

## Demo

**Karim: 3 BNPL across providers, inconsistent salary → refused with alternatives**

![Karim refused](https://github.com/user-attachments/assets/d3c1bc94-eec6-449b-b185-a4a35835e6a5)

**Tom: one Alma BNPL already running, asks €500 in 4x → history read from Kaspa, budget check, accepted**

![Tom accepted](https://github.com/user-attachments/assets/f74621eb-c07b-4925-ae43-e8b79c1b7870)

**Tom's Oney credit as stored on Kaspa testnet-10: confirmed in 587 ms, only an encrypted 242-byte payload is public**

![Tom's credit record on the Kaspa explorer](https://github.com/user-attachments/assets/c343a2dd-2afc-45d7-a7da-030c585a2714)

**Julie: registered in the FICP → refused immediately, no further computation**

![Julie refused (FICP)](https://github.com/user-attachments/assets/d40c95f3-d0b8-40f9-bdc7-338c034263c4)

### Run it


```powershell
conda activate kaspa
pip install -r requirements.txt
copy .env.example .env        # fill KASPA_PRIVATE_KEY and ANON_ID_SECRET (shared privately by the team)
python seed.py --offline      # past credits of the demo customers (use `python seed.py` once funded)
streamlit run app.py
```

| Customer | Situation | Result |
|---|---|---|
| Léa | Student, no BNPL, €700 income / €600 expenses, asks €120 in 3x | ✅ Accepted (€450 would be refused, with alternatives) |
| Tom | Employee, one Alma BNPL running, asks €500 in 4x | ✅ Accepted |
| Karim | 3 BNPL this month (Klarna, Oney, Alma), declares €2,100 instead of €1,500 | ❌ Refused + incoherence flagged + alternatives |
| Julie | Registered in the FICP | ❌ Refused immediately |

In the sidebar, change a declared salary to see the incoherence detection; open
*"What the blockchain sees"* to check that only ciphertext is public.

**Live on Kaspa testnet-10**: the demo customers' past credits are real, encrypted transactions, read back
and decrypted from the chain alone:
[Klarna](https://tn10.kaspa.stream/transactions/14e0c407b981e65e0194633db997a4bed5aa90b6ca061ade76d9b49891a52022) ·
[Oney](https://tn10.kaspa.stream/transactions/77945f1d43fe1129133c1d6938f76fd691280c5591846d5fe32a2e000cf97e3b) ·
[Alma](https://tn10.kaspa.stream/transactions/dcd9a42a4674859ec915d79001fe51a304fe86ea371b761b32992c9963bef830) (Karim),
[Alma](https://tn10.kaspa.stream/transactions/317cc2ef6029014f32dc5bd5241b8960777f5b1bac4cb0304bf419fe89ff443f) (Tom).
While seeding, two of our own records spent the same coin and the network kept only one: Kaspa's double-spend
protection, observed live. This is the mechanism behind our roadmap item to block simultaneous credits.

**Offline mode**: if the registry wallet has no testnet KAS, records are encrypted exactly as on
Kaspa but kept in the local cache. `python registry.py address` prints the address to fund with a
testnet-10 faucet; then run `python seed.py` and untick *Offline mode* to write real transactions.

## Project structure

| Path | Role |
|---|---|
| `models.py` | Shared data contract (identity, credit entry, request, decision) |
| `registry.py` | Kaspa registry: encryption, write via SDK, read via REST indexer, local cache |
| `solvency.py` | Rule engine (pure, deterministic) |
| `explainer.py` | AI explanation (Claude) with deterministic fallback |
| `ficp.py` | Simulated FICP lookup (`data/ficp_mock.json`) |
| `demo_profiles.py`, `profiles/` | Fictional demo customers |
| `seed.py` | Writes the demo customers' past credits |
| `checkout.py`, `app.py` | Checkout flow and Streamlit demo |
| `tests/` | 87 pytest tests, network and AI mocked |
| `docs/TASKS.md` | Full specification and team task split |

```powershell
python -m pytest --cov=. --cov-report=term-missing
```

Coverage: models 100 %, solvency 98 %, registry 97 %, explainer 87 %, checkout / profiles / FICP / seed 100 %.

## Design choices

1. **Self-send transaction with payload**: each credit is a transaction from the registry address to itself
   carrying ~250 bytes of encrypted JSON. Cost = network fee only; the record is immutable and timestamped.
2. **Write with the SDK, read with the indexer**: the Kaspa node RPC only exposes unspent outputs, not an
   address's history, so history is read from the public REST indexer (`api-tn10.kaspa.org`).
3. **Local cache (ciphertext only)** merged with chain data by transaction id: covers indexer lag and
   outages during the demo, without ever storing cleartext.
4. **Public Resolver with timeouts and retries**: some public nodes hang, so every call is retried on a fresh node.
5. **Rules, not a model, decide**: reproducible, auditable, legally explainable; the AI only explains.
6. **Integer cents and prudent rounding** everywhere (median floored, mean and dues rounded up).
7. **Versioned, tagged payloads** (`app="bnpl-reg"`, `v=2`): unrelated transactions are ignored and the
   format can evolve.
8. **No secrets in code**: keys come from `.env` (git-ignored); `.env.example` documents them.
9. **Testable by design**: network, clock and AI are injected, so the whole logic is tested offline.

## Known limitations

- A customer who lies **consistently** to every provider is not detected; we detect *inconsistencies*.
- First request: no history to compare declarations with.
- The consortium secret is critical: if it leaks *and* someone knows a person's identity, that person's
  records can be read. It must be protected and rotated.
- The number of records per anonymous ID is visible on-chain (not their content).
- Right to be forgotten on an immutable ledger remains an open question.
- Demo shortcut: one registry key for all providers. Production: one key per provider, and only records
  signed by known provider addresses are trusted.
- Repayments are derived from the installment schedule; early repayments and defaults are not recorded.
- Reading relies on a public indexer; production would run its own Kaspa node and indexer.

## Roadmap

- **Concurrent-credit protection**: one UTXO "token" per person that every new credit must spend, so two
  simultaneous credits become a double spend and GHOSTDAG accepts only one.
- **Covenant enforcement**: a Kaspa covenant that rejects any credit breaking the rule, checked by the network.
- **ZK proof**: the customer proves "my remainder covers the installment" without revealing the figures.
