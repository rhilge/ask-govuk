# Query API: API Gateway (REST) -> Lambda -> Bedrock and S3 Vectors.
#
# Spend control: the usage plan caps the whole API at a daily quota, because a public
# endpoint that calls a paid model needs a hard ceiling, not only a per-second limit.

variable "allowed_origin" {
  type    = string
  default = "https://elcid.me"
}

variable "daily_request_quota" {
  type    = number
  default = 150
}

locals {
  account_id    = data.aws_caller_identity.current.account_id
  function_name = "ask-govuk-query"
  index_arn     = "arn:aws:s3vectors:${var.region}:${local.account_id}:bucket/${aws_s3vectors_vector_bucket.this.vector_bucket_name}/index/${aws_s3vectors_index.chunks.index_name}"
  answer_model  = "anthropic.claude-haiku-4-5-20251001-v1:0"
}

data "aws_iam_policy_document" "lambda_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

data "aws_iam_policy_document" "lambda_permissions" {
  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.lambda.arn}:*"]
  }

  # The EU inference profile routes across EU regions, hence the eu-* wildcard on the model ARN.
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
}

resource "aws_iam_role" "lambda" {
  name               = "ask-govuk-query-lambda"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

resource "aws_iam_role_policy" "lambda" {
  role   = aws_iam_role.lambda.id
  policy = data.aws_iam_policy_document.lambda_permissions.json
}

resource "aws_cloudwatch_log_group" "lambda" {
  name              = "/aws/lambda/${local.function_name}"
  retention_in_days = 30
}

# Terraform creates the function with the zip built at that moment; after that, CI owns the code
# (aws lambda update-function-code), so changes to the package are ignored here.
resource "aws_lambda_function" "query" {
  function_name                  = local.function_name
  role                           = aws_iam_role.lambda.arn
  runtime                        = "python3.13"
  handler                        = "askgovuk.handler.lambda_handler"
  filename                       = "${path.module}/../../build/lambda.zip"
  source_code_hash               = filebase64sha256("${path.module}/../../build/lambda.zip")
  memory_size                    = 512
  timeout                        = 30
  reserved_concurrent_executions = 0 # paused: nothing can invoke the function. Set back to 3 to resume.

  environment {
    variables = {
      ALLOWED_ORIGIN = var.allowed_origin
      RETRIEVAL      = "hybrid"
      VECTOR_BUCKET  = aws_s3vectors_vector_bucket.this.vector_bucket_name
      VECTOR_INDEX   = aws_s3vectors_index.chunks.index_name
    }
  }

  depends_on = [aws_cloudwatch_log_group.lambda, aws_iam_role_policy.lambda]

  lifecycle {
    ignore_changes = [filename, source_code_hash]
  }
}

resource "aws_api_gateway_rest_api" "this" {
  name = "ask-govuk"
}

resource "aws_api_gateway_resource" "ask" {
  rest_api_id = aws_api_gateway_rest_api.this.id
  parent_id   = aws_api_gateway_rest_api.this.root_resource_id
  path_part   = "ask"
}

# POST needs the API key; OPTIONS (the browser's CORS preflight) cannot send one.
resource "aws_api_gateway_method" "post" {
  rest_api_id      = aws_api_gateway_rest_api.this.id
  resource_id      = aws_api_gateway_resource.ask.id
  http_method      = "POST"
  authorization    = "NONE"
  api_key_required = true
}

resource "aws_api_gateway_method" "options" {
  rest_api_id   = aws_api_gateway_rest_api.this.id
  resource_id   = aws_api_gateway_resource.ask.id
  http_method   = "OPTIONS"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "lambda" {
  for_each                = { POST = aws_api_gateway_method.post.http_method, OPTIONS = aws_api_gateway_method.options.http_method }
  rest_api_id             = aws_api_gateway_rest_api.this.id
  resource_id             = aws_api_gateway_resource.ask.id
  http_method             = each.value
  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = aws_lambda_function.query.invoke_arn
}

resource "aws_lambda_permission" "api" {
  statement_id  = "AllowApiGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.query.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_api_gateway_rest_api.this.execution_arn}/*/*"
}

resource "aws_api_gateway_deployment" "this" {
  rest_api_id = aws_api_gateway_rest_api.this.id

  # Hash only stable fields. Hashing whole resource objects changes after every apply, because
  # Terraform fills in empty defaults, which would show a pointless replacement on every plan.
  triggers = {
    redeploy = sha1(jsonencode([
      [for m in [aws_api_gateway_method.post, aws_api_gateway_method.options] : [m.id, m.http_method, m.api_key_required, m.authorization]],
      [for i in aws_api_gateway_integration.lambda : [i.id, i.uri, i.type]],
    ]))
  }

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_api_gateway_stage" "prod" {
  rest_api_id   = aws_api_gateway_rest_api.this.id
  deployment_id = aws_api_gateway_deployment.this.id
  stage_name    = "prod"
}

resource "aws_api_gateway_method_settings" "all" {
  rest_api_id = aws_api_gateway_rest_api.this.id
  stage_name  = aws_api_gateway_stage.prod.stage_name
  method_path = "*/*"

  settings {
    throttling_rate_limit  = 1
    throttling_burst_limit = 3
  }
}

resource "aws_api_gateway_api_key" "web" {
  name = "ask-govuk-web"
}

resource "aws_api_gateway_usage_plan" "web" {
  name = "ask-govuk-web"

  api_stages {
    api_id = aws_api_gateway_rest_api.this.id
    stage  = aws_api_gateway_stage.prod.stage_name
  }

  throttle_settings {
    rate_limit  = 1
    burst_limit = 3
  }

  quota_settings {
    limit  = var.daily_request_quota
    period = "DAY"
  }
}

resource "aws_api_gateway_usage_plan_key" "web" {
  key_id        = aws_api_gateway_api_key.web.id
  key_type      = "API_KEY"
  usage_plan_id = aws_api_gateway_usage_plan.web.id
}

output "api_url" {
  value = "${aws_api_gateway_stage.prod.invoke_url}/ask"
}

output "api_key_id" {
  value = aws_api_gateway_api_key.web.id
}

output "lambda_function_name" {
  value = aws_lambda_function.query.function_name
}
