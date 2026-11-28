# Répartition des tâches — Registre BNPL partagé sur Kaspa

Deadline : **soumission Devpost avant 16:00**. Ce fichier fait foi : il remplace les règles de calcul de `PROJECT_BRIEF.md` (limite globale, 35 %, horizon 3 mois → abandonnés).

## Vue d'ensemble

| # | Tâche | Fichiers | Dépend de | Durée | Priorité |
|---|---|---|---|---|---|
| T0 | Repo GitHub + `models.py` (contrat commun) | `models.py`, repo | — | 15 min | 🔴 en premier |
| T1 | Registre v2 : chiffrement par personne + nouvelles données | `registry.py`, `tests/test_registry.py` | T0 | 60 min | 🔴 cœur |
| T2 | Moteur de décision (FICP, médiane, moyenne, échéances, +10 %) | `solvency.py`, `tests/test_solvency.py` | T0 | 60 min | 🔴 cœur |
| T3 | IA d'explication (Claude) + texte de secours | `explainer.py`, `tests/test_explainer.py` | T0 | 45 min | 🟠 |
| T4 | Données de démo + FICP simulé + script d'amorçage | `profiles/*.json`, `ficp.py`, `seed.py`, tests | T0 (T1 pour `seed.py`) | 45 min | 🟠 |
| T5 | Démo Streamlit | `app.py` | T1–T4 (démarre avec des fakes) | 60 min | 🟠 |
| T6 | Pitch, README, slides, Devpost (anglais) | `README.md`, `docs/PITCH.md` | — | en continu | 🟠 |
| T7 | *Bonus* : blocage des crédits simultanés (UTXO) | `registry.py` (extension) | T1 | si temps | 🟢 |

**Répartition suggérée (4 personnes)** : A = T0 puis T1 (puis T7) · B = T2 · C = T3 puis T4 · D = T6 puis T5.
T2 et T3 peuvent démarrer **tout de suite** en codant contre le contrat ci-dessous, sans attendre T1.

**Ordre d'intégration** : T0 → (T1, T2, T3, T4 en parallèle) → T5 → répétition de la démo → T6 finalise.

---

## Règles validées (rappel pour tout le monde)

1. **FICP d'abord** : personne fichée → refus immédiat, aucun calcul.
2. Lire sur Kaspa l'historique de la personne (crédits + déclarations passées, déchiffrés).
3. **Incohérence** : écart > 15 % entre la déclaration du jour et la médiane des déclarations précédentes (salaire ou dépenses) → **signalée dans l'explication, ne bloque pas**.
4. **Reste mensuel** = médiane de tous les salaires déclarés (historique + aujourd'hui) − moyenne de toutes les dépenses déclarées (historique + aujourd'hui). Les dépenses déclarées **excluent les BNPL**.
5. **Dû le mois prochain** = échéances des BNPL en cours tombant dans le mois qui vient + mensualité du nouveau crédit. La 1ʳᵉ échéance d'un crédit est payée le jour de l'achat.
6. **Accepté** si reste mensuel ≥ dû du mois prochain × 1,10. Sinon refusé.
7. Si accepté → inscription chiffrée sur Kaspa.
8. L'IA **ne décide jamais** : elle explique et formule les alternatives calculées par le moteur.

---

## Contexte commun — À COLLER AU DÉBUT DE CHAQUE PROMPT

```text
CONTEXTE PROJET (hackathon "Build AI on Kaspa", EPITA, deadline 16:00)

Nous construisons un registre partagé de crédits "buy now, pay later" (BNPL, paiement en 3x/4x) sur la
blockchain Kaspa testnet-10. Depuis le 20/11/2026, le BNPL est un crédit à la consommation en France :
les prestataires (Klarna, Oney, Alma…) doivent vérifier la solvabilité, mais aucun ne voit les BNPL
accordés par ses concurrents. Notre registre :
- chaque prestataire inscrit chaque crédit accordé sur Kaspa, chiffré, sous un ID anonyme ;
- avant un nouveau crédit, on lit l'historique de la personne (crédits + salaires/dépenses déclarés) ;
- un moteur de règles décide ; une IA (Claude) explique la décision en langage clair.

RÈGLES DE DÉCISION (validées, ne pas modifier) :
1. Personne fichée FICP -> refus immédiat, aucun calcul.
2. Incohérence = écart > 15 % entre la déclaration du jour et la MÉDIANE des déclarations précédentes
   (salaire ou dépenses). Elle est seulement signalée, elle ne bloque pas.
3. Reste mensuel = médiane de tous les salaires déclarés (historique + aujourd'hui)
   − moyenne de toutes les dépenses déclarées (historique + aujourd'hui). Dépenses déclarées = hors BNPL.
4. Dû le mois prochain = échéances des BNPL existants dont la date tombe dans ]aujourd'hui ; aujourd'hui + 1 mois]
   + mensualité du nouveau crédit. Échéance k d'un crédit (k = 0..n-1) = date d'octroi + k mois ;
   l'échéance 0 est payée le jour de l'achat. Mensualité = montant / n arrondi au centime SUPÉRIEUR.
5. Accepté si reste mensuel ≥ dû du mois prochain × 1,10 (sinon refusé).

STACK ET CONVENTIONS :
- Python 3.11, env conda "kaspa" (interpréteur : C:\Users\messa\anaconda3\envs\kaspa\python.exe),
  SDK Kaspa `kaspa` 2.1.0, tests `pytest` + `pytest-cov`, config dans pyproject.toml (pythonpath=".").
- TDD obligatoire : écrire les tests AVANT le code, pattern Arrange-Act-Assert, couverture ≥ 80 % du module.
  Lancer : python -m pytest --cov=<module> --cov-report=term-missing
- Montants TOUJOURS en centimes (int), jamais de float pour l'argent.
- Code, identifiants, docstrings en anglais. Commentaires uniquement pour le "pourquoi".
- Aucun secret dans le code : tout vient de .env (python-dotenv). .env n'est jamais commité.
- Fonctions courtes (complexité ≤ 10), erreurs explicites (ValueError avec message clair), pas de print
  dans les modules (logging).
- Ne modifie QUE les fichiers de ta tâche. Le contrat de données est dans models.py (ci-dessous) :
  ne le change pas sans prévenir l'équipe.

CONTRAT COMMUN — models.py (déjà dans le repo ; sinon crée-le à l'identique) :

from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Optional

@dataclass(frozen=True)
class Identity:
    full_name: str
    birth_date: str        # "YYYY-MM-DD"
    id_number: str         # numéro de pièce d'identité

@dataclass(frozen=True)
class CreditEntry:         # une inscription sur Kaspa, une fois déchiffrée
    provider: str
    amount_cents: int
    installments: int      # 3 ou 4
    granted_on: date       # 1re échéance payée ce jour-là
    declared_income_cents: int    # salaire mensuel déclaré lors de cette demande
    declared_expenses_cents: int  # dépenses mensuelles déclarées, hors BNPL
    txid: Optional[str] = None

@dataclass(frozen=True)
class CreditRequest:       # la demande en cours
    provider: str
    amount_cents: int
    installments: int
    declared_income_cents: int
    declared_expenses_cents: int

class Status(str, Enum):
    ACCEPTED = "accepted"
    REFUSED = "refused"

class Reason(str, Enum):
    OK = "ok"
    FICP = "ficp"
    INSUFFICIENT_BUDGET = "insufficient_budget"

@dataclass(frozen=True)
class Incoherence:
    field: str             # "income" ou "expenses"
    declared_cents: int    # valeur déclarée aujourd'hui
    reference_cents: int   # médiane des déclarations précédentes
    gap_pct: float         # écart en %, ex. 83.3

@dataclass(frozen=True)
class Alternative:
    installments: int
    amount_cents: int      # montant qui serait accepté avec ce nombre d'échéances

@dataclass(frozen=True)
class Decision:
    status: Status
    reason: Reason
    median_income_cents: Optional[int] = None       # None si refus FICP
    mean_expenses_cents: Optional[int] = None
    monthly_remainder_cents: Optional[int] = None
    existing_due_next_month_cents: Optional[int] = None
    new_installment_cents: Optional[int] = None
    required_cents: Optional[int] = None            # (existant + nouveau) × 1,10, arrondi au supérieur
    outstanding_cents: Optional[int] = None         # reste total à payer sur les BNPL existants
    incoherences: tuple[Incoherence, ...] = ()
    alternatives: tuple[Alternative, ...] = ()
```

---

## T0 — Repo GitHub + contrat commun (15 min)

Pas besoin d'IA : à faire par la personne A, avec moi si besoin.
1. `git init`, premier commit de l'existant (vérifier que `.env` et `.registry_cache.json` **n'apparaissent pas** dans `git status`).
2. Créer `models.py` avec le contrat ci-dessus.
3. Créer le repo GitHub, pousser, inviter l'équipe. Une branche par tâche (`feat/registry-v2`, `feat/solvency`…), merge par PR.
4. Partager `.env` **hors git** (message privé) : la même `KASPA_PRIVATE_KEY` et le même `ANON_ID_SECRET` pour tous, sinon personne ne lira les mêmes données.

---

## T1 — Registre v2 : chiffrement par personne

```text
[COLLER LE CONTEXTE COMMUN ICI]

TA TÂCHE : faire évoluer registry.py (déjà existant, testé, 37 tests) vers la v2 : données chiffrées
par personne + nouvelles données (échéances, déclarations). Lis registry.py et tests/test_registry.py
avant de commencer : garde l'architecture (writer/reader injectables, cache local, retries, Resolver).

CE QUI EXISTE ET MARCHE (à conserver) :
- KaspaWriter : self-send sur testnet-10 avec payload via kaspa.create_transactions(entries=utxos,
  change_address=adresse, network_id="testnet-10", payload=bytes) -> pending.sign([clé]) -> pending.submit(rpc).
  Clé lue dans .env (KASPA_PRIVATE_KEY). Retries car les nœuds publics du Resolver sont instables.
- RestReader : lit l'historique de l'adresse du registre via l'indexeur public
  GET https://api-tn10.kaspa.org/addresses/{addr}/full-transactions?limit=500&offset=N&resolve_previous_outpoints=no
  (champ "payload" en hex, garder seulement is_accepted=true). Le nœud RPC ne sait pas lister l'historique.
- LocalCache : fichier JSON de secours (lag de l'indexeur, panne pendant la démo), fusion par txid.

CE QUE TU DOIS FAIRE :
1. Identité et clés (secret = ANON_ID_SECRET dans .env) :
   - normalize_identity(identity: Identity) -> str : "nom|date|pièce" normalisé (nom sans accents,
     casefold, espaces réduits ; date validée ISO ; pièce sans espaces, majuscules). ValueError si invalide.
   - compute_anon_id(identity, secret) -> str : HMAC-SHA256(secret, "id|" + normalisé), 64 hex.
   - derive_key(identity, secret) -> bytes : HMAC-SHA256(secret, "key|" + normalisé), 32 octets.
     Pourquoi : la clé n'est jamais stockée ; on ne peut déchiffrer les données d'une personne que si
     elle est présente et donne son identité. Personne ne peut parcourir le registre en masse
     (c'est notre réponse à la décision du Conseil constitutionnel 2014-690 DC).
2. Chiffrement AES-256-GCM (bibliothèque `cryptography`, AESGCM, nonce aléatoire 12 octets) :
   - Le clair = JSON compact de CreditEntry sans txid (date en ISO).
   - AAD = anon_id (lie le chiffré à l'ID : impossible de recoller un chiffré sous un autre ID).
   - Payload on-chain = JSON compact {"app":"bnpl-reg","v":2,"id":anon_id,"n":nonce_b64,"c":chiffré_b64}.
     Vérifie qu'il fait < 400 octets.
   - encode_payload(entry, anon_id, key) -> bytes ; decode_payload(hex, txid, anon_id, key) -> CreditEntry | None
     (None si autre app, v != 2, autre ID, déchiffrement impossible, JSON invalide : jamais d'exception).
3. API publique :
   - record_credit(identity: Identity, entry: CreditEntry, writer=None, cache=None) -> str (txid).
     Valide entry (montant > 0, installments in {3,4}, provider 1-40 caractères, déclarations ≥ 0).
   - get_history(identity: Identity, reader=None, cache=None) -> list[CreditEntry], triée par granted_on,
     dédoublonnée par txid, fusion chaîne + cache, repli sur le cache si l'indexeur est en panne.
   - Supprime get_total / get_records v1 (le total est calculé dans solvency.py).
4. Le cache ne doit JAMAIS contenir de données en clair : stocke {"txid", "payload_hex"} uniquement.
5. Ajoute `cryptography` à requirements.txt et installe-le dans l'env kaspa.
6. Les payloads v1 existants sur la chaîne doivent être ignorés silencieusement.
7. Garde la commande `python registry.py address`.

TESTS À ÉCRIRE D'ABORD (réseau simulé par des fakes, comme les tests existants) :
- anon_id et clé : déterministes, insensibles casse/accents/espaces, différents entre eux,
  dépendent du secret, ValueError sur entrées invalides.
- aller-retour chiffrement ; mauvaise clé -> None ; mauvais anon_id (AAD) -> None ; payload altéré -> None ;
  payload v1 / autre app / hex invalide -> None ; le payload ne contient ni montant ni fournisseur en clair.
- record_credit écrit un payload déchiffrable, met en cache sans clair, refuse les entrées invalides
  sans rien écrire.
- get_history : ne renvoie que la personne demandée, dédoublonne chaîne+cache, repli cache si panne, tri par date.
- RestReader : pagination (déjà testée, à adapter).
Couverture ≥ 80 % sur registry.py.

LIVRABLE : registry.py v2, tests verts, résumé des choix (5 lignes) pour le pitch.
NE FAIS PAS : la logique de décision, l'UI, les profils de démo.
```

---

## T2 — Moteur de décision

```text
[COLLER LE CONTEXTE COMMUN ICI]

TA TÂCHE : écrire solvency.py, le moteur de décision. Module PUR : aucune entrée/sortie, aucun réseau,
aucune date système (la date du jour est un paramètre). Il reçoit l'historique déjà déchiffré.

FONCTIONS À IMPLÉMENTER (signatures exactes, types de models.py) :

- add_months(d: date, k: int) -> date
  Même jour k mois plus tard, borné au dernier jour du mois (31 janv + 1 mois = 28/29 févr). Sans dépendance externe.

- installment_cents(amount_cents: int, installments: int) -> int
  Mensualité = arrondi au centime supérieur (ceil). 10000 en 3 -> 3334.

- due_next_month_cents(history: list[CreditEntry], today: date) -> int
  Somme des mensualités des échéances k = 1..n-1 dont la date (granted_on + k mois) est dans
  ]today ; add_months(today, 1)]. L'échéance 0 est déjà payée le jour de l'octroi.

- outstanding_cents(history, today) -> int
  Reste total à payer : somme des mensualités dont la date d'échéance est > today (pour l'affichage).

- detect_incoherences(request: CreditRequest, history) -> tuple[Incoherence, ...]
  Pour "income" puis "expenses" : référence = médiane des valeurs déclarées dans l'HISTORIQUE seul.
  Si historique vide ou référence = 0 -> pas d'incohérence pour ce champ.
  gap_pct = |déclaré − référence| / référence × 100, arrondi à 1 décimale ; incohérence si gap_pct > 15.

- assess(request: CreditRequest, history: list[CreditEntry], is_ficp: bool, today: date) -> Decision
  1. Valide la requête (montant > 0, installments in {3,4}, déclarations ≥ 0) sinon ValueError.
  2. is_ficp -> Decision(REFUSED, FICP) et tous les champs chiffrés à None. Aucun calcul.
  3. median_income = médiane des salaires (historique + demande), arrondi à l'inférieur (prudence).
     mean_expenses = moyenne des dépenses (historique + demande), arrondi au supérieur (prudence).
     remainder = median_income − mean_expenses (peut être négatif).
  4. existing = due_next_month_cents(history, today) ; new = installment_cents(demande) ;
     required = ceil((existing + new) × 1,10) en arithmétique ENTIÈRE (pas de float) :
     required = -(-(existing + new) * 110 // 100).
  5. ACCEPTED/OK si remainder ≥ required, sinon REFUSED/INSUFFICIENT_BUDGET.
  6. incoherences = detect_incoherences(...) (renseigné dans tous les cas hors FICP).
  7. Si refus budget, calcule les alternatives (sinon tuple vide) :
     - pour chaque n in {3,4} : montant max accepté = plus grand montant a tel que
       ceil((existing + ceil(a/n)) × 1,10) ≤ remainder. Si > 0, Alternative(n, a_max).
       (Calcule-le de façon exacte et teste les bornes : a_max accepté, a_max + 1 refusé.)
     - Si demander la même somme en 4x passerait alors que 3x est refusé, l'alternative 4x doit avoir
       amount_cents ≥ montant demandé.
  8. Renseigne outstanding_cents.

TESTS À ÉCRIRE D'ABORD (AAA, dates fixes) :
- add_months : fin de mois, année bissextile, décembre -> janvier.
- installment_cents : division exacte et arrondi supérieur.
- due_next_month : crédit d'aujourd'hui (seule l'échéance 1 compte), crédit vieux de 2 mois en 3x
  (échéance 2 hors fenêtre ? vérifie), crédit soldé (0), plusieurs crédits.
- incohérences : historique vide, écart 15 % pile (pas d'incohérence), 16 % (incohérence), revenu ET dépenses.
- assess : FICP court-circuite tout ; cas accepté ; cas refusé ; limite exacte (remainder == required -> accepté) ;
  reste négatif ; médiane qui neutralise un salaire gonflé ; alternatives exactes aux bornes.
- Scénarios de démo (à garder comme tests d'acceptation) :
  * Salarié : historique [Alma 300 € 4x il y a 20 jours, déclaré 2450/1300], demande 500 € 4x, 2450/1314 -> ACCEPTED.
  * Surendetté : 3 BNPL récents (Klarna 267 € 3x, Oney 360 € 3x, Alma 198 € 3x, déclarés ~1500/1074),
    demande 600 € 3x déclarant 2100/1074 -> REFUSED + incohérence sur income + alternative(s).
  * Étudiant : aucun historique, 700/600, demande 120 € 3x -> ACCEPTED ; 450 € 3x -> REFUSED.
Couverture ≥ 90 % sur solvency.py (module pur, c'est facile).

LIVRABLE : solvency.py, tests/test_solvency.py verts, tableau des 3 scénarios avec les chiffres obtenus.
NE FAIS PAS : lecture Kaspa, appel IA, UI. Supprime les anciens stubs compute_limit/decide de solvency.py.
```

---

## T3 — IA d'explication (Claude) + texte de secours

```text
[COLLER LE CONTEXTE COMMUN ICI]

TA TÂCHE : écrire explainer.py. Il transforme une Decision (calculée par solvency.py) en explication
claire pour le client. L'IA n'a AUCUN pouvoir de décision : elle reformule des chiffres déjà calculés.
Raisons à garder en tête : l'AI Act classe l'évaluation de solvabilité comme "haut risque" et la
directive crédit donne droit à une explication des décisions automatisées.

FONCTIONS :
- build_facts(decision: Decision, request: CreditRequest) -> dict
  Uniquement des chiffres et des codes, formatés en euros ("1 136,00 €") : statut, raison, montant demandé,
  nb d'échéances, mensualité, reste mensuel, dû existant, dû total requis (avec marge 10 %), reste dû total,
  incohérences (champ, déclaré, référence, écart %), alternatives. JAMAIS de nom, date de naissance,
  n° de pièce, anon_id ou nom de prestataire concurrent.
- fallback_explanation(decision, request, lang="fr") -> str
  Texte déterministe (modèles de phrases) en "fr" ou "en". Couvre : FICP, accepté, refusé, + phrase
  d'incohérence, + phrase d'alternative. Toujours disponible, sert de secours.
- explain(decision, request, lang="fr", client=None) -> str
  Appelle Claude ; en cas d'absence de clé, d'erreur réseau/API, de timeout, de refus (stop_reason == "refusal")
  ou de texte vide -> fallback_explanation. Ne lève jamais d'exception vers l'appelant. Logge l'erreur.

APPEL CLAUDE (SDK officiel `anthropic`, à ajouter à requirements.txt ; clé ANTHROPIC_API_KEY dans .env, optionnelle) :
    import anthropic
    client = anthropic.Anthropic(timeout=20.0, max_retries=1)   # injectable pour les tests
    response = client.beta.messages.create(
        model="claude-opus-5-5",
        max_tokens=1024,
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": json.dumps(facts, ensure_ascii=False)}],
    )
    texte = "".join(b.text for b in response.content if b.type == "text").strip()
  - Ne PAS passer temperature/top_p ni thinking={"type":"disabled"} (rejetés par ce modèle).
  - Vérifier response.stop_reason avant de lire le contenu.

SYSTEM_PROMPT (à rédiger, en anglais, stable) doit imposer :
- rôle : assistant d'un prestataire BNPL qui explique une décision DÉJÀ prise par un moteur de règles ;
- ne jamais changer, contester ou "recommander" une autre décision ; ne jamais inventer de chiffre :
  utiliser uniquement les valeurs fournies ;
- 3 à 5 phrases, ton neutre et respectueux, langue demandée (fr/en), pas de jargon, pas de markdown ;
- refus : dire clairement pourquoi (reste mensuel vs dû du mois prochain) puis proposer les alternatives fournies ;
- incohérence : la mentionner factuellement, sans accuser de mensonge ;
- FICP : expliquer que la personne est inscrite au fichier des incidents de remboursement de la Banque de France,
  sans autre détail, et indiquer qu'elle peut contacter la Banque de France pour connaître sa situation.

TESTS À ÉCRIRE D'ABORD (client Claude simulé par un fake, AUCUN appel réseau dans les tests) :
- build_facts ne contient aucune donnée personnelle (teste avec des chaînes "sentinelles").
- fallback FR et EN pour : FICP, accepté, refusé, refusé + incohérence + alternative.
- explain : utilise le texte du fake ; repli si exception, si stop_reason == "refusal", si texte vide,
  si pas de clé ; le JSON envoyé au fake = build_facts (vérifie les arguments reçus : model, effort, system).
Couverture ≥ 80 %.

LIVRABLE : explainer.py, tests verts, 3 exemples d'explications (fallback) pour les scénarios de démo.
NE FAIS PAS : le calcul de la décision (solvency.py), l'UI.
```

---

## T4 — Données de démo + FICP simulé + amorçage

```text
[COLLER LE CONTEXTE COMMUN ICI]

TA TÂCHE : préparer les données de démo et le FICP simulé.

1. Supprimer profiles/student.csv, employee.csv, overextended.csv (anciens relevés bancaires, plus utilisés :
   le client DÉCLARE ses chiffres, le registre vérifie la cohérence).

2. Créer profiles/<id>.json pour 4 personnes fictives (identités manifestement inventées) :
   {
     "label": "Léa — student",
     "identity": {"full_name": "...", "birth_date": "YYYY-MM-DD", "id_number": "..."},
     "history": [ {"provider": "Klarna", "amount_eur": "267.00", "installments": 3, "days_ago": 25,
                   "declared_income_eur": "1500.00", "declared_expenses_eur": "1074.00"} ],
     "demo_request": {"provider": "Oney", "amount_eur": "600.00", "installments": 3,
                      "declared_income_eur": "2100.00", "declared_expenses_eur": "1074.00"}
   }
   Montants en chaînes décimales (convertis en centimes au chargement).
   - lea   : étudiante, aucun historique, 700/600 €, demande 120 € 3x (acceptée ; 450 € serait refusé).
   - tom   : salarié, 1 Alma 300 € 4x il y a 20 j (2450/1300), demande 500 € 4x à 2450/1314 (accepté).
   - karim : surendetté, 3 BNPL ces 30 derniers jours chez Klarna/Oney/Alma (déclarés ~1500/1074),
             demande 600 € 3x en déclarant 2100 € de salaire -> refusé + incohérence.
   - julie : fichée FICP, historique vide, demande 200 € 3x -> refus immédiat.

3. ficp.py (simulation de la consultation Banque de France ; le vrai FICP est consulté par chaque
   prestataire directement, notre registre ne stocke AUCUNE donnée FICP) :
   - profiles/ficp_mock.json : liste d'identités {full_name, birth_date, id_number} (julie).
   - is_ficp_registered(identity: Identity, path=...) -> bool, comparaison après
     registry.normalize_identity (fournie par T1 ; en attendant, implémente un équivalent privé
     et remplace-le dès que T1 est mergé).

4. profiles.py : load_profiles(dir="profiles") -> dict[str, Profile] où Profile contient label, identity
   (Identity), history (list[CreditEntry] avec granted_on = today − days_ago), demo_request (CreditRequest).
   Paramètre today injectable. Validation stricte (ValueError explicite si champ manquant/invalide).

5. seed.py (CLI) : inscrit l'historique de chaque profil via registry.record_credit (T1).
   - Idempotent : saute un profil dont get_history renvoie déjà ≥ len(history) entrées.
   - Option --offline : n'écrit que dans le cache local avec des txid "offline-<profil>-<i>"
     (démo possible sans testnet KAS). Nécessite que T1 expose un moyen d'écrire en cache seul
     (writer factice qui renvoie le txid offline : c'est le plus simple).
   - Affiche pour chaque crédit le txid et l'URL explorateur
     (KASPA_EXPLORER_URL dans .env, défaut https://explorer-tn10.kaspa.org/txs/ ; vérifie que l'URL marche).

TESTS À ÉCRIRE D'ABORD : chargement des 4 profils, conversion euros -> centimes, granted_on calculé,
profil invalide -> ValueError, FICP (julie oui, tom non, insensible casse/accents), seed idempotent et
--offline avec un writer/reader factices. Couverture ≥ 80 % sur ficp.py et profiles.py.

LIVRABLE : profiles/*.json, ficp.py, profiles.py, seed.py, tests verts.
```

---

## T5 — Démo Streamlit

```text
[COLLER LE CONTEXTE COMMUN ICI]

TA TÂCHE : écrire app.py (Streamlit, à ajouter/installer : streamlit). C'est la démo live devant le jury :
elle doit être claire, rapide, et ne jamais planter (tout échec réseau -> message propre).

MODULES DISPONIBLES (si pas encore mergés, code contre ces signatures avec des fakes) :
- profiles.load_profiles() -> dict[str, Profile] (label, identity, history, demo_request)
- ficp.is_ficp_registered(identity) -> bool
- registry.get_history(identity) -> list[CreditEntry] ; registry.record_credit(identity, entry) -> txid ;
  registry.compute_anon_id(identity, secret)
- solvency.assess(request, history, is_ficp, today) -> Decision ; solvency.outstanding_cents(history, today)
- explainer.explain(decision, request, lang) -> str

ÉCRAN (une page, langue FR/EN sélectionnable, EN par défaut pour le jury) :
1. Barre latérale : choix du client (profil), du prestataire (Klarna / Oney / Alma), montant, 3x/4x,
   salaire et dépenses déclarés (pré-remplis depuis demo_request mais MODIFIABLES : on doit pouvoir
   montrer en direct qu'un mensonge sur le salaire est détecté).
2. Bouton "Check" -> affiche les étapes dans l'ordre, chacune avec un statut :
   a. FICP (✅ non inscrit / ❌ inscrit -> on s'arrête là)
   b. Registre Kaspa : tableau des crédits existants (prestataire, montant, échéances, date,
      reste dû) avec lien explorateur par txid ; anon_id affiché tronqué.
   c. Calcul : médiane des salaires, moyenne des dépenses, reste mensuel, dû le mois prochain
      (existant + nouveau), seuil avec +10 %.
   d. Incohérences éventuelles (bandeau d'avertissement).
   e. Décision (grand badge vert/rouge) + explication de l'IA + alternatives.
3. Si accepté : bouton "Record on Kaspa" -> record_credit -> txid + lien explorateur + spinner pendant l'envoi.
4. Panneau "What the blockchain sees" : le payload brut (JSON avec "c" chiffré) pour montrer qu'aucune
   donnée lisible n'est publique.
Utilise st.session_state pour garder le résultat entre les clics. Cache load_profiles (st.cache_data).
La date du jour vient de date.today() dans app.py uniquement.

TESTS : extrais la logique hors UI dans des fonctions pures (ex. run_check(profile, overrides, deps) -> dict)
et teste-les avec des fakes (pytest) ; l'UI Streamlit elle-même n'est pas testée unitairement.
Vérifie à la main les 4 scénarios : lea accepté, tom accepté, karim refusé + incohérence, julie FICP.

LIVRABLE : app.py lançable avec `streamlit run app.py`, captures d'écran des 4 scénarios pour les slides.
```

---

## T6 — Pitch, README, slides, Devpost (en anglais)

```text
[COLLER LE CONTEXTE COMMUN ICI]

TA TÂCHE : préparer tout le rendu en ANGLAIS : README.md (mise à jour), docs/PITCH.md (script 3 min),
plan de slides, texte Devpost. Lis PROJECT_BRIEF.md, README.md et docs/TASKS.md.

GRILLE DU JURY (/100) : compréhension technique 30 · pertinence Kaspa 20 (Kaspa doit être essentiel,
pas remplaçable) · utilité 20 · pas d'"AI slop" 10 · avancement/déploiement 10 · pitch 10.
Pitch : 3 min + 2 min de questions.

MESSAGES CLÉS À FAIRE PASSER :
1. Problème : BNPL = crédit conso depuis le 20/11/2026 (directive UE 2023/2225) ; aucun prestataire ne voit
   les BNPL des concurrents ; le FICP ne liste que les incidents ; le fichier positif national a été
   censuré en 2014 (Conseil constitutionnel, 2014-690 DC) pour atteinte disproportionnée à la vie privée.
   Même l'open banking ne montre pas un crédit accordé hier ailleurs (1re échéance pas encore prélevée).
2. Solution : registre partagé sur Kaspa ; le client déclare ses revenus/dépenses ; on vérifie la
   cohérence entre prestataires (médiane) et on compte les échéances réelles ; règle : reste mensuel
   ≥ dû du mois prochain + 10 % ; FICP d'abord.
3. Vie privée (réponse à 2014) : pas de base centrale ; données chiffrées AES-256-GCM avec une clé
   propre à chaque personne, dérivée de son identité -> lisible seulement quand la personne est présente
   et fait une demande ; impossible de parcourir le registre ; minimisation (BNPL seulement, pas de nom).
4. IA responsable : la décision est une règle transparente (AI Act : solvabilité = haut risque ;
   droit à l'explication) ; Claude explique et formule des alternatives ; repli déterministe.
5. Pourquoi Kaspa : neutralité de la preuve de travail entre concurrents ; 10 blocs/s compatible caisse
   (Bitcoin = 10 min) ; modèle UTXO + GHOSTDAG pour bloquer deux crédits simultanés (roadmap / bonus T7) ;
   covenants et vérification ZK déjà présents dans le SDK -> règles et preuves sur L1 (future work).
6. Limites honnêtes : un mensonge constant à tous n'est pas détecté ; 1re demande sans historique ;
   secret du consortium à protéger et faire tourner ; nombre d'inscriptions par ID visible ;
   droit à l'oubli sur blockchain ; une clé registre unique dans la démo (prod : une clé par prestataire
   + seules les adresses de prestataires connus sont acceptées) ; paiements en euros (Kaspa = registre).

LIVRABLES :
- README.md : problème, solution, architecture (schéma texte), règles de décision, choix de conception,
  setup, tests, limites. Garde la section "Design choices" existante et mets-la à jour.
- docs/PITCH.md : script minuté (0:00–3:00) + 8 questions probables du jury avec réponses courtes.
- Plan de 6–8 slides (titre + 3 puces + visuel suggéré par slide).
- Texte Devpost (inspiration, what it does, how we built it, challenges, accomplishments, what's next).
Ne mets aucun secret, aucune clé, aucune donnée personnelle réelle.
```

---

## T7 — *Bonus* : blocage des crédits simultanés (seulement s'il reste du temps)

```text
[COLLER LE CONTEXTE COMMUN ICI]

TA TÂCHE (bonus, après T1) : démontrer que Kaspa empêche deux prestataires d'accorder un crédit
EN MÊME TEMPS à la même personne. Idée : chaque personne a un UTXO "jeton" sur l'adresse du registre ;
chaque nouveau crédit DOIT dépenser ce jeton et en recréer un nouveau. Deux crédits simultanés dépensent
le même UTXO -> double dépense -> le réseau (GHOSTDAG) n'en accepte qu'un ; le second échoue et doit
relire l'historique.

ÉTAPES :
1. Étudie dans le SDK kaspa 2.1.0 : create_transaction(utxo_entry_source, outputs, priority_fee, payload),
   PaymentOutput, sign_transaction, RpcClient.submit_transaction, get_utxos_by_addresses.
2. Repérer le jeton d'une personne sans révéler son identité : par ex. un montant de sortie
   déterministe dérivé de l'anon_id, ou le txid du dernier crédit connu (à concevoir, explique ton choix).
3. record_credit_exclusive(identity, entry) : construit une tx qui dépense explicitement le jeton
   (pas de sélection automatique d'UTXO) + crée le nouveau jeton + payload.
4. Script demo_race.py : lance 2 record_credit_exclusive en parallèle (asyncio.gather) pour la même
   personne -> affiche lequel est accepté et l'erreur de l'autre.
Tests : la construction de tx (UTXO choisi, sorties) avec des fakes. Ne casse pas record_credit existant.
LIVRABLE : demo_race.py fonctionnel sur testnet-10 + explication de 5 lignes pour le pitch.
```
