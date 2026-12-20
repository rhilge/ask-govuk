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

variable "github_repo" {
  type    = string
  default = "rhilge/ask-govuk"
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
      values   = ["repo:${var.github_repo}:ref:refs/heads/main"]
    }
  }
}

resource "aws_iam_role" "github_deploy" {
  name               = "ask-govuk-github-deploy"
  assume_role_policy = data.aws_iam_policy_document.github_trust.json
}

# Permissions are added alongside the resources they cover, so the role starts with none.

output "github_deploy_role_arn" {
  value = aws_iam_role.github_deploy.arn
}
