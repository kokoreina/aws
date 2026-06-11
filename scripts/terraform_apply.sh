#!/usr/bin/env bash
set -euo pipefail

cd infra
terraform init
terraform apply -var="aws_region=${AWS_REGION:-us-east-1}" -var="project_name=${PROJECT_NAME:-w4-ai-rag}"
