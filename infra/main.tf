locals {
  name_prefix = replace(lower(var.project_name), "_", "-")
  kb_bucket_name = var.kb_bucket_name != "" ? var.kb_bucket_name : (
    "${local.name_prefix}-kb-docs-${random_id.bucket_suffix.hex}"
  )

  common_tags = {
    Project = var.project_name
    Week    = "W4"
  }
}

data "aws_caller_identity" "current" {}

# Random suffix keeps the S3 bucket name globally unique for each AWS account/lab run.
resource "random_id" "bucket_suffix" {
  byte_length = 4
}

# S3 bucket stores markdown documents that will be used as the Bedrock Knowledge Base data source.
resource "aws_s3_bucket" "kb_docs" {
  bucket = local.kb_bucket_name

  tags = merge(local.common_tags, {
    Name = local.kb_bucket_name
  })
}

# Block all public access because knowledge base documents are private training/demo data.
resource "aws_s3_bucket_public_access_block" "kb_docs" {
  bucket = aws_s3_bucket.kb_docs.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Enable versioning so students can recover earlier document versions during the lab.
resource "aws_s3_bucket_versioning" "kb_docs" {
  bucket = aws_s3_bucket.kb_docs.id

  versioning_configuration {
    status = "Enabled"
  }
}

# Encrypt uploaded knowledge base documents at rest with S3-managed encryption.
resource "aws_s3_bucket_server_side_encryption_configuration" "kb_docs" {
  bucket = aws_s3_bucket.kb_docs.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# IAM trust policy allows the Bedrock service to assume this role for Knowledge Base ingestion and retrieval.
data "aws_iam_policy_document" "bedrock_kb_assume_role" {
  statement {
    effect = "Allow"

    principals {
      type        = "Service"
      identifiers = ["bedrock.amazonaws.com"]
    }

    actions = ["sts:AssumeRole"]

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }

    condition {
      test     = "ArnLike"
      variable = "aws:SourceArn"
      values   = ["arn:aws:bedrock:${var.aws_region}:${data.aws_caller_identity.current.account_id}:knowledge-base/*"]
    }
  }
  
}

# IAM role to select when creating the Bedrock Knowledge Base in the AWS Console.
resource "aws_iam_role" "bedrock_kb" {
  name               = "${local.name_prefix}-bedrock-kb-role"
  assume_role_policy = data.aws_iam_policy_document.bedrock_kb_assume_role.json

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-bedrock-kb-role"
  })
}

# IAM policy grants Bedrock permission to read markdown docs from S3 and invoke the embedding model.
data "aws_iam_policy_document" "bedrock_kb_permissions" {
  statement {
    sid    = "ReadKnowledgeBaseDocuments"
    effect = "Allow"

    actions = [
      "s3:GetObject",
      "s3:ListBucket",
    ]

    resources = [
      aws_s3_bucket.kb_docs.arn,
      "${aws_s3_bucket.kb_docs.arn}/*",
    ]
  }

  statement {
    sid    = "InvokeEmbeddingModel"
    effect = "Allow"

    actions = [
      "bedrock:InvokeModel",
    ]

    resources = [
      "arn:aws:bedrock:${var.aws_region}::foundation-model/amazon.titan-embed-text-v1",
      "arn:aws:bedrock:${var.aws_region}::foundation-model/amazon.titan-embed-text-v2:0"
    ]
  }
  statement {
  sid    = "AllowS3Vectors"
  effect = "Allow"

  actions = [
    "s3vectors:*"
  ]

  resources = ["*"]
}
}

# Managed policy keeps the Bedrock Knowledge Base permissions readable and easy to review.
resource "aws_iam_policy" "bedrock_kb" {
  name        = "${local.name_prefix}-bedrock-kb-policy"
  description = "Allow Bedrock Knowledge Base to read S3 documents and use the embedding model."
  policy      = data.aws_iam_policy_document.bedrock_kb_permissions.json

  tags = local.common_tags
}

# Attach the Knowledge Base policy to the Bedrock service role.
resource "aws_iam_role_policy_attachment" "bedrock_kb" {
  role       = aws_iam_role.bedrock_kb.name
  policy_arn = aws_iam_policy.bedrock_kb.arn
}

# DynamoDB table stores session memory for the RAG app, keyed by session_id.
resource "aws_dynamodb_table" "memory" {
  name         = "w4-ai-memory"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "session_id"

  attribute {
    name = "session_id"
    type = "S"
  }

  tags = merge(local.common_tags, {
    Name = "w4-ai-memory"
  })
}
