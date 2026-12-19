terraform {
  required_version = ">= 1.9"

  required_providers {
    docker = {
      source  = "kreuzwerker/docker"
      version = "~> 3.6"
    }
  }

  # Local path: the state is a file on your laptop (terraform.tfstate in this folder).
  # It is ignored by Git (see .gitignore): never commit it. Teams keep state remotely
  # with locking (the Azure path uses Azure Storage); be ready to explain why in your video.
}

# The provider talks to Docker Desktop on your own computer.
# Linux, macOS and WSL use the default socket. On Windows (PowerShell or Git Bash),
# set the host in terraform.tfvars:  docker_host = "npipe:////./pipe/docker_engine"
provider "docker" {
  host = var.docker_host
}
