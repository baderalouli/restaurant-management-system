# Sauvegarde et restauration (Milestone 6)

## Ce qu'est une sauvegarde

Une archive `rms-backup-AAAAmmjj-HHMMSS-xxxxxxxx.zip` (`.zip.enc` si le
chiffrement est activé) contenant :

- `database.sqlite3` (ou `database.dump` au format custom PostgreSQL) —
  instantané cohérent pris avec l'API de sauvegarde SQLite / `pg_dump` ;
- `manifest.json` — version de l'application, date, dialecte, empreinte
  SHA-256 et taille du fichier base, nombre de lignes par table, révision
  Alembic, configuration non secrète (nom du restaurant, devise).
  **Aucun secret** (ni `SECRET_KEY`, ni mot de passe) n'est dans l'archive.

Une sauvegarde n'est marquée **Réussie** qu'après réouverture et
vérification complète : CRC du zip, manifeste, SHA-256 du contenu,
`PRAGMA integrity_check` (SQLite) ou `pg_restore --list` (PostgreSQL),
tables requises présentes et comptes de lignes conformes au manifeste.
Tout échec est enregistré (statut Échouée), audité et notifié.

## Automatique et manuelle

- **Automatique** : activée par défaut, toutes les 24 h, 14 sauvegardes
  conservées (réglable dans l'écran **Sauvegardes**, permissions
  `backups.view/manage` — manager et plus). Le planificateur tourne dans
  le backend (`SCHEDULER_ENABLED`, vérification chaque minute).
- **Manuelle** : bouton « Créer une sauvegarde maintenant ».
- **Rétention** : au-delà du nombre conservé, les plus anciennes
  sauvegardes réussies sont supprimées. Les copies de sécurité
  (SAFEGUARD) et la dernière sauvegarde réussie ne sont jamais supprimées
  automatiquement.
- **Chiffrement (optionnel)** : définir `BACKUP_ENCRYPTION_KEY` (clé
  Fernet) dans l'environnement du serveur. Sans la clé, une archive
  chiffrée ne peut être ni vérifiée ni restaurée — conservez la clé
  ailleurs que sur le serveur (gestionnaire de mots de passe).
- Les fichiers vivent dans `BACKUP_DIR` (défaut `./backups`, jamais
  commité). Copiez-les régulièrement hors de la machine (disque externe,
  cloud) : une sauvegarde sur le même disque ne protège pas d'une panne
  disque.

## Restauration (procédure)

Permission requise : `backups.restore` (**SUPER_ADMIN / OWNER** par
défaut — pas le manager). Dans l'écran **Sauvegardes** :

1. Choisissez la sauvegarde, cliquez **Restaurer…**.
2. Tapez `RESTAURER` pour confirmer.
3. Le serveur vérifie d'abord l'archive (intégrité + empreinte comparée à
   celle enregistrée à la création).
4. Il crée une **copie de sécurité vérifiée** de la base actuelle
   (kind `SAFEGUARD`) — rien n'est écrasé avant.
5. Il remplace la base, exécute les migrations Alembic (`upgrade head`)
   pour les sauvegardes d'anciennes versions, et revérifie l'intégrité.
6. En cas d'échec à n'importe quelle étape après le remplacement, il
   **revient automatiquement à la copie de sécurité** et signale l'erreur.
7. L'opération est auditée (`backup_restored`) et notifiée dans la base
   restaurée ; la copie de sécurité y est référencée pour un retour
   arrière manuel si besoin.

Après une restauration, les utilisateurs doivent se reconnecter (les
sessions de l'ancienne base peuvent ne plus exister).

## Exercice de restauration (drill) — à faire régulièrement

Objectif : prouver qu'une sauvegarde redémarre sur une installation
propre, pas seulement qu'un fichier existe.

1. Créez une sauvegarde manuelle et téléchargez-la.
2. Sur une machine/dossier de test : installez le backend, créez une base
   vide, démarrez l'API, créez le compte admin (seed de dev ou compte
   réel), copiez l'archive dans `BACKUP_DIR`.
3. Dans l'écran **Sauvegardes**, cliquez **Importer une sauvegarde** et
   choisissez l'archive téléchargée : elle est vérifiée (intégrité,
   empreinte, dialecte) avant d'être enregistrée comme restaurable.
4. Restaurez depuis l'écran Sauvegardes, reconnectez-vous, vérifiez :
   produits, dernières commandes, caisse, utilisateurs.
5. Notez la date et le résultat de l'exercice (qui, quelle archive,
   durée). Répétez au moins chaque trimestre et après chaque changement
   de serveur.

L'exercice automatisé équivalent (sauvegarde → suppression d'un produit →
restauration → produit revenu, copie de sécurité présente, audit +
notification) tourne dans
`tests/backend/test_m6_backup_notifications_realtime.py`.

## PostgreSQL

Avec `DATABASE_URL=postgresql+psycopg://…`, la sauvegarde utilise
`pg_dump --format=custom` et la restauration `pg_restore --clean
--if-exists` ; les outils clients PostgreSQL doivent être installés sur
le serveur. Ce chemin est implémenté mais **non testé dans
l'environnement de développement actuel** (pas de PostgreSQL disponible)
— le valider lors du Milestone 7 avant de s'y fier en production.
