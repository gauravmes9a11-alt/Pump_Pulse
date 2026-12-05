$ErrorActionPreference = "Stop"

if (-not $env:PROJECT_ID) {
    throw "Set `$env:PROJECT_ID before running deploy.ps1"
}
$Region = if ($env:REGION) { $env:REGION } else { "asia-south1" }
$ServiceName = if ($env:SERVICE_NAME) { $env:SERVICE_NAME } else { "pumppulse-ai" }
$GeminiKey = if ($env:GEMINI_API_KEY) { $env:GEMINI_API_KEY } else { "" }

gcloud config set project $env:PROJECT_ID
gcloud services enable run.googleapis.com cloudbuild.googleapis.com firestore.googleapis.com

try {
    gcloud firestore databases create --location=$Region --type=firestore-native
} catch {
    Write-Host "Firestore database already exists or skipped."
}

gcloud run deploy $ServiceName `
    --source . `
    --region $Region `
    --platform managed `
    --allow-unauthenticated `
    --set-env-vars "GOOGLE_CLOUD_PROJECT=$($env:PROJECT_ID),GEMINI_API_KEY=$GeminiKey,CONFIDENCE_THRESHOLD=0.82"
