# Remote state: a private, versioned, encrypted bucket shared with the other personal projects, one
# key per stack. use_lockfile takes a lock with a conditional write to the same bucket. The AWS profile
# and region come from the environment, the same as for the provider.
terraform {
  backend "s3" {
    bucket       = "tfstate-381219130980-eu-west-2"
    key          = "ask-govuk/bootstrap/terraform.tfstate"
    region       = "eu-west-2"
    encrypt      = true
    use_lockfile = true
  }
}
