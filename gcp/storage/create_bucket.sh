#!/usr/bin/env bash
set -euo pipefail
: "${GCP_PROJECT_ID:?Définir GCP_PROJECT_ID}"
: "${GCP_BUCKET:?Définir GCP_BUCKET}"
: "${GCP_REGION:=europe-west1}"
gcloud config set project "$GCP_PROJECT_ID"
gsutil mb -p "$GCP_PROJECT_ID" -l "$GCP_REGION" "gs://$GCP_BUCKET" || true
gsutil versioning set on "gs://$GCP_BUCKET"
gsutil uniformbucketlevelaccess set on "gs://$GCP_BUCKET"
echo "Bucket prêt: gs://$GCP_BUCKET (accès uniforme, versioning activé)"
