# Terraform Configuration for Azure Deployment

This Terraform configuration deploys the GitHub Webhook Touch Bot to Azure App Service.

## Prerequisites

1. Azure CLI installed and authenticated: `az login`
2. Terraform installed (v1.0+)
3. Your Azure subscription ID
4. Environment variables for the app (GITHUB_PAT, WEBHOOK_SECRET, etc.)

## Architecture

- **Resource Group**: `rg-test-gitapp` (customizable)
- **Container Registry**: Basic tier for storing Docker images
- **App Service Plan**: B1 (Basic 1 - minimal compute: 1 vCPU, 1.75GB RAM)
- **App Service**: Linux container running on port 8000
- **HTTPS**: Enabled by default

## Setup Instructions

### 1. Configure Terraform Variables

Create `terraform.tfvars` from the example:

```bash
cp terraform.tfvars.example terraform.tfvars
```

Edit `terraform.tfvars` and set:
- `subscription_id`: Your Azure subscription ID
- `environment_variables`: Add your GITHUB_PAT and WEBHOOK_SECRET (keep these secret!)

### 2. Initialize and Apply Terraform

```bash
# Initialize Terraform
terraform init

# Review the plan
terraform plan

# Apply the configuration
terraform apply
```

### 3. Build and Push Docker Image

The App Service is configured with a system-assigned managed identity that can pull images from the Container Registry. To push the image, use the deploy script (or Azure CLI):

```bash
# Using the provided deployment script (requires Azure CLI login)
../scripts/deploy.sh

# OR manually with Azure CLI
ACR_NAME=$(terraform output -raw container_registry_login_server | cut -d. -f1)
az acr build --registry $ACR_NAME --image gitapp:latest ..
```

### 4. Get the App URL

```bash
terraform output app_service_url
```

The app will be available at: `https://<your-app-name>.azurewebsites.net`

## Health Check

```bash
curl https://<your-app-name>.azurewebsites.net/health
```

## Webhook Configuration

Set your GitHub webhook to point to:
```
https://<your-app-name>.azurewebsites.net/webhook
```

## Cleanup

To remove all resources:

```bash
terraform destroy
```

## Notes

- The B1 App Service Plan is the minimal tier suitable for low-traffic webhook processing
- Container Registry uses Basic SKU (limited storage and builds)
- HTTPS is enforced for security
- The app listens on port 8000 (configured via WEBSITES_PORT)
- Temporary files and git clones are cleaned up after each webhook request
- **Managed Identity**: The App Service has a system-assigned managed identity with AcrPull role on the Container Registry. This allows it to pull images without storing credentials as environment variables, improving security.
