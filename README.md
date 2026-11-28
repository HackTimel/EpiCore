# Problématique

Un utilisateur peut souscrire un crédit "paiement en plusieurs fois" chez
plusieurs prestataires différents le même jour, car aucun ne voit ce que les
autres lui ont déjà accordé. Le FICP ne couvre pas ce type de crédit. Le
surendettement reste invisible jusqu'à l'incident de paiement.

# Pitch

Un registre de crédit partagé entre prestataires concurrents, construit sur
Kaspa : une règle d'endettement maximum appliquée directement par le
protocole (via un covenant), et un agent IA qui explicite la décision à
l'opérateur humain.

# Architecture

1. **Covenant on-chain (Argent)** — un contrat `CreditLine` garde l'état
   `outstanding` (montant dû cumulé) et `limit` (plafond). Toute demande de
   nouveau crédit est une transaction qui ne passe que si
   `outstanding + amount <= limit`. La règle est vérifiée par les nœuds du
   réseau, pas par un serveur d'un des prestataires.
2. **Agent IA (support de décision)** — lit l'état courant sur la blockDAG et
   formule en langage naturel la situation pour l'opérateur
   ("850€ en cours sur 3 contrats actifs, un 4ᵉ crédit de 200€ dépasse le
   seuil"). Il n'autorise ni ne bloque rien : le covenant a déjà tranché.
3. **Interface prestataire** — soumet la demande de crédit comme transaction
   P2SH vers le covenant, affiche le résultat (accepté/refusé) et l'avis de
   l'agent IA en cas de cas limite.

# Kaspa

 - BlockDAG : plusieurs blocs parallèles possibles, ordonnés par GHOSTDAG.
 - Cadence : ~10 blocs/seconde, confirmation quasi temps réel au checkout.
 - Covenants (KCC-1 / Argent) : la règle d'endettement est imposée par le
   protocole, pas par un acteur centralisé — essentiel puisque les
   prestataires sont concurrents et ne se font pas confiance entre eux.

# IA

 - Décision support uniquement, pas d'enforcement (le covenant fait foi).
 - Lecture de l'état `CreditLine` sur la blockDAG via le SDK Kaspa.
 - Reformulation en langage naturel pour l'opérateur du prestataire.

# Statut

Hackathon EPITA x Kaspa, 28 novembre 2026. MVP : covenant `CreditLine` en
Argent (voir `contracts/credit_line.argent`).

