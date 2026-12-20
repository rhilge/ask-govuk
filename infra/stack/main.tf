terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = { project = "ask-govuk", managed_by = "terraform" }
  }
}

variable "region" {
  type    = string
  default = "eu-west-2"
}

data "aws_caller_identity" "current" {}

# Amazon Titan Text Embeddings v2 produces 1024-dimension vectors by default.
variable "embedding_dimension" {
  type    = number
  default = 1024
}

resource "aws_s3vectors_vector_bucket" "this" {
  vector_bucket_name = "ask-govuk-${data.aws_caller_identity.current.account_id}"
}

resource "aws_s3vectors_index" "chunks" {
  vector_bucket_name = aws_s3vectors_vector_bucket.this.vector_bucket_name
  index_name         = "govuk-chunks"
  data_type          = "float32"
  dimension          = var.embedding_dimension
  distance_metric    = "cosine"

  # The text and citation fields are returned with results but never filtered on.
  metadata_configuration {
    non_filterable_metadata_keys = ["text", "title", "section", "url", "updated"]
  }
}

output "vector_bucket_name" {
  value = aws_s3vectors_vector_bucket.this.vector_bucket_name
}

output "index_name" {
  value = aws_s3vectors_index.chunks.index_name
}
