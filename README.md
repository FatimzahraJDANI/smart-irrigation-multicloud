# Smart Irrigation — Architecture Multi-Cloud

Ce dépôt contient une application d'irrigation intelligente avec Azure comme plateforme opérationnelle, Google Cloud pour l'analytique/IA et AWS pour la météo, la sauvegarde et la reprise après sinistre.

> **État du livrable :** le code et les gabarits d'intégration sont fournis. Les ressources cloud ne sont pas créées automatiquement et aucun compte, secret, abonnement, nom de domaine ou endpoint n'est inclus. Il faut renseigner les variables d'environnement et exécuter les déploiements dans vos propres comptes. Les fichiers `YOUR-*` sont des valeurs à remplacer.

## 1. Architecture et flux

1. **Terrain → Azure** : le simulateur `edge/simulator.py` envoie les mesures au IoT Hub. Le routage IoT Hub/Event Hubs déclenche `azure/functions/function_app.py`.
2. **Azure opérationnel** : Functions applique les règles d'alerte et écrit dans Azure Database for PostgreSQL. `api/` expose les données au portail React. `azure/blob/export_to_blob.py` exporte les mesures quotidiennes au format JSONL dans Blob Storage.
3. **Azure → Google Cloud** : `gcp/storage/sync_azure_to_gcs.py` copie les fichiers JSONL du conteneur Blob vers le bucket GCS. `gcp/dataflow/pipeline.py` normalise les événements et les charge dans BigQuery.
4. **Google Cloud analytique** : BigQuery alimente Looker Studio. `gcp/vertex_ai/train_model.py` est un prototype d'entraînement supervisé ; il nécessite une table d'apprentissage étiquetée (`besoin_eau_l`).
5. **AWS météo** : `aws/lambda/weather_to_s3.py` collecte la météo Open-Meteo et archive la réponse JSON dans S3. La fonction doit être déclenchée périodiquement par EventBridge.
6. **AWS continuité** : `aws/backup/backup_postgres_to_s3.sh` sauvegarde PostgreSQL dans S3 avec chiffrement côté serveur. `aws/backup/lifecycle.json` définit le passage vers Glacier/Deep Archive. Le runbook est dans `aws/dr/RESTORE_RUNBOOK.md`.
7. **Utilisateurs** : le portail React présente les vues agriculteur, hydraulicien et trésorier. Le manifest et le service worker ajoutent les fondations PWA. Les SMS sont optionnels via `scripts/send_sms.py`.

## 2. Démarrage local

Prérequis : Docker Desktop et Docker Compose.

```bash
cp .env.example .env
# Modifier au minimum PGPASSWORD dans .env
docker compose up --build
```

- Portail : http://localhost:5173
- API : http://localhost:8000/docs
- Santé : http://localhost:8000/health
- PostgreSQL : localhost:5432

Le service PostgreSQL initialise `azure/db/schema.sql` au premier démarrage. Pour appliquer la migration multi-cloud sur une base existante :

```bash
psql "$DATABASE_URL" -f azure/db/migration_multicloud.sql
```

## 3. Azure

### IoT Hub et Event Hubs

Utiliser le script existant `infra/deploy-azure-iot.ps1` après connexion `az login`, création du groupe de ressources et configuration de l'abonnement. Vérifier les commandes et les quotas/régions de votre abonnement avant exécution. Le script suppose notamment un compte Storage `stirrig<Suffix>` déjà créé.

### Functions

```bash
cd azure/functions
python -m venv .venv
# activer l'environnement puis :
pip install -r requirements.txt
func start
```

Configurer `EVENTHUB_CONNECTION`, `AzureWebJobsStorage`, `FUNCTIONS_WORKER_RUNTIME` et les paramètres PostgreSQL dans les settings de l'application. Utiliser une identité managée et Key Vault en production plutôt que des secrets dans les fichiers.

### Blob Storage

Installer `azure-storage-blob` (voir `scripts/requirements-optional.txt`) et `psycopg`. Configurer `AZURE_STORAGE_CONNECTION_STRING` et `AZURE_BLOB_CONTAINER`, puis exécuter :

```bash
python azure/blob/export_to_blob.py
```

Automatiser ensuite par Azure Functions Timer Trigger ou un ordonnanceur sécurisé.

### API Management

Importer `azure/apim/openapi.yaml` dans APIM, remplacer l'URL backend, puis adapter `azure/apim/policy.xml` avec l'URL OpenID Connect et l'audience réelles de votre fournisseur d'identité. Le XML est un gabarit : ne pas le publier sans configuration JWT valide. Restreindre l'accès direct à Container Apps afin que l'API passe par APIM.

## 4. Google Cloud

Prérequis : projet GCP, APIs Cloud Storage, BigQuery et Dataflow activées, compte de service avec privilèges minimaux. Authentifier avec `gcloud auth application-default login` en développement ou Workload Identity en production.

```bash
export GCP_PROJECT_ID=...
export GCP_BUCKET=...
export GCP_REGION=europe-west1
bash gcp/storage/create_bucket.sh
```

Créer dataset/table BigQuery :

```bash
bq --project_id="$GCP_PROJECT_ID" mk --dataset irrigation
bq mk --project_id="$GCP_PROJECT_ID" --table irrigation.mesures gcp/bigquery/schema.json
```

Copier les exports Azure vers GCS :

```bash
pip install azure-storage-blob google-cloud-storage
python gcp/storage/sync_azure_to_gcs.py
```

Exécuter Dataflow (installer `gcp/dataflow/requirements.txt`) :

```bash
python gcp/dataflow/pipeline.py \
  --input "gs://$GCP_BUCKET/raw/*.jsonl" \
  --project "$GCP_PROJECT_ID" --region "$GCP_REGION" \
  --temp_location "gs://$GCP_BUCKET/dataflow-temp" \
  --dataset irrigation --table mesures
```

Le pipeline est un batch à déclencher après synchronisation. Pour du streaming quasi temps réel, prévoir Pub/Sub comme transport d'événements vers Dataflow et configurer une fenêtre/gestion des événements tardifs.

### Vertex AI et Looker Studio

Le modèle fourni est un prototype et requiert une table d'entraînement BigQuery avec des valeurs réelles `besoin_eau_l`. Évaluer les performances et les biais avant tout usage opérationnel : les prédictions ne commandent pas directement les vannes. Créer ensuite un modèle Vertex AI géré si nécessaire. Connecter Looker Studio au dataset `irrigation` et suivre `gcp/looker/README.md`.

## 5. AWS

### Collecte météo Lambda

Créer un bucket S3 et un rôle Lambda limité à `s3:PutObject` sur le préfixe `weather/*`. Déployer `aws/lambda/weather_to_s3.py` avec `WEATHER_BUCKET`, `WEATHER_LATITUDE`, `WEATHER_LONGITUDE`, `WEATHER_TIMEZONE`, puis créer une règle EventBridge (par exemple toutes les heures). L'API Open-Meteo est utilisée comme source externe.

### Sauvegarde et archivage

Installer AWS CLI et `pg_dump`, configurer les variables PostgreSQL et `AWS_BACKUP_BUCKET`, puis exécuter :

```bash
bash aws/backup/backup_postgres_to_s3.sh
aws s3api put-bucket-versioning --bucket "$AWS_BACKUP_BUCKET" --versioning-configuration Status=Enabled
aws s3api put-bucket-encryption --bucket "$AWS_BACKUP_BUCKET" --server-side-encryption-configuration '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
aws s3api put-bucket-lifecycle-configuration --bucket "$AWS_BACKUP_BUCKET" --lifecycle-configuration file://aws/backup/lifecycle.json
```

Valider les règles de rétention et les coûts Glacier avant activation. Faire régulièrement une restauration test sur une base isolée.

## 6. PWA et SMS

Le portail contient `frontend/public/manifest.webmanifest`, `frontend/public/sw.js` et l'enregistrement du service worker en production. Le cache est volontairement limité aux ressources statiques : les données API ne sont pas mises en cache hors ligne pour éviter d'afficher des mesures périmées.

Pour SMS, renseigner les variables Twilio et installer `twilio` :

```bash
python scripts/send_sms.py "Alerte irrigation : fuite probable sur P02"
```

Ne pas intégrer les identifiants Twilio dans le frontend. En production, envoyer les SMS depuis un service backend, avec consentement, limitation de débit et journalisation.

## 7. Sécurité et exploitation

- Utiliser Key Vault / Azure Managed Identity, GCP Secret Manager / Workload Identity et AWS Secrets Manager / IAM Roles.
- Ne jamais committer `.env`, `local.settings.json`, clés JSON de service account ou clés AWS.
- Activer TLS, RBAC, journaux d'audit, alertes de coûts et restrictions réseau.
- Le JWT est validé dans le gabarit APIM ; remplacer les placeholders et protéger l'origine Container Apps.
- Configurer Azure Monitor, Cloud Monitoring et CloudWatch avec des alertes sur erreurs, latence, retard Dataflow, échecs de sauvegarde et coûts.
- Les seuils de sécheresse/fuite sont des valeurs de démonstration à calibrer selon les capteurs, les cultures et les parcelles.
- Les cibles RPO/RTO du runbook sont des propositions, pas des garanties mesurées.

## 8. CI/CD

Le workflow `.github/workflows/ci.yml` vérifie la compilation Python et construit le frontend à chaque push/PR. Les déploiements cloud ne sont volontairement pas automatisés tant que les identités, environnements et approbations ne sont pas définis.

## 9. Arborescence ajoutée

- `azure/blob/` : export de données vers Blob Storage.
- `azure/apim/` : contrat OpenAPI et politique APIM.
- `gcp/` : synchronisation GCS, pipeline Dataflow, schéma/requêtes BigQuery, prototype Vertex AI, guide Looker Studio.
- `aws/` : Lambda météo, sauvegarde S3, cycle Glacier et runbook de reprise.
- `scripts/` : notification SMS facultative.
- `frontend/public/` : manifest PWA et service worker.
- `.github/workflows/` : intégration continue.

## 10. Tours d'eau, volume réellement consommé et facturation

Cette version ajoute les opérations métier manquantes dans l'API et le portail :

- `GET /adherents` et `POST /adherents` : gestion de base des adhérents. `PATCH /parcelles/{id}/adherent?adherent_id=...` rattache une parcelle à son adhérent afin que sa consommation soit facturable.
- `GET /tours-eau` et `POST /tours-eau` : consultation et planification d'un tour d'eau. L'API vérifie l'existence de la parcelle, l'ordre des dates et refuse deux tours qui se chevauchent sur la même parcelle.
- `GET /factures` et `POST /factures/generer` : génération d'une facture pour un adhérent et une période, à partir du volume enregistré sur toutes ses parcelles. Une deuxième facture pour le même adhérent et la même période est refusée.
- `PATCH /factures/{id}/statut?statut=payee` : mise à jour du statut d'une facture.

### Méthode de calcul du volume

Le débit reçu par le simulateur est exprimé en m³/h. À chaque nouvelle mesure, Azure Function recherche la mesure précédente de la même parcelle et intègre le débit moyen des deux mesures :

`volume_litres = ((débit_précédent + débit_courant) / 2) × durée_en_heures × 1 000`

Le premier point ne produit pas de volume. Les intervalles nuls, négatifs ou supérieurs à 30 minutes ne sont pas intégrés : cela évite de facturer une durée entière lors d'une coupure de télémétrie. Pour une facturation fiable, le simulateur doit donc envoyer des mesures régulières et le débitmètre réel doit être étalonné. La méthode est une intégration numérique approchée, pas une lecture directe d'un compteur volumétrique.

### Appliquer la migration sur une base existante

La migration est additive et conserve les tables existantes :

```bash
psql "$DATABASE_URL" -f azure/db/migration_multicloud.sql
```

Pour une nouvelle base Docker, `schema.sql` est appliqué à l'initialisation du volume PostgreSQL. Si la base a déjà été initialisée, exécuter explicitement le script de migration :

```bash
docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < azure/db/migration_multicloud.sql
```

### Utilisation dans le portail

- Espace **Hydraulicien** : choisir une parcelle, les dates et le volume alloué pour créer un tour d'eau. Les chevauchements sont refusés par l'API.
- Espace **Trésorier** : choisir l'adhérent, la période et le tarif en MAD/m³ pour calculer et émettre une facture. Le portail affiche le volume consommé, le montant et permet de marquer une facture comme payée.

Le tarif est fourni par l'utilisateur au moment de la génération ; aucun tarif réglementaire n'est supposé. La facturation ne peut pas reconstituer rétroactivement les volumes des anciennes mesures qui ne contiennent pas de volume intégré : elles contribuent pour zéro jusqu'à ce que les nouvelles mesures régulières arrivent.
