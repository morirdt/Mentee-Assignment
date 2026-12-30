resource "aws_ecr_repository" "app" {
  name                 = "hello-world"
  image_tag_mutability = "IMMUTABLE"

  # shortcut: destroy deletes the images too, remove once anything depends on them
  force_delete = true

  # Set per repository because registry-level scanning would affect the whole shared account
  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "app" {
  repository = aws_ecr_repository.app.name

  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep the last 20 images for rollback"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = 20
      }
      action = { type = "expire" }
    }]
  })
}

output "ecr_repository_url" {
  value = aws_ecr_repository.app.repository_url
}
