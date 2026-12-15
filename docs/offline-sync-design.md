# Mode hors-ligne POS — conception (Milestone 7, non implémenté)

Statut : **conception seulement** (2026-12-15). Rien de ce document ne
fonctionne encore ; il fixe les règles avant implémentation pour éviter
les raccourcis dangereux (argent perdu/dupliqué).

## Principe

Le serveur reste la source de vérité. Hors-ligne, le terminal POS met les
opérations en file locale (IndexedDB) et les rejoue dans l'ordre au
retour du réseau. Aucune écriture directe dans une base locale partagée,
aucune fusion silencieuse.

## Ce qui peut être mis en file

- Création de commande (avec **clé d'idempotence** générée côté client —
  déjà supportée par `orders.idempotency_key` pour le QR ; à étendre au
  POS) : le rejeu ne crée jamais de doublon.
- Transitions de statut de commandes créées hors-ligne sur le même
  terminal (référencées par clé d'idempotence, résolues à la synchro).
- Paiements espèces sur ces commandes : append-only, jamais modifiés ;
  le serveur revalide montant ≤ total au rejeu.

## Ce qui reste bloqué hors-ligne (message clair à l'écran)

- Paiements carte, remboursements, remises, annulations de commandes
  existantes côté serveur, clôture de caisse, modifications de prix/stock,
  restauration de sauvegarde.
- Toute opération sur une commande créée par un autre terminal : son état
  peut avoir changé ; le serveur rejette les transitions invalides (409)
  et le terminal affiche le conflit au lieu de forcer.

## Conflits

- Rejeu refusé par le serveur (409/422) → l'opération passe en
  « conflit à résoudre » dans l'interface, avec le motif du serveur ;
  un manager décide (abandonner / corriger). Jamais de suppression
  automatique d'une opération financière.
- Totaux : toujours recalculés par le serveur au rejeu ; si un prix a
  changé entre-temps, l'écart est signalé avant validation définitive
  du paiement.

## Points d'extension déjà en place

- `orders.idempotency_key` unique en base (QR) — réutilisable POS.
- Journal d'événements temps réel persisté (`realtime_events`, M6) avec
  reprise par id : le terminal sait ce qu'il a manqué.
- Audit append-only et paiements immuables (remboursement = ligne
  négative) : le rejeu ne réécrit jamais l'historique.

## À implémenter (Milestone 7, suite)

1. File IndexedDB + écran « Synchronisation » (en attente / conflits).
2. `POST /api/orders` accepte `idempotency_key` POS + résolution des
   références temporaires pour transitions/paiements.
3. Indicateur hors-ligne global ; blocage explicite des actions interdites.
4. Drill de test : couper l'API, prendre 3 commandes + paiements,
   reconnecter, vérifier zéro doublon et totaux réconciliés.
