#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
TERRAFORM_DIR="$PROJECT_ROOT/terraform"

echo "🚀 Deploying GitHub Webhook Touch Bot to Azure"
echo ""

# Check if terraform is initialized
if [ ! -d "$TERRAFORM_DIR/.terraform" ]; then
    echo "❌ Terraform not initialized. Running terraform init..."
    cd "$TERRAFORM_DIR"
    terraform init
    cd "$PROJECT_ROOT"
fi

# Get outputs from Terraform
echo "📋 Getting Azure Container Registry details..."
ACR_LOGIN_SERVER=$(cd "$TERRAFORM_DIR" && terraform output -raw container_registry_login_server 2>/dev/null || echo "")

if [ -z "$ACR_LOGIN_SERVER" ]; then
    echo "❌ Could not get Container Registry details. Did you run 'terraform apply'?"
    exit 1
fi

# Extract ACR name from login server
ACR_NAME=$(echo "$ACR_LOGIN_SERVER" | cut -d. -f1)

# Build Docker image
echo "🔨 Building Docker image..."
docker build -t gitapp:latest "$PROJECT_ROOT"

# Push image to ACR using Azure CLI (uses current Azure login credentials)
echo "📤 Pushing image to $ACR_LOGIN_SERVER..."
az acr build --registry "$ACR_NAME" --image gitapp:latest "$PROJECT_ROOT"

echo ""
echo "✅ Deployment complete!"
echo ""
echo "App URL: $(cd "$TERRAFORM_DIR" && terraform output -raw app_service_url 2>/dev/null)"
echo ""
echo "💡 Tip: The App Service may take a few moments to pull and start the new image."
echo "📊 Check deployment status in Azure Portal or with:"
echo "   az webapp deployment container config --name <app-name> --resource-group rg-test-gitapp"
