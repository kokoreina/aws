output "kb_bucket_name" {
  description = "S3 bucket for markdown knowledge base documents."
  value       = aws_s3_bucket.kb_docs.bucket
}

output "dynamodb_table_name" {
  description = "DynamoDB table for RAG session memory."
  value       = aws_dynamodb_table.memory.name
}

output "region" {
  description = "AWS region used by this Terraform workspace."
  value       = var.aws_region
}

output "bedrock_kb_role_arn" {
  description = "IAM role ARN to select when creating Bedrock Knowledge Base manually."
  value       = aws_iam_role.bedrock_kb.arn
}
