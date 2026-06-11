variable "aws_region" {
  description = "AWS region for the lab resources."
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Project name used for resource naming."
  type        = string
  default     = "w4-ai-rag"
}

variable "kb_bucket_name" {
  description = "Optional custom S3 bucket name for knowledge base markdown docs. Leave empty to generate a globally unique name."
  type        = string
  default     = ""
}

variable "embedding_model_id" {
  description = "Bedrock embedding model used by the Knowledge Base."
  type        = string
  default     = "amazon.titan-embed-text-v2:0"
}
