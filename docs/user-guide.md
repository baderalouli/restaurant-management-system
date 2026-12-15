# Guide utilisateur — Système de gestion de restaurant

Guide de la **première version (Milestone 1)** : connexion, prise de commande (POS),
cuisine, paiement et reçu. Les fonctions marquées **« à venir »** ne sont pas encore
disponibles dans cette version — elles arriveront dans les prochaines étapes.

Langue de l'interface : français. Devise : dirham marocain (MAD / DH).

## 1. Connexion

1. Ouvrez l'application sur l'ordinateur du restaurant.
2. Saisissez votre nom d'utilisateur et votre mot de passe fournis par le responsable.
3. Cliquez sur **Se connecter**.

Chaque employé a son propre compte et son rôle (caissier, serveur, cuisine, manager…).
L'application n'affiche que les fonctions autorisées pour votre rôle : par exemple,
un compte cuisine ne voit pas la caisse, et seul un manager peut annuler une commande.
Ne partagez jamais votre mot de passe.

> En développement uniquement, des comptes de test existent (voir le `README.md`,
> section « Dev seed accounts — DEV ONLY »). Ils ne doivent jamais être utilisés
> dans un vrai restaurant.

## 2. Prendre une commande (POS)

Rôles concernés : serveur, caissier, manager.

1. Ouvrez l'écran **Commandes / POS**.
2. Créez une nouvelle commande.
3. Ajoutez les produits un par un (touchez/cliquez le produit, ajustez la quantité).
   Vous pouvez ajouter une remarque sur un article, par exemple « sans oignon ».
4. Vérifiez le total affiché : il est calculé automatiquement (articles, taxes,
   remise éventuelle). Vous n'avez jamais à calculer le total à la main.
5. Cliquez sur **Confirmer**, puis sur **Envoyer en cuisine**.

La commande suit ensuite son parcours : confirmée → envoyée en cuisine → en
préparation → prête → servie → terminée après paiement.

**Annulation :** seul un manager (ou le propriétaire) peut annuler une commande,
avec un motif obligatoire. Demandez à votre manager si un client annule.

## 3. Écran cuisine

Rôle concerné : cuisine (et manager).

1. Ouvrez l'écran **Cuisine** : il liste les commandes envoyées en cuisine et celles
   en préparation, avec le détail des articles et les remarques.
2. Quand vous commencez un plat, passez la commande en **En préparation**.
3. Quand tout est prêt, passez-la en **Prête** : le service sait qu'il peut servir.

Mettez le statut à jour au fur et à mesure : c'est ce qui évite les plats oubliés
et les clients qui attendent sans nouvelles.

## 4. Paiement

Rôles concernés : caissier, manager.

1. Ouvrez la commande à encaisser (statut **Servie**).
2. Cliquez sur **Payer** et choisissez le moyen de paiement : **espèces** ou **carte**.
3. En espèces : saisissez le montant reçu ; l'application calcule automatiquement
   la monnaie à rendre.
4. Validez : la commande passe en **Terminée**.

Si le montant reçu est inférieur au total, l'application refuse le paiement :
vérifiez le montant avec le client avant de recommencer.

## 5. Reçu (ticket)

Après le paiement, l'écran **Reçu** affiche le détail : articles, quantités, prix,
taxes, remise, total, moyen de paiement et monnaie rendue. Vous pouvez l'imprimer
depuis cet écran avec l'imprimante configurée sur l'ordinateur.

> L'impression directe sur imprimante thermique de caisse (ticket 80 mm, ouverture
> du tiroir-caisse) est **à venir** dans une étape ultérieure.

## 6. Tableau de bord

Rôles concernés : propriétaire, manager (vue limitée pour le caissier).

Le tableau de bord affiche les chiffres réels de la journée : recettes, nombre de
commandes et répartition par statut. S'il n'y a encore aucune commande, il affiche
zéro — c'est normal, ce ne sont pas des chiffres de démonstration.

## Fonctions à venir (pas encore disponibles)

- **Plan de salle :** zones et tables avec statuts (libre/occupée/réservée/
  addition demandée), assignation du serveur ; une commande sur place occupe la
  table et la libère à la fin.
- **Réservations :** création avec contrôle des chevauchements et de la capacité,
  confirmation, installation du client (ouvre une commande sur la table),
  annulation / absent.
- **À venir :** stock, recettes (fiches techniques) et fournisseurs.
- **Caisse :** ouverture avec fond, mouvements (entrée/sortie/dépense),
  fermeture avec comptage et écart calculé, rapport Z imprimable.
  Les remboursements sont des écritures négatives avec motif (manager).
- **Clients :** fiches clients, historique des commandes, points de fidélité
  (1 point par tranche de 10 MAD sur commande terminée).
- **Livraison :** zones et frais, assignation du livreur, suivi des statuts
  jusqu'à la livraison.
- **Employés :** fiches, comptes et rôles, horaires (shifts), pointage
  entrée/sortie.
- **Rapports :** ventes par période/produit/catégorie/serveur/paiement,
  TVA, valeur du stock, exports CSV et PDF.
- **À venir :** installateur Windows (configuration vérifiée, build à tester sur Windows).

## En cas de problème

- **« Accès refusé » / fonction invisible :** votre rôle ne permet pas cette action.
  Demandez à votre manager plutôt que d'utiliser le compte d'un collègue.
- **Total qui semble incorrect :** ne modifiez pas le prix à la main ; signalez-le au
  manager, qui vérifiera le prix du produit dans le catalogue.
- **Commande envoyée en cuisine par erreur :** prévenez immédiatement la cuisine et
  le manager (annulation possible uniquement par un manager, avec motif).
- **Application qui ne répond plus :** notez le numéro de la commande en cours avant
  de redémarrer, puis prévenez le responsable.

## Stock, recettes, fournisseurs (Milestone 3)

- **Stock** : ingrédients, stock actuel/minimum, alertes stock bas, valeur du
  stock, mouvements (entrée/sortie/perte/ajustement avec raison obligatoire).
- **Recettes** : fiche technique par produit (quantité par portion, % de
  perte), coût matière et marge calculés par le serveur. Quand une commande
  est terminée, les ingrédients sont déduits automatiquement ; si le stock
  est insuffisant, la commande ne peut pas être terminée (sauf dérogation
  manager tracée dans l'audit).
- **Fournisseurs & achats** : fournisseurs, bons de commande, réception
  partielle ou totale qui met le stock et le coût moyen à jour.

## Commande par QR code (Milestone 3.5)

- **QR codes** (menu latéral) : générer/régénérer/désactiver le QR de chaque
  table, télécharger le PNG ou l'imprimer, régler l'activation, la
  confirmation du personnel avant cuisine, le QR à emporter et l'URL publique.
  Le code n'est affiché qu'une fois ; régénérer invalide l'ancien.
- Le client scanne, voit le menu sur son téléphone (sans compte), commande
  avec notes par plat, et suit sa commande sur la même page.
- **Notifications** : chaque commande QR crée une notification (badge rouge
  dans le menu) ; la commande apparaît dans Commandes avec le badge « QR »,
  en brouillon si la confirmation du personnel est activée.

## Notifications, temps réel et sauvegardes (Milestone 6)

- **Notifications** : commandes QR, commandes prêtes en cuisine, stock
  faible, rappels de réservation, sauvegardes. Chaque utilisateur voit
  celles de son rôle, les marque lues pour lui-même, et peut désactiver
  un type dans « Mes préférences ».
- **Temps réel** : l'indicateur en bas du menu montre l'état de la
  connexion. Cuisine, commandes, plan de salle et notifications se
  mettent à jour instantanément ; si la connexion tombe, l'application
  continue en actualisation automatique.
- **Sauvegardes** (manager et plus) : sauvegarde automatique quotidienne
  par défaut, création manuelle, téléchargement, vérification d'intégrité.
  La **restauration** est réservée au propriétaire/administrateur, exige
  de taper `RESTAURER`, et crée d'abord une copie de sécurité de la base
  actuelle. Voir `docs/backup-restore.md`.

## Première installation, matériel, hors-ligne (Milestone 8)

- **Première installation** : à la première ouverture (base vide),
  l'assistant demande les informations du restaurant puis crée le
  compte administrateur. Ensuite, connexion normale. Le profil du
  restaurant (nom, adresse, téléphone, pied de ticket) se modifie dans
  Paramètres.
- **Imprimantes** (Paramètres → Matériel, manager) : par défaut le mode
  **simulation** est actif — aucun ticket réel n'est imprimé, les
  tickets sont enregistrés et consultables. Pour une imprimante
  thermique réseau, passer en mode réseau et saisir IP/port caisse et
  cuisine, puis « Ticket de test ». Depuis une commande : boutons
  « Ticket caisse » et « Ticket cuisine ». L'ouverture du tiroir-caisse
  est réservée au manager et tracée.
- **Code-barres** : au POS, scanner ou taper le code du produit puis
  Entrée pour l'ajouter au panier.
- **Tableau de bord** : graphiques des 7 derniers jours, commandes par
  statut, paiements du jour, occupation des tables, alertes stock.
- **Rapport par e-mail** (Paramètres, manager) : envoi quotidien ou
  hebdomadaire du rapport des ventes (CSV). Sans serveur SMTP
  configuré, l'envoi est **simulé** (fichier dans la boîte d'envoi
  locale) et affiché comme tel.
- **Hors-ligne** : si le serveur est injoignable au moment de créer une
  commande au POS, elle est mise en file sur le terminal et envoyée
  automatiquement au retour du réseau (bouton « Synchroniser »).
  Les remises et les paiements restent bloqués hors-ligne ; un conflit
  (ex. produit devenu indisponible) est affiché pour décision du manager.
