# Mode hors-ligne POS — conception + implémentation (M7 design, M8 code)

Statut : **file de commandes implémentée** (2026-12-15, session M8) :
file locale (localStorage `rms_offline_queue`), clé d'idempotence par
commande (acceptée par `POST /api/orders`, rejeu sans doublon),
synchronisation séquentielle au retour du réseau / bouton
« Synchroniser », conflits 409/422 listés avec motif serveur et bouton
Abandonner, remises bloquées hors-ligne, paiements jamais mis en file.
Tests Vitest de la file (13 tests avec les graphiques) + test backend
d'idempotence POS. Restent : drill de déconnexion sur terminaux réels,
migration IndexedDB si le volume grandit, transitions/paiements
hors-ligne (bloqués par conception). Les règles ci-dessous restent la
référence.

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

## Reste à faire

1. Drill de test sur terminaux réels : couper l'API, prendre
   3 commandes, reconnecter, vérifier zéro doublon et totaux réconciliés.
2. IndexedDB si la file dépasse la capacité localStorage.
3. Indicateur hors-ligne global (aujourd'hui : bannière dans le POS).
4. Transitions/paiements hors-ligne : toujours bloqués par conception.
