terraform {
  required_version = "~> 1.17"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }
}

# The profile is fixed so a wrong default can never apply this to another AWS account
provider "aws" {
  profile = "mentee"
  region  = "eu-west-2"
}

data "aws_caller_identity" "current" {}
