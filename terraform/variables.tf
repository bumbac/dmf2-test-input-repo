variable "subscription_id" {
  description = "Azure subscription ID"
  type        = string
  sensitive   = true
}

variable "resource_group_name" {
  description = "Name of the resource group"
  type        = string
  default     = "rg-test-gitapp"
}

variable "location" {
  description = "Azure region for resources"
  type        = string
  default     = "East US"
}

variable "app_service_plan_name" {
  description = "Name of the App Service Plan"
  type        = string
  default     = "asp-gitapp"
}

variable "app_service_name" {
  description = "Name of the App Service"
  type        = string
  default     = "app-gitapp"
}

variable "container_registry_name" {
  description = "Name of the Container Registry (must be globally unique, lowercase alphanumeric)"
  type        = string
  default     = "acrgiapp"
}

variable "docker_image_name" {
  description = "Docker image name in container registry"
  type        = string
  default     = "gitapp"
}

variable "docker_image_tag" {
  description = "Docker image tag"
  type        = string
  default     = "latest"
}

variable "environment_variables" {
  description = "Environment variables for the app"
  type        = map(string)
  default = {
    "WEBSITES_PORT" = "8000"
  }
  sensitive = true
}
