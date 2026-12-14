output "app_url" {
  description = "URL of the deployed Lab 3 API"
  value       = "http://localhost:${var.host_port}"
}

output "network" {
  description = "Docker network created for Lab 4"
  value       = docker_network.lab.name
}
