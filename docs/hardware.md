# Matériel — imprimantes, tiroir-caisse, code-barres (Milestone 8)

Statut : adaptateurs implémentés et testés en **mode simulation** et en
échec réseau contrôlé (2026-12-15). **Aucune imprimante physique n'a été
testée dans cet environnement** : le premier essai sur le matériel réel
du restaurant reste à faire avant mise en service.

## Principe

Le matériel est isolé derrière des interfaces (`app/services/hardware.py`) :

- `PrinterAdapter` — `SimulatedPrinter` (défaut) ou
  `EscPosNetworkPrinter` (imprimante thermique réseau, TCP port 9100,
  commandes ESC/POS : initialisation, texte, coupe papier, impulsion
  tiroir).
- `CashDrawerAdapter` — simulation, ou impulsion ESC/POS via
  l'imprimante caisse (le tiroir est branché sur l'imprimante).
- `BarcodeScannerAdapter` — simulation + validation de code
  (checksum EAN-13 / EAN-8 / UPC-A quand le format s'y prête ; les
  codes internes alphanumériques sont acceptés sans checksum).
  Les douchettes USB fonctionnent en mode clavier : le champ
  code-barres du POS reçoit la saisie et valide avec Entrée.

Chaque tentative crée un `print_jobs` en base (type, cible, statut,
texte du ticket, erreur éventuelle, auteur, horodatage) : rien n'est
« imprimé » sans trace, et un échec est visible au lieu d'être silencieux.

## Modes

| Mode | Comportement | Statut du job |
|---|---|---|
| `simulated` (défaut) | Aucun matériel contacté ; le ticket est enregistré et affiché | `SIMULATED` — jamais présenté comme imprimé |
| `network` | Connexion TCP vers l'hôte/port configurés, envoi ESC/POS | `SENT` si l'envoi réussit, `FAILED` + erreur sinon |

Configuration (Paramètres → Matériel, permission `hardware.manage`) :
mode, hôte/port imprimante caisse, hôte/port imprimante cuisine,
largeur papier 58 ou 80 mm, activation du tiroir-caisse.
Permissions : `hardware.view` (état, jobs, recherche code-barres),
`hardware.print` (tickets caisse/cuisine/test), `hardware.manage`
(configuration + ouverture tiroir, auditée).

## Tickets

- **Reçu caisse** : nom/adresse/téléphone du restaurant (profil
  restaurant), numéro de commande, table/client, lignes, sous-total,
  TVA, remise, total, paiements, pied de ticket configurable.
- **Ticket cuisine** : numéro, table, quantités et notes par plat —
  aucun prix.
- Texte encodé en latin-1/cp1252 (accents français) ; les caractères
  hors jeu sont remplacés, jamais d'erreur d'encodage en plein service.

## Code-barres produit

Chaque produit peut porter un `barcode` unique (optionnel). Au POS,
scanner ou taper le code puis Entrée ajoute le produit au panier
(recherche serveur, produit indisponible refusé). Un code inconnu
affiche une erreur claire ; un doublon de code-barres entre produits
est refusé à la création/modification (409).

## Premier essai sur matériel réel (à faire sur place)

1. Brancher l'imprimante en réseau, relever son IP, configurer
   mode `network` + hôte/port dans Paramètres → Matériel.
2. « Ticket de test » caisse puis cuisine : vérifier accents,
   largeur, coupe papier.
3. Activer le tiroir, tester l'ouverture (permission manager).
4. Imprimer un reçu réel et un ticket cuisine depuis une commande.
5. Si échec : le job `FAILED` affiche l'erreur (connexion refusée,
   timeout) ; repasser en simulation le temps de corriger — le
   service continue, les tickets restent consultables dans les jobs.

Limites connues : pas d'USB/série direct (réseau uniquement), pas de
retour d'état imprimante (papier/encre) en ESC/POS basique, pas
d'impression d'images/logo.
