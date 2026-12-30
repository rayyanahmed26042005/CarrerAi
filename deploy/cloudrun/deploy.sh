# Deploy CareerPilot AI to Google Cloud Run + Cloud Run Job + Cloud Scheduler
# Requires: gcloud CLI authenticated and Secret Manager secrets created.
# Usage: bash deploy/cloudrun/deploy.sh <GCP_PROJECT_ID> <REGION>

set -euo pipefail

PROJECT_ID="${1:-}"
REGION="${2:-asia-south1}"

if [ -z "$PROJECT_ID" ]; then
  echo "Usage: $0 <GCP_PROJECT_ID> [REGION]"
  exit 1
fi

IMAGE="gcr.io/${PROJECT_ID}/careerpilot-backend:latest"

echo "Building backend container..."
gcloud builds submit --tag "$IMAGE" -f Dockerfile.backend . --project "$PROJECT_ID"

echo "Deploying FastAPI service to Cloud Run..."
gcloud run deploy careerpilot-api \
  --image "$IMAGE" \
  --region "$REGION" \
  --platform managed \
  --set-env-vars "APP_ENV=production,STORAGE_DIR=/tmp/storage" \
  --set-secrets "DATABASE_URL=careerpilot-database-url:latest,SECRET_KEY=careerpilot-secret-key:latest,GEMINI_API_KEY=careerpilot-gemini-key:latest,GOOGLE_CLIENT_ID=careerpilot-google-client-id:latest,GOOGLE_CLIENT_SECRET=careerpilot-google-client-secret:latest,GOOGLE_REFRESH_TOKEN=careerpilot-google-refresh-token:latest,TELEGRAM_BOT_KEY=careerpilot-telegram-key:latest" \
  --project "$PROJECT_ID"

echo "Creating/updating Cloud Run Job for durable background scheduling..."
gcloud run jobs deploy careerpilot-worker \
  --image "$IMAGE" \
  --region "$REGION" \
  --command "python" \
  --args "-m,app.worker,--once" \
  --set-env-vars "APP_ENV=production,STORAGE_DIR=/tmp/storage" \
  --set-secrets "DATABASE_URL=careerpilot-database-url:latest,SECRET_KEY=careerpilot-secret-key:latest,GEMINI_API_KEY=careerpilot-gemini-key:latest,GOOGLE_CLIENT_ID=careerpilot-google-client-id:latest,GOOGLE_CLIENT_SECRET=careerpilot-google-client-secret:latest,GOOGLE_REFRESH_TOKEN=careerpilot-google-refresh-token:latest,TELEGRAM_BOT_KEY=careerpilot-telegram-key:latest" \
  --project "$PROJECT_ID"

echo "Scheduling hourly worker trigger via Cloud Scheduler..."
gcloud scheduler jobs create http careerpilot-worker-schedule \
  --location "$REGION" \
  --schedule "0 * * * *" \
  --uri "https://${REGION}-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/${PROJECT_ID}/jobs/careerpilot-worker:run" \
  --http-method POST \
  --oauth-service-account-email "${PROJECT_ID}@appspot.gserviceaccount.com" \
  --project "$PROJECT_ID" || echo "Schedule may already exist."

echo "Deployment complete."
