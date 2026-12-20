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

# The repo uses GitHub's immutable subject claim (owner and repo IDs, not just names), so the trust
# policy keeps working through renames and cannot be taken over by someone reusing the name.
# Check with: gh api repos/rhilge/ask-govuk/actions/oidc/customization/sub
variable "github_sub_prefix" {
  type    = string
  default = "repo:rhilge@371468877/ask-govuk@1504536007"
}

# AWS Budgets bills in USD; 13 USD is roughly the 10 GBP ceiling.
variable "monthly_budget_usd" {
  type    = number
  default = 13
}

variable "alert_email" {
  type    = string
  default = "rhilge@pm.me"
}

resource "aws_budgets_budget" "monthly" {
  name         = "ask-govuk-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  dynamic "notification" {
    for_each = [
      { threshold = 50, type = "ACTUAL" },
      { threshold = 80, type = "ACTUAL" },
      { threshold = 100, type = "FORECASTED" },
    ]
    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value.threshold
      threshold_type             = "PERCENTAGE"
      notification_type          = notification.value.type
      subscriber_email_addresses = [var.alert_email]
    }
  }
}

# GitHub Actions authenticates with short-lived OIDC tokens, so no AWS keys are stored in GitHub.
# An account can hold only one provider per URL, and this one already exists, so look it up
# rather than manage it here.
data "aws_iam_openid_connect_provider" "github" {
  url = "https://token.actions.githubusercontent.com"
}

data "aws_iam_policy_document" "github_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [data.aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    # Only workflows running on this repo's main branch can assume the role.
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["${var.github_sub_prefix}:ref:refs/heads/main"]
    }
  }
}

resource "aws_iam_role" "github_deploy" {
  name               = "ask-govuk-github-deploy"
  assume_role_policy = data.aws_iam_policy_document.github_trust.json
}

data "aws_caller_identity" "current" {}

locals {
  account_id   = data.aws_caller_identity.current.account_id
  answer_model = "anthropic.claude-haiku-4-5-20251001-v1:0"
  index_arn    = "arn:aws:s3vectors:${var.region}:${local.account_id}:bucket/ask-govuk-${local.account_id}/index/govuk-chunks"
}

# What CI needs: run the evaluation (embed, search, answer) and ship new Lambda code. Nothing else.
data "aws_iam_policy_document" "github_deploy" {
  statement {
    actions = ["bedrock:InvokeModel"]
    resources = [
      "arn:aws:bedrock:${var.region}::foundation-model/amazon.titan-embed-text-v2:0",
      "arn:aws:bedrock:eu-*::foundation-model/${local.answer_model}",
      "arn:aws:bedrock:${var.region}:${local.account_id}:inference-profile/eu.${local.answer_model}",
    ]
  }

  statement {
    actions   = ["s3vectors:QueryVectors", "s3vectors:GetVectors"]
    resources = [local.index_arn]
  }

  statement {
    actions   = ["lambda:UpdateFunctionCode", "lambda:GetFunction", "lambda:GetFunctionConfiguration"]
    resources = ["arn:aws:lambda:${var.region}:${local.account_id}:function:ask-govuk-query"]
  }
}

resource "aws_iam_role_policy" "github_deploy" {
  role   = aws_iam_role.github_deploy.id
  policy = data.aws_iam_policy_document.github_deploy.json
}

output "github_deploy_role_arn" {
  value = aws_iam_role.github_deploy.arn
}
