# Plan de reprise (Disaster Recovery)

## Objectifs à valider avec le métier
- RPO cible proposé: 24 heures (sauvegarde quotidienne); à réduire si la perte de données admissible est moindre.
- RTO cible proposé: 4 heures; à confirmer par un exercice de restauration.

## Sauvegarde
1. Exécuter `aws/backup/backup_postgres_to_s3.sh` chaque nuit via EventBridge Scheduler ou un runner sécurisé.
2. Activer le versioning et le chiffrement par défaut du bucket S3.
3. Appliquer `lifecycle.json` après validation de la politique de rétention.
4. Vérifier quotidiennement le statut et tester une restauration périodiquement.

## Restauration
1. Déclarer l'incident et isoler les identifiants compromis.
2. Choisir un point de restauration et récupérer l'objet S3 (restauration Glacier préalable si nécessaire).
3. Créer une instance PostgreSQL propre et restreindre son accès réseau.
4. Restaurer avec `pg_restore --clean --if-exists --no-owner --dbname="$DATABASE_URL" fichier.dump`.
5. Vérifier les tables, les volumes, les dernières mesures et les permissions.
6. Basculer l'API après validation fonctionnelle; conserver l'instance source pour analyse.

Ne jamais considérer une sauvegarde comme valide avant un test réel de restauration.
