# SCOPED EXAMPLE ONLY — supports an AWS-backed container registry + private
# evidence bucket. NOT validated in this repository's local environment.
# Run `terraform init && terraform validate` where Terraform and AWS credentials exist.
terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }
}
variable "region" {
  type    = string
  default = "eu-west-1"
}
variable "project" {
  type    = string
  default = "aegis"
}

provider "aws" {
  region = var.region
}

resource "aws_ecr_repository" "aegis" {
  name                 = var.project
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration { scan_on_push = true }
}

resource "aws_s3_bucket" "evidence" {
  bucket = "${var.project}-evidence-${data.aws_caller_identity.current.account_id}"
}
data "aws_caller_identity" "current" {}

resource "aws_s3_bucket_public_access_block" "evidence" {
  bucket                  = aws_s3_bucket.evidence.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

output "ecr_repository_url" { value = aws_ecr_repository.aegis.repository_url }